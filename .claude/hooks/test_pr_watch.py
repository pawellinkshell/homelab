#!/usr/bin/env python3
"""Tests for pr-watch.py (HOM-197). Run: python3 .claude/hooks/test_pr_watch.py"""
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest

HOOK = os.path.join(os.path.dirname(os.path.abspath(__file__)), "pr-watch.py")
spec = importlib.util.spec_from_file_location("pr_watch", HOOK)
pw = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pw)


def git(*args, cwd):
    subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True)


def state(seq, mergeable, branch="b1", number=7, last="#9 (Docs)"):
    return {"seq": seq, "last_merge": last, "main": "m%d" % seq,
            "prs": {branch: {"number": number, "title": "X (HOM-1)", "mergeable": mergeable, "author": "me"}}}


class NoteTest(unittest.TestCase):
    def test_ci_note_once_per_sha(self):
        notes = {"b1": {"pr": 7, "sha": "a" * 40, "run": 11, "log": "E: boom"}}
        note, mark = pw.ci_note(notes, {}, "b1")
        self.assertIn("CI is red on your PR #7", note)
        self.assertIn("E: boom", note)
        self.assertEqual(mark, "a" * 40)
        self.assertEqual(pw.ci_note(notes, {"b1#ci": "a" * 40}, "b1"), (None, None))
        self.assertEqual(pw.ci_note(notes, {}, "other"), (None, None))
        self.assertEqual(pw.ci_note({}, {}, "b1"), (None, None))

    def test_first_look_silent_unless_conflict(self):
        self.assertEqual(pw.pending_note(state(0, "MERGEABLE"), {}, "b1"), (None, "0:7:MERGEABLE"))
        note, mark = pw.pending_note(state(0, "CONFLICTING"), {}, "b1")
        self.assertIn("CONFLICTS", note)
        self.assertEqual(mark, "0:7:CONFLICTING")

    def test_each_merge_told_once(self):
        seen = {"b1": "0:7:MERGEABLE"}
        note, mark = pw.pending_note(state(1, "MERGEABLE"), seen, "b1")
        self.assertIn("PR #9 (Docs) was merged", note)
        self.assertIn("still merges cleanly", note)
        self.assertEqual(pw.pending_note(state(1, "MERGEABLE"), {"b1": mark}, "b1"), (None, None))

    def test_conflict_after_unknown(self):
        seen = {"b1": "0:7:MERGEABLE"}
        self.assertEqual(pw.pending_note(state(1, "UNKNOWN"), seen, "b1"), (None, None))
        note, _ = pw.pending_note(state(1, "CONFLICTING"), seen, "b1")
        self.assertIn("git merge origin/main", note)

    def test_resolved_conflict_is_silent(self):
        seen = {"b1": "1:7:CONFLICTING"}
        self.assertEqual(pw.pending_note(state(1, "MERGEABLE"), seen, "b1"), (None, "1:7:MERGEABLE"))

    def test_other_branch_or_no_pr(self):
        self.assertEqual(pw.pending_note(state(1, "CONFLICTING"), {}, "other"), (None, None))
        self.assertEqual(pw.pending_note({}, {}, "b1"), (None, None))


class NoFcntlTest(unittest.TestCase):
    """HOM-672: on Windows (no fcntl) the hook and the scan do nothing and exit 0."""

    def test_no_fcntl_is_a_no_op(self):
        saved = pw.fcntl
        calls = []
        saved_hook, saved_scan = pw.hook, pw.scan
        pw.fcntl = None
        pw.hook = lambda data, now: calls.append("hook")
        pw.scan = lambda now: calls.append("scan")
        try:
            self.assertEqual(pw.main(["pr-watch.py"]), 0)
            self.assertEqual(pw.main(["pr-watch.py", "scan"]), 0)
        finally:
            pw.fcntl, pw.hook, pw.scan = saved, saved_hook, saved_scan
        self.assertEqual(calls, [])


class OrphanTest(unittest.TestCase):
    def test_orphans(self):
        now = 10_000
        st = state(1, "CONFLICTING")
        st["prs"]["b2"] = {"number": 8, "title": "Y", "mergeable": "CONFLICTING", "author": "app/renovate"}
        st["prs"]["b3"] = {"number": 9, "title": "Z", "mergeable": "MERGEABLE", "author": "me"}
        self.assertEqual([b for b, _ in pw.orphans(st, {}, now)], ["b1"])
        self.assertEqual(pw.orphans(st, {"b1": {"ts": now - 60}}, now), [])  # live session
        st["handoffs"] = {"7": {"main": "m1", "ts": now - 60, "ok": True}}
        self.assertEqual(pw.orphans(st, {}, now), [])  # done for this main
        st["handoffs"] = {"7": {"main": "m1", "ts": now - 60, "ok": False}}
        self.assertEqual(pw.orphans(st, {}, now), [])  # refused: wait RETRY_MIN
        st["handoffs"]["7"]["ts"] = now - pw.RETRY_MIN * 60 - 1
        self.assertEqual(len(pw.orphans(st, {}, now)), 1)
        st["handoffs"] = {"7": {"main": "m0", "ts": now, "ok": True}}
        self.assertEqual(len(pw.orphans(st, {}, now)), 1)  # main moved again


class ProcessTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)  # HOM-850
        self.dir = os.path.join(self.tmp, "watch")
        self.origin = os.path.join(self.tmp, "origin.git")
        self.repo = os.path.join(self.tmp, "repo")
        git("init", "-q", "--bare", "-b", "main", self.origin, cwd=self.tmp)
        git("clone", "-q", self.origin, self.repo, cwd=self.tmp)
        git("-c", "user.email=t@t", "-c", "user.name=t", "commit", "-q", "--allow-empty", "-m", "a", cwd=self.repo)
        git("push", "-q", "origin", "HEAD:main", cwd=self.repo)
        git("checkout", "-q", "-b", "b1", cwd=self.repo)
        self.gh_out = os.path.join(self.tmp, "gh.json")
        self.calls = os.path.join(self.tmp, "handoff.calls")
        gh = os.path.join(self.tmp, "gh")
        with open(gh, "w") as f:
            f.write("#!/bin/sh\necho \"$*\" >> " + gh + ".calls\ncase \"$*\" in *merged*) echo '[{\"number\":9,\"title\":\"Docs\"}]';;"
                    " *) cat %s;; esac\n" % self.gh_out)
        handoff = os.path.join(self.tmp, "handoff")
        with open(handoff, "w") as f:
            f.write("#!/bin/sh\necho \"$@\" >> %s\nexit ${HANDOFF_RC:-0}\n" % self.calls)
        os.chmod(gh, 0o755)
        os.chmod(handoff, 0o755)
        self.env = dict(os.environ)
        self.env.update(HOME=self.tmp, PR_WATCH_DIR=self.dir, PR_WATCH_REPO=self.repo, PR_WATCH_GH=gh,
                        PR_WATCH_HANDOFF=handoff, PR_WATCH_NO_SCAN="1")

    def prs(self, mergeable, branch="b1", labels=()):
        with open(self.gh_out, "w") as f:
            json.dump([{"number": 7, "title": "Feature (HOM-197)", "headRefName": branch,
                        "mergeable": mergeable, "author": {"login": "me"},
                        "labels": [{"name": n} for n in labels]}], f)

    def scan(self, **env):
        r = subprocess.run([sys.executable, HOOK, "scan"], env=dict(self.env, **env), capture_output=True,
                           text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        with open(os.path.join(self.dir, "state.json")) as f:
            return json.load(f)

    def hook(self, sid="s1", cwd=None, env=None):
        payload = {"session_id": sid, "cwd": cwd or self.repo, "hook_event_name": "PostToolUse"}
        r = subprocess.run([sys.executable, HOOK], input=json.dumps(payload), capture_output=True, text=True,
                           env=env or self.env)
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout)["hookSpecificOutput"]["additionalContext"] if r.stdout.strip() else None

    def merge_to_main(self):
        other = os.path.join(self.tmp, "other%d" % time.time_ns())
        git("clone", "-q", self.origin, other, cwd=self.tmp)
        git("-c", "user.email=t@t", "-c", "user.name=t", "commit", "-q", "--allow-empty", "-m", "b", cwd=other)
        git("push", "-q", "origin", "HEAD:main", cwd=other)

    def test_merge_then_conflict_reaches_the_session(self):
        self.prs("MERGEABLE")
        self.assertEqual(self.scan().get("seq", 0), 0)
        self.assertIsNone(self.hook())  # first look, clean: silent
        self.merge_to_main()
        self.prs("CONFLICTING")
        st = self.scan()
        self.assertEqual((st["seq"], st["last_merge"]), (1, "#9 (Docs)"))
        note = self.hook()
        self.assertIn("PR #9 (Docs) was merged into main", note)
        self.assertIn("#7 now CONFLICTS", note)
        self.assertIsNone(self.hook())  # told once
        self.assertFalse(os.path.exists(self.calls))  # a live session watches b1: no handoff

    def test_orphan_conflict_is_handed_off_once(self):
        self.prs("MERGEABLE")
        self.scan()
        self.merge_to_main()
        self.prs("CONFLICTING")
        self.scan(HANDOFF_RC="6")  # refused (busy): retried later
        st = self.scan(HANDOFF_RC="6")
        self.assertFalse(st["handoffs"]["7"]["ok"])
        with open(self.calls) as f:
            self.assertEqual(len(f.readlines()), 1)
        hb = os.path.join(self.dir, "state.json")
        st["handoffs"]["7"]["ts"] -= pw.RETRY_MIN * 60 + 1
        with open(hb, "w") as f:
            json.dump(st, f)
        st = self.scan()
        self.assertTrue(st["handoffs"]["7"]["ok"])
        self.scan()
        with open(self.calls) as f:
            lines = f.readlines()
        self.assertEqual(len(lines), 2)
        self.assertIn("--model sonnet --issue HOM-197 --domain conflict Resolve the merge conflict in PR #7", lines[-1])
        # HOM-1884 A1: the form check gates the push itself, not only the run before the last commit
        self.assertIn("`python3 .ai/platform/engine/checks/kod/check_forma.py commits && git push`", lines[-1])

    def test_held_conflict_is_not_handed_off(self):
        # HOM-2207 A1: given a conflicting PR labelled `hold`, when the scan runs, no session starts
        self.prs("CONFLICTING", labels=["klasa:B", "hold"])
        self.scan()
        self.assertFalse(os.path.exists(self.calls))
        with open(os.path.join(self.tmp, "gh.calls")) as f:
            self.assertIn("labels", f.read())  # the query really asks for them
        self.prs("CONFLICTING", labels=["klasa:B"])
        path = os.path.join(self.dir, "state.json")
        st = pw.read_json(path, {})
        st["listed"] = 0
        pw.write_json(path, st)
        self.scan()  # label removed: the same main is handed off
        self.assertTrue(os.path.exists(self.calls))

    def test_hold_added_after_the_listing_stops_the_retry(self):
        # HOM-2207 A1: the retry of a refused handoff must read the labels again, not the cached list
        self.prs("CONFLICTING")
        st = self.scan(HANDOFF_RC="6")
        st["handoffs"]["7"]["ts"] -= pw.RETRY_MIN * 60 + 1
        pw.write_json(os.path.join(self.dir, "state.json"), st)
        self.prs("CONFLICTING", labels=["hold"])
        self.scan()
        with open(self.calls) as f:
            self.assertEqual(len(f.readlines()), 1)

    def test_conflict_prompt_forbids_a_merge_ask_without_review(self):
        # HOM-2207 A2: the conflict session leaves no merge ask without a PASS of the current head
        self.prs("CONFLICTING")
        self.scan()
        with open(self.calls) as f:
            prompt = f.read()
        self.assertIn("Leave no „Dla właściciela” merge ask", prompt)
        self.assertIn("unless „Orca review” is PASS on the PR's current head SHA", prompt)

    def test_red_ci_note_reaches_the_session_once(self):
        self.prs("MERGEABLE")
        self.scan()
        self.assertIsNone(self.hook())
        with open(os.path.join(self.dir, "ci-notes.json"), "w") as f:
            json.dump({"b1": {"pr": 7, "sha": "c" * 40, "run": 5, "log": "assert 1 == 2"}}, f)
        note = self.hook()
        self.assertIn("CI is red on your PR #7", note)
        self.assertIn("assert 1 == 2", note)
        self.assertIsNone(self.hook())  # once per head SHA
        self.assertIsNone(self.hook(sid="s1"))

    def test_main_checkout_fast_forwarded(self):
        git("checkout", "-q", "main", cwd=self.repo)
        self.prs("MERGEABLE")
        self.scan()
        self.merge_to_main()
        self.assertEqual(self.scan()["synced"], "ok")
        head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=self.repo, capture_output=True, text=True)
        remote = subprocess.run(["git", "ls-remote", "origin", "refs/heads/main"], cwd=self.repo,
                                capture_output=True, text=True)
        self.assertEqual(head.stdout.split()[0], remote.stdout.split()[0])
        with open(os.path.join(self.repo, "f"), "w") as f:
            f.write("x")
        git("add", "f", cwd=self.repo)
        self.merge_to_main()
        self.assertEqual(self.scan()["synced"], "dirty")

    def commit_file(self, repo, text):
        with open(os.path.join(repo, "f"), "w") as f:
            f.write(text)
        git("add", "f", cwd=repo)
        git("-c", "user.email=t@t", "-c", "user.name=t", "commit", "-q", "-m", text, cwd=repo)

    def test_main_moved_without_files_is_repaired(self):
        # HOM-720: given `main` checked out here, when a worktree session moves the ref with
        # `git update-ref refs/heads/main origin/main`, then the scan brings the files back.
        git("checkout", "-q", "main", cwd=self.repo)
        self.commit_file(self.repo, "old")
        git("push", "-q", "origin", "HEAD:main", cwd=self.repo)
        self.prs("MERGEABLE")
        self.scan()
        other = os.path.join(self.tmp, "other-new")
        git("clone", "-q", self.origin, other, cwd=self.tmp)
        self.commit_file(other, "new")
        git("push", "-q", "origin", "HEAD:main", cwd=other)
        git("fetch", "-q", "origin", "main", cwd=self.repo)
        git("update-ref", "refs/heads/main", "origin/main", cwd=self.repo)
        st = self.scan()
        self.assertEqual(st["synced"], "repaired")
        with open(os.path.join(self.repo, "f")) as f:
            self.assertEqual(f.read(), "new")
        status = subprocess.run(["git", "status", "--porcelain", "--untracked-files=no"], cwd=self.repo,
                                capture_output=True, text=True)
        self.assertEqual(status.stdout, "")

    def linked_worktree(self):
        path = os.path.join(self.tmp, "wt")
        git("worktree", "add", "-q", "--detach", path, cwd=self.repo)
        return path

    def head(self, repo):
        r = subprocess.run(["git", "rev-parse", "HEAD"], cwd=repo, capture_output=True, text=True, check=True)
        return r.stdout.strip()

    def test_scan_from_a_worktree_syncs_the_checkout_on_main(self):
        # HOM-647: given `main` checked out in the main checkout, when the scan runs from a session in
        # another worktree (handoff sessions start in `main-ro`), then the checkout on main is repaired
        # and fast-forwarded and the scanning worktree stays where it was.
        git("checkout", "-q", "main", cwd=self.repo)
        self.commit_file(self.repo, "old")
        git("push", "-q", "origin", "HEAD:main", cwd=self.repo)
        wt = self.linked_worktree()
        before = self.head(wt)
        self.prs("MERGEABLE")
        self.scan(PR_WATCH_REPO=wt)
        other = os.path.join(self.tmp, "other-new")
        git("clone", "-q", self.origin, other, cwd=self.tmp)
        self.commit_file(other, "new")
        git("push", "-q", "origin", "HEAD:main", cwd=other)
        git("fetch", "-q", "origin", "main", cwd=wt)
        git("update-ref", "refs/heads/main", "origin/main", cwd=wt)
        self.assertEqual(self.scan(PR_WATCH_REPO=wt)["synced"], "repaired")
        with open(os.path.join(self.repo, "f")) as f:
            self.assertEqual(f.read(), "new")
        self.merge_to_main()
        self.assertEqual(self.scan(PR_WATCH_REPO=wt)["synced"], "ok")
        remote = subprocess.run(["git", "ls-remote", "origin", "refs/heads/main"], cwd=self.repo,
                                capture_output=True, text=True)
        self.assertEqual(self.head(self.repo), remote.stdout.split()[0])
        self.assertEqual(self.head(wt), before)

    def test_no_checkout_on_main_is_left_alone(self):
        # HOM-647: given no worktree has `main` checked out, when main moves, then nothing is synced.
        wt = self.linked_worktree()
        self.prs("MERGEABLE")
        self.scan(PR_WATCH_REPO=wt)
        before = self.head(self.repo)
        self.merge_to_main()
        self.assertEqual(self.scan(PR_WATCH_REPO=wt)["synced"], "not on main")
        self.assertEqual(self.head(self.repo), before)

    def test_behind_note_names_the_checkout_on_main(self):
        # HOM-647: given the checkout on main cannot be synced and the scan ran from a worktree, when a
        # session on main hears about it, then the note names the stale checkout, not the worktree.
        git("checkout", "-q", "main", cwd=self.repo)
        wt = self.linked_worktree()
        self.prs("MERGEABLE")
        self.scan(PR_WATCH_REPO=wt)
        with open(os.path.join(self.repo, "f"), "w") as f:
            f.write("x")
        git("add", "f", cwd=self.repo)
        self.merge_to_main()
        self.assertEqual(self.scan(PR_WATCH_REPO=wt)["synced"], "dirty")
        note = self.hook(env=dict(self.env, PR_WATCH_REPO=wt))
        self.assertIn("Checkout %s on main is behind" % os.path.realpath(self.repo), note)

    def test_main_checkout_behind_alerts_the_session(self):
        # HOM-720: given a checkout on main that cannot be repaired, when main moves on, then a session
        # working there is told once.
        git("checkout", "-q", "main", cwd=self.repo)
        self.prs("MERGEABLE")
        self.scan()
        with open(os.path.join(self.repo, "f"), "w") as f:
            f.write("x")
        git("add", "f", cwd=self.repo)
        self.merge_to_main()
        self.assertEqual(self.scan()["synced"], "dirty")
        note = self.hook()
        self.assertIn("is behind origin/main", note)
        self.assertIsNone(self.hook())

    def test_main_branch_engine_and_bad_input(self):
        git("checkout", "-q", "main", cwd=self.repo)
        self.prs("CONFLICTING", branch="main")
        self.scan()
        self.assertIsNone(self.hook())
        r = subprocess.run([sys.executable, HOOK], input="nope", capture_output=True, text=True, env=self.env)
        self.assertEqual((r.returncode, r.stdout), (0, ""))


class NoPoCiTest(unittest.TestCase):
    """HOM-856 A1: a push, `gh pr create`/`ready` or pr-utworz starts no pr-powiadomienia process."""
    CMDS = ("git push -u origin hom-1", "gh pr create --title x", "gh pr ready 5",
            ".ai/platform/engine/pr-flow/kod/pr-utworz --issue HOM-1 --tytul x", "git push origin HEAD:refs/heads/hom-9")

    def test_push_starts_no_pr_powiadomienia(self):
        self.assertFalse(hasattr(pw, "maybe_start_po_ci"))
        started, real = [], subprocess.Popen

        def spy(args, *a, **kw):
            started.append(list(args) if isinstance(args, (list, tuple)) else [args])
            return real(args, *a, **kw)
        with tempfile.TemporaryDirectory() as d:
            repo = os.path.join(d, "repo")
            git("init", "-q", "-b", "main", repo, cwd=d)
            git("-c", "user.email=t@t", "-c", "user.name=t", "commit", "-q", "--allow-empty", "-m", "a", cwd=repo)
            git("checkout", "-q", "-b", "hom-1", cwd=repo)
            old = pw.STATE_DIR, pw.STATE, pw.CI_NOTES, os.environ.get("PR_WATCH_NO_SCAN")
            pw.STATE_DIR, pw.STATE, pw.CI_NOTES = d, os.path.join(d, "s.json"), os.path.join(d, "c.json")
            os.environ["PR_WATCH_NO_SCAN"] = "1"
            subprocess.Popen = spy
            try:
                for cmd in self.CMDS:
                    pw.hook({"session_id": "s1", "cwd": repo, "tool_name": "Bash",
                             "hook_event_name": "PostToolUse", "tool_input": {"command": cmd}}, time.time())
                hb = pw.read_json(os.path.join(d, "heartbeats.json"), {})
            finally:
                subprocess.Popen = real
                pw.STATE_DIR, pw.STATE, pw.CI_NOTES = old[:3]
                if old[3] is None:
                    os.environ.pop("PR_WATCH_NO_SCAN", None)
                else:
                    os.environ["PR_WATCH_NO_SCAN"] = old[3]
        self.assertIn("hom-1", hb)  # the hook ran past the branch gate
        self.assertEqual([a for a in started if any("pr-powiadomienia" in str(x) or x == "po-ci" for x in a)], [])
        self.assertTrue(all(os.path.basename(str(a[0])).startswith("git") for a in started), started)


if __name__ == "__main__":
    unittest.main()
