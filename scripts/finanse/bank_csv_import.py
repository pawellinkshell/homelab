#!/usr/bin/env python3
"""Import bank history exports into Firefly III (HOM-151).

Usage: bank_csv_import.py CONFIG FILE... [--apply]      (without --apply: counts only, nothing is written)
CONFIG: JSON {"account": id, "format": "alior" | "erste" | "pko" | "pkocc", "tag": "...",
              "transfer": {"<26 digits>": id}, "match": {"<26 digits>": id}, "existing": {"<26 digits>": id},
              "own": {"<26 digits>": "label"},
              "topup": {"pattern": "regex", "account": id, "match_prefix": "text", "label": "..."},
              "inbound": {"pattern": "regex", "accounts": [id, ...], "source_pattern": "regex", "label": "..."},
              "final_balance": "123.45"}
  format:   alior, erste, pko = CSV exports; pkocc = PKO credit card statements (PDF converted to text).
  transfer: own accounts without imported history -> plain transfers.
  match:    own accounts whose history is already imported -> the existing deposit/withdrawal there
            (same amount, date within 4 days) is replaced by one transfer; no match -> booked against
            "Własny rachunek – niedopasowane" so verified balances stay untouched.
  existing: own accounts whose import already created the transfer: the row is skipped when a transfer
            with the same amount within 4 days exists.
  own:      own accounts that are not in Firefly III -> booked against "Własny rachunek – <label>".
  topup:    outgoing card payments whose details match `pattern` are matched like `match` against
            deposits on `account` (card top-ups); `match_prefix` is a literal text the candidate's
            description must start with.
  inbound:  incoming payments whose details match `pattern` come from one of `accounts`, not named in
            the statement; matched against withdrawals there (`source_pattern` narrows the candidates).
  final_balance: the opening balance is set so that the account ends at this value (statements that
            start after the account was opened).
A matched booking on the other account is deleted only after the transfer that replaces it is stored.
Token: env FIREFLY_TOKEN. Rows already imported (same external_id) are skipped, so overlapping
exports can be imported again.
"""
import collections, csv, datetime, hashlib, io, json, os, re, sys, urllib.request, urllib.error
from decimal import Decimal

API = os.environ.get("FIREFLY_URL", "http://192.168.51.12:8100") + "/api/v1"
WINDOW = datetime.timedelta(days=4)

def read(p, enc, errors="strict"):
    with open(p, encoding=enc, errors=errors) as fh: return fh.read()
def num(s): return Decimal(s.replace("\xa0", "").replace(" ", "").replace(",", "."))
def acct(s): return re.sub(r"\D", "", s)
def clean(s): return re.sub(r"\s+", " ", s).strip()
def merchant(s): return clean(re.sub(r"[\d*#]+[\d*#/.\-]*", " ", re.sub(r"^CRV\*", "", s)))[:120] or "(nieznany)"

def row(prefix, seen, raw, date, amt, cur, op, sender, recipient, details, other):
    key = hashlib.sha1("|".join(raw).encode()).hexdigest()[:14]
    seen[key] += 1
    return {"id": f"{prefix}-{key}-{seen[key]}", "date": date, "amount": amt, "cur": cur, "op": op, "sender": clean(sender),
            "recipient": clean(recipient), "details": clean(details), "other": acct(other)}

def load_alior(p, seen):
    lines = read(p, "utf-8-sig").splitlines()
    start = next(i for i, l in enumerate(lines) if l.startswith("Data transakcji;"))
    for r in csv.DictReader(io.StringIO("\n".join(lines[start:])), delimiter=";"):
        amt = num(r["Kwota w walucie rachunku"])
        yield row("alior", seen, list(r.values()), datetime.datetime.strptime(r["Data transakcji"], "%d-%m-%Y").date(), amt, r["Waluta rachunku"],
                  (num(r["Kwota operacji"]), r["Waluta operacji"]), r["Nazwa nadawcy"], r["Nazwa odbiorcy"], r["Szczegóły transakcji"],
                  r["Numer rachunku odbiorcy"] if amt < 0 else r["Numer rachunku nadawcy"])

def load_erste(p, seen):
    """Line 1: export date, first day, account, holder, currency, opening balance, closing balance, count."""
    lines = read(p, "utf-8-sig").splitlines()
    cur = next(csv.reader([lines[0]]))[4]
    for r in csv.reader(io.StringIO("\n".join(lines[1:]))):
        if len(r) < 7: continue
        amt = num(r[5])
        yield row("erste", seen, r[:7], datetime.datetime.strptime(r[1], "%d-%m-%Y").date(), amt, cur, (amt, cur),
                  r[3] if amt > 0 else "", r[3] if amt < 0 else "", r[2], r[4])

def load_pko(p, seen):
    """iPKO "Zestawienie operacji": date, value date, type, amount, currency, balance, free-text fields."""
    rows = list(csv.reader(io.StringIO(read(p, "cp1250"))))
    for r in rows[1:]:
        if len(r) < 7 or not re.match(r"\d{4}-\d\d-\d\d$", r[0]): continue
        amt = num(r[3]); f = {}; free = []
        for x in r[6:]:
            m = re.match(r"(Rachunek nadawcy|Rachunek odbiorcy|Nazwa nadawcy|Nazwa odbiorcy|Tytuł|Lokalizacja|Adres nadawcy|Adres odbiorcy)\s*:\s*(.*)", x)
            if m: f[m.group(1)] = m.group(2)
            elif x.strip(): free.append(x.strip())
        other = f.get("Rachunek odbiorcy" if amt < 0 else "Rachunek nadawcy", "")
        if not other and free and re.fullmatch(r"[\d ]{26,32}", free[0]): other = free[0]
        details = f.get("Tytuł") or " ".join(free) or r[2]
        card = "Lokalizacja" in f
        if card: details = clean(f["Lokalizacja"].split("Miasto:")[0].replace("Adres:", "")) or details
        who = "" if card else r[2]   # card rows: merchant from the location; other rows without a name: the operation type
        yield row("pko", seen, r, datetime.date.fromisoformat(r[0]), amt, r[4], (amt, r[4]),
                  f.get("Nazwa nadawcy", "") or who, f.get("Nazwa odbiorcy", "") or who, details if card else f"{r[2]}: {details}", other)

CC_ROW = re.compile(r"^\s*(\d\d\.\d\d\.\d{4})\s+(\d\d\.\d\d\.\d{4})\s+(.+?)\s+([A-Z]{3})\s+(?:(-?[\d ]+,\d\d)\s+)?(-?[\d ]+,\d\d)\s*$")
CC_SUM = re.compile(r"^\s*(-?[\d ]+,\d\d)\s+\+\s*(-?[\d ]+,\d\d)\s+-\s*(-?[\d ]+,\d\d)\s+\+\s*(-?[\d ]+,\d\d)\s+=\s*(-?[\d ]+,\d\d)")

def load_pkocc(p, seen):
    """PKO credit card statement converted with `pdftotext -layout`. Charges are positive there;
    here a charge is an outflow of the card account. Interest is only in the summary line."""
    text = read(p, "utf-8", "replace")
    end = re.search(r"Ostatni dzień cyklu rozliczeniowego:\s*(\d\d\.\d\d\.\d{4})", text)
    total = Decimal(0); summary = None
    for line in text.splitlines():
        m = CC_ROW.match(line)
        if m:
            booked = num(m.group(6)); total += booked
            desc = re.sub(r"\s+[A-Z]{3}$", "", re.sub(r"\s+CRV\*\s+[A-Z]{3}$", "", clean(m.group(3))))
            orig = (num(m.group(5)), m.group(4)) if m.group(5) and m.group(4) != "PLN" else (-booked, "PLN")
            yield row("pkocc", seen, [os.path.basename(p), line.strip()], datetime.datetime.strptime(m.group(1), "%d.%m.%Y").date(),
                      -booked, "PLN", orig, "", "", desc, "")
        m = CC_SUM.match(line)
        if m: summary = [num(x) for x in m.groups()]
    if not summary or not end: raise SystemExit(f"{p}: no summary line or cycle end date")
    opening, _, _, interest, closing = summary
    if opening + total + interest != closing: raise SystemExit(f"{p}: rows do not add up to the statement total")
    if interest:
        yield row("pkocc", seen, [os.path.basename(p), "interest"], datetime.datetime.strptime(end.group(1), "%d.%m.%Y").date(),
                  -interest, "PLN", (-interest, "PLN"), "", "PKO BP – odsetki karty kredytowej", "Odsetki od zadłużenia karty kredytowej", "")

def load(paths, fmt):
    rows = []
    for p in paths:
        # One counter per file: the same row in two overlapping exports gets the same id and is kept once,
        # while two identical rows inside one export stay two bookings.
        rows += list({"alior": load_alior, "erste": load_erste, "pko": load_pko, "pkocc": load_pkocc}[fmt](p, collections.Counter()))
    uniq = {}
    for r in rows: uniq.setdefault(r["id"], r)   # overlapping files repeat rows
    return sorted(uniq.values(), key=lambda r: r["date"])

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

def account_txs(a, token):
    page = 1
    while True:
        code, d = call("GET", f"/accounts/{a}/transactions?limit=200&page={page}", token)
        if code != 200:   # an empty answer would look like "nothing imported yet" and duplicate everything
            sys.exit(f"cannot read transactions of account {a}: HTTP {code} {str(d)[:200]}")
        for g in d.get("data", []):
            for t in g["attributes"]["transactions"]:
                yield g["id"], t
        if page >= d.get("meta", {}).get("pagination", {}).get("total_pages", 1): break
        page += 1

class Matcher:
    """Existing single-sided bookings on other own accounts, indexed by (type, amount)."""
    def __init__(self, accounts, token):
        self.idx = collections.defaultdict(list)
        for a in accounts:
            for gid, t in account_txs(a, token):
                if t["type"] not in ("deposit", "withdrawal"): continue
                own = t["destination_id"] if t["type"] == "deposit" else t["source_id"]
                if str(own) != str(a): continue
                d = datetime.date.fromisoformat(t["date"][:10])
                text = f'{t.get("description", "")} | {t.get("destination_name", "")} | {t.get("source_name", "")}'
                self.idx[(str(a), t["type"], Decimal(t["amount"]).quantize(Decimal("0.01")))].append([d, gid, text])
    def take(self, a, kind, amount, date, prefix=None, pattern=None):
        cands = [c for c in self.idx.get((str(a), kind, amount), []) if abs(c[0] - date) <= WINDOW and (not prefix or c[2].startswith(prefix))
                 and (not pattern or re.search(pattern, c[2]))]
        if not cands: return None
        best = min(cands, key=lambda c: abs(c[0] - date)); self.idx[(str(a), kind, amount)].remove(best)
        return best[1]

def main():
    cfg = json.loads(sys.argv[1]); apply = "--apply" in sys.argv
    rows = load([a for a in sys.argv[2:] if not a.startswith("--")], cfg.get("format", "alior")); tag = cfg.get("tag", "import-csv-" + cfg.get("format", "alior"))
    me = str(cfg["account"]); topup = cfg.get("topup"); inbound = cfg.get("inbound")
    print(f"rows {len(rows)}, range {rows[0]['date']}..{rows[-1]['date']}, sum {sum(r['amount'] for r in rows)}", flush=True)
    kinds = collections.Counter()
    for r in rows:
        r["kind"] = ("inbound" if inbound and r["amount"] > 0 and re.search(inbound["pattern"], r["details"]) else "existing" if r["other"] in cfg.get("existing", {}) else "transfer" if r["other"] in cfg.get("transfer", {}) else "match" if r["other"] in cfg.get("match", {})
                     else "own" if r["other"] in cfg.get("own", {}) else "topup" if topup and not r["other"] and re.search(topup["pattern"], r["details"], re.I) and r["amount"] < 0
                     else "plain")
        kinds[r["kind"]] += 1
    print("kinds", dict(kinds), flush=True)
    if not apply: return
    token = os.environ["FIREFLY_TOKEN"]
    have, xfers = set(), collections.defaultdict(list)
    for gid, t in account_txs(me, token):
        have.add(t.get("external_id"))
        if t["type"] == "transfer":
            out_ = str(t["source_id"]) == me
            xfers[(str(t["destination_id"] if out_ else t["source_id"]), out_, Decimal(t["amount"]).quantize(Decimal("0.01")))].append(datetime.date.fromisoformat(t["date"][:10]))
    m = Matcher(set(cfg.get("match", {}).values()) | ({topup["account"]} if topup else set()) | set(inbound["accounts"] if inbound else []), token)
    ok = bad = skipped = matched = unmatched = already = 0
    for n, r in enumerate(rows, 1):
        if n % 250 == 0: print(f"{n}/{len(rows)}", flush=True)
        if r["id"] in have: skipped += 1; continue
        amt = abs(r["amount"]); out = r["amount"] < 0
        if r["kind"] == "existing":
            key = (str(cfg["existing"][r["other"]]), out, amt.quantize(Decimal("0.01")))
            near = [d for d in xfers.get(key, []) if abs(d - r["date"]) <= WINDOW]
            if near:
                xfers[key].remove(min(near, key=lambda d: abs(d - r["date"]))); already += 1; continue
        t = {"date": r["date"].isoformat() + "T12:00:00+01:00", "amount": str(amt), "currency_code": r["cur"],
             "description": (r["details"] or (r["recipient"] if out else r["sender"]) or "(bez opisu)")[:255], "external_id": r["id"], "tags": [tag]}
        if r["op"][1] != r["cur"]: t.update(foreign_amount=str(abs(r["op"][0])), foreign_currency_code=r["op"][1])
        other_id = drop = None   # drop: matched booking on the other account, deleted after the transfer is stored
        if r["kind"] == "inbound":
            # A payment into this account from one of the owner's accounts, source not named in the statement.
            hit = None
            for a in inbound["accounts"]:
                key = (str(a), False, amt.quantize(Decimal("0.01")))
                near = [d for d in xfers.get(key, []) if abs(d - r["date"]) <= WINDOW]
                if near: xfers[key].remove(min(near, key=lambda d: abs(d - r["date"]))); hit = a; break
            if hit is not None: already += 1; continue
            for a in inbound["accounts"]:
                gid = m.take(a, "withdrawal", amt.quantize(Decimal("0.01")), r["date"], pattern=inbound.get("source_pattern"))
                if gid: other_id, drop = a, gid; break
            if other_id is None: unmatched += 1
        elif r["kind"] == "transfer": other_id = cfg["transfer"][r["other"]]
        elif r["kind"] == "existing": other_id = cfg["existing"][r["other"]]
        elif r["kind"] in ("match", "topup"):
            target = cfg["match"][r["other"]] if r["kind"] == "match" else topup["account"]
            gid = m.take(target, "deposit" if out else "withdrawal", amt.quantize(Decimal("0.01")), r["date"], topup.get("match_prefix") if r["kind"] == "topup" else None)
            if gid: other_id, drop = target, gid
            if other_id is None: unmatched += 1
        if other_id is not None:
            t.update(type="transfer", source_id=me if out else str(other_id), destination_id=str(other_id) if out else me)
        else:
            if r["kind"] == "own": name = "Własny rachunek – " + cfg["own"][r["other"]]
            elif r["kind"] == "match": name = "Własny rachunek – niedopasowane"
            elif r["kind"] == "topup": name = topup.get("label", "Doładowanie") + " (niedopasowane)"
            elif r["kind"] == "inbound": name = inbound.get("label", "Własny rachunek") + " (źródło nieustalone)"
            else: name = ((r["recipient"] if out else r["sender"]) or merchant(r["details"]))[:120]
            if out: t.update(type="withdrawal", source_id=me, destination_name=name)
            else: t.update(type="deposit", source_name=name, destination_id=me)
        code, res = call("POST", "/transactions", token, {"error_if_duplicate_hash": False, "apply_rules": False, "fire_webhooks": False, "transactions": [t]})
        if code != 200:
            bad += 1; print("ERR", r["date"], t["type"], amt, code, str(res)[:200], flush=True); continue
        ok += 1
        if drop:
            code, res = call("DELETE", f"/transactions/{drop}", token)
            if code in (200, 204): matched += 1
            else: bad += 1; print("ERR delete of replaced booking", drop, r["date"], amt, code, str(res)[:200], flush=True)
    print(f"created {ok}, skipped {skipped}, errors {bad}, matched {matched}, unmatched {unmatched}, already transfers {already}", flush=True)
    if "final_balance" in cfg:
        code, d = call("GET", f"/accounts/{me}", token)
        if code == 200:
            a = d["data"]["attributes"]
            opening = Decimal(a.get("opening_balance") or 0) + Decimal(cfg["final_balance"]) - Decimal(a["current_balance"])
            code, d = call("PUT", f"/accounts/{me}", token, {"opening_balance": str(opening), "opening_balance_date": (rows[0]["date"] - datetime.timedelta(days=1)).isoformat()})
        if code == 200: print("opening balance set to", opening, flush=True)
        else: bad += 1; print("ERR opening balance not set", code, str(d)[:200], flush=True)
    for a in sorted({me} | {str(x) for x in cfg.get("match", {}).values()} | ({str(topup["account"])} if topup else set()) | {str(x) for x in cfg.get("transfer", {}).values()} | {str(x) for x in cfg.get("existing", {}).values()} | {str(x) for x in (inbound["accounts"] if inbound else [])}):
        code, d = call("GET", f"/accounts/{a}", token)
        if code != 200: bad += 1; print("ERR balance of account", a, code, str(d)[:200], flush=True); continue
        print("balance", d["data"]["attributes"]["name"], d["data"]["attributes"]["current_balance"], flush=True)
    if bad: sys.exit(1)   # make a partly failed import visible to the caller

if __name__ == "__main__":
    main()
