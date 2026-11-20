// Sleeping Fire explainer renderer — a copy of Picardo's make-motion.js (AImentor/autopilot/tools),
// adapted for this folder: work files in video/tmp/<name>/, spec "lang" passed to the page as window.LANG,
// spec "crf" for a small web file. Usage: node video/render.js video/spec.en.json [--preview] [--workers=4]
//
// Original notes: Motion-graphics short (base44-style ad) — an HTML scene rendered frame by frame
// in headless Chrome, instead of make-ad.js's zoomed screen recording. Olexa 27.09:
// "not just screen recordings — make it like base44 ads".
//
//   node autopilot/tools/make-motion.js <spec.json> [--resume] [--preview]
//
// Spec (paths relative to the spec file):
//   { "name": "mcb2", "html": "scene.html", "voice": "en-US-AndrewNeural", "rate": "+6%",
//     "scenes": [ { "say": "Got one wrong?", "min": 1.8, "sfx": [["bonk", 0.1]] } ] }
// Each scene lasts max(min, voice + 0.35 s). The page gets window.TIMING =
// [{start, dur, say}] before load and must define window.build() (called once) —
// all motion must be CSS/Web Animations: the renderer pauses every animation and
// sets its currentTime per frame, so the result is frame-exact.
// 3D (Олекса 16.11: «не просто спрайти»): a page may also define window.renderAt(sec)
// — called every frame after the seek; draw the three.js/WebGL scene for that exact time
// there (WebGL runs on SwiftShader; create the renderer with preserveDrawingBuffer:true).
// Output: autopilot/tmp/video/<name>/final.mp4 (1080x1920, H.264+AAC, -14 LUFS)
// and sheet.jpg (10 frames, fps=1/2) for the "is this a slideshow?" self-check.

const { execFileSync, spawn } = require("child_process");
const fs = require("fs");
const path = require("path");

const FF = "C:/Users/Oleksa/AppData/Local/Microsoft/WinGet/Links/ffmpeg.exe";
const PROBE = "C:/Users/Oleksa/AppData/Local/Microsoft/WinGet/Links/ffprobe.exe";
const CHROME = "C:/Program Files/Google/Chrome/Application/chrome.exe";
const PORT = 9333;

const SFX = {
  pop: ["0.6*sin(2*PI*(700+900*exp(-25*t))*t)*exp(-28*t)", 0.15],
  ding: ["0.45*(sin(2*PI*1568*t)+0.6*sin(2*PI*2093*t))*exp(-6*t)", 0.7],
  bonk: ["0.8*sin(2*PI*(110+120*exp(-12*t))*t)*exp(-9*t)", 0.45],
  chime: ["0.3*(sin(2*PI*1319*t)*exp(-5*t)+gte(t,0.09)*sin(2*PI*1568*(t-0.09))*exp(-5*(t-0.09))" +
    "+gte(t,0.18)*sin(2*PI*2093*(t-0.18))*exp(-5*(t-0.18)))", 1.1],
  whoosh: ["0.25*(random(0)*2-1)*sin(PI*t/0.35)", 0.35],
  tap: ["0.5*sin(2*PI*(1200+600*exp(-40*t))*t)*exp(-45*t)", 0.08],
  kick: ["0.9*sin(2*PI*(50+90*exp(-30*t))*t)*exp(-10*t)", 0.35],
  snare: ["0.45*(random(0)*2-1)*exp(-18*t)+0.3*sin(2*PI*190*t)*exp(-25*t)", 0.22],
  hat: ["0.2*(random(0)*2-1)*exp(-60*t)", 0.06],
};
const BEAT = "0.55*sin(2*PI*55*mod(t,0.5))*exp(-14*mod(t,0.5))" +
  "+0.06*(random(0)*2-1)*exp(-45*mod(t+0.25,0.5))" +
  "+0.05*sin(2*PI*(110+55*gte(mod(t,4),2))*t)";

const specPath = path.resolve(process.argv[2]);
const spec = JSON.parse(fs.readFileSync(specPath, "utf8"));
const SRC = path.dirname(specPath);
// Long landscape videos (4–6 min, 1920x1080): "w"/"h"/"fps" in the spec; --workers=N renders
// frames in N headless Chromes at once (one Chrome: a 40 s short took 39 min).
const FPS = spec.fps || 30, W = spec.w || 1080, H = spec.h || 1920;
const WORKERS = Math.max(1, parseInt((process.argv.find((a) => a.startsWith("--workers=")) || "=1").split("=")[1], 10) || 1);
const WORK = path.join(SRC, "tmp", spec.name);
const FRAMES = path.join(WORK, process.argv.includes("--preview") ? "preview" : "frames");
// --resume keeps frames already rendered (a render takes minutes; tool calls time out).
const RESUME = process.argv.includes("--resume");
// --preview renders one frame every 2 s into preview/ and stops: a look at the scene before a 30-minute render.
const PREVIEW = process.argv.includes("--preview");
if (!RESUME) fs.rmSync(FRAMES, { recursive: true, force: true });
fs.mkdirSync(FRAMES, { recursive: true });
const ff = (args) => execFileSync(FF, ["-v", "error", "-y"].concat(args), { cwd: WORK, stdio: ["ignore", "ignore", "inherit"] });
const dur = (f) => parseFloat(execFileSync(PROBE, ["-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", f], { cwd: WORK }).toString());
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

// 1. Voice per scene -> timing.
let t = 0;
const timing = spec.scenes.map((s, i) => {
  let vd = 0;
  if (s.say) {
    // --resume also keeps a voice line already spoken for the same text (Edge TTS fails now and then)
    const sayFile = path.join(WORK, "say" + i + ".txt"), same = fs.existsSync(sayFile) && fs.readFileSync(sayFile, "utf8") === s.say;
    // say<i>.txt is the record of what v<i>.mp3 says: write it only after TTS succeeded,
    // else a failed run leaves new text next to the old audio and --resume keeps the stale line
    if (!(RESUME && same && fs.existsSync(path.join(WORK, "v" + i + ".mp3")))) {
      fs.writeFileSync(path.join(WORK, "say-new.txt"), s.say);
      execFileSync("node", ["C:/Home/Oleksa/AndroidStudio/AImentor/autopilot/tools/voice.js", "say-new.txt", "v" + i + ".mp3",
        "--voice", spec.voice || "en-US-AndrewNeural", "--rate", spec.rate || "+6%"], { cwd: WORK, stdio: "ignore" });
      fs.writeFileSync(sayFile, s.say);
    }
    vd = dur("v" + i + ".mp3");
  }
  const d = Math.round(Math.max(s.min || 1.5, vd + 0.35) * FPS) / FPS;
  const r = { start: t, dur: d, say: s.say || "", voice: vd };
  t += d;
  return r;
});
const TOTAL = t;
console.log("scenes:", timing.map((x) => x.dur.toFixed(2)).join(" "), "total", TOTAL.toFixed(2));

// 2. Render frames through the Chrome DevTools Protocol.
async function render(wk) {
  const port = PORT + wk;
  const prof = path.join(WORK, "chrome-profile" + (wk ? "-" + wk : ""));
  const chrome = spawn(CHROME, ["--headless=new", "--remote-debugging-port=" + port, "--user-data-dir=" + prof,
    "--hide-scrollbars", "--allow-file-access-from-files",
    "--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist", "--window-size=" + W + "," + H, "about:blank"], { stdio: "ignore" });
  try {
    let list;
    for (let k = 0; k < 50 && !list; k++) {
      try { list = await (await fetch("http://127.0.0.1:" + port + "/json/list")).json(); } catch (e) { await sleep(200); }
    }
    const page = list.find((p) => p.type === "page");
    const ws = new WebSocket(page.webSocketDebuggerUrl);
    await new Promise((r) => ws.addEventListener("open", r, { once: true }));
    let id = 0; const wait = new Map();
    ws.addEventListener("message", (m) => {
      const j = JSON.parse(m.data);
      if (j.id && wait.has(j.id)) { wait.get(j.id)(j); wait.delete(j.id); }
    });
    const cdp = (method, params) => new Promise((res, rej) => {
      const n = ++id; wait.set(n, (j) => j.error ? rej(new Error(method + ": " + j.error.message)) : res(j.result));
      ws.send(JSON.stringify({ id: n, method, params: params || {} }));
    });
    const js = async (expr) => {
      const r = await cdp("Runtime.evaluate", { expression: expr, awaitPromise: true, returnByValue: true });
      if (r.exceptionDetails) throw new Error("page: " + JSON.stringify(r.exceptionDetails).slice(0, 400));
      return r.result.value;
    };
    await cdp("Emulation.setDeviceMetricsOverride", { width: W, height: H, deviceScaleFactor: 1, mobile: false });
    await cdp("Page.enable");
    await cdp("Page.addScriptToEvaluateOnNewDocument", { source: "window.TIMING=" + JSON.stringify(timing) + ";window.TOTAL=" + TOTAL + ";window.LANG=" + JSON.stringify(spec.lang || "en") + ";" });
    await cdp("Page.navigate", { url: "file:///" + path.resolve(SRC, spec.html).replace(/\\/g, "/") });
    for (let k = 0; k < 100; k++) { if (await js("document.readyState") === "complete") break; await sleep(100); }
    await js("document.fonts.ready.then(()=>{window.build();return 1})");
    await sleep(300);
    const n = Math.round(TOTAL * FPS);
    for (let f = PREVIEW ? 0 : wk; f < n; f += PREVIEW ? 1 : WORKERS) {
      const file = path.join(FRAMES, "f" + String(f).padStart(5, "0") + ".jpg");
      if (PREVIEW ? f % 60 : RESUME && fs.existsSync(file)) continue;
      const ms = (f / FPS) * 1000;
      await js("document.getAnimations().forEach(a=>{a.pause();a.currentTime=" + ms + "});" +
        "window.renderAt?Promise.resolve(window.renderAt(" + ms / 1000 + ")).then(()=>1):1");
      const shot = await cdp("Page.captureScreenshot", { format: "jpeg", quality: 92, optimizeForSpeed: true, clip: { x: 0, y: 0, width: W, height: H, scale: 1 } });
      fs.writeFileSync(file, Buffer.from(shot.data, "base64"));
      if (f % (60 * WORKERS) === wk) process.stdout.write("frame " + f + "/" + n + "\n");
    }
    ws.close();
  } finally {
    chrome.kill();
  }
}

// 3. Audio: voices at scene starts + SFX + quiet beat, loudness -14 LUFS.
function audio() {
  const inputs = [], parts = [];
  let k = 0;
  timing.forEach((s, i) => {
    if (s.voice) {
      inputs.push("-i", "v" + i + ".mp3");
      parts.push("[" + k + "]adelay=" + Math.round(s.start * 1000 + 60) + ":all=1[a" + k + "]"); k++;
    }
    (spec.scenes[i].sfx || []).forEach(([name, off]) => {
      const [expr, d] = SFX[name];
      inputs.push("-f", "lavfi", "-i", "aevalsrc='" + expr + "':s=44100:d=" + d);
      parts.push("[" + k + "]adelay=" + Math.round((s.start + off) * 1000) + ":all=1,volume=0.8[a" + k + "]"); k++;
    });
  });
  inputs.push("-f", "lavfi", "-i", "aevalsrc='" + BEAT + "':s=44100:d=" + TOTAL.toFixed(2));
  parts.push("[" + k + "]volume=0.22,afade=t=out:st=" + (TOTAL - 0.6).toFixed(2) + ":d=0.6[a" + k + "]"); k++;
  const mix = Array.from({ length: k }, (_, j) => "[a" + j + "]").join("") +
    "amix=inputs=" + k + ":normalize=0:duration=longest,atrim=0:" + TOTAL.toFixed(2) + ",loudnorm=I=-14:TP=-1.5:LRA=11[out]";
  ff(inputs.concat(["-filter_complex", parts.concat([mix]).join(";"), "-map", "[out]", "-ar", "44100", "audio.wav"]));
}

(async () => {
  await Promise.all(Array.from({ length: PREVIEW ? 1 : WORKERS }, (_, k) => render(k)));
  if (PREVIEW) return;
  audio();
  ff(["-framerate", String(FPS), "-i", "frames/f%05d.jpg", "-i", "audio.wav", "-c:v", "libx264", "-pix_fmt", "yuv420p",
    "-crf", String(spec.crf || 19), "-preset", "medium", "-c:a", "aac", "-b:a", "160k", "-shortest", "-movflags", "+faststart", "final.mp4"]);
  ff(["-i", "final.mp4", "-vf", "fps=1/2,scale=270:-1,tile=5x2", "-frames:v", "1", "sheet.jpg"]);
  console.log("OK " + path.join(WORK, "final.mp4") + " " + TOTAL.toFixed(2) + "s");
})().catch((e) => { console.error(e.message); process.exit(1); });
