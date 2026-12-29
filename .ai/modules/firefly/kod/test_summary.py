#!/usr/bin/env python3
"""Unit tests for summary.py (HOM-1993): python3 .ai/modules/firefly/kod/test_summary.py"""
import copy
import datetime
import json
import os
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import summary as s  # noqa: E402

NOW = datetime.datetime(2026, 12, 23, 12, 0).timestamp()
BANKS = {"ts": NOW - 3600, "banki": {
    "a": {"nazwa": "Bank Testowy", "wynik": "ok", "nowe": 1, "zgoda_do": "2027-02-01"},
    "b": {"nazwa": "PróbnyBank", "wynik": "ok", "nowe": 2, "zgoda_do": "2027-03-01"}},
    "konta": {"a": [{"konto": "SEKRET konto 9876", "koncowka": "9876"}]},
    "salda": {"a": {"zgodne": 1, "rozne": []}, "b": {"zgodne": 1, "rozne": []}}}
LOANS = {"ts": NOW - 60, "blad": None, "kredyty": [
    {"nazwa": "SEKRET kredyt", "numer": "9876543", "zostalo": 4321.09, "rata": 98.76, "umowa": [{"id": 1}],
     "harmonogram": [{"termin": "2026-12-05", "kwota": 98.76, "status": "oplacona"},
                     {"termin": "2027-01-05", "kwota": 98.76, "status": "nastepna"}]},
    {"nazwa": "SEKRET drugi", "zostalo": 1.5, "umowa": [], "harmonogram": []}]}
SPLIIT = {"ts": NOW - 60, "ok": True, "grupy": [
    {"nazwa": "SEKRET grupa", "wydatki": 12, "suma": 432109, "ja": {"imie": "SEKRET osoba", "saldo": 9876},
     "splaty": []}]}


class SummaryTest(unittest.TestCase):
    def setUp(self):
        self.banks, self.loans, self.spliit = (copy.deepcopy(x) for x in (BANKS, LOANS, SPLIIT))
        for name in ("STATE_DIR", "PUB_DIR"):
            tmp = tempfile.TemporaryDirectory()
            self.addCleanup(tmp.cleanup)
            patch = mock.patch.object(s, name, tmp.name)
            patch.start()
            self.addCleanup(patch.stop)
        os.mkdir(os.path.join(s.STATE_DIR, "paragony"))

    def save(self):
        for path, doc in (("eb-sync.json", self.banks), ("kredyty.json", self.loans),
                          ("paragony/spliit.json", self.spliit)):
            with open(os.path.join(s.STATE_DIR, path), "w", encoding="utf-8") as f:
                json.dump(doc, f)

    def rows(self):
        self.save()
        out = s.summary(NOW)
        self.assertNotIn("error", out)
        return dict(out["pairs"])

    def test_all_good(self):
        self.assertEqual(self.rows(), {
            "Banki": "2 pobranych, 0 z błędem", "Nowe transakcje": "3",
            "Zgody banków": "najbliższa wygasa 01.02.2027 (Bank Testowy)", "Salda": "zgodne z bankami",
            "Kredyty": "2 aktywne, 0 zaległych rat", "Następna rata": "05.01.2027", "Umowy": "brak 1 z 2",
            "Spliit": "rozliczone", "Wydatki": "12"})

    def test_only_allowed_fields_pass(self):
        """A1: amounts, accounts, names of loans, people and groups, and error texts stay inside."""
        self.banks["banki"]["b"].update(wynik="blad", blad="SEKRET błąd 4321,09")
        self.banks["salda"]["a"]["rozne"] = [{"konto": "SEKRET konto", "koncowka": "9876", "roznica": "4321.09"}]
        self.spliit["grupy"][0]["splaty"] = [{"od": "SEKRET osoba", "do": "SEKRET druga", "kwota": 9876}]
        for broken in (False, True):
            if broken:
                self.loans["blad"] = self.spliit["blad"] = "SEKRET 4321,09"
                self.spliit["ok"] = False
            self.save()
            text = json.dumps(s.summary(NOW), ensure_ascii=False)
            for secret in ("SEKRET", "9876", "4321", "98.76", "98,76", "zł", "PLN"):
                self.assertNotIn(secret, text)

    def test_unmasked_amount_fails(self):
        """A1: a row with an amount, an account or an unknown name is refused, and nothing else goes out."""
        for pair in (["Salda", "⚠️ do sprawdzenia: ING 12,50 zł"], ["Salda", "⚠️ do sprawdzenia: ING …1234"],
                     ["Następna rata", "05.01.2027 · 98,76 zł"], ["Wydatki", "1 234,50 zł"], ["Wydatki", "12.50"],
                     ["Razem", "12"]):
            with self.assertRaises(s.Forbidden):
                s.check([pair])
        self.save()
        with mock.patch.object(s, "loan_rows", lambda doc, now: [["Kredyty", "4 321,09 zł"]]):
            out = s.summary(NOW)
        self.assertEqual((out["pairs"], out["error"]), ([], "niedozwolona treść wiersza"))

    def test_bank_name_with_a_digit_is_replaced(self):
        self.banks["banki"]["a"]["nazwa"] = "Bank 4321,09 zł"
        self.assertEqual(self.rows()["Zgody banków"], "najbliższa wygasa 01.02.2027 (bank)")

    def test_warnings_name_the_bank(self):
        self.banks["banki"]["b"].update(wynik="blad", zgoda_do="2026-12-30")
        self.banks["salda"]["a"]["rozne"] = [{"roznica": "1.00"}]
        self.banks["duplikaty"] = {"niepewne": [["x"], ["y"]]}
        self.loans["kredyty"][0]["harmonogram"][1]["status"] = "zalegla"
        rows = self.rows()
        self.assertEqual(rows["Banki"], "⚠️ 1 pobranych, 1 z błędem: PróbnyBank")
        self.assertEqual(rows["Zgody banków"], "⚠️ wygasa 30.12.2026: PróbnyBank")
        self.assertEqual(rows["Salda"], "⚠️ do sprawdzenia: Bank Testowy")
        self.assertEqual(rows["Kopie historii"], "⚠️ 2 do sprawdzenia")
        self.assertEqual(rows["Kredyty"], "⚠️ 2 aktywne, 1 zaległych rat")
        self.assertEqual(rows["Następna rata"], "brak")

    def test_firefly_down_at_start(self):
        """HOM-2086: one clear row, also when the last run is old."""
        self.banks.update(blad="Firefly nie odpowiada", ts=1)
        self.assertEqual(self.rows()["Banki"], "❌ Firefly nie odpowiada")

    def test_expired_consent(self):
        self.banks["banki"]["a"]["zgoda_do"] = "2026-12-22"
        self.banks["banki"]["b"]["zgoda_wygasla"] = True
        self.assertEqual(self.rows()["Zgody banków"], "❌ wygasła: Bank Testowy, PróbnyBank")

    def test_many_banks_fit_the_reader_limit(self):
        self.banks["banki"] = {str(i): {"nazwa": "Bank" + chr(97 + i) * 12, "wynik": "blad"} for i in range(9)}
        value = self.rows()["Banki"]
        self.assertTrue(value.endswith(" i 5 inne"))
        self.assertLessEqual(len(value), 120)

    def test_each_source_is_judged_by_its_own_age(self):
        self.banks["ts"], self.loans["ts"], self.spliit["ts"] = NOW - 27 * 3600, NOW - 4 * 3600, NOW - 3600
        rows = self.rows()
        self.assertEqual(rows["Banki"], "❌ dane z 22.12.2026 09:00")
        self.assertEqual(rows["Kredyty"], "❌ dane z 23.12.2026 08:00")
        self.assertEqual(rows["Spliit"], "❌ dane z 23.12.2026 11:00")

    def test_missing_or_broken_source_does_not_hide_the_others(self):
        self.save()
        os.remove(os.path.join(s.STATE_DIR, "eb-sync.json"))
        self.loans["kredyty"] = "nie lista"
        with open(os.path.join(s.STATE_DIR, "kredyty.json"), "w", encoding="utf-8") as f:
            json.dump(self.loans, f)
        self.assertEqual(dict(s.summary(NOW)["pairs"]), {
            "Banki": "❌ brak danych", "Kredyty": "❌ błąd odczytu", "Spliit": "rozliczone", "Wydatki": "12"})

    def test_publish_replaces_the_file_and_logs_only_the_type(self):
        self.save()
        logs = []
        s.publish(logs.append, now=lambda: NOW)
        self.assertEqual(os.listdir(s.PUB_DIR), ["summary.json"])
        with mock.patch.object(s, "summary", side_effect=RuntimeError("SEKRET")):
            s.publish(logs.append)
        self.assertEqual(logs, ["summary.json: RuntimeError"])

    def test_sample_passes_the_gate(self):
        with open(os.path.join(HERE, "summary.sample.json"), encoding="utf-8") as f:
            self.assertTrue(s.check(json.load(f)["pairs"]))


if __name__ == "__main__":
    unittest.main()
