#!/usr/bin/env python3
"""Unit tests for reconciliation.py (HOM-1233): python3 .ai/modules/firefly/kod/test_reconciliation.py"""
import datetime
import json
import os
import sqlite3
import sys
import time
import unittest
import urllib.error
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import test_paragony as t  # noqa: E402

p = t.p
sys.modules["paragony"] = p          # the patched module of the shared fixtures
import reconciliation as rc  # noqa: E402


class Reconciliation(t.Baza):
    def setUp(self):
        super().setUp()
        self.spliit = t.FakeSwiat()
        secret = os.path.join(self.dir.name, "firefly")
        with open(secret, "w") as f:
            f.write("token\n")
        for name, value in (("SEKRET_FIREFLY", secret), ("BAZA_PARAGONOW", self.store)):
            self.addCleanup(setattr, p, name, getattr(p, name))
            setattr(p, name, value)
        self.assertEqual(self.post({})[0], 200)            # 14.00, half each, paid by the owner
        self.eid = next(iter(self.spliit.wydatki))
        self.requests = []

    def opener(self, req, timeout=None):
        self.requests.append(req)
        return self.spliit(req, timeout)

    def change(self, **fields):
        self.spliit.wydatki[self.eid] = dict(self.spliit.wydatki[self.eid], **fields)

    def shares(self, me, partner):
        return [{"participantId": "pj", "shares": me}, {"participantId": "pw", "shares": partner}]

    def receipt(self, sql):
        with sqlite3.connect(self.store) as w:
            w.execute(sql)

    def run_job(self):
        self.assertEqual(rc.main(self.opener), 0)
        return p.load_reconciliation()

    def lines(self):
        return [line for d in self.run_job()["differences"] for line in d["lines"]]

    def test_no_difference(self):
        r = self.run_job()
        self.assertEqual((r["checked"], r["differences"]), (1, []))
        self.assertEqual(r["report"], "🔁 Paragony: zgodne ze Spliit i Firefly, sprawdzone: 1")

    def test_a1_changed_amount_is_listed(self):
        self.change(amount=2000, paidFor=self.shares(1000, 1000))
        r = self.run_job()
        self.assertEqual([(d["receipt"], d["shop"], d["date"]) for d in r["differences"]], [(590, "Sklep A", "16.11.2026")])
        self.assertIn("Kwota: wysłane 14,00 zł, w Spliit 20,00 zł, do wysłania 14,00 zł", r["differences"][0]["lines"])
        self.assertIn("różnice ze Spliit lub Firefly: 1", r["report"])

    def test_receipt_changed_after_the_send(self):
        self.receipt("UPDATE paragony SET suma_gr = 1600 WHERE dokument = 590")
        self.assertIn("Kwota: wysłane 14,00 zł, w Spliit 14,00 zł, do wysłania 16,00 zł", self.lines())

    def test_accepted_change_is_quiet_until_spliit_changes_again(self):
        for fields in ({"amount": 2000, "paidFor": self.shares(1000, 1000)}, {"paidById": "pw"}):
            with self.subTest(fields):
                self.change(**fields)
                self.assertNotEqual(self.lines(), [])
                state = self.post({})[1]["state"]
                self.assertEqual(self.post({"decision": "accept", "seen": state})[0], 200)
                self.assertEqual(self.lines(), [])
        self.change(amount=2100, paidFor=self.shares(1050, 1050))
        self.assertNotEqual(self.lines(), [])

    def test_deleted_expense_and_unconfirmed_send(self):
        saved = self.spliit.wydatki.pop(self.eid)
        self.assertEqual(self.lines(), ["Wydatek usunięty w Spliit."])
        self.spliit.wydatki[self.eid] = saved
        with self.db:
            self.db.execute("UPDATE wyslane SET stan = 'nowy'")
        self.assertEqual(self.lines(), ["Wydatek jest w Spliit, a strona nie ma potwierdzenia wysyłki."])

    def test_receipt_no_longer_in_the_store(self):
        self.receipt("UPDATE paragony SET czy_paragon = 0 WHERE dokument = 590")
        self.assertEqual(self.lines(), ["Nie ma odczytanego paragonu #590."])

    def test_firefly_amount(self):
        self.receipt("UPDATE paragony SET firefly_tx = '77' WHERE dokument = 590")
        for splits, expected in (
                ([("14.00", "PLN")], []), ([("10.00", "PLN"), ("4.00", "PLN")], []), ([("3.30", "EUR")], []),
                ([("15.50", "PLN")], ["Do decyzji: w Firefly 15,50 zł, na paragonie 14,00 zł"])):
            answer = {"data": {"attributes": {"transactions": [
                {"amount": a, "currency_code": c, "tags": []} for a, c in splits]}}}

            def opener(req, timeout=None):
                if "/api/v1/" in req.full_url:
                    return t.Odpowiedz(json.dumps(answer).encode())
                return self.spliit(req, timeout)
            self.assertEqual(rc.main(opener), 0)
            self.assertEqual([x for d in p.load_reconciliation()["differences"] for x in d["lines"]], expected)

    def test_resolved_difference_does_not_come_back(self):  # HOM-1283
        self.receipt("UPDATE paragony SET firefly_tx = '77' WHERE dokument = 590")
        for choice in ("bank", "receipt"):
            with self.subTest(choice):
                bank = {"bank": 1600, "receipt": 1700}[choice]
                self.spliit.tx["77"] = {"amount": f"{bank / 100:.2f}", "currency_code": "PLN", "tags": [p.TAG],
                                        "transaction_journal_id": "9"}
                self.assertEqual([x for x in self.lines() if x.startswith("Do decyzji")],
                                 [f"Do decyzji: w Firefly {p.zl(bank)}, na paragonie 14,00 zł"])
                self.assertEqual(self.post({"amount": {"choice": choice, "bank": bank, "receipt": 1400}})[0], 200)
                self.assertEqual(self.lines(), [])

    def test_bank_amount_below_the_threshold_is_listed_until_sent(self):  # HOM-1283
        self.receipt("UPDATE paragony SET firefly_tx = '77' WHERE dokument = 590")
        self.spliit.tx["77"] = {"amount": "14.50", "currency_code": "PLN", "tags": [p.TAG], "transaction_journal_id": "9"}
        self.assertIn("Kwota: wysłane 14,00 zł, w Spliit 14,00 zł, do wysłania 14,50 zł", self.lines())
        self.assertEqual(self.post({})[0], 200)
        self.assertEqual(self.lines(), [])

    def test_amount_accepted_from_spliit_needs_no_bank_decision(self):  # HOM-1283
        self.receipt("UPDATE paragony SET firefly_tx = '77' WHERE dokument = 590")
        self.spliit.tx["77"] = {"amount": "14.00", "currency_code": "PLN", "tags": [p.TAG], "transaction_journal_id": "9"}
        self.change(amount=1600, paidFor=self.shares(800, 800))
        self.post({"decision": "accept", "seen": self.post({})[1]["state"]})
        self.spliit.tx["77"]["amount"] = "16.00"
        self.assertEqual(self.lines(), [])

    def test_firefly_transaction_deleted(self):
        self.receipt("UPDATE paragony SET firefly_tx = '77' WHERE dokument = 590")

        def opener(req, timeout=None):
            if "/api/v1/" in req.full_url:
                raise urllib.error.HTTPError(req.full_url, 404, "Not Found", {}, None)
            return self.spliit(req, timeout)
        self.assertEqual(rc.main(opener), 0)
        self.assertEqual(p.load_reconciliation()["differences"][0]["lines"], ["Transakcji z Firefly już nie ma."])

    def test_foreign_receipt_compares_the_original_amount(self):
        self.receipt("UPDATE paragony SET waluta = 'EUR', data = '2026-11-14' WHERE dokument = 590")
        self.post({"decision": "overwrite", "seen": p.amount_state(self.spliit.wydatki[self.eid])})
        self.assertEqual(self.spliit.wydatki[self.eid]["originalAmount"], 1400)
        self.assertEqual(self.lines(), [])
        self.receipt("UPDATE paragony SET suma_gr = 1600 WHERE dokument = 590")
        self.assertEqual(self.lines(), ["Kwota w EUR: w Spliit 14,00 EUR, do wysłania 16,00 EUR"])

    def test_a3_the_job_only_reads(self):
        self.receipt("UPDATE paragony SET firefly_tx = '77' WHERE dokument = 590")
        self.spliit.tx["77"] = {"amount": "15.00", "currency_code": "PLN", "tags": []}
        self.change(amount=2000)
        before = json.dumps(self.spliit.wydatki), list(self.db.iterdump())
        self.assertEqual(len(self.lines()) > 1, True)
        self.assertEqual({r.get_method() for r in self.requests}, {"GET"})
        self.assertTrue(any("/api/v1/" in r.full_url for r in self.requests))
        self.assertEqual((json.dumps(self.spliit.wydatki), list(self.db.iterdump())), before)

    def test_a3_a_write_is_refused_before_it_leaves(self):
        guarded = rc.read_only(self.opener)
        for call in (lambda: p.trpc("groups.expenses.update", {}, mutacja=True, opener=guarded),
                     lambda: p.firefly("transactions/77", "PUT", {}, opener=guarded)):
            self.assertRaises(rc.WriteRefused, call)
        self.assertEqual(self.requests, [])

    def test_failed_run_keeps_the_old_file(self):
        before = self.run_job()

        def down(req, timeout=None):
            raise urllib.error.URLError("down")
        self.assertEqual(rc.main(down), 1)
        self.assertEqual(p.load_reconciliation(), before)


class Page(t.Baza):
    def page(self):
        return p.strona_listy(self.db, self.dbp, "x")

    def write(self, age_h, differences=()):
        rc.write_result({"checked": 1, "differences": list(differences)})
        path = os.path.join(p.STAN, "reconciliation.json")
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        data["ts"] = time.time() - age_h * 3600
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f)

    def test_a2_file_older_than_36_h_or_missing(self):
        self.assertIn("brak świeżego uzgodnienia", self.page())
        self.write(37)
        self.assertIn("brak świeżego uzgodnienia", self.page())
        self.write(35)
        self.assertNotIn("brak świeżego uzgodnienia", self.page())
        self.assertIn("bez różnic", self.page())

    def test_report_section(self):   # HOM-2144: the offer `uzgodnienie`, read by the daily report
        folder = os.path.join(p.STAN, "raport")
        p.write_section(p.load_reconciliation())   # server start before the first run: only the folder
        self.assertEqual(os.listdir(folder), [])
        rc.write_result({"checked": 1, "differences": []})
        r = p.load_reconciliation()
        with open(os.path.join(folder, "uzgodnienie.json"), encoding="utf-8") as f:
            self.assertEqual(json.load(f), {"schema": 1, "ts": r["ts"], "max_age": 36 * 3600, "footer": r["report"],
                                            "stale": "🔁 Paragony: brak świeżego uzgodnienia"})

    def test_differences_are_linked_and_escaped(self):
        self.write(1, [{"receipt": 590, "shop": "<b>", "date": "16.11.2026", "lines": ["Kwota: 1", "Płaci: <i>"]}])
        self.assertIn(f"<a href='{p.PREFIX}/590'>&lt;b&gt; 16.11.2026</a>: Kwota: 1; Płaci: &lt;i&gt;", self.page())

    def test_due_once_after_six(self):
        day = datetime.datetime(2026, 12, 29)
        self.assertTrue(p.reconciliation_due(day))                      # no file yet
        with open(os.path.join(p.STAN, "reconciliation.json"), "w") as f:
            json.dump({"ts": day.replace(hour=6, minute=5).timestamp()}, f)
        self.assertFalse(p.reconciliation_due(day.replace(hour=23)))
        self.assertFalse(p.reconciliation_due(day + datetime.timedelta(days=1, hours=5)))
        self.assertTrue(p.reconciliation_due(day + datetime.timedelta(days=1, hours=6)))


if __name__ == "__main__":
    unittest.main()
