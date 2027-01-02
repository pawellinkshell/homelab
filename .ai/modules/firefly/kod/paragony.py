#!/usr/bin/env python3
"""Receipts page „Paragony”: split receipt items with the partner and send them to Spliit
(HOM-332, stage 4 of HOM-149). Container `paragony` of the Firefly stack, stdlib only.

The page lives behind Firefly's login: `nakladka` (nginx) passes /homelab/paragony/ here only
with a valid Firefly session (auth_request → /profile), so it is the owner's alone, at home
(LAN :8100) and over Tailscale (`finanse`). This server has no published port.

Data:
- receipts and items: the store of the Paperless receipt step (HOM-331, paragony_krok.py),
  /paragony-baza/paragony.sqlite, read only; photos /paragony-baza/zdjecia/<document>.jpg;
- own store /stan/podzial.sqlite: the choice per item (wspólne / tylko ja / tylko partnerka),
  the suggestion per product name (last choice wins; a new product → wspólne) and what was sent
  to Spliit (expense id, photo name).

Split (podzial): the receipt total is what was paid. Item amounts already carry their own
discounts; lines of category „rabaty i kupony” and any gap between the items and the total are
spread over everyone in proportion to their items. Amounts in grosze; the partner's share is
rounded down, so the rounding remainder stays with the payer. Who paid is suggested
(suggest_payer, HOM-1248) and always confirmed by the owner before a send.
The arithmetic and the key guard run before every send live in split_engine.py (HOM-1282).

„Do Spliit”: the photo is copied to /spliit-paragony/<random name>.jpg (= /opt/spliit/paragony,
served by Spliit's `nakladka` as https://rozliczenia.tail5ef6d5.ts.net/paragony/<name>, so the
partner sees it through the `rozliczenia` node only), then Spliit's tRPC API (the contract its
own UI uses, superjson body {"json": …}) creates the expense with an id minted here and stored
first, or updates it when sent again: one expense per receipt, BY_AMOUNT split in grosze, paid
by the confirmed payer, items in the notes. Amounts changed in Spliit since the last send are
overwritten or accepted only by the owner's decision (HOM-1234). The Spliit group is a secret: /sekrety/spliit (`grupa=`).
A receipt with any shared or partner item gets the Firefly tag „wspólne z partnerką” on its
linked transaction (from the receipt step's Firefly link), now or once the link appears.

Amount (HOM-1283): with a linked transaction the final total is the bank's (final_split). A
difference above BANK_DIFF_MAX is „Do decyzji”: nothing is sent until the owner picks the bank's
amount or the receipt's.

Contract test (`paragony.py kontrakt`, also hourly in the service): in a separate test group
(`test=` in the secret) create, read, update, read, delete an expense with a document, and load
the test photo through /_next/image. The result is /stan/kontrakt.json; /zdrowie answers 200
only while the last test passed (Gatus → Homepage), so a Spliit update that changes the
contract shows up red.

Nightly reconciliation (HOM-1233): the background loop starts reconciliation.py once a day; the list
page shows its result from /stan/reconciliation.json.

Settlements (HOM-2099): /rozliczenia records money given back, in cash or by transfer, as its own row and
then as a reimbursement in Spliit with an id minted here (settle), shows whether Spliit still has it, and
makes the statement file for the partner (statement.py). Every write to Spliit is confirmed first.

Usage: paragony.py [serwer] | kontrakt | grupy | grupa-testowa | wyslij DOKUMENT
"""
import datetime
import decimal
import hashlib
import html
import itertools
import json
import math
import os
import re
import secrets
import shutil
import sqlite3
import struct
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import zlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import loans_page  # noqa: E402
import split_engine  # noqa: E402
import statement  # noqa: E402

BAZA_PARAGONOW = os.environ.get("PARAGONY_BAZA", "/paragony-baza/paragony.sqlite")
ZDJECIA = os.environ.get("PARAGONY_ZDJECIA", "/paragony-baza/zdjecia")
SPLIIT_ZDJECIA = os.environ.get("PARAGONY_SPLIIT_ZDJECIA", "/spliit-paragony")
STAN = os.environ.get("PARAGONY_STAN", "/stan")
SPLIIT = os.environ.get("PARAGONY_SPLIIT_URL", "http://192.168.51.12:8120")
SPLIIT_PUBLICZNY = "https://rozliczenia.tail5ef6d5.ts.net"   # fixed: nakladka of Spliit matches this host
SPLIIT_LAN = os.environ.get("PARAGONY_SPLIIT_LAN", "https://lab.home:8120")
FIREFLY = os.environ.get("PARAGONY_FIREFLY_URL", "http://app:8080")
PAPERLESS_LAN = os.environ.get("PARAGONY_PAPERLESS_LAN", "http://192.168.51.12:8000")
PAPERLESS_TS = os.environ.get("PARAGONY_PAPERLESS_TS", "https://docs.tail5ef6d5.ts.net")
SEKRET_SPLIIT = os.environ.get("PARAGONY_SEKRET_SPLIIT", "/sekrety/spliit")
SEKRET_FIREFLY = os.environ.get("PARAGONY_SEKRET_FIREFLY", "/sekrety/firefly")
JS = os.environ.get("PARAGONY_JS", "/app/paragony.js")
PARTNERKA = os.environ.get("PARAGONY_PARTNERKA", "").strip()   # page label, name prefix in Spliit; compose requires it
PREFIX = "/homelab/paragony"
PORT = int(os.environ.get("PARAGONY_PORT", "8080"))
TAG = "wspólne z partnerką"
# HOM-532: a receipt in another currency goes to Spliit in PLN with the original amount and rate.
# eb_sync.py tags its own NBP estimate this way: that amount is not what the bank charged.
KURS_SZACOWANY = "kurs-szacowany"
NBP = "https://api.nbp.pl/api/exchangerates/rates/a/{kod}/{od}/{do}/?format=json"
GRANICA_NBP = decimal.Decimal("0.10")   # a PLN payment without foreign fields: at most ±10% off NBP
KOREKTA_DNI = 45                  # days after the receipt date that korekty_walut keeps looking
BANK_DIFF_MAX = 100               # HOM-1283: hundredths of the receipt currency; above it the owner decides
RABATY = "rabaty i kupony"        # category of receipt-wide discounts (paragon_odczyt.DISCOUNTS)
WYBORY = ("w", "j", "k")          # wspólne, tylko ja, tylko partnerka
DOMYSLNY = "w"
# HOM-1247: deposit lines (paragon_odczyt.CATEGORIES) default to POZA, out of the split: the
# deposit comes back to the payer. Kept packaging is a cost and takes a normal choice.
KAUCJA = "kaucja i opakowania"
POZA = "x"                        # oddane / do zwrotu: not in the amount to settle
KOREKTA_MAX = 10_000_000          # grosze, either sign
PLATNOSCI = ("gotowka", "konto")  # which one holds when a cash receipt has a bank transaction
# HOM-1248: who paid; the value is the name of that person in podzial().
PAYERS = {"owner": "ja", "partner": "partnerka"}
WAITING_DAYS_PLN = 10             # HOM-1284: days after the purchase that the bank's amount may take;
WAITING_DAYS_FOREIGN = 14         # later the owner decides
NEAREST_DAYS_BEFORE = 5           # a payment booked before the date read from the receipt
# Firefly account ids that are shared or the partner's: a payment from them does not say who paid.
SHARED_ACCOUNTS = {x.strip() for x in os.environ.get("PARAGONY_SHARED_ACCOUNTS", "").split(",") if x.strip()}
METHODS = {"cash": "gotówka", "transfer": "przelew"}   # HOM-2099: how money was given back
SETTLEMENT_MAX = 10_000_000       # grosze in one settlement; only a guard against a typing error
SPLIIT_PAYMENT = 1                # Spliit category „Payment”
CO_ILE_FIREFLY = 600              # s between checks for Firefly links of sent receipts
CO_ILE_TEST = 3600                # s between contract tests
CO_ILE_GRUPY = 300                # s between group summaries for the Homepage tile (HOM-541)
NA_STRONE = 100                   # expenses per groups.expenses.list page
MAX_STRON = 50                    # pages per group (5000 expenses)
TEST_WAZNY = 3 * 3600             # s: an older passed test makes /zdrowie red as well
PASS_INTERVAL = 600               # HOM-2102: s from the end of one pass of `terminy` to the next (TERMINY_CO_ILE)
PASS_LATE = 1800                  # s after the expected start; a pass may read several scans and documents
PASS_RUNNING = "właśnie trwa albo zaraz się zacznie"   # the same words in countdown.js
BALANCE_MAX_AGE = 3600            # HOM-2103: s; the group summary is written about every 10 minutes
RECONCILIATION_HOUR = 6           # local time: after the bank pull (05:30), before the phone report (07:00)
RECONCILIATION_MAX_AGE = 36 * 3600   # s; also sent as max_age of the report section
SECTION_FILE = "raport/uzgodnienie.json"   # under STAN; a folder of its own, because the whole folder is offered
TEST_ZDJECIE = "test-paragony-0000000000000000.png"
NOTATKA_MAX = 5000
TIMEOUT = 30
ALFABET = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789_-"
# Receipt category → Spliit category id (seeded categories of Spliit; 0 = General).
KATEGORIE_SPLIIT = {
    "alkohol": 10, "gastronomia": 8, "chemia domowa": 14, "kosmetyki i higiena": 14,
    "dom i wyposażenie": 14, "paliwo i auto": 31, "leki i zdrowie": 25, "odzież i obuwie": 21,
    "elektronika": 12, "zwierzęta": 17, "dziecko": 20, "usługi": 19,
}
SPOZYWCZE = {"pieczywo", "nabiał i jaja", "mięso i wędliny", "ryby", "owoce i warzywa",
             "produkty sypkie i przetwory", "mrożonki", "dania gotowe", "słodycze i przekąski",
             "napoje", "kawa i herbata"}
SCHEMAT = """
CREATE TABLE IF NOT EXISTS wybory (
  dokument INTEGER NOT NULL, nr INTEGER NOT NULL, klucz TEXT NOT NULL, wybor TEXT NOT NULL,
  PRIMARY KEY (dokument, nr));
CREATE TABLE IF NOT EXISTS podpowiedzi (klucz TEXT PRIMARY KEY, wybor TEXT NOT NULL, zmieniono TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS wyslane (
  dokument INTEGER PRIMARY KEY,
  expense_id TEXT NOT NULL,          -- minted here before the first create: a retry never duplicates
  zdjecie TEXT NOT NULL,             -- file name in /opt/spliit/paragony
  stan TEXT NOT NULL,                -- nowy (create not confirmed yet) | wyslano
  kwota_gr INTEGER, ja_gr INTEGER, partnerka_gr INTEGER,
  wyslano TEXT, firefly_tag INTEGER NOT NULL DEFAULT 0, blad TEXT);
CREATE TABLE IF NOT EXISTS opcje (     -- HOM-1247, per receipt
  dokument INTEGER PRIMARY KEY, korekta_gr INTEGER NOT NULL DEFAULT 0, korekta_opis TEXT,
  platnosc TEXT);                      -- NULL | gotowka | konto
-- HOM-1248: the confirmed payer; not a column of opcje, a rolled-back version inserts four values there
CREATE TABLE IF NOT EXISTS payers (
  dokument INTEGER PRIMARY KEY, payer TEXT);  -- owner | partner; no row or NULL = not confirmed
CREATE TABLE IF NOT EXISTS cards (     -- HOM-1248: whose card, from the last confirmed payer
  last4 TEXT PRIMARY KEY, payer TEXT NOT NULL, changed TEXT NOT NULL);
-- HOM-1283, grosze of the receipt currency: the last amount read from Firefly (valid only for this tx;
-- NULL = it gives none) and the owner's choice (valid only while both amounts are the same)
CREATE TABLE IF NOT EXISTS bank_amounts (
  dokument INTEGER PRIMARY KEY, tx TEXT NOT NULL, bank_gr INTEGER);
CREATE TABLE IF NOT EXISTS amount_choices (
  dokument INTEGER PRIMARY KEY, choice TEXT NOT NULL, bank_gr INTEGER NOT NULL, receipt_gr INTEGER NOT NULL);
-- HOM-1284: the owner decided not to wait for the bank's amount
CREATE TABLE IF NOT EXISTS without_bank (dokument INTEGER PRIMARY KEY, decided TEXT NOT NULL);
-- HOM-2099: money given back. Stored before the create in Spliit, `sent` only after it was read back
CREATE TABLE IF NOT EXISTS settlements (
  expense_id TEXT PRIMARY KEY,       -- also the id in Spliit: a retry never makes a second reimbursement
  day TEXT NOT NULL, amount_gr INTEGER NOT NULL,
  method TEXT NOT NULL,              -- cash | transfer
  payer TEXT NOT NULL,               -- owner | partner: who gave the money
  state TEXT NOT NULL,               -- new | sent | cancelled
  created TEXT NOT NULL, sent TEXT, error TEXT);
CREATE TABLE IF NOT EXISTS statements (   -- the last hash of every statement file made
  id INTEGER PRIMARY KEY, created TEXT NOT NULL, hash TEXT NOT NULL, entries INTEGER NOT NULL);
-- HOM-2101: the owner said these two similar receipts are two purchases (first < second)
CREATE TABLE IF NOT EXISTS separate_purchases (
  first INTEGER NOT NULL, second INTEGER NOT NULL, decided TEXT NOT NULL, PRIMARY KEY (first, second));
"""
# Columns added later; baza() adds the missing ones to an existing store.
# HOM-532: NULL (same currency) | firefly | nbp (provisional) | nbp-ready (bank amount known, the owner
# has not sent it yet, HOM-1232) | nbp-final (the bank gives no amount or the owner does not wait, HOM-1284)
# HOM-1234: snapshot = JSON {"sent": the `wyslano` it belongs to, "state": amount_state() last written,
# "accepted": the state in Spliit the owner accepted since (HOM-1233), if any}
# HOM-1283: amount_source = where the amount sent comes from: bank | receipt | nbp-estimate (provisional) |
# nbp (final) | spliit (accepted there); NULL = sent by an older version
KOLUMNY = {"wyslane": {"kurs_zrodlo": "TEXT", "snapshot": "TEXT", "amount_source": "TEXT"}}
# A receipt key is the Paperless document id, + n * KEY_STEP for the next receipts of the same
# document (HOM-1246; written by paragony_krok.py of the Paperless stack).
KEY_STEP = 1_000_000
blokada = threading.Lock()
FIREFLY_ERRORS = (OSError, ValueError, KeyError, TypeError, decimal.InvalidOperation)   # URLError is an OSError
poza_granica = set()              # (receipt, grosze) already logged as off the NBP bound


class Blad(Exception):
    """An error the page shows to the owner as it is (Polish)."""


class NeedsConfirmation(Blad):
    """The receipt is flagged do_sprawdzenia or may be a duplicate (HOM-2101); `reasons` is what the owner has to accept (HOM-1232)."""

    def __init__(self, reasons):
        super().__init__("Paragon do sprawdzenia: " + ("; ".join(reasons) or "brak podanego powodu") + ".")
        self.reasons = reasons


class SpliitChanged(Blad):
    """The amounts in Spliit are not what this page wrote last; the owner accepts or overwrites (HOM-1234)."""

    def __init__(self, lines, state):
        super().__init__("Wydatek w Spliit zmienił się od ostatniej wysyłki.")
        self.lines, self.state = lines, state


class SettlementQuestion(Blad):
    """`lines` = the payment and the balance before and after it, for the owner to confirm (HOM-2099)."""

    def __init__(self, lines):
        super().__init__("Potwierdź rozliczenie.")
        self.lines = lines


class SpliitBlad(Blad):
    def __init__(self, tekst, kod=None):
        super().__init__(tekst)
        self.kod = kod


def log(tekst):
    print(f"{datetime.datetime.now():%F %T} paragony: {tekst}", flush=True)


def zl(gr, waluta="PLN"):
    znak = "-" if gr < 0 else ""
    return f"{znak}{abs(gr) // 100},{abs(gr) % 100:02d} {'zł' if waluta == 'PLN' else waluta}"


def teraz():
    return datetime.datetime.now().isoformat(timespec="seconds")


def today():
    return datetime.date.today()


def nowe_id(n=21):
    return "".join(secrets.choice(ALFABET) for _ in range(n))


# --- stores ---------------------------------------------------------------------------------

def baza_paragonow(path=None):
    """Read-only connection to the receipt step's store (it may be written meanwhile)."""
    path = path or BAZA_PARAGONOW
    if not os.path.exists(path):
        raise Blad("Brak bazy paragonów: automat paragonów (HOM-331) jeszcze nic nie zapisał.")
    db = sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=10)
    db.row_factory = sqlite3.Row
    return db


def baza(path=None):
    path = path or os.path.join(STAN, "podzial.sqlite")
    db = sqlite3.connect(path, timeout=10)
    db.row_factory = sqlite3.Row
    db.executescript(SCHEMAT)
    for tabela, kolumny in KOLUMNY.items():
        jest = {r["name"] for r in db.execute(f"PRAGMA table_info({tabela})")}
        for nazwa, typ in kolumny.items():
            if nazwa not in jest:
                db.execute(f"ALTER TABLE {tabela} ADD COLUMN {nazwa} {typ}")
    db.commit()
    return db


def paragony(dbp, db, limit=200):
    """Receipts newest first, with the Spliit state."""
    wysl = {r["dokument"]: dict(r) for r in db.execute("SELECT * FROM wyslane")}
    out = []
    for r in dbp.execute("SELECT p.*, (SELECT COUNT(*) FROM pozycje z WHERE z.dokument = p.dokument) n"
                         " FROM paragony p WHERE czy_paragon = 1"
                         " ORDER BY COALESCE(NULLIF(data, ''), substr(odczytano, 1, 10)) DESC, dokument DESC"
                         " LIMIT ?", (limit,)):
        out.append(dict(r, wyslane=wysl.get(r["dokument"])))
    return out


def paragon(dbp, doc_id):
    rec = dbp.execute("SELECT * FROM paragony WHERE dokument = ? AND czy_paragon = 1", (doc_id,)).fetchone()
    if not rec:
        raise Blad(f"Nie ma odczytanego paragonu #{doc_id}.")
    poz = [dict(r) for r in dbp.execute("SELECT * FROM pozycje WHERE dokument = ? ORDER BY nr", (doc_id,))]
    return dict(rec), poz


# --- possible duplicates, receipts of one PDF (HOM-2101) ------------------------------------

def possible_duplicates(dbp, db, decided=True):
    """{receipt: [receipts that may be the same purchase]}: equal total and currency, and the same day,
    or the same shop when a day is missing. The same file is caught earlier by its checksum (HOM-338).
    decided=False keeps the pairs the owner called separate purchases."""
    separate = {tuple(r) for r in db.execute("SELECT first, second FROM separate_purchases")} if decided else set()
    by_total = {}
    for r in dbp.execute("SELECT * FROM paragony WHERE czy_paragon = 1 AND suma_gr != 0 ORDER BY dokument"):
        r = dict(r)
        by_total.setdefault((r["suma_gr"], currency_of(r)), []).append(r)
    out = {}
    for group in by_total.values():
        for a, b in itertools.combinations(group, 2):
            if (a["dokument"], b["dokument"]) in separate:
                continue
            shop_a, shop_b = (" ".join((r["sklep"] or "").split()).casefold() for r in (a, b))
            if a["data"] == b["data"] if a["data"] and b["data"] else shop_a == shop_b != "":
                out.setdefault(a["dokument"], []).append(b)
                out.setdefault(b["dokument"], []).append(a)
    return out


def duplicate_text(db, other):
    """One possible duplicate for the owner, with its state in Spliit: a confirmation given for this
    text no longer holds when that state changes."""
    w = db.execute("SELECT stan FROM wyslane WHERE dokument = ?", (other["dokument"],)).fetchone()
    state = "nie wysłany" if not w else "jest w Spliit" if w["stan"] == "wyslano" else "może już być w Spliit"
    day = f"{data_paragonu(other):%d.%m.%Y}" if other["data"] else "bez daty"
    return f"{other['sklep'] or '?'}, {day}, {zl(other['suma_gr'], currency_of(other))} (#{other['dokument']}, {state})"


def mark_separate(db, dbp, doc_id, other):
    """The owner: these two receipts are two purchases. Only for a pair the page can show."""
    if type(other) is not int or other not in [r["dokument"] for r in
                                               possible_duplicates(dbp, db, decided=False).get(doc_id, [])]:
        raise Blad("Ten paragon nie jest już możliwym duplikatem. Odśwież stronę.")
    with db:
        db.execute("INSERT OR IGNORE INTO separate_purchases VALUES (?,?,?)", (*sorted((doc_id, other)), teraz()))
    return {"separate": other}


def pdf_receipts(dbp):
    """{Paperless document: [its receipts in page order]} for documents with more than one receipt."""
    out = {}
    for r in dbp.execute("SELECT * FROM paragony WHERE czy_paragon = 1 ORDER BY dokument"):
        out.setdefault(r["dokument"] % KEY_STEP, []).append(dict(r))
    return {d: sorted(rs, key=lambda r: r.get("strona") or 1) for d, rs in out.items() if len(rs) > 1}


def pdf_position(doc_id, receipts):
    """„paragon 1 z 2 w tym PDF”."""
    return f"paragon {[r['dokument'] for r in receipts].index(doc_id) + 1} z {len(receipts)} w tym PDF"


def wybory(db, doc_id, pozycje):
    """{nr: choice}: saved for this receipt, else the suggestion for the product, else wspólne."""
    zapisane = {r["nr"]: r["wybor"] for r in db.execute("SELECT nr, wybor FROM wybory WHERE dokument = ?", (doc_id,))}
    out = {}
    for p in pozycje:
        if p["kategoria"] == RABATY:
            continue
        if p["nr"] in zapisane:
            out[p["nr"]] = zapisane[p["nr"]]
        elif p["kategoria"] == KAUCJA:
            out[p["nr"]] = POZA
        else:
            r = db.execute("SELECT wybor FROM podpowiedzi WHERE klucz = ?", (p["klucz"],)).fetchone()
            out[p["nr"]] = r["wybor"] if r else DOMYSLNY
    return out


def zapisz_wybory(db, doc_id, pozycje, nowe):
    """Store the choices of a receipt and remember them as suggestions for the product names."""
    znane = {p["nr"]: p for p in pozycje if p["kategoria"] != RABATY}
    with db:
        for nr, w in nowe.items():
            nr = int(nr)
            kaucja = nr in znane and znane[nr]["kategoria"] == KAUCJA
            if nr not in znane or not (w in WYBORY or (w == POZA and kaucja)):
                raise Blad(f"Zły wybór dla pozycji {nr}.")
            db.execute("INSERT OR REPLACE INTO wybory VALUES (?,?,?,?)", (doc_id, nr, znane[nr]["klucz"], w))
            if not kaucja:     # a crate kept once must not keep the next one
                db.execute("INSERT OR REPLACE INTO podpowiedzi VALUES (?,?,?)", (znane[nr]["klucz"], w, teraz()))


def sprawdz_opcje(nowe):
    """The checked subset of {"korekta": {"gr", "opis"}, "platnosc", "payer",
    "amount": {"choice", "bank", "receipt"}, "without_bank"} from the page."""
    out = {}
    if not isinstance(nowe, dict):
        raise Blad("Złe opcje.")
    if "korekta" in nowe:
        k = nowe["korekta"] or {}
        gr, opis = k.get("gr", 0) if isinstance(k, dict) else None, (k.get("opis") or "") if isinstance(k, dict) else ""
        if type(gr) is not int or abs(gr) > KOREKTA_MAX or not isinstance(opis, str) or len(opis) > 200:
            raise Blad("Zła korekta (kwota w groszach, opis do 200 znaków).")
        out["korekta"], out["opis"] = gr, opis.strip()
    if "platnosc" in nowe:
        if nowe["platnosc"] not in PLATNOSCI + (None,):
            raise Blad("Zły wybór płatności.")
        out["platnosc"] = nowe["platnosc"]
    if "payer" in nowe:
        if nowe["payer"] not in (*PAYERS, None):
            raise Blad("Zły wybór płatnika.")
        out["payer"] = nowe["payer"]
    if "amount" in nowe:
        a = nowe["amount"]
        if (not isinstance(a, dict) or a.get("choice") not in ("bank", "receipt")
                or type(a.get("bank")) is not int or type(a.get("receipt")) is not int):
            raise Blad("Zły wybór kwoty.")
        out["amount"] = {k: a[k] for k in ("choice", "bank", "receipt")}
    if "without_bank" in nowe:
        if type(nowe["without_bank"]) is not bool:
            raise Blad("Zła decyzja o czekaniu na bank.")
        out["without_bank"] = nowe["without_bank"]
    return out


def opcje(db, doc_id, nowe=None):
    """{"korekta", "opis", "platnosc", "payer", "amount", "without_bank"} saved for a receipt, overridden
    by checked `nowe`."""
    r = db.execute("SELECT * FROM opcje WHERE dokument = ?", (doc_id,)).fetchone()
    out = {"korekta": r["korekta_gr"], "opis": r["korekta_opis"] or "", "platnosc": r["platnosc"]} if r else \
        {"korekta": 0, "opis": "", "platnosc": None}
    r = db.execute("SELECT payer FROM payers WHERE dokument = ?", (doc_id,)).fetchone()
    out["payer"] = r["payer"] if r else None
    r = db.execute("SELECT choice, bank_gr bank, receipt_gr receipt FROM amount_choices WHERE dokument = ?",
                   (doc_id,)).fetchone()
    out["amount"] = dict(r) if r else None
    out["without_bank"] = bool(db.execute("SELECT 1 FROM without_bank WHERE dokument = ?", (doc_id,)).fetchone())
    return dict(out, **sprawdz_opcje(nowe or {}))


def zapisz_opcje(db, doc_id, nowe):
    op = opcje(db, doc_id, nowe)
    with db:
        db.execute("INSERT OR REPLACE INTO opcje VALUES (?,?,?,?)", (doc_id, op["korekta"], op["opis"], op["platnosc"]))
        db.execute("INSERT OR REPLACE INTO payers VALUES (?,?)", (doc_id, op["payer"]))
        if op["amount"]:
            db.execute("INSERT OR REPLACE INTO amount_choices VALUES (?,?,?,?)",
                       (doc_id, *(op["amount"][k] for k in ("choice", "bank", "receipt"))))
        if op["without_bank"]:
            db.execute("INSERT OR IGNORE INTO without_bank VALUES (?,?)", (doc_id, teraz()))
        else:
            db.execute("DELETE FROM without_bank WHERE dokument = ?", (doc_id,))
    return op


def gotowka_z_kontem(rec):
    """A2: the receipt says cash, yet a bank transaction is linked."""
    return rec.get("platnosc") == "gotówka" and bool(rec.get("firefly_tx"))


def sprzecznosc(rec, op):
    """The A2 conflict while nobody chose which payment holds (a partner's payment settles it)."""
    return gotowka_z_kontem(rec) and not op["platnosc"] and op["payer"] != "partner"


def obowiazujaca(rec, op):
    """The receipt as it holds: with cash chosen or the partner as payer the bank link is ignored
    (no rate, no tag)."""
    # shortcut: also for a partner's payment from SHARED_ACCOUNTS, keep the link when such an account exists
    return dict(rec, firefly_tx=None) if op["platnosc"] == "gotowka" or op["payer"] == "partner" else rec


# --- waiting for the bank (HOM-1284) --------------------------------------------------------

def currency_of(rec):
    return str(rec.get("waluta") or "PLN").upper()


def waiting_days(rec):
    return WAITING_DAYS_PLN if currency_of(rec) == "PLN" else WAITING_DAYS_FOREIGN


def bank_may_come(rec, op):
    """Whether a bank transaction of the owner can still give the amount: not for cash or the partner's payment."""
    if op["platnosc"] == "gotowka" or op["payer"] == "partner":
        return False
    return rec.get("platnosc") != "gotówka" or bool(rec.get("firefly_tx"))


def waiting(rec, op, w, suggested=None, day=None):
    """None, or {"overdue", "decided", "text"} while the amount of a receipt the owner paid is still
    without the bank's one. w = its row in wyslane (None = judge the receipt as not sent), suggested =
    the payer to assume while nobody is chosen."""
    sent = w if w and w["stan"] == "wyslano" else None
    source = sent and sent["kurs_zrodlo"]
    provisional = source == "nbp" or (source == "nbp-final" and op["without_bank"])
    if (op["payer"] or ("owner" if sent else suggested)) != "owner" or not bank_may_come(rec, op):
        return None
    if not provisional and (rec.get("firefly_tx") or source or (sent and sent["amount_source"] == "spliit")):
        return None
    days, bought = waiting_days(rec), data_paragonu(rec)
    overdue = ((day or today()) - bought).days > days
    if op["without_bank"]:
        text = "Nie czekam na kwotę z banku. Gdy bank ją jednak poda, obowiązuje kwota z banku."
    elif overdue:
        text = f"Do decyzji: od zakupu minęło ponad {days} dni, a kwoty z banku nie ma w Firefly."
    else:
        text = f"Czekam na kwotę z banku do {bought + datetime.timedelta(days=days):%d.%m.%Y} ({days} dni od zakupu)."
    return {"overdue": overdue, "decided": op["without_bank"], "text": text}


def page_waiting(rec, op, w, suggested=None):
    """waiting() for the receipt page: also when only the next send would ask, as wyslij() judges the
    receipt without its row."""
    return waiting(rec, op, w, suggested) or waiting(rec, op, None, suggested)


# --- payer (HOM-1248) -----------------------------------------------------------------------

def known_cards(db):
    """{last 4 digits: payer} learned from confirmed payers."""
    return {r["last4"]: r["payer"] for r in db.execute("SELECT last4, payer FROM cards")}


def remember_card(db, rec, payer):
    """The payer the owner confirmed for a card receipt becomes the suggestion for that card."""
    if payer and rec.get("card_last4"):
        with db:
            db.execute("INSERT OR REPLACE INTO cards VALUES (?,?,?)", (rec["card_last4"], payer, teraz()))


def payment_info(rec, op):
    """How the receipt was paid and where that is known from (Polish)."""
    if op["platnosc"]:
        return ("gotówka" if op["platnosc"] == "gotowka" else "z konta") + " (Twój wybór)"
    kind = rec.get("platnosc")
    if kind and kind != "nieznana":
        card = f" •{rec['card_last4']}" if rec.get("card_last4") else ""
        return f"{kind}{card} (z paragonu)"
    return "z konta (z transakcji w Firefly)" if rec.get("firefly_tx") else "nieznana (paragon jej nie podaje)"


def on_shared_account(rec, opener=urllib.request.urlopen):
    """Whether the linked transaction comes from SHARED_ACCOUNTS; None = Firefly did not say."""
    if not SHARED_ACCOUNTS or not rec.get("firefly_tx"):
        return False
    try:
        g = firefly(f"transactions/{int(rec['firefly_tx'])}", opener=opener)
        return any(str(t["source_id"]) in SHARED_ACCOUNTS for t in g["data"]["attributes"]["transactions"])
    except (urllib.error.URLError, OSError, ValueError, KeyError, TypeError) as e:
        log(f"Firefly #{rec.get('dokument')}: {type(e).__name__}: {str(e)[:120]}")
        return None


def suggest_payer(rec, cards, day=None, shared=False):
    """{"payer": owner | partner | None, "discrepancy", "text"}: only a suggestion, None = the owner
    has to choose. A missing transaction is a discrepancy only for a card known as the owner's."""
    def out(payer, text, discrepancy=False):
        return {"payer": payer, "discrepancy": discrepancy, "text": text}
    kind, last4 = rec.get("platnosc"), rec.get("card_last4")
    card = cards.get(last4) if last4 else None
    if rec.get("firefly_tx"):
        if kind == "gotówka":
            return out(None, "Paragon mówi „gotówka”, a w Firefly jest transakcja z konta. Wybierz, kto zapłacił.")
        if card == "partner":
            return out(None, f"Karta •{last4} należy do: {PARTNERKA}, a w Firefly jest transakcja z konta. Wybierz, kto zapłacił.")
        if shared is None:
            return out(None, "Nie udało się sprawdzić w Firefly, z którego konta jest transakcja. Wybierz, kto zapłacił.")
        if shared:
            return out(None, "Transakcja jest z konta wspólnego albo partnerki. Wybierz, kto zapłacił.")
        return out("owner", "Podpowiedź: Ty, bo w Firefly jest transakcja z Twojego konta.")
    if kind == "gotówka":
        return out("owner", "Podpowiedź: Ty, gotówką (gotówka nie ma transakcji w Firefly).")
    if card == "partner":
        return out("partner", f"Podpowiedź: {PARTNERKA}, bo to jej karta •{last4}.")
    days = waiting_days(rec)
    in_time = ((day or today()) - data_paragonu(rec)).days <= days
    if card == "owner":
        if in_time:
            return out("owner", f"Podpowiedź: Ty, bo to Twoja karta •{last4}. Transakcji w Firefly jeszcze nie ma.")
        return out("owner", f"Podpowiedź: Ty, bo to Twoja karta •{last4}, ale w Firefly brakuje transakcji.", True)
    if in_time:
        return out(None, f"Nie ma jeszcze transakcji w Firefly (czekam {days} dni od zakupu). Możesz już wybrać, kto zapłacił.")
    return out(None, "Brak transakcji w Firefly: wybierz, kto zapłacił.")


# --- split ----------------------------------------------------------------------------------

def receipt_total(rec, items):
    return rec.get("suma_gr") or sum(i["kwota_gr"] or 0 for i in items)


def podzial(rec, pozycje, wyb, korekta=0, payer=None):
    """Amounts in grosze: {"kwota", "ja", "partnerka", "sumy": {w, j, k}, "rabat", "kaucja",
    "korekta", "paragon"}. paragon = the receipt total (sum of items when the total is missing);
    kwota = paragon - deposits out of the split (kaucja) + korekta, the amount to settle;
    rabat = receipt-wide discounts and reading gaps, spread proportionally like korekta. The rounding
    remainder stays with the payer (the owner while nobody is chosen)."""
    sumy = dict.fromkeys(WYBORY + (POZA,), 0)
    for p in pozycje:
        if p["kategoria"] == RABATY:
            continue
        sumy[wyb.get(p["nr"], DOMYSLNY)] += p["kwota_gr"] or 0
    kaucja = sumy.pop(POZA)
    baza_ = sum(sumy.values())
    paragon_ = receipt_total(rec, pozycje)
    kwota = paragon_ - kaucja + korekta
    if baza_ <= 0 or kwota <= 0:
        raise Blad("Paragon bez kwoty do podziału.")
    # the other person: own items plus half of the shared ones, scaled to what was paid; rounded down
    osoby = {"w": ("ja", "partnerka"), "j": ("ja",), "k": ("partnerka",)}
    try:
        udz = split_engine.split_items(kwota, [(sumy[c], osoby[c]) for c in WYBORY if sumy[c]],
                                       ("ja", "partnerka"), PAYERS[payer or "owner"])
    except split_engine.SplitError as e:
        raise Blad(f"Nie umiem podzielić paragonu ({e}).")
    return {"kwota": kwota, "ja": udz["ja"], "partnerka": udz["partnerka"], "sumy": sumy,
            "rabat": kwota - korekta - baza_, "kaucja": kaucja, "korekta": korekta, "paragon": paragon_}


def final_amount(rec, items, op, bank):
    """Which total holds (HOM-1283): {"bank", "receipt", "currency", "source": bank | receipt, "open"}.
    bank = what Firefly booked in the receipt currency, or None. open = the owner has to choose; until
    then the receipt total is shown. A correction may already hold the difference, so with one any
    difference is open."""
    receipt = receipt_total(rec, items)
    if not obowiazujaca(rec, op).get("firefly_tx"):
        bank = None
    source, open_, chosen = "bank" if bank is not None else "receipt", False, op.get("amount")
    if bank not in (None, receipt):
        if chosen and (chosen["bank"], chosen["receipt"]) == (bank, receipt):
            source = chosen["choice"]
        elif abs(bank - receipt) > BANK_DIFF_MAX or op["korekta"]:
            source, open_ = "receipt", True
    return {"bank": bank, "receipt": receipt, "currency": currency_of(rec),
            "source": source, "open": open_}


def amount_question(amount):
    return (f"Do decyzji: w Firefly {zl(amount['bank'], amount['currency'])}, "
            f"na paragonie {zl(amount['receipt'], amount['currency'])}")


def final_split(rec, items, choices, op, bank):
    """podzial() of the total that holds, with final_amount() under "amount"."""
    amount = final_amount(rec, items, op, bank)
    split = podzial(dict(rec, suma_gr=amount[amount["source"]]), items, choices, op["korekta"], op["payer"])
    return dict(split, amount=amount)


def kategoria_spliit(pozycje):
    sumy = {}
    for p in pozycje:
        if (p["kwota_gr"] or 0) <= 0:
            continue
        k = 9 if p["kategoria"] in SPOZYWCZE else KATEGORIE_SPLIIT.get(p["kategoria"], 0)
        sumy[k] = sumy.get(k, 0) + p["kwota_gr"]
    return max(sumy, key=lambda k: (sumy[k], -k)) if sumy else 0


def data_paragonu(rec):
    d = rec.get("data") or (rec.get("odczytano") or "")[:10]
    try:
        return datetime.date.fromisoformat(d)
    except ValueError:
        return datetime.date.today()


def tytul(rec):
    sklep = re.sub(r"\s+", " ", (rec.get("sklep") or "Paragon")).strip()[:150] or "Paragon"
    return f"{sklep} {data_paragonu(rec):%d.%m.%Y}"


def notatka(rec, pozycje, wyb, podz, ja, partnerka, url, waluta=None, opis="", payer=None):
    """Notes of the Spliit expense: the split and the items by choice, then the photo link.
    With `waluta` (HOM-532) podz is in PLN and the items stay in the receipt currency."""
    wal = waluta["originalCurrency"] if waluta else "PLN"
    paid_by = partnerka if payer == "partner" else ja
    linie = [f"Paragon: {rec.get('sklep') or '?'}, {data_paragonu(rec):%d.%m.%Y}, {zl(podz['kwota'])}, płaci {paid_by}.",
             f"Podział: {ja} {zl(podz['ja'])}, {partnerka} {zl(podz['partnerka'])}."]
    if waluta:
        skad = ("kwota ściągnięta z konta (płatność we Firefly)" if waluta["zrodlo"] == "firefly"
                else f"kurs średni NBP z {waluta['dzien']}" + (", do poprawki po wyciągu" if waluta["zrodlo"] == "nbp" else ""))
        linie.insert(1, f"Waluta: {zl(waluta['originalAmount'], wal)} po kursie "
                        f"{waluta['conversionRate']:.4f} = {zl(podz['kwota'])} ({skad}).")
    amount = podz.get("amount")
    if amount and amount["bank"] not in (None, amount["receipt"]):
        linie.append(f"Kwota z banku {zl(amount['bank'], wal)}, na paragonie {zl(amount['receipt'], wal)}: "
                     f"rozliczona kwota {'z banku' if amount['source'] == 'bank' else 'z paragonu'}.")
    for kod, naglowek in (("w", "Wspólne (po połowie)"), ("k", f"Tylko {partnerka}"), ("j", f"Tylko {ja}")):
        lista = [p for p in pozycje if p["kategoria"] != RABATY and wyb.get(p["nr"], DOMYSLNY) == kod]
        if lista:
            linie += ["", naglowek + ":"] + [f"- {p['nazwa']} {zl(p['kwota_gr'] or 0, wal)}" for p in lista]
    if podz["rabat"]:
        linie += ["", f"Rabaty na cały paragon i różnice: {zl(podz['rabat'], wal)} (podzielone proporcjonalnie)."]
    if podz.get("kaucja"):
        linie += ["", f"Kaucja poza podziałem: {zl(podz['kaucja'], wal)} (opakowania oddane, zwrot dla {paid_by})."]
    if podz.get("korekta"):
        linie += ["", f"Korekta: {zl(podz['korekta'], wal)}" + (f" ({opis})" if opis else "") + " (podzielona proporcjonalnie)."]
    stopka = ["", f"Zdjęcie paragonu: {url}"]
    tekst = "\n".join(linie)
    zapas = NOTATKA_MAX - len("\n".join(stopka)) - 2
    if len(tekst) > zapas:
        tekst = tekst[:zapas - 2] + " …"
    return tekst + "\n" + "\n".join(stopka)


# --- images ---------------------------------------------------------------------------------

def wymiary(dane):
    """(width, height) of a JPEG or PNG."""
    if dane[:8] == b"\x89PNG\r\n\x1a\n":
        return struct.unpack(">II", dane[16:24])
    if dane[:2] != b"\xff\xd8":
        raise Blad("Zdjęcie paragonu nie jest JPEG-iem.")
    i = 2
    while i + 4 <= len(dane):
        if dane[i] != 0xFF:
            break
        m = dane[i + 1]
        if m == 0xFF:
            i += 1
            continue
        if m in (0xD8, 0x01) or 0xD0 <= m <= 0xD7:
            i += 2
            continue
        dl = struct.unpack(">H", dane[i + 2:i + 4])[0]
        if m in (0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF):
            h, w = struct.unpack(">HH", dane[i + 5:i + 9])
            return w, h
        i += 2 + dl
    raise Blad("Nie da się odczytać wymiarów zdjęcia paragonu.")


def png_1x1():
    def blok(typ, dane):
        return struct.pack(">I", len(dane)) + typ + dane + struct.pack(">I", zlib.crc32(typ + dane))
    return (b"\x89PNG\r\n\x1a\n" + blok(b"IHDR", struct.pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 0))
            + blok(b"IDAT", zlib.compress(b"\x00\xff\xff\xff")) + blok(b"IEND", b""))


def zapisz_plik(sciezka, dane):
    tmp = sciezka + ".tmp"
    with open(tmp, "wb") as f:
        f.write(dane)
    os.chmod(tmp, 0o644)       # nginx in Spliit's nakladka reads it as another user
    os.replace(tmp, sciezka)


def skopiuj_zdjecie(doc_id, nazwa):
    """Copy the receipt photo to Spliit's folder; returns (url, width, height)."""
    zrodlo = os.path.join(ZDJECIA, f"{doc_id}.jpg")
    if not os.path.exists(zrodlo):
        raise Blad("Zdjęcie paragonu jeszcze nie gotowe (automat paragonów robi je co 10 minut).")
    with open(zrodlo, "rb") as f:
        dane = f.read()
    w, h = wymiary(dane)
    cel = os.path.join(SPLIIT_ZDJECIA, nazwa)
    try:
        with open(cel, "rb") as f:
            taki_sam = hashlib.sha256(f.read()).digest() == hashlib.sha256(dane).digest()
    except FileNotFoundError:
        taki_sam = False
    if not taki_sam:
        zapisz_plik(cel, dane)
    return f"{SPLIIT_PUBLICZNY}/paragony/{nazwa}", w, h


# --- Spliit (tRPC) --------------------------------------------------------------------------

def trpc(sciezka, wejscie, mutacja=False, opener=urllib.request.urlopen):
    """One tRPC call (superjson without meta); returns result.data.json."""
    body = json.dumps({"json": wejscie}).encode()
    if mutacja:
        req = urllib.request.Request(f"{SPLIIT}/api/trpc/{sciezka}", data=body, method="POST",
                                     headers={"Content-Type": "application/json"})
    else:
        q = urllib.parse.urlencode({"input": body.decode()})
        req = urllib.request.Request(f"{SPLIIT}/api/trpc/{sciezka}?{q}")
    req.add_header("Accept", "application/json")
    try:
        with opener(req, timeout=TIMEOUT) as r:
            d = json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        try:
            err = json.loads(e.read() or b"{}").get("error", {}).get("json", {})
        except ValueError:
            err = {}
        kod = (err.get("data") or {}).get("code")
        raise SpliitBlad(f"Spliit {sciezka}: HTTP {e.code} {kod or ''} {str(err.get('message') or '')[:200]}".strip(),
                         kod)
    except (urllib.error.URLError, OSError, ValueError) as e:
        raise SpliitBlad(f"Spliit nie odpowiada: {type(e).__name__}: {str(e)[:120]}")
    try:
        return d["result"]["data"]["json"]
    except (KeyError, TypeError):
        raise SpliitBlad(f"Spliit {sciezka}: nieznana odpowiedź")


def grupa(gid, opener=urllib.request.urlopen):
    g = trpc("groups.get", {"groupId": gid}, opener=opener).get("group")
    if not g:
        raise Blad("Grupa Spliit z pliku sekretu nie istnieje.")
    return g


def waluta_grupy(g):
    """ISO code of a Spliit group: currencyCode, else the symbol (zł = PLN), else None."""
    kod = str(g.get("currencyCode") or "").upper()
    if kod:
        return kod
    return "PLN" if str(g.get("currency") or "").strip().lower() in ("zł", "pln") else None


def sprawdz_walute(rec, g):
    """WF-06: the receipt currency, or Blad when Spliit cannot take it. A receipt in the group
    currency goes as it is; another currency only into a PLN group (NBP rates are against PLN)."""
    paragon_ = currency_of(rec)   # paragon_odczyt writes PLN by default
    grupa_ = waluta_grupy(g)
    if grupa_ != paragon_ and grupa_ != "PLN":
        raise Blad(f"Paragon jest w {paragon_}, a grupa Spliit w {grupa_ or 'nieznanej walucie'}: "
                   "przeliczam tylko na PLN. Dodaj wydatek w Spliit ręcznie.")
    return paragon_


def kurs_nbp(kod, dzien, opener=urllib.request.urlopen):
    """NBP table A mid rate for the day, or the last one published before it (weekends)."""
    od = (dzien - datetime.timedelta(days=7)).isoformat()
    req = urllib.request.Request(NBP.format(kod=kod.lower(), od=od, do=dzien.isoformat()),
                                 headers={"Accept": "application/json"})
    with opener(req, timeout=TIMEOUT) as r:
        return decimal.Decimal(str(json.loads(r.read())["rates"][-1]["mid"]))


def kwota_z_firefly(tx_id, rec, kwota, opener=urllib.request.urlopen):
    """What the bank charged in PLN (grosze) for the linked card payment. 0 = paid from an account in
    the receipt currency, so no PLN amount will come (HOM-1284). None = not known (yet): no single PLN
    split, an NBP estimate of eb_sync, or a foreign amount that is not this receipt. A PLN payment
    without foreign fields counts only within GRANICA_NBP of the NBP estimate for the receipt day:
    a wrong link must not set the amount (HOM-532 review)."""
    g = firefly(f"transactions/{int(tx_id)}", opener=opener).get("data") or {}
    splity = (g.get("attributes") or {}).get("transactions") or []
    if splity and all(str(t.get("currency_code") or "").upper() == currency_of(rec) for t in splity):
        return 0
    if len(splity) != 1:
        return None
    t = splity[0]
    if str(t.get("currency_code") or "").upper() != "PLN" or KURS_SZACOWANY in (t.get("tags") or []):
        return None
    waluta_ = str(rec.get("waluta")).upper()
    obca = str(t.get("foreign_currency_code") or "").upper()
    if obca and (obca != waluta_
                 or abs(round(abs(decimal.Decimal(str(t.get("foreign_amount") or 0))) * 100) - kwota) > 1):
        return None
    gr = int(round(abs(decimal.Decimal(str(t["amount"]))) * 100))
    if gr and not obca:
        dzien = data_paragonu(rec)
        szac = kwota * kurs_nbp(waluta_, dzien, opener)
        if abs(gr - szac) > szac * GRANICA_NBP:
            if len(poza_granica) > 1000:          # bounded memory; at worst one line logged again
                poza_granica.clear()
            if (rec.get("dokument"), gr) not in poza_granica:   # once per process, not every 10 min
                poza_granica.add((rec.get("dokument"), gr))
                log(f"#{rec.get('dokument')}: płatność {zl(gr)} poza ±{GRANICA_NBP:.0%} od kursu NBP"
                    f" z {dzien:%d.%m.%Y} ({zl(int(szac.to_integral_value(decimal.ROUND_HALF_UP)))}), zostaje kurs NBP")
            return None
    return gr or None


def przelicz(rec, podz, waluta_, opener=urllib.request.urlopen, payer=None, final=False):
    """(podz in PLN, the Spliit currency fields) for a receipt in another currency (HOM-532).
    PLN = the amount charged when the card payment is in Firefly, else NBP of the receipt day; that rate
    is final when `final` or when the account is in the receipt currency, else provisional (HOM-1284).
    The other person's share is rounded down, as in podzial(); the payer keeps the rest."""
    kwota, dzien = podz["kwota"], data_paragonu(rec)
    calosc = podz.get("paragon", kwota)   # the bank charged the whole receipt, deposit included
    pln = None
    if rec.get("firefly_tx"):
        try:
            pln = kwota_z_firefly(rec["firefly_tx"], rec, calosc, opener)
        except (urllib.error.URLError, OSError, ValueError, KeyError, IndexError, decimal.InvalidOperation) as e:
            log(f"Firefly #{rec.get('dokument')}: {type(e).__name__}: {str(e)[:120]}")
    if pln:
        zrodlo, kurs = "firefly", decimal.Decimal(pln) / calosc
        pln = int((kwota * kurs).to_integral_value(decimal.ROUND_HALF_UP))
    else:
        try:
            kurs = kurs_nbp(waluta_, dzien, opener)
        except (urllib.error.URLError, OSError, ValueError, KeyError, IndexError) as e:
            raise Blad(f"Paragon jest w {waluta_}, a nie mam kursu NBP z {dzien:%d.%m.%Y} "
                       f"({type(e).__name__}). Spróbuj później albo dodaj wydatek w Spliit ręcznie.")
        zrodlo = "nbp-final" if final or pln == 0 else "nbp"
        pln = int((kwota * kurs).to_integral_value(decimal.ROUND_HALF_UP))
    udz = split_engine.split_by_weights(pln, {"ja": podz["ja"], "partnerka": podz["partnerka"]},
                                         PAYERS[payer or "owner"])
    return (dict(podz, kwota=pln, **udz),
            {"originalAmount": kwota, "originalCurrency": waluta_,
             "conversionRate": float(round(kurs, 6)), "zrodlo": zrodlo, "dzien": f"{dzien:%d.%m.%Y}"})


def uczestnicy(g, konf):
    """(owner participant, partner participant) of the group: names from the secret (`ja=`,
    `partnerka=`), else the partner is the one whose name starts like PARTNERKA."""
    osoby = g.get("participants") or []
    po_nazwie = {p["name"]: p for p in osoby}
    if konf.get("ja") and konf.get("partnerka"):
        ja, ona = po_nazwie.get(konf["ja"]), po_nazwie.get(konf["partnerka"])
    else:
        prefiks = PARTNERKA.lower()[:3]   # an empty prefix would match anyone
        ona = next((p for p in osoby if prefiks and p["name"].lower().startswith(prefiks)), None)
        reszta = [p for p in osoby if p is not ona]
        ja = reszta[0] if ona and len(reszta) == 1 else None
    if not ja or not ona:
        raise Blad("Nie wiem, kto w grupie Spliit to właściciel, a kto partnerka (sprawdź PARAGONY_PARTNERKA w .env albo wpisz ja= i partnerka= w sekrecie).")
    return ja, ona


def wydatek(rec, pozycje, wyb, podz, ja, ona, dokument, waluta=None, opis="", payer=None):
    """expenseFormValues of Spliit 1.30 (src/lib/schemas.ts). With `waluta` from przelicz() the
    amount is in PLN and Spliit keeps the original amount (minor units), currency and rate."""
    placi = [{"participant": ja["id"], "shares": podz["ja"]}] if podz["ja"] > 0 else []
    if podz["partnerka"] > 0:
        placi.append({"participant": ona["id"], "shares": podz["partnerka"]})
    return {"expenseDate": data_paragonu(rec).isoformat(), "title": tytul(rec),
            "category": kategoria_spliit(pozycje), "amount": podz["kwota"], "paidBy": (ona if payer == "partner" else ja)["id"],
            "paidFor": placi, "splitMode": "BY_AMOUNT", "saveDefaultSplittingOptions": False,
            "isReimbursement": False, "documents": [dokument], "recurrenceRule": "NONE",
            "notes": notatka(rec, pozycje, wyb, podz, ja["name"], ona["name"], dokument["url"], waluta, opis, payer),
            **({k: waluta[k] for k in ("originalAmount", "originalCurrency", "conversionRate")} if waluta else {})}


def pobierz_wydatek(gid, eid, opener=urllib.request.urlopen):
    try:
        return trpc("groups.expenses.get", {"groupId": gid, "expenseId": eid}, opener=opener)["expense"]
    except SpliitBlad as e:
        if e.kod == "NOT_FOUND":
            return None
        raise


def zapisz_wydatek(gid, eid, wartosci, istniejacy, opener=urllib.request.urlopen):
    """Create the expense with our id, or update it when it exists (`istniejacy` from
    pobierz_wydatek). The document keeps its id in Spliit (create gives it a new one), so a second
    send never adds a second photo."""
    if istniejacy is None:
        trpc("groups.expenses.create", {"groupId": gid, "expenseId": eid, "expenseFormValues": wartosci},
             mutacja=True, opener=opener)
        return "utworzono"
    docs = istniejacy.get("documents") or []
    for d in wartosci["documents"]:
        stary = next((x for x in docs if x.get("url") == d["url"]), None)
        if stary:
            d["id"] = stary["id"]
    trpc("groups.expenses.update", {"groupId": gid, "expenseId": eid, "expenseFormValues": wartosci},
         mutacja=True, opener=opener)
    return "poprawiono"


# --- changes made in Spliit (HOM-1234) ------------------------------------------------------

def amount_state(e):
    """The fields that decide who owes what, from groups.expenses.get or from our own form."""
    return {"amount": e["amount"], "paidBy": e.get("paidById") or e.get("paidBy"), "splitMode": e["splitMode"],
            "isReimbursement": bool(e.get("isReimbursement")),
            "shares": {p.get("participantId") or p["participant"]: p["shares"] for p in e.get("paidFor") or []}}


def recorded_state(w, ja, ona):
    """What this page wrote last: the snapshot, else the amounts of a receipt sent by a version
    without snapshots (the owner paid); {} = not known."""
    snapshot = json.loads(w["snapshot"] or "{}")
    if snapshot and snapshot["sent"] == w["wyslano"]:     # else a rolled-back version has sent it since
        return snapshot["state"]
    if w["stan"] != "wyslano" or w["kwota_gr"] is None:
        return {}
    shares = {ja["id"]: w["ja_gr"], ona["id"]: w["partnerka_gr"]}
    return {"amount": w["kwota_gr"], "paidBy": ja["id"], "splitMode": "BY_AMOUNT", "isReimbursement": False,
            "shares": {pid: gr for pid, gr in shares.items() if gr}}


def partner_share(state, ona):
    """The partner's part in grosze; the rounding remainder stays with the owner, as in podsumuj_grupe."""
    return round(udzialy({"amount": state["amount"], "splitMode": state["splitMode"], "paidFor": [
        {"participant": {"id": pid}, "shares": n} for pid, n in state["shares"].items()]}).get(ona["id"], 0))


def changed_lines(recorded, current, target, ja, ona, currency):
    """Polish lines „field: sent, in Spliit, to be sent” for every field that is not the same."""
    names = {ja["id"]: ja["name"], ona["id"]: ona["name"]}
    modes = {"BY_AMOUNT": "kwotami", "EVENLY": "po równo", "BY_PERCENTAGE": "procentami", "BY_SHARES": "udziałami"}

    def describe(state):
        if not state:
            return dict.fromkeys(("Kwota", "Płaci", f"Część {ona['name']}", "Podział", "Zwrot pieniędzy"),
                                 "usunięte" if state is None else "nie wiadomo")
        return {"Kwota": zl(state["amount"], currency), "Płaci": names.get(state["paidBy"], "?"),
                f"Część {ona['name']}": zl(partner_share(state, ona), currency),
                "Podział": modes.get(state["splitMode"], state["splitMode"]),
                "Zwrot pieniędzy": "tak" if state["isReimbursement"] else "nie"}
    sent, now, new = describe(recorded), describe(current), describe(target)
    return [f"{k}: wysłane {sent[k]}, w Spliit {now[k]}, do wysłania {new[k]}"
            for k in new if not sent[k] == now[k] == new[k]]


def accept_change(db, doc_id, w, recorded, current, ona):
    """Take over what Spliit has and write nothing there. The snapshot stays what this page wrote, so a
    later send asks again. A deleted expense counts as not sent."""
    with db:
        if current is None:
            db.execute("UPDATE wyslane SET stan = 'nowy', kwota_gr = NULL, ja_gr = NULL, partnerka_gr = NULL,"
                       " wyslano = NULL, blad = NULL, kurs_zrodlo = NULL, snapshot = NULL, amount_source = NULL WHERE dokument = ?", (doc_id,))
            return {"wynik": "przyjęto", "kwota": None, "partner_share": None}
        kwota, share, sent = current["amount"], partner_share(current, ona), w["wyslano"] or teraz()
        # kurs_zrodlo NULL: the accepted amount is final, korekty_walut stops looking for the bank's one
        db.execute("UPDATE wyslane SET stan = 'wyslano', kwota_gr = ?, ja_gr = ?, partnerka_gr = ?, wyslano = ?,"
                   " blad = NULL, kurs_zrodlo = NULL, snapshot = ?, amount_source = 'spliit' WHERE dokument = ?",
                   (kwota, kwota - share, share, sent, json.dumps({"sent": sent, "state": recorded, "accepted": current}), doc_id))
    return {"wynik": "przyjęto", "kwota": kwota, "partner_share": share}


# --- Firefly --------------------------------------------------------------------------------

def firefly(sciezka, metoda="GET", body=None, opener=urllib.request.urlopen):
    req = urllib.request.Request(f"{FIREFLY}/api/v1/{sciezka}", method=metoda,
                                 data=json.dumps(body).encode() if body is not None else None,
                                 headers={"Authorization": "Bearer " + czytaj_plik(SEKRET_FIREFLY),
                                          "Accept": "application/json", "Content-Type": "application/json"})
    with opener(req, timeout=TIMEOUT) as r:
        return json.loads(r.read() or b"{}")


def bank_total(splits, currency):
    """What the bank took, in grosze of `currency`: the sum over the splits of the booked amount, or of
    the foreign one; None when a split has neither. A booked amount estimated by eb_sync (KURS_SZACOWANY)
    is not the bank's; its foreign amount is."""
    total = decimal.Decimal(0)
    for t in splits:
        if str(t.get("currency_code") or "").upper() == currency and KURS_SZACOWANY not in (t.get("tags") or []):
            total += abs(decimal.Decimal(str(t["amount"])))
        elif str(t.get("foreign_currency_code") or "").upper() == currency and t.get("foreign_amount"):
            total += abs(decimal.Decimal(str(t["foreign_amount"])))
        else:
            return None
    return int((total * 100).to_integral_value(decimal.ROUND_HALF_UP)) or None


def linked_total(rec, opener=urllib.request.urlopen):
    """bank_total() of the linked transaction, read now. A deleted transaction = HTTPError 404."""
    data = firefly(f"transactions/{int(rec['firefly_tx'])}", opener=opener)["data"]
    return bank_total(data["attributes"]["transactions"], currency_of(rec))


def read_bank_amount(db, rec, opener=urllib.request.urlopen):
    """linked_total(), remembered for the pages; None without a link or when the transaction is gone."""
    if not rec.get("firefly_tx"):
        return None
    try:
        bank = linked_total(rec, opener)
    except urllib.error.HTTPError as e:
        if e.code != 404:
            raise
        bank = None
    with db:
        db.execute("INSERT OR REPLACE INTO bank_amounts VALUES (?,?,?)", (rec["dokument"], str(rec["firefly_tx"]), bank))
    return bank


def known_bank_amount(db, rec):
    """The last amount read for the receipt's present link, or None."""
    r = db.execute("SELECT bank_gr FROM bank_amounts WHERE dokument = ? AND tx = ?",
                   (rec["dokument"], str(rec.get("firefly_tx")))).fetchone()
    return r["bank_gr"] if r else None


def nearest_transaction(rec, dbp, opener=urllib.request.urlopen):
    """{"id", "text"} of the withdrawal most like a receipt without a link, or None: within ±GRANICA_NBP
    of its total, in its currency or in PLN at the NBP rate; the closest amount first, then the closest
    day. Transactions linked to a receipt are left out. Only a hint: nothing is linked (HOM-1284)."""
    currency, day = currency_of(rec), data_paragonu(rec)
    total = decimal.Decimal(receipt_total(rec, paragon(dbp, rec["dokument"])[1]))
    if total <= 0:
        return None
    used = {str(r[0]) for r in dbp.execute("SELECT firefly_tx FROM paragony WHERE firefly_tx IS NOT NULL")}
    query = urllib.parse.urlencode({
        "type": "withdrawal", "start": (day - datetime.timedelta(days=NEAREST_DAYS_BEFORE)).isoformat(),
        "end": (day + datetime.timedelta(days=waiting_days(rec))).isoformat(), "limit": 500})
    rate, best = None, None
    for g in firefly(f"transactions?{query}", opener=opener)["data"]:
        splits = g["attributes"]["transactions"]
        if str(g["id"]) in used or not splits:
            continue
        amount, target, booked = bank_total(splits, currency), total, currency
        if amount is None:
            amount, booked = bank_total(splits, "PLN"), "PLN"
            if amount is None:
                continue
            rate = rate or kurs_nbp(currency, day, opener)
            target = total * rate
        off = abs(amount - target) / target
        date = datetime.date.fromisoformat(splits[0]["date"][:10])
        rank = (off, abs((date - day).days))
        if off <= GRANICA_NBP and (best is None or rank < best[0]):
            best = rank, {"id": int(g["id"]), "text": f"{splits[0].get('description') or '?'}, {date:%d.%m.%Y}, {zl(amount, booked)}"}
    return best and best[1]


def refresh_bank_amounts(db, dbp, opener=urllib.request.urlopen, day=None):
    """Bank amounts of linked receipts up to KOREKTA_DNI days old, for the list page. An older one is
    read when its page is opened and before every send."""
    day = day or today()
    for r in dbp.execute("SELECT * FROM paragony WHERE czy_paragon = 1 AND firefly_tx IS NOT NULL").fetchall():
        rec = dict(r)
        if (day - data_paragonu(rec)).days > KOREKTA_DNI:
            continue
        try:
            read_bank_amount(db, rec, opener)
        except FIREFLY_ERRORS as e:
            log(f"bank amount #{rec['dokument']}: {type(e).__name__}: {str(e)[:120]}")
            if isinstance(e, OSError) and not isinstance(e, urllib.error.HTTPError):
                return                  # Firefly is down: the next round tries again


def oznacz_w_firefly(tx_id, opener=urllib.request.urlopen):
    """Add TAG to the transaction group (single split only; the existing tags go along).
    Returns True when the tag is there."""
    g = firefly(f"transactions/{int(tx_id)}", opener=opener).get("data") or {}
    splity = (g.get("attributes") or {}).get("transactions") or []
    if len(splity) != 1:
        return False
    t = splity[0]
    tagi = [str(x) for x in t.get("tags") or []]
    if TAG in tagi:
        return True
    firefly(f"transactions/{int(tx_id)}", "PUT",
            {"apply_rules": False, "fire_webhooks": False,
             "transactions": [{"transaction_journal_id": str(t["transaction_journal_id"]), "tags": tagi + [TAG]}]},
            opener=opener)
    return True


def tagi_firefly(db, dbp, opener=urllib.request.urlopen):
    """Sent receipts with the partner's share whose transaction is linked now: tag it."""
    for r in db.execute("SELECT dokument FROM wyslane WHERE stan = 'wyslano' AND firefly_tag = 0"
                        " AND partnerka_gr > 0").fetchall():
        tx = dbp.execute("SELECT firefly_tx FROM paragony WHERE dokument = ?", (r["dokument"],)).fetchone()
        if not tx or not obowiazujaca(dict(tx), opcje(db, r["dokument"]))["firefly_tx"]:
            continue                    # no link, or cash chosen: the bank transaction is not this receipt
        try:
            if oznacz_w_firefly(tx["firefly_tx"], opener):
                with db:
                    db.execute("UPDATE wyslane SET firefly_tag = 1 WHERE dokument = ?", (r["dokument"],))
        except (urllib.error.URLError, OSError, ValueError, KeyError) as e:
            log(f"Firefly #{r['dokument']}: {type(e).__name__}: {str(e)[:120]}")


# --- send -----------------------------------------------------------------------------------

def czytaj_plik(path):
    with open(path, encoding="utf-8") as f:
        return f.read().strip()


def konfiguracja(path=None):
    """key=value lines of the Spliit secret: grupa, test, optional ja, partnerka."""
    try:
        tekst = czytaj_plik(path or SEKRET_SPLIIT)
    except OSError:
        raise Blad("Brak pliku z grupą Spliit (/opt/firefly/sekrety/spliit).")
    konf = {}
    for linia in tekst.splitlines():
        if "=" in linia and not linia.lstrip().startswith("#"):
            k, v = linia.split("=", 1)
            konf[k.strip()] = v.strip()
    return konf


def wyslij(doc_id, db, dbp, opener=urllib.request.urlopen, confirmed=None, decision=None, seen=None):
    """„Do Spliit” for one receipt with its saved choices. Returns a summary for the page.
    A flagged receipt goes only when `confirmed` equals its current reasons: a later reading with
    other reasons asks again. When the amounts in Spliit are not what was written last, nothing is
    sent without `decision` (accept | overwrite) made on that very state (`seen`, HOM-1234)."""
    if decision not in (None, "accept", "overwrite"):
        raise Blad("Zła decyzja.")
    with blokada:
        konf = konfiguracja()
        if not konf.get("grupa"):
            raise Blad("W pliku sekretu Spliit brak grupa=.")
        rec, poz = paragon(dbp, doc_id)
        op = opcje(db, doc_id)
        if sprzecznosc(rec, op):
            raise Blad("Paragon mówi „gotówka”, a jest połączony z transakcją z konta: wybierz, co obowiązuje.")
        if not op["payer"]:
            raise Blad("Wybierz, kto zapłacił.")
        twins = possible_duplicates(dbp, db).get(doc_id, [])
        if rec.get("do_sprawdzenia") or twins:
            reasons = json.loads(rec.get("powody") or "[]") if rec.get("do_sprawdzenia") else []
            reasons += ["możliwy duplikat: " + duplicate_text(db, t) for t in twins]
            if confirmed != reasons:
                raise NeedsConfirmation(reasons)
        final_rate = op["without_bank"] or not bank_may_come(rec, op)
        state = waiting(rec, op, None)
        if state and state["overdue"] and not state["decided"]:
            raise Blad(state["text"] + " Zaznacz „Nie czekaj na bank” (gdy nie widać pola, odśwież stronę) albo poczekaj na transakcję.")
        rec = obowiazujaca(rec, op)
        wyb = wybory(db, doc_id, poz)
        try:
            bank = read_bank_amount(db, rec, opener)
        except FIREFLY_ERRORS as e:
            raise Blad(f"Nie mogę odczytać kwoty z banku w Firefly ({type(e).__name__}). Spróbuj za chwilę.")
        podz = final_split(rec, poz, wyb, op, bank)
        if podz["amount"]["open"]:
            raise Blad(amount_question(podz["amount"]) + ". Wybierz, która kwota obowiązuje (gdy nie widać wyboru, odśwież stronę).")
        g = grupa(konf["grupa"], opener)
        waluta_ = sprawdz_walute(rec, g)
        waluta = None
        if waluta_ != waluta_grupy(g):
            podz, waluta = przelicz(rec, podz, waluta_, opener, op["payer"], final_rate)
        ja, ona = uczestnicy(g, konf)
        w = db.execute("SELECT * FROM wyslane WHERE dokument = ?", (doc_id,)).fetchone()
        if not w:
            with db:
                db.execute("INSERT INTO wyslane (dokument, expense_id, zdjecie, stan) VALUES (?,?,?, 'nowy')",
                           (doc_id, nowe_id(), secrets.token_urlsafe(24) + ".jpg"))
            w = db.execute("SELECT * FROM wyslane WHERE dokument = ?", (doc_id,)).fetchone()
        url, szer, wys = skopiuj_zdjecie(doc_id, w["zdjecie"])
        dokument = {"id": nowe_id(), "url": url, "width": szer, "height": wys}
        wart = wydatek(rec, poz, wyb, podz, ja, ona, dokument, waluta, op["opis"], op["payer"])
        try:
            split_engine.check_expense(wart, [o["id"] for o in g.get("participants") or []])
        except split_engine.SplitError as e:
            raise Blad(f"Niespójny wydatek, nie wysyłam do Spliit ({e}).")
        existing = pobierz_wydatek(konf["grupa"], w["expense_id"], opener)
        current, target = existing and amount_state(existing), amount_state(wart)
        recorded = recorded_state(w, ja, ona)
        if current is None:
            differs = w["stan"] == "wyslano"                # deleted in Spliit
        else:
            differs = current not in (recorded, target)     # target: an earlier send whose answer was lost
        if (differs or decision == "accept") and not (decision and seen == current):
            raise SpliitChanged(changed_lines(recorded, current, target, ja, ona, waluta_grupy(g)), current)
        if decision == "accept":
            log(f"#{doc_id}: change made in Spliit accepted")
            return accept_change(db, doc_id, w, recorded, current, ona)
        wynik = zapisz_wydatek(konf["grupa"], w["expense_id"], wart, existing, opener)
        sent = teraz()
        with db:
            db.execute("UPDATE wyslane SET stan = 'wyslano', kwota_gr = ?, ja_gr = ?, partnerka_gr = ?, wyslano = ?,"
                       " blad = NULL, kurs_zrodlo = ?, snapshot = ?, amount_source = ? WHERE dokument = ?",
                       (podz["kwota"], podz["ja"], podz["partnerka"], sent, waluta and waluta["zrodlo"],
                        json.dumps({"sent": sent, "state": target}),
                        {"firefly": "bank", "nbp": "nbp-estimate", "nbp-final": "nbp"}[waluta["zrodlo"]] if waluta else podz["amount"]["source"], doc_id))
        try:
            saved = pobierz_wydatek(konf["grupa"], w["expense_id"], opener)
        except SpliitBlad as e:      # written, only not checked: the next send compares again
            log(f"#{doc_id}: read-back: {e}")
        else:
            if not saved or amount_state(saved) != target:   # the snapshot keeps ours, so the next send asks
                raise Blad("Spliit ma inne kwoty niż wysłane przed chwilą. Kliknij „Popraw w Spliit”, żeby zobaczyć różnicę.")
        tag = None
        if podz["partnerka"] > 0 and rec.get("firefly_tx"):
            try:
                tag = oznacz_w_firefly(rec["firefly_tx"], opener)
                if tag:
                    with db:
                        db.execute("UPDATE wyslane SET firefly_tag = 1 WHERE dokument = ?", (doc_id,))
            except (urllib.error.URLError, OSError, ValueError, KeyError) as e:
                log(f"Firefly #{doc_id}: {type(e).__name__}: {str(e)[:120]}")
        log(f"#{doc_id}: Spliit {wynik}")
        return {"wynik": wynik, "podzial": podz, "firefly_tag": tag, "expense_id": w["expense_id"],
                "ja": ja["name"], "partnerka": ona["name"], "waluta": waluta}


def korekty_walut(db, dbp, opener=urllib.request.urlopen, dzis=None):
    """HOM-532: a receipt sent at the NBP rate becomes nbp-ready when its card payment is in
    Firefly. Nothing is sent here (HOM-1232): the page asks the owner to press „Popraw w Spliit”,
    which sends the amount the bank charged (kurs_zrodlo becomes firefly). HOM-1284: the rate becomes
    final (nbp-final) when the bank will give no amount or the owner does not wait, and provisional
    again when that changes; a bank amount booked after the owner's decision still wins (nbp-ready). Firefly is asked up to KOREKTA_DNI days after the receipt date (that day
    included); an older estimate stays for the owner to decide."""
    dzis = dzis or today()
    for r in db.execute("SELECT dokument, kurs_zrodlo FROM wyslane WHERE stan = 'wyslano'"
                        " AND kurs_zrodlo IN ('nbp', 'nbp-final')").fetchall():
        try:
            rec, poz = paragon(dbp, r["dokument"])
            op = opcje(db, r["dokument"])
            late = (dzis - data_paragonu(rec)).days > KOREKTA_DNI
            if not bank_may_come(rec, op) or (op["without_bank"] and (late or not rec.get("firefly_tx"))):
                source = "nbp-final"
            elif late:
                continue
            elif not rec.get("firefly_tx"):
                source = "nbp"
            else:
                amount = final_amount(rec, poz, op, known_bank_amount(db, rec))
                kwota = kwota_z_firefly(rec["firefly_tx"], rec, amount[amount["source"]], opener)
                source = "nbp-ready" if kwota else "nbp-final" if kwota == 0 or op["without_bank"] else "nbp"
            if source == r["kurs_zrodlo"]:
                continue
            with db:     # the same source as read: the owner may have sent it since the SELECT
                db.execute("UPDATE wyslane SET kurs_zrodlo = ?, amount_source = ? WHERE dokument = ? AND kurs_zrodlo = ?",
                           (source, "nbp" if source == "nbp-final" else "nbp-estimate", r["dokument"], r["kurs_zrodlo"]))
            log(f"#{r['dokument']}: rate {r['kurs_zrodlo']} -> {source}")
        except (Blad, urllib.error.URLError, OSError, ValueError, KeyError, IndexError, decimal.InvalidOperation) as e:
            log(f"korekta waluty #{r['dokument']}: {type(e).__name__}: {str(e)[:120]}")


# --- contract test --------------------------------------------------------------------------

# --- settlements (HOM-2099) -----------------------------------------------------------------

def settlement_group(opener):
    """(group id, owner participant, partner participant) of the group settled here."""
    conf = konfiguracja()
    if not conf.get("grupa"):
        raise Blad("W pliku sekretu Spliit brak grupa=.")
    g = grupa(conf["grupa"], opener)
    if waluta_grupy(g) != "PLN":
        raise Blad("Rozliczenia działają tylko dla grupy Spliit w PLN.")
    return (conf["grupa"], *uczestnicy(g, conf))


def pair_debt(balances, me, partner):
    """Grosze between the two, as Spliit suggests to settle them; plus = the partner owes."""
    pair = {(partner["id"], me["id"]): 1, (me["id"], partner["id"]): -1}
    return sum(pair.get((r["from"], r["to"]), 0) * int(r["amount"]) for r in balances.get("reimbursements") or [])


def debt_text(debt, me, partner):
    return f"{(partner if debt > 0 else me)['name']} ma do oddania {zl(abs(debt))}" if debt else "rozliczone"


def settlement_question(row, debt, me, partner):
    """What the owner confirms before a settlement goes to Spliit."""
    payer, receiver = (partner, me) if row["payer"] == "partner" else (me, partner)
    sign = 1 if row["payer"] == "partner" else -1
    lines = [f"{payer['name']} płaci {receiver['name']}: {zl(row['amount_gr'])}, {METHODS[row['method']]},"
             f" {datetime.date.fromisoformat(row['day']):%d.%m.%Y}.",
             f"Teraz {debt_text(debt, me, partner)}.",
             f"Po tej wpłacie: {debt_text(debt - sign * row['amount_gr'], me, partner)}."]
    if sign * debt <= 0:
        lines.append(f"Uwaga: {payer['name']} nie ma nic do oddania.")
    elif row["amount_gr"] > sign * debt:
        lines.append("Uwaga: wpłata jest większa niż dług.")
    return lines


def settlement_form(row, me, partner):
    """expenseFormValues of a reimbursement."""
    payer, receiver = (partner, me) if row["payer"] == "partner" else (me, partner)
    return {"expenseDate": row["day"], "title": f"Zwrot: {METHODS[row['method']]}", "category": SPLIIT_PAYMENT,
            "amount": row["amount_gr"], "paidBy": payer["id"],
            "paidFor": [{"participant": receiver["id"], "shares": row["amount_gr"]}], "splitMode": "BY_AMOUNT",
            "saveDefaultSplittingOptions": False, "isReimbursement": True, "documents": [],
            "recurrenceRule": "NONE", "notes": ""}


def settlement_state(e):
    """What an entry of Spliit means as a settlement, from the list or from a single read; None = no entry.
    Not amount_state(): a reimbursement saved again in Spliit's own form gets another split mode."""
    return e and {"amount": e["amount"], "payer": e.get("paidById") or e["paidBy"]["id"],
                  "receivers": sorted(x.get("participantId") or x["participant"]["id"] for x in e["paidFor"]),
                  "reimbursement": bool(e.get("isReimbursement"))}


def between_pair(state, me, partner):
    """owner | partner = who gave the money to the other one; None = not a settlement between the two."""
    if state["reimbursement"]:
        return {(partner["id"], me["id"]): "partner", (me["id"], partner["id"]): "owner"}.get(
            (state["payer"], *state["receivers"]))
    return None


def same_settlement(row, state, me, partner):
    return state["amount"] == row["amount_gr"] and between_pair(state, me, partner) == row["payer"]


def check_settlement(data):
    """The fields of a settlement from the page, or Blad."""
    if not isinstance(data, dict):
        raise Blad("Zła prośba.")
    eid, day, amount, method, payer = (data.get(k) for k in ("id", "day", "amount", "method", "payer"))
    if not isinstance(eid, str) or not re.fullmatch(r"[A-Za-z0-9_-]{21}", eid):
        raise Blad("Zły identyfikator, odśwież stronę.")
    try:
        ok = re.fullmatch(r"\d{4}-\d{2}-\d{2}", day) and datetime.date.fromisoformat(day) <= today()
    except (TypeError, ValueError):
        ok = False
    if not ok:
        raise Blad("Zły dzień: podaj dzisiejszy albo wcześniejszy.")
    if type(amount) is not int or not 0 < amount <= SETTLEMENT_MAX:
        raise Blad(f"Zła kwota: od 0,01 zł do {zl(SETTLEMENT_MAX)}.")
    if method not in tuple(METHODS) or payer not in tuple(PAYERS):
        raise Blad("Wybierz, kto płaci i jak.")
    return {"expense_id": eid, "day": day, "amount_gr": amount, "method": method, "payer": payer}


def settle(db, data, confirmed, opener=urllib.request.urlopen):
    """Record money given back and put it into Spliit as a reimbursement, once `confirmed` equals the
    question with the present balance. The row is committed before the create and has the same id, so
    a double click or a retry after a lost answer finds the first one."""
    new = check_settlement(data)
    eid = new["expense_id"]

    def stored():
        return db.execute("SELECT * FROM settlements WHERE expense_id = ?", (eid,)).fetchone()

    def finish():
        with db:
            db.execute("UPDATE settlements SET state = 'sent', sent = ?, error = NULL WHERE expense_id = ?", (teraz(), eid))
        return {"result": "sent"}

    with blokada:
        row = stored()
        if row and any(row[k] != v for k, v in new.items()):
            raise Blad("Ten wpis ma już zapisane inne dane. Odśwież stronę.")
        if row and row["state"] == "cancelled":
            raise Blad("To rozliczenie jest anulowane. Odśwież stronę, żeby wpisać nowe.")
        gid, me, partner = settlement_group(opener)
        if row:
            state = settlement_state(pobierz_wydatek(gid, eid, opener))
            if state and same_settlement(row, state, me, partner):
                return {"result": "sent"} if row["state"] == "sent" else finish()
            if state:
                raise Blad("W Spliit jest inny zwrot niż zapisany tutaj. Odśwież stronę, żeby zobaczyć różnicę.")
            if row["state"] == "sent":
                raise Blad("Ten zwrot usunięto w Spliit. Odśwież stronę.")
        debt = pair_debt(trpc("groups.balances.list", {"groupId": gid}, opener=opener), me, partner)
        lines = settlement_question(new, debt, me, partner)
        if confirmed != lines:
            raise SettlementQuestion(lines)
        form = settlement_form(new, me, partner)
        try:
            split_engine.check_expense(form, [me["id"], partner["id"]])
        except split_engine.SplitError as e:
            raise Blad(f"Niespójny zwrot, nie wysyłam do Spliit ({e}).")
        if not row:
            with db:
                db.execute("INSERT INTO settlements (expense_id, day, amount_gr, method, payer, state, created)"
                           " VALUES (:expense_id, :day, :amount_gr, :method, :payer, 'new', :created)", dict(new, created=teraz()))
        try:
            zapisz_wydatek(gid, eid, form, None, opener)
            state = settlement_state(pobierz_wydatek(gid, eid, opener))
            if not state or not same_settlement(new, state, me, partner):
                raise Blad("Spliit zapisał inny zwrot niż wysłany. Odśwież stronę, żeby zobaczyć różnicę.")
        except Blad as e:
            with db:
                db.execute("UPDATE settlements SET error = ? WHERE expense_id = ?", (str(e)[:300], eid))
            raise
        log("settlement sent to Spliit")
        return finish()


def take_over(db, eid, seen, opener=urllib.request.urlopen):
    """Store what Spliit has for this settlement and write nothing there; `seen` = the state the owner decided on."""
    with blokada:
        row = isinstance(eid, str) and db.execute("SELECT * FROM settlements WHERE expense_id = ?", (eid,)).fetchone()
        if not row:
            raise Blad("Nie ma takiego rozliczenia.")
        gid, me, partner = settlement_group(opener)
        state = settlement_state(pobierz_wydatek(gid, eid, opener))
        if state != seen:
            raise Blad("Wpis w Spliit zmienił się w międzyczasie: odśwież stronę i zdecyduj jeszcze raz.")
        payer = state and between_pair(state, me, partner)
        if state and not payer:
            raise Blad("Ten wpis w Spliit nie jest już zwrotem między Wami. Popraw go albo usuń w Spliit.")
        with db:
            if state:
                db.execute("UPDATE settlements SET amount_gr = ?, payer = ?, state = 'sent', sent = COALESCE(sent, ?),"
                           " error = NULL WHERE expense_id = ?", (state["amount"], payer, teraz(), eid))
            else:
                db.execute("UPDATE settlements SET state = 'cancelled', error = NULL WHERE expense_id = ?", (eid,))
        log("settlement: state in Spliit taken over")
        return {"result": "sent" if state else "cancelled"}


def settlement_rows(db, expenses, me, partner):
    """Own settlements compared with the entries of Spliit, and reimbursements entered there by hand, newest
    first. `problem` = the two differ and the owner has to decide; `seen` goes back to take_over()."""
    entries, rows = {e["id"]: e for e in expenses}, []
    for r in db.execute("SELECT * FROM settlements").fetchall():
        state = settlement_state(entries.pop(r["expense_id"], None))
        there = "nie ma" if not state else "jest" if same_settlement(r, state, me, partner) else "inny"
        if there == "inny":
            payer = between_pair(state, me, partner)
            change = (f"w Spliit {(partner if payer == 'partner' else me)['name']} płaci {zl(state['amount'])}" if payer
                      else "w Spliit to już nie jest zwrot między Wami")
        status = {
            ("new", "nie ma"): "niedokończone, nie ma w Spliit", ("new", "jest"): "niedokończone, a jest w Spliit",
            ("sent", "nie ma"): "usunięte w Spliit", ("sent", "jest"): "potwierdzone w Spliit",
            ("cancelled", "nie ma"): "anulowane", ("cancelled", "jest"): "anulowane, a jest w Spliit",
        }.get((r["state"], there)) or {"new": "niedokończone, ", "sent": "zmienione, ", "cancelled": "anulowane, a "}[r["state"]] + change
        rows.append({"id": r["expense_id"], "day": r["day"], "amount": r["amount_gr"], "payer": r["payer"],
                     "kind": METHODS[r["method"]], "status": status, "seen": state,
                     "problem": (r["state"], there) not in (("sent", "jest"), ("cancelled", "nie ma"))})
    for e in entries.values():
        payer = between_pair(settlement_state(e), me, partner)
        if payer:
            rows.append({"id": e["id"], "day": str(e["expenseDate"])[:10], "amount": e["amount"], "payer": payer,
                         "kind": "zwrot", "status": "wpisane w Spliit", "seen": None, "problem": False})
    return sorted(rows, key=lambda r: r["day"], reverse=True)


def make_statement(db, opener=urllib.request.urlopen):
    """{"name", "html", "hash"} of a statement with every entry of the group; its last hash is stored.
    Refused when the balance counted from the entries is not the one Spliit shows."""
    with blokada:
        gid, me, partner = settlement_group(opener)
        expenses = wszystkie_wydatki(gid, opener)
        ours = statement.balances(expenses)
        theirs = trpc("groups.balances.list", {"groupId": gid}, opener=opener).get("balances") or {}
        if any(ours.get(pid, 0) != int((theirs.get(pid) or {}).get("total") or 0) for pid in {*ours, *theirs}):
            raise Blad("Nie robię zestawienia: saldo policzone z wpisów różni się od salda w Spliit. Spróbuj jeszcze raz.")
        kinds = {r["id"]: f"zwrot: {r['kind']}" for r in settlement_rows(db, expenses, me, partner)
                 if r["status"] == "potwierdzone w Spliit"}
        last = db.execute("SELECT hash FROM statements ORDER BY id DESC LIMIT 1").fetchone()
        rows, balance = [], 0
        for n, e in enumerate(reversed(expenses), 1):
            share = statement.shares(e).get(partner["id"], 0)
            balance += (e["amount"] if e["paidBy"]["id"] == partner["id"] else 0) - share
            rows.append([statement.clean(c) for c in (
                n, f"{datetime.date.fromisoformat(str(e['expenseDate'])[:10]):%d.%m.%Y}", e["title"],
                kinds.get(e["id"]) or ("zwrot" if e.get("isReimbursement") else "zakup"),
                e["paidBy"]["name"], zl(e["amount"]), zl(share), zl(balance))])
        head = [statement.clean(line) for line in (
            f"Utworzono: {datetime.datetime.now():%d.%m.%Y %H:%M:%S}", f"Liczba wpisów: {len(rows)}",
            f"Stan: {debt_text(-balance, me, partner)}",
            f"Saldo {partner['name']}: minus oznacza dług, plus nadpłatę",
            f"Poprzednie zestawienie: {last['hash'] if last else 'brak, to jest pierwsze'}")]
        title = statement.clean(f"Rozliczenia: {me['name']} i {partner['name']}")
        columns = [statement.clean(c) for c in ("Nr", "Dzień", "Opis", "Rodzaj", "Kto zapłacił", "Kwota",
                                                f"Część {partner['name']}", f"Saldo {partner['name']}")]
        text, final = statement.render(title, head, columns, rows)
        with db:
            db.execute("INSERT INTO statements (created, hash, entries) VALUES (?,?,?)", (teraz(), final, len(rows)))
        log(f"statement made, entries: {len(rows)}")
        return {"name": f"zestawienie-{today().isoformat()}.html", "html": text, "hash": final}


def kontrakt(opener=urllib.request.urlopen):
    """Create, read, update, read, delete an expense with a document in the test group, and
    load the test photo through Spliit's /_next/image. Raises on any difference."""
    konf = konfiguracja()
    gid = konf.get("test")
    if not gid:
        raise Blad("W pliku sekretu Spliit brak test= (grupa testowa).")
    g = grupa(gid, opener)
    osoby = g.get("participants") or []
    if len(osoby) < 2:
        raise Blad("Grupa testowa potrzebuje dwóch uczestników.")
    sciezka = os.path.join(SPLIIT_ZDJECIA, TEST_ZDJECIE)
    if not os.path.exists(sciezka):
        zapisz_plik(sciezka, png_1x1())
    url = f"{SPLIIT_PUBLICZNY}/paragony/{TEST_ZDJECIE}"
    eid = nowe_id()

    def wartosci(kwota, a):
        return {"expenseDate": datetime.date.today().isoformat(), "title": "Test paragonów (HOM-332)",
                "category": 9, "amount": kwota, "paidBy": osoby[0]["id"],
                "paidFor": [{"participant": osoby[0]["id"], "shares": a},
                            {"participant": osoby[1]["id"], "shares": kwota - a}],
                "splitMode": "BY_AMOUNT", "saveDefaultSplittingOptions": False, "isReimbursement": False,
                "documents": [{"id": nowe_id(), "url": url, "width": 1, "height": 1}],
                "recurrenceRule": "NONE", "notes": "Test kontraktu tRPC, usuwany od razu."}

    def sprawdz(e, kwota, a):
        udzialy = {p["participantId"]: p["shares"] for p in e.get("paidFor") or []}
        if e.get("amount") != kwota or udzialy.get(osoby[0]["id"]) != a or udzialy.get(osoby[1]["id"]) != kwota - a:
            raise Blad(f"Spliit zapisał inne kwoty niż wysłane ({e.get('amount')} zamiast {kwota}).")
        if e.get("splitMode") != "BY_AMOUNT" or [d.get("url") for d in e.get("documents") or []] != [url]:
            raise Blad("Spliit zapisał inny podział albo inne zdjęcie.")

    def remove(expense_id):
        try:
            trpc("groups.expenses.delete", {"groupId": gid, "expenseId": expense_id}, mutacja=True, opener=opener)
        except SpliitBlad:
            pass
        if pobierz_wydatek(gid, expense_id, opener) is not None:
            raise Blad("Usunięty wydatek nadal istnieje.")

    try:
        if zapisz_wydatek(gid, eid, wartosci(1234, 617), pobierz_wydatek(gid, eid, opener), opener) != "utworzono":
            raise Blad("Nowy identyfikator wydatku już istniał.")
        e = pobierz_wydatek(gid, eid, opener)
        if not e:
            raise Blad("Utworzony wydatek nie istnieje.")
        sprawdz(e, 1234, 617)
        if zapisz_wydatek(gid, eid, wartosci(2001, 1001), e, opener) != "poprawiono":
            raise Blad("Poprawka utworzyła drugi wydatek.")
        e = pobierz_wydatek(gid, eid, opener)
        sprawdz(e, 2001, 1001)
        if amount_state(e) != amount_state(wartosci(2001, 1001)):   # HOM-1234: else every send would ask
            raise Blad("Spliit zwraca inne pola kwotowe niż wysłane.")
    finally:
        remove(eid)
    # HOM-2099: a settlement with our own id comes back as a reimbursement between the same two people
    payment = {"day": datetime.date.today().isoformat(), "amount_gr": 1234, "method": "cash", "payer": "owner"}
    eid = nowe_id()
    try:
        zapisz_wydatek(gid, eid, settlement_form(payment, *osoby[:2]), None, opener)
        state = settlement_state(pobierz_wydatek(gid, eid, opener))
        if not state or not same_settlement(payment, state, *osoby[:2]):
            raise Blad("Spliit zapisał inny zwrot niż wysłany.")
    finally:
        remove(eid)
    q = urllib.parse.urlencode({"url": url, "w": 640, "q": 75})
    try:
        with opener(urllib.request.Request(f"{SPLIIT}/_next/image?{q}"), timeout=TIMEOUT) as r:
            typ = r.headers.get("Content-Type", "")
    except (urllib.error.URLError, OSError) as e:
        raise Blad(f"/_next/image: {type(e).__name__}: {str(e)[:120]}")
    if not typ.startswith("image/"):
        raise Blad(f"/_next/image: {typ} zamiast obrazu")
    return "create, get, update, get, delete, zwrot i /_next/image działają"


def grupa_testowa(opener=urllib.request.urlopen):
    """Create the test group of the contract test once; returns its id (for `test=`)."""
    g = {"name": "Test paragonów", "currency": "zł", "currencyCode": "PLN",
         "information": "Grupa testu kontraktu strony paragonów (HOM-332). Wydatki znikają same.",
         "participants": [{"name": "Test A"}, {"name": "Test B"}]}
    return trpc("groups.create", {"groupFormValues": g}, mutacja=True, opener=opener)["groupId"]


def kontrakt_do_stanu(opener=urllib.request.urlopen):
    try:
        wynik = {"ok": True, "opis": kontrakt(opener)}
    except Exception as e:   # noqa: BLE001 — any failure is a red contract
        wynik = {"ok": False, "opis": f"{type(e).__name__}: {str(e)[:300]}"}
    wynik["ts"] = time.time()
    wynik["kiedy"] = teraz()
    path = os.path.join(STAN, "kontrakt.json")
    with open(path + ".tmp", "w", encoding="utf-8") as f:
        json.dump(wynik, f, ensure_ascii=False)
    os.replace(path + ".tmp", path)
    log(f"kontrakt: {'OK' if wynik['ok'] else 'BŁĄD'} {wynik['opis']}")
    return wynik


# --- state of the Spliit groups (HOM-541) --------------------------------------------------
# Every CO_ILE_GRUPY s: per real group (`grupa=`, optional `grupy=a,b`; never `test=`) the total of
# expenses, each person's share, what each paid and the balance, into /stan/spliit.json
# (= /opt/firefly/stan/paragony/spliit.json, read by summary.py only). Names and amounts only:
# group and participant ids never leave this container (the group id is the group's password).

def id_grup(konf):
    """Group ids of the real groups, in secret order, without the test group."""
    ids = [konf.get("grupa", "")] + konf.get("grupy", "").split(",")
    wynik = []
    for g in (i.strip() for i in ids):
        if g and g != konf.get("test") and g not in wynik:
            wynik.append(g)
    return wynik


def wszystkie_wydatki(gid, opener=urllib.request.urlopen):
    """All expenses of a group: groups.expenses.list pages (cursor = offset)."""
    wydatki, kursor = [], 0
    for _ in range(MAX_STRON):
        d = trpc("groups.expenses.list", {"groupId": gid, "cursor": kursor, "limit": NA_STRONE},
                 opener=opener)
        wydatki += d.get("expenses") or []
        if not d.get("hasMore"):
            return wydatki
        kursor = d.get("nextCursor") or len(wydatki)
    raise Blad(f"Grupa Spliit ma ponad {MAX_STRON * NA_STRONE} wydatków.")


def udzialy(wydatek):
    """{participant id: share in grosze (float)} of one expense, as Spliit splits it."""
    kwota = wydatek["amount"]
    osoby = wydatek.get("paidFor") or []
    tryb = wydatek.get("splitMode") or "EVENLY"
    suma_udzialow = sum(p.get("shares") or 0 for p in osoby)
    wynik = {}
    for p in osoby:
        pid = p["participant"]["id"]
        if tryb == "BY_AMOUNT":
            wynik[pid] = float(p.get("shares") or 0)
        elif tryb == "BY_PERCENTAGE":
            wynik[pid] = kwota * (p.get("shares") or 0) / 10000
        elif tryb == "BY_SHARES" and suma_udzialow:
            wynik[pid] = kwota * (p.get("shares") or 0) / suma_udzialow
        else:
            wynik[pid] = kwota / len(osoby)
    return wynik


def podsumuj_grupe(g, wydatki, saldo, ja, ona):
    """Tile data of one group (no ids): total, per person share/paid/balance, reimbursements."""
    imiona = {p["id"]: p["name"] for p in g.get("participants") or []}
    udzial = {pid: 0.0 for pid in imiona}
    zaplacil = {pid: 0 for pid in imiona}
    suma, liczba, ostatni = 0, 0, ""
    for w in wydatki:
        if w.get("isReimbursement"):
            continue
        suma += w["amount"]
        liczba += 1
        ostatni = max(ostatni, str(w.get("expenseDate") or "")[:10])
        pid = (w.get("paidBy") or {}).get("id")
        if pid:
            zaplacil[pid] = zaplacil.get(pid, 0) + w["amount"]
        for pid, u in udzialy(w).items():
            udzial[pid] = udzial.get(pid, 0.0) + u
    bilans = (saldo or {}).get("balances") or {}
    # Rounded shares add up to the total: the rounding remainder stays with the owner.
    zaokr = {pid: round(u) for pid, u in udzial.items() if pid != ja["id"]}
    zaokr[ja["id"]] = suma - sum(zaokr.values())

    def osoba(p):
        pid = p["id"]
        return {"imie": p["name"], "udzial": zaokr.get(pid, 0), "zaplacil": zaplacil.get(pid, 0),
                "saldo": int((bilans.get(pid) or {}).get("total") or 0)}

    splaty = [{"od": imiona.get(r.get("from"), "?"), "do": imiona.get(r.get("to"), "?"),
               "kwota": int(r.get("amount") or 0)} for r in (saldo or {}).get("reimbursements") or []]
    return {"nazwa": g.get("name") or "?", "waluta": g.get("currency") or "zł", "wydatki": liczba,
            "suma": suma, "ostatni": ostatni or None, "ja": osoba(ja), "partnerka": osoba(ona),
            "splaty": splaty}


def grupy(opener=urllib.request.urlopen):
    konf = konfiguracja()
    wynik = []
    for gid in id_grup(konf):
        try:
            g = grupa(gid, opener)
            ja, ona = uczestnicy(g, konf)
            wydatki = wszystkie_wydatki(gid, opener)
            saldo = trpc("groups.balances.list", {"groupId": gid}, opener=opener)
            wynik.append(podsumuj_grupe(g, wydatki, saldo, ja, ona))
        except Blad as e:
            # Blad texts are ours and tRPC errors name only the procedure: no id in them.
            wynik.append({"nazwa": None, "blad": str(e)[:200]})
    return wynik


def grupy_do_stanu(opener=urllib.request.urlopen):
    try:
        wynik = {"ok": True, "grupy": grupy(opener)}
    except Exception as e:   # noqa: BLE001 — any failure is shown on the tile
        wynik = {"ok": False, "blad": f"{type(e).__name__}: {str(e)[:200]}", "grupy": []}
    wynik["ts"] = time.time()
    path = os.path.join(STAN, "spliit.json")
    with open(path + ".tmp", "w", encoding="utf-8") as f:
        json.dump(wynik, f, ensure_ascii=False)
    os.replace(path + ".tmp", path)
    return wynik


def zdrowie(now=None):
    """(status, text) for /zdrowie: 200 while the last contract test passed and is recent."""
    now = time.time() if now is None else now
    try:
        with open(os.path.join(STAN, "kontrakt.json"), encoding="utf-8") as f:
            k = json.load(f)
    except (OSError, ValueError):
        return 503, "brak wyniku testu kontraktu Spliit"
    # No details here (no login): the error text is on the page and in the container log.
    if not k.get("ok"):
        return 503, "test kontraktu Spliit nie przeszedł " + str(k.get("kiedy"))
    if now - float(k.get("ts") or 0) > TEST_WAZNY:
        return 503, "test kontraktu Spliit nieaktualny (ostatni " + str(k.get("kiedy")) + ")"
    return 200, "ok " + str(k.get("kiedy"))


def stan_kontraktu():
    """One line for the list page (behind login): the last contract test with its error."""
    try:
        with open(os.path.join(STAN, "kontrakt.json"), encoding="utf-8") as f:
            k = json.load(f)
    except (OSError, ValueError):
        return "<p class=ost>Test Spliit jeszcze nie przeszedł ani razu.</p>"
    if k.get("ok"):
        return f"<p class=m>Test Spliit: ok ({html.escape(str(k.get('kiedy')))}).</p>"
    return (f"<p class=ost>Test Spliit nie przeszedł ({html.escape(str(k.get('kiedy')))}): "
            f"{html.escape(str(k.get('opis')))}. Wysyłka do Spliit może nie działać.</p>")


# --- nightly reconciliation (HOM-1233): written by reconciliation.py, shown here ------------

def load_reconciliation():
    try:
        with open(os.path.join(STAN, "reconciliation.json"), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def write_section(r):
    """The last reconciliation as a section of a daily report: the offer `uzgodnienie` in module.yaml.
    Without any result only the folder is made. A failure is only logged: the section then ages."""
    try:
        path = os.path.join(STAN, SECTION_FILE)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        if r:
            zapisz_plik(path, json.dumps({
                "schema": 1, "ts": r["ts"], "max_age": RECONCILIATION_MAX_AGE, "footer": r["report"],
                "stale": "🔁 Paragony: brak świeżego uzgodnienia"}, ensure_ascii=False).encode())
    except (OSError, KeyError, TypeError) as e:
        log(f"sekcja raportu: {type(e).__name__}")


def reconciliation_due(now=None):
    """No successful run since the last RECONCILIATION_HOUR."""
    now = now or datetime.datetime.now()
    last = now.replace(hour=RECONCILIATION_HOUR, minute=0, second=0, microsecond=0)
    if now < last:
        last -= datetime.timedelta(days=1)
    return load_reconciliation().get("ts", 0) < last.timestamp()


def run_reconciliation():
    """A process of its own: reconciliation.py imports this module. A failed run keeps the old file and
    is tried again in the next round."""
    script = os.path.join(os.path.dirname(os.path.abspath(__file__)), "reconciliation.py")
    try:
        subprocess.run([sys.executable, "-u", script], timeout=900, check=False)
    except (OSError, subprocess.TimeoutExpired) as e:
        log(f"reconciliation: {type(e).__name__}")


def reconciliation_status(now=None):
    """The last reconciliation for the list page: differences with links, or that there is no fresh one."""
    r = load_reconciliation()
    if (time.time() if now is None else now) - r.get("ts", 0) > RECONCILIATION_MAX_AGE:
        when = f" (ostatnie {html.escape(r['when'])})" if r else ""
        return f"<p class=ost>Paragony, Spliit i Firefly: brak świeżego uzgodnienia{when}.</p>"
    settlements = r.get("settlements") or []            # absent in a result of an older version
    if not r["differences"] and not settlements:
        return f"<p class=m>Uzgodnienie ze Spliit i Firefly: bez różnic ({html.escape(r['when'])}).</p>"
    rows = "".join(f"<li><a href='{PREFIX}/{int(d['receipt'])}'>{html.escape(d['shop'])} {html.escape(d['date'])}</a>: "
                   f"{html.escape('; '.join(d['lines']))}</li>" for d in r["differences"])
    rows += "".join(f"<li><a href='{PREFIX}/rozliczenia'>Rozliczenie</a>: {html.escape(s)}</li>" for s in settlements)
    return f"<p class=ost>Różnice z uzgodnienia ze Spliit i Firefly ({html.escape(r['when'])}):</p><ul>{rows}</ul>"


def pass_status(now=None):
    """The last pass of the receipt step and the time to the next one (HOM-2102). The step writes
    paragony.json next to its store at its end, so the file's time is that end; other steps of the
    pass follow, hence „około”."""
    now = time.time() if now is None else now
    try:
        with open(os.path.join(os.path.dirname(BAZA_PARAGONOW), "paragony.json"), encoding="utf-8") as f:
            error = json.load(f).get("blad")
            end = os.fstat(f.fileno()).st_mtime
    except (OSError, ValueError, AttributeError):
        return "<p class=ost>Automat czytający skany nie zapisał jeszcze żadnego przebiegu.</p>"
    done, day = datetime.datetime.fromtimestamp(end), datetime.datetime.fromtimestamp(now).date()
    when = done.strftime("%H:%M" if done.date() == day else "%d.%m.%Y %H:%M")
    out = f"<p class=ost>Ostatni przebieg automatu miał błąd: {html.escape(str(error))}</p>" if error else ""
    left = min(PASS_INTERVAL, math.ceil(end + PASS_INTERVAL - now))
    if left < -PASS_LATE:
        return out + (f"<p class=ost>Automat czytający skany nie skończył przebiegu od {when}, a powinien co około "
                      f"{PASS_INTERVAL // 60} minut. Nowych paragonów może tu brakować.</p>")
    if left <= 0:
        following = PASS_RUNNING
    else:
        text = "za mniej niż minutę" if left < 60 else f"za około {math.ceil(left / 60)} min"
        following = f"<span id=countdown data-seconds={left}>{text}</span>"
    return out + f"<p class=m>Ostatnie czytanie nowych skanów: {when}. Następny przebieg {following}.</p>"


def balance_status(now=None):
    """Who owes whom in every Spliit group, from the last background read (`grupy_do_stanu`): the list
    opens without asking Spliit. An old or failed read gives a warning, never an amount."""
    now = time.time() if now is None else now
    try:
        with open(os.path.join(STAN, "spliit.json"), encoding="utf-8") as f:
            state = json.load(f)
        when = f"{datetime.datetime.fromtimestamp(state['ts']):%d.%m.%Y %H:%M}"
        problems = [g["blad"] for g in state["grupy"] if g.get("blad")] + ([] if state["ok"] else [state["blad"]])
        lines = []
        for g in state["grupy"]:
            if not g.get("blad"):
                debts = ", ".join(f"{d['od']} → {d['do']} {zl(d['kwota'], g['waluta'])}" for d in g["splaty"])
                lines.append(f"<p>{html.escape(g['nazwa'])}: <b>{html.escape(debts or 'rozliczone')}</b>"
                             f"{' do oddania' if debts else ''} <small class=m>odczyt {when}</small></p>")
        if not state["grupy"] and not problems:
            raise ValueError("no groups")
    except (OSError, ValueError, KeyError, TypeError, AttributeError, OverflowError):
        return "<p class=ost>Saldo Spliit: brak odczytu.</p>"
    if now - state["ts"] > BALANCE_MAX_AGE:
        return f"<p class=ost>Saldo Spliit: brak świeżego odczytu (ostatni {when}).</p>"
    return "".join(lines) + "".join(f"<p class=ost>Saldo Spliit: {html.escape(str(b))}</p>" for b in problems)


def tlo():
    """Background: contract test hourly, group summary every CO_ILE_GRUPY s, Firefly tags, bank
    amounts (HOM-1283) and currency corrections (HOM-532) every CO_ILE_FIREFLY s, reconciliation once a day."""
    nastepny_test = nastepne_grupy = 0
    while True:
        if time.time() >= nastepny_test:
            kontrakt_do_stanu()
            nastepny_test = time.time() + CO_ILE_TEST
        if time.time() >= nastepne_grupy:
            grupy_do_stanu()
            nastepne_grupy = time.time() + CO_ILE_GRUPY
        try:
            db, dbp = baza(), baza_paragonow()
            try:
                tagi_firefly(db, dbp)
                refresh_bank_amounts(db, dbp)
                korekty_walut(db, dbp)
            finally:
                db.close()
                dbp.close()
        except (Blad, sqlite3.Error, OSError) as e:
            log(f"tło: {type(e).__name__}: {str(e)[:160]}")
        if reconciliation_due():
            run_reconciliation()
        time.sleep(CO_ILE_FIREFLY)


# --- page -----------------------------------------------------------------------------------

STYL = """
:root{color-scheme:light dark;--t:#1f2937;--m:#6b7280;--b:#e5e7eb;--a:#2563eb;--bg:#fff;--c:#f9fafb}
@media(prefers-color-scheme:dark){:root{--t:#e5e7eb;--m:#9ca3af;--b:#374151;--a:#60a5fa;--bg:#111827;--c:#1f2937}}
body{font:15px/1.4 system-ui,sans-serif;margin:0;color:var(--t);background:var(--bg)}
main{max-width:1100px;margin:0 auto;padding:12px}
a{color:var(--a)}h1{font-size:1.3em;margin:.3em 0}h2{font-size:1.1em;margin:1em 0 .3em}.m{color:var(--m)}.ost{color:#b45309}
table{border-collapse:collapse;width:100%}td,th{padding:6px 4px;border-bottom:1px solid var(--b);text-align:left;vertical-align:top}
td.k,th.k{text-align:right;white-space:nowrap}
.uklad{display:flex;gap:16px;flex-wrap:wrap}.zdj{flex:0 1 340px}.zdj img{width:100%;border:1px solid var(--b)}
.poz{flex:1 1 480px}
.w{display:inline-flex;border:1px solid var(--b);border-radius:6px;overflow:hidden}
.w label{padding:4px 8px;cursor:pointer;white-space:nowrap}.w input{display:none}
.w input:checked+span{font-weight:600;color:var(--a)}
.w label:has(input:checked){background:var(--c)}
.suma{position:sticky;bottom:0;background:var(--bg);border-top:2px solid var(--b);padding:10px 0;margin-top:8px}
button{font:inherit;padding:8px 14px;border-radius:6px;border:1px solid var(--a);background:var(--a);color:#fff;cursor:pointer}
button.d{background:transparent;color:var(--a)}button:disabled{opacity:.5}
#komunikat{margin-left:8px}
"""


def strona(tytul_, tresc, js=""):
    skrypt = f'<script src="{PREFIX}/{js}" defer></script>' if js else ""
    return ("<!doctype html><html lang=pl><head><meta charset=utf-8>"
            "<meta name=viewport content='width=device-width,initial-scale=1'>"
            f"<title>{html.escape(tytul_)}</title><style>{STYL}</style>{skrypt}</head>"
            f"<body><main>{tresc}</main></body></html>")


def linki(host):
    ts = host.endswith(".ts.net")
    return {"paperless": PAPERLESS_TS if ts else PAPERLESS_LAN, "spliit": SPLIIT_PUBLICZNY if ts else SPLIIT_LAN}


# HOM-2103: what a receipt on the list may wait for; the keys are the ?show= values
KINDS = {"decide": "do decyzji", "correct": "kwota z banku czeka", "check": "do sprawdzenia",
         "duplicate": "możliwy duplikat", "unsent": "niewysłane"}


def strona_listy(db, dbp, host, only=None):
    """only = a key of KINDS: just these receipts; the counts always cover the whole list."""
    wiersze, counts = [], dict.fromkeys(KINDS, 0)
    cards = known_cards(db)
    twins, pdfs = possible_duplicates(dbp, db), pdf_receipts(dbp)
    for r in paragony(dbp, db):
        w, op = r["wyslane"], opcje(db, r["dokument"])
        amount = final_amount(r, paragon(dbp, r["dokument"])[1], op, known_bank_amount(db, r))
        kinds = set()
        if w and w["stan"] == "wyslano":
            stan = f"w Spliit ({html.escape(zl(w['partnerka_gr'] or 0))} {html.escape(PARTNERKA)})"
            if w["kurs_zrodlo"] == "nbp-ready" or (amount["source"] == "bank" and amount["bank"] != amount["receipt"]
                                                   and w["amount_source"] in (None, "receipt")):
                stan += ' <span class="ost">kwota z banku czeka</span>'
                kinds.add("correct")
        else:
            kinds |= {"unsent", "check"} if r["do_sprawdzenia"] else {"unsent"}   # a sent one was confirmed
            stan = '<span class="m">nie wysłany</span>'
        uwaga = ' <span class="ost" title="do sprawdzenia">⚠</span>' if r["do_sprawdzenia"] else ""
        questions = [amount_question(amount)] if amount["open"] and not (w and w["amount_source"] == "spliit") else []
        state = waiting(r, op, w, suggest_payer(r, cards)["payer"])
        if state and state["overdue"] and not state["decided"]:
            questions.append(state["text"])
        if questions:
            kinds.add("decide")
            uwaga += f' <span class="ost" title="{html.escape(" ".join(questions))}">do decyzji</span>'
        if r["dokument"] in twins:
            kinds.add("duplicate")
            uwaga += ' <span class="ost">możliwy duplikat</span>'
        if r["dokument"] % KEY_STEP in pdfs:
            uwaga += f'<br><small class="m">{pdf_position(r["dokument"], pdfs[r["dokument"] % KEY_STEP])}</small>'
        for kind in kinds:
            counts[kind] += 1
        if only and only not in kinds:
            continue
        wiersze.append(
            f"<tr><td>{html.escape(data_paragonu(r).strftime('%d.%m.%Y'))}</td>"
            f"<td><a href='{PREFIX}/{r['dokument']}'>{html.escape(r['sklep'] or '?')}</a>{uwaga}</td>"
            f"<td class=k>{html.escape(zl(amount[amount['source']], amount['currency']))}</td><td class=k>{r['n']}</td><td>{stan}</td></tr>")
    tabela = ("<table><tr><th>Data</th><th>Sklep</th><th class=k>Suma</th><th class=k>Pozycje</th><th>Spliit</th></tr>"
              + "".join(wiersze) + "</table>") if wiersze else (
                  f"<p class=m>{'Nie ma już takich paragonów.' if only else 'Brak odczytanych paragonów.'}</p>")
    links = {k: f"<a href='{PREFIX}/?show={k}'>{KINDS[k]}: {n}</a>" for k, n in counts.items() if n}
    unsent = links.pop("unsent", "")
    todo = ("<p>" + ("Czeka na Ciebie: " + " · ".join(links.values()) if links else "Nic nie czeka na Twoją decyzję.")
            + (f" <span class=m>Poza tym {unsent}</span>" if unsent else "") + "</p>")
    if only:
        tabela = f"<h2>Tylko: {KINDS[only]}</h2><p><a href='{PREFIX}/'>Pokaż wszystkie</a></p>" + tabela
    return strona("Paragony", "<h1>Paragony</h1><p class=m>Wybierz paragon, zaznacz pozycje wspólne z "
                  f"{html.escape(PARTNERKA)} i wyślij do Spliit. <a href='{PREFIX}/miesiac'>Podsumowanie miesiąca →</a>"
                  f" <a href='{PREFIX}/rozliczenia'>Rozliczenia →</a></p>"
                  + balance_status() + todo + pass_status() + reconciliation_status() + tabela + stan_kontraktu(), "countdown.js")


def strona_paragonu(db, dbp, doc_id, host, opener=urllib.request.urlopen):
    rec, poz = paragon(dbp, doc_id)
    wyb = wybory(db, doc_id, poz)
    op = opcje(db, doc_id)
    w = db.execute("SELECT * FROM wyslane WHERE dokument = ?", (doc_id,)).fetchone()
    suggestion = suggest_payer(rec, known_cards(db), shared=on_shared_account(rec))
    l = linki(host)
    dane = {"dokument": doc_id, "partnerka": PARTNERKA, "prefix": PREFIX,
            "pozycje": [{"nr": p["nr"], "nazwa": p["nazwa"], "ilosc": p["ilosc"], "kwota": p["kwota_gr"],
                         "kategoria": p["kategoria"], "rabat": p["kategoria"] == RABATY,
                         "kaucja": p["kategoria"] == KAUCJA, "wybor": wyb.get(p["nr"])} for p in poz],
            "wyslano": dict(w) if w else None, "opcje": op, "suggestion": suggestion,
            "waiting": page_waiting(rec, op, w, suggestion["payer"]),
            # A2: the page asks which payment holds while the choice is open, and keeps it changeable
            "sprzecznosc": gotowka_z_kontem(rec)}
    try:
        bank = read_bank_amount(db, rec, opener)
    except FIREFLY_ERRORS as e:             # the page still opens, a send reads it again
        log(f"bank amount #{doc_id}: {type(e).__name__}: {str(e)[:120]}")
        bank = known_bank_amount(db, rec)
    try:
        dane["podzial"] = final_split(rec, poz, wyb, dict(op, payer=op["payer"] or suggestion["payer"]), bank)
    except Blad as e:
        dane["blad"] = str(e)
    powody = json.loads(rec.get("powody") or "[]")
    ostrz = (f"<p class=ost>Do sprawdzenia: {html.escape('; '.join(powody))}</p>" if rec.get("do_sprawdzenia") else "")
    for t in possible_duplicates(dbp, db).get(doc_id, []):
        same_pdf = t["dokument"] % KEY_STEP == doc_id % KEY_STEP
        ostrz += (f"<div class=duplicate><p class=ost>Możliwy duplikat: <a href='{PREFIX}/{t['dokument']}'>"
                  f"{html.escape(duplicate_text(db, t))}</a></p><p class=m>Ten sam zakup? "
                  + ("Oba są w jednym PDF. Nie usuwaj tego dokumentu, tylko wyślij do Spliit jeden z nich." if same_pdf else
                     "Usuń zbędny dokument w Paperless, a jeśli jego wydatek jest już w Spliit, usuń go też tam.")
                  + f"</p><p><button class=d data-other={t['dokument']}>To osobne zakupy</button> <span></span></p></div>")
    pdf = pdf_receipts(dbp).get(doc_id % KEY_STEP)
    if pdf:
        others = ", ".join(f"<a href='{PREFIX}/{r['dokument']}'>{html.escape(r['sklep'] or '?')}, "
                           f"{html.escape(zl(r['suma_gr'] or 0, currency_of(r)))}</a>" for r in pdf if r["dokument"] != doc_id)
        ostrz += f"<p>To {pdf_position(doc_id, pdf)}. Pozostałe: {others}</p>"
    firefly_ = (f"<a href='/transactions/show/{int(rec['firefly_tx'])}'>transakcja w Firefly</a>"
                if rec.get("firefly_tx") else "<span class=m>bez transakcji w Firefly (jeszcze)</span>")
    nearest = None
    if not rec.get("firefly_tx") and bank_may_come(rec, op) and (op["payer"] or suggestion["payer"]) != "partner":
        try:
            nearest = nearest_transaction(rec, dbp, opener)
        except (*FIREFLY_ERRORS, IndexError) as e:      # only a hint: the page opens without it
            log(f"nearest transaction #{doc_id}: {type(e).__name__}: {str(e)[:120]}")
    hint = (f"<p class=m>Podpowiedź: najbliższa transakcja w Firefly to <a href='/transactions/show/{nearest['id']}'>"
            f"{html.escape(nearest['text'])}</a>. Sprawdź, czy to ten zakup: strona sama jej nie połączy.</p>" if nearest else "")
    zdj = (f"<img src='{PREFIX}/zdjecie/{doc_id}.jpg' alt='zdjęcie paragonu'>"
           if os.path.exists(os.path.join(ZDJECIA, f"{doc_id}.jpg")) else "<p class=m>Zdjęcie jeszcze nie gotowe.</p>")
    tresc = (f"<p><a href='{PREFIX}/'>← Paragony</a></p>"
             f"<h1>{html.escape(rec.get('sklep') or '?')} · {data_paragonu(rec):%d.%m.%Y} · {html.escape(zl(rec.get('suma_gr') or 0))}</h1>"
             f"<p><a href='{l['paperless']}/documents/{doc_id % KEY_STEP}/details'>dokument w Paperless</a> · {firefly_}"
             f" · <a href='{l['spliit']}/'>Spliit</a></p>"
             f"<p>Płatność: {html.escape(payment_info(rec, op))}</p>{hint}{ostrz}"
             f"<div class=uklad><div class=zdj>{zdj}</div><div class=poz><table id=pozycje></table>"
             "<div class=suma><div id=podsumowanie></div><p><button class=d id=zapisz>Zapisz wybór</button> "
             "<button id=wyslij>Do Spliit</button><span id=komunikat></span></p></div></div></div>"
             "<script type='application/json' id=dane>"
             + json.dumps(dane, ensure_ascii=False).replace("<", "\\u003c") + "</script>")
    return strona(f"Paragon {rec.get('sklep') or ''}", tresc, js="paragony.js")


# --- month view (HOM-352) ------------------------------------------------------------------

DZIEN = "COALESCE(NULLIF(p.data, ''), substr(p.odczytano, 1, 10))"
MIESIACE_PL = ("styczeń", "luty", "marzec", "kwiecień", "maj", "czerwiec", "lipiec", "sierpień",
               "wrzesień", "październik", "listopad", "grudzień")
TOP_PRODUKTY = 15


def miesiace(dbp):
    """Months (YYYY-MM) that have read receipts, newest first."""
    return [r[0] for r in dbp.execute(
        f"SELECT DISTINCT substr({DZIEN}, 1, 7) m FROM paragony p WHERE czy_paragon = 1 ORDER BY m DESC")
        if re.fullmatch(r"\d{4}-\d{2}", r[0] or "")]


def nazwa_miesiaca(m):
    rok, mies = m.split("-")
    return f"{MIESIACE_PL[int(mies) - 1]} {rok}"


def podsumowanie(dbp, db, miesiac):
    """Totals of one month: categories, shops, most bought products, partner's part sent to Spliit."""
    rec = [dict(r) for r in dbp.execute(
        f"SELECT p.dokument, p.sklep, p.suma_gr FROM paragony p WHERE czy_paragon = 1 AND {DZIEN} LIKE ?",
        (miesiac + "-%",))]
    docs = [r["dokument"] for r in rec]
    znaki = ",".join("?" * len(docs))
    kategorie, produkty = {}, {}
    if docs:
        for r in dbp.execute(f"SELECT nazwa, klucz, kwota_gr, kategoria FROM pozycje WHERE dokument IN ({znaki})"
                             " ORDER BY dokument, nr",
                             docs):
            kwota = r["kwota_gr"] or 0
            kategorie[r["kategoria"]] = kategorie.get(r["kategoria"], 0) + kwota
            if r["kategoria"] == RABATY:
                continue
            pr = produkty.setdefault(r["klucz"], {"nazwa": r["nazwa"], "razy": 0, "gr": 0})
            pr["razy"] += 1
            pr["gr"] += kwota
    sklepy = {}
    for r in rec:
        nazwa = re.sub(r"\s+", " ", r["sklep"] or "").strip() or "?"
        s = sklepy.setdefault(nazwa.casefold(), {"nazwa": nazwa, "n": 0, "gr": 0})
        s["n"] += 1
        s["gr"] += r["suma_gr"] or 0
    partnerka = 0
    if docs:
        partnerka = db.execute(f"SELECT COALESCE(SUM(partnerka_gr), 0) FROM wyslane WHERE stan = 'wyslano'"
                               f" AND dokument IN ({znaki})", docs).fetchone()[0]
    return {
        "miesiac": miesiac, "paragony": len(rec), "suma_gr": sum(r["suma_gr"] or 0 for r in rec),
        "pozycje_gr": sum(kategorie.values()), "partnerka_gr": partnerka,
        "kategorie": sorted(kategorie.items(), key=lambda k: (-k[1], k[0])),
        "sklepy": sorted(sklepy.values(), key=lambda k: (-k["gr"], k["nazwa"])),
        "produkty": sorted(produkty.values(), key=lambda k: (-k["razy"], -k["gr"], k["nazwa"]))[:TOP_PRODUKTY],
    }


def strona_miesiaca(db, dbp, miesiac=None):
    lista = miesiace(dbp)
    if not lista:
        return strona("Paragony: miesiąc", f"<p><a href='{PREFIX}/'>← Paragony</a></p>"
                      "<p class=m>Brak odczytanych paragonów.</p>")
    if miesiac not in lista:
        miesiac = lista[0]
    d = podsumowanie(dbp, db, miesiac)
    wybor = " · ".join(f"<b>{html.escape(nazwa_miesiaca(m))}</b>" if m == miesiac else
                       f"<a href='{PREFIX}/miesiac?m={m}'>{html.escape(nazwa_miesiaca(m))}</a>" for m in lista[:12])
    baza_ = d["pozycje_gr"] or 1

    def proc(gr):
        return f"{round(100 * gr / baza_)}%" if d["pozycje_gr"] > 0 and gr > 0 else ""

    kat = "".join(f"<tr><td>{html.escape(k)}</td><td class=k>{html.escape(zl(gr))}</td><td class=k>{proc(gr)}</td></tr>"
                  for k, gr in d["kategorie"])
    skl = "".join(f"<tr><td>{html.escape(s['nazwa'])}</td><td class=k>{s['n']}</td>"
                  f"<td class=k>{html.escape(zl(s['gr']))}</td></tr>" for s in d["sklepy"])
    prod = "".join(f"<tr><td>{html.escape(x['nazwa'])}</td><td class=k>{x['razy']}</td>"
                   f"<td class=k>{html.escape(zl(x['gr']))}</td></tr>" for x in d["produkty"])
    tresc = (f"<p><a href='{PREFIX}/'>← Paragony</a></p>"
             f"<h1>Paragony: {html.escape(nazwa_miesiaca(miesiac))}</h1><p class=m>{wybor}</p>"
             f"<p>{d['paragony']} paragonów, razem <b>{html.escape(zl(d['suma_gr']))}</b>"
             f" · część {html.escape(PARTNERKA)} wysłana do Spliit: {html.escape(zl(d['partnerka_gr']))}</p>"
             "<h2>Kategorie produktów</h2><table><tr><th>Kategoria</th><th class=k>Kwota</th><th class=k>Udział</th></tr>"
             f"{kat}</table>"
             "<h2>Sklepy</h2><table><tr><th>Sklep</th><th class=k>Paragony</th><th class=k>Kwota</th></tr>"
             f"{skl}</table>"
             f"<h2>Najczęściej kupowane</h2><table><tr><th>Produkt</th><th class=k>Ile razy</th><th class=k>Kwota</th></tr>"
             f"{prod or '<tr><td class=m colspan=3>Brak pozycji.</td></tr>'}</table>")
    return strona(f"Paragony: {nazwa_miesiaca(miesiac)}", tresc)


# --- settlements page (HOM-2099) ------------------------------------------------------------

def settlements_page(db, host, opener=urllib.request.urlopen):
    """The debt, a form for money given back, all settlements and the statements. Opens without Spliit too,
    then only with what is stored here."""
    data = {"prefix": PREFIX, "id": nowe_id()}      # the id of the next settlement: minted once per page view
    try:
        gid, me, partner = settlement_group(opener)
        rows = settlement_rows(db, wszystkie_wydatki(gid, opener), me, partner)
        debt = pair_debt(trpc("groups.balances.list", {"groupId": gid}, opener=opener), me, partner)
    except Blad as e:
        me, partner = {"name": "ja"}, {"name": PARTNERKA}
        rows = [{"id": r["expense_id"], "day": r["day"], "amount": r["amount_gr"], "payer": r["payer"],
                 "kind": METHODS[r["method"]], "status": "nie sprawdzone w Spliit", "problem": False}
                for r in db.execute("SELECT * FROM settlements ORDER BY day DESC")]
        top = f"<p class=ost>{html.escape(str(e))}</p>"
    else:
        data["seen"] = {r["id"]: r["seen"] for r in rows if r["problem"]}

        def option(name, value, text, checked):
            return f"<label><input type=radio name={name} value={value}{' checked' if checked else ''}><span>{html.escape(text)}</span></label>"
        text = debt_text(debt, me, partner)
        top = (f"<p>Teraz: <b>{html.escape(text)}</b></p><h2>Nowa wpłata</h2><form id=wplata autocomplete=off>"
               f"<p>Kto płaci: <span class=w>{option('payer', 'partner', partner['name'], debt >= 0)}"
               f"{option('payer', 'owner', me['name'], debt < 0)}</span></p>"
               f"<p>Jak: <span class=w>{option('method', 'cash', METHODS['cash'], True)}"
               f"{option('method', 'transfer', METHODS['transfer'], False)}</span></p>"
               f"<p><label>Kwota (zł): <input name=amount inputmode=decimal size=10 value=\"{zl(abs(debt)).split()[0] if debt else ''}\"></label>"
               " <small class=m>może być częścią długu</small></p>"
               f"<p><label>Dzień: <input type=date name=day value={today().isoformat()} max={today().isoformat()}></label></p>"
               "<p><button id=zapisz>Zapisz i wyślij do Spliit</button></p></form>")
    names = {"owner": me["name"], "partner": partner["name"]}
    lines = "".join(
        f"<tr><td>{datetime.date.fromisoformat(r['day']):%d.%m.%Y}</td><td>{html.escape(names[r['payer']])}<br>"
        f"<small class=m>{html.escape(r['kind'])}</small></td>"
        f"<td class=k>{html.escape(zl(r['amount']))}</td>"
        f"<td{' class=ost' if r['problem'] else ''}>{html.escape(r['status'])}"
        + (f"<br><button class=d data-id={r['id']}>Przyjmij stan ze Spliit</button>" if r["problem"] else "")
        + "</td></tr>" for r in rows)
    table = ("<div style='overflow-x:auto'><table><tr><th>Dzień</th><th>Kto płaci</th><th class=k>Kwota</th><th>Stan</th></tr>"
             + lines + "</table></div>") if rows else "<p class=m>Brak wpłat.</p>"
    made = "".join(f"<li>{html.escape(s['created'].replace('T', ' '))}, wpisów: {s['entries']}<br><code style='overflow-wrap:anywhere'>{s['hash']}</code></li>"
                   for s in db.execute("SELECT * FROM statements ORDER BY id DESC"))
    return strona("Rozliczenia", f"<p><a href='{PREFIX}/'>← Paragony</a> · <a href='{linki(host)['spliit']}/'>Spliit</a></p>"
                  f"<h1>Rozliczenia</h1>{top}<p id=komunikat role=status></p><h2>Wpłaty</h2>{table}"
                  "<p class=m>„Przyjmij stan ze Spliit” zapisuje tutaj to, co jest w Spliit. W Spliit niczego nie zmienia.</p>"
                  f"<h2>Zestawienie dla: {html.escape(partner['name'])}</h2><p>Jeden plik ze wszystkimi wpisami. Zmianę w pliku "
                  "widać po otwarciu, a cały plik sprawdzisz, porównując skrót końcowy z listą niżej.</p>"
                  f"<p><button class=d id=zestawienie>Pobierz zestawienie</button></p><ul>{made}</ul>"
                  "<script type='application/json' id=dane>"
                  + json.dumps(data, ensure_ascii=False).replace("<", "\\u003c") + "</script>", js="settlements.js")


class Obsluga(BaseHTTPRequestHandler):
    server_version = "paragony"
    sys_version = ""

    def log_message(self, fmt, *args):   # no access log with paths in docker logs
        pass

    def odpowiedz(self, status, tresc, typ="text/html; charset=utf-8", naglowki=None):
        dane = tresc if isinstance(tresc, bytes) else tresc.encode()
        self.send_response(status)
        self.send_header("Content-Type", typ)
        self.send_header("Content-Length", str(len(dane)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "same-origin")
        self.send_header("Content-Security-Policy",
                         "default-src 'self'; img-src 'self'; style-src 'unsafe-inline'; script-src 'self';"
                         " frame-ancestors 'none'; form-action 'self'")
        for k, v in (naglowki or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(dane)

    def json_(self, status, obj):
        self.odpowiedz(status, json.dumps(obj, ensure_ascii=False), "application/json; charset=utf-8")

    def sciezka(self):
        p = urllib.parse.urlsplit(self.path).path
        return p[len(PREFIX):] if p.startswith(PREFIX) else None

    def do_GET(self):
        if urllib.parse.urlsplit(self.path).path == "/loans-auth":   # auth_request of /homelab/loans/
            return self.odpowiedz(loans_page.owner_check(self.headers.get("Cookie"),
                                                         os.environ.get("LOANS_OWNER")), "")
        p = self.sciezka()
        host = self.headers.get("Host", "")
        try:
            if p == "/zdrowie":
                status, tekst = zdrowie()
                return self.odpowiedz(status, tekst, "text/plain; charset=utf-8")
            if p in ("", None):
                return self.odpowiedz(301, "", naglowki={"Location": PREFIX + "/"})
            if p in ("/paragony.js", "/settlements.js", "/countdown.js"):
                with open(os.path.join(os.path.dirname(JS), p[1:]), "rb") as f:
                    return self.odpowiedz(200, f.read(), "application/javascript; charset=utf-8")
            m = re.fullmatch(r"/zdjecie/(\d{1,9})\.jpg", p)
            if m:
                with open(os.path.join(ZDJECIA, f"{int(m.group(1))}.jpg"), "rb") as f:
                    return self.odpowiedz(200, f.read(), "image/jpeg")
            db, dbp = baza(), baza_paragonow()
            try:
                if p == "/":
                    only = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query).get("show", [""])[0]
                    return self.odpowiedz(200, strona_listy(db, dbp, host, only if only in KINDS else None))
                if p == "/rozliczenia":
                    return self.odpowiedz(200, settlements_page(db, host))
                if p == "/miesiac":
                    m = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query).get("m", [""])[0]
                    return self.odpowiedz(200, strona_miesiaca(db, dbp, m if re.fullmatch(r"\d{4}-\d{2}", m) else None))
                m = re.fullmatch(r"/(\d{1,9})", p)
                if m:
                    return self.odpowiedz(200, strona_paragonu(db, dbp, int(m.group(1)), host))
            finally:
                db.close()
                dbp.close()
            self.odpowiedz(404, strona("Nie ma", "<p>Nie ma takiej strony.</p>"))
        except FileNotFoundError:
            self.odpowiedz(404, strona("Nie ma", "<p>Nie ma takiego pliku.</p>"))
        except Blad as e:
            self.odpowiedz(404, strona("Paragony", f"<p><a href='{PREFIX}/'>← Paragony</a></p><p>{html.escape(str(e))}</p>"))
        except (sqlite3.Error, OSError) as e:
            log(f"GET: {type(e).__name__}: {str(e)[:160]}")
            self.odpowiedz(503, strona("Paragony", "<p>Baza paragonów chwilowo niedostępna, spróbuj za chwilę.</p>"))

    def do_POST(self):
        p = self.sciezka()
        # Same-origin JSON only: the custom header forces a CORS preflight that never succeeds here.
        if (self.headers.get("X-Paragony") != "1" or "application/json" not in self.headers.get("Content-Type", "")
                or self.headers.get("Sec-Fetch-Site", "same-origin") != "same-origin"):
            return self.json_(403, {"blad": "Zła prośba."})
        m = re.fullmatch(r"/rozliczenia/(zapisz|przyjmij|zestawienie)", p or "")
        if m:
            return self.settlement_post(m.group(1))
        m = re.fullmatch(r"/(\d{1,9})/(podglad|zapisz|wyslij|separate)", p or "")
        if not m:
            return self.json_(404, {"blad": "Nie ma."})
        doc_id, co = int(m.group(1)), m.group(2)
        try:
            body = self.json_body()
            nowe = body.get("wybory") or {}
            if not isinstance(nowe, dict):
                raise Blad("Zły wybór.")
            nowe_op = {k: body[k] for k in ("korekta", "platnosc", "payer", "amount", "without_bank") if k in body}
            db, dbp = baza(), baza_paragonow()
            try:
                rec, poz = paragon(dbp, doc_id)
                if co == "separate":
                    return self.json_(200, mark_separate(db, dbp, doc_id, body.get("other")))

                def answer(result, op):
                    row = db.execute("SELECT * FROM wyslane WHERE dokument = ?", (doc_id,)).fetchone()
                    return self.json_(200, dict(result, waiting=page_waiting(rec, op, row)))
                if co == "podglad":
                    wyb = dict(wybory(db, doc_id, poz))
                    kaucje = {p["nr"] for p in poz if p["kategoria"] == KAUCJA}
                    for k, v in nowe.items():
                        if v in WYBORY or (v == POZA and int(k) in kaucje):
                            wyb[int(k)] = v
                    op = opcje(db, doc_id, nowe_op)
                    return answer({"podzial": final_split(rec, poz, wyb, op, known_bank_amount(db, rec))}, op)
                op = opcje(db, doc_id, nowe_op)     # checked before anything is saved
                zapisz_wybory(db, doc_id, poz, nowe)
                zapisz_opcje(db, doc_id, nowe_op)
                remember_card(db, rec, nowe_op.get("payer"))
                if co == "zapisz":
                    return answer({"podzial": final_split(rec, poz, wybory(db, doc_id, poz), op,
                                                          known_bank_amount(db, rec))}, op)
                return answer(wyslij(doc_id, db, dbp, confirmed=body.get("confirmed"),
                                     decision=body.get("decision"), seen=body.get("seen")), op)
            finally:
                db.close()
                dbp.close()
        except NeedsConfirmation as e:          # a question, not a failed send: no blad stored
            self.json_(409, {"blad": str(e), "confirm": e.reasons})
        except SpliitChanged as e:
            self.json_(409, {"blad": str(e), "changed": e.lines, "state": e.state})
        except Blad as e:
            if co == "wyslij":
                self._zapisz_blad(doc_id, str(e))
            self.json_(400, {"blad": str(e)})
        except (ValueError, sqlite3.Error, OSError, urllib.error.URLError, KeyError) as e:
            log(f"POST {co} #{doc_id}: {type(e).__name__}: {str(e)[:160]}")
            self.json_(500, {"blad": f"Błąd: {type(e).__name__}. Szczegóły w logu kontenera paragony."})

    def json_body(self):
        dl = int(self.headers.get("Content-Length") or 0)
        if dl > 100_000:
            raise Blad("Za duża prośba.")
        body = json.loads(self.rfile.read(dl) or b"{}")
        if not isinstance(body, dict):
            raise Blad("Zła prośba.")
        return body

    def settlement_post(self, action):
        try:
            body = self.json_body()
            db = baza()
            try:
                if action == "zapisz":
                    result = settle(db, body, body.get("confirmed"))
                elif action == "przyjmij":
                    result = take_over(db, body.get("id"), body.get("seen"))
                else:
                    result = make_statement(db)
            finally:
                db.close()
            self.json_(200, result)
        except SettlementQuestion as e:
            self.json_(409, {"blad": str(e), "confirm": e.lines})
        except Blad as e:
            self.json_(400, {"blad": str(e)})
        except (ValueError, sqlite3.Error, OSError, KeyError, TypeError) as e:
            log(f"POST rozliczenia/{action}: {type(e).__name__}: {str(e)[:160]}")
            self.json_(500, {"blad": f"Błąd: {type(e).__name__}. Szczegóły w logu kontenera paragony."})

    def _zapisz_blad(self, doc_id, tekst):
        try:
            db = baza()
            with db:
                db.execute("UPDATE wyslane SET blad = ? WHERE dokument = ?", (tekst[:300], doc_id))
            db.close()
        except sqlite3.Error:
            pass


def main(argv):
    co = argv[1] if len(argv) > 1 else "serwer"
    if co == "kontrakt":
        w = kontrakt_do_stanu()
        print(("OK " if w["ok"] else "BŁĄD ") + w["opis"])
        return 0 if w["ok"] else 1
    if co == "grupy":
        w = grupy_do_stanu()
        print(json.dumps(w, ensure_ascii=False, indent=1))
        return 0 if w["ok"] else 1
    if co == "grupa-testowa":
        print(grupa_testowa())
        return 0
    if co == "wyslij" and len(argv) == 3:
        db, dbp = baza(), baza_paragonow()
        print(json.dumps(wyslij(int(argv[2]), db, dbp), ensure_ascii=False))
        return 0
    if co == "serwer":
        os.makedirs(STAN, exist_ok=True)
        write_section(load_reconciliation())   # the reconciliation itself runs once a day
        baza().close()
        threading.Thread(target=tlo, daemon=True).start()
        log(f"strona na :{PORT}{PREFIX}/")
        ThreadingHTTPServer(("0.0.0.0", PORT), Obsluga).serve_forever()
        return 0
    print(__doc__.strip().splitlines()[-1])
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
