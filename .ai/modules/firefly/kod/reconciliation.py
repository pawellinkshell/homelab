#!/usr/bin/env python3
"""Nightly read-only reconciliation of the receipts page with Spliit and Firefly (HOM-1233).

Started once a day by the background loop of paragony.py, or by hand. For every receipt sent to
Spliit it compares:
- the expense in Spliit with what the page wrote last, or with the state the owner accepted;
- the receipt as it is now (new reading, choices saved but not sent) with what was sent;
- the receipt total with the linked Firefly transaction.
The result is /stan/reconciliation.json; the list page shows the differences and the daily phone
report (odsiew.py of poczta) its line `report`. A failed run leaves the old file, so its age shows
that there is no fresh result.

Nothing is written to Spliit or Firefly: every call goes through read_only(), which refuses any
method but GET, and both stores are opened read only.

Usage: reconciliation.py
"""
import decimal
import json
import os
import sqlite3
import sys
import time
import urllib.error
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import paragony as p  # noqa: E402


class WriteRefused(RuntimeError):
    """The job tried to change something in Spliit or Firefly."""


def read_only(opener):
    def guarded(req, timeout=None):
        if req.get_method() != "GET":
            raise WriteRefused(f"{req.get_method()} refused")
        return opener(req, timeout=timeout)
    return guarded


def expected_state(row, me, partner):
    """(state Spliit should have, whether it is a change the owner accepted)."""
    snapshot = json.loads(row["snapshot"] or "{}")
    if snapshot.get("accepted") and snapshot["sent"] == row["wyslano"]:
        return snapshot["accepted"], True
    return p.recorded_state(row, me, partner), False


def spliit_lines(rec, split, payer, row, current, group, me, partner):
    if row["stan"] != "wyslano":
        return ["Wydatek jest w Spliit, a strona nie ma potwierdzenia wysyłki."] if current else []
    if current is None:
        return ["Wydatek usunięty w Spliit."]
    now = p.amount_state(current)
    expected, accepted = expected_state(row, me, partner)
    target, lines = expected, []
    currency = p.waluta_grupy(group)
    if not accepted:            # an accepted amount differs from the receipt on purpose
        if str(rec.get("waluta") or "PLN").upper() == currency:
            paid_by = {"owner": me["id"], "partner": partner["id"]}.get(payer, expected.get("paidBy"))
            shares = {me["id"]: split["ja"], partner["id"]: split["partnerka"]}
            target = {"amount": split["kwota"], "paidBy": paid_by, "splitMode": "BY_AMOUNT",
                      "isReimbursement": False, "shares": {k: v for k, v in shares.items() if v}}
        # shortcut: a foreign receipt is compared by its original total only, not by shares; compare
        # shares too when the rate used for the send is stored
        elif current.get("originalAmount") is not None and int(current["originalAmount"]) != split["kwota"]:
            lines.append(f"Kwota w {rec['waluta']}: w Spliit {p.zl(int(current['originalAmount']), rec['waluta'])},"
                         f" z paragonu {p.zl(split['kwota'], rec['waluta'])}")
    if not expected == now == target:
        lines += p.changed_lines(expected, now, target, me, partner, currency) or ["Inny podział w Spliit niż wysłany."]
    return lines


def firefly_lines(rec, split, opener):
    """The receipt total against the linked transaction, in the receipt's currency."""
    if not rec.get("firefly_tx"):
        return []
    try:
        data = p.firefly(f"transactions/{int(rec['firefly_tx'])}", opener=opener)["data"]
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return ["Transakcji z Firefly już nie ma."]
        raise
    currency = str(rec.get("waluta") or "PLN").upper()
    total = decimal.Decimal(0)
    for t in data["attributes"]["transactions"]:
        if str(t.get("currency_code") or "").upper() == currency:
            total += abs(decimal.Decimal(str(t["amount"])))
        elif str(t.get("foreign_currency_code") or "").upper() == currency:
            total += abs(decimal.Decimal(str(t["foreign_amount"])))
        else:
            return []           # booked in another currency only: no amount to compare
    booked = int(round(total * 100))
    if booked == split["paragon"]:
        return []
    return [f"Suma paragonu {p.zl(split['paragon'], currency)}, w Firefly {p.zl(booked, currency)}"]


def reconcile(db, dbp, opener=urllib.request.urlopen):
    """{"checked", "differences": [{"receipt", "shop", "date", "lines"}]}. Any failed call ends the run:
    a partial result must not look like a full one."""
    opener = read_only(opener)
    conf = p.konfiguracja()
    if not conf.get("grupa"):
        raise p.Blad("W pliku sekretu Spliit brak grupa=.")
    group = p.grupa(conf["grupa"], opener)
    me, partner = p.uczestnicy(group, conf)
    differences, rows = [], db.execute("SELECT * FROM wyslane ORDER BY dokument DESC").fetchall()
    for row in rows:
        key = row["dokument"]
        found = {"receipt": key, "shop": f"#{key}", "date": ""}
        try:
            rec, items = p.paragon(dbp, key)
            found.update(shop=rec.get("sklep") or "?", date=f"{p.data_paragonu(rec):%d.%m.%Y}")
            options = p.opcje(db, key)
            rec = p.obowiazujaca(rec, options)
            split = p.podzial(rec, items, p.wybory(db, key, items), options["korekta"], options["payer"])
        except p.Blad as e:     # not a receipt after a new reading, or nothing left to split
            if row["stan"] == "wyslano":
                differences.append(dict(found, lines=[str(e)]))
            continue
        current = p.pobierz_wydatek(conf["grupa"], row["expense_id"], opener)
        lines = spliit_lines(rec, split, options["payer"], row, current, group, me, partner)
        if row["stan"] == "wyslano":
            lines += firefly_lines(rec, split, opener)
        if lines:
            differences.append(dict(found, lines=lines))
    return {"checked": sum(r["stan"] == "wyslano" for r in rows), "differences": differences}


def write_result(result):
    n = len(result["differences"])
    report = (f"🔁 Paragony: różnice ze Spliit lub Firefly: {n} (lista na stronie Paragony)" if n
              else f"🔁 Paragony: zgodne ze Spliit i Firefly, sprawdzone: {result['checked']}")
    path = os.path.join(p.STAN, "reconciliation.json")
    with open(path + ".tmp", "w", encoding="utf-8") as f:
        json.dump({"ts": time.time(), "when": p.teraz(), "report": report, **result}, f, ensure_ascii=False)
    os.replace(path + ".tmp", path)


def main(opener=urllib.request.urlopen):
    try:
        dbp = p.baza_paragonow()
        db = p.baza_paragonow(os.path.join(p.STAN, "podzial.sqlite"))   # read only as well
        try:
            result = reconcile(db, dbp, opener)
        finally:
            db.close()
            dbp.close()
        write_result(result)
    except (p.Blad, sqlite3.Error, OSError, ValueError, KeyError, TypeError, decimal.InvalidOperation) as e:
        p.log(f"reconciliation failed: {type(e).__name__}: {str(e)[:160]}")
        return 1
    p.log(f"reconciliation: checked {result['checked']}, differences {len(result['differences'])}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
