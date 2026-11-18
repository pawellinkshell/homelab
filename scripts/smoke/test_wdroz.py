#!/usr/bin/env python3
"""Tests for scripts/smoke/wdroz.py (HOM-174). Run: python3 scripts/smoke/test_wdroz.py"""
import io
import os
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import wdroz  # noqa: E402

PASS = [{"stack": "homepage", "check": "panel", "result": "PASS", "detail": ""}]
FAIL = [{"stack": "homepage", "check": "panel", "result": "FAIL", "detail": "HTTP 502"}]
UP = "homepage\tUp 2 minutes (healthy)\nhoststats\tUp 2 minutes"
INSTALLED = "installed 1 file(s); previous versions in /var/lib/pve-op/backup/app-homepage/x\n"


class Wdroz(unittest.TestCase):
    def go(self, ops, smokes, stack="homepage"):
        """ops: {op: (rc, out)}; smokes: successive smoke.run results. Returns (rc, ops called)."""
        called = []

        def pve_op(op, s):
            called.append(op)
            return ops[op]
        with mock.patch.object(wdroz, "pve_op", side_effect=pve_op), \
                mock.patch.object(wdroz, "docker", return_value=(0, UP)), \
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
        for rc_in, out, want in ((3, "pve-op: denied", 3),
                                 (1, "config failed; previous files restored", 5),
                                 (1, "git fetch failed: x", wdroz.DEPLOY_FAILED)):
            self.assertEqual(self.go({"app-deploy": (rc_in, out)}, []), (want, ["app-deploy"]))

    def test_health_starting_gets_extra_attempts(self):
        start = [{"stack": "homepage", "check": "kontenery", "result": "FAIL",
                  "detail": "hoststats Up 20 seconds (health: starting)"}]
        with mock.patch.object(wdroz, "run_checks", side_effect=[start] * 5 + [PASS]) as rc, \
                mock.patch.object(wdroz.time, "sleep"), redirect_stdout(io.StringIO()):
            self.assertFalse(wdroz.failed(wdroz.check("homepage")))
        self.assertEqual(rc.call_count, 6)
        with mock.patch.object(wdroz, "run_checks", side_effect=[FAIL] * 9) as rc, \
                mock.patch.object(wdroz.time, "sleep"), redirect_stdout(io.StringIO()):
            wdroz.check("homepage")
        self.assertEqual(rc.call_count, wdroz.ATTEMPTS)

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


class Checks(unittest.TestCase):
    def res(self, fn, stack, rc_out):
        with mock.patch.object(wdroz, "docker", return_value=rc_out) as d:
            return fn(stack), d

    def test_health(self):
        cases = [((0, UP), "PASS"), ((0, "a\tUp 1 minute (unhealthy)"), "FAIL"),
                 ((0, "a\tUp 5 seconds (health: starting)"), "FAIL"),
                 ((0, "a\tExited (1) 3 seconds ago"), "FAIL"), ((255, "no route"), "SKIP"),
                 ((1, "permission denied"), "FAIL"), ((0, ""), "SKIP")]
        for rc_out, want in cases:
            r, d = self.res(wdroz.health, "homepage", rc_out)
            self.assertEqual(r["result"], want, rc_out)
        self.assertIn("label=com.docker.compose.project=homepage", d.call_args[0][0])

    def test_host_follows_manifest_ct(self):
        self.assertEqual(wdroz.ssh_host("homepage"), "krytyczne")
        self.assertEqual(wdroz.ssh_host("paperless"), "docker")
        self.assertEqual(wdroz.ssh_host("brak-takiego-stosu"), "docker")
        r, d = self.res(wdroz.health, "homepage", (0, UP))
        self.assertEqual(d.call_args[1]["host"], "krytyczne")
        r, d = self.res(wdroz.health, "homepage", (255, "no route"))
        self.assertIn("ssh krytyczne", r["detail"])

    def test_remote_command_is_shell_quoted(self):
        with mock.patch.object(wdroz.subprocess, "run") as r:
            r.return_value = mock.Mock(returncode=0, stdout="", stderr="")
            wdroz.docker(["docker", "ps", "--format", "{{.Names}}\\t{{.Status}}"])
        self.assertEqual(r.call_args[0][0], ["ssh", "docker",
                                             "docker ps --format '{{.Names}}\\t{{.Status}}'"])

    def test_paperless_probe_runs_gotenberg_file_in_webserver(self):
        r, d = self.res(wdroz.probe, "paperless", (0, "Gotenberg: Chromium 7169 B"))
        self.assertEqual(r["result"], "PASS")
        args, kw = d.call_args
        self.assertEqual(args[0], ["docker", "exec", "-i", "paperless-webserver-1", "python3", "-"])
        self.assertIn("GotenbergClient", kw["stdin"])
        for rc_out, want in (((1, "Chromium: HttpStatusError"), "FAIL"), ((255, "x"), "SKIP")):
            self.assertEqual(self.res(wdroz.probe, "paperless", rc_out)[0]["result"], want)

    def test_failed_probe_fails_the_attempt(self):
        with mock.patch.object(wdroz.smoke, "run", side_effect=lambda s: list(PASS)), \
                mock.patch.object(wdroz, "health", return_value=PASS[0]), \
                mock.patch.object(wdroz, "probe", return_value=FAIL[0]):
            self.assertTrue(wdroz.failed(wdroz.run_checks("paperless")))
            self.assertFalse(wdroz.failed(wdroz.run_checks("homepage")))


class Isolated(unittest.TestCase):
    def test_imports_smoke_under_python_I(self):
        """renowacja runs `python3 -I wdroz.py`; -I leaves the script directory off sys.path (HOM-304)."""
        script = os.path.join(os.path.dirname(os.path.abspath(__file__)), "wdroz.py")
        with tempfile.TemporaryDirectory() as cwd:
            r = subprocess.run([sys.executable, "-I", script], cwd=cwd, capture_output=True,
                               text=True, timeout=60)
        self.assertNotIn("ModuleNotFoundError", r.stderr)
        self.assertEqual(r.returncode, 2, r.stderr)  # usage: no stack given


if __name__ == "__main__":
    unittest.main()
