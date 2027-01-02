#!/usr/bin/env python3
"""Tests of strona-okf (HOM-2169). Run: python3 .ai/modules/wiedza/kod/budowa/test_strona_okf.py"""
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[4]
# The remote command runs here, on a local folder.
SSH = '#!/bin/sh\necho x >> "$LOG"\nshift 3\nexec sh -c "$*"\n'


class StronaOkf(unittest.TestCase):
    """A3: the job of this module builds the page with the builder bound in the wiring."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        (self.dir / "ssh").write_text(SSH)
        (self.dir / "ssh").chmod(0o755)
        (self.dir / "out").mkdir()
        self.repo = self.dir / "repo"
        files = subprocess.run(["git", "-C", str(ROOT), "ls-files", "-z", "-c", "-o", "--exclude-standard", ".ai"],
                               capture_output=True, text=True, check=True).stdout.split("\0")
        for name in filter(None, files):
            if (ROOT / name).is_file():
                (self.repo / name).parent.mkdir(parents=True, exist_ok=True)
                (self.repo / name).write_bytes((ROOT / name).read_bytes())
        for args in (["init", "-q"], ["add", "-A", "-f"], ["commit", "-qm", "x"]):
            subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", "-c", "commit.gpgsign=false", "-C",
                            str(self.repo), *args], check=True)

    def run_job(self, *args):
        return subprocess.run(["bash", str(HERE / "strona-okf"), *args], cwd=self.repo, capture_output=True, text=True,
                              env={**os.environ, "HOME": str(self.dir), "WIEDZA_STAN": str(self.dir / "state"),
                                   "LOG": str(self.dir / "log"), "WIEDZA_KATALOG": str(self.dir / "out"),
                                   "PATH": f"{self.dir}:{os.environ['PATH']}"})

    def test_builds_copies_and_then_waits_for_a_new_commit(self):
        sent = lambda: (self.dir / "log").read_text().count("x")  # noqa: E731
        r = self.run_job()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("strona-okf:", r.stdout)
        self.assertIn("<html", (self.dir / "out/index.html").read_text(encoding="utf-8"))
        self.assertTrue((self.dir / "out/zdrowie").read_text().startswith("ok "))
        self.assertEqual(sorted(p.name for p in (self.dir / "out").iterdir()), ["index.html", "zdrowie"])
        self.assertEqual(self.run_job().stdout, "")
        self.assertEqual(sent(), 1)
        self.assertEqual(self.run_job("--force").returncode, 0)
        self.assertEqual(sent(), 2)


if __name__ == "__main__":
    unittest.main()
