/* Haygon concierge widget. One line on a house's website:
   <script src="https://API_HOST/widget.js" data-house="pk_..." async></script>
   Optional: data-label="Private concierge", data-position="left". */
(function () {
  "use strict";
  var me = document.currentScript || document.querySelector('script[src*="widget.js"][data-house]');
  if (!me || window.__hgConcierge) return;
  window.__hgConcierge = true;

  var HOUSE = me.getAttribute("data-house");
  var LABEL = me.getAttribute("data-label") || "Concierge";
  var LEFT = me.getAttribute("data-position") === "left";
  var API = new URL(me.src).origin;
  var STORE = "hg.concierge." + HOUSE;
  if (!HOUSE) return;

  function post(path, body) {
    return fetch(API + path, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    }).then(function (r) {
      return r.json().catch(function () { return {}; }).then(function (d) { return { ok: r.ok, status: r.status, data: d }; });
    });
  }

  function load() {
    try { return JSON.parse(sessionStorage.getItem(STORE) || "null"); } catch (e) { return null; }
  }
  function save(state) {
    try { sessionStorage.setItem(STORE, JSON.stringify(state)); } catch (e) {}
  }

  var host = document.createElement("div");
  host.style.cssText = "position:fixed;bottom:24px;" + (LEFT ? "left" : "right") + ":24px;z-index:2147483000;";
  var root = host.attachShadow ? host.attachShadow({ mode: "open" }) : host;
  document.body.appendChild(host);

  root.innerHTML =
    '<style>' +
    ':host{all:initial}' +
    '.wrap{display:flex;flex-direction:column;align-items:' + (LEFT ? 'flex-start' : 'flex-end') + '}' +
    '*{box-sizing:border-box;font-family:"Iowan Old Style","Palatino Linotype",Palatino,Georgia,serif}' +
    '.btn{display:flex;align-items:center;gap:10px;background:var(--a);color:#f6f2ea;border:0;border-radius:2px;padding:14px 22px;font-size:12px;letter-spacing:.2em;text-transform:uppercase;cursor:pointer;box-shadow:0 8px 30px rgba(0,0,0,.18)}' +
    '.panel{display:none;flex-direction:column;width:min(380px,calc(100vw - 32px));height:min(560px,calc(100vh - 110px));background:#f6f2ea;color:#1b1a17;border:1px solid #d6ccb8;box-shadow:0 20px 60px rgba(0,0,0,.22);margin-bottom:12px}' +
    '.open .panel{display:flex}' +
    '.head{background:var(--a);color:#f6f2ea;padding:18px 20px}' +
    '.name{font-size:13px;letter-spacing:.28em;text-transform:uppercase}' +
    '.sub{font-size:12px;opacity:.75;margin-top:4px}' +
    '.x{float:right;background:none;border:0;color:inherit;font-size:20px;line-height:1;cursor:pointer}' +
    '.log{flex:1;overflow-y:auto;padding:18px 20px;display:flex;flex-direction:column;gap:14px}' +
    '.m{max-width:85%;font-size:15px;line-height:1.5}' +
    '.m .w{display:block;font-size:10px;letter-spacing:.2em;text-transform:uppercase;color:#7a7264;margin-bottom:3px}' +
    '.g{align-self:flex-end;text-align:right}' +
    '.f{display:flex;gap:8px;padding:12px;border-top:1px solid #d6ccb8;background:#fffdf8}' +
    '.f input{flex:1;font-size:15px;padding:10px 12px;border:1px solid #d6ccb8;border-radius:2px;background:#fff;color:#1b1a17}' +
    '.f button{background:var(--a);color:#f6f2ea;border:0;border-radius:2px;padding:0 16px;font-size:11px;letter-spacing:.18em;text-transform:uppercase;cursor:pointer}' +
    '.f button:disabled{opacity:.45;cursor:default}' +
    '.d{font-size:11px;color:#7a7264;padding:0 12px 10px;background:#fffdf8}' +
    '</style>' +
    '<div class="wrap" style="--a:#1f3a2e">' +
    '<div class="panel" role="dialog" aria-label="Concierge">' +
    '<div class="head"><button class="x" aria-label="Close">×</button><div class="name"></div><div class="sub">Private concierge</div></div>' +
    '<div class="log" aria-live="polite"></div>' +
    '<form class="f"><input maxlength="2000" placeholder="Write to the concierge" aria-label="Your message"><button type="submit">Send</button></form>' +
    '<div class="d">You are writing to an AI concierge. A broker reviews every request personally.</div>' +
    '</div>' +
    '<button class="btn" type="button"></button>' +
    '</div>';

  var wrap = root.querySelector(".wrap");
  var btn = root.querySelector(".btn");
  var log = root.querySelector(".log");
  var form = root.querySelector("form");
  var input = root.querySelector("input");
  var send = root.querySelector(".f button");
  btn.textContent = LABEL;

  var state = load();
  var busy = false;

  function add(who, text) {
    var d = document.createElement("div");
    d.className = "m " + (who === "guest" ? "g" : "c");
    var w = document.createElement("span");
    w.className = "w";
    w.textContent = who === "guest" ? "You" : "Concierge";
    var p = document.createElement("div");
    p.textContent = text; // text only: replies can never inject markup into the host page
    d.appendChild(w);
    d.appendChild(p);
    log.appendChild(d);
    log.scrollTop = log.scrollHeight;
    return d;
  }

  function brand(h) {
    if (!h) return;
    root.querySelector(".name").textContent = h.name || "";
    if (/^#[0-9a-fA-F]{3,8}$/.test(h.accent || "")) wrap.style.setProperty("--a", h.accent);
  }

  function start() {
    if (state && state.session_id) {
      brand(state.house);
      (state.lines || []).forEach(function (l) { add(l[0], l[1]); });
      return Promise.resolve();
    }
    return post("/concierge/session", { house: HOUSE }).then(function (r) {
      if (!r.ok) { add("concierge", "The concierge is resting for a moment. Kindly try again shortly."); return; }
      state = { session_id: r.data.session_id, house: r.data.house, lines: [["concierge", r.data.message]] };
      save(state);
      brand(state.house);
      add("concierge", r.data.message);
    });
  }

  // Brand the button straight away without spending a session.
  var started = false;
  btn.addEventListener("click", function () {
    wrap.classList.toggle("open");
    if (!started) { started = true; start(); }
    if (wrap.classList.contains("open")) setTimeout(function () { input.focus(); }, 50);
  });
  root.querySelector(".x").addEventListener("click", function () { wrap.classList.remove("open"); });

  form.addEventListener("submit", function (ev) {
    ev.preventDefault();
    var text = input.value.trim();
    if (!text || busy || !state) return;
    input.value = "";
    busy = true;
    send.disabled = true;
    add("guest", text);
    state.lines.push(["guest", text]);
    var pending = add("concierge", "…");
    post("/concierge/chat", { house: HOUSE, session_id: state.session_id, message: text })
      .then(function (r) {
        return r.ok ? r.data.message
          : r.status === 429 ? "Please allow a moment before writing again."
          : "Forgive us, that did not reach the house. Kindly try once more.";
      })
      .catch(function () { return "Forgive us, that did not reach the house. Kindly try once more."; })
      .then(function (reply) {
        pending.lastChild.textContent = reply;
        state.lines.push(["concierge", reply]);
        state.lines = state.lines.slice(-40);
        save(state);
        busy = false;
        send.disabled = false;
      });
  });
})();
