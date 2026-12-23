"""Widoki zbiorcze: podsumowanie, „Do zrobienia dla mnie”, czynności agentów.

Czynności agentów na pve (HOM-133): blok agents z raportu pve; GET /api/agenci.

Do zrobienia dla mnie (HOM-244): Linear, GitHub, terminy, zgody banków i aktualizacje do kliknięcia;
GET /api/dla-mnie.

Podsumowanie (HOM-138, HOM-444): jedna linia na obszar dla „Stan homelabu” i menu;
GET /api/summary, /api/vzdump.
"""
import datetime
import json
import os
import time
import urllib.error
import urllib.request

from .aktualizacje import load_report, render_updates, update_rows
from .hosty import HOSTS, STATE, render, router_render
from .kopie import VZDUMP, VZDUMP_READ_STALE, VZDUMP_STALE
from .uslugi import (FIN_CONSENT_WARN, FIREFLY_URL, PAPERLESS_URL, _fin_json, _term_json, fin_balance,
                     fin_consent_days, fin_render,
                     health_render, module_line, term_render)
from .wspolne import DOT, LOCK, TIMEOUT, _short, level, num, plain, plural, stan_age, when


# --- czynności agentów na pve (HOM-133) --------------------------------------------
# update-report na pve (co godzinę) dołącza do raportu blok „agents”: liczniki z logu pve-op
# (pas 1) i claude-gate (pas 2 i 3) z 7 dni. Wynik: GET /api/agenci.

AGENT_STALE = 3 * 3600   # s — raport starszy niż to znaczy, że update-report nie działa


def _sum_days(per_day, days):
    tot = {}
    for d in days:
        for k, v in (per_day.get(d) or {}).items():
            tot[k] = tot.get(k, 0) + v
    return tot


def lane1_line(c):
    if not c.get("all"):
        return "brak operacji"
    parts = [f"{c['all']} {plural(c['all'], 'operacja', 'operacje', 'operacji')}", f"✅ {c.get('ok', 0)}"]
    if c.get("failed"):
        parts.append(f"❌ {c['failed']} {plural(c['failed'], 'błąd', 'błędy', 'błędów')}")
    if c.get("denied"):
        parts.append(f"⛔ {c['denied']} {plural(c['denied'], 'odmowa', 'odmowy', 'odmów')}")
    if c.get("shadow"):
        parts.append(f"👁️ {c['shadow']} w cieniu")
    return " · ".join(parts)


def lane2_line(c):
    parts = [f"bez kliknięcia {c.get('auto', 0)}",
             f"⛔ zatrzymane {c.get('stopped', 0)} (Jev {c.get('jev', 0)}, reguła {c.get('rule', 0)})"]
    if c.get("off"):
        parts.append(f"przy wyłączonym przełączniku {c['off']}")
    if c.get("shadow"):
        parts.append(f"👁️ w cieniu {c['shadow']}")
    return " · ".join(parts)


def lane3_line(c):
    if not c.get("ask"):
        return "brak"
    txt = f"{c['ask']} z kliknięciem"
    if c.get("ask_would_stop"):
        txt += f" · pas 2 zatrzymałby {c['ask_would_stop']}"
    return txt


def agents_render(now=None):
    now = time.time() if now is None else now
    rep = load_report("pve") or {}
    a = rep.get("agents")
    empty = {"pas1": "—", "pas2": "—", "pas3": "—", "tydzien": "—"}
    if not isinstance(a, dict) or not a.get("days"):
        return {"stan": "⚪ brak zapisu czynności (update-report na pve bez HOM-133)", **empty}
    t = float(rep.get("received") or rep.get("ts") or 0)
    days = a["days"]
    l1, l2 = a.get("lane1"), a.get("lane2")
    today1 = (l1 or {}).get(days[0]) or {}
    today2 = (l2 or {}).get(days[0]) or {}
    w1, w2 = _sum_days(l1 or {}, days), _sum_days(l2 or {}, days)
    warn = today1.get("failed") or today2.get("ask_would_stop")
    if now - t > AGENT_STALE:
        stan = f"❌ zapis nieaktualny (raport z {when(t)})"
    elif warn:
        stan = f"⚠️ do przejrzenia · stan z {when(t)}"
    else:
        stan = f"✅ stan z {when(t)}"
    week = (f"pas 1: {w1.get('all', 0)} (odmowy {w1.get('denied', 0)}, błędy {w1.get('failed', 0)}) · "
            f"pas 2: {w2.get('auto', 0)} bez kliknięcia, {w2.get('stopped', 0)} zatrzymane (Jev {w2.get('jev', 0)}) · "
            f"pas 3: {w2.get('ask', 0)}")
    # update-report sends None when the log file is missing: claude-gate creates it only with its
    # first decision (shadow mode can have none for days), so this is not "not installed" (HOM-200)
    no_log = "brak zapisanych decyzji (log pusty albo usługa nie działa)"
    return {"stan": stan,
            "pas1": lane1_line(today1) if l1 is not None else no_log,
            "pas2": lane2_line(today2) if l2 is not None else no_log,
            "pas3": lane3_line(today2) if l2 is not None else "—",
            "tydzien": week}


# --- do zrobienia dla mnie (HOM-244) ----------------------------------------------
# Kafelek „Do zrobienia dla mnie” (strona Start): co czeka na właściciela, z pięciu źródeł, każda
# pozycja z linkiem. Wynik: GET /api/dla-mnie (wiersze dla display: dynamic-list) i licznik
# menu["Start"] w /api/summary. Linear i GitHub czyta wątek co 5 min osobnymi kluczami tylko do
# odczytu (HOSTSTATS_LINEAR_TOKEN, HOSTSTATS_GITHUB_TOKEN w .env); bez klucza źródło jest pominięte.
# Terminy, zgody banków i aktualizacje pochodzą z danych, które hoststats już ma.

DLA_INTERVAL = 5 * 60        # s między odczytami Lineara i GitHuba
DLA_SHOWN = 3                # tyle pozycji z jednego źródła pokazuje kafelek
DLA_TERM_DAYS = 7            # terminy z dokumentów: po terminie i w ciągu tylu dni
LINEAR_API = "https://api.linear.app/graphql"
LINEAR_LABEL = "czeka-na-właściciela"
LINEAR_LIST = "https://linear.app/pawel-linkshell-homelab/team/HOM/active"
GITHUB_HOME_REPO = "pawellinkshell/homelab"
IMPORTER_URL = "https://finanse.tail5ef6d5.ts.net:8443"
UPDATES_PAGE = "https://lab.home:3000/#kopie-i-aktualizacje"
CLICK_UPDATES = (("homeassistant", "Home Assistant OS", "http://192.168.51.11/config/updates"),
                 ("adguard", "AdGuard Home", "http://192.168.51.13"))
DLA = {src: {"items": None, "ts": None, "error": None} for src in ("linear", "github")}
_LINEAR_Q = "query($f: IssueFilter) { issues(filter: $f, first: 50) { nodes { identifier title url priority } } }"


def _post_json(url, body, headers):
    req = urllib.request.Request(url, data=json.dumps(body).encode(), method="POST",
                                 headers={"Content-Type": "application/json", "User-Agent": "homelab-hoststats",
                                          **headers})
    with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
        return json.load(r)


def linear_waiting(token):
    """Open HOM issues labelled czeka-na-właściciela, urgent first (same filter as .ai/platform/engine/pr-flow/kod/owner-inbox)."""
    f = {"team": {"key": {"eq": "HOM"}}, "labels": {"some": {"name": {"eqIgnoreCase": LINEAR_LABEL}}},
         "state": {"type": {"nin": ["completed", "canceled"]}}}
    data = _post_json(LINEAR_API, {"query": _LINEAR_Q, "variables": {"f": f}}, {"Authorization": token})
    if data.get("errors"):
        raise ValueError(str(data["errors"][0].get("message", "błąd Lineara"))[:120])
    nodes = data["data"]["issues"]["nodes"]
    nodes.sort(key=lambda i: (i.get("priority") or 9, int(i["identifier"].split("-")[1])))
    return [{"nazwa": i["identifier"], "stan": i["title"], "link": i["url"]} for i in nodes]


def github_waiting(token):
    """Open, non-draft PRs of the homelab repo, oldest first: agents report a PR only when it waits on the owner."""
    req = urllib.request.Request(f"https://api.github.com/repos/{GITHUB_HOME_REPO}/pulls?state=open&per_page=50",
                                 headers={"User-Agent": "homelab-hoststats", "Accept": "application/vnd.github+json",
                                          "Authorization": f"Bearer {token}"})
    with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
        pulls = json.load(r)
    pulls = sorted((p for p in pulls if not p.get("draft")), key=lambda p: p["number"])
    return [{"nazwa": f"#{p['number']}", "stan": p["title"], "link": p["html_url"]} for p in pulls]


DLA_FETCH = {"linear": ("HOSTSTATS_LINEAR_TOKEN", linear_waiting), "github": ("HOSTSTATS_GITHUB_TOKEN", github_waiting)}


def dla_refresh():
    for src, (var, fetch) in DLA_FETCH.items():
        token = os.environ.get(var, "").strip()
        if not token:
            continue
        try:
            items = fetch(token)
            with LOCK:
                DLA[src].update(items=items, ts=time.time(), error=None)
        except Exception as e:  # the token is only in a request header, never in the exception text
            with LOCK:
                DLA[src]["error"] = f"{type(e).__name__}: {e}"[:120]


def dla_collector():
    while True:
        dla_refresh()
        time.sleep(DLA_INTERVAL)


def dla_remote(src, now):
    """(note, items, level) for Linear or GitHub from the cache; note None = plain count."""
    if not os.environ.get(DLA_FETCH[src][0], "").strip():
        return "⚪ brak klucza (.ai/platform/services/vaultwarden/kod/README.md)", [], 0
    with LOCK:
        items, ts, err = DLA[src]["items"], DLA[src]["ts"], DLA[src]["error"]
    if items is None:
        return (f"⚠️ błąd odczytu: {err}", [], 1) if err else ("⚪ czekam na pierwszy odczyt", [], 0)
    if err:
        return f"⚠️ błąd odczytu, lista z {when(ts)}", items, 1
    return None, items, 0


def dla_terms(now):
    s = _term_json()
    if not s or not s.get("ts"):
        return "⚪ terminy z dokumentów nie wdrożone", [], 0
    today = datetime.date.fromtimestamp(now)
    until = (today + datetime.timedelta(days=DLA_TERM_DAYS)).isoformat()
    items = sorted((s.get("po_terminie") or []) + (s.get("najblizsze") or []), key=lambda p: str(p.get("termin", "")))
    rows, late = [], 0
    for p in items:
        termin = str(p.get("termin") or "")
        if not termin or termin > until:
            continue
        overdue = termin < today.isoformat()
        late += overdue
        try:
            d = f"{datetime.date.fromisoformat(termin):%d.%m}"
        except ValueError:
            d = "?"
        co = " ".join(x for x in (p.get("akcja"), p.get("kwota")) if x)
        text = f"{'⚠️ ' if overdue else ''}{co + ' — ' if co else ''}{p.get('tytul', '?')}"
        link = f"{PAPERLESS_URL}/documents/{p['id']}/details" if p.get("id") else f"{PAPERLESS_URL}/documents"
        rows.append({"nazwa": d, "stan": text, "link": link})
    return (f"⚠️ {late} po terminie" if late else None), rows, 1 if late else 0


def dla_consents(now):
    s = _fin_json()
    if not s or not s.get("ts"):
        return "⚪ pobieranie z banków nie wdrożone", [], 0
    rows, lvl = [], 0
    for _, b in sorted((s.get("banki") or {}).items()):
        days = fin_consent_days(b, now)
        if b.get("zgoda_wygasla") or (days is not None and days < 0):
            rows.append({"nazwa": b.get("nazwa", "?"), "stan": "⚠️ zgoda wygasła — połącz ponownie",
                         "link": IMPORTER_URL})
            lvl = 1
        elif days is not None and days <= FIN_CONSENT_WARN:
            rows.append({"nazwa": b.get("nazwa", "?"), "link": IMPORTER_URL,
                         "stan": f"zgoda wygasa za {days} {plural(days, 'dzień', 'dni', 'dni')} — odnów"})
    for key, b in sorted((s.get("banki") or {}).items()):  # HOM-605: Firefly balance vs the bank
        text, bad = fin_balance(s.get("salda"), key)
        if bad and not (s.get("salda") or {}).get("blad"):
            rows.append({"nazwa": b.get("nazwa", "?"), "stan": text.replace("⚠️ ", "⚠️ saldo ", 1), "link": FIREFLY_URL})
            lvl = 1
    unsure = len((s.get("duplikaty") or {}).get("niepewne") or [])
    if unsure:  # HOM-603: copies the run did not delete on its own
        rows.append({"nazwa": "Firefly", "link": FIREFLY_URL,
                     "stan": f"⚠️ {unsure} {plural(unsure, 'kopia', 'kopie', 'kopii')} historii do sprawdzenia"})
        lvl = 1
    names = s.get("banki") or {}
    for z in s.get("zgody") or []:  # a consent saved by the run itself: information, no warning
        if z.get("co") in ("nowy", "odnowiony") and now - float(z.get("ts") or 0) < 7 * 86400:
            what = "nowy bank zapisany sam" if z["co"] == "nowy" else "zgoda odnowiona, zapisana sama"
            rows.append({"nazwa": (names.get(z.get("bank")) or {}).get("nazwa") or str(z.get("bank")),
                         "stan": what, "link": IMPORTER_URL})
    return None, rows, lvl


def dla_updates(now):
    rows = []
    for svc, name, link in CLICK_UPDATES:
        r = render_updates(svc) or {}
        if "🟠" in r.get("stan", ""):
            rows.append({"nazwa": name, "stan": f"dostępna {r.get('dostepna', '?')} — zainstaluj", "link": link})
    return None, rows, 0


DLA_SOURCES = (  # nazwa wiersza, link do pełnej listy, funkcja (now) -> (uwaga, pozycje, poziom)
    ("Zadania HOM", LINEAR_LIST, lambda now: dla_remote("linear", now)),
    ("Pull requesty", f"https://github.com/{GITHUB_HOME_REPO}/pulls", lambda now: dla_remote("github", now)),
    ("Terminy z dokumentów", f"{PAPERLESS_URL}/documents", dla_terms),
    ("Zgody banków", IMPORTER_URL, dla_consents),
    ("Aktualizacje do kliknięcia", UPDATES_PAGE, dla_updates),
)


def dla_collect(now):
    """[(name, list link, note, items, level)] for every source."""
    out = []
    for name, link, fn in DLA_SOURCES:
        try:
            note, items, lvl = fn(now)
        except Exception as e:  # one broken source must not hide the others
            note, items, lvl = f"⚠️ błąd: {type(e).__name__}", [], 1
        out.append((name, link, note, items, lvl))
    return out


def dla_count(now=None):
    """(waiting items, level) for the Start menu badge; level 1 = something overdue or expired."""
    now = time.time() if now is None else now
    got = dla_collect(now)
    return sum(len(items) for *_, items, _ in got), max((lvl for *_, lvl in got), default=0)


def dla_render(now=None):
    now = time.time() if now is None else now
    rows = []
    for name, link, note, items, _ in dla_collect(now):
        n = len(items)
        if n:
            head = f"🟠 {n} czeka" + (f" · {plain(note)}" if note else "")
        else:
            head = note or "✅ nic nie czeka"
        rows.append({"nazwa": name, "stan": head, "link": link})
        rows += [{"nazwa": f"·\u00a0{i['nazwa']}", "stan": _short(i["stan"]), "link": i["link"]} for i in items[:DLA_SHOWN]]
        if n > DLA_SHOWN:
            rows.append({"nazwa": "·", "stan": f"i {n - DLA_SHOWN} więcej", "link": link})
    return {"pozycje": rows}


# --- podsumowanie (HOM-138) ------------------------------------------------------
# Jedna linia na obszar dla kafelka „Stan homelabu” (strona Start) i liczniki dla menu (custom.js).
# Wynik: GET /api/summary. Poziom linii wynika ze znaków w gotowych opisach kafelków:
# 🔴/❌ = awaria (2), 🟡/⚠️ = do sprawdzenia (1), reszta = w porządku (0).
# Czekające aktualizacje (🟠) to stan zwykły, nie ostrzeżenie: mają licznik, nie zmieniają stanu ogólnego.

HOST_NAMES = {"lenovo": "Lenovo", "asus": "ASUS"}
HOST_CHECKS = (("stan", ""), ("goscie", "goście: "), ("temperatura", "temperatura "), ("bateria", "bateria "),
               ("dysk_systemowy", "dysk systemowy "), ("dysk_danych", "dysk danych "), ("lacze", "sieć "))


def summary_hosts():
    parts, lvl, n = [], 0, 0
    for host in HOSTS:
        r = render(host)
        bad = [(level(r.get(k, "")), prefix + plain(r.get(k, ""))) for k, prefix in HOST_CHECKS if level(r.get(k, ""))]
        if bad:
            lvl, n = max(lvl, max(l for l, _ in bad)), n + len(bad)
            parts.append(f"{HOST_NAMES[host]}: " + "; ".join(t for _, t in bad))
        else:
            parts.append(f"{HOST_NAMES[host]} " + plain(r["stan"]).split(" · ")[0].split(" — ")[0])
    return lvl, n, " · ".join(parts)


def summary_network():
    r = router_render()
    names = (("internet", "internet"), ("dns", "DNS routera"), ("panel", "panel routera"))
    bad = [(level(r[k]), f"{name}: {plain(r[k])}") for k, name in names if level(r[k])]
    if bad:
        return max(l for l, _ in bad), len(bad), "; ".join(t for _, t in bad)
    return 0, 0, plain(r["internet"]).split(" (")[0].replace("działa", "internet działa", 1)


def summary_backup(now):
    with LOCK:
        task, ts, err = VZDUMP["task"], VZDUMP["ts"], VZDUMP["error"]
    if task is None:
        return (1, f"brak odczytu z PVE ({err})") if err else (0, "czekam na pierwszy odczyt")
    if err and ts and now - ts > VZDUMP_READ_STALE:
        return 1, f"brak odczytu z PVE od {when(ts)}"
    if not task:
        return 1, "brak zadań vzdump w PVE"
    end, status = task.get("endtime"), str(task.get("status"))
    if not end:
        return 0, f"nocna kopia w toku od {when(task.get('starttime', now))}"
    if status.startswith("WARNINGS"):  # PVE: kopia zrobiona, ale z ostrzeżeniami („WARNINGS: n”)
        return 1, f"nocna kopia z ostrzeżeniami {when(end)} ({status[:40]})"
    if status != "OK":
        return 2, f"nocna kopia nieudana {when(end)}: {status[:80]}"
    if now - end > VZDUMP_STALE:
        return 1, f"ostatnia udana kopia {when(end)} — ostatniej nocy kopii nie było"
    return 0, f"nocna kopia OK · koniec {when(end)}"


def vzdump_render(now=None):
    """Tile „Ostatni vzdump” (HOM-444): the same read and thresholds as the summary line."""
    now = time.time() if now is None else now
    lvl, txt = summary_backup(now)
    with LOCK:
        task = VZDUMP["task"] or {}
    start, end = task.get("starttime"), task.get("endtime")
    return {"stan": f"{DOT[lvl]} {txt}", "poziom": lvl,
            "wynik": str(task.get("status") or "—")[:80] if end else ("w toku" if start else "—"),
            "start": when(start) if start else "—", "koniec": when(end) if end else "—"}


def summary_updates():
    pending, problems, flagged = 0, 0, 0
    rows = update_rows()
    for _, stan in rows:
        pending += "🟠" in stan
        problems += bool(level(stan))
        flagged += "🟠" in stan or bool(level(stan))
    total = len(rows)
    if problems:
        txt = f"{problems} z {total} pozycji do sprawdzenia" + (f" · {pending} czeka na aktualizację" if pending else "")
        return 1, flagged, txt
    if pending:
        return 0, flagged, f"{pending} z {total} pozycji czeka na aktualizację · hosty: okno sobota 10:00"
    return 0, 0, "wszystko aktualne"


# Dysk systemowy CT 101 (HOM-249): obrazy Dockera rosną z każdą aktualizacją. Od HOM-367 hoststats
# działa w CT 109, więc zajętość / CT 101 to `disk`/`maxdisk` gościa 101 z API PVE (odczyt Lenovo
# co minutę, ten sam co wykres „Zajętość dysków”). Powyżej progu linia „hosty” w podsumowaniu
# żółknie; pole dysk_ct101 w /api/summary czyta też smoke (HOM-249, część 2). Pole dysk_ct110
# (HOM-1006, Langfuse bez retencji) czyta tylko alarm Gatus „CT 110 dysk”.
CT101_DISK_WARN, CT101_DISK_CRIT = 85, 95  # %


def ct_disk(vmid, now=None):
    now = time.time() if now is None else now
    with LOCK:
        d = STATE.get("lenovo", {}).get("ok")
    if not d or now - d["ts"] > CT101_MEM_STALE:
        return None
    g = next((g for g in d.get("guests") or () if g.get("kind") == "ct" and str(g.get("vmid")) == vmid), None)
    if not g or not g.get("maxdisk"):
        return None
    size, used = g["maxdisk"], g.get("disk") or 0
    return {"procent": round(100 * used / size, 1), "wolne_gb": round((size - used) / 1e9, 1)}


def summary_ct101_disk(d):
    if d is None:
        return 0, ""
    p = d["procent"]
    if p < CT101_DISK_WARN:
        return 0, ""
    lvl = 2 if p >= CT101_DISK_CRIT else 1
    return lvl, f"dysk CT 101 {num(p)} % (wolne {num(d['wolne_gb'])} GB)"


# Pamięć CT 101 (HOM-358): 18.11 jeden skan w Paperlessie zabrał resztę RAM-u i CT 101 stanął.
# Odczyt z PVE API (to samo co kafelek Lenovo, co minutę); próg jak dla dysku. Pole pamiec_ct101
# w /api/summary czyta też smoke, więc przekroczenie widać na kafelku „Testy działania”.
CT101_MEM_WARN, CT101_MEM_CRIT = 85, 95  # %
CT101_MEM_STALE = 10 * 60  # starszy odczyt nie liczy się do progu


def ct101_mem(now=None):
    now = time.time() if now is None else now
    with LOCK:
        d = STATE.get("lenovo", {}).get("ok")
    m = d and d.get("ct101_mem")
    if not m or not m[1] or now - d["ts"] > CT101_MEM_STALE:
        return None
    used, total, swap, maxswap = m
    return {"procent": round(100 * used / total, 1), "uzyte_gib": round(used / 2**30, 1),
            "limit_gib": round(total / 2**30, 1),
            "swap_procent": round(100 * swap / maxswap, 1) if maxswap else None}


def summary_ct101_mem(m):
    if m is None:
        return 0, ""
    p = m["procent"]
    if p < CT101_MEM_WARN:
        return 0, ""
    lvl = 2 if p >= CT101_MEM_CRIT else 1
    swap = f", swap {num(m['swap_procent'])} %" if m.get("swap_procent") is not None else ""
    return lvl, f"pamięć CT 101 {num(p)} % ({num(m['uzyte_gib'], 1)} z {num(m['limit_gib'])} GiB{swap})"


def summary_render(now=None):
    now = time.time() if now is None else now
    h_lvl, h_n, h_txt = summary_hosts()
    disk = ct_disk("101", now)
    c_lvl, c_txt = summary_ct101_disk(disk)
    if c_lvl:
        h_lvl, h_n, h_txt = max(h_lvl, c_lvl), h_n + 1, f"{h_txt} · {c_txt}"
    mem = ct101_mem(now)
    r_lvl, r_txt = summary_ct101_mem(mem)
    if r_lvl:
        h_lvl, h_n, h_txt = max(h_lvl, r_lvl), h_n + 1, f"{h_txt} · {r_txt}"
    n_lvl, n_n, n_txt = summary_network()
    b_lvl, b_txt = summary_backup(now)
    u_lvl, u_n, u_txt = summary_updates()
    mail = module_line("Poczta", now)  # published by the module (HOM-1995)
    m_lvl = level(mail)
    terms = term_render(now)["stan"]
    t_lvl = level(terms)
    areas = (("hosty", h_lvl), ("sieć", n_lvl), ("kopie", b_lvl), ("aktualizacje", u_lvl), ("poczta", m_lvl),
             ("terminy", t_lvl))
    worst = max(l for _, l in areas)
    if worst == 0:
        stan = "🟢 wszystko działa"
    else:
        stan = f"{DOT[worst]} {'awaria' if worst == 2 else 'do sprawdzenia'}: " + ", ".join(a for a, l in areas if l)
    infra = max(h_lvl, n_lvl)
    docs = max(m_lvl, t_lvl)
    f_lvl = level(fin_render(now)["stan"])
    z_lvl = level(health_render(now)["stan"])
    d_n, d_lvl = dla_count(now)
    return {
        "stan": stan,
        "hosty": f"{DOT[h_lvl]} {h_txt}",
        "siec": f"{DOT[n_lvl]} {n_txt}",
        "kopia": f"{DOT[b_lvl]} {b_txt}",
        "aktualizacje": f"{DOT[u_lvl] if u_lvl or not u_n else '🟠'} {u_txt}",
        "poczta": f"{DOT[m_lvl]} {plain(mail)}",
        "terminy": f"{DOT[t_lvl]} {plain(terms)}",
        "dysk_ct101": disk,
        "dysk_ct110": ct_disk("110", now),
        "pamiec_ct101": mem,
        "kopia_stanu": stan_age(now),  # pliki stanu z CT 101 (HOM-367); smoke: wiek < 10 min
        # liczniki przy pozycjach menu: n = ile spraw, poziom 0 = informacja, 1 = do sprawdzenia, 2 = awaria
        # (klucz = nazwa zakładki w settings.yaml → layout, HOM-240)
        "menu": {
            "Start": {"n": d_n, "poziom": d_lvl},
            "Finanse": {"n": int(bool(f_lvl)), "poziom": f_lvl},
            "Dokumenty": {"n": bool(m_lvl) + bool(t_lvl), "poziom": docs},
            "Zdrowie": {"n": int(bool(z_lvl)), "poziom": z_lvl},
            "Infrastruktura": {"n": h_n + n_n, "poziom": infra},
            "Kopie i aktualizacje": {"n": (1 if b_lvl else 0) + u_n, "poziom": max(b_lvl, u_lvl)},
        },
    }
