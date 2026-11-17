#!/usr/bin/env python3
"""Tests for the family panel status line in hoststats (GET /api/dom, HOM-245).
Run: python3 deploy/homepage/hoststats/test_hoststats_dom.py"""
import importlib.util
import os
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))


def ep(name, *ok, group="Aplikacje"):
    return {"name": name, "group": group, "results": [{"success": x} for x in ok]}


class DomLine(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        with mock.patch.dict(os.environ, {"HOSTSTATS_DB": os.path.join(self.tmp.name, "x.db")}):
            spec = importlib.util.spec_from_file_location("hoststats", os.path.join(HERE, "hoststats.py"))
            self.h = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(self.h)

    def test_all_ok(self):
        out = self.h.dom_render([ep("Immich", False, True), ep("Jellyfin", True)])
        self.assertEqual(out, {"stan": "🟢 Wszystko działa"})

    def test_down_listed_by_family_name(self):
        out = self.h.dom_render([ep("Immich", True), ep("Jellyfin", True, False),
                                 ep("Home Assistant", False, group="Hosty")])
        self.assertEqual(out["stan"], "🔴 Nie działa: Dom, Filmy")

    def test_infra_probes_ignored(self):
        out = self.h.dom_render([ep("Immich", True), ep("ASUS PVE", False, group="Hosty"),
                                 ep("Bramka podglądu", False, group="Agenci"), ep("hoststats", False)])
        self.assertTrue(out["stan"].startswith("🟢"))

    def test_no_data(self):
        self.assertTrue(self.h.dom_render([])["stan"].startswith("⚪"))
        self.assertTrue(self.h.dom_render([ep("Immich")])["stan"].startswith("⚪"))
        self.assertTrue(self.h.dom_render({"error": "x"})["stan"].startswith("⚪"))

    def test_gatus_unreachable(self):
        with mock.patch.object(self.h, "_get", side_effect=OSError("refused")):
            self.assertTrue(self.h.dom_render()["stan"].startswith("⚪"))

    def test_names_match_gatus_config(self):
        cfg = open(os.path.join(HERE, "..", "gatus", "config.yaml"), encoding="utf-8").read()
        for name in self.h.DOM_APPS:
            self.assertIn(f"- name: {name}\n", cfg, name)


if __name__ == "__main__":
    unittest.main()
