#!/usr/bin/env python3
"""Nightly read-only reconciliation of the receipts page with Spliit and Firefly (HOM-1233).

Started once a day by the background loop of paragony.py, or by hand. For every receipt sent to
Spliit it compares:
- the expense in Spliit with what the page wrote last, or with the state the owner accepted;
- the receipt as it is now (new reading, choices saved but not sent) with what was sent;
- the receipt total with the linked Firefly transaction: a difference the owner has not decided yet
  (HOM-1283); a decided one, or an amount accepted from Spliit, is silent;
- the settlements of the page with the reimbursements in Spliit (HOM-2099).
The result is /stan/reconciliation.json; the list page shows the differences, and the line
`report` goes into the section for the daily phone report (write_section() of paragony.py). A failed
run leaves the old files, so their age shows that there is no fresh result.

Nothing is written to Spliit or Firefly: every call goes through read_only(), which refuses any
method but GET, and both stores are opened read only.

Usage: reconciliation.py
"""
import datetime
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
    # an accepted amount differs from the receipt on purpose; an open one has nothing to be sent yet
    if not accepted and not split["amount"]["open"]:
        if str(rec.get("waluta") or "PLN").upper() == currency:
            paid_by = {"owner": me["id"], "partner": partner["id"]}.get(payer, expected.get("paidBy"))
            shares = {me["id"]: split["ja"], partner["id"]: split["partnerka"]}
            target = {"amount": split["kwota"], "paidBy": paid_by, "splitMode": "BY_AMOUNT",
                      "isReimbursement": False, "shares": {k: v for k, v in shares.items() if v}}
        # shortcut: a foreign receipt is compared by its original total only, not by shares; compare
        # shares too when the rate used for the send is stored
        elif current.get("originalAmount") is not None and int(current["originalAmount"]) != split["kwota"]:
            lines.append(f"Kwota w {rec['waluta']}: w Spliit {p.zl(int(current['originalAmount']), rec['waluta'])},"
                         f" do wysłania {p.zl(split['kwota'], rec['waluta'])}")
    if not expected == now == target:
        lines += p.changed_lines(expected, now, target, me, partner, currency) or ["Inny podział w Spliit niż wysłany."]
    return lines


def bank_amount(rec, opener):
    """(what the bank took in the receipt's currency or None, line about a missing transaction)."""
    if not rec.get("firefly_tx"):
        return None, []
    try:
        return p.linked_total(rec, opener), []
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return None, ["Transakcji z Firefly już nie ma."]
        raise


def reconcile(db, dbp, opener=urllib.request.urlopen):
    """{"checked", "differences": [{"receipt", "shop", "date", "lines"}], "settlements": [line]}. Any failed
    call ends the run: a partial result must not look like a full one."""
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
            bank, lines = bank_amount(rec, opener) if row["stan"] == "wyslano" else (None, [])
            split = p.final_split(rec, items, p.wybory(db, key, items), options, bank)
        except p.Blad as e:     # not a receipt after a new reading, or nothing left to split
            if row["stan"] == "wyslano":
                differences.append(dict(found, lines=[str(e)]))
            continue
        current = p.pobierz_wydatek(conf["grupa"], row["expense_id"], opener)
        if split["amount"]["open"] and not expected_state(row, me, partner)[1]:
            lines.append(p.amount_question(split["amount"]))
        lines = spliit_lines(rec, split, options["payer"], row, current, group, me, partner) + lines
        if lines:
            differences.append(dict(found, lines=lines))
    # a key of its own: older pages turn every entry of `differences` into a link to a receipt
    return {"checked": sum(r["stan"] == "wyslano" for r in rows), "differences": differences,
            "settlements": settlement_lines(db, conf["grupa"], me, partner, opener)}


def settlement_lines(db, gid, me, partner, opener):
    if not db.execute("SELECT 1 FROM settlements").fetchone():
        return []
    names = {"owner": me["name"], "partner": partner["name"]}
    return [f"{datetime.date.fromisoformat(r['day']):%d.%m.%Y}, {names[r['payer']]}, {p.zl(r['amount'])}, {r['kind']}: {r['status']}"
            for r in p.settlement_rows(db, p.wszystkie_wydatki(gid, opener), me, partner) if r["problem"]]


def write_result(result):
    n = len(result["differences"]) + len(result.get("settlements") or [])
    report = (f"🔁 Paragony: różnice ze Spliit lub Firefly: {n} (lista na stronie Paragony)" if n
              else f"🔁 Paragony: zgodne ze Spliit i Firefly, sprawdzone: {result['checked']}")
    path = os.path.join(p.STAN, "reconciliation.json")
    data = {"ts": time.time(), "when": p.teraz(), "report": report, **result}
    with open(path + ".tmp", "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False)
    os.replace(path + ".tmp", path)
    p.write_section(data)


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
