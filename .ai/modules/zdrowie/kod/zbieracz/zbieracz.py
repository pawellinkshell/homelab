#!/usr/bin/env python3
"""Health data collector (HOM-278): Garmin, Withings and Tanita straight into the raw archive.

No sync between vendors. Every source is pulled directly, stored unchanged in the append-only
archive (archiwum.py) and then loaded into the charts database (wykresy.py), which can be
rebuilt from the archive at any time.

Commands (container `zbieracz`, `docker compose run --rm zbieracz <command>`):
  petla                      daily loop (default 06:30, outside the backup window 01:55-05:00)
  pobierz [zrodlo ...]       one pull now: garmin, withings, tanita (default all), then load
  garmin-loguj               interactive Garmin login (e-mail, password, MFA); keeps tokens only
  withings-autoryzuj         interactive Withings OAuth2 consent; keeps the refresh token only
  historia-garmin OD [DO]    backfill Garmin days OD..DO (YYYY-MM-DD) through the API, resumable
  import-eksportu ZRODLO PLIK  store a one-time export (zip/csv) unchanged under <zrodlo>/eksport
  importuj                   import every file from the inbox ZDROWIE_DO_IMPORTU/<zrodlo>/ (also
                             done at the start of every pull, then only files older than 10 min);
                             files already archived are skipped
  zaladuj | odbuduj          load the archive into InfluxDB (odbuduj = drop the database first)
  stan                       print the state file (no health values in it)

Paths (env): ZDROWIE_ARCHIWUM (/archiwum), ZDROWIE_SEKRETY (/sekrety), ZDROWIE_STAN (/stan),
ZDROWIE_TANITA_CSV (/tanita/tanita.csv), ZDROWIE_DO_IMPORTU (/do-importu), ZDROWIE_PUB (/pub).
Health values never go to logs, to the state file or to the published summary.

Every pull ends with ZDROWIE_PUB/summary.json (HOM-1992, module.yaml `publish`; rules in
.ai/okf-format.md): source states and times of the last successful read, nothing else.
"""
import datetime
import getpass
import json
import os
import re
import secrets
import sys
import tempfile
import time
import traceback
import urllib.parse
import urllib.request
import zoneinfo

import archiwum
import wykresy

ENV = os.environ.get
ARCHIVE = ENV("ZDROWIE_ARCHIWUM", "/archiwum")
SECRETS = ENV("ZDROWIE_SEKRETY", "/sekrety")
STATE_DIR = ENV("ZDROWIE_STAN", "/stan")
TANITA_CSV = ENV("ZDROWIE_TANITA_CSV", "/tanita/tanita.csv")
INBOX = ENV("ZDROWIE_DO_IMPORTU", "/do-importu")
PUB_DIR = ENV("ZDROWIE_PUB", "/pub")
EXPORT_SOURCES = ["garmin", "withings", "tanita", "apple"]
RUN_AT = ENV("ZDROWIE_GODZINA", "06:30")
DAYS_BACK = int(ENV("ZDROWIE_DNI_WSTECZ", "3"))      # late watch syncs revise recent days
HISTORY_PAUSE = float(ENV("ZDROWIE_PAUZA_HISTORII", "2"))
TZ = zoneinfo.ZoneInfo(ENV("TZ", "Europe/Warsaw"))
SOURCES = ["garmin", "withings", "tanita"]

GARMIN_TOKENS = os.path.join(SECRETS, "garmin-tokeny")
W_CLIENT_ID = os.path.join(SECRETS, "withings-client-id")
W_CLIENT_SECRET = os.path.join(SECRETS, "withings-client-secret")
W_REFRESH = os.path.join(SECRETS, "withings-refresh")
W_REDIRECT = ENV("WITHINGS_CALLBACK", "http://localhost:8766/withings-zdrowie")
W_AUTH_URL = "https://account.withings.com/oauth2_user/authorize2"
W_TOKEN_URL = "https://wbsapi.withings.net/v2/oauth2"
W_MEASURE_URL = "https://wbsapi.withings.net/measure"
W_OVERLAP = 86400       # s — re-read the last day: edits and late uploads change `modified`

# Garmin daily endpoints: archive name → (garminconnect method, takes a date range)
GARMIN_DAILY = {
    "podsumowanie": ("get_user_summary", False),
    "sen": ("get_sleep_data", False),
    "hrv": ("get_hrv_data", False),
    "stres": ("get_stress_data", False),
    "tetno": ("get_heart_rates", False),
    "oddech": ("get_respiration_data", False),
    "spo2": ("get_spo2_data", False),
    "kroki": ("get_steps_data", False),
    "intensywnosc": ("get_intensity_minutes_data", False),
    "nawodnienie": ("get_hydration_data", False),
    "gotowosc": ("get_training_readiness", False),
    "status_treningu": ("get_training_status", False),
    "body_battery": ("get_body_battery", True),
    "sklad_ciala": ("get_body_composition", True),
    "cisnienie": ("get_blood_pressure", True),
}


class Missing(Exception):
    """A credential is not there yet (owner step); not an error of the source."""


def log(msg):
    print(f"{datetime.datetime.now(TZ):%Y-%m-%d %H:%M:%S} {msg}", flush=True)


def read_secret(path):
    try:
        with open(path) as f:
            v = f.read().strip()
    except FileNotFoundError:
        v = ""
    if not v:
        raise Missing(f"brak {os.path.basename(path)}")
    return v


def write_atomic(path, text, mode=0o600):
    """Replace `path` in one step: a reader sees the previous full version or the new one."""
    os.makedirs(os.path.dirname(path), mode=0o700, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(path), prefix=".tmp-")
    with os.fdopen(fd, "w") as f:
        f.write(text)
        f.flush()
        os.fsync(f.fileno())
    os.chmod(tmp, mode)
    os.replace(tmp, path)


# --- state (no health values) ----------------------------------------------------------

def state_path():
    return os.path.join(STATE_DIR, "stan.json")


def load_state():
    try:
        with open(state_path()) as f:
            s = json.load(f)
            return s if isinstance(s, dict) else {}
    except (OSError, ValueError):
        return {}


def save_state(s):
    write_atomic(state_path(), json.dumps(s, ensure_ascii=False, indent=1, sort_keys=True), 0o644)


def record(s, source, ok, new=0, error=None, now=None):
    now = int(now or time.time())
    e = s.setdefault("zrodla", {}).setdefault(source, {})
    e["ostatnia_proba"] = now
    e["nowe_pliki"] = new
    if ok:
        e["ostatni_sukces"] = now
        e["blad"] = None
    else:
        e["blad"] = str(error)[:200]
    s["ts"] = now


# --- published summary (HOM-1992) --------------------------------------------------------

WAITING = "czeka na konfigurację"
LABELS = {"garmin": "Garmin", "withings": "Withings", "tanita": "Tanita"}


def chart_success(charts):
    """Time of the last good chart load; a state written before HOM-1992 has it only in `ts`."""
    return charts.get("ostatni_sukces") or (None if charts.get("blad") else charts.get("ts"))


def reason(error):
    """The exception type or a fixed text: the stored message may quote a vendor's answer."""
    if str(error).startswith(WAITING):
        return WAITING
    kind = str(error).split(":", 1)[0]
    return kind if re.fullmatch(r"[A-Za-z_]\w{0,59}", kind) else "błąd"


def summary(s):
    """The published file, computed from the saved state only. `generated_at` is the oldest of the
    last successes, so it does not move until every configured source and the charts were read."""
    sources = s.get("zrodla") or {}
    charts = s.get("wykresy") or {}
    rows = [(LABELS[k], (sources.get(k) or {}).get("ostatni_sukces"), (sources.get(k) or {}).get("blad"))
            for k in SOURCES] + [("Wykresy", chart_success(charts), charts.get("blad"))]
    pairs, read, errors = [], [], []
    for label, ok, error in rows:
        if error and not ok and str(error).startswith(WAITING):
            pairs.append([label, WAITING])      # never configured: an owner step, not a failure
            continue
        read.append(ok)
        text = f"OK {datetime.datetime.fromtimestamp(ok, TZ):%d.%m %H:%M}" if ok else "brak udanego odczytu"
        if error or not ok:
            errors.append(f"{label}: {reason(error)}" if error else f"{label}: {text}")
            text = f"błąd, ostatnio {text}" if ok else text
        pairs.append([label, text])
    out = {"schema": 1, "pairs": pairs}
    if all(read):
        out["generated_at"] = datetime.datetime.fromtimestamp(min(read), datetime.timezone.utc).isoformat()
    if errors:
        out["error"] = ", ".join(errors)[:120]
    return out


def publish():
    """Write the summary. A failure is only logged: the pull itself is done, and the reader sees
    the old file age."""
    try:
        write_atomic(os.path.join(PUB_DIR, "summary.json"),
                     json.dumps(summary(load_state()), ensure_ascii=False, indent=1) + "\n", 0o644)
    except Exception as e:
        log(f"summary.json: BŁĄD {type(e).__name__}")


# --- Garmin -----------------------------------------------------------------------------

def garmin_client(interactive=False):
    from garminconnect import Garmin          # imported lazily: tests run without it
    if interactive:
        email = input("Garmin e-mail: ").strip()
        pw = getpass.getpass("Garmin hasło: ")
        g = Garmin(email, pw, prompt_mfa=lambda: input("Kod MFA: ").strip())
        os.makedirs(GARMIN_TOKENS, mode=0o700, exist_ok=True)
        g.login(GARMIN_TOKENS)
        return g
    if not os.path.exists(os.path.join(GARMIN_TOKENS, "garmin_tokens.json")):
        raise Missing("brak tokenów Garmina (garmin-loguj)")
    g = Garmin()
    g.login(GARMIN_TOKENS)
    return g


def dump(obj):
    return (json.dumps(obj, ensure_ascii=False, sort_keys=True, indent=1) + "\n").encode()


def garmin_day(g, day, root=None):
    """Archive one day. Return (new files, failed endpoints)."""
    root = root or ARCHIVE
    d = day.isoformat()
    new, failed = 0, []
    for name, (method, ranged) in GARMIN_DAILY.items():
        fn = getattr(g, method, None)
        if fn is None:
            continue
        try:
            data = fn(d, d) if ranged else fn(d)
        except Exception as e:                       # one endpoint must not stop the day
            failed.append(f"{name}: {type(e).__name__}")
            continue
        if archiwum.save(root, "garmin", day, name, dump(data)) != "bez-zmian":
            new += 1
    try:
        acts = g.get_activities_by_date(d, d) or []
    except Exception as e:
        failed.append(f"aktywnosci: {type(e).__name__}")
        acts = []
    else:
        if archiwum.save(root, "garmin", day, "aktywnosci", dump(acts)) != "bez-zmian":
            new += 1
    for a in acts:
        aid = a.get("activityId") if isinstance(a, dict) else None
        if not aid:
            continue
        rel = f"fit/{day:%Y}/{day:%m}/{aid}.zip"
        if os.path.exists(os.path.join(root, "garmin", rel)):
            continue
        try:
            blob = g.download_activity(aid, dl_fmt=g.ActivityDownloadFormat.ORIGINAL)
        except Exception as e:
            failed.append(f"fit {aid}: {type(e).__name__}")
            continue
        if archiwum.save_blob(root, "garmin", rel, blob) == "nowy":
            new += 1
    return new, failed


def pull_garmin(today, client=None):
    g = client or garmin_client()
    new, failed = 0, []
    for back in range(DAYS_BACK, 0, -1):            # yesterday and a few days before; not today
        n, f = garmin_day(g, today - datetime.timedelta(days=back))
        new += n
        failed += f
    calls = DAYS_BACK * (len(GARMIN_DAILY) + 1)
    if failed and len(failed) >= calls:
        raise RuntimeError("wszystkie zapytania Garmina nieudane: " + failed[0])
    if failed:
        log(f"garmin: {len(failed)} nieudanych zapytań, np. {failed[0]}")
    return new


def history_garmin(start, end, client=None):
    g = client or garmin_client()
    s = load_state()
    day = start
    while day <= end:
        n, f = garmin_day(g, day)
        s.setdefault("historia", {})["garmin_do"] = day.isoformat()
        save_state(s)
        log(f"historia garmin {day}: nowe {n}, błędy {len(f)}")
        day += datetime.timedelta(days=1)
        time.sleep(HISTORY_PAUSE)


# --- Withings ---------------------------------------------------------------------------

def http_post(url, params, token=None, opener=urllib.request.urlopen):
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    req = urllib.request.Request(url, data=urllib.parse.urlencode(params).encode(),
                                 headers=headers, method="POST")
    with opener(req, timeout=60) as r:
        return r.read()


def withings_token(params, post=http_post):
    raw = post(W_TOKEN_URL, {"action": "requesttoken", "client_id": read_secret(W_CLIENT_ID),
                             "client_secret": read_secret(W_CLIENT_SECRET), **params})
    d = json.loads(raw)
    body = d.get("body") or {}
    if d.get("status") != 0 or not body.get("access_token") or not body.get("refresh_token"):
        raise RuntimeError(f"Withings token: status {d.get('status')}")
    write_atomic(W_REFRESH, body["refresh_token"])    # rotates on every use: save at once
    return body["access_token"]


def withings_authorize():
    state = secrets.token_urlsafe(12)
    url = W_AUTH_URL + "?" + urllib.parse.urlencode({
        "response_type": "code", "client_id": read_secret(W_CLIENT_ID), "state": state,
        "scope": "user.metrics", "redirect_uri": W_REDIRECT})
    print("Otwórz w przeglądarce, zaloguj się i kliknij „Allow”:\n\n" + url + "\n")
    print("Przeglądarka pokaże błąd strony localhost — to normalne. Skopiuj cały adres z paska.")
    back = input("Adres z paska: ").strip()
    q = urllib.parse.parse_qs(urllib.parse.urlparse(back).query)
    if q.get("state", [""])[0] != state or not q.get("code"):
        raise SystemExit("Adres bez kodu albo z innym 'state'. Uruchom ponownie.")
    withings_token({"grant_type": "authorization_code", "code": q["code"][0],
                    "redirect_uri": W_REDIRECT})
    print("Withings: zgoda zapisana.")


def pull_withings(now, post=http_post, root=None):
    root = root or ARCHIVE
    s = load_state()
    since = int(s.get("withings_lastupdate") or 0)     # 0 = whole history on the first run
    access = withings_token({"grant_type": "refresh_token",
                             "refresh_token": read_secret(W_REFRESH)}, post)
    day = datetime.datetime.fromtimestamp(now, TZ).date()
    tag = archiwum.stamp(datetime.datetime.fromtimestamp(now, datetime.timezone.utc)).lower()
    new, offset, page = 0, None, 0
    while True:
        params = {"action": "getmeas", "lastupdate": since}
        if offset is not None:
            params["offset"] = offset
        raw = post(W_MEASURE_URL, params, access)
        d = json.loads(raw)
        if d.get("status") != 0:
            raise RuntimeError(f"Withings getmeas: status {d.get('status')}")
        if archiwum.save(root, "withings", day, f"getmeas_{tag}_{page}", raw) != "bez-zmian":
            new += 1
        body = d.get("body") or {}
        if not body.get("more"):
            break
        offset, page = body.get("offset"), page + 1
    s = load_state()
    s["withings_lastupdate"] = max(0, int(now) - W_OVERLAP)
    save_state(s)
    return new


# --- Tanita (SmartScaleConnect writes the CSV; we snapshot it) ---------------------------

def pull_tanita(today, root=None):
    root = root or ARCHIVE
    try:
        with open(TANITA_CSV, "rb") as f:
            data = f.read()
    except FileNotFoundError:
        raise Missing("brak pliku SmartScaleConnect (scaleconnect.yaml albo pierwsze pobranie)")
    if not data.strip():
        raise RuntimeError("pusty plik SmartScaleConnect")
    return 0 if archiwum.save(root, "tanita", today, "tanita", data, ext="csv") == "bez-zmian" else 1


# --- orchestration ----------------------------------------------------------------------

def influx_from_env():
    # Admin user: the collector creates (and on `odbuduj` drops) its own database `Zdrowie`.
    return wykresy.Influx(ENV("INFLUXDB_URL", "http://influxdb:8086"), ENV("ZDROWIE_BAZA", "Zdrowie"),
                          ENV("INFLUXDB_ADMIN_USER", ""), ENV("INFLUXDB_ADMIN_PASSWORD", ""),
                          reader=ENV("INFLUXDB_READ_USER", ""))


def import_inbox(now=None, inbox=None, root=None, min_age=600):
    """Archive every export the owner dropped into <inbox>/<zrodlo>/. Return files newly added.
    Files changed in the last `min_age` seconds may still be copying (scp) and wait for the next run."""
    inbox, root = inbox or INBOX, root or ARCHIVE
    t = now or time.time()
    added = 0
    s = load_state()
    for src in EXPORT_SOURCES:
        d = os.path.join(inbox, src)
        if not os.path.isdir(d):
            continue
        for n in sorted(os.listdir(d)):
            p = os.path.join(d, n)
            if n.startswith(".") or not os.path.isfile(p) or t - os.path.getmtime(p) < min_age:
                continue
            try:
                dest, how = archiwum.import_export(root, src, p)
            except OSError as e:
                log(f"import {src}/{n}: BŁĄD {type(e).__name__}: {e}")
                s.setdefault("importy", {})[src] = {"ts": int(t),
                                                    "blad": f"{type(e).__name__}: {e}"[:200]}
                continue
            if how == "nowy":
                added += 1
                log(f"import {src}: {n} → {os.path.relpath(dest, root)}")
                s.setdefault("importy", {})[src] = {"ts": int(t), "blad": None,
                                                    "plik": os.path.basename(dest)}
    save_state(s)
    return added


def run_once(sources=None, now=None, pullers=None, influx=None):
    now = now or time.time()
    import_inbox(now)
    today = datetime.datetime.fromtimestamp(now, TZ).date()
    pullers = pullers or {"garmin": lambda: pull_garmin(today),
                          "withings": lambda: pull_withings(now),
                          "tanita": lambda: pull_tanita(today)}
    ok_all = True
    for src in sources or SOURCES:
        try:
            n = pullers[src]()
        except Missing as e:
            s = load_state()
            record(s, src, False, error=f"{WAITING}: {e}", now=now)
            save_state(s)
            log(f"{src}: pomijam, {e}")
            continue
        except Exception as e:
            ok_all = False
            s = load_state()
            record(s, src, False, error=f"{type(e).__name__}: {e}", now=now)
            save_state(s)
            log(f"{src}: BŁĄD {type(e).__name__}: {e}")
            traceback.print_exc(limit=3)
            continue
        s = load_state()
        record(s, src, True, new=n, now=now)
        save_state(s)
        log(f"{src}: OK, nowe pliki {n}")
    s = load_state()
    try:
        rows = wykresy.load(ARCHIVE, influx or influx_from_env())
        s["wykresy"] = {"ts": int(now), "punkty": rows, "blad": None, "ostatni_sukces": int(now)}
    except Exception as e:
        ok_all = False
        # Only the exception type: a parse error message could quote a health value.
        s["wykresy"] = {"ts": int(now), "punkty": None, "blad": type(e).__name__,
                        "ostatni_sukces": chart_success(s.get("wykresy") or {})}
        log(f"wykresy: BŁĄD {type(e).__name__}")
    save_state(s)
    publish()
    return ok_all


def next_run(now_dt):
    h, m = (int(x) for x in RUN_AT.split(":"))
    t = now_dt.replace(hour=h, minute=m, second=0, microsecond=0)
    return t if t > now_dt else t + datetime.timedelta(days=1)


def loop():
    log(f"zbieracz: codziennie o {RUN_AT}")
    s = load_state()
    last = max([e.get("ostatnia_proba") or 0 for e in (s.get("zrodla") or {}).values()], default=0)
    if time.time() - last > 26 * 3600:
        run_once()
    else:
        publish()       # from the saved state: the file exists right after a deploy, dated by its data
    while True:
        now_dt = datetime.datetime.now(TZ)
        wait = (next_run(now_dt) - now_dt).total_seconds()
        time.sleep(max(1, wait))
        run_once()


def main(argv):
    if not argv:
        print(__doc__)
        return 2
    cmd, args = argv[0], argv[1:]
    if cmd == "petla":
        loop()
    elif cmd == "pobierz":
        bad = [a for a in args if a not in SOURCES]
        if bad:
            print(f"nieznane źródło: {bad}", file=sys.stderr)
            return 2
        return 0 if run_once(args or None) else 1
    elif cmd == "garmin-loguj":
        garmin_client(interactive=True)
        print("Garmin: zalogowano, tokeny zapisane.")
    elif cmd == "withings-autoryzuj":
        withings_authorize()
    elif cmd == "historia-garmin":
        start = datetime.date.fromisoformat(args[0])
        end = datetime.date.fromisoformat(args[1]) if len(args) > 1 else \
            datetime.datetime.now(TZ).date() - datetime.timedelta(days=1)
        history_garmin(start, end)
    elif cmd == "import-eksportu":
        if len(args) != 2 or args[0] not in EXPORT_SOURCES:
            print("użycie: import-eksportu garmin|withings|tanita|apple PLIK", file=sys.stderr)
            return 2
        path, how = archiwum.import_export(ARCHIVE, args[0], args[1])
        print(f"{how}: {path}")
    elif cmd == "importuj":
        print(f"importuj: nowe pliki {import_inbox(min_age=0)}")
    elif cmd in ("zaladuj", "odbuduj"):
        n = wykresy.load(ARCHIVE, influx_from_env(), rebuild=cmd == "odbuduj")
        print(f"{cmd}: {n} punktów")
    elif cmd == "stan":
        print(json.dumps(load_state(), ensure_ascii=False, indent=1, sort_keys=True))
    else:
        print(__doc__)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]) or 0)
