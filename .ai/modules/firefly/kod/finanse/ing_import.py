#!/usr/bin/env python3
"""Import an ING Bank Śląski CSV statement into Firefly III through the API (HOM-151).

Usage: ing_import.py FILE ACCOUNT_ID [--apply] [--skip-date YYYY-MM-DD] [--opening AMOUNT]
Token: env FIREFLY_TOKEN. Without --apply it only prints a summary.
--opening: balance before the first row (0 for an export that starts when the account was opened);
then a difference on the first row is booked as a correction too. Rows and corrections that are
already stored are reported as duplicates, so overlapping exports can be imported again.
"""
import csv, io, json, os, re, sys, urllib.request, urllib.error
from decimal import Decimal

API = os.environ.get("FIREFLY_URL", "http://192.168.51.12:8100") + "/api/v1"

def clean(s): return re.sub(r"\s+", " ", s.replace("\xa0", " ")).strip(" '")

def rows(path):
    with open(path, encoding="cp1250") as fh: text = fh.read()
    lines = text.splitlines()
    start = next(i for i, l in enumerate(lines) if l.startswith('"Data transakcji"'))
    for r in csv.reader(io.StringIO("\n".join(lines[start + 1:])), delimiter=";", quotechar='"'):
        if len(r) < 15 or not re.match(r"\d{4}-\d\d-\d\d$", r[0]): continue
        if not r[8]: continue  # card holds without a booked amount
        yield {"date": r[0], "party": clean(r[2]), "title": clean(r[3]), "acct": clean(r[4]),
               "bank": clean(r[5]), "kind": clean(r[6]), "id": clean(r[7]),
               "amount": Decimal(r[8].replace(" ", "").replace(",", ".")), "cur": r[9],
               "balance": Decimal(r[14].replace(" ", "").replace(",", ".")) if r[14] else None}

def party_name(r, owner):
    if r.get("gap"): return r["party"]
    if owner and all(w in r["party"].upper() for w in owner): return f"Własny rachunek – {r['bank']}"
    return r["party"][:120] or r["bank"] or "(nieznany)"

def post(tx, token):
    req = urllib.request.Request(API + "/transactions", data=json.dumps(tx).encode(), method="POST",
        headers={"Authorization": "Bearer " + token, "Accept": "application/json", "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=60) as resp: return resp.status, ""
    except urllib.error.HTTPError as e: return e.code, e.read().decode()[:300]

def balance_gaps(data, opening=None):
    """The statement omits some bookings (loan payout, instalments): rebuild them from the balance
    column. `data` is in chronological order; returns one correction row per gap.
    Without `opening` the first row with a balance only sets the starting point, so an export that
    starts in the middle of the history (e.g. a later, overlapping one) adds no correction for it."""
    prev = opening; gaps = []
    for r in data:
        if r["balance"] is None:
            if prev is not None: prev += r["amount"]
            continue
        gap = r["balance"] - (prev + r["amount"]) if prev is not None else 0
        if gap: gaps.append({"date": r["date"], "party": "ING – kredyt hipoteczny (operacje poza wyciągiem)", "title": "ING: operacja niewidoczna w wyciągu (korekta do salda z wyciągu)",
                             "acct": "", "bank": "ING", "kind": "KOREKTA SALDA", "id": "ing-gap-" + r["id"], "amount": gap, "cur": r["cur"], "balance": None, "gap": True})
        prev = r["balance"]
    return gaps

def main():
    path, account = sys.argv[1], sys.argv[2]
    apply = "--apply" in sys.argv
    skip = sys.argv[sys.argv.index("--skip-date") + 1] if "--skip-date" in sys.argv else None
    owner = [w.upper() for w in os.environ.get("OWNER_WORDS", "").split()]
    data = list(rows(path))[::-1]  # file is newest first
    todo = [r for r in data if r["date"] != skip]
    print(f"rows {len(data)}, to import {len(todo)}, range {data[0]['date']}..{data[-1]['date']}, "
          f"credits {sum(1 for r in todo if r['amount']>0)}, debits {sum(1 for r in todo if r['amount']<0)}, "
          f"net {sum(r['amount'] for r in todo)}, last balance {[r['balance'] for r in data if r['balance'] is not None][-1]}")
    opening = Decimal(sys.argv[sys.argv.index("--opening") + 1]) if "--opening" in sys.argv else None
    gaps = balance_gaps(data, opening)
    print(f"balance gaps {len(gaps)}, sum {sum(g['amount'] for g in gaps)}, first {gaps[0]['date'] if gaps else None}, last {gaps[-1]['date'] if gaps else None}")
    todo = sorted(todo + gaps, key=lambda r: r["date"])
    if not apply: return
    token = os.environ["FIREFLY_TOKEN"]; ok = dup = bad = 0
    for r in todo:
        t = {"date": r["date"] + "T12:00:00+01:00", "amount": str(abs(r["amount"])), "currency_code": r["cur"],
             "description": (r["title"] or r["kind"] or "(bez tytułu)")[:255], "external_id": r["id"],
             "tags": ["import-csv-ing"] + (["korekta-salda"] if r.get("gap") else []), "notes": f"{r['kind']} · {r['bank']} · {r['acct']}".strip(" ·")}
        if r["amount"] > 0: t.update(type="deposit", source_name=party_name(r, owner), destination_id=account)
        else: t.update(type="withdrawal", source_id=account, destination_name=party_name(r, owner))
        code, body = post({"error_if_duplicate_hash": True, "apply_rules": True, "transactions": [t]}, token)
        if code == 200: ok += 1
        elif "uplicate" in body or "duplikat" in body.lower(): dup += 1
        else: bad += 1; print("ERR", r["date"], code, body[:160])
    print(f"created {ok}, duplicates {dup}, errors {bad}")
    if bad: sys.exit(1)   # make a partly failed import visible to the caller

if __name__ == "__main__":
    main()
