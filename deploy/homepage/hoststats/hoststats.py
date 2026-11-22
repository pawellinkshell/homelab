#!/usr/bin/env python3
"""hoststats — zbieracz stanu hostów PVE dla kafelków Homepage (HOM-35).

Co minutę odpytuje Glances i API PVE obu hostów, zapisuje temperaturę CPU
i poziom baterii do SQLite (historia 8 dni) i udostępnia gotowe, opisane
po polsku wartości pod http://hoststats:8080/api/<host>.

Aktualizacje (HOM-42): przyjmuje raporty update-report z hostów PVE
(POST /api/report/<host>, tylko z adresu danego hosta), czyta obrazy z What's Up
Docker i najnowsze wydania z GitHuba; opisy dla kafelków: GET /api/updates/<usługa>,
a wiersze kafelków zbiorczych (HOM-240): GET /api/updates/systemy i /api/updates/aplikacje.
Port 8080 jest opublikowany na 192.168.51.26 (CT 109, HOM-367), żeby hosty mogły wysłać raport,
a przeglądarka z otwartym panelem mogła odczytać podsumowanie.

Pliki stanu aplikacji z CT 101 (HOM-367): wątek stan_collector co minutę pobiera
HOSTSTATS_STAN_URL (metryki-stan w CT 101) i zapisuje pliki w HOSTSTATS_STAN_KOPIA; czytniki
poczty, banku, terminów, zrzutów i zdrowia czytają tę kopię jak dawniej montowane katalogi.

Zdrowie (HOM-278): GET /api/zdrowie — ostatnie udane pobranie z każdego źródła.
Zrzuty baz przed kopią poza domem (HOM-250): GET /api/zrzuty. Kopia poza domem (HOM-251):
GET /api/poza-domem. Ostatni vzdump (HOM-444): GET /api/vzdump — ten sam odczyt i progi co linia kopii w /api/summary.
Podsumowanie (HOM-138): GET /api/summary — jedna linia na obszar (hosty, sieć, kopia, aktualizacje,
poczta) dla kafelka „Stan homelabu” i liczniki dla pozycji menu panelu.

Dostępność ASUS-a dla Gatusa (HOM-308): GET /api/asus/dostepnosc/<pve|pbs>.
Zwięzłe kafelki (HOM-242): GET /api/asus/wiersze, /api/pbs (dane PBS zapamiętane nocą, własny token
HOSTSTATS_PBS_TOKEN_*), /api/pbs/grupa/<id>, /api/terminy/wiersze i strony /szczegoly/<pozycja>.
Paragony (HOM-331): GET /api/paragony — liczby automatu paragonów z terminy.json.
Panel „Dom” (HOM-245): GET /api/dom — jedna linia stanu aplikacji rodziny z sond Gatusa.

Do zrobienia dla mnie (HOM-244): GET /api/dla-mnie — co czeka na właściciela (Linear, GitHub, terminy,
zgody banków, aktualizacje do kliknięcia); Linear i GitHub osobnymi kluczami tylko do odczytu.

Sekrety czyta ze zmiennych środowiskowych (te same co Homepage, z .env):
HOMEPAGE_VAR_GLANCES_PASSWORD, HOMEPAGE_VAR_PVE_TOKEN_*, HOMEPAGE_VAR_ASUS_PVE_TOKEN_*.
Tylko odczyt: Glances (sensors, fs) i PVE (PVEAuditor; zajętość CT z listy, VM z agenta QEMU, HOM-293).
"""
import base64
import datetime
import html
import socket
import struct
import sys
import json
import os
import re
import sqlite3
import ssl
import threading
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # moduły obok, także przy imporcie z testów
import wykresy  # noqa: E402 — wykresy historii 24 h / 7 dni (HOM-243)

HOSTS = {
    "lenovo": {
        "ip": "192.168.51.10",
        "node": "pve",
        "token": ("HOMEPAGE_VAR_PVE_TOKEN_ID", "HOMEPAGE_VAR_PVE_TOKEN_SECRET"),
        "data_mount": "/mnt/crucial",
        "uplink": ("enx6c1ff7d340ad", 2500, "USB 2,5 GbE"),  # interfejs, oczekiwane Mb/s, opis
        "sleeps": False,
    },
    "asus": {
        "ip": "192.168.51.14",
        "node": "pbs",
        "token": ("HOMEPAGE_VAR_ASUS_PVE_TOKEN_ID", "HOMEPAGE_VAR_ASUS_PVE_TOKEN_SECRET"),
        "data_mount": "/mnt/datastore/wd12",
        "uplink": ("nic0", 1000, "wbudowana 1 GbE"),
        "sleeps": True,  # włączany tylko na nocny backup (WoL o 01:55, wyłączenie ok. 04:47)
    },
}

INTERVAL = 60          # s między odczytami
RETENTION = 8 * 86400  # s historii w bazie
TIMEOUT = 8            # s na zapytanie
DB_PATH = os.environ.get("HOSTSTATS_DB", "/data/hoststats.db")

TEMP_WARM, TEMP_HOT = 70, 85      # °C: w normie / podwyższona / wysoka
DISK_WARN, DISK_CRIT = 80, 90     # % zajętości
BATT_LOW = 20                     # % — niski poziom
BATT_CUTOFF = 5                   # % — zakładany próg awaryjnego wyłączenia
RATE_MIN_SPAN = 10 * 60           # s — minimalny czas pracy na baterii do pomiaru
RATE_MIN_DROP = 2                 # pkt % — minimalny spadek do pomiaru

# Homepage też nie weryfikuje certyfikatów PVE (samopodpisane, tylko LAN).
_TLS = ssl.create_default_context()
_TLS.check_hostname = False
_TLS.verify_mode = ssl.CERT_NONE

# Router: sprawdzany z zewnątrz, bez logowania (brak API tylko do odczytu).
ROUTER = {
    "ip": "192.168.51.1",
    "dns_probe": ("github.com", "pve.home"),          # domena zewnętrzna i nazwa z rezerwacji
    "internet_probe": (("1.1.1.1", 443), ("9.9.9.9", 443)),
}
LATENCY_WARN = 80  # ms do internetu — powyżej: podwyższone opóźnienie

STATE = {h: {"ok": None, "last_ok": None, "error": None} for h in HOSTS}
ROUTER_STATE = {"ok": None}
LOCK = threading.Lock()


# --- pobieranie ---------------------------------------------------------------

def _get(url, headers):
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=TIMEOUT, context=_TLS if url.startswith("https") else None) as r:
        return json.load(r)


def read_host(cfg):
    ip = cfg["ip"]
    pw = os.environ.get("HOMEPAGE_VAR_GLANCES_PASSWORD", "")
    basic = base64.b64encode(f"glances:{pw}".encode()).decode()
    g = _get(f"http://{ip}:61208/api/4/all", {"Authorization": f"Basic {basic}"})

    sensors = g.get("sensors", [])
    temps = [s for s in sensors if s.get("type") == "temperature_core"]
    pkg = next((s for s in temps if s.get("label") == "Package id 0"), None)
    temp = pkg["value"] if pkg else (max(s["value"] for s in temps) if temps else None)
    bat = next((s for s in sensors if s.get("type") == "battery"), None)
    fs = {f["mnt_point"]: f for f in g.get("fs", [])}
    nets = {n.get("interface_name"): n for n in g.get("network", [])}
    up = nets.get(cfg["uplink"][0])

    tid, tsec = (os.environ.get(v, "") for v in cfg["token"])
    auth = {"Authorization": f"PVEAPIToken={tid}={tsec}"}
    base = f"https://{ip}:8006/api2/json/nodes/{cfg['node']}"
    st = _get(f"{base}/status", auth)["data"]
    vms = _get(f"{base}/qemu", auth)["data"]
    cts = _get(f"{base}/lxc", auth)["data"]

    return {
        "ts": time.time(),
        "temp": temp,
        "battery": bat.get("value") if bat else None,
        "battery_status": bat.get("status") if bat else None,
        "cpu": st["cpu"] * 100,
        "cpu_model": st.get("cpuinfo", {}).get("model", ""),
        "cpu_threads": st.get("cpuinfo", {}).get("cpus"),
        "mem_used": st["memory"]["used"],
        "mem_total": st["memory"]["total"],
        "uptime": st.get("uptime", 0),
        "vms": [(v["vmid"], v.get("status")) for v in vms],
        "cts": [(c["vmid"], c.get("status")) for c in cts],
        # pamięć CT 101 (HOM-358): PVE `mem` bez pamięci podręcznej, jak w panelu Proxmoxa
        "ct101_mem": next(((c.get("mem") or 0, c.get("maxmem") or 0, c.get("swap") or 0, c.get("maxswap") or 0)
                           for c in cts if str(c.get("vmid")) == "101" and c.get("status") == "running"), None),
        # zajętość dysku działających gości dla wykresu „Zajętość dysków” (HOM-293); VM bez `disk`
        # dostaje odczyt z agenta QEMU w read_vm_disks, tylko gdy wykres i tak zapisuje próbkę
        "guests": [{"kind": kind, "vmid": g["vmid"], "name": g.get("name") or "", "disk": g.get("disk") or 0,
                    "maxdisk": g.get("maxdisk") or 0}
                   for kind, lst in (("ct", cts), ("vm", vms)) for g in lst if g.get("status") == "running"],
        "fs_root": fs.get("/"),
        "fs_data": fs.get(cfg["data_mount"]),
        "net_plugin": "network" in g,
        "uplink": {
            "is_up": up.get("is_up"),
            "speed_mbps": (up.get("speed") or 0) / 1048576,  # Glances podaje Mb/s × 1048576
            "rx_bps": (up.get("bytes_recv_rate_per_sec") or 0) * 8,
            "tx_bps": (up.get("bytes_sent_rate_per_sec") or 0) * 8,
        } if up else None,
    }


FS_SKIP = {"erofs", "squashfs", "iso9660", "tmpfs", "overlay"}  # obrazy tylko do odczytu i pamięć


def read_vm_disks(cfg, guests):
    """Uzupełnia `disk`/`maxdisk` VM-ów z agenta QEMU (get-fsinfo; PVEAuditor wystarcza).
    Liczy tylko systemy plików na dyskach VM-a; bez agenta VM zostaje bez odczytu."""
    tid, tsec = (os.environ.get(v, "") for v in cfg["token"])
    auth = {"Authorization": f"PVEAPIToken={tid}={tsec}"}
    base = f"https://{cfg['ip']}:8006/api2/json/nodes/{cfg['node']}"
    for g in guests:
        if g["kind"] != "vm" or g["disk"]:
            continue
        try:
            fss = _get(f"{base}/qemu/{g['vmid']}/agent/get-fsinfo", auth)["data"]["result"]
        except Exception:  # brak agenta, VM się uruchamia
            continue
        used = total = 0
        for f in fss:
            if f.get("disk") and f.get("type") not in FS_SKIP and f.get("total-bytes"):
                used += f.get("used-bytes") or 0
                total += f["total-bytes"]
        if total:
            g["disk"], g["maxdisk"] = used, total
    return guests


def dns_query(server, name, timeout=2.0):
    """Minimalne zapytanie DNS (A) po UDP. Zwraca (rcode, ms) albo (None, None) przy timeoucie."""
    tid = int(time.time() * 1000) & 0xFFFF
    q = struct.pack(">HHHHHH", tid, 0x0100, 1, 0, 0, 0)
    q += b"".join(bytes([len(p)]) + p.encode() for p in name.split(".")) + b"\0" + struct.pack(">HH", 1, 1)
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.settimeout(timeout)
    t0 = time.perf_counter()
    try:
        sock.sendto(q, (server, 53))
        data, _ = sock.recvfrom(2048)
        return data[3] & 0x0F, (time.perf_counter() - t0) * 1000
    except OSError:
        return None, None
    finally:
        sock.close()


def tcp_ms(host, port, timeout=3.0):
    t0 = time.perf_counter()
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return (time.perf_counter() - t0) * 1000
    except OSError:
        return None


def read_router():
    ip = ROUTER["ip"]
    t0 = time.perf_counter()
    try:
        with urllib.request.urlopen(f"http://{ip}/", timeout=TIMEOUT) as r:
            panel = (r.status, (time.perf_counter() - t0) * 1000)
    except urllib.error.HTTPError as e:
        panel = (e.code, (time.perf_counter() - t0) * 1000)
    except OSError:
        panel = (None, None)
    dns = {n: dns_query(ip, n) for n in ROUTER["dns_probe"]}
    inet = {f"{h}:{p}": tcp_ms(h, p) for h, p in ROUTER["internet_probe"]}
    ok_ms = [v for v in inet.values() if v is not None]
    return {
        "ts": time.time(),
        "panel": panel,
        "dns": dns,
        "inet": inet,
        "inet_ok": bool(ok_ms),
        "inet_ms": min(ok_ms) if ok_ms else None,
    }


# --- baza historii ------------------------------------------------------------

def db():
    con = sqlite3.connect(DB_PATH, timeout=10)
    con.execute("PRAGMA journal_mode=WAL")
    con.execute("CREATE TABLE IF NOT EXISTS samples (host TEXT, ts REAL, temp REAL, battery REAL)")
    con.execute("CREATE INDEX IF NOT EXISTS samples_host_ts ON samples(host, ts)")
    cols = [r[1] for r in con.execute("PRAGMA table_info(samples)")]
    if "on_batt" not in cols:  # migracja z wersji bez statusu zasilania
        con.execute("ALTER TABLE samples ADD COLUMN on_batt INTEGER")
    con.execute("CREATE TABLE IF NOT EXISTS rates (host TEXT, ts REAL, pct_per_h REAL, span_s REAL, drop_pct REAL)")
    con.execute("CREATE TABLE IF NOT EXISTS router (ts REAL, inet_ok INTEGER, inet_ms REAL, dns_ok INTEGER)")
    return con


def on_battery(level, status):
    return bool(status) and status.lower().startswith("discharg") and level is not None


def measure_rate(con, host, now):
    """Tempo rozładowania (pkt %/h) z bieżącej sesji pracy na baterii.

    Sesja = nieprzerwany ciąg odczytów z on_batt=1 kończący się teraz.
    Regresja liniowa poziomu po czasie; zapis do `rates`, gdy sesja trwa
    ≥ RATE_MIN_SPAN i poziom spadł o ≥ RATE_MIN_DROP."""
    rows = con.execute(
        "SELECT ts, battery, on_batt FROM samples WHERE host=? AND ts>=? ORDER BY ts DESC",
        (host, now - 12 * 3600),
    ).fetchall()
    session = []
    for ts, level, ob in rows:
        if ob != 1 or level is None:
            break
        session.append((ts, level))
    if len(session) < 3:
        return None
    span = session[0][0] - session[-1][0]
    drop = session[-1][1] - session[0][1]
    if span < RATE_MIN_SPAN or drop < RATE_MIN_DROP:
        return None
    n = len(session)
    mt = sum(t for t, _ in session) / n
    ml = sum(l for _, l in session) / n
    den = sum((t - mt) ** 2 for t, _ in session)
    slope = sum((t - mt) * (l - ml) for t, l in session) / den if den else 0  # %/s, ujemne
    rate = -slope * 3600
    if rate <= 0:
        return None
    con.execute("INSERT INTO rates VALUES (?,?,?,?,?)", (host, now, rate, span, drop))
    con.execute("DELETE FROM rates WHERE host=? AND ts < ?", (host, now - 90 * 86400))
    return rate


def last_rate(con, host):
    return con.execute(
        "SELECT ts, pct_per_h, span_s, drop_pct FROM rates WHERE host=? ORDER BY ts DESC LIMIT 1", (host,)
    ).fetchone()


def minmax(con, host, column, seconds):
    row = con.execute(
        f"SELECT MIN({column}), MAX({column}), COUNT({column}) FROM samples WHERE host=? AND ts>=?",
        (host, time.time() - seconds),
    ).fetchone()
    return row if row and row[2] else (None, None, 0)


def collector():
    con = db()
    while True:
        started = time.time()
        for host, cfg in HOSTS.items():
            try:
                data = read_host(cfg)
                ob = on_battery(data["battery"], data["battery_status"])
                con.execute(
                    "INSERT INTO samples (host, ts, temp, battery, on_batt) VALUES (?,?,?,?,?)",
                    (host, data["ts"], data["temp"], data["battery"], 1 if ob else 0),
                )
                if ob:
                    measure_rate(con, host, data["ts"])
                with LOCK:
                    STATE[host].update(ok=data, last_ok=data["ts"], error=None)
            except Exception as e:  # host wyłączony, timeout, błąd API
                with LOCK:
                    STATE[host]["error"] = f"{type(e).__name__}: {e}"[:200]
                    STATE[host]["ok"] = None
        for host in HOSTS:  # historia dysków dla wykresów; błąd nie psuje odczytu hosta
            try:
                with LOCK:
                    data = STATE[host]["ok"]
                if data and wykresy.disk_due(con, host, data.get("ts")):
                    read_vm_disks(HOSTS[host], data.get("guests") or [])
                    wykresy.record_disks(con, host, data)
            except Exception:
                pass
        try:
            r = read_router()
            dns_ok = all(rc == 0 for rc, _ in r["dns"].values())
            con.execute("INSERT INTO router VALUES (?,?,?,?)", (r["ts"], int(r["inet_ok"]), r["inet_ms"], int(dns_ok)))
            with LOCK:
                ROUTER_STATE["ok"] = r
        except Exception:  # pomiar routera nie może zatrzymać zbierania z hostów
            pass
        con.execute("DELETE FROM router WHERE ts < ?", (time.time() - RETENTION,))
        con.execute("DELETE FROM samples WHERE ts < ?", (time.time() - RETENTION,))
        con.commit()
        time.sleep(max(5, INTERVAL - (time.time() - started)))


# --- formatowanie (po polsku) ---------------------------------------------------

def num(x, digits=0):
    s = f"{x:.{digits}f}"
    return s.replace(".", ",")


def gib(b):
    return f"{num(b / 2**30, 1)} GiB" if b < 2**40 else f"{num(b / 2**40, 2)} TiB"


def hhmm(ts):
    return time.strftime("%H:%M", time.localtime(ts))


def when(ts):
    lt, now = time.localtime(ts), time.localtime()
    return hhmm(ts) if lt[:3] == now[:3] else time.strftime("%d.%m %H:%M", lt)


def duration(sec):
    d, rem = divmod(int(sec), 86400)
    h, m = divmod(rem // 60, 60)
    return f"{d} d {h} h" if d else f"{h} h {m} min"


def temp_label(t):
    if t is None:
        return "— brak odczytu"
    if t >= TEMP_HOT:
        return f"🔴 {num(t)} °C — wysoka"
    if t >= TEMP_WARM:
        return f"🟡 {num(t)} °C — podwyższona"
    return f"🟢 {num(t)} °C — w normie"


def battery_label(level, status, drop_15min):
    """Stan baterii. Część laptopów (np. ASUS) przy 100 % zgłasza „Discharging”
    mimo podłączonego zasilacza — za pracę na baterii uznajemy więc dopiero
    zgłoszenie „Discharging” przy niepełnej baterii albo spadek poziomu."""
    if level is None:
        return "— brak odczytu (sprawdź filtr Glances)"
    discharging = bool(status) and status.lower().startswith("discharg")
    if discharging and (level < 98 or drop_15min >= 1):
        return f"🔴 NA BATERII — {num(level)} % (brak prądu lub odłączony zasilacz)"
    if level < BATT_LOW:
        return f"🔴 {num(level)} % — niski poziom"
    if discharging:
        return f"🟢 {num(level)} % — pełna, poziom nie spada (zasilacz podłączony)"
    return f"🟢 {num(level)} % — na zasilaczu 🔌"


def disk_label(f):
    if not f:
        return "— brak odczytu"
    p = f["percent"]
    dot = "🔴" if p >= DISK_CRIT else "🟡" if p >= DISK_WARN else "🟢"
    return f"{dot} {num(p)} % zajęte · {gib(f['used'])} z {gib(f['size'])}"


def range_label(lo, hi, n, unit):
    if not n:
        return "— brak danych"
    return f"min {num(lo)} {unit} · maks {num(hi)} {unit}"


def history_label(r24, r7, unit):
    """One tile row with min–max from 24 h and 7 days (HOM-240: history lives in the host tile)."""
    parts = [f"{label} {num(lo)}–{num(hi)} {unit}" for label, (lo, hi, n) in (("24 h", r24), ("7 dni", r7)) if n]
    return " · ".join(parts) if parts else "— brak danych"


def mbps(bps):
    v = bps / 1e6
    return f"{num(v, 1)} Mb/s" if v < 100 else f"{num(v)} Mb/s"


def speed_txt(mb):
    return f"{num(mb / 1000, 1).replace(',0', '')} Gb/s" if mb >= 1000 else f"{num(mb)} Mb/s"


def link_label(d, cfg):
    iface, expected, desc = cfg["uplink"]
    if not d["net_plugin"]:
        return "— włącz wtyczkę network w Glances (deploy/glances)"
    u = d["uplink"]
    if not u:
        return f"— brak interfejsu {iface} w Glances"
    if u["is_up"] is False:  # None = Glances nie podał stanu — oceniamy po prędkości
        return f"🔴 łącze nieaktywne ({desc}, {iface})"
    sp = u["speed_mbps"]
    traffic = f"↓ {mbps(u['rx_bps'])} ↑ {mbps(u['tx_bps'])}"
    if not sp:
        return f"🟢 aktywne · prędkość nieznana · {traffic} ({desc})"
    if sp + 1 < expected:
        return f"🟡 {speed_txt(sp)} — mniej niż oczekiwane {speed_txt(expected)}, sprawdź kabel i port · {traffic} ({desc})"
    return f"🟢 {speed_txt(sp)} · {traffic} ({desc})"


def router_render():
    with LOCK:
        r = ROUTER_STATE["ok"]
    if not r:
        return {k: "⏳ czekam na pierwszy odczyt" for k in ("panel", "dns", "internet", "dostepnosc_24h", "dostepnosc_7d")}
    code, pms = r["panel"]
    panel = (f"🟢 odpowiada · {num(pms)} ms" if code and code < 500 else
             f"🔴 brak odpowiedzi" if code is None else f"🟡 HTTP {code}")
    rc_ext, ms_ext = r["dns"][ROUTER["dns_probe"][0]]
    rc_loc, _ = r["dns"][ROUTER["dns_probe"][1]]
    if rc_ext is None:
        dns = "🔴 brak odpowiedzi — zapasowy DNS domu nie działa"
    elif rc_ext == 0 and rc_loc == 0:
        dns = f"🟢 działa · {num(ms_ext)} ms · zna nazwy *.home (zapas dla AdGuarda)"
    elif rc_ext == 0:
        dns = f"🟡 internet tak, nazwy *.home nie — sprawdź rezerwacje i domenę home"
    else:
        dns = f"🔴 błąd odpowiedzi (kod {rc_ext})"
    if r["inet_ok"]:
        ms = r["inet_ms"]
        dot = "🟡" if ms > LATENCY_WARN else "🟢"
        internet = f"{dot} działa · opóźnienie {num(ms)} ms (" + ", ".join(
            f"{k.split(':')[0]}: {num(v) + ' ms' if v is not None else 'brak'}" for k, v in r["inet"].items()) + ")"
    else:
        internet = "🔴 brak połączenia z internetem (1.1.1.1 i 9.9.9.9 nie odpowiadają)"
    con = db()
    out = {"panel": panel, "dns": dns, "internet": internet}
    for key, sec in (("dostepnosc_24h", 86400), ("dostepnosc_7d", 7 * 86400)):
        n, ok, lo, hi, avg = con.execute(
            "SELECT COUNT(*), SUM(inet_ok), MIN(inet_ms), MAX(inet_ms), AVG(inet_ms) FROM router WHERE ts>=?",
            (time.time() - sec,)).fetchone()
        if not n:
            out[key] = "— brak danych"
            continue
        pct = ok / n * 100
        down = n - ok
        dot = "🟢" if down == 0 else "🟡" if pct >= 99 else "🔴"
        lat = f" · opóźnienie min {num(lo)} / śr {num(avg)} / maks {num(hi)} ms" if lo is not None else ""
        out[key] = f"{dot} {num(pct, 2 if down else 0)} % · bez internetu: ok. {down} min{lat}"
    con.close()
    return out


def plural(n, one, few, many):
    if n == 1:
        return one
    return few if 2 <= n % 10 <= 4 and not 12 <= n % 100 <= 14 else many


def runtime_label(level, discharging_now, rate_row):
    """Szacowany czas pracy na baterii (liniowo, do BATT_CUTOFF %)."""
    if level is None:
        return "— brak odczytu baterii"
    if not rate_row:
        if discharging_now:
            return "⏳ mierzę — wynik po ok. 10 min pracy na baterii i spadku o 2 pkt"
        return "— brak pomiaru: odłącz zasilacz na ok. 15 min, żeby zmierzyć"
    ts, rate, span, drop = rate_row
    hours = lambda pct: duration(max(0.0, pct - BATT_CUTOFF) / rate * 3600)
    src = f"tempo {num(rate, 1)} %/h, pomiar {when(ts)} ({int(span // 60)} min)"
    if discharging_now:
        left = max(0.0, level - BATT_CUTOFF) / rate
        dot = "🔴" if left < 0.5 else "🟡" if left < 1.5 else "🟢"
        return f"{dot} zostało ok. {hours(level)} · {src}"
    return f"ok. {hours(level)} od obecnych {num(level)} % · {hours(100)} od pełnej · {src}"


def guests_label(vms, cts):
    if not vms and not cts:
        return "brak (usługi działają na samym hoście)"
    stopped = [vid for vid, s in vms + cts if s != "running"]
    parts = []
    if vms:
        parts.append(f"{len(vms)} VM")
    if cts:
        parts.append(f"{len(cts)} {plural(len(cts), 'kontener', 'kontenery', 'kontenerów')} LXC")
    tail = "wszystkie działają ✅" if not stopped else "⚠️ zatrzymane: " + ", ".join(map(str, stopped))
    return " i ".join(parts) + " — " + tail


def render(host):
    cfg = HOSTS[host]
    with LOCK:
        st = dict(STATE[host])
    d = st["ok"]
    con = db()
    t24, t7 = minmax(con, host, "temp", 86400), minmax(con, host, "temp", 7 * 86400)
    b24, b7 = minmax(con, host, "battery", 86400), minmax(con, host, "battery", 7 * 86400)
    b15 = minmax(con, host, "battery", 15 * 60)
    rate_row = last_rate(con, host)
    con.close()

    out = {
        "temp_24h": range_label(*t24, "°C"),
        "temp_7d": range_label(*t7, "°C"),
        "bateria_24h": range_label(*b24, "%"),
        "bateria_7d": range_label(*b7, "%"),
        "temp_historia": history_label(t24, t7, "°C"),
        "bateria_historia": history_label(b24, b7, "%"),
    }
    if d:
        out.update({
            "stan": f"🟢 działa od {duration(d['uptime'])} · odczyt {hhmm(d['ts'])}",
            "procesor": f"{num(d['cpu'])} % · {d['cpu_model'].replace('(R)', '').replace('(TM)', '').replace(' CPU', '')}",
            "pamiec": f"{num(d['mem_used'] / d['mem_total'] * 100)} % · {gib(d['mem_used'])} z {gib(d['mem_total'])}",
            "goscie": guests_label(d["vms"], d["cts"]),
            "temperatura": temp_label(d["temp"]),
            "bateria": battery_label(d["battery"], d["battery_status"],
                                     (b15[1] - d["battery"]) if b15[2] and d["battery"] is not None else 0),
            "czas_na_baterii": runtime_label(
                d["battery"],
                on_battery(d["battery"], d["battery_status"]) and (d["battery"] < 98 or (b15[2] and b15[1] - d["battery"] >= 1)),
                rate_row,
            ),
            "dysk_systemowy": disk_label(d["fs_root"]),
            "dysk_danych": disk_label(d["fs_data"]),
            "lacze": link_label(d, cfg),
        })
    else:
        last = f" · ostatnio widziany {when(st['last_ok'])}" if st["last_ok"] else ""
        if cfg["sleeps"]:
            stan = f"🌙 uśpiony — budzi się na nocny backup ok. 01:55{last}"
        elif st["error"] is None:
            stan = "⏳ czekam na pierwszy odczyt"
        else:
            stan = f"🔴 brak odpowiedzi{last}"
        out.update({k: "—" for k in ("procesor", "pamiec", "goscie", "temperatura", "bateria", "dysk_systemowy", "dysk_danych", "lacze")})
        out["czas_na_baterii"] = runtime_label(None, False, None) if not rate_row else (
            f"ok. {duration(max(0.0, 100 - BATT_CUTOFF) / rate_row[1] * 3600)} od pełnej · pomiar {when(rate_row[0])}")
        out["stan"] = stan
    return out


# --- aktualizacje (HOM-42) -------------------------------------------------------
# Raporty z hostów (update-report, POST), obrazy Docker z What's Up Docker
# i najnowsze wydania z GitHuba. Wynik: GET /api/updates/<usługa>.

REPORT_SOURCES = {"pve": "192.168.51.10", "pbs": "192.168.51.14"}  # host raportu -> jedyny dozwolony adres
REPORT_DIR = os.environ.get("HOSTSTATS_REPORTS", "/data/reports")
REPORT_MAX = 512 * 1024           # B — limit wielkości raportu
REPORT_STALE = 3 * 3600           # s — raport z pve starszy niż to: ostrzeżenie (timer co godzinę)
WUD_URL = os.environ.get("WUD_URL", "http://192.168.51.12:8190")  # WUD w stosie metryki CT 101 (HOM-367)
WUD_KRYTYCZNE_URL = os.environ.get("WUD_KRYTYCZNE_URL", "")  # drugi WUD, w CT 109 (HOM-368); pusty = wyłączony
WUD_INTERVAL = 10 * 60            # s między odczytami WUD
GITHUB_INTERVAL = 6 * 3600        # s między odczytami wydań z GitHuba
GITHUB_REPOS = {"adguard": "AdGuardTeam/AdGuardHome", "haos": "home-assistant/operating-system"}

# Kafelek -> kontenery Docker (nazwy jak w `docker ps`); CT 101, a z CONTAINER_TILES_109 w CT 109.
CONTAINER_TILES = {
    "immich": ["immich_server", "immich_machine_learning", "immich_postgres", "immich_redis"],
    "immich-power-tools": ["immich_power_tools"],
    "vaultwarden": ["vaultwarden-vaultwarden-1", "vaultwarden-tailscale-1"],
}
# Kafelki, których kontenery są w CT 109 (sejf od HOM-370): wersje z WUD w CT 109.
CONTAINER_TILES_109 = {"vaultwarden"}
# Stos homepage działa w CT 109 (HOM-367): WUD widzi tylko CT 101, obrazy panelu aktualizuje Renovate.
LXC_TILES = {"ct101": "101", "ct102": "102", "ct103": "103", "ct104": "104", "ct105": "105", "ct106": "106",
             "ct107": "107", "ct108": "108", "ct109": "109", "ct201": "201"}
# CT na ASUS-ie (węzeł pbs): dane z raportu „pbs”, który przychodzi tylko nocą (HOM-120).
LXC_ON_ASUS = {"201"}
# CT celowo wyłączone do czasu zadania (HOM-425): wiersz „Systemy” mówi „w przygotowaniu”, nie „nie działa”.
# Usuń wpis, gdy CT ruszy (CT 106 NAS: HOM-281).
LXC_PLANNED = {"106": "HOM-281"}
# Obrazy, których wersję wyznacza inna aplikacja — nie liczymy ich jako aktualizacji.
PINNED_BY = {"immich_postgres": "ustala Immich"}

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


def names_txt(names, total=None, limit=4):
    names = [n for n in names if n]
    if not names:
        return "—"
    more = max(total or 0, len(names)) - min(limit, len(names))
    return ", ".join(names[:limit]) + (f" i jeszcze {more}" if more > 0 else "")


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
            "auto": unattended_label(uu), "sprawdzono": f"raport {when(rep['ts'])}"}


UU_STALE = 36 * 3600  # przebieg codziennie ok. 05:30; dłuższa przerwa oznacza problem


def unattended_label(uu):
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
    if time.time() - t > UU_STALE:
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
        return render_app_updates((rep.get("homeassistant") or {}).get("os_version"), "haos",
                                  "")
    return None


UPDATE_TILES = {"lenovo", "asus", "adguard", "homeassistant", *LXC_TILES, *CONTAINER_TILES}


# --- kafelki zbiorcze aktualizacji (HOM-240) -------------------------------------
# Strona „Kopie i aktualizacje” ma dwa kafelki z wierszem na pozycję zamiast kafelka na usługę:
# GET /api/updates/systemy (hosty i każdy CT z LXC_TILES) i GET /api/updates/aplikacje (każdy stos
# Docker z etykiety compose w WUD, AdGuard Home i Home Assistant OS). Kafelki używają display:
# dynamic-list, więc nowy CT albo stos pojawia się sam. Pojedyncze /api/updates/<usługa> zostają.

STACK_NAMES = {"immich": "Immich", "immich-power-tools": "Immich Power Tools", "vaultwarden": "Vaultwarden",
               "homepage": "Homepage", "ezviz-proxy": "Wizjer EZVIZ", "filebrowser": "FileBrowser",
               "firefly": "Firefly III", "jellyfin": "Jellyfin", "navidrome": "Navidrome",
               "paperless": "Paperless-ngx", "pocket-id": "Pocket ID", "poczta": "Poczta", "spliit": "Spliit",
               "glos": "Asystent głosowy", "pytania": "Pytania do Claude'a", "wymiana": "Wymiana plików", "zdrowie": "Zdrowie",
               "metryki": "Metryki stosów", "wud-krytyczne": "WUD (CT 109)"}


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


# --- poczta (HOM-123) ------------------------------------------------------------
# Kontener poczta (/opt/poczta) zapisuje stan każdego konta w /opt/poczta/stan/<konto>.json
# i co minutę zyje.json; katalog jest zamontowany tutaj tylko do odczytu. Wynik: GET /api/poczta.
# Pole „odsiew”: stan odsiewu poczty (HOM-135), osobno od stanu kont.

MAIL_DIR = os.environ.get("HOSTSTATS_POCZTA", "/poczta-stan")
MAIL_ACCOUNTS = ("wp", "gmail", "gmail2", "gmail3", "outlook", "hotmail")
MAIL_ALIVE = 10 * 60      # s — starsze bicie serca: kontener nie działa
MAIL_STALE = 2 * 3600     # s — tyle bez udanej synchronizacji (poza pierwszą, długą) to ostrzeżenie


def _mail_json(name):
    try:
        with open(os.path.join(MAIL_DIR, name)) as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def mail_line(s, now):
    """One tile line for an account: (text, level) where level 0 ok, 1 warning, 2 error."""
    if not s:
        return "⚪ brak stanu (konto jeszcze nie sprawdzone)", 1
    n = s.get("wiadomosci")
    msgs = f"{n:,}".replace(",", " ") + " wiad." if isinstance(n, int) else "? wiad."
    last_ok = s.get("ostatni_sukces")
    ok_txt = f"ostatnio OK {when(last_ok)}" if last_ok else "jeszcze bez udanej synchronizacji"
    wynik = s.get("wynik")
    if wynik == "nieuzywane":  # extra account without an address (HOM-139)
        return "— nieużywane (brak adresu)", 0
    if wynik == "brak-sekretu":
        return "⚪ czeka na hasło lub logowanie (docs/poczta.md)", 1
    if wynik == "blad":
        return f"❌ {s.get('blad', 'błąd')[:160]} · {ok_txt}", 2
    start = s.get("start") or s.get("ostatnia_proba") or now
    if wynik == "w-toku" and not last_ok:
        return f"🔄 pierwsza synchronizacja od {when(start)} · {msgs}", 0
    if wynik == "w-toku" and now - start > MAIL_STALE:
        return f"⚠️ synchronizacja trwa od {when(start)} · {msgs} · {ok_txt}", 1
    if last_ok and now - last_ok > MAIL_STALE and wynik != "w-toku":
        return f"⚠️ {msgs} · {ok_txt}", 1
    return f"✅ {msgs} · {ok_txt}", 0


def mail_render(now=None):
    now = time.time() if now is None else now
    out, levels = {}, []
    for konto in MAIL_ACCOUNTS:
        out[konto], lvl = mail_line(_mail_json(f"{konto}.json"), now)
        levels.append(lvl)
    alive = _mail_json("zyje.json") or {}
    if not alive.get("ts") or now - alive["ts"] > MAIL_ALIVE:
        out["stan"] = "❌ kontener poczta nie działa" + (f" (ostatnio {when(alive['ts'])})" if alive.get("ts") else "")
    elif max(levels) == 2:
        bad = levels.count(2)
        out["stan"] = f"❌ {bad} {plural(bad, 'konto', 'konta', 'kont')} z błędem"
    elif max(levels) == 1:
        out["stan"] = "⚠️ " + ", ".join(k for k, l in zip(MAIL_ACCOUNTS, levels) if l == 1) + ": sprawdź"
    else:
        out["stan"] = "✅ wszystkie konta zsynchronizowane"
    out["odsiew"] = triage_line(_mail_json("odsiew.json"), now)
    return out


# Odsiew (HOM-135): usługa `odsiew` zapisuje /opt/poczta/stan/odsiew.json po każdym przebiegu.
TRIAGE_LABELS = (("do-zrobienia", "do zrobienia"), ("wazne", "ważne"), ("podejrzane", "podejrzane"),
                 ("ludzie", "od ludzi"), ("rachunki", "rachunki"), ("urzedy", "urzędy"), ("podroze", "podróże"),
                 ("okazja", "okazje"), ("niepewne", "niepewne"), ("alert", "alerty kont"),
                 ("praca", "oferty pracy"), ("informacja", "informacje"),
                 ("paragon", "paragony"), ("szum", "szum"), ("bez-oceny", "bez oceny"))


def triage_line(s, now):
    """Tile line for the mail triage: state, today's counts, last report."""
    if not s or not s.get("ts"):
        return "⚪ nie wdrożony (docs/poczta.md)"
    if now - s["ts"] > max(3 * s.get("co_ile", 600), MAIL_ALIVE):
        return f"❌ usługa odsiew nie działa (ostatnio {when(s['ts'])})"
    blad = s.get("blad")
    if blad == "brak-klucza":
        return "⚪ czeka na klucz Jev (docs/poczta.md)"
    dzis = s.get("dzis") or {}
    counts = ", ".join(f"{dzis[k]} {name}" for k, name in TRIAGE_LABELS if dzis.get(k)) or "brak nowej poczty"
    rap = s.get("raport") or {}
    if rap.get("wyslany"):
        rap_txt = f" · raport wysłany {when(rap['ts'])}" if rap.get("ts") else " · raport wysłany"
    elif rap.get("blad") == "brak-webhooka":
        rap_txt = " · raport tylko w pliku (brak webhooka)"
    elif rap.get("blad"):
        rap_txt = f" · raport nie wysłany: {rap['blad'][:60]}"
    else:
        rap_txt = ""
    if blad == "limit-dzienny":
        return f"⚠️ limit dzienny Jev ({s.get('limit', '?')}) · dziś: {counts}{rap_txt}"
    if blad:
        return f"❌ {blad[:120]} · dziś: {counts}{rap_txt}"
    icon = "⚠️" if rap.get("blad") and rap.get("blad") != "brak-webhooka" else "🧪"
    return f"{icon} tryb próbny · dziś: {counts}{rap_txt}"


# --- finanse: pobieranie z banków (HOM-150) -----------------------------------------
# Kontener bank-sync (/opt/firefly) zapisuje /opt/firefly/stan/eb-sync.json po każdym dziennym
# pobraniu z Enable Banking; katalog jest zamontowany tutaj tylko do odczytu. Wynik: GET /api/finanse.

FIN_DIR = os.environ.get("HOSTSTATS_FINANSE", "/finanse-stan")
FIN_STALE = 26 * 3600        # s — pobieranie jest raz dziennie; starszy stan: usługa nie działa
FIN_CONSENT_WARN = 14        # dni przed końcem zgody banku: ostrzeżenie


def _fin_json():
    try:
        with open(os.path.join(FIN_DIR, "eb-sync.json")) as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def fin_consent_days(s, now):
    """Days until the bank consent ends, or None when unknown."""
    try:
        end = datetime.date.fromisoformat(s.get("zgoda_do") or "")
    except ValueError:
        return None
    return (end - datetime.date.fromtimestamp(now)).days


def fin_bank_line(s, now):
    """One line per bank: (text, level) where level 0 ok, 1 warning, 2 error."""
    name = s.get("nazwa", "?")
    days = fin_consent_days(s, now)
    if s.get("zgoda_wygasla") or (days is not None and days < 0):
        return f"{name}: ❌ zgoda banku wygasła — połącz ponownie w Importerze", 2
    last_ok = s.get("ostatni_sukces")
    if s.get("wynik") != "ok":
        ok_txt = f" · ostatnio OK {when(last_ok)}" if last_ok else ""
        return f"{name}: ❌ {str(s.get('blad', 'błąd'))[:140]}{ok_txt}", 2
    n = s.get("nowe", 0)
    txt = f"{name}: ✅ {n} {plural(n, 'nowa', 'nowe', 'nowych')}"
    if days is not None and days <= FIN_CONSENT_WARN:
        return f"{name}: ⚠️ zgoda banku wygasa za {days} {plural(days, 'dzień', 'dni', 'dni')} · {n} {plural(n, 'nowa', 'nowe', 'nowych')}", 1
    return txt, 0


def fin_render(now=None):
    now = time.time() if now is None else now
    s = _fin_json()
    if not s or not s.get("ts"):
        return {"stan": "⚪ pobieranie z banków nie wdrożone (docs/finanse.md)", "banki": "—", "zgody": "—"}
    banks = s.get("banki") or {}
    lines = [fin_bank_line(b, now) for _, b in sorted(banks.items())]
    worst = max((lvl for _, lvl in lines), default=0)
    bad = sum(1 for _, lvl in lines if lvl == 2)
    if now - s["ts"] > FIN_STALE:
        stan = f"❌ pobieranie nie działa (ostatnio {when(s['ts'])})"
    elif not banks:
        stan = "⚪ brak podłączonych banków"
    elif worst == 2:
        stan = f"❌ {bad} {plural(bad, 'bank', 'banki', 'banków')} z błędem · {when(s['ts'])}"
    elif worst == 1:
        stan = f"⚠️ pobrane {when(s['ts'])} · zgoda banku do odnowienia"
    else:
        stan = f"✅ pobrane {when(s['ts'])}"
    ends = sorted(b["zgoda_do"] for b in banks.values() if fin_consent_days(b, now) is not None)
    zgody = "—"
    if ends:
        first = datetime.date.fromisoformat(ends[0])
        zgody = f"najbliższa wygasa {first:%d.%m.%Y}"
    return {"stan": stan, "banki": " · ".join(t for t, _ in lines) or "—", "zgody": zgody}


# --- zrzuty baz przed kopią poza domem (HOM-250) ------------------------------------
# Skrypt zrzuty-baz na pve (hook vzdump, ok. 02:00) zapisuje /mnt/crucial/zrzuty-stan/stan.json
# (bez sekretów); katalog jest zamontowany tutaj tylko do odczytu. Wynik: GET /api/zrzuty.

DUMPS_DIR = os.environ.get("HOSTSTATS_ZRZUTY", "/zrzuty-stan")
DUMPS_STALE = 26 * 3600      # s — zrzuty co noc; starszy stan: noc bez zrzutów
DUMPS_NAMES = {"vaultwarden": "Sejf", "firefly": "Firefly", "spliit": "Spliit"}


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
        return {"stan": "⚪ zrzuty baz nie wdrożone (deploy/nightly-backup)", "pozycje": "—"}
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


# --- zdrowie: ostatnie pobranie z Garmina, Withings i Tanity (HOM-278) -------------------
# Kontener zbieracz (stos zdrowie, CT 101) zapisuje /mnt/crucial/zdrowie/stan/stan.json: tylko
# czasy prób, błędy i liczbę nowych plików, nigdy wartości zdrowotnych. Wynik: GET /api/zdrowie.

HEALTH_DIR = os.environ.get("HOSTSTATS_ZDROWIE", "/zdrowie-stan")
HEALTH_STALE = 50 * 3600     # s — pobieranie raz dziennie; dwie doby bez sukcesu = źródło nie działa
HEALTH_NAMES = {"garmin": "Garmin", "withings": "Withings", "tanita": "Tanita"}


def _health_json():
    try:
        with open(os.path.join(HEALTH_DIR, "stan.json")) as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def health_line(name, e, now):
    """(text, level): 0 ok, 1 waiting for the owner, 2 error."""
    ok = e.get("ostatni_sukces")
    err = e.get("blad")
    if not e:
        return f"{name}: ⚪ jeszcze nie pobierano", 1
    if err and str(err).startswith("czeka na konfigurację") and not ok:
        return f"{name}: ⚪ czeka na konfigurację", 1
    if err or not ok or now - ok > HEALTH_STALE:
        last = f" · ostatnio OK {when(ok)}" if ok else ""
        why = str(err)[:100] if err else "brak udanego pobrania"
        return f"{name}: ❌ {why}{last}", 2
    return f"{name}: ✅ {when(ok)}", 0


def health_render(now=None):
    now = time.time() if now is None else now
    s = _health_json()
    if not s or not s.get("ts"):
        return {"stan": "⚪ zbieracz zdrowia nie wdrożony (docs/zdrowie.md)", "zrodla": "—", "wykresy": "—"}
    srcs = s.get("zrodla") or {}
    lines = [health_line(HEALTH_NAMES[k], srcs.get(k) or {}, now) for k in HEALTH_NAMES]
    bad = sum(1 for _, lvl in lines if lvl == 2)
    waiting = sum(1 for _, lvl in lines if lvl == 1)
    if bad:
        stan = f"❌ {bad} {plural(bad, 'źródło', 'źródła', 'źródeł')} z błędem"
    elif waiting:
        stan = f"⚪ {waiting} {plural(waiting, 'źródło czeka', 'źródła czekają', 'źródeł czeka')} na konfigurację"
    else:
        stan = "✅ wszystkie źródła pobrane"
    w = s.get("wykresy") or {}
    if w.get("blad"):
        wykresy = f"❌ {str(w['blad'])[:100]}"
    elif w.get("ts"):
        wykresy = f"✅ odświeżone {when(w['ts'])}"
    else:
        wykresy = "—"
    return {"stan": stan, "zrodla": " · ".join(t for t, _ in lines), "wykresy": wykresy}


# --- panel „Dom” dla rodziny (HOM-245) ----------------------------------------------
# Jedna linia „wszystko działa / coś nie działa” dla drugiego panelu Homepage (deploy/homepage/dom).
# Źródło: ostatni wynik sond Gatusa (ten sam stos, sieć compose), tylko aplikacje z panelu „Dom”;
# bez hostów, agentów, kopii i aktualizacji. Wynik: GET /api/dom.

GATUS_URL = os.environ.get("HOSTSTATS_GATUS_URL", "http://gatus:8080")
# Nazwa sondy w gatus/config.yaml → nazwa aplikacji na panelu „Dom”.
DOM_APPS = {
    "Immich": "Zdjęcia",
    "Jellyfin": "Filmy",
    "Navidrome": "Muzyka",
    "FileBrowser Quantum": "Wgrywanie",
    "Home Assistant": "Dom",
    "Rozliczenia (Spliit)": "Rozliczenia",
    "Firefly III": "Finanse",
    "Paperless-ngx": "Dokumenty",
    "Logowanie (Pocket ID)": "Logowanie",
}


def dom_render(statuses=None):
    """Linia stanu panelu „Dom”: 🟢 wszystko działa, 🔴 lista niedziałających, ⚪ brak danych."""
    if statuses is None:
        try:
            statuses = _get(f"{GATUS_URL}/api/v1/endpoints/statuses", {})
        except (OSError, ValueError):
            return {"stan": "⚪ Brak danych o stanie aplikacji"}
    seen, down = 0, []
    for ep in statuses if isinstance(statuses, list) else []:
        label = DOM_APPS.get(ep.get("name")) if isinstance(ep, dict) else None
        results = (ep.get("results") or []) if label else []
        if not results:
            continue
        seen += 1
        if not results[-1].get("success"):
            down.append(label)
    if not seen:
        return {"stan": "⚪ Brak danych o stanie aplikacji"}
    if down:
        return {"stan": "🔴 Nie działa: " + ", ".join(sorted(set(down)))}
    return {"stan": "🟢 Wszystko działa"}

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
        return {"stan": "⚪ nie wdrożona (deploy/nightly-backup)", "szczegoly": "—", "narzedzia": vers}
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


# --- dokumenty: terminy z Paperless (HOM-163) -----------------------------------------
# Kontener terminy (/opt/paperless) zapisuje /opt/paperless/stan/terminy.json po każdym przebiegu;
# katalog jest zamontowany tutaj tylko do odczytu. Wynik: GET /api/terminy.
# „Otwarty” termin = pole Termin ustawione, „Załatwione” niezaznaczone.

TERM_DIR = os.environ.get("HOSTSTATS_DOKUMENTY", "/dokumenty-stan")
TERM_STALE_MIN = 30 * 60     # s — najkrótszy czas bez przebiegu uznawany za awarię usługi
TERM_SHOWN = 3               # tyle pozycji mieści się w linii kafelka


def _term_json():
    try:
        with open(os.path.join(TERM_DIR, "terminy.json")) as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def term_item(p):
    """One deadline for a tile line: „20.11 opłacić 1 234,50 zł — tytuł”."""
    try:
        d = f"{datetime.date.fromisoformat(p.get('termin') or ''):%d.%m}"
    except ValueError:
        d = "?"
    co = " ".join(x for x in (p.get("akcja"), p.get("kwota")) if x)
    return f"{d} {co} — {str(p.get('tytul', '?'))[:40]}"


def term_list(items):
    txt = " · ".join(term_item(p) for p in items[:TERM_SHOWN])
    return txt + (f" · i {len(items) - TERM_SHOWN} więcej" if len(items) > TERM_SHOWN else "") if items else "—"


def term_render(now=None):
    now = time.time() if now is None else now
    s = _term_json()
    if s and s.get("blad") and not s.get("ts"):   # the service runs, but no pass has succeeded yet
        return {"stan": f"❌ odczyt terminów nie działa: {str(s['blad'])[:120]}", "najblizsze": "—", "po_terminie": "—"}
    if not s or not s.get("ts"):
        return {"stan": "⚪ terminy z dokumentów nie wdrożone (docs/dokumenty.md)", "najblizsze": "—", "po_terminie": "—"}
    # the file holds dated items; what is overdue is decided now, not when the file was written
    today = datetime.date.fromtimestamp(now).isoformat()
    items = (s.get("po_terminie") or []) + (s.get("najblizsze") or [])
    late = [p for p in items if str(p.get("termin", "")) < today]
    soon = [p for p in items if str(p.get("termin", "")) >= today]
    n_txt = f"{len(soon)} {plural(len(soon), 'termin', 'terminy', 'terminów')} w 30 dni"
    if now - s["ts"] > max(TERM_STALE_MIN, 3 * s.get("co_ile", 600)):
        stan = f"❌ odczyt terminów nie działa (ostatnio {when(s['ts'])})"
    elif late:
        stan = f"⚠️ {len(late)} po terminie · {n_txt}"
    elif s.get("blad"):
        stan = f"⚠️ błąd usługi terminy: {str(s['blad'])[:120]}"
    elif soon:
        stan = f"📅 {n_txt}"
    else:
        stan = "✅ brak terminów w 30 dni"
    return {"stan": stan, "najblizsze": term_list(soon), "po_terminie": term_list(late)}


def term_ha(now=None):
    """Numbers for Home Assistant REST sensors (HOM-164): GET /api/terminy/ha.
    Counts are null until the first successful pass, so HA shows „nieznany” instead of 0;
    `aktualne` is false when the service is down or stale (counts then come from the last pass)."""
    now = time.time() if now is None else now
    s = _term_json()
    out = {"aktualne": False, "n_po_terminie": None, "n_30_dni": None, "najblizszy_termin": None,
           "najblizszy_opis": None, "po_terminie_opis": None}
    if not s or not s.get("ts"):
        return out
    today = datetime.date.fromtimestamp(now).isoformat()
    items = sorted((s.get("po_terminie") or []) + (s.get("najblizsze") or []), key=lambda p: str(p.get("termin", "")))
    late = [p for p in items if str(p.get("termin", "")) < today]
    soon = [p for p in items if str(p.get("termin", "")) >= today]
    fresh = now - s["ts"] <= max(TERM_STALE_MIN, 3 * s.get("co_ile", 600))
    out.update(aktualne=fresh and not s.get("blad"), n_po_terminie=len(late), n_30_dni=len(soon),
               najblizszy_termin=str(soon[0].get("termin")) if soon else None,
               najblizszy_opis=term_item(soon[0]) if soon else None,
               po_terminie_opis=term_list(late) if late else None)
    return out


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
DLA_TITLE = 40               # znaków tytułu w wierszu
LINEAR_API = "https://api.linear.app/graphql"
LINEAR_LABEL = "czeka-na-właściciela"
LINEAR_LIST = "https://linear.app/pawel-linkshell-homelab/team/HOM/active"
GITHUB_HOME_REPO = "pawellinkshell/homelab"
PAPERLESS_URL = "http://192.168.51.12:8000"
IMPORTER_URL = "https://finanse.tail5ef6d5.ts.net:8443"
UPDATES_PAGE = "http://192.168.51.26:3000/#kopie-i-aktualizacje"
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
    """Open HOM issues labelled czeka-na-właściciela, urgent first (same filter as scripts/agent/owner-inbox)."""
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


def _short(text):
    text = " ".join(str(text or "?").split())
    return text if len(text) <= DLA_TITLE else text[:DLA_TITLE - 1] + "…"


def dla_remote(src, now):
    """(note, items, level) for Linear or GitHub from the cache; note None = plain count."""
    if not os.environ.get(DLA_FETCH[src][0], "").strip():
        return "⚪ brak klucza (docs/sekrety.md)", [], 0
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

VZDUMP = {"task": None, "ts": None, "error": None}
VZDUMP_STALE = 36 * 3600  # nocne zadanie 02:00; starsza ostatnia kopia = noc bez kopii
VZDUMP_READ_STALE = 30 * 60  # tyle bez udanego odczytu z PVE (odczyt co 10 min) to ostrzeżenie
PANEL_ORIGIN = os.environ.get("HOSTSTATS_PANEL_ORIGIN", "http://192.168.51.26:3000")
DOT = ("🟢", "🟡", "🔴")
HOST_NAMES = {"lenovo": "Lenovo", "asus": "ASUS"}
HOST_CHECKS = (("stan", ""), ("goscie", "goście: "), ("temperatura", "temperatura "), ("bateria", "bateria "),
               ("dysk_systemowy", "dysk systemowy "), ("dysk_danych", "dysk danych "), ("lacze", "sieć "))


def read_vzdump():
    """Last vzdump task on the Lenovo node (same PVE API call as the tile „Ostatni vzdump”)."""
    cfg = HOSTS["lenovo"]
    tid, tsec = (os.environ.get(v, "") for v in cfg["token"])
    url = f"https://{cfg['ip']}:8006/api2/json/nodes/{cfg['node']}/tasks?typefilter=vzdump&limit=1"
    data = _get(url, {"Authorization": f"PVEAPIToken={tid}={tsec}"})["data"]
    return data[0] if data else {}


def level(text):
    text = text or ""
    if "🔴" in text or "❌" in text:
        return 2
    return 1 if "🟡" in text or "⚠" in text else 0


def plain(text):
    """Tile text without the leading status icon."""
    return re.sub(r"^[^\w(]+", "", text or "").strip()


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
# żółknie; pole dysk_ct101 w /api/summary czyta też smoke (HOM-249, część 2).
CT101_DISK_WARN, CT101_DISK_CRIT = 85, 95  # %


def ct101_disk(now=None):
    now = time.time() if now is None else now
    with LOCK:
        d = STATE.get("lenovo", {}).get("ok")
    if not d or now - d["ts"] > CT101_MEM_STALE:
        return None
    g = next((g for g in d.get("guests") or () if g.get("kind") == "ct" and str(g.get("vmid")) == "101"), None)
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
    disk = ct101_disk(now)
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
    mail = mail_render(now)["stan"]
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
BACKUP_WAKE = "01:55"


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
ASUS_AWAKE = ((2, 5), (4, 40))  # (godz., min) czasu lokalnego, kiedy ASUS na pewno działa (wstaje ok. 01:55)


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


TERM_ROWS = 6                # tyle terminów pokazuje kafelek (telefon: 3, reszta po „Pokaż wszystkie”)
FILE_EXT = re.compile(r"\.(pdf|jpe?g|png|heic|tiff?|docx?|xlsx?|odt|eml|txt)$", re.I)
# Pieces of file names in Paperless titles (mail attachments, scans): prefix, dates, hashes, long numbers.
FILE_PREFIX = re.compile(r"^(poczta|mail|scan|skan|img|image|pdf|photo|zdjecie)(?=[-_ ]|\d|$)", re.I)
FILE_JUNK = re.compile(r"(?<![^\W_])(\d{4}[-_.]?\d{2}[-_.]?\d{2}|(?=[0-9a-f]*\d)(?=[0-9a-f]*[a-f])[0-9a-f]{6,}|\d{5,})(?![^\W_])", re.I)
GENERIC = {"", "dok", "doc", "document", "dokument", "plik", "file", "skan", "scan"}


def doc_title(p):
    """Document title without file-name parts (extension, `poczta-` prefix, dates, hashes, long numbers);
    nothing meaningful left -> „dokument <id>”."""
    t = FILE_EXT.sub("", " ".join(str(p.get("tytul") or "").split()))
    t = FILE_PREFIX.sub("", t)
    t = FILE_JUNK.sub(" ", t)
    t = " ".join(re.sub(r"[-_]+", " ", t).split()).strip(" .,")
    if t.lower() in GENERIC or not re.search(r"[^\W\d_]{2}", t):
        return f"dokument {p.get('id', '?')}"
    return _short(t[0].upper() + t[1:])


def term_rows(now=None):
    now = time.time() if now is None else now
    rows = [{"nazwa": "Stan", "stan": term_render(now)["stan"], "link": f"{PAPERLESS_URL}/view/1"}]
    s = _term_json() or {}
    if not s.get("ts"):
        return {"pozycje": rows}
    today = datetime.date.fromtimestamp(now).isoformat()
    items = sorted((s.get("po_terminie") or []) + (s.get("najblizsze") or []), key=lambda p: str(p.get("termin", "")))
    for p in items[:TERM_ROWS]:
        try:
            d = f"{datetime.date.fromisoformat(str(p.get('termin'))):%d.%m}"
        except ValueError:
            d = "?"
        late = "⚠️ " if str(p.get("termin", "")) < today else ""
        rows.append({"nazwa": f"{late}{d} · {doc_title(p)}", "stan": p.get("kwota") or p.get("akcja") or "—",
                     "link": f"{PAPERLESS_URL}/documents/{p.get('id')}/details"})
    if len(items) > TERM_ROWS:
        rows.append({"nazwa": "·", "stan": f"i {len(items) - TERM_ROWS} więcej", "link": f"{PAPERLESS_URL}/view/1"})
    return {"pozycje": rows}


# --- paragony: automatic receipt reading (HOM-331) -------------------------------------
# The terminy container also reads receipt scans (paragony_krok.py) and puts its counts into
# terminy.json under "paragony". A stale file is reported by the deadlines tile. GET /api/paragony.

def receipts_render(now=None):
    s = _term_json() or {}
    p = s.get("paragony") or {}
    if not p.get("wlaczone"):
        return {"stan": "⚪ automat paragonów wyłączony (docs/finanse.md)", "liczby": "—", "dzis": "—"}
    n, chk, ff = (int(p.get(k) or 0) for k in ("paragony", "do_sprawdzenia", "w_firefly"))
    if p.get("blad"):
        stan = f"⚠️ {str(p['blad'])[:120]}"
    elif chk:
        stan = f"⚠️ {chk} do sprawdzenia (notatka w dokumencie)"
    else:
        stan = "✅ odczytane, sumy się zgadzają"
    liczby = f"{n} {plural(n, 'paragon', 'paragony', 'paragonów')} · {ff} z transakcją w Firefly III"
    dzis = int(p.get("odczytane") or 0)
    return {"stan": stan, "liczby": liczby, "dzis": f"{dzis} {plural(dzis, 'odczyt', 'odczyty', 'odczytów')}"}


DETAILS_BASE = os.environ.get("HOSTSTATS_PUBLIC", "http://192.168.51.26:8080")
DETAIL_LABELS = (("stan", "Stan"), ("wersja", "Wersja"), ("dostepna", "Dostępna"), ("auto", "Auto-poprawki"),
                 ("okno", "Okno serwisowe"), ("sprawdzono", "Sprawdzono"))
UPDATES_DOC = "https://github.com/pawellinkshell/homelab/blob/main/docs/aktualizacje.md"


def detail_link(key):
    return f"{DETAILS_BASE}/szczegoly/{key}"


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


# --- HTTP -----------------------------------------------------------------------

def chart_page(path):
    """Strona z wykresami historii dla widżetu iframe panelu (HOM-243)."""
    limits = {"temp": (TEMP_WARM, TEMP_HOT), "batt": BATT_LOW, "lat": LATENCY_WARN, "disk": (DISK_WARN, DISK_CRIT)}
    hosts = [(h, HOST_NAMES.get(h, h), cfg["sleeps"]) for h, cfg in HOSTS.items()]
    return wykresy.page(path, db, limits, hosts, PANEL_ORIGIN)


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        parts = self.path.strip("/").split("/")
        if parts == ["health"]:
            return self._send(200, {"ok": True})
        if parts[0] == "wykres":
            return self._send_raw(*chart_page(self.path))
        if parts == ["api", "router"]:
            return self._send(200, router_render())
        if parts == ["api", "poczta"]:
            return self._send(200, mail_render())
        if parts == ["api", "finanse"]:
            return self._send(200, fin_render())
        if parts == ["api", "zrzuty"]:
            return self._send(200, dumps_render())
        if parts == ["api", "zdrowie"]:
            return self._send(200, health_render())
        if parts == ["api", "dom"]:
            return self._send(200, dom_render())
        if parts == ["api", "poza-domem"]:
            return self._send(200, offsite_render())
        if parts == ["api", "vzdump"]:
            return self._send(200, vzdump_render())
        if parts == ["api", "terminy"]:
            return self._send(200, term_render())
        if parts == ["api", "terminy", "wiersze"]:
            return self._send(200, term_rows())
        if parts == ["api", "paragony"]:
            return self._send(200, receipts_render())
        if parts == ["api", "asus", "wiersze"]:
            return self._send(200, host_rows("asus"))
        if len(parts) == 4 and parts[:3] == ["api", "asus", "dostepnosc"] and parts[3] in ASUS_PORTS:
            return self._send(*asus_availability(parts[3]))
        if parts == ["api", "pbs"]:
            return self._send(200, pbs_render())
        if len(parts) == 4 and parts[:3] == ["api", "pbs", "grupa"]:
            return self._send(200, pbs_group(parts[3]))
        if len(parts) == 2 and parts[0] == "szczegoly":
            page = details_html(parts[1])
            if page is None:
                return self._send(404, {"error": "nieznana pozycja"})
            return self._send_html(page)
        if parts == ["api", "terminy", "ha"]:
            return self._send(200, term_ha())
        if parts == ["api", "dla-mnie"]:
            return self._send(200, dla_render())
        if parts == ["api", "agenci"]:
            return self._send(200, agents_render())
        if parts == ["api", "summary"]:
            # custom.js panelu czyta to z przeglądarki (inny port niż Homepage), stąd CORS tylko tutaj
            return self._send(200, summary_render(), {"Access-Control-Allow-Origin": PANEL_ORIGIN, "Vary": "Origin"})
        if len(parts) == 2 and parts[0] == "api" and parts[1] in HOSTS:
            return self._send(200, render(parts[1]))
        if parts == ["api", "updates", "systemy"]:
            return self._send(200, render_systems())
        if parts == ["api", "updates", "aplikacje"]:
            return self._send(200, render_apps())
        if len(parts) == 3 and parts[:2] == ["api", "updates"] and parts[2] in UPDATE_TILES:
            return self._send(200, render_updates(parts[2]))
        return self._send(404, {"error": "nieznana ścieżka"})

    def do_POST(self):
        parts = self.path.strip("/").split("/")
        if not (len(parts) == 3 and parts[:2] == ["api", "report"] and parts[2] in REPORT_SOURCES):
            return self._send(404, {"error": "nieznana ścieżka"})
        host = parts[2]
        if self.client_address[0] != REPORT_SOURCES[host]:
            return self._send(403, {"error": "raport tylko z adresu hosta"})
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            length = -1
        if not 0 < length <= REPORT_MAX:
            return self._send(413, {"error": "zły rozmiar raportu"})
        try:
            save_report(host, self.rfile.read(length))
        except (ValueError, OSError) as e:
            return self._send(400, {"error": str(e)[:200]})
        return self._send(200, {"ok": True})

    def _send(self, code, body, headers=None):
        raw = json.dumps(body, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        for k, v in (headers or {}).items():
            self.send_header(k, v)
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def _send_raw(self, code, raw, headers):
        self.send_response(code)
        for k, v in headers.items():
            self.send_header(k, v)
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def _send_html(self, page):
        raw = page.encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Security-Policy", "default-src 'none'; style-src 'unsafe-inline'")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def log_message(self, *args):
        pass


# --- pliki stanu z CT 101 (HOM-367) ------------------------------------------
# hoststats działa w CT 109 i nie widzi /opt/<aplikacja>/stan ani /mnt/crucial. metryki-stan w CT 101
# podaje stałą listę plików jako {"czas", "pliki": {"<katalog>/<plik>": JSON albo null}}; tu kopia
# trafia do STAN_KOPIA/<katalog>/<plik> (null = plik usunięty), a HOSTSTATS_POCZTA itd. wskazują
# te katalogi. Gdy CT 101 nie odpowiada, kopia zostaje: kafelki same pokażą stare czasy.

STAN_URL = os.environ.get("HOSTSTATS_STAN_URL", "")
STAN_KOPIA = os.environ.get("HOSTSTATS_STAN_KOPIA", "/data/stan")
STAN_INTERVAL = 60  # s
STAN_KATALOGI = {"poczta", "finanse", "dokumenty", "zrzuty", "zdrowie"}
STAN_PLIK = re.compile(r"^[a-z0-9-]+\.json$")
STAN = {"ts": None, "error": None}


def stan_save(bundle, root=None):
    """Write the files of one bundle; return how many were written. Unknown keys are skipped."""
    root = root or STAN_KOPIA
    files = bundle.get("pliki") if isinstance(bundle, dict) else None
    if not isinstance(files, dict):
        raise ValueError("brak pola pliki")
    n = 0
    for key, value in files.items():
        d, _, name = str(key).partition("/")
        if d not in STAN_KATALOGI or not STAN_PLIK.match(name):
            continue
        path = os.path.join(root, d, name)
        if value is None:
            try:
                os.remove(path)
            except FileNotFoundError:
                pass
            continue
        os.makedirs(os.path.join(root, d), exist_ok=True)
        tmp = path + ".tmp"
        with open(tmp, "w") as f:
            json.dump(value, f, ensure_ascii=False)
        os.replace(tmp, path)
        n += 1
    return n


def stan_collector():
    while True:
        try:
            stan_save(_get(STAN_URL, {}))
            with LOCK:
                STAN.update(ts=time.time(), error=None)
        except Exception as e:  # noqa: BLE001 — każdy błąd to tylko stara kopia
            with LOCK:
                STAN["error"] = str(e)[:200]
        time.sleep(STAN_INTERVAL)


def stan_age(now=None):
    """For /api/summary: None without STAN_URL, else age of the last good copy and the last error."""
    if not STAN_URL:
        return None
    now = time.time() if now is None else now
    with LOCK:
        ts, err = STAN["ts"], STAN["error"]
    return {"wiek_s": int(now - ts) if ts else None, "blad": err}


if __name__ == "__main__":
    db().close()
    if STAN_URL:
        threading.Thread(target=stan_collector, daemon=True).start()
    threading.Thread(target=collector, daemon=True).start()
    threading.Thread(target=updates_collector, daemon=True).start()
    threading.Thread(target=dla_collector, daemon=True).start()
    threading.Thread(target=pbs_collector, daemon=True).start()
    ThreadingHTTPServer(("0.0.0.0", 8080), Handler).serve_forever()
