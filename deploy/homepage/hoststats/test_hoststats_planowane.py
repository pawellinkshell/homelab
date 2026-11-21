#!/usr/bin/env python3
"""Tests for planned (intentionally stopped) CTs in the „Systemy” rows (HOM-425).
Run: python3 deploy/homepage/hoststats/test_hoststats_planowane.py"""
import importlib.util
import os
import tempfile
import time
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))


class Planned(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        with mock.patch.dict(os.environ, {"HOSTSTATS_DB": os.path.join(self.tmp.name, "x.db")}):
            spec = importlib.util.spec_from_file_location("hoststats", os.path.join(HERE, "hoststats.py"))
            self.h = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(self.h)
        self.report = {"ts": time.time(), "lxc": {"101": {"count": 0, "os": "Debian 13"}}}
        self.h.load_report = lambda host: self.report

    def test_planned_ct_is_not_a_failure(self):
        r = self.h.render_lxc_updates("106")
        self.assertIn("w przygotowaniu", r["stan"])
        self.assertIn("HOM-281", r["stan"])
        self.assertEqual(self.h.level(r["stan"]), 0)

    def test_other_stopped_ct_unchanged(self):
        self.assertTrue(self.h.render_lxc_updates("105")["stan"].startswith("⚪ kontener nie działa"))

    def test_planned_ct_with_data_shows_data(self):
        self.report["lxc"]["106"] = {"count": 0, "os": "Debian 13"}
        self.assertEqual(self.h.render_lxc_updates("106")["stan"], "✅ aktualny")


if __name__ == "__main__":
    unittest.main()
