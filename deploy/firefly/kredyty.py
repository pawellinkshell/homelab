"""Loans and instalments for the Homepage tab „Kredyty i pożyczki” (HOM-540).

Reads Firefly III only (PAT `dokumenty-dopasowanie`, GET requests) and writes STATE_FILE
(`/opt/firefly/stan/kredyty.json`), which metryki-stan mirrors to hoststats in CT 109.
Called by `dokumenty.py` after every run (every 30 min); `python kredyty.py` prints a dry run.

Per active liability (active and something left to pay):
- `zostalo`: the Firefly debt of the liability (account `current_debt`, else |current_balance|),
- the bill (subscription) of its newest instalment: `rata` = bill `amount_max`; with an end date
  (only instalment loans have one, HOM-147) `raty` = ceil(debt / rata) and the month of the
  last instalment; without one (mortgage) no count,
- the contract: documents on the opening-balance transaction (its `external_url` or the
  `nakladka` map, HOM-225/237); `link` = that transaction in Firefly, else the liability account.
No secrets and no account numbers beyond what the account name already shows.

`link_contracts` (HOM-557) fills a missing contract: the number in the account name
("umowa 51753416") is searched in Paperless (title or OCR text); documents titled like a
contract or a repayment schedule that have no `Firefly` field yet get the opening-balance
transaction there, and the next `dokumenty.py sync` adds the link, tags and groups. It writes
only that empty Paperless field, never Firefly.
"""

import datetime
import json
import math
import os
import re
import sys
import urllib.parse
import urllib.request

import dokumenty as d

STATE_FILE = os.environ.get("KREDYTY_STAN", "/stan/kredyty.json")
# First word of the liability name -> logo id in hoststats (LOGO in hoststats/dziedziny/wspolne.py).
BANKS = {"ikano": "ikano", "alior": "alior", "pko": "pko", "santander": "santander", "bnp": "bnp",
         "ing": "ing", "velobank": "velobank", "erste": "erste", "revolut": "revolut", "paypal": "paypal"}
EPS = 0.005


def bank_id(name):
    word = re.split(r"[\s–-]+", (name or "").strip().lower(), maxsplit=1)[0]
    return BANKS.get(word, "bank")


def split_name(name):
    """'Ikano – raty IKEA (umowa 51753416)' -> ('Ikano', 'raty IKEA', 'umowa 51753416')."""
    m = re.match(r"\s*(.+?)\s+[–-]\s+(.+?)\s*(?:\(([^)]*)\))?\s*$", name or "")
    if not m:
        return (name or "?").strip(), "", ""
    return m.group(1), m.group(2), (m.group(3) or "").strip()


def add_months(day, n, dom):
    y, m = divmod(day.month - 1 + n, 12)
    y, m = day.year + y, m + 1
    last = (datetime.date(y + (m == 12), m % 12 + 1, 1) - datetime.timedelta(days=1)).day
    return datetime.date(y, m, min(dom, last))


def instalments(debt, rata):
    """Instalments left: ceil(debt / rata); the last one may be a few grosze smaller."""
    if not rata or rata < EPS:
        return None
    return max(1, math.ceil(round(debt / rata, 2)))


def summarize(acc, bill, last_paid, opening, docs_map, link_base=None):
    """One tile row from Firefly data (pure; tests feed dicts)."""
    link_base = link_base or d.FIREFLY_LINK
    a = acc.get("attributes", {})
    raw = a.get("current_debt")
    debt = abs(float(raw if raw not in (None, "") else a.get("current_balance") or 0))
    bank, title, number = split_name(a.get("name"))
    row = {"id": str(acc["id"]), "bank": bank_id(a.get("name")), "bank_nazwa": bank, "nazwa": title or bank,
           "numer": number, "zostalo": round(debt, 2), "rodzaj": a.get("liability_type") or "loan",
           "rata": None, "rata_od": None, "raty": None, "koniec": None, "subskrypcja": None,
           "umowa": [], "otwarcie": None, "link": f"{link_base}/accounts/show/{int(acc['id'])}"}
    if bill:
        b = bill.get("attributes", {})
        rata = round(float(b.get("amount_max") or 0), 2)
        row["rata"] = rata or None
        row["rata_od"] = round(float(b.get("amount_min") or 0), 2) or None
        row["subskrypcja"] = f"{link_base}/bills/show/{int(bill['id'])}"
        if b.get("end_date") and row["rata"]:
            n = instalments(debt, rata)
            row["raty"] = n
            try:
                dom = datetime.date.fromisoformat(str(b.get("date"))[:10]).day
                base = datetime.date.fromisoformat(last_paid) if last_paid else datetime.date.today()
                row["koniec"] = add_months(base.replace(day=1), n, dom).strftime("%m.%Y")
            except ValueError:
                row["koniec"] = None
    if opening:
        gid = str(opening["id"])
        row["otwarcie"] = gid
        row["link"] = f"{link_base}/transactions/show/{int(gid)}"
        docs = [x for x in docs_map.get(gid, []) if isinstance(x, dict) and x.get("id")]
        did = d.doc_id_from_url(opening.get("url"))
        if did and not any(x["id"] == did for x in docs):
            docs.insert(0, {"id": did})
        row["umowa"] = [{"id": int(x["id"]), "tytul": (x.get("tytul") or "")[:120], "link": d.doc_url(x["id"])}
                        for x in docs]
    return row


def _get(path, token, opener):
    return d.call(f"{d.FIREFLY}/api/v1/{path}", {"Authorization": "Bearer " + token}, opener=opener)


def _groups(path, token, opener):
    data = (_get(path, token, opener) or {}).get("data") or []
    return [g for g in data if (g.get("attributes") or {}).get("transactions")]


def collect(token, docs_map=None, opener=urllib.request.urlopen):
    """All active loans, biggest debt last (mortgage at the end)."""
    docs_map = d.load_json(d.MAP_FILE, {}) if docs_map is None else docs_map
    accounts, page = [], 1
    while True:
        q = urllib.parse.urlencode({"type": "liabilities", "limit": 100, "page": page})
        res = _get(f"accounts?{q}", token, opener) or {}
        accounts += res.get("data") or []
        if page >= res.get("meta", {}).get("pagination", {}).get("total_pages", 1):
            break
        page += 1
    rows, bills = [], {}
    for acc in accounts:
        a = acc.get("attributes", {})
        raw = a.get("current_debt")
        debt = abs(float(raw if raw not in (None, "") else a.get("current_balance") or 0))
        if not a.get("active") or debt < EPS:
            continue
        aid = int(acc["id"])
        paid = _groups(f"accounts/{aid}/transactions?type=withdrawal&limit=20", token, opener)
        bill_id, last_paid = None, None
        for g in paid:
            t = g["attributes"]["transactions"][0]
            last_paid = max(last_paid or "", str(t.get("date"))[:10])
            if t.get("bill_id") and bill_id is None:
                bill_id = str(t["bill_id"])
        if bill_id and bill_id not in bills:
            bills[bill_id] = (_get(f"bills/{int(bill_id)}", token, opener) or {}).get("data")
        opening = d.flatten(_groups(f"accounts/{aid}/transactions?type=opening_balance&limit=5", token, opener))
        rows.append(summarize(acc, bills.get(bill_id), last_paid, opening[0] if opening else None, docs_map))
    rows.sort(key=lambda r: (r["rodzaj"] == "mortgage", r["bank_nazwa"], r["nazwa"], r["numer"]))
    return rows


CONTRACT_TITLE = re.compile(r"umow|harmonogram|aneks", re.I)
NUMBER = re.compile(r"(?<!\d)\d{6,}(?!\d)")


def contract_docs(docs, field):
    """Ids of the documents that are this loan's contract: the title looks like one and the
    `Firefly` field is still empty (a set field is the owner's or another link: never moved)."""
    return sorted(did for did, doc in docs.items()
                  if CONTRACT_TITLE.search(doc.get("title") or "") and doc.get("user_can_change")
                  and not d.field_value(doc, field))


def link_contracts(ff_token, pl_token, dry=False, rows=None, opener=urllib.request.urlopen):
    """Plan lines; writes the Paperless field unless dry. Loans that already show a contract,
    or have no opening-balance transaction or number, are left alone."""
    field = d.paperless_names(pl_token, opener=opener)[0]
    if field is None:
        return []
    rows = collect(ff_token, opener=opener) if rows is None else rows
    plan = []
    for row in rows:
        numbers = NUMBER.findall(row.get("numer") or "")
        if row.get("umowa") or not row.get("otwarcie") or not numbers:
            continue
        for number in numbers:
            q = urllib.parse.urlencode({"title_content": number, "page_size": 25, "fields": d.DOC_FIELDS})
            res = d.call(f"{d.PAPERLESS}/api/documents/?{q}", {"Authorization": "Token " + pl_token},
                         opener=opener) or {}
            docs = {doc["id"]: doc for doc in res.get("results", [])}
            ids = contract_docs(docs, field)
            # A number only in the text may be another loan's; a title hit is the safer link.
            ids = [i for i in ids if number in (docs[i].get("title") or "")] or ids
            if not ids:
                continue
            url = d.tx_url(row["otwarcie"])
            plan.append(f"paperless {ids}: {d.PAPERLESS_FIELD} = {url} (umowa {number})")
            if not dry:
                d.paperless_edit(ids, "modify_custom_fields",
                                 {"add_custom_fields": {str(field): url}, "remove_custom_fields": []},
                                 pl_token, opener=opener)
            break
    return plan


def state(rows, now=None):
    now = datetime.datetime.now() if now is None else now
    return {"ts": int(now.timestamp()), "kredyty": rows, "blad": None}


def write(token, opener=urllib.request.urlopen):
    """Collect and save; on error keep the old rows and record the error. Never raises."""
    old = d.load_json(STATE_FILE, {})
    try:
        new = state(collect(token, opener=opener))
    except d.ERRORS as exc:
        new = dict(old, blad=f"{type(exc).__name__}: {str(exc)[:150]}", blad_ts=int(datetime.datetime.now().timestamp()))
        d.log(f"kredyty: {new['blad']}")
    try:
        d.save_json(STATE_FILE, new)
    except OSError as exc:
        d.log(f"kredyty zapis: {exc}")
    return new


if __name__ == "__main__":
    rows = collect(d.read_token(d.FIREFLY_TOKEN_FILE))
    print(json.dumps(rows, ensure_ascii=False, indent=1))
    if "--umowy" in sys.argv:   # dry run of link_contracts; the loop writes
        for line in link_contracts(None, d.read_token(d.PAPERLESS_TOKEN_FILE), dry=True, rows=rows):
            print(line)
    sys.exit(0)
