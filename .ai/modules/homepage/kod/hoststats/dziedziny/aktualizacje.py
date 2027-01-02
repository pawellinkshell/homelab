"""Aktualizacje i strony szczegółów.

Aktualizacje (HOM-42, HOM-240): raporty update-report, WUD, wydania z GitHuba;
GET /api/updates/<usługa>, /api/updates/systemy, /api/updates/aplikacje, POST /api/report/<host>.

Szczegóły aktualizacji po kliknięciu wiersza (HOM-242): strona HTML GET /szczegoly/<pozycja>.
"""
import html
import json
import os
import re
import time
import urllib.error
import urllib.request

from .kopie import VZDUMP, read_vzdump
from .wspolne import (LOCK, MODULE_CONTAINER_TILES, MODULE_CONTAINER_TILES_109, MODULE_PINNED_BY,
                      MODULE_STACK_NAMES, PANEL_ORIGIN, TIMEOUT, db, level, names_txt, plural, when)


# --- aktualizacje (HOM-42) -------------------------------------------------------
# Raporty z hostów (update-report, POST), obrazy Docker z What's Up Docker
# i najnowsze wydania z GitHuba. Wynik: GET /api/updates/<usługa>.

REPORT_SOURCES = {"pve": "192.168.51.10", "pbs": "192.168.51.14"}  # host raportu -> jedyny dozwolony adres
REPORT_DIR = os.environ.get("HOSTSTATS_REPORTS", "/data/reports")
REPORT_MAX = 512 * 1024           # B — limit wielkości raportu
REPORT_STALE = 3 * 3600           # s — raport z pve starszy niż to: ostrzeżenie (timer co godzinę)
REPORT_MISSED = 2 * 3600          # s — ASUS włączony tyle bez raportu (od raportu lub od wybudzenia): raport nie dociera (HOM-1184)
AWAKE_GAP = 15 * 60              # s — przerwa w próbkach (co 60 s) dzieląca okresy pracy ASUS-a
WUD_URL = os.environ.get("WUD_URL", "http://192.168.51.12:8190")  # WUD w stosie metryki CT 101 (HOM-367)
WUD_KRYTYCZNE_URL = os.environ.get("WUD_KRYTYCZNE_URL", "")  # drugi WUD, w CT 109 (HOM-368); pusty = wyłączony
WUD_INTERVAL = 10 * 60            # s między odczytami WUD
GITHUB_INTERVAL = 6 * 3600        # s między odczytami wydań z GitHuba
GITHUB_REPOS = {"adguard": "AdGuardTeam/AdGuardHome", "haos": "home-assistant/operating-system"}

# Kafelek -> kontenery Docker (nazwy jak w `docker ps`); CT 101, a z CONTAINER_TILES_109 w CT 109.
# Kafelki stosów z module.yaml są w bloku generowanym w wspolne.py (HOM-1039); tu tylko sejf:
# jego manifest nie ma `ct` (HOM-1785).
RUNNER_CONTAINER_TILES = {"vaultwarden": ["vaultwarden-vaultwarden-1", "vaultwarden-tailscale-1"]}
CONTAINER_TILES = {**MODULE_CONTAINER_TILES, **RUNNER_CONTAINER_TILES}
# Kafelki, których kontenery są w CT 109 (sejf od HOM-370): wersje z WUD w CT 109.
RUNNER_CONTAINER_TILES_109 = {"vaultwarden"}
CONTAINER_TILES_109 = RUNNER_CONTAINER_TILES_109 | MODULE_CONTAINER_TILES_109
# Stos homepage działa w CT 109 (HOM-367): WUD widzi tylko CT 101, obrazy panelu aktualizuje Renovate.
# Kafelki CT (LXC_TILES, LXC_ON_ASUS, LXC_PLANNED) są w hoststats.py, bo tam czyta je
# .ai/platform/engine/checks/kod/check_homepage.py; hoststats.py wpisuje je tu przy starcie (ustaw_kontenery).
# Zmieniane tylko w miejscu, więc `from .aktualizacje import LXC_TILES` w innych modułach widzi to samo.
LXC_TILES = {}
LXC_ON_ASUS = set()
LXC_PLANNED = {}
UPDATE_TILES = {"lenovo", "asus", "adguard", "homeassistant", *CONTAINER_TILES}


def ustaw_kontenery(tiles, on_asus, planned):
    """Kafelki CT z hoststats.py: wiersze „Systemy”, /api/updates/ct<n> i szczegóły."""
    LXC_TILES.clear()
    LXC_TILES.update(tiles)
    LXC_ON_ASUS.clear()
    LXC_ON_ASUS.update(on_asus)
    LXC_PLANNED.clear()
    LXC_PLANNED.update(planned)
    UPDATE_TILES.update(tiles)


# Obrazy, których wersję wyznacza inna aplikacja — nie liczymy ich jako aktualizacji.
PINNED_BY = MODULE_PINNED_BY   # module.yaml hoststats.pinned

UPD = {"wud": None, "wud_ts": None, "wud_error": None, "wud109": None, "wud109_ts": None, "wud109_error": None, "github": {}, "github_ts": 0}


def load_report(host):
    try:
        with open(os.path.join(REPORT_DIR, f"{host}.json")) as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def save_report(host, raw):
    data = json.loads(raw)
    if not isinstance(data, dict) or data.get("host") != host:
        raise ValueError("raport innego hosta")
    data["received"] = time.time()
    os.makedirs(REPORT_DIR, exist_ok=True)
    tmp = os.path.join(REPORT_DIR, f".{host}.tmp")
    with open(tmp, "w") as f:
        json.dump(data, f)
    os.replace(tmp, os.path.join(REPORT_DIR, f"{host}.json"))


def github_latest(repo):
    req = urllib.request.Request(f"https://api.github.com/repos/{repo}/releases/latest",
                                 headers={"User-Agent": "homelab-hoststats", "Accept": "application/vnd.github+json"})
    with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
        return json.load(r).get("tag_name", "").lstrip("v") or None


def updates_collector():
    while True:
        try:
            req = urllib.request.Request(f"{WUD_URL}/api/containers",
                                         headers={"Authorization": f"Bearer {os.environ.get('HOSTSTATS_WUD_TOKEN', '')}"})
            with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
                items = json.load(r)
            with LOCK:
                UPD.update(wud={c.get("name"): c for c in items}, wud_ts=time.time(), wud_error=None)
        except Exception as e:
            with LOCK:
                UPD["wud_error"] = f"{type(e).__name__}: {e}"[:200]
        if WUD_KRYTYCZNE_URL:
            try:
                req = urllib.request.Request(
                    f"{WUD_KRYTYCZNE_URL}/api/containers",
                    headers={"Authorization": f"Bearer {os.environ.get('HOSTSTATS_WUD_KRYTYCZNE_TOKEN', '')}"})
                with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
                    items = json.load(r)
                with LOCK:
                    UPD.update(wud109={c.get("name"): c for c in items}, wud109_ts=time.time(), wud109_error=None)
            except Exception as e:
                with LOCK:
                    UPD["wud109_error"] = f"{type(e).__name__}: {e}"[:200]
        try:
            task = read_vzdump()
            with LOCK:
                VZDUMP.update(task=task, ts=time.time(), error=None)
        except Exception as e:
            with LOCK:
                VZDUMP["error"] = f"{type(e).__name__}: {e}"[:200]
        if time.time() - UPD["github_ts"] > GITHUB_INTERVAL:
            got = {}
            for key, repo in GITHUB_REPOS.items():
                try:
                    got[key] = github_latest(repo)
                except Exception:
                    pass
            with LOCK:
                UPD["github"].update(got)
                if len(got) == len(GITHUB_REPOS):
                    UPD["github_ts"] = time.time()
        time.sleep(WUD_INTERVAL)


def ver_key(v):
    return tuple(int(x) for x in re.findall(r"\d+", v or ""))


def newer(current, latest):
    if not current or not latest:
        return None
    a, b = ver_key(current), ver_key(latest)
    return b > a if a and b else latest != current


def n_pkgs(n):
    return f"{n} {plural(n, 'pakiet', 'pakiety', 'pakietów')}"


def awake_period(host):
    """(początek, koniec) ostatniego ciągu próbek hosta bez przerwy ponad AWAKE_GAP; None bez historii."""
    con = db()
    rows = [r[0] for r in con.execute("SELECT ts FROM samples WHERE host=? ORDER BY ts DESC LIMIT 1440", (host,))]
    con.close()
    if not rows:
        return None
    start = rows[0]
    for ts in rows[1:]:
        if start - ts > AWAKE_GAP:
            break
        start = ts
    return start, rows[0]


def render_host_updates(host, sleeps):
    rep = load_report(host)
    if not rep:
        return {"stan": "⚠️ brak raportu (update-report nie wysłał jeszcze danych)"}
    pk, kern, vers = rep.get("packages", {}), rep.get("kernel", {}), rep.get("versions", {})
    age = time.time() - rep.get("ts", 0)
    out = {}
    if "error" in pk:
        stan = f"⚠️ {pk['error']}"
    elif pk.get("count"):
        stan = f"🟠 {n_pkgs(pk['count'])} do aktualizacji" + (f", w tym {pk['security']} bezpieczeństwa"
                                                             if pk.get("security") else "")
    else:
        stan = "✅ aktualny"
    if kern.get("reboot_needed"):
        stan += f" · 🔄 restart (nowe jądro {kern.get('newest_installed')})"
    if age > REPORT_STALE and not sleeps:
        stan = f"⚠️ stary raport ({when(rep['ts'])}) · " + stan
    # Timer: 3 min po starcie (+ do 5 min losowo), potem co godzinę; liczone w ostatnim okresie pracy ASUS-a,
    # więc świeże wybudzenie z raportem z poprzedniej nocy nie ostrzega.
    period = awake_period("asus") if sleeps else None
    if period and period[1] - max(period[0], rep.get("ts", 0)) > REPORT_MISSED:
        stan = f"⚠️ raport nie dotarł mimo włączonego ASUS-a (ostatni {when(rep['ts'])}, ASUS widziany {when(period[1])}) · " + stan
    out["stan"] = stan
    wersja = [f"{name} {v}" for name, v in (("PVE", vers.get("pve-manager")),
                                             ("PBS", vers.get("proxmox-backup-server"))) if v]
    wersja.append(f"jądro {kern.get('running', '?')}")
    out["wersja"] = " · ".join(wersja)
    items = {i.get("name"): i for i in pk.get("items", [])}
    dost = [f"{name} {items[pkg]['new']}" for name, pkg in (("PVE", "pve-manager"), ("PBS", "proxmox-backup-server"))
            if pkg in items]
    out["dostepna"] = " · ".join(dost) if dost else ("—" if not pk.get("count") else "tylko pakiety Debiana / zależności")
    out["pakiety"] = names_txt(sorted(items))
    checked = f"lista apt {when(pk['checked'])}" if pk.get("checked") else "lista apt ?"
    out["sprawdzono"] = f"{checked} · raport {when(rep['ts'])}" + (" (ASUS włączany nocą)" if sleeps else "")
    out["okno"] = "sobota 10:00"
    return out


def render_lxc_updates(vmid):
    host = "pbs" if vmid in LXC_ON_ASUS else "pve"
    rep = load_report(host)
    if not rep:
        return {"stan": f"⚠️ brak raportu z {host}"}
    g = (rep.get("lxc") or {}).get(vmid)
    if g is None:
        if vmid in LXC_PLANNED:
            return {"stan": f"⚪ w przygotowaniu, celowo wyłączony ({LXC_PLANNED[vmid]})",
                    "sprawdzono": f"raport {when(rep['ts'])}"}
        return {"stan": "⚪ kontener nie działa (brak danych)", "sprawdzono": f"raport {when(rep['ts'])}"}
    n, sec = g.get("count", 0), g.get("security", 0)
    stan = "✅ aktualny" if not n else f"🟠 {n_pkgs(n)}" + (f", w tym {sec} bezpieczeństwa" if sec else "")
    # ASUS raportuje tylko w nocnym oknie, więc dzienny „stary raport” jest normalny.
    if time.time() - rep.get("ts", 0) > (UU_STALE if host == "pbs" else REPORT_STALE):
        stan = f"⚠️ stary raport ({when(rep['ts'])}) · " + stan
    uu = g.get("unattended") or {}
    if uu.get("reboot_required"):
        stan += " · 🔄 restart kontenera zalecany"
    return {"stan": stan, "wersja": g.get("os") or "?", "pakiety": names_txt(g.get("packages", []), n),
            # ASUS raportuje tylko w nocy: wiek przebiegu liczymy od raportu, nie od zegara (HOM-1190).
            "auto": unattended_label(uu, rep.get("ts") if host == "pbs" else None), "sprawdzono": f"raport {when(rep['ts'])}"}


UU_STALE = 36 * 3600  # przebieg codziennie ok. 05:30; dłuższa przerwa oznacza problem


def unattended_label(uu, now=None):
    """Ostatni przebieg unattended-upgrades (HOM-43)."""
    if not uu:
        return "⚪ brak danych"
    if not uu.get("installed"):
        return "⚪ nie zainstalowane"
    if not uu.get("enabled"):
        return "⚠️ zainstalowane, ale wyłączone"
    last = uu.get("last")
    if not last or not last.get("ts"):
        return "⏳ jeszcze nie działało (codziennie ok. 05:30)"
    t, res, n = last["ts"], last.get("result"), last.get("n_upgraded", 0)
    if res == "error":
        txt = f"⚠️ błąd {when(t)} (log w kontenerze)"
    elif res == "running":
        txt = f"⏳ w toku od {when(t)}"
    elif res == "nothing" or not n:
        txt = f"✅ {when(t)} · nic do zainstalowania"
    else:
        txt = f"✅ {when(t)} · zainstalowano {names_txt(last.get('upgraded', []), n, limit=3)}"
    if (now or time.time()) - t > UU_STALE:
        txt = "⚠️ dawno nie działało · " + txt
    return txt


def container_line(c):
    if c is None:
        return "⚪ brak w What's Up Docker"
    tag = (c.get("image", {}).get("tag") or {}).get("value", "?")
    if c.get("error"):
        return f"{tag} · ⚠️ {str(c['error'].get('message', c['error']))[:80]}"
    if not c.get("updateAvailable"):
        return f"{tag} ✅"
    kind = c.get("updateKind") or {}
    if kind.get("kind") == "digest":
        return f"{tag} → 🟠 nowy obraz pod tym samym tagiem"
    remote = kind.get("remoteValue") or (c.get("result") or {}).get("tag", "?")
    return f"{tag} → 🟠 {remote}"


def render_container_updates(tile):
    with LOCK:
        wud, ts, err = UPD["wud"], UPD["wud_ts"], UPD["wud_error"]
        if tile in CONTAINER_TILES_109:   # kontenery w CT 109: drugi WUD (HOM-368, HOM-370)
            wud, ts, err = UPD["wud109"], UPD["wud109_ts"], UPD["wud109_error"]
    if wud is None:
        return {"stan": f"⚠️ brak danych z What's Up Docker ({err or 'pierwszy odczyt'})"}
    out, pending = {}, 0
    for name in CONTAINER_TILES[tile]:
        c = wud.get(name)
        if name in PINNED_BY and c is not None:
            out[name] = f"{(c.get('image', {}).get('tag') or {}).get('value', '?').split('-')[0]} · {PINNED_BY[name]}"
            continue
        pending += bool(c and c.get("updateAvailable"))
        out[name] = container_line(c)
    stan = "✅ aktualne" if not pending else f"🟠 {pending} {plural(pending, 'obraz', 'obrazy', 'obrazów')} do aktualizacji"
    if err:
        stan = "⚠️ WUD nie odpowiada · " + stan
    out["stan"] = stan
    out["sprawdzono"] = when(ts)
    return out


def render_app_updates(current, latest_key, own_updater):
    with LOCK:
        latest = UPD["github"].get(latest_key)
    upd = newer(current, latest)
    if current is None:
        stan = "⚠️ nie odczytano wersji"
    elif upd is None:
        stan = "⚪ nie sprawdzono najnowszej wersji (GitHub)"
    else:
        stan = f"🟠 dostępna {latest}" if upd else "✅ aktualny"
    rep = load_report("pve")
    return {"stan": stan, "wersja": current or "?", "dostepna": latest or "?",
            "sprawdzono": f"raport {when(rep['ts'])}" if rep else "?"}


def render_updates(svc):
    if svc == "lenovo":
        return render_host_updates("pve", False)
    if svc == "asus":
        return render_host_updates("pbs", True)
    if svc in LXC_TILES:
        return render_lxc_updates(LXC_TILES[svc])
    if svc in CONTAINER_TILES:
        return render_container_updates(svc)
    rep = load_report("pve") or {}
    if svc == "adguard":
        return render_app_updates((rep.get("adguard") or {}).get("version"), "adguard",
                                  "")
    if svc == "homeassistant":
        # Raport ma systemy VM pod VMID; klucz `homeassistant` to kształt sprzed HOM-2239 (stary skrypt na pve).
        vm = (rep.get("vm") or {}).get("100") or rep.get("homeassistant") or {}
        return render_app_updates(vm.get("os_version"), "haos",
                                  "")
    return None


# --- kafelki zbiorcze aktualizacji (HOM-240) -------------------------------------
# Strona „Kopie i aktualizacje” ma dwa kafelki z wierszem na pozycję zamiast kafelka na usługę:
# GET /api/updates/systemy (hosty i każdy CT z LXC_TILES) i GET /api/updates/aplikacje (każdy stos
# Docker z etykiety compose w WUD, AdGuard Home i Home Assistant OS). Kafelki używają display:
# dynamic-list, więc nowy CT albo stos pojawia się sam. Pojedyncze /api/updates/<usługa> zostają.

RUNNER_STACK_NAMES = {"vaultwarden": "Vaultwarden"}
STACK_NAMES = {**MODULE_STACK_NAMES, **RUNNER_STACK_NAMES}


def compact(stan):
    """Short row text from a tile status line."""
    s = (stan or "").replace(" do aktualizacji", "")
    s = re.sub(r", w tym (\d+) bezpieczeństwa", r" (\1 bezp.)", s)
    s = re.sub(r" \(nowe jądro [^)]*\)", "", s)
    return s.replace("🔄 restart kontenera zalecany", "🔄 restart")


def systems_items():
    """Rows (name, text, details key) of the „Systemy” tile."""
    rows = []
    for svc, name in (("lenovo", "Lenovo PVE"), ("asus", "ASUS PVE/PBS")):
        r = render_updates(svc)
        ver = (r.get("wersja") or "").split(" · ")[0]
        rows.append((name, compact(r["stan"]) + (f" · {ver}" if ver and not ver.startswith("jądro") else ""), svc))
    lxc = {**((load_report("pbs") or {}).get("lxc") or {}), **((load_report("pve") or {}).get("lxc") or {})}
    for key, vmid in LXC_TILES.items():
        r = render_lxc_updates(vmid)
        name = f"CT {vmid} {(lxc.get(vmid) or {}).get('name') or ''}".strip()
        auto = r.get("auto", "")
        # Ikona zostaje, żeby summary_updates (level) liczył ostrzeżenie auto-poprawek w liczniku menu.
        rows.append((name, compact(r["stan"]) + (f" · auto-poprawki: {auto}" if level(auto) else ""), key))
    return rows


def systems_rows():
    return [(n, t) for n, t, _ in systems_items()]


def stack_line(project, items):
    pending, broken = [], []
    for name, c in sorted(items):
        if name in PINNED_BY:
            continue
        short = re.sub(r"-\d+$", "", name)
        if short.startswith(project) and len(short) > len(project) + 1:
            short = short[len(project) + 1:]
        if c.get("error"):
            broken.append(short)
        elif c.get("updateAvailable"):
            kind = c.get("updateKind") or {}
            to = ("nowy obraz" if kind.get("kind") == "digest"
                  else kind.get("remoteValue") or (c.get("result") or {}).get("tag", "?"))
            pending.append(f"{short} → {to}")
    if broken:
        return "⚠️ błąd odczytu: " + names_txt(broken, limit=2)
    return "🟠 " + names_txt(pending, limit=2) if pending else "✅ aktualne"


def apps_items():
    """Rows (name, text, details key or None) of the „Aplikacje” tile."""
    with LOCK:
        wud, ts, err = UPD["wud"], UPD["wud_ts"], UPD["wud_error"]
    rows = []
    if wud is None:
        rows.append(("Obrazy Docker", f"⚠️ brak danych z What's Up Docker ({err or 'pierwszy odczyt'})", None))
    else:
        if err:
            rows.append(("What's Up Docker", f"⚠️ nie odpowiada · dane z {when(ts)}", None))
        stacks = {}
        with LOCK:
            wud109, err109, ts109 = UPD["wud109"], UPD["wud109_error"], UPD["wud109_ts"]
        if WUD_KRYTYCZNE_URL and wud109 is None:
            rows.append(("What's Up Docker (CT 109)", f"⚠️ brak danych z CT 109 ({err109 or 'pierwszy odczyt'})", None))
        elif err109:
            rows.append(("What's Up Docker (CT 109)", f"⚠️ nie odpowiada · dane z {when(ts109)}", None))
        for name, c in {**wud, **(wud109 or {})}.items():
            # Bez projektu compose to kontener jednorazowy (np. podgląd zrzutów), nie stos z repo.
            project = (c.get("labels") or {}).get("com.docker.compose.project")
            if project:
                stacks.setdefault(project, []).append((name, c))
        rows += [(STACK_NAMES.get(p, p), stack_line(p, items), f"stos-{p}") for p, items in stacks.items()]
    for svc, name in (("adguard", "AdGuard Home"), ("homeassistant", "Home Assistant OS")):
        r = render_updates(svc)
        stan = r["stan"]
        if stan.startswith("🟠"):
            stan = f"🟠 {r['wersja']} → {r['dostepna']}"
        elif stan.startswith("✅"):
            stan = f"✅ {r['wersja']}"
        rows.append((name, stan, svc))
    return sorted(rows, key=lambda r: r[0].lower())


def apps_rows():
    return [(n, t) for n, t, _ in apps_items()]


def update_rows():
    """Every row of both summary tiles; the summary counts these."""
    return systems_rows() + apps_rows()


def render_rows(items, checked):
    """Tile rows; every row links to its details page (HOM-242), rows without details to the docs."""
    return {"pozycje": [{"nazwa": n, "stan": t, "link": detail_link(k) if k else UPDATES_DOC} for n, t, k in items]
            + [{"nazwa": "Sprawdzono", "stan": checked, "link": UPDATES_DOC}]}


def render_systems():
    rep, pbs = load_report("pve"), load_report("pbs")
    checked = " · ".join(f"{name} {when(r['ts'])}" for name, r in (("raport pve", rep), ("pbs", pbs)) if r) or "?"
    return render_rows(systems_items(), checked)


def render_apps():
    with LOCK:
        ts = UPD["wud_ts"]
    return render_rows(apps_items(), f"WUD {when(ts)}" if ts else "WUD ?")


DETAILS_BASE = os.environ.get("HOSTSTATS_PUBLIC", "http://192.168.51.26:8080")
UPDATES_DOC = "https://github.com/pawellinkshell/homelab/blob/main/.ai/platform/standards/updates/kod/README.md"


def detail_link(key):
    return f"{DETAILS_BASE}/szczegoly/{key}"


DETAIL_LABELS = (("stan", "Stan"), ("wersja", "Wersja"), ("dostepna", "Dostępna"), ("auto", "Auto-poprawki"),
                 ("okno", "Okno serwisowe"), ("sprawdzono", "Sprawdzono"))


def update_details(key):
    """(title, [(label, text)], [every package or container]) for /szczegoly/<key>, or None."""
    if key.startswith("stos-"):
        project = key[5:]
        with LOCK:
            wud = {**(UPD["wud"] or {}), **(UPD["wud109"] or {})}
        items = sorted((n, c) for n, c in wud.items()
                       if (c.get("labels") or {}).get("com.docker.compose.project") == project)
        if not items:
            return None
        lines = [f"{n}: {PINNED_BY[n]}" if n in PINNED_BY else f"{n}: {container_line(c)}" for n, c in items]
        return STACK_NAMES.get(project, project), [("Stan", stack_line(project, items))], lines
    if key not in UPDATE_TILES or key in CONTAINER_TILES:
        return None
    r = render_updates(key) or {}
    fields = [(label, r[k]) for k, label in DETAIL_LABELS if r.get(k)]
    lines = []
    if key in ("lenovo", "asus"):
        rep = load_report("pve" if key == "lenovo" else "pbs") or {}
        lines = [" ".join(str(x) for x in (i.get("name"), i.get("old"), "→", i.get("new")) if x)
                 for i in (rep.get("packages") or {}).get("items", [])]
        title = {"lenovo": "Lenovo PVE", "asus": "ASUS PVE/PBS"}[key]
    elif key in LXC_TILES:
        vmid = LXC_TILES[key]
        rep = load_report("pbs" if vmid in LXC_ON_ASUS else "pve") or {}
        g = (rep.get("lxc") or {}).get(vmid) or {}
        lines = [str(x) for x in g.get("packages", [])]
        title = f"CT {vmid} {g.get('name') or ''}".strip()
    else:
        title = {"adguard": "AdGuard Home", "homeassistant": "Home Assistant OS"}[key]
    return title, fields, lines


def details_html(key):
    d = update_details(key)
    if d is None:
        return None
    title, fields, lines = d
    e = html.escape
    rows = "".join(f"<tr><th>{e(k)}</th><td>{e(str(v))}</td></tr>" for k, v in fields)
    items = "".join(f"<li>{e(x)}</li>" for x in lines) or "<li>nic nie czeka</li>"
    return ("<!doctype html><html lang=pl><meta charset=utf-8>"
            "<meta name=viewport content='width=device-width,initial-scale=1'>"
            f"<title>{e(title)} · aktualizacje</title>"
            "<style>body{font:15px system-ui,sans-serif;background:#111827;color:#e5e7eb;margin:1rem;max-width:48rem}"
            "th{text-align:left;padding-right:1rem;color:#9ca3af;font-weight:500}td,th{padding:.25rem 0;vertical-align:top}"
            "li{padding:.15rem 0;font-family:ui-monospace,monospace;font-size:13px}a{color:#93c5fd}</style>"
            f"<h1 style='font-size:1.2rem'>{e(title)}</h1><table>{rows}</table>"
            f"<h2 style='font-size:1rem'>Pakiety i obrazy</h2><ul>{items}</ul>"
            f"<p><a href='{e(PANEL_ORIGIN)}/#kopie-i-aktualizacje'>← panel</a> · "
            f"<a href='{UPDATES_DOC}'>jak aktualizujemy</a></p></html>")
