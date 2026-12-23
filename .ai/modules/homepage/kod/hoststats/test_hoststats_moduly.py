#!/usr/bin/env python3
"""Tests for the tile with the state modules publish (GET /api/moduly, HOM-1992).
Run: python3 .ai/modules/homepage/kod/hoststats/test_hoststats_moduly.py"""
import os
import tempfile
import unittest
from unittest import mock

import laduj

NOW = 1_800_000_000


def module(title, status, age=3600, reason="", link="", rows=()):
    return {"title": title, "status": status, "age": age, "reason": reason, "link": link,
            "rows": [list(r) for r in rows]}


class ModulesTile(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.h = laduj.hoststats({"HOSTSTATS_DB": os.path.join(tmp.name, "x.db"),
                                  "HOSTSTATS_STAN_KOPIA": tmp.name})

    def render(self, modules, copy_age=0):
        with mock.patch.dict(self.h.STAN, {"ts": NOW - copy_age, "modules": modules}):
            return self.h.modules_render(NOW)["pozycje"]

    def test_every_status(self):
        got = self.render([
            module("Alfa", "ok", link="/alfa", rows=[("a", "1")]),
            module("Beta", "stale", age=2 * 86400, rows=[("b", "2")]),
            module("Gamma", "missing", age=None, reason="brak pliku"),
            module("Delta", "error", age=9 * 86400, reason="dane za stare"),
            module("Epsilon", "stale", age=None, rows=[("e", "3")])])
        self.assertEqual(got, [
            {"nazwa": "Alfa", "stan": "✅ dane sprzed 1 h 0 min", "link": "/alfa"},
            {"nazwa": "Alfa · a", "stan": "1"},
            {"nazwa": "Beta", "stan": "⚠️ dane sprzed 2 d 0 h"},
            {"nazwa": "⏳ Beta · b", "stan": "2"},
            {"nazwa": "Gamma", "stan": "❌ brak pliku"},
            {"nazwa": "Delta", "stan": "❌ dane za stare · dane sprzed 9 d 0 h"},
            {"nazwa": "Epsilon", "stan": "⚠️ wiek danych nieznany"},
            {"nazwa": "⏳ Epsilon · e", "stan": "3"}])

    def test_old_copy_is_never_ok(self):
        self.assertIn("✅", self.render([module("Alfa", "ok")], copy_age=600)[0]["stan"])
        got = self.render([module("Alfa", "ok", rows=[("a", "1")])], copy_age=601)
        self.assertTrue(got[0]["stan"].startswith("❌"), got)
        self.assertNotIn("✅", str(got))
        self.assertTrue(got[2]["nazwa"].startswith("⏳ "), got)

    def test_no_data(self):
        for modules in (None, []):          # None: metryki-stan from before HOM-1992
            self.assertTrue(self.render(modules)[0]["stan"].startswith("⚪"))
        self.assertTrue(self.h.modules_render(NOW)["pozycje"][0]["stan"].startswith("⚪"))

    def test_module_line(self):
        """The line of one module in /api/summary; without fresh data it is never green (HOM-1995)."""
        def line(modules, age=0):
            with mock.patch.dict(self.h.STAN, {"ts": NOW - age, "modules": modules}):
                return self.h.module_line("Alfa", NOW)
        self.assertEqual(line([module("Beta", "ok"), module("Alfa", "ok")]), "✅ dane sprzed 1 h 0 min")
        self.assertTrue(line([module("Alfa", "ok")], age=601).startswith("⚠️"))
        for modules in (None, [], [module("Beta", "ok", rows=[("Alfa", "✅")])]):
            self.assertTrue(line(modules).startswith("⚠️"), modules)

    def test_collector_keeps_the_modules(self):
        bundle = {"czas": 1, "pliki": {}, "modules": [module("Alfa", "ok")]}
        with mock.patch.object(self.h.wspolne, "_get", return_value=bundle), \
             mock.patch.object(self.h.wspolne.time, "sleep", side_effect=KeyboardInterrupt), \
             self.assertRaises(KeyboardInterrupt):
            self.h.stan_collector()
        self.assertEqual(self.h.STAN["modules"], bundle["modules"])


if __name__ == "__main__":
    unittest.main()
