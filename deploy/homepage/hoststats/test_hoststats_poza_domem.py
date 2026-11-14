#!/usr/bin/env python3
"""Tests for the offsite copy tile in hoststats (GET /api/poza-domem, HOM-251).
Run: python3 deploy/homepage/hoststats/test_hoststats_poza_domem.py"""
import datetime
import importlib.util
import json
import os
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
NOW = datetime.datetime(2026, 11, 20, 12, 0).timestamp()
RUN = datetime.datetime(2026, 11, 20, 5, 0).timestamp()


class OffsiteTile(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        with mock.patch.dict(os.environ, {"HOSTSTATS_ZRZUTY": self.tmp.name,
                                          "HOSTSTATS_DB": os.path.join(self.tmp.name, "x.db")}):
            spec = importlib.util.spec_from_file_location("hoststats", os.path.join(HERE, "hoststats.py"))
            self.h = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(self.h)

    def render(self, state=None, tools=None):
        for name, data in (("poza-domem.json", state), ("poza-domem-narzedzia.json", tools)):
            if data is not None:
                with open(os.path.join(self.tmp.name, name), "w") as f:
                    json.dump(data, f)
        return self.h.offsite_render(NOW)

    def test_not_deployed(self):
        out = self.render()
        self.assertTrue(out["stan"].startswith("⚪"), out)

    def test_waiting_for_owner(self):
        out = self.render({"wynik": "brak-konfiguracji", "opis": "brak /etc/kopia-poza-domem/haslo",
                           "start": RUN, "ts": RUN},
                          {"restic": {"wersja": "0.19.1", "ok": True}, "rclone": {"wersja": "1.76.0", "ok": True}})
        self.assertTrue(out["stan"].startswith("⚠️ czeka na konfigurację"), out)
        self.assertEqual(out["narzedzia"], "restic 0.19.1 · rclone 1.76.0")

    def test_first_upload_progress(self):
        out = self.render({"wynik": "w-toku", "start": RUN, "ts": NOW, "limit_kib": 1500,
                           "postep": {"procent": 12.5, "bajty": 1, "bajty_razem": 700 * 2**30}})
        self.assertTrue(out["stan"].startswith("⏳ pierwsze wysyłanie"), out)
        self.assertIn("12,5% z 700,0 GiB", out["szczegoly"])
        self.assertIn("limit 12 Mb/s", out["szczegoly"])

    def test_ok(self):
        out = self.render({"wynik": "ok", "start": RUN, "ts": RUN + 1800, "ostatni_sukces": RUN + 1800,
                           "snapshot": "ab12cd34", "dodane_bajty": 300 * 2**20,
                           "przetworzone_bajty": 700 * 2**30, "limit_kib": 1500,
                           "przeglad": {"ts": RUN + 3600, "ok": True}})
        self.assertTrue(out["stan"].startswith("✅"), out)
        self.assertIn("snapshot ab12cd34", out["stan"])
        self.assertIn("dodane 300,0 MiB z 700,0 GiB", out["szczegoly"])
        self.assertIn("przegląd", out["szczegoly"])

    def test_stale(self):
        out = self.render({"wynik": "przerwane", "start": RUN - 86400, "ts": RUN - 3600,
                           "ostatni_sukces": RUN - 3 * 86400})
        self.assertTrue(out["stan"].startswith("❌ brak udanej kopii od"), out)

    def test_error_and_tool_failure(self):
        out = self.render({"wynik": "blad", "opis": "repozytorium niedostępne", "start": RUN, "ts": RUN},
                          {"restic": {"wersja": "0.19.1", "ok": False}, "rclone": {"wersja": "1.76.0", "ok": True}})
        self.assertTrue(out["stan"].startswith("❌ błąd"), out)
        self.assertIn("repozytorium niedostępne", out["szczegoly"])
        self.assertIn("restic 0.19.1 ❌", out["narzedzia"])


if __name__ == "__main__":
    unittest.main()
