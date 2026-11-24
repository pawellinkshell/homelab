"""wykresy — historia 24 h / 7 dni z bazy hoststats jako małe wykresy SVG (HOM-243).

GET /wykres/<nazwa>?zakres=24h|7d zwraca stronę HTML z wykresami SVG rysowanymi na serwerze:
bez JavaScriptu i bez plików z internetu. Panel osadza ją widżetem `iframe`; strona sama
odświeża się co 5 min, a przełącznik „24 h · 7 dni” to zwykłe odnośniki.

Nazwy: temperatura, bateria (Lenovo i ASUS), internet (opóźnienie i dostępność),
dyski (systemowy Lenovo i ASUS-a, Crucial, wd12) i goscie (zajętość dysku każdego działającego CT i VM
na Lenovo i ASUS-ie, HOM-293; przełącznik „Hosty · CT i VM” w tej samej ramce). Zajętość dysków:
tabela `disks` (gość = mount `ct101`, `vm100`; nazwy w tabeli `guests`), próbka co 10 min
(`record_disks` z pętli zbierającej hoststats). Progi kolorów podaje hoststats (`limits`),
te same co w opisach kafelków.
"""
import datetime
import html
import time
import urllib.parse

DISK_EVERY = 10 * 60      # s między próbkami zajętości dysków
RETENTION = 8 * 86400     # s — jak historia w hoststats
FRESH = 10 * 60           # s — starszy ostatni odczyt nie jest „teraz”
REFRESH = 300             # s — strona odświeża się sama
RANGES = {  # zakres -> (sekundy, szerokość kubełka w s, etykieta)
    "24h": (86400, 300, "24 h"),
    "7d": (7 * 86400, 1800, "7 dni"),
}
GREEN, YELLOW, RED, GREY = "#22c55e", "#eab308", "#ef4444", "#64748b"
COLORS = (GREEN, YELLOW, RED)
W, H = 300, 40            # viewBox wykresu; szerokość rozciąga się na kafelek
DAYS = ("pn", "wt", "śr", "czw", "pt", "sob", "nd")

_LAST_DISK = {}


# --- zapis zajętości dysków ------------------------------------------------------

def ensure(con):
    con.execute("CREATE TABLE IF NOT EXISTS disks (host TEXT, ts REAL, mount TEXT, percent REAL)")
    con.execute("CREATE INDEX IF NOT EXISTS disks_host_ts ON disks(host, mount, ts)")
    con.execute("CREATE TABLE IF NOT EXISTS guests (host TEXT, mount TEXT, name TEXT, PRIMARY KEY (host, mount))")


def disk_due(con, host, now=None):
    """Czy minęło DISK_EVERY od ostatniej próbki hosta (po restarcie: ostatnia próbka z bazy)."""
    now = now if now is not None else time.time()
    ensure(con)
    if host not in _LAST_DISK:
        _LAST_DISK[host] = con.execute("SELECT MAX(ts) FROM disks WHERE host=?", (host,)).fetchone()[0] or 0
    return now - _LAST_DISK[host] >= DISK_EVERY


def record_disks(con, host, data, now=None):
    """Zapisuje zajętość dysku systemowego i dysku danych hosta oraz każdego działającego gościa
    (`data["guests"]`: kind ct|vm, vmid, name, disk, maxdisk), najwyżej raz na DISK_EVERY."""
    now = now if now is not None else data.get("ts") or time.time()
    if not disk_due(con, host, now):
        return False
    rows = [(host, now, key, f["percent"]) for key, f in (("system", data.get("fs_root")), ("data", data.get("fs_data")))
            if f and f.get("percent") is not None]
    for g in data.get("guests") or ():
        if g.get("maxdisk") and g.get("disk"):  # VM bez agenta QEMU: brak odczytu, nie 0 %
            mount = f"{g['kind']}{g['vmid']}"
            rows.append((host, now, mount, round(g["disk"] / g["maxdisk"] * 100, 2)))
            con.execute("INSERT OR REPLACE INTO guests VALUES (?,?,?)", (host, mount, g.get("name") or ""))
        if g.get("kind") == "ct" and g.get("maxmem") and g.get("mem"):  # pamięć CT (HOM-542): mount memNNN
            mount = f"mem{g['vmid']}"
            rows.append((host, now, mount, round(g["mem"] / g["maxmem"] * 100, 2)))
            con.execute("INSERT OR REPLACE INTO guests VALUES (?,?,?)", (host, mount, g.get("name") or ""))
    con.executemany("INSERT INTO disks VALUES (?,?,?,?)", rows)
    con.execute("DELETE FROM disks WHERE ts < ?", (now - RETENTION,))
    _LAST_DISK[host] = now
    return True


# --- dane ------------------------------------------------------------------------

def num(x, digits=0):
    return f"{x:.{digits}f}".replace(".", ",")


def bucketed(con, table, cols, where, args, start, step):
    """[(kubełek, wartość, dodatkowa)] — agregaty z kubełków o szerokości `step` od `start`."""
    sql = (f"SELECT CAST((ts - ?) / ? AS INTEGER) AS b, {cols} FROM {table} "
           f"WHERE ts >= ? {where} GROUP BY b ORDER BY b")
    return [r for r in con.execute(sql, (start, step, start, *args)).fetchall() if r[1] is not None]


def latest(con, table, col, where, args, now):
    row = con.execute(f"SELECT ts, {col} FROM {table} WHERE {col} IS NOT NULL {where} ORDER BY ts DESC LIMIT 1",
                      args).fetchone()
    return row[1] if row and now - row[0] <= FRESH else None


def span(con, table, col, where, args, start):
    return con.execute(f"SELECT MIN({col}), MAX({col}) FROM {table} WHERE ts >= ? {where}", (start, *args)).fetchone()


# --- SVG -------------------------------------------------------------------------

def _y(v, lo, hi):
    v = min(max(v, lo), hi)
    return round(H - 2 - (v - lo) / (hi - lo) * (H - 4), 1)


def line_svg(points, nb, lo, hi, level, marks, label, gap=1):
    """Linia z kubełków; kolor odcinka = poziom punktu końcowego; przerwa, gdy brak więcej niż `gap` kubełków."""
    out = [f'<svg viewBox="0 0 {W} {H}" preserveAspectRatio="none" role="img" aria-label="{html.escape(label)}">',
           f'<rect width="{W}" height="{H}" class="bg"/>']
    for value, lvl in marks:
        if lo < value < hi:
            y = _y(value, lo, hi)
            out.append(f'<line x1="0" x2="{W}" y1="{y}" y2="{y}" stroke="{COLORS[lvl]}" class="mark"/>')
    paths = {}  # kolor -> lista fragmentów "M … L …"
    prev = None
    for p in points:
        b, v = p[0], p[1]
        x, y = round((b + 0.5) / nb * W, 1), _y(v, lo, hi)
        color = COLORS[level(p)]
        if prev is None or b - prev[0] > gap:  # początek albo przerwa w danych: krótka kreska w miejscu punktu
            paths.setdefault(color, []).append(f"M{max(x - 1, 0)} {y}L{min(x + 1, W)} {y}")
        else:
            paths.setdefault(color, []).append(f"M{prev[1]} {prev[2]}L{x} {y}")
        prev = (b, x, y)
    for color, segs in paths.items():
        out.append(f'<path d="{"".join(segs)}" stroke="{color}" class="ln"/>')
    out.append("</svg>")
    return "".join(out)


def strip_svg(points, nb, level, label):
    """Pasek: jeden prostokąt na kubełek, kolor według poziomu; bez danych — tło."""
    w = W / nb
    out = [f'<svg viewBox="0 0 {W} 8" preserveAspectRatio="none" class="strip" role="img" '
           f'aria-label="{html.escape(label)}"><rect width="{W}" height="8" class="bg"/>']
    for p in points:
        out.append(f'<rect x="{round(p[0] * w, 2)}" width="{round(w + 0.05, 2)}" height="8" fill="{COLORS[level(p)]}"/>')
    out.append("</svg>")
    return "".join(out)


def block(name, value_html, extra, svg):
    return (f'<div class="c"><div class="h"><span class="n">{html.escape(name)}</span>'
            f'<span>{value_html}<span class="x">{extra}</span></span></div>{svg}</div>')


def value(v, unit, color, digits=0, none="brak odczytu"):
    if v is None:
        return f'<b class="none">{none}</b>'
    return f'<b style="color:{color}">{num(v, digits)}{unit}</b>'


# --- strony ----------------------------------------------------------------------

def _temp_level(limits):
    warm, hot = limits["temp"]
    return lambda v: 2 if v >= hot else 1 if v >= warm else 0


def page_temperature(con, now, start, step, nb, limits, hosts):
    lvl = _temp_level(limits)
    warm, hot = limits["temp"]
    out = []
    for host, name, sleeps in hosts:
        where, args = "AND host = ?", (host,)
        pts = bucketed(con, "samples", "MAX(temp)", where + " AND temp IS NOT NULL", args, start, step)
        lo_, hi_ = span(con, "samples", "temp", where, args, start)
        lo = min(30, (lo_ or 30) - 5)
        hi = max(hot + 5, (hi_ or 0) + 3)
        cur = latest(con, "samples", "temp", where, args, now)
        val = value(cur, " °C", COLORS[lvl(cur)] if cur is not None else GREY, none="uśpiony" if sleeps else "brak odczytu")
        extra = f" · {num(lo_)}–{num(hi_)} °C" if lo_ is not None else " · brak danych"
        out.append(block(name, val, extra, line_svg(pts, nb, lo, hi, lambda p: lvl(p[1]), ((warm, 1), (hot, 2)),
                                                    f"Temperatura {name}")))
    return out


def page_battery(con, now, start, step, nb, limits, hosts):
    low = limits["batt"]

    def lvl(p):  # czerwony: niski poziom; żółty: praca na baterii; zielony: zasilacz
        return 2 if p[1] < low else 1 if p[2] else 0

    out = []
    for host, name, sleeps in hosts:
        where, args = "AND host = ?", (host,)
        pts = bucketed(con, "samples", "MIN(battery), MAX(on_batt)", where + " AND battery IS NOT NULL", args, start, step)
        lo_, hi_ = span(con, "samples", "battery", where, args, start)
        cur = latest(con, "samples", "battery", where, args, now)
        discharging = latest(con, "samples", "on_batt", where, args, now)
        val = value(cur, " %", (RED if cur < low else YELLOW if discharging else GREEN) if cur is not None else GREY,
                    none="uśpiony" if sleeps else "brak odczytu")
        on_batt = sum(1 for p in pts if p[2])
        extra = (f" · {num(lo_)}–{num(hi_)} %" if lo_ is not None else " · brak danych") + (" · na baterii" if on_batt else "")
        out.append(block(name, val, extra, line_svg(pts, nb, 0, 100, lvl, ((low, 2),), f"Bateria {name}")))
    return out


def page_internet(con, now, start, step, nb, limits, hosts):
    warn = limits["lat"]
    pts = bucketed(con, "router", "AVG(inet_ms)", "AND inet_ms IS NOT NULL", (), start, step)
    lo_, hi_ = span(con, "router", "inet_ms", "", (), start)
    cur = latest(con, "router", "inet_ms", "", (), now)
    hi = max(warn * 1.25, (hi_ or 0) * 1.05)
    val = value(cur, " ms", (YELLOW if cur > warn else GREEN) if cur is not None else GREY)
    extra = f" · {num(lo_)}–{num(hi_)} ms" if lo_ is not None else " · brak danych"
    out = [block("Opóźnienie", val, extra,
                 line_svg(pts, nb, 0, hi, lambda p: 1 if p[1] > warn else 0, ((warn, 1),), "Opóźnienie internetu"))]

    avail = bucketed(con, "router", "AVG(inet_ok)", "", (), start, step)
    n, ok = con.execute("SELECT COUNT(*), SUM(inet_ok) FROM router WHERE ts >= ?", (start,)).fetchone()

    def lvl(p):
        return 0 if p[1] >= 1 else 1 if p[1] >= 0.99 else 2

    if n:
        pct = ok / n * 100
        down = n - ok
        val = f'<b style="color:{COLORS[0 if down == 0 else 1 if pct >= 99 else 2]}">{num(pct, 2 if down else 0)} %</b>'
        extra = f" · bez internetu ok. {down} min"
    else:
        val, extra = '<b class="none">brak danych</b>', ""
    out.append(block("Dostępność", val, extra, strip_svg(avail, nb, lvl, "Dostępność internetu")))
    return out


DISKS = (("lenovo", "system", "Lenovo — systemowy"), ("lenovo", "data", "Crucial X9 Pro"),
         ("asus", "system", "ASUS — systemowy"), ("asus", "data", "WD 12 TB (ASUS)"))


def _disk_level(limits):
    warn, crit = limits["disk"]
    return lambda v: 2 if v >= crit else 1 if v >= warn else 0


def page_disks(con, now, start, step, nb, limits, hosts):
    warn, crit = limits["disk"]
    lvl = _disk_level(limits)
    ensure(con)
    out = []
    for host, mount, name in DISKS:
        where, args = "AND host = ? AND mount = ?", (host, mount)
        pts = bucketed(con, "disks", "MAX(percent)", where, args, start, step)
        row = con.execute("SELECT ts, percent FROM disks WHERE host = ? AND mount = ? ORDER BY ts DESC LIMIT 1",
                          args).fetchone()
        first = con.execute("SELECT percent FROM disks WHERE host = ? AND mount = ? AND ts >= ? ORDER BY ts LIMIT 1",
                            (*args, start)).fetchone()
        cur = row[1] if row else None  # dysk ASUS-a: ostatni nocny odczyt jest nadal aktualny
        val = value(cur, " %", COLORS[lvl(cur)] if cur is not None else GREY, digits=1, none="brak danych")
        if first and row:
            d = row[1] - first[0]
            extra = f" · zmiana {'+' if d >= 0 else '−'}{num(abs(d), 1)} pkt"
        else:
            extra = ""
        out.append(block(name, val, extra, line_svg(pts, nb, 0, 100, lambda p: lvl(p[1]), ((warn, 1), (crit, 2)),
                                                    f"Zajętość {name}", gap=DISK_EVERY // step + 1)))
    return [f'<div class="dk">{"".join(out)}</div>']


def _guest_key(mount):
    return (mount[:2] != "ct", int(mount[2:]) if mount[2:].isdigit() else 0)  # najpierw CT, potem VM, po numerze


def page_guests(con, now, start, step, nb, limits, hosts):
    """Jeden wiersz na gościa (CT/VM) widzianego w zakresie: nazwa, mały wykres, ostatnia wartość.
    Gość bez próbki z ostatniego odczytu swojego hosta jest wyłączony (szary); ASUS śpi w dzień,
    więc jego goście pokazują ostatni nocny odczyt."""
    warn, crit = limits["disk"]
    lvl = _disk_level(limits)
    ensure(con)
    out = []
    for host, hname, _ in hosts:
        mounts = [r[0] for r in con.execute(
            "SELECT DISTINCT mount FROM disks WHERE host = ? AND ts >= ? AND (mount LIKE 'ct%' OR mount LIKE 'vm%')",
            (host, start))]
        if not mounts:
            continue
        last_host = con.execute("SELECT MAX(ts) FROM disks WHERE host = ? AND (mount LIKE 'ct%' OR mount LIKE 'vm%')",
                                (host,)).fetchone()[0]
        out.append(f'<div class="g">{html.escape(hname)}</div>')
        for mount in sorted(mounts, key=_guest_key):
            args = (host, mount)
            pts = bucketed(con, "disks", "MAX(percent)", "AND host = ? AND mount = ?", args, start, step)
            ts, cur = con.execute("SELECT ts, percent FROM disks WHERE host = ? AND mount = ? ORDER BY ts DESC LIMIT 1",
                                  args).fetchone()
            nm = con.execute("SELECT name FROM guests WHERE host = ? AND mount = ?", args).fetchone()
            label = f"{mount[:2].upper()} {mount[2:]}" + (f" {nm[0]}" if nm and nm[0] else "")
            if ts < last_host - DISK_EVERY / 2:
                val = '<b class="none">wyłączony</b>'
            else:
                val = value(cur, " %", COLORS[lvl(cur)], digits=1)
            svg = line_svg(pts, nb, 0, 100, lambda p: lvl(p[1]), ((warn, 1), (crit, 2)), f"Zajętość {label}",
                           gap=DISK_EVERY // step + 1)
            out.append(f'<div class="r"><span class="n">{html.escape(label)}</span>{svg}<span class="v">{val}</span></div>')
    if not out:
        out.append('<div class="c"><b class="none">brak danych o CT i VM</b></div>')
    return out


def page_memory(con, now, start, step, nb, limits, hosts):
    """Pamięć CT (HOM-542): jeden wiersz na CT, `mem/maxmem` z PVE (bez cache), próg jak CT 101 (85/95 %)."""
    ensure(con)
    lvl = lambda p: 2 if p >= 95 else 1 if p >= 85 else 0
    out = []
    for host, hname, _ in hosts:
        mounts = [r[0] for r in con.execute(
            "SELECT DISTINCT mount FROM disks WHERE host = ? AND ts >= ? AND mount LIKE 'mem%'", (host, start))]
        if not mounts:
            continue
        last_host = con.execute("SELECT MAX(ts) FROM disks WHERE host = ? AND mount LIKE 'mem%'", (host,)).fetchone()[0]
        out.append(f'<div class="g">{html.escape(hname)}</div>')
        for mount in sorted(mounts, key=lambda m: int(m[3:]) if m[3:].isdigit() else 0):
            args = (host, mount)
            pts = bucketed(con, "disks", "MAX(percent)", "AND host = ? AND mount = ?", args, start, step)
            ts, cur = con.execute("SELECT ts, percent FROM disks WHERE host = ? AND mount = ? ORDER BY ts DESC LIMIT 1",
                                  args).fetchone()
            nm = con.execute("SELECT name FROM guests WHERE host = ? AND mount = ?", args).fetchone()
            label = f"CT {mount[3:]}" + (f" {nm[0]}" if nm and nm[0] else "")
            val = ('<b class="none">wyłączony</b>' if ts < last_host - DISK_EVERY / 2
                   else value(cur, " %", COLORS[lvl(cur)], digits=1))
            svg = line_svg(pts, nb, 0, 100, lambda p: lvl(p[1]), ((85, 1), (95, 2)), f"Pamięć {label}",
                           gap=DISK_EVERY // step + 1)
            out.append(f'<div class="r"><span class="n">{html.escape(label)}</span>{svg}<span class="v">{val}</span></div>')
    if not out:
        out.append('<div class="c"><b class="none">brak danych o pamięci CT</b></div>')
    return out


PAGES = {"temperatura": page_temperature, "bateria": page_battery, "internet": page_internet, "dyski": page_disks,
         "goscie": page_guests, "pamiec": page_memory}
_V = (("dyski", "Hosty"), ("goscie", "CT i VM"), ("pamiec", "Pamięć CT"))
VIEWS = {"dyski": _V, "goscie": _V, "pamiec": _V}

CSS = """
html,body{margin:0;background:transparent;overflow:hidden}
body{font:12px/1.25 ui-sans-serif,system-ui,-apple-system,"Segoe UI",sans-serif;color:#cbd5e1;padding:2px 6px}
nav{display:flex;gap:4px;margin-bottom:4px}
nav a{color:#94a3b8;text-decoration:none;padding:2px 10px;border-radius:4px;background:rgb(148 163 184/.1)}
nav a.on{color:#e2e8f0;background:rgb(148 163 184/.25);font-weight:600}
.c{margin-bottom:5px}
.h{display:flex;justify-content:space-between;gap:6px;white-space:nowrap;overflow:hidden}
.n{color:#94a3b8;overflow:hidden;text-overflow:ellipsis}
.x{color:#94a3b8}
b{font-weight:600}
b.none{color:#64748b;font-weight:400}
svg{display:block;width:100%;height:36px}
svg.strip{height:10px;border-radius:2px}
.bg{fill:rgb(148 163 184/.08)}
.ln{fill:none;stroke-width:1.6;stroke-linejoin:round;stroke-linecap:round;vector-effect:non-scaling-stroke}
.mark{stroke-width:1;stroke-dasharray:3 3;opacity:.45;vector-effect:non-scaling-stroke}
nav .sp{flex:1}
.dk svg{height:24px}
.g{color:#64748b;font-size:10px;text-transform:uppercase;letter-spacing:.04em;margin:2px 0 1px}
.r{display:flex;align-items:center;gap:6px;height:18px;white-space:nowrap}
.r .n{flex:0 0 38%;overflow:hidden;text-overflow:ellipsis}
.r svg{flex:1;min-width:0;height:14px}
.r .v{flex:0 0 auto;min-width:4.2em;text-align:right}
.t{display:flex;justify-content:space-between;color:#64748b;font-size:10px}
""".strip()


def tick(ts, rng):
    d = datetime.datetime.fromtimestamp(ts)
    return d.strftime("%H:%M") if rng == "24h" else f"{DAYS[d.weekday()]} {d.strftime('%H:%M')}"


def render(name, rng, con, limits, hosts, now=None):
    now = now if now is not None else time.time()
    seconds, step, _ = RANGES[rng]
    start = now - seconds
    nb = seconds // step
    blocks = PAGES[name](con, now, start, step, nb, limits, hosts)
    nav = "".join(f'<a href="?zakres={k}"{" class=on" if k == rng else ""}>{v[2]}</a>' for k, v in RANGES.items())
    if name in VIEWS:  # widoki w tej samej ramce: zakres zostaje przy przełączeniu
        nav += '<span class="sp"></span>' + "".join(
            f'<a href="{k}?zakres={rng}"{" class=on" if k == name else ""}>{label}</a>' for k, label in VIEWS[name])
    ticks = f'<div class="t"><span>{tick(start, rng)}</span><span>{tick(start + seconds / 2, rng)}</span><span>teraz</span></div>'
    return (f'<!doctype html><html lang="pl"><head><meta charset="utf-8">'
            f'<meta name="viewport" content="width=device-width,initial-scale=1">'
            f'<meta http-equiv="refresh" content="{REFRESH}"><title>{name}</title><style>{CSS}</style></head>'
            f'<body><nav>{nav}</nav>{"".join(blocks)}{ticks}</body></html>')


def page(path, connect, limits, hosts, origin, now=None):
    """(kod, treść HTML, nagłówki) dla ścieżki `/wykres/<nazwa>?zakres=…`."""
    url = urllib.parse.urlsplit(path)
    parts = url.path.strip("/").split("/")
    rng = urllib.parse.parse_qs(url.query).get("zakres", ["24h"])[0]
    headers = {
        "Content-Type": "text/html; charset=utf-8",
        "Cache-Control": "no-store",
        "X-Content-Type-Options": "nosniff",
        # tylko styl w treści, nic z zewnątrz; osadzać może wyłącznie panel
        "Content-Security-Policy": f"default-src 'none'; style-src 'unsafe-inline'; frame-ancestors {origin}",
    }
    if len(parts) != 2 or parts[0] != "wykres" or parts[1] not in PAGES or rng not in RANGES:
        return 404, "<!doctype html><p>nieznany wykres</p>".encode(), headers
    con = connect()
    try:
        body = render(parts[1], rng, con, limits, hosts, now)
    finally:
        con.close()
    return 200, body.encode(), headers
