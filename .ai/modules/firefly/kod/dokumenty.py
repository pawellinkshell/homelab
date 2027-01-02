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

After matching, every run also syncs all transactions whose `external_url` points at a Paperless
document (also links the owner pasted by hand; HOM-225):
- Firefly III: the transaction gets tag `paperless` (filter `tag_is:paperless`); splits are skipped,
- Paperless: the document gets custom field `Firefly` (link to the transaction, only while empty)
  and tag `firefly`, through bulk_edit (never replaces other fields),
- MAP_FILE: transaction id -> its documents for the page script of the `nakladka` proxy
  (column „Dokument” and the box on the transaction page).
Several documents per transaction (HOM-237): the Paperless field `Firefly` is the group key. A document
whose field the owner set by hand (scan, mail, PDF; LAN or Tailscale link) joins the transaction:
- the transaction gets `external_url` = its oldest document (only while empty, not splits) and the tag,
- documents of one transaction link each other in the Paperless document-link field
  `Ta sama transakcja` (Paperless keeps those links symmetric); values are only added,
- a manual-list entry whose document has the field becomes linked.
Paperless writes skip documents this account may not change (owned by another account).
Nothing is removed when a link disappears.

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
Receipt scans (HOM-331): the Paperless terminy container reads photographed receipts and lists
them in SCAN_FILE (source "skan", key `paragon-<receipt key>`, purchase date, total, the shop word
as name, cash or not). Rules of "paragon"; a foreign receipt (`paragon-waluta`, HOM-2094) is compared
only with amounts in its own currency, so a payment the bank recorded in PLN alone is never linked
(the receipts page shows it as a hint); cash with no transaction → "bez-transakcji"; a
candidate that already has a document → "inny-dokument" (the receipt step then joins the group
through the Paperless field). The terminy container writes the Paperless side itself: account
`dopasowanie` may not change documents the owner uploaded.
Mail attachments of any company (HOM-413): odsiew drops document PDFs into consume/poczta/zalaczniki
(Paperless tag `zalaczniki`, HOM-108) without a queue entry. Every run lists those documents in
Paperless; amounts and date come from the document only: the Paperless field `Kwota` (terminy) when
set, else every money amount in the OCR text; the date is the document date (`created`). A
withdrawal matches when it is booked 5 days before to 45 days after that date, has one of those
amounts AND a word of its counterparty (`destination_name`, 4+ letters, not a generic or city
word) is in the document text. One such transaction -> link; several -> the closest date, else
manual list; none, but the largest amount alone fits a transaction within 3 days -> manual list
with that candidate (never linked on the amount alone). Documents of one day with fewer amounts
go first (the invoice before its itemised breakdown). No amount, a document from before the
first Firefly withdrawal, a document older than a year (mail archive) or one that does not look
like a payment with no candidate -> statuses off the manual list (`bez-kwoty`, `przed-firefly`,
`bez-transakcji`). A document date equal to its import day (`added`) and more than 3 days after
the mail it came in (odsiew's file name) is Paperless's fallback, not the document's date ->
`data-niepewna`, looked at again when the date in Paperless changes.
Key in the state: `zal-<document id>`.

Standard library only. Tokens come from files and are never logged.
Usage: dokumenty.py            loop every DOKUMENTY_CO_ILE seconds
       dokumenty.py raz        one run with writes
       dokumenty.py proba      one run, print the plan, write nothing (no state either)
       dokumenty.py raport     print the entries waiting for a manual decision
       dokumenty.py sync       only the sync of links, tags and the map (with writes)

The state file also carries `do_decyzji` (the manual list with links, HOM-217). A copy of it goes to
raport/dokumenty.json, the section for the daily phone report and its full page (write_section()).
"""
import collections
import datetime
import json
import os
import re
import sys
import threading
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request

QUEUE_FILE = os.environ.get("DOKUMENTY_KOLEJKA", "/kolejka/dokumenty.json")
# Receipt scans read by the Paperless terminy container (HOM-331, paragony_krok.py)
SCAN_FILE = os.environ.get("DOKUMENTY_KOLEJKA_PARAGONY", "/kolejka-paragony/kolejka.json")
SCAN = "skan"
KEY_STEP = 1_000_000   # scan key = Paperless document id + n * KEY_STEP, n > 0: next receipts of one document (HOM-1246)
STATE_FILE = os.environ.get("DOKUMENTY_STAN", "/stan/dokumenty.json")
SECTION_FILE = "raport/dokumenty.json"   # next to STATE_FILE; a folder of its own, because the whole folder is offered
SECTION_MAX_AGE = 26 * 3600   # s; an older section is not current
FIREFLY = os.environ.get("DOKUMENTY_FIREFLY_URL", "http://app:8080")
FIREFLY_LINK = os.environ.get("DOKUMENTY_FIREFLY_LINK", "http://192.168.51.12:8100")
PAPERLESS = os.environ.get("DOKUMENTY_PAPERLESS_URL", "http://192.168.51.12:8000")
PAPERLESS_LINK = os.environ.get("DOKUMENTY_PAPERLESS_LINK", "http://192.168.51.12:8000")
FIREFLY_TOKEN_FILE = os.environ.get("DOKUMENTY_FIREFLY_TOKEN", "/sekrety/firefly")
PAPERLESS_TOKEN_FILE = os.environ.get("DOKUMENTY_PAPERLESS_TOKEN", "/sekrety/paperless")
PAPERLESS_TS_LINK = os.environ.get("DOKUMENTY_PAPERLESS_TS_LINK", "https://docs.tail5ef6d5.ts.net")
FIREFLY_TS_LINK = os.environ.get("DOKUMENTY_FIREFLY_TS_LINK", "https://finanse.tail5ef6d5.ts.net")
MAP_FILE = os.environ.get("DOKUMENTY_MAPA", "/stan/nakladka/dokumenty.json")
EVERY = int(os.environ.get("DOKUMENTY_CO_ILE", "1800"))
FIREFLY_TAG = "paperless"   # tag of a transaction with a Paperless document
PAPERLESS_FIELD = "Firefly"  # Paperless custom field (URL) with the transaction link
PAPERLESS_TAG = "firefly"    # Paperless tag of a document linked to a transaction
PAPERLESS_LINKS = "Ta sama transakcja"  # Paperless document-link field: the other documents of the transaction
DOC_FIELDS = "id,title,created,mime_type,custom_fields,tags,user_can_change"

SOURCES = {
    "bolt": {"nazwa": "bolt"},
    "uber": {"nazwa": "uber"},
    "enea": {"nazwa": "enea", "zaliczka": r"opłata za prąd"},
    # HOM-216: payment gateways and Curve as receipts (amount + date); ZEC bills like Enea;
    # Ikano: the monthly statement lists the instalments paid in the weeks before the mail.
    # "inny_ok": the same purchase often has a second document (Curve card paid through
    # Przelewy24, a Bolt ride paid with Curve), so a candidate already linked to another
    # document is not a decision for the owner: status "inny-dokument". ZEC: the fixed standing
    # order is titled with the customer number, which comes from the mail as "klucz"; it is
    # often sent days before the bill mail ("przed_mailem").
    "przelewy24": {"nazwa": "przelewy24", "inny_ok": True},
    "tpay": {"nazwa": "tpay", "inny_ok": True},
    # Curve: a purchase moved to a card that is not in Firefly (e.g. Citi) has no transaction;
    # "brak_ok" keeps it off the manual list (status "bez-transakcji"), the document stays.
    "curve": {"nazwa": "crv", "inny_ok": True, "brak_ok": True},
    "zec": {"nazwa": "zec", "zaliczka": r"odbiorc", "przed_mailem": 10},
    "ikano": {"nazwa": "ikano"},
}
WINDOWS = {"paragon": (-2, 5), "paragon-waluta": (-2, 5),
           "naleznosc": (-2, 45), "rozliczenie": (0, 40), "rata": (-40, 0)}
INSTALMENT_DAYS = 31     # prepayment for a bill instalment: up to this many days before the due date
# Bump when the matching rules change: entries waiting for a decision are checked once again.
RULES_VERSION = 2
MAX_LISTED = 200         # entries of the manual list kept in the state for the mail report
RECHECK_DAYS = 60        # an unmatched entry younger than this is checked again on every run
PAPERLESS_WAIT_DAYS = 2  # days after the drop before "not in Paperless" goes to the manual list
EPS = 0.005
ATTACH_TAG = "zalaczniki"     # Paperless tag of mail PDFs from any company (HOM-108)
ATTACH = "zalacznik"          # source of those entries in the state (HOM-413)
ATTACH_WINDOW = (-5, 45)      # booked days after the document date: card payment first, or due later
ATTACH_AMOUNT_ONLY = 3        # amount-only candidate within this many days -> manual list, never linked
ATTACH_TEXT = 20000           # characters of the OCR text read per document
ATTACH_PAGE = 100             # documents per Paperless request
ATTACH_LIST_DAYS = 365        # older unmatched documents stay off the manual list (mail archive)
ATTACH_LATE = 3               # document date = import day, days after its mail: not the real date
# odsiew's file name of a mail PDF: poczta-<domain>-<mail date YYYYMMDD>-<sha prefix>.pdf (HOM-108)
ATTACH_FILE = re.compile(r"poczta-[a-z0-9.-]*-(\d{8})-[0-9a-f]{10}\.pdf")
# Words of a counterparty that say nothing about who it is (bank wording, legal forms, cities).
ATTACH_STOP = frozenset("""
polska poland spolka spzoo akcyjna oddzial sklep store shop online internet przelew platnosc
platnosci karta karty kartowa zakup transakcja oplata blik payu paypal przelewy24 tpay dotpay
http https ltd gmbh corp group grupa centrum service services serwis
warszawa krakow lodz wroclaw poznan gdansk gdynia sopot szczecin bydgoszcz lublin katowice
bialystok rzeszow torun kielce olsztyn opole gliwice zabrze radom czestochowa sosnowiec
""".split())
PAYMENT_WORDS = re.compile(r"faktur|rachun|paragon|potwierdzenie (?:zap[lł]aty|przelewu|p[lł]atno[sś]ci|wp[lł]aty)"
                           r"|do zap[lł]aty|zap[lł]acono|invoice|receipt", re.I)
PAYMENT_TYPES = ("faktura", "rachunek/paragon")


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

def currency(e):
    """The currency of the amount of a queue entry or state row; only scans name one (HOM-2094)."""
    return e.get("waluta", "PLN")


def valid_scan(e):
    """A receipt scan from the Paperless receipt step (HOM-331): its own Paperless document id
    (shared by the receipts of one document), the shop word read from the receipt, cash or not.
    `paragon-waluta` = a total in a foreign currency, `paragon` = in PLN (HOM-2094)."""
    key = re.fullmatch(r"paragon-(\d{1,9})", e.get("plik") or "")
    return (key is not None
            and int(key.group(1)) % KEY_STEP == e.get("dokument")
            and isinstance(e.get("waluta", "PLN"), str) and re.fullmatch(r"[A-Z]{3}", currency(e)) is not None
            and e.get("rodzaj") == ("paragon" if currency(e) == "PLN" else "paragon-waluta")
            and isinstance(e.get("sklep"), str) and re.fullmatch(r"[a-z0-9]{0,20}", e["sklep"]) is not None
            and isinstance(e.get("gotowka"), bool))


def source(entry):
    """The rules of an entry's source. A scan: the shop word from the receipt is the name
    (never empty: an empty name would be in every text); cash → no transaction is fine; an
    amount-and-date candidate that already has a document is the same purchase."""
    if entry["zrodlo"] == SCAN:
        return {"nazwa": entry["sklep"] or "\x00", "brak_ok": entry["gotowka"], "inny_ok": True}
    return SOURCES[entry["zrodlo"]]


def valid_entry(e):
    """Queue entries come from mail parsing or the receipt step: accept only the expected shape."""
    if not isinstance(e, dict):
        return False
    if not isinstance(e.get("plik"), str) or not re.fullmatch(r"[\w.-]{1,120}", e["plik"]):
        return False
    if e.get("zrodlo") == SCAN:
        if not valid_scan(e):
            return False
    elif e.get("zrodlo") not in SOURCES or e.get("rodzaj") not in WINDOWS or currency(e) != "PLN":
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
                     "cur": str(t.get("currency_code") or "PLN").upper(),
                     "famount": round(abs(float(t["foreign_amount"])), 2)
                     if t.get("foreign_amount") not in (None, "", "0") else None,
                     "fcur": str(t.get("foreign_currency_code") or "").upper() or None,
                     "text": " ".join(str(t.get(k) or "") for k in
                                      ("description", "destination_name", "notes")).lower(),
                     "opis": (t.get("description") or "")[:60], "url": t.get("external_url") or "",
                     "dest": str(t.get("destination_name") or "").lower(),
                     "tags": [str(x) for x in t.get("tags") or []], "split": len(splits) > 1})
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


def fetch_linked(token, opener=urllib.request.urlopen):
    """All transactions with any external_url (search operator), flattened."""
    rows, page = [], 1
    headers = {"Authorization": "Bearer " + token}
    while True:
        q = urllib.parse.urlencode({"query": "has_any_external_url:true", "limit": 500, "page": page})
        d = call(f"{FIREFLY}/api/v1/search/transactions?{q}", headers, opener=opener)
        rows += flatten(d.get("data", []))
        if page >= d.get("meta", {}).get("pagination", {}).get("total_pages", 1):
            return rows
        page += 1


def fetch_tx(group_id, token, opener=urllib.request.urlopen):
    """One transaction group, flattened, or None when it does not exist."""
    try:
        d = call(f"{FIREFLY}/api/v1/transactions/{int(group_id)}", {"Authorization": "Bearer " + token},
                 opener=opener)
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return None
        raise
    rows = flatten([(d or {}).get("data") or {}])
    return rows[0] if rows else None


def write_tag(tx, token, opener=urllib.request.urlopen):
    """Add FIREFLY_TAG; Firefly replaces the tag list, so the existing tags go along."""
    body = {"apply_rules": False, "fire_webhooks": False,
            "transactions": [{"transaction_journal_id": tx["journal"],
                              "tags": tx["tags"] + [FIREFLY_TAG]}]}
    call(f"{FIREFLY}/api/v1/transactions/{tx['id']}", {"Authorization": "Bearer " + token},
         method="PUT", body=body, opener=opener)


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


def doc_id_from_url(url):
    """Paperless document id of a link written here or pasted by hand, else None."""
    hosts = "|".join(re.escape(h.rstrip("/")) for h in (PAPERLESS_LINK, PAPERLESS_TS_LINK))
    m = re.fullmatch(r"(?:" + hosts + r")/documents/(\d{1,9})(?:/(?:details)?)?/?", url or "")
    return int(m.group(1)) if m else None


def tx_url(group_id):
    return f"{FIREFLY_LINK}/transactions/show/{int(group_id)}"


def tx_id_from_url(url):
    """Firefly transaction group id of a link in the Paperless field (LAN or Tailscale), else None."""
    hosts = "|".join(re.escape(h.rstrip("/")) for h in (FIREFLY_LINK, FIREFLY_TS_LINK))
    m = re.fullmatch(r"(?:" + hosts + r")/transactions/show/(\d{1,9})/?(?:[?#][^\s]*)?", (url or "").strip())
    return str(int(m.group(1))) if m else None


def paperless_names(token, opener=urllib.request.urlopen):
    """(field id, tag id, links field id) of PAPERLESS_FIELD, PAPERLESS_TAG and PAPERLESS_LINKS,
    None when missing or not visible (403 until dopasowanie-schemat.py has given the account
    view_customfield/view_tag)."""
    h = {"Authorization": "Token " + token}
    out = []
    for path, name in (("custom_fields", PAPERLESS_FIELD), ("tags", PAPERLESS_TAG),
                       ("custom_fields", PAPERLESS_LINKS)):
        q = urllib.parse.urlencode({"name__iexact": name, "fields": "id"})
        try:
            res = (call(f"{PAPERLESS}/api/{path}/?{q}", h, opener=opener) or {}).get("results", [])
        except urllib.error.HTTPError as e:
            if e.code != 403:
                raise
            res = []
        out.append(res[0]["id"] if res else None)
    return tuple(out)


def paperless_docs(ids, token, opener=urllib.request.urlopen):
    """{document id: document (DOC_FIELDS)} for the documents this account can see."""
    out, ids = {}, sorted(set(ids))
    for i in range(0, len(ids), 100):
        q = urllib.parse.urlencode({"id__in": ",".join(map(str, ids[i:i + 100])), "page_size": 100,
                                    "fields": DOC_FIELDS})
        d = call(f"{PAPERLESS}/api/documents/?{q}", {"Authorization": "Token " + token}, opener=opener)
        for doc in (d or {}).get("results", []):
            out[doc["id"]] = doc
    return out


def paperless_with_field(field, token, opener=urllib.request.urlopen):
    """{document id: document (DOC_FIELDS)} for every visible document with the field set."""
    out, page = {}, 1
    while True:
        q = urllib.parse.urlencode({"custom_field_query": json.dumps([field, "exists", True]),
                                    "page_size": 100, "page": page, "ordering": "id", "fields": DOC_FIELDS})
        d = call(f"{PAPERLESS}/api/documents/?{q}", {"Authorization": "Token " + token}, opener=opener) or {}
        for doc in d.get("results", []):
            out[doc["id"]] = doc
        if not d.get("next"):
            return out
        page += 1


def field_value(doc, field):
    for c in doc.get("custom_fields") or []:
        if c.get("field") == field:
            return c.get("value")
    return None


def set_field_value(doc, field, value):
    doc["custom_fields"] = [c for c in doc.get("custom_fields") or [] if c.get("field") != field] + [
        {"field": field, "value": value}]


def doc_kind(mime):
    mime = mime or ""
    if mime == "message/rfc822":
        return "e-mail"
    if mime == "application/pdf":
        return "PDF"
    if mime.startswith("image/"):
        return "skan"
    return "plik"


def paperless_edit(doc_ids, method, parameters, token, opener=urllib.request.urlopen):
    body = {"documents": list(doc_ids), "method": method, "parameters": parameters}
    call(f"{PAPERLESS}/api/documents/bulk_edit/", {"Authorization": "Token " + token},
         method="POST", body=body, opener=opener)


# --- matching ------------------------------------------------------------------------

def instalment(entry, src, txs, due):
    """Bill instalment paid by the standing order (HOM-217): the last prepayment of the source
    0..INSTALMENT_DAYS days before the due date and not before the mail. When that one is taken,
    an older one is never used instead: the entry goes to the manual list."""
    day = datetime.date.fromisoformat(entry["data"])
    start = max(day - datetime.timedelta(days=src.get("przed_mailem", 2)),
                due - datetime.timedelta(days=INSTALMENT_DAYS))
    nazwa = hint(entry, src)
    pool = [t for t in txs if nazwa in t["text"] and re.search(src["zaliczka"], t["text"])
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


def fold(text):
    """Lower-case ASCII of a transaction text: a shop word read from a receipt ("zabka") is
    ASCII, the bank text may have Polish letters ("Żabka")."""
    plain = unicodedata.normalize("NFKD", (text or "").replace("ł", "l").replace("Ł", "L"))
    return plain.encode("ascii", "ignore").decode().lower()


def hint(entry, src):
    """The text a transaction must contain: the mail's own key (digits only, e.g. the customer
    number in a standing order title) or the source name."""
    k = entry.get("klucz")
    return k if isinstance(k, str) and re.fullmatch(r"\d{3,10}", k) else src["nazwa"]


def match(entry, txs):
    """(transaction or None, reason, candidate ids). `txs` are flattened withdrawals.
    On a match the reason is "" or the way it was found ("zaliczka-raty")."""
    src = source(entry)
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
        pool = [t for t in pool if same_amount(t, entry["kwota"], {currency(entry)})]
        if kind in ("naleznosc", "rata"):
            pool = [t for t in pool if hint(entry, src) in t["text"]]
    taken = [t for t in pool if t["url"]]
    pool = [t for t in pool if not t["url"]]
    if entry["zrodlo"] == SCAN:
        # the receipt step joins a scan to a taken candidate's group (writes data), so the
        # amount alone is not enough: the shop word must be in the transaction text
        taken = [t for t in taken if src["nazwa"] in fold(t["text"])]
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
        named = [t for t in pool if src["nazwa"] in t["text"] or src["nazwa"] in fold(t["text"])]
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


# --- mail attachments of any company (HOM-413) ---------------------------------------

AMOUNT_RE = re.compile(r"(?<![\d.,])(\d{1,3}(?:[ \u00a0.]\d{3})+|\d{1,6})[,.](\d{2})(?![.,]?\d)")


def amounts(text):
    """Every money amount (2 decimals) of a document text, as floats in (0, 1e6)."""
    out = set()
    for whole, cents in AMOUNT_RE.findall(text or ""):
        v = float(re.sub(r"[ \u00a0.]", "", whole) + "." + cents)
        if 0 < v < 1e6:
            out.add(round(v, 2))
    return out


# WF-06 (HOM-532): a document amount is compared only with a transaction amount in the same
# currency: the booked amount when the account currency matches, else the foreign amount.
PLN_ONLY = frozenset({"PLN"})
CURRENCY_RE = re.compile(r"(?<![A-Za-z])(PLN|EUR|USD|GBP|CHF|CZK|SEK|NOK|DKK)(?![A-Za-z])|(zł)|(€)|(£)|(\$)")


def tx_amounts(t, currencies):
    """The amounts of transaction t in any of the currencies (booked and/or foreign)."""
    out = []
    if t.get("cur", "PLN") in currencies:
        out.append(t["amount"])
    if t.get("famount") is not None and t.get("fcur") in currencies:
        out.append(t["famount"])
    return out


def same_amount(t, k, currencies):
    return any(abs(a - k) < EPS for a in tx_amounts(t, currencies))


def text_currencies(text):
    """Currencies named in a document text; none named = PLN (Polish documents)."""
    out = set()
    for code, zl, euro, pound, _dollar in CURRENCY_RE.findall(text or ""):
        out.add(code or ("PLN" if zl else "EUR" if euro else "GBP" if pound else "USD"))
    return frozenset(out) or PLN_ONLY


def field_currency(doc, field_id):
    """Currency of the Paperless monetary field (`EUR12.00` -> EUR); bare number = PLN, the
    field's default_currency (.ai/modules/paperless/kod/terminy-schemat.py)."""
    raw = str(field_value(doc, field_id) or "") if field_id is not None else ""
    m = re.match(r"[A-Z]{3}", raw)
    return m.group(0) if m else "PLN"


def field_amount(doc, field_id):
    """The Paperless monetary field (`PLN49.90`, `49.90`) as a float, else None."""
    raw = field_value(doc, field_id) if field_id is not None else None
    m = re.fullmatch(r"(?:[A-Z]{3})?(\d{1,7}(?:\.\d{1,2})?)", str(raw or ""))
    v = float(m.group(1)) if m else 0
    return round(v, 2) if 0 < v < 1e6 else None


def name_words(tx):
    """Counterparty words of a transaction that can identify the company in a document."""
    return {w for w in re.findall(r"[a-z]{4,}", fold(tx.get("dest") or "")) if w not in ATTACH_STOP}


def looks_like_payment(doc, types):
    """A document that should have a transaction: type Faktura / Rachunek/paragon, or the
    wording of an invoice, bill or payment confirmation in its text."""
    if (types.get(doc.get("document_type")) or "").lower() in PAYMENT_TYPES:
        return True
    return bool(PAYMENT_WORDS.search((doc.get("content") or "")[:ATTACH_TEXT]))


def match_attachment(day, kwoty, text, txs, currencies=None):
    """(transaction or None, reason, candidate ids) for one attachment: amount AND counterparty
    word in the document text; the amount alone only proposes (never links). Amounts compare
    only in `currencies` (default: those named in the text)."""
    lo, hi = ATTACH_WINDOW
    cur = currencies or text_currencies(text)
    words = set(re.findall(r"[a-z]{4,}", fold(text)))

    def days(t):
        return (datetime.date.fromisoformat(t["date"]) - day).days

    same = [t for t in txs if lo <= days(t) <= hi and any(same_amount(t, k, cur) for k in kwoty)]
    named = [t for t in same if name_words(t) & words]
    taken = [t for t in named if t["url"]]
    pool = [t for t in named if not t["url"]]
    if not pool:
        if taken:
            return None, "kandydat ma już inny odnośnik", [t["id"] for t in taken]
        top = max(kwoty)   # the total is the largest amount of an invoice; the rest only with a name
        near = [t for t in same if not t["url"] and abs(days(t)) <= ATTACH_AMOUNT_ONLY
                and same_amount(t, top, cur)]
        if near:
            return None, "zgadza się tylko kwota", [t["id"] for t in near]
        return None, "brak transakcji", []
    if len(pool) > 1:
        closest = min(abs(days(t)) for t in pool)
        pool = [t for t in pool if abs(days(t)) == closest]
    if len(pool) > 1:
        return None, "kilka transakcji", [t["id"] for t in pool]
    if pool[0]["split"]:
        return None, "transakcja z podziałem", [pool[0]["id"]]
    return pool[0], "", [pool[0]["id"]]


def paperless_list(path, query, token, opener=urllib.request.urlopen):
    """All results of a paginated Paperless list."""
    out, page = [], 1
    while True:
        q = urllib.parse.urlencode(dict(query, page=page, page_size=ATTACH_PAGE))
        d = call(f"{PAPERLESS}/api/{path}/?{q}", {"Authorization": "Token " + token}, opener=opener) or {}
        out += d.get("results", [])
        if not d.get("next"):
            return out
        page += 1


def attachment_docs(recs, today, token, opener=urllib.request.urlopen):
    """(documents tagged ATTACH_TAG that are due in this run, with content and custom fields,
    {document type id: name}, `Kwota` field id). No documents when the tag is missing."""
    def first_id(path, name):
        res = paperless_list(path, {"name__iexact": name, "fields": "id,name"}, token, opener)
        return res[0]["id"] if res else None

    tag = first_id("tags", ATTACH_TAG)
    if tag is None:
        return [], {}, None
    listed = paperless_list("documents", {"tags__id__all": tag, "fields": "id,created", "ordering": "id"},
                            token, opener)
    def todo_doc(x):
        rec, day = recs.get(f"zal-{x['id']}", {}), str(x.get("created") or "")[:10]
        # a changed document date (fixed by hand or by HOM-414) is a new look at the document
        return due({"data": day}, rec, today) or (rec.get("data") not in (None, day)
                                                  and rec.get("status") != "polaczono")

    todo = [x["id"] for x in listed if todo_doc(x)]
    if not todo:
        return [], {}, None
    docs = []
    for i in range(0, len(todo), ATTACH_PAGE):
        docs += paperless_list("documents", {"id__in": ",".join(map(str, todo[i:i + ATTACH_PAGE])),
                                             "fields": "id,created,added,document_type,custom_fields,content,original_file_name"},
                               token, opener)
    try:   # `dopasowanie` has no view_documenttype (least privilege): then the text words decide
        types = {t["id"]: t["name"] for t in paperless_list("document_types", {"fields": "id,name"}, token, opener)}
    except urllib.error.HTTPError as e:
        if e.code != 403:
            raise
        types = {}
    return docs, types, first_id("custom_fields", "Kwota")


def mail_day(doc):
    """The date of the mail a PDF came in (odsiew's file name), else None. Used only to tell
    that the document date is wrong (Paperless falls back to the import day), never as a date."""
    m = ATTACH_FILE.fullmatch(str(doc.get("original_file_name") or ""))
    try:
        return datetime.datetime.strptime(m.group(1), "%Y%m%d").date() if m else None
    except ValueError:
        return None


def run_attachments(state, today, dry, ff_token, pl_token, fetch=fetch_withdrawals,
                    list_docs=attachment_docs, write=write_link):
    """Match the attachment documents of any company (HOM-413). Returns the plan."""
    recs = state.setdefault("wpisy", {})
    docs, types, kwota_id = list_docs(recs, today, pl_token)
    entries = []
    for doc in docs:
        try:
            day = datetime.date.fromisoformat(str(doc.get("created") or "")[:10])
        except ValueError:
            continue
        text = (doc.get("content") or "")[:ATTACH_TEXT]
        field = field_amount(doc, kwota_id)
        cur = frozenset({field_currency(doc, kwota_id)}) if field else text_currencies(text)
        entries.append((day, doc, text, [field] if field else sorted(amounts(text)), cur))
    plan = []
    if not entries:
        return plan
    start = min(e[0] for e in entries) + datetime.timedelta(days=ATTACH_WINDOW[0] - 1)
    end = max(e[0] for e in entries) + datetime.timedelta(days=ATTACH_WINDOW[1] + 1)
    txs = fetch(start, end, ff_token)
    first = min((t["date"] for t in txs), default=None)
    # fewer amounts first: the invoice takes the transaction before its itemised breakdown
    for day, doc, text, kwoty, cur in sorted(entries, key=lambda e: (e[0], len(e[3]), e[1]["id"])):
        rec = recs.setdefault(f"zal-{doc['id']}", {})
        rec.update(zrodlo=ATTACH, data=str(day), rodzaj=ATTACH, dokument=doc["id"],
                   kwota=kwoty[0] if len(kwoty) == 1 else None)
        url = doc_url(doc["id"])
        mine = [t for t in txs if t["url"] == url]
        if mine:
            rec.update(status="polaczono", tx=mine[0]["id"], powod="", kandydaci=[])
            continue
        if not kwoty:
            rec.update(status="bez-kwoty", powod="brak kwoty w dokumencie", kandydaci=[])
            continue
        sent = mail_day(doc)
        if sent and (day - sent).days > ATTACH_LATE and str(doc.get("added") or "")[:10] == str(day):
            rec.update(status="data-niepewna", powod="data dokumentu późniejsza niż mail", kandydaci=[])
            continue
        # no withdrawal in the fetched range says nothing about Firefly's start: match as usual
        if first is not None and str(day + datetime.timedelta(days=ATTACH_WINDOW[1])) < first:
            rec.update(status="przed-firefly", powod="dokument sprzed transakcji w Firefly", kandydaci=[])
            continue
        tx, reason, cands = match_attachment(day, kwoty, text, txs, cur)
        if tx is None:
            recent = (today - day).days <= ATTACH_LIST_DAYS
            status = ("inny-dokument" if reason == "kandydat ma już inny odnośnik"
                      else "do-decyzji" if recent and (reason != "brak transakcji" or looks_like_payment(doc, types))
                      else "bez-transakcji")
            rec.update(status=status, powod=reason, kandydaci=cands)
            continue
        rec["kwota"] = tx["amount"]
        plan.append(({"data": str(day), "zrodlo": ATTACH, "kwota": tx["amount"]}, tx, url))
        if not dry:
            write(tx, url, ff_token)
        tx["url"] = url   # this run must not give the transaction to a second document
        rec.update(status="polaczono", tx=tx["id"], powod="", kandydaci=[], polaczono=str(today))
    return plan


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
        fetch=fetch_withdrawals, find=paperless_id, write=write_link, list_docs=None):
    today = today or datetime.date.today()
    queue = read_queue() + read_queue(SCAN_FILE) if queue is None else queue
    state = load_json(STATE_FILE, {}) if state is None else state
    recs = state.setdefault("wpisy", {})
    new_rules = state.get("wersja_regul") != RULES_VERSION
    todo = [e for e in queue if due(e, recs.get(e["plik"], {}), today, new_rules)]
    plan = []
    scans_of = collections.Counter(e["dokument"] for e in queue if e["zrodlo"] == SCAN)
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
            rec.update(zrodlo=e["zrodlo"], data=e["data"], kwota=e.get("kwota"), rodzaj=e["rodzaj"],
                       waluta=currency(e))
            if not rec.get("dokument"):
                rec["dokument"] = e.get("dokument") or find(e["plik"], pl_token)
            if not rec["dokument"]:
                # "od": the first run that saw the entry (the drop may be months after the mail)
                waited = (today - datetime.date.fromisoformat(rec.setdefault("od", str(today)))).days
                late = waited > PAPERLESS_WAIT_DAYS
                rec.update(status="do-decyzji" if late else "czeka-na-paperless",
                           powod="brak w Paperless", kandydaci=[])
                continue
            url = doc_url(rec["dokument"])
            mine = [t for t in txs if t["url"] == url]
            if scans_of[rec["dokument"]] > 1:   # the link may belong to another receipt of the document
                others = {r.get("tx") for k, r in recs.items() if k != e["plik"] and r.get("status") == "polaczono"}
                mine = [t for t in mine if t["id"] not in others and same_amount(t, e["kwota"], {currency(e)})]
            if mine:
                rec.update(status="polaczono", tx=mine[0]["id"], powod="", kandydaci=[])
                continue
            tx, reason, cands = match(e, txs)
            if tx is None:
                src = source(e)
                status = ("inny-dokument" if reason == "kandydat ma już inny odnośnik" and src.get("inny_ok")
                          else "bez-transakcji" if reason == "brak transakcji" and src.get("brak_ok")
                          else "do-decyzji")
                rec.update(status=status, powod=reason, kandydaci=cands)
                continue
            plan.append((e, tx, url))
            if not dry:
                write(tx, url, ff_token)
            tx["url"] = url  # this run must not give the transaction to a second document
            rec.update(status="polaczono", tx=tx["id"], powod="", kandydaci=[], polaczono=str(today))
            if reason:
                rec["sposob"] = reason
    ff_token = ff_token or read_token(FIREFLY_TOKEN_FILE)
    pl_token = pl_token or read_token(PAPERLESS_TOKEN_FILE)
    plan += run_attachments(state, today, dry, ff_token, pl_token, fetch=fetch,
                            list_docs=list_docs or attachment_docs, write=write)
    state.update(ts=time.time(), blad=None, wersja_regul=RULES_VERSION)
    summary(state)
    return state, plan


def sync(ff_token, pl_token, dry=False, opener=urllib.request.urlopen):
    """Tag, back link, document groups and map for every transaction with a Paperless document:
    linked by its `external_url` (HOM-225) or named in a document's field `Firefly` (HOM-237).
    Returns (counts, plan lines, {document id: group id from the field})."""
    plan = []
    rows = fetch_linked(ff_token, opener=opener)
    by_id = {t["id"]: t for t in rows}
    linked = sorted((t for t in rows if doc_id_from_url(t["url"])), key=lambda t: int(t["id"]))
    field, tag, links = paperless_names(pl_token, opener=opener)
    missing = [n for n, i in ((PAPERLESS_FIELD, field), (PAPERLESS_TAG, tag), (PAPERLESS_LINKS, links))
               if i is None]
    docs = paperless_with_field(field, pl_token, opener=opener) if field is not None else {}
    rest = {doc_id_from_url(t["url"]) for t in linked} - set(docs)
    if rest:
        docs.update(paperless_docs(rest, pl_token, opener=opener))
    groups, locked = {}, set()

    def join(gid, did):
        if did not in groups.setdefault(gid, []):
            groups[gid].append(did)

    # Back link: the external_url document gets the field; the oldest transaction wins.
    for t in linked:
        did = doc_id_from_url(t["url"])
        join(t["id"], did)
        doc = docs.get(did)
        if field is None or doc is None or field_value(doc, field):
            continue
        if not doc.get("user_can_change"):
            locked.add(did)
            continue
        plan.append(f"paperless {did}: {PAPERLESS_FIELD} = {tx_url(t['id'])}")
        if not dry:
            paperless_edit([did], "modify_custom_fields",
                           {"add_custom_fields": {str(field): tx_url(t["id"])}, "remove_custom_fields": []},
                           pl_token, opener=opener)
        set_field_value(doc, field, tx_url(t["id"]))
    # Groups: the field is the key, also when the owner set it by hand (scan, mail, PDF).
    from_field, bad = {}, []
    for did in sorted(docs):
        value = field_value(docs[did], field) if field is not None else None
        gid = tx_id_from_url(value)
        if gid:
            from_field[did] = gid
            join(gid, did)
        elif value:
            bad.append(did)

    def order(did):
        return ((docs.get(did) or {}).get("created") or "9999", did)

    gone = []
    for gid in sorted(groups, key=int):
        groups[gid].sort(key=order)
        t = by_id.get(gid) or fetch_tx(gid, ff_token, opener=opener)
        if t is None:  # a link to a transaction that does not exist (deleted, typo)
            gone.append(gid)
            del groups[gid]
            continue
        if t["split"]:  # shown in the overlay, never written (one external_url per split)
            continue
        if not t["url"]:
            url = doc_url(groups[gid][0])
            plan.append(f"firefly {gid}: external_url = {url}")
            if not dry:
                write_link(t, url, ff_token, opener=opener)
            t["url"] = url
        if FIREFLY_TAG not in t["tags"]:
            plan.append(f"firefly {gid}: tag {FIREFLY_TAG}")
            if not dry:
                write_tag(t, ff_token, opener=opener)
            t["tags"] = t["tags"] + [FIREFLY_TAG]
    from_field = {did: gid for did, gid in from_field.items() if gid in groups}
    members = sorted({did for lst in groups.values() for did in lst if did in docs})
    if tag is not None:
        to_tag = [did for did in members if tag not in (docs[did].get("tags") or [])]
        locked.update(did for did in to_tag if not docs[did].get("user_can_change"))
        to_tag = [did for did in to_tag if docs[did].get("user_can_change")]
        if to_tag:
            plan.append(f"paperless {to_tag}: tag {PAPERLESS_TAG}")
            if not dry:
                paperless_edit(to_tag, "add_tag", {"tag": tag}, pl_token, opener=opener)
    # Documents of one transaction link each other; values are only added, never removed.
    if links is not None:
        for gid in sorted(groups, key=int):
            seen = [did for did in groups[gid] if did in docs]
            if len(seen) < 2:
                continue
            for did in sorted(seen, key=lambda x: not docs[x].get("user_can_change")):
                current = field_value(docs[did], links) or []
                value = sorted(set(current) | (set(seen) - {did}))
                if value == sorted(set(current)):
                    continue
                if not docs[did].get("user_can_change"):
                    locked.add(did)
                    continue
                plan.append(f"paperless {did}: {PAPERLESS_LINKS} = {value}")
                if not dry:
                    paperless_edit([did], "modify_custom_fields",
                                   {"add_custom_fields": {str(links): value}, "remove_custom_fields": []},
                                   pl_token, opener=opener)
                set_field_value(docs[did], links, value)
                for other in value:  # Paperless adds the reverse link itself
                    if other in docs:
                        back = field_value(docs[other], links) or []
                        if did not in back:
                            set_field_value(docs[other], links, sorted(set(back) | {did}))
    mapa = {gid: [map_row(did, docs.get(did)) for did in lst] for gid, lst in groups.items()}
    if not dry:
        os.makedirs(os.path.dirname(MAP_FILE), exist_ok=True)
        save_json(MAP_FILE, {"ts": int(time.time()), "paperless": PAPERLESS_LINK,
                             "paperless_tailscale": PAPERLESS_TS_LINK, "transakcje": mapa})
    all_docs = {did for lst in groups.values() for did in lst}
    counts = {"powiazane": len(mapa), "dokumenty": len(all_docs),
              "kilka_dokumentow": len([g for g in groups.values() if len(g) > 1]),
              "paperless_brak": missing, "bez_prawa_zmiany": sorted(locked), "pole_bez_transakcji": bad,
              "brak_transakcji": gone, "niewidoczne_w_paperless": len(all_docs - set(docs))}
    return counts, plan, from_field


def mark_linked(state, from_field):
    """Manual-list entries whose document the owner joined to a transaction in Paperless."""
    changed = False
    recs = state.get("wpisy", {}).values()
    scans_of = collections.Counter(r.get("dokument") for r in recs if r.get("zrodlo") == SCAN)
    for rec in recs:
        if scans_of[rec.get("dokument")] > 1:
            continue   # one field, several receipts: it does not say which one the transaction pays
        gid = from_field.get(rec.get("dokument"))
        if gid and rec.get("status") != "polaczono":
            rec.update(status="polaczono", tx=gid, powod="", kandydaci=[], sposob="paperless")
            changed = True
    if changed:
        summary(state)
    return changed


def map_row(did, doc):
    """One document in the overlay map: id, title, date, kind (no content)."""
    if not doc:
        return {"id": did}
    return {"id": did, "tytul": (doc.get("title") or "")[:120], "data": (doc.get("created") or "")[:10],
            "rodzaj": doc_kind(doc.get("mime_type"))}


def summary(state):
    """Counts and the manual list of the state, after matching and after the sync."""
    counts = {}
    for rec in state.get("wpisy", {}).values():
        counts[rec.get("status", "?")] = counts.get(rec.get("status", "?"), 0) + 1
    state.update(liczby=counts, do_decyzji=decisions(state)[:MAX_LISTED])


def decisions(state):
    """Entries waiting for a manual decision, oldest first, with links (Paperless document,
    Firefly candidates). Written to the state for the mail report (HOM-217)."""
    out = []
    for name, r in sorted(state.get("wpisy", {}).items(), key=lambda kv: (kv[1].get("data", ""), kv[0])):
        if r.get("status") != "do-decyzji":
            continue
        out.append({"data": r.get("data"), "zrodlo": r.get("zrodlo"),
                    "kwota": f"{r['kwota']:.2f} {'zł' if currency(r) == 'PLN' else currency(r)}"
                    if r.get("kwota") else r.get("rodzaj", ""),
                    "powod": r.get("powod"), "plik": name,
                    "dokument": doc_url(r["dokument"]) if r.get("dokument") else None,
                    "kandydaci": [f"{FIREFLY_LINK}/transactions/show/{c}" for c in r.get("kandydaci", [])]})
    return out


def report_section(state):
    """The manual list as a section of a daily report: the offer `dokumenty` in module.yaml. The time is that
    of the last successful run, so a reader can tell an old section."""
    items = []
    for x in state.get("do_decyzji") or []:
        text = " ".join(str(x.get(k) or "") for k in ("data", "zrodlo", "kwota"))[:80]
        links = [{"name": "dokument", "url": x["dokument"]}] if x.get("dokument") else []
        links += [{"name": f"transakcja {i}", "url": u} for i, u in enumerate((x.get("kandydaci") or [])[:5], 1)]
        items.append({"text": f"{text}: {str(x.get('powod') or '')[:80]}", "links": links})
    n = max((state.get("liczby") or {}).get("do-decyzji", 0), len(items))
    title = "🧾 Dokumenty z poczty do decyzji w Firefly"
    return {"schema": 1, "ts": state.get("ts") or 0, "max_age": SECTION_MAX_AGE, "title": title,
            "footer": f"{title}: {n} (lista w pełnym raporcie)" if n else "", "count": n, "items": items,
            "hint": "Połączenie ręczne: edytuj transakcję w Firefly i wklej link do dokumentu w pole adresu "
                    "zewnętrznego (external URL)."}


def write_section(state):
    """A failure is only logged: the section then ages."""
    try:
        path = os.path.join(os.path.dirname(STATE_FILE), SECTION_FILE)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        save_json(path, report_section(state))
    except ERRORS as exc:
        log(f"sekcja raportu: {type(exc).__name__}: {str(exc)[:150]}")


def report(state):
    return [f"{x['data']} {x['zrodlo']} {x['kwota']}: {x['powod']} | {x['dokument'] or x['plik']} "
            f"{' '.join(x['kandydaci'])}".rstrip() for x in decisions(state)]


ERRORS = (OSError, ValueError, KeyError, TypeError, urllib.error.URLError)


def safe_run(matching=True):
    """One loop run. Never raises: the loop must reach the next sleep."""
    state = load_json(STATE_FILE, {})
    if matching:
        try:
            state, plan = run(state=state)
            for e, tx, _ in plan:
                log(f"{e['data']} {e['zrodlo']} -> transakcja {tx['id']}")
        except ERRORS as exc:
            state["blad"] = f"{type(exc).__name__}: {str(exc)[:150]}"
            log(f"błąd: {state['blad']}")
    # A loan without a contract gets its Paperless documents by the number (HOM-557),
    # before the sync, which then adds the link, tags and groups in the same run.
    try:
        import kredyty
        for line in kredyty.link_contracts(read_token(FIREFLY_TOKEN_FILE), read_token(PAPERLESS_TOKEN_FILE)):
            log(line)
    except (ImportError, *ERRORS) as exc:
        log(f"umowy kredytów: {type(exc).__name__}: {str(exc)[:150]}")
    # The sync runs even when matching failed: it also covers links pasted by hand.
    try:
        counts, plan, from_field = sync(read_token(FIREFLY_TOKEN_FILE), read_token(PAPERLESS_TOKEN_FILE))
        for line in plan:
            log(line)
        if counts["paperless_brak"]:
            log(f"Paperless: brak {counts['paperless_brak']} (dopasowanie-schemat.py)")
        if mark_linked(state, from_field):
            log("lista do decyzji: dokumenty połączone w Paperless")
        state.update(sync=counts, blad_sync=None)
    except ERRORS as exc:
        state["blad_sync"] = f"{type(exc).__name__}: {str(exc)[:150]}"
        log(f"błąd synchronizacji: {state['blad_sync']}")
    try:
        save_json(STATE_FILE, state)
    except OSError as exc:
        log(f"zapis stanu: {exc}")
    write_section(state)
    # Loans (HOM-540, HOM-1993): read-only in Firefly, own state file and the page behind the login.
    try:
        import kredyty
        kredyty.write(read_token(FIREFLY_TOKEN_FILE))
    except (ImportError, *ERRORS) as exc:
        log(f"kredyty: {type(exc).__name__}: {str(exc)[:150]}")
    import loans_page
    loans_page.write(log)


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
        counts, lines, _ = sync(read_token(FIREFLY_TOKEN_FILE), read_token(PAPERLESS_TOKEN_FILE), dry=True)
        print("\n".join(lines))
        print(json.dumps(counts, ensure_ascii=False))
    elif cmd == "raz":
        safe_run()
    elif cmd == "sync":
        safe_run(matching=False)
    elif cmd == "loop":
        import summary as published   # HOM-1993; own thread, so a long or failing run never stops it
        threading.Thread(target=published.publish_loop, args=(log,), daemon=True, name="publish").start()
        write_section(load_json(STATE_FILE, {}))   # the folder exists before the first run ends
        while True:
            safe_run()
            time.sleep(EVERY)
    else:
        print(__doc__)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
