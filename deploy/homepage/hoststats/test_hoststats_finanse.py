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


class BankTiles(FinanceTile):
    """GET /api/finanse/banki: one tile per bank file (HOM-537)."""

    def banks(self, banks=None, ts=RUN, now=NOW):
        self.render(banks, ts, now)
        return {b["id"]: b for b in self.h.fin_banks(now)["banki"]}

    def test_not_deployed_is_empty(self):
        self.assertEqual(self.h.fin_banks(NOW), {"banki": []})

    def test_new_bank_appears_by_itself(self):
        out = self.banks({"ing": entry(nowe=3), "pko": entry("PKO BP", nowe=1)})
        self.assertEqual(list(out), ["ing", "pko"])
        self.assertEqual(out["ing"]["nowe_txt"], "3 nowe transakcje")
        self.assertEqual(out["pko"]["nowe_txt"], "1 nowa transakcja")
        self.assertEqual((out["ing"]["stan"], out["ing"]["pobrano"]), ("✅", "20.11 05:30"))
        self.assertEqual(out["ing"]["zgoda"], "do 08.02.2027")

    def test_rate_limit_reason(self):
        out = self.banks({"ing": entry(wynik="blad", blad="bank ogranicza liczbę pobrań na dobę (429 Too Many Requests)")})
        self.assertEqual((out["ing"]["stan"], out["ing"]["powod"]), ("❌", "limit pobrań banku na dobę"))
        self.assertEqual(out["ing"]["ostatnio_ok"], "20.11 05:30")

    def test_long_error_is_shortened(self):
        out = self.banks({"ing": entry(wynik="blad", blad="x" * 100 + " | drugi")})
        self.assertEqual(len(out["ing"]["powod"]), 58)
        self.assertIn("drugi", out["ing"]["blad"])

    def test_consent_warning_and_expiry(self):
        out = self.banks({"ing": entry(zgoda_do="2026-11-30"), "pko": entry(zgoda_do="2026-11-19"),
                          "rev": entry(zgoda_wygasla=True)})
        self.assertEqual((out["ing"]["stan"], out["ing"]["zgoda_poziom"]), ("⚠️", 1))
        self.assertIn("za 10 dni", out["ing"]["zgoda"])
        self.assertEqual((out["pko"]["stan"], out["pko"]["zgoda_poziom"]), ("❌", 2))
        self.assertTrue(out["pko"]["zgoda"].startswith("❌ wygasła 19.11.2026"))
        self.assertEqual(out["rev"]["powod"], "wygasła zgoda banku — połącz ponownie")

    def test_stale_bank(self):
        out = self.banks({"ing": entry()}, now=NOW + 2 * 86400)
        self.assertEqual((out["ing"]["stan"], out["ing"]["powod"]), ("❌", "brak dziennego pobrania"))

    def test_accounts_for_the_enable_banking_tile(self):
        """HOM-538: Firefly account names, at most the last 4 digits."""
        with open(os.path.join(self.tmp.name, "eb-sync.json"), "w") as f:
            json.dump({"ts": RUN, "banki": {"ing": entry(), "pko": entry("PKO BP")},
                       "konta": {"ing": [{"konto": "ING Direct", "koncowka": "4444"},
                                         {"konto": "Stare 1234 5678 9012", "koncowka": ""},
                                         {"konto": "Konto …4444", "koncowka": "4444"},
                                         {"konto": "Karta 12 34 56", "koncowka": ""}]}}, f)
        out = {b["id"]: b for b in self.h.fin_banks(NOW)["banki"]}
        self.assertEqual(out["ing"]["konta"], ["ING Direct · …4444", "Stare …9012", "Konto …4444", "Karta 12 34 56"])
        self.assertEqual(out["pko"]["konta"], [])


class Logos(unittest.TestCase):
    """GET /logo/<id>.svg (HOM-536/537): local logos, one pattern, fallback for unknown banks."""

    def setUp(self):
        self.h = laduj.hoststats({})

    def test_every_logo_is_valid_svg_in_the_pattern(self):
        import xml.etree.ElementTree as ET
        for key in self.h.LOGO:
            svg = self.h.logo_svg(key)
            root = ET.fromstring(svg)
            self.assertEqual(root.get("viewBox"), "0 0 64 64", key)
            rect = root.find("{http://www.w3.org/2000/svg}rect")
            self.assertEqual((rect.get("width"), rect.get("rx")), ("64", "14"), key)
            self.assertNotIn("http", svg.replace("http://www.w3.org/2000/svg", ""), key)

    def test_unknown_bank_gets_generic_logo(self):
        self.assertEqual(self.h.logo_svg("mbank"), self.h.logo_svg("bank"))
        for key in ("ing", "paypal", "revolut", "velobank", "erste"):
            self.assertIn(key, self.h.LOGO)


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
