#!/usr/bin/env python3
"""Tests for check_stara_nazwa.py (HOM-1620 A3)."""
import os
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import check_stara_nazwa as c  # noqa: E402

OLD = c.NAME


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

    def test_kept_files_pass(self):
        hits = list(c.KEEP) + ["knowledge/skills/analysis/x.md",
                       ".claude/evals/wyniki/2026-11-29-a.json"]
        self.assertEqual(c.errors([], hits), [])

    def test_this_check_does_not_match_itself(self):
        for name in ("check_stara_nazwa.py", "test_check_stara_nazwa.py"):
            with open(os.path.join(HERE, name), encoding="utf-8") as f:
                self.assertNotIn(OLD, f.read().lower(), name)


class Repo(unittest.TestCase):
    def test_repo_passes(self):
        root = os.path.dirname(os.path.dirname(HERE))
        r = subprocess.run([sys.executable, os.path.join(HERE, "check_stara_nazwa.py")], cwd=root,
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)


if __name__ == "__main__":
    unittest.main()
