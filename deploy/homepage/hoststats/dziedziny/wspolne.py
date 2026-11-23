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
PANEL_ORIGIN = os.environ.get("HOSTSTATS_PANEL_ORIGIN", "http://192.168.51.26:3000")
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
