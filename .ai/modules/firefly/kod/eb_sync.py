"""Daily Enable Banking download through the Data Importer (HOM-150).

For every bank in BASE_DIR (<bank>.json) this writes a dated import configuration to
RUN_DIR/<bank>/config.json and asks the importer to run it (POST /autoimport). The importer
stores every job as JSON in its import-jobs directory (shared volume); the outcome is read
from there and written to STATE_FILE; summary.py publishes counts from it (HOM-1993).

Bank file (written once, when the owner links a bank; never in the repo):
    {"nazwa": "ING", "od": "2026-11-12", "waluta": "PLN", "zgoda_do": "2027-02-08",
     "config": { ...importer configuration with enable_banking_sessions and accounts... }}
"od" is the first day ever downloaded (history before it came from statements).

Standard library only. Secrets come from the environment and are never logged.
Usage: eb_sync.py            daily loop (05:30 local time); at start, a run older than a day is
                             caught up once Firefly answers /health (HOM-2086)
       eb_sync.py --once [bank ...]
       eb_sync.py --przelewy [--proba] [first day]
                             merge own transfers (HOM-545) since that day; --proba lists only
       eb_sync.py --duplikaty [--proba]
                             delete copies of statement history (HOM-603); --proba lists only
       eb_sync.py --popraw [--proba] usun:GID|odwroc:GID ...
                             one-off fixes (HOM-1928): delete a group or reverse a transfer, JSON saved first
       eb_sync.py --zgody [--proba]
                             save consents given in the importer as bank files (HOM-603);
                             every run does both on its own
       eb_sync.py --salda [bank ...]
                             compare Firefly balances with the bank now (HOM-605), print only
       eb_sync.py --adopt <bank> "<bank name in the importer>" <first day> [currency]
                             after the owner's first import of a new bank in the importer:
                             save its newest job (sessions, account map) as <bank>.json
"""
import contextlib
import datetime
import fcntl
import http.client
import html
import json
import os
import re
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
    return write_definition(bank, definition, base_dir)


def write_definition(bank, definition, base_dir=None):
    path = os.path.join(base_dir or BASE_DIR, bank + ".json")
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


# --- own transfers between two connected banks (HOM-545) ---------------------------
# A transfer between own accounts in two connected banks arrives twice: a withdrawal from the
# sending bank and a deposit from the receiving one (e.g. a Revolut top-up with the PKO card).
# After every run such a pair becomes one transfer: the outgoing leg is turned into a transfer
# A → B and the incoming leg is deleted. The importer looks for duplicates only among live
# transactions (external_id_is), so a deleted leg comes back with the next download of the same
# days: its bank id stays in LEDGER_FILE and every run deletes it again, without counting it.
# A pair needs the same amount and currency, dates at most PAIR_DAYS apart, two own accounts
# and a hint in the text (the other bank's name or its account digits).
# Candidates that cannot be put in date order one to one are only reported, never merged.

LEDGER_FILE = os.environ.get("EB_LEDGER_FILE", "/stan/eb-przelewy.json")
PAIR_DAYS = 3
PAIR_LOOKBACK = DAYS_BACK + PAIR_DAYS + 4   # days checked by the daily run
LEDGER_KEEP_DAYS = DAYS_BACK + 30           # older legs are never downloaded again


def words(text):
    """Lower-case words and digit groups ("Revolut**4083*" → revolut, 4083)."""
    return set(re.findall(r"[^\W\d_]+|\d+", str(text or "").lower()))


def account_hints(bank_name, account):
    """Words that point at this account in another bank's text: the bank's first name word,
    digit groups of 4+ in the account name (card *1692), last 4 digits of IBAN/number."""
    out = {w for w in words(str(bank_name or "").split(" ")[0]) if not w.isdigit()}
    out |= {w for w in words(account.get("name")) if w.isdigit() and len(w) >= 4}
    for field in ("iban", "account_number"):
        digits = "".join(ch for ch in str(account.get(field) or "") if ch.isdigit())
        if len(digits) >= 4:
            out.add(digits[-4:])
    return out


def to_leg(group, split):
    """Plain view of one Firefly split, or None for other types."""
    kind = split.get("type")
    if kind not in ("withdrawal", "deposit", "transfer"):
        return None
    acc = {"withdrawal": split.get("source_id"), "deposit": split.get("destination_id")}.get(kind)
    other = "source" if kind == "deposit" else "destination"
    return {
        "gid": str(group["id"]), "jid": str(split["transaction_journal_id"]), "typ": kind,
        "data": datetime.date.fromisoformat(str(split["date"])[:10]),
        "gr": int(round(abs(float(split["amount"])) * 100)), "waluta": split.get("currency_code"),
        "konto": str(acc) if acc is not None else None,
        "z": str(split.get("source_id")), "do": str(split.get("destination_id")),
        "tekst": words(" ".join(str(split.get(k) or "") for k in ("description", other + "_name", other + "_iban"))),
        "ext": split.get("external_id") or "", "url": split.get("external_url") or "",
        "utworzono": str(group["attributes"].get("created_at") or ""),
        "splity": len(group["attributes"]["transactions"]), "opis": str(split.get("description") or "")[:60],
        "ref": str(split.get("internal_reference") or ""),  # the importer puts the Enable Banking account uid here
    }


def fetch_legs(accounts, start, end, token, ff=ff_call):
    """Every transaction of the given accounts between start and end, one entry per journal."""
    legs = {}
    for acc in sorted(accounts, key=int):
        page = 1
        while True:
            body = ff("GET", f"/accounts/{acc}/transactions", token, start=start.isoformat(), end=end.isoformat(),
                      limit=200, page=page) or {}
            for group in body.get("data") or []:
                for split in group["attributes"]["transactions"]:
                    leg = to_leg(group, split)
                    if leg:
                        legs[leg["jid"]] = leg
            pages = ((body.get("meta") or {}).get("pagination") or {}).get("total_pages") or 1
            if page >= pages:
                break
            page += 1
    return list(legs.values())


def near(a, b):
    return a["gr"] == b["gr"] and a["waluta"] == b["waluta"] and abs((a["data"] - b["data"]).days) <= PAIR_DAYS


def by_date(legs):
    return sorted(legs, key=lambda x: (x["data"], int(x["jid"])))


def plan_pairs(legs, acc_bank, first_day, hints, survivors=frozenset()):
    """(merges, uncertain). merge = {"rodzaj": wd|td|tw, "zostaje": leg, "usun": leg, "do": account}.
    acc_bank {account: bank}, first_day {account: date the bank was connected}, hints {account: words},
    survivors: group ids of transfers made by earlier merges (their copies are the ledger's job)."""
    def ok(leg):
        return leg["splity"] == 1 and leg["konto"] in acc_bank and leg["data"] >= first_day[leg["konto"]]

    def names(leg, acc):
        """Does the text of `leg` point at account `acc`? A bank name counts only across banks."""
        words_ = hints.get(acc, set())
        if acc_bank.get(acc) == acc_bank.get(leg["konto"]):
            words_ = {w for w in words_ if w.isdigit()}
        return bool(words_ & leg["tekst"])
    outs = [x for x in legs if x["typ"] == "withdrawal" and ok(x)]
    ins = [x for x in legs if x["typ"] == "deposit" and ok(x)]
    transfers = [x for x in legs if x["typ"] == "transfer" and x["splity"] == 1 and x["gid"] not in survivors]
    merges, uncertain, used = [], [], set()

    # 1. A leg next to a transfer that the importer (or a statement) already booked between its
    #    account and another own account: the leg is the copy. A withdrawal must also name the
    #    other account (a card repayment deposit usually does not, a withdrawal to a shop of the
    #    same amount would be a real payment).
    for side, end, far, kind in ((ins, "do", "z", "td"), (outs, "z", "do", "tw")):
        for leg in side:
            cands = [t for t in transfers if t[end] == leg["konto"] and near(t, leg)
                     and t["data"] >= first_day[leg["konto"]]
                     and (kind == "td" or names(leg, t[far]))]
            if not cands:
                continue
            rivals = [x for x in side if x["konto"] == leg["konto"] and near(cands[0], x)]
            if len(cands) == 1 and len(rivals) == 1:
                merges.append({"rodzaj": kind, "zostaje": cands[0], "usun": leg, "do": cands[0]["do"]})
            else:
                uncertain.append(("kilka przelewów pasuje", [leg] + cands))
            used.add(leg["jid"])
    outs = [x for x in outs if x["jid"] not in used]
    ins = [x for x in ins if x["jid"] not in used]

    # 2. Withdrawal on A + deposit on B (two own accounts) with a hint in either text.
    edges, loose = set(), set()
    for o in outs:
        for i in ins:
            if not near(o, i) or o["konto"] == i["konto"]:
                continue
            if names(o, i["konto"]) or names(i, o["konto"]):
                edges.add((o["jid"], i["jid"]))
            else:
                loose.update((o["jid"], i["jid"]))
    parent = {}

    def root(x):
        while parent.setdefault(x, x) != x:
            x = parent[x]
        return x
    for a, b in edges:
        parent[root(a)] = root(b)
    groups = {}
    for a, b in edges:
        groups.setdefault(root(a), set()).update((a, b))
    by_id = {x["jid"]: x for x in outs + ins}
    # Repeated top-ups of one amount form one group: merged in date order when that pairs
    # every leg, between the same two accounts, along hinted edges.
    for members in groups.values():
        o = by_date(by_id[j] for j in members if by_id[j]["typ"] == "withdrawal")
        i = by_date(by_id[j] for j in members if by_id[j]["typ"] == "deposit")
        pairs = list(zip(o, i))
        if (len(o) == len(i) and len({(x["konto"], y["konto"]) for x, y in pairs}) == 1
                and all((x["jid"], y["jid"]) in edges for x, y in pairs)):
            merges += [{"rodzaj": "wd", "zostaje": x, "usun": y, "do": y["konto"]} for x, y in pairs]
        else:
            uncertain.append(("kilka kandydatów", o + i))
    grouped = set().union(*groups.values()) if groups else set()
    for jid in sorted(loose - grouped, key=int):
        uncertain.append(("ta sama kwota w innym banku, bez nazwy banku w opisie", [by_id[jid]]))
    # A leg with a document link or without a bank id is not deleted.
    keep = []
    for m in merges:
        if m["usun"]["url"] or not m["usun"]["ext"]:
            uncertain.append(("druga noga ma link do dokumentu albo nie ma id banku", [m["zostaje"], m["usun"]]))
        else:
            keep.append(m)
    return keep, uncertain


POCKET_PREFIX = "to pln subskrybcje"   # Revolut pocket move; both legs share the bank id
POCKET_ACCOUNT = "oszczędności"        # word in the name of the bank's savings account
# Since 2026-12-08 the importer writes external_id as sha256-of-the-account + "-" + bank id, so one
# bank entry can exist twice (old and new id) and both legs of a pocket move are imported.
NEW_EXT = re.compile(r"^[0-9a-f]{64}-(.+)$")


def bank_id(ext):
    m = NEW_EXT.match(ext or "")
    return m.group(1) if m else (ext or "")


def plan_rekeyed(legs, ledger=None):
    """(copies, uncertain). copy = (goes, stays): one bank entry downloaded with the old and the new
    external_id, same type, accounts and amount; the old one goes (only new ids come again),
    unless only it has a document link. A new-id withdrawal or deposit of an entry already merged
    into a transfer (the transfer kept its old id, or the ledger holds the deleted leg's old id) goes."""
    by_ext, by_gid = {}, {}
    for x in legs:
        by_ext.setdefault(x["ext"], []).append(x)
        by_gid[x["gid"]] = x
    copies, uncertain = [], []
    for new in legs:
        m = NEW_EXT.match(new["ext"])
        if not m or new["splity"] != 1:
            continue
        merged = [t for t in by_ext.get(m.group(1), []) if t["typ"] == "transfer"]
        entry = (ledger or {}).get(m.group(1))
        if entry and entry["konto"] == new["konto"] and str(entry["grupa"]) in by_gid:
            merged.append(by_gid[str(entry["grupa"])])
        for t in merged:
            if new["typ"] == "transfer" or t["splity"] != 1 or t["gid"] == new["gid"]:
                continue
            end = "z" if new["typ"] == "withdrawal" else "do"
            if t[end] == new["konto"] and t["gr"] == new["gr"] and t["waluta"] == new["waluta"] and not new["url"]:
                copies.append((new, t))
            else:
                uncertain.append(("nowy id banku obok scalonego przelewu, inne konto, kwota albo link", [t, new]))
        for old in by_ext.get(m.group(1), []):
            if old["splity"] != 1 or old["typ"] != new["typ"]:  # the other leg of a pocket move shares the id
                continue
            same = all(old[k] == new[k] for k in ("z", "do", "gr", "waluta"))
            if same and not (old["url"] and new["url"]):
                copies.append((new, old) if old["url"] else (old, new))  # the leg with a document link stays
            else:
                uncertain.append(("ten sam id banku dwa razy, inny kierunek albo dwa linki do dokumentów", [old, new]))
    return copies, uncertain


def plan_pockets(legs, acc_bank, first_day, names, skip=frozenset()):
    """[(leg, savings account, twin)]: pocket withdrawals to turn into transfers. The target is the one
    other account of the same bank whose name has POCKET_ACCOUNT; none or several → nothing.
    twin = the savings deposit with the same bank id (deleted), or None; several → nothing."""
    out = []
    for x in legs:
        if (x["typ"] != "withdrawal" or x["splity"] != 1 or x["konto"] not in acc_bank or x["jid"] in skip
                or x["data"] < first_day[x["konto"]] or not x["opis"].lower().startswith(POCKET_PREFIX)):
            continue
        cands = [a for a, b in acc_bank.items()
                 if b == acc_bank[x["konto"]] and a != x["konto"] and POCKET_ACCOUNT in names[a].lower()]
        if len(cands) != 1:
            continue
        twins = [d for d in legs if d["typ"] == "deposit" and d["konto"] == cands[0] and d["jid"] not in skip
                 and d["splity"] == 1 and d["gr"] == x["gr"] and bank_id(d["ext"]) == bank_id(x["ext"])]
        if len(twins) <= 1:
            out.append((x, cands[0], twins[0] if twins else None))
    return out


def load_ledger(path=None):
    try:
        with open(path or LEDGER_FILE) as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def save_ledger(ledger, path=None):
    path = path or LEDGER_FILE
    with open(path + ".tmp", "w") as f:
        json.dump(ledger, f, ensure_ascii=False, indent=1, sort_keys=True)
    os.replace(path + ".tmp", path)


def created_since(leg, since):
    try:
        return datetime.datetime.fromisoformat(leg["utworzono"]).timestamp() >= since
    except ValueError:
        return False


def count(acc, acc_bank, into):
    bank = acc_bank.get(acc, "?")
    into[bank] = into.get(bank, 0) + 1


# --- reversed incoming transfers (HOM-1941) ----------------------------------------
# Data Importer 2.3.10 books an incoming (CRDT) entry from another own account as a transfer
# from the imported account: EB appendPositiveAmountInfo sets the direction right and the CSV
# Accounts task swaps it again. Both directions then look alike in Firefly, so the bank is asked.
REVERSED_RECHECK = 2 * 86400   # s; a failed bank call is retried by the next runs


def bank_credits(uid, start, eb=None):
    """{(entry_reference, cents)} of the incoming entries of one Enable Banking account since start."""
    with open(EB_KEY_FILE) as f:
        jwt = eb_jwt(os.environ.get("ENABLE_BANKING_APP_ID", ""), rsa_key(f.read()), time.time())
    out, more = set(), ""
    for _ in range(20):
        body = (eb or eb_call)(f"/accounts/{urllib.parse.quote(uid)}/transactions?date_from={start.isoformat()}{more}", jwt) or {}
        for t in body.get("transactions") or []:
            if t.get("credit_debit_indicator") == "CRDT":
                amount = float((t.get("transaction_amount") or {}).get("amount") or 0)
                out.add((str(t.get("entry_reference")), int(round(abs(amount) * 100))))
        if not body.get("continuation_key"):
            return out
        more = "&continuation_key=" + urllib.parse.quote(body["continuation_key"])
    return out


def find_reversed(legs, feeds, since, credits):
    """Transfers booked from the imported account although its bank reports money coming in."""
    by_uid = {}
    for x in legs:
        if (x["typ"] == "transfer" and x["splity"] == 1 and x["ref"] in feeds and feeds[x["ref"]][0] == x["z"]
                and NEW_EXT.match(x["ext"]) and created_since(x, since - REVERSED_RECHECK)):
            by_uid.setdefault(x["ref"], []).append(x)
    out = []
    for uid, found in sorted(by_uid.items()):
        try:
            got = credits(uid, min(x["data"] for x in found) - datetime.timedelta(days=PAIR_DAYS))
        except (OSError, ValueError) as exc:
            log(f"przelewy: NIEPEWNE (bank nie podał kierunku: {type(exc).__name__}): grupy "
                + ", ".join(x["gid"] for x in found))
            continue
        out += [x for x in found if (bank_id(x["ext"]), x["gr"]) in got]
    return out


def plan_twice(legs, feeds, first_day):
    """(copies, uncertain): one transfer downloaded from both banks. copy = (goes, stays): the one
    from the receiving side goes. Pairs in date order, only when the counts match."""
    sides = {}
    for x in legs:
        if x["typ"] != "transfer" or x["splity"] != 1 or x["ref"] not in feeds:
            continue
        acc = feeds[x["ref"]][0]
        if acc not in (x["z"], x["do"]) or any(x["data"] < first_day.get(a, datetime.date.max) for a in (x["z"], x["do"])):
            continue
        sides.setdefault((x["z"], x["do"], x["gr"], x["waluta"]), ([], []))[acc == x["do"]].append(x)
    copies, uncertain = [], []
    for out, into in sides.values():
        near_in = [i for i in into if any(near(o, i) for o in out)]
        near_out = [o for o in out if any(near(o, i) for i in into)]
        pairs = list(zip(by_date(near_out), by_date(near_in)))
        if len(near_out) == len(near_in) and all(near(o, i) and not i["url"] for o, i in pairs):
            copies += [(i, o) for o, i in pairs]
        else:
            uncertain.append(("przelew z obu banków, liczby się nie zgadzają", near_out + near_in))
    return copies, uncertain


def debit_copy(t, legs, feeds):
    """The withdrawal the sending bank's feed made of a transfer it could not recognise, or None.
    Its counterparty is the importer's "(unknown destination)"; a payment to a named shop never counts."""
    found = [x for x in legs if x["typ"] == "withdrawal" and x["splity"] == 1 and x["konto"] == t["z"] and not x["url"]
             and x["ref"] in feeds and feeds[x["ref"]][0] == t["z"] and x["data"] >= feeds[x["ref"]][2]
             and {"unknown", "destination"} <= x["tekst"]
             and NEW_EXT.match(x["ext"]) and (x["gr"], x["waluta"], x["data"]) == (t["gr"], t["waluta"], t["data"])]
    return found[0] if len(found) == 1 else None


def sweep_ledger(ledger, today, since, token, acc_bank, ff=ff_call):
    """Delete legs the importer brought back. Returns ({bank: removed legs created since `since`}, all removed)."""
    fresh, removed = {}, 0
    for ext in sorted(ledger):
        entry = ledger[ext]
        if datetime.date.fromisoformat(entry["data"]) < today - datetime.timedelta(days=LEDGER_KEEP_DAYS):
            del ledger[ext]
            continue
        found = ff("GET", "/search/transactions", token, query=f'external_id_is:"{ext}"') or {}
        for group in found.get("data") or []:
            for split in group["attributes"]["transactions"]:
                leg = to_leg(group, split)
                if (leg and entry["konto"] in (leg["konto"], leg["z"], leg["do"])
                        and leg["ext"] == ext and leg["gid"] != str(entry["grupa"]) and leg["splity"] == 1):
                    ff("DELETE", f"/transactions/{leg['gid']}", token)
                    removed += 1
                    if created_since(leg, since):
                        count(entry["konto"], acc_bank, fresh)
    return fresh, removed


def apply_merge(m, ledger, today, token, ff=ff_call, ledger_path=None):
    keep, drop = m["zostaje"], m["usun"]
    # Ledger first: if the run stops halfway, the next run still removes the copy.
    ledger[drop["ext"]] = {"konto": drop["konto"], "data": drop["data"].isoformat(), "grupa": keep["gid"],
                           "dodano": today.isoformat()}
    save_ledger(ledger, ledger_path)
    if m["rodzaj"] == "wd":
        ff("PUT", f"/transactions/{keep['gid']}", token, body={
            "apply_rules": False, "fire_webhooks": False, "transactions": [{
                "transaction_journal_id": keep["jid"], "type": "transfer",
                "source_id": keep["konto"], "destination_id": m["do"]}]})
    ff("DELETE", f"/transactions/{drop['gid']}", token)


def describe(leg, names):
    acc = leg["konto"] or f"{names.get(leg['z'], leg['z'])} → {names.get(leg['do'], leg['do'])}"
    return f"{leg['gid']} {leg['data']} {leg['typ']} {names.get(acc, acc)} {leg['gr'] / 100:.2f} „{leg['opis']}”"


def reconcile(banks, today, token, since, ff=ff_call, start=None, dry=False, ledger_path=None, credits=bank_credits):
    """Merge own transfers after a run. "odjete" = per bank, removed legs created since `since`
    (the tile must not count them as new). Details go to the log only (amounts stay in CT 101)."""
    acc_bank, first_day = {}, {}
    for bank, d in banks.items():
        for acc in d["config"]["accounts"].values():
            acc_bank[str(acc)] = bank
            first_day[str(acc)] = datetime.date.fromisoformat(d["od"])
    hints, names = {}, {}
    for acc, bank in acc_bank.items():
        account = ((ff("GET", f"/accounts/{acc}", token) or {}).get("data") or {}).get("attributes") or {}
        names[acc] = account.get("name") or acc
        hints[acc] = account_hints(banks[bank].get("nazwa", bank), account)
    ledger = load_ledger(ledger_path)
    fresh, back = ({}, 0) if dry else sweep_ledger(ledger, today, since, token, acc_bank, ff)
    start = start or today - datetime.timedelta(days=PAIR_LOOKBACK)
    legs = fetch_legs(acc_bank, start, today + datetime.timedelta(days=1), token, ff)
    copies, rekeyed_uncertain = plan_rekeyed(legs, ledger)
    gone = set()
    for old, new in copies:  # old = the leg to delete
        if old["gid"] in gone:
            continue
        gone.add(old["gid"])
        log(f"przelewy: {'[próba] ' if dry else ''}kopia: zostaje {describe(new, names)} | usuwam {describe(old, names)}")
        if dry:
            continue
        if NEW_EXT.match(old["ext"]):  # new ids come back on every download: ledger + tile, as in apply_merge
            ledger[old["ext"]] = {"konto": old["konto"] or old["z"], "data": old["data"].isoformat(),
                                  "grupa": new["gid"], "dodano": today.isoformat()}
            save_ledger(ledger, ledger_path)
        ff("DELETE", f"/transactions/{old['gid']}", token)
        if created_since(old, since):
            count(old["konto"] or old["z"], acc_bank, fresh)
    legs = [x for x in legs if x["gid"] not in gone]

    def remove(x, konto, stays):  # ledger first, as in apply_merge
        ledger[x["ext"]] = {"konto": konto, "data": x["data"].isoformat(), "grupa": stays["gid"],
                            "dodano": today.isoformat()}
        save_ledger(ledger, ledger_path)
        ff("DELETE", f"/transactions/{x['gid']}", token)
        if created_since(x, since):
            count(konto, acc_bank, fresh)

    feeds = feed_accounts(banks)
    turned = find_reversed(legs, feeds, since, credits)
    for x in turned:
        x["z"], x["do"] = x["do"], x["z"]
        log(f"przelewy: {'[próba] ' if dry else ''}odwrócony przez importer, poprawiam: {describe(x, names)}")
        if not dry:
            ff("PUT", f"/transactions/{x['gid']}", token, body={
                "apply_rules": False, "fire_webhooks": False, "transactions": [{
                    "transaction_journal_id": x["jid"], "type": "transfer",
                    "source_id": x["z"], "destination_id": x["do"]}]})
    settled = {str(v["grupa"]) for v in ledger.values()}   # their copy is already gone
    twice, twice_uncertain = plan_twice([x for x in legs if x["gid"] not in settled], feeds, first_day)
    for goes, stays in twice:
        log(f"przelewy: {'[próba] ' if dry else ''}z obu banków: zostaje {describe(stays, names)}"
            f" | usuwam {describe(goes, names)}")
        gone.add(goes["gid"])
        if not dry:
            remove(goes, goes["do"], stays)
    legs = [x for x in legs if x["gid"] not in gone]
    doubled = {x["gid"] for pair in twice for x in pair}
    settled |= doubled
    # Every transfer kept from the receiving bank, not only `turned`: the sender's side may come a day later.
    for x in [x for x in legs if x["typ"] == "transfer" and x["splity"] == 1 and x["gid"] not in settled
              and x["ref"] in feeds and feeds[x["ref"]][0] == x["do"]]:
        copy = debit_copy(x, legs, feeds)
        if copy is None:
            continue
        log(f"przelewy: {'[próba] ' if dry else ''}druga strona jako wydatek: usuwam {describe(copy, names)}")
        gone.add(copy["gid"])
        legs = [y for y in legs if y["gid"] != copy["gid"]]
        if not dry:
            remove(copy, copy["konto"], x)
    rekeyed_uncertain = rekeyed_uncertain + twice_uncertain
    survivors = {str(v["grupa"]) for v in ledger.values()}
    merges, uncertain = plan_pairs(legs, acc_bank, first_day, hints, survivors)
    uncertain = rekeyed_uncertain + uncertain
    for m in merges:
        log(f"przelewy: {'[próba] ' if dry else ''}{m['rodzaj']}: zostaje {describe(m['zostaje'], names)}"
            f" | usuwam {describe(m['usun'], names)}")
        if not dry:
            apply_merge(m, ledger, today, token, ff, ledger_path)
            if created_since(m["usun"], since):
                count(m["usun"]["konto"], acc_bank, fresh)
    pockets = plan_pockets(legs, acc_bank, first_day, names,
                           {m[k]["jid"] for m in merges for k in ("zostaje", "usun")})
    for x, savings, twin in pockets:
        log(f"przelewy: {'[próba] ' if dry else ''}kieszeń: {describe(x, names)} → {names[savings]}"
            + (f" | usuwam {describe(twin, names)}" if twin else ""))
        if dry:
            continue
        if twin:
            apply_merge({"rodzaj": "wd", "zostaje": x, "usun": twin, "do": savings}, ledger, today, token, ff, ledger_path)
            if created_since(twin, since):
                count(twin["konto"], acc_bank, fresh)
        else:
            ff("PUT", f"/transactions/{x['gid']}", token, body={
                "apply_rules": False, "fire_webhooks": False, "transactions": [{
                    "transaction_journal_id": x["jid"], "type": "transfer",
                    "source_id": x["konto"], "destination_id": savings}]})
    done = {y["jid"] for x, _, twin in pockets for y in (x, twin) if y}
    uncertain = [(why, g) for why, g in uncertain if not all(x["jid"] in done for x in g)]
    for why, group in uncertain:
        log(f"przelewy: NIEPEWNE ({why}): " + " · ".join(describe(x, names) for x in group))
    if back:
        log(f"przelewy: usunięto {back} ponownie pobranych nóg połączonych przelewów")
    if not dry:
        save_ledger(ledger, ledger_path)
    return {"polaczone": 0 if dry else len(merges), "kieszenie": 0 if dry else len(pockets),
            "kopie": 0 if dry else len(gone), "powtorzone": back, "odjete": fresh,
            "niepewne": sorted({x["gid"] for _, g in uncertain for x in g}, key=int)}


# --- copies of statement history (HOM-603) -----------------------------------------
# History before a bank's "od" came from statements (CSV, no bank ids). An import in the
# importer by hand (first link of a bank, renewed consent) downloads up to 90 days back, so
# every older payment arrives a second time. Such a copy: from the bank feed (internal reference
# = Enable Banking uid of the account), dated before "od", one split, and a statement entry on
# the same account, same side, same amount within PAIR_DAYS. Every run checks again (no state).

COPY_LOOKBACK = 120   # days before "od" that a hand import can reach (the importer asks for 90)


def feed_accounts(banks):
    """{EB uid: (Firefly account, bank, first day)} for every linked account."""
    out = {}
    for bank, d in banks.items():
        for uid, acc in d["config"]["accounts"].items():
            out[str(uid)] = (str(acc), bank, datetime.date.fromisoformat(d["od"]))
    return out


def spots(leg):
    """(account, side) pairs a leg books on: "-" money out, "+" money in."""
    if leg["typ"] == "transfer":
        return [(leg["z"], "-"), (leg["do"], "+")]
    return [(leg["konto"], "-" if leg["typ"] == "withdrawal" else "+")]


def plan_copies(legs, feeds):
    """(copies to delete, uncertain groups). A group of same account, side, amount and currency
    whose dates chain within PAIR_DAYS is deleted only when copies and statement entries pair
    one to one in date order; any other mix is uncertain and stays for a person."""
    accounts = {acc for acc, _, _ in feeds.values()}
    copies, originals = {}, {}
    for leg in legs:
        feed = feeds.get(leg["ref"])
        for acc, side in spots(leg):
            if acc not in accounts:
                continue
            key = (acc, side, leg["gr"], leg["waluta"])
            if feed and feed[0] == acc:
                if (leg["typ"] in ("withdrawal", "deposit") and leg["splity"] == 1 and not leg["url"]
                        and leg["data"] < feed[2]):
                    copies.setdefault(key, []).append(leg)
            else:
                originals.setdefault(key, []).append(leg)
    drop, uncertain = [], []
    for key, mine in copies.items():
        tagged = by_date([dict(x, _copy=True) for x in mine] + list(originals.get(key, [])))
        chains, last = [], None
        for x in tagged:
            if last is None or (x["data"] - last).days > PAIR_DAYS:
                chains.append([])
            chains[-1].append(x)
            last = x["data"]
        for chain in chains:
            c = [x for x in chain if x.get("_copy")]
            o = [x for x in chain if not x.get("_copy")]
            if not c or not o:
                continue  # no statement entry: a payment the statements missed, keep it
            if len(c) == len(o) and all(near(a, b) for a, b in zip(c, o)):
                drop.extend(c)
            else:
                uncertain.append(chain)
    clean = lambda x: {k: v for k, v in x.items() if k != "_copy"}
    return [clean(x) for x in by_date(drop)], [[clean(x) for x in g] for g in uncertain]


def drop_copies(banks, today, token, since, ff=ff_call, dry=False):
    """Delete copies of statement history. "odjete" = per bank, deleted copies created since
    `since` (not new on the tile). Details go to the log only."""
    feeds = feed_accounts(banks)
    if not feeds:
        return {"usuniete": 0, "odjete": {}, "niepewne": []}
    acc_bank = {acc: bank for acc, bank, _ in feeds.values()}
    start = min(f for _, _, f in feeds.values()) - datetime.timedelta(days=COPY_LOOKBACK)
    end = max(f for _, _, f in feeds.values()) + datetime.timedelta(days=PAIR_DAYS + 1)
    legs = fetch_legs(acc_bank, start, min(end, today + datetime.timedelta(days=1)), token, ff)
    drop, uncertain = plan_copies(legs, feeds)
    names, fresh = {}, {}
    for leg in drop:
        log(f"duplikaty: {'[próba] ' if dry else ''}usuwam kopię historii {describe(leg, names)}")
        if not dry:
            ff("DELETE", f"/transactions/{leg['gid']}", token)
            if created_since(leg, since):
                count(leg["konto"], acc_bank, fresh)
    for group in uncertain:
        log("duplikaty: NIEPEWNE: " + " · ".join(describe(x, names) for x in group))
    return {"usuniete": 0 if dry else len(drop), "odjete": fresh,
            "niepewne": sorted({x["gid"] for g in uncertain for x in g if x["ref"] in feeds}, key=int)}


# --- consents given in the importer (HOM-603) ---------------------------------------
# The owner links a bank or renews a consent in the importer; its job (sessions, account map)
# lands in JOBS_DIR. Each run saves such a job as the bank definition: a renewal (it maps an
# account a definition already has) keeps "od" and the name, a new bank gets "od" = the day
# after its last statement entry, so the hand import's older copies are dropped above.

def job_created(cfg, mtime):
    text = str(cfg.get("created_at") or "")
    try:
        return datetime.datetime.fromisoformat(text).timestamp()
    except ValueError:
        return mtime


def consent_start(d):
    """When the definition's consent was given (seconds); legacy files only know the day."""
    if d.get("zgoda_od"):
        return float(d["zgoda_od"])
    try:
        day = datetime.date.fromisoformat(d.get("zgoda_do") or "") - datetime.timedelta(days=CONSENT_DAYS)
    except ValueError:
        return 0.0
    return datetime.datetime.combine(day, datetime.time.max).timestamp()


def bank_key(name, taken):
    import unicodedata
    word = (name.split() or ["bank"])[0]
    key = re.sub(r"[^a-z0-9]", "", unicodedata.normalize("NFKD", word).encode("ascii", "ignore").decode().lower()) or "bank"
    out, n = key, 2
    while out in taken:
        out, n = f"{key}-{n}", n + 1
    return out


def first_day_for(accounts, uids, created, token, ff=ff_call):
    """Day after the last entry on these accounts that did not come from this consent's feed."""
    day = datetime.date.fromtimestamp(created)
    legs = fetch_legs(accounts, day - datetime.timedelta(days=COPY_LOOKBACK), day + datetime.timedelta(days=1), token, ff)
    other = [x["data"] for x in legs if x["ref"] not in uids]
    return (max(other) + datetime.timedelta(days=1)) if other else day - datetime.timedelta(days=CONSENT_DAYS + 1)


def adopt_new(banks, token, ff=ff_call, jobs_dir=None, base_dir=None, dry=False):
    """Save consents the owner gave in the importer. Returns [(bank, "nowy"|"odnowiony"|problem)]."""
    jobs_dir = jobs_dir or JOBS_DIR
    known = {json.dumps(s, sort_keys=True) for d in banks.values() for s in d["config"]["enable_banking_sessions"]}
    newest = {}
    for name in job_files(jobs_dir):
        path = os.path.join(jobs_dir, name)
        try:
            with open(path) as f:
                cfg = json.load(f).get("configuration") or {}
            mtime = os.path.getmtime(path)
        except (OSError, ValueError, AttributeError):
            continue
        sessions = cfg.get("enable_banking_sessions") or []
        accounts = cfg.get("accounts") or {}
        if (cfg.get("flow") != "eb" or not sessions or not isinstance(accounts, dict) or not accounts
                or not all(str(v).isdigit() and int(v) > 0 for v in accounts.values())
                or all(json.dumps(s, sort_keys=True) in known for s in sessions)):
            continue
        accs = frozenset(str(v) for v in accounts.values())
        created = job_created(cfg, mtime)
        if accs not in newest or created > newest[accs][0]:
            newest[accs] = (created, cfg)
    out = []
    taken = set(banks)
    try:
        taken |= {n[:-5] for n in os.listdir(base_dir or BASE_DIR) if n.endswith(".json")}
    except OSError:
        pass
    for accs, (created, cfg) in sorted(newest.items(), key=lambda kv: kv[1][0]):
        owners = [b for b, d in banks.items() if accs & {str(v) for v in d["config"]["accounts"].values()}]
        until = (datetime.date.fromtimestamp(created) + datetime.timedelta(days=CONSENT_DAYS)).isoformat()
        if len(owners) > 1:
            out.append((owners[0], "zgoda obejmuje konta kilku banków: " + ", ".join(owners)))
            continue
        if owners:
            bank, old = owners[0], banks[owners[0]]
            if created <= consent_start(old):
                continue  # an older job than the consent in use
            definition = dict(old, config=cfg, zgoda_do=until, zgoda_od=created)
            kind = "odnowiony"
        else:
            if not token:
                continue
            bank = bank_key(str(cfg.get("enable_banking_bank") or "bank"), taken)
            first = first_day_for(accs, {str(u) for u in cfg["accounts"]}, created, token, ff)
            definition = {"nazwa": cfg.get("enable_banking_bank") or bank, "od": first.isoformat(), "waluta": None,
                          "zgoda_do": until, "zgoda_od": created, "config": cfg}
            kind = "nowy"
            taken.add(bank)
        log(f"zgody: {'[próba] ' if dry else ''}{bank} {kind}, od {definition['od']}, zgoda do {until}")
        if not dry:
            write_definition(bank, definition, base_dir)
            banks[bank] = definition
        out.append((bank, kind))
    return out


# --- account list for the Homepage tile "Enable Banking" (HOM-538) ------------------
# Only names: the Firefly account name and the last 4 digits of its number. Bank definitions
# hold session ids; they stay here and are never mounted into hoststats.

def mask_digits(text):
    """Long digit runs (8+, spaces allowed) in a name become "…" + last 4 digits."""
    def cut(m):
        digits = re.sub(r"\D", "", m.group(0))
        return "…" + digits[-4:]
    return re.sub(r"\d[\d ]{6,}\d", lambda m: cut(m) if len(re.sub(r"\D", "", m.group(0))) >= 8 else m.group(0),
                  str(text or ""))


def account_summary(banks, token, ff=ff_call):
    """{bank: [{"konto": Firefly name, "koncowka": last 4 digits or ""}]} from the account map."""
    out = {}
    for bank, d in sorted(banks.items()):
        rows = []
        for acc in sorted({str(a) for a in d["config"]["accounts"].values() if a}, key=lambda a: (len(a), a)):
            account = {}
            if token:
                try:
                    account = ((ff("GET", f"/accounts/{acc}", token) or {}).get("data") or {}).get("attributes") or {}
                except (OSError, ValueError):
                    account = {}
            tail = ""
            for field in ("iban", "account_number"):
                digits = "".join(ch for ch in str(account.get(field) or "") if ch.isdigit())
                if len(digits) >= 4:
                    tail = digits[-4:]
                    break
            rows.append({"konto": mask_digits(account.get("name")) or f"konto Firefly #{acc}", "koncowka": tail})
        out[bank] = rows
    return out


# --- balance check (HOM-605) -----------------------------------------------------
# Once a day, after the download, the balance of every linked Firefly account is compared with
# the balance the bank reports through Enable Banking. Equal = the data is complete and has no
# duplicates, whatever the cause. The API needs a JWT signed RS256 with the application key;
# the image has no crypto library, so the key is parsed and the signature made here (PKCS#1 v1.5).

EB_API = os.environ.get("EB_API_URL", "https://api.enablebanking.com")
EB_KEY_FILE = os.environ.get("EB_KEY_FILE", "/run/secrets/eb-private.pem")
# Balance types in order of preference for the difference shown; a match with any type is OK
# (booked balances first: Firefly holds booked transactions).
BALANCE_TYPES = ("ITBD", "CLBD", "XPCD", "OPBD", "ITAV", "CLAV", "OPAV", "FWAV", "PRCD", "INFO", "OTHR")
SHA256_PREFIX = bytes.fromhex("3031300d060960864801650304020105000420")


def der_read(data, pos):
    """One DER element at pos: (tag, content bytes, next position)."""
    tag, length = data[pos], data[pos + 1]
    pos += 2
    if length & 0x80:
        n = length & 0x7F
        length = int.from_bytes(data[pos:pos + n], "big")
        pos += n
    return tag, data[pos:pos + length], pos + length


def der_items(data):
    pos, out = 0, []
    while pos < len(data):
        tag, body, pos = der_read(data, pos)
        out.append((tag, body))
    return out


def rsa_key(pem):
    """(n, d) from a PEM RSA private key, PKCS#8 ("PRIVATE KEY") or PKCS#1 ("RSA PRIVATE KEY")."""
    import base64
    lines = [l.strip() for l in pem.strip().splitlines() if l.strip() and not l.startswith("-----")]
    data = base64.b64decode("".join(lines))
    tag, body, _ = der_read(data, 0)
    items = der_items(body)
    if len(items) == 3 and items[2][0] == 0x04:   # PKCS#8: version, algorithm, OCTET STRING
        tag, body, _ = der_read(items[2][1], 0)
        items = der_items(body)
    ints = [int.from_bytes(b, "big") for t, b in items if t == 0x02]
    if len(ints) < 4:
        raise ValueError("nie rozpoznano klucza RSA")
    return ints[1], ints[3]


def rs256(message, key):
    n, d = key
    size = (n.bit_length() + 7) // 8
    import hashlib
    digest = SHA256_PREFIX + hashlib.sha256(message).digest()
    block = b"\x00\x01" + b"\xff" * (size - len(digest) - 3) + b"\x00" + digest
    return pow(int.from_bytes(block, "big"), d, n).to_bytes(size, "big")


def b64url(data):
    import base64
    return base64.urlsafe_b64encode(data).rstrip(b"=")


def eb_jwt(app_id, key, now):
    head = b64url(json.dumps({"typ": "JWT", "alg": "RS256", "kid": app_id}).encode())
    body = b64url(json.dumps({"iss": "enablebanking.com", "aud": "api.enablebanking.com",
                              "iat": int(now), "exp": int(now) + 3600}).encode())
    signing = head + b"." + body
    return (signing + b"." + b64url(rs256(signing, key))).decode()


def eb_call(path, jwt, opener=urllib.request.urlopen):
    req = urllib.request.Request(EB_API + path, headers={"Authorization": "Bearer " + jwt,
                                                         "Accept": "application/json"})
    with opener(req, timeout=60) as resp:
        return json.loads(resp.read())


def bank_balances(uid, jwt, eb=eb_call):
    """[(type, amount, currency)] reported by the bank for one Enable Banking account."""
    out = []
    for b in (eb(f"/accounts/{urllib.parse.quote(uid)}/balances", jwt) or {}).get("balances") or []:
        amount = (b.get("balance_amount") or {})
        try:
            out.append((str(b.get("balance_type") or "OTHR"), float(amount.get("amount")),
                        str(amount.get("currency") or "")))
        except (TypeError, ValueError):
            continue
    return out


def compare_balance(ff_amount, currency, reported, card=False):
    """None when the bank reports nothing usable in this currency; else (equal, difference),
    difference = Firefly minus the preferred bank balance.
    card (Firefly ccAsset): banks report the booked debt as a positive amount (PKO, 2026-11-25)
    and the available balance as limit minus debt, while Firefly holds the debt as negative. So
    only booked types count, either sign matches, and the difference is against minus the debt."""
    same = [(t, a) for t, a, c in reported if not c or not currency or c == currency]
    if card:
        same = [(t, a) for t, a in same if not t.endswith("AV")]
    if not same:
        return None
    if any(abs(ff_amount - a) < 0.005 or (card and abs(ff_amount + a) < 0.005) for _, a in same):
        return True, 0.0
    rank = {t: i for i, t in enumerate(BALANCE_TYPES)}
    _, best = min(same, key=lambda x: rank.get(x[0], len(rank)))
    return False, round(ff_amount - (-abs(best) if card else best), 2)


def check_balances(banks, token, now, only=(), app_id=None, key_file=None, ff=ff_call, eb=eb_call):
    """{bank: {"zgodne": n, "rozne": [{"konto", "koncowka", "roznica", "waluta"}], "pominiete": n}}
    or {"blad": text} when the check cannot run at all. One call per account and day."""
    app_id = os.environ.get("ENABLE_BANKING_APP_ID", "") if app_id is None else app_id
    try:
        with open(key_file or EB_KEY_FILE) as f:
            key = rsa_key(f.read())
    except OSError as exc:
        return {"blad": f"brak dostępu do klucza Enable Banking ({exc.strerror})"}
    except (ValueError, IndexError):
        return {"blad": "nie rozpoznano klucza Enable Banking"}
    if not app_id or not token:
        return {"blad": "brak ENABLE_BANKING_APP_ID albo FIREFLY_TOKEN"}
    jwt = eb_jwt(app_id, key, now)
    out = {}
    for bank, d in sorted(banks.items()):
        if only and bank not in only:
            continue
        by_acc = {}
        for uid, acc in (d["config"].get("accounts") or {}).items():
            if acc:
                by_acc.setdefault(str(acc), []).append(uid)
        res = {"zgodne": 0, "rozne": [], "pominiete": 0}
        try:
            for acc, uids in sorted(by_acc.items(), key=lambda x: (len(x[0]), x[0])):
                attrs = ((ff("GET", f"/accounts/{acc}", token, date=datetime.date.fromtimestamp(now).isoformat())
                          or {}).get("data") or {}).get("attributes") or {}
                currency = str(attrs.get("currency_code") or "")
                reported = []
                for uid in uids:
                    reported.append(bank_balances(uid, jwt, eb))
                if len(uids) > 1:  # several bank accounts on one Firefly account: sum per type
                    sums = {}
                    for rows in reported:
                        for t, a, c in rows:
                            sums.setdefault((t, c), []).append(a)
                    reported = [(t, sum(v), c) for (t, c), v in sums.items() if len(v) == len(uids)]
                else:
                    reported = reported[0]
                got = compare_balance(float(attrs.get("current_balance") or 0), currency, reported,
                                      card=attrs.get("account_role") == "ccAsset")
                if got is None:
                    res["pominiete"] += 1
                elif got[0]:
                    res["zgodne"] += 1
                else:
                    tail = ""
                    for field in ("iban", "account_number"):
                        digits = "".join(ch for ch in str(attrs.get(field) or "") if ch.isdigit())
                        if len(digits) >= 4:
                            tail = digits[-4:]
                            break
                    res["rozne"].append({"konto": mask_digits(attrs.get("name")) or f"konto Firefly #{acc}",
                                         "koncowka": tail, "roznica": got[1], "waluta": currency})
        except urllib.error.HTTPError as exc:
            res = {"blad": RATE_LIMIT if exc.code == 429 else f"HTTP {exc.code} przy saldzie"}
        except (OSError, ValueError) as exc:
            res = {"blad": f"{type(exc).__name__} przy saldzie"}
        out[bank] = res
    return out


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


def run(only=(), now=None, sync=sync_bank, merge=reconcile, accounts=account_summary, copies=drop_copies,
        consents=adopt_new, balances=check_balances):
    now = time.time() if now is None else now
    today = datetime.date.fromtimestamp(now)
    secret, token = os.environ.get("AUTO_IMPORT_SECRET", ""), os.environ.get("FIREFLY_TOKEN", "")
    state = load_state()
    old = state.get("banki") or {}
    banks, problems = load_banks()
    zgody = []
    try:
        zgody = consents(banks, token)
    except Exception as exc:  # the banks already linked still download
        log("BŁĄD zapisu zgód: " + scrub(f"{type(exc).__name__}: {exc}", [secret, token])[:200])
    for bank, what in zgody:  # "nowy", "odnowiony" or a problem (e.g. accounts of several banks)
        log(f"zgoda {bank}: {what}")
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
    konta = state.get("konta") or {}
    try:
        konta = accounts(banks, token)
    except Exception as exc:  # the tile keeps the last list
        log("BŁĄD listy kont: " + scrub(f"{type(exc).__name__}: {exc}", [secret, token])[:200])
    old_salda = state.get("salda") if isinstance(state.get("salda"), dict) else {}
    state = {"ts": state.get("ts") if only else now, "banki": result,
             "konta": {b: v for b, v in konta.items() if b in banks}}
    if zgody:
        state["zgody"] = [{"bank": b, "co": k, "ts": now} for b, k in zgody]
    if token and banks:
        try:
            dup = copies(banks, today, token, now)
            for bank, n in dup.pop("odjete", {}).items():
                if bank in result and bank in banks and (not only or bank in only):
                    result[bank]["nowe"] = max(0, result[bank].get("nowe", 0) - n)
            state["duplikaty"] = dup
        except Exception as exc:  # retried by the next run
            state["duplikaty"] = {"blad": scrub(f"{type(exc).__name__}: {exc}", [secret, token])[:200]}
            log("BŁĄD duplikatów: " + state["duplikaty"]["blad"])
        try:
            own = merge(banks, today, token, now)
            # A merged or deleted copy is not a new transaction on the tile.
            for bank, n in own.pop("odjete", {}).items():
                if bank in result and bank in banks and (not only or bank in only):
                    result[bank]["nowe"] = max(0, result[bank].get("nowe", 0) - n)
            state["przelewy"] = own
        except Exception as exc:  # the downloads are done; merging is retried by the next run
            state["przelewy"] = {"blad": scrub(f"{type(exc).__name__}: {exc}", [secret, token])[:200]}
            log("BŁĄD przelewów własnych: " + state["przelewy"]["blad"])
        # Last: copies and own transfers change the Firefly balance. Only banks downloaded now;
        # a failed download would show a difference that is only the missing day.
        fresh = tuple(b for b in banks if (result.get(b) or {}).get("wynik") == "ok" and (not only or b in only))
        salda = {b: v for b, v in old_salda.items() if b in banks and b not in fresh and b != "blad"}
        if fresh:
            try:
                got = balances(banks, token, now, only=fresh)
            except Exception as exc:  # retried by the next run
                got = {"blad": scrub(f"{type(exc).__name__}: {exc}", [secret, token])[:200]}
            if "blad" in got:
                salda["blad"] = got["blad"]
                log("BŁĄD sald: " + got["blad"])
            else:
                salda.update(got)
                bad = sorted(b for b, v in got.items() if v.get("rozne") or v.get("blad"))
                log("salda: " + (("różne od banku: " + ", ".join(bad)) if bad else "zgodne z bankiem"))
        state["salda"] = salda
    try:
        save_state(state)
    except OSError as exc:
        # Never fatal: a crash here would restart the container, and with a state older than
        # a day every restart downloads from all banks again.
        log(f"BŁĄD: nie zapisano stanu ({exc.strerror}); kafelek pokaże stare dane")
    return state


class Busy(Exception):
    """Another run (loop, --once or --przelewy) holds the lock."""


@contextlib.contextmanager
def run_lock(path=None):
    """Non-blocking exclusive file lock in the state directory (HOM-549): two runs would import
    the same days at once (duplicate check sees only saved transactions) and write the same
    eb-przelewy.json. The kernel drops the lock when the process ends."""
    path = path or os.environ.get("EB_LOCK_FILE") or os.path.join(os.path.dirname(STATE_FILE), "eb-sync.lock")
    with open(path, "a") as f:
        try:
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            raise Busy(path) from None
        yield


def safe_run(run_fn=None):
    """One run of the daily loop. Never raises: the loop must reach the next sleep."""
    try:
        with run_lock():
            (run_fn or run)()
        return True
    except Busy:
        log("pominięto przebieg: inny bieg eb_sync trwa (blokada pliku), następny o zwykłej porze")
        return False
    except Exception as exc:
        secrets = [os.environ.get("AUTO_IMPORT_SECRET", ""), os.environ.get("FIREFLY_TOKEN", "")]
        log(scrub(f"BŁĄD przebiegu: {type(exc).__name__}: {exc}", secrets))
        return False


FIREFLY_TRIES, FIREFLY_PAUSE = 90, 10  # 15 min: after a host restart Firefly starts later than this container
FIREFLY_DOWN = "Firefly nie odpowiada"


def wait_for_firefly():
    for left in range(FIREFLY_TRIES - 1, -1, -1):
        try:
            with urllib.request.urlopen(FIREFLY + "/health", timeout=10):
                return True
        except (OSError, http.client.HTTPException):  # refused, unknown host, 5xx
            if left:
                time.sleep(FIREFLY_PAUSE)
    return False


def firefly_down():
    """One error instead of one per bank. "ts" stays old, so the next start catches up again."""
    log("BŁĄD: " + FIREFLY_DOWN + ", banki pobierze następny przebieg")
    save_state(dict(load_state(), blad=FIREFLY_DOWN))


def seconds_until_next_run(now):
    nxt = now.replace(hour=RUN_AT[0], minute=RUN_AT[1], second=0, microsecond=0)
    if nxt <= now:
        nxt += datetime.timedelta(days=1)
    return (nxt - now).total_seconds()


def main(argv):
    if argv and argv[0] in ("--once", "--przelewy", "--duplikaty", "--popraw", "--zgody", "--salda"):
        try:
            with run_lock():
                return main_locked(argv)
        except Busy:
            print("inny bieg eb_sync trwa (blokada pliku); nic nie zapisano", file=sys.stderr)
            return 3
    return main_locked(argv)


def fix_groups(ops, token, ff=ff_call, dry=False, backup_dir=None):
    """One-off fixes after a check against the bank (HOM-1928): usun:GID deletes a group,
    odwroc:GID swaps source and destination of a one-split transfer. Every group is read and
    checked first, its JSON saved to kopie-<time>.json next to the state file, then changed."""
    plan = []
    for op in ops:
        kind, _, gid = op.partition(":")
        if kind not in ("usun", "odwroc") or not gid.isdigit():
            raise SystemExit(f"nieznana operacja: {op}")
        group = (ff("GET", f"/transactions/{gid}", token) or {}).get("data")
        if not group:
            raise SystemExit(f"{gid}: nie ma takiej grupy")
        splits = group["attributes"]["transactions"]
        if kind == "odwroc" and (len(splits) != 1 or splits[0]["type"] != "transfer"):
            raise SystemExit(f"{gid}: odwrócić można tylko przelew z jednym splitem")
        plan.append((kind, gid, group))
    done = [f"{kind}:{gid}" for kind, gid, _ in plan]
    if dry:
        return {"proba": done}
    path = os.path.join(backup_dir or os.path.dirname(STATE_FILE), time.strftime("kopie-%Y%m%d-%H%M%S.json"))
    with open(path, "w") as f:
        json.dump([g for _, _, g in plan], f, ensure_ascii=False, indent=1)
    for kind, gid, group in plan:
        if kind == "usun":
            ff("DELETE", f"/transactions/{gid}", token)
            continue
        s = group["attributes"]["transactions"][0]
        ff("PUT", f"/transactions/{gid}", token, body={
            "apply_rules": False, "fire_webhooks": False, "transactions": [{
                "transaction_journal_id": s["transaction_journal_id"], "type": "transfer",
                "source_id": s["destination_id"], "destination_id": s["source_id"]}]})
    return {"kopia": path, "zrobione": done}


def main_locked(argv):
    if argv and argv[0] == "--once":
        unknown = sorted(set(argv[1:]) - set(load_banks()[0]))
        if unknown:
            print("nieznany bank: " + ", ".join(unknown), file=sys.stderr)
            return 2
        state = run(only=tuple(argv[1:]))
        return 0 if all(b["wynik"] == "ok" for b in state["banki"].values()) else 1
    if argv and argv[0] == "--przelewy":
        # --przelewy [--proba] [first day]: merge own transfers since that day (default: the
        # first day of any bank); --proba only lists them.
        dry = "--proba" in argv
        days = [a for a in argv[1:] if a != "--proba"]
        banks = load_banks()[0]
        start = datetime.date.fromisoformat(days[0]) if days else min(
            datetime.date.fromisoformat(d["od"]) for d in banks.values())
        out = reconcile(banks, datetime.date.today(), os.environ.get("FIREFLY_TOKEN", ""), time.time(),
                        start=start, dry=dry)
        out.pop("odjete", None)
        print(json.dumps(out, ensure_ascii=False))
        return 0
    if argv and argv[0] == "--duplikaty":
        # --duplikaty [--proba]: delete copies of statement history now; --proba lists only
        out = drop_copies(load_banks()[0], datetime.date.today(), os.environ.get("FIREFLY_TOKEN", ""), time.time(),
                          dry="--proba" in argv)
        out.pop("odjete", None)
        print(json.dumps(out, ensure_ascii=False))
        return 0
    if argv and argv[0] == "--popraw":
        # --popraw [--proba] usun:GID|odwroc:GID ...: one-off fixes, old JSON saved first
        ops = [a for a in argv[1:] if a != "--proba"]
        if not ops:
            raise SystemExit(__doc__)
        print(json.dumps(fix_groups(ops, os.environ.get("FIREFLY_TOKEN", ""), dry="--proba" in argv), ensure_ascii=False))
        return 0
    if argv and argv[0] == "--zgody":
        # --zgody [--proba]: save consents given in the importer now; --proba lists only
        out = adopt_new(load_banks()[0], os.environ.get("FIREFLY_TOKEN", ""), dry="--proba" in argv)
        print(json.dumps(out, ensure_ascii=False))
        return 0
    if argv and argv[0] == "--salda":
        # --salda [bank ...]: compare balances now; prints, writes nothing (one bank call per account)
        out = check_balances(load_banks()[0], os.environ.get("FIREFLY_TOKEN", ""), time.time(), only=tuple(argv[1:]))
        print(json.dumps(out, ensure_ascii=False))
        return 0 if "blad" not in out else 1
    if argv and argv[0] == "--adopt":
        if len(argv) not in (4, 5):
            raise SystemExit(__doc__)
        print(adopt(*argv[1:]))
        return 0
    # After a long stop (more than a day without a run) catch up at once.
    if time.time() - (load_state().get("ts") or 0) > 86400:
        time.sleep(60)  # let the importer start
        safe_run(None if wait_for_firefly() else firefly_down)
    while True:
        time.sleep(seconds_until_next_run(datetime.datetime.now()))
        safe_run()


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
