#!/usr/bin/env python3
"""Tests for the agent activity tile in hoststats (GET /api/agenci, HOM-133).
Run: python3 deploy/homepage/hoststats/test_hoststats_agenci.py"""
import datetime
import importlib.util
import json
import os
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
NOW = datetime.datetime(2026, 11, 13, 12, 0).timestamp()
DAYS = [f"2026-11-{13 - i:02d}" for i in range(7)]


def lane1(**kw):
    return {"all": 0, "ok": 0, "failed": 0, "denied": 0, "shadow": 0, "checks": 0, **kw}


def lane2(**kw):
    return {"auto": 0, "stopped": 0, "jev": 0, "rule": 0, "off": 0, "shadow": 0, "ask": 0,
            "ask_would_stop": 0, **kw}


class AgentsTile(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        with mock.patch.dict(os.environ, {"HOSTSTATS_REPORTS": self.tmp.name,
                                          "HOSTSTATS_DB": os.path.join(self.tmp.name, "x.db")}):
            spec = importlib.util.spec_from_file_location("hoststats", os.path.join(HERE, "hoststats.py"))
            self.h = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(self.h)

    def report(self, agents, received=NOW - 600):
        with open(os.path.join(self.tmp.name, "pve.json"), "w") as f:
            json.dump({"host": "pve", "ts": received, "received": received, "agents": agents}, f)

    def test_no_report(self):
        out = self.h.agents_render(NOW)
        self.assertTrue(out["stan"].startswith("⚪"))
        self.assertEqual(out["pas1"], "—")

    def test_today_and_week(self):
        l1 = {d: lane1() for d in DAYS}
        l2 = {d: lane2() for d in DAYS}
        l1[DAYS[0]] = lane1(all=5, ok=3, denied=2)
        l1[DAYS[3]] = lane1(all=4, ok=4)
        l2[DAYS[0]] = lane2(auto=2, stopped=3, jev=1, rule=2, ask=1)
        l2[DAYS[1]] = lane2(stopped=1, jev=1)
        self.report({"days": DAYS, "lane1": l1, "lane2": l2})
        out = self.h.agents_render(NOW)
        self.assertTrue(out["stan"].startswith("✅"), out["stan"])
        self.assertEqual(out["pas1"], "5 operacji · ✅ 3 · ⛔ 2 odmowy")
        self.assertEqual(out["pas2"], "bez kliknięcia 2 · ⛔ zatrzymane 3 (Jev 1, reguła 2)")
        self.assertEqual(out["pas3"], "1 z kliknięciem")
        self.assertIn("pas 1: 9 (odmowy 2, błędy 0)", out["tydzien"])
        self.assertIn("4 zatrzymane (Jev 2)", out["tydzien"])

    def test_failure_or_would_stop_needs_review(self):
        self.report({"days": DAYS, "lane1": {DAYS[0]: lane1(all=1, failed=1)},
                     "lane2": {DAYS[0]: lane2(ask=2, ask_would_stop=1)}})
        out = self.h.agents_render(NOW)
        self.assertTrue(out["stan"].startswith("⚠️"), out["stan"])
        self.assertIn("❌ 1 błąd", out["pas1"])
        self.assertEqual(out["pas3"], "2 z kliknięciem · pas 2 zatrzymałby 1")

    def test_stale_report(self):
        self.report({"days": DAYS, "lane1": {}, "lane2": {}}, received=NOW - 4 * 3600)
        self.assertTrue(self.h.agents_render(NOW)["stan"].startswith("❌"))

    def test_missing_services(self):
        self.report({"days": DAYS, "lane1": None, "lane2": None})
        out = self.h.agents_render(NOW)
        for k in ("pas1", "pas2"):
            self.assertEqual(out[k], "brak zapisanych decyzji (log pusty albo usługa nie działa)")
        self.assertNotIn("nie zainstalowany", json.dumps(out, ensure_ascii=False))


if __name__ == "__main__":
    unittest.main()
