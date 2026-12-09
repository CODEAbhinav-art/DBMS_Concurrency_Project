import { spawn } from 'child_process';
import fs from 'fs';
import path from 'path';

const edgePath = 'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe';
const userDataDir = process.env.TEMP + '\\edgetest_route_' + Date.now();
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

await new Promise((r) => setTimeout(r, 2500));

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
    if (res.result?.exceptionDetails) {
      throw new Error('Browser JS exception: ' + JSON.stringify(res.result.exceptionDetails));
    }
    return res.result?.result?.value;
  }

  async function waitForAll(substrings, timeoutMs = 15000) {
    const start = Date.now();
    let lastText = '';
    while (Date.now() - start < timeoutMs) {
      lastText = (await evaluate(`return document.body?.innerText || ''`)) || '';
      if (substrings.every((s) => lastText.includes(s))) {
        return lastText;
      }
      await new Promise((r) => setTimeout(r, 250));
    }
    throw new Error(`Timed out waiting for [${substrings.join(', ')}]. Body preview: ${lastText.slice(0, 350)}`);
  }

  async function setSelect(selector, value) {
    await evaluate(`
      const el = document.querySelector('${selector}');
      if (!el) throw new Error('Select not found: ${selector}');
      const setter = Object.getOwnPropertyDescriptor(window.HTMLSelectElement.prototype, 'value').set;
      setter.call(el, '${value}');
      el.dispatchEvent(new Event('change', { bubbles: true }));
    `);
  }

  async function setInput(selector, value) {
    await evaluate(`
      const el = document.querySelector('${selector}');
      if (!el) throw new Error('Input not found: ${selector}');
      const setter = Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype, 'value').set;
      setter.call(el, '${value}');
      el.dispatchEvent(new Event('input', { bubbles: true }));
      el.dispatchEvent(new Event('change', { bubbles: true }));
    `);
  }

  async function saveShot(filename) {
    const shot = await send('Page.captureScreenshot', { format: 'png' });
    const outPath = path.join(screenshotsDir, filename);
    fs.writeFileSync(outPath, Buffer.from(shot.result.data, 'base64'));
    console.log('Saved screenshot:', outPath);
  }

  await waitForAll(['SeatLock'], 10000);
  await evaluate('localStorage.clear(); sessionStorage.clear();');
  await send('Page.reload', { ignoreCache: true });

  await waitForAll(['Sign in', 'Mumbai Rajdhani Express', 'Route-based railway reservation'], 12000);
  console.log('PASS: Guest sees route-based IRCTC UI and Train 12951.');

  // Register a brand new user via AuthModal
  await evaluate(`
    const signInBtn = Array.from(document.querySelectorAll('header button')).find(b => b.innerText.trim() === 'Sign in');
    if (signInBtn) signInBtn.click();
  `);
  await waitForAll(['Quick-fill test accounts'], 6000);
  await saveShot('00_auth_signin.png');

  await evaluate(`
    const createTab = Array.from(document.querySelectorAll('[role="dialog"] [role="tab"]')).find(b => b.innerText.trim() === 'Create account');
    if (createTab) createTab.click();
  `);
  await waitForAll(['Create SeatLock account'], 6000);
  const testEmail = `route.e2e.${Date.now()}@example.com`;
  await setInput('#auth-full-name', 'Route E2E Passenger');
  await setInput('#auth-email', testEmail);
  await setInput('#auth-password', 'TestPass@123');
  await evaluate(`document.querySelector('[role="dialog"] form button[type="submit"]').click();`);
  await waitForAll(['Route E2E Passenger', 'Sign out'], 10000);
  console.log('PASS: Registered & signed in:', testEmail);

  // Use 2026-12-09 (seeded run) and 2026-12-10 (overnight RTM boarding) and clean up via My Bookings at the end
  const depDate = '2026-12-09';
  const rtmDate = '2026-12-10';

  // Step 1: Search NDLS -> RTM on 2026-11-12
  await setSelect('#search-from-station', 'NDLS');
  await setSelect('#search-to-station', 'RTM');
  await setInput('#search-journey-date', depDate);
  await evaluate(`Array.from(document.querySelectorAll('button')).find(b => b.innerText.trim() === 'Search trains').click();`);
  await waitForAll(['731 km segment', 'NDLS · New Delhi Railway Station', 'RTM · Ratlam Junction'], 10000);

  // Select Train 12951 -> 2A explicitly, inspect route, then select Coach B1 Seat 25
  await evaluate(`
    const cards = Array.from(document.querySelectorAll('.surface-card'));
    const rajCard = cards.find(c => c.innerText.includes('12951') && c.innerText.includes('Mumbai Rajdhani Express'));
    if (!rajCard) throw new Error('12951 card not found');
    const cls2a = Array.from(rajCard.querySelectorAll('button')).find(b => b.innerText.includes('2A') && b.innerText.includes('AC 2 Tier'));
    if (cls2a) cls2a.click();
    const routeBtn = Array.from(rajCard.querySelectorAll('button')).find(b => b.innerText.includes('View route'));
    if (routeBtn) routeBtn.click();
  `);
  await waitForAll(['Complete Train Route (12951', 'KOTA', 'BRC', 'MMCT'], 8000);
  console.log('PASS: Route timetable & intermediate stops verified for 12951.');

  // Select Coach B1 and Seat B1-25
  await evaluate(`
    const b1Tab = Array.from(document.querySelectorAll('button[role="tab"]')).find(b => b.innerText.includes('B1'));
    if (b1Tab) b1Tab.click();
  `);
  await new Promise((r) => setTimeout(r, 400));
  const seat25Ok = await evaluate(`
    const btn = Array.from(document.querySelectorAll('button')).find(b => (b.getAttribute('aria-label') || '').includes('Seat B1-25,'));
    if (!btn || btn.disabled) return false;
    btn.click();
    return true;
  `);
  if (!seat25Ok) throw new Error('Seat B1-25 was not available on NDLS->RTM for 2026-11-12');
  console.log('PASS: Selected B1-25 for NDLS -> RTM [1,3).');
  await saveShot('01_booking_grid.png');

  // Place 10m hold on NDLS->RTM B1-25
  await evaluate(`Array.from(document.querySelectorAll('button')).find(b => b.innerText.includes('Place 10m hold')).click();`);
  await waitForAll(['Held Seat Allocations', 'B1-25'], 10000);

  // Test simulated FAILURE then refresh recovery then SUCCESS
  await setSelect('#booking-payment-outcome', 'FAILURE');
  await evaluate(`Array.from(document.querySelectorAll('button')).find(b => b.innerText.includes('Simulate failed payment')).click();`);
  await waitForAll(['authorization declined', 'Held Seat Allocations'], 10000);
  await saveShot('02_hold_and_payment_fail.png');

  await send('Page.reload', { ignoreCache: false });
  await waitForAll(['Route E2E Passenger', 'Held Seat Allocations', 'B1-25', 'Confirm & pay'], 12000);
  console.log('PASS: Active PNR hold recovered across browser refresh.');

  await evaluate(`Array.from(document.querySelectorAll('button')).find(b => b.innerText.includes('Confirm & pay')).click();`);
  await waitForAll(['E-Ticket Confirmed', 'B1-25'], 10000);
  console.log('PASS: Booking #1 confirmed on B1-25 for NDLS -> RTM.');
  await saveShot('03_confirmation.png');

  // Step 2: Book SAME physical seat B1-25 on adjacent RTM -> MMCT (boarding 2026-11-13 01:05 IST!)
  await evaluate(`Array.from(document.querySelectorAll('button')).find(b => b.innerText.includes('Book another journey')).click();`);
  await waitForAll(['Search trains'], 6000);
  await setSelect('#search-from-station', 'RTM');
  await setSelect('#search-to-station', 'MMCT');
  await setInput('#search-journey-date', rtmDate);
  await evaluate(`Array.from(document.querySelectorAll('button')).find(b => b.innerText.trim() === 'Search trains').click();`);
  await waitForAll(['653 km segment', '12951', 'RTM · Ratlam Junction', 'MMCT · Mumbai Central'], 10000);
  await evaluate(`
    const cards = Array.from(document.querySelectorAll('.surface-card'));
    const rajCard = cards.find(c => c.innerText.includes('12951') && c.innerText.includes('Mumbai Rajdhani Express'));
    if (!rajCard) throw new Error('12951 card not found on RTM->MMCT');
    const cls2a = Array.from(rajCard.querySelectorAll('button')).find(b => b.innerText.includes('2A') && b.innerText.includes('AC 2 Tier'));
    if (cls2a) cls2a.click();
  `);
  await new Promise((r) => setTimeout(r, 400));

  await evaluate(`
    const b1Tab = Array.from(document.querySelectorAll('button[role="tab"]')).find(b => b.innerText.includes('B1'));
    if (b1Tab) b1Tab.click();
  `);
  await new Promise((r) => setTimeout(r, 400));
  const seat25SecondOk = await evaluate(`
    const btn = Array.from(document.querySelectorAll('button')).find(b => (b.getAttribute('aria-label') || '').includes('Seat B1-25,') && (b.getAttribute('aria-label') || '').includes('AVAILABLE'));
    if (!btn || btn.disabled) return false;
    btn.click();
    return true;
  `);
  if (!seat25SecondOk) throw new Error('Seat B1-25 was NOT available for adjacent segment RTM->MMCT!');
  await evaluate(`Array.from(document.querySelectorAll('button')).find(b => b.innerText.includes('Place 10m hold')).click();`);
  await waitForAll(['Held Seat Allocations', 'B1-25'], 10000);
  await evaluate(`Array.from(document.querySelectorAll('button')).find(b => b.innerText.includes('Confirm & pay')).click();`);
  await waitForAll(['E-Ticket Confirmed', 'B1-25'], 10000);
  console.log('PASS: Booking #2 confirmed on SAME physical seat B1-25 for RTM -> MMCT [3,6)!');

  // Step 3: Verify overlapping KOTA -> BRC on B1-25 is BLOCKED in UI on Train 12951
  await evaluate(`Array.from(document.querySelectorAll('button')).find(b => b.innerText.includes('Book another journey')).click();`);
  await waitForAll(['Search trains'], 6000);
  await setSelect('#search-from-station', 'KOTA');
  await setSelect('#search-to-station', 'BRC');
  await setInput('#search-journey-date', depDate);
  await evaluate(`Array.from(document.querySelectorAll('button')).find(b => b.innerText.trim() === 'Search trains').click();`);
  await waitForAll(['527 km segment', '12951', 'KOTA · Kota Junction', 'BRC · Vadodara Junction'], 10000);
  await evaluate(`
    const cards = Array.from(document.querySelectorAll('.surface-card'));
    const rajCard = cards.find(c => c.innerText.includes('12951') && c.innerText.includes('Mumbai Rajdhani Express'));
    if (!rajCard) throw new Error('12951 card not found on KOTA->BRC');
    const cls2a = Array.from(rajCard.querySelectorAll('button')).find(b => b.innerText.includes('2A') && b.innerText.includes('AC 2 Tier'));
    if (cls2a) cls2a.click();
  `);
  await new Promise((r) => setTimeout(r, 400));

  await evaluate(`
    const b1Tab = Array.from(document.querySelectorAll('button[role="tab"]')).find(b => b.innerText.includes('B1'));
    if (b1Tab) b1Tab.click();
  `);
  await new Promise((r) => setTimeout(r, 400));
  const seat25Blocked = await evaluate(`
    const btn = Array.from(document.querySelectorAll('button')).find(b => (b.getAttribute('aria-label') || '').includes('Seat B1-25,'));
    return Boolean(btn && btn.disabled && (btn.getAttribute('aria-label') || '').includes('BOOKED'));
  `);
  if (!seat25Blocked) throw new Error('Seat B1-25 was not marked BOOKED/disabled on overlapping KOTA->BRC!');
  console.log('PASS: Overlapping segment KOTA -> BRC [2,4) properly blocked on B1-25.');

  // Check My Bookings, verify passenger RBAC, & cancel first booking cleanly (leaving second PNR for Admin cancel test)
  await evaluate(`Array.from(document.querySelectorAll('nav button')).find(b => b.innerText.includes('My Bookings')).click();`);
  await waitForAll(['My bookings (PNR ledger)', 'B1-25', 'CONFIRMED'], 10000);
  await saveShot('04_my_reservations.png');
  await evaluate(`
    const cBtn = Array.from(document.querySelectorAll('button')).find(b => b.innerText.trim() === 'Cancel booking');
    if (cBtn) cBtn.click();
  `);
  await new Promise((r) => setTimeout(r, 800));

  const passengerAdminState = await evaluate(`(async () => {
    const hasAdminTab = Array.from(document.querySelectorAll('nav button')).some(b => b.innerText.trim() === 'Admin');
    const token = localStorage.getItem('seatlock_auth_token');
    const resp = await fetch('/api/v1/admin/dashboard', {
      headers: { Authorization: 'Bearer ' + token }
    });
    return { hasAdminTab, status: resp.status };
  })()`);
  if (passengerAdminState.hasAdminTab || passengerAdminState.status !== 403) {
    throw new Error('Passenger RBAC failed: ' + JSON.stringify(passengerAdminState));
  }
  console.log('PASS: Passenger My Bookings works & Admin RBAC blocks customer (no tab + HTTP 403).');

  // Sign out and sign in as Admin
  await evaluate(`Array.from(document.querySelectorAll('header button')).find(b => b.innerText.includes('Sign out')).click();`);
  await waitForAll(['Sign in'], 6000);
  await evaluate(`Array.from(document.querySelectorAll('header button')).find(b => b.innerText.trim() === 'Sign in').click();`);
  await waitForAll(['Fill Admin'], 6000);
  await evaluate(`Array.from(document.querySelectorAll('[role="dialog"] button')).find(b => b.innerText.includes('Fill Admin')).click();`);
  await new Promise((r) => setTimeout(r, 200));
  await evaluate(`document.querySelector('[role="dialog"] form button[type="submit"]').click();`);
  await waitForAll(['SeatLock Admin', 'ADMIN'], 10000);

  // Open Admin Dashboard
  await evaluate(`Array.from(document.querySelectorAll('nav button')).find(b => b.innerText.trim() === 'Admin').click();`);
  await waitForAll(['Admin Dashboard', 'Total Stations', 'Scheduled Train Runs', 'Recent Bookings'], 10000);
  await saveShot('05_admin_dashboard.png');
  console.log('PASS: Admin Dashboard loaded live metrics from PostgreSQL.');

  // Verify Stations, Trains, Routes, Schedules (generate & cancel 2026-12-25), Coaches & Run-Seats, Fares
  await evaluate(`window.confirm = () => true;`);
  await evaluate(`Array.from(document.querySelectorAll('aside button')).find(b => b.innerText.trim() === 'Stations').click();`);
  await waitForAll(['Manage Stations', 'NDLS', 'MMCT'], 8000);

  await evaluate(`Array.from(document.querySelectorAll('aside button')).find(b => b.innerText.trim() === 'Trains').click();`);
  await waitForAll(['Manage Trains', '12951'], 8000);

  await evaluate(`Array.from(document.querySelectorAll('aside button')).find(b => b.innerText.trim() === 'Routes').click();`);
  await waitForAll(['Manage Routes & Stops', 'Select train'], 8000);

  await evaluate(`Array.from(document.querySelectorAll('aside button')).find(b => b.innerText.trim() === 'Schedules').click();`);
  await waitForAll(['Train Schedules & Runs', 'Generate dated train runs', '12951'], 8000);
  for (let i = 0; i < 20; i++) {
    const ready = await evaluate(`Boolean(document.querySelector('#gen-route option') && Array.from(document.querySelectorAll('button')).find(b => b.innerText.includes('Generate runs') && !b.disabled))`);
    if (ready) break;
    await new Promise((r) => setTimeout(r, 150));
  }
  await setInput('#gen-start', '2026-12-25');
  await evaluate(`Array.from(document.querySelectorAll('button')).find(b => b.innerText.includes('Generate runs') && !b.disabled).click();`);
  await waitForAll(['Schedule generation complete', '2026-12-25'], 10000);
  await evaluate(`
    const rows = Array.from(document.querySelectorAll('table tbody tr'));
    const testRow = rows.find(r => r.innerText.includes('2026-12-25'));
    const cancelBtn = testRow && Array.from(testRow.querySelectorAll('button')).find(b => b.innerText.includes('Cancel run'));
    if (cancelBtn) cancelBtn.click();
  `);
  await waitForAll(['Cancelled train run'], 8000);
  console.log('PASS: Admin Schedules generated and cleanly cancelled 2026-12-25 run.');

  await evaluate(`Array.from(document.querySelectorAll('aside button')).find(b => b.innerText.includes('Coaches')).click();`);
  await waitForAll(['Coaches, Seats & Run-Seat Maintenance', 'Run-seat maintenance', 'ENABLED'], 8000);

  await evaluate(`Array.from(document.querySelectorAll('aside button')).find(b => b.innerText.trim() === 'Fares').click();`);
  await waitForAll(['Fare Rules', 'Configured class fare rules'], 8000);

  // Admin Bookings: inspect passenger PNR and cancel it cleanly
  await evaluate(`Array.from(document.querySelectorAll('aside button')).find(b => b.innerText.trim() === 'Bookings').click();`);
  await waitForAll(['All Bookings & PNRs', 'Matching bookings', 'View details'], 10000);
  await evaluate(`
    const viewBtn = Array.from(document.querySelectorAll('button')).find(b => b.innerText.includes('View details'));
    if (viewBtn) viewBtn.click();
  `);
  await waitForAll(['Passengers & Segment Allocations'], 6000);
  await saveShot('06_admin_bookings.png');
  await evaluate(`
    const cancelBtn = Array.from(document.querySelectorAll('button')).find(b => b.innerText.trim() === 'Cancel booking');
    if (cancelBtn) cancelBtn.click();
  `);
  await waitForAll(['released'], 8000);
  console.log('PASS: Admin inspected and cancelled passenger PNR cleanly.');

  ws.close();
  console.log('\nALL PASSENGER + ROUTE-BASED + ADMIN + RBAC E2E ASSERTIONS PASSED!');
} catch (err) {
  console.error('E2E FAILURE:', err);
  process.exitCode = 1;
} finally {
  edgeProcess.kill();
  try {
    fs.rmSync(userDataDir, { recursive: true, force: true });
  } catch {
    // ignore cleanup lock
  }
}
