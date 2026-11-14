#!/usr/bin/env python3
"""Tests for the health tile in hoststats (GET /api/zdrowie, HOM-278).
Run: python3 deploy/homepage/hoststats/test_hoststats_zdrowie.py"""
import datetime
import importlib.util
import json
import os
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
NOW = datetime.datetime(2026, 11, 20, 12, 0).timestamp()
RUN = datetime.datetime(2026, 11, 20, 6, 31).timestamp()


class HealthTile(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        with mock.patch.dict(os.environ, {"HOSTSTATS_ZDROWIE": self.tmp.name,
                                          "HOSTSTATS_DB": os.path.join(self.tmp.name, "x.db")}):
            spec = importlib.util.spec_from_file_location("hoststats", os.path.join(HERE, "hoststats.py"))
            self.h = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(self.h)

    def render(self, zrodla=None, wykresy=None):
        if zrodla is not None:
            with open(os.path.join(self.tmp.name, "stan.json"), "w") as f:
                json.dump({"ts": RUN, "zrodla": zrodla, "wykresy": wykresy or {}}, f)
        return self.h.health_render(NOW)

    def ok(self, ts=RUN):
        return {"ostatnia_proba": ts, "ostatni_sukces": ts, "blad": None, "nowe_pliki": 3}

    def test_not_deployed(self):
        self.assertTrue(self.render()["stan"].startswith("⚪"))

    def test_all_ok(self):
        out = self.render({"garmin": self.ok(), "withings": self.ok(), "tanita": self.ok()},
                          {"ts": RUN, "punkty": 10, "blad": None})
        self.assertTrue(out["stan"].startswith("✅"), out)
        self.assertEqual(out["zrodla"].count("✅"), 3)
        self.assertIn("Garmin: ✅", out["zrodla"])
        self.assertTrue(out["wykresy"].startswith("✅"))

    def test_waiting_for_owner_is_not_error(self):
        out = self.render({"garmin": self.ok(),
                           "withings": {"ostatnia_proba": RUN, "blad": "czeka na konfigurację: brak"}})
        self.assertTrue(out["stan"].startswith("⚪ 2"), out)       # withings + tanita missing entry
        self.assertIn("Withings: ⚪", out["zrodla"])

    def test_error_and_stale(self):
        old = RUN - 3 * 86400
        out = self.render({"garmin": dict(self.ok(old), blad="HTTPError: 401"), "withings": self.ok(old),
                           "tanita": self.ok()}, {"ts": RUN, "blad": "URLError: down"})
        self.assertTrue(out["stan"].startswith("❌ 2 źródła"), out)
        self.assertIn("Garmin: ❌ HTTPError: 401 · ostatnio OK", out["zrodla"])
        self.assertIn("Withings: ❌ brak udanego pobrania", out["zrodla"])
        self.assertTrue(out["wykresy"].startswith("❌"))


if __name__ == "__main__":
    unittest.main()
