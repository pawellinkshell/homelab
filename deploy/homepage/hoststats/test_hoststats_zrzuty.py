#!/usr/bin/env python3
"""Tests for the database dump tile in hoststats (GET /api/zrzuty, HOM-250).
Run: python3 deploy/homepage/hoststats/test_hoststats_zrzuty.py"""
import datetime
import importlib.util
import json
import os
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
NOW = datetime.datetime(2026, 11, 20, 12, 0).timestamp()
RUN = datetime.datetime(2026, 11, 20, 2, 1).timestamp()


class DumpsTile(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        with mock.patch.dict(os.environ, {"HOSTSTATS_ZRZUTY": self.tmp.name,
                                          "HOSTSTATS_DB": os.path.join(self.tmp.name, "x.db")}):
            spec = importlib.util.spec_from_file_location("hoststats", os.path.join(HERE, "hoststats.py"))
            self.h = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(self.h)

    def render(self, items=None, ts=RUN, wynik="ok"):
        if items is not None:
            with open(os.path.join(self.tmp.name, "stan.json"), "w") as f:
                json.dump({"ts": ts, "wynik": wynik, "pozycje": items}, f)
        return self.h.dumps_render(NOW)

    def ok(self, b):
        return {"ok": True, "bajty": b, "plik": "x", "opis": "y"}

    def test_not_deployed(self):
        self.assertTrue(self.render()["stan"].startswith("⚪"))

    def test_all_ok(self):
        out = self.render({"spliit": self.ok(2**20), "firefly": self.ok(3 * 2**20),
                           "vaultwarden": self.ok(2**19)})
        self.assertTrue(out["stan"].startswith("✅ 3 zrzuty"), out)
        self.assertEqual(out["pozycje"], "Sejf: ✅ 0,5 MiB · Firefly: ✅ 3,0 MiB · Spliit: ✅ 1,0 MiB")

    def test_failed_item(self):
        out = self.render({"vaultwarden": {"ok": False, "blad": "kopia starsza niż 3 h"},
                           "firefly": self.ok(1)}, wynik="blad")
        self.assertTrue(out["stan"].startswith("❌ 1 z 2 z błędem"), out)
        self.assertIn("Sejf: ❌ kopia starsza", out["pozycje"])

    def test_stale(self):
        out = self.render({"firefly": self.ok(1)}, ts=RUN - 2 * 86400)
        self.assertTrue(out["stan"].startswith("❌ brak zrzutów od"), out)


if __name__ == "__main__":
    unittest.main()
