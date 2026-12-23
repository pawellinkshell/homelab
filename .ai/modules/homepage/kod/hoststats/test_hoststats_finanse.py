#!/usr/bin/env python3
"""Tests for the finance state in hoststats: menu level and „Do zrobienia dla mnie” from the rows the
firefly module publishes (HOM-1993), bank logos, Polish local time.
Run: python3 .ai/modules/homepage/kod/hoststats/test_hoststats_finanse.py"""
import datetime
import os
import tempfile
import unittest

import laduj  # świeże moduły hoststats w każdym teście (HOM-448)

NOW = datetime.datetime(2026, 11, 20, 12, 0).timestamp()
LINK = "http://ledger.example"
ROWS = {"Banki": "2 pobranych, 0 z błędem", "Zgody banków": "najbliższa wygasa 01.02.2027 (Bank Testowy)",
        "Salda": "zgodne z bankami", "Kredyty": "2 aktywne, 0 zaległych rat", "Umowy": "brak 1 z 2",
        "Spliit": "do rozliczenia"}


class Finance(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.h = laduj.hoststats({"HOSTSTATS_DB": os.path.join(self.tmp.name, "x.db")})

    def publish(self, changed=None, status="ok", copy_age=30):
        rows = [] if status in ("error", "missing") else [[k, v] for k, v in {**ROWS, **(changed or {})}.items()]
        self.h.STAN.update(ts=NOW - copy_age, modules=[
            {"title": "Finanse", "status": status, "age": 300, "reason": "brak pliku", "link": LINK, "rows": rows}])

    def test_level(self):
        for changed, want in (({}, 0), ({"Banki": "⚠️ 1 pobranych, 1 z błędem: Bank"}, 1),
                              ({"Zgody banków": "❌ wygasła: Bank"}, 2), ({"Spliit": "❌ brak danych"}, 2)):
            self.publish(changed)
            self.assertEqual(self.h.fin_level(NOW), want, changed)

    def test_level_is_never_green_without_fresh_rows(self):
        self.assertGreater(self.h.fin_level(NOW), 0)      # nothing read from CT 101 yet
        for kw in ({"status": "stale"}, {"status": "error"}, {"status": "missing"}, {"copy_age": 601}):
            self.publish(**kw)
            self.assertGreater(self.h.fin_level(NOW), 0, kw)
            self.assertEqual(self.h.dla_consents(NOW), ("⚪ brak danych o bankach", [], 0), kw)

    def test_nothing_to_do(self):
        self.publish()
        self.assertEqual(self.h.dla_consents(NOW), (None, [], 0))

    def test_warnings_become_tasks(self):
        self.publish({"Zgody banków": "⚠️ wygasa 26.11.2026: Bank", "Kredyty": "⚠️ 2 aktywne, 1 zaległych rat"})
        self.assertEqual(self.h.dla_consents(NOW), (None, [
            {"nazwa": "Zgody banków", "stan": "⚠️ wygasa 26.11.2026: Bank", "link": self.h.IMPORTER_URL}], 0))
        self.publish({"Zgody banków": "❌ wygasła: Bank", "Salda": "⚠️ do sprawdzenia: Bank",
                      "Kopie historii": "⚠️ 2 do sprawdzenia"})
        _, rows, lvl = self.h.dla_consents(NOW)
        self.assertEqual([(r["nazwa"], r["link"]) for r in rows],
                         [("Zgody banków", self.h.IMPORTER_URL), ("Salda", LINK), ("Kopie historii", LINK)])
        self.assertEqual(lvl, 1)

    def test_no_ledger_token_or_amount_routes(self):
        """A2: hoststats no longer asks the ledger, and the old amount endpoints are gone."""
        for name in ("FIREFLY_TOKEN", "FIREFLY_URL", "fin_balances", "fin_banks", "spliit_render"):
            self.assertFalse(hasattr(self.h, name), name)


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


class LocalTime(unittest.TestCase):
    """HOM-627: CT 109 is UTC; hoststats must still print Polish local time."""

    def run_without_tz(self, code):
        import subprocess
        import sys
        env = {k: v for k, v in os.environ.items() if k != "TZ"}
        return subprocess.run([sys.executable, "-c", code], cwd=os.path.dirname(os.path.abspath(__file__)),
                              env=env, capture_output=True, text=True, check=True).stdout.strip()

    def test_default_is_polish_time_winter_and_summer(self):
        out = self.run_without_tz("import time, hoststats; f = lambda t: time.strftime('%d.%m %H:%M %Z', "
                                  "time.localtime(t)); print(f(1764045000), '|', f(1782000000))")
        self.assertEqual(out, "25.11 05:30 CET | 21.06 02:00 CEST")

    def test_explicit_tz_wins(self):
        out = self.run_without_tz("import os; os.environ['TZ'] = 'UTC'; import time, hoststats; "
                                  "print(time.strftime('%H:%M', time.localtime(1764045000)))")
        self.assertEqual(out, "04:30")


if __name__ == "__main__":
    unittest.main()
