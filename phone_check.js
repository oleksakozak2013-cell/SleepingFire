// Phone check for the map: opens site/web/map.html in headless Chrome as a
// 390x844 phone (touch, DPR 2), light and dark theme, and reports:
//   - console errors and page exceptions
//   - horizontal overflow (page wider than the screen)
//   - elements that stick out past the right edge
// Screenshots go to the folder given as the first argument (default: .).
// Usage: node phone_check.js <out_dir>
const { spawn } = require('child_process');
const fs = require('fs');
const path = require('path');

const CHROME = 'C:/Program Files/Google/Chrome/Application/chrome.exe';
const OUT = process.argv[2] || '.';
const PAGE = 'file:///' + path.resolve(__dirname, 'site/web/map.html').replace(/\\/g, '/');
const PORT = 9333;
const sleep = ms => new Promise(r => setTimeout(r, ms));

async function connect() {
  for (let i = 0; i < 50; i++) {
    try {
      const list = await (await fetch(`http://127.0.0.1:${PORT}/json`)).json();
      const tab = list.find(t => t.type === 'page');
      if (tab) return tab.webSocketDebuggerUrl;
    } catch (e) { /* chrome still starting */ }
    await sleep(200);
  }
  throw new Error('chrome did not start');
}

function client(url) {
  const ws = new WebSocket(url);
  let id = 0;
  const waits = new Map();
  const handlers = [];
  ws.onmessage = m => {
    const msg = JSON.parse(m.data);
    if (msg.id && waits.has(msg.id)) { waits.get(msg.id)(msg); waits.delete(msg.id); }
    else handlers.forEach(h => h(msg));
  };
  const send = (method, params = {}) => new Promise(r => {
    const n = ++id; waits.set(n, r); ws.send(JSON.stringify({ id: n, method, params }));
  });
  return new Promise(r => { ws.onopen = () => r({ send, on: h => handlers.push(h), ws }); });
}

async function run(theme) {
  const prof = path.join(OUT, 'prof_' + theme);
  const chrome = spawn(CHROME, ['--headless=new', '--use-angle=swiftshader', '--enable-unsafe-swiftshader',
    `--remote-debugging-port=${PORT}`, `--user-data-dir=${prof}`, 'about:blank']);
  const c = await client(await connect());
  const problems = [];
  c.on(m => {
    if (m.method === 'Runtime.exceptionThrown') problems.push('exception: ' + (m.params.exceptionDetails.exception?.description || m.params.exceptionDetails.text).slice(0, 200));
    if (m.method === 'Runtime.consoleAPICalled' && m.params.type === 'error') problems.push('console.error: ' + m.params.args.map(a => a.value ?? a.description).join(' ').slice(0, 200));
    if (m.method === 'Log.entryAdded' && m.params.entry.level === 'error') problems.push('log: ' + m.params.entry.text.slice(0, 200) + ' ' + (m.params.entry.url || ''));
  });
  await c.send('Runtime.enable'); await c.send('Log.enable'); await c.send('Page.enable');
  await c.send('Emulation.setDeviceMetricsOverride', { width: 390, height: 844, deviceScaleFactor: 2, mobile: true });
  await c.send('Emulation.setTouchEmulationEnabled', { enabled: true, maxTouchPoints: 5 });
  await c.send('Emulation.setEmulatedMedia', { features: [{ name: 'prefers-color-scheme', value: theme }] });
  await c.send('Page.navigate', { url: PAGE });
  await sleep(9000);
  const shot = async name => {
    // Saved at 390 px wide (scale 0.5), small enough to look at quickly.
    const r = await c.send('Page.captureScreenshot', { format: 'png', clip: { x: 0, y: 0, width: 390, height: 844, scale: 0.5 } });
    fs.writeFileSync(path.join(OUT, `map_${theme}_${name}.png`), Buffer.from(r.result.data, 'base64'));
  };
  await shot('first');
  // Measure overflow with the onboarding card open, then close it and measure the map itself.
  const measure = `(() => {
    const W = innerWidth, out = [];
    for (const el of document.querySelectorAll('body *')) {
      const r = el.getBoundingClientRect(), s = getComputedStyle(el);
      if (!r.width || s.visibility === 'hidden' || s.display === 'none') continue;
      if (el.closest('.maplibregl-canvas-container, canvas')) continue;
      if (r.right > W + 1 && r.left < W) out.push((el.id ? '#' + el.id : el.tagName.toLowerCase() + '.' + [...el.classList].join('.')) + ' right=' + Math.round(r.right));
    }
    return JSON.stringify({ W, docW: document.documentElement.scrollWidth, over: out.slice(0, 12) });
  })()`;
  const m1 = JSON.parse((await c.send('Runtime.evaluate', { expression: measure })).result.result.value);
  await c.send('Runtime.evaluate', { expression: `[...document.querySelectorAll('button,a')].find(b => /^(skip|пропустити)$/i.test(b.textContent.trim()))?.click()` });
  await sleep(2500);
  await shot('map');
  const m2 = JSON.parse((await c.send('Runtime.evaluate', { expression: measure })).result.result.value);
  // Tap a zone (storm view) and look at its card; then switch to Live and tap there too.
  const tap = async (x, y) => {
    await c.send('Input.dispatchTouchEvent', { type: 'touchStart', touchPoints: [{ x, y }] });
    await c.send('Input.dispatchTouchEvent', { type: 'touchEnd', touchPoints: [] });
    await sleep(1500);
  };
  await tap(150, 350);
  await shot('zone_card');
  m2.cardOverflow = JSON.parse((await c.send('Runtime.evaluate', { expression: measure })).result.result.value).over;
  await c.send('Runtime.evaluate', { expression: `[...document.querySelectorAll('button,a,[role=tab]')].find(b => /^live/i.test(b.textContent.trim()))?.click()` });
  await sleep(4000);
  await shot('live');
  m2.liveOverflow = JSON.parse((await c.send('Runtime.evaluate', { expression: measure })).result.result.value).over;
  // Two-finger pinch zoom in the middle of the map, then look for gaps while tiles load.
  await c.send('Input.synthesizePinchGesture', { x: 195, y: 450, scaleFactor: 3, relativeSpeed: 400, gestureSourceType: 'touch' });
  await sleep(300);
  await shot('pinch_early');
  await sleep(4000);
  await shot('pinch');
  m2.zoomAfterPinch = (await c.send('Runtime.evaluate', { expression: `(() => { const m = window.map || window.M || window._map; return m && m.getZoom ? m.getZoom().toFixed(2) : 'map object not global' })()` })).result.result.value;
  c.ws.close(); chrome.kill();
  await sleep(500);
  return { theme, withCard: m1, map: m2, problems };
}

(async () => {
  for (const t of ['light', 'dark']) console.log(JSON.stringify(await run(t), null, 1));
})();
