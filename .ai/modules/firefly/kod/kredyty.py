"""Loans and instalments for the page „Kredyty i pożyczki” (HOM-540, HOM-1993).

Reads Firefly III only (PAT `dokumenty-dopasowanie`, GET requests) and writes STATE_FILE
(`/opt/firefly/stan/kredyty.json`): `loans_page.py` shows it behind the Firefly login and
`summary.py` publishes counts only. The file itself never leaves CT 101.
Called by `dokumenty.py` after every run (every 30 min); `python kredyty.py` prints a dry run.

Per active liability (active and something left to pay):
- `zostalo`: the Firefly debt of the liability (account `current_debt`, else |current_balance|),
- the bill (subscription) of its newest instalment: `rata` = bill `amount_max`; with an end date
  (only instalment loans have one, HOM-147) `raty` = ceil(debt / rata) and the month of the
  last instalment; without one (mortgage) no count,
- the contract: documents on the opening-balance transaction (its `external_url` or the
  `nakladka` map, HOM-225/237); `link` = that transaction in Firefly, else the liability account.
No secrets and no account numbers beyond what the account name already shows.

HOM-565 adds per loan:
- `harmonogram`: paid instalments from the bill's `paid_dates` (same-day payments summed: the
  mortgage books capital and interest separately), each with links to its Firefly transactions,
  then the instalments still to pay (count from the debt, as `raty`; the mortgage takes the next
  ones with capital and interest from the newest PKO notice, else 12 at the last amount),
- `wyciag`: the newest Paperless document with the loan's number (name, else the account number
  in groups of four) that is not a contract, schedule or policy; Ikano's balance is read from it,
- `szczegoly`: amount and date of the opening balance, interest, Firefly notes, paying account.
The opening balance is the transaction of type "opening balance": Firefly ignores `type=` on
`accounts/<id>/transactions`, so the type is checked here (before HOM-565 it took the newest
instalment).

`link_contracts` (HOM-557) fills a missing contract: the number in the account name
("umowa 12345678") is searched in Paperless (title or OCR text); documents titled like a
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
# First word of the liability name -> bank id.
BANKS = {"ikano": "ikano", "alior": "alior", "pko": "pko", "santander": "santander", "bnp": "bnp",
         "ing": "ing", "velobank": "velobank", "erste": "erste", "revolut": "revolut", "paypal": "paypal"}
EPS = 0.005
GRACE_DAYS = 3        # an instalment counts as overdue this many days after its date (bank import lag)
PLAN_DEFAULT = 12     # future instalments shown when the loan has no end date
STATEMENT_SKIP = re.compile(r"umow|harmonogram|aneks|polis|wnios|potwierdz|regulamin|tabel|dokumenty kredytowe", re.I)
TOKEN = re.compile(r"(?<![A-Za-z0-9])[A-Za-z]{0,4}\d{6,}(?![A-Za-z0-9])")
AMT = r"\d{1,3}(?:[ \u00a0]\d{3})*,\d{2}"
PLAN_LINE = re.compile(rf"^(\d{{4}})/(\d{{2}})/(\d{{2}})\s+({AMT})\s+({AMT})\s+({AMT})\s+({AMT})", re.M)
BALANCE = re.compile(rf"pozostał\w*\s+do\s+spłaty[^\d]{{0,90}}?({AMT}|\d+,\d{{1,2}})", re.I)
AS_OF = re.compile(r"na\s+dzień\s+(\d{2})[./](\d{2})[./](\d{4})", re.I)


def bank_id(name):
    word = re.split(r"[\s–-]+", (name or "").strip().lower(), maxsplit=1)[0]
    return BANKS.get(word, "bank")


def split_name(name):
    """'Ikano – raty testowe (umowa 12345678)' -> ('Ikano', 'raty testowe', 'umowa 12345678')."""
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


def _all_groups(aid, token, opener, pages=10):
    """Every transaction of the liability, newest first (a mortgage has ~100)."""
    out = []
    for page in range(1, pages + 1):
        res = _get(f"accounts/{aid}/transactions?limit=100&page={page}", token, opener) or {}
        out += [g for g in res.get("data") or [] if (g.get("attributes") or {}).get("transactions")]
        if page >= res.get("meta", {}).get("pagination", {}).get("total_pages", 1):
            break
    return out


def _paid(bill, token, opener, today):
    start = str((bill.get("attributes") or {}).get("date") or "")[:10] or "2000-01-01"
    q = urllib.parse.urlencode({"start": start, "end": today.isoformat()})
    data = (_get(f"bills/{int(bill['id'])}?{q}", token, opener) or {}).get("data") or {}
    return (data.get("attributes") or {}).get("paid_dates") or []


def money(text):
    return round(float(re.sub(r"[ \u00a0.]", "", text).replace(",", ".")), 2)


def parse_plan(text):
    """Instalment lines of a PKO notice: date, capital, interest, instalment, debt after it.
    Lines with instalment 0 (the insurance premium dates) are skipped."""
    out = []
    for m in PLAN_LINE.finditer(text or ""):
        kap, ods, rata, po = (money(m.group(i)) for i in range(4, 8))
        if rata > 0:
            out.append({"termin": f"{m.group(1)}-{m.group(2)}-{m.group(3)}", "kwota": rata,
                        "kapital": kap, "odsetki": ods, "po": po})
    return out


def statement_label(doc):
    text = doc.get("content") or ""
    m = re.search(r"^Subject:\s*(.+)$", text, re.M)
    if m:
        return m.group(1).strip()[:120]
    for line in text.splitlines():
        if line.strip():
            return line.strip()[:120]
    return (doc.get("title") or "")[:120]


def search_terms(row, acc):
    terms = TOKEN.findall(row.get("numer") or "")
    if not terms:
        digits = re.sub(r"\D", "", (acc.get("attributes") or {}).get("account_number") or "")
        if len(digits) >= 12:
            tail = digits[-12:]
            terms.append(" ".join(tail[i:i + 4] for i in range(0, 12, 4)))
    return terms


def pick_statement(docs, skip_ids):
    """Newest document that is not the contract itself (or a schedule, policy, application)."""
    for doc in sorted(docs, key=lambda x: (str(x.get("created") or ""), x.get("id") or 0), reverse=True):
        if doc.get("id") in skip_ids or STATEMENT_SKIP.search(doc.get("title") or ""):
            continue
        return doc
    return None


def find_statement(row, acc, pl_token, opener):
    """The loan's newest statement in Paperless, or None. Read-only."""
    skip = {x["id"] for x in row.get("umowa") or []}
    for term in search_terms(row, acc):
        q = urllib.parse.urlencode({"title_content": term, "ordering": "-created", "page_size": 15,
                                    "fields": "id,title,created,content"})
        res = d.call(f"{d.PAPERLESS}/api/documents/?{q}", {"Authorization": "Token " + pl_token},
                     opener=opener) or {}
        doc = pick_statement(res.get("results") or [], skip)
        if doc is None:
            continue
        text = doc.get("content") or ""
        out = {"id": int(doc["id"]), "data": str(doc.get("created") or "")[:10], "tytul": statement_label(doc),
               "link": d.doc_url(doc["id"]), "saldo": None, "saldo_na": None, "plan": parse_plan(text)}
        m = BALANCE.search(text)
        if m:
            out["saldo"] = money(m.group(1))
            day = AS_OF.search(text)
            out["saldo_na"] = f"{day.group(3)}-{day.group(2)}-{day.group(1)}" if day else None
        return out
    return None


def details(acc, opening, source):
    """Facts Firefly has about the loan itself (the contract facts live in hoststats)."""
    a = acc.get("attributes", {})
    try:
        amount = abs(float(a.get("opening_balance") or 0)) or None
    except ValueError:
        amount = None
    if opening:
        t = opening["attributes"]["transactions"][0]
        amount = amount or abs(float(t.get("amount") or 0)) or None
    try:
        interest = float(a.get("interest")) if a.get("interest") not in (None, "") else None
    except ValueError:
        interest = None
    return {"kwota": round(amount, 2) if amount else None,
            "kwota_od": str(a.get("opening_balance_date") or "")[:10] or None,
            "oprocentowanie": interest, "notatka": (a.get("notes") or "")[:600],
            "z_konta": (source or "")[:80] or None}


def schedule(bill, paid, debt, rata, today, plan=None, link_base=None):
    """Paid instalments (bill `paid_dates`, same day summed) then the ones left to pay.
    Status: oplacona, zalegla (date + GRACE_DAYS passed), nastepna, planowana."""
    if not bill:
        return []
    link_base = link_base or d.FIREFLY_LINK
    by_day = {}
    for p in paid:
        day = str(p.get("date"))[:10]
        e = by_day.setdefault(day, {"kwota": 0.0, "tx": []})
        e["kwota"] += abs(float(p.get("amount") or 0))
        gid = str(p.get("transaction_group_id") or "")
        if gid.isdigit() and gid not in e["tx"]:
            e["tx"].append(gid)
    rows = [{"termin": day, "kwota": round(e["kwota"], 2), "status": "oplacona",
             "tx": [f"{link_base}/transactions/show/{int(g)}" for g in e["tx"]]}
            for day, e in sorted(by_day.items())]
    b = bill.get("attributes", {})
    try:
        start = datetime.date.fromisoformat(str(b.get("date"))[:10])
    except ValueError:
        return rows
    last = datetime.date.fromisoformat(rows[-1]["termin"]) if rows else add_months(start, -1, start.day)
    future = []
    if b.get("end_date") and rata:
        n = instalments(debt, rata) or 0
        for i in range(1, n + 1):
            amount = rata if i < n else round(debt - (n - 1) * rata, 2)
            future.append({"termin": add_months(last.replace(day=1), i, start.day).isoformat(),
                           "kwota": round(amount if amount > EPS else rata, 2)})
    elif plan:
        future = [dict(x) for x in plan if x["termin"] > last.isoformat()][:PLAN_DEFAULT]
    elif rows:
        future = [{"termin": add_months(last.replace(day=1), i, start.day).isoformat(), "kwota": rows[-1]["kwota"]}
                  for i in range(1, PLAN_DEFAULT + 1)]
    nxt = False
    for x in future:
        if datetime.date.fromisoformat(x["termin"]) + datetime.timedelta(days=GRACE_DAYS) < today:
            x["status"] = "zalegla"
        elif not nxt:
            x["status"], nxt = "nastepna", True
        else:
            x["status"] = "planowana"
        x["tx"] = []
    for i, x in enumerate(rows + future, 1):
        x["nr"] = i
    return rows + future


def collect(token, docs_map=None, opener=urllib.request.urlopen, pl_token=None, today=None):
    """All active loans, biggest debt last (mortgage at the end)."""
    today = today or datetime.date.today()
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
        txs = _all_groups(aid, token, opener)
        bill_id, last_paid, source = None, None, None
        opening = None
        for g in txs:
            t = g["attributes"]["transactions"][0]
            if t.get("type") == "opening balance":
                opening = g
                continue
            day = str(t.get("date"))[:10]
            if day > (last_paid or ""):
                last_paid, source = day, t.get("source_name")
            if t.get("bill_id") and bill_id is None:
                bill_id = str(t["bill_id"])
        bill = None
        if bill_id:
            if bill_id not in bills:
                bills[bill_id] = (_get(f"bills/{int(bill_id)}", token, opener) or {}).get("data")
            bill = bills[bill_id]
        flat = d.flatten([opening]) if opening else []
        row = summarize(acc, bill, last_paid, flat[0] if flat else None, docs_map)
        paid = _paid(bill, token, opener, today) if bill else []
        statement = find_statement(row, acc, pl_token, opener) if pl_token else None
        row.update(details(acc, opening, source))
        row["wyciag"] = statement
        row["harmonogram"] = schedule(bill, paid, row["zostalo"], row["rata"], today,
                                      plan=statement.get("plan") if statement else None)
        if statement:
            statement.pop("plan", None)
        rows.append(row)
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


def write(token, opener=urllib.request.urlopen, pl_token=None):
    """Collect and save; on error keep the old rows and record the error. Never raises.
    Without a Paperless token (file missing) the statements are skipped."""
    old = d.load_json(STATE_FILE, {})
    if pl_token is None:
        try:
            pl_token = d.read_token(d.PAPERLESS_TOKEN_FILE)
        except (OSError, ValueError):
            pl_token = None
    try:
        new = state(collect(token, opener=opener, pl_token=pl_token))
    except d.ERRORS as exc:
        new = dict(old, blad=f"{type(exc).__name__}: {str(exc)[:150]}", blad_ts=int(datetime.datetime.now().timestamp()))
        d.log(f"kredyty: {new['blad']}")
    try:
        d.save_json(STATE_FILE, new)
    except OSError as exc:
        d.log(f"kredyty zapis: {exc}")
    return new


if __name__ == "__main__":
    rows = collect(d.read_token(d.FIREFLY_TOKEN_FILE), pl_token=d.read_token(d.PAPERLESS_TOKEN_FILE))
    print(json.dumps(rows, ensure_ascii=False, indent=1))
    if "--umowy" in sys.argv:   # dry run of link_contracts; the loop writes
        for line in link_contracts(None, d.read_token(d.PAPERLESS_TOKEN_FILE), dry=True, rows=rows):
            print(line)
    sys.exit(0)
