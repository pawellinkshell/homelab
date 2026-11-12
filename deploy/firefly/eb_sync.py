"""Daily Enable Banking download through the Data Importer (HOM-150).

For every bank in BASE_DIR (<bank>.json) this writes a dated import configuration to
RUN_DIR/<bank>/config.json and asks the importer to run it (POST /autoimport). The importer
stores every job as JSON in its import-jobs directory (shared volume); the outcome is read
from there and written to STATE_FILE for the Homepage tile (hoststats, GET /api/finanse).

Bank file (written once, when the owner links a bank; never in the repo):
    {"nazwa": "ING", "od": "2026-11-12", "waluta": "PLN", "zgoda_do": "2027-02-08",
     "config": { ...importer configuration with enable_banking_sessions and accounts... }}
"od" is the first day ever downloaded (history before it came from statements).

Standard library only. Secrets come from the environment and are never logged.
Usage: eb_sync.py            daily loop (05:30 local time)
       eb_sync.py --once [bank ...]
       eb_sync.py --adopt <bank> "<bank name in the importer>" <first day> [currency]
                             after the owner's first import of a new bank in the importer:
                             save its newest job (sessions, account map) as <bank>.json
"""
import datetime
import html
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

BASE_DIR = os.environ.get("EB_BASE_DIR", "/import/eb/base")
RUN_DIR = os.environ.get("EB_RUN_DIR", "/import/eb/run")
JOBS_DIR = os.environ.get("EB_JOBS_DIR", "/jobs")
STATE_FILE = os.environ.get("EB_STATE_FILE", "/stan/eb-sync.json")
IMPORTER = os.environ.get("EB_IMPORTER_URL", "http://importer:8080")
FIREFLY = os.environ.get("EB_FIREFLY_URL", "http://app:8080")
NBP = "https://api.nbp.pl/api/exchangerates/rates/a/{code}/{start}/{end}/?format=json"
RUN_AT = (5, 30)
DAYS_BACK = 7           # every run downloads this many days again; duplicates are skipped by bank id
IMPORT_TIMEOUT = 1800   # s; the importer answers only when the whole import is done
KEEP_JOBS_DAYS = 14
FX_TAG = "kurs-szacowany"
# Importer "errors" that are a normal outcome of downloading a small date range again:
# nothing new, a zero amount, a transaction that is already in Firefly III ([a115]).
BENIGN = ("[eb003]", "amount of zero", "Zero transactions", "[a115]", "uplicate")
# Signs of an ended bank consent in an importer error (compared in lower case).
EXPIRED = ("expired", "revoked", "closed_session", "a112", "a113", "a114")


def log(text):
    print(f"{datetime.datetime.now():%F %T} eb-sync: {text}", flush=True)


def scrub(text, secrets):
    for s in secrets:
        if s:
            text = text.replace(s, "***")
    return text


# --- configuration ---------------------------------------------------------------

def load_banks(base_dir=None):
    """{bank: definition} for every readable <bank>.json; broken files are reported, not fatal."""
    base_dir = base_dir or BASE_DIR
    banks, problems = {}, {}
    try:
        names = sorted(n for n in os.listdir(base_dir) if n.endswith(".json"))
    except OSError as exc:
        return {}, {"*": f"brak katalogu konfiguracji: {exc.strerror}"}
    for name in names:
        bank = name[:-5]
        try:
            with open(os.path.join(base_dir, name)) as f:
                d = json.load(f)
            cfg = d["config"]
            if cfg.get("flow") != "eb" or not cfg.get("enable_banking_sessions") or not cfg.get("accounts"):
                raise ValueError("config bez sesji Enable Banking albo bez kont")
            datetime.date.fromisoformat(d["od"])
            banks[bank] = d
        except (OSError, ValueError, KeyError, TypeError) as exc:
            problems[bank] = f"zła konfiguracja banku: {type(exc).__name__}: {exc}"[:200]
    return banks, problems


def window_start(today, first_day, days_back=DAYS_BACK):
    """First day to download: a few days back, never before the bank's first day."""
    return max(today - datetime.timedelta(days=days_back), datetime.date.fromisoformat(first_day))


def run_config(bank_def, today):
    cfg = dict(bank_def["config"])
    cfg.update(date_range="range", date_not_before=window_start(today, bank_def["od"]).isoformat(), date_not_after="")
    return cfg


def write_run_config(bank, cfg, run_dir=None):
    d = os.path.join(run_dir or RUN_DIR, bank)
    os.makedirs(d, mode=0o755, exist_ok=True)
    path = os.path.join(d, "config.json")
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        json.dump(cfg, f)
    # Holds the bank session ids: owner and group only. The importer (www-data) reads it
    # through the group: this container runs with gid 33.
    os.chmod(tmp, 0o640)
    os.replace(tmp, path)
    return d


CONSENT_DAYS = 89  # the importer asks Enable Banking for 89 days of access


def adopt(bank, importer_name, first_day, currency=None, jobs_dir=None, base_dir=None):
    """Bank definition from the newest importer job of that bank. Returns the written path."""
    jobs_dir, base_dir = jobs_dir or JOBS_DIR, base_dir or BASE_DIR
    datetime.date.fromisoformat(first_day)
    best = None
    for name in job_files(jobs_dir):
        path = os.path.join(jobs_dir, name)
        try:
            with open(path) as f:
                cfg = json.load(f).get("configuration") or {}
        except (OSError, ValueError):
            continue
        if (cfg.get("flow") == "eb" and importer_name.lower() in str(cfg.get("enable_banking_bank", "")).lower()
                and cfg.get("enable_banking_sessions") and cfg.get("accounts")):
            mtime = os.path.getmtime(path)
            if not best or mtime > best[0]:
                best = (mtime, cfg)
    if not best:
        raise SystemExit(f"brak zadania importera dla banku „{importer_name}” z sesją i przypisanymi kontami")
    created = datetime.date.fromisoformat(str(best[1].get("created_at") or "")[:10] or
                                          datetime.date.fromtimestamp(best[0]).isoformat())
    definition = {"nazwa": best[1]["enable_banking_bank"], "od": first_day, "waluta": currency,
                  "zgoda_do": (created + datetime.timedelta(days=CONSENT_DAYS)).isoformat(), "config": best[1]}
    path = os.path.join(base_dir, bank + ".json")
    fd = os.open(path + ".tmp", os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)  # holds bank session ids
    with os.fdopen(fd, "w") as f:
        json.dump(definition, f, ensure_ascii=False, indent=1)
    os.replace(path + ".tmp", path)
    return path


# --- importer --------------------------------------------------------------------

def job_files(jobs_dir=None):
    jobs_dir = jobs_dir or JOBS_DIR
    try:
        return {n for n in os.listdir(jobs_dir) if n.endswith(".json")}
    except OSError:
        return set()


def call_importer(directory, secret, opener=urllib.request.urlopen):
    """POST /autoimport. Returns None on success, otherwise a short error text."""
    data = urllib.parse.urlencode({"directory": directory, "secret": secret}).encode()
    req = urllib.request.Request(IMPORTER + "/autoimport", data=data, method="POST", headers={"Accept": "application/json"})
    try:
        with opener(req, timeout=IMPORT_TIMEOUT) as resp:
            body = json.loads(resp.read() or b"{}")
    except urllib.error.HTTPError as exc:
        detail = exc.read()[:300].decode("utf-8", "replace")
        return scrub(f"importer HTTP {exc.code}: {detail}", [secret])
    except (OSError, ValueError) as exc:
        return scrub(f"importer nie odpowiada: {type(exc).__name__}: {exc}", [secret])
    if body.get("error"):
        return f"importer: {body['error']}"[:200]
    return None


RATE_LIMIT = "bank ogranicza liczbę pobrań na dobę (429 Too Many Requests); następna próba przy kolejnym dziennym pobraniu"


def short_error(text):
    """Importer error for the tile: no HTML entities or tags, a bank rate limit in plain words."""
    text = html.unescape(str(text))
    if "429" in text and ("Too Many Requests" in text or "RateLimit" in text):
        return RATE_LIMIT
    return " ".join(text.replace("<", " <").split())[:300]


def flatten(items):
    """Importer statuses keep messages as lists of lists (index → messages)."""
    out = []
    for item in (items.values() if isinstance(items, dict) else items or []):
        out.extend(item if isinstance(item, list) else [item])
    return [str(x) for x in out]


def read_job(path):
    """Outcome of one importer job file: created count, real errors, consent problem, raw transactions."""
    with open(path) as f:
        job = json.load(f)
    conv, subm = job.get("conversion_status") or {}, job.get("submission_status") or {}
    errors = flatten(conv.get("errors")) + flatten(subm.get("errors"))
    real = [e for e in errors if not any(b in e for b in BENIGN)]
    created = sum(1 for m in flatten(subm.get("messages")) if "Created " in m)
    return {
        "nowe": created,
        "znane": sum(1 for e in errors if "[a115]" in e or "uplicate" in e),
        "bledy": [short_error(e) for e in real],
        "zgoda": any(any(x in e.lower() for x in EXPIRED) for e in real),
        "transakcje": [s for t in job.get("converted_transactions") or [] for s in t.get("transactions") or []],
    }


def clean_jobs(now, jobs_dir=None, keep_days=KEEP_JOBS_DAYS):
    jobs_dir = jobs_dir or JOBS_DIR
    removed = 0
    for name in job_files(jobs_dir):
        path = os.path.join(jobs_dir, name)
        try:
            if now - os.path.getmtime(path) > keep_days * 86400:
                os.remove(path)
                removed += 1
        except OSError:
            pass
    return removed


# --- foreign currency (PayPal) -----------------------------------------------------
# Enable Banking gives a foreign payment in its own currency only and the importer books that
# number in the account currency (3.20 EUR becomes 3.20 PLN). Fix: amount = foreign amount ×
# NBP mid rate of that day (an estimate, tagged), foreign amount and currency kept on the entry.

def ff_call(method, path, token, body=None, opener=urllib.request.urlopen, **query):
    url = FIREFLY + "/api/v1" + path + ("?" + urllib.parse.urlencode(query) if query else "")
    req = urllib.request.Request(url, method=method, data=json.dumps(body).encode() if body is not None else None,
                                 headers={"Authorization": "Bearer " + token, "Accept": "application/json",
                                          "Content-Type": "application/json"})
    with opener(req, timeout=120) as resp:
        raw = resp.read()
    return json.loads(raw) if raw else None


def nbp_rate(code, day, opener=urllib.request.urlopen):
    """NBP table A mid rate for the day, or the last one published before it (weekends)."""
    start = (datetime.date.fromisoformat(day) - datetime.timedelta(days=7)).isoformat()
    with opener(NBP.format(code=code.lower(), start=start, end=day), timeout=30) as resp:
        rates = json.loads(resp.read())["rates"]
    return float(rates[-1]["mid"])


def foreign_rows(rows, currency):
    return [r for r in rows if r.get("currency_code") and r["currency_code"] != currency and r.get("external_id")]


def needs_fx(split, row, currency):
    """True only for the raw importer booking: account currency, no foreign amount, same number."""
    if split.get("currency_code") != currency or split.get("foreign_amount") not in (None, "", "0"):
        return False
    return abs(float(split["amount"]) - float(row["amount"])) <= 0.005


def fx_update(split, row, currency, rate):
    """PUT body for one Firefly split, or None when the entry needs no fix."""
    if not needs_fx(split, row, currency):
        return None
    return {"apply_rules": False, "transactions": [{
        "transaction_journal_id": split["transaction_journal_id"],
        "amount": f"{float(row['amount']) * rate:.2f}",
        "foreign_amount": f"{float(row['amount']):.2f}",
        "foreign_currency_code": row["currency_code"],
        "tags": sorted(set(split.get("tags") or []) | {FX_TAG}),
    }]}


def fix_foreign(rows, currency, token, ff=ff_call, rate_of=nbp_rate):
    """Returns (fixed count, problems)."""
    fixed, problems = 0, []
    for row in foreign_rows(rows, currency):
        try:
            found = ff("GET", "/search/transactions", token, query=f'external_id_is:"{row["external_id"]}"')
            for tx in found.get("data") or []:
                for split in tx["attributes"]["transactions"]:
                    if not needs_fx(split, row, currency):
                        continue  # fixed earlier or corrected from a statement: no NBP call
                    body = fx_update(split, row, currency, rate_of(row["currency_code"], row["date"][:10]))
                    ff("PUT", f"/transactions/{tx['id']}", token, body=body)
                    fixed += 1
        except Exception as exc:  # one bad entry must not stop the rest
            problems.append(scrub(f"waluta {row['external_id']}: {type(exc).__name__}: {exc}", [token])[:160])
    return fixed, problems


# --- one run ---------------------------------------------------------------------

def sync_bank(bank, bank_def, today, secret, token, importer=call_importer, fix=fix_foreign):
    """Run one bank. Returns the state entry (without history fields)."""
    before = job_files()
    directory = write_run_config(bank, run_config(bank_def, today))
    error = importer(directory, secret)
    out = {"nazwa": bank_def.get("nazwa", bank), "zgoda_do": bank_def.get("zgoda_do"), "nowe": 0, "znane": 0,
           "waluta_poprawione": 0}
    new = sorted(job_files() - before)
    if error:
        return dict(out, wynik="blad", blad=error)
    if not new:
        return dict(out, wynik="blad", blad="importer nie zapisał zadania")
    problems = []
    for name in new:
        job = read_job(os.path.join(JOBS_DIR, name))
        out["nowe"] += job["nowe"]
        out["znane"] += job["znane"]
        problems += job["bledy"]
        if job["zgoda"]:
            out["zgoda_wygasla"] = True
        if token and bank_def.get("waluta"):
            n, fx_problems = fix(job["transakcje"], bank_def["waluta"], token)
            out["waluta_poprawione"] += n
            problems += fx_problems
    if problems:
        return dict(out, wynik="blad", blad=" | ".join(problems)[:400])
    return dict(out, wynik="ok")


def load_state(path=None):
    try:
        with open(path or STATE_FILE) as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def save_state(state, path=None):
    path = path or STATE_FILE
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        json.dump(state, f, ensure_ascii=False)
    os.chmod(tmp, 0o644)
    os.replace(tmp, path)


def run(only=(), now=None, sync=sync_bank):
    now = time.time() if now is None else now
    today = datetime.date.fromtimestamp(now)
    secret, token = os.environ.get("AUTO_IMPORT_SECRET", ""), os.environ.get("FIREFLY_TOKEN", "")
    state = load_state()
    old = state.get("banki") or {}
    banks, problems = load_banks()
    result = {}
    for bank, text in problems.items():
        result[bank] = {"nazwa": bank, "wynik": "blad", "blad": text, "ts": now,
                        "ostatni_sukces": (old.get(bank) or {}).get("ostatni_sukces")}
    for bank, bank_def in banks.items():
        if only and bank not in only:
            if bank in old:
                result[bank] = old[bank]
            continue
        if len(secret) < 16:
            entry = {"nazwa": bank_def.get("nazwa", bank), "zgoda_do": bank_def.get("zgoda_do"), "wynik": "blad",
                     "blad": "brak FIREFLY_AUTOIMPORT_SECRET w .env"}
        else:
            try:
                entry = sync(bank, bank_def, today, secret, token)
            except Exception as exc:
                entry = {"nazwa": bank_def.get("nazwa", bank), "zgoda_do": bank_def.get("zgoda_do"), "wynik": "blad",
                         "blad": scrub(f"{type(exc).__name__}: {exc}", [secret, token])[:300]}
        entry["ts"] = now
        entry["ostatni_sukces"] = now if entry["wynik"] == "ok" else (old.get(bank) or {}).get("ostatni_sukces")
        result[bank] = entry
        log(f"{bank}: {entry['wynik']}, nowe {entry.get('nowe', 0)}" + (f", {entry['blad']}" if entry.get("blad") else ""))
    removed = clean_jobs(now)
    if removed:
        log(f"usunięto {removed} starych zadań importera")
    # "ts" = last run of all banks; a run of selected banks must not make the rest look fresh.
    state = {"ts": state.get("ts") if only else now, "banki": result}
    try:
        save_state(state)
    except OSError as exc:
        # Never fatal: a crash here would restart the container, and with a state older than
        # a day every restart downloads from all banks again.
        log(f"BŁĄD: nie zapisano stanu ({exc.strerror}); kafelek pokaże stare dane")
    return state


def safe_run(run_fn=None):
    """One run of the daily loop. Never raises: the loop must reach the next sleep."""
    try:
        (run_fn or run)()
        return True
    except Exception as exc:
        secrets = [os.environ.get("AUTO_IMPORT_SECRET", ""), os.environ.get("FIREFLY_TOKEN", "")]
        log(scrub(f"BŁĄD przebiegu: {type(exc).__name__}: {exc}", secrets))
        return False


def seconds_until_next_run(now):
    nxt = now.replace(hour=RUN_AT[0], minute=RUN_AT[1], second=0, microsecond=0)
    if nxt <= now:
        nxt += datetime.timedelta(days=1)
    return (nxt - now).total_seconds()


def main(argv):
    if argv and argv[0] == "--once":
        unknown = sorted(set(argv[1:]) - set(load_banks()[0]))
        if unknown:
            print("nieznany bank: " + ", ".join(unknown), file=sys.stderr)
            return 2
        state = run(only=tuple(argv[1:]))
        return 0 if all(b["wynik"] == "ok" for b in state["banki"].values()) else 1
    if argv and argv[0] == "--adopt":
        if len(argv) not in (4, 5):
            raise SystemExit(__doc__)
        print(adopt(*argv[1:]))
        return 0
    # After a long stop (more than a day without a run) catch up at once.
    if time.time() - (load_state().get("ts") or 0) > 86400:
        time.sleep(60)  # let the importer start
        safe_run()
    while True:
        time.sleep(seconds_until_next_run(datetime.datetime.now()))
        safe_run()


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
