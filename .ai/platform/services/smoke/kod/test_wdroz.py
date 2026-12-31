#!/usr/bin/env python3
"""Tests for .ai/platform/services/smoke/kod/wdroz.py (HOM-174). Run: python3 .ai/platform/services/smoke/kod/test_wdroz.py"""
import datetime
import glob
import io
import json
import os
import subprocess
import sys
import threading
import tempfile
import tomllib
import unittest
from contextlib import redirect_stderr, redirect_stdout
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import wdroz  # noqa: E402
import renowacja  # noqa: E402

PASS = [{"stack": "homepage", "check": "panel", "result": "PASS", "detail": ""}]
FAIL = [{"stack": "homepage", "check": "panel", "result": "FAIL", "detail": "HTTP 502"}]
UP = "homepage\tUp 2 minutes (healthy)\nhoststats\tUp 2 minutes"
INSTALLED = "installed 1 file(s); previous versions in /var/lib/pve-op/backup/app-homepage/x\n"


def setUpModule():
    """No test opens the agent browser: the stack's e2e checks are [] unless a test sets them."""
    p = mock.patch.object(wdroz.e2e, "run_stos", return_value=[])
    p.start()
    unittest.addModuleCleanup(p.stop)


class Wdroz(unittest.TestCase):
    def test_e2e_fail_rolls_back_like_smoke(self):
        """HOM-561: a ❌ of the stack's browser check after deploy is a rollback."""
        bad = [{"stack": "homepage", "check": "e2e panel strona", "result": "FAIL",
                "detail": "konsola: TypeError"}]
        with mock.patch.object(wdroz.e2e, "run_stos", side_effect=[bad] * 3 + [[]]) as r:
            rc, called = self.go({"app-deploy": (0, INSTALLED), "app-rollback": (0, "rolled back")},
                                 [PASS] * 4)
        self.assertEqual((rc, called), (1, ["app-diff", "app-deploy", "app-rollback"]))
        self.assertEqual(r.call_args.args, ("homepage",))
        self.assertEqual(self.events[-1]["bledy"], ["homepage/e2e panel strona"])
        self.assertEqual(self.events[-1]["po_wycofaniu"], "ok")

    def test_e2e_skip_never_rolls_back(self):
        skip = [{"stack": "homepage", "check": "e2e panel strona", "result": "SKIP",
                 "detail": "przeglądarka niedostępna"}]
        with mock.patch.object(wdroz.e2e, "run_stos", return_value=skip):
            self.assertEqual(self.go({"app-deploy": (0, INSTALLED)}, [PASS]), (0, ["app-diff", "app-deploy"]))

    def setUp(self):
        p = mock.patch.object(wdroz, "ledger", side_effect=self.events.append)
        self.events.clear()
        p.start()
        self.addCleanup(p.stop)

    events = []

    def go(self, ops, smokes, stack="homepage", flags=()):
        """ops: {op: (rc, out)}; smokes: successive smoke.run results. Returns (rc, ops called)."""
        called = []

        def pve_op(op, s, *_, **__):
            called.append(op)
            return ops.get(op, (0, "")) if op == "app-diff" else ops[op]
        with mock.patch.object(wdroz, "pve_op", side_effect=pve_op), \
                mock.patch.object(wdroz, "docker", return_value=(0, UP)), \
                mock.patch.object(wdroz.smoke, "run", side_effect=list(smokes)), \
                mock.patch.object(wdroz.time, "sleep"), \
                redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            return wdroz.main([*flags, stack]), called

    def test_deploy_ok_smoke_ok(self):
        self.assertEqual(self.go({"app-deploy": (0, INSTALLED)}, [PASS]), (0, ["app-diff", "app-deploy"]))

    def test_app_diff_failure_stops_before_deploy(self):
        """HOM-1192 B5: app-diff runs first; a refusal (bad policy, CT down) deploys nothing."""
        self.assertEqual(self.go({"app-diff": (3, "denied")}, []), (3, ["app-diff"]))

    def test_ct101_memory_warning_never_rolls_back(self):
        """HOM-551: a full CT 101 (other stacks) is ⚠️, not a reason to roll homepage back."""
        warn = [{"stack": "homepage", "check": "pamięć CT 101", "result": "WARN",
                 "detail": "pamięć CT 101 zajęta w 90 %"}]
        self.assertEqual(self.go({"app-deploy": (0, INSTALLED)}, [warn]), (0, ["app-diff", "app-deploy"]))
        self.assertEqual(self.events[-1]["wynik"], "ok")
        self.assertFalse(self.events[-1]["wycofano"])

    def test_smoke_retries_before_rollback(self):
        rc, called = self.go({"app-deploy": (0, INSTALLED)}, [FAIL, FAIL, PASS])
        self.assertEqual((rc, called), (0, ["app-diff", "app-deploy"]))

    def test_smoke_fail_rolls_back(self):
        rc, called = self.go({"app-deploy": (0, INSTALLED), "app-rollback": (0, "rolled back")},
                             [FAIL] * 3 + [PASS])
        self.assertEqual((rc, called), (1, ["app-diff", "app-deploy", "app-rollback"]))

    def test_rollback_failure_still_exits_1(self):
        rc, called = self.go({"app-deploy": (0, INSTALLED), "app-rollback": (3, "denied")},
                             [FAIL] * 3)
        self.assertEqual((rc, called), (1, ["app-diff", "app-deploy", "app-rollback"]))

    def test_container_not_running_rolls_back_without_first_smoke(self):
        out = "pve-op: files installed, then not running after 60 s: homepage; previous files in x"
        rc, called = self.go({"app-deploy": (1, out), "app-rollback": (0, "")}, [PASS])
        self.assertEqual((rc, called), (1, ["app-diff", "app-deploy", "app-rollback"]))

    def test_denied_or_restored_deploy_does_not_roll_back(self):
        for rc_in, out, want in ((3, "pve-op: denied", 3),
                                 (1, "config failed; previous files restored", 5),
                                 (1, "git fetch failed: x", wdroz.DEPLOY_FAILED)):
            self.assertEqual(self.go({"app-deploy": (rc_in, out)}, []), (want, ["app-diff", "app-deploy"]))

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
        self.assertEqual((rc, called), (1, ["app-diff", "app-deploy"]))

    def test_shadow_skips_smoke(self):
        self.assertEqual(self.go({"app-deploy": (0, "shadow: nothing installed")}, []),
                         (0, ["app-diff", "app-deploy"]))

    def test_stack_without_smoke_warns(self):
        with mock.patch.dict(wdroz.smoke.STACKS):  # HOM-583: every stack has checks; drop one
            del wdroz.smoke.STACKS["ezviz-proxy"]
            self.assertEqual(self.go({"app-deploy": (0, INSTALLED)}, [], stack="ezviz-proxy"),
                             (0, ["app-diff", "app-deploy"]))

    def test_smoke_container_check_is_not_repeated(self):
        """HOM-583: when smoke already checked the containers, wdroz does not add its own row."""
        rows = [{"stack": "beets", "check": "kontenery", "result": "PASS", "detail": "1 działa"}]
        with mock.patch.object(wdroz.smoke, "run", return_value=rows), \
                mock.patch.object(wdroz, "docker") as d:
            self.assertEqual(wdroz.run_checks("beets"), rows)
        d.assert_not_called()

    def test_ssh_timeout_does_not_roll_back_blindly(self):
        self.assertEqual(self.go({"app-deploy": (124, "")}, []), (124, ["app-diff", "app-deploy"]))

    def test_pve_op_timeout_is_reported(self):
        import subprocess
        with mock.patch.object(wdroz.subprocess, "run",
                               side_effect=subprocess.TimeoutExpired("ssh", 1)), \
                redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()) as err:
            rc, out = wdroz.pve_op("app-deploy", "homepage")
        self.assertEqual(rc, 124)
        self.assertIn(wdroz.UNKNOWN_STATE, out)
        self.assertIn("recent", err.getvalue())

    def test_deploy_without_answer_is_an_unknown_state(self):
        """HOM-1265 A4: app-deploy/deploy started and SSH stayed silent: exit 1 with the marker
        renowacja holds the stack on, no rollback, never a code that is retried."""
        def run(cmd, **kw):
            if cmd[2].endswith("diff"):
                return mock.Mock(returncode=0, stdout="", stderr="")
            raise subprocess.TimeoutExpired("ssh", 1)
        err = io.StringIO()
        with mock.patch.object(wdroz.subprocess, "run", side_effect=run) as r, \
                redirect_stdout(io.StringIO()), redirect_stderr(err):
            self.assertEqual(wdroz.main(["homepage"]), 1)
        self.assertEqual([c.args[0][2] for c in r.call_args_list], ["app-diff", "app-deploy"])
        self.assertIn(wdroz.UNKNOWN_STATE, err.getvalue())
        import renowacja
        self.assertEqual(wdroz.UNKNOWN_STATE, renowacja.UNKNOWN_STATE)

    def test_pass_longer_than_pass_max_is_cut(self):
        """HOM-1265 A1: a run_checks pass still running after PASS_MAX ends as ❌, once."""
        hang = threading.Event()
        self.addCleanup(hang.set)
        with mock.patch.object(wdroz, "PASS_MAX", 0.1), \
                mock.patch.object(wdroz, "run_checks", side_effect=lambda s: hang.wait(30) and []) as rc, \
                mock.patch.object(wdroz.time, "sleep"), redirect_stdout(io.StringIO()):
            t0 = wdroz.time.monotonic()
            results = wdroz.check("homepage")
        self.assertLess(wdroz.time.monotonic() - t0, 10)
        self.assertTrue(wdroz.failed(results))
        self.assertEqual(rc.call_count, 1)

    def test_error_in_a_pass_is_not_swallowed(self):
        with mock.patch.object(wdroz, "run_checks", side_effect=KeyError("x")), \
                self.assertRaises(KeyError):
            wdroz.check("homepage")

    def test_pve_ops_share_one_time_budget(self):
        """HOM-1192 B (round 6): app-diff, deploy and rollback sit inside one deadline, so wdroz.py
        ends before renowacja's WDROZ_TIMEOUT; the deploy leaves time for the rollback."""
        def run_with(op, left):
            ok = mock.Mock(returncode=0, stdout="", stderr="")
            with mock.patch.object(wdroz, "_deadline", wdroz.time.monotonic() + left),                     mock.patch.object(wdroz.subprocess, "run", return_value=ok) as run,                     redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
                rc, _ = wdroz.pve_op(op, "homepage")
            return rc, run
        rc, run = run_with("app-diff", wdroz.AFTER_DEPLOY + 100)  # the rest is kept after the deploy
        self.assertLessEqual(run.call_args.kwargs["timeout"], 100)
        rc, run = run_with("app-deploy", wdroz.AFTER_DEPLOY + wdroz.SSH_TIMEOUT - 1)  # HOM-1241: no cut deploy
        self.assertEqual(rc, 124)
        run.assert_not_called()
        rc, run = run_with("app-rollback", wdroz.PASS_MAX + 500)  # the rollback keeps a smoke pass after it
        self.assertEqual(rc, 0)
        self.assertLessEqual(run.call_args.kwargs["timeout"], 500)

    def test_smoke_retries_leave_time_for_rollback(self):
        """HOM-1192 B3 (round 7): no smoke retry or wait starts when it would eat the rollback reserve."""
        bad = [{"stack": "homepage", "check": "panel", "result": "FAIL", "detail": "HTTP 502"}]
        with mock.patch.object(wdroz, "_deadline", wdroz.time.monotonic() + wdroz.ROLLBACK_RESERVE + 5),                 mock.patch.object(wdroz, "run_checks", return_value=bad) as rc,                 mock.patch.object(wdroz.time, "sleep") as sl,                 redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            wdroz.check("homepage", attempts=5, wait=30)
        self.assertEqual(rc.call_count, 1)
        sl.assert_not_called()

    def test_smoke_retry_counts_the_last_iteration(self):
        """HOM-1192 B3 (round 8): a retry starts only if wait + the last iteration still fit before the reserve."""
        bad = [{"stack": "homepage", "check": "panel", "result": "FAIL", "detail": "HTTP 502"}]
        t = [0.0]

        def slow(stack):  # one smoke pass takes 200 s
            t[0] += 200
            return bad
        with mock.patch.object(wdroz, "_deadline", wdroz.ROLLBACK_RESERVE + 330),                 mock.patch.object(wdroz.time, "monotonic", side_effect=lambda: t[0]),                 mock.patch.object(wdroz, "run_checks", side_effect=slow) as rc,                 mock.patch.object(wdroz.time, "sleep"),                 redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            wdroz.check("homepage", attempts=5, wait=30)
        self.assertEqual(rc.call_count, 1)  # 200 + 30 + 200 > 330 would not leave the rollback its time

    def test_smoke_retry_assumes_the_worst_pass(self):
        """HOM-1241 review B1: a fast first pass does not admit a retry that a slow one would push into the reserve."""
        bad = [{"stack": "homepage", "check": "panel", "result": "FAIL", "detail": "HTTP 502"}]
        t = [0.0]

        def fast(stack):
            t[0] += 10
            return bad
        with mock.patch.object(wdroz, "_deadline", wdroz.ROLLBACK_RESERVE + 10 + 30 + wdroz.PASS_MAX - 1), \
                mock.patch.object(wdroz.time, "monotonic", side_effect=lambda: t[0]), \
                mock.patch.object(wdroz, "run_checks", side_effect=fast) as rc, \
                mock.patch.object(wdroz.time, "sleep"), \
                redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            wdroz.check("homepage", attempts=5, wait=30, reserve=wdroz.ROLLBACK_RESERVE)
        self.assertEqual(rc.call_count, 1)

    DIFF = ("homepage: origin/main abcdef123456 -> CT 101:/opt/homepage\n"
            "  %-8s /opt/homepage/Dockerfile (0644)\n"
            "  changed  /opt/homepage/docker-compose.yml (0644)")

    def test_manual_files_code_is_not_a_pve_op_code(self):
        """HOM-1192 B1 (round 9): pve-op passes its own exits (1 failed, 2 usage, 3 denied, 4 precondition) through."""
        self.assertNotIn(wdroz.MANUAL_FILES, (0, 1, 2, 3, 4, wdroz.DEPLOY_FAILED, 124, 255))
        import renowacja
        self.assertEqual(wdroz.MANUAL_FILES, renowacja.MANUAL_FILES)

    def test_renovate_run_leaves_manual_files_to_the_owner(self):
        """HOM-1192 B5 (round 8): `--renovate` and a changed file other than docker-compose.yml: exit 4, nothing deployed."""
        diff = self.DIFF % "changed"
        self.assertEqual(self.go({"app-diff": (0, diff)}, [], flags=["--renovate"]), (wdroz.MANUAL_FILES, ["app-diff"]))
        self.assertEqual(self.go({"app-diff": (0, diff), "app-deploy": (0, INSTALLED)}, [PASS]),
                         (0, ["app-diff", "app-deploy"]))  # the agent's own merge deploys everything
        self.assertEqual(self.go({"app-diff": (0, self.DIFF % "unchanged"), "app-deploy": (0, INSTALLED)},
                                 [PASS], flags=["--renovate"]), (0, ["app-diff", "app-deploy"]))

    def test_ssh_timeout_covers_pve_op_compose_up(self):
        """HOM-1448 A1: the longest pve-op compose_up (build, up -d, restarts, state check) fits SSH_TIMEOUT."""
        import importlib.machinery
        import importlib.util
        path = os.path.join(os.path.dirname(os.path.abspath(__file__)), *[".."] * 5, ".ai", "platform", "services", "pve-op", "kod", "pve-op")
        loader = importlib.machinery.SourceFileLoader("pve_op_limits", path)
        po = importlib.util.module_from_spec(importlib.util.spec_from_loader("pve_op_limits", loader))
        loader.exec_module(po)
        worst = po.BUILD_TIMEOUT + po.COMPOSE_TIMEOUT + po.RESTART_TIMEOUT + po.STATE_TRIES * po.STATE_WAIT
        self.assertLessEqual(worst, wdroz.SSH_TIMEOUT)

    def test_budget_is_below_renowacja_timeout(self):
        import renowacja
        self.assertLess(wdroz.BUDGET, renowacja.WDROZ_TIMEOUT)

    def test_slow_steps_still_leave_rollback_and_smoke_inside_budget(self):
        """HOM-1241 p.1: whatever app-diff takes, a deploy starts only with its full SSH_TIMEOUT
        and room for a smoke pass, the rollback and a smoke pass after it, all inside BUDGET."""
        for diff_s in (0, 300, 600, 1200):
            with self.subTest(diff_s=diff_s):
                t, ops = [0.0], []

                def run(cmd, **kw):
                    op, limit = cmd[2], kw["timeout"]
                    ops.append((op, limit))
                    t[0] += {"app-diff": min(limit, diff_s), "app-deploy": limit,
                             "app-rollback": min(limit, wdroz.ROLLBACK_RESERVE)}[op]
                    return mock.Mock(returncode=0, stdout=INSTALLED if op == "app-deploy" else "",
                                     stderr="")
                results = iter([FAIL] * 20)

                def checks(stack):  # every pass takes the worst case
                    t[0] += wdroz.PASS_MAX
                    return PASS if any(o == "app-rollback" for o, _ in ops) else next(results)
                with mock.patch.object(wdroz.time, "monotonic", side_effect=lambda: t[0]), \
                        mock.patch.object(wdroz.time, "sleep", side_effect=lambda s: t.__setitem__(0, t[0] + s)), \
                        mock.patch.object(wdroz.subprocess, "run", side_effect=run), \
                        mock.patch.object(wdroz, "run_checks", side_effect=checks), \
                        redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
                    rc = wdroz.main(["homepage"])
                deploys = [lim for o, lim in ops if o == "app-deploy"]
                if deploys:
                    self.assertEqual(deploys, [wdroz.SSH_TIMEOUT])
                    self.assertEqual(rc, 1)
                    self.assertGreaterEqual([lim for o, lim in ops if o == "app-rollback"],
                                            [wdroz.ROLLBACK_RESERVE])
                else:
                    self.assertEqual(rc, 124)  # nothing installed: renowacja retries next pass
                self.assertLessEqual(t[0], wdroz.BUDGET)

    def test_budget_numbers_fit(self):
        """HOM-1241 p.1: deploy + smoke pass + rollback + smoke pass fit in BUDGET, BUDGET in WDROZ_TIMEOUT."""
        import renowacja
        self.assertLessEqual(wdroz.SSH_TIMEOUT + 2 * wdroz.PASS_MAX + wdroz.ROLLBACK_RESERVE, wdroz.BUDGET)
        self.assertLess(wdroz.BUDGET, renowacja.WDROZ_TIMEOUT)

    def test_rollback_gets_the_deploy_ssh_limit(self):
        """HOM-1241 p.1, review B round 2: app-rollback rebuilds an image (pve-op BUILD_TIMEOUT 900 s),
        so it keeps the same SSH limit as the deploy, and the pass timing in renowacja still holds."""
        import renowacja
        self.assertGreaterEqual(wdroz.ROLLBACK_RESERVE, wdroz.SSH_TIMEOUT)
        self.assertLessEqual(wdroz.SSH_TIMEOUT + 2 * wdroz.PASS_MAX + wdroz.ROLLBACK_RESERVE, wdroz.BUDGET)
        self.assertLess(wdroz.BUDGET, renowacja.WDROZ_TIMEOUT)
        # a deploy started at LEAD before the window ends before it; the last deploy of a pass
        # ends before the unit's TimeoutStartSec (7200 s)
        self.assertGreaterEqual(renowacja.LEAD.total_seconds(), renowacja.WDROZ_TIMEOUT)
        self.assertLess(renowacja.PASS_BUDGET.total_seconds() + renowacja.WDROZ_TIMEOUT, 7200)

    def test_ssh_limit_covers_pve_op_compose_up(self):
        """HOM-1241, review B round 3: app-deploy and app-rollback both run pve-op compose_up
        (build, up -d, state check), so SSH_TIMEOUT covers them; the timing chain up to the
        unit's TimeoutStartSec holds with the real numbers."""
        import re
        import renowacja
        root = os.path.join(os.path.dirname(os.path.abspath(__file__)), *[".."] * 5)
        src = open(os.path.join(root, ".ai", "platform", "services", "pve-op", "kod", "pve-op"), encoding="utf-8").read()
        num = {k: int(re.search(rf"^{k} = (\d+)", src, re.M).group(1))
               for k in ("BUILD_TIMEOUT", "COMPOSE_TIMEOUT")}
        tries, wait = map(int, re.search(r"^STATE_TRIES, STATE_WAIT = (\d+), (\d+)", src, re.M).groups())
        self.assertGreaterEqual(wdroz.SSH_TIMEOUT, num["BUILD_TIMEOUT"] + num["COMPOSE_TIMEOUT"] + tries * wait)
        self.assertGreaterEqual(wdroz.ROLLBACK_RESERVE, wdroz.SSH_TIMEOUT)
        unit = open(os.path.join(root, ".ai", "platform", "services", "smoke", "kod", "homelab-renowacja.service"), encoding="utf-8").read()
        limit = int(re.search(r"^TimeoutStartSec=(\d+)", unit, re.M).group(1))
        self.assertLess(renowacja.PASS_BUDGET.total_seconds() + renowacja.WDROZ_TIMEOUT, limit)

    def test_usage(self):
        with redirect_stderr(io.StringIO()):
            self.assertEqual(wdroz.main([]), 2)
            self.assertEqual(wdroz.main(["--help"]), 2)

    def test_every_app_stack_has_smoke(self):
        """HOM-583: no way out through NO_SMOKE any more (the full check is in test_smoke.py)."""
        import tomllib
        path = os.path.join(wdroz.smoke.HERE, *[".."] * 5, ".ai", "platform", "services", "pve-op", "kod", "policy.toml")
        with open(path, "rb") as f:
            stacks = tomllib.load(f)["apps"]["stacks"]
        self.assertIn("homepage", stacks)
        self.assertEqual([s for s in stacks if s not in wdroz.smoke.STACKS], [])
        self.assertEqual(wdroz.NO_SMOKE, {})


class GrafanaGuard(unittest.TestCase):
    """HOM-1625 A2: Renovate's zdrowie is installed only pinned to the app-diff commit, and only when
    that commit's Grafana image is the running one."""
    OLD, NEW = "grafana/grafana:12.1.0", "grafana/grafana:12.2.0"
    DIFF = "zdrowie: origin/main 0123456789ab -> CT 101:/opt/zdrowie\n"

    def go(self, running=OLD, deploy=(0, INSTALLED), flags=("--renovate",), main=(OLD,)):
        self.calls, self.refs = [], []

        def repo(ref):
            self.refs.append(ref)
            if main is None:
                raise renowacja.Fail("gh api: 502")
            return list(main)

        def pve_op(op, s, commit=None):
            self.calls.append((op, commit))
            return deploy if op == "app-deploy" else (0, self.DIFF)
        with mock.patch.object(wdroz, "pve_op", side_effect=pve_op), \
                mock.patch.object(wdroz.smoke, "obraz", return_value=running), \
                mock.patch.object(wdroz, "check", return_value=[]), \
                mock.patch.object(wdroz, "ledger"), \
                mock.patch.object(renowacja, "grafana_w_repo", side_effect=repo), \
                redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            return wdroz.main([*flags, "zdrowie"])

    def test_main_moved_to_a_new_grafana_installs_nothing(self):
        self.assertEqual(self.go(main=(self.NEW,)), 124)
        self.assertEqual((self.calls, self.refs), ([("app-diff", None)], ["0123456789ab"]))

    def test_unreadable_images_install_nothing(self):
        for kw in ({"main": None}, {"running": None}):
            self.assertEqual(self.go(**kw), 124, kw)
            self.assertEqual(self.calls, [("app-diff", None)])

    def test_same_image_deploys_the_checked_commit(self):
        self.assertEqual(self.go(), 0)
        self.assertEqual(self.calls, [("app-diff", None), ("app-deploy", "0123456789ab")])

    def test_failed_compose_up_rolls_back(self):
        """Review of PR #1342: a failed `up` is a plain ❌ with app-rollback, not „main ruszył”."""
        with mock.patch.object(wdroz, "rollback", return_value=1) as rb:
            self.assertEqual(self.go(deploy=(1, "files installed, then compose up failed")), 1)
        rb.assert_called_once()

    def test_commit_reaches_pve_op(self):
        run = mock.Mock(return_value=mock.Mock(returncode=0, stdout="ok", stderr=""))
        with mock.patch.object(wdroz.subprocess, "run", run), redirect_stdout(io.StringIO()):
            wdroz.pve_op("app-deploy", "zdrowie", "0123456789ab")
        self.assertEqual(run.call_args.args[0], ["ssh", "pve-op", "app-deploy", "zdrowie", "0123456789ab"])

    def test_manual_run_is_not_guarded(self):
        self.assertEqual(self.go(running=None, flags=()), 0)
        self.assertEqual(self.calls, [("app-diff", None), ("app-deploy", None)])


class Component(unittest.TestCase):
    """HOM-581: host components go through the same pipeline (deploy-diff, deploy, rollback)."""
    DIFF = "bramka: origin/main 0123456789abcdef\n  changed  108:/usr/local/lib/bramka/Caddyfile\n"
    DONE = "bramka: origin/main 0123456789abcdef\ninstalled 1 file(s); previous versions in x\n"
    BPASS = [{"stack": "bramka", "check": "zdrowie", "result": "PASS", "detail": ""}]
    BFAIL = [{"stack": "bramka", "check": "zdrowie", "result": "FAIL", "detail": "HTTP 502"}]

    def go(self, ops, smokes, name="bramka"):
        called, events = [], []

        def pve_op(op, s):
            called.append(op)
            return ops[op]
        with mock.patch.object(wdroz, "pve_op", side_effect=pve_op), \
                mock.patch.object(wdroz, "docker") as d, \
                mock.patch.object(wdroz, "ledger", side_effect=events.append), \
                mock.patch.object(wdroz.smoke, "run", side_effect=list(smokes)), \
                mock.patch.object(wdroz.time, "sleep"), \
                redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()) as err:
            rc = wdroz.main([name])
        d.assert_not_called()  # no compose project, no container check
        return rc, called, events, err.getvalue()

    def test_kind_from_policy(self):
        self.assertEqual(wdroz.kind("bramka"), "komponent")
        self.assertEqual(wdroz.kind("homepage"), "stos")

    def test_deploy_smoke_ok_writes_event(self):
        rc, called, ev, _ = self.go({"deploy-diff": (0, self.DIFF), "deploy": (0, self.DONE)},
                                    [self.BPASS])
        self.assertEqual((rc, called), (0, ["deploy-diff", "deploy"]))
        self.assertEqual(len(ev), 1)
        self.assertEqual({k: ev[0][k] for k in ("stos", "rodzaj", "sha", "wdrozono", "wynik",
                                                "wycofano", "rc")},
                         {"stos": "bramka", "rodzaj": "komponent", "sha": "0123456789ab",
                          "wdrozono": True, "wynik": "ok", "wycofano": None, "rc": 0})

    def test_nothing_to_do_skips_deploy(self):
        rc, called, ev, _ = self.go({"deploy-diff": (0, "nothing to do: targets match")},
                                    [self.BPASS])
        self.assertEqual((rc, called, ev[0]["wdrozono"]), (0, ["deploy-diff"], False))

    def test_smoke_fail_rolls_back_component(self):
        rc, called, ev, _ = self.go({"deploy-diff": (0, self.DIFF), "deploy": (0, self.DONE),
                                     "deploy-rollback": (0, "rolled back")},
                                    [self.BFAIL] * 3 + [self.BPASS])
        self.assertEqual((rc, called), (1, ["deploy-diff", "deploy", "deploy-rollback"]))
        self.assertEqual((ev[0]["wynik"], ev[0]["bledy"], ev[0]["wycofano"], ev[0]["po_wycofaniu"]),
                         ("fail", ["bramka/zdrowie"], True, "ok"))

    def test_unit_not_active_rolls_back(self):
        out = "files installed, then failed: pct exec 108 -- systemctl is-active (exit 3)"
        rc, called, ev, _ = self.go({"deploy-diff": (0, self.DIFF), "deploy": (1, out),
                                     "deploy-rollback": (0, "")}, [self.BPASS])
        self.assertEqual((rc, called, ev[0]["wynik"]), (1, ["deploy-diff", "deploy",
                                                            "deploy-rollback"], "fail"))

    def test_pve_op_without_deploy_rollback_is_reported(self):
        rc, _, ev, err = self.go({"deploy-diff": (0, self.DIFF), "deploy": (0, self.DONE),
                                  "deploy-rollback": (3, "pve-op: denied: unknown operation "
                                                         "'deploy-rollback'")},
                                 [self.BFAIL] * 3)
        self.assertEqual((rc, ev[0]["wycofano"]), (1, False))
        self.assertIn("deploy-rollback nie zadziałał", err)
        self.assertIn("HOM-581", err)

    def test_component_without_smoke_relies_on_deploy(self):
        with mock.patch.dict(wdroz.smoke.STACKS):  # HOM-583: every component has checks; drop one
            del wdroz.smoke.STACKS["glances"]
            rc, called, ev, err = self.go({"deploy-diff": (0, self.DIFF), "deploy": (0, self.DONE)},
                                          [], name="glances")
        self.assertEqual((rc, ev[0]["wynik"]), (0, "brak"))
        self.assertIn("pve-op deploy", err)

    def test_denied_diff_is_not_a_smoke_result(self):
        rc, called, ev, _ = self.go({"deploy-diff": (3, "denied")}, [])
        self.assertEqual((rc, called, ev[0]["etap"]), (3, ["deploy-diff"], "diff"))


class Ledger(unittest.TestCase):
    def test_event_reaches_zdarzenie(self):
        with tempfile.TemporaryDirectory() as d, \
                mock.patch.dict(os.environ, {"ZDARZENIA_PLIK": os.path.join(d, "z.jsonl")}):
            r = subprocess.run([sys.executable, "-I", os.path.join(wdroz.HERE, *[".."] * 5,
                                                                   ".ai/platform/engine/ledger/kod/zdarzenie"), "typy"],
                               capture_output=True, text=True)
            known = "deployments.smoke.finished" in r.stdout
            with redirect_stderr(io.StringIO()) as err:
                wdroz.ledger({"stos": "x", "wynik": "ok"})
            if known:
                with open(os.path.join(d, "z.jsonl"), encoding="utf-8") as f:
                    line = f.read()
                self.assertIn('"deployments.smoke.finished"', line)
                self.assertEqual(err.getvalue(), "")
            else:  # before the class C half of HOM-581: a warning, never an exception
                self.assertIn("dziennik odmówił", err.getvalue())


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

    def test_probe_runs_ct101_op_with_the_full_key(self):
        r, d = self.res(wdroz.probe, "paperless", (0, "Gotenberg: Chromium 7169 B"))
        self.assertEqual(r["result"], "PASS")
        self.assertEqual(d.call_args[0][0], ["/usr/local/sbin/ct101-op", "sonda", "paperless"])
        for rc_out, want in (((1, "Chromium: HttpStatusError"), "FAIL"), ((255, "x"), "SKIP")):
            self.assertEqual(self.res(wdroz.probe, "paperless", rc_out)[0]["result"], want)

    def test_every_probed_stack_ships_its_probe(self):
        """HOM-2005: ct101-op reads /opt/<stack>/<stack>_probe.py, installed by app-deploy."""
        repo = os.path.join(wdroz.HERE, *[".."] * 5)
        for stack in wdroz.PROBES:
            path = os.path.join(repo, wdroz.stosy.manifest(stack, root=repo))
            with open(path, encoding="utf-8") as f:
                self.assertIn(f"{stack}_probe.py", [x["src"] for x in json.load(f)["files"]])
            self.assertTrue(os.path.isfile(os.path.join(os.path.dirname(path), f"{stack}_probe.py")))

    def test_failed_probe_fails_the_attempt(self):
        with mock.patch.object(wdroz.smoke, "run", side_effect=lambda s: list(PASS)), \
                mock.patch.object(wdroz, "health", return_value=PASS[0]), \
                mock.patch.object(wdroz, "probe", return_value=FAIL[0]):
            self.assertTrue(wdroz.failed(wdroz.run_checks("paperless")))
            self.assertFalse(wdroz.failed(wdroz.run_checks("homepage")))


class Stosy(unittest.TestCase):
    """HOM-1154: manifest and policy paths come from stosy.py."""

    def test_a1_same_host_and_policy_as_before(self):
        repo = os.path.join(wdroz.HERE, *[".."] * 5)
        found = {}  # first root of KORZENIE wins (HOM-1783)
        for pattern in wdroz.stosy.KORZENIE:
            at = pattern.split("/").index("{x}")
            for path in glob.glob(os.path.join(repo, *pattern.format(x="*").split("/"), "manifest.json")):
                found.setdefault(os.path.relpath(path, repo).split(os.sep)[at], path)
        self.assertGreater(len(found), 20)
        for name, path in sorted(found.items()):
            with open(path, encoding="utf-8") as f:
                ct = str(json.load(f).get("ct", "101"))
            self.assertEqual(wdroz.ssh_host(name), wdroz.SSH_HOSTS.get(ct, wdroz.CT101), name)
        with open(os.path.join(repo, ".ai", "platform", "services", "pve-op", "kod", "policy.toml"), "rb") as f:
            self.assertEqual(wdroz.policy(), tomllib.load(f))

    def test_a2_installed_copy_reads_moved_stack_from_home_checkout(self):
        with tempfile.TemporaryDirectory() as d:
            lib = os.path.join(d, "usr", "lib", "homelab-smoke")
            os.makedirs(lib)
            for rel, text in ((".ai/modules/x/kod/manifest.json", '{"ct": "109"}'),
                              ("deploy/x/manifest.json", '{"ct": "101"}'),
                              (".ai/modules/pve-op/kod/policy.toml",
                               '[deploy]\ncomponents = ["x"]\n')):
                path = os.path.join(d, "homelab", rel)
                os.makedirs(os.path.dirname(path), exist_ok=True)
                with open(path, "w", encoding="utf-8") as f:
                    f.write(text)
            with mock.patch.object(wdroz, "HERE", lib), \
                    mock.patch.dict(os.environ, {"HOME": d, "USERPROFILE": d}):
                self.assertEqual(wdroz.ssh_host("x"), "krytyczne")
                self.assertEqual(wdroz.kind("x"), "komponent")


class Isolated(unittest.TestCase):
    def test_imports_smoke_under_python_I(self):
        """renowacja runs `python3 -I wdroz.py`; -I leaves the script directory off sys.path (HOM-304)."""
        script = os.path.join(os.path.dirname(os.path.abspath(__file__)), "wdroz.py")
        with tempfile.TemporaryDirectory() as cwd:
            r = subprocess.run([sys.executable, "-I", script], cwd=cwd, capture_output=True,
                               text=True, timeout=60)
        self.assertNotIn("ModuleNotFoundError", r.stderr)
        self.assertEqual(r.returncode, 2, r.stderr)  # usage: no stack given


class Migration(unittest.TestCase):
    """HOM-1990: no dump = no deploy; after a deploy that may have migrated the database, no rollback."""
    OLD, NEW = "fireflyiii/core:1@sha256:aa", "fireflyiii/core:2@sha256:bb"
    DIFF = ("firefly: origin/main abcdef123456 -> CT 101:/opt/firefly\n"
            "  changed  /opt/firefly/docker-compose.yml (0644)")
    DUMP = {"id": "20261222T010203Z", "restore": "20261222T010203Z", "commit": "0123456789ab",
            "tables": 3, "rows": 9, "files": 2}
    ROLLBACKS = ("app-rollback", "deploy-rollback")

    def go(self, ops=None, smokes=(), repo=NEW, running=OLD, dump=None, confirm=(0, '{"commit": "x"}'),
           linear=("HOM-1", "url"), host="docker", stack="firefly", args=None):
        """Returns the exit code; self.calls = pve-op and dump calls in order, self.asks, self.err."""
        self.calls, self.events, self.asks, self.keys = [], [], [], []
        ops = {"app-diff": (0, self.DIFF), "app-deploy": (0, INSTALLED), "app-rollback": (0, "rolled back"),
               **(ops or {})}

        def pve_op(op, s, commit=None, after=None):
            self.calls.append((op, commit, after) if op == "app-deploy" else op)
            return ops[op]

        def docker(args, stdin=None, host="docker", timeout=None):
            if args[0] in ("zrzut", "potwierdz"):
                self.assertIsNone(stdin)
                self.calls.append(args)
                self.docker = (args, host, timeout)
                return confirm if args[0] == "potwierdz" else dump
            if args[:2] != ["python3", "-"]:
                return 0, "firefly-app-1\tUp 2 minutes"
            self.assertIn("pg_dump", stdin)
            self.calls.append(args[2])
            self.docker = (args, host, timeout)
            if args[2] == "confirm":
                return confirm
            return dump or (0, "a line of docker\n" + json.dumps(self.DUMP))

        def issue(title, desc, ask, labels=None, key=None):
            self.asks.append(ask)
            self.keys.append(key)
            if isinstance(linear, Exception):
                raise linear
            return linear
        err, repo = io.StringIO(), repo if isinstance(repo, Exception) else [repo]
        with mock.patch.object(wdroz, "pve_op", side_effect=pve_op), \
                mock.patch.object(wdroz, "docker", side_effect=docker), \
                mock.patch.object(wdroz, "ledger", side_effect=self.events.append), \
                mock.patch.object(wdroz, "ssh_host", return_value=host), \
                mock.patch.object(wdroz.smoke, "obraz", return_value=running), \
                mock.patch.object(renowacja, "images_at", side_effect=[repo]), \
                mock.patch.object(renowacja, "linear_issue", side_effect=issue), \
                mock.patch.object(wdroz.smoke, "run", side_effect=list(smokes)), \
                mock.patch.object(wdroz.time, "sleep"), \
                redirect_stdout(io.StringIO()), redirect_stderr(err):
            rc = wdroz.main(args or [stack])
        self.err = err.getvalue()
        return rc

    DEPLOY = ("app-deploy", "abcdef123456", wdroz.PASS_MAX)

    def test_the_real_contract_covers_the_six_stacks(self):
        migrating = {s: d for s, d in renowacja.TRYBY.items() if d.get("migrates")}
        self.assertEqual(set(migrating), {"firefly", "paperless", "spliit", "jellyfin", "navidrome", "poczta"})
        for s, d in migrating.items():
            self.assertTrue(d["dumps"], s)
        self.assertEqual({s for s, d in migrating.items() if d["dumps"][0].get("kind") == "sqlite"},
                         {"jellyfin", "navidrome", "poczta"})

    def test_new_image_dumps_deploys_the_pinned_commit_and_confirms(self):
        self.assertEqual(self.go(smokes=[PASS]), 0)
        self.assertEqual(self.calls, ["app-diff", "dump", self.DEPLOY, "confirm"])
        self.assertEqual(self.docker, (["python3", "-", "confirm", "firefly", "abcdef123456"], "docker",
                                       wdroz.DUMP_TIMEOUT))
        self.assertEqual(self.asks, [])

    def test_failed_dump_stops_the_deploy(self):
        """A1: any end of the dump but a complete result means no app-deploy."""
        for name, out in (("exit 1", (1, "pre_deploy_dump: firefly: Fail: x")), ("timeout", (124, "brak odpowiedzi")),
                          ("ssh cut", (255, "")), ("empty", (0, "")), ("not JSON", (0, "done")),
                          ("not a dict", (0, "[]")), ("nothing to restore", (0, '{"id": "x", "restore": null}'))):
            with self.subTest(name):
                self.assertEqual(self.go(dump=out), wdroz.DEPLOY_FAILED)
                self.assertEqual(self.calls, ["app-diff", "dump"])
                self.assertEqual((self.events[-1]["etap"], self.events[-1]["wdrozono"]), ("zrzut", False))

    def test_closed_list_host_dumps_with_its_own_words(self):
        """HOM-2156: neither code nor database paths go to ct101-op."""
        done = (0, json.dumps({**self.DUMP, "databases": renowacja.TRYBY["firefly"]["dumps"]}))
        self.assertEqual(self.go(host="docker-op", dump=done, smokes=[PASS]), 0)
        self.assertEqual(self.calls, ["app-diff", ["zrzut", "firefly"], self.DEPLOY,
                                      ["potwierdz", "firefly", "abcdef123456"]])
        self.assertEqual(self.docker[1:], ("docker-op", wdroz.DUMP_TIMEOUT))

    def test_closed_list_without_the_dump_or_with_other_databases_stops_the_deploy(self):
        for name, out in (("old ct101-op", (2, "ct101-op: unknown operation 'zrzut'")),
                          ("old list", (0, json.dumps({**self.DUMP, "databases": [{"service": "old"}]}))),
                          ("no list", (0, json.dumps(self.DUMP)))):
            with self.subTest(name):
                self.assertEqual(self.go(host="docker-op", dump=out), wdroz.DEPLOY_FAILED)
                self.assertEqual(self.calls, ["app-diff", ["zrzut", "firefly"]])

    def test_sqlite_stack_with_its_own_container_name(self):
        """HOM-2156: poczta-webmail, not poczta-webmail-1; after a ❌ no rollback and an owner ask."""
        diff = {"app-diff": (0, self.DIFF.replace("firefly", "poczta"))}
        self.assertEqual(self.go(stack="poczta", ops=diff, smokes=[FAIL] * 3), 1)
        self.assertEqual(self.calls, ["app-diff", "dump", self.DEPLOY])
        self.assert_left("smoke ma ❌ po wdrożeniu")
        self.assertIn("nightly-backup/kod/README.md", self.asks[0])
        with mock.patch.object(wdroz.smoke, "obraz", return_value=self.OLD) as obraz, \
                mock.patch.object(wdroz, "ssh_host", return_value="docker"), \
                mock.patch.object(renowacja, "images_at", return_value=[self.OLD]):
            self.assertFalse(wdroz.new_image("poczta", renowacja.TRYBY["poczta"], "abc"))
        obraz.assert_called_once_with("poczta-webmail", "docker")

    def test_unknown_commit_stops_the_deploy(self):
        self.assertEqual(self.go(ops={"app-diff": (0, "")}), wdroz.DEPLOY_FAILED)
        self.assertEqual(self.calls, ["app-diff"])

    def test_unknown_image_counts_as_new(self):
        for kw in ({"running": None}, {"repo": renowacja.Fail("gh"), "running": self.NEW}):
            with self.subTest(kw):
                self.assertEqual(self.go(smokes=[PASS], **kw), 0)
                self.assertIn("dump", self.calls)

    def assert_left(self, why):
        self.assertFalse(set(self.ROLLBACKS) & {c for c in self.calls if isinstance(c, str)})
        self.assertNotIn("confirm", self.calls)
        self.assertEqual(len(self.asks), 1)
        for text in (why, "**Dla właściciela**", "**Kroki:**", self.DUMP["restore"], self.DUMP["commit"]):
            self.assertIn(text, self.asks[0])
        ev = self.events[-1]
        self.assertEqual((ev["wynik"], ev["wycofano"], ev["rc"]), ("fail", None, 1))
        self.assertIn(why, ev["powod"])

    def test_failed_smoke_after_a_migration_never_rolls_back(self):
        """A2: the state stays and the owner is asked."""
        self.assertEqual(self.go(smokes=[FAIL] * 3), 1)
        self.assert_left("smoke ma ❌ po wdrożeniu")

    def test_stack_down_after_a_migration_never_rolls_back(self):
        out = "pve-op: files installed, then not running after 60 s: app; previous files in x"
        self.assertEqual(self.go(ops={"app-deploy": (1, out)}), 1)
        self.assert_left("zainstalował pliki")

    def test_unknown_state_after_a_dump_asks_the_owner(self):
        self.assertEqual(self.go(ops={"app-deploy": (124, wdroz.UNKNOWN_STATE)}), 1)
        self.assert_left(wdroz.UNKNOWN_STATE)
        # the cut output names no commit; a key without it would hide the next timeout's ask
        self.assertIn("commita `abcdef123456`", self.asks[0])
        self.assertEqual(self.keys, ["wdroz-migracja-firefly-abcdef123456"])
        self.assertEqual(self.events[-1]["sha"], "abcdef123456")

    def test_linear_down_prints_the_whole_ask(self):
        self.assertEqual(self.go(smokes=[FAIL] * 3, linear=OSError("down")), 1)
        self.assert_left("smoke")
        self.assertIn(self.asks[0], self.err)

    def test_the_ask_has_the_owner_shape(self):
        self.go(smokes=[FAIL] * 3)
        tool = os.path.join(wdroz.HERE, *[".."] * 3, "engine", "pr-flow", "kod", "owner-inbox")
        r = subprocess.run([sys.executable, tool, "check", "-"], input=self.asks[0], capture_output=True,
                           text=True, encoding="utf-8")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_same_image_deploys_and_rolls_back_without_a_dump(self):
        """A script-only change keeps today's path."""
        self.assertEqual(self.go(repo=self.OLD, smokes=[FAIL] * 3 + [PASS]), 1)
        self.assertEqual(self.calls, ["app-diff", ("app-deploy", "abcdef123456", None), "app-rollback"])
        self.assertEqual(self.asks, [])

    def test_renowacja_dumps_an_auto_stack_only_before_a_new_image(self):
        """HOM-1991 A2: a migrating stack back on `auto`, from renowacja's decision to the pve-op calls."""
        def run(argv, **_):
            self.args = argv[argv.index("-I") + 2:]
            return subprocess.CompletedProcess(argv, self.go(args=self.args, **self.kw), "", "")
        compose = [".ai/modules/firefly/kod/docker-compose.yml"]
        script = [".ai/modules/firefly/kod/eb_sync.py"]
        script_diff = {"app-diff": (0, self.DIFF.replace("docker-compose.yml", "eb_sync.py"))}
        cases = (({"files": compose, "renovate": True}, {}, ["--renovate", "firefly"],
                  ["app-diff", "dump", self.DEPLOY, "confirm"]),
                 ({"files": script, "inne": True, "renovate": False}, {"repo": self.OLD, "ops": script_diff},
                  ["firefly"], ["app-diff", ("app-deploy", "abcdef123456", None), "confirm"]))
        manual = {s: why for s, why in renowacja.RECZNE.items() if s != "firefly"}
        with mock.patch.object(renowacja, "RECZNE", manual), \
                mock.patch.object(renowacja, "AUTO", renowacja.AUTO | {"firefly"}), \
                mock.patch.object(renowacja, "SCALENIA", renowacja.SCALENIA | {"firefly"}):
            for entry, kw, args, calls in cases:
                with self.subTest(args):
                    self.kw = {"smokes": [PASS], **kw}
                    self.assertEqual(renowacja.tryb("firefly", entry), ("wdroz", None))
                    with mock.patch.object(renowacja.subprocess, "run", side_effect=run):
                        rc, _ = renowacja.wdroz("firefly", renovate=entry["renovate"])
                    self.assertEqual((rc, self.args, self.calls), (0, args, calls))

    def test_renowacja_holds_a_left_stack_on_the_one_ask_of_wdroz(self):
        """HOM-2059 A2: after leave() no second ask, no old-version advice, no revert PR."""
        def run(argv, **_):
            rc = self.go(args=argv[argv.index("-I") + 2:], **self.kw)
            return subprocess.CompletedProcess(argv, rc, "", self.err)
        entry = {"prs": ["7"], "commits": ["c1"], "renovate": True, "files": [".ai/modules/firefly/kod/docker-compose.yml"]}
        down = {"ops": {"app-deploy": (124, f"wdroz: app-deploy: {wdroz.UNKNOWN_STATE}")}}
        ask = ("HOM-77", "https://l/HOM-77")
        now = datetime.datetime(2026, 12, 25, 10, 5)
        for name, kw, held, link in (
                ("smoke", {"smokes": [FAIL] * 3, "linear": ask}, *ask),
                ("unknown state", {**down, "linear": ask}, *ask),
                ("Linear down", {"smokes": [FAIL] * 3, "linear": OSError("down")}, renowacja.NO_ISSUE,
                 "Linear niedostępny")):
            with self.subTest(name), tempfile.TemporaryDirectory() as state, \
                    mock.patch.object(renowacja, "STATE_DIR", state), \
                    mock.patch.object(renowacja, "clock", return_value=now), \
                    mock.patch.object(renowacja, "zamknij_prosby"), \
                    mock.patch.object(renowacja, "prosby_jev"), \
                    mock.patch.object(renowacja, "jev_pass"), \
                    mock.patch.object(renowacja, "new_commits", return_value=([], "head")), \
                    mock.patch.object(renowacja, "collect", return_value={"firefly": dict(entry)}), \
                    mock.patch.object(renowacja, "tryb", return_value=("wdroz", None)), \
                    mock.patch.object(renowacja, "confirm"), \
                    mock.patch.object(renowacja, "comment") as comment, \
                    mock.patch.object(renowacja, "revert_pr") as revert, \
                    mock.patch.object(renowacja, "linear_issue") as second, \
                    mock.patch.object(renowacja.subprocess, "run", side_effect=run), \
                    redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
                renowacja.save({"ostatni": "old", "czeka": {}, "wstrzymane": {}})
                self.kw = kw
                self.assertEqual(renowacja.one_pass(now), 0)
                self.assertEqual(renowacja.load()["wstrzymane"], {"firefly": held})
                self.assertEqual(renowacja.load()["czeka"], {})
                self.assertEqual(len(self.asks), 1)
                second.assert_not_called()
                revert.assert_not_called()
                body = comment.call_args[0][1]
                self.assertIn(link, body)
                self.assertIn("niczego nie cofnięto", body.split("<details>")[0])
                self.assertNotIn("starą wersję", body)

    def test_refused_deploy_after_a_dump_is_not_a_migration(self):
        self.assertEqual(self.go(ops={"app-deploy": (3, "pve-op: denied")}), 3)
        self.assertEqual((self.calls, self.asks), (["app-diff", "dump", self.DEPLOY], []))

    def test_failed_confirm_is_only_a_warning(self):
        self.assertEqual(self.go(smokes=[PASS], confirm=(1, "x")), 0)
        self.assertIn("ostatni dobry stan", self.err)

    def test_dump_leaves_time_for_the_deploy_and_a_smoke_pass(self):
        self.assertLessEqual(wdroz.DUMP_TIMEOUT + wdroz.SSH_TIMEOUT + wdroz.PASS_MAX, wdroz.BUDGET)


class OpMode(unittest.TestCase):
    """HOM-625: with WDROZ_SSH_HOST=docker-op CT 101 checks use ct101-op words, no shell."""

    def test_health_and_probe(self):
        with mock.patch.object(wdroz, "ssh_host", return_value="docker-op"), \
                mock.patch.object(wdroz, "docker", return_value=(0, "paperless-webserver-1\tUp 2 hours")) as d:
            self.assertEqual(wdroz.health("paperless")["result"], "PASS")
            self.assertEqual(wdroz.probe("paperless")["result"], "PASS")
        self.assertEqual([c.args[0] for c in d.call_args_list], [["ps", "paperless"], ["sonda", "paperless"]])

    def test_rollback_path_sends_only_ct101_op_words(self):
        """HOM-1927: a smoke FAIL rolls back over pve-op; every CT 101 call stays a ct101-op word."""
        called = []

        def pve_op(op, s, *_, **__):
            called.append(op)
            return {"app-diff": (0, Migration.DIFF), "app-deploy": (0, INSTALLED), "app-rollback": (0, "rolled back")}.get(op, (0, ""))
        with mock.patch.object(wdroz, "ssh_host", return_value="docker-op"), \
                mock.patch.object(wdroz, "ledger"), \
                mock.patch.object(wdroz, "new_image", return_value=False), \
                mock.patch.object(wdroz, "pve_op", side_effect=pve_op), \
                mock.patch.object(wdroz, "docker", return_value=(0, "paperless-webserver-1\tUp 2 hours")) as d, \
                mock.patch.object(wdroz.smoke, "run", side_effect=[FAIL] * 3 + [PASS]), \
                mock.patch.object(wdroz.time, "sleep"), \
                redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            self.assertEqual(wdroz.main(["paperless"]), 1)
        self.assertEqual(called, ["app-diff", "app-deploy", "app-rollback"])
        self.assertTrue(d.call_args_list)
        self.assertEqual({c.args[0][0] for c in d.call_args_list} - {"ps", "sonda", "inspect"}, set())


if __name__ == "__main__":
    unittest.main()
