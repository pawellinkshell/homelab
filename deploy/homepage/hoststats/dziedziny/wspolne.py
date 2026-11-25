"""Wspólne narzędzia hoststats i kopia plików stanu z CT 101.

Wspólne narzędzia hoststats: pobieranie JSON (_get), baza historii SQLite, blokada stanu i formatowanie po polsku.

Pliki stanu z CT 101 (HOM-367): kopia metryki-stan co minutę dla czytników poczty, banku, terminów,
zrzutów i zdrowia.
"""
import json
import os
import re
import sqlite3
import ssl
import threading
import time
import urllib.error
import urllib.request


TIMEOUT = 8            # s na zapytanie
DB_PATH = os.environ.get("HOSTSTATS_DB", "/data/hoststats.db")

# Homepage też nie weryfikuje certyfikatów PVE (samopodpisane, tylko LAN).
_TLS = ssl.create_default_context()
_TLS.check_hostname = False
_TLS.verify_mode = ssl.CERT_NONE
LOCK = threading.Lock()
def _get(url, headers):
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=TIMEOUT, context=_TLS if url.startswith("https") else None) as r:
        return json.load(r)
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


def plural(n, one, few, many):
    if n == 1:
        return one
    return few if 2 <= n % 10 <= 4 and not 12 <= n % 100 <= 14 else many
DLA_TITLE = 40               # znaków tytułu w wierszu


def _short(text):
    text = " ".join(str(text or "?").split())
    return text if len(text) <= DLA_TITLE else text[:DLA_TITLE - 1] + "…"
# Panel admina działa pod dwoma adresami (HOM-337): http://192.168.51.26:3000 w LAN i
# https://lab.home:3000 (Caddy w CT 107, grupa admin). HOSTSTATS_PANEL_ORIGIN = adresy po przecinku;
# pierwszy to link „← panel”, wszystkie dostają CORS i mogą osadzać wykresy.
PANEL_ORIGINS = tuple(o.strip() for o in os.environ.get(
    "HOSTSTATS_PANEL_ORIGIN", "http://192.168.51.26:3000,https://lab.home:3000").split(",") if o.strip())
PANEL_ORIGIN = PANEL_ORIGINS[0]


def cors(origin):
    """Nagłówki CORS dla custom.js panelu: Origin z listy wraca jako dozwolony, inny dostaje pierwszy adres."""
    return {"Access-Control-Allow-Origin": origin if origin in PANEL_ORIGINS else PANEL_ORIGIN, "Vary": "Origin"}
DOT = ("🟢", "🟡", "🔴")


def level(text):
    text = text or ""
    if "🔴" in text or "❌" in text:
        return 2
    return 1 if "🟡" in text or "⚠" in text else 0


def plain(text):
    """Tile text without the leading status icon."""
    return re.sub(r"^[^\w(]+", "", text or "").strip()


def names_txt(names, total=None, limit=4):
    names = [n for n in names if n]
    if not names:
        return "—"
    more = max(total or 0, len(names)) - min(limit, len(names))
    return ", ".join(names[:limit]) + (f" i jeszcze {more}" if more > 0 else "")


# --- pliki stanu z CT 101 (HOM-367) ------------------------------------------
# hoststats działa w CT 109 i nie widzi /opt/<aplikacja>/stan ani /mnt/crucial. metryki-stan w CT 101
# podaje stałą listę plików jako {"czas", "pliki": {"<katalog>/<plik>": JSON albo null}}; tu kopia
# trafia do STAN_KOPIA/<katalog>/<plik> (null = plik usunięty), a HOSTSTATS_POCZTA itd. wskazują
# te katalogi. Gdy CT 101 nie odpowiada, kopia zostaje: kafelki same pokażą stare czasy.

STAN_URL = os.environ.get("HOSTSTATS_STAN_URL", "")
STAN_KOPIA = os.environ.get("HOSTSTATS_STAN_KOPIA", "/data/stan")
STAN_INTERVAL = 60  # s
STAN_KATALOGI = {"poczta", "finanse", "spliit", "dokumenty", "zrzuty", "zdrowie"}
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


# --- logo banków i firm (HOM-536/537) ------------------------------------------------
# GET /logo/<id>.svg: lokalne logo (bez serwerów zewnętrznych), dla kafelków z services.yaml
# (`icon: http://192.168.51.26:8080/logo/<id>.svg`) i dla kafelków z custom.js (window.hlLogo).
# Wzór: kwadrat 64×64, rx 14, tło w kolorze marki, biały znak albo napis. <id> = klucz banku
# w bank-sync. Nowe logo = jeden wpis w LOGO (tło, treść SVG); nieznany <id> dostaje ogólny bank.
# Znaki PayPal i Revolut: Simple Icons 15.22 (CC0).
_FONT = 'font-family="Helvetica Neue,Arial,DejaVu Sans,sans-serif" font-weight="700" text-anchor="middle"'


def _word(text, size, fill, y, spacing=0.0):
    return f'<text x="32" y="{y}" {_FONT} font-size="{size}" letter-spacing="{spacing}" fill="{fill}">{text}</text>'


def _glyph(path, fill="#fff"):
    """24×24 glyph (Simple Icons) centred at 1.5× scale."""
    return f'<g transform="translate(14 14) scale(1.5)"><path fill="{fill}" d="{path}"/></g>'


def _bar(fill):
    return f'<rect x="16" y="43" width="32" height="3" rx="1.5" fill="{fill}"/>'


LOGO = {
    "ing": ("ING", "#FF6200", _word("ING", 22, "#fff", 40, 0.5)),
    "paypal": ("PayPal", "#003087", _glyph("M15.607 4.653H8.941L6.645 19.251H1.82L4.862 0h7.995c3.754 0 6.375 2.294 6.473 5.513-.648-.478-2.105-.86-3.722-.86m6.57 5.546c0 3.41-3.01 6.853-6.958 6.853h-2.493L11.595 24H6.74l1.845-11.538h3.592c4.208 0 7.346-3.634 7.153-6.949a5.24 5.24 0 0 1 2.848 4.686M9.653 5.546h6.408c.907 0 1.942.222 2.363.541-.195 2.741-2.655 5.483-6.441 5.483H8.714Z")),
    "revolut": ("Revolut", "#191C1F", _glyph("M20.9133 6.9566C20.9133 3.1208 17.7898 0 13.9503 0H2.424v3.8605h10.9782c1.7376 0 3.177 1.3651 3.2087 3.043.016.84-.2994 1.633-.8878 2.2324-.5886.5998-1.375.9303-2.2144.9303H9.2322a.2756.2756 0 0 0-.2755.2752v3.431c0 .0585.018.1142.052.1612L16.2646 24h5.3114l-7.2727-10.094c3.6625-.1838 6.61-3.2612 6.61-6.9494zM6.8943 5.9229H2.424V24h4.4704z")),
    "velobank": ("VeloBank", "#101010", _word("velo", 21, "#C6F432", 37) + _bar("#C6F432")),
    "erste": ("Erste Bank", "#2870ED", '<circle cx="32" cy="25" r="9" fill="#E30613"/>' + _word("erste", 15, "#fff", 51)),
    "pko": ("PKO Bank Polski", "#003574", _word("PKO", 20, "#fff", 36) + _bar("#D4A01E")),
    "alior": ("Alior Bank", "#B4001E", _word("alior", 17, "#fff", 39)),
    "ikano": ("Ikano Bank", "#1F2A44", _word("ikano", 17, "#fff", 39)),
    "santander": ("Santander", "#EC0000", '<path fill="#fff" d="M32 14c3 4 5 7 5 10s-2 5-5 9c-3-4-5-6-5-9s2-6 5-10zm-9 15c-3 2-5 5-5 8 0 5 6 9 14 9s14-4 14-9c0-3-2-6-5-8 1 2 1 3 1 4 0 4-4 7-10 7s-10-3-10-7c0-1 0-2 1-4z"/>'),
    "bnp": ("BNP Paribas", "#00915A", _word("BNP", 19, "#fff", 34) + _word("PARIBAS", 9, "#fff", 47, 1)),
    "bank": ("Bank", "#475569", '<path fill="#fff" d="M32 13 13 23v4h38v-4zM17 30v14h5V30zm9 0v14h5V30zm9 0v14h5V30zm9 0v14h5V30zM13 47v4h38v-4z"/>'),
}


def logo_svg(key):
    """SVG of logo <key>; unknown key = generic bank."""
    title, bg, body = LOGO.get(key) or LOGO["bank"]
    return ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64" role="img">'
            f'<title>{title}</title><rect width="64" height="64" rx="14" fill="{bg}"/>{body}</svg>')
