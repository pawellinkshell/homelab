#!/usr/bin/env python3
"""Tests for the mail archive tile in hoststats (GET /api/poczta, HOM-123).
Run: python3 deploy/homepage/hoststats/test_hoststats_poczta.py"""
import importlib.util
import json
import os
import tempfile
import time
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))


class MailTile(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        with mock.patch.dict(os.environ, {"HOSTSTATS_POCZTA": self.tmp.name,
                                          "HOSTSTATS_DB": os.path.join(self.tmp.name, "x.db")}):
            spec = importlib.util.spec_from_file_location("hoststats", os.path.join(HERE, "hoststats.py"))
            self.h = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(self.h)
        self.now = time.time()

    def put(self, name, data):
        with open(os.path.join(self.tmp.name, name), "w") as f:
            json.dump(data, f)

    def test_all_ok(self):
        self.put("zyje.json", {"ts": self.now - 30})
        for k in self.h.MAIL_ACCOUNTS:
            self.put(f"{k}.json", {"wynik": "ok", "wiadomosci": 1234, "ostatni_sukces": self.now - 60})
        out = self.h.mail_render(self.now)
        self.assertTrue(out["stan"].startswith("✅"))
        self.assertTrue(out["gmail"].startswith("✅ 1 234 wiad."))

    def test_states(self):
        self.put("zyje.json", {"ts": self.now})
        self.put("wp.json", {"wynik": "blad", "blad": "Error: authentication failed",
                             "ostatni_sukces": self.now - 9000})
        self.put("gmail.json", {"wynik": "w-toku", "start": self.now - 600, "wiadomosci": 40})
        self.put("outlook.json", {"wynik": "brak-sekretu"})
        self.put("hotmail.json", {"wynik": "w-toku", "start": self.now - 3 * 3600,
                                  "ostatni_sukces": self.now - 4 * 3600, "wiadomosci": 5})
        out = self.h.mail_render(self.now)
        self.assertIn("❌ Error: authentication failed", out["wp"])
        self.assertTrue(out["gmail"].startswith("🔄 pierwsza synchronizacja"))
        self.assertTrue(out["outlook"].startswith("⚪"))
        self.assertTrue(out["hotmail"].startswith("⚠️ synchronizacja trwa"))
        self.assertEqual(out["stan"], "❌ 1 konto z błędem")

    def test_stale_success_warns(self):
        self.put("zyje.json", {"ts": self.now})
        for k in self.h.MAIL_ACCOUNTS:
            self.put(f"{k}.json", {"wynik": "ok", "wiadomosci": 1, "ostatni_sukces": self.now - 60})
        self.put("wp.json", {"wynik": "ok", "wiadomosci": 1, "ostatni_sukces": self.now - 3 * 3600})
        out = self.h.mail_render(self.now)
        self.assertTrue(out["wp"].startswith("⚠️"))
        self.assertEqual(out["stan"], "⚠️ wp: sprawdź")

    def test_dead_container(self):
        self.assertEqual(self.h.mail_render(self.now)["stan"], "❌ kontener poczta nie działa")
        self.put("zyje.json", {"ts": self.now - 3600})
        self.assertTrue(self.h.mail_render(self.now)["stan"].startswith("❌ kontener poczta nie działa (ostatnio"))


if __name__ == "__main__":
    unittest.main()
