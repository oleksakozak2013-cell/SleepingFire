// Знімок мапи для відео: node video/genius/mapshot.js <url> <out.png>
const { spawn } = require("child_process"), fs = require("fs"), path = require("path");
const CHROME = "C:/Program Files/Google/Chrome/Application/chrome.exe";
const [url, out] = process.argv.slice(2), port = 9444;
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
(async () => {
  const prof = path.join(__dirname, "_tmp", "prof");
  const ch = spawn(CHROME, ["--headless=new", "--remote-debugging-port=" + port, "--user-data-dir=" + prof,
    "--window-size=1920,1080", "--hide-scrollbars", "--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--lang=uk", "about:blank"]);
  let list; for (let k = 0; k < 50 && !list; k++) { try { list = await (await fetch(`http://127.0.0.1:${port}/json/list`)).json(); } catch { await sleep(200); } }
  const ws = new WebSocket(list.find((p) => p.type === "page").webSocketDebuggerUrl);
  await new Promise((r) => ws.addEventListener("open", r, { once: true }));
  let id = 0; const w = new Map();
  ws.addEventListener("message", (m) => { const j = JSON.parse(m.data); if (j.id && w.has(j.id)) { w.get(j.id)(j); w.delete(j.id); } });
  const cdp = (method, params = {}) => new Promise((res) => { const n = ++id; w.set(n, (j) => res(j.result || j)); ws.send(JSON.stringify({ id: n, method, params })); });
  const js = (e) => cdp("Runtime.evaluate", { expression: e, awaitPromise: true, returnByValue: true });
  await cdp("Emulation.setDeviceMetricsOverride", { width: 1920, height: 1080, deviceScaleFactor: 1, mobile: false });
  await cdp("Page.navigate", { url }); await sleep(6000);
  const r = await js(`(async()=>{const click=t=>{const b=[...document.querySelectorAll('button,a')].find(x=>x.textContent.trim().match(t));if(b){b.click();return b.textContent.trim()}};
    const s=document.querySelector('select');let l='';if(s){const o=[...s.options].find(o=>/uk|укр/i.test(o.value+o.text));if(o){s.value=o.value;s.dispatchEvent(new Event('change',{bubbles:true}));l=o.value}}
    await new Promise(r=>setTimeout(r,1500));const a=click(/^(Skip|Пропустити)$/);await new Promise(r=>setTimeout(r,500));const b=click(/^(Storm|Гроза)/);return [l,a,b,document.documentElement.lang]})()`);
  console.log(JSON.stringify(r.result && r.result.value));
  await sleep(12000);
  const s = await cdp("Page.captureScreenshot", { format: "png" });
  fs.writeFileSync(out, Buffer.from(s.data, "base64")); ch.kill(); process.exit(0);
})();
