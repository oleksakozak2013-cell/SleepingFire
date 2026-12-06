"""Phone test: every website page fits a 375 px phone screen, with readable text.

Input:  frontend/dist/*.html (built by `python -m sleeping_fire site`), Google Chrome
Output: "OK ..." per page, or one line per problem; exit code 1 on a problem.
        Skipped (exit code 0, "SKIP ...") when Chrome is not installed.
Run:    python backend/tests/test_phone_layout.py

How: headless Chrome opens a small wrapper page with an <iframe> 375 px wide (an iPhone
SE / mini screen) around each page, waits for the page's scripts, then measures inside
the iframe and writes the result into the wrapper, which Chrome prints (--dump-dom).
Checks for each page:
  1) the page is not wider than the screen (no sideways scrolling);
  2) no visible element sticks out past the right edge (elements inside a box that
     scrolls or clips sideways on purpose, like a wide table, are allowed);
  3) no visible text smaller than 14 px (MIN_PX);
  4) map.html only: the probe opens three cards into #sheet, which is hidden at load, one
     after another — the first risk zone (showZone), a map spot inside that zone (spotCard)
     and the first fire of any dataset that has one (CCARD / ACARD) — and measures each: its text >= 14 px and its
     buttons and action links >= 44 px tall and wide (MIN_TAP), so a rule-order slip in
     map.css cannot hide.
  5) map.html only: the probe also taps the map like a finger (mousedown/mouseup/click on
     the map canvas) inside the first risk zone it can see, and checks that this one tap
     opens the card (when headless Chrome does not draw the map, the click goes through
     the map's own click handler with the zone under the finger); every card must fit the screen: its box inside 0..375 px and no
     sideways scrolling inside it.
  6) map.html only, at load: the zone legend (#leg) and the storm player (#tp) stay on the
     screen, do not cover each other or the other map buttons (#ds, #srch, #lyb, #tpb), and
     together hide at most MAX_COVER of the map, so the map itself stays visible (SVIT-36).
  7) map.html only: everything above is measured twice — upright (375 x 812) and with the
     phone turned sideways (812 x 375, LANDSCAPE), and every card must fit the screen
     height too, so the map stays usable in both orientations (SVIT-37).
  8) index.html only (SVIT-45): the first screen shows the "open the map" button whole
     (no scrolling needed to start), every .btn link is >= 44 px tall and wide, and the
     three hero counters (.ctr) stay on the screen without covering each other.
  9) map.html only (SVIT-59): the zone card is opened on a zone that has elev_band, and its
     text must contain that band's eb0/eb1/eb2 words from texts.py (English or Ukrainian),
     so the "lowlands / middle / highlands of its region" line cannot vanish silently.
 10) map.html in BOTH languages (SVIT-61): English texts are longer, so the map is measured
     once per language in LANGS (portrait and landscape). The language is chosen the way
     settings.html does it: sf_settings {lang} in localStorage before the page loads; the
     probe reads <html lang> back, so a switch that silently failed is a FAIL too.
 12) every page (SVIT-95): every button, a.btn, nav link (a.l), input and select — a checkbox
     through its <label> — is >= 44 px tall and wide; links inside running text are not counted.
 11) map.html only (SVIT-71): the visible text of the legend (#leg), the storm player (#tp,
     after one play + stop), the dataset note (#notem) and every card in #sheet must not
     contain raw code (RAW_MARKS: "<svg", "&lt;", "${", a broken "FE0E" escape...).
"""
import ast
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from sleeping_fire import paths

if hasattr(sys.stdout, "reconfigure"):  # Windows console: print UTF-8 without env vars
    sys.stdout.reconfigure(encoding="utf-8")

WIDTH = 375
HEIGHT = 812
LANDSCAPE = (812, 375)  # the same phone turned sideways: map.html is measured this way too
MIN_PX = 14
MIN_TAP = 44
LANGS = ["en", "uk"]  # map.html is measured in each language (settings.html switch)
MAX_COVER = 0.30  # share of the phone screen the legend + storm player may cover
PAGES = ["index.html", "map.html", "about.html", "settings.html"]
CHROME_PLACES = [r"C:\Program Files\Google\Chrome\Application\chrome.exe",
                 r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
                 "/usr/bin/google-chrome", "/usr/bin/chromium",
                 "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"]

# Runs in the wrapper page: measures the page inside the iframe after it has settled.
PROBE_JS = """
const W = %d, MIN = %d, TAP = %d, COVER = %s;
function clipsSideways(el) {
  for (let p = el.parentElement; p; p = p.parentElement) {
    const o = getComputedStyle(p).overflowX;
    if (o === 'auto' || o === 'scroll' || o === 'hidden' || o === 'clip') return true;
  }
  return false;
}
function shown(el, s) {
  const r = el.getBoundingClientRect();
  return r.width > 0 && r.height > 0 && s.visibility !== 'hidden' && s.display !== 'none' && +s.opacity !== 0;
}
function name(el) {
  return el.tagName.toLowerCase() + (el.id ? '#' + el.id : '') +
         (el.className && typeof el.className === 'string' ? '.' + el.className.trim().split(/\\s+/)[0] : '');
}
function measure(doc, root) {
  const over = [], tiny = [];
  for (const el of (root || doc.body).querySelectorAll('*')) {
    const s = getComputedStyle(el);
    if (!shown(el, s)) continue;
    const r = el.getBoundingClientRect();
    if (r.right > W + 1 && !clipsSideways(el)) over.push(name(el) + ' right=' + Math.round(r.right));
    const own = [...el.childNodes].some(n => n.nodeType === 3 && n.textContent.trim());
    // SVG text is sized in picture units: multiply by the picture's on-screen scale.
    const svg = el.closest('svg'), m = svg && svg.getScreenCTM ? svg.getScreenCTM() : null;
    const px = parseFloat(s.fontSize) * (m ? Math.hypot(m.a, m.b) : 1);
    if (own && px < MIN - 0.5)
      tiny.push(name(el) + ' ' + px.toFixed(1) + 'px "' + el.textContent.trim().slice(0, 30) + '"');
  }
  return {docW: doc.documentElement.scrollWidth, over: over.slice(0, 8), tiny: tiny.slice(0, 8),
          tinyCount: tiny.length, small: taps(doc, root)};
}
// SVIT-95: every control a finger presses is >= TAP px both ways. Links inside running
// text are not controls; a checkbox or radio is pressed through its <label> when it has one.
const TAPS = 'button, a.btn, a.l, input, select';
function taps(doc, root) {
  const small = [], seen = new Set();
  for (const el of (root || doc.body).querySelectorAll(TAPS)) {
    if (el.type === 'hidden') continue;
    const t = (el.type === 'checkbox' || el.type === 'radio') && el.closest('label') || el;
    if (seen.has(t)) continue; seen.add(t);
    if (!shown(t, getComputedStyle(t))) continue;
    const b = t.getBoundingClientRect();
    if (b.height < TAP - 0.5 || b.width < TAP - 0.5)
      small.push(name(t) + ' "' + (t.textContent || t.name || '').trim().slice(0, 20) + '" ' + Math.round(b.width) + 'x' + Math.round(b.height));
  }
  return small;
}
// Map page: the cards the probe opens, in order. Each returns a label, or null when the
// data has nothing to open. All run in the map page's global scope (DATA, cur, CCARD ...).
const CARDS = {
  tap: `(async () => {
    const f = DATA[cur].zones && DATA[cur].zones.features; if (!f || !f.length) return null;
    const pts = []; (function walk(c) { if (typeof c[0] === 'number') pts.push(c); else c.forEach(walk); })(f[0].geometry.coordinates);
    const xs = pts.map(q => q[0]), ys = pts.map(q => q[1]);
    map.fitBounds([[Math.min(...xs), Math.min(...ys)], [Math.max(...xs), Math.max(...ys)]], {padding: 60, animate: false});
    await new Promise(r => { map.once('idle', r); setTimeout(r, 2000); });
    const cv = map.getCanvas(), R = cv.getBoundingClientRect();
    document.getElementById('sheet').style.display = 'none';
    if (!map.isSourceLoaded('zones')) {
      // Headless Chrome under virtual time never lets MapLibre's worker draw the GeoJSON,
      // so nothing can be hit. Send the same click through the map's own click handler
      // with the zone as the thing under the finger: the tap -> zoneCard wiring is tested.
      const zi = ZF.indexOf(f[0]) >= 0 ? ZF.indexOf(f[0]) : 0, q = map.queryRenderedFeatures;
      map.queryRenderedFeatures = (pt, o) => o && o.layers && o.layers[0] === 'zones-f' ? [{properties: {zi: zi}}] : [];
      const c = map.getCenter();
      try { map.fire('click', {point: {x: R.width / 2, y: R.height / 2}, lngLat: c, originalEvent: new MouseEvent('click')}); }
      finally { map.queryRenderedFeatures = q; }
      return 'tap via map click handler (map not drawn in headless)';
    }
    for (let y = 80; y < R.height - 80; y += 12) for (let x = 12; x < R.width - 12; x += 12) {
      if (!map.queryRenderedFeatures([x, y], {layers: ['zones-f']}).length) continue;
      if (map.queryRenderedFeatures([[x - 9, y - 9], [x + 9, y + 9]], {layers: CL}).length) continue;
      const o = {bubbles: true, cancelable: true, clientX: R.left + x, clientY: R.top + y, button: 0};
      cv.dispatchEvent(new MouseEvent('mousedown', o)); cv.dispatchEvent(new MouseEvent('mouseup', o));
      cv.dispatchEvent(new MouseEvent('click', o));
      return 'tap ' + x + ',' + y; }
    return null; })()`,
  zone: `(() => { for (const k of Object.keys(DATA)) {
    const f = DATA[k].zones && DATA[k].zones.features;
    if (f && f.length) { if (k !== cur) { cur = k; build(); }
      const g = f.find(z => z.properties && z.properties.elev_band != null) || f[0];
      window.__eb = g.properties ? g.properties.elev_band : null; showZone(g); return k; } }
    return null; })()`,
  spot: `(() => { const f = DATA[cur].zones && DATA[cur].zones.features; if (!f || !f.length) return null;
    let c = f[0].geometry.coordinates; while (Array.isArray(c[0])) c = c[0];
    spotCard({lat: c[1], lng: c[0]}); return 'spot'; })()`,
  fire: `(() => { for (const k of Object.keys(DATA)) {
    if (!(DATA[k].caught || []).length && !(DATA[k].active || []).length) continue;
    if (k !== cur) { cur = k; build(); }
    const f = CCARD.length ? CCARD : ACARD; if (f.length) { f[0](); return k; } }
    return null; })()`,
};
function measureSheet(doc) {
  const s = doc.getElementById('sheet');
  if (!s || getComputedStyle(s).display === 'none') return {error: 'card #sheet did not open'};
  const r = measure(doc, s), small = [];
  for (const el of s.querySelectorAll('button, .acts a')) {
    const b = el.getBoundingClientRect();
    if (b.width && (b.height < TAP - 0.5 || b.width < TAP - 0.5))
      small.push(name(el) + ' ' + Math.round(b.width) + 'x' + Math.round(b.height));
  }
  const b = s.getBoundingClientRect(), wide = [];
  if (b.left < -1 || b.right > W + 1) wide.push('card box ' + Math.round(b.left) + '..' + Math.round(b.right) + ' px');
  const SH = doc.documentElement.clientHeight;
  if (b.top < -1 || b.bottom > SH + 1) wide.push('card box ' + Math.round(b.top) + '..' + Math.round(b.bottom) + ' px tall on a ' + SH + ' px screen');
  if (s.scrollWidth > s.clientWidth + 1) wide.push('scrolls sideways inside: ' + s.scrollWidth + ' > ' + s.clientWidth + ' px');
  return {tiny: r.tiny, tinyCount: r.tinyCount, small: small.slice(0, 8), smallCount: small.length, wide: wide};
}
// Map page at load: legend and storm player must not hide the map or the other buttons.
function controls(doc) {
  const box = id => { const el = doc.getElementById(id); if (!el) return null;
    const s = getComputedStyle(el); if (!shown(el, s)) return null; return el.getBoundingClientRect(); };
  const H = doc.documentElement.clientHeight, bad = [];
  const mine = {leg: box('leg'), tp: box('tp')};
  const others = {ds: box('ds'), srch: box('srch'), lyb: box('lyb'), tpb: box('tpb')};
  const cut = (a, b) => Math.max(0, Math.min(a.right, b.right) - Math.max(a.left, b.left)) *
                        Math.max(0, Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top));
  let area = 0;
  for (const [k, r] of Object.entries(mine)) {
    if (!r) { bad.push('#' + k + ' not shown at load'); continue; }
    if (r.left < -1 || r.right > W + 1 || r.top < -1 || r.bottom > H + 1)
      bad.push('#' + k + ' off screen ' + Math.round(r.left) + ',' + Math.round(r.top) + '..' + Math.round(r.right) + ',' + Math.round(r.bottom));
    area += r.width * r.height;
    for (const [o, q] of Object.entries(others))
      if (q && cut(r, q) > 4) bad.push('#' + k + ' covers #' + o + ' (' + Math.round(cut(r, q)) + ' px2)');
  }
  if (mine.leg && mine.tp) { const c = cut(mine.leg, mine.tp); area -= c;
    if (c > 4) bad.push('#leg and #tp cover each other (' + Math.round(c) + ' px2)'); }
  // SVIT-39: the live flash count (#note, or its one-line copy #notem when sideways) must be readable.
  const txt = id => { const el = doc.getElementById(id); return el && shown(el, getComputedStyle(el)) &&
    el.getBoundingClientRect().height > 4 ? el.textContent.trim() : ''; };
  const leg = doc.getElementById('leg');  // a folded legend (phone default) hides it on purpose
  if (leg && !leg.classList.contains('min') && !txt('note') && !txt('notem')) bad.push('flash count (#note / #notem) is not visible');
  const share = area / (W * H);
  if (share > COVER) bad.push('legend + storm player hide ' + Math.round(share * 100) + '%% of the map (max ' + Math.round(COVER * 100) + '%%)');
  return {share: Math.round(share * 100), bad: bad};
}
// Home page: the way into the map is on the first screen and easy to tap (SVIT-45).
function home(doc) {
  const H = doc.documentElement.clientHeight, bad = [];
  const btns = [...doc.querySelectorAll('a.btn')].filter(a => shown(a, getComputedStyle(a)));
  if (!btns.length) bad.push('no .btn links');
  for (const a of btns) { const r = a.getBoundingClientRect();
    if (r.height < TAP - 0.5 || r.width < TAP - 0.5)
      bad.push('button "' + a.textContent.trim().slice(0, 20) + '" ' + Math.round(r.width) + 'x' + Math.round(r.height) + ' px'); }
  const first = doc.querySelector('.hud a.btn[href="map.html"]');
  if (!first) bad.push('no map button in the first screen (.hud)');
  else { const r = first.getBoundingClientRect();
    if (r.top < -1 || r.bottom > H + 1 || r.left < -1 || r.right > W + 1)
      bad.push('map button not whole on the first screen: ' + Math.round(r.top) + '..' + Math.round(r.bottom) + ' px of ' + H); }
  const ctr = [...doc.querySelectorAll('.ctr > div')].map(d => d.getBoundingClientRect());
  if (ctr.length !== 3) bad.push('hero counters: ' + ctr.length + ' instead of 3');
  ctr.forEach((r, i) => {
    if (r.left < -1 || r.right > W + 1) bad.push('counter ' + (i + 1) + ' off screen ' + Math.round(r.left) + '..' + Math.round(r.right));
    for (let j = i + 1; j < ctr.length; j++) { const q = ctr[j];
      if (Math.min(r.right, q.right) - Math.max(r.left, q.left) > 1 && Math.min(r.bottom, q.bottom) - Math.max(r.top, q.top) > 1)
        bad.push('counters ' + (i + 1) + ' and ' + (j + 1) + ' cover each other'); } });
  return {buttons: btns.length, bad: bad};
}
const frame = document.getElementById('f');
const done = out => { document.getElementById('out').textContent = 'RESULT' + JSON.stringify(out) + 'END'; };
frame.addEventListener('load', () => setTimeout(() => {
  let out;
  try { out = measure(frame.contentDocument); } catch (e) { done({error: String(e)}); return; }
  out.lang = frame.contentDocument.documentElement.lang;
  if (window.HOME) { try { out.home = home(frame.contentDocument); } catch (e) { out.home = {bad: [String(e)]}; } }
  if (!window.OPEN_ZONE) { done(out); return; }
  out.cards = {};
  // The storm player shows only on the demo storm: open it, then measure the controls.
  try { frame.contentWindow.eval("if (DATA.demo && cur !== 'demo') { cur = 'demo'; build(); }"); } catch (e) {}
  const names = Object.keys(CARDS);
  const next = i => {
    if (i >= names.length) { done(out); return; }
    const n = names[i];
    Promise.resolve().then(() => frame.contentWindow.eval(CARDS[n])).then(k => {
      if (!k) { out.cards[n] = {error: 'no data to open this card'}; next(i + 1); return; }
      setTimeout(() => { try { out.cards[n] = measureSheet(frame.contentDocument);
                               if (n === 'zone') { out.cards[n].eb = frame.contentWindow.__eb;  // SVIT-59
                                 out.cards[n].text = frame.contentDocument.getElementById('sheet').textContent; }
                               out.cards[n].raw = frame.contentDocument.getElementById('sheet').innerText; }
                         catch (e) { out.cards[n] = {error: String(e)}; } next(i + 1); }, 1500);
    }, e => { out.cards[n] = {error: String(e)}; next(i + 1); });
  };
  setTimeout(() => {
    try { out.controls = controls(frame.contentDocument); } catch (e) { out.controls = {share: 0, bad: [String(e)]}; }
    // SVIT-71: what a person reads must not be raw code. Play/stop the storm player once,
    // so the button text written by JS is read too.
    try { const d = frame.contentDocument, b = d.getElementById('tpp');
          if (b) { b.click(); b.click(); }
          out.raw = ['leg', 'tp', 'notem'].map(id => { const e = d.getElementById(id); return e ? '#' + id + ' ' + e.innerText : ''; }).join(' | '); }
    catch (e) { out.raw = String(e); }
    next(0);
  }, 1500);
}, 3000));
"""


def probe_js(width):
    """The probe script for a screen `width` px wide."""
    return PROBE_JS % (width, MIN_PX, MIN_TAP, MAX_COVER)


def find_chrome():
    """Path to Chrome, or None when it is not installed."""
    for place in CHROME_PLACES:
        if os.path.exists(place):
            return place
    return shutil.which("chrome") or shutil.which("google-chrome")


def wrapper_html(page_path, width=WIDTH, height=HEIGHT, lang=None):
    """The wrapper page: a width x height iframe around the page and the probe script.

    lang ("en"/"uk") is saved as sf_settings in localStorage before the iframe loads,
    the same key settings.html writes, so the page opens in that language."""
    url = page_path.resolve().as_uri()
    pre = ""
    if lang:
        pre = ("<script>try{localStorage.setItem('sf_settings',JSON.stringify({lang:'%s',v16:2}))}"
               "catch(e){}</script>" % lang)
    flag = "true" if page_path.name == "map.html" else "false"
    home = "true" if page_path.name == "index.html" else "false"
    return (f'<!doctype html><html><body style="margin:0">{pre}'
            f'<iframe id="f" src="{url}" style="width:{width}px;height:{height}px;border:0"></iframe>'
            f'<pre id="out"></pre><script>window.OPEN_ZONE={flag};window.HOME={home};{probe_js(width)}</script></body></html>')


def probe(chrome, page_path, tmp, width=WIDTH, height=HEIGHT, lang=None):
    """Open one page in a width x height iframe (in language lang, if given) and return the measured dict."""
    wrap = os.path.join(tmp, f"wrap_{page_path.stem}_{width}_{lang or 'def'}.html")
    with open(wrap, "w", encoding="utf-8") as f:
        f.write(wrapper_html(page_path, width, height, lang))
    profile = tempfile.mkdtemp(prefix="sf_phone_", dir=tmp)
    cmd = [chrome, "--headless=new", "--allow-file-access-from-files", "--disable-gpu",
           "--use-angle=swiftshader", "--enable-unsafe-swiftshader", f"--user-data-dir={profile}",
           "--window-size=800,1000", "--virtual-time-budget=15000", "--dump-dom",
           "file:///" + wrap.replace("\\", "/")]
    found, why = None, ""
    for _ in range(2):  # the map's animation loop can rarely stall virtual time: try twice
        try:
            run = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8",
                                 errors="replace", timeout=60)
        except subprocess.TimeoutExpired:
            why = "Chrome did not finish in 60 s"
            continue
        found = re.search(r"RESULT(\{.*\})END", run.stdout, re.S)  # greedy: page text may say "END"
        if found:
            break
        why = (run.stderr or "")[-300:]
    if not found:
        return {"error": "no result from Chrome: " + why}
    return json.loads(found.group(1).replace("&quot;", '"').replace("&amp;", "&")
                      .replace("&lt;", "<").replace("&gt;", ">"))


def elev_band_labels():
    """{band: [en text, uk text]} for eb0/eb1/eb2, read from texts.py without building stats."""
    src = paths.ROOT / "backend" / "sleeping_fire" / "site" / "texts.py"
    labels = {}
    for node in ast.walk(ast.parse(src.read_text(encoding="utf-8"))):
        if isinstance(node, ast.keyword) and node.arg in ("eb0", "eb1", "eb2")                 and isinstance(node.value, ast.Constant):
            labels.setdefault(int(node.arg[2]), []).append(node.value.value)
    return labels


EB_LABELS = elev_band_labels()


def elev_band_problem(card):
    """SVIT-59: a zone with elev_band must say "lowlands/middle/highlands of its region"."""
    eb = card.get("eb")
    if eb is None:
        return None
    if not any(t in (card.get("text") or "") for t in EB_LABELS.get(int(eb), [])):
        return f"elev_band={eb} but the card has no eb{eb} text ({' / '.join(EB_LABELS.get(int(eb), []))})"
    return None


RAW_MARKS = ["<svg", "&lt;", "&gt;", "${", "FE0E"]  # SVIT-71: code that leaked into visible text


def raw_code_problem(text):
    """SVIT-71: the first piece of raw code in visible text (an SVG tag written with
    textContent, an escaped tag, a JS template or a broken \uFE0E escape), or None."""
    for mark in RAW_MARKS:
        i = (text or "").find(mark)
        if i >= 0:
            return f"raw code {mark!r} on screen: ...{text[max(0, i - 30):i + 30]!r}..."
    return None


def problems_of(page, res, width=WIDTH):
    """Human lines for everything wrong on one page (empty list = fine)."""
    if "error" in res:
        return [f"{page}: {res['error']}"]
    bad = []
    if res["docW"] > width + 1:
        bad.append(f"{page}: page is {res['docW']} px wide on a {width} px phone (sideways scroll)")
    bad += [f"{page}: sticks out: {o}" for o in res["over"]]
    if res["tinyCount"]:
        bad.append(f"{page}: {res['tinyCount']} text(s) smaller than {MIN_PX} px, e.g. " + "; ".join(res["tiny"]))
    if res.get("small"):
        bad.append(f"{page}: {len(res['small'])} button(s) smaller than {MIN_TAP} px, e.g. "
                   + "; ".join(res["small"][:8]))
    bad += [f"{page} controls: {b}" for b in (res.get("controls") or {}).get("bad", [])]
    bad += [f"{page} first screen: {b}" for b in (res.get("home") or {}).get("bad", [])]
    raw = raw_code_problem(res.get("raw"))
    if raw:
        bad.append(f"{page} controls: {raw}")
    for kind, card in (res.get("cards") or {}).items():
        where = f"{page} {kind} card"
        if "error" in card:
            bad.append(f"{where}: {card['error']}")
            continue
        if card["tinyCount"]:
            bad.append(f"{where}: {card['tinyCount']} text(s) smaller than {MIN_PX} px, e.g. "
                       + "; ".join(card["tiny"]))
        bad += [f"{where}: does not fit {width} px: {w}" for w in card.get("wide", [])]
        raw = raw_code_problem(card.get("raw"))
        if raw:
            bad.append(f"{where}: {raw}")
        eb_bad = elev_band_problem(card) if kind == "zone" else None
        if eb_bad:
            bad.append(f"{where}: {eb_bad}")
        if card["smallCount"]:
            bad.append(f"{where}: {card['smallCount']} button(s) smaller than {MIN_TAP} px, e.g. "
                       + "; ".join(card["small"]))
    return bad


SELFTEST_BAD = ('<!doctype html><html><body style="margin:0">'
                '<div style="width:600px;height:20px;background:#c00"></div>'
                '<p style="font-size:9px">tiny text</p>'
                '<button style="width:20px;height:20px;font-size:16px">x</button></body></html>')
SELFTEST_GOOD = ('<!doctype html><html><body style="margin:0;font-size:16px">'
                 '<p>Fits a phone.</p></body></html>')


def selftest(chrome, tmp):
    """Prove the probe can fail (SVIT-94): a 600 px wide box and 9 px text must be caught,
    a plain page must pass. Returns a list of FAIL lines (empty = the probe works)."""
    from pathlib import Path
    bad = []
    for stem, html, want_bad in [("selftest_bad", SELFTEST_BAD, True),
                                 ("selftest_good", SELFTEST_GOOD, False)]:
        page = Path(tmp) / f"{stem}.html"
        page.write_text(html, encoding="utf-8")
        found = problems_of(stem, probe(chrome, page, tmp))
        caught = (any("wide" in f or "sticks out" in f for f in found)
                  and any("text(s) smaller" in f for f in found)
                  and any("button(s) smaller" in f for f in found))
        if want_bad and not caught:
            bad.append(f"selftest: probe missed a 600 px box / 9 px text / 20 px button: {found}")
        if not want_bad and found:
            bad.append(f"selftest: probe flagged a plain page: {found}")
    if not bad:
        print("OK selftest: probe catches a 600 px box, 9 px text and a 20 px button, passes a plain page")
    return bad


def main():
    chrome = find_chrome()
    if not chrome:
        print("SKIP test_phone_layout: Google Chrome not found")
        return 0
    bad = []
    with tempfile.TemporaryDirectory() as tmp:
        bad += selftest(chrome, tmp)
        for page in PAGES:
            path = paths.SITE_OUT / page
            if not path.exists():
                bad.append(f"{page}: missing, run python -m sleeping_fire site")
                continue
            screens = [(WIDTH, HEIGHT)] + ([LANDSCAPE] if page == "map.html" else [])
            langs = LANGS if page == "map.html" else [None]
            for (w, h), lang in [(s, l) for l in langs for s in screens]:
                name = page if (w, h) == (WIDTH, HEIGHT) else f"{page} {w}x{h}"
                name += f" [{lang}]" if lang else ""
                res = probe(chrome, path, tmp, w, h, lang)
                found = problems_of(name, res, w)
                if lang and "error" not in res and res.get("lang") != lang:
                    found.append(f"{name}: language switch failed, page opened in {res.get('lang')!r}")
                bad += found
                if not found:
                    if page == "index.html":
                        print(f"OK {name}: map button whole on the first screen, {res['home']['buttons']} button(s) >= {MIN_TAP} px, 3 counters fit")
                    extra = f", legend + storm player hide {(res.get('controls') or {}).get('share', '?')}% of the map, one tap opens the zone card, every card fits {w}x{h} px, card text >= {MIN_PX} px, buttons >= {MIN_TAP} px" if page == "map.html" else ""
                    print(f"OK {name}: fits {w} px, text >= {MIN_PX} px{extra}")
    for line in bad:
        print("FAIL", line)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
