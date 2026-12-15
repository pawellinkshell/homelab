#!/usr/bin/env python3
"""Tests for scripts/okf/jednostki.py: unmapped folders and stale rows fail (HOM-1658)."""
import json
import os
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import jednostki  # noqa: E402

ROW = {"unit": "platform/services/x", "stage": "HOM-1660", "owner_merge": False, "note": ""}


class Jednostki(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.root)
        for d in ("deploy/a", "scripts/b", "scripts/__pycache__"):
            os.makedirs(os.path.join(self.root, d))

    def write_map(self, data):
        os.makedirs(os.path.join(self.root, "scripts/okf"), exist_ok=True)
        with open(os.path.join(self.root, jednostki.MAP), "w", encoding="utf-8") as f:
            json.dump(data, f)

    def test_full_map_passes(self):
        self.write_map({"deploy": {"a": ROW}, "scripts": {"b": ROW, "okf": ROW}})
        self.assertEqual(jednostki.problems(self.root), [])

    def test_unmapped_folder_fails(self):
        self.write_map({"deploy": {}, "scripts": {"b": ROW, "okf": ROW}})
        self.assertEqual(len(jednostki.problems(self.root)), 1)
        self.assertIn("deploy/a: no row", jednostki.problems(self.root)[0])

    def test_row_without_folder_fails(self):
        self.write_map({"deploy": {"a": ROW, "gone": ROW}, "scripts": {"b": ROW, "okf": ROW}})
        self.assertEqual([p.split(":")[0] for p in jednostki.problems(self.root)], ["deploy/gone"])

    def test_row_needs_unit_and_stage(self):
        self.write_map({"deploy": {"a": {"unit": ""}}, "scripts": {"b": ROW, "okf": ROW}})
        self.assertIn("needs unit and stage", jednostki.problems(self.root)[0])

    def test_repo_map_is_complete(self):
        self.assertEqual(jednostki.problems(), [])


if __name__ == "__main__":
    unittest.main()
