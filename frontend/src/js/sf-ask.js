/* "Ask Sleeping Fire" — floating assistant button + chat panel (no libraries).
 *
 * SWITCHED OFF until a server endpoint exists. To switch on, add to a page:
 *   <script src="sf-ask.js" data-endpoint="https://<server>/sf/ask" defer></script>
 * Without data-endpoint the script does nothing at all.
 *
 * Request:  POST {question, lang, kb}  (kb = data/kb.json, facts the server must answer from)
 * Response: {answer}  — the server answers only from kb and says "I don't know" otherwise.
 * Language: <html lang="uk"> -> Ukrainian, anything else -> English.
 */
(function () {
  "use strict";
  var me = document.currentScript;
  var endpoint = me && me.getAttribute("data-endpoint");
  if (!endpoint) return; // off: no endpoint yet

  var uk = (document.documentElement.lang || "").slice(0, 2) === "uk";
  var T = uk ? {
    open: "Спитати Sleeping Fire", title: "Спитай Sleeping Fire", close: "Закрити",
    ph: "Напр.: що означає ×4?", send: "Надіслати", wait: "Думаю…",
    err: "Не вдалося відповісти. Спробуй пізніше.",
    hello: "Я відповідаю лише про цей проєкт: зони, модель, дані. Чого не знаю — так і скажу.",
    tips: ["Що означає ×2 і ×4?", "Як модель перевіряли?", "Де зараз ризик?"]
  } : {
    open: "Ask Sleeping Fire", title: "Ask Sleeping Fire", close: "Close",
    ph: "E.g. what does x4 mean?", send: "Send", wait: "Thinking…",
    err: "Could not answer. Try again later.",
    hello: "I only answer about this project: zones, the model, the data. If I don't know, I'll say so.",
    tips: ["What do x2 and x4 mean?", "How was the model tested?", "Where is the risk now?"]
  };
  var kbUrl = (me.getAttribute("data-kb") || "data/kb.json");
  var kb = null;

  var css = document.createElement("style");
  css.textContent = [
    ".sfa-btn{position:fixed;right:16px;bottom:16px;z-index:9999;width:56px;height:56px;border-radius:50%;",
    "border:1px solid #FF7A1A;background:#070A12;color:#FF7A1A;font:600 22px/1 system-ui;cursor:pointer;",
    "box-shadow:0 0 18px rgba(255,122,26,.45)}",
    ".sfa-btn:focus-visible,.sfa-p button:focus-visible{outline:2px solid #4FD1FF;outline-offset:2px}",
    ".sfa-p{position:fixed;right:16px;bottom:84px;z-index:9999;width:min(360px,calc(100vw - 32px));",
    "max-height:min(70vh,520px);display:none;flex-direction:column;background:#0B1020;color:#E6EDF7;",
    "border:1px solid #1E2A44;border-radius:14px;box-shadow:0 0 24px rgba(79,209,255,.18);font:15px/1.4 system-ui}",
    ".sfa-p.on{display:flex}",
    ".sfa-h{display:flex;align-items:center;justify-content:space-between;padding:10px 12px;border-bottom:1px solid #1E2A44;font-weight:600}",
    ".sfa-h button{min-width:44px;min-height:44px;background:none;border:0;color:#9FB0C8;font-size:22px;cursor:pointer}",
    ".sfa-log{flex:1;overflow-y:auto;padding:10px 12px}",
    ".sfa-m{margin:6px 0;padding:8px 10px;border-radius:10px;white-space:pre-wrap;word-wrap:break-word}",
    ".sfa-m.b{background:#111A2E}.sfa-m.u{background:rgba(255,122,26,.15);margin-left:24px}",
    ".sfa-tips{display:flex;flex-wrap:wrap;gap:6px;padding:0 12px 8px}",
    ".sfa-tips button{min-height:44px;padding:6px 10px;border-radius:22px;border:1px solid #1E2A44;background:#0B1020;color:#4FD1FF;font:inherit;cursor:pointer}",
    ".sfa-f{display:flex;gap:6px;padding:10px 12px;border-top:1px solid #1E2A44}",
    ".sfa-f input{flex:1;min-width:0;min-height:44px;padding:0 10px;border-radius:10px;border:1px solid #1E2A44;background:#070A12;color:inherit;font:inherit}",
    ".sfa-f button{min-width:44px;min-height:44px;padding:0 12px;border-radius:10px;border:0;background:#FF7A1A;color:#070A12;font:600 15px system-ui;cursor:pointer}",
    "@media (prefers-reduced-motion:no-preference){.sfa-p.on{animation:sfa-in .18s ease-out}}",
    "@keyframes sfa-in{from{opacity:0;transform:translateY(8px)}to{opacity:1;transform:none}}"
  ].join("");
  document.head.appendChild(css);

  function el(tag, cls, text) {
    var e = document.createElement(tag);
    if (cls) e.className = cls;
    if (text != null) e.textContent = text; // textContent only: answers are never parsed as HTML
    return e;
  }

  var btn = el("button", "sfa-btn", "?");
  btn.setAttribute("aria-label", T.open);
  btn.setAttribute("aria-expanded", "false");
  var panel = el("div", "sfa-p");
  panel.setAttribute("role", "dialog");
  panel.setAttribute("aria-label", T.title);
  var head = el("div", "sfa-h");
  head.appendChild(el("span", "", T.title));
  var x = el("button", "", "×");
  x.setAttribute("aria-label", T.close);
  head.appendChild(x);
  var log = el("div", "sfa-log");
  log.setAttribute("aria-live", "polite");
  var tips = el("div", "sfa-tips");
  var form = el("form", "sfa-f");
  var input = el("input");
  input.type = "text"; input.placeholder = T.ph; input.maxLength = 300;
  input.setAttribute("aria-label", T.ph);
  var send = el("button", "", "→");
  send.type = "submit"; send.setAttribute("aria-label", T.send);
  form.appendChild(input); form.appendChild(send);
  panel.appendChild(head); panel.appendChild(log); panel.appendChild(tips); panel.appendChild(form);
  log.appendChild(el("div", "sfa-m b", T.hello));
  T.tips.forEach(function (t) {
    var b = el("button", "", t);
    b.type = "button";
    b.onclick = function () { ask(t); };
    tips.appendChild(b);
  });

  function toggle(on) {
    panel.classList.toggle("on", on);
    btn.setAttribute("aria-expanded", on ? "true" : "false");
    if (on) input.focus(); else btn.focus();
  }
  btn.onclick = function () { toggle(!panel.classList.contains("on")); };
  x.onclick = function () { toggle(false); };
  document.addEventListener("keydown", function (e) {
    if (e.key === "Escape" && panel.classList.contains("on")) toggle(false);
  });

  function loadKb() {
    if (kb) return Promise.resolve(kb);
    return fetch(kbUrl).then(function (r) { return r.json(); }).then(function (j) {
      kb = { facts: j.facts, text: j[uk ? "uk" : "en"] };
      return kb;
    });
  }

  var busy = false;
  function ask(q) {
    q = (q || "").trim();
    if (!q || busy) return;
    busy = true;
    tips.style.display = "none";
    log.appendChild(el("div", "sfa-m u", q));
    var wait = el("div", "sfa-m b", T.wait);
    log.appendChild(wait);
    log.scrollTop = log.scrollHeight;
    loadKb().then(function (k) {
      return fetch(endpoint, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ question: q, lang: uk ? "uk" : "en", kb: k })
      });
    }).then(function (r) {
      if (!r.ok) throw new Error(r.status);
      return r.json();
    }).then(function (j) {
      wait.textContent = (j && j.answer) || T.err;
    }).catch(function () {
      wait.textContent = T.err;
    }).then(function () {
      busy = false;
      log.scrollTop = log.scrollHeight;
    });
  }
  form.onsubmit = function (e) { e.preventDefault(); var q = input.value; input.value = ""; ask(q); };

  document.body.appendChild(panel);
  document.body.appendChild(btn);
})();
