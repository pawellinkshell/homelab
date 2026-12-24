#!/usr/bin/env python3
"""Tests for check_stara_nazwa.py (HOM-1620 A3, HOM-1644 A3, HOM-1664 A3)."""
import os
import subprocess
import sys
import unittest
from pathlib import Path

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import check_stara_nazwa as c  # noqa: E402

OLD = c.NAME
PREFIX = c.PREFIX


class Errors(unittest.TestCase):
    def test_clean_repo_passes(self):
        self.assertEqual(c.errors(["a.py"], []), [])

    def test_new_hit_fails(self):
        errs = c.errors(["docs/x.md"], ["docs/x.md"])
        self.assertEqual(len(errs), 1)
        self.assertIn("docs/x.md", errs[0])

    def test_file_name_fails(self):
        errs = c.errors(["scripts/test_bez_%sa.py" % OLD.capitalize()], [])
        self.assertEqual(len(errs), 1)
        self.assertIn("file name", errs[0])

    def test_no_file_is_kept(self):
        # HOM-1664: no exceptions, historical data and cost readers included
        hits = [".ai/platform/engine/jev/kod/data/sesje_stan.jsonl", ".ai/platform/engine/tokens/kod/task-cost",
                "knowledge/skills/analysis/x.md", ".claude/evals/wyniki/2026-11-29-a.json"]
        self.assertEqual(len(c.errors([], hits)), 4)
        self.assertFalse(hasattr(c, "KEEP") or hasattr(c, "KEEP_PREFIXES"))

    def test_env_prefix_fails(self):
        errs = c.errors([], [], ["scripts/x.py"])
        self.assertEqual(len(errs), 1)
        self.assertIn("scripts/x.py", errs[0])
        self.assertIn("prefix", errs[0])

    def test_prefix_is_flagged_in_grade_py(self):
        self.assertEqual(len(c.errors([], [], [".ai/platform/engine/agent-eval/kod/grade.py"])), 1)

    def test_prefix_is_case_sensitive_and_whole(self):
        self.assertEqual((PREFIX.upper(), PREFIX.endswith("_"), len(PREFIX)), (PREFIX, True, 4))

    def test_this_check_does_not_match_itself(self):
        for name in ("check_stara_nazwa.py", "test_check_stara_nazwa.py"):
            with open(os.path.join(HERE, name), encoding="utf-8") as f:
                text = f.read()
            self.assertNotIn(OLD, text.lower(), name)
            self.assertNotIn(PREFIX, text, name)


class Repo(unittest.TestCase):
    def test_repo_passes(self):
        root = next((p for p in Path(__file__).resolve().parents if (p / ".ai").is_dir()), Path(__file__).resolve().parents[2])
        r = subprocess.run([sys.executable, os.path.join(HERE, "check_stara_nazwa.py")], cwd=root,
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)


if __name__ == "__main__":
    unittest.main()
