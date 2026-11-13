// Stare adresy stron sprzed HOM-240: /#kopie, /#aktualizacje → /#kopie-i-aktualizacje, /#ai → /#agenci.
// Homepage wybiera stronę z hasha tylko przy starcie, więc po podmianie klikamy jej przycisk w menu.
(function () {
  const OLD = { "#kopie": "Kopie i aktualizacje", "#aktualizacje": "Kopie i aktualizacje", "#ai": "Agenci" };
  const tab = OLD[location.hash.toLowerCase()];
  if (!tab) return;
  history.replaceState(null, "", "#" + tab.toLowerCase().replace(/\s+/g, "-"));
  let tries = 0;
  const timer = setInterval(() => {
    const btn = document.getElementById(tab + "-tab");
    if (btn) btn.click();
    if (btn || ++tries > 50) clearInterval(timer);
  }, 100);
})();

// Liczniki przy pozycjach menu (HOM-138): ile spraw czeka na stronie Automatyzacje, Infrastruktura,
// Kopie i aktualizacje.
// Dane: hoststats GET /api/summary (pole „menu”). Bez odpowiedzi liczniki znikają, panel działa dalej.
(function () {
  const SUMMARY = "http://192.168.51.12:8080/api/summary";
  let menu = {};

  function paint() {
    document.querySelectorAll('#myTab button[role="tab"]').forEach((btn) => {
      const info = menu[btn.id.replace(/-tab$/, "")];
      let badge = btn.querySelector(".hl-badge");
      if (!info || !info.n) { if (badge) badge.remove(); return; }
      if (!badge) {
        badge = document.createElement("span");
        badge.className = "hl-badge";
        btn.appendChild(badge);
      }
      const text = String(info.n);
      if (badge.textContent !== text) badge.textContent = text;
      if (badge.dataset.level !== String(info.poziom)) badge.dataset.level = String(info.poziom);
      const title = info.poziom === 2 ? "awaria" : info.poziom === 1 ? "do sprawdzenia" : "czeka";
      if (badge.title !== title) badge.title = title;
    });
  }

  async function refresh() {
    try {
      const r = await fetch(SUMMARY, { cache: "no-store" });
      menu = (await r.json()).menu || {};
    } catch (e) {
      menu = {};
    }
    paint();
  }

  function init() {
    refresh();
    setInterval(refresh, 60000);
    // React przerysowuje menu przy zmianie strony — licznik wraca, gdy zniknie.
    new MutationObserver(() => {
      const tabs = document.querySelectorAll('#myTab button[role="tab"]');
      if ([...tabs].some((b) => (menu[b.id.replace(/-tab$/, "")] || {}).n && !b.querySelector(".hl-badge"))) paint();
    }).observe(document.body, { childList: true, subtree: true });
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init);
  else init();
})();

// Przełączniki dostępu agenta Claude do hostów (HOM-40).
// Dokleja do kafelka „Claude” (strona Agenci) przełączniki, które wywołują claude-gate na pve.
// Hasło właściciela trzymane jest tylko w sessionStorage tej karty przeglądarki.
(function () {
  const GATE = "http://192.168.51.10:8765";
  const TILE = 'li.service[data-name="Claude"]';
  const HOSTS = [
    ["pve", "Lenovo PVE (root)"],
    ["asus", "ASUS PVE/PBS (root)"],
  ];
  const KEY = "claude-gate-pw";
  let state = null;
  let busy = false;

  const css = `
  .cg-panel{margin:.4rem .5rem .6rem;padding:.5rem .6rem;border-radius:.4rem;background:rgba(0,0,0,.18);font-size:.75rem}
  .cg-row{display:flex;align-items:center;justify-content:space-between;gap:.5rem;margin:.25rem 0}
  .cg-name{flex:1}
  .cg-until{opacity:.7;font-size:.7rem;margin-right:.3rem}
  .cg-sw{position:relative;width:2.4rem;height:1.3rem;border-radius:1rem;background:#7f1d1d;cursor:pointer;transition:.2s;flex:none}
  .cg-sw.on{background:#15803d}.cg-sw.busy{opacity:.5;cursor:wait}
  .cg-sw::after{content:"";position:absolute;top:.15rem;left:.15rem;width:1rem;height:1rem;border-radius:50%;background:#fff;transition:.2s}
  .cg-sw.on::after{left:1.25rem}
  .cg-dur{background:transparent;color:inherit;border:1px solid rgba(255,255,255,.25);border-radius:.3rem;font-size:.7rem;padding:.05rem .2rem}
  .cg-dur option{color:#000}
  .cg-pw{display:flex;gap:.3rem;margin-top:.4rem}
  .cg-pw input{flex:1;min-width:0;background:rgba(255,255,255,.08);color:inherit;border:1px solid rgba(255,255,255,.25);border-radius:.3rem;padding:.1rem .3rem;font-size:.7rem}
  .cg-msg{margin-top:.3rem;font-size:.7rem;opacity:.85}
  .cg-err{color:#fca5a5}`;

  function pw() {
    try { return sessionStorage.getItem(KEY); } catch (e) { return null; }
  }
  function setPw(v) {
    try { v ? sessionStorage.setItem(KEY, v) : sessionStorage.removeItem(KEY); } catch (e) {}
  }
  function hhmm(ts) {
    const d = new Date(ts * 1000);
    return d.toLocaleTimeString("pl-PL", { hour: "2-digit", minute: "2-digit" });
  }

  async function refresh() {
    try {
      const r = await fetch(GATE + "/api/state", { cache: "no-store" });
      state = await r.json();
    } catch (e) {
      state = null;
    }
    render();
  }

  async function toggle(host, on, minutes, panel) {
    const p = pw();
    if (!p) { msg(panel, "Podaj hasło, aby zmienić dostęp.", true); showPw(panel, true); return; }
    busy = true; render();
    try {
      const body = new URLSearchParams({ host });
      if (on) body.set("minutes", minutes);
      const r = await fetch(GATE + (on ? "/api/grant" : "/api/revoke"), {
        method: "POST",
        headers: { Authorization: "Basic " + btoa("owner:" + p) },
        body,
      });
      if (r.status === 401) { setPw(null); msg(panel, "Złe hasło.", true); showPw(panel, true); }
      else if (!r.ok) { msg(panel, "Błąd claude-gate: HTTP " + r.status, true); }
      else { state = await r.json(); msg(panel, on ? "Dostęp włączony." : "Dostęp wyłączony.", false); }
    } catch (e) {
      msg(panel, "claude-gate nie odpowiada (pve wyłączony?).", true);
    }
    busy = false; render();
  }

  function msg(panel, text, err) {
    const m = panel.querySelector(".cg-msg");
    if (m) { m.textContent = text; m.className = "cg-msg" + (err ? " cg-err" : ""); }
  }
  function showPw(panel, show) {
    const f = panel.querySelector(".cg-pw");
    if (f) f.style.display = show ? "flex" : "none";
  }

  function build(tile) {
    const panel = document.createElement("div");
    panel.className = "cg-panel";
    panel.addEventListener("click", (e) => e.stopPropagation());
    let html = "";
    for (const [h, label] of HOSTS) {
      html += `<div class="cg-row" data-host="${h}"><span class="cg-name">${label}</span>
        <span class="cg-until"></span>
        <select class="cg-dur" title="Na jak długo włączyć">
          <option value="60">1 h</option><option value="240">4 h</option><option value="eod">do końca dnia</option>
        </select>
        <span class="cg-sw" role="switch" tabindex="0"></span></div>`;
    }
    html += `<div class="cg-pw" style="display:none"><input type="password" placeholder="hasło właściciela" autocomplete="off">
      <button class="cg-dur" type="button">OK</button></div><div class="cg-msg"></div>`;
    panel.innerHTML = html;
    panel.querySelectorAll(".cg-row").forEach((row) => {
      const sw = row.querySelector(".cg-sw");
      const go = () => {
        if (busy || !state) return;
        const h = row.dataset.host;
        const on = !(state.hosts && state.hosts[h] && state.hosts[h].enabled);
        toggle(h, on, row.querySelector(".cg-dur").value, panel);
      };
      sw.addEventListener("click", go);
      sw.addEventListener("keydown", (e) => { if (e.key === " " || e.key === "Enter") { e.preventDefault(); go(); } });
    });
    const input = panel.querySelector(".cg-pw input");
    const save = () => { if (input.value) { setPw(input.value); input.value = ""; showPw(panel, false); msg(panel, "Hasło zapamiętane w tej karcie — kliknij przełącznik.", false); } };
    panel.querySelector(".cg-pw button").addEventListener("click", save);
    input.addEventListener("keydown", (e) => { if (e.key === "Enter") save(); });
    // Panel trafia do karty kafelka: przy równych wysokościach kafelków (useEqualHeights)
    // element doklejony za kartą wystawałby na kafelek poniżej.
    (tile.querySelector(".service-card") || tile).appendChild(panel);
    return panel;
  }

  function render() {
    const tile = document.querySelector(TILE);
    if (!tile) return;
    const panel = tile.querySelector(".cg-panel") || build(tile);
    if (!pw()) showPw(panel, true);
    panel.querySelectorAll(".cg-row").forEach((row) => {
      const h = row.dataset.host;
      const sw = row.querySelector(".cg-sw");
      const info = state && state.hosts ? state.hosts[h] : null;
      sw.classList.toggle("on", !!(info && info.enabled));
      sw.classList.toggle("busy", busy || !state);
      sw.setAttribute("aria-checked", info && info.enabled ? "true" : "false");
      row.querySelector(".cg-until").textContent = info && info.enabled ? "do " + hhmm(info.until) : "";
      row.querySelector(".cg-dur").style.display = info && info.enabled ? "none" : "";
    });
    // Kafelek bywa narysowany, zanim claude-gate odpowie — komunikat znika, gdy stan dotrze.
    if (!state) { msg(panel, "claude-gate nie odpowiada (pve wyłączony?).", true); panel.dataset.nostate = "1"; }
    else if (panel.dataset.nostate) { msg(panel, "", false); delete panel.dataset.nostate; }
  }

  function init() {
    if (!document.getElementById("cg-style")) {
      const s = document.createElement("style");
      s.id = "cg-style"; s.textContent = css;
      document.head.appendChild(s);
    }
    refresh();
    setInterval(refresh, 30000);
    // Homepage (React) potrafi przerysować kafelek — dokładamy panel ponownie, gdy zniknie.
    new MutationObserver(() => {
      const t = document.querySelector(TILE);
      if (t && !t.querySelector(".cg-panel")) render();
    }).observe(document.body, { childList: true, subtree: true });
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init);
  else init();
})();
