#!/usr/bin/env python3
"""Tests for the bank download tile in hoststats (GET /api/finanse, HOM-150).
Run: python3 deploy/homepage/hoststats/test_hoststats_finanse.py"""
import datetime
import importlib.util
import json
import os
import tempfile
import unittest
from unittest import mock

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
        with mock.patch.dict(os.environ, {"HOSTSTATS_FINANSE": self.tmp.name,
                                          "HOSTSTATS_DB": os.path.join(self.tmp.name, "x.db")}):
            spec = importlib.util.spec_from_file_location("hoststats", os.path.join(HERE, "hoststats.py"))
            self.h = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(self.h)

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


if __name__ == "__main__":
    unittest.main()
