"""Łańcuch kopii: ASUS, PBS, vzdump, zrzuty baz i kopia poza domem.

Kopie: zrzuty baz (HOM-250, GET /api/zrzuty), kopia poza domem (HOM-251, GET /api/poza-domem)
i odczyt ostatniego zadania vzdump z PVE (HOM-444).

Zwięzłe kafelki ASUS-a i PBS (HOM-242, HOM-308): GET /api/asus/wiersze, /api/asus/dostepnosc/<pve|pbs>,
/api/pbs, /api/pbs/grupa/<id>.
"""
import json
import os
import socket
import sqlite3
import time
import urllib.parse
import urllib.request

from .hosty import DISK_CRIT, DISK_WARN, HOSTS, STATE, render
from .wspolne import LOCK, MODULE_DUMPS_NAMES, _get, db, gib, names_txt, num, plural, when


# --- zrzuty baz przed kopią poza domem (HOM-250) ------------------------------------
# Skrypt zrzuty-baz na pve (hook vzdump, ok. 02:00) zapisuje /mnt/crucial/zrzuty-stan/stan.json
# (bez sekretów); katalog jest zamontowany tutaj tylko do odczytu. Wynik: GET /api/zrzuty.

DUMPS_DIR = os.environ.get("HOSTSTATS_ZRZUTY", "/zrzuty-stan")
DUMPS_STALE = 26 * 3600      # s — zrzuty co noc; starszy stan: noc bez zrzutów
# Kolejność wierszy: sejf (bez module.yaml), potem moduły w kolejności zrzutów (HOM-1039).
RUNNER_DUMPS_NAMES = {"vaultwarden": "Sejf"}
DUMPS_NAMES = {**RUNNER_DUMPS_NAMES, **MODULE_DUMPS_NAMES}


def _dumps_json():
    try:
        with open(os.path.join(DUMPS_DIR, "stan.json")) as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def size_txt(b):
    return f"{num(b / 2**20, 1)} MiB" if b < 2**30 else gib(b)


def dumps_render(now=None):
    now = time.time() if now is None else now
    s = _dumps_json()
    if not s or not s.get("ts"):
        return {"stan": "⚪ zrzuty baz nie wdrożone (.ai/platform/services/nightly-backup/kod)", "pozycje": "—"}
    items = s.get("pozycje") or {}
    lines, bad = [], 0
    for key, v in sorted(items.items(), key=lambda kv: list(DUMPS_NAMES).index(kv[0])
                         if kv[0] in DUMPS_NAMES else 99):
        name = DUMPS_NAMES.get(key, key)
        if isinstance(v, dict) and v.get("ok"):
            lines.append(f"{name}: ✅ {size_txt(v.get('bajty') or 0)}")
        else:
            bad += 1
            lines.append(f"{name}: ❌ {str((v or {}).get('blad', 'błąd'))[:120]}")
    if now - s["ts"] > DUMPS_STALE:
        stan = f"❌ brak zrzutów od {when(s['ts'])}"
    elif bad or s.get("wynik") != "ok":
        stan = f"❌ {bad} z {len(items)} z błędem · {when(s['ts'])}"
    else:
        stan = f"✅ {len(items)} {plural(len(items), 'zrzut', 'zrzuty', 'zrzutów')} · {when(s['ts'])}"
    return {"stan": stan, "pozycje": " · ".join(lines) or "—"}

# --- kopia poza domem: restic → Google Drive (HOM-251) -----------------------------
# Skrypt kopia-poza-domem na pve (05:00) zapisuje poza-domem.json i poza-domem-narzedzia.json
# w tym samym katalogu co stan zrzutów (bez sekretów). Wynik: GET /api/poza-domem.

OFFSITE_STALE = 30 * 3600    # s — udana kopia co dobę; starsza: kopia nie działa
OFFSITE_RUN_MAX = 21 * 3600  # s — dłuższy przebieg „w toku” = przerwany bez zapisu stanu


def _offsite_json(name):
    try:
        with open(os.path.join(DUMPS_DIR, name)) as f:
            d = json.load(f)
        return d if isinstance(d, dict) else None
    except (OSError, ValueError):
        return None


def offsite_render(now=None):
    now = time.time() if now is None else now
    s = _offsite_json("poza-domem.json")
    t = _offsite_json("poza-domem-narzedzia.json") or {}
    vers = " · ".join(f"{n} {(t.get(n) or {}).get('wersja') or '?'}"
                      + ("" if (t.get(n) or {}).get("ok", True) else " ❌")
                      for n in ("restic", "rclone")) if t else "—"
    if not s or not s.get("wynik"):
        return {"stan": "⚪ nie wdrożona (.ai/platform/services/nightly-backup/kod)", "szczegoly": "—", "narzedzia": vers}
    wynik, opis = s["wynik"], str(s.get("opis") or "")[:120]
    last_ok, start = s.get("ostatni_sukces"), s.get("start") or 0
    limit = f"limit {num((s.get('limit_kib') or 0) * 8 / 1000, 0)} Mb/s"
    if wynik in ("brak-konfiguracji", "brak-repozytorium"):
        return {"stan": "⚠️ czeka na konfigurację (HOM-251)", "szczegoly": opis or "—", "narzedzia": vers}
    p = s.get("postep") or {}
    run = (f"wysyła od {when(start)}: {num(p.get('procent') or 0, 1)}% z "
           f"{gib(p.get('bajty_razem') or 0)}" if wynik == "w-toku" and p else
           f"wysyła od {when(start)}" if wynik == "w-toku" else "")
    if wynik == "blad":
        stan = f"❌ błąd {when(s.get('ts') or start)}"
        det = opis
    elif not last_ok:
        stan = "⏳ pierwsze wysyłanie" if now - start < OFFSITE_RUN_MAX + 6 * 3600 else \
               f"❌ brak udanej kopii, ostatni przebieg {when(start)}"
        det = run or (f"przerwane {when(s.get('ts') or start)}, wznowienie o 05:00"
                      if wynik == "przerwane" else opis or "—")
    elif now - last_ok > OFFSITE_STALE and not (wynik == "w-toku" and now - start < OFFSITE_RUN_MAX):
        stan = f"❌ brak udanej kopii od {when(last_ok)}"
        det = run or opis or wynik
    else:
        stan = (f"⚠️ {when(last_ok)}, część plików pominięta" if wynik == "ostrzezenie"
                else f"✅ {when(last_ok)} · snapshot {s.get('snapshot') or '?'}")
        added = s.get("dodane_bajty")
        det = run or (f"dodane {size_txt(added)} z {gib(s.get('przetworzone_bajty') or 0)}"
                      if added is not None else "—")
        if wynik == "ostrzezenie":
            det = opis
    rev = s.get("przeglad") or {}
    if rev.get("ts"):
        det += f" · przegląd {when(rev['ts'])} {'✅' if rev.get('ok') else '❌'}"
    return {"stan": stan, "szczegoly": f"{det} · {limit}", "narzedzia": vers}
VZDUMP = {"task": None, "ts": None, "error": None}
VZDUMP_STALE = 36 * 3600  # nocne zadanie 02:00; starsza ostatnia kopia = noc bez kopii
VZDUMP_READ_STALE = 30 * 60  # tyle bez udanego odczytu z PVE (odczyt co 10 min) to ostrzeżenie


def read_vzdump():
    """Last vzdump task on the Lenovo node (same PVE API call as the tile „Ostatni vzdump”)."""
    cfg = HOSTS["lenovo"]
    tid, tsec = (os.environ.get(v, "") for v in cfg["token"])
    url = f"https://{cfg['ip']}:8006/api2/json/nodes/{cfg['node']}/tasks?typefilter=vzdump&limit=1"
    data = _get(url, {"Authorization": f"PVEAPIToken={tid}={tsec}"})["data"]
    return data[0] if data else {}


# --- zwięzłe kafelki stanu (HOM-242) ----------------------------------------------
# ASUS w dzień: jedna linia zamiast wierszy z „—” (GET /api/asus/wiersze). PBS: hoststats czyta
# datastore wd12 własnym tokenem tylko do odczytu, gdy ASUS działa, i zapamiętuje wynik w SQLite,
# więc w dzień kafelek pokazuje ostatnie znane dane (GET /api/pbs, /api/pbs/grupa/<id>).
# Terminy jako wiersze: data, tytuł dokumentu i kwota (GET /api/terminy/wiersze; /api/terminy i /ha bez zmian).
# Szczegóły aktualizacji po kliknięciu wiersza: GET /szczegoly/<klucz> (prosta strona HTML).

HOST_ROWS = (("stan", "Stan"), ("procesor", "Procesor"), ("pamiec", "Pamięć RAM"), ("goscie", "Maszyny i kontenery"),
             ("temperatura", "Temperatura procesora"), ("bateria", "Bateria"),
             ("czas_na_baterii", "Czas pracy na baterii (szacunek)"), ("dysk_systemowy", "Dysk systemowy (SSD hosta)"),
             ("dysk_danych", "Dysk WD 12 TB (USB) — kopie PBS"), ("lacze", "Sieć (karta · ruch teraz)"))
BACKUP_WAKE = "01:00"


def last_seen(host):
    """Time of the last successful read: memory first, then the sample history (survives restarts)."""
    with LOCK:
        ts = STATE[host]["last_ok"]
    if ts:
        return ts
    con = db()
    row = con.execute("SELECT MAX(ts) FROM samples WHERE host=?", (host,)).fetchone()
    con.close()
    return row[0] if row else None


def host_rows(host):
    """Tile rows; a sleeping host gets one line instead of rows of „—”."""
    with LOCK:
        up = STATE[host]["ok"] is not None
    if not up and HOSTS[host]["sleeps"]:
        seen = last_seen(host)
        stan = f"🌙 uśpiony · następny backup ok. {BACKUP_WAKE}" + (f" · ostatnie dane z {when(seen)}" if seen else "")
        return {"pozycje": [{"nazwa": "Stan", "stan": stan}]}
    out = render(host)
    return {"pozycje": [{"nazwa": label, "stan": out[k]} for k, label in HOST_ROWS if k in out]}


PBS_URL = os.environ.get("HOSTSTATS_PBS_URL", "https://192.168.51.14:8007")
PBS_STORE = "wd12"
PBS_TOKEN = ("HOSTSTATS_PBS_TOKEN_ID", "HOSTSTATS_PBS_TOKEN_SECRET")
PBS_INTERVAL = 5 * 60     # s między odczytami, tylko gdy ASUS działa
PBS = {"ts": 0, "error": None}


def pbs_token():
    tid, tsec = (os.environ.get(v, "").strip() for v in PBS_TOKEN)
    return (tid, tsec) if tid and tsec else None


def pbs_read(token):
    """Datastore usage and a summary of the newest snapshot per group (PBS role Audit is enough)."""
    auth = {"Authorization": f"PBSAPIToken={token[0]}:{token[1]}"}
    base = f"{PBS_URL}/api2/json/admin/datastore/{PBS_STORE}"
    st = _get(f"{base}/status", auth)["data"]
    snaps = _get(f"{base}/snapshots", auth)["data"]
    groups = {}
    for s in snaps:
        key = f"{s.get('backup-type')}/{s.get('backup-id')}"
        g = groups.setdefault(key, {"typ": s.get("backup-type"), "id": str(s.get("backup-id")), "liczba": 0,
                                    "ostatnia": 0, "weryfikacja": None, "opis": ""})
        g["liczba"] += 1
        if (s.get("backup-time") or 0) > g["ostatnia"]:
            g["ostatnia"] = s.get("backup-time") or 0
            g["weryfikacja"] = (s.get("verification") or {}).get("state")
            g["opis"] = str(s.get("comment") or "").split("\n")[0][:40]
    return {"ts": time.time(), "total": st.get("total"), "used": st.get("used"),
            "grupy": sorted(groups.values(), key=lambda g: (g["typ"] or "", g["id"]))}


def pbs_save(con, data):
    con.execute("CREATE TABLE IF NOT EXISTS pbs (id INTEGER PRIMARY KEY CHECK (id = 1), ts REAL, data TEXT)")
    con.execute("INSERT OR REPLACE INTO pbs VALUES (1, ?, ?)", (data["ts"], json.dumps(data)))
    con.commit()


def pbs_load():
    con = db()
    try:
        row = con.execute("SELECT data FROM pbs WHERE id = 1").fetchone()
    except sqlite3.OperationalError:  # tabela powstaje przy pierwszym udanym odczycie
        row = None
    con.close()
    try:
        return json.loads(row[0]) if row else None
    except ValueError:
        return None


def pbs_poll(now):
    """One collector step: read PBS when the token is set, the ASUS is up and the last read is old enough."""
    token = pbs_token()
    with LOCK:
        asus_up = STATE["asus"]["ok"] is not None
        due = now - PBS["ts"] >= PBS_INTERVAL
    if not (token and asus_up and due):
        return
    try:
        data = pbs_read(token)
        con = db()
        pbs_save(con, data)
        con.close()
        with LOCK:
            PBS.update(ts=now, error=None)
    except Exception as e:  # ASUS zasypia w trakcie, zły token, błąd API
        with LOCK:
            PBS.update(ts=now, error=f"{type(e).__name__}: {e}"[:200])


def pbs_collector():
    while True:
        pbs_poll(time.time())
        time.sleep(60)


def tb(b):
    return f"{num(b / 1e12, 1)} TB"


def pbs_group_name(g):
    return f"{g['typ']}/{g['id']}" + (f" {g['opis']}" if g.get("opis") else "")


def pbs_verify_line(groups):
    bad = [pbs_group_name(g) for g in groups if g.get("weryfikacja") == "failed"]
    if bad:
        return "❌ błąd weryfikacji: " + names_txt(bad, limit=3)
    ok, n = sum(g.get("weryfikacja") == "ok" for g in groups), len(groups)
    if ok == n:
        return f"✅ ostatnie kopie sprawdzone ({ok} z {n})"
    return f"⚪ sprawdzone {ok} z {n} ostatnich kopii" + (" (brak zadania weryfikacji)" if not ok else "")


# Dostępność ASUS-a dla Gatusa (HOM-308): Gatus nie umie pominąć sondy poza godzinami (przerwa
# techniczna wycisza tylko powiadomienia), więc pyta hoststats. Ten łączy się z portem PVE/PBS
# i ocenia wynik względem okna nocnego backupu: uśpiony poza oknem = 200, brak odpowiedzi w oknie = 503.
ASUS_IP = HOSTS["asus"]["ip"]
ASUS_PORTS = {"pve": 8006, "pbs": 8007}
ASUS_AWAKE = ((2, 5), (4, 40))  # (godz., min) czasu lokalnego, kiedy ASUS na pewno działa (wstaje ok. 01:00)


def asus_in_window(ts):
    t = time.localtime(ts)
    now = (t.tm_hour, t.tm_min)
    return ASUS_AWAKE[0] <= now < ASUS_AWAKE[1]


def port_open(ip, port, timeout=2):
    try:
        with socket.create_connection((ip, port), timeout=timeout):
            return True
    except OSError:
        return False


def asus_availability(service, now=None):
    """(HTTP code, body) for GET /api/asus/dostepnosc/<pve|pbs>."""
    now = time.time() if now is None else now
    port = ASUS_PORTS[service]
    if port_open(ASUS_IP, port):
        return 200, {"stan": "działa", "port": port}
    if asus_in_window(now):
        return 503, {"stan": f"nie odpowiada w oknie backupu ({ASUS_IP}:{port})", "port": port}
    return 200, {"stan": f"uśpiony · następny backup ok. {BACKUP_WAKE}", "port": port}



# HOM-608: wyniki ASUS-a wpychane do Gatusa (external-endpoints w gatus/config.yaml), żeby uśpiony
# ASUS nie świecił w dzień na zielono. Wynik tylko gdy port odpowiada (sukces) albo w oknie backupu
# (porażka); poza oknem uśpiony ASUS = brak wyniku. Brak wyników > 25 h Gatus sam liczy jako błąd.
# HOM-609: tak samo CT 201 `iphone-kopia` na ASUS-ie (bez portów i SSH, więc ICMP: gniazdo
# SOCK_DGRAM bez roota, wymaga sysctl net.ipv4.ping_group_range w docker-compose.yml).
GATUS_PUSH_URL = os.environ.get("HOSTSTATS_GATUS_URL", "http://gatus:8080")
GATUS_ASUS_GROUP = "ASUS"
GATUS_ASUS_NAMES = {"pve": "ASUS PVE", "pbs": "Proxmox Backup Server"}
CT201_IP = "192.168.51.18"
# usługa → (grupa, nazwa) sondy w Gatusie; musi się zgadzać z external-endpoints w gatus/config.yaml
GATUS_PUSH_ENDPOINTS = {
    "pve": (GATUS_ASUS_GROUP, GATUS_ASUS_NAMES["pve"]),
    "pbs": (GATUS_ASUS_GROUP, GATUS_ASUS_NAMES["pbs"]),
    "ct201": ("ASUS · CT 201 kopia iPhone'a", "Kopia iPhone'a (ping)"),
}
GATUS_PUSH_EVERY = 120


def icmp_ok(ip, timeout=2):
    """Echo ICMP przez gniazdo SOCK_DGRAM (bez roota; jądro samo ustawia identyfikator i sumę)."""
    pkt = bytearray(b"\x08\x00\x00\x00\x00\x00\x00\x01homelab!")
    c = sum(int.from_bytes(pkt[i:i + 2], "big") for i in range(0, len(pkt), 2))
    c = (c >> 16) + (c & 0xFFFF)
    c = ~(c + (c >> 16)) & 0xFFFF
    pkt[2:4] = c.to_bytes(2, "big")
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM, socket.IPPROTO_ICMP) as s:
            s.settimeout(timeout)
            s.sendto(bytes(pkt), (ip, 0))
            deadline = time.monotonic() + timeout
            while time.monotonic() < deadline:
                data, addr = s.recvfrom(1024)
                if addr[0] == ip and data and data[0] == 0:  # echo reply
                    return True
    except OSError:
        return False
    return False


def gatus_key(group, name):
    """Klucz sondy jak w Gatusie: małe litery, znaki ' /_,.#+&' → '-', grupa_nazwa."""
    def clean(x):
        x = x.lower()
        for ch in " /_,.#+&":
            x = x.replace(ch, "-")
        return x
    return f"{clean(group)}_{clean(name)}"


def gatus_token():
    tok = os.environ.get("GATUS_ASUS_TOKEN", "").strip()
    return "" if tok in ("", "nieustawiony") else tok


def asus_push_results(now=None):
    """[(usługa, success, error, duration_ms)] do wysłania teraz; pusta lista = nic nie wysyłać."""
    now = time.time() if now is None else now
    checks = [(service, ASUS_IP, port, lambda p=port: port_open(ASUS_IP, p)) for service, port in ASUS_PORTS.items()]
    checks.append(("ct201", CT201_IP, "ICMP", lambda: icmp_ok(CT201_IP)))
    out = []
    for service, ip, what, check in checks:
        t0 = time.monotonic()
        up = check()
        ms = int((time.monotonic() - t0) * 1000)
        if up:
            out.append((service, True, "", ms))
        elif asus_in_window(now):
            out.append((service, False, f"nie odpowiada w oknie backupu ({ip}:{what})", ms))
    return out


def gatus_push(service, success, error, ms, token):
    key = gatus_key(*GATUS_PUSH_ENDPOINTS[service])
    query = urllib.parse.urlencode({"success": str(success).lower(), "error": error, "duration": f"{ms}ms"})
    req = urllib.request.Request(
        f"{GATUS_PUSH_URL}/api/v1/endpoints/{urllib.parse.quote(key)}/external?{query}",
        method="POST", headers={"Authorization": f"Bearer {token}"})
    with urllib.request.urlopen(req, timeout=10) as r:
        return r.status


def asus_gatus_pusher():
    while True:
        token = gatus_token()
        if token:
            for service, success, error, ms in asus_push_results():
                try:
                    gatus_push(service, success, error, ms, token)
                except Exception as e:  # Gatus chwilowo niedostępny: następna próba za 2 min
                    print(f"gatus push {service}: {e}", flush=True)
        time.sleep(GATUS_PUSH_EVERY)

def pbs_render():
    data = pbs_load()
    with LOCK:
        err = PBS["error"]
        asus_up = STATE["asus"]["ok"] is not None
    if not pbs_token():
        stan = "⚪ brak klucza (HOSTSTATS_PBS_TOKEN_*) — dane PBS niezapamiętywane"
    elif data is None:
        stan = (f"⚠️ odczyt PBS nie działa: {err}" if err
                else f"⏳ czekam na pierwszy odczyt (ASUS włącza się ok. {BACKUP_WAKE})")
    elif asus_up:
        stan = f"🟢 PBS działa · odczyt {when(data['ts'])}" + (f" · ⚠️ ostatni odczyt nieudany: {err[:60]}" if err else "")
    else:
        stan = f"🌙 ASUS uśpiony · dane z {when(data['ts'])}"
    rows = [{"nazwa": "Stan", "stan": stan}]
    if data:
        total, used = data.get("total") or 0, data.get("used") or 0
        if total:
            p = used / total * 100
            dot = "🔴" if p >= DISK_CRIT else "🟡" if p >= DISK_WARN else "🟢"
            rows.append({"nazwa": "Dysk WD12", "stan": f"{dot} {num(p)} % zajęte · {tb(used)} z {tb(total)}"})
        groups = data.get("grupy") or []
        if groups:
            rows.append({"nazwa": "Weryfikacja", "stan": pbs_verify_line(groups)})
        for g in groups:
            n = g["liczba"]
            rows.append({"nazwa": pbs_group_name(g),
                         "stan": f"{when(g['ostatnia'])} · {n} {plural(n, 'kopia', 'kopie', 'kopii')}"})
    return {"pozycje": rows}


def pbs_group(backup_id):
    """One line for the tile of a single backup group (e.g. „Kopia iPhone'a”)."""
    if not pbs_token():
        return {"stan": "⚪ brak klucza PBS"}
    data = pbs_load()
    if data is None:
        return {"stan": "⏳ brak danych z PBS"}
    g = next((g for g in data.get("grupy") or [] if g["id"] == backup_id), None)
    if g is None:
        return {"stan": f"⚠️ brak kopii {backup_id} w {PBS_STORE} · dane z {when(data['ts'])}"}
    ver = {"ok": " · sprawdzona ✅", "failed": " · ❌ błąd weryfikacji"}.get(g.get("weryfikacja"), "")
    n = g["liczba"]
    return {"stan": f"ostatnia {when(g['ostatnia'])}{ver} · {n} {plural(n, 'kopia', 'kopie', 'kopii')}"}
