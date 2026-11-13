#!/usr/bin/env python3
"""Tests for scripts/smoke/renowacja.py (HOM-213). Run: python3 scripts/smoke/test_renowacja.py"""
import datetime as dt
import io
import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import renowacja as r  # noqa: E402

DAY = dt.datetime(2026, 11, 14, 10, 5)


def commit(sha, msg, bot=True):
    who = r.BOT if bot else "pawellinkshell"
    return {"sha": sha, "author": {"login": who}, "commit": {"message": msg, "author": {"name": who}}}


class FakeGH:
    """main history (newest first) + files per commit; records POSTs."""

    def __init__(self, history, files):
        self.history, self.files, self.posts = history, files, []

    def __call__(self, path, method="GET", fields=None):
        if method != "GET":
            self.posts.append((method, path, fields))
            return {"html_url": "https://github.com/x/pull/999"}
        if path.startswith(f"repos/{r.REPO}/commits?"):
            return self.history
        if path.startswith(f"repos/{r.REPO}/commits/"):
            sha = path.rsplit("/", 1)[1]
            return {"files": [{"filename": f} for f in self.files[sha]],
                    "parents": [{"sha": "parent"}]}
        if path.startswith(f"repos/{r.REPO}/contents/"):
            return {"sha": "blob", "content": "eA=="}
        raise AssertionError(path)

    def comments(self):
        return [(p.split("/")[-2], f["body"]) for m, p, f in self.posts if p.endswith("/comments")]


class Pass(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        p = mock.patch.object(r, "STATE_DIR", self.tmp.name)
        p.start()
        self.addCleanup(p.stop)

    def state(self, **kw):
        s = {"ostatni": "old", "czeka": {}, "wstrzymane": {}}
        s.update(kw)
        r.save(s)

    def go(self, history, files, wdroz=(0, "ok"), now=DAY, linear_open=True):
        fake = FakeGH(history, files)
        calls = []

        def fake_wdroz(stack):
            calls.append(stack)
            return wdroz
        with mock.patch.object(r, "gh", side_effect=fake), \
                mock.patch.object(r, "wdroz", side_effect=fake_wdroz), \
                mock.patch.object(r, "linear_issue", return_value=("HOM-900", "https://l/HOM-900")) as li, \
                mock.patch.object(r, "linear_open", return_value=linear_open), \
                redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            rc = r.one_pass(now)
        self.linear = li
        return rc, calls, fake, r.load()

    def test_backup_window_does_nothing(self):
        self.state()
        for t in (dt.datetime(2026, 11, 14, 1, 30), dt.datetime(2026, 11, 14, 4, 59)):
            rc, calls, fake, st = self.go([commit("a", "x (#1)")], {"a": []}, now=t)
            self.assertEqual((rc, calls, fake.posts, st["ostatni"]), (0, [], [], "old"))

    def test_first_pass_only_records_head(self):
        rc, calls, fake, st = self.go([commit("h", "x")], {})
        self.assertEqual((calls, st["ostatni"]), ([], "h"))

    def test_renovate_merge_deploys_once_per_stack_and_comments(self):
        self.state()
        hist = [commit("c3", "Aktualizacje: b (#12)"), commit("c2", "zwykły (#11)", bot=False),
                commit("c1", "Aktualizacje: a (#10)"), commit("old", "")]
        files = {"c1": ["deploy/homepage/docker-compose.yml"],
                 "c3": ["deploy/homepage/docker-compose.yml"], "c2": ["docs/x.md"]}
        rc, calls, fake, st = self.go(hist, files)
        self.assertEqual(calls, ["homepage"])
        self.assertEqual([n for n, _ in fake.comments()], ["10", "12"])
        self.assertTrue(all(b.startswith("✅") for _, b in fake.comments()))
        self.assertEqual((st["ostatni"], st["czeka"]), ("c3", {}))

    def test_manual_stacks_and_built_images_are_not_deployed(self):
        self.state()
        hist = [commit("c2", "y (#21)"), commit("c1", "x (#20)"), commit("old", "")]
        files = {"c1": ["deploy/immich/docker-compose.yml"],
                 "c2": ["deploy/poczta/Dockerfile", "deploy/poczta/docker-compose.yml"]}
        rc, calls, fake, st = self.go(hist, files)
        self.assertEqual(calls, [])
        bodies = dict(fake.comments())
        self.assertIn("poza `[apps]`", bodies["20"])
        self.assertIn("deploy/poczta/Dockerfile", bodies["21"])

    def test_busy_pve_op_keeps_stack_pending(self):
        self.state()
        hist = [commit("c1", "x (#30)"), commit("old", "")]
        rc, calls, fake, st = self.go(hist, {"c1": ["deploy/jellyfin/docker-compose.yml"]},
                                      wdroz=(3, "denied: another pve-op operation is running"))
        self.assertEqual((calls, fake.posts), (["jellyfin"], []))
        self.assertEqual(st["czeka"]["jellyfin"]["prs"], [30])
        rc, calls, fake, st = self.go([commit("c1", "x (#30)")], {})
        self.assertEqual((calls, st["czeka"]), (["jellyfin"], {}))

    def test_failure_files_issue_revert_pr_and_holds_stack(self):
        self.state()
        out = "smoke ❌\nwdroz: smoke ma ❌ po wdrożeniu → wycofuję"
        hist = [commit("c1", "x (#40)"), commit("old", "")]
        rc, calls, fake, st = self.go(hist, {"c1": ["deploy/paperless/docker-compose.yml"]},
                                      wdroz=(1, out))
        self.assertEqual(st["wstrzymane"], {"paperless": "HOM-900"})
        title, desc, ask = self.linear.call_args[0]
        self.assertTrue(ask.startswith("**Dla właściciela**"))
        for part in ("**Co:**", "**Po co:**", "**Kroki:**", "**Jak sprawdzić:**",
                     "**Co agent zrobi potem:**"):
            self.assertIn(part, ask)
        self.assertIn("https://github.com/x/pull/999", ask)
        posts = [p for _, p, _ in fake.posts]
        self.assertIn(f"repos/{r.REPO}/git/refs", posts)
        self.assertIn(f"repos/{r.REPO}/pulls", posts)
        self.assertTrue(dict(fake.comments())["40"].startswith("❌"))
        # next Renovate merge for the held stack: comment only, no deploy
        hist = [commit("c2", "y (#41)"), commit("c1", "")]
        rc, calls, fake, st = self.go(hist, {"c2": ["deploy/paperless/docker-compose.yml"]})
        self.assertEqual(calls, [])
        self.assertTrue(dict(fake.comments())["41"].startswith("⏸️"))
        # Linear issue closed: hold ends, the next merge deploys
        hist = [commit("c3", "z (#42)"), commit("c2", "")]
        rc, calls, fake, st = self.go(hist, {"c3": ["deploy/paperless/docker-compose.yml"]},
                                      linear_open=False)
        self.assertEqual((calls, st["wstrzymane"]), (["paperless"], {}))

    def test_no_revert_pr_when_files_changed_since(self):
        entry = {"prs": [1], "commits": ["c1"], "files": []}
        fake = FakeGH([], {"c1": ["deploy/homepage/docker-compose.yml"]})
        shas = iter(["new", "old"])
        orig = fake.__call__

        def gh(path, method="GET", fields=None):
            if "/contents/" in path and method == "GET":
                return {"sha": next(shas), "content": ""}
            return orig(path, method, fields)
        with mock.patch.object(r, "gh", side_effect=gh):
            self.assertIsNone(r.revert_pr("homepage", entry, "head", False))
        self.assertIsNone(r.revert_pr("homepage", {"commits": ["a", "b"]}, "head", False))

    def test_pr_number(self):
        self.assertEqual(r.pr_number("Aktualizacje: Update Immich to v3.4.1 (#189)\n\nbody"), 189)
        self.assertIsNone(r.pr_number("Merge branch main"))
        self.assertIsNone(r.pr_number(""))

    def test_state_file_is_json(self):
        self.state(czeka={"x": {"prs": [1], "commits": ["a"], "files": []}})
        with open(os.path.join(self.tmp.name, "stan.json"), encoding="utf-8") as f:
            self.assertEqual(json.load(f)["czeka"]["x"]["prs"], [1])


if __name__ == "__main__":
    unittest.main()
