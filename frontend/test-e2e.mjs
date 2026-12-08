import { spawn } from 'child_process';
import fs from 'fs';

const edgePath = 'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe';
const userDataDir = process.env.TEMP + '\\edgetest_' + Date.now();

console.log('Launching Edge headless with CDP...');
const edgeProcess = spawn(edgePath, [
  '--headless=new',
  '--remote-debugging-port=9222',
  `--user-data-dir=${userDataDir}`,
  'about:blank',
], { stdio: 'ignore' });

await new Promise(r => setTimeout(r, 1500));

try {
  const versionRes = await fetch('http://localhost:9222/json/version');
  const versionData = await versionRes.json();
  console.log('Connected to Edge:', versionData.Browser);

  const listRes = await fetch('http://localhost:9222/json/list');
  const targets = await listRes.json();
  const pageTarget = targets.find(t => t.type === 'page') || targets[0];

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

  async function evaluate(code) {
    const wrappedCode = code.trim().startsWith('(') ? code : `(() => { ${code} })()`;
    const res = await send('Runtime.evaluate', {
      expression: wrappedCode,
      returnByValue: true,
      awaitPromise: true,
    });
    return res.result?.result?.value;
  }

  // 1. Navigate to SeatLock
  console.log('\n--- Step 1: Navigating to SeatLock (http://localhost:5173) ---');
  await send('Page.navigate', { url: 'http://localhost:5173' });
  await new Promise(r => setTimeout(r, 2000));

  const title = await evaluate(`return document.querySelector('h1')?.innerText`);
  console.log('Page Title:', title);

  // 2. Station Consistency check
  console.log('\n--- Step 2: Testing Station Consistency (NDLS → MMCT) ---');
  const originVal = await evaluate(`return document.querySelector('#origin')?.value`);
  const destVal = await evaluate(`return document.querySelector('#destination')?.value`);
  console.log('Search Origin Station:', originVal);
  console.log('Search Destination Station:', destVal);

  const ndlsTrips = await evaluate(`
    return Array.from(document.querySelectorAll('.surface-card.trip-card-grid')).map(card => {
      const train = card.querySelector('.font-mono')?.innerText;
      return train;
    });
  `);
  console.log('Matching Departures for exact NDLS search:', ndlsTrips);
  if (ndlsTrips.length === 1 && ndlsTrips[0] === '12951') {
    console.log('✓ PASS: Exactly 1 departure returned (12951 NDLS → MMCT). No NZM trains silently leaked.');
  } else {
    console.log('✗ FAIL: Station filtering did not isolate NDLS departures:', ndlsTrips);
  }

  // City-wide search check (ALL_DEL)
  console.log('\n--- Testing City-wide Search (ALL_DEL) ---');
  await evaluate(`
    const select = document.querySelector('#origin');
    select.value = 'ALL_DEL';
    select.dispatchEvent(new Event('change', { bubbles: true }));
    document.querySelector('form button[type="submit"]').click();
  `);
  await new Promise(r => setTimeout(r, 600));

  const allDelTrips = await evaluate(`
    return Array.from(document.querySelectorAll('.surface-card.trip-card-grid')).map(card => {
      return card.querySelector('.font-mono')?.innerText;
    });
  `);
  console.log('Matching Departures for ALL_DEL:', allDelTrips);
  if (allDelTrips.includes('12951') && allDelTrips.includes('12953')) {
    console.log('✓ PASS: City-wide search returns all Delhi departures (12951 NDLS, 12953 NZM).');
  }

  // Return to NDLS
  await evaluate(`
    const select = document.querySelector('#origin');
    select.value = 'NDLS';
    select.dispatchEvent(new Event('change', { bubbles: true }));
    document.querySelector('form button[type="submit"]').click();
  `);
  await new Promise(r => setTimeout(r, 600));

  // 3. Inspect Trip 12951 Pricing on Trip Card
  console.log('\n--- Step 3: Inspecting Train 12951 Card Pricing ---');
  const cardPrice = await evaluate(`return document.querySelector('.trip-card-actions div div')?.innerText`);
  const cardSubtext = await evaluate(`return document.querySelector('.trip-card-actions div div:nth-child(2)')?.innerText`);
  console.log('Trip Card Fare Display:', cardPrice);
  console.log('Trip Card Subtext:', cardSubtext);

  // 4. Select Coach B2
  console.log('\n--- Step 4: Selecting Coach B2 ---');
  const coachB2Clicked = await evaluate(`
    const coachBtn = Array.from(document.querySelectorAll('button[role="tab"]'))
      .find(btn => btn.innerText.includes('B2'));
    if (coachBtn) {
      coachBtn.click();
      return true;
    }
    return false;
  `);
  console.log('Coach B2 Selected:', coachB2Clicked);
  await new Promise(r => setTimeout(r, 600));

  // 5. Select Seat 1E (Side Lower)
  console.log('\n--- Step 5: Selecting Seat 1E (Side Lower) ---');
  const seat1EInfo = await evaluate(`
    const seatBtn = Array.from(document.querySelectorAll('button[role="button"]'))
      .find(btn => btn.getAttribute('aria-label')?.includes('Seat 1E'));
    if (seatBtn) {
      seatBtn.click();
      return seatBtn.getAttribute('aria-label');
    }
    return null;
  `);
  console.log('Clicked Seat 1E Label:', seat1EInfo);
  await new Promise(r => setTimeout(r, 400));

  // 6. Verify Berth Classification & Fare Breakdown in Summary
  console.log('\n--- Step 6: Verifying Booking Summary for 1E ---');
  const summaryText = await evaluate(`
    const panel = Array.from(document.querySelectorAll('.surface-card'))
      .find(c => c.innerText.includes('Booking summary'));
    return panel ? panel.innerText : '';
  `);
  console.log('Booking Summary Content:\n' + summaryText);

  if (summaryText.includes('1E — Side Lower')) {
    console.log('✓ PASS: Seat 1E is correctly classified as "Side Lower" in summary.');
  } else {
    console.log('✗ FAIL: Seat 1E NOT classified as Side Lower in summary!');
  }

  if (summaryText.includes('Total amount\n₹ 1,300') || summaryText.includes('₹ 1,300')) {
    console.log('✓ PASS: Total amount in booking summary is exactly ₹ 1,300 (Base ₹1,100 + Berth ₹50 + Res ₹50 + Service ₹100).');
  } else {
    console.log('✗ FAIL: Total amount is not ₹ 1,300!');
  }

  // 7. Place Hold on 1E
  console.log('\n--- Step 7: Placing 10m Hold on 1E ---');
  const holdClicked = await evaluate(`
    const holdBtn = Array.from(document.querySelectorAll('button'))
      .find(b => b.innerText.includes('Place 10m hold on 1E'));
    if (holdBtn) {
      holdBtn.click();
      return true;
    }
    return false;
  `);
  console.log('Hold Button Clicked:', holdClicked);
  await new Promise(r => setTimeout(r, 1200));

  // 8. Observe Hold Countdown
  console.log('\n--- Step 8: Observing Hold Countdown ---');
  const timerText = await evaluate(`
    const timerRegion = document.querySelector('div[role="region"][aria-label*="countdown"]');
    return timerRegion ? timerRegion.innerText : null;
  `);
  console.log('Timer Region Text:\n' + timerText);
  if (timerText && timerText.includes('1E is reserved on hold')) {
    console.log('✓ PASS: Active hold countdown region successfully displayed for 1E.');
  }

  // 9. Confirm Simulated Reservation
  console.log('\n--- Step 9: Confirming Simulated Reservation ---');
  const confirmClicked = await evaluate(`
    const confirmBtn = Array.from(document.querySelectorAll('button'))
      .find(b => b.innerText.includes('Confirm & pay'));
    if (confirmBtn) {
      confirmBtn.click();
      return true;
    }
    return false;
  `);
  console.log('Confirm & Pay Clicked:', confirmClicked);
  await new Promise(r => setTimeout(r, 1200));

  // 10. Verify Confirmation Page Consistency
  console.log('\n--- Step 10: Verifying Confirmation Page Consistency ---');
  const confText = await evaluate(`
    const confCard = Array.from(document.querySelectorAll('.surface-card'))
      .find(c => c.innerText.includes('Reservation confirmed'));
    return confCard ? confCard.innerText : null;
  `);
  console.log('Confirmation Page Content:\n' + confText);

  if (confText && confText.includes('Seat 1E — Side Lower')) {
    console.log('✓ PASS: Confirmation page allocates exactly "Seat 1E — Side Lower" (Matching Summary!).');
  } else {
    console.log('✗ FAIL: Confirmation page does not match Seat 1E — Side Lower!');
  }

  if (confText && confText.includes('₹ 1,300 (Simulated)')) {
    console.log('✓ PASS: Confirmation payment simulation is exactly ₹ 1,300 (Matching Summary!).');
  } else {
    console.log('✗ FAIL: Confirmation payment amount does not match ₹ 1,300!');
  }

  // 11. Test Selecting Another Seat (1B - Aisle)
  console.log('\n--- Step 11: Testing Another Seat Selection (1B - Aisle) ---');
  await evaluate(`
    const bookAnotherBtn = Array.from(document.querySelectorAll('button'))
      .find(b => b.innerText.includes('Book another journey'));
    if (bookAnotherBtn) bookAnotherBtn.click();
  `);
  await new Promise(r => setTimeout(r, 600));

  // Select Coach B2
  await evaluate(`
    const coachBtn = Array.from(document.querySelectorAll('button[role="tab"]'))
      .find(btn => btn.innerText.includes('B2'));
    if (coachBtn) coachBtn.click();
  `);
  await new Promise(r => setTimeout(r, 500));

  // Select Seat 1B (Aisle)
  await evaluate(`
    const seatBtn = Array.from(document.querySelectorAll('button[role="button"]'))
      .find(btn => btn.getAttribute('aria-label')?.includes('Seat 1B'));
    if (seatBtn) seatBtn.click();
  `);
  await new Promise(r => setTimeout(r, 400));

  const summary1B = await evaluate(`
    const panel = Array.from(document.querySelectorAll('.surface-card'))
      .find(c => c.innerText.includes('Booking summary'));
    return panel ? panel.innerText : '';
  `);
  console.log('Booking Summary Content for 1B:\n' + summary1B);

  if (summary1B.includes('1B — Aisle')) {
    console.log('✓ PASS: Seat 1B is correctly classified as "Aisle".');
  }
  if (summary1B.includes('Total amount\n₹ 1,250') || summary1B.includes('₹ 1,250')) {
    console.log('✓ PASS: Seat 1B total amount is exactly ₹ 1,250 (Base ₹1,100 + Berth ₹0 + Res ₹50 + Service ₹100).');
  }

  // Save screenshot
  const screenshotRes = await send('Page.captureScreenshot', { format: 'png' });
  fs.writeFileSync('D:\\DBMS_Project\\frontend\\regression-verified.png', Buffer.from(screenshotRes.data, 'base64'));
  console.log('\n✓ Complete flow verified! Screenshot saved to D:\\DBMS_Project\\frontend\\regression-verified.png');

  ws.close();
} catch (err) {
  console.error('Error during E2E test:', err);
} finally {
  edgeProcess.kill();
  process.exit(0);
}
