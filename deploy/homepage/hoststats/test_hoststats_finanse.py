#!/usr/bin/env python3
"""Tests for the bank download tile in hoststats (GET /api/finanse, HOM-150).
Run: python3 deploy/homepage/hoststats/test_hoststats_finanse.py"""
import datetime
import json
import os
import tempfile
import unittest
from unittest import mock

import laduj  # świeże moduły hoststats w każdym teście (HOM-448)

HERE = os.path.dirname(os.path.abspath(__file__))
NOW = datetime.datetime(2026, 11, 20, 12, 0).timestamp()
RUN = datetime.datetime(2026, 11, 20, 5, 30).timestamp()


def entry(name="ING", **kw):
    d = {"nazwa": name, "wynik": "ok", "nowe": 0, "zgoda_do": "2027-02-08", "ts": RUN, "ostatni_sukces": RUN}
    d.update(kw)
    return d


class FinanceTile(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.h = laduj.hoststats({"HOSTSTATS_FINANSE": self.tmp.name, "HOSTSTATS_DB": os.path.join(self.tmp.name, "x.db")})

    def render(self, banks=None, ts=RUN, now=NOW):
        if banks is not None:
            with open(os.path.join(self.tmp.name, "eb-sync.json"), "w") as f:
                json.dump({"ts": ts, "banki": banks}, f)
        return self.h.fin_render(now)

    def test_not_deployed(self):
        self.assertTrue(self.render()["stan"].startswith("⚪"))

    def test_all_ok(self):
        out = self.render({"ing": entry(nowe=3), "revolut": entry("Revolut", nowe=1)})
        self.assertTrue(out["stan"].startswith("✅ pobrane"))
        self.assertEqual(out["banki"], "ING: ✅ 3 nowe · Revolut: ✅ 1 nowa")
        self.assertEqual(out["zgody"], "najbliższa wygasa 08.02.2027")

    def test_failed_bank(self):
        out = self.render({"ing": entry(), "paypal": entry("PayPal", wynik="blad", blad="importer HTTP 500")})
        self.assertTrue(out["stan"].startswith("❌ 1 bank z błędem"))
        self.assertIn("PayPal: ❌ importer HTTP 500 · ostatnio OK", out["banki"])

    def test_stale_run(self):
        out = self.render({"ing": entry()}, now=NOW + 2 * 86400)
        self.assertTrue(out["stan"].startswith("❌ pobieranie nie działa"))

    def test_consent_ending_soon(self):
        out = self.render({"ing": entry(zgoda_do="2026-11-30")})
        self.assertTrue(out["stan"].startswith("⚠️"))
        self.assertIn("zgoda banku wygasa za 10 dni", out["banki"])

    def test_consent_expired_by_date_or_by_bank_answer(self):
        self.assertIn("zgoda banku wygasła", self.render({"ing": entry(zgoda_do="2026-11-19")})["banki"])
        out = self.render({"ing": entry(wynik="blad", blad="x", zgoda_wygasla=True)})
        self.assertIn("zgoda banku wygasła", out["banki"])
        self.assertTrue(out["stan"].startswith("❌"))

    def test_no_banks_and_unknown_consent_date(self):
        self.assertTrue(self.render({})["stan"].startswith("⚪"))
        self.assertEqual(self.render({"ing": entry(zgoda_do=None)})["zgody"], "—")


class SpliitTile(unittest.TestCase):
    """GET /api/spliit (HOM-541): rows per Spliit group from the paragony state file."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.h = laduj.hoststats({"HOSTSTATS_SPLIIT": self.tmp.name, "HOSTSTATS_DB": os.path.join(self.tmp.name, "x.db")})

    def render(self, stan=None, now=NOW):
        if stan is not None:
            with open(os.path.join(self.tmp.name, "spliit.json"), "w") as f:
                json.dump(stan, f)
        return [(r["nazwa"], r["stan"]) for r in self.h.spliit_render(now)["pozycje"]]

    def grupa(self, **kw):
        g = {"nazwa": "Mieszkanie", "waluta": "zł", "wydatki": 3, "suma": 188448,
             "ja": {"imie": "Jan", "udzial": 185196, "zaplacil": 188448, "saldo": 3252},
             "partnerka": {"imie": "Wika", "udzial": 3252, "zaplacil": 0, "saldo": -3252},
             "splaty": [{"od": "Wika", "do": "Jan", "kwota": 3252}]}
        g.update(kw)
        return g

    def test_no_file(self):
        self.assertTrue(self.render()[0][1].startswith("⚪"))

    def test_group_rows(self):
        rows = self.render({"ok": True, "ts": NOW - 60, "grupy": [self.grupa()]})
        self.assertEqual(rows, [
            ("Mieszkanie", "1 884,48 zł · 3 wydatki"),
            ("Jan", "udział 1 851,96 zł · zapłacone 1 884,48 zł"),
            ("Wika", "udział 32,52 zł · zapłacone 0,00 zł"),
            ("Saldo", "Wika → Jan 32,52 zł"),
        ])

    def test_settled_error_and_stale(self):
        rows = self.render({"ok": True, "ts": NOW - 3600, "grupy": [
            self.grupa(splaty=[], wydatki=1), {"nazwa": None, "blad": "Grupa Spliit z pliku sekretu nie istnieje."}]})
        self.assertTrue(rows[0][1].startswith("⚠️ dane z"))
        self.assertIn("1 wydatek", rows[1][1])
        self.assertEqual(rows[4], ("Saldo", "✅ rozliczone"))
        self.assertTrue(rows[5][1].startswith("❌ Grupa Spliit"))

    def test_reader_error(self):
        rows = self.render({"ok": False, "ts": NOW, "blad": "Blad: Brak pliku", "grupy": []})
        self.assertEqual(rows, [("Spliit", "❌ Blad: Brak pliku")])


if __name__ == "__main__":
    unittest.main()
