#!/usr/bin/env python3
"""Import Revolut account statements (CSV "Excel", Polish locale) into Firefly III (HOM-151).

Usage: revolut_import.py MAP FILE... [--purge] [--allow-unpaired] [--apply]
MAP: JSON {"Bieżące/PLN": id, "Bieżące/EUR": id, ..., "Oszczędności/PLN": id}. Token: env FIREFLY_TOKEN.

Exchanges and moves to/from the savings pocket appear once per side; rows that share the start
timestamp and have opposite signs become one transfer (foreign amount when currencies differ).
Fees become separate withdrawals, so every account ends at the balance in the statement.
Always pass the statements of all currencies and pockets together: a transfer is stored under the id of
its outgoing row, so a file given alone would book the other side again. The script refuses to run when
an exchange or pocket row has no counterpart in the given files; --allow-unpaired books it one-sided.
--purge deletes all existing transactions of the mapped accounts first (use for a clean re-import);
when a deletion fails nothing is imported. Without --purge rows that are already stored (same
external_id) are skipped, so overlapping exports can be imported again.
"""
import collections, csv, datetime, hashlib, json, os, sys, urllib.request, urllib.error
from decimal import Decimal

API = os.environ.get("FIREFLY_URL", "http://192.168.51.12:8100") + "/api/v1"
DONE = "ZAKOŃCZONO"
INTERNAL = ("Wymiana",)
POCKET = "Aby wypłacić {to} z {from}"

def load(paths):
    """Row ids come from the row content plus a per-file counter: the same row in an overlapping
    export gets the same id, two identical rows inside one export stay two bookings."""
    rows, known = [], set()
    for p in paths:
        with open(p, encoding="utf-8-sig") as fh: data = list(csv.DictReader(fh))
        seen = collections.Counter()
        for r in data:
            if r["State"] != DONE: continue
            digest = hashlib.sha256("|".join(str(v) for v in r.values()).encode()).hexdigest()[:16]
            seen[digest] += 1
            rid = f"revh-{digest}-{seen[digest]}"
            if rid in known: continue   # overlapping files repeat rows
            known.add(rid)
            r["_amt"], r["_fee"] = Decimal(r["Kwota"]), Decimal(r["Opłata"])
            r["_acct"] = f'{r["Produkt"]}/{r["Waluta"]}'
            r["_when"] = r["Data zrealizowania"] or r["Data rozpoczęcia"]
            r["_id"] = rid
            rows.append(r)
    return rows

def build(rows):
    """Return (transfers, singles, fees). Each row is used exactly once."""
    groups = collections.defaultdict(list)
    for r in rows:
        if r["Rodzaj"] in INTERNAL or r["Opis"] == POCKET:
            groups[r["Data rozpoczęcia"]].append(r)
    transfers, used = [], set()
    for g in groups.values():
        neg = [r for r in g if r["_amt"] < 0]; pos = [r for r in g if r["_amt"] > 0]
        while neg and pos:
            n = neg.pop(0)
            # same currency: the amounts must match; other currency: any counterpart
            cand = [p for p in pos if p["_acct"] != n["_acct"] and (p["Waluta"] != n["Waluta"] or p["_amt"] == -n["_amt"])]
            if not cand: continue
            p = cand[0]; pos.remove(p)
            transfers.append((n, p)); used.update((n["_id"], p["_id"]))
    singles = [r for r in rows if r["_id"] not in used]
    fees = [r for r in rows if r["_fee"]]
    return transfers, singles, fees

def expected_balances(rows):
    bal = collections.defaultdict(Decimal)
    for r in rows: bal[r["_acct"]] += r["_amt"] - r["_fee"]
    return dict(bal)

def call(method, path, token, body=None):
    req = urllib.request.Request(API + path, data=json.dumps(body).encode() if body else None, method=method,
        headers={"Authorization": "Bearer " + token, "Accept": "application/json", "Content-Type": "application/json"})
    for attempt in range(4):
        try:
            with urllib.request.urlopen(req, timeout=120) as resp:
                raw = resp.read(); return resp.status, (json.loads(raw) if raw else {})
        except urllib.error.HTTPError as e:
            if e.code < 500 or attempt == 3: return e.code, {"error": e.read().decode()[:300]}
        except Exception as e:
            if attempt == 3: return 0, {"error": str(e)}

def stamp(r): return r["_when"].replace(" ", "T") + "+01:00"

def payloads(transfers, singles, fees, amap):
    base = {"tags": ["import-csv-revolut"]}
    for n, p in transfers:
        t = dict(base, type="transfer", date=stamp(n), amount=str(-n["_amt"]), currency_code=n["Waluta"],
                 description="Do kieszeni / z kieszeni" if n["Opis"] == POCKET else n["Opis"],
                 source_id=str(amap[n["_acct"]]), destination_id=str(amap[p["_acct"]]), external_id=n["_id"])
        if p["Waluta"] != n["Waluta"]: t.update(foreign_amount=str(p["_amt"]), foreign_currency_code=p["Waluta"])
        yield t
    for r in singles:
        t = dict(base, date=stamp(r), amount=str(abs(r["_amt"])), currency_code=r["Waluta"], description=r["Opis"][:255] or r["Rodzaj"],
                 external_id=r["_id"], notes=r["Rodzaj"])
        if r["_amt"] == 0: continue
        if r["_amt"] > 0: t.update(type="deposit", source_name=r["Opis"][:120] or r["Rodzaj"], destination_id=str(amap[r["_acct"]]))
        else: t.update(type="withdrawal", source_id=str(amap[r["_acct"]]), destination_name=r["Opis"][:120] or r["Rodzaj"])
        yield t
    for r in fees:
        t = dict(base, date=stamp(r), amount=str(abs(r["_fee"])), currency_code=r["Waluta"], description="Opłata Revolut: " + r["Opis"][:200],
                 external_id=r["_id"] + "-fee")
        if r["_fee"] > 0: t.update(type="withdrawal", source_id=str(amap[r["_acct"]]), destination_name="Revolut (opłaty)")
        else: t.update(type="deposit", source_name="Revolut (opłaty)", destination_id=str(amap[r["_acct"]]))
        yield t

def stored(amap, token):
    """Transaction group ids and external ids already on the mapped accounts. A failed read aborts:
    an empty answer would look like an empty account."""
    ids, have = set(), set()
    for a in sorted(set(amap.values())):
        page = 1
        while True:
            code, d = call("GET", f"/accounts/{a}/transactions?limit=200&page={page}", token)
            if code != 200: raise SystemExit(f"cannot read transactions of account {a}: HTTP {code} {str(d)[:200]}")
            for g in d.get("data", []):
                ids.add(g["id"]); have.update(t.get("external_id") for t in g["attributes"]["transactions"])
            if page >= d.get("meta", {}).get("pagination", {}).get("total_pages", 1): break
            page += 1
    return ids, have - {None}

def main():
    amap = json.loads(sys.argv[1]); files = [a for a in sys.argv[2:] if not a.startswith("--")]
    rows = load(files); transfers, singles, fees = build(rows)
    exp = expected_balances(rows)
    print(f"rows {len(rows)}, transfers {len(transfers)}, singles {len(singles)}, fees {len(fees)}")
    print("expected balances", {k: str(v) for k, v in sorted(exp.items())})
    alone = [r for r in singles if r["Rodzaj"] in INTERNAL or r["Opis"] == POCKET]
    if alone and "--allow-unpaired" not in sys.argv:
        r = alone[0]
        raise SystemExit(f"{len(alone)} exchange/pocket rows have no counterpart in the given files, first: {r['_when']} {r['_acct']} "
                         f"{r['_amt']}. Pass the statements of all currencies and pockets together (or --allow-unpaired to book such "
                         "rows one-sided).")
    missing = sorted(set(exp) - set(amap))
    if missing: raise SystemExit(f"no Firefly account for {missing}")
    if "--apply" not in sys.argv: return
    token = os.environ["FIREFLY_TOKEN"]
    ids, have = stored(amap, token)
    if "--purge" in sys.argv:
        failed = [i for i in sorted(ids) if call("DELETE", f"/transactions/{i}", token)[0] not in (200, 204)]
        print(f"purged {len(ids) - len(failed)} of {len(ids)} transactions", flush=True)
        if failed: raise SystemExit(f"{len(failed)} deletions failed, nothing imported: run again")
        have = set()
    elif any(str(x).startswith("rev-") for x in have):
        raise SystemExit("these accounts hold rows imported with the old file-based ids; they cannot be told apart "
                         "from the rows in the files. Use --purge for a clean re-import.")
    ok = bad = skipped = 0
    todo = sorted(payloads(transfers, singles, fees, amap), key=lambda t: t["date"])
    for n, t in enumerate(todo, 1):
        if t["external_id"] in have: skipped += 1; continue
        code, res = call("POST", "/transactions", token, {"error_if_duplicate_hash": False, "apply_rules": False, "fire_webhooks": False, "transactions": [t]})
        if code == 200: ok += 1
        else: bad += 1; print("ERR", t["date"], t["type"], t["amount"], code, str(res)[:200], flush=True)
        if n % 250 == 0: print(f"{n}/{len(todo)}", flush=True)
    print(f"created {ok}, skipped {skipped}, errors {bad}")
    for k, a in sorted(amap.items()):
        code, d = call("GET", f"/accounts/{a}", token)
        got = Decimal(d["data"]["attributes"]["current_balance"])
        print(k, "firefly", got, "statement", exp.get(k, Decimal(0)), "OK" if got == exp.get(k, Decimal(0)) else "DIFF")
    if bad: sys.exit(1)   # make a partly failed import visible to the caller

if __name__ == "__main__":
    main()
