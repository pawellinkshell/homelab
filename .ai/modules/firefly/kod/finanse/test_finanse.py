#!/usr/bin/env python3
"""Unit tests for the Firefly III importers (HOM-151) and categories (HOM-146): python3 .ai/modules/firefly/kod/finanse/test_finanse.py

All fixtures are synthetic: no real statement data, names or account numbers.
"""
import contextlib
import datetime
import importlib.util
import io
import json
import os
import sys
import tempfile
import unittest
from decimal import Decimal as D
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))


def load(name):
    spec = importlib.util.spec_from_file_location(name, os.path.join(HERE, name + ".py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


ing, paypal, revolut, bank = load("ing_import"), load("paypal_import"), load("revolut_import"), load("bank_csv_import")
kat = load("kategorie")


def write(tmp, name, text, encoding="utf-8"):
    path = os.path.join(tmp, name)
    with open(path, "w", encoding=encoding, newline="") as fh:
        fh.write(text)
    return path


ING = '''"Lista transakcji";;;;;"Bank";
"Dokument nr 1";

"Data transakcji";"Data księgowania";"Dane kontrahenta";"Tytuł";"Nr rachunku";"Nazwa banku";"Szczegóły";"Nr transakcji";"Kwota transakcji (waluta rachunku)";"Waluta";"Kwota blokady/zwolnienie blokady";"Waluta";"Kwota płatności w walucie";"Waluta";"Saldo po transakcji";"Waluta";
2024-03-03;2024-03-03;" SKLEP  ŻÓŁW ";" Zakupy ";'11111111111111111111111111 ';"Bank A";"PRZELEW  ";'T3';-40,00;PLN;;;;;60,00;PLN;;;;;
2024-03-02;2024-03-02;" JAN TESTOWY UL. X ";" Wpływ ";'22222222222222222222222222 ';"Bank B";"PRZELEW  ";'T2';100,00;PLN;;;;;100,00;PLN;;;;;
2024-03-01;2024-03-01;" BANK ";" Uruchomienie ";'33333333333333333333333333 ';"Bank";"PRZELEW  ";'T1';1 000,50;PLN;;;;;1 000,50;PLN;;;;;

"Dokument ma charakter informacyjny";
'''


class IngTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.rows = list(ing.rows(write(self.tmp.name, "ing.csv", ING, "cp1250")))[::-1]

    def tearDown(self):
        self.tmp.cleanup()

    def test_rows_are_parsed_with_polish_numbers(self):
        self.assertEqual([r["id"] for r in self.rows], ["T1", "T2", "T3"])
        self.assertEqual(self.rows[0]["amount"], D("1000.50"))
        self.assertEqual(self.rows[2]["party"], "SKLEP ŻÓŁW")
        self.assertEqual(self.rows[2]["balance"], D("60.00"))

    def test_gap_is_rebuilt_from_the_balance_column(self):
        gaps = ing.balance_gaps(self.rows)
        # after T1 the balance is 1000.50, T2 adds 100 but the statement says 100.00 -> hidden -1000.50
        self.assertEqual([(g["date"], g["amount"]) for g in gaps], [("2024-03-02", D("-1000.50"))])
        self.assertEqual(sum(r["amount"] for r in self.rows) + sum(g["amount"] for g in gaps), D("60.00"))

    def test_no_gap_when_balances_add_up(self):
        self.assertEqual(ing.balance_gaps(self.rows[1:], opening=D("0")), [])

    def test_later_overlapping_export_adds_no_correction(self):
        full = ing.balance_gaps(self.rows)
        for start in (1, 2):                                   # exports that begin at T2 and at T3
            self.assertEqual(ing.balance_gaps(self.rows[start:]), [])
        self.assertEqual([g["id"] for g in full], ["ing-gap-T2"])   # the id is stable, so a re-import is a duplicate

    def test_opening_balance_books_the_first_row_difference(self):
        gaps = ing.balance_gaps(self.rows[2:], opening=D("0"))      # T3: -40.00 but the balance is 60.00
        self.assertEqual([(g["id"], g["amount"]) for g in gaps], [("ing-gap-T3", D("100.00"))])

    def test_own_account_gets_one_name(self):
        self.assertEqual(ing.party_name(self.rows[1], ["TESTOWY", "JAN"]), "Własny rachunek – Bank B")
        self.assertEqual(ing.party_name(self.rows[2], ["TESTOWY", "JAN"]), "SKLEP ŻÓŁW")


PAYPAL_HEAD = '"Data","Godzina","Strefa czasowa","Nazwa","Typ","Status","Waluta","Brutto","Opłata","Netto","Numer transakcji","Pomocniczy numer transakcji","Temat","Uwaga","Nazwa przedmiotu","Saldo"\n'
PAYPAL = PAYPAL_HEAD + '''"01.02.2025","10:00:00","CET","Doładowanie","Płatność ogólna","Zakończono","PLN","300,00","0,00","300,00","A1","","","","","300,00"
"02.02.2025","09:00:00","CET","Anna Test","Płatność mobilna","Zakończono","EUR","-20,00","0,00","-20,00","B2","","Kolacja","","","-20,00"
"02.02.2025","09:00:00","CET","","Ogólne przeliczenie waluty","Zakończono","PLN","-88,47","0,00","-88,47","C3","B2","","","","211,53"
"02.02.2025","09:00:00","CET","","Ogólne przeliczenie waluty","Zakończono","EUR","20,00","0,00","20,00","D4","B2","","","","0,00"
"03.02.2025","09:00:00","CET","Ktoś","Płatność mobilna","Oczekuje","PLN","-5,00","0,00","-5,00","E5","","","","","206,53"
'''


class PaypalTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = write(self.tmp.name, "pp.csv", PAYPAL, "utf-8-sig")

    def tearDown(self):
        self.tmp.cleanup()

    def run_main(self, search=200, write_code=200, stored=()):
        calls = []

        def call(method, path, token, body=None):
            calls.append(method)
            if method == "GET":
                return search, {"data": [{"id": "g1"}] if any(i in path for i in stored) else []}
            return write_code, {}
        with mock.patch.object(paypal, "call", side_effect=call), mock.patch.dict(os.environ, {"FIREFLY_TOKEN": "t" * 8}), \
                mock.patch.object(sys, "argv", ["x", "19", self.path, "--apply"]), contextlib.redirect_stdout(io.StringIO()) as out:
            try:
                paypal.main()
                code = 0
            except SystemExit as stop:
                code = stop.code
        return code, calls, out.getvalue()

    def test_apply_creates_new_rows_and_updates_stored_ones(self):
        code, calls, out = self.run_main(stored=("B2",))
        self.assertEqual((code, calls), (0, ["GET", "POST", "GET", "PUT"]))
        self.assertIn("created 1, updated 1, errors 0", out)

    def test_failed_write_or_search_ends_with_exit_code_1(self):
        code, calls, out = self.run_main(write_code=500)
        self.assertEqual(code, 1)
        self.assertIn("errors 2", out)
        code, calls, out = self.run_main(search=500)
        self.assertEqual((code, calls), (1, ["GET", "GET"]))             # a failed search writes nothing

    def test_foreign_payment_uses_paypals_own_conversion(self):
        txs = paypal.build(paypal.load([self.path]))
        self.assertEqual([t["id"] for t in txs], ["A1", "B2"])           # conversions and pending rows are not bookings
        self.assertEqual(txs[1]["amount"], D("-88.47"))
        self.assertEqual(txs[1]["foreign"], (D("20.00"), "EUR"))
        self.assertEqual(txs[1]["desc"], "Kolacja")
        self.assertEqual(sum(t["amount"] for t in txs), D("211.53"))      # = PLN balance after the last finished row

    def test_foreign_payment_without_conversion_is_an_error(self):
        broken = PAYPAL.replace('"C3","B2"', '"C3","XX"')
        with self.assertRaises(SystemExit):
            paypal.build(paypal.load([write(self.tmp.name, "bad.csv", broken, "utf-8-sig")]))


REV_HEAD = "Rodzaj,Produkt,Data rozpoczęcia,Data zrealizowania,Opis,Kwota,Opłata,Waluta,State,Saldo\n"
REV_PLN = REV_HEAD + '''Zasilenie,Bieżące,2025-01-01 10:00:00,2025-01-01 10:00:01,Zasilenie o *1111,500.00,0.00,PLN,ZAKOŃCZONO,500.00
Przelew,Bieżące,2025-01-02 08:00:00,2025-01-02 08:00:00,Aby wypłacić {to} z {from},-50.00,0.00,PLN,ZAKOŃCZONO,450.00
Przelew,Oszczędności,2025-01-02 08:00:00,2025-01-02 08:00:00,Aby wypłacić {to} z {from},50.00,0.00,PLN,ZAKOŃCZONO,50.00
Wymiana,Bieżące,2025-01-03 09:00:00,2025-01-03 09:00:00,Wymiana na EUR,-90.00,0.00,PLN,ZAKOŃCZONO,360.00
Bankomat,Bieżące,2025-01-04 09:00:00,2025-01-04 12:00:00,Wypłata gotówki,-100.00,2.00,PLN,ZAKOŃCZONO,258.00
Płatność kartą,Bieżące,2025-01-05 09:00:00,,Sklep,-10.00,0.00,PLN,COFNIĘTO,
'''
REV_EUR = REV_HEAD + '''Wymiana,Bieżące,2025-01-03 09:00:00,2025-01-03 09:00:00,Wymiana na EUR,20.00,0.00,EUR,ZAKOŃCZONO,20.00
Płatność kartą,Bieżące,2025-01-06 09:00:00,2025-01-07 09:00:00,Cafe,-20.00,0.00,EUR,ZAKOŃCZONO,0.00
'''
AMAP = {"Bieżące/PLN": 1, "Bieżące/EUR": 2, "Oszczędności/PLN": 3}


class RevolutTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.rows = revolut.load([write(self.tmp.name, "a_pln.csv", REV_PLN, "utf-8-sig"), write(self.tmp.name, "b_eur.csv", REV_EUR, "utf-8-sig")])
        self.transfers, self.singles, self.fees = revolut.build(self.rows)

    def tearDown(self):
        self.tmp.cleanup()

    def run_main(self, store, *flags, read=200, delete=204):
        """main() against a fake API that keeps posted transactions in `store` (group id -> transaction)."""
        calls = []

        def call(method, path, token, body=None):
            calls.append(method)
            if method == "GET" and "/transactions" in path:
                account = path.split("/")[2]
                data = [{"id": gid, "attributes": {"transactions": [t]}} for gid, t in store.items()
                        if account in (t.get("source_id"), t.get("destination_id"))]
                return read, {"data": data, "meta": {}}
            if method == "GET":
                return 200, {"data": {"attributes": {"current_balance": "0"}}}
            if method == "DELETE":
                if delete == 204: store.pop(path.rsplit("/", 1)[1])
                return delete, {}
            store[f"g{len(store) + 1}-{len(calls)}"] = body["transactions"][0]
            return 200, {}
        files = [write(self.tmp.name, "a_pln.csv", REV_PLN, "utf-8-sig"), write(self.tmp.name, "b_eur.csv", REV_EUR, "utf-8-sig")]
        if "--eur-only" in flags:
            files, flags = files[1:], [f for f in flags if f != "--eur-only"]
        with mock.patch.object(revolut, "call", side_effect=call), mock.patch.dict(os.environ, {"FIREFLY_TOKEN": "t" * 8}), \
                mock.patch.object(sys, "argv", ["x", json.dumps(AMAP), *files, "--apply", *flags]), \
                contextlib.redirect_stdout(io.StringIO()):
            try:
                revolut.main()
            except SystemExit as stop:
                return calls, str(stop)
        return calls, ""

    def test_ids_do_not_depend_on_file_name_or_position(self):
        other = revolut.load([write(self.tmp.name, "zzz.csv", REV_EUR, "utf-8-sig"), write(self.tmp.name, "export.csv", REV_PLN, "utf-8-sig")])
        self.assertEqual({r["_id"] for r in other}, {r["_id"] for r in self.rows})
        again = revolut.load([write(self.tmp.name, "a_pln.csv", REV_PLN, "utf-8-sig")] * 2)     # overlapping exports
        self.assertEqual(len(again), len([r for r in self.rows if r["Waluta"] == "PLN"]))

    def test_second_run_creates_nothing(self):
        store = {}
        self.run_main(store)
        first = dict(store)
        self.assertEqual(len(first), len(list(revolut.payloads(self.transfers, self.singles, self.fees, AMAP))))
        calls, stop = self.run_main(store)
        self.assertEqual((store, stop), (first, ""))
        self.assertNotIn("POST", calls)

    def test_one_currency_file_alone_is_refused(self):
        store = {}
        self.run_main(store)
        before = dict(store)
        calls, stop = self.run_main(store, "--eur-only")       # the exchange row has no PLN side in this file
        self.assertIn("no counterpart", stop)
        self.assertEqual((calls, store), ([], before))

    def test_rows_with_old_ids_block_a_plain_rerun(self):
        store = {"g0": {"external_id": "rev-a_pln-0", "source_id": "1", "destination_id": "9"}}
        calls, stop = self.run_main(store)
        self.assertIn("--purge", stop)
        self.assertNotIn("POST", calls)

    def test_purge_stops_when_reading_or_deleting_fails(self):
        store = {}
        self.run_main(store)
        before = dict(store)
        calls, stop = self.run_main(store, "--purge", read=500)
        self.assertIn("cannot read", stop)
        self.assertEqual((store, [c for c in calls if c != "GET"]), (before, []))
        calls, stop = self.run_main(store, "--purge", delete=500)
        self.assertIn("deletions failed", stop)
        self.assertNotIn("POST", calls)
        calls, stop = self.run_main(store, "--purge")
        self.assertEqual((stop, len(store)), ("", len(before)))

    def test_reverted_rows_are_dropped(self):
        self.assertEqual(len(self.rows), 7)

    def test_pocket_move_and_exchange_become_transfers(self):
        pairs = sorted((n["_acct"], p["_acct"]) for n, p in self.transfers)
        self.assertEqual(pairs, [("Bieżące/PLN", "Bieżące/EUR"), ("Bieżące/PLN", "Oszczędności/PLN")])
        self.assertEqual(len(self.singles), 3)                              # top-up, ATM, card payment in EUR
        self.assertEqual(len(self.fees), 1)

    def test_balances_match_the_statements(self):
        self.assertEqual(revolut.expected_balances(self.rows), {"Bieżące/PLN": D("258.00"), "Bieżące/EUR": D("0.00"), "Oszczędności/PLN": D("50.00")})

    def test_payloads_keep_every_account_at_its_statement_balance(self):
        bal = {1: D(0), 2: D(0), 3: D(0)}
        for t in revolut.payloads(self.transfers, self.singles, self.fees, AMAP):
            amount = D(t["amount"])
            if t["type"] == "transfer":
                bal[int(t["source_id"])] -= amount
                bal[int(t["destination_id"])] += D(t.get("foreign_amount", t["amount"]))
            elif t["type"] == "withdrawal": bal[int(t["source_id"])] -= amount
            else: bal[int(t["destination_id"])] += amount
        self.assertEqual(bal, {1: D("258.00"), 2: D("0.00"), 3: D("50.00")})

    def test_exchange_carries_both_currencies(self):
        fx = [t for t in revolut.payloads(self.transfers, self.singles, self.fees, AMAP) if t.get("foreign_currency_code")]
        self.assertEqual([(t["amount"], t["currency_code"], t["foreign_amount"], t["foreign_currency_code"]) for t in fx], [("90.00", "PLN", "20.00", "EUR")])


ALIOR = '''Kryteria transakcji: Okres: 01-01-2000 - 01-01-2025
Data transakcji;Data księgowania;Nazwa nadawcy;Nazwa odbiorcy;Szczegóły transakcji;Kwota operacji;Waluta operacji;Kwota w walucie rachunku;Waluta rachunku;Numer rachunku nadawcy;Numer rachunku odbiorcy
05-01-2025;05-01-2025;Jan Test;Wspólnota;Czynsz;-610,00;PLN;-610,00;PLN;10 0000 0000 0000 0000 0000 0001;20 0000 0000 0000 0000 0000 0002
04-01-2025;04-01-2025;;;ZABKA Z1234 K.1 MIASTO PL;-12,50;PLN;-12,50;PLN;;
04-01-2025;04-01-2025;;;ZABKA Z1234 K.1 MIASTO PL;-12,50;PLN;-12,50;PLN;;
03-01-2025;03-01-2025;;;Hotel Wien AT;-10,00;EUR;-43,00;PLN;;
02-01-2025;02-01-2025;Firma;Jan Test;Wynagrodzenie;5 000,00;PLN;5 000,00;PLN;30 0000 0000 0000 0000 0000 0003;10 0000 0000 0000 0000 0000 0001
'''
ERSTE = '''2025-01-06,02-01-2025,'10 0000 0000 0000 0000 0000 0001,JAN TEST,PLN,"1000,00","5347,50",3,
05-01-2025,05-01-2025,Czynsz,Wspólnota,20 0000 0000 0000 0000 0000 0002,"-610,00","5347,50",1,
04-01-2025,04-01-2025,Nagroda,,,"-42,50","5957,50",2,
02-01-2025,02-01-2025,Wynagrodzenie,Firma,30 0000 0000 0000 0000 0000 0003,"5000,00","6000,00",3,
'''
PKO = '''"Data operacji","Data waluty","Typ transakcji","Kwota","Waluta","Saldo po transakcji","Opis transakcji","","","",""
"2025-01-05","2025-01-05","Płatność kartą","-12.50","PLN","+4862.50","Tytuł: 0100 7442","Lokalizacja: Adres: CRV*ZABKA Z1234 K.1 Miasto: Curve.com Kraj: LT","Data wykonania operacji: 2025-01-03","Numer karty: 4251******0000",""
"2025-01-04","2025-01-04","Spłata kredytu","-125.00","PLN","+4875.00","Tytuł: KAPITAŁ: 25,00 ODSETKI: 100,00","","","",""
"2025-01-02","2025-01-02","Przelew na konto","+5000.00","PLN","+5000.00","Rachunek nadawcy: 30 0000 0000 0000 0000 0000 0003","Nazwa nadawcy: Firma","Tytuł: Wynagrodzenie","",""
'''
PKOCC = '''      Ostatni dzień cyklu rozliczeniowego: 15.02.2025
      Numer karty: 4709********0000
      15.01.2025           16.01.2025    CRV*SKLEP TESTOWY WR     CRV*        LTU          PLN                                 100,00
      17.01.2025           17.01.2025    SPŁATA NALEŻNOŚCI - DZIĘKUJEMY                    PLN                                -150,00
      20.01.2025           21.01.2025    HOTEL WIEN               AUT                      EUR                 10,00            43,00
      Saldo początkowe:      Dokonane operacje:        Wpłaty:        Odsetki:      Całkowite zadłużenie:
                 50,00              + 143,00         - 150,00        + 7,30                 = 50,30
'''


class BankCsvTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()

    def tearDown(self):
        self.tmp.cleanup()

    def rows(self, fmt, text, name="f.csv", encoding="utf-8"):
        return bank.load([write(self.tmp.name, name, text, encoding)], fmt)

    def test_alior(self):
        rows = self.rows("alior", ALIOR)
        self.assertEqual(len(rows), 5)
        self.assertEqual(sum(r["amount"] for r in rows), D("4322.00"))
        salary, hotel = rows[0], rows[1]
        self.assertEqual((salary["other"], salary["sender"]), ("30000000000000000000000003", "Firma"))
        self.assertEqual((hotel["amount"], hotel["op"]), (D("-43.00"), (D("-10.00"), "EUR")))
        twins = [r["id"] for r in rows if r["details"].startswith("ZABKA")]
        self.assertEqual(len(set(twins)), 2)                                # identical rows stay two bookings
        self.assertEqual(rows[-1]["other"], "20000000000000000000000002")   # outgoing: the recipient's account

    def test_overlapping_exports_do_not_duplicate(self):
        a = write(self.tmp.name, "a.csv", ALIOR)
        b = write(self.tmp.name, "b.csv", ALIOR)
        self.assertEqual(len(bank.load([a, b], "alior")), 5)

    def test_erste(self):
        rows = self.rows("erste", ERSTE)
        self.assertEqual([r["amount"] for r in rows], [D("5000.00"), D("-42.50"), D("-610.00")])
        self.assertEqual(rows[0]["sender"], "Firma")
        self.assertEqual(rows[2]["recipient"], "Wspólnota")
        self.assertEqual(rows[1]["other"], "")
        self.assertEqual(D("1000.00") + sum(r["amount"] for r in rows), D("5347.50"))   # opening + rows = closing in line 1

    def test_pko(self):
        rows = self.rows("pko", PKO, encoding="cp1250")
        card = rows[-1]
        self.assertEqual(card["details"], "CRV*ZABKA Z1234 K.1")
        self.assertEqual(bank.merchant(card["details"]), "ZABKA Z K.")
        self.assertEqual((card["sender"], card["recipient"]), ("", ""))
        loan = rows[1]
        self.assertEqual(loan["recipient"], "Spłata kredytu")
        self.assertIn("KAPITAŁ: 25,00", loan["details"])
        self.assertEqual(rows[0]["other"], "30000000000000000000000003")
        self.assertEqual(sum(r["amount"] for r in rows), D("4862.50"))

    def test_pko_credit_card_statement(self):
        rows = self.rows("pkocc", PKOCC, name="01.txt")
        by = {r["details"]: r for r in rows}
        self.assertEqual(by["CRV*SKLEP TESTOWY WR"]["amount"], D("-100.00"))           # a charge leaves the card account
        self.assertEqual(by["SPŁATA NALEŻNOŚCI - DZIĘKUJEMY"]["amount"], D("150.00"))
        self.assertEqual(by["HOTEL WIEN"]["op"], (D("10.00"), "EUR"))
        interest = by["Odsetki od zadłużenia karty kredytowej"]
        self.assertEqual((interest["amount"], interest["date"]), (D("-7.30"), datetime.date(2025, 2, 15)))
        self.assertEqual(D("-50.00") + sum(r["amount"] for r in rows), D("-50.30"))    # opening debt + rows = closing debt

    def test_credit_card_statement_that_does_not_add_up_is_rejected(self):
        with self.assertRaises(SystemExit):
            self.rows("pkocc", PKOCC.replace("= 50,30", "= 99,99"), name="02.txt")

    def test_merchant_strips_numbers_and_curve_prefix(self):
        self.assertEqual(bank.merchant("CRV*MPK1234 99WRO URBANCARD"), "MPK WRO URBANCARD")
        self.assertEqual(bank.merchant("1234"), "(nieznany)")


def tx(kind, amount, date, own, description="", name=""):
    t = {"type": kind, "amount": amount, "date": date + "T12:00:00+01:00", "description": description,
         "source_id": "0", "destination_id": "0", "source_name": name, "destination_name": name}
    t["destination_id" if kind == "deposit" else "source_id"] = str(own)
    return t


class MatcherTest(unittest.TestCase):
    def matcher(self, txs):
        with mock.patch.object(bank, "account_txs", side_effect=lambda a, token: iter(txs.get(a, []))):
            return bank.Matcher(set(txs), "token")

    def test_takes_the_nearest_booking_once(self):
        m = self.matcher({7: [("g1", tx("deposit", "500.00", "2025-01-10", 7, "Zasilenie o *1")),
                              ("g2", tx("deposit", "500.00", "2025-01-12", 7, "Zasilenie o *1")),
                              ("g3", tx("transfer", "500.00", "2025-01-11", 7))]})
        day = datetime.date(2025, 1, 11)
        self.assertEqual(m.take(7, "deposit", D("500.00"), datetime.date(2025, 1, 12), prefix="Zasilenie"), "g2")
        self.assertEqual(m.take(7, "deposit", D("500.00"), day, prefix="Zasilenie"), "g1")
        self.assertIsNone(m.take(7, "deposit", D("500.00"), day, prefix="Zasilenie"))   # each booking is used once

    def test_respects_window_amount_and_pattern(self):
        m = self.matcher({7: [("g1", tx("withdrawal", "300.00", "2025-01-01", 7, "Zakupy", "Sklep")),
                              ("g2", tx("withdrawal", "300.00", "2025-01-20", 7, "Spłata karty", "JAN TEST"))]})
        self.assertIsNone(m.take(7, "withdrawal", D("300.00"), datetime.date(2025, 1, 10)))            # both outside 4 days
        self.assertIsNone(m.take(7, "withdrawal", D("300.01"), datetime.date(2025, 1, 20)))
        self.assertIsNone(m.take(7, "withdrawal", D("300.00"), datetime.date(2025, 1, 2), pattern="(?i)kart|spłat"))
        self.assertEqual(m.take(7, "withdrawal", D("300.00"), datetime.date(2025, 1, 21), pattern="(?i)kart|spłat"), "g2")


class ApplyTest(unittest.TestCase):
    """main() against a fake API: the outgoing 610,00 row is matched with a deposit on own account 7."""
    CFG = {"account": 1, "format": "alior", "match": {"20000000000000000000000002": 7}}

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.calls = []

    def tearDown(self):
        self.tmp.cleanup()

    def run_main(self, apply=True, post=200, read=200, put=200, expect_exit=False, cfg=None):
        def call(method, path, token, body=None):
            self.calls.append((method, path, body))
            if method == "GET" and "/transactions" in path:
                booking = {"id": "g7", "attributes": {"transactions": [tx("deposit", "610.00", "2025-01-06", 7)]}}
                return read, {"data": [booking] if "/accounts/7/" in path else [], "meta": {}}
            if method == "GET":
                return 200, {"data": {"attributes": {"name": "n", "current_balance": "0"}}}
            return (post, {}) if method == "POST" else (put, {}) if method == "PUT" else (204, {})
        argv = ["x", json.dumps(cfg or self.CFG), write(self.tmp.name, "a.csv", ALIOR)] + (["--apply"] if apply else [])
        out = io.StringIO()
        with mock.patch.object(bank, "call", side_effect=call), mock.patch.object(sys, "argv", argv), \
                mock.patch.dict(os.environ, {"FIREFLY_TOKEN": "t" * 8}), contextlib.redirect_stdout(out):
            try:
                bank.main()
            except SystemExit as stop:
                if not expect_exit: raise
                self.assertEqual(stop.code, 1)
        return out.getvalue()

    def methods(self):
        return [m for m, _, _ in self.calls]

    def test_without_apply_nothing_is_called(self):
        self.run_main(apply=False)
        self.assertEqual(self.calls, [])

    def test_matched_booking_is_deleted_after_the_transfer_is_stored(self):
        out = self.run_main()
        posts = [b["transactions"][0] for m, _, b in self.calls if m == "POST"]
        self.assertEqual(len(posts), 5)
        transfer = [t for t in posts if t["type"] == "transfer"]
        self.assertEqual([(t["amount"], t["source_id"], t["destination_id"]) for t in transfer], [("610.00", "1", "7")])
        deletes = [i for i, (m, path, _) in enumerate(self.calls) if m == "DELETE"]
        self.assertEqual([self.calls[i][1] for i in deletes], ["/transactions/g7"])
        stored = next(i for i, (m, _, b) in enumerate(self.calls) if m == "POST" and b["transactions"][0]["type"] == "transfer")
        self.assertLess(stored, deletes[0])
        self.assertIn("created 5, skipped 0, errors 0, matched 1, unmatched 0", out)

    def test_failed_transfer_keeps_the_matched_booking(self):
        out = self.run_main(post=500, expect_exit=True)    # errors end with exit code 1
        self.assertNotIn("DELETE", self.methods())
        self.assertIn("created 0, skipped 0, errors 5, matched 0", out)

    def test_failed_opening_balance_update_is_an_error(self):
        cfg = dict(self.CFG, final_balance="100.00")
        self.assertIn("opening balance set to 100.00", self.run_main(cfg=cfg))
        out = self.run_main(cfg=cfg, put=500, expect_exit=True)
        self.assertIn("ERR opening balance not set 500", out)
        self.assertNotIn("opening balance set to", out)

    def test_unreadable_account_aborts_before_any_write(self):
        with self.assertRaises(SystemExit):
            self.run_main(read=500)
        self.assertNotIn("POST", self.methods())


class CategoriesTest(unittest.TestCase):
    def test_pattern_syntax(self):
        self.assertEqual(kat.parse("d:Czynsz"), ("description_contains", "Czynsz"))
        self.assertEqual(kat.parse("^Dino"), ("destination_account_starts", "Dino"))
        self.assertEqual(kat.parse("=Plus"), ("destination_account_is", "Plus"))
        self.assertEqual(kat.parse("Lidl"), ("destination_account_contains", "Lidl"))

    def test_matching_folds_ascii_only(self):
        self.assertTrue(kat.matches("Lidl", "LIDL SKLEP 123", ""))
        self.assertTrue(kat.matches("^Dino", "dino polska", ""))
        self.assertFalse(kat.matches("^Dino", "Sklep Dino", ""))
        self.assertTrue(kat.matches("=Plus", "PLUS", ""))
        self.assertFalse(kat.matches("=Plus", "Plus GSM", ""))
        self.assertTrue(kat.matches("d:Czynsz", "Ktoś", "czynsz za maj"))
        # Non-ASCII letters keep their case, as in Firefly III.
        self.assertFalse(kat.matches("Żabka", "żabka 1", ""))
        self.assertTrue(kat.matches("ZABKA", "Zabka Polska", ""))

    def test_categorize_returns_category_and_tags(self):
        self.assertEqual(kat.categorize("Biedronka 1234", "zakupy"), ("Jedzenie: zakupy", []))
        self.assertEqual(kat.categorize("ZEC Service sp. z o.o.", ""), ("Mieszkanie i media", ["mieszkanie Wrocław"]))
        self.assertEqual(kat.categorize("Nieznany Odbiorca", "przelew"), (None, []))

    def test_table_has_no_conflicts_on_known_payees(self):
        for dst in ["IKEA Retail Sp. z o.o Kobierzyce PL", "Ikano Bank – raty", "Biedronka 1", "Glovo", "Bolt", "Allegro", "Apteka Gemini"]:
            self.assertEqual(len(kat.candidates(dst, "")), 1, dst)

    def test_names_are_unique(self):
        cats = [c for c, _ in kat.CATEGORIES] + kat.MANUAL_CATEGORIES
        tags = [t for t, _ in kat.TAGS] + kat.MANUAL_TAGS
        self.assertEqual(len(cats), len(set(cats)))
        self.assertEqual(len(tags), len(set(tags)))

    def test_rules_tags_first_and_categories_stop(self):
        rules = kat.rule_payloads(7)
        n = len(kat.TAGS)
        self.assertEqual([r["order"] for r in rules], list(range(1, len(rules) + 1)))
        self.assertTrue(all(r["rule_group_id"] == "7" for r in rules))
        self.assertTrue(all(not r["stop_processing"] and r["actions"][0]["type"] == "add_tag" for r in rules[:n]))
        self.assertTrue(all(r["stop_processing"] and r["actions"][0]["type"] == "set_category" for r in rules[n:]))
        self.assertEqual(len(rules), n + len(kat.CATEGORIES))
        self.assertTrue(all(not r["strict"] for r in rules))  # any trigger matches

    def test_coverage_by_value(self):
        self.assertAlmostEqual(kat.coverage([(90.0, "A"), (10.0, None)]), 90.0)
        self.assertEqual(kat.coverage([]), 100.0)

    def test_fire_runs_rules_in_reverse_and_splits_timeouts(self):
        calls = []

        class FF:
            def call(self, method, path, allow_timeout=False, **q):
                a, b = (datetime.date.fromisoformat(q[k]) for k in ("start", "end"))
                calls.append((path, a, b))
                return False if path == "/rules/2/trigger" and (b - a).days > 3 else None

        kat.fire(FF(), ["1", "2"], datetime.date(2024, 1, 1), datetime.date(2024, 1, 10))
        self.assertEqual(calls[0][0], "/rules/2/trigger")
        self.assertEqual(calls[-1], ("/rules/1/trigger", datetime.date(2024, 1, 1), datetime.date(2024, 1, 10)))
        ok = [(a, b) for p, a, b in calls if p == "/rules/2/trigger" and (b - a).days <= 3]
        days = sorted(a + datetime.timedelta(d) for a, b in ok for d in range((b - a).days + 1))
        self.assertEqual(days, [datetime.date(2024, 1, 1) + datetime.timedelta(d) for d in range(10)])

    def test_fire_gives_up_on_a_single_day(self):
        class FF:
            def call(self, *a, **q):
                return False

        with self.assertRaises(SystemExit):
            kat.fire(FF(), ["1"], datetime.date(2024, 1, 1), datetime.date(2024, 1, 2))

    def test_sync_replaces_rules_and_returns_their_ids(self):
        calls = []

        class FF:
            def pages(self, path, **q):
                if path == "/rule-groups":
                    return [{"id": "3", "attributes": {"title": kat.GROUP}}]
                if path == "/rule-groups/3/rules":
                    return [{"id": "50"}]
                if path == "/categories":
                    return [{"attributes": {"name": c}} for c, _ in kat.CATEGORIES] + \
                        [{"attributes": {"name": c}} for c in kat.MANUAL_CATEGORIES]
                return [{"attributes": {"tag": t}} for t, _ in kat.TAGS]

            def call(self, method, path, body=None, **q):
                calls.append((method, path, body and body.get("name", body.get("tag"))))
                return {"data": {"id": str(100 + len(calls))}}

        ids = kat.sync(FF())
        self.assertEqual(calls[0], ("POST", "/tags", kat.MANUAL_TAGS[0]))  # only the missing tag is created
        self.assertEqual(calls[1], ("DELETE", "/rules/50", None))
        self.assertEqual(len(ids), len(kat.TAGS) + len(kat.CATEGORIES))


class ApiCallTest(unittest.TestCase):
    """One shared call() for the importers (HOM-632): 5xx and network errors retry, 4xx does not."""

    def run_call(self, answers):
        import urllib.error
        api, seen = load("firefly_api"), []

        class Resp(io.BytesIO):
            status = 200

        def urlopen(req, timeout):
            seen.append(req.get_method())
            a = answers[len(seen) - 1]
            if isinstance(a, int):
                raise urllib.error.HTTPError(req.full_url, a, "x", None, io.BytesIO(b"err"))
            if isinstance(a, Exception):
                raise a
            return Resp(a)

        with mock.patch.object(api.urllib.request, "urlopen", side_effect=urlopen):
            return api.call("POST", "/transactions", "t" * 8, {"a": 1}), len(seen)

    def test_shared(self):
        api = load("firefly_api")
        for mod in (paypal, revolut, bank):
            self.assertEqual(mod.call.__code__.co_filename, api.call.__code__.co_filename)

    def test_retry(self):
        self.assertEqual(self.run_call([502, OSError("x"), b'{"ok": 1}']), ((200, {"ok": 1}), 3))
        self.assertEqual(self.run_call([b""]), ((200, {}), 1))
        self.assertEqual(self.run_call([422]), ((422, {"error": "err"}), 1))
        self.assertEqual(self.run_call([500] * 4), ((500, {"error": "err"}), 4))
        self.assertEqual(self.run_call([OSError("down")] * 4), ((0, {"error": "down"}), 4))


if __name__ == "__main__":
    unittest.main()
