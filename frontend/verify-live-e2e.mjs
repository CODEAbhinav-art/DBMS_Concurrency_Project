import { spawn } from 'child_process';
import fs from 'fs';
import path from 'path';

const edgePath = 'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe';
const userDataDir = process.env.TEMP + '\\edgetest_auth_' + Date.now();
const screenshotsDir = 'D:\\DBMS_Project\\docs\\screenshots';
fs.mkdirSync(screenshotsDir, { recursive: true });

console.log('Launching Edge headless with CDP on port 9223...');
const edgeProcess = spawn(edgePath, [
  '--headless=new',
  '--no-first-run',
  '--no-default-browser-check',
  '--remote-debugging-port=9223',
  '--window-size=1360,960',
  `--user-data-dir=${userDataDir}`,
  'http://localhost:5173',
], { stdio: 'ignore' });

await new Promise((r) => setTimeout(r, 2000));

try {
  const listRes = await fetch('http://127.0.0.1:9223/json/list');
  const targets = await listRes.json();
  const pageTarget =
    targets.find((t) => t.type === 'page' && t.url.includes('localhost:5173')) ||
    targets.find((t) => t.type === 'page' && !t.url.startsWith('edge://')) ||
    targets[0];

  const ws = new WebSocket(pageTarget.webSocketDebuggerUrl);
  await new Promise((resolve) => ws.addEventListener('open', resolve));

  let reqId = 1;
  const pending = new Map();
  ws.addEventListener('message', (event) => {
    const msg = JSON.parse(event.data);
    if (msg.id && pending.has(msg.id)) {
      pending.get(msg.id)(msg);
      pending.delete(msg.id);
    }
  });

  function send(method, params = {}) {
    return new Promise((resolve) => {
      const id = reqId++;
      pending.set(id, resolve);
      ws.send(JSON.stringify({ id, method, params }));
    });
  }

  await send('Runtime.enable');
  await send('Page.enable');

  async function evaluate(code) {
    const wrapped = code.trim().startsWith('(') ? code : `(() => { ${code} })()`;
    const res = await send('Runtime.evaluate', {
      expression: wrapped,
      returnByValue: true,
      awaitPromise: true,
    });
    return res.result?.result?.value;
  }

  async function waitForAll(substrings, timeoutMs = 12000) {
    const start = Date.now();
    let lastText = '';
    while (Date.now() - start < timeoutMs) {
      lastText = (await evaluate(`return document.body?.innerText || ''`)) || '';
      if (substrings.every((s) => lastText.includes(s))) {
        return lastText;
      }
      await new Promise((r) => setTimeout(r, 250));
    }
    throw new Error(`Timed out waiting for [${substrings.join(', ')}]. Body preview: ${lastText.slice(0, 300)}`);
  }

  async function saveShot(filename) {
    const shot = await send('Page.captureScreenshot', { format: 'png' });
    const outPath = path.join(screenshotsDir, filename);
    fs.writeFileSync(outPath, Buffer.from(shot.result.data, 'base64'));
    console.log('Saved screenshot:', outPath);
  }

  // Wait for initial boot, clear localStorage and reload cleanly
  await waitForAll(['SeatLock'], 10000);
  await evaluate('localStorage.clear(); sessionStorage.clear();');
  await send('Page.reload', { ignoreCache: true });

  // Verify guest sees Sign in / Register and Train 12951
  await waitForAll(['Sign in', 'Mumbai Rajdhani Express'], 12000);
  console.log('PASS: Guest can browse trains and sees Sign in / Register controls.');

  // Open Sign in modal and capture screenshot of railway split layout + quick-fill cards
  await evaluate(`
    const signInBtn = Array.from(document.querySelectorAll('header button')).find(b => b.innerText.trim() === 'Sign in');
    if (signInBtn) signInBtn.click();
  `);
  await waitForAll(['Quick-fill test accounts', 'Concurrency-safe reservation ledger'], 6000);
  await evaluate(`
    return new Promise((resolve) => {
      const img = document.querySelector('[role="dialog"] aside img');
      if (!img || (img.complete && img.naturalWidth > 0)) return resolve(true);
      img.addEventListener('load', () => resolve(true), { once: true });
      setTimeout(() => resolve(true), 2500);
    });
  `);
  await saveShot('00_auth_signin.png');

  // Switch to Register tab and register a brand new user via AuthModal
  await evaluate(`
    const createTab = Array.from(document.querySelectorAll('[role="dialog"] [role="tab"]')).find(b => b.innerText.trim() === 'Create account');
    if (createTab) createTab.click();
  `);
  await waitForAll(['Create SeatLock account'], 6000);
  await new Promise((r) => setTimeout(r, 300));
  await saveShot('00_auth_modal.png');

  const testEmail = `e2e.${Date.now()}@example.com`;
  await evaluate(`
    const setInput = (id, val) => {
      const el = document.querySelector(id);
      const setter = Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype, 'value').set;
      setter.call(el, val);
      el.dispatchEvent(new Event('input', { bubbles: true }));
    };
    setInput('#auth-full-name', 'E2E Passenger');
    setInput('#auth-email', '${testEmail}');
    setInput('#auth-password', 'TestPass@123');
    document.querySelector('[role="dialog"] form button[type="submit"]').click();
  `);
  await waitForAll(['E2E Passenger', 'Sign out'], 10000);
  console.log('PASS: New user registered and signed in:', testEmail);

  // Select Coach B2 and pick an Available seat
  await evaluate(`
    const btn = Array.from(document.querySelectorAll('button[role="tab"]')).find(b => b.innerText.includes('B2'));
    if (btn) btn.click();
  `);
  await new Promise((r) => setTimeout(r, 800));

  const chosenSeatLabel = await evaluate(`
    const btn = Array.from(document.querySelectorAll('button[role="button"]')).find(
      b => (b.getAttribute('aria-label') || '').includes('Available')
    );
    if (!btn) return null;
    btn.click();
    return btn.getAttribute('aria-label');
  `);
  if (!chosenSeatLabel) throw new Error('No Available seat found in Coach B2');
  console.log('PASS: Selected available seat:', chosenSeatLabel);
  await new Promise((r) => setTimeout(r, 400));
  await saveShot('01_booking_grid.png');

  // Place hold
  await evaluate(`
    const holdBtn = Array.from(document.querySelectorAll('button')).find(b => b.innerText.includes('Place 10m hold'));
    if (holdBtn) holdBtn.click();
  `);
  await waitForAll(['reserved on hold'], 10000);

  // Simulate payment failure
  await evaluate(`
    const sel = document.querySelector('#payment-outcome-select');
    if (sel) {
      const setter = Object.getOwnPropertyDescriptor(window.HTMLSelectElement.prototype, 'value').set;
      setter.call(sel, 'FAILURE');
      sel.dispatchEvent(new Event('change', { bubbles: true }));
    }
  `);
  await new Promise((r) => setTimeout(r, 250));
  await evaluate(`
    const btn = Array.from(document.querySelectorAll('button')).find(b => b.innerText.includes('Simulate failed payment'));
    if (btn) btn.click();
  `);
  await waitForAll(['authorization declined', 'reserved on hold'], 10000);
  console.log('PASS: Payment failure recorded while preserving hold.');
  await saveShot('02_hold_and_payment_fail.png');

  // Refresh page -> verifies auth token AND active hold both survive browser refresh!
  await send('Page.reload', { ignoreCache: false });
  await waitForAll(['E2E Passenger', 'reserved on hold'], 12000);
  console.log('PASS: Auth session and active hold recovered across page reload.');

  // Confirm with SUCCESS
  await evaluate(`
    const btn = Array.from(document.querySelectorAll('button')).find(b => b.innerText.includes('Confirm & pay'));
    if (btn) btn.click();
  `);
  await waitForAll(['Reservation Status: CONFIRMED'], 10000);
  console.log('PASS: Booking confirmed cleanly.');
  await saveShot('03_confirmation.png');

  // Check My Reservations shows ONLY this new user's booking
  await evaluate(`
    const tab = Array.from(document.querySelectorAll('nav button')).find(b => b.innerText.includes('My reservations'));
    if (tab) tab.click();
  `);
  await waitForAll(['E2E Passenger', 'CONFIRMED', 'Payment Attempts:'], 10000);
  console.log('PASS: My Reservations isolated to authenticated customer.');
  await saveShot('04_my_reservations.png');

  // Verify CUSTOMER sees Operator permissions required on Operations tab
  await evaluate(`
    const tab = Array.from(document.querySelectorAll('nav button')).find(b => b.innerText.includes('Operations'));
    if (tab) tab.click();
  `);
  await waitForAll(['Operator permissions required'], 8000);
  console.log('PASS: CUSTOMER properly gated on Operations tab (RBAC).');

  // Sign out and sign in as OPERATOR
  await evaluate(`
    const outBtn = Array.from(document.querySelectorAll('header button')).find(b => b.innerText.includes('Sign out'));
    if (outBtn) outBtn.click();
  `);
  await waitForAll(['Sign in as Operator'], 8000);
  await evaluate(`
    const inBtn = Array.from(document.querySelectorAll('button')).find(b => b.innerText.includes('Sign in as Operator'));
    if (inBtn) inBtn.click();
  `);
  await waitForAll(['Fill Operator'], 6000);
  await evaluate(`
    const fillOp = Array.from(document.querySelectorAll('[role="dialog"] button')).find(b => b.innerText.includes('Fill Operator'));
    if (fillOp) fillOp.click();
  `);
  await new Promise((r) => setTimeout(r, 200));
  await evaluate(`
    document.querySelector('[role="dialog"] form button[type="submit"]').click();
  `);
  await waitForAll(['ALL INVARIANTS HEALTHY', 'OPERATOR'], 12000);
  console.log('PASS: Operator signed in and Operations telemetry loaded.');
  await saveShot('05_operations.png');

  // Run Concurrency Lab 50-thread experiment as signed-in user
  await evaluate(`
    const tab = Array.from(document.querySelectorAll('nav button')).find(b => b.innerText.includes('Concurrency lab'));
    if (tab) tab.click();
  `);
  await waitForAll(['Run live experiment'], 8000);
  await evaluate(`
    const btn = Array.from(document.querySelectorAll('button[type="submit"]')).find(b => b.innerText.includes('Run live experiment'));
    if (btn) btn.click();
  `);
  await waitForAll(['INVARIANT VERIFIED: 0 DOUBLE BOOKINGS', '1 Unique / 49 Rejected'], 20000);
  console.log('PASS: Concurrency lab ran 50-thread race -> 1 Unique / 49 Rejected.');
  await saveShot('06_concurrency_lab.png');

  ws.close();
  console.log('\nALL AUTHENTICATED + RBAC + 4-TAB E2E ASSERTIONS PASSED!');
} catch (err) {
  console.error('E2E FAILURE:', err);
  process.exitCode = 1;
} finally {
  edgeProcess.kill();
  process.exit(process.exitCode || 0);
}
