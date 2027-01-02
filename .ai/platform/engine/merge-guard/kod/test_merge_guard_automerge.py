#!/usr/bin/env python3
"""Tests of the merge by merge-guard (HOM-824, default since K7 HOM-855): merge-guard merges
classes A and B itself and follows the class B deploy of homelab-renowacja (deploy, smoke,
rollback). Session automerge and the PR timer's „gotowy” notice step back for those classes,
except under the fuse SHADOW_MODE=all.

No network, no gh, no process; every switch comes from a temporary env file and an explicit env,
never from /etc/default/merge-guard or the process environment (HOM-823).

python3 .ai/platform/engine/merge-guard/kod/test_merge_guard_automerge.py
"""
import contextlib
import datetime as dt
import glob
import importlib.machinery
import importlib.util
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.realpath(__file__))
sys.path.insert(0, HERE)
import test_merge_guard_executor as base  # noqa: E402
from merge_guard import executor as ex, github_reporter as gr, shadow, sources, tryb, wdrozenie  # noqa: E402
from merge_guard import web  # noqa: E402
from merge_guard import engine  # noqa: E402
from merge_guard.model import Action, Facts, Stage, State, UsageSignal  # noqa: E402

HEAD = base.HEAD
MERGE_SHA = "m" * 40
LIVE_ALL = base.LIVE_ALL
AB = frozenset({"A", "B"})
ISSUE_URL = "https://linear.app/x/issue/HOM-900/wdrozenie-homepage"


def load_file(name, path):
    loader = importlib.machinery.SourceFileLoader(name, path)
    mod = importlib.util.module_from_spec(importlib.util.spec_from_loader(name, loader))
    loader.exec_module(mod)
    return mod


RENOWACJA = load_file("renowacja_k5_test", os.path.join(sources.ROOT, ".ai", "platform", "services", "smoke", "kod", "renowacja.py"))


def no_network(*a, **k):
    raise AssertionError("renowacja called GitHub or Linear from a test: %r" % (a[:1],))


def renowacja_comments(pr, stack, rc, out="", drift="ok", held=None, manual=None, tries=0,
                       owner=None):
    """The PR comments renowacja's own one_pass writes for one stack (its code, stubbed I/O)."""
    said = []
    m = RENOWACJA
    state = {"ostatni": "o" * 40, "czeka": {stack: {"prs": [pr], "commits": [MERGE_SHA],
                                                   "files": ["deploy/%s/x" % stack], "inne": True, "renovate": False,
                                                   "proby": tries}},
             "wstrzymane": {stack: held} if held else {}}
    patches = {
        "load": lambda: state, "save": lambda s: None, "jev_pass": lambda s, d: None,
        # HOM-847: these read and write the live Linear and GitHub when not stubbed
        "zamknij_prosby": lambda d: None, "prosby_jev": lambda s, d: None, "main_stacks": lambda h: None,
        "gh": no_network, "linear": no_network,
        "new_commits": lambda last: ([], "h" * 40), "collect": lambda c, p: p,
        "linear_open": lambda ident: True, "wdroz": lambda s, renovate=False: (rc, out),
        "fail_report": lambda s, e, o, h, d: ("HOM-900", ISSUE_URL, None),
        "linear_issue": lambda *a, **k: ("HOM-901", ISSUE_URL),
        "comment": lambda n, body, dry: said.append(body),
        "set_label": lambda *a: None, "drift_states": lambda: {stack: drift},
        "clock": lambda: dt.datetime(2026, 12, 2, 12, 0),
        "tryb": (lambda s, e: ("komentarz", manual)) if manual else
                (lambda s, e: ("wlasciciel", owner)) if owner else m.tryb,
    }
    with mock.patch.multiple(m, **patches), contextlib.redirect_stdout(io.StringIO()),             contextlib.redirect_stderr(io.StringIO()):
        m.one_pass(dt.datetime(2026, 12, 2, 12, 0))
    return said


class FakeGitHub:
    """GET answers of the executor's reads (pulls/N, pulls/N/files, issues/N/comments)."""

    def __init__(self, clock):
        self.pulls, self.files, self.comments, self.reads = {}, {}, {}, []
        self.fail, self.clock = False, clock
        self.statuses = {}  # HOM-1078: sha -> commit statuses; default both reviews `success`

    def get(self, path, jq=".[] | tojson"):
        self.reads.append(path)
        if self.fail:
            raise sources.ReadError("gh api %s: HTTP 502" % path)
        if path.startswith("commits/"):
            return list(self.statuses.get(path.split("/")[1], [
                review_status(c, "success", 1) for c in sources.REVIEW_CONTEXTS]))
        n = int(path.split("/")[1].split("?")[0])
        if path.startswith("pulls/%d/files" % n):
            return [{"filename": f} for f in self.files.get(n, [])]
        if path.startswith("pulls/"):
            return [self.pulls.get(n, {"merged": False, "merge_commit_sha": None, "merged_at": None})]
        if path.startswith("issues/"):
            return list(self.comments.get(n, []))
        raise AssertionError(path)

    def merge(self, n):
        self.pulls[n] = {"merged": True, "merge_commit_sha": MERGE_SHA,
                         "merged_at": shadow.iso(self.clock())}

    def say(self, n, bodies, ago=0):
        at = shadow.iso(self.clock() - ago)
        rows = self.comments.setdefault(n, [])
        for body in bodies:
            rows.append({"id": 100 + len(rows), "body": body, "author_association": "OWNER",
                         "created_at": at})


def review_status(context, state, at):
    """One commit status of a pr-review context, created `at` seconds after the epoch."""
    return {"context": context, "state": state, "description": "", "created_at": shadow.iso(at)}


class Calls(base.Calls):
    """base.Calls plus automerge: answers with `merge_rc`, merges in the fake GitHub on 0."""

    def __init__(self, github, state_file):
        super().__init__()
        self.github, self.state_file, self.merge_rc, self.merges = github, state_file, [0], []

    def run(self, argv, **kw):
        if argv[1] == ex.AUTOMERGE:
            ex.check_exec(argv)
            with open(self.state_file, encoding="utf-8") as f:  # the key is on disk first
                keys = json.load(f)["keys"]
            self.merges.append((list(argv), kw.get("env") or {}, keys))
            rc = self.merge_rc.pop(0) if len(self.merge_rc) > 1 else self.merge_rc[0]
            if isinstance(rc, tuple):  # HOM-846: (exit code, stderr) of a failed call
                return subprocess.CompletedProcess(argv, rc[0], "", rc[1])
            if rc == 0:
                self.github.merge(int(argv[2]))
                return subprocess.CompletedProcess(argv, 0, "automerge: merged", "")
            err = {5: "automerge: gh pr merge failed: Pull Request is not mergeable",
                   3: "automerge: disabled"}.get(rc, "")
            out = ("automerge: refused PR\n  - head a does not contain origin/main (1 commit(s) "
                   "behind)" if rc == 4 else "")
            return subprocess.CompletedProcess(argv, rc, out, err)
        return super().run(argv, **kw)


class K5Harness(base.Sandbox):
    """The K5 sandbox without tests (HOM-861: subclasses do not repeat the K5 tests)."""

    def setUp(self):
        self.github = FakeGitHub(lambda: self.now)
        super().setUp()

    def restart(self):
        self.effector = shadow.ShadowEffector(self.log, out=self.out.append, clock=lambda: self.now)
        self.reporter = gr.Reporter(self.writer, gr.report_path(self.log), plan=lambda: "Max",
                                    out=self.out.append)
        if not isinstance(self.calls, Calls):
            self.calls = Calls(self.github, ex.state_path(self.log))
        self.executor = ex.Executor(ex.state_path(self.log), run=self.calls.run,
                                    spawn=self.calls.spawn, eval_start=self.eval_start,
                                    clock=lambda: self.now, out=self.out.append,
                                    github=self.github, notes=self.reporter,
                                    renowacja={"homepage", "smoke", "claude-usage", "immich"})

    def tick(self, source, live=LIVE_ALL, advance=300):
        source.eval_reader = self.eval_state
        self.now += advance
        ok = base.cli.tick(source, self.effector, self.now, out=self.out.append, interval=300,
                           reporter=self.reporter, executor=self.executor, live=live)
        self.assertTrue(ok)
        with open(shadow.snapshot_path(self.log), encoding="utf-8") as f:
            return {r["pr"]: r for r in json.load(f)["prs"]}

    def ready(self, number, klasa):
        pr = base.PR(number, klasa)
        pr.add(Stage.CI, State.PASS, base.T0)
        pr.add(Stage.CHECKS, State.PASS, base.T0)
        pr.add(Stage.REVIEW_CLAUDE, State.PASS, base.T0)
        if klasa == "B":
            pr.add(Stage.REVIEW_B, State.PASS, base.T0)
        return pr

    def merged_out(self, src, number):
        """GitHub lists only open PRs: a merged one leaves the source."""
        src.prs.pop(number, None)

    def done(self, action=None):
        return [x for x in self.executed() if action is None or x["action"] == action]

    def notes(self, pr):
        return [p["body"] for m, path, p in self.writer.calls
                if path in ("issues/%d/comments" % pr,) or path.startswith("issues/comments/")]

    def to_merge(self, number, klasa):
        """One tick (HOM-861): MERGE, `success` reported, then automerge runs in the same tick."""
        pr = self.ready(number, klasa)
        src = base.FakeSource([pr])
        self.github.files[number] = (["deploy/homepage/config/services.yaml", ".ai/okf/a.md"]
                                     if klasa == "B" else [".ai/okf/a.md"])
        rows = self.tick(src)
        self.assertEqual(rows[number]["action"], "MERGE")
        self.assertEqual(self.statuses()[-1]["state"], "success")
        self.assertEqual(len(self.calls.merges), 1)  # success first, the merge in the same tick
        return pr, src


class K5(K5Harness):
    # ---------- A1: class A ----------
    def test_a8_the_checklist_carries_the_k5_marker_only_while_merge_guard_merges(self):
        pr = self.ready(29, "A")
        src = base.FakeSource([pr])
        self.github.files[29] = [".ai/okf/a.md"]
        self.calls.merge_rc = [5]
        self.tick(src)
        self.assertIn(gr.K5_MARKER, self.notes(29)[-1])
        self.tick(src, live=frozenset())  # the fuse: the marker leaves
        self.assertNotIn(gr.K5_MARKER, self.notes(29)[-1])
        c = base.PR(28, "C")
        self.tick(base.FakeSource([c]))  # class C is live but never merged here
        self.assertNotIn(gr.K5_MARKER, self.notes(28)[-1])

    def test_a1_class_a_success_first_then_one_automerge(self):
        pr, src = self.to_merge(30, "A")
        [(argv, env, keys)] = self.calls.merges
        self.assertEqual(argv, [sys.executable, ex.AUTOMERGE, "30"])
        self.assertEqual(env["MERGE_GUARD_EXECUTOR"], "1")
        key = "mg:30:%s:automerge" % HEAD
        self.assertEqual(keys[key]["outcome"], "starting")  # written before automerge ran
        merged = self.done("AUTOMERGE")
        self.assertEqual([(x["key"], x["outcome"]) for x in merged], [(key, "merged")])
        [deploy] = self.done("DEPLOY")
        self.assertEqual((deploy["key"], deploy["outcome"]), ("mg:30:%s:deploy" % MERGE_SHA,
                                                              "nie_dotyczy"))
        self.merged_out(src, 30)
        for _ in range(3):
            self.tick(src)
        self.assertEqual(len(self.calls.merges), 1)
        note = self.notes(30)[-1]
        self.assertIn("<!-- merge-guard:checklist -->", note)
        self.assertNotIn(gr.K5_MARKER, note)  # merged: nothing left for automerge to step back from
        self.assertIn("scalony przez merge-guard", note)
        self.assertNotIn("Dla właściciela", note)

    def test_hom865_an_older_fail_after_merge_is_marked_stops_automerge(self):
        """HOM-865 (review B5 of 21f1e54): MERGE decided and its key marked, then older heads' FAILs
        spend the budget before the merge tick: no automerge call, the status goes `pending`.
        HOM-861: the `success` write fails, so the merge waits for the next tick."""
        self.writer = FailingStatusWriter(fail=1)
        self.restart()
        pr = self.ready(36, "A")
        src = base.FakeSource([pr])
        self.github.files[36] = [".ai/okf/a.md"]
        rows = self.tick(src)
        self.assertEqual(rows[36]["action"], "MERGE")
        for i in range(base.engine.MAX_ROUNDS):
            pr.results.append(base.Result(chr(98 + i) * 40, Stage.REVIEW_CLAUDE, State.FAIL,
                                          base.T0))
        for _ in range(2):
            rows = self.tick(src)
            self.assertEqual((rows[36]["stages"], rows[36]["exhausted"]), (["scalenie"], True))
        self.assertEqual(self.calls.merges, [])
        self.assertEqual(self.statuses()[-1]["state"], "pending")

    def test_a1_no_merge_under_the_fuse(self):
        """HOM-888: the K4 middle state (live, not merging) is gone; the fuse is the one way to
        stop the merge, and lifting it merges in the next tick."""
        pr = self.ready(31, "A")
        src = base.FakeSource([pr])
        self.github.files[31] = [".ai/okf/a.md"]
        for _ in range(3):
            rows = self.tick(src, live=frozenset())
        self.assertEqual(self.calls.merges, [])
        bodies = [b for b in self.notes(31)]
        self.assertTrue(bodies and all(gr.K5_MARKER not in b for b in bodies))
        self.assertEqual((rows[31]["action"], rows[31]["mode"]), ("MERGE", "SHADOW"))
        self.assertNotIn("mg:31:", " ".join(self.executor.state["keys"]))
        self.tick(src)  # the fuse lifted
        self.assertEqual(len(self.calls.merges), 1)

    # ---------- A2/A3: class B ----------
    def test_a2_class_b_deploy_and_smoke_pass(self):
        pr, src = self.to_merge(32, "B")
        [deploy] = self.done("DEPLOY")
        self.assertEqual((deploy["key"], deploy["outcome"]), ("mg:32:%s:deploy" % MERGE_SHA,
                                                              "renowacja"))
        self.assertIn("homepage", deploy["reason"])
        self.merged_out(src, 32)
        self.tick(src)
        self.assertEqual(self.done("SMOKE"), [])  # renowacja has not run yet
        self.assertIn("czeka na przebieg renowacji", self.notes(32)[-1])
        self.github.say(32, renowacja_comments(32, "homepage", 0, "ok"))
        self.tick(src)
        [smoke] = self.done("SMOKE")
        self.assertEqual((smoke["key"], smoke["outcome"]), ("mg:32:%s:smoke" % MERGE_SHA, "PASS"))
        self.assertEqual(self.done("ROLLBACK"), [])
        self.assertIn("wdrożone, smoke bez ❌", self.notes(32)[-1])
        self.tick(src)
        self.assertEqual(len(self.done("SMOKE")), 1)

    def test_a3_class_b_smoke_fail_rollback_and_owner(self):
        pr, src = self.to_merge(33, "B")
        self.merged_out(src, 33)
        out = "smoke ❌ homepage\n→ wycofuję: ssh pve-op app-rollback homepage\nok"
        self.github.say(33, renowacja_comments(33, "homepage", 1, out))
        self.tick(src)
        [smoke] = self.done("SMOKE")
        [rollback] = self.done("ROLLBACK")
        self.assertEqual(smoke["outcome"], "FAIL")
        self.assertEqual((rollback["key"], rollback["outcome"]),
                         ("mg:33:%s:rollback" % MERGE_SHA, "ok"))
        self.assertIn(ISSUE_URL, rollback["reason"])
        note = self.notes(33)[-1]
        self.assertIn("**Dla właściciela:**", note)
        self.assertIn("wycofany automatycznie", note)
        self.assertIn(ISSUE_URL, note)
        # merge-guard never runs a rollback itself: only automerge ran
        self.assertEqual({a[1] for a, _ in self.calls.runs}, set())
        self.assertEqual(len(self.calls.merges), 1)

    def test_a3_failed_rollback_is_named(self):
        pr, src = self.to_merge(34, "B")
        self.merged_out(src, 34)
        out = "smoke ❌\n→ wycofuję\napp-rollback nie zadziałał: rollback nie zadziałał"
        self.github.say(34, renowacja_comments(34, "homepage", 1, out))
        self.tick(src)
        self.assertEqual(self.done("ROLLBACK")[0]["outcome"], "failed")
        self.assertIn("wycofanie się nie udało", self.notes(34)[-1])

    def test_a2_comments_before_the_merge_do_not_count(self):
        pr, src = self.to_merge(35, "B")
        self.merged_out(src, 35)
        self.github.say(35, renowacja_comments(35, "homepage", 0, "ok"), ago=86400)
        self.tick(src)
        self.assertEqual(self.done("SMOKE"), [])

    def test_a2_no_result_after_the_timeout_asks_the_owner(self):
        pr, src = self.to_merge(36, "B")
        self.merged_out(src, 36)
        self.tick(src, advance=wdrozenie.TIMEOUT + 3600)
        [smoke] = self.done("SMOKE")
        self.assertEqual(smoke["outcome"], "nieznane")
        self.assertIn("Dla właściciela", self.notes(36)[-1])

    def test_a2_class_b_without_a_deploy_dir(self):
        pr = self.ready(37, "B")
        src = base.FakeSource([pr])
        self.github.files[37] = [".ai/platform/engine/handoff/kod/handoff"]
        self.tick(src)
        self.tick(src)
        [deploy] = self.done("DEPLOY")
        self.assertEqual(deploy["outcome"], "nie_dotyczy")

    # ---------- A4: class C ----------
    def test_a4_class_c_never_merged(self):
        pr = self.ready(38, "C")
        src = base.FakeSource([pr])
        for _ in range(3):
            rows = self.tick(src)
        self.assertEqual(self.calls.merges, [])
        self.assertIn(rows[38]["action"], ("ASK_OWNER_MERGE", "WAIT_OWNER"))
        # K6 (HOM-832): `success` for the owner's merge button; still never merged here
        self.assertEqual(self.statuses()[-1]["state"], "success")
        self.assertEqual(tryb.MERGING, ("A", "B"))

    # ---------- A5: the Claude limit ----------
    def test_a5_claude_pause_holds_no_merge_and_no_deploy(self):
        other = base.PR(40, "A", sha="4" * 40)  # waits for its review: the Claude pause shows
        other.add(Stage.CI, State.PASS, base.T0)
        other.add(Stage.CHECKS, State.PASS, base.T0)
        pr = self.ready(39, "B")
        src = base.FakeSource([pr, other])
        src.signal_value = UsageSignal(True, self.now + 300, reset_at=self.now + 10 * 3600)
        self.github.files[39] = ["deploy/homepage/x"]
        rows = self.tick(src)
        self.assertEqual(rows[40]["action"], "HOLD_LIMIT")
        self.assertEqual(rows[39]["action"], "MERGE")
        src.signal_value = UsageSignal(True, self.now + 300, reset_at=self.now + 10 * 3600)
        self.tick(src)
        self.assertEqual(len(self.calls.merges), 1)
        self.merged_out(src, 39)
        self.github.say(39, renowacja_comments(39, "homepage", 0, "ok"))
        src.signal_value = UsageSignal(True, self.now + 300, reset_at=self.now + 10 * 3600)
        self.tick(src)
        self.assertEqual(self.done("SMOKE")[0]["outcome"], "PASS")

    # ---------- A6: restart ----------
    def test_a6_restart_repeats_nothing(self):
        pr, src = self.to_merge(41, "B")
        self.merged_out(src, 41)
        self.restart()
        self.tick(src)
        self.github.say(41, renowacja_comments(41, "homepage", 0, "ok"))
        self.tick(src)
        self.restart()
        for _ in range(2):
            self.tick(src)
        self.assertEqual(len(self.calls.merges), 1)
        self.assertEqual([len(self.done(a)) for a in ("AUTOMERGE", "DEPLOY", "SMOKE")], [1, 1, 1])

    def test_a6_a_crash_mid_merge_is_settled_by_reading_the_pr(self):
        pr = self.ready(42, "A")
        src = base.FakeSource([pr])
        self.github.files[42] = [".ai/okf/a.md"]
        key = "mg:42:%s:automerge" % HEAD  # HOM-861: the merge runs in the first tick
        real = self.executor._settle

        def crash(*a, **k):  # the process dies after automerge merged
            raise KeyboardInterrupt
        self.executor._settle = crash
        with self.assertRaises(KeyboardInterrupt):
            self.tick(src)
        self.executor._settle = real
        self.merged_out(src, 42)
        self.restart()
        self.tick(src)
        self.assertEqual(len(self.calls.merges), 1)
        self.assertEqual([(x["key"], x["outcome"]) for x in self.done("AUTOMERGE")],
                         [(key, "merged")])

    # ---------- A7: a failed merge ----------
    def test_a7_failed_merge_burns_no_round_one_retry_then_owner(self):
        self.calls.merge_rc = [5, 5]
        pr, src = self.to_merge(43, "A")
        [first] = self.done("AUTOMERGE")
        self.assertEqual(first["outcome"], "nieudane")
        self.assertIn("konflikt", first["reason"])
        rows = self.tick(src)  # the one retry, status still success
        self.assertEqual(len(self.calls.merges), 2)
        self.assertEqual(self.calls.merges[1][2]["mg:43:%s:automerge:retry" % HEAD]["outcome"],
                         "starting")
        self.assertEqual(rows[43]["rounds"], 0)
        self.assertNotIn("failure", [s["state"] for s in self.statuses()])
        rows = self.tick(src)
        self.assertIn(rows[43]["action"], ("ESCALATE", "WAIT_OWNER"))
        self.assertEqual(rows[43]["rounds"], 0)
        self.tick(src)
        self.assertEqual(len(self.calls.merges), 2)

    # ---------- HOM-846: a transient GitHub API error of the merge ----------
    def test_hom846_api_error_of_automerge_retries_without_a_nieznane(self):
        """A2: automerge could not read the PR (HTTP 503) or `gh pr merge` got a 502 and the PR
        is not merged: no `nieznane`, the key is released and the next tick merges."""
        for n, err, rc in ((47, "automerge: gh pr view 47 --json: HTTP 503: Service Unavailable", 2),
                           (48, "automerge: gh pr merge failed: HTTP 502: Bad Gateway", 5)):
            self.calls.merge_rc = [(rc, err), 0]
            self.calls.merges.clear()
            pr, src = self.to_merge(n, "A")
            [first] = [x for x in self.done("AUTOMERGE") if x["pr"] == n]
            self.assertEqual(first["outcome"], "api_transient", err)
            self.assertEqual(self.executor.stored(n), ())
            self.assertNotIn("mg:%d:%s:automerge" % (n, HEAD), self.executor.state["keys"])
            self.tick(src)
            self.assertEqual(len(self.calls.merges), 2)
            merged = [x for x in self.done("AUTOMERGE") if x["pr"] == n and x["outcome"] == "merged"]
            self.assertEqual(len(merged), 1)
            self.assertNotIn("failure", [s["state"] for s in self.statuses()])

    def unread_after_each_merge(self, rc_list):
        """automerge answers from rc_list; right after each call the PR cannot be read (the read
        of the same outage), and on the next tick GitHub reads again."""
        self.calls.merge_rc = rc_list
        real = self.calls.run

        def run(argv, **kw):
            answer = real(argv, **kw)
            if argv[1] == ex.AUTOMERGE:
                self.github.fail = True
            return answer
        self.calls.run = run
        self.executor.run = run

    def tick_reading(self, src):
        self.github.fail = False
        return self.tick(src)

    def test_hom846_unread_pr_after_an_api_error_counts_each_time(self):
        """Review B 3c82ce8e B5: an API error of automerge followed by an unread PR counts too, so
        the ceiling holds: after MAX_API_RETRIES the merge key is settled the usual way, a stored
        `nieznane` of `scalenie` (one retry, then the owner)."""
        err = (5, "automerge: gh pr merge failed: HTTP 502: Bad Gateway")
        # HOM-888: errors for exactly the window (one per tick); the RETRY after its `nieznane`
        # merges (a further API error would be the second `nieznane`, the window is not renewed)
        self.unread_after_each_merge([err] * (ex.MAX_API_RETRIES + 1) + [0])
        pr, src = self.to_merge(50, "A")
        for _ in range(ex.MAX_API_RETRIES + 2):
            self.tick_reading(src)
        self.assertEqual([r.state for r in self.executor.stored(50)], [State.UNKNOWN])
        api = [x for x in self.done("AUTOMERGE") if x["pr"] == 50 and x["outcome"] == "api_transient"]
        # one record per failed automerge call (follow's releases are `api_released`)
        self.assertEqual(len(api), ex.MAX_API_RETRIES + 1)
        self.assertIn("PR nieczytelny", api[0]["reason"])
        # review B 89da5245: the RETRY merge that works logs every API error before it
        for _ in range(3):
            self.tick_reading(src)
        [merged] = [x for x in self.done("AUTOMERGE") if x["pr"] == 50 and x["outcome"] == "merged"]
        # the rule over the whole merge sequence: each failed automerge call counted once, one
        # stored `nieznane` for the used-up budget, one recovery note with the total, no counter
        failed = len(self.calls.merges) - 1
        self.assertIn("wznowione po %d błędach API GitHuba" % failed, merged["reason"])
        self.assertEqual([r.state for r in self.executor.stored(50)], [State.UNKNOWN])
        self.assertEqual(len([x for x in self.done("AUTOMERGE") if "wznowione" in x["reason"]]), 1)
        self.assertNotIn("50:%s:scalenie" % HEAD, self.executor.state["api"])

    def test_hom846_a_merge_waiting_for_a_pr_read_outlives_the_watchdog(self):
        """Review B 95fa12ca: one API error of automerge, then the PR stays unread longer than the
        watchdog: no `nieznane`, `follow` keeps the key; once the PR reads unmerged it is released
        and the merge runs again."""
        err = (5, "automerge: gh pr merge failed: HTTP 502: Bad Gateway")
        self.unread_after_each_merge([err, 0])
        pr, src = self.to_merge(53, "A")                    # API error, PR unread
        key = "mg:53:%s:automerge" % HEAD
        self.assertTrue(self.executor.state["keys"][key].get("api"))
        self.tick(src, advance=ex.WATCHDOG + 60)            # still unread, past the watchdog
        self.assertEqual(self.executor.stored(53), ())
        self.assertEqual(self.executor.state["keys"][key]["outcome"], "starting")
        self.tick_reading(src)                              # reads unmerged: released, merged again
        self.tick_reading(src)                              # the merge confirmed by a PR read
        merged = [x for x in self.done("AUTOMERGE") if x["pr"] == 53 and x["outcome"] == "merged"]
        self.assertEqual(len(merged), 1)
        self.assertEqual(self.executor.stored(53), ())

    def test_hom846_merged_although_automerge_failed_counts_it(self):
        """Review B 74947bfb: the first automerge call got a 502, yet GitHub shows the PR merged:
        one `merged` record that names the error, no counter left, no second read of the PR."""
        err = (5, "automerge: gh pr merge failed: HTTP 502: Bad Gateway")
        real = self.calls.run

        def run(argv, **kw):
            answer = real(argv, **kw)
            if argv[1] == ex.AUTOMERGE:
                self.github.merge(int(argv[2]))  # the merge went through on GitHub's side
            return answer
        self.calls.merge_rc = [err]
        self.calls.run = run
        self.executor.run = run
        pr, src = self.to_merge(52, "A")
        [merged] = [x for x in self.done("AUTOMERGE") if x["pr"] == 52]
        self.assertEqual(merged["outcome"], "merged")
        self.assertIn("wznowione po 1 błędach API GitHuba", merged["reason"])
        self.assertNotIn("52:%s:scalenie" % HEAD, self.executor.state["api"])
        self.assertEqual(self.github.reads.count("pulls/52"), 1)

    def test_hom846_recovery_after_unread_api_errors_is_logged(self):
        """A4: two API errors with an unread PR, then a merge: the merge record says so."""
        err = (5, "automerge: gh pr merge failed: HTTP 502: Bad Gateway")
        self.unread_after_each_merge([err, err, 0])
        pr, src = self.to_merge(51, "A")
        for _ in range(4):
            self.tick_reading(src)
        merged = [x for x in self.done("AUTOMERGE") if x["pr"] == 51 and x["outcome"] == "merged"]
        self.assertEqual(len(merged), 1)
        self.assertIn("wznowione po 2 błędach API GitHuba", merged[0]["reason"])
        self.assertEqual(self.executor.stored(51), ())

    def test_hom846_a_real_merge_failure_still_escalates(self):
        """A3: a conflict (exit 5 without an API error) stays `nieznane`, retry, then the owner."""
        self.calls.merge_rc = [5, 5]
        pr, src = self.to_merge(49, "A")
        self.assertEqual(self.done("AUTOMERGE")[0]["outcome"], "nieudane")
        self.tick(src)
        rows = self.tick(src)
        self.assertIn(rows[49]["action"], ("ESCALATE", "WAIT_OWNER"))

    def test_a7_behind_main_and_kill_switch_are_nieznane(self):
        self.assertIn("gałąź za main", ex.merge_detail(4, "head x does not contain origin/main"))
        self.assertIn("wyłącznik", ex.merge_detail(3, "", "automerge: disabled"))
        self.assertIn("przekroczony czas", ex.merge_detail(None))
        self.calls.merge_rc = [4, 0]
        pr, src = self.to_merge(44, "A")
        self.assertEqual(self.done("AUTOMERGE")[0]["outcome"], "nieudane")
        self.tick(src)
        self.assertEqual([x["outcome"] for x in self.done("AUTOMERGE")], ["nieudane", "merged"])

    def test_a7_unread_pr_after_merge_waits_for_a_read(self):
        pr = self.ready(45, "A")
        src = base.FakeSource([pr])
        self.github.files[45] = [".ai/okf/a.md"]
        real = self.github.get  # HOM-861: the merge runs in the first tick

        def flaky(path, jq=".[] | tojson"):
            if path == "pulls/45":
                raise sources.ReadError("HTTP 502")
            return real(path, jq)
        self.github.get = flaky
        self.tick(src)
        self.assertEqual(self.done("AUTOMERGE"), [])
        self.github.get = real
        self.merged_out(src, 45)
        self.tick(src)
        self.assertEqual([x["outcome"] for x in self.done("AUTOMERGE")], ["merged"])
        self.assertEqual(len(self.calls.merges), 1)

    # ---------- A9: log and panel ----------
    def test_a9_log_snapshot_and_panel(self):
        pr, src = self.to_merge(46, "B")
        self.merged_out(src, 46)
        self.github.say(46, renowacja_comments(46, "homepage", 0, "ok"))
        self.tick(src)
        for x in self.done():
            self.assertTrue(x["executed"] and x["key"].startswith("mg:46:"))
        with open(shadow.snapshot_path(self.log), encoding="utf-8") as f:
            snap = json.load(f)
        self.assertEqual(snap["merging"], ["A", "B"])
        for gone in ("automerge", "live_classes", "classes_text"):  # HOM-888: nothing read them
            self.assertNotIn(gone, snap)
        env_file = os.path.join(self.dir, "merge-guard")
        with open(env_file, "w", encoding="utf-8") as f:
            f.write("")

        class Account:
            def read(self):
                return {"state": "OK", "plan": "Max"}
        status = web.Panel(self.log, Account(), env={}, clock=lambda: self.now,
                           env_file=env_file).status()
        self.assertEqual((status["mode"], status["merging"]), ("ACTIVE", ["A", "B"]))
        [d] = status["deploys"]
        self.assertEqual((d["pr"], d["status"], d["merge_sha"]), (46, "PASS", MERGE_SHA))
        self.assertNotIn("comment_id", d)
        with open(env_file, "w", encoding="utf-8") as f:
            f.write("SHADOW_MODE=all\n")
        status = web.Panel(self.log, Account(), env={}, env_file=env_file).status()
        self.assertEqual((status["mode"], status["merging"]), ("SHADOW_MODE=all", []))
        self.assertEqual([d["pr"] for d in status["deploys"]], [46])  # the history stays
        with open(web.PAGE, encoding="utf-8") as f:
            page = f.read()
        self.assertIn('id="deploys"', page)
        self.assertIn("data.merging", page)


class Switch(unittest.TestCase):
    """K7: merge-guard merges A and B by default; only the fuse stops it, never C."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.file = os.path.join(tmp.name, "merge-guard")

    def write(self, text):
        with open(self.file, "w", encoding="utf-8") as f:
            f.write(text)

    def test_on_by_default_never_c(self):
        for text in ("", "MERGE_GUARD_AUTOMERGE=0\n", "SHADOW_MODE=1\n"):
            self.write(text)
            self.assertEqual(tryb.merging_classes({}, self.file), AB, text)
            self.assertFalse(tryb.owns_merge("C", {}, self.file), text)

    def test_the_fuse_without_a_restart(self):
        self.write("SHADOW_MODE=all\n")
        self.assertEqual(tryb.merging_classes({}, self.file), frozenset())
        self.write("")
        self.assertEqual(tryb.merging_classes({"SHADOW_MODE": "all"}, self.file), frozenset())
        self.assertEqual(tryb.merging_classes({}, self.file), AB)


class Parsing(unittest.TestCase):
    """The comments of renowacja's own code (one_pass with stubbed I/O) as merge-guard reads them."""

    def check(self, said, dir_, **want):
        found = [wdrozenie.verdict(b) for b in said]
        found = [f for f in found if f]
        self.assertEqual(len(found), 1, said)
        self.assertEqual(found[0][0], dir_)
        for k, v in want.items():
            self.assertEqual(found[0][1][k], v, (k, said))

    def test_every_renowacja_result(self):
        self.check(renowacja_comments(1, "homepage", 0, "ok"), "homepage", deploy="ok",
                   smoke="PASS", drift=True)
        self.check(renowacja_comments(1, "homepage", 0, "ok", drift="dryf"), "homepage",
                   deploy="ok", smoke="PASS", drift=False)
        self.check(renowacja_comments(1, "homepage", 1, "→ wycofuję"), "homepage", smoke="FAIL",
                   rollback="ok", issue=ISSUE_URL)
        self.check(renowacja_comments(1, "homepage", 1, "→ wycofuję\nrollback nie zadziałał"),
                   "homepage", smoke="FAIL", rollback="failed")
        self.check(renowacja_comments(1, "homepage", 1, "smoke ❌"), "homepage", smoke="FAIL",
                   rollback="brak")
        self.check(renowacja_comments(1, "homepage", 3, "busy", tries=RENOWACJA.MAX_TRIES - 1),
                   "homepage", deploy="fail", smoke=None)
        self.check(renowacja_comments(1, "homepage", 0, held="HOM-7"), "homepage", deploy="held")
        self.check(renowacja_comments(1, "homepage", 0, manual="stos ręczny"), "homepage",
                   deploy="manual")
        # HOM-1192: a database-migrating stack: owner issue, its link reaches the checklist
        said = renowacja_comments(1, "immich", 0, owner="migracja bazy")
        self.check(said, "immich", deploy="manual", issue=ISSUE_URL)
        entry = wdrozenie.new_entry(1, "B", "a" * 40, MERGE_SHA, 0, ["immich"])
        wdrozenie.observe(entry, [{"at": 1, "id": 1, "body": b} for b in said], 2, 0)
        self.assertEqual(entry["status"], wdrozenie.MANUAL)
        self.assertIn("czeka na decyzję właściciela", wdrozenie.owner_text(entry))  # HOM-1197
        self.assertIn(ISSUE_URL, wdrozenie.owner_text(entry))
        plain = wdrozenie.new_entry(1, "B", "a" * 40, MERGE_SHA, 0, ["homepage"])
        wdrozenie.observe(plain, [{"at": 1, "id": 1, "body": b} for b in
                                  renowacja_comments(1, "homepage", 0, manual="stos ręczny")], 2, 0)
        self.assertIn("agent wdraża ręcznie", wdrozenie.owner_text(plain))

    def test_other_comments_are_not_results(self):
        for body in ("", "LGTM", "<!-- merge-guard:checklist -->\n**merge-guard**",
                     "✅ `inny`: `homepage` wdrożony"):
            self.assertIsNone(wdrozenie.verdict(body), body)

    def test_dirs_come_from_renowacja_sets(self):
        known = wdrozenie.known_dirs(RENOWACJA)
        self.assertIn("homepage", known)
        self.assertIn("tokens", known)
        self.assertIn("vaultwarden", known)
        self.assertIn("immich", known)  # RECZNE: renowacja comments „wdrożenie ręczne”
        files = [{"filename": f} for f in ("deploy/homepage/a", "deploy/nowystos/x",
                                           "deploy/README.md", "scripts/raport/x")]
        self.assertEqual(dirs_of(files, known), ["homepage"])


def dirs_of(files, known):
    return wdrozenie.deploy_dirs(files, known, sources.stosy().stos_z_sciezki)


class StackPathsFromResolver(unittest.TestCase):
    """HOM-1152: stack paths come from .ai/platform/services/smoke/kod/stosy.py, loaded as the services run."""

    def stacks(self):
        """{name: directory} of every stack with a manifest, first root of KORZENIE wins (HOM-1783)."""
        found = {}
        for pattern in sources.stosy().KORZENIE:
            at = pattern.split("/").index("{x}")
            for path in glob.glob(os.path.join(sources.ROOT, *pattern.format(x="*").split("/"), "manifest.json")):
                rel = os.path.dirname(os.path.relpath(path, sources.ROOT)).replace(os.sep, "/")
                found.setdefault(rel.split("/")[at], rel)
        self.assertGreater(len(found), 20)
        return found

    def test_parity_for_every_stack_with_a_manifest(self):
        edge = ["deploy/README.md", "deploy/homepage", "scripts/raport/x", "x/deploy/homepage/a",
                ".ai/modules/homepage/module.yaml", ""]
        stacks = self.stacks()
        known = set(stacks)
        for name, home in sorted(stacks.items()):
            files = ["deploy/%s/manifest.json" % name, "deploy/%s/a/b" % name] + edge
            before = sorted({n.split("/")[1] for n in files          # the rule until HOM-1152
                             if n.startswith("deploy/") and n.count("/") >= 2} & known)
            self.assertEqual(dirs_of([{"filename": f} for f in files], known), before, name)
            self.assertEqual(before, [name])
            moved = [{"filename": home + f} for f in ("/manifest.json", "/a/b")]
            self.assertEqual(dirs_of(moved, known), [name])
            self.assertEqual(sources.stosy().katalog(name), home)

    def test_new_root_gives_the_new_paths(self):
        files = [{"filename": ".ai/modules/homepage/kod/compose.yaml"}]
        self.assertEqual(dirs_of(files, {"homepage"}), ["homepage"])

    def test_executor_reads_the_new_root_and_survives_a_broken_resolver(self):
        said = []
        github = mock.Mock(get=mock.Mock(
            return_value=[{"filename": ".ai/modules/homepage/kod/compose.yaml"}]))
        with tempfile.TemporaryDirectory() as tmp:
            executor = ex.Executor(os.path.join(tmp, "executor.json"), github=github,
                                   renowacja={"homepage"}, out=said.append)
            self.assertEqual(executor._dirs({"pr": 1}), ["homepage"])
            with mock.patch.object(sources, "STACK_PATHS", ".ai/platform/services/smoke/kod/brak.py"):
                self.assertIsNone(executor._dirs({"pr": 1}))   # read again next tick
        self.assertIn("brak.py", said[-1])

    def test_import_as_the_services_do(self):
        # merge-guard*.service: python3 -m, cwd = the checkout, PYTHONPATH = the unit folder
        code = ("from merge_guard import __main__, web, sources, wdrozenie; "
                "s = sources.stosy().stos_z_sciezki; "
                "print(wdrozenie.deploy_dirs([{'filename': 'deploy/homepage/a'}], {'homepage'}, s))")
        env = {k: v for k, v in os.environ.items() if not k.startswith("PYTHON")}
        env.update(PYTHONPATH=HERE, PYTHONDONTWRITEBYTECODE="1")
        r = subprocess.run([sys.executable, "-c", code], cwd=sources.ROOT, env=env,
                           capture_output=True, text=True, timeout=60)
        self.assertEqual((r.returncode, r.stdout.splitlines()), (0, ["['homepage']"]),
                         r.stderr)


class OldPathsStepBack(unittest.TestCase):
    """A8: session automerge and the PR timer step back while merge-guard merges the class."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.file = os.path.join(tmp.name, "merge-guard")
        self.am = load_file("automerge_k5", ex.AUTOMERGE)
        self.pp = load_file("pr_pow_k5", os.path.join(sources.ROOT, ".ai", "platform", "engine",
                                                      "pr-flow", "kod", "pr-powiadomienia"))
        self.pp.MERGE_GUARD_ENV = self.file
        self.pp.MERGE_GUARD_TRYB = os.path.join(sources.HERE, "tryb.py")

    def write(self, text):
        with open(self.file, "w", encoding="utf-8") as f:
            f.write(text)

    def test_automerge_steps_back_for_merge_guard_classes(self):
        env = {"MERGE_GUARD_UI_ENV_FILE": self.file}
        self.write("")
        self.assertTrue(self.am.merge_guard_merges("A", env))
        self.assertTrue(self.am.merge_guard_merges("B", env))
        self.assertFalse(self.am.merge_guard_merges("C", env))
        self.assertFalse(self.am.merge_guard_merges("A", dict(env, MERGE_GUARD_EXECUTOR="1")))
        self.write("SHADOW_MODE=all\n")  # the fuse: sessions merge A and B again
        self.assertFalse(self.am.merge_guard_merges("A", env))
        # no env file (CT 104): the K5 marker of the checklist decides, not this switch
        self.assertFalse(self.am.merge_guard_merges("A", {"MERGE_GUARD_UI_ENV_FILE": self.file + "x"}))

    def test_timer_sends_no_ready_notice_for_merge_guard_classes(self):
        self.write("")
        for klasa, want in (("A", True), ("B", True), ("C", False)):
            self.assertEqual(self.pp.merge_guard_merges(1, env={}, klasa_of=lambda n: klasa), want)
        self.write("SHADOW_MODE=all\n")
        self.assertFalse(self.pp.merge_guard_merges(1, env={}, klasa_of=lambda n: "A"))

        def broken(n):
            raise RuntimeError("gh: HTTP 502")
        self.write("")
        self.assertFalse(self.pp.merge_guard_merges(1, env={}, klasa_of=broken))

    def test_check_exec_allows_only_automerge_of_one_pr(self):
        ex.check_exec([sys.executable, ex.AUTOMERGE, "12"])
        for bad in ([sys.executable, ex.AUTOMERGE, "12", "--check"],
                    [sys.executable, ex.AUTOMERGE, "x"],
                    [sys.executable, ex.AUTOMERGE + "2", "12"]):
            with self.assertRaises(ex.ExecViolation):
                ex.check_exec(bad)


class FailingStatusWriter(base.FakeWriter):
    """HOM-861: the commit status write fails `fail` times, then works."""

    def __init__(self, fail=1):
        super().__init__()
        self.fail = fail

    def call(self, method, path, payload):
        if path.startswith("statuses/") and self.fail:
            self.fail -= 1
            raise gr.WriteError("gh api %s: HTTP 502" % path, 502)
        return super().call(method, path, payload)


class RenovatePR(base.PR):
    def facts(self, now):
        f = super().facts(now)
        return Facts(f.pr, f.sha, f.results, f.running, url=f.url, renovate=True)


class SameTick(K5Harness):
    """HOM-861 A2: every gate success -> the merge runs in the tick of the MERGE decision, after the
    `success` status of the head is written; a status that was not written keeps the merge for the
    next tick (K5 order: `success` first, then the merge)."""

    def test_hom861_a2_merge_in_the_same_tick_after_success(self):
        pr = self.ready(60, "A")
        src = base.FakeSource([pr])
        self.github.files[60] = [".ai/okf/a.md"]
        seen = []
        real = self.calls.run

        def run(argv, **kw):
            if argv[1] == ex.AUTOMERGE:
                seen.append([s["state"] for s in self.statuses()])
            return real(argv, **kw)
        self.calls.run = run
        self.executor.run = run
        rows = self.tick(src)
        self.assertEqual(rows[60]["action"], "MERGE")
        self.assertEqual(len(self.calls.merges), 1)
        self.assertEqual(seen, [["success"]])  # the status was on GitHub before automerge ran
        merged = self.done("AUTOMERGE")
        self.assertEqual([(x["key"], x["outcome"]) for x in merged],
                         [("mg:60:%s:automerge" % HEAD, "merged")])
        self.merged_out(src, 60)
        for _ in range(2):
            self.tick(src)
        self.assertEqual(len(self.calls.merges), 1)

    def test_hom861_a2_class_b_merges_in_the_same_tick(self):
        pr = self.ready(61, "B")
        src = base.FakeSource([pr])
        self.github.files[61] = ["deploy/homepage/config/services.yaml"]
        self.tick(src)
        self.assertEqual(len(self.calls.merges), 1)

    def test_hom1078_a1_class_b_rechecks_both_reviews_before_the_automerge_key(self):
        """HOM-1078 A1: the facts said both reviews PASS, but right before automerge GitHub shows
        `Orca review B` pending (the #981 race) or failed: no automerge, no merge key; once both
        are `success` again the next tick merges."""
        pr = self.ready(63, "B")
        src = base.FakeSource([pr])
        self.github.files[63] = ["deploy/homepage/config/services.yaml"]
        key = "mg:63:%s:automerge" % HEAD
        for last in ("pending", "failure"):
            self.github.statuses[HEAD] = [review_status("Orca review", "success", 1),
                                          review_status("Orca review B", "success", 1),
                                          review_status("Orca review B", last, 2)]
            self.tick(src)
            self.assertEqual(self.calls.merges, [], last)
            with open(ex.state_path(self.log), encoding="utf-8") as f:
                self.assertNotIn(key, json.load(f)["keys"], last)
        self.github.statuses.pop(HEAD)
        self.tick(src)
        self.assertEqual(len(self.calls.merges), 1)

    def test_hom1618_a2_new_review_names_are_read_before_the_automerge(self):
        """HOM-1618 A2: the re-read takes „Orca review B” as review B: a newer failure under the
        new name holds the merge, a newer success under it releases it."""
        pr = self.ready(69, "B")
        src = base.FakeSource([pr])
        self.github.files[69] = ["deploy/homepage/config/services.yaml"]
        self.github.statuses[HEAD] = [review_status("Orca review", "success", 1),
                                      review_status("Orca review B", "success", 1),
                                      review_status("Orca review B", "failure", 2)]
        self.tick(src)
        self.assertEqual(self.calls.merges, [])
        self.github.statuses[HEAD][-1] = review_status("Orca review B", "success", 2)
        self.tick(src)
        self.assertEqual(len(self.calls.merges), 1)

    def test_hom1251_a1_dismissed_b_failure_status_does_not_hold_the_merge(self):
        """HOM-1251 A1/A3: the owner dismissed the review B FAIL of the head, so its failed
        `Orca review B` status no longer holds automerge; a failed `Orca review` still does
        (without the dismissal: test_hom1078_a1)."""
        pr = self.ready(68, "B")
        pr.results[-1] = base.Result(pr.sha, Stage.REVIEW_B, State.FAIL, base.T0)
        src = base.FakeSource([pr])
        self.github.files[68] = ["deploy/homepage/config/services.yaml"]
        self.github.statuses[HEAD] = [review_status("Orca review", "failure", 1),
                                      review_status("Orca review B", "failure", 1)]
        pr.b_dismissed = True
        self.tick(src)
        self.assertEqual(self.calls.merges, [])  # review A failed: held
        self.github.statuses[HEAD] = [review_status("Orca review", "success", 1),
                                      review_status("Orca review B", "failure", 1)]
        self.tick(src)
        self.assertEqual(len(self.calls.merges), 1)

    def test_hom1185_renovate_b_merges_after_ci_without_review_statuses(self):
        """HOM-1185: a Renovate class B head has no reviews; the HOM-1078 re-read does not
        apply, CI alone (with its statuses, read by sources) leads to the merge."""
        pr = RenovatePR(65, "B")
        pr.add(Stage.CI, State.PASS, base.T0)
        src = base.FakeSource([pr])
        self.github.files[65] = ["deploy/homepage/compose.yaml"]
        self.github.statuses[HEAD] = [review_status("Orca review B", "failure", 1)]
        rows = self.tick(src)
        self.assertEqual(rows[65]["action"], "MERGE")
        self.assertEqual(self.statuses()[-1]["state"], "success")
        self.assertEqual(len(self.calls.merges), 1)
        self.assertNotIn("<!-- merge-guard:checklist -->", "".join(self.notes(65)))

    def test_hom1185_one_merge_per_tick(self):
        """HOM-1185: two ready PRs in one tick: one merge; the other in the next tick."""
        one, two = self.ready(66, "A"), base.PR(67, "A", sha="c" * 40)
        for stage in (Stage.CI, Stage.CHECKS, Stage.REVIEW_CLAUDE):
            two.add(stage, State.PASS, base.T0)
        src = base.FakeSource([one, two])
        self.github.files[66] = self.github.files[67] = [".ai/okf/a.md"]
        self.tick(src)
        self.assertEqual([argv[2] for argv, _, _ in self.calls.merges], ["66"])
        self.merged_out(src, 66)
        self.tick(src)
        self.assertEqual([argv[2] for argv, _, _ in self.calls.merges], ["66", "67"])

    def test_hom861_a2_status_not_written_merge_waits_for_the_next_tick(self):
        self.writer = FailingStatusWriter(fail=1)
        self.restart()
        pr = self.ready(62, "A")
        src = base.FakeSource([pr])
        self.github.files[62] = [".ai/okf/a.md"]
        rows = self.tick(src)
        self.assertEqual(rows[62]["action"], "MERGE")
        self.assertEqual(self.calls.merges, [])  # no `success` on GitHub: nothing merges
        self.tick(src)  # the status is written after the actions of this tick (HOM-847)
        self.assertEqual(self.calls.merges, [])
        self.tick(src)
        self.assertEqual(len(self.calls.merges), 1)
        self.assertEqual(self.statuses()[-1]["state"], "success")

    def test_hom861_a2_no_same_tick_merge_under_the_fuse_or_of_class_c(self):
        pr = self.ready(63, "A")
        src = base.FakeSource([pr])
        self.github.files[63] = [".ai/okf/a.md"]
        self.tick(src, live=frozenset())
        self.assertEqual(self.calls.merges, [])
        c = base.PR(64, "C")
        self.tick(base.FakeSource([c]))
        self.assertEqual(self.calls.merges, [])

    def test_hom861_a2_status_lag_of_the_merge_is_passing(self):
        """The `merge-guard` status was written milliseconds before the merge: a refusal that the
        required status is still expected is a passing error (key released, nothing stored)."""
        self.calls.merge_rc = [(5, 'automerge: gh pr merge failed: GraphQL: Required status check '
                                   '"merge-guard" is expected. (mergePullRequest)'), 0]
        pr = self.ready(65, "A")
        src = base.FakeSource([pr])
        self.github.files[65] = [".ai/okf/a.md"]
        self.tick(src)
        self.assertEqual(self.executor.stored(65), ())
        self.assertEqual([x["outcome"] for x in self.done("AUTOMERGE")], ["api_transient"])
        self.tick(src)
        self.assertEqual(len(self.calls.merges), 2)
        self.assertEqual(self.done("AUTOMERGE")[-1]["outcome"], "merged")


class BranchProtection(K5Harness):
    """HOM-847: `main` requires the `merge-guard` status (its only rule)."""
    # the stderr automerge printed for PR #1671 on 2026-12-29 (gh 2.x), word for word
    REFUSED = (
        "automerge: gh pr merge failed: X Pull request pawellinkshell/homelab#1671 is not mergeable: "
        "the base branch policy prohibits the merge.\n"
        "To have the pull request merged after all the requirements have been met, add the `--auto` flag.\n"
        "To use administrator privileges to immediately merge the pull request, add the `--admin` flag.")
    CONFLICT = (
        "automerge: gh pr merge failed: X Pull request pawellinkshell/homelab#1787 is not mergeable: "
        "the merge commit cannot be cleanly created.\n"
        "To have the pull request merged after all the requirements have been met, add the `--auto` flag.")

    def source(self, number):
        self.reporter.clock = lambda: self.now
        self.github.files[number] = [".ai/okf/a.md"]
        return base.FakeSource([self.ready(number, "A")])

    def test_hom847_a1_refusal_by_the_branch_policy_is_passing(self):
        """GitHub does not see the written status yet: no `nieznane`, the next tick merges."""
        self.calls.merge_rc = [(5, self.REFUSED), 0]
        src = self.source(70)
        self.tick(src)
        self.assertEqual(self.executor.stored(70), ())
        [first] = self.done("AUTOMERGE")
        self.assertEqual(first["outcome"], "api_transient")
        self.assertIn("merge-guard", first["reason"])  # not the tail of gh's hints
        self.tick(src)
        self.assertEqual(self.done("AUTOMERGE")[-1]["outcome"], "merged")

    def test_hom847_a1_a_conflict_is_still_a_nieznane(self):
        self.calls.merge_rc = [(5, self.CONFLICT)]
        self.tick(self.source(71))
        self.assertEqual([r.state for r in self.executor.stored(71)], [State.UNKNOWN])

    def test_hom847_a1_no_automerge_until_the_status_is_written(self):
        """The `success` write fails for longer than API_RETRY_WINDOW: automerge never runs, no
        `nieznane`, no escalation; the merge comes once the write works."""
        self.writer = FailingStatusWriter(fail=7)
        self.restart()
        src = self.source(72)
        start = self.now
        while self.writer.fail:
            self.tick(src)
            self.assertEqual(self.calls.merges, [])
        self.assertGreater(self.now - start, ex.API_RETRY_WINDOW)
        for _ in range(8):  # the longest backoff, then the merge
            self.tick(src)
        self.assertEqual(self.executor.stored(72), ())
        self.assertEqual(len(self.calls.merges), 1)
        self.assertEqual(self.done("AUTOMERGE")[-1]["outcome"], "merged")

    def test_hom847_a1_the_retry_waits_for_the_status_too(self):
        """#1473, #1633: a `hold` made the status `pending`; the RETRY of the merge ran before the
        reporter wrote `success` again and was refused."""
        self.calls.merge_rc = [4, 0]
        src = self.source(73)
        self.tick(src)
        self.assertEqual(len(self.executor.stored(73)), 1)
        self.reporter.state["by_sha"][HEAD] = "pending"
        self.assertEqual(self.tick(src)[73]["action"], "RETRY")
        self.assertEqual(len(self.calls.merges), 1)
        self.assertEqual(self.reporter.state["by_sha"][HEAD], "success")
        self.tick(src)
        self.assertEqual(len(self.calls.merges), 2)
        self.assertEqual(self.done("AUTOMERGE")[-1]["outcome"], "merged")


class NoteBackoff(K5Harness):
    """HOM-847 A2: the checklist note after the merge is retried like the reporter's writes."""

    def setUp(self):
        super().setUp()
        self.tries, self.broken = [], True
        real = self.reporter.note

        def note(pr, comment_id, body):
            self.tries.append(self.now)
            if self.broken:
                raise gr.WriteError("gh api issues/comments/1: HTTP 502", 502)
            return real(pr, comment_id, body)
        self.reporter.note = note
        self.entry = wdrozenie.new_entry(80, "A", HEAD, MERGE_SHA, self.now, [], 1)
        self.executor.state["wdrozenia"]["80"] = self.entry

    def follow(self, seconds):
        for _ in range(seconds // 60):
            self.now += 60
            self.executor.follow(self.now)

    def test_hom847_a2_note_is_retried_with_a_gap_and_never_given_up(self):
        self.follow(3 * 3600)
        gaps = [b - a for a, b in zip(self.tries, self.tries[1:])]
        self.assertEqual(gaps[:5], [60, 60, 600, 1200, 1800])
        self.assertEqual(set(gaps[5:]), {gr.BACKOFF_MAX})
        self.broken = False
        self.follow(gr.BACKOFF_MAX)
        self.assertIn("scalony przez merge-guard", self.notes(80)[-1])
        n = len(self.tries)
        self.follow(3600)
        self.assertEqual(len(self.tries), n)  # written once

    def test_hom847_a2_an_entry_latched_by_the_old_code_is_written(self):
        self.entry["note_fails"] = 3
        self.broken = False
        self.follow(60)
        self.assertEqual(len(self.notes(80)), 1)

    def test_hom847_a2_a_new_text_does_not_wait_for_the_old_gap(self):
        self.follow(180)
        self.entry["results"] = {"homepage": None}
        with mock.patch.object(wdrozenie, "note_body", return_value="inny tekst"):
            self.follow(60)
        self.assertEqual(len(self.tries), 4)


class FakeGit:
    """HOM-861 A3: the git calls of advance_checkout; `ancestor` answers merge-base."""

    def __init__(self, ancestor=True, fail=None):
        self.calls, self.ancestor, self.fail = [], ancestor, fail

    def run(self, argv, **kw):
        ex.check_exec(argv)
        self.calls.append(argv[3])
        if argv[3] == self.fail:
            return subprocess.CompletedProcess(argv, 128, "", "fatal: unable to access")
        if argv[3] == "merge-base":
            return subprocess.CompletedProcess(argv, 0 if self.ancestor else 1, "", "")
        return subprocess.CompletedProcess(argv, 0, "", "")


class MainRo(unittest.TestCase):
    """HOM-861 A3 (owner D4): after its own merge merge-guard fast-forwards main-ro to origin/main
    under the lock of ct103-zadanie, never on a failed merge, never outside main-ro."""
    WT = "/home/claude/homelab/.claude/worktrees/main-ro"

    def setUp(self):
        self.out, self.locks = [], []

    def lock(self, path):
        held = self.held

        @contextlib.contextmanager
        def ctx():
            self.locks.append(path)
            yield not held
        return ctx()

    held = False

    def advance(self, git):
        return ex.advance_checkout(self.WT, "/home/claude/.cache/ct103-zadanie.lock", run=git.run,
                                   out=self.out.append, lock=self.lock)

    def test_hom861_a3_fast_forward(self):
        git = FakeGit()
        self.assertEqual(self.advance(git), "moved")
        self.assertEqual(git.calls, ["fetch", "merge-base", "checkout"])
        self.assertEqual(self.locks, ["/home/claude/.cache/ct103-zadanie.lock"])

    def test_hom861_a3_never_anything_but_a_fast_forward(self):
        git = FakeGit(ancestor=False)
        self.assertEqual(self.advance(git), "not_ff")
        self.assertNotIn("checkout", git.calls)

    def test_hom861_a3_busy_lock_runs_nothing(self):
        self.held = True
        git = FakeGit()
        self.assertEqual(self.advance(git), "busy")
        self.assertEqual(git.calls, [])

    def test_hom861_a3_failed_fetch_keeps_the_checkout(self):
        git = FakeGit(fail="fetch")
        self.assertEqual(self.advance(git), "failed")
        self.assertEqual(git.calls, ["fetch"])

    def test_hom861_a3_only_main_ro(self):
        self.assertEqual(ex.main_ro(self.WT), self.WT)
        self.assertIsNone(ex.main_ro("/home/dev/orca-dev-hom-861/homelab"))
        self.assertIsNone(ex.main_ro(sources.ROOT))  # a test or dev checkout never moves
        for bad in (["git", "-C", "/home/dev/homelab", "fetch", "-q", "origin", "main"],
                    ["git", "-C", self.WT, "reset", "--hard", "origin/main"],
                    ["git", "-C", self.WT, "checkout", "-q", "--detach", "origin/x"]):
            with self.assertRaises(ex.ExecViolation):
                ex.check_exec(bad)

    @unittest.skipUnless(sys.platform != "win32", "flock(2) is Linux-only")
    def test_hom861_a3_real_flock_excludes_flock1(self):
        """The lock is flock(2), like `flock -w 120 9` in ct103-zadanie (not a POSIX record lock)."""
        import fcntl
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "ct103-zadanie.lock")
            with open(path, "w") as f:
                fcntl.flock(f, fcntl.LOCK_EX)
                with ex.flock_nb(path) as got:
                    self.assertFalse(got)
            with ex.flock_nb(path) as got:
                self.assertTrue(got)


class MainRoAfterMerge(K5Harness):
    """A3 wiring: the executor moves main-ro only on `merged`, also when `follow` settles a merge."""

    def restart(self):
        super().restart()
        self.git = getattr(self, "git", None) or []
        self.executor.advance = lambda: self.git.append("advance") or "moved"

    def test_hom861_a3_moved_after_merge_only(self):
        pr = self.ready(70, "A")
        src = base.FakeSource([pr])
        self.github.files[70] = [".ai/okf/a.md"]
        self.tick(src)
        self.assertEqual(self.git, ["advance"])

    def test_hom861_a3_not_moved_on_failed_merge(self):
        self.calls.merge_rc = [5]
        pr = self.ready(71, "A")
        src = base.FakeSource([pr])
        self.github.files[71] = [".ai/okf/a.md"]
        self.tick(src)
        self.tick(src)
        self.assertEqual(self.git, [])

    def test_hom861_a3_moved_after_a_crash_settled_by_follow(self):
        pr = self.ready(72, "A")
        src = base.FakeSource([pr])
        self.github.files[72] = [".ai/okf/a.md"]

        def crash(*a, **k):
            raise KeyboardInterrupt
        self.executor._settle = crash
        with self.assertRaises(KeyboardInterrupt):
            self.tick(src)
        self.merged_out(src, 72)
        self.restart()
        self.tick(src)
        self.assertEqual(self.git, ["advance"])


class MainRoPending(K5Harness):
    """Review B 0b2b9d8f: a busy lock (the timer may have fetched before the merge) leaves the move
    pending; the next ticks try again until it moved, at most ADVANCE_TRIES."""

    def restart(self):
        super().restart()
        self.answers = getattr(self, "answers", None) or []
        self.asked = getattr(self, "asked", None) or []

        def advance():
            got = self.answers.pop(0) if self.answers else "moved"
            self.asked.append(got)
            return got
        self.executor.advance = advance

    def merge(self, number):
        pr = self.ready(number, "A")
        src = base.FakeSource([pr])
        self.github.files[number] = [".ai/okf/a.md"]
        self.tick(src)
        self.merged_out(src, number)
        return src

    def test_hom861_busy_lock_is_tried_again_next_tick(self):
        self.answers = ["busy"]
        src = self.merge(73)
        self.assertEqual(self.asked, ["busy"])
        self.tick(src, advance=60)
        self.assertEqual(self.asked, ["busy", "moved"])
        for _ in range(3):
            self.tick(src, advance=60)
        self.assertEqual(self.asked, ["busy", "moved"])  # moved: nothing pending

    def test_hom861_pending_move_is_bounded(self):
        self.answers = ["failed"] * 50
        src = self.merge(74)
        for _ in range(ex.ADVANCE_TRIES + 5):
            self.tick(src, advance=60)
        self.assertEqual(len(self.asked), 1 + ex.ADVANCE_TRIES)

    def test_hom861_not_ff_is_not_tried_again(self):
        self.answers = ["not_ff"]
        src = self.merge(75)
        for _ in range(3):
            self.tick(src, advance=60)
        self.assertEqual(self.asked, ["not_ff"])


class ApiWindow(base.Sandbox):
    """HOM-861: with a 60 s tick the passing API errors still have about an hour, not 12 ticks."""

    def test_hom861_api_errors_bounded_by_time_not_ticks(self):
        pr = base.PR(80, "C")
        pr.add(Stage.CI, State.PASS, base.T0)
        pr.add(Stage.CHECKS, State.PASS, base.T0)
        src = base.FakeSource([pr])
        self.calls.review = (2, "", "pr-review: gh pr view 80: HTTP 502: Bad Gateway")
        for _ in range(ex.MAX_API_RETRIES + 5):
            self.tick(src, advance=60)
        self.assertEqual(self.executor.stored(80), ())  # 17 min: still passing
        self.tick(src, advance=ex.API_RETRY_WINDOW)
        self.assertEqual([r.state for r in self.executor.stored(80)], [State.UNKNOWN])


class OneRetryRule(K5Harness):
    """HOM-888 A3: every source of `nieznane` takes the same rule, `engine.after_unknown`: one
    automatic retry per (head, stage), then the owner. A passing GitHub API error is no `nieznane`
    within one window per (PR, head, stage); the window is not renewed after the first one."""
    API = "pr-review: gh pr view %d --json state,headRefOid: HTTP 502: Bad Gateway"

    def reviewable(self, n, klasa="C"):
        pr = base.PR(n, klasa)
        pr.add(Stage.CI, State.PASS, base.T0)
        pr.add(Stage.CHECKS, State.PASS, base.T0)
        return pr, base.FakeSource([pr])

    def first_unknown(self, source):
        """Drive one source until its first stored `nieznane`: (PR number, source, stage, the
        advance of the ticks after it, the rows of the tick that stored it)."""
        self.calls.review = (0, "started run %s for PR" % base.RUN, "")
        if source == "exit":  # pr-review start: an exit code that is no fact
            pr, src = self.reviewable(61)
            self.calls.review = (3, "", "Orca: registry down")
            return 61, src, "recenzja_claude", 60, self.tick(src)
        if source == "watchdog":  # started, then silent
            pr, src = self.reviewable(62)
            step = iter(range(1, 10 ** 6))  # a clock that moves within a tick, as time.time()
            self.executor.clock = lambda: self.now + next(step) * 1e-3
            self.tick(src)
            return 62, src, "recenzja_claude", ex.WATCHDOG, self.tick(src, advance=ex.WATCHDOG)
        if source == "merge":  # automerge refused (a conflict)
            self.calls.merge_rc = [5]
            pr, src = self.to_merge(63, "A")
            with open(shadow.snapshot_path(self.log), encoding="utf-8") as f:  # that tick's rows
                return 63, src, "scalenie", 60, {r["pr"]: r for r in json.load(f)["prs"]}
        if source == "api":  # GitHub failing for the whole window
            pr, src = self.reviewable(64)
            self.calls.review = (2, "", self.API % 64)
            for _ in range(ex.MAX_API_RETRIES):
                self.tick(src, advance=60)
            return 64, src, "recenzja_claude", 60, self.tick(src, advance=ex.API_RETRY_WINDOW)
        raise AssertionError(source)

    FORECAST = {"ponowienie": "RETRY", "eskalacja": "ESCALATE"}

    def forecast(self, n):
        """The panel's next action for PR n, from this sandbox's files (no fuse)."""
        env_file = os.path.join(self.dir, "merge-guard")
        with open(env_file, "w", encoding="utf-8") as f:
            f.write("")

        class Account:
            def read(self):
                return {"state": "OK", "plan": "Max"}
        status = web.Panel(self.log, Account(), env={}, clock=lambda: self.now,
                           env_file=env_file).status()
        kinds = [u["kind"] for u in status["upcoming"] if u["pr"] == n]
        return kinds[0] if kinds else None

    def test_every_source_retries_once_then_asks_the_owner(self):
        self.assertEqual((engine.after_unknown(1), engine.after_unknown(2), engine.after_unknown(3)),
                         (Action.RETRY, Action.ESCALATE, Action.ESCALATE))
        for source in ("exit", "watchdog", "merge", "api"):
            with self.subTest(source=source):
                n, src, stage, advance, rows = self.first_unknown(source)
                actions, said = [rows[n]["action"]], []
                for _ in range(4):
                    kind = self.forecast(n)  # what the panel says the next tick does
                    rows = self.tick(src, advance=advance)
                    actions.append(rows[n]["action"])
                    if kind in self.FORECAST:
                        said.append(kind)
                        self.assertEqual(rows[n]["action"], self.FORECAST[kind], (source, kind))
                    if rows[n]["action"] == "ESCALATE":
                        break
                if source != "watchdog":  # the watchdog's answer is not forecast (no stored result)
                    self.assertEqual(said, ["ponowienie", "eskalacja"], source)
                self.assertEqual(actions.count("RETRY"), 1, actions)
                self.assertEqual(actions[-1], "ESCALATE", actions)
                self.assertEqual(rows[n]["stages"], [stage])
                self.assertEqual(rows[n]["rounds"], 0)
                self.assertEqual([r.state for r in self.executor.stored(n) if r.stage.value == stage],
                                 [State.UNKNOWN, State.UNKNOWN])

    def test_the_api_window_is_not_renewed_after_its_nieznane(self):
        """main 2350483 reset the budget (`base`) after the first `nieznane`, so the RETRY got a
        second hour of passing errors; now the next API error is the second `nieznane`."""
        n, src, _, _, _ = self.first_unknown("api")
        self.assertEqual([r.state for r in self.executor.stored(n)], [State.UNKNOWN])
        self.tick(src, advance=60)  # RETRY: the review start fails on the API again
        self.assertEqual([r.state for r in self.executor.stored(n)], [State.UNKNOWN, State.UNKNOWN])
        self.assertEqual(self.tick(src, advance=60)[n]["action"], "ESCALATE")


class ReadsPerTick(unittest.TestCase):
    """HOM-861 A1: GitHub reads of one tick, for the rate limit at a 60 s interval."""

    def test_hom861_a1_reads_per_tick(self):
        calls = []

        def run(argv, **kw):
            sources.check_read_only(argv)
            calls.append(argv[5])
            return subprocess.CompletedProcess(argv, 0, "", "")
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        src = sources.Source(sources.GitHub("gh", run=run), tmp.name, os.path.join(tmp.name, "u"))
        prs = [{"number": n, "sha": chr(97 + n) * 40, "title": "t", "user": "PawelLinkshell",
                "body": "Depends-On: #1" if n == 5 else ""} for n in range(1, 6)]
        prs.append({"number": 9, "sha": "f" * 40, "user": "renovate[bot]"})
        for pr in prs:
            src.facts(pr, base.T0)
        # 4 reads per PR (files, CI runs, statuses, comments), +1 per Depends-On; Renovate
        # (HOM-1185) 3, no comments (+1 conflict read only once its CI passed)
        self.assertEqual(len(calls), 4 * 5 + 1 + 3)
        self.assertEqual(__import__("merge_guard.__main__", fromlist=["x"]).DEFAULT_INTERVAL, 60)


if __name__ == "__main__":
    unittest.main()
