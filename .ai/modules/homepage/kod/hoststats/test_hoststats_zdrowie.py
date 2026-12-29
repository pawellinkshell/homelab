#!/usr/bin/env python3
"""Tests for the Zdrowie menu badge from the published module state (HOM-2122; before: GET /api/zdrowie).
Run: python3 .ai/modules/homepage/kod/hoststats/test_hoststats_zdrowie.py"""
import os
import tempfile
import unittest
from unittest import mock

import laduj  # świeże moduły hoststats w każdym teście (HOM-448)

NOW = 1_800_000_000
ROWS = [["Garmin", "OK 29.12 06:30"], ["Withings", "czeka na konfigurację"], ["Tanita", "OK 29.12 06:30"],
        ["Wykresy", "OK 29.12 06:30"]]


def health(status, reason="", rows=ROWS):
    return {"title": "Zdrowie", "status": status, "age": 3600, "reason": reason, "link": "",
            "rows": rows if status in ("ok", "stale") else []}


class HealthBadge(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.h = laduj.hoststats({"HOSTSTATS_DB": os.path.join(tmp.name, "x.db"), "HOSTSTATS_STAN_KOPIA": tmp.name})

    def badge(self, modules, copy_age=0):
        p = self.h.podsumowanie
        with mock.patch.dict(self.h.STAN, {"ts": NOW - copy_age, "modules": modules}):
            return self.h.level(p.module_line(p.HEALTH_MODULE, NOW))

    def test_fresh_with_a_source_waiting_is_green(self):
        self.assertEqual(self.badge([health("ok")]), 0)

    def test_bad_states_are_never_green(self):
        cases = {"error": ([health("error", "Garmin: ConnectionError")], 0),
                 "stale": ([health("stale")], 0),
                 "missing": ([health("missing", "brak pliku")], 0),
                 "no module": ([], 0),
                 "old copy": ([health("ok")], 3600)}
        for name, (modules, copy_age) in cases.items():
            with self.subTest(name):
                self.assertGreater(self.badge(modules, copy_age), 0)

    def test_old_endpoint_is_gone(self):
        self.assertFalse(hasattr(self.h.uslugi, "health_render"))


if __name__ == "__main__":
    unittest.main()
