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

    def test_unused_extra_account_is_neutral(self):
        self.put("zyje.json", {"ts": self.now})
        for k in self.h.MAIL_ACCOUNTS:
            self.put(f"{k}.json", {"wynik": "ok", "wiadomosci": 1, "ostatni_sukces": self.now - 60})
        self.put("gmail3.json", {"wynik": "nieuzywane"})
        out = self.h.mail_render(self.now)
        self.assertTrue(out["gmail3"].startswith("— nieużywane"))
        self.assertTrue(out["stan"].startswith("✅"))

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

    def test_triage_line(self):
        t, now = self.h.triage_line, self.now
        self.assertEqual(t(None, now), "⚪ nie wdrożony (docs/poczta.md)")
        base = {"ts": now - 60, "co_ile": 600, "limit": 400, "blad": None,
                "dzis": {"do-zrobienia": 2, "szum": 40, "wlasna": 3}}
        self.assertIn("5 alerty kont", t({**base, "dzis": {"alert": 5}}, now))
        self.assertEqual(t(base, now), "🧪 tryb próbny · dziś: 2 do zrobienia, 40 szum")
        self.assertEqual(t({**base, "blad": "brak-klucza"}, now), "⚪ czeka na klucz Jev (docs/poczta.md)")
        self.assertTrue(t({**base, "blad": "limit-dzienny"}, now).startswith("⚠️ limit dzienny Jev (400)"))
        self.assertTrue(t({**base, "blad": "Jev: HTTP 503"}, now).startswith("❌ Jev: HTTP 503"))
        self.assertTrue(t({**base, "ts": now - 3 * 3600}, now).startswith("❌ usługa odsiew nie działa"))
        self.assertIn("raport tylko w pliku", t({**base, "raport": {"blad": "brak-webhooka"}}, now))
        self.assertTrue(t({**base, "raport": {"blad": "webhook: URLError"}}, now).startswith("⚠️"))
        self.assertIn("raport wysłany", t({**base, "raport": {"wyslany": True, "ts": now - 3600}}, now))
        self.assertEqual(t({**base, "dzis": {}}, now), "🧪 tryb próbny · dziś: brak nowej poczty")

    def test_render_has_triage_field(self):
        self.assertEqual(self.h.mail_render(self.now)["odsiew"], "⚪ nie wdrożony (docs/poczta.md)")


if __name__ == "__main__":
    unittest.main()
