"""Documents from mail -> Firefly III transactions (HOM-171).

`poczta-odsiew` drops receipts and bills of known senders into the Paperless consume folder
and lists them in QUEUE_FILE (file name, source, date, amount; no mail text). This service
finds each file in Paperless (read-only token) and the matching withdrawal in Firefly III,
then writes the Paperless link into the transaction's `external_url`.

Safety rules:
- only an empty `external_url` is ever written; a transaction with another link is skipped,
- only transactions without splits (a PUT on a split group deletes the splits it omits),
- no unique match -> the entry waits or lands on the list for a manual decision
  (`dokumenty.py raport`); nothing is guessed.

Rules per source (SOURCES):
- "paragon": card receipt, same amount, booked 2 days before to 5 days after the mail; several
  candidates -> the one with the source name in its text, then the single closest date.
- "naleznosc": bill with an amount due, same amount, the source name required, up to 45 days.
  Enea (HOM-217): the January forecast bills are instalments (one per due date) paid by the fixed
  monthly standing order, never by a transfer of the bill amount. A bill with a due date and no
  transaction of its amount at all takes the last prepayment (`zaliczka`) of the source 0-31 days
  before the due date (`zaliczka-raty` in the state).
- "rozliczenie": settlement of fixed prepayments (Enea), no single payment of that amount:
  the first prepayment (text pattern `zaliczka`) 0-40 days after the mail.

Standard library only. Tokens come from files and are never logged.
Usage: dokumenty.py            loop every DOKUMENTY_CO_ILE seconds
       dokumenty.py raz        one run with writes
       dokumenty.py proba      one run, print the plan, write nothing (no state either)
       dokumenty.py raport     print the entries waiting for a manual decision

The state file also carries `do_decyzji` (the manual list with links, HOM-217): poczta-odsiew reads
it read-only for the daily mail report and its full page.
"""
import datetime
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

QUEUE_FILE = os.environ.get("DOKUMENTY_KOLEJKA", "/kolejka/dokumenty.json")
STATE_FILE = os.environ.get("DOKUMENTY_STAN", "/stan/dokumenty.json")
FIREFLY = os.environ.get("DOKUMENTY_FIREFLY_URL", "http://app:8080")
FIREFLY_LINK = os.environ.get("DOKUMENTY_FIREFLY_LINK", "http://192.168.51.12:8100")
PAPERLESS = os.environ.get("DOKUMENTY_PAPERLESS_URL", "http://192.168.51.12:8000")
PAPERLESS_LINK = os.environ.get("DOKUMENTY_PAPERLESS_LINK", "http://192.168.51.12:8000")
FIREFLY_TOKEN_FILE = os.environ.get("DOKUMENTY_FIREFLY_TOKEN", "/sekrety/firefly")
PAPERLESS_TOKEN_FILE = os.environ.get("DOKUMENTY_PAPERLESS_TOKEN", "/sekrety/paperless")
EVERY = int(os.environ.get("DOKUMENTY_CO_ILE", "1800"))

SOURCES = {
    "bolt": {"nazwa": "bolt"},
    "uber": {"nazwa": "uber"},
    "enea": {"nazwa": "enea", "zaliczka": r"opłata za prąd"},
}
WINDOWS = {"paragon": (-2, 5), "naleznosc": (-2, 45), "rozliczenie": (0, 40)}
INSTALMENT_DAYS = 31     # prepayment for a bill instalment: up to this many days before the due date
# Bump when the matching rules change: entries waiting for a decision are checked once again.
RULES_VERSION = 2
MAX_LISTED = 200         # entries of the manual list kept in the state for the mail report
RECHECK_DAYS = 60        # an unmatched entry younger than this is checked again on every run
PAPERLESS_WAIT_DAYS = 2  # days after the drop before "not in Paperless" goes to the manual list
EPS = 0.005


def log(text):
    print(f"{datetime.datetime.now():%F %T} dokumenty: {text}", flush=True)


def read_token(path):
    with open(path, encoding="utf-8") as f:
        return f.read().strip()


def load_json(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def save_json(path, data):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    os.chmod(tmp, 0o644)
    os.replace(tmp, path)


def call(url, headers, method="GET", body=None, opener=urllib.request.urlopen):
    req = urllib.request.Request(url, method=method, headers=dict(headers, Accept="application/json"),
                                 data=json.dumps(body).encode() if body is not None else None)
    if body is not None:
        req.add_header("Content-Type", "application/json")
    with opener(req, timeout=120) as resp:
        raw = resp.read()
    return json.loads(raw) if raw else None


# --- queue and sources ---------------------------------------------------------------

def valid_entry(e):
    """Queue entries come from mail parsing: accept only the expected shape."""
    if not isinstance(e, dict):
        return False
    if not isinstance(e.get("plik"), str) or not re.fullmatch(r"[\w.-]{1,120}", e["plik"]):
        return False
    if e.get("zrodlo") not in SOURCES or e.get("rodzaj") not in WINDOWS:
        return False
    try:
        datetime.date.fromisoformat(e.get("data", ""))
    except (TypeError, ValueError):
        return False
    k = e.get("kwota")
    if e["rodzaj"] != "rozliczenie" and not (isinstance(k, (int, float)) and 0 < k < 1e6):
        return False
    return True


def read_queue(path=None):
    data = load_json(path or QUEUE_FILE, {})
    entries = data.get("dokumenty", []) if isinstance(data, dict) else []
    return [e for e in entries if valid_entry(e)]


# --- Firefly III ---------------------------------------------------------------------

def flatten(groups):
    """One row per withdrawal group; split groups are marked and never written."""
    rows = []
    for g in groups:
        splits = g.get("attributes", {}).get("transactions", [])
        if not splits:
            continue
        t = splits[0]
        rows.append({"id": str(g["id"]), "journal": str(t.get("transaction_journal_id")),
                     "date": t["date"][:10], "amount": round(abs(float(t["amount"])), 2),
                     "text": " ".join(str(t.get(k) or "") for k in
                                      ("description", "destination_name", "notes")).lower(),
                     "opis": (t.get("description") or "")[:60], "url": t.get("external_url") or "",
                     "split": len(splits) > 1})
    return rows


def fetch_withdrawals(start, end, token, opener=urllib.request.urlopen):
    rows, page = [], 1
    headers = {"Authorization": "Bearer " + token}
    while True:
        q = urllib.parse.urlencode({"type": "withdrawal", "start": start.isoformat(),
                                    "end": end.isoformat(), "limit": 500, "page": page})
        d = call(f"{FIREFLY}/api/v1/transactions?{q}", headers, opener=opener)
        rows += flatten(d.get("data", []))
        if page >= d.get("meta", {}).get("pagination", {}).get("total_pages", 1):
            return rows
        page += 1


def write_link(tx, url, token, opener=urllib.request.urlopen):
    body = {"apply_rules": False, "fire_webhooks": False,
            "transactions": [{"transaction_journal_id": tx["journal"], "external_url": url}]}
    call(f"{FIREFLY}/api/v1/transactions/{tx['id']}", {"Authorization": "Bearer " + token},
         method="PUT", body=body, opener=opener)


# --- Paperless -----------------------------------------------------------------------

def paperless_id(name, token, opener=urllib.request.urlopen):
    """Document id of the consumed file, or None while Paperless has not taken it yet."""
    q = urllib.parse.urlencode({"original_filename__iexact": name, "fields": "id",
                                "ordering": "id"})
    d = call(f"{PAPERLESS}/api/documents/?{q}", {"Authorization": "Token " + token}, opener=opener)
    res = d.get("results", []) if isinstance(d, dict) else []
    return res[0]["id"] if res else None


def doc_url(doc_id):
    return f"{PAPERLESS_LINK}/documents/{int(doc_id)}/details"


# --- matching ------------------------------------------------------------------------

def instalment(entry, src, txs, due):
    """Bill instalment paid by the standing order (HOM-217): the last prepayment of the source
    0..INSTALMENT_DAYS days before the due date and not before the mail. When that one is taken,
    an older one is never used instead: the entry goes to the manual list."""
    day = datetime.date.fromisoformat(entry["data"])
    start = max(day - datetime.timedelta(days=2), due - datetime.timedelta(days=INSTALMENT_DAYS))
    pool = [t for t in txs if src["nazwa"] in t["text"] and re.search(src["zaliczka"], t["text"])
            and start <= datetime.date.fromisoformat(t["date"]) <= due]
    if not pool:
        return None, "brak transakcji", []
    last = max(t["date"] for t in pool)
    pool = [t for t in pool if t["date"] == last]
    taken = [t for t in pool if t["url"]]
    pool = [t for t in pool if not t["url"]]
    if not pool:
        return None, "kandydat ma już inny odnośnik", [t["id"] for t in taken]
    if len(pool) > 1:
        return None, "kilka transakcji", [t["id"] for t in pool]
    if pool[0]["split"]:
        return None, "transakcja z podziałem", [pool[0]["id"]]
    return pool[0], "zaliczka-raty", [pool[0]["id"]]


def match(entry, txs):
    """(transaction or None, reason, candidate ids). `txs` are flattened withdrawals.
    On a match the reason is "" or the way it was found ("zaliczka-raty")."""
    src = SOURCES[entry["zrodlo"]]
    kind = entry["rodzaj"]
    day = datetime.date.fromisoformat(entry["data"])
    lo, hi = WINDOWS[kind]
    due = None
    if kind == "naleznosc" and entry.get("termin"):
        try:
            due = datetime.date.fromisoformat(entry["termin"])
            hi = min(hi, max(5, (due - day).days + 10))
        except ValueError:
            pass

    def days(t):
        return (datetime.date.fromisoformat(t["date"]) - day).days

    pool = [t for t in txs if lo <= days(t) <= hi]
    if kind == "rozliczenie":
        pool = [t for t in pool if src["nazwa"] in t["text"] and re.search(src["zaliczka"], t["text"])]
    else:
        pool = [t for t in pool if abs(t["amount"] - entry["kwota"]) < EPS]
        if kind == "naleznosc":
            pool = [t for t in pool if src["nazwa"] in t["text"]]
    taken = [t for t in pool if t["url"]]
    pool = [t for t in pool if not t["url"]]
    if not pool:
        if taken:
            return None, "kandydat ma już inny odnośnik", [t["id"] for t in taken]
        if kind == "naleznosc" and due and src.get("zaliczka"):
            return instalment(entry, src, txs, due)
        return None, "brak transakcji", []
    if kind == "rozliczenie":
        first = min(days(t) for t in pool)
        pool = [t for t in pool if days(t) == first]
    elif len(pool) > 1:
        named = [t for t in pool if src["nazwa"] in t["text"]]
        if named:
            pool = named
        if len(pool) > 1:
            closest = min(abs(days(t)) for t in pool)
            pool = [t for t in pool if abs(days(t)) == closest]
    if len(pool) > 1:
        return None, "kilka transakcji", [t["id"] for t in pool]
    if pool[0]["split"]:
        return None, "transakcja z podziałem", [pool[0]["id"]]
    return pool[0], "", [pool[0]["id"]]


# --- one run -------------------------------------------------------------------------

def due(entry, rec, today, new_rules=False):
    """Should this entry be looked at in this run? `new_rules`: the rules changed since the
    entry was last checked, so a waiting one is looked at again whatever its age."""
    if rec.get("status") == "polaczono":
        return False
    if not rec.get("status") or new_rules:
        return True
    age = (today - datetime.date.fromisoformat(entry["data"])).days
    return age <= RECHECK_DAYS or rec.get("status") == "czeka-na-paperless"


def run(today=None, dry=False, queue=None, state=None, ff_token=None, pl_token=None,
        fetch=fetch_withdrawals, find=paperless_id, write=write_link):
    today = today or datetime.date.today()
    queue = read_queue() if queue is None else queue
    state = load_json(STATE_FILE, {}) if state is None else state
    recs = state.setdefault("wpisy", {})
    new_rules = state.get("wersja_regul") != RULES_VERSION
    todo = [e for e in queue if due(e, recs.get(e["plik"], {}), today, new_rules)]
    plan = []
    if todo:
        ff_token = ff_token or read_token(FIREFLY_TOKEN_FILE)
        pl_token = pl_token or read_token(PAPERLESS_TOKEN_FILE)
        days = [datetime.date.fromisoformat(e["data"]) for e in todo]
        ends = [d + datetime.timedelta(days=46) for d in days]
        for e in todo:   # an instalment is paid up to its due date, months after the mail
            try:
                ends.append(datetime.date.fromisoformat(e.get("termin") or "") + datetime.timedelta(days=1))
            except ValueError:
                pass
        txs = fetch(min(days) - datetime.timedelta(days=3), max(ends), ff_token)
        for e in sorted(todo, key=lambda x: (x["data"], x["plik"])):
            rec = recs.setdefault(e["plik"], {})
            rec.update(zrodlo=e["zrodlo"], data=e["data"], kwota=e.get("kwota"), rodzaj=e["rodzaj"])
            if not rec.get("dokument"):
                rec["dokument"] = find(e["plik"], pl_token)
            if not rec["dokument"]:
                # "od": the first run that saw the entry (the drop may be months after the mail)
                waited = (today - datetime.date.fromisoformat(rec.setdefault("od", str(today)))).days
                late = waited > PAPERLESS_WAIT_DAYS
                rec.update(status="do-decyzji" if late else "czeka-na-paperless",
                           powod="brak w Paperless", kandydaci=[])
                continue
            url = doc_url(rec["dokument"])
            mine = [t for t in txs if t["url"] == url]
            if mine:
                rec.update(status="polaczono", tx=mine[0]["id"], powod="", kandydaci=[])
                continue
            tx, reason, cands = match(e, txs)
            if tx is None:
                rec.update(status="do-decyzji", powod=reason, kandydaci=cands)
                continue
            plan.append((e, tx, url))
            if not dry:
                write(tx, url, ff_token)
            tx["url"] = url  # this run must not give the transaction to a second document
            rec.update(status="polaczono", tx=tx["id"], powod="", kandydaci=[], polaczono=str(today))
            if reason:
                rec["sposob"] = reason
    counts = {}
    for rec in recs.values():
        counts[rec.get("status", "?")] = counts.get(rec.get("status", "?"), 0) + 1
    state.update(ts=time.time(), liczby=counts, blad=None, wersja_regul=RULES_VERSION,
                 do_decyzji=decisions(state)[:MAX_LISTED])
    return state, plan


def decisions(state):
    """Entries waiting for a manual decision, oldest first, with links (Paperless document,
    Firefly candidates). Written to the state for the mail report (HOM-217)."""
    out = []
    for name, r in sorted(state.get("wpisy", {}).items(), key=lambda kv: (kv[1].get("data", ""), kv[0])):
        if r.get("status") != "do-decyzji":
            continue
        out.append({"data": r.get("data"), "zrodlo": r.get("zrodlo"),
                    "kwota": f"{r['kwota']:.2f} zł" if r.get("kwota") else r.get("rodzaj", ""),
                    "powod": r.get("powod"), "plik": name,
                    "dokument": doc_url(r["dokument"]) if r.get("dokument") else None,
                    "kandydaci": [f"{FIREFLY_LINK}/transactions/show/{c}" for c in r.get("kandydaci", [])]})
    return out


def report(state):
    return [f"{x['data']} {x['zrodlo']} {x['kwota']}: {x['powod']} | {x['dokument'] or x['plik']} "
            f"{' '.join(x['kandydaci'])}".rstrip() for x in decisions(state)]


def safe_run():
    """One loop run. Never raises: the loop must reach the next sleep."""
    state = load_json(STATE_FILE, {})
    try:
        state, plan = run(state=state)
        for e, tx, _ in plan:
            log(f"{e['data']} {e['zrodlo']} -> transakcja {tx['id']}")
    except (OSError, ValueError, KeyError, urllib.error.URLError) as exc:
        state["blad"] = f"{type(exc).__name__}: {str(exc)[:150]}"
        log(f"błąd: {state['blad']}")
    try:
        save_json(STATE_FILE, state)
    except OSError as exc:
        log(f"zapis stanu: {exc}")


def main(argv):
    cmd = argv[1] if len(argv) > 1 else "loop"
    if cmd == "raport":
        print("\n".join(report(load_json(STATE_FILE, {}))) or "nic do decyzji")
    elif cmd == "proba":
        state, plan = run(dry=True)
        for e, tx, url in plan:
            print(f"{e['data']} {e['zrodlo']} {e.get('kwota')} -> {tx['date']} {tx['amount']} "
                  f"{tx['opis']} ({tx['id']}) {url}")
        print(json.dumps(state.get("liczby"), ensure_ascii=False))
    elif cmd == "raz":
        safe_run()
    elif cmd == "loop":
        while True:
            safe_run()
            time.sleep(EVERY)
    else:
        print(__doc__)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
