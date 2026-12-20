#!/usr/bin/env python3
"""Tests of sprzataj (HOM-648): worktree and branch cleanup after a task is closed.

The decisions are pure (`plan`), checked on hand-made state; one end-to-end test runs
on a throwaway git repo with a bare `origin`."""
import importlib.machinery
import importlib.util
import os
import subprocess
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
_loader = importlib.machinery.SourceFileLoader("sprzataj", os.path.join(HERE, "sprzataj"))
sp = importlib.util.module_from_spec(importlib.util.spec_from_loader("sprzataj", _loader))  # type: ignore[arg-type]
_loader.exec_module(sp)


def state(**kw):
    s = {"prs": [], "worktrees": [], "local": {}, "remote": {}, "issues": {},
         "main": "m0", "protect": set(), "ancestors": set()}
    s.update(kw)
    return s


def anc(pairs):
    pairs = set(pairs)
    return lambda a, b: a == b or (a, b) in pairs


def actions(st, issue=None, mode="wszystko"):
    out = sp.plan(st["prs"], st["worktrees"], st["local"], st["remote"], st["issues"],
                  st["main"], st["protect"], anc(st["ancestors"]), issue=issue, mode=mode)
    return {(a["co"], a["cel"]): a["decyzja"] for a in out}


def wt(path, branch, head, clean=True, active=False, locked=False):
    return {"path": path, "branch": branch, "head": head, "clean": clean,
            "active": active, "locked": locked}


class PlanTests(unittest.TestCase):
    """A1, A3: what is removed and what stays."""

    def test_merged_clean_pushed_is_removed(self):
        st = state(prs=[{"number": 5, "headRefName": "hom-1-a", "state": "MERGED", "headRefOid": "s1"}],
                   worktrees=[wt("/w/hom-1", "hom-1-a", "s1")], local={"hom-1-a": "s1"},
                   remote={"hom-1-a": "s1"})
        a = actions(st, issue="HOM-1", mode="zadanie")
        self.assertEqual(a[("worktree", "/w/hom-1")], "usun")
        self.assertEqual(a[("lokalna", "hom-1-a")], "usun")
        self.assertEqual(a[("zdalna", "hom-1-a")], "usun")

    def test_dirty_worktree_is_reported_and_kept(self):
        st = state(prs=[{"number": 5, "headRefName": "hom-1-a", "state": "MERGED", "headRefOid": "s1"}],
                   worktrees=[wt("/w/hom-1", "hom-1-a", "s1", clean=False)], local={"hom-1-a": "s1"})
        a = actions(st, issue="HOM-1", mode="zadanie")
        self.assertEqual(a[("worktree", "/w/hom-1")], "zostaw: brudny")
        self.assertEqual(a[("lokalna", "hom-1-a")], "zostaw: brudny worktree")

    def test_commits_after_pr_are_kept(self):
        st = state(prs=[{"number": 5, "headRefName": "hom-1-a", "state": "MERGED", "headRefOid": "s1"}],
                   worktrees=[wt("/w/hom-1", "hom-1-a", "s2")], local={"hom-1-a": "s2"})
        a = actions(st, issue="HOM-1", mode="zadanie")
        self.assertTrue(a[("lokalna", "hom-1-a")].startswith("zostaw: commity po PR #5"))
        self.assertTrue(a[("worktree", "/w/hom-1")].startswith("zostaw"))

    def test_main_merged_after_pr_is_not_new_work(self):
        pr = [{"number": 5, "headRefName": "hom-1-a", "state": "MERGED", "headRefOid": "s1"}]
        st = state(prs=pr, local={"hom-1-a": "s2", "hom-1-b": "s3"})
        out = sp.plan(st["prs"], [], {"hom-1-a": "s2"}, {}, {}, "m0", set(), anc(set()),
                      covered=lambda tip, head: tip == "s2")
        self.assertEqual(out[0]["decyzja"], "usun")

    def test_open_pr_is_kept(self):
        st = state(prs=[{"number": 5, "headRefName": "hom-1-a", "state": "CLOSED", "headRefOid": "s0"},
                        {"number": 6, "headRefName": "hom-1-a", "state": "OPEN", "headRefOid": "s1"}],
                   local={"hom-1-a": "s1"}, remote={"hom-1-a": "s1"})
        a = actions(st)
        self.assertEqual(a[("lokalna", "hom-1-a")], "zostaw: otwarty PR #6")
        self.assertEqual(a[("zdalna", "hom-1-a")], "zostaw: otwarty PR #6")

    def test_active_and_protected_worktrees_stay(self):
        pr = [{"number": 5, "headRefName": "hom-1-a", "state": "MERGED", "headRefOid": "s1"}]
        st = state(prs=pr, worktrees=[wt("/w/a", "hom-1-a", "s1", active=True),
                                      wt("/w/main-ro", None, "m0")],
                   local={"hom-1-a": "s1"}, protect={"/w/main-ro"})
        a = actions(st)
        self.assertEqual(a[("worktree", "/w/a")], "zostaw: w użyciu")
        self.assertEqual(a[("worktree", "/w/main-ro")], "zostaw: chroniony")
        self.assertEqual(a[("lokalna", "hom-1-a")], "zostaw: worktree zostaje")

    def test_issue_scope(self):
        pr = [{"number": 5, "headRefName": "hom-2-b", "state": "MERGED", "headRefOid": "s1"}]
        st = state(prs=pr, local={"hom-2-b": "s1"})
        self.assertNotIn(("lokalna", "hom-2-b"), actions(st, issue="HOM-1", mode="zadanie"))
        self.assertNotIn(("lokalna", "hom-20-b"), actions(state(local={"hom-20-b": "x"}),
                                                          issue="HOM-2", mode="zadanie"))

    def test_no_pr_branch(self):
        st = state(local={"hom-3-a": "s1", "hom-4-a": "s2", "hom-5-a": "s3"},
                   issues={"HOM-3": "completed", "HOM-4": "started", "HOM-5": "completed"},
                   ancestors={("s1", "m0")})
        a = actions(st)
        self.assertEqual(a[("lokalna", "hom-3-a")], "usun")          # in origin/main
        self.assertEqual(a[("lokalna", "hom-4-a")], "zostaw: zadanie w toku")
        self.assertEqual(a[("lokalna", "hom-5-a")], "zostaw: bez PR, nie w main")

    def test_pushed_under_other_name(self):
        pr = [{"number": 9, "headRefName": "hom-12-x", "state": "MERGED", "headRefOid": "s7"}]
        st = state(prs=pr, worktrees=[wt("/w/hom-12", "worktree-hom-12", "s7")],
                   local={"worktree-hom-12": "s7", "worktree-hom-13": "s8"},
                   issues={"HOM-12": "completed", "HOM-13": "completed"})
        a = actions(st)
        self.assertEqual(a[("worktree", "/w/hom-12")], "usun")
        self.assertEqual(a[("lokalna", "worktree-hom-12")], "usun")
        self.assertEqual(a[("lokalna", "worktree-hom-13")], "zostaw: bez PR, nie w main")

    def test_detached_worktree(self):
        st = state(worktrees=[wt("/w/d1", None, "s1"), wt("/w/d2", None, "s9")],
                   ancestors={("s1", "m0")})
        a = actions(st)
        self.assertEqual(a[("worktree", "/w/d1")], "usun")
        self.assertEqual(a[("worktree", "/w/d2")], "zostaw: odłączony, nie w main")


class ClosedPrTests(unittest.TestCase):
    """A2: a PR closed without merge loses its remote branch."""

    def test_closed_unmerged_remote_is_removed(self):
        st = state(prs=[{"number": 7, "headRefName": "hom-8-x", "state": "CLOSED", "headRefOid": "s1"}],
                   remote={"hom-8-x": "s1", "hom-9-y": "s2"}, issues={"HOM-8": "completed"})
        a = actions(st, mode="zdalne")
        self.assertEqual(a[("zdalna", "hom-8-x")], "usun")
        self.assertNotIn(("zdalna", "hom-9-y"), a)   # no PR: zdalne leaves it alone

    def test_closed_unmerged_stays_in_zadanie(self):
        """handoff runs while the task goes on: its closed PR branch may be reopened."""
        st = state(prs=[{"number": 7, "headRefName": "hom-8-x", "state": "CLOSED", "headRefOid": "s1"}],
                   local={"hom-8-x": "s1"}, remote={"hom-8-x": "s1"})
        a = actions(st, issue="HOM-8", mode="zadanie")
        self.assertEqual(a[("lokalna", "hom-8-x")], "zostaw: PR zamknięty bez scalenia")
        self.assertEqual(a[("zdalna", "hom-8-x")], "zostaw: PR zamknięty bez scalenia")

    def test_closed_unmerged_of_started_issue_stays_in_wszystko(self):
        st = state(prs=[{"number": 7, "headRefName": "hom-8-x", "state": "CLOSED", "headRefOid": "s1"}],
                   remote={"hom-8-x": "s1"}, issues={"HOM-8": "started"})
        self.assertEqual(actions(st)[("zdalna", "hom-8-x")], "zostaw: zadanie w toku")
        self.assertEqual(actions(st, mode="zdalne")[("zdalna", "hom-8-x")], "usun")


class NameTests(unittest.TestCase):
    """A4: the default Claude Code worktree branch name is not a task branch name."""

    def test_issue_of(self):
        self.assertEqual(sp.issue_of("hom-648-sprzatanie"), "HOM-648")
        self.assertEqual(sp.issue_of("worktree-hom-12"), "HOM-12")
        self.assertEqual(sp.issue_of("owner/hom-3-x"), "HOM-3")
        self.assertIsNone(sp.issue_of("renovate/x"))

    def test_bad_name(self):
        self.assertTrue(sp.zla_nazwa("worktree-hom-12"))
        self.assertFalse(sp.zla_nazwa("hom-12-opis"))


def git(cwd, *args):
    return subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, check=True).stdout.strip()


class BusyTests(unittest.TestCase):
    """A worktree a live session uses stays: a process cwd inside, or HEAD moved < N h."""

    def setUp(self):
        self.d = tempfile.TemporaryDirectory()
        self.repo = os.path.join(self.d.name, "r")
        git(self.d.name, "init", "-q", "-b", "main", self.repo)
        git(self.repo, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "--allow-empty", "-m", "c0")
        self.logs = os.path.join(self.repo, ".git", "logs", "HEAD")
        self.head = os.path.join(self.repo, ".git", "HEAD")

    def tearDown(self):
        self.d.cleanup()

    def age(self, seconds):
        t = sp.time.time() - seconds
        for f in (self.logs, self.head):
            os.utime(f, (t, t))

    def test_threshold_boundary(self):
        self.age(2 * 3600 - 60)
        self.assertTrue(sp.is_busy(self.repo, set(), 2))      # just under 2 h
        self.age(2 * 3600)
        self.assertFalse(sp.is_busy(self.repo, set(), 2))     # equal: not busy
        self.age(2 * 3600 + 60)
        self.assertFalse(sp.is_busy(self.repo, set(), 2))     # just over

    def test_zero_hours_only_cwd(self):
        self.age(0)
        self.assertFalse(sp.is_busy(self.repo, set(), 0))

    def test_process_cwd_inside(self):
        self.age(10 * 3600)
        self.assertTrue(sp.is_busy(self.repo, {os.path.join(self.repo, "sub")}, 2))
        self.assertTrue(sp.is_busy(self.repo, {self.repo}, 0))
        self.assertFalse(sp.is_busy(self.repo, {self.repo + "-inny"}, 2))  # prefix, other dir


class GitTests(unittest.TestCase):
    """End to end on a throwaway repo: merged PR → worktree and both branches go."""

    def test_run_removes_merged(self):
        with tempfile.TemporaryDirectory() as d:
            origin, repo = os.path.join(d, "o.git"), os.path.join(d, "r")
            git(d, "init", "-q", "--bare", "-b", "main", origin)
            git(d, "clone", "-q", origin, repo)
            git(repo, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "--allow-empty", "-m", "c0")
            git(repo, "push", "-q", "origin", "main")
            wtp = os.path.join(repo, ".claude", "worktrees", "hom-1")
            dirty = os.path.join(repo, ".claude", "worktrees", "hom-2")
            git(repo, "worktree", "add", "-q", "-b", "hom-1-a", wtp, "origin/main")
            git(repo, "worktree", "add", "-q", "-b", "hom-2-a", dirty, "origin/main")
            for p, b in ((wtp, "hom-1-a"), (dirty, "hom-2-a")):
                git(p, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "--allow-empty", "-m", b)
                git(p, "push", "-q", "-u", "origin", b)
            with open(os.path.join(dirty, "x"), "w") as f:
                f.write("x")
            prs = [{"number": 1, "headRefName": "hom-1-a", "state": "MERGED",
                    "headRefOid": git(wtp, "rev-parse", "HEAD")},
                   {"number": 2, "headRefName": "hom-2-a", "state": "MERGED",
                    "headRefOid": git(dirty, "rev-parse", "HEAD")}]
            rc, out = sp.run(repo, prs, {}, mode="wszystko", wykonaj=True, active_hours=0)
            self.assertEqual(rc, 0, out)
            self.assertFalse(os.path.exists(wtp), out)
            self.assertTrue(os.path.exists(dirty), out)
            self.assertNotIn("hom-1-a", git(repo, "branch"))
            self.assertIn("hom-2-a", git(repo, "branch"))
            self.assertNotIn("hom-1-a", git(repo, "ls-remote", "--heads", "origin"))
            self.assertIn("brudny", out)

    def setup_repo(self, d):
        origin, repo = os.path.join(d, "o.git"), os.path.join(d, "r")
        git(d, "init", "-q", "--bare", "-b", "main", origin)
        git(d, "clone", "-q", origin, repo)
        git(repo, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "--allow-empty", "-m", "c0")
        git(repo, "push", "-q", "origin", "main")
        return origin, repo

    def merged(self, repo, path, branch):
        git(repo, "worktree", "add", "-q", "-b", branch, path, "origin/main")
        git(path, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "--allow-empty", "-m", branch)
        git(path, "push", "-q", "-u", "origin", branch)
        return {"number": len(branch), "headRefName": branch, "state": "MERGED",
                "headRefOid": git(path, "rev-parse", "HEAD")}

    def test_nested_dirty_worktree_survives(self):
        """B2 (#778): a clean merged worktree that holds another worktree stays with it."""
        with tempfile.TemporaryDirectory() as d:
            _, repo = self.setup_repo(d)
            outer = os.path.join(repo, ".claude", "worktrees", "hom-1")
            inner = os.path.join(outer, ".claude", "worktrees", "hom-3")
            prs = [self.merged(repo, outer, "hom-1-a")]
            git(repo, "worktree", "add", "-q", "-b", "hom-3-a", inner, "origin/main")
            with open(os.path.join(inner, "praca"), "w") as f:
                f.write("x")
            rc, out = sp.run(repo, prs, {}, mode="wszystko", wykonaj=True, active_hours=0)
            self.assertTrue(os.path.exists(os.path.join(inner, "praca")), out)
            self.assertIn("zawiera inny worktree", out)

    def test_failed_fetch_keeps_remote(self):
        """B2 (#778): after a failed fetch no remote branch is deleted from stale refs."""
        with tempfile.TemporaryDirectory() as d:
            origin, repo = self.setup_repo(d)
            prs = [self.merged(repo, os.path.join(d, "w1"), "hom-1-a")]
            git(repo, "remote", "set-url", "origin", os.path.join(d, "brak.git"))
            rc, out = sp.run(repo, prs, {}, mode="zdalne", wykonaj=True, active_hours=0)
            self.assertIn("hom-1-a", git(origin, "branch"), out)
            self.assertIn("fetch nieudany", out)

    def test_lease_keeps_branch_pushed_since(self):
        """B2 (#778): a remote branch that moved after the plan's refs is not deleted."""
        with tempfile.TemporaryDirectory() as d:
            origin, repo = self.setup_repo(d)
            w1 = os.path.join(d, "w1")
            prs = [self.merged(repo, w1, "hom-1-a")]
            other = os.path.join(d, "inny")
            git(d, "clone", "-q", "-b", "hom-1-a", origin, other)
            git(other, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "--allow-empty", "-m", "nowe")
            git(other, "push", "-q", "origin", "hom-1-a")
            rc, out = sp.run(repo, prs, {}, mode="zdalne", wykonaj=True, active_hours=0, fetch=False)
            self.assertEqual(rc, 1, out)
            self.assertIn("hom-1-a", git(origin, "branch"), out)


if __name__ == "__main__":
    unittest.main()
