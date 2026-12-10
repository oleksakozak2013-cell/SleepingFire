// Відео GENIUS: HTML-слайди → знімки Chrome → ffmpeg. Запуск: node video/genius/make.js
const fs = require("fs"), path = require("path"), { execFileSync } = require("child_process");
const ROOT = path.resolve(__dirname, "../.."), OUT = __dirname, TMP = path.join(OUT, "_tmp");
const CHROME = "C:/Program Files/Google/Chrome/Application/chrome.exe";
const FF = "C:/Users/Oleksa/AppData/Local/Microsoft/WinGet/Links/ffmpeg.exe";
fs.mkdirSync(TMP, { recursive: true });
const url = (p) => "file:///" + p.replace(/\\/g, "/");
const shot = (html, png) => execFileSync(CHROME, ["--headless=new", "--hide-scrollbars", "--window-size=1920,1080",
  "--virtual-time-budget=8000", "--screenshot=" + png, html.startsWith("file:") ? html : url(html)], { stdio: "ignore" });

const css = `body{margin:0;width:1920px;height:1080px;background:#14110f;color:#f3ece2;font-family:'Segoe UI',sans-serif;
display:flex;flex-direction:column;justify-content:center;padding:0 140px;box-sizing:border-box}
h1{font-size:84px;margin:0 0 30px;color:#ff8a3d}h2{font-size:64px;margin:0 0 40px;color:#ff8a3d}
p,li{font-size:44px;line-height:1.45;margin:0 0 18px}small{font-size:30px;color:#a89c8c}
code{font-family:Consolas,monospace;font-size:36px;background:#2a2420;padding:4px 14px;border-radius:8px;color:#ffd7a8}
.big{font-size:120px;font-weight:700;color:#ff8a3d}img{max-height:640px;max-width:100%;border-radius:12px;align-self:center}`;
const S = (body) => `<!doctype html><meta charset=utf-8><style>${css}</style>${body}`;
const img = (p) => url(path.join(ROOT, p));

// [назва, html або null для ролика, тривалість с, текст для читання]
const slides = [
 ["01", S(`<h1>GENIUS Olympiad Coding – 2027:<br>Sleeping Fire</h1><p>Прогноз пожеж, що «сплять» після блискавки</p>`), 7,
  "Привіт! Наш проєкт — Sleeping Fire, «Сплячий вогонь»: прогноз пожеж, що «сплять» після удару блискавки."],
 ["02", null, 60, "(Ролик 60 с: показ сайту й мапи. Можна мовчати або коротко коментувати.)"],
 ["03", S(`<h2>Проблема</h2><p>Захід США, 2024: <b>1 233</b> пожежі від блискавки.</p><p><span class=big>326</span> із них спершу «спали» — тліли непомітно.</p><p>Половина сплячих знайдена через <b>понад 67 год</b>, найдовша — 11,7 доби.</p>`), 14,
  "На заході США з 1233 пожеж від блискавки 326 спершу «спали»: удар був, а вогонь знайшли щонайменше через добу. Половину з них — понад через 67 годин."],
 ["04", S(`<h2>Дані — лише відкриті</h2><ul><li>Блискавки — GOES GLM (NOAA)</li><li>Пожежі — WFIGS (NIFC)</li><li>Погода й ґрунт — Open-Meteo ERA5</li><li>Рельєф і ліс — Copernicus</li></ul><small>Без ключів і реєстрацій</small>`), 12,
  "Беремо лише відкриті дані: блискавки з супутника GOES, пожежі з бази NIFC, погоду й вологість ґрунту з Open-Meteo, рельєф і ліс з Copernicus."],
 ["05", S(`<h2>Метод</h2><p>клітинки ~10 км → ознаки → логістична регресія → калібрування → зони ×2 / ×4</p><p>Перевірка — на регіоні, якого модель не бачила.</p>`), 14,
  "Ділимо землю на клітинки близько 10 кілометрів, рахуємо ознаки, вчимо логістичну регресію, калібруємо відсотки й малюємо зони ризику ×2 і ×4. Перевіряємо на регіоні, якого модель не бачила."],
 ["06", "MAP", 12, "Так виглядає мапа: де після грози найбільше шансів на сплячу пожежу."],
 ["07", S(`<h2>Результати</h2><img src="${img("results/summary.png")}" style="max-height:520px"><p>AUC пожежі: у середньому <b>0,695</b>, захід США <b>0,736</b>. Зона ×2 — 11% площі, сплячих у ній у 3,7 раза більше.</p>`), 16,
  "Середня AUC пожежі — 0,695, на заході США — 0,736. Зона ×2 займає 11% площі, а сплячих пожеж у ній у 3,7 раза більше."],
 ["08", S(`<h2>Чесні обмеження</h2><ul><li>Час «знайдено» ≠ час займання: затримка — оцінка</li><li>На сході США лише 12 пожеж — цифри шумні</li><li>Модель перевірена тільки в Америці</li><li>Перевага зон у живому тесті ще не доведена</li></ul>`), 14,
  "Чесно про обмеження: час, коли пожежу знайшли, — не час займання; на сході США даних мало; модель перевірена тільки в Америці; і в живому тесті перевагу зон ще треба довести."],
 ["09", S(`<h2>Код і перевірка за 5 хвилин</h2><p><code>backend/</code> <code>frontend/</code> <code>results/</code> <code>docs/</code></p><p><code>pip install -r requirements.txt</code></p><p><code>python backend/tests/check_all.py</code> → <b>23 of 23 OK</b></p><p><code>python -m sleeping_fire predict --at 2024-07-17T06</code></p>`), 15,
  "Код відкритий. Три команди: встановити бібліотеки, запустити перевірки — має вийти 23 з 23 — і зробити прогноз для грози в Орегоні 17 липня 2024."],
 ["10", S(`<h2>Чесно про ШІ</h2><p>Проєкт зроблено за допомогою ШІ Claude (Anthropic): код, аналіз даних, тексти.</p><p>Ідея, рішення й перевірка — команда.</p>`), 9,
  "Проєкт зроблено за допомогою ШІ Claude від Anthropic: код, аналіз даних і тексти. Ідея, рішення й перевірка — наша команда."],
 ["11", S(`<div style="text-align:center"><h1 style="font-size:110px">Сплячий вогонь</h1><p style="font-size:56px">Знайди вогонь, поки він спить.</p></div>`), 7,
  "Сплячий вогонь. Знайди вогонь, поки він спить."],
];

const parts = []; let t = 0, md = "# Сценарій відео GENIUS (читати під відео)\n\n| Час | Слайд | Текст |\n|---|---|---|\n";
const ts = (s) => `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
for (const [id, html, dur, text] of slides) {
  const mp4 = path.join(TMP, id + ".mp4");
  if (html === null) {
    execFileSync(FF, ["-y", "-i", path.join(ROOT, "frontend/media/sf_uk.mp4"), "-an", "-t", String(dur),
      "-vf", "scale=1920:1080:force_original_aspect_ratio=decrease,pad=1920:1080:(ow-iw)/2:(oh-ih)/2:color=0x14110f,fps=30,format=yuv420p",
      "-c:v", "libx264", "-preset", "medium", "-crf", "20", mp4], { stdio: "ignore" });
  } else {
    const png = path.join(TMP, id + ".png");
    if (html === "MAP") { // мапі потрібен http (дані через fetch), укр. мова й закрита підказка
      const srv = require("child_process").spawn("python", ["-m", "http.server", "8765"], { cwd: path.join(ROOT, "frontend/dist"), stdio: "ignore" });
      execFileSync(process.execPath, ["-e", "setTimeout(()=>{},2000)"]);
      execFileSync(process.execPath, [path.join(OUT, "mapshot.js"), "http://127.0.0.1:8765/map.html", png], { stdio: "ignore" });
      srv.kill();
    }
    else { const f = path.join(TMP, id + ".html"); fs.writeFileSync(f, html); shot(f, png); }
    execFileSync(FF, ["-y", "-loop", "1", "-framerate", "30", "-i", png, "-t", String(dur),
      "-vf", "scale=1920:1080,fade=in:st=0:d=0.5,fade=out:st=" + (dur - 0.5) + ":d=0.5,format=yuv420p",
      "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-r", "30", mp4], { stdio: "ignore" });
  }
  parts.push(mp4); md += `| ${ts(t)}–${ts(t + dur)} | ${id} | ${text} |\n`; t += dur;
}
fs.writeFileSync(path.join(TMP, "list.txt"), parts.map((p) => `file '${p.replace(/\\/g, "/")}'`).join("\n"));
execFileSync(FF, ["-y", "-f", "concat", "-safe", "0", "-i", path.join(TMP, "list.txt"), "-c", "copy", path.join(OUT, "genius_uk.mp4")], { stdio: "ignore" });
md += `\nЗагалом ${ts(t)}. Звуку немає — начитайте текст під відео.\n\nЦифри: README.md (рядки 138, 287–288, 341–342, «Як перевірити за 5 хвилин»), docs/ПРО_ПРОЄКТ.md §10. «77% сплячих на п'ятій частині землі» в документах не знайдено — замість неї взято «зона ×2 = 11% площі, сплячих у 3,7 раза більше» (README, крок 9).\n`;
fs.writeFileSync(path.join(OUT, "СЦЕНАРІЙ.md"), md);
console.log("done", t, "s");
