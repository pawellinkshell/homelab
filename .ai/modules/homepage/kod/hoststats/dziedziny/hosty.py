"""Hosty PVE i router (HOM-35): Glances i API PVE co minutę, historia temperatury i baterii; GET /api/<host>, /api/router."""
import base64
import json
import os
import socket
import struct
import time
import urllib.error
import urllib.request

import wykresy  # moduł obok hoststats.py (sys.path ustawia hoststats.py)

from .wspolne import LOCK, TIMEOUT, _get, db, duration, gib, hhmm, level, num, plural, when


HOSTS = {
    "lenovo": {
        "ip": "192.168.51.10",
        "node": "pve",
        "token": ("HOMEPAGE_VAR_PVE_TOKEN_ID", "HOMEPAGE_VAR_PVE_TOKEN_SECRET"),
        "data_mount": "/mnt/crucial",
        "uplink": ("enx6c1ff7d340ad", 2500, "USB 2,5 GbE"),  # interfejs, oczekiwane Mb/s, opis
        # bond0 = USB 2,5 GbE (podstawowa) + nic1 1 GbE (zapasowa); stan obu kart: lacze.json (HOM-649)
        "nics": True,
        "sleeps": False,
    },
    "asus": {
        "ip": "192.168.51.14",
        "node": "pbs",
        "token": ("HOMEPAGE_VAR_ASUS_PVE_TOKEN_ID", "HOMEPAGE_VAR_ASUS_PVE_TOKEN_SECRET"),
        "data_mount": "/mnt/datastore/wd12",
        "uplink": ("nic0", 1000, "wbudowana 1 GbE"),
        "sleeps": True,  # włączany tylko na nocny backup (WoL o 01:00, wyłączenie ok. 04:47)
    },
}

INTERVAL = 60          # s między odczytami
RETENTION = 8 * 86400  # s historii w bazie

TEMP_WARM, TEMP_HOT = 70, 85      # °C: w normie / podwyższona / wysoka
DISK_WARN, DISK_CRIT = 80, 90     # % zajętości
BATT_LOW = 20                     # % — niski poziom
BATT_CUTOFF = 5                   # % — zakładany próg awaryjnego wyłączenia
RATE_MIN_SPAN = 10 * 60           # s — minimalny czas pracy na baterii do pomiaru
RATE_MIN_DROP = 2                 # pkt % — minimalny spadek do pomiaru

# Router: sprawdzany z zewnątrz, bez logowania (brak API tylko do odczytu).
ROUTER = {
    "ip": "192.168.51.1",
    "dns_probe": ("github.com", "pve.home"),          # domena zewnętrzna i nazwa z rezerwacji
    "internet_probe": (("1.1.1.1", 443), ("9.9.9.9", 443)),
}
LATENCY_WARN = 80  # ms do internetu — powyżej: podwyższone opóźnienie

STATE = {h: {"ok": None, "last_ok": None, "error": None} for h in HOSTS}
ROUTER_STATE = {"ok": None}


# --- pobieranie ---------------------------------------------------------------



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
                    "maxdisk": g.get("maxdisk") or 0, "mem": g.get("mem") or 0, "maxmem": g.get("maxmem") or 0}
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
        return "— włącz wtyczkę network w Glances (.ai/platform/services/glances/kod)"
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


# --- karty sieciowe Lenovo (HOM-649) --------------------------------------------------
# straznik-lacza na pve zapisuje co minutę /mnt/crucial/zrzuty-stan/lacze.json (stan każdej karty
# bonda, bez sekretów); metryki-stan w CT 101 udostępnia plik, stan_collector kopiuje go tutaj.
# Kafelek: pola karta_1/karta_2 (podstawowa pierwsza); lista metryk: GET /api/lacze (custom.js).

NIC_FILE = os.path.join(os.environ.get("HOSTSTATS_ZRZUTY", "/zrzuty-stan"), "lacze.json")
NIC_STALE = 10 * 60  # s — strażnik pisze co minutę; starszy plik = strażnik nie działa
NIC_SLOTS = 2


def nic_json():
    try:
        with open(NIC_FILE) as f:
            d = json.load(f)
        return d if isinstance(d, dict) and isinstance(d.get("karty"), list) else None
    except (OSError, ValueError):
        return None


def _nic_order(d):
    return sorted((k for k in d["karty"] if isinstance(k, dict) and k.get("karta")),
                  key=lambda k: (k.get("rola") != "podstawowa", k["karta"]))


def bytes_txt(b):
    if b is None:
        return "—"
    for unit, div in (("TB", 1e12), ("GB", 1e9), ("MB", 1e6)):
        if b >= div:
            return f"{num(b / div, 1)} {unit}"
    return f"{num(b / 1e3, 1)} kB"


def _off_since(od):
    """„ od HH:MM” z usb_wylaczona.od: strażnik pisze napis "%Y-%m-%d %H:%M:%S"."""
    if isinstance(od, (int, float)):
        return f" od {hhmm(od)}"
    if isinstance(od, str) and len(od) >= 16 and od[13:14] == ":":
        return f" od {od[11:16]}"
    return ""


def nic_line(k, d):
    """Jedna linia kafelka dla karty: ikona, stan w bondzie, prędkość, nazwa."""
    name = f"{k['karta']} ({'USB, ' if k.get('usb') else ''}{k.get('rola') or 'karta'})"
    sp = k.get("predkosc_mbps")
    sp_txt = f" · {speed_txt(sp)}" if sp and sp > 0 else ""
    off = d.get("usb_wylaczona") or {}
    if k.get("wylaczona"):
        since = _off_since(off.get("od"))
        return f"🔴 wyłączona po awarii{since} — powrót tylko ręcznie · {name}"
    if not k.get("istnieje"):
        return f"🔴 brak karty (odłączona?) · {name}"
    if not k.get("nosna"):
        return f"🔴 brak nośnej (kabel?) · {name}"
    tx71 = k.get("tx71_2min") or 0
    warn = f" · ⚠ {tx71} × Tx -71 w 2 min" if tx71 else ""
    if k.get("aktywna"):
        icon = "🟡" if tx71 or (k.get("rola") == "zapasowa") else "🟢"
        return f"{icon} aktywna{sp_txt}{warn} · {name}"
    if k.get("w_bondzie") is False:
        return f"🟡 poza bondem{sp_txt}{warn} · {name}"
    return f"{'🟡' if tx71 else '⚪'} czeka w rezerwie{sp_txt}{warn} · {name}"


def nic_fields(now=None):
    """Pola karta_1..karta_N kafelka Lenovo; brak lub stary plik = jedna linia z przyczyną."""
    now = time.time() if now is None else now
    d = nic_json()
    out = {f"karta_{i + 1}": "—" for i in range(NIC_SLOTS)}
    if not d:
        out["karta_1"] = "— brak lacze.json (strażnik łącza nie zapisał stanu kart)"
        return out
    if now - (d.get("ts") or 0) > NIC_STALE:
        out["karta_1"] = f"🟡 stan kart sprzed {duration(now - (d.get('ts') or 0))} — strażnik łącza nie działa?"
        return out
    for i, k in enumerate(_nic_order(d)[:NIC_SLOTS]):
        out[f"karta_{i + 1}"] = nic_line(k, d)
    return out


def nic_render(now=None):
    """GET /api/lacze: rozwijana lista metryk każdej karty (custom.js, HOM-649)."""
    now = time.time() if now is None else now
    d = nic_json()
    if not d:
        return {"ok": False, "karty": [], "powod": "brak lacze.json"}
    age = now - (d.get("ts") or 0)

    def yn(v):
        return "—" if v is None else ("tak" if v else "nie")

    def n(v):
        return "—" if v is None else num(v)

    cards = []
    for k in _nic_order(d):
        tx71, lfc = k.get("tx71_2min"), k.get("link_failure_count")
        err = (k.get("rx_errors") or 0) + (k.get("tx_errors") or 0)
        rows = [
            ("Rola w bondzie", k.get("rola") or "—", 0),
            ("Karta istnieje", yn(k.get("istnieje")), 0 if k.get("istnieje") else 2),
            ("Nośna (kabel, link)", yn(k.get("nosna")), 0 if k.get("nosna") else 2),
            ("Prędkość", speed_txt(k["predkosc_mbps"]) if (k.get("predkosc_mbps") or 0) > 0 else "—", 0),
            ("W bondzie", yn(k.get("w_bondzie")), 1 if k.get("w_bondzie") is False else 0),
            ("Aktywna (niesie ruch)", yn(k.get("aktywna")), 0),
            ("Wyłączona przez strażnika", yn(k.get("wylaczona")), 2 if k.get("wylaczona") else 0),
            ("Link Failure Count (od startu)", n(lfc), 0),
            ("Błędy USB Tx -71 (2 min)", n(tx71) if k.get("usb") else "nie dotyczy", 2 if (tx71 or 0) >= 10 else (1 if tx71 else 0)),
            ("Zmiany nośnej (od startu)", n(k.get("carrier_changes")), 0),
            ("Odebrane", bytes_txt(k.get("rx_bytes")), 0),
            ("Wysłane", bytes_txt(k.get("tx_bytes")), 0),
            ("Błędy odbioru / wysyłania", f"{n(k.get('rx_errors'))} / {n(k.get('tx_errors'))}", 1 if err else 0),
            ("Odrzucone odbiór / wysyłka", f"{n(k.get('rx_dropped'))} / {n(k.get('tx_dropped'))}", 0),
        ]
        cards.append({"karta": k["karta"], "tytul": nic_line(k, d),
                      "metryki": [{"etykieta": a, "wartosc": b, "poziom": c} for a, b, c in rows]})
    off = d.get("usb_wylaczona") or {}
    bond = [
        ("Aktywna karta", d.get("aktywna") or "—", 0),
        ("Powrót na podstawową", d.get("primary_reselect") or "—", 0 if d.get("primary_reselect") == "failure" else 1),
        ("Karta wyłączona", f"{off.get('karta')} · {off.get('powod') or ''}".strip(" ·") if off else "brak", 2 if off else 0),
        ("Kod strażnika", n(d.get("kod")), 0 if d.get("kod") in (0, None) else 1),
        ("Odczyt", f"{d.get('czas') or hhmm(d.get('ts') or 0)} ({duration(age)} temu)", 1 if age > NIC_STALE else 0),
    ]
    if off:
        bond.append(("Powrót ręczny", "ssh pve-op run-unit pve straznik-lacza-usb-wroc.service", 0))
    return {"ok": age <= NIC_STALE, "bond": d.get("bond"), "karty": cards,
            "bond_metryki": [{"etykieta": a, "wartosc": b, "poziom": c} for a, b, c in bond]}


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
            stan = f"🌙 uśpiony — budzi się na nocny backup ok. 01:00{last}"
        elif st["error"] is None:
            stan = "⏳ czekam na pierwszy odczyt"
        else:
            stan = f"🔴 brak odpowiedzi{last}"
        out.update({k: "—" for k in ("procesor", "pamiec", "goscie", "temperatura", "bateria", "dysk_systemowy", "dysk_danych", "lacze")})
        out["czas_na_baterii"] = runtime_label(None, False, None) if not rate_row else (
            f"ok. {duration(max(0.0, 100 - BATT_CUTOFF) / rate_row[1] * 3600)} od pełnej · pomiar {when(rate_row[0])}")
        out["stan"] = stan
    if cfg.get("nics"):  # karty z pliku strażnika — widoczne też, gdy Glances milczy
        out.update(nic_fields())
    return out
