// Adresy API zależne od tego, jak otwarto panel (HOM-337). Pod https://lab.home:3000 (Caddy w CT 107,
// logowanie grupą admin) przeglądarka nie wczyta http://, więc hoststats i claude-gate idą przez
// bloki Caddy https://lab.home:8080 i :8765; w LAN po http:// zostają stare adresy. Ramki wykresów
// z services.yaml (http://192.168.51.26:8080/wykres/…) przepisujemy na https po ich pojawieniu się.
window.HL_HTTPS = location.protocol === "https:";
window.HL_HOSTSTATS = window.HL_HTTPS ? "https://lab.home:8080" : "http://192.168.51.26:8080";
window.HL_GATE = window.HL_HTTPS ? "https://lab.home:8765" : "http://192.168.51.10:8765";
(function () {
  if (!window.HL_HTTPS) return;
  const LAN = "http://192.168.51.26:8080/";
  function fix() {
    document.querySelectorAll('iframe[src^="' + LAN + '"]').forEach((f) => {
      f.src = window.HL_HOSTSTATS + "/" + f.getAttribute("src").slice(LAN.length);
    });
  }
  function start() {
    fix();
    new MutationObserver(fix).observe(document.body, { childList: true, subtree: true });
  }
  if (document.body) start();
  else document.addEventListener("DOMContentLoaded", start);
})();

// Świeży wygląd po wdrożeniu (HOM-300). Homepage podaje custom.css i custom.js bez Cache-Control
// i bez wersji w adresie, więc Safari na iPhonie potrafi trzymać stary custom.css przy nowym
// custom.js (białe kwadraty w pasku, sklejone adresy). Po załadowaniu strony pobieramy oba pliki
// z rewalidacją (ETag; to też odświeża pamięć podręczną na następne wejście) i jeśli reguły CSS
// różnią się od tych na stronie, wstawiamy świeże jako <style>, a stary arkusz wyłączamy.
(function () {
  const CSS = "/api/config/custom.css";
  const JS = "/api/config/custom.js";

  function rules(sheet) {
    return Array.from(sheet.cssRules, (r) => r.cssText).join("\n");
  }

  async function check() {
    fetch(JS, { cache: "no-cache" }).catch(() => {});
    let text;
    try {
      const r = await fetch(CSS, { cache: "no-cache" });
      if (!r.ok) return;
      text = await r.text();
    } catch (e) {
      return;
    }
    const old = Array.from(document.styleSheets).find((s) => s.href && new URL(s.href).pathname === CSS);
    if (!old || typeof CSSStyleSheet === "undefined") return;
    try {
      const fresh = new CSSStyleSheet();
      fresh.replaceSync(text);
      if (rules(fresh) === rules(old)) return;
    } catch (e) {
      return; // stara przeglądarka: zostaje to, co jest
    }
    let style = document.getElementById("hl-css-fresh");
    if (!style) {
      style = document.createElement("style");
      style.id = "hl-css-fresh";
      document.head.appendChild(style);
    }
    style.textContent = text;
    old.disabled = true;
  }

  if (document.readyState === "complete") check();
  else window.addEventListener("load", check);
})();

// Stare adresy stron: /#kopie, /#aktualizacje → /#kopie-i-aktualizacje, /#ai → /#agenci (HOM-240),
// /#aplikacje → /#media-i-pliki, /#automatyzacje → /#dokumenty (HOM-292).
// Homepage wybiera stronę z hasha tylko przy starcie, więc po podmianie klikamy jej przycisk w menu.
(function () {
  const OLD = {
    "#kopie": "Kopie i aktualizacje",
    "#aktualizacje": "Kopie i aktualizacje",
    "#ai": "Agenci",
    "#aplikacje": "Media i pliki",
    "#automatyzacje": "Dokumenty",
  };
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

// Liczniki przy pozycjach menu (HOM-138, HOM-292): ile spraw czeka na stronie Start, Finanse,
// Dokumenty, Zdrowie, Infrastruktura, Kopie i aktualizacje.
// Dane: hoststats GET /api/summary (pole „menu”). Bez odpowiedzi liczniki znikają, panel działa dalej.
(function () {
  const SUMMARY = window.HL_HOSTSTATS + "/api/summary";
  let menu = {};

  // Licznik w dowolnym elemencie (też „Więcej” i jego arkusz na telefonie, HOM-241).
  function setBadge(el, info) {
    let badge = el.querySelector(".hl-badge");
    if (!info || !info.n) { if (badge) badge.remove(); return; }
    if (!badge) {
      badge = document.createElement("span");
      badge.className = "hl-badge";
      el.appendChild(badge);
    }
    const text = String(info.n);
    if (badge.textContent !== text) badge.textContent = text;
    if (badge.dataset.level !== String(info.poziom)) badge.dataset.level = String(info.poziom);
    const title = info.poziom === 2 ? "awaria" : info.poziom === 1 ? "do sprawdzenia" : "czeka";
    if (badge.title !== title) badge.title = title;
  }
  window.hlSetBadge = setBadge;

  function paint() {
    document.querySelectorAll('#myTab button[role="tab"]').forEach((btn) => {
      setBadge(btn, menu[btn.id.replace(/-tab$/, "")]);
    });
    window.hlMenu = menu;
    document.dispatchEvent(new Event("hl-menu"));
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

// Tablet i telefon (HOM-241, HOM-292): krótszy dolny pasek z „Więcej”, zwijane długie listy
// w kafelkach, meta dla ikony na ekranie początkowym iPhone'a. Wygląd w custom.css.
// <html data-hl-tab> = otwarta strona: kolor dziedziny i siatka ikon na stronie Media i pliki.
(function () {
  const ROOT = document.documentElement;
  // Strony schowane w „Więcej” poniżej 1024 px; w pasku zostają Start, Media, Dom i Finanse.
  const MORE = ["Kredyty i pożyczki", "Dokumenty", "Zdrowie", "Infrastruktura", "Kopie i aktualizacje", "Agenci", "Audyt", "Linki"];
  const FOLD_FROM = 5; // lista z tyloma wierszami lub więcej pokazuje 3 (custom.css)
  const NO_FOLD = ["Stan homelabu"]; // podsumowanie na Start zawsze w całości
  const SEARCH_BTN = "button.fixed.rounded-full.z-40"; // lupa szybkiego wyszukiwania Homepage
  const SEARCH_ICON = 'url("https://cdn.jsdelivr.net/npm/@mdi/svg@7.4.47/svg/magnify.svg")';

  function meta() {
    [
      ["apple-mobile-web-app-capable", "yes"],
      ["apple-mobile-web-app-status-bar-style", "black"],
      ["apple-mobile-web-app-title", "Homelab"],
    ].forEach(([name, content]) => {
      if (document.querySelector('meta[name="' + name + '"]')) return;
      const m = document.createElement("meta");
      m.name = name;
      m.content = content;
      document.head.appendChild(m);
    });
  }

  function current() {
    const b = document.querySelector('#myTab button[role="tab"][aria-selected="true"]');
    return b ? b.id.replace(/-tab$/, "") : "";
  }

  function moreBadge() {
    const menu = window.hlMenu || {};
    let n = 0;
    let poziom = 0;
    MORE.forEach((t) => {
      const i = menu[t];
      if (i && i.n) { n += i.n; poziom = Math.max(poziom, i.poziom || 0); }
    });
    return { n, poziom };
  }

  function badge(el, info) {
    if (window.hlSetBadge) window.hlSetBadge(el, info);
  }

  function closeSheet() {
    ["hl-sheet", "hl-sheet-back"].forEach((id) => {
      const el = document.getElementById(id);
      if (el) el.remove();
    });
    const btn = document.getElementById("hl-more");
    if (btn) btn.setAttribute("aria-expanded", "false");
  }

  function sheetItem(label, icon, onClick) {
    const b = document.createElement("button");
    b.type = "button";
    b.className = "hl-sheet-item";
    b.style.setProperty("--hl-icon", icon);
    const span = document.createElement("span");
    span.textContent = label;
    b.appendChild(span);
    b.addEventListener("click", () => { closeSheet(); onClick(); });
    return b;
  }

  function openSheet() {
    closeSheet();
    const back = document.createElement("div");
    back.id = "hl-sheet-back";
    back.addEventListener("click", closeSheet);
    const sheet = document.createElement("div");
    sheet.id = "hl-sheet";
    sheet.setAttribute("role", "dialog");
    sheet.setAttribute("aria-label", "Więcej stron");
    const cur = current();
    const menu = window.hlMenu || {};
    MORE.forEach((t) => {
      const tab = document.getElementById(t + "-tab");
      if (!tab) return;
      const icon = getComputedStyle(tab).getPropertyValue("--hl-icon").trim();
      const item = sheetItem(t, icon, () => { tab.click(); window.scrollTo(0, 0); });
      if (t === cur) item.setAttribute("aria-current", "page");
      badge(item, menu[t]);
      sheet.appendChild(item);
    });
    const search = document.querySelector(SEARCH_BTN);
    if (search) sheet.appendChild(sheetItem("Szukaj w panelu", SEARCH_ICON, () => search.click()));
    document.body.append(back, sheet);
    document.getElementById("hl-more").setAttribute("aria-expanded", "true");
    const first = sheet.querySelector("button");
    if (first) first.focus();
  }

  function ensureMore() {
    const tabs = document.getElementById("tabs");
    if (!tabs || !document.getElementById("myTab")) return;
    let btn = document.getElementById("hl-more");
    if (!btn) {
      btn = document.createElement("button");
      btn.id = "hl-more";
      btn.type = "button";
      btn.textContent = "Więcej";
      btn.setAttribute("aria-haspopup", "dialog");
      btn.setAttribute("aria-expanded", "false");
      btn.addEventListener("click", () => (document.getElementById("hl-sheet") ? closeSheet() : openSheet()));
      tabs.appendChild(btn);
    }
    ROOT.classList.add("hl-more");
    const active = MORE.includes(current());
    if (btn.classList.contains("hl-active") !== active) btn.classList.toggle("hl-active", active);
    badge(btn, moreBadge());
  }

  function foldLabel(li, btn) {
    const list = li.querySelector(".service-container > .flex-col");
    const n = list ? list.children.length : 0;
    const text = li.dataset.hlFold === "open" ? "Zwiń" : "Pokaż wszystkie (" + n + ")";
    if (btn.textContent !== text) btn.textContent = text;
    btn.setAttribute("aria-expanded", li.dataset.hlFold === "open" ? "true" : "false");
  }

  function fold() {
    document.querySelectorAll("li.service").forEach((li) => {
      if (NO_FOLD.includes(li.dataset.name)) return;
      const list = li.querySelector(".service-container > .flex-col");
      let btn = li.querySelector(".hl-fold-btn");
      if (!list || list.children.length < FOLD_FROM) {
        if (btn) btn.remove();
        if (li.dataset.hlFold) delete li.dataset.hlFold;
        return;
      }
      if (!li.dataset.hlFold) li.dataset.hlFold = "closed";
      if (!btn) {
        btn = document.createElement("button");
        btn.type = "button";
        btn.className = "hl-fold-btn";
        btn.addEventListener("click", (e) => {
          e.stopPropagation();
          li.dataset.hlFold = li.dataset.hlFold === "open" ? "closed" : "open";
          foldLabel(li, btn);
        });
      }
      // Zaraz pod listą, przed dodatkami innych skryptów (np. przełączniki w kafelku Claude).
      const box = list.closest(".service-container") || list;
      if (box.nextElementSibling !== btn) box.after(btn);
      foldLabel(li, btn);
    });
  }

  function update() {
    const tab = current();
    if (ROOT.dataset.hlTab !== tab) ROOT.dataset.hlTab = tab;
    ensureMore();
    fold();
  }

  let queued = false;
  function schedule() {
    if (queued) return;
    queued = true;
    requestAnimationFrame(() => { queued = false; update(); });
  }

  function init() {
    meta();
    update();
    document.addEventListener("hl-menu", schedule);
    document.addEventListener("keydown", (e) => { if (e.key === "Escape") closeSheet(); });
    window.matchMedia("(max-width: 1023.98px)").addEventListener("change", closeSheet);
    // React przerysowuje menu i kafelki (zmiana strony, odświeżenie list) — poprawiamy po każdej zmianie.
    new MutationObserver(schedule).observe(document.body, {
      childList: true,
      subtree: true,
      attributes: true,
      attributeFilter: ["aria-selected"],
    });
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init);
  else init();
})();

// Adresy aplikacji (HOM-292): pod opisem kafelka adres w domu (IP:port) i adres Tailscale.
// Dane: pola `lan` i `tailscale` kafelków w services.yaml, które Homepage oddaje w /api/services.
// „trasa” = poza domem działa ten sam adres LAN przez trasę podsieci pve; „brak” = tylko Tailscale.
(function () {
  let addrs = null;

  function collect(groups, out) {
    (groups || []).forEach((g) => {
      (g.services || []).forEach((s) => {
        if (s.lan || s.tailscale) out[s.name] = { lan: String(s.lan || ""), ts: String(s.tailscale || "") };
      });
      collect(g.groups, out);
    });
    return out;
  }

  function link(text, href, cls, title) {
    const el = document.createElement(href ? "a" : "span");
    el.className = cls;
    el.textContent = text;
    el.title = title;
    if (href) {
      el.href = href;
      el.target = "_blank";
      el.rel = "noopener";
      el.addEventListener("click", (e) => e.stopPropagation());
    }
    return el;
  }

  function lanHref(lan) {
    return /^[a-z]+:\/\//.test(lan) ? lan : "http://" + lan;
  }

  function build(a) {
    const box = document.createElement("div");
    box.className = "hl-addr";
    if (a.lan && a.lan !== "brak") {
      box.appendChild(link(a.lan.replace(/^https?:\/\//, ""), lanHref(a.lan), "hl-addr-lan", "W domu: " + a.lan));
    } else {
      box.appendChild(link("tylko Tailscale", null, "hl-addr-lan hl-addr-none", "Ta aplikacja nie ma adresu w sieci domowej"));
    }
    if (a.ts === "trasa") {
      box.appendChild(link("ten sam adres", null, "hl-addr-ts hl-addr-none",
        "Tailscale: poza domem działa ten sam adres przez trasę podsieci pve"));
    } else if (a.ts) {
      const host = a.ts.replace(/^https?:\/\//, "");
      box.appendChild(link(host, "https://" + host, "hl-addr-ts", "Tailscale: https://" + host));
    }
    box.dataset.key = a.lan + "|" + a.ts;
    return box;
  }

  // Widżet tej samej usługi (np. „Terminy z dokumentów” przy Paperless) nie powtarza adresu
  // (HOM-300): w grupie adres dostaje tylko pierwszy kafelek z danym adresem.
  function paint() {
    if (!addrs) return;
    const seen = new Map();
    document.querySelectorAll("li.service[data-name]").forEach((li) => {
      const a = addrs[li.dataset.name];
      if (!a) return;
      const card = li.querySelector(".service-card");
      const title = card && card.querySelector(".service-title");
      if (!title) return;
      const old = card.querySelector(".hl-addr");
      const group = li.closest(".services-group") || document.body;
      if (!seen.has(group)) seen.set(group, new Set());
      const keys = seen.get(group);
      if (keys.has(a.lan + "|" + a.ts)) {
        if (old) old.remove();
        return;
      }
      keys.add(a.lan + "|" + a.ts);
      if (old && old.dataset.key === a.lan + "|" + a.ts && old.previousElementSibling === title) return;
      if (old) old.remove();
      title.after(build(a));
    });
  }

  let queued = false;
  function schedule() {
    if (queued) return;
    queued = true;
    requestAnimationFrame(() => { queued = false; paint(); });
  }

  async function init() {
    try {
      const r = await fetch("/api/services", { cache: "no-store" });
      addrs = collect(await r.json(), {});
    } catch (e) {
      return; // bez danych panel działa jak dawniej, tylko bez adresów
    }
    paint();
    new MutationObserver(schedule).observe(document.body, { childList: true, subtree: true });
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init);
  else init();
})();

// Przełączniki dostępu agenta Claude do hostów (HOM-40).
// Dokleja do kafelka „Claude” (strona Agenci) przełączniki, które wywołują claude-gate na pve.
// Hasło właściciela trzymane jest tylko w sessionStorage tej karty przeglądarki.
(function () {
  const GATE = window.HL_GATE;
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

// Przyciski „Włącz” / „Wyłącz” na kafelku „ASUS PVE” (HOM-272).
// POST /api/asus w claude-gate (hasło właściciela, to samo co przełączniki Claude);
// zlecenie wykonuje usługa asus-zasilanie na pve: WoL albo pve-op asus-poweroff z jego blokadami.
(function () {
  const GATE = window.HL_GATE;
  const TILE = 'li.service[data-name="ASUS PVE"]';
  const KEY = "claude-gate-pw";
  const NAMES = { wlacz: "Włącz", wylacz: "Wyłącz" };
  let last = null;      // odpowiedź GET /api/asus
  let busy = false;
  let timer = null;

  const css = `
  .az-panel{margin:.4rem .5rem .6rem;padding:.5rem .6rem;border-radius:.4rem;background:rgba(0,0,0,.18);font-size:.75rem}
  .az-row{display:flex;gap:.5rem}
  .az-btn{flex:1;min-height:2.2rem;border-radius:.4rem;border:1px solid rgba(255,255,255,.25);color:#fff;font-weight:600;font-size:.8rem;cursor:pointer}
  .az-on{background:#15803d}.az-off{background:#7f1d1d}
  .az-btn[disabled]{opacity:.5;cursor:wait}
  .az-pw{display:flex;gap:.3rem;margin-top:.4rem}
  .az-pw input{flex:1;min-width:0;background:rgba(255,255,255,.08);color:inherit;border:1px solid rgba(255,255,255,.25);border-radius:.3rem;padding:.2rem .3rem;font-size:.75rem}
  .az-pw button{background:transparent;color:inherit;border:1px solid rgba(255,255,255,.25);border-radius:.3rem;font-size:.75rem;padding:0 .5rem}
  .az-msg{margin-top:.35rem;font-size:.72rem;opacity:.9}
  .az-err{color:#fca5a5}`;

  function pw() { try { return sessionStorage.getItem(KEY); } catch (e) { return null; } }
  function setPw(v) { try { v ? sessionStorage.setItem(KEY, v) : sessionStorage.removeItem(KEY); } catch (e) {} }
  function hhmm(ts) { return new Date(ts * 1000).toLocaleTimeString("pl-PL", { hour: "2-digit", minute: "2-digit" }); }
  const pending = () => !!(last && (last.oczekuje || (last.wynik && last.wynik.stan === "w toku")));

  function schedule() {
    clearTimeout(timer);
    timer = setTimeout(refresh, pending() ? 3000 : 30000);
  }

  async function refresh() {
    try {
      const r = await fetch(GATE + "/api/asus", { cache: "no-store" });
      last = r.ok ? await r.json() : null;
    } catch (e) { last = null; }
    render();
    schedule();
  }

  async function send(action, panel) {
    const p = pw();
    if (!p) { msg(panel, "Podaj hasło właściciela.", true); showPw(panel, true); return; }
    if (action === "wylacz" && !confirm("Wyłączyć ASUS-a? Nie wyłączy się, gdy trwa kopia albo zadanie PBS.")) return;
    busy = true; render();
    try {
      const r = await fetch(GATE + "/api/asus", {
        method: "POST",
        headers: { Authorization: "Basic " + btoa("owner:" + p) },
        body: new URLSearchParams({ akcja: action }),
      });
      if (r.status === 401) { setPw(null); msg(panel, "Złe hasło.", true); showPw(panel, true); }
      else if (r.status === 409) { msg(panel, "Poprzednie polecenie jeszcze czeka — chwilę.", true); }
      else if (!r.ok) { msg(panel, "Błąd claude-gate: HTTP " + r.status, true); }
      else { last = await r.json(); msg(panel, NAMES[action] + ": przyjęte, wykonuję…", false); }
    } catch (e) {
      msg(panel, "claude-gate nie odpowiada (Lenovo wyłączony?).", true);
    }
    busy = false; render(); schedule();
  }

  function msg(panel, text, err) {
    const m = panel.querySelector(".az-msg");
    if (m) { m.textContent = text; m.className = "az-msg" + (err ? " az-err" : ""); }
  }
  function showPw(panel, show) {
    const f = panel.querySelector(".az-pw");
    if (f) f.style.display = show ? "flex" : "none";
  }

  function build(tile) {
    const panel = document.createElement("div");
    panel.className = "az-panel";
    panel.addEventListener("click", (e) => e.stopPropagation());
    panel.innerHTML = `<div class="az-row">
        <button type="button" class="az-btn az-on" data-akcja="wlacz">Włącz</button>
        <button type="button" class="az-btn az-off" data-akcja="wylacz">Wyłącz</button></div>
      <div class="az-pw" style="display:none"><input type="password" placeholder="hasło właściciela" autocomplete="off">
        <button type="button">OK</button></div><div class="az-msg"></div>`;
    panel.querySelectorAll(".az-btn").forEach((b) =>
      b.addEventListener("click", () => { if (!busy && !pending()) send(b.dataset.akcja, panel); }));
    const input = panel.querySelector(".az-pw input");
    const save = () => { if (input.value) { setPw(input.value); input.value = ""; showPw(panel, false); msg(panel, "Hasło zapamiętane w tej karcie — kliknij przycisk.", false); } };
    panel.querySelector(".az-pw button").addEventListener("click", save);
    input.addEventListener("keydown", (e) => { if (e.key === "Enter") save(); });
    (tile.querySelector(".service-card") || tile).appendChild(panel);
    return panel;
  }

  function render() {
    const tile = document.querySelector(TILE);
    if (!tile) return;
    const panel = tile.querySelector(".az-panel") || build(tile);
    const wait = busy || pending();
    panel.querySelectorAll(".az-btn").forEach((b) => { b.disabled = wait; });
    if (busy) return;
    const w = last && last.wynik;
    if (last && last.oczekuje) msg(panel, "Polecenie czeka na wykonanie…", false);
    else if (w) msg(panel, `${NAMES[w.akcja] || w.akcja} · ${hhmm(w.ts)} · ${w.komunikat}`, w.stan === "blad" || w.stan === "odmowa");
    else if (!last) msg(panel, "claude-gate nie odpowiada (Lenovo wyłączony?).", true);
  }

  function init() {
    if (!document.getElementById("az-style")) {
      const s = document.createElement("style");
      s.id = "az-style"; s.textContent = css;
      document.head.appendChild(s);
    }
    refresh();
    new MutationObserver(() => {
      const t = document.querySelector(TILE);
      if (t && !t.querySelector(".az-panel")) render();
    }).observe(document.body, { childList: true, subtree: true });
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init);
  else init();
})();

// Kafelki banków na stronie Finanse (HOM-537): jeden kafelek na każdy plik banku w bank-sync
// (Enable Banking), więc nowo podłączony bank pojawia się sam. Dane: hoststats GET /api/finanse/banki.
// Wstawiane na początek grupy „Import z banków” (kotwica: kafelek „Enable Banking — panel”).
// Logo: hoststats /logo/<id>.svg (LOGO w hoststats/dziedziny/wspolne.py, bez serwerów zewnętrznych;
// nieznany id = ogólny bank). window.hlLogo(id, nazwa) zwraca taki <img> dla innych kafelków (HOM-536).
(function () {
  const HOSTSTATS = window.HL_HOSTSTATS;
  const API = HOSTSTATS + "/api/finanse/banki";
  const ANCHOR = 'li.service[data-name="Enable Banking — panel"]';
  const HREF = "https://finanse.tail5ef6d5.ts.net:8443";
  // Te same klasy co kafelek Homepage (Tailwind z paczki Homepage), więc wygląda jak natywny.
  const CARD = "h-[calc(100%-0.5rem)] shadow-md shadow-theme-900/10 dark:shadow-theme-900/20 transition-all mb-2 p-1 rounded-md font-medium text-theme-700 dark:text-theme-200 dark:hover:text-theme-300 bg-theme-100/20 hover:bg-theme-300/20 dark:bg-white/5 dark:hover:bg-white/10 relative overflow-clip service-card";
  const ROW = "bg-theme-200/50 dark:bg-theme-900/20 rounded-sm m-1 flex-1 flex flex-row items-center justify-between p-1 text-xs";
  let banks = null;
  let key = "";

  function el(tag, cls, text) {
    const e = document.createElement(tag);
    if (cls) e.className = cls;
    if (text != null) e.textContent = text;
    return e;
  }

  function logo(id, name) {
    const img = el("img", "hl-logo");
    img.alt = name || id;
    img.src = HOSTSTATS + "/logo/" + encodeURIComponent(id) + ".svg";
    return img;
  }
  window.hlLogo = logo;

  function link(cls) {
    const a = el("a", cls);
    a.href = HREF; a.target = "_blank"; a.rel = "noreferrer";
    return a;
  }

  function row(label, value, level) {
    const r = el("div", ROW);
    r.appendChild(el("div", "font-thin pl-2", label));
    const v = el("div", "font-bold mr-2 text-right hl-bank-val", value);
    if (level) v.dataset.level = String(level);
    r.appendChild(v);
    return r;
  }

  function tile(b) {
    const li = el("li", "service hl-bank");
    li.dataset.name = b.nazwa;
    li.dataset.level = String(b.poziom);
    const card = el("div", CARD);
    const title = el("div", "flex select-none z-0 service-title");
    const icon = link("shrink-0 flex items-center justify-center w-12 service-icon z-10 hl-bank-icon");
    icon.appendChild(logo(b.id, b.nazwa));
    const text = link("flex-1 flex items-center justify-between rounded-r-md service-title-text");
    const name = el("div", "flex-1 px-2 py-2 text-sm text-left z-10 service-name", b.nazwa);
    const desc = el("p", "text-theme-500 dark:text-theme-300 text-xs font-light service-description",
      `${b.stan} ${b.poziom === 0 ? "pobieranie działa" : b.powod}`);
    if (b.blad) desc.title = b.blad;
    name.appendChild(desc);
    text.appendChild(name);
    title.append(icon, text);
    const rows = el("div", "flex flex-col w-full");
    rows.appendChild(row("Nowe", b.nowe_txt, b.nowe > 0 ? "nowe" : 0));
    rows.appendChild(row("Pobrano", b.ostatnio_ok ? `${b.pobrano} · ostatnio OK ${b.ostatnio_ok}` : b.pobrano));
    rows.appendChild(row("Zgoda banku", b.zgoda || "—", b.zgoda_poziom));
    rows.appendChild(row("Saldo", b.saldo || "—", b.saldo_poziom));
    const box = el("div", "relative flex flex-row w-full service-container");
    box.appendChild(rows);
    card.append(title, box);
    li.appendChild(card);
    return li;
  }

  // Kafelek „Enable Banking — panel” (HOM-538): wszystkie banki ze zgodą, pod każdym konta
  // w Firefly (nazwa, najwyżej 4 ostatnie cyfry) i data końca zgody (⚠️ 14 dni przed końcem).
  function consents(anchor) {
    const card = anchor.querySelector(".service-card");
    if (!card) return;
    const old = card.querySelector(":scope > .hl-eb");
    if (old && old.dataset.key === key) return;
    if (old) old.remove();
    const box = el("div", "flex flex-col w-full hl-eb");
    box.dataset.key = key;
    if (!banks.length) box.appendChild(row("Banki", "brak podłączonych"));
    banks.forEach((b) => {
      const head = el("div", ROW + " hl-eb-bank");
      const who = el("div", "flex items-center gap-2 pl-1");
      const img = logo(b.id, b.nazwa);
      img.classList.add("hl-logo-sm");
      who.append(img, el("span", "font-bold", b.nazwa));
      const v = el("div", "mr-2 text-right hl-bank-val", b.zgoda ? "zgoda " + b.zgoda : "zgoda —");
      if (b.zgoda_poziom) v.dataset.level = String(b.zgoda_poziom);
      head.append(who, v);
      box.appendChild(head);
      (b.konta && b.konta.length ? b.konta : ["brak przypisanych kont"]).forEach((k) =>
        box.appendChild(el("div", "font-thin text-xs pl-10 pr-2 hl-eb-konto", k)));
    });
    card.appendChild(box);
  }

  function paint() {
    if (!banks) return;
    const anchor = document.querySelector(ANCHOR);
    const list = anchor && anchor.parentElement;
    if (!list) return;
    consents(anchor);
    const have = list.querySelectorAll(":scope > li.hl-bank");
    if (list.dataset.hlBanks === key && have.length === banks.length) return;
    have.forEach((li) => li.remove());
    const first = list.firstElementChild;
    banks.forEach((b) => list.insertBefore(tile(b), first));
    list.dataset.hlBanks = key;
  }

  async function refresh() {
    try {
      const r = await fetch(API, { cache: "no-store" });
      banks = (await r.json()).banki || [];
    } catch (e) {
      return; // bez hoststats zostają poprzednie kafelki
    }
    key = JSON.stringify(banks);
    paint();
  }

  let queued = false;
  function init() {
    refresh();
    setInterval(refresh, 300000);
    // React przerysowuje grupę przy zmianie strony — kafelki wracają, gdy znikną.
    new MutationObserver(() => {
      if (queued) return;
      queued = true;
      requestAnimationFrame(() => { queued = false; paint(); });
    }).observe(document.body, { childList: true, subtree: true });
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init);
  else init();
})();

// Kafelek „Firefly III” (HOM-539): pod sumami (customapi „Na kontach”, „Karty kredytowe”) lista banków
// z logo i sumą, pod każdym bankiem konta z saldem w PLN (waluta obca: kwota w walucie ≈ PLN).
// Karta kredytowa = zadłużenie (żółte), nie środki. Dane: hoststats GET /api/finanse/salda.
(function () {
  const HOSTSTATS = window.HL_HOSTSTATS;
  const API = HOSTSTATS + "/api/finanse/salda";
  const ANCHOR = 'li.service[data-name="Firefly III"]';
  const ROW = "bg-theme-200/50 dark:bg-theme-900/20 rounded-sm m-1 flex-1 flex flex-row items-center justify-between p-1 text-xs";
  let data = null;
  let key = "";

  function el(tag, cls, text) {
    const e = document.createElement(tag);
    if (cls) e.className = cls;
    if (text != null) e.textContent = text;
    return e;
  }

  function logo(id, name) {
    if (window.hlLogo) return window.hlLogo(id, name);
    const img = el("img", "hl-logo");
    img.alt = name || id;
    img.src = HOSTSTATS + "/logo/" + encodeURIComponent(id) + ".svg";
    return img;
  }

  function paint() {
    if (!data) return;
    const card = document.querySelector(ANCHOR + " .service-card");
    if (!card) return;
    const old = card.querySelector(":scope > .hl-salda");
    if (old && old.dataset.key === key) return;
    if (old) old.remove();
    const box = el("div", "flex flex-col w-full hl-salda");
    box.dataset.key = key;
    if (data.blad) {
      const r = el("div", ROW + " hl-salda-stan");
      r.appendChild(el("div", "font-thin pl-2", data.stan));
      r.title = data.blad;
      box.appendChild(r);
    }
    (data.banki || []).forEach((b) => {
      const head = el("div", ROW + " hl-salda-bank");
      const who = el("div", "flex items-center gap-2 pl-1");
      const img = logo(b.id, b.nazwa);
      img.classList.add("hl-logo-sm");
      who.append(img, el("span", "font-bold", b.nazwa));
      head.append(who, el("div", "font-bold mr-2 text-right hl-salda-kwota", b.suma));
      box.appendChild(head);
      (b.konta || []).forEach((k) => {
        const r = el("div", "flex flex-row items-baseline justify-between gap-2 text-xs pl-10 pr-3 hl-salda-konto");
        r.appendChild(el("div", "font-thin hl-salda-nazwa", k.nazwa));
        const v = el("div", "text-right hl-salda-kwota", k.saldo);
        if (k.poziom) v.dataset.level = String(k.poziom);
        r.appendChild(v);
        box.appendChild(r);
      });
    });
    card.appendChild(box);
  }

  async function refresh() {
    try {
      const r = await fetch(API, { cache: "no-store" });
      data = await r.json();
    } catch (e) {
      return; // bez hoststats zostaje poprzednia lista
    }
    key = JSON.stringify(data.banki || []) + (data.blad || "");
    paint();
  }

  let queued = false;
  function init() {
    refresh();
    setInterval(refresh, 300000);
    // React przerysowuje kafelek przy zmianie strony — lista wraca, gdy zniknie.
    new MutationObserver(() => {
      if (queued) return;
      queued = true;
      requestAnimationFrame(() => { queued = false; paint(); });
    }).observe(document.body, { childList: true, subtree: true });
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init);
  else init();
})();

// Kafelki kredytów i pożyczek na stronie „Kredyty i pożyczki” (HOM-540): jeden kafelek na każde
// aktywne zobowiązanie w Firefly (kontener dokumenty liczy kwotę do spłaty, ratę i liczbę rat).
// Dane: hoststats GET /api/finanse/kredyty. Wstawiane za kafelkiem „Zobowiązania w Firefly”
// (kotwica). Kafelek otwiera transakcję salda początkowego w Firefly (tam ramka z umową
// z Paperless); obwódka logo: zielona = umowa jest, bursztynowa = brak umowy.
(function () {
  const HOSTSTATS = window.HL_HOSTSTATS;
  const API = HOSTSTATS + "/api/finanse/kredyty";
  const ANCHOR = 'li.service[data-name="Zobowiązania w Firefly"]';
  const CARD = "h-[calc(100%-0.5rem)] shadow-md shadow-theme-900/10 dark:shadow-theme-900/20 transition-all mb-2 p-1 rounded-md font-medium text-theme-700 dark:text-theme-200 dark:hover:text-theme-300 bg-theme-100/20 hover:bg-theme-300/20 dark:bg-white/5 dark:hover:bg-white/10 relative overflow-clip service-card";
  const ROW = "bg-theme-200/50 dark:bg-theme-900/20 rounded-sm m-1 flex-1 flex flex-row items-center justify-between p-1 text-xs";
  let loans = null;
  let key = "";
  const open = {};   // rozwinięte listy (id kredytu + nazwa) przeżywają odświeżenie co 5 min

  function el(tag, cls, text) {
    const e = document.createElement(tag);
    if (cls) e.className = cls;
    if (text != null) e.textContent = text;
    return e;
  }

  function logo(id, name) {
    if (window.hlLogo) return window.hlLogo(id, name);
    const img = el("img", "hl-logo");
    img.alt = name || id;
    img.src = HOSTSTATS + "/logo/" + encodeURIComponent(id) + ".svg";
    return img;
  }

  function link(cls, href) {
    const a = el("a", cls);
    if (/^https?:\/\//.test(href || "")) a.href = href;
    a.target = "_blank"; a.rel = "noreferrer";
    return a;
  }

  function row(label, value, cls, level) {
    const r = el("div", ROW);
    r.appendChild(el("div", "font-thin pl-2", label));
    const v = el("div", "font-bold mr-2 text-right hl-bank-val" + (cls ? " " + cls : ""), value);
    if (level) v.dataset.level = String(level);
    r.appendChild(v);
    return r;
  }

  function fold(title) {
    const d = el("details", "hl-loan-fold");
    d.appendChild(el("summary", "", title));
    // Kliknięcie w rozwijaną listę nie może otwierać Firefly ani przerysowywać kafelka.
    d.addEventListener("toggle", () => { open[d.dataset.key] = d.open; });
    return d;
  }

  function facts(list) {
    const d = fold("Szczegóły umowy");
    const dl = el("dl", "hl-loan-facts");
    list.forEach((f) => {
      dl.appendChild(el("dt", "", f.etykieta));
      const dd = el("dd", "");
      if (f.link) {
        const a = link("", f.link);
        a.textContent = f.wartosc;
        dd.appendChild(a);
      } else dd.textContent = f.wartosc;
      dl.appendChild(dd);
    });
    d.appendChild(dl);
    return d;
  }

  function plan(list) {
    const paid = list.filter((x) => x.status === "oplacona").length;
    const d = fold("Harmonogram rat · " + paid + " z " + list.length + " opłacone");
    const box = el("div", "hl-loan-plan");
    const t = el("table", "");
    const head = el("tr", "");
    ["Nr", "Termin", "Kwota", "Status"].forEach((h) => head.appendChild(el("th", "", h)));
    t.appendChild(head);
    let current = null;
    list.forEach((x) => {
      const tr = el("tr", "");
      tr.dataset.status = x.status;
      tr.appendChild(el("td", "", String(x.nr)));
      tr.appendChild(el("td", "", x.termin));
      const amount = el("td", "", x.kwota);
      if (x.opis) amount.title = x.opis;
      tr.appendChild(amount);
      const st = el("td", "");
      if (x.linki && x.linki.length) {
        x.linki.forEach((u, i) => {
          const a = link("", u);
          a.textContent = i ? " +" + (i + 1) : x.status_txt;
          a.title = "Transakcja w Firefly";
          st.appendChild(a);
        });
      } else st.textContent = x.status_txt + (x.opis ? " · " + x.opis : "");
      tr.appendChild(st);
      t.appendChild(tr);
      if (!current && x.status !== "oplacona") current = tr;
    });
    box.appendChild(t);
    d.appendChild(box);
    // Po rozwinięciu lista zaczyna się przy następnej racie (hipoteka ma ~50 wierszy).
    d.addEventListener("toggle", () => {
      if (d.open && current) box.scrollTop = Math.max(0, current.offsetTop - 3 * current.offsetHeight);
    });
    return d;
  }

  function tile(k) {
    const li = el("li", "service hl-loan");
    const full = (k.bank_nazwa ? k.bank_nazwa + " — " : "") + k.nazwa;
    li.dataset.name = full;
    li.dataset.umowa = k.umowa ? "1" : "0";
    const card = el("div", CARD);
    const title = el("div", "flex select-none z-0 service-title");
    const icon = link("shrink-0 flex items-center justify-center w-12 service-icon z-10 hl-bank-icon", k.link);
    icon.appendChild(logo(k.bank, k.bank_nazwa || k.bank));
    const text = link("flex-1 flex items-center justify-between rounded-r-md service-title-text", k.link);
    text.title = "Otwórz w Firefly transakcję z umową";
    const name = el("div", "flex-1 px-2 py-2 text-sm text-left z-10 service-name", full);
    name.appendChild(el("p", "text-theme-500 dark:text-theme-300 text-xs font-light service-description",
      k.numer || "zobowiązanie w Firefly"));
    text.appendChild(name);
    title.append(icon, text);
    const rows = el("div", "flex flex-col w-full");
    rows.appendChild(row("Do spłaty", k.zostalo, "hl-loan-left"));
    rows.appendChild(row("Pozostało", k.raty_txt));
    rows.appendChild(row("Rata", k.rata_txt));
    if (k.nastepna_txt) rows.appendChild(row("Następna rata", k.nastepna_txt, "", k.zalegle ? 2 : 0));
    if (k.splacono_txt) rows.appendChild(row("Spłacono", k.splacono_txt));
    rows.appendChild(row("Umowa", k.umowa_txt, "", k.umowa ? 0 : 1));
    (k.dokumenty || []).forEach((d) => {
      const a = link("hl-loan-doc", d.link);
      a.textContent = "📄 " + d.tytul;
      rows.appendChild(a);
    });
    // HOM-565: ostatni wyciąg z Paperlessa, harmonogram rat i szczegóły umowy (rozwijane).
    if (k.wyciag_txt !== undefined) {
      rows.appendChild(row("Ostatni wyciąg", k.wyciag ? k.wyciag.data : "brak w Paperless", "", k.wyciag ? 0 : 1));
      if (k.wyciag) {
        const a = link("hl-loan-doc", k.wyciag.link);
        a.textContent = "📄 " + k.wyciag.tytul + (k.wyciag.saldo ? " · " + k.wyciag.saldo : "");
        rows.appendChild(a);
      }
    }
    if ((k.szczegoly || []).length) rows.appendChild(facts(k.szczegoly));
    if ((k.harmonogram || []).length) rows.appendChild(plan(k.harmonogram));
    const box = el("div", "relative flex flex-row w-full service-container");
    box.appendChild(rows);
    card.append(title, box);
    li.appendChild(card);
    li.querySelectorAll("details.hl-loan-fold").forEach((d, i) => {
      d.dataset.key = k.id + ":" + i;
      if (open[d.dataset.key]) d.open = true;
    });
    return li;
  }

  function paint() {
    if (!loans) return;
    const anchor = document.querySelector(ANCHOR);
    const list = anchor && anchor.parentElement;
    if (!list) return;
    const have = list.querySelectorAll(":scope > li.hl-loan");
    if (list.dataset.hlLoans === key && have.length === loans.length) return;
    have.forEach((li) => li.remove());
    loans.forEach((k) => list.appendChild(tile(k)));
    list.dataset.hlLoans = key;
  }

  async function refresh() {
    try {
      const r = await fetch(API, { cache: "no-store" });
      loans = (await r.json()).kredyty || [];
    } catch (e) {
      return; // bez hoststats zostają poprzednie kafelki
    }
    key = JSON.stringify(loans);
    paint();
  }

  let queued = false;
  function init() {
    refresh();
    setInterval(refresh, 300000);
    // React przerysowuje grupę przy zmianie strony — kafelki wracają, gdy znikną.
    new MutationObserver(() => {
      if (queued) return;
      queued = true;
      requestAnimationFrame(() => { queued = false; paint(); });
    }).observe(document.body, { childList: true, subtree: true });
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init);
  else init();
})();

// Karty sieciowe Lenovo (HOM-649): pod kafelkiem „Lenovo PVE” rozwijana lista metryk każdej karty
// bond0 (USB 2,5 GbE i nic1) oraz bonda. Dane: hoststats GET /api/lacze (plik lacze.json strażnika
// łącza). Pola karta_1/karta_2 kafelka (customapi) pokazują stan; tutaj szczegóły do śledzenia.
(function () {
  const API = window.HL_HOSTSTATS + "/api/lacze";
  const TILE = 'li.service[data-name="Lenovo PVE"]';
  let data = null;
  let key = "";
  const open = {};   // rozwinięte listy przeżywają odświeżenie i przerysowanie kafelka

  function el(tag, cls, text) {
    const e = document.createElement(tag);
    if (cls) e.className = cls;
    if (text != null) e.textContent = text;
    return e;
  }

  function fold(id, title, rows) {
    const d = el("details", "hl-nic-fold");
    d.dataset.key = id;
    if (open[id]) d.open = true;
    d.appendChild(el("summary", "", title));
    const dl = el("dl", "hl-nic-facts");
    rows.forEach((m) => {
      dl.appendChild(el("dt", "", m.etykieta));
      const dd = el("dd", "", m.wartosc);
      if (m.poziom) dd.dataset.level = String(m.poziom);
      dl.appendChild(dd);
    });
    d.appendChild(dl);
    // Kliknięcie w listę nie otwiera Proxmoxa (link kafelka).
    d.addEventListener("click", (e) => e.stopPropagation());
    d.addEventListener("toggle", () => { open[id] = d.open; });
    return d;
  }

  function paint() {
    if (!data) return;
    const li = document.querySelector(TILE);
    const card = li && li.querySelector(".service-card");
    if (!card) return;
    const have = card.querySelector(":scope > .hl-nic");
    if (have && have.dataset.key === key) return;
    if (have) have.remove();
    const box = el("div", "hl-nic");
    box.dataset.key = key;
    (data.karty || []).forEach((k) => box.appendChild(fold(k.karta, "Metryki · " + k.tytul, k.metryki || [])));
    if ((data.bond_metryki || []).length) box.appendChild(fold("bond", "Metryki · " + (data.bond || "bond") + " i strażnik łącza", data.bond_metryki));
    if (box.children.length) card.appendChild(box);
  }

  async function refresh() {
    try {
      const r = await fetch(API, { cache: "no-store" });
      data = await r.json();
    } catch (e) {
      return; // bez hoststats zostaje poprzednia lista
    }
    key = JSON.stringify(data);
    paint();
  }

  let queued = false;
  function init() {
    refresh();
    setInterval(refresh, 60000);
    new MutationObserver(() => {
      if (queued) return;
      queued = true;
      requestAnimationFrame(() => { queued = false; paint(); });
    }).observe(document.body, { childList: true, subtree: true });
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init);
  else init();
})();
