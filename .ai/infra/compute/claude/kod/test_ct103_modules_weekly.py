#!/usr/bin/env python3
"""Tests of `ct103-zadanie modules-weekly` (HOM-2006). Run: python3 .ai/infra/compute/claude/kod/test_ct103_modules_weekly.py"""
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[4]


def call(argv, cwd, **env):
    return subprocess.run(argv, cwd=cwd, env=dict(os.environ, **env), capture_output=True, text=True)


def script(path, body):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("#!/bin/sh\n" + body)
    path.chmod(0o755)


class ModulesWeekly(unittest.TestCase):
    def run_job(self, **modules):
        with tempfile.TemporaryDirectory() as d:
            wt = Path(d, "wt")
            wt.mkdir()
            call(["git", "init", "-q", "."], wt)
            for name, body in modules.items():
                script(wt / ".ai/modules" / name / "kod/ct103-weekly", body)
            return call(["bash", str(HERE / "ct103-zadanie"), "modules-weekly"], d, HOME=d, CT103_WORKTREE=str(wt))

    def test_runs_from_the_repo_root(self):
        r = self.run_job(a="test -d .ai/modules && echo RAN\n")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("RAN", r.stdout)

    def test_failure_does_not_stop_the_next_module_and_worst_code_wins(self):
        r = self.run_job(a="exit 3\n", b="echo RAN-B\nexit 1\n", c="echo RAN-C\n")
        self.assertIn("RAN-B", r.stdout)
        self.assertIn("RAN-C", r.stdout)
        self.assertEqual(r.returncode, 3)

    def test_no_entrypoint_fails(self):
        self.assertNotEqual(self.run_job().returncode, 0)

    def test_repo_entrypoints(self):
        """Every entrypoint is executable, and the takeovers job keeps its arguments and SSH host."""
        found = list(ROOT.glob(".ai/modules/*/kod/ct103-weekly"))
        self.assertTrue(found)
        for path in found:
            self.assertTrue(os.access(path, os.X_OK), path)
        with tempfile.TemporaryDirectory() as d:
            script(Path(d, "python3"), 'echo "$PRZEJECIA_SSH_HOST $*"\n')
            env = {k: v for k, v in os.environ.items() if k != "PRZEJECIA_SSH_HOST"}
            env["PATH"] = d + ":" + env["PATH"]
            for path in found:
                r = subprocess.run([str(path)], cwd=ROOT, env=env, capture_output=True, text=True)
                self.assertEqual(r.stdout.split(), ["docker-op", ".ai/modules/glos/kod/przejecia.py", "--cron"])


if __name__ == "__main__":
    unittest.main()
