#!/usr/bin/env python3
"""Tests for .ai/modules/homepage/kod/audyt-budowa/vzdump.py (HOM-468): comparison only, no PVE API."""
import copy
import json
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import vzdump  # noqa: E402

WZOR = json.loads((HERE / "vzdump.json").read_text())["zadania"]


def host(**zmiany):
    j = copy.deepcopy(WZOR[0])
    j.update({"id": "backup-x", "next-run": 1795309200})
    j.update(zmiany)
    return j


class Porownaj(unittest.TestCase):
    def test_same_ignores_volatile_fields(self):
        self.assertEqual(vzdump.porownaj(WZOR, [host()]), [])

    def test_retention_change(self):
        r = vzdump.porownaj(WZOR, [host(**{"prune-backups": {"keep-daily": "7"}})])
        self.assertEqual(len(r), 1)
        self.assertIn("prune-backups", r[0])

    def test_disabled_and_extra_field(self):
        r = vzdump.porownaj(WZOR, [host(enabled=0, compress="zstd")])
        self.assertEqual(sorted(x.split(": ")[1].split()[0] for x in r), ["compress", "enabled"])

    def test_moved_schedule_is_missing_plus_extra(self):
        r = vzdump.porownaj(WZOR, [host(schedule="03:00")])
        self.assertTrue(any(x.startswith("brak na hoście") for x in r))
        self.assertTrue(any(x.startswith("nie ma w repo") for x in r))

    def test_other_job_types_ignored(self):
        self.assertEqual(vzdump.porownaj(WZOR, [host(), {"type": "other", "schedule": "x"}]), [])


class Cli(unittest.TestCase):
    def run_plik(self, dane):
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as f:
            json.dump(dane, f)
        return vzdump.main(["--plik", f.name])

    def test_exit_codes(self):
        self.assertEqual(self.run_plik({"data": [host()]}), 0)
        self.assertEqual(self.run_plik([host(storage="local")]), 1)
        self.assertEqual(self.run_plik({"brak": 1}), 3)
        self.assertEqual(self.run_plik(["x"]), 3)


if __name__ == "__main__":
    unittest.main()
