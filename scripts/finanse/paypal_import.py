#!/usr/bin/env python3
"""Import PayPal activity reports (CSV, Polish locale) into one PLN Firefly III account (HOM-151).

Usage: paypal_import.py ACCOUNT_ID FILE... [--apply]
Token: env FIREFLY_TOKEN. Payments in another currency are booked with the PLN amount PayPal
actually took (its "Ogólne przeliczenie waluty" rows) and the original amount as foreign amount.
Transactions that already exist with the same external_id (PayPal transaction number) are updated.
"""
import csv, datetime, json, os, sys, urllib.request, urllib.error, urllib.parse
from decimal import Decimal

API = os.environ.get("FIREFLY_URL", "http://192.168.51.12:8100") + "/api/v1"
CONV = "Ogólne przeliczenie waluty"

def num(s): return Decimal(s.replace("\xa0", "").replace(" ", "").replace(",", "."))

def load(paths):
    rows = []
    for p in paths:
        with open(p, encoding="utf-8-sig") as fh: rows += list(csv.DictReader(fh))
    for r in rows:
        r["_t"] = datetime.datetime.strptime(r["Data"] + " " + r["Godzina"], "%d.%m.%Y %H:%M:%S")
    return sorted(rows, key=lambda r: r["_t"])

def build(rows, home="PLN"):
    conv = {}
    for r in rows:
        if r["Typ"] == CONV and r["Waluta"] == home:
            conv[r["Pomocniczy numer transakcji"]] = num(r["Netto"])
    out = []
    for r in rows:
        if r["Typ"] == CONV or r["Status"] != "Zakończono": continue
        amount, cur, tid = num(r["Netto"]), r["Waluta"], r["Numer transakcji"]
        t = {"id": tid, "date": r["_t"], "party": r["Nazwa"] or "(nieznany)",
             "desc": (r["Temat"] or r["Uwaga"] or r["Nazwa przedmiotu"] or r["Typ"])[:255]}
        if cur == home: t.update(amount=amount, foreign=None)
        elif tid in conv: t.update(amount=conv[tid], foreign=(abs(amount), cur))
        else: raise SystemExit(f"no conversion row for {tid} ({cur})")
        out.append(t)
    return out

def call(method, path, token, body=None):
    req = urllib.request.Request(API + path, data=json.dumps(body).encode() if body else None, method=method,
        headers={"Authorization": "Bearer " + token, "Accept": "application/json", "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=60) as resp: return resp.status, json.load(resp)
    except urllib.error.HTTPError as e: return e.code, {"error": e.read().decode()[:300]}

def main():
    account, apply = sys.argv[1], "--apply" in sys.argv
    txs = build(load([a for a in sys.argv[2:] if not a.startswith("--")]))
    print(f"transactions {len(txs)}, range {txs[0]['date']:%F}..{txs[-1]['date']:%F}, net {sum(t['amount'] for t in txs)}")
    if not apply: return
    token = os.environ["FIREFLY_TOKEN"]; made = upd = bad = 0
    for t in txs:
        b = {"date": t["date"].strftime("%Y-%m-%dT%H:%M:%S+01:00"), "amount": str(abs(t["amount"])), "currency_code": "PLN",
             "description": t["desc"], "external_id": t["id"], "tags": ["import-csv-paypal"]}
        if t["foreign"]: b.update(foreign_amount=str(t["foreign"][0]), foreign_currency_code=t["foreign"][1])
        if t["amount"] > 0: b.update(type="deposit", source_name=t["party"], destination_id=account)
        else: b.update(type="withdrawal", source_id=account, destination_name=t["party"])
        code, found = call("GET", "/search/transactions?query=" + urllib.parse.quote(f'external_id_is:"{t["id"]}"'), token)
        if code != 200:   # unknown whether the row is stored: do not guess
            bad += 1; print("ERR search", t["date"], code, str(found)[:200]); continue
        if found.get("data"):
            b.pop("type"); code, res = call("PUT", "/transactions/" + found["data"][0]["id"], token, {"transactions": [b]}); upd += code == 200
        else:
            code, res = call("POST", "/transactions", token, {"error_if_duplicate_hash": True, "transactions": [b]}); made += code == 200
        if code != 200: bad += 1; print("ERR", t["date"], code, str(res)[:200])
    print(f"created {made}, updated {upd}, errors {bad}")
    if bad: sys.exit(1)   # make a partly failed import visible to the caller

if __name__ == "__main__":
    main()
