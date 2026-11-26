#!/usr/bin/env python3
"""Tests for recenzja-przed-koncem.py (HOM-597). Run: python3 .claude/hooks/test_recenzja_przed_koncem.py"""
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

HOOK = os.path.join(os.path.dirname(os.path.abspath(__file__)), "recenzja-przed-koncem.py")
spec = importlib.util.spec_from_file_location("recenzja", HOOK)
rk = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rk)

SHA = "a" * 40
OTHER = "b" * 40


def marker(sha, verdict="pass"):
    return "<!-- cezar-pr-review run=r1 sha=%s verdict=%s -->\n**Recenzja**" % (sha, verdict)


class DecideTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.p = [
            mock.patch.object(rk, "STATE_DIR", self.tmp.name),
            mock.patch.object(rk, "STATE", os.path.join(self.tmp.name, "seen.json")),
            mock.patch.dict(os.environ, {k: "" for k in rk.CEZAR_ENV}),
        ]
        for p in self.p:
            p.start()
        self.branch = "worktree-hom-1"
        self.pr = (612, SHA)
        self.comments = []
        self.calls = []

        def fake_run(cmd, cwd=None, timeout=15):
            self.calls.append(cmd)
            if cmd[0] == "git":
                return self.branch + "\n"
            if cmd[1:3] == ["pr", "list"]:
                return json.dumps([{"number": self.pr[0], "headRefOid": self.pr[1]}] if self.pr else [])
            if cmd[1:3] == ["pr", "view"]:
                return json.dumps(self.comments)
            raise AssertionError(cmd)

        self.p.append(mock.patch.object(rk, "run", fake_run))
        self.p[-1].start()

    def tearDown(self):
        for p in self.p:
            p.stop()
        self.tmp.cleanup()

    def decide(self, **kw):
        data = {"session_id": "s1", "cwd": "/x", "stop_hook_active": False}
        data.update(kw)
        return rk.decide(data, 1000.0)

    def test_blocks_unreviewed_pr_once_per_sha(self):
        out = self.decide()
        self.assertEqual(out["decision"], "block")
        self.assertIn("PR #612", out["reason"])
        self.assertIn("scripts/agent/pr-review 612", out["reason"])
        self.assertIsNone(self.decide())  # same session + SHA: let it end

    def test_new_sha_blocks_again(self):
        self.decide()
        self.pr = (612, OTHER)
        self.assertEqual(self.decide()["decision"], "block")

    def test_review_for_head_lets_stop_through(self):
        self.comments = [marker(SHA, "fail")]
        self.assertIsNone(self.decide())

    def test_orca_review_for_head_lets_stop_through(self):  # HOM-659
        self.comments = ["<!-- orca-pr-review run=0123456789ab sha=%s verdict=pass -->" % SHA]
        self.assertIsNone(self.decide())

    def test_second_review_alone_does_not_count(self):
        self.comments = ["<!-- orca-pr-review-b run=0123456789ab sha=%s verdict=pass -->" % SHA]
        self.assertEqual(self.decide()["decision"], "block")

    def test_review_for_old_sha_does_not_count(self):
        self.comments = [marker(OTHER)]
        self.assertEqual(self.decide()["decision"], "block")

    def test_no_open_pr(self):
        self.pr = None
        self.assertIsNone(self.decide())

    def test_stop_hook_active(self):
        self.assertIsNone(self.decide(stop_hook_active=True))
        self.assertEqual(self.calls, [])

    def test_skipped_branches(self):
        for b in ("main", "", "renovate/foo-1.x"):
            self.branch = b
            self.assertIsNone(self.decide(), b)

    def test_cezar_session_skipped(self):
        with mock.patch.dict(os.environ, {"CEZ_REMOTE": "1"}):
            self.assertIsNone(self.decide())
        self.assertEqual(self.calls, [])


class MainTest(unittest.TestCase):
    def test_error_lets_stop_through(self):
        env = dict(os.environ, RECENZJA_GH="/nonexistent/gh")
        with tempfile.TemporaryDirectory() as d:
            subprocess.run(["git", "init", "-q", "-b", "worktree-x", d], check=True)
            env["RECENZJA_DIR"] = d
            r = subprocess.run([sys.executable, HOOK], input=json.dumps({"cwd": d, "session_id": "s"}),
                               capture_output=True, text=True, env=env, timeout=30)
        self.assertEqual(r.returncode, 0)
        self.assertEqual(r.stdout.strip(), "")

    def test_bad_input(self):
        r = subprocess.run([sys.executable, HOOK], input="not json", capture_output=True, text=True, timeout=30)
        self.assertEqual((r.returncode, r.stdout), (0, ""))


if __name__ == "__main__":
    unittest.main()
