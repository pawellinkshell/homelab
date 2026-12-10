#!/usr/bin/env python3
"""Tests for the loan tiles in hoststats (GET /api/finanse/kredyty, HOM-540).
Run: python3 .ai/modules/homepage/kod/hoststats/test_hoststats_kredyty.py"""
import datetime
import json
import os
import tempfile
import unittest

import laduj  # świeże moduły hoststats w każdym teście (HOM-448)

NOW = datetime.datetime(2026, 11, 24, 12, 0).timestamp()
TS = datetime.datetime(2026, 11, 24, 11, 30).timestamp()
DOC = {"id": 31, "tytul": "Umowa", "link": "http://192.168.51.12:8000/documents/31/details"}


def loan(**kw):
    r = {"id": "2293", "bank": "ikano", "bank_nazwa": "Ikano", "nazwa": "raty IKEA", "numer": "umowa 51753416",
         "zostalo": 859.0, "rodzaj": "loan", "rata": 122.73, "rata_od": 122.62, "raty": 7, "koniec": "06.2027",
         "umowa": [], "link": "http://192.168.51.12:8100/transactions/show/6946"}
    r.update(kw)
    return r


class Loans(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.h = laduj.hoststats({"HOSTSTATS_FINANSE": self.tmp.name, "HOSTSTATS_DB": os.path.join(self.tmp.name, "x.db")})

    def put(self, rows, ts=TS, blad=None):
        with open(os.path.join(self.tmp.name, "kredyty.json"), "w") as f:
            json.dump({"ts": ts, "kredyty": rows, "blad": blad}, f)

    def test_not_deployed(self):
        out = self.h.fin_loans(NOW)
        self.assertEqual(out["kredyty"], [])
        self.assertTrue(out["stan"].startswith("⚪"))
        self.assertEqual(self.h.fin_loans_summary(NOW)["razem"], "—")

    def test_instalment_loan_without_contract(self):
        self.put([loan()])
        r = self.h.fin_loans(NOW)["kredyty"][0]
        self.assertEqual(r["zostalo"].replace("\xa0", " "), "859,00 zł")
        self.assertEqual(r["raty_txt"], "7 rat · ostatnia 06.2027")
        self.assertEqual(r["rata_txt"].replace("\xa0", " "), "122,73 zł")
        self.assertFalse(r["umowa"])
        self.assertTrue(r["umowa_txt"].startswith("⚠️"))
        self.assertTrue(self.h.fin_loans(NOW)["stan"].startswith("✅"))

    def test_mortgage_and_contract(self):
        self.put([loan(id="2317", bank="pko", nazwa="kredyt hipoteczny", zostalo=486866.36, rata=3600.0,
                       rata_od=3400.0, raty=None, koniec=None, rodzaj="mortgage", umowa=[DOC])])
        r = self.h.fin_loans(NOW)["kredyty"][0]
        self.assertEqual(r["zostalo"].replace("\xa0", " "), "486 866,36 zł")
        self.assertEqual(r["rata_txt"].replace("\xa0", " "), "3 400,00 zł–3 600,00 zł")
        self.assertEqual(r["raty_txt"], "bez daty końca w Firefly")
        self.assertTrue(r["umowa"])
        self.assertEqual(r["dokumenty"][0]["link"], DOC["link"])

    def test_bank_id_is_sanitised(self):
        self.put([loan(bank="../x<y>")])
        self.assertEqual(self.h.fin_loans(NOW)["kredyty"][0]["bank"], "xy")

    def test_stale_and_error(self):
        self.put([loan()], ts=NOW - 4 * 3600)
        self.assertTrue(self.h.fin_loans(NOW)["stan"].startswith("❌"))
        self.put([loan()], blad="URLError: down")
        self.assertTrue(self.h.fin_loans(NOW)["stan"].startswith("⚠️"))

    def test_summary(self):
        self.put([loan(), loan(id="2290", zostalo=5883.28, rata=127.9, umowa=[DOC])])
        s = self.h.fin_loans_summary(NOW)
        self.assertEqual(s["razem"].replace("\xa0", " "), "6 742,28 zł")
        self.assertEqual(s["aktywne"], "2 zobowiązania")
        self.assertEqual(s["miesiecznie"].replace("\xa0", " "), "ok. 250,63 zł")
        self.assertEqual(s["umowy"], "⚠️ brak 1 z 2")

    def test_schedule_statement_details(self):   # HOM-565
        tx = "http://192.168.51.12:8100/transactions/show/"
        self.put([loan(otwarcie="9283", kwota=2454.49, kwota_od="2025-09-15", z_konta="Erste",
                       wyciag={"id": 624, "data": "2026-10-02", "tytul": "Zestawienie operacji", "saldo": 981.73,
                               "saldo_na": "2026-09-30", "link": "http://192.168.51.12:8000/documents/624/details"},
                       harmonogram=[{"nr": 1, "termin": "2026-10-01", "kwota": 122.73, "status": "oplacona",
                                     "tx": [tx + "8"]},
                                    {"nr": 2, "termin": "2026-11-01", "kwota": 122.73, "status": "zalegla", "tx": []},
                                    {"nr": 3, "termin": "2026-12-01", "kwota": 122.73, "status": "nastepna", "tx": [],
                                     "kapital": 100.0, "odsetki": 22.73},
                                    {"nr": 4, "termin": "javascript:x", "kwota": 122.62, "status": "planowana",
                                     "tx": ["javascript:alert(1)"]}])])
        r = self.h.fin_loans(NOW)["kredyty"][0]
        h = r["harmonogram"]
        self.assertEqual([x["status"] for x in h], ["oplacona", "zalegla", "nastepna", "planowana"])
        self.assertEqual(h[0]["linki"], [tx + "8"])
        self.assertEqual(h[0]["termin"], "01.10.2026")
        self.assertEqual(h[3]["linki"], [])             # only http(s) links reach the page
        self.assertIn("kapitał", h[2]["opis"])
        self.assertTrue(r["zalegle"])
        self.assertIn("02.10.2026", r["wyciag_txt"])
        self.assertEqual(r["wyciag"]["link"], "http://192.168.51.12:8000/documents/624/details")
        labels = [x["etykieta"] for x in r["szczegoly"]]
        self.assertIn("Płacone z", labels)
        self.assertTrue(any("Ikano" in x["wartosc"] or "51753416" in x["wartosc"] for x in r["szczegoly"]))

    def test_long_numbers_masked(self):
        self.put([loan(id="9999", notatka="rachunek 92 1020 4900 0000 8196 3151 4330, rata 122,73",
                       wyciag={"id": 1, "data": "2026-10-02", "tytul": "Wyciąg 92102049000000819631514330",
                               "link": "http://x/documents/1/details"})])
        r = self.h.fin_loans(NOW)["kredyty"][0]
        self.assertEqual(r["wyciag"]["tytul"], "Wyciąg …4330")
        note = [x["wartosc"] for x in r["szczegoly"] if x["etykieta"] == "Notatka w Firefly"][0]
        self.assertEqual(note, "rachunek …4330, rata 122,73")

    def test_old_row_without_new_fields(self):
        self.put([loan()])
        r = self.h.fin_loans(NOW)["kredyty"][0]
        self.assertEqual(r["harmonogram"], [])
        self.assertFalse(r["zalegle"])

    def test_logos(self):
        for key, title in (("ikano", "Ikano Bank"), ("santander", "Santander"), ("bnp", "BNP Paribas")):
            self.assertIn(f"<title>{title}</title>", self.h.logo_svg(key))


if __name__ == "__main__":
    unittest.main()
