#!/usr/bin/env python3
"""Tests for scripts/smoke/wdroz.py (HOM-174). Run: python3 scripts/smoke/test_wdroz.py"""
import io
import os
import sys
import unittest
from contextlib import redirect_stderr, redirect_stdout
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import wdroz  # noqa: E402

PASS = [{"stack": "homepage", "check": "panel", "result": "PASS", "detail": ""}]
FAIL = [{"stack": "homepage", "check": "panel", "result": "FAIL", "detail": "HTTP 502"}]
INSTALLED = "installed 1 file(s); previous versions in /var/lib/pve-op/backup/app-homepage/x\n"


class Wdroz(unittest.TestCase):
    def go(self, ops, smokes, stack="homepage"):
        """ops: {op: (rc, out)}; smokes: successive smoke.run results. Returns (rc, ops called)."""
        called = []

        def pve_op(op, s):
            called.append(op)
            return ops[op]
        with mock.patch.object(wdroz, "pve_op", side_effect=pve_op), \
                mock.patch.object(wdroz.smoke, "run", side_effect=list(smokes)), \
                mock.patch.object(wdroz.time, "sleep"), \
                redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            return wdroz.main([stack]), called

    def test_deploy_ok_smoke_ok(self):
        self.assertEqual(self.go({"app-deploy": (0, INSTALLED)}, [PASS]), (0, ["app-deploy"]))

    def test_smoke_retries_before_rollback(self):
        rc, called = self.go({"app-deploy": (0, INSTALLED)}, [FAIL, FAIL, PASS])
        self.assertEqual((rc, called), (0, ["app-deploy"]))

    def test_smoke_fail_rolls_back(self):
        rc, called = self.go({"app-deploy": (0, INSTALLED), "app-rollback": (0, "rolled back")},
                             [FAIL] * 3 + [PASS])
        self.assertEqual((rc, called), (1, ["app-deploy", "app-rollback"]))

    def test_rollback_failure_still_exits_1(self):
        rc, called = self.go({"app-deploy": (0, INSTALLED), "app-rollback": (3, "denied")},
                             [FAIL] * 3)
        self.assertEqual((rc, called), (1, ["app-deploy", "app-rollback"]))

    def test_container_not_running_rolls_back_without_first_smoke(self):
        out = "pve-op: files installed, then not running after 60 s: homepage; previous files in x"
        rc, called = self.go({"app-deploy": (1, out), "app-rollback": (0, "")}, [PASS])
        self.assertEqual((rc, called), (1, ["app-deploy", "app-rollback"]))

    def test_denied_or_restored_deploy_does_not_roll_back(self):
        for rc_in, out in ((3, "pve-op: denied"), (1, "config failed; previous files restored")):
            self.assertEqual(self.go({"app-deploy": (rc_in, out)}, []), (rc_in, ["app-deploy"]))

    def test_nothing_deployed_and_broken_does_not_roll_back(self):
        rc, called = self.go({"app-deploy": (0, "nothing to do: /opt/homepage matches")}, [FAIL] * 3)
        self.assertEqual((rc, called), (1, ["app-deploy"]))

    def test_shadow_skips_smoke(self):
        self.assertEqual(self.go({"app-deploy": (0, "shadow: nothing installed")}, []),
                         (0, ["app-deploy"]))

    def test_stack_without_smoke_warns(self):
        self.assertEqual(self.go({"app-deploy": (0, INSTALLED)}, [], stack="ezviz-proxy"),
                         (0, ["app-deploy"]))

    def test_ssh_timeout_does_not_roll_back_blindly(self):
        self.assertEqual(self.go({"app-deploy": (124, "")}, []), (124, ["app-deploy"]))

    def test_pve_op_timeout_is_reported(self):
        import subprocess
        with mock.patch.object(wdroz.subprocess, "run",
                               side_effect=subprocess.TimeoutExpired("ssh", 1)), \
                redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()) as err:
            self.assertEqual(wdroz.pve_op("app-deploy", "homepage"), (124, ""))
        self.assertIn("recent", err.getvalue())

    def test_usage(self):
        with redirect_stderr(io.StringIO()):
            self.assertEqual(wdroz.main([]), 2)
            self.assertEqual(wdroz.main(["--help"]), 2)

    def test_every_app_stack_has_smoke_or_reason(self):
        import tomllib
        path = os.path.join(wdroz.smoke.HERE, "..", "..", "deploy", "pve-op", "policy.toml")
        with open(path, "rb") as f:
            stacks = tomllib.load(f)["apps"]["stacks"]
        self.assertIn("homepage", stacks)
        for s in stacks:
            self.assertTrue(s in wdroz.smoke.STACKS or s in wdroz.NO_SMOKE, s)


if __name__ == "__main__":
    unittest.main()
