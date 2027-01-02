#!/usr/bin/env python3
"""Unit tests for dokumenty.py (HOM-171): python3 .ai/modules/firefly/kod/test_dokumenty.py"""
import contextlib
import datetime
import importlib.util
import io
import json
import os
import tempfile
import unittest
import urllib.error
import urllib.parse
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("dokumenty", os.path.join(HERE, "dokumenty.py"))
d = importlib.util.module_from_spec(spec)
spec.loader.exec_module(d)
# HOM-413: the attachment phase lists Paperless in every run; tests of the queue see no attachments.
REAL_ATTACHMENT_DOCS = d.attachment_docs
d.attachment_docs = lambda recs, today, token: ([], {}, None)

TODAY = datetime.date(2026, 11, 20)


def tx(id_, date, amount, text="", url="", split=False, tags=None):
    return {"id": str(id_), "journal": str(id_ * 10), "date": date, "amount": amount, "text": text.lower(),
            "opis": text[:60], "url": url, "tags": tags or [], "split": split}


def entry(plik="poczta-bolt-20261110-aaaaaaaaaa.eml", zrodlo="bolt", data="2026-11-10", kwota=12.49,
          rodzaj="paragon", termin=None):
    return {"plik": plik, "zrodlo": zrodlo, "data": data, "kwota": kwota, "rodzaj": rodzaj, "termin": termin}


class Queue(unittest.TestCase):
    def test_only_expected_shape(self):
        self.assertTrue(d.valid_entry(entry()))
        self.assertTrue(d.valid_entry(entry(zrodlo="enea", rodzaj="rozliczenie", kwota=None)))
        for bad in (entry(plik="../x.eml"), entry(plik="a/b.eml"), entry(zrodlo="allegro"),
                    entry(rodzaj="inne"), entry(data="2026-13-01"), entry(kwota=None), entry(kwota=-3),
                    entry(kwota="12"), "x", None):
            self.assertFalse(d.valid_entry(bad), bad)

    def test_read_queue_drops_bad_entries(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = os.path.join(tmp, "q.json")
            with open(p, "w") as f:
                json.dump({"wersja": 1, "dokumenty": [entry(), entry(plik="../etc")]}, f)
            self.assertEqual(d.read_queue(p), [entry()])
            self.assertEqual(d.read_queue(os.path.join(tmp, "brak.json")), [])


class Match(unittest.TestCase):
    def test_card_receipt_by_amount_and_window(self):
        txs = [tx(1, "2026-11-11", 12.49, "CRV*BOLT.EU"), tx(2, "2026-11-11", 12.50, "BOLT"),
               tx(3, "2026-11-20", 12.49, "BOLT"), tx(4, "2026-11-07", 12.49, "BOLT")]
        t, reason, _ = d.match(entry(), txs)
        self.assertEqual((t["id"], reason), ("1", ""))

    def test_name_then_closest_date_break_ties(self):
        txs = [tx(1, "2026-11-10", 12.49, "Sklep"), tx(2, "2026-11-12", 12.49, "Bolt Operations")]
        self.assertEqual(d.match(entry(), txs)[0]["id"], "2")
        txs = [tx(1, "2026-11-13", 12.49, "Bolt"), tx(2, "2026-11-11", 12.49, "Bolt")]
        self.assertEqual(d.match(entry(), txs)[0]["id"], "2")
        txs = [tx(1, "2026-11-09", 12.49, "Bolt"), tx(2, "2026-11-11", 12.49, "Bolt")]
        self.assertEqual(d.match(entry(), txs), (None, "kilka transakcji", ["1", "2"]))

    def test_never_takes_a_linked_or_split_transaction(self):
        self.assertEqual(d.match(entry(), [tx(1, "2026-11-10", 12.49, url="http://x/1")]),
                         (None, "kandydat ma już inny odnośnik", ["1"]))
        self.assertEqual(d.match(entry(), [tx(1, "2026-11-10", 12.49, split=True)]),
                         (None, "transakcja z podziałem", ["1"]))
        # the linked one is out, the other one is the answer
        t, _, _ = d.match(entry(), [tx(1, "2026-11-10", 12.49, url="http://x/1"), tx(2, "2026-11-10", 12.49)])
        self.assertEqual(t["id"], "2")
        self.assertEqual(d.match(entry(), []), (None, "brak transakcji", []))

    def test_bill_needs_source_name_and_uses_due_date(self):
        e = entry(zrodlo="enea", rodzaj="naleznosc", kwota=61.40, data="2026-09-05", termin="2026-09-17")
        txs = [tx(1, "2026-09-21", 61.4, "Nr kontrahenta 1, ENEA - adres"), tx(2, "2026-09-06", 61.4, "Sklep")]
        self.assertEqual(d.match(e, txs)[0]["id"], "1")
        late = [tx(1, "2026-10-04", 61.4, "ENEA")]   # 17 days after the due date
        self.assertEqual(d.match(e, late)[1], "brak transakcji")

    def test_settlement_takes_first_prepayment_after_mail(self):
        e = entry(zrodlo="enea", rodzaj="rozliczenie", kwota=118.25, data="2025-09-18")
        txs = [tx(1, "2025-09-04", 170, "Opłata za prąd: P/1/0001 ENEA S.A."),
               tx(2, "2025-10-04", 170, "Opłata za prąd: P/1/0001 ENEA S.A."),
               tx(3, "2025-09-21", 61.4, "Nr kontrahenta 1, ENEA"),
               tx(4, "2025-11-04", 170, "Opłata za prąd: P/1/0001 ENEA S.A.")]
        self.assertEqual(d.match(e, txs)[0]["id"], "2")

    def test_bill_instalment_takes_last_prepayment_before_due_date(self):
        # January forecast bills: one per due date, paid by the monthly standing order (HOM-217)
        e = entry(zrodlo="enea", rodzaj="naleznosc", kwota=140.55, data="2025-01-21", termin="2025-03-12")
        pre = "Opłata za prąd: P/1/0001 ENEA S.A."
        txs = [tx(1, "2025-02-04", 170, pre), tx(2, "2025-03-04", 170, pre), tx(3, "2025-04-04", 170, pre),
               tx(4, "2025-03-05", 61.4, "Nr kontrahenta 1, ENEA"), tx(5, "2025-03-06", 170, "Opłata za prąd")]
        self.assertEqual(d.match(e, txs)[:2], (txs[1], "zaliczka-raty"))
        # never before the mail, never after the due date, never more than 31 days before it
        e2 = dict(e, data="2025-03-07", termin="2025-03-20")
        self.assertEqual(d.match(e2, txs), (None, "brak transakcji", []))
        e3 = dict(e, termin="2025-04-30")
        self.assertEqual(d.match(e3, txs)[0]["id"], "3")
        self.assertEqual(d.match(dict(e, termin="2025-05-30"), txs), (None, "brak transakcji", []))
        # taken, split or two on the same day: manual decision
        taken = [tx(2, "2025-03-04", 170, pre, url="http://x/1")]
        self.assertEqual(d.match(e, taken), (None, "kandydat ma już inny odnośnik", ["2"]))
        # the last one taken: an older free one in the window is not used instead
        older = taken + [tx(1, "2025-02-20", 170, pre)]
        self.assertEqual(d.match(e, older), (None, "kandydat ma już inny odnośnik", ["2"]))
        self.assertEqual(d.match(e, [tx(2, "2025-03-04", 170, pre, split=True)]),
                         (None, "transakcja z podziałem", ["2"]))
        two = [tx(2, "2025-03-04", 170, pre), tx(6, "2025-03-04", 50, pre)]
        self.assertEqual(d.match(e, two), (None, "kilka transakcji", ["2", "6"]))
        # a transfer of the bill amount wins; no due date or no prepayment pattern: no fallback
        exact = txs + [tx(7, "2025-02-20", 140.55, "ENEA S.A.")]
        self.assertEqual(d.match(e, exact)[:2], (exact[-1], ""))
        self.assertEqual(d.match(dict(e, termin=None), txs)[1], "brak transakcji")
        bolt = entry(rodzaj="naleznosc", kwota=140.55, data="2025-01-21", termin="2025-03-12")
        self.assertEqual(d.match(bolt, [tx(2, "2025-03-04", 170, "Bolt opłata za prąd")])[1], "brak transakcji")


class NewSources(unittest.TestCase):
    """HOM-216: Ikano instalments, ZEC standing order by the customer number, gateways, Curve."""

    def test_ikano_instalment_paid_before_the_statement(self):
        e = entry(plik="i.eml", zrodlo="ikano", data="2025-11-02", kwota=410.25, rodzaj="rata")
        txs = [tx(1, "2025-10-06", 410.25, "Kredyt IKANO Bank, umowa nr: 1"),
               tx(2, "2025-10-06", 410.25, "Inny przelew"),               # no name: not this one
               tx(3, "2025-11-05", 410.25, "Kredyt IKANO Bank")]          # after the mail
        self.assertEqual(d.match(e, txs)[0]["id"], "1")
        self.assertEqual(d.match(dict(e, data="2025-12-20"), txs)[1], "brak transakcji")   # > 40 days

    def test_zec_bill_takes_standing_order_by_customer_number(self):
        e = entry(plik="z.eml", zrodlo="zec", data="2026-05-09", kwota=133.10, rodzaj="naleznosc",
                  termin="2026-05-23")
        e["klucz"] = "12345"
        txs = [tx(1, "2026-04-06", 180.0, "Odbiorca nr 12345"),
               tx(2, "2026-05-05", 180.0, "Nr Odbiorcy: 12345, Nr faktury: 1/01/2026"),   # before the mail
               tx(3, "2026-05-05", 180.0, "Odbiorca nr 99999")]
        t, how, _ = d.match(e, txs)
        self.assertEqual((t["id"], how), ("2", "zaliczka-raty"))
        e["klucz"] = "12345; DROP"   # only digits are a key; else the source name, which no title has
        self.assertIsNone(d.match(e, txs)[0])

    def test_valid_entry_accepts_new_sources_and_kinds(self):
        for z, r in (("przelewy24", "paragon"), ("tpay", "paragon"), ("curve", "paragon"),
                     ("zec", "naleznosc"), ("ikano", "rata")):
            self.assertTrue(d.valid_entry(entry(zrodlo=z, rodzaj=r)), z)


def scan(dokument=586, data="2026-11-15", kwota=231.45, sklep="wilmat", gotowka=False):
    return {"plik": f"paragon-{dokument}", "dokument": dokument, "zrodlo": "skan", "rodzaj": "paragon",
            "data": data, "kwota": kwota, "sklep": sklep, "gotowka": gotowka}


def euro_scan(dokument=586, kwota=14.0):
    return dict(scan(dokument, kwota=kwota, sklep="lidl"), rodzaj="paragon-waluta", waluta="EUR")


class Scans(unittest.TestCase):
    """Receipt scans from the Paperless receipt step (HOM-331)."""

    def test_valid_scan_shape(self):
        self.assertTrue(d.valid_entry(scan()))
        self.assertTrue(d.valid_entry(scan(sklep="")))
        for bad in (scan(sklep="Żabka"), scan(sklep="a b"), dict(scan(), plik="paragon-587"),
                    dict(scan(), gotowka="tak"), dict(scan(), rodzaj="rachunek"), scan(kwota=None),
                    dict(scan(), plik="poczta-x.eml")):
            self.assertFalse(d.valid_entry(bad), bad)

    def test_two_receipts_of_one_document_link_two_transactions(self):   # HOM-1246
        second = dict(scan(kwota=190.0, sklep="pizzeria"), plik="paragon-1000586")
        self.assertTrue(d.valid_entry(second))
        self.assertFalse(d.valid_entry(dict(second, plik="paragon-1000587")))
        url = d.doc_url(586)
        # the first receipt is linked already: its link must not count as the second one's
        txs = [tx(1, "2026-11-15", 231.45, "WILMAT", url=url), tx(2, "2026-11-15", 190.0, "PIZZERIA")]
        state = {}
        written = []
        d.run(datetime.date(2026, 11, 16), queue=[scan(), second], state=state, ff_token="f", pl_token="p",
              fetch=lambda *a: txs, find=None, write=lambda t, u, _: written.append((t["id"], u)),
              list_docs=lambda *a, **kw: ([], {}, None))
        self.assertEqual({k: r["tx"] for k, r in state["wpisy"].items()}, {"paragon-586": "1", "paragon-1000586": "2"})
        self.assertEqual(written, [("2", url)])

    def test_paperless_field_never_links_a_receipt_of_a_shared_document(self):   # HOM-1246
        recs = {"paragon-586": {"zrodlo": "skan", "dokument": 586, "status": "polaczono", "tx": "1"},
                "paragon-1000586": {"zrodlo": "skan", "dokument": 586, "status": "do-decyzji"}}
        self.assertFalse(d.mark_linked({"wpisy": recs}, {586: "1"}))
        self.assertEqual(recs["paragon-1000586"]["status"], "do-decyzji")

    def test_shop_word_matches_polish_bank_text(self):
        txs = [tx(1, "2026-11-15", 231.45, "Sklep Ogólny"), tx(2, "2026-11-16", 231.45, "WILMAT Kraków")]
        self.assertEqual(d.match(scan(), txs)[0]["id"], "2")
        txs = [tx(1, "2026-11-15", 13.35, "Kiosk"), tx(2, "2026-11-15", 13.35, "ŻABKA Z1234")]
        self.assertEqual(d.match(scan(kwota=13.35, sklep="zabka"), txs)[0]["id"], "2")

    def test_empty_shop_word_never_matches_every_text(self):
        txs = [tx(1, "2026-11-15", 10.0, "A"), tx(2, "2026-11-15", 10.0, "B")]
        t, reason, cands = d.match(scan(kwota=10.0, sklep=""), txs)
        self.assertIsNone(t)
        self.assertEqual(sorted(cands), ["1", "2"])

    def test_taken_candidate_of_another_shop_is_not_the_same_purchase(self):
        # a 12,00 zł receipt next to a linked 12,00 zł card payment in another shop
        txs = [tx(1, "2026-11-14", 12.0, "Apteka", url="http://192.168.51.12:8000/documents/9/details")]
        self.assertEqual(d.match(scan(kwota=12.0, sklep="zabka", gotowka=True), txs)[1], "brak transakcji")
        self.assertEqual(d.match(scan(kwota=12.0, sklep="", gotowka=True), txs)[1], "brak transakcji")
        txs = [tx(1, "2026-11-14", 12.0, "ŻABKA Z12", url="http://192.168.51.12:8000/documents/9/details")]
        self.assertEqual(d.match(scan(kwota=12.0, sklep="zabka"), txs)[1:], ("kandydat ma już inny odnośnik", ["1"]))

    def test_foreign_scan_shape(self):   # HOM-2094
        self.assertTrue(d.valid_entry(euro_scan()))
        self.assertTrue(d.valid_entry(dict(scan(), waluta="PLN")))
        for bad in (dict(euro_scan(), waluta="eur"), dict(euro_scan(), waluta="€"), dict(euro_scan(), waluta=None),
                    dict(euro_scan(), waluta=["EUR"]), dict(euro_scan(), waluta="PLN"),
                    dict(euro_scan(), rodzaj="paragon"), dict(scan(), rodzaj="paragon-waluta"),
                    dict(entry(), waluta="EUR")):
            self.assertFalse(d.valid_entry(bad), bad)

    def test_foreign_scan_takes_the_booked_or_the_foreign_amount(self):   # HOM-2094 A1
        booked = dict(tx(1, "2026-11-16", 14.0, "Lidl"), cur="EUR")
        by_card = dict(tx(2, "2026-11-16", 60.10, "Lidl"), cur="PLN", famount=14.0, fcur="EUR")
        for t in (booked, by_card):
            self.assertEqual(d.match(euro_scan(), [t])[0], t)
            for day, linked in (("2026-11-13", True), ("2026-11-12", False), ("2026-11-20", True), ("2026-11-21", False)):
                self.assertEqual(d.match(euro_scan(), [dict(t, date=day)])[0] is not None, linked, day)
            self.assertIsNone(d.match(euro_scan(kwota=14.01), [t])[0])

    def test_foreign_scan_is_never_linked_by_pln_alone(self):   # HOM-2094 A2: 14 EUR is about 60 zł
        near = dict(tx(1, "2026-11-15", 59.52, "Lidl"), cur="PLN")
        self.assertEqual(d.match(euro_scan(), [near]), (None, "brak transakcji", []))

    def test_amounts_of_two_currencies_are_never_compared(self):   # HOM-2094 A3
        pln = dict(tx(1, "2026-11-15", 14.0, "Lidl"), cur="PLN")
        usd = dict(tx(2, "2026-11-15", 14.0, "Lidl"), cur="USD")
        by_card = dict(tx(3, "2026-11-15", 14.0, "Lidl"), cur="PLN", famount=3.25, fcur="EUR")
        self.assertIsNone(d.match(euro_scan(), [pln, usd, by_card])[0])
        eur = dict(tx(4, "2026-11-15", 14.0, "Lidl"), cur="EUR")
        by_card = dict(tx(5, "2026-11-15", 60.10, "Lidl"), cur="PLN", famount=14.0, fcur="EUR")
        self.assertIsNone(d.match(scan(kwota=14.0, sklep="lidl"), [eur, by_card])[0])

    def test_run_with_foreign_scans(self):   # HOM-2094
        url = d.doc_url(586)
        txs = [dict(tx(1, "2026-11-15", 14.0, "Lidl"), cur="PLN"),
               dict(tx(2, "2026-11-16", 14.0, "Lidl", url=url), cur="EUR")]
        # two receipts of one document: the link found belongs to the one with this amount in EUR
        queue = [dict(scan(kwota=14.0, sklep="lidl"), plik="paragon-1000586"), euro_scan(),
                 euro_scan(dokument=590, kwota=20.0)]
        writes = []
        state, _ = d.run(today=TODAY, queue=queue, state={}, ff_token="f", pl_token="p",
                         fetch=lambda start, end, token: txs, find=None,
                         write=lambda t, u, token: writes.append((t["id"], u)))
        self.assertEqual({k: (r["status"], r.get("tx")) for k, r in state["wpisy"].items()},
                         {"paragon-586": ("polaczono", "2"), "paragon-1000586": ("polaczono", "1"),
                          "paragon-590": ("do-decyzji", None)})
        self.assertEqual(writes, [("1", url)])
        self.assertEqual([x["kwota"] for x in state["do_decyzji"]], ["20.00 EUR"])

    def test_run_cash_and_card_with_a_foreign_taken_candidate(self):
        txs = [tx(1, "2026-11-14", 12.0, "Apteka", url="http://192.168.51.12:8000/documents/9/details")]
        state, _ = d.run(today=TODAY, queue=[scan(kwota=12.0, sklep="zabka", gotowka=True),
                                             scan(dokument=591, kwota=12.0, sklep="zabka")],
                         state={}, ff_token="f", pl_token="p", fetch=lambda start, end, token: txs,
                         find=lambda name, token: None, write=lambda t, url, token: self.fail("no write"))
        st = {k: v["status"] for k, v in state["wpisy"].items()}
        self.assertEqual(st, {"paragon-586": "bez-transakcji", "paragon-591": "do-decyzji"})

    def test_run_uses_the_scans_document_and_its_rules(self):
        writes = []
        txs = [tx(1, "2026-11-15", 231.45, "Wilmat"),
               tx(2, "2026-11-15", 50.0, "Wintel", url="http://192.168.51.12:8000/documents/9/details")]
        q = [scan(), scan(dokument=587, kwota=1494.0, sklep="wintel", gotowka=True),
             scan(dokument=590, kwota=50.0, sklep="wintel")]
        state, _ = d.run(today=TODAY, queue=q, state={}, ff_token="f", pl_token="p",
                         fetch=lambda start, end, token: txs,
                         find=lambda name, token: self.fail("scans carry their document id"),
                         write=lambda t, url, token: writes.append((t["id"], url)))
        self.assertEqual(writes, [("1", "http://192.168.51.12:8000/documents/586/details")])
        st = {k: (v["status"], v["dokument"]) for k, v in state["wpisy"].items()}
        self.assertEqual(st, {"paragon-586": ("polaczono", 586), "paragon-587": ("bez-transakcji", 587),
                              "paragon-590": ("inny-dokument", 590)})
        self.assertEqual(state["wpisy"]["paragon-590"]["kandydaci"], ["2"])
        self.assertEqual(state["do_decyzji"], [])


class Run(unittest.TestCase):
    def setUp(self):
        self.writes = []
        self.docs = {"poczta-bolt-20261110-aaaaaaaaaa.eml": 7}

    def go(self, queue, txs, state=None, today=TODAY, dry=False):
        return d.run(today=today, dry=dry, queue=queue, state={} if state is None else state,
                     ff_token="f", pl_token="p", fetch=lambda start, end, token: txs,
                     find=lambda name, token: self.docs.get(name),
                     write=lambda t, url, token: self.writes.append((t["id"], url)))

    def test_queue_amount_is_pln_only(self):
        # WF-06 (HOM-532): a queue amount (PLN) never takes a EUR-account payment with the same number
        eur = tx(1, "2026-11-11", 12.49, "Bolt")
        eur["cur"] = "EUR"
        self.go([entry()], [eur])
        self.assertEqual(self.writes, [])
        self.go([entry()], [tx(2, "2026-11-11", 12.49, "Bolt")])
        self.assertEqual([w[0] for w in self.writes], ["2"])

    def test_links_once_and_never_twice(self):
        txs = [tx(1, "2026-11-11", 12.49, "Bolt")]
        q = [entry(), entry(plik="poczta-bolt-20261110-bbbbbbbbbb.eml")]
        self.docs["poczta-bolt-20261110-bbbbbbbbbb.eml"] = 8
        state, plan = self.go(q, txs)
        self.assertEqual(self.writes, [("1", "http://192.168.51.12:8000/documents/7/details")])
        recs = state["wpisy"]
        self.assertEqual(recs[q[0]["plik"]]["status"], "polaczono")
        self.assertEqual((recs[q[1]["plik"]]["status"], recs[q[1]["plik"]]["powod"]),
                         ("do-decyzji", "kandydat ma już inny odnośnik"))
        self.assertEqual(state["liczby"], {"polaczono": 1, "do-decyzji": 1})
        # next run: the linked entry is not looked at again
        self.go(q[:1], txs, state=state)
        self.assertEqual(len(self.writes), 1)

    def test_recognises_own_earlier_link(self):
        url = d.doc_url(7)
        state, plan = self.go([entry()], [tx(1, "2026-11-11", 12.49, url=url)])
        self.assertEqual((plan, self.writes, state["wpisy"][entry()["plik"]]["tx"]), ([], [], "1"))

    def test_waits_for_paperless_then_asks(self):
        self.docs = {}
        state, _ = self.go([entry()], [])
        rec = state["wpisy"][entry()["plik"]]
        self.assertEqual((rec["status"], rec["od"]), ("czeka-na-paperless", str(TODAY)))
        state, _ = self.go([entry()], [], state=state, today=TODAY + datetime.timedelta(days=3))
        self.assertEqual((rec["status"], rec["powod"]), ("do-decyzji", "brak w Paperless"))

    def test_dry_run_writes_nothing(self):
        _, plan = self.go([entry()], [tx(1, "2026-11-11", 12.49)], dry=True)
        self.assertEqual((len(plan), self.writes), (1, []))

    def test_old_unmatched_entries_are_not_checked_again(self):
        old = entry(data="2025-03-01")
        state, _ = self.go([old], [])
        self.assertEqual(state["wpisy"][old["plik"]]["status"], "do-decyzji")
        calls = []
        d.run(today=TODAY, queue=[old], state=state, ff_token="f", pl_token="p",
              fetch=lambda *a: calls.append(a) or [], find=lambda *a: 7, write=None)
        self.assertEqual(calls, [])

    def test_new_rules_check_old_waiting_entries_once(self):
        old = entry(data="2025-03-01")
        state, _ = self.go([old], [])
        state["wersja_regul"] = d.RULES_VERSION - 1
        calls = []
        fetch = lambda *a: calls.append(a) or []  # noqa: E731
        for _ in range(2):
            state, _ = d.run(today=TODAY, queue=[old], state=state, ff_token="f", pl_token="p",
                             fetch=fetch, find=lambda *a: 7, write=None)
        self.assertEqual((len(calls), state["wersja_regul"]), (1, d.RULES_VERSION))

    def test_instalments_link_one_prepayment_each_and_fetch_up_to_due_date(self):
        pre = "Opłata za prąd: P/1/0001 ENEA S.A."
        q = [entry(plik=f"poczta-enea-20250121-{c * 10}.eml", zrodlo="enea", rodzaj="naleznosc", kwota=k,
                   data="2025-01-21", termin=t)
             for c, k, t in (("a", 205.35, "2025-02-12"), ("b", 7.25, "2025-02-12"), ("c", 140.55, "2025-05-12"))]
        self.docs = {e["plik"]: i for i, e in enumerate(q, 1)}
        txs = [tx(1, "2025-02-04", 170, pre), tx(2, "2025-05-04", 170, pre)]
        seen = []
        state, plan = d.run(today=datetime.date(2025, 6, 1), queue=q, state={}, ff_token="f", pl_token="p",
                            fetch=lambda start, end, token: seen.append(end) or txs,
                            find=lambda name, token: self.docs[name],
                            write=lambda t, url, token: self.writes.append((t["id"], url)))
        self.assertEqual(seen, [datetime.date(2025, 5, 13)])
        self.assertEqual([w[0] for w in self.writes], ["1", "2"])
        recs = state["wpisy"]
        self.assertEqual(recs[q[0]["plik"]]["sposob"], "zaliczka-raty")
        self.assertEqual(recs[q[1]["plik"]]["powod"], "kandydat ma już inny odnośnik")
        self.assertEqual([x["plik"] for x in state["do_decyzji"]], [q[1]["plik"]])

    def test_second_document_and_other_card_are_not_decisions(self):
        # HOM-216: a Curve receipt for a ride already linked to its Bolt receipt, and a Curve
        # purchase on a card that is not in Firefly: neither goes to the manual list
        self.docs.update({"c1.eml": 8, "c2.eml": 9})
        txs = [tx(1, "2026-11-11", 12.49, "CRV*BOLT", url="http://192.168.51.12:8000/documents/7/details")]
        q = [entry(plik="c1.eml", zrodlo="curve"), entry(plik="c2.eml", zrodlo="curve", kwota=99.0),
             entry(plik="p.eml", zrodlo="przelewy24", kwota=99.0)]
        self.docs["p.eml"] = 10
        state, _ = self.go(q, txs)
        st = {k: v["status"] for k, v in state["wpisy"].items()}
        self.assertEqual(st, {"c1.eml": "inny-dokument", "c2.eml": "bez-transakcji", "p.eml": "do-decyzji"})
        self.assertEqual([x["plik"] for x in state["do_decyzji"]], ["p.eml"])

    def test_report_lists_only_manual_decisions(self):
        state, _ = self.go([entry()], [tx(1, "2026-11-09", 12.49, "Bolt"), tx(2, "2026-11-11", 12.49, "Bolt")])
        lines = d.report(state)
        self.assertEqual(lines, ["2026-11-10 bolt 12.49 zł: kilka transakcji | "
                                 "http://192.168.51.12:8000/documents/7/details "
                                 "http://192.168.51.12:8100/transactions/show/1 "
                                 "http://192.168.51.12:8100/transactions/show/2"])
        self.assertEqual(state["do_decyzji"], [{
            "data": "2026-11-10", "zrodlo": "bolt", "kwota": "12.49 zł", "powod": "kilka transakcji",
            "plik": entry()["plik"], "dokument": "http://192.168.51.12:8000/documents/7/details",
            "kandydaci": ["http://192.168.51.12:8100/transactions/show/1",
                          "http://192.168.51.12:8100/transactions/show/2"]}])


class Api(unittest.TestCase):
    def test_flatten_marks_splits(self):
        groups = [{"id": "5", "attributes": {"transactions": [
            {"transaction_journal_id": 50, "date": "2026-11-11T00:00:00+01:00", "amount": "12.490000000000",
             "description": "CRV*BOLT", "destination_name": "Bolt", "notes": None, "external_url": None}]}},
            {"id": "6", "attributes": {"transactions": [
                {"transaction_journal_id": 60, "date": "2026-11-11T00:00:00+01:00", "amount": "1",
                 "description": "a"}, {"transaction_journal_id": 61, "date": "2026-11-11", "amount": "2",
                                       "description": "b"}]}}]
        rows = d.flatten(groups)
        self.assertEqual(rows[0], {"id": "5", "journal": "50", "date": "2026-11-11", "amount": 12.49,
                                   "cur": "PLN", "famount": None, "fcur": None,
                                   "text": "crv*bolt bolt ", "opis": "CRV*BOLT", "url": "", "dest": "bolt", "tags": [],
                                   "split": False})
        self.assertTrue(rows[1]["split"])

    def test_flatten_keeps_currencies(self):
        groups = [{"id": "7", "attributes": {"transactions": [
            {"transaction_journal_id": 70, "date": "2026-11-11", "amount": "212.34", "currency_code": "PLN",
             "foreign_amount": "-49.90", "foreign_currency_code": "EUR", "description": "x"}]}}]
        row = d.flatten(groups)[0]
        self.assertEqual((row["amount"], row["cur"], row["famount"], row["fcur"]), (212.34, "PLN", 49.9, "EUR"))

    def test_requests(self):
        seen = []

        class Resp(io.BytesIO):
            def __exit__(self, *a):
                return False

        def opener(req, timeout):
            seen.append((req.get_method(), req.full_url, dict(req.header_items()), req.data))
            if "paperless" in req.full_url or ":8000" in req.full_url:
                return Resp(json.dumps({"results": [{"id": 3}]}).encode())
            if req.get_method() == "PUT":
                return Resp(b"{}")
            return Resp(json.dumps({"data": [], "meta": {"pagination": {"total_pages": 2}}}).encode())

        d.fetch_withdrawals(datetime.date(2026, 1, 1), datetime.date(2026, 2, 1), "tok", opener=opener)
        self.assertEqual([s[1].split("page=")[1] for s in seen], ["1", "2"])
        self.assertIn("Bearer tok", seen[0][2]["Authorization"])
        self.assertEqual(d.paperless_id("a.eml", "ptok", opener=opener), 3)
        self.assertIn("original_filename__iexact=a.eml", seen[-1][1])
        self.assertEqual(seen[-1][2]["Authorization"], "Token ptok")
        d.write_link(tx(4, "2026-11-11", 1), "http://u", "tok", opener=opener)
        self.assertEqual(seen[-1][:2], ("PUT", "http://app:8080/api/v1/transactions/4"))
        self.assertEqual(json.loads(seen[-1][3]), {"apply_rules": False, "fire_webhooks": False, "transactions": [
            {"transaction_journal_id": "40", "external_url": "http://u"}]})

    def test_loop_error_lands_in_state(self):
        with tempfile.TemporaryDirectory() as tmp:
            st = os.path.join(tmp, "stan.json")
            with open(os.path.join(tmp, "q.json"), "w") as f:
                json.dump({"dokumenty": [entry()]}, f)
            with mock.patch.multiple(d, STATE_FILE=st, QUEUE_FILE=os.path.join(tmp, "q.json"),
                                     FIREFLY_TOKEN_FILE=os.path.join(tmp, "brak")), \
                    contextlib.redirect_stdout(io.StringIO()):
                d.safe_run()
            with open(st) as f:
                self.assertTrue(json.load(f)["blad"].startswith("FileNotFoundError"))
            with open(os.path.join(tmp, "raport", "dokumenty.json")) as f:   # never ran well: an old section
                self.assertEqual(json.load(f)["ts"], 0)

    def test_report_section(self):   # HOM-2144: the offer `dokumenty`, read by the daily report
        state = {"ts": 5, "liczby": {"polaczono": 5, "do-decyzji": 7}, "do_decyzji": [
            {"data": "2026-01-22", "zrodlo": "enea", "kwota": "7.25 zł", "powod": "brak transakcji", "plik": "p.eml",
             "dokument": "http://h/documents/7/details", "kandydaci": []},
            {"data": "2026-05-04", "zrodlo": "bolt", "kwota": "12.99 zł", "powod": "kilka transakcji", "plik": "q.eml",
             "dokument": None, "kandydaci": ["http://h/transactions/show/1", "http://h/transactions/show/2"]}]}
        s = d.report_section(state)
        self.assertEqual((s["schema"], s["ts"], s["max_age"], s["count"], s["title"], s["footer"]), (
            1, 5, 26 * 3600, 7, "🧾 Dokumenty z poczty do decyzji w Firefly",
            "🧾 Dokumenty z poczty do decyzji w Firefly: 7 (lista w pełnym raporcie)"))
        self.assertEqual(s["items"], [
            {"text": "2026-01-22 enea 7.25 zł: brak transakcji",
             "links": [{"name": "dokument", "url": "http://h/documents/7/details"}]},
            {"text": "2026-05-04 bolt 12.99 zł: kilka transakcji",
             "links": [{"name": "transakcja 1", "url": "http://h/transactions/show/1"},
                       {"name": "transakcja 2", "url": "http://h/transactions/show/2"}]}])
        self.assertEqual((d.report_section({"ts": 5})["footer"], d.report_section({"ts": 5})["items"]), ("", []))


class Sync(unittest.TestCase):
    """Tag, back link and map for transactions linked to Paperless (HOM-225)."""

    def fake(self, linked, docs, names=(7, 9, 8), txs=None):
        """`docs`: Paperless documents; those with field 7 set come from the field query."""
        calls = []
        txs = txs or {}

        def with_field(field, tok, opener=None):
            return {k: json.loads(json.dumps(v)) for k, v in docs.items()
                    if any(c["field"] == field and c["value"] for c in v.get("custom_fields", []))}

        def patch():
            return mock.patch.multiple(
                d, fetch_linked=lambda tok, opener=None: [dict(t) for t in linked],
                paperless_names=lambda tok, opener=None: names,
                paperless_with_field=with_field,
                paperless_docs=lambda ids, tok, opener=None: {k: json.loads(json.dumps(v))
                                                              for k, v in docs.items() if k in set(ids)},
                fetch_tx=lambda gid, tok, opener=None: dict(txs[gid]) if gid in txs else None,
                write_tag=lambda t, tok, opener=None: calls.append(("tag", t["id"], tuple(t["tags"]))),
                write_link=lambda t, url, tok, opener=None: calls.append(("link", t["id"], url)),
                paperless_edit=lambda ids, m, p, tok, opener=None: calls.append((m, tuple(ids), json.dumps(p))))
        return calls, patch

    def run_sync(self, linked, docs, **kw):
        calls, patch = self.fake(linked, docs, **kw)
        with tempfile.TemporaryDirectory() as tmp, patch(), \
                mock.patch.object(d, "MAP_FILE", os.path.join(tmp, "nakladka", "dokumenty.json")):
            counts, plan, from_field = d.sync("ff", "pl")
            with open(d.MAP_FILE) as f:
                mapa = json.load(f)
        return calls, counts, from_field, mapa

    def test_doc_id_from_url(self):
        for url, want in (("http://192.168.51.12:8000/documents/475/details", 475),
                          ("http://192.168.51.12:8000/documents/12/", 12),
                          ("http://192.168.51.12:8000/documents/12", 12),
                          ("https://docs.tail5ef6d5.ts.net/documents/7/details", 7),
                          ("https://docs.tail5ef6d5.ts.net.evil.example/documents/7/details", None),
                          ("http://evil.example/documents/12/details", None),
                          ("http://192.168.51.12:8000/documents/12/details?x=1", None),
                          ("http://192.168.51.12:8000/documents/abc/details", None), ("", None), (None, None)):
            self.assertEqual(d.doc_id_from_url(url), want, url)

    def test_tx_id_from_url(self):
        for url, want in (("http://192.168.51.12:8100/transactions/show/3210", "3210"),
                          ("https://finanse.tail5ef6d5.ts.net/transactions/show/12/", "12"),
                          (" http://192.168.51.12:8100/transactions/show/7#split-0 ", "7"),
                          ("http://192.168.51.12:8100/transactions/show/007?x=1", "7"),
                          ("https://finanse.tail5ef6d5.ts.net.evil.example/transactions/show/7", None),
                          ("http://evil.example/transactions/show/7", None),
                          ("http://192.168.51.12:8100/transactions/edit/7", None),
                          ("http://192.168.51.12:8100/transactions/show/7/x", None), ("", None), (None, None)):
            self.assertEqual(d.tx_id_from_url(url), want, url)

    def test_tags_links_back_and_writes_map(self):
        u = "http://192.168.51.12:8000/documents/{}/details"
        linked = [tx(3, "2026-11-11", 5, url=u.format(40), tags=["import-csv-revolut"]),
                  tx(2, "2026-11-11", 5, url=u.format(41), tags=["paperless"]),     # already tagged
                  tx(4, "2026-11-11", 5, url=u.format(42), split=True),             # split: no tag
                  tx(5, "2026-11-11", 5, url="https://sklep.example/zamowienie/1"),  # not Paperless
                  tx(6, "2026-11-11", 5, url=u.format(40))]                         # same doc twice
        docs = {40: {"id": 40, "custom_fields": [{"field": 1, "value": "2026-12-01"}], "tags": [3],
                     "user_can_change": True, "title": "poczta-bolt", "created": "2026-11-10",
                     "mime_type": "message/rfc822"},
                41: {"id": 41, "custom_fields": [{"field": 7, "value": "http://reczny"}], "tags": [9],
                     "user_can_change": True},
                42: {"id": 42, "custom_fields": [], "tags": [], "user_can_change": True}}
        calls, counts, from_field, mapa = self.run_sync(linked, docs)
        self.assertEqual(mapa["transakcje"], {
            "2": [{"id": 41, "data": "", "tytul": "", "rodzaj": "plik"}],
            "3": [{"id": 40, "data": "2026-11-10", "tytul": "poczta-bolt", "rodzaj": "e-mail"}],
            "4": [{"id": 42, "data": "", "tytul": "", "rodzaj": "plik"}],
            "6": [{"id": 40, "data": "2026-11-10", "tytul": "poczta-bolt", "rodzaj": "e-mail"}]})
        self.assertEqual(mapa["paperless"], "http://192.168.51.12:8000")
        self.assertIn(("tag", "3", ("import-csv-revolut",)), calls)  # write_tag appends `paperless` itself
        self.assertIn(("tag", "6", ()), calls)
        self.assertEqual(len([c for c in calls if c[0] == "tag"]), 2)
        self.assertEqual([c for c in calls if c[0] == "link"], [])  # every transaction has its link
        fields = [c for c in calls if c[0] == "modify_custom_fields"]
        # doc 40: the oldest transaction (3) wins; doc 41 keeps the owner's value; other fields stay.
        self.assertEqual(fields, [
            ("modify_custom_fields", (40,), json.dumps({"add_custom_fields": {"7": "http://192.168.51.12:8100/transactions/show/3"}, "remove_custom_fields": []})),
            ("modify_custom_fields", (42,), json.dumps({"add_custom_fields": {"7": "http://192.168.51.12:8100/transactions/show/4"}, "remove_custom_fields": []}))])
        self.assertIn(("add_tag", (40, 42), json.dumps({"tag": 9})), calls)
        self.assertEqual((counts["powiazane"], counts["pole_bez_transakcji"]), (4, [41]))
        self.assertEqual(from_field, {40: "3", 42: "4"})

    def test_documents_joined_in_paperless(self):
        """HOM-237: several documents per transaction, joined by the field `Firefly`."""
        lan, ts = "http://192.168.51.12:8100/transactions/show/{}", "https://finanse.tail5ef6d5.ts.net/transactions/show/{}"

        def doc(i, value, created, mime, can=True, tags=(), links=None):
            fields = [{"field": 7, "value": value}] + ([{"field": 8, "value": links}] if links else [])
            return {"id": i, "custom_fields": fields, "tags": list(tags), "user_can_change": can,
                    "title": f"dok-{i}", "created": created, "mime_type": mime}

        linked = [tx(3, "2026-11-11", 5, url="http://192.168.51.12:8000/documents/40/details", tags=["paperless"])]
        docs = {40: doc(40, lan.format(3), "2026-11-10", "message/rfc822", tags=[9]),
                50: doc(50, ts.format(3), "2026-11-01", "image/jpeg", can=False),   # owner's scan, view only
                51: doc(51, lan.format(8), "2026-10-01", "application/pdf"),
                54: doc(54, lan.format(8), "2026-10-05", "message/rfc822", links=[99]),
                52: doc(52, lan.format(9), "2026-10-01", "application/pdf"),         # no such transaction
                53: doc(53, "https://evil.example/transactions/show/3", "2026-10-01", "application/pdf")}
        txs = {"8": tx(8, "2026-10-02", 30, tags=["x"])}
        calls, counts, from_field, mapa = self.run_sync(linked, docs, txs=txs)
        self.assertEqual([x["id"] for x in mapa["transakcje"]["3"]], [50, 40])   # oldest first
        self.assertEqual(mapa["transakcje"]["3"][0], {"id": 50, "data": "2026-11-01", "tytul": "dok-50", "rodzaj": "skan"})
        self.assertEqual([x["id"] for x in mapa["transakcje"]["8"]], [51, 54])
        self.assertEqual(set(mapa["transakcje"]), {"3", "8"})
        # transaction 8 had no link: it gets the oldest document and the tag
        self.assertIn(("link", "8", "http://192.168.51.12:8000/documents/51/details"), calls)
        self.assertIn(("tag", "8", ("x",)), calls)
        self.assertEqual([c for c in calls if c[0] in ("link", "tag") and c[1] == "3"], [])
        links = [(c[1], json.loads(c[2])["add_custom_fields"]) for c in calls if c[0] == "modify_custom_fields"]
        # 40 links 50 (Paperless adds 50 -> 40 itself); 51 links 54; 54 already gets 51 back and keeps 99.
        self.assertEqual(links, [((40,), {"8": [50]}), ((51,), {"8": [54]})])
        self.assertIn(("add_tag", (51, 54), json.dumps({"tag": 9})), calls)  # 52, 53: no transaction
        self.assertEqual(counts["bez_prawa_zmiany"], [50])          # its tag needs the owner
        self.assertEqual(counts["pole_bez_transakcji"], [53])
        self.assertEqual(counts["brak_transakcji"], ["9"])
        self.assertEqual(counts["kilka_dokumentow"], 2)
        self.assertEqual(from_field, {40: "3", 50: "3", 51: "8", 54: "8"})

    def test_split_shows_documents_but_is_never_written(self):
        docs = {60: {"id": 60, "custom_fields": [{"field": 7, "value": "http://192.168.51.12:8100/transactions/show/8"}],
                     "tags": [], "user_can_change": True}}
        calls, counts, _, mapa = self.run_sync([], docs, txs={"8": tx(8, "2026-10-02", 30, split=True)})
        self.assertEqual(list(mapa["transakcje"]), ["8"])
        self.assertEqual([c for c in calls if c[0] in ("link", "tag")], [])

    def test_manual_list_entry_joined_in_paperless(self):
        state = {"wpisy": {"a.eml": {"status": "do-decyzji", "dokument": 50, "data": "2026-11-01", "powod": "kilka transakcji",
                                     "kandydaci": ["1", "2"], "zrodlo": "bolt", "kwota": 5.0},
                           "b.eml": {"status": "do-decyzji", "dokument": 51, "data": "2026-11-02", "powod": "brak transakcji",
                                     "zrodlo": "uber", "kwota": 7.0},
                           "c.eml": {"status": "polaczono", "dokument": 40, "tx": "3"}}}
        self.assertTrue(d.mark_linked(state, {50: "8", 40: "4"}))
        self.assertEqual(state["wpisy"]["a.eml"]["status"], "polaczono")
        self.assertEqual((state["wpisy"]["a.eml"]["tx"], state["wpisy"]["a.eml"]["sposob"]), ("8", "paperless"))
        self.assertEqual(state["wpisy"]["c.eml"]["tx"], "3")  # an existing link stays
        self.assertEqual([x["plik"] for x in state["do_decyzji"]], ["b.eml"])
        self.assertEqual(state["liczby"], {"polaczono": 2, "do-decyzji": 1})
        self.assertFalse(d.mark_linked(state, {50: "8"}))

    def test_dry_run_and_missing_paperless_schema(self):
        linked = [tx(3, "2026-11-11", 5, url="http://192.168.51.12:8000/documents/40/details")]
        docs = {40: {"id": 40, "custom_fields": [], "tags": [], "user_can_change": True}}
        calls, patch = self.fake(linked, docs)
        with tempfile.TemporaryDirectory() as tmp, patch(), \
                mock.patch.object(d, "MAP_FILE", os.path.join(tmp, "m.json")):
            counts, plan, _ = d.sync("ff", "pl", dry=True)
            self.assertEqual((calls, len(plan)), ([], 3))
            self.assertFalse(os.path.exists(d.MAP_FILE))
        calls, counts, _, mapa = self.run_sync(linked, docs, names=(None, 9, None))
        # Firefly side and the tag still work without the field
        self.assertEqual(calls, [("tag", "3", ()), ("add_tag", (40,), json.dumps({"tag": 9}))])
        self.assertEqual(counts["paperless_brak"], ["Firefly", "Ta sama transakcja"])
        self.assertEqual(list(mapa["transakcje"]), ["3"])

    def test_requests(self):
        seen = []

        class Resp(io.BytesIO):
            def __exit__(self, *a):
                return False

        def opener(req, timeout):
            seen.append((req.get_method(), req.full_url, dict(req.header_items()), req.data))
            if "/api/custom_fields/" in req.full_url or "/api/tags/" in req.full_url:
                return Resp(json.dumps({"results": [{"id": 5}]}).encode())
            if "/api/documents/?" in req.full_url:
                return Resp(json.dumps({"results": [{"id": 40, "custom_fields": [], "tags": []}]}).encode())
            if req.get_method() in ("PUT", "POST"):
                return Resp(b"{}")
            return Resp(json.dumps({"data": [], "meta": {"pagination": {"total_pages": 1}}}).encode())

        d.fetch_linked("tok", opener=opener)
        self.assertIn("/api/v1/search/transactions?query=has_any_external_url%3Atrue", seen[-1][1])
        d.write_tag(tx(4, "2026-11-11", 1, tags=["a"]), "tok", opener=opener)
        self.assertEqual(seen[-1][:2], ("PUT", "http://app:8080/api/v1/transactions/4"))
        self.assertEqual(json.loads(seen[-1][3]), {"apply_rules": False, "fire_webhooks": False, "transactions": [
            {"transaction_journal_id": "40", "tags": ["a", "paperless"]}]})
        self.assertEqual(d.paperless_names("ptok", opener=opener), (5, 5, 5))
        self.assertIn("name__iexact=Firefly", seen[-3][1])
        self.assertIn("name__iexact=Ta+sama+transakcja", seen[-1][1])
        self.assertEqual(list(d.paperless_docs([40], "ptok", opener=opener)), [40])
        self.assertIn("id__in=40", seen[-1][1])
        self.assertIn("user_can_change", urllib.parse.unquote(seen[-1][1]))
        self.assertEqual(list(d.paperless_with_field(5, "ptok", opener=opener)), [40])
        self.assertIn('custom_field_query=[5, "exists", true]', urllib.parse.unquote_plus(seen[-1][1]))
        d.paperless_edit([40], "add_tag", {"tag": 5}, "ptok", opener=opener)
        self.assertEqual(seen[-1][:2], ("POST", "http://192.168.51.12:8000/api/documents/bulk_edit/"))
        self.assertEqual(json.loads(seen[-1][3]), {"documents": [40], "method": "add_tag", "parameters": {"tag": 5}})
        self.assertEqual(seen[-1][2]["Authorization"], "Token ptok")

    def test_names_forbidden_is_missing(self):
        def forbidden(req, timeout):
            raise urllib.error.HTTPError(req.full_url, 403, "Forbidden", {}, None)

        def broken(req, timeout):
            raise urllib.error.HTTPError(req.full_url, 500, "Error", {}, None)

        self.assertEqual(d.paperless_names("ptok", opener=forbidden), (None, None, None))
        with self.assertRaises(urllib.error.HTTPError):
            d.paperless_names("ptok", opener=broken)

    def test_fetch_tx(self):
        class Resp(io.BytesIO):
            def __exit__(self, *a):
                return False

        def found(req, timeout):
            self.assertEqual(req.full_url, "http://app:8080/api/v1/transactions/8")
            return Resp(json.dumps({"data": {"id": "8", "attributes": {"transactions": [
                {"transaction_journal_id": 80, "date": "2026-10-02T00:00:00+02:00", "amount": "-30.0",
                 "description": "Sklep", "external_url": None, "tags": []}]}}}).encode())

        def missing(req, timeout):
            raise urllib.error.HTTPError(req.full_url, 404, "Not Found", {}, None)

        def broken(req, timeout):
            raise urllib.error.HTTPError(req.full_url, 500, "Error", {}, None)

        t = d.fetch_tx("8", "tok", opener=found)
        self.assertEqual((t["id"], t["journal"], t["url"], t["split"]), ("8", "80", "", False))
        self.assertIsNone(d.fetch_tx("8", "tok", opener=missing))
        with self.assertRaises(urllib.error.HTTPError):
            d.fetch_tx("8", "tok", opener=broken)


def zal(id_, created="2026-11-05", content="", typ=None, kwota=None, plik=None):
    fields = [{"field": 3, "value": kwota}] if kwota else []
    return {"id": id_, "created": created, "document_type": typ, "custom_fields": fields, "content": content,
            "original_file_name": plik or f"poczta-orange.pl-{created.replace('-', '')}-0123456789.pdf"}


def ztx(id_, date, amount, dest, url="", split=False):
    t = tx(id_, date, amount, dest, url=url, split=split)
    t["dest"] = dest.lower()
    return t


class Attachments(unittest.TestCase):
    """HOM-413: mail PDFs of any company (Paperless tag `zalaczniki`)."""
    TYPES = {1: "Faktura", 2: "Rachunek/paragon", 14: "Inne"}

    def go(self, docs, txs, state=None, dry=False, today=TODAY):
        written = []
        state = {} if state is None else state
        plan = d.run_attachments(state, today, dry, "f", "p", fetch=lambda a, b, tok: txs,
                                 list_docs=lambda recs, day, tok: (docs, self.TYPES, 3),
                                 write=lambda t, url, tok: written.append((t["id"], url)))
        return state["wpisy"], plan, written

    def test_amounts_from_text(self):
        text = "Data 12.05.2019 nr 1234/2019\nRazem 1 234,56 zł brutto, VAT 23,00; do zapłaty 79.99 PLN; 5"
        self.assertEqual(d.amounts(text), {1234.56, 23.0, 79.99})
        self.assertEqual(d.amounts("12.05.2019 tel. 600 123 456"), set())
        self.assertEqual(d.amounts(None), set())

    def test_field_amount(self):
        self.assertEqual(d.field_amount(zal(1, kwota="PLN49.90"), 3), 49.9)
        self.assertIsNone(d.field_amount(zal(1, kwota="PLN0.00"), 3))
        self.assertIsNone(d.field_amount(zal(1), 3))
        self.assertIsNone(d.field_amount(zal(1, kwota="PLN49.90"), None))

    def test_amount_and_company_name_link(self):
        doc = zal(10, content="Orange Polska S.A. Faktura VAT\nDo zapłaty: 79,99 zł\nVAT 14,96")
        txs = [ztx(1, "2026-11-20", 79.99, "ORANGE POLSKA S.A."), ztx(2, "2026-11-06", 79.99, "Sklep Kowalski"),
               ztx(3, "2026-11-06", 14.96, "Warszawa Polska")]
        recs, plan, written = self.go([doc], txs)
        self.assertEqual(written, [("1", d.doc_url(10))])
        self.assertEqual(recs["zal-10"]["status"], "polaczono")
        self.assertEqual(recs["zal-10"]["kwota"], 79.99)
        self.assertEqual(plan[0][0]["zrodlo"], "zalacznik")

    def test_generic_or_city_word_is_not_a_name(self):
        doc = zal(10, content="Faktura, Warszawa, sklep internetowy. Razem 50,00")
        recs, _, written = self.go([doc], [ztx(1, "2026-11-20", 50.0, "SKLEP WARSZAWA")])
        self.assertEqual(written, [])
        self.assertEqual((recs["zal-10"]["status"], recs["zal-10"]["powod"]), ("do-decyzji", "brak transakcji"))

    def test_amount_alone_only_proposes_the_total(self):
        doc = zal(10, content="Faktura nr 5. Netto 40,65 VAT 9,35 Brutto 50,00", typ=1)
        txs = [ztx(1, "2026-11-06", 50.0, "PAYU*ALLEGRO"), ztx(2, "2026-11-05", 9.35, "Zabka")]
        recs, _, written = self.go([doc], txs)
        self.assertEqual(written, [])
        self.assertEqual(recs["zal-10"]["status"], "do-decyzji")
        self.assertEqual((recs["zal-10"]["powod"], recs["zal-10"]["kandydaci"]), ("zgadza się tylko kwota", ["1"]))

    def test_window_split_taken_and_ties(self):
        doc = zal(10, content="empik faktura razem 129,99")
        early = [ztx(1, "2026-10-30", 129.99, "EMPIK")]       # 6 days before: outside
        self.assertEqual(self.go([doc], early)[0]["zal-10"]["status"], "do-decyzji")
        split = [ztx(1, "2026-11-05", 129.99, "EMPIK", split=True)]
        self.assertEqual(self.go([doc], split)[0]["zal-10"]["powod"], "transakcja z podziałem")
        taken = [ztx(1, "2026-11-05", 129.99, "EMPIK", url="http://x/1")]
        self.assertEqual(self.go([doc], taken)[0]["zal-10"]["status"], "inny-dokument")
        two = [ztx(1, "2026-11-04", 129.99, "EMPIK"), ztx(2, "2026-11-06", 129.99, "EMPIK")]
        self.assertEqual(self.go([doc], two)[0]["zal-10"]["kandydaci"], ["1", "2"])
        closer = [ztx(1, "2026-11-04", 129.99, "EMPIK"), ztx(2, "2026-11-25", 129.99, "EMPIK")]
        self.assertEqual(self.go([doc], closer)[2], [("1", d.doc_url(10))])

    def test_currency_of_the_document_decides(self):
        # WF-06 (HOM-532): 49,90 EUR is not 49,90 zł; it matches the foreign amount of a card payment
        doc = zal(10, content="Hetzner Online GmbH Invoice. Total 49,90 EUR")
        pln_same_number = [ztx(1, "2026-11-06", 49.9, "HETZNER ONLINE")]
        recs, _, written = self.go([doc], pln_same_number)
        self.assertEqual((written, recs["zal-10"]["powod"]), ([], "brak transakcji"))
        paid_by_card = ztx(2, "2026-11-06", 212.34, "HETZNER ONLINE")
        paid_by_card.update(famount=49.9, fcur="EUR")
        self.assertEqual(self.go([doc], [paid_by_card])[2], [("2", d.doc_url(10))])
        eur_account = ztx(3, "2026-11-06", 49.9, "HETZNER ONLINE")
        eur_account["cur"] = "EUR"
        self.assertEqual(self.go([doc], [eur_account])[2], [("3", d.doc_url(10))])
        # a PLN invoice does not take the EUR-account payment with the same number
        pln_doc = zal(11, content="Hetzner faktura do zapłaty 49,90 zł")
        self.assertEqual(self.go([pln_doc], [eur_account])[2], [])

    def test_field_currency(self):
        doc = zal(10, content="hetzner invoice 49,90 12,00", kwota="EUR49.90")
        self.assertEqual(d.field_currency(doc, 3), "EUR")
        self.assertEqual(d.field_currency(zal(1, kwota="49.90"), 3), "PLN")
        pln = ztx(1, "2026-11-06", 49.9, "HETZNER")
        self.assertEqual(self.go([doc], [pln])[2], [])
        self.assertEqual(d.text_currencies("razem 10,00"), {"PLN"})
        self.assertEqual(d.text_currencies("10,00 € (42,50 zł)"), {"EUR", "PLN"})
        self.assertEqual(d.text_currencies("Total $12.00"), {"USD"})

    def test_field_amount_wins_over_text(self):
        doc = zal(10, content="enea rachunek 10,00 20,00", kwota="PLN20.00")
        txs = [ztx(1, "2026-11-06", 10.0, "ENEA"), ztx(2, "2026-11-20", 20.0, "ENEA")]
        self.assertEqual(self.go([doc], txs)[2], [("2", d.doc_url(10))])

    def test_statuses_off_the_manual_list(self):
        docs = [zal(10, content="Uchwała nr 5/2026 wspólnoty"),
                zal(11, created="2012-05-28", content="Faktura empik razem 20,00"),
                zal(12, content="Zaświadczenie, opłata skarbowa 17,00"),
                zal(13, created="bad")]
        recs, _, written = self.go(docs, [ztx(1, "2025-01-02", 5.0, "Sklep")])
        self.assertEqual(written, [])
        self.assertEqual({k: v["status"] for k, v in recs.items()},
                         {"zal-10": "bez-kwoty", "zal-11": "przed-firefly", "zal-12": "bez-transakcji"})
        self.assertEqual(d.decisions({"wpisy": recs}), [])

    def test_no_withdrawals_in_range_is_not_before_firefly(self):
        recs, _, written = self.go([zal(10, content="Faktura empik razem 20,00", typ=1)], [])
        self.assertEqual(written, [])
        self.assertEqual(recs["zal-10"]["status"], "do-decyzji")

    def test_import_day_date_and_old_archive(self):
        late = zal(10, created="2026-11-19", content="Faktura empik razem 20,00",
                   plik="poczta-empik.com-20190321-29cac6208a.pdf")
        late["added"] = "2026-11-19T22:10:01+01:00"
        due_date = zal(12, created="2026-11-19", content="Faktura empik razem 20,00", typ=1,
                       plik="poczta-empik.com-20261101-29cac6208a.pdf")   # OCR took a later date: kept
        old = zal(11, created="2024-03-01", content="Faktura empik razem 20,00", typ=1)
        recs, _, written = self.go([late, old, due_date], [ztx(1, "2024-01-02", 5.0, "Sklep")])
        self.assertEqual(written, [])
        self.assertEqual((recs["zal-10"]["status"], recs["zal-11"]["status"], recs["zal-12"]["status"]),
                         ("data-niepewna", "bez-transakcji", "do-decyzji"))
        self.assertEqual(d.mail_day({"original_file_name": "poczta-x.pl-20191399-0123456789.pdf"}), None)
        self.assertEqual(d.mail_day({"original_file_name": "skan.pdf"}), None)

    def test_invoice_before_its_breakdown_and_one_doc_per_transaction(self):
        invoice = zal(10, content="Orange faktura do zapłaty 79,99")
        breakdown = zal(9, content="Orange szczegóły 0,25 1,10 79,99 3,00")
        recs, _, written = self.go([breakdown, invoice], [ztx(1, "2026-11-20", 79.99, "ORANGE")])
        self.assertEqual(written, [("1", d.doc_url(10))])
        self.assertEqual(recs["zal-9"]["status"], "inny-dokument")

    def test_dry_run_and_own_earlier_link(self):
        doc = zal(10, content="Orange faktura 79,99")
        recs, plan, written = self.go([doc], [ztx(1, "2026-11-20", 79.99, "ORANGE")], dry=True)
        self.assertEqual((len(plan), written), (1, []))
        linked = [ztx(1, "2026-11-20", 79.99, "ORANGE", url=d.doc_url(10))]
        recs, plan, written = self.go([doc], linked)
        self.assertEqual((recs["zal-10"]["status"], plan, written), ("polaczono", [], []))

    def test_run_includes_attachments(self):
        doc = zal(10, content="Orange faktura 79,99")
        state, plan = d.run(today=TODAY, queue=[], state={}, ff_token="f", pl_token="p",
                            fetch=lambda a, b, tok: [ztx(1, "2026-11-20", 79.99, "ORANGE")],
                            write=lambda t, url, tok: None,
                            list_docs=lambda recs, day, tok: ([doc], {}, None))
        self.assertEqual(len(plan), 1)
        self.assertEqual(state["liczby"], {"polaczono": 1})

    def test_attachment_docs_lists_only_due_documents(self):
        class Resp(io.BytesIO):
            def __exit__(self, *a):
                return False

        seen, forbid, wanted = [], False, {"1,3"}

        def opener(req, timeout):
            url = urllib.parse.urlparse(req.full_url)
            q = dict(urllib.parse.parse_qsl(url.query))
            seen.append((url.path, q))
            self.assertEqual(req.get_header("Authorization"), "Token ptok")
            if url.path == "/api/tags/":
                body = {"results": [{"id": 48, "name": "zalaczniki"}]}
            elif url.path == "/api/custom_fields/":
                body = {"results": [{"id": 3, "name": "Kwota"}]}
            elif url.path == "/api/document_types/":
                if forbid:
                    raise urllib.error.HTTPError(req.full_url, 403, "Forbidden", {}, None)
                body = {"results": [{"id": 1, "name": "Faktura"}]}
            elif "tags__id__all" in q:
                self.assertEqual(q["tags__id__all"], "48")
                body = ({"results": [{"id": 1, "created": "2026-11-10"}, {"id": 2, "created": "2012-01-01"}],
                         "next": "x"} if q["page"] == "1" else
                        {"results": [{"id": 3, "created": "2026-11-11"}], "next": None})
            else:
                self.assertIn(q["id__in"], wanted)
                body = {"results": [zal(1), zal(3)]}
            return Resp(json.dumps(body).encode())

        recs = {"zal-2": {"status": "przed-firefly", "data": "2012-01-01"}, "zal-3": {"status": "do-decyzji"}}
        docs, types, kwota = REAL_ATTACHMENT_DOCS(recs, TODAY, "ptok", opener=opener)
        self.assertEqual(([x["id"] for x in docs], types, kwota), ([1, 3], {1: "Faktura"}, 3))
        # the date of an old document changed in Paperless (HOM-414): looked at again
        recs["zal-2"]["data"] = "2026-11-19"
        wanted = {"1,2,3"}
        self.assertEqual(len(REAL_ATTACHMENT_DOCS(recs, TODAY, "ptok", opener=opener)[0]), 2)
        wanted = {"1,3"}
        recs["zal-2"]["data"] = "2012-01-01"
        forbid = True   # no view_documenttype: the text words decide
        self.assertEqual(REAL_ATTACHMENT_DOCS(recs, TODAY, "ptok", opener=opener)[1], {})

        def no_tag(req, timeout):
            return Resp(json.dumps({"results": []}).encode())
        self.assertEqual(REAL_ATTACHMENT_DOCS({}, TODAY, "ptok", opener=no_tag), ([], {}, None))


if __name__ == "__main__":
    unittest.main()
