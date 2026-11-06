#!/usr/bin/env python3
"""hoststats — zbieracz stanu hostów PVE dla kafelków Homepage (HOM-35).

Co minutę odpytuje Glances i API PVE obu hostów, zapisuje temperaturę CPU
i poziom baterii do SQLite (historia 8 dni) i udostępnia gotowe, opisane
po polsku wartości pod http://hoststats:8080/api/<host> — tylko w sieci
Dockera stosu Homepage (port nie jest publikowany).

Sekrety czyta ze zmiennych środowiskowych (te same co Homepage, z .env):
HOMEPAGE_VAR_GLANCES_PASSWORD, HOMEPAGE_VAR_PVE_TOKEN_*, HOMEPAGE_VAR_ASUS_PVE_TOKEN_*.
Tylko odczyt: Glances (sensors, fs) i PVE (PVEAuditor).
"""
import base64
import json
import os
import sqlite3
import ssl
import threading
import time
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HOSTS = {
    "lenovo": {
        "ip": "192.168.51.10",
        "node": "pve",
        "token": ("HOMEPAGE_VAR_PVE_TOKEN_ID", "HOMEPAGE_VAR_PVE_TOKEN_SECRET"),
        "data_mount": "/mnt/crucial",
        "sleeps": False,
    },
    "asus": {
        "ip": "192.168.51.14",
        "node": "pbs",
        "token": ("HOMEPAGE_VAR_ASUS_PVE_TOKEN_ID", "HOMEPAGE_VAR_ASUS_PVE_TOKEN_SECRET"),
        "data_mount": "/mnt/datastore/wd12",
        "sleeps": True,  # włączany tylko na nocny backup (WoL ok. 01:45, wyłączenie ok. 04:47)
    },
}

INTERVAL = 60          # s między odczytami
RETENTION = 8 * 86400  # s historii w bazie
TIMEOUT = 8            # s na zapytanie
DB_PATH = os.environ.get("HOSTSTATS_DB", "/data/hoststats.db")

TEMP_WARM, TEMP_HOT = 70, 85      # °C: w normie / podwyższona / wysoka
DISK_WARN, DISK_CRIT = 80, 90     # % zajętości
BATT_LOW = 20                     # % — niski poziom

# Homepage też nie weryfikuje certyfikatów PVE (samopodpisane, tylko LAN).
_TLS = ssl.create_default_context()
_TLS.check_hostname = False
_TLS.verify_mode = ssl.CERT_NONE

STATE = {h: {"ok": None, "last_ok": None, "error": None} for h in HOSTS}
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
        "fs_root": fs.get("/"),
        "fs_data": fs.get(cfg["data_mount"]),
    }


# --- baza historii ------------------------------------------------------------

def db():
    con = sqlite3.connect(DB_PATH, timeout=10)
    con.execute("PRAGMA journal_mode=WAL")
    con.execute("CREATE TABLE IF NOT EXISTS samples (host TEXT, ts REAL, temp REAL, battery REAL)")
    con.execute("CREATE INDEX IF NOT EXISTS samples_host_ts ON samples(host, ts)")
    return con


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
                con.execute("INSERT INTO samples VALUES (?,?,?,?)", (host, data["ts"], data["temp"], data["battery"]))
                with LOCK:
                    STATE[host].update(ok=data, last_ok=data["ts"], error=None)
            except Exception as e:  # host wyłączony, timeout, błąd API
                with LOCK:
                    STATE[host]["error"] = f"{type(e).__name__}: {e}"[:200]
                    STATE[host]["ok"] = None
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


def plural(n, one, few, many):
    if n == 1:
        return one
    return few if 2 <= n % 10 <= 4 and not 12 <= n % 100 <= 14 else many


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
    con.close()

    out = {
        "temp_24h": range_label(*t24, "°C"),
        "temp_7d": range_label(*t7, "°C"),
        "bateria_24h": range_label(*b24, "%"),
        "bateria_7d": range_label(*b7, "%"),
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
            "dysk_systemowy": disk_label(d["fs_root"]),
            "dysk_danych": disk_label(d["fs_data"]),
        })
    else:
        last = f" · ostatnio widziany {when(st['last_ok'])}" if st["last_ok"] else ""
        if cfg["sleeps"]:
            stan = f"🌙 uśpiony — budzi się na nocny backup ok. 01:45{last}"
        elif st["error"] is None:
            stan = "⏳ czekam na pierwszy odczyt"
        else:
            stan = f"🔴 brak odpowiedzi{last}"
        out.update({k: "—" for k in ("procesor", "pamiec", "goscie", "temperatura", "bateria", "dysk_systemowy", "dysk_danych")})
        out["stan"] = stan
    return out


# --- HTTP -----------------------------------------------------------------------

class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        parts = self.path.strip("/").split("/")
        if parts == ["health"]:
            return self._send(200, {"ok": True})
        if len(parts) == 2 and parts[0] == "api" and parts[1] in HOSTS:
            return self._send(200, render(parts[1]))
        return self._send(404, {"error": "nieznana ścieżka"})

    def _send(self, code, body):
        raw = json.dumps(body, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def log_message(self, *args):
        pass


if __name__ == "__main__":
    db().close()
    threading.Thread(target=collector, daemon=True).start()
    ThreadingHTTPServer(("0.0.0.0", 8080), Handler).serve_forever()
