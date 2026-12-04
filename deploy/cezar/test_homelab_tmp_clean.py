#!/usr/bin/env python3
"""Tests of deploy/cezar/homelab-tmp-clean (HOM-848). Linux only (find -regextype, df --output).
Every test works in its own temp root, never in the host's /tmp itself.
Run: python3 deploy/cezar/test_homelab_tmp_clean.py"""
import os
import shutil
import subprocess
import tempfile
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(HERE, "homelab-tmp-clean")
DAY = 24 * 3600


class TmpClean(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.root, True)

    def make(self, name, age_s, is_dir=True):
        path = os.path.join(self.root, name)
        if is_dir:
            os.makedirs(os.path.join(path, "sub"))
            with open(os.path.join(path, "sub", "f"), "w") as f:
                f.write("x")
        else:
            with open(path, "w") as f:
                f.write("x")
        t = time.time() - age_s
        os.utime(path, (t, t))
        return path

    def run_script(self, limit="100"):
        env = dict(os.environ, HOMELAB_TMP_ROOT=self.root, HOMELAB_TMP_LIMIT=limit)
        return subprocess.run(["sh", SCRIPT], capture_output=True, text=True, env=env, timeout=60)

    def test_removes_only_old_temp_dirs_of_the_known_shapes(self):
        old_py = self.make("tmpab12_xyz", 2 * DAY)          # tempfile.mkdtemp()
        old_mk = self.make("tmp.AbCdEf1234", 2 * DAY)       # mktemp -d
        new_py = self.make("tmpnew_1234", 60)               # younger than a day
        other = self.make("hom-846", 2 * DAY)               # someone's named dir
        longer = self.make("tmpabcdefghij", 2 * DAY)        # not the tempfile shape
        a_file = self.make("tmpfile_123", 2 * DAY, is_dir=False)
        r = self.run_script()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertFalse(os.path.exists(old_py))
        self.assertFalse(os.path.exists(old_mk))
        for kept in (new_py, other, longer, a_file):
            self.assertTrue(os.path.exists(kept), kept)
        self.assertIn("removed 2 temp dir(s)", r.stdout)

    def test_fails_when_the_inodes_stay_above_the_limit(self):
        r = self.run_script(limit="-1")                     # any use is above -1 %
        self.assertEqual(r.returncode, 1)
        self.assertIn("limit -1%", r.stderr)

    def test_nothing_to_remove_is_fine(self):
        r = self.run_script()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("removed 0 temp dir(s)", r.stdout)

    def test_the_unit_runs_as_dev_and_writes_only_tmp(self):
        with open(os.path.join(HERE, "homelab-tmp-clean.service"), encoding="utf-8") as f:
            unit = f.read()
        for line in ("User=dev", "ProtectSystem=strict", "ReadWritePaths=/tmp",
                     "ExecStart=/usr/local/sbin/homelab-tmp-clean"):
            self.assertIn(line, unit.splitlines())


if __name__ == "__main__":
    unittest.main()
