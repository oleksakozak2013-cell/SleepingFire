// Phone check for the map: opens site/web/map.html in headless Chrome as a
// 390x844 phone (touch, DPR 2), light and dark theme, and reports:
//   - console errors and page exceptions
//   - horizontal overflow (page wider than the screen)
//   - elements that stick out past the right edge
// Screenshots go to the folder given as the first argument (default: .).
// Usage: node phone_check.js <out_dir> [page]   (page: map.html by default; any other page,
// e.g. about.html or index.html, gets the simple check: errors, overflow, img.fig width;
// 'thin' opens map.html and checks the "barely tested" warning in zone cards in the east).
const { spawn } = require('child_process');
const fs = require('fs');
const path = require('path');

const CHROME = 'C:/Program Files/Google/Chrome/Application/chrome.exe';
const OUT = process.argv[2] || '.';
const PAGE_NAME = process.argv[3] || 'map.html';
const PAGE = 'file:///' + path.resolve(__dirname, 'site/web', PAGE_NAME === 'thin' ? 'map.html' : PAGE_NAME === 'slow' ? (process.argv[4] || 'map.html') : PAGE_NAME).replace(/\\/g, '/');
const PORT = 9333;
const sleep = ms => new Promise(r => setTimeout(r, ms));

// Wait for Chrome's DevTools endpoint. Cold start on Windows can take >10 s,
// so wait up to 30 s; if Chrome exits early, say so with its stderr.
async function connect(chrome, log) {
  for (let i = 0; i < 150; i++) {
    if (chrome.exitCode !== null) throw new Error(`chrome exited (code ${chrome.exitCode}): ${log.join('').slice(-500)}`);
    try {
      const list = await (await fetch(`http://127.0.0.1:${PORT}/json`)).json();
      const tab = list.find(t => t.type === 'page');
      if (tab) return tab.webSocketDebuggerUrl;
    } catch (e) { /* chrome still starting */ }
    await sleep(200);
  }
  throw new Error(`chrome did not start in 30 s on port ${PORT} (busy port or old chrome?): ${log.join('').slice(-500)}`);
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

// Same start for every page: headless Chrome as a 390x844 phone in the given theme,
// collecting console errors and exceptions into `problems`.
async function open(theme, cpu = 1) {
  // Fresh throwaway profile in the system temp folder (never inside site/web,
  // and never one an old Chrome process still holds locked).
  const prof = fs.mkdtempSync(path.join(require('os').tmpdir(), 'sf_phone_' + theme + '_'));
  if (!fs.existsSync(CHROME)) throw new Error('chrome not found: ' + CHROME);
  const chrome = spawn(CHROME, ['--headless=new', '--use-angle=swiftshader', '--enable-unsafe-swiftshader',
    `--remote-debugging-port=${PORT}`, `--user-data-dir=${prof}`, 'about:blank']);
  const log = [];
  chrome.stderr.on('data', d => log.push(String(d)));
  const c = await client(await connect(chrome, log));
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
  if (cpu > 1) await c.send('Emulation.setCPUThrottlingRate', { rate: cpu });
  await c.send('Page.navigate', { url: PAGE });
  return { c, chrome, problems };
}

// Simple check for text pages (about, index): no horizontal scroll, nothing past the right edge,
// every figure (img.fig) fits the screen and has loaded; screenshots of the top and the figures.
async function runPage(theme) {
  const { c, chrome, problems } = await open(theme);
  await sleep(3000);
  const base = PAGE_NAME.replace(/\.html$/, '');
  const r = JSON.parse((await c.send('Runtime.evaluate', { expression: `(() => {
    const W = innerWidth, over = [], figs = [];
    for (const el of document.querySelectorAll('body *')) {
      const r = el.getBoundingClientRect(), s = getComputedStyle(el);
      if (!r.width || s.visibility === 'hidden' || s.display === 'none') continue;
      if (r.right > W + 1) over.push((el.id ? '#' + el.id : el.tagName.toLowerCase() + '.' + [...el.classList].join('.')) + ' right=' + Math.round(r.right));
    }
    for (const img of document.querySelectorAll('img.fig')) {
      const r = img.getBoundingClientRect();
      figs.push({ src: (img.getAttribute('src') || '').slice(0, 40), w: Math.round(r.width), loaded: img.complete && img.naturalWidth > 0, fits: r.left >= 0 && r.right <= W + 1 });
    }
    // Contrast (WCAG, same method as the map legend): every visible text vs the real background
    // behind it (semi-transparent parents blended). Normal text needs >= 4.5:1.
    const rgba = c => { const m = c.match(/[\\d.]+/g) || [0, 0, 0, 0]; return [+m[0], +m[1], +m[2], m[3] === undefined ? 1 : +m[3]] };
    const blend = (top, bot) => [0, 1, 2].map(i => top[i] * top[3] + bot[i] * (1 - top[3])).concat(1);
    const bgOf = el => {
      const layers = [];
      for (let e = el; e; e = e.parentElement) { const b = rgba(getComputedStyle(e).backgroundColor); if (b[3] > 0) { layers.push(b); if (b[3] >= 1) break } }
      let col = matchMedia('(prefers-color-scheme: dark)').matches ? [0, 0, 0, 1] : [255, 255, 255, 1];
      for (const l of layers.reverse()) col = blend(l, col);
      return col;
    };
    const lum = c => { const v = c.slice(0, 3).map(x => { x /= 255; return x <= 0.03928 ? x / 12.92 : ((x + 0.055) / 1.055) ** 2.4 }); return 0.2126 * v[0] + 0.7152 * v[1] + 0.0722 * v[2] };
    const name = el => el.id ? '#' + el.id : el.tagName.toLowerCase() + (el.classList.length ? '.' + [...el.classList].join('.') : '');
    const lowContrast = [], tiny = [];
    for (const el of document.querySelectorAll('body *')) {
      const s = getComputedStyle(el), r = el.getBoundingClientRect();
      if (!r.width || s.display === 'none' || s.visibility === 'hidden') continue;
      if (![...el.childNodes].some(n => n.nodeType === 3 && n.textContent.trim())) continue;
      const bg = bgOf(el), fg = blend(rgba(s.color), bg);
      const L1 = lum(fg), L2 = lum(bg), ratio = (Math.max(L1, L2) + 0.05) / (Math.min(L1, L2) + 0.05);
      if (ratio < 4.5) lowContrast.push(name(el) + ' ' + ratio.toFixed(2) + ' "' + el.textContent.trim().slice(0, 20) + '"');
    }
    // Touch targets >= 44x44: buttons, inputs, selects, and links that stand alone. A link inside a
    // sentence (its parent has other text) is exempt, as in WCAG 2.5.8.
    for (const el of document.querySelectorAll('a, button, input, select, [role=button], [role=tab]')) {
      const r = el.getBoundingClientRect(), s = getComputedStyle(el);
      if (!r.width || s.display === 'none' || s.visibility === 'hidden') continue;
      if (el.tagName === 'INPUT' && el.type === 'hidden') continue;
      if (el.tagName === 'A' && [...el.parentElement.childNodes].some(n => n !== el && n.nodeType === 3 && n.textContent.trim())) continue;
      // a checkbox/radio inside a big label is fine: measure the label
      const lab = (el.type === 'checkbox' || el.type === 'radio') && el.closest('label');
      const rr = lab ? lab.getBoundingClientRect() : r;
      if (rr.width < 44 || rr.height < 44) tiny.push(name(el) + ' "' + (el.textContent || el.value || '').trim().slice(0, 14) + '" ' + Math.round(rr.width) + 'x' + Math.round(rr.height));
    }
    return JSON.stringify({ W, docW: document.documentElement.scrollWidth, over: over.slice(0, 12), figs, lowContrast: lowContrast.slice(0, 20), tiny: tiny.slice(0, 20) });
  })()` })).result.result.value);
  if (r.lowContrast.length) problems.push('contrast < 4.5: ' + r.lowContrast.join(', '));
  if (r.tiny.length) problems.push('touch targets < 44px: ' + r.tiny.join(', '));
  for (const f of r.figs) if (!f.loaded || !f.fits) problems.push('figure ' + f.src + (f.loaded ? '' : ' not loaded') + (f.fits ? '' : ' wider than screen'));
  if (r.docW > r.W) problems.push('horizontal scroll: page ' + r.docW + ' px on ' + r.W + ' px screen');
  if (r.over.length) problems.push('past right edge: ' + r.over.join(', '));
  const snap = async (name, y) => {
    const s = await c.send('Page.captureScreenshot', { format: 'png', captureBeyondViewport: true, clip: { x: 0, y, width: 390, height: 844, scale: 0.5 } });
    fs.writeFileSync(path.join(OUT, `${base}_${theme}_${name}.png`), Buffer.from(s.result.data, 'base64'));
  };
  await snap('top', 0);
  const figY = JSON.parse((await c.send('Runtime.evaluate', { expression: `JSON.stringify([...document.querySelectorAll('img.fig')].map(i => Math.max(0, Math.round(i.getBoundingClientRect().top + scrollY - 60))))` })).result.result.value);
  for (let i = 0; i < figY.length; i++) await snap('fig' + (i + 1), figY[i]);
  c.ws.close(); chrome.kill();
  await sleep(500);
  return { theme, page: PAGE_NAME, ...r, problems };
}

// Contrast helper (WCAG) installed in the page: lists texts under 4.5:1 for a CSS selector.
const CONTRAST_HELPER = `window.__lc = sel => {
  const rgba = c => { const m = c.match(/[\\d.]+/g) || [0, 0, 0, 0]; return [+m[0], +m[1], +m[2], m[3] === undefined ? 1 : +m[3]] };
  const over = (t, b) => [0, 1, 2].map(i => t[i] * t[3] + b[i] * (1 - t[3])).concat(1);
  const bgOf = el => { const L = []; for (let e = el; e; e = e.parentElement) { const b = rgba(getComputedStyle(e).backgroundColor); if (b[3] > 0) { L.push(b); if (b[3] >= 1) break } }
    let col = matchMedia('(prefers-color-scheme: dark)').matches ? [0, 0, 0, 1] : [255, 255, 255, 1]; for (const l of L.reverse()) col = over(l, col); return col };
  const lum = c => { const v = c.slice(0, 3).map(x => { x /= 255; return x <= 0.03928 ? x / 12.92 : ((x + 0.055) / 1.055) ** 2.4 }); return 0.2126 * v[0] + 0.7152 * v[1] + 0.0722 * v[2] };
  const out = [];
  for (const el of document.querySelectorAll(sel)) {
    const s = getComputedStyle(el), r = el.getBoundingClientRect();
    if (!r.width || s.display === 'none' || s.visibility === 'hidden') continue;
    if (![...el.childNodes].some(n => n.nodeType === 3 && n.textContent.trim())) continue;
    const bg = bgOf(el), fg = over(rgba(s.color), bg), A = lum(fg), B = lum(bg), k = (Math.max(A, B) + 0.05) / (Math.min(A, B) + 0.05);
    if (k < 4.5) out.push((el.id || el.tagName.toLowerCase() + (el.className ? '.' + el.className : '')) + ' ' + k.toFixed(2) + ' "' + el.textContent.trim().slice(0, 20) + '" ' + s.color + ' on ' + s.backgroundColor);
  }
  return JSON.stringify(out);
}`;

// Every visible touch target (button, input, link standing alone) must be >= 44x44, as in runPage.
const TOUCH_SCAN = `(() => {
  const tiny = [];
  const name = el => el.id ? '#' + el.id : el.tagName.toLowerCase() + (el.classList.length ? '.' + [...el.classList].join('.') : '');
  for (const el of document.querySelectorAll('a, button, input, select, [role=button], [role=tab]')) {
    const r = el.getBoundingClientRect(), s = getComputedStyle(el);
    if (!r.width || s.display === 'none' || s.visibility === 'hidden') continue;
    if (el.tagName === 'INPUT' && el.type === 'hidden') continue;
    if (el.tagName === 'A' && [...el.parentElement.childNodes].some(n => n !== el && n.nodeType === 3 && n.textContent.trim())) continue;
    if (r.bottom < 0 || r.top > innerHeight || r.right < 0 || r.left > innerWidth) continue;
    const lab = (el.type === 'checkbox' || el.type === 'radio') && el.closest('label');
    const rr = lab ? lab.getBoundingClientRect() : r;
    if (rr.width < 44 || rr.height < 44) tiny.push(name(el) + ' ' + Math.round(rr.width) + 'x' + Math.round(rr.height));
  }
  return JSON.stringify(tiny);
})()`;

async function run(theme) {
  const { c, chrome, problems } = await open(theme);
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
  // Intro card is open now: its buttons (white on orange "next") are measured here.
  await c.send('Runtime.evaluate', { expression: CONTRAST_HELPER });
  const introLow = JSON.parse((await c.send('Runtime.evaluate', { expression: `__lc('.ia button')` })).result.result.value);
  const introTiny = JSON.parse((await c.send('Runtime.evaluate', { expression: TOUCH_SCAN })).result.result.value);
  await c.send('Runtime.evaluate', { expression: `[...document.querySelectorAll('button,a')].find(b => /^(skip|пропустити)$/i.test(b.textContent.trim()))?.click()` });
  await sleep(2500);
  await shot('map');
  const m2 = JSON.parse((await c.send('Runtime.evaluate', { expression: measure })).result.result.value);
  // Legend and buttons: every visible text in the legend must be >= 12 px and not cut off;
  // every button a thumb uses (legend, layers, storm/live, layer panel) must be >= 44 px tall and wide.
  const legend = `(() => {
    const small = [], tiny = [], cut = [];
    const leg = document.getElementById('leg');
    const wasMin = leg.classList.contains('min');
    if (wasMin) document.getElementById('legx').click(); // measure the open legend
    for (const el of [leg, ...leg.querySelectorAll('*')]) {
      const s = getComputedStyle(el), r = el.getBoundingClientRect();
      if (!r.width || s.display === 'none') continue;
      const own = [...el.childNodes].some(n => n.nodeType === 3 && n.textContent.trim());
      if (own && parseFloat(s.fontSize) < 12) small.push((el.id || el.tagName.toLowerCase()) + ' ' + s.fontSize + ' "' + el.textContent.trim().slice(0, 20) + '"');
      if (own && el.scrollWidth > el.clientWidth + 1 && s.overflow !== 'visible') cut.push(el.id || el.tagName);
    }
    const lr = leg.getBoundingClientRect();
    if (lr.right > innerWidth || lr.bottom > innerHeight || lr.left < 0) cut.push('#leg off screen');
    for (const b of document.querySelectorAll('#leg button, #lyb, #tpb, #ds button, #lypx')) {
      const r = b.getBoundingClientRect();
      if (r.width && (r.width < 44 || r.height < 44)) tiny.push((b.id || b.textContent.trim().slice(0, 10)) + ' ' + Math.round(r.width) + 'x' + Math.round(r.height));
    }
    // Contrast (WCAG): text colour against the real background behind it, found by walking up
    // the parents and blending semi-transparent layers. Normal text needs >= 4.5:1.
    const rgba = c => { const m = c.match(/[\\d.]+/g) || [0, 0, 0, 0]; return [+m[0], +m[1], +m[2], m[3] === undefined ? 1 : +m[3]] };
    const over = (top, bot) => [0, 1, 2].map(i => top[i] * top[3] + bot[i] * (1 - top[3])).concat(1);
    const bgOf = el => {
      const layers = [];
      for (let e = el; e; e = e.parentElement) { const b = rgba(getComputedStyle(e).backgroundColor); if (b[3] > 0) { layers.push(b); if (b[3] >= 1) break } }
      let col = matchMedia('(prefers-color-scheme: dark)').matches ? [0, 0, 0, 1] : [255, 255, 255, 1];
      for (const l of layers.reverse()) col = over(l, col);
      return col;
    };
    const lum = c => { const v = c.slice(0, 3).map(x => { x /= 255; return x <= 0.03928 ? x / 12.92 : ((x + 0.055) / 1.055) ** 2.4 }); return 0.2126 * v[0] + 0.7152 * v[1] + 0.0722 * v[2] };
    const lowContrast = [];
    for (const el of [leg, ...leg.querySelectorAll('*'), ...document.querySelectorAll('#lyb, #tpb, #ds button')]) {
      const s = getComputedStyle(el), r = el.getBoundingClientRect();
      if (!r.width || s.display === 'none' || s.visibility === 'hidden') continue;
      if (![...el.childNodes].some(n => n.nodeType === 3 && n.textContent.trim())) continue;
      const bg = bgOf(el), fg = over(rgba(s.color), bg);
      const L1 = lum(fg), L2 = lum(bg), ratio = (Math.max(L1, L2) + 0.05) / (Math.min(L1, L2) + 0.05);
      if (ratio < 4.5) lowContrast.push((el.id || el.tagName.toLowerCase()) + ' ' + ratio.toFixed(2) + ' "' + el.textContent.trim().slice(0, 20) + '"');
    }
    const legs = document.getElementById('legs');
    return JSON.stringify({ wasMin, small, cut, tiny, lowContrast, legsFont: legs && getComputedStyle(legs).fontSize, legsText: legs && legs.textContent.slice(0, 60),
      legRect: [Math.round(lr.left), Math.round(lr.top), Math.round(lr.right), Math.round(lr.bottom)] });
  })()`;
  m2.legend = JSON.parse((await c.send('Runtime.evaluate', { expression: legend })).result.result.value);
  // Map controls: time player (shown for the measure), search bar and list rows.
  m2.controlsLow = JSON.parse((await c.send('Runtime.evaluate', { expression: `(() => {
    const tp = document.getElementById('tp'), had = tp && tp.classList.contains('on');
    if (tp) tp.classList.add('on');
    const r = __lc('#tp button, #tp span, #srch button, .row .m');
    window.__tt = ${TOUCH_SCAN};
    if (tp && !had) tp.classList.remove('on');
    return r;
  })()` })).result.result.value);
  m2.controlsTiny = JSON.parse((await c.send('Runtime.evaluate', { expression: 'window.__tt' })).result.result.value);
  {
    const lr = m2.legend.legRect;
    const r = await c.send('Page.captureScreenshot', { format: 'png', clip: { x: 0, y: Math.max(0, lr[1] - 70), width: 390, height: 844 - Math.max(0, lr[1] - 70), scale: 1 } });
    fs.writeFileSync(path.join(OUT, `map_${theme}_legend.png`), Buffer.from(r.result.data, 'base64'));
  }
  // Layer panel: open it, every row and the close button must be >= 44 px; it must stay on screen
  // and not cover the legend.
  m2.layers = JSON.parse((await c.send('Runtime.evaluate', { expression: `(() => {
    document.getElementById('lyb').click();
    const p = document.getElementById('lyp'), pr = p.getBoundingClientRect(), tiny = [];
    for (const el of [...p.querySelectorAll('label'), document.getElementById('lypx')]) {
      const r = el.getBoundingClientRect();
      if (r.width && r.height < 44 || (el.id === 'lypx' && r.width < 44)) tiny.push((el.id || el.textContent.trim().slice(0, 14)) + ' ' + Math.round(r.width) + 'x' + Math.round(r.height));
    }
    const lr = document.getElementById('leg').getBoundingClientRect();
    const off = pr.left < 0 || pr.right > innerWidth || pr.bottom > innerHeight;
    const coversLegend = pr.bottom > lr.top && pr.top < lr.bottom && pr.right > lr.left && pr.left < lr.right;
    const rows = [...p.querySelectorAll('label')].filter(l => l.getBoundingClientRect().width).length;
    return JSON.stringify({ shown: getComputedStyle(p).display !== 'none', rows, tiny, off, coversLegend });
  })()` })).result.result.value);
  await shot('layers');
  await c.send('Runtime.evaluate', { expression: `document.getElementById('lypx').click()` });
  await sleep(300);
  // Tap a zone (storm view) and look at its card; then switch to Live and tap there too.
  const tap = async (x, y) => {
    await c.send('Input.dispatchTouchEvent', { type: 'touchStart', touchPoints: [{ x, y }] });
    await c.send('Input.dispatchTouchEvent', { type: 'touchEnd', touchPoints: [] });
    await sleep(1500);
  };
  await tap(150, 350);
  await shot('zone_card');
  m2.sheetX = (await c.send('Runtime.evaluate', { expression: `(() => { const b = document.querySelector('#sheet .x'); if (!b) return 'no #sheet .x'; const r = b.getBoundingClientRect(); return r.width ? Math.round(r.width) + 'x' + Math.round(r.height) : 'sheet hidden' })()` })).result.result.value;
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
  // One list a reviewer reads first: every touch target under 44x44 and every low-contrast text.
  const sx = /^(\d+)x(\d+)$/.exec(m2.sheetX || '');
  const tooSmall = [...new Set([...introTiny.map(t => 'intro ' + t), ...m2.controlsTiny, ...m2.legend.tiny, ...m2.layers.tiny,
    ...(sx && (+sx[1] < 44 || +sx[2] < 44) ? ['#sheet .x ' + m2.sheetX] : [])])];
  const lowContrast = [...m2.legend.lowContrast, ...introLow, ...m2.controlsLow];
  if (tooSmall.length) problems.push('touch targets < 44px: ' + tooSmall.join(', '));
  if (lowContrast.length) problems.push('contrast < 4.5: ' + lowContrast.join(', '));
  return { theme, tooSmall, lowContrast, withCard: m1, map: m2, problems };
}

// Warning check: the data has no zones in eastern US / eastern Canada (the regions with too few
// sleeping fires), so we copy a real demo zone, move its peak there and open its card. The card
// must show the "barely tested" warning (class .exp) in en and uk, fully inside the 390 px screen.
async function runThin(theme) {
  const { c, chrome, problems } = await open(theme);
  await sleep(6000);
  await c.send('Runtime.evaluate', { expression: `[...document.querySelectorAll('button,a')].find(b => /^(skip|пропустити)$/i.test(b.textContent.trim()))?.click()` });
  await sleep(500);
  const out = [];
  for (const [name, la, lo] of [['east_us', 38.5, -80.5], ['canada_east', 50.0, -75.0], ['west_us', 40.0, -120.0]]) {
    for (const lang of ['en', 'uk']) {
      const r = JSON.parse((await c.send('Runtime.evaluate', { expression: `(() => {
        ST.lang = '${lang}'; applyT();
        const z = JSON.parse(JSON.stringify(DATA[cur].zones.features[0]));
        z.properties.peak = [${la}, ${lo}];
        // "why the risk is here" line (predict.why): live zones may not have it yet, so force two pushes
        if (!(z.properties.why || []).length) z.properties.why = ['vpd_after:hi', 'dry_days:hi'];
        zoneCard(z, { lat: ${la}, lng: ${lo} });
        const s = document.getElementById('sheet'), sr = s.getBoundingClientRect();
        const wy = s.querySelector('.why'), wyR = wy ? wy.getBoundingClientRect() : null;
        const w = [...s.querySelectorAll('.exp')].map(e => ({ t: e.textContent.trim(), r: e.getBoundingClientRect() }))
          .filter(e => /barely|майже не перевірена|not proven|не доведено/i.test(e.t));
        const wide = [...s.querySelectorAll('*')].filter(e => { const r = e.getBoundingClientRect(); return r.width && r.right > innerWidth + 1 }).length;
        return JSON.stringify({ shown: getComputedStyle(s).display !== 'none', warn: w.map(e => e.t),
          warnBox: w.map(e => [Math.round(e.r.left), Math.round(e.r.right), Math.round(e.r.top), Math.round(e.r.height)]),
          sheet: [Math.round(sr.left), Math.round(sr.right)], wide, docW: document.documentElement.scrollWidth,
          why: wy ? wy.textContent.trim() : null, whyBox: wyR ? [Math.round(wyR.left), Math.round(wyR.right)] : null });
      })()` })).result.result.value);
      r.where = name; r.lang = lang;
      r.ok = name === 'west_us' ? r.warn.length === 0 : (r.warn.length === 1 && r.warnBox[0][0] >= 0 && r.warnBox[0][1] <= 390 && r.wide === 0 && r.docW <= 390);
      if (!r.ok) problems.push('thin card ' + name + ' ' + lang);
      if (!r.why || /w_/.test(r.why) || r.whyBox[0] < 0 || r.whyBox[1] > 390) problems.push('why line ' + name + ' ' + lang + ': ' + r.why);
      out.push(r);
      if (lang === 'en') {
        const sh = await c.send('Page.captureScreenshot', { format: 'png', clip: { x: 0, y: 0, width: 390, height: 844, scale: 0.5 } });
        fs.writeFileSync(path.join(OUT, `thin_${name}_${theme}.png`), Buffer.from(sh.result.data, 'base64'));
      }
    }
  }
  c.ws.close(); chrome.kill();
  await sleep(500);
  return { theme, cards: out, problems };
}

// Weak phone: CPU slowed x4, light theme. Time from navigation to the first drawn map
// (MapLibre style and sources loaded) and the map.html file size.
// Budget: first view <= 3 s, file <= 5 MB.
async function runSlow() {
  const { c, chrome, problems } = await open('light', 4);
  const t0 = Date.now();
  let firstView = null, dcl = null, ml = null;
  while (Date.now() - t0 < 30000) {
    await sleep(100);
    const v = (await c.send('Runtime.evaluate', { expression: `(() => {
      const nav = performance.getEntriesByType('navigation')[0];
      const ready = typeof map !== 'undefined' && map.loaded() && map.isStyleLoaded();
      const ml = performance.getEntriesByType('resource').find(e => /maplibre-gl.js/.test(e.name));
      return JSON.stringify({ dcl: nav && nav.domContentLoadedEventEnd ? Math.round(nav.domContentLoadedEventEnd) : null, ml: ml ? Math.round(ml.responseEnd) : null, ready, now: Math.round(performance.now()) })
    })()` })).result.result.value;
    if (!v) continue;
    const r = JSON.parse(v);
    if (r.dcl) dcl = r.dcl;
    if (r.ml) ml = r.ml;
    if (r.ready && r.dcl) { firstView = r.now; break }
  }
  const sizeMB = +(fs.statSync(path.resolve(__dirname, 'site/web', process.argv[4] || 'map.html')).size / 1048576).toFixed(2);
  c.ws.close(); chrome.kill();
  await sleep(500);
  if (firstView === null) problems.push('map not drawn within 30 s at CPU x4');
  else if (firstView > 3000) problems.push('first view ' + firstView + ' ms > 3000 ms at CPU x4');
  if (sizeMB > 5) problems.push('map.html ' + sizeMB + ' MB > 5 MB');
  return { cpu: 4, sizeMB, maplibreLoadedMs: ml, domContentLoadedMs: dcl, firstViewMs: firstView, problems };
}

(async () => {
  if (PAGE_NAME === 'slow') { console.log(JSON.stringify(await runSlow(), null, 1)); return }
  const check = PAGE_NAME === 'map.html' ? run : PAGE_NAME === 'thin' ? runThin : runPage;
  for (const t of ['light', 'dark']) console.log(JSON.stringify(await check(t), null, 1));
})();
