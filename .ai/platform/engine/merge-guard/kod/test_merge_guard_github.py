#!/usr/bin/env python3
"""Tests of merge-guard K2 (HOM-818): entry gates, the check `merge-guard`, the checklist comment.
No network, no gh: the runner is a fake that records every command line.

python3 .ai/platform/engine/merge-guard/kod/test_merge_guard_github.py
"""
import contextlib
import io
import itertools
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
from merge_guard import __main__ as cli  # noqa: E402
from merge_guard import account, engine, github_reporter as gr, shadow, sources  # noqa: E402
from merge_guard.model import (CLOSED, MERGED, OPEN, UNREAD, Action, Decision, Dependency,  # noqa: E402
                               Facts, Result, Stage, State)
from test_merge_guard_shadow import FakeGh, check, github  # noqa: E402
from test_merge_guard import old_base  # noqa: E402

HEAD, OLD = "a" * 40, "b" * 40
NOW = 1_000_000.0
I, CI, RC, CLAUDE = Stage.INTAKE, Stage.CI, Stage.CHECKS, Stage.REVIEW_CLAUDE


def result(stage, state=State.PASS, sha=HEAD, **kw):
    return Result(sha, stage, state, NOW - 100, **kw)


def intake(klasa="A"):
    return result(I, klasa=klasa, needs_eval=False)


def facts(*results, **kw):
    return Facts(kw.pop("pr", 1), HEAD, tuple(results), frozenset(), **kw)


def go(f):
    return engine.decide(f, NOW)


def row_of(f, d, title="t"):
    return shadow.pr_row(title, f, d)


class EntryGates(unittest.TestCase):
    """A1-A3: Draft, wip, hold, Depends-On, guard:override."""

    def test_draft_wip_and_hold_hold_the_entry(self):
        for kw, gate in ((dict(draft=True), "draft"), (dict(labels=("wip",)), "wip"),
                         (dict(labels=("hold", "docs")), "hold")):
            d = go(facts(intake(), **kw))
            self.assertEqual((d.action, d.stages, d.gates), (Action.HOLD_GATE, (I,), (gate,)), kw)

    def test_a_held_pr_starts_nothing(self):
        passed = [intake(), result(CI), result(RC)]
        self.assertEqual(go(facts(*passed, labels=("hold",))).action, Action.HOLD_GATE)
        self.assertEqual(go(facts(*passed)).action, Action.START)

    def test_depends_on_waits_for_every_unmerged_pr(self):
        deps = (Dependency(7, MERGED), Dependency(9, OPEN), Dependency(8, CLOSED), Dependency(5, UNREAD))
        d = go(facts(intake(), depends_on=deps))
        self.assertEqual(d.gates, ("depends-on:#5", "depends-on:#8", "depends-on:#9"))
        self.assertIn("czeka na scalenie #9", d.reason)
        self.assertNotIn("#7", d.reason)

    def test_merged_dependencies_do_not_hold(self):
        d = go(facts(depends_on=(Dependency(7, MERGED),)))
        self.assertEqual((d.action, d.gates), (Action.START, ()))

    def test_override_lets_hold_labels_and_dependencies_through(self):
        f = facts(labels=("wip", "hold", "guard:override"), depends_on=(Dependency(9, OPEN),))
        d = go(f)
        self.assertEqual((d.action, d.stages, d.gates), (Action.START, (I,), ()))
        self.assertEqual(d.override, ("wip", "hold", "depends-on:#9"))

    def test_override_never_lets_a_draft_through(self):
        d = go(facts(draft=True, labels=("wip", "guard:override")))
        self.assertEqual((d.action, d.gates, d.override), (Action.HOLD_GATE, ("draft",), ("wip",)))

    def test_an_unused_override_label_leaves_no_trace(self):
        self.assertEqual(go(facts(labels=("guard:override",))).override, ())

    @old_base
    def test_override_does_not_touch_fail_or_the_round_limit(self):
        failed = [intake(), result(CI, State.FAIL), result(RC)]
        d = go(facts(*failed, labels=("hold", "guard:override")))
        self.assertEqual((d.action, d.override), (Action.RETURN_FOR_FIX, ("hold",)))
        spent = [result(CLAUDE, State.FAIL, sha=chr(98 + i) * 40) for i in range(5)]
        d = go(facts(intake(), result(CI), result(RC), *spent, labels=("hold", "guard:override")))
        self.assertTrue(d.exhausted)

    def test_a_closed_pr_ignores_the_gates(self):
        f = facts(intake(), labels=("hold",), closed=True)
        self.assertEqual(go(f).action, Action.DONE)

    def test_renovate_is_held_like_any_pr(self):  # HOM-1185: no SKIP
        d = go(facts(intake("B"), result(CI), renovate=True, labels=("hold",)))
        self.assertEqual((d.action, d.gates), (Action.HOLD_GATE, ("hold",)))


class Parsing(unittest.TestCase):
    def test_depends_on_lines(self):
        body = ("Opis\nDepends-On: #12\n- depends on: #13, #14 oraz https://github.com/o/r/pull/15\n"
                "<!-- Depends-On: #99 -->\n> Depends-On: #12\nDepends-On: #3\nnie Depends-On #77\n")
        self.assertEqual(sources.parse_depends_on(body, own=3), [12, 13, 14, 15])
        self.assertEqual(sources.parse_depends_on(None), [])

    def test_the_number_of_references_is_bounded(self):
        body = "Depends-On: " + " ".join("#%d" % n for n in range(1, 40))
        self.assertEqual(len(sources.parse_depends_on(body)), sources.MAX_DEPENDENCIES)

    def test_dependency_state(self):
        self.assertEqual(sources.dependency_state({"state": "closed", "merged_at": "2026-12-01"}), MERGED)
        self.assertEqual(sources.dependency_state({"state": "closed", "merged_at": None}), CLOSED)
        self.assertEqual(sources.dependency_state({"state": "open", "merged_at": None}), OPEN)
        self.assertEqual(sources.dependency_state(None), UNREAD)

    def test_checklist_comment_is_the_owners_oldest_with_the_marker(self):
        marker = sources.CHECKLIST_MARKER
        comments = [{"id": 5, "body": marker + " x", "author_association": "NONE"},
                    {"id": 7, "body": marker + " a", "author_association": "OWNER"},
                    {"id": 9, "body": marker + " b", "author_association": "OWNER"}]
        self.assertEqual(sources.checklist_comment(comments), {"id": 7, "body": marker + " a"})
        self.assertEqual(sources.checklist_comment(comments[:1]), {})


class Reading(unittest.TestCase):
    """The source reads labels, the body and the state of every dependency."""

    def facts(self, pr, deps):
        data = github({1: (HEAD, ".ai/okf/a.md", [check("success")], [])})
        data["pulls"][0].update(pr)
        data.update(deps)
        gh = FakeGh(data)
        with tempfile.TemporaryDirectory() as tmp:
            source = sources.Source(sources.GitHub("/fake/gh", run=gh), tmp, os.path.join(tmp, "u"))
            return source.facts(source.open_prs()[0] | pr, NOW), gh

    def test_labels_and_dependencies(self):
        f, gh = self.facts({"labels": ["hold"], "body": "Depends-On: #8, #9"},
                           {"pulls/8": [{"state": "closed", "merged_at": "2026-12-01T00:00:00Z"}],
                            "pulls/9": [{"state": "open", "merged_at": None}]})
        self.assertEqual(f.labels, ("hold",))
        self.assertEqual(f.depends_on, (Dependency(8, MERGED), Dependency(9, OPEN)))
        for argv in gh.calls:
            sources.check_read_only(argv)

    def test_hom1368_link_only_stack_move_is_classed_like_the_label(self):
        """HOM-1368 A1 (#1174, #1169): intake reads `patch` and the file modes, so a stack README
        moved with only its link targets changed is class B as in pr-etykiety; HOM-1320 A2: the
        same move with another file mode is C. Every read stays a plain GET."""
        old, new, base, mb = "deploy/spliit/README.md", ".ai/modules/spliit/kod/README.md", OLD, "d" * 40
        move = {"filename": new, "status": "renamed", "previous_filename": old, "changes": 2,
                "patch": "@@ -3 +3 @@\n-Zobacz [opis](../../docs/spliit.md).\n"
                         "+Zobacz [opis](../../../../docs/spliit.md)."}
        for mode, want in (("100644", "B"), ("100755", "C")):
            data = github({1: (HEAD, ".ai/okf/a.md", [check("success")], [])})
            data["pulls"][0]["base"] = base
            data["pulls/1/files"] = [move]
            data["compare/%s...%s" % (base, HEAD)] = [{"merge_base_commit": {"sha": mb}}]
            data["git/trees/" + mb] = [{"tree": [{"path": old, "mode": "100644"}]}]
            data["git/trees/" + HEAD] = [{"tree": [{"path": new, "mode": mode}]}]
            gh = FakeGh(data)
            with tempfile.TemporaryDirectory() as tmp:
                source = sources.Source(sources.GitHub("/fake/gh", run=gh), tmp, os.path.join(tmp, "u"))
                f = source.facts(source.open_prs()[0], NOW)
            self.assertEqual(f.results[0].klasa, want, mode)
            for argv in gh.calls:
                sources.check_read_only(argv)
            self.assertTrue(all("patch" in a[7] for a in gh.calls if a[5].endswith("/files?per_page=100")))

    def test_hom1203_the_head_history_is_read_only_past_the_owners_rounds(self):
        """HOM-1203: with the owner's rounds used up, one compare base...head gives the history
        (sha, parents, tree; the merge base without parents); below that nothing is read, and a
        failed read leaves the history empty (no auto round)."""
        base, mb, fix = OLD, "d" * 40, "c" * 40
        rows = [{"sha": mb, "tree": "t0", "parents": []},
                {"sha": fix, "tree": "t1", "parents": [mb]},
                {"sha": HEAD, "tree": "t2", "parents": [fix]}]
        for extra, broken, want in ((engine.MAX_EXTRA, (), ((mb, (), "t0"), (fix, (mb,), "t1"),
                                                            (HEAD, (fix,), "t2"))),
                                    (engine.MAX_EXTRA - 1, (), ()),
                                    (engine.MAX_EXTRA, ("compare/%s...%s" % (base, HEAD),), ())):
            data = github({1: (HEAD, ".ai/okf/a.md", [check("success")], [])})
            data["pulls"][0]["base"] = base
            data["compare/%s...%s" % (base, HEAD)] = rows + rows[:1]  # the merge base per page
            gh = FakeGh(data, broken)
            with tempfile.TemporaryDirectory() as tmp, \
                    mock.patch.object(sources, "extra_rounds", return_value=extra):
                source = sources.Source(sources.GitHub("/fake/gh", run=gh), tmp, os.path.join(tmp, "u"))
                f = source.facts(source.open_prs()[0], NOW)
            self.assertEqual(f.commits, want, extra)
            compares = [a for a in gh.calls if "/compare/" in a[5]]
            self.assertEqual(len(compares), 1 if extra == engine.MAX_EXTRA else 0, extra)
            for argv in gh.calls:
                sources.check_read_only(argv)

    def test_extra_rounds_come_only_from_the_owners_file(self):
        """HOM-865 A3: a line `<PR> <N> HOM-xx` of the owner's file (root-owned, written by nobody
        else) gives N more fix rounds; a label never does, an agent cannot write the file."""
        if os.name != "posix":
            self.skipTest("file owner and mode checks need POSIX (CT 103/104)")
        me = os.getuid()
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "rundy")
            with open(path, "w", encoding="utf-8") as f:
                f.write("# komentarz\n1 2 HOM-865 jeszcze dwie\n1 1 HOM-865\n7 9 HOM-1 inny PR\n"
                        "1 5\n1 x HOM-1\n1 10 HOM-1\n" + "9" * 5000 + " 3 HOM-1\n")
            os.chmod(path, 0o644)
            self.assertEqual(sources.extra_rounds(path, 1, owner=me), 2)
            self.assertEqual(sources.extra_rounds(path, 7, owner=me), 9)
            self.assertEqual(sources.extra_rounds(path, 3, owner=me), 0)
            self.assertEqual(sources.extra_rounds(path, 1, owner=me + 1), 0)  # not the owner's
            os.chmod(path, 0o666)
            self.assertEqual(sources.extra_rounds(path, 1, owner=me), 0)  # others may write
            self.assertEqual(sources.extra_rounds(os.path.join(tmp, "nope"), 1, owner=me), 0)
            self.assertEqual(sources.extra_rounds(None, 1), 0)
        f, _ = self.facts({"labels": ["guard:rundy+2", "guard:override"]}, {})
        self.assertEqual(f.extra_rounds, 0)  # no file given: never the host's

    def test_hom1251_b_dismissed_only_by_the_owners_line_of_the_head(self):
        """HOM-1251 A2/A3: a line `<PR> B <sha> HOM-xx` of the owner's rounds file dismisses the
        Codex FAIL of that head only; another SHA, PR, a short SHA or a writable file never does,
        and the line grants no rounds."""
        if os.name != "posix":
            self.skipTest("file owner and mode checks need POSIX (CT 103/104)")
        me, head, other = os.getuid(), "a" * 40, "b" * 40
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "rundy")
            with open(path, "w", encoding="utf-8") as f:
                f.write("1 B %s HOM-1251 panel 2026-12-09T10:00:00Z\n7 B %s\n7 B aaaaaaa HOM-1\n"
                        "8 b %s HOM-1\n" % (head, other, other))
            os.chmod(path, 0o644)
            self.assertTrue(sources.b_dismissed(path, 1, head, owner=me))
            self.assertFalse(sources.b_dismissed(path, 1, other, owner=me))  # A3: a new head
            self.assertFalse(sources.b_dismissed(path, 2, head, owner=me))
            self.assertFalse(sources.b_dismissed(path, 7, other, owner=me))  # no HOM-xx
            self.assertFalse(sources.b_dismissed(path, 8, other, owner=me))
            self.assertEqual(sources.extra_rounds(path, 1, owner=me), 0)
            self.assertFalse(sources.b_dismissed(path, 1, head, owner=me + 1))  # not the owner's
            os.chmod(path, 0o664)
            self.assertFalse(sources.b_dismissed(path, 1, head, owner=me))  # others may write
            self.assertFalse(sources.b_dismissed(os.path.join(tmp, "nope"), 1, head, owner=me))
        self.assertFalse(sources.b_dismissed(None, 1, head))

    def test_the_rounds_file_is_read_only_as_a_regular_file(self):
        """HOM-865 (review B1 of 863f1ef): a FIFO (or any non-regular file) at the path gives no
        grant and never blocks the tick."""
        if os.name != "posix":
            self.skipTest("FIFOs need POSIX (CT 103/104)")
        import threading
        with tempfile.TemporaryDirectory() as tmp:
            fifo = os.path.join(tmp, "rundy")
            os.mkfifo(fifo, 0o644)
            got = []
            t = threading.Thread(target=lambda: got.append(
                sources.extra_rounds(fifo, 1, owner=os.getuid())), daemon=True)
            t.start()
            t.join(5)
            self.assertFalse(t.is_alive(), "reading a FIFO blocked")
            self.assertEqual(got, [0])
            self.assertEqual(sources.extra_rounds(tmp, 1, owner=os.getuid()), 0)  # a directory

    def test_production_reads_grants_only_from_the_fixed_path(self):
        """HOM-865 (review B5 of 863f1ef): no environment variable moves the rounds file; only a
        caller of main() (tests) passes another path."""
        import inspect
        self.assertEqual(inspect.signature(cli.main).parameters["rounds_file"].default,
                         sources.ROUNDS_FILE)
        self.assertEqual(sources.ROUNDS_FILE, "/etc/homelab/merge-guard-rundy")
        with open(cli.__file__, encoding="utf-8") as f:
            self.assertNotIn("MERGE_GUARD_ROUNDS_FILE", f.read())

    def test_an_unreadable_dependency_holds_instead_of_failing(self):
        data = github({1: (HEAD, ".ai/okf/a.md", [check("success")], [])})
        data["pulls"][0]["body"] = "Depends-On: #8"
        gh = FakeGh(data, broken=("pulls/8",))
        with tempfile.TemporaryDirectory() as tmp:
            source = sources.Source(sources.GitHub("/fake/gh", run=gh), tmp, os.path.join(tmp, "u"))
            f = source.facts(source.open_prs()[0] | {"body": "Depends-On: #8"}, NOW)
        self.assertEqual(f.depends_on, (Dependency(8, UNREAD),))
        self.assertEqual(go(f).action, Action.HOLD_GATE)


def decision(action, stages=(), **kw):
    return Decision(1, HEAD, action, tuple(stages), "r", "A", **kw)


class StateMapping(unittest.TestCase):
    """A4: the states of the check."""

    def conclusion(self, f, d):
        o = gr.outcome(f, d, row_of(f, d))
        return (o.status, o.conclusion)

    def test_every_action(self):
        f = facts(intake())
        for action, stages, want in (
                (Action.START, (CI,), ("in_progress", None)),
                (Action.RETRY, (CI,), ("in_progress", None)),
                (Action.WAIT, (CI,), ("in_progress", None)),
                (Action.HOLD_LIMIT, (CLAUDE,), ("in_progress", None)),
                (Action.HOLD_GATE, (I,), ("in_progress", None)),
                (Action.RETURN_FOR_FIX, (CI,), ("completed", "failure")),
                (Action.WAIT_PUSH, (CI,), ("completed", "failure")),
                (Action.ESCALATE, (CI,), ("completed", "action_required")),
                (Action.WAIT_OWNER, (CI,), ("completed", "action_required")),
                (Action.ASK_OWNER_MERGE, (Stage.MERGE,), ("completed", "action_required")),  # A
                (Action.WAIT_OWNER, (Stage.MERGE,), ("completed", "action_required")),
                (Action.MERGE, (Stage.MERGE,), ("completed", "success")),
                (Action.WAIT, (Stage.MERGE,), ("completed", "success")),
                (Action.DEPLOY, (Stage.DEPLOY,), ("completed", "success"))):
            self.assertEqual(self.conclusion(f, decision(action, stages)), want, action)

    def test_hom1951_a_conflicted_sync_names_the_conflict(self):
        """The author sees why the PR came back; a FAIL of a stage keeps its own title."""
        f, row = facts(intake("C"), result(CI)), {"reason": "", "klasa": "C", "statuses": {}}
        for keys, want in ((("mg:1:%s:sync:conflict" % HEAD,), "konflikt z `main`"),
                           (("mg:1:%s:return" % HEAD,), "PR wraca do poprawki")):
            d = decision(Action.WAIT_PUSH, (CI,), keys=keys)
            out = gr.outcome(f, d, dict(row, action="WAIT_PUSH", stages=["ci"]))
            self.assertEqual(out.conclusion, "failure")
            self.assertIn(want, out.title)

    def test_an_owner_wait_is_never_neutral_or_success(self):
        """Escalations stay `action_required` (a status shows `pending`), for class C too; class A/B
        never gets the K6 owner-merge `success` (K5's second failed merge escalates on `scalenie`)."""
        c, a = facts(intake("C")), facts(intake("A"))
        for f, action, stages in ((c, Action.ESCALATE, (CI,)), (c, Action.WAIT_OWNER, (CLAUDE,)),
                                  (c, Action.ESCALATE, (Stage.MERGE,)),
                                  (a, Action.ESCALATE, (Stage.MERGE,)),
                                  (a, Action.WAIT_OWNER, (Stage.MERGE,)),
                                  (a, Action.ASK_OWNER_MERGE, (Stage.MERGE,))):
            self.assertEqual(self.conclusion(f, decision(action, stages))[1], "action_required",
                             (f.results[0].klasa, action, stages))

    def test_hom2317_an_owner_wait_on_an_unknown_ci_result_names_it(self):
        """renowacja reads this exact title (MG_CI_UNKNOWN) to word its owner ask."""
        f = facts(intake())
        for action in (Action.ESCALATE, Action.WAIT_OWNER):
            for stages, ci, want in (((CI,), "nieznane_2", True), ((CI,), "FAIL", False),
                                     ((CLAUDE,), "nieznane_2", False)):
                row = {"action": action.value, "stages": [x.value for x in stages], "statuses": {"ci": ci}}
                title = gr.outcome(f, decision(action, stages), row).title
                self.assertEqual(title == "Czeka na właściciela: nieznany wynik CI", want, (action, stages, ci))

    def test_class_c_after_every_gate_is_success_for_the_owner(self):
        """K6 (HOM-832) A1: CI, run_checks and the Claude review passed (+ eval for model-prompt):
        `success` waiting for the owner's merge, the checklist still asks the owner, never MERGE."""
        for needs_eval in (False, True):
            passed = [result(I, klasa="C", needs_eval=needs_eval), result(CI), result(RC),
                      result(CLAUDE)] + ([result(Stage.EVAL)] if needs_eval else [])
            f = facts(*passed)
            d = go(f)
            self.assertEqual((d.action, d.stages), (Action.ASK_OWNER_MERGE, (Stage.MERGE,)))
            waiting = engine.decide(facts(*passed, done=frozenset(d.keys)), NOW)
            self.assertEqual(waiting.action, Action.WAIT_OWNER)
            for dd, ff in ((d, f), (waiting, facts(*passed, done=frozenset(d.keys)))):
                row = row_of(ff, dd)
                o = gr.outcome(ff, dd, row)
                self.assertEqual((o.status, o.conclusion), ("completed", "success"), dd.action)
                self.assertIn("czeka na scalenie przez właściciela", o.title)
                gr_status = gr.STATUS_STATE[o.conclusion]
                self.assertEqual(gr_status, "success")
                body = gr.checklist_body(row, "Max", o)
                self.assertIn("**Dla właściciela:** wszystkie bramy zaliczone", body)
                self.assertNotIn(gr.K5_MARKER, body)

    def test_class_c_still_fails_and_escalates(self):
        """K6 A2: a FAIL of class C is `failure`; used-up rounds ask the owner (HOM-860 D3)."""
        f = facts(intake("C"), result(CI, State.FAIL))
        self.assertEqual(self.conclusion(f, go(f)), ("completed", "failure"))
        o = gr.outcome(f, decision(Action.WAIT_OWNER, (Stage.MERGE,), exhausted=True),
                       {"rounds": 2, "max_rounds": 2, "action": "WAIT_OWNER"})
        self.assertEqual((o.status, o.conclusion), ("completed", "action_required"))
        self.assertNotIn("czeka na scalenie", o.title)

    def test_class_c_before_the_last_gate_is_in_progress(self):
        f = facts(intake("C"), result(CI), result(RC))
        self.assertEqual(self.conclusion(f, go(f)), ("in_progress", None))

    def test_used_up_rounds_are_an_owner_ask_not_a_failure(self):
        """HOM-860 A2 (D3): used-up rounds are `pending` with an owner ask, never `failure`."""
        f = facts(intake())
        for action in (Action.ESCALATE, Action.WAIT_OWNER):
            row = {"rounds": 2, "max_rounds": 2, "action": action.value, "exhausted": True,
                   "stages": ["recenzja_claude"]}
            o = gr.outcome(f, decision(action, (CLAUDE,), exhausted=True), row)
            self.assertEqual((o.status, o.conclusion), ("completed", "action_required"))
            self.assertEqual(gr.STATUS_STATE[o.conclusion], "pending")
            self.assertIn("2/2", o.title)
            self.assertIn("/etc/homelab/merge-guard-rundy", gr.owner_line(row))

    @old_base
    def test_the_owner_line_names_the_cumulative_grant(self):
        """HOM-865 (review B5 of b836e05): the reader takes the largest grant, so the ask names one
        more than the grant in use, and none once 9 are in use."""
        row = {"pr": 7, "rounds": 3, "max_rounds": engine.MAX_ROUNDS + 1, "action": "WAIT_OWNER",
               "exhausted": True}
        self.assertIn("`7 2 HOM-n`", gr.owner_line(row))
        self.assertIn("wpisz numer zadania", gr.owner_line(row))
        # HOM-1020: with the issue the line is ready to paste and the rounds parser accepts it
        said = gr.owner_line(dict(row, issue="HOM-1011"))
        line = re.search(r"`([^`]*HOM-1011)`", said).group(1)
        self.assertEqual(line, "7 2 HOM-1011")
        self.assertTrue(sources.ROUNDS_LINE.fullmatch(line))
        self.assertNotIn("wpisz numer", said)
        self.assertEqual(cli.CLOSES.search("x\nCloses HOM-1020\n").group(1), "HOM-1020")
        self.assertIsNone(cli.CLOSES.search("no issue"))
        # review B5 of ae6c8bf: 3 burned against 2 needs a grant of 2, not 1
        self.assertIn("`7 2 HOM-n`", gr.owner_line(dict(row, max_rounds=engine.MAX_ROUNDS)))
        self.assertIn("`7 1 HOM-n`", gr.owner_line(dict(row, rounds=2, max_rounds=engine.MAX_ROUNDS)))
        self.assertNotIn("merge-guard-rundy", gr.owner_line(dict(row, rounds=12)))
        full = gr.owner_line(dict(row, max_rounds=engine.MAX_ROUNDS + 9))
        self.assertNotIn("merge-guard-rundy", full)
        self.assertIn("zamknij PR", full)

    def test_used_up_rounds_never_report_success_or_failure(self):
        """HOM-865 (review B5 of 21f1e54): with the budget spent by older heads, no head of an open
        PR reports `success` (a merge) or `failure`, whatever passed on it, also when its reviews
        passed without merge-guard starting them (a session, a race with an older FAIL)."""
        codex = Stage.REVIEW_B
        spent = [result(CLAUDE, State.FAIL, sha=chr(98 + i) * 40) for i in range(engine.MAX_ROUNDS)]
        for klasa, head, red, extra, merge_key in itertools.product(
                "ABC", ((), (CI, RC), (CI, RC, CLAUDE), (CI, RC, CLAUDE, codex)), (False, True),
                (0, 1), (False, True)):
            done = frozenset({"mg:1:%s:scalenie:merge:0" % HEAD}) if merge_key else frozenset()
            fail = [result(CI, State.FAIL)] if red and not head else []  # a red CI of the head
            f = facts(intake(klasa), *[result(s) for s in head], *fail, *spent,
                      extra_rounds=extra, done=done)
            d = go(f)
            o = gr.outcome(f, d, row_of(f, d))
            case = (klasa, head, bool(fail), extra, merge_key, d.action)
            if extra and not fail:  # the owner's grant: the flow goes on, no owner ask
                self.assertFalse(d.exhausted, case)
                continue
            # review B5 of bb96e83: also while CI and the checks of the new head still run
            self.assertTrue(d.exhausted, case)
            self.assertEqual(o.conclusion, "action_required", case)

    def test_passed_reviews_after_the_limit_do_not_merge(self):
        """HOM-865 (review B5 of 21f1e54): every gate of the new head passed, but older heads spent
        the budget: an owner ask on `scalenie`, not MERGE; class C is not „ready for the owner”;
        the owner's grant gives the merge back."""
        spent = [result(CLAUDE, State.FAIL, sha=chr(98 + i) * 40) for i in range(engine.MAX_ROUNDS)]
        passed = [result(CI), result(RC), result(CLAUDE), result(Stage.REVIEW_B)]
        for klasa in "ABC":
            f = facts(intake(klasa), *passed, *spent)
            d = go(f)
            self.assertEqual((d.action, d.stages, d.exhausted),
                             (Action.ESCALATE, (Stage.MERGE,), True), klasa)
            self.assertEqual(self.conclusion(f, d)[1], "action_required", klasa)
            again = go(facts(intake(klasa), *passed, *spent, done=frozenset(d.keys)))
            self.assertEqual((again.action, again.exhausted), (Action.WAIT_OWNER, True), klasa)
        granted = go(facts(intake("B"), *passed, *spent, extra_rounds=1))
        self.assertEqual(granted.action, Action.MERGE)

    def test_both_ways_to_used_up_rounds_report_pending(self):
        """HOM-860 A2: the second FAIL (at RETURN_FOR_FIX) and a new head after the budget is spent
        (at START) both report `pending`."""
        spent = [result(CLAUDE, State.FAIL, sha=chr(98 + i) * 40) for i in range(engine.MAX_ROUNDS)]
        at_fix = facts(intake(), result(CI, State.FAIL), *spent[:engine.MAX_ROUNDS - 1])
        at_start = facts(intake(), result(CI), result(RC), *spent)
        for f in (at_fix, at_start):
            d = go(f)
            self.assertTrue(d.exhausted, d)
            self.assertEqual(gr.STATUS_STATE[self.conclusion(f, d)[1]], "pending", d)

    def test_renovate_reports_its_real_state(self):
        """HOM-1185: no „nie dotyczy”; pending until merge-guard hands the head to automerge."""
        running = Facts(1, HEAD, (intake("B"),), frozenset({(HEAD, CI)}), renovate=True)
        held = facts(intake("B"), result(CI), renovate=True, conflict=True)
        ready = facts(intake("B"), result(CI), renovate=True)
        owner = facts(intake("C"), result(CI), renovate=True)
        for f, want in ((running, "pending"), (held, "pending"), (ready, "success"),
                        (owner, "success")):
            got = self.conclusion(f, go(f))
            self.assertEqual(gr.STATUS_STATE[got[1]] if got[0] == "completed" else "pending",
                             want, f)

    def test_nothing_is_said_about_a_finished_pr(self):
        f = facts(intake(), closed=True)
        self.assertIsNone(gr.outcome(f, go(f), row_of(f, go(f))))

    def test_all_gates_passed_reaches_success(self):
        f = facts(intake(), result(CI), result(RC), result(CLAUDE))
        d = go(f)
        self.assertEqual((d.action, self.conclusion(f, d)), (Action.MERGE, ("completed", "success")))


class Recorder:
    """The runner of the reporter: records and answers every write."""

    def __init__(self, fail=None):
        self.calls, self.fail, self.next_id = [], fail or {}, 100

    def __call__(self, argv, **kw):
        method, path = argv[3], argv[4].replace("repos/{owner}/{repo}/", "")
        body = json.loads(kw["input"])
        self.calls.append((method, path, body))
        for (m, p), (code, text) in self.fail.items():
            if (m, path.startswith(p)) == (method, True):
                return subprocess.CompletedProcess(argv, 1, "", "gh: %s (HTTP %d)" % (text, code))
        self.next_id += 1
        return subprocess.CompletedProcess(argv, 0, json.dumps(
            {"id": self.next_id, "html_url": "https://x/%d" % self.next_id}) + "\n", "")

    def kinds(self):
        return [(m, p.split("/")[0]) for m, p, _ in self.calls]


def item(f=None, **kw):
    f = f or facts(intake(), result(CI), **kw)
    d = go(f)
    return f, d, row_of(f, d, "Tytuł")


class Reporting(unittest.TestCase):
    """A4-A6: the check and the one comment, written once per change."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = os.path.join(tmp.name, "report.json")
        self.run, self.logged = Recorder(), []

    def reporter(self, run=None, kind="checkrun", plan="Max", clock=None):
        return gr.Reporter(gr.Writer("/fake/gh", run=run or self.run), self.path,
                           plan=lambda: plan, kind=kind, out=self.logged.append,
                           **({"clock": clock} if clock else {}))

    def test_first_report_makes_one_check_and_one_comment(self):
        r = self.reporter()
        self.assertEqual(r.tick([item()], [1]), 2)
        self.assertEqual(self.run.kinds(), [("POST", "check-runs"), ("POST", "issues")])
        check_body = self.run.calls[0][2]
        self.assertEqual((check_body["name"], check_body["head_sha"], check_body["status"]),
                         ("merge-guard", HEAD, "in_progress"))
        self.assertNotIn("conclusion", check_body)

    def test_prs_sharing_a_head_are_held_at_the_entry(self):
        """HOM-865 (review B3/B5 of bf93d1c, 63076d3, 419a88a): a commit status belongs to the SHA,
        so every open PR whose head another open PR shares (Renovate, a draft, a PR not read this
        tick too) is held at the entry: `pending`, no merge, no automerge; `guard:override` does
        not pass it. Alone again, the PR goes on as before."""
        ready = [result(CI), result(RC), result(CLAUDE)]
        for f in (facts(intake(), *ready, pr=1, shared_with=(2,)),
                  facts(intake(), *ready, pr=1, shared_with=(2,), labels=("guard:override",)),
                  facts(renovate=True, pr=3, shared_with=(1,)),
                  facts(draft=True, pr=4, shared_with=(1,))):
            d = go(f)
            self.assertEqual((d.action, d.gates[-1:]), (Action.HOLD_GATE, ("wspolny-commit",)), f)
            run = Recorder()
            self.reporter(run=run, kind="status").tick([(f, d, row_of(f, d))], [f.pr])
            self.assertEqual([b["state"] for m, p, b in run.calls if p.startswith("statuses/")],
                             ["pending"], f)
            if os.path.exists(self.path):
                os.remove(self.path)
        self.assertEqual(go(facts(intake(), *ready, pr=1)).action, Action.MERGE)
        self.assertEqual(go(facts(intake(), result(CI), renovate=True, pr=3)).action, Action.MERGE)

    def test_a_status_another_pr_wrote_on_the_sha_is_written_again(self):
        """HOM-865 (review B3/B5 of 6fcc94e): the status belongs to the SHA; when another PR wrote
        a different status on it since, a PR's own cached signature does not skip its write."""
        ready = [result(CI), result(RC), result(CLAUDE)]
        held = facts(intake(), *ready, pr=1, shared_with=(2,))
        free = facts(intake(), *ready, pr=2)
        r = self.reporter(kind="status")
        r.tick([(held, go(held), row_of(held, go(held)))], [1, 2])
        r.tick([(free, go(free), row_of(free, go(free)))], [1, 2])  # 1 unread, 2 alone: success
        r.tick([(held, go(held), row_of(held, go(held)))], [1, 2])
        states = [b["state"] for m, p, b in self.run.calls if p.startswith("statuses/")]
        self.assertEqual(states, ["pending", "success", "pending"])
        r.tick([(held, go(held), row_of(held, go(held)))], [1, 2])
        self.assertEqual(len([1 for m, p, b in self.run.calls if p.startswith("statuses/")]), 3)

    def test_a1_an_uncertain_write_makes_the_next_pr_on_the_sha_write_again(self):
        """HOM-881 A1: a failed or broken status write may have reached GitHub, so the state of the
        commit is unknown: PR 2, unread in that tick and with an unchanged signature, writes its
        own status again, also after a restart; then nothing more."""
        ready = [result(CI), result(RC), result(CLAUDE)]
        free = facts(intake(), *ready, pr=1)
        held = facts(intake(), *ready, pr=2, shared_with=(1,))
        items = {f.pr: [(f, go(f), row_of(f, go(f)))] for f in (free, held)}

        def states(run):
            return [b["state"] for m, p, b in run.calls if p.startswith("statuses/")]

        def breaks(argv, **kw):  # not a WriteError: the process died or its answer is no JSON
            raise RuntimeError("przerwany zapis")

        for bad in (Recorder(fail={("POST", "statuses/"): (502, "Bad Gateway")}), breaks):
            with self.subTest(bad=bad):
                if os.path.exists(self.path):
                    os.remove(self.path)
                self.reporter(kind="status").tick(items[2], [1, 2])
                self.reporter(run=bad, kind="status").tick(items[1], [1, 2])
                run = Recorder()
                r = self.reporter(run=run, kind="status")
                self.assertFalse(r.success_written(1, HEAD))
                for _ in range(3):
                    r.tick(items[2], [1, 2])
                self.assertEqual(states(run), ["pending"])

    def test_two_held_prs_on_one_sha_write_no_loop(self):
        """HOM-865: two PRs held on one SHA have different descriptions but the same state; ticks
        with both write each once, never again while nothing changes."""
        ready = [result(CI), result(RC), result(CLAUDE)]
        one = facts(intake(), *ready, pr=1, shared_with=(3,))
        reno = facts(renovate=True, pr=3, shared_with=(1,))
        items = [(f, go(f), row_of(f, go(f))) for f in (one, reno)]
        r = self.reporter(kind="status")
        for _ in range(3):
            r.tick(items, [1, 3])
        self.assertEqual([b["state"] for m, p, b in self.run.calls if p.startswith("statuses/")],
                         ["pending", "pending"])

    def test_an_unchanged_state_makes_no_call_even_after_a_restart(self):
        self.reporter().tick([item()], [1])
        before = len(self.run.calls)
        for _ in range(3):
            self.assertEqual(self.reporter().tick([item()], [1]), 0)  # a new process each time
        self.assertEqual(len(self.run.calls), before)

    def test_a_changed_state_updates_the_same_check_and_comment(self):
        r = self.reporter()
        r.tick([item()], [1])
        done = facts(intake(), result(CI), result(RC), result(CLAUDE))
        self.assertEqual(r.tick([item(done)], [1]), 2)
        self.assertEqual(self.run.kinds()[2:], [("PATCH", "check-runs"), ("PATCH", "issues")])
        self.assertEqual(self.run.calls[2][1], "check-runs/101")
        self.assertEqual(self.run.calls[2][2]["conclusion"], "success")
        self.assertEqual(self.run.calls[3][1], "issues/comments/102")

    def test_a_new_head_is_a_new_check_but_the_same_comment(self):
        r = self.reporter()
        r.tick([item()], [1])
        new = Facts(1, OLD, (intake(), ), frozenset())
        new = Facts(1, OLD, tuple(Result(OLD, x.stage, x.state, x.at, klasa=x.klasa,
                                         needs_eval=x.needs_eval) for x in new.results), frozenset())
        r.tick([item(new)], [1])
        self.assertEqual(self.run.kinds()[2:], [("POST", "check-runs"), ("PATCH", "issues")])
        self.assertEqual(self.run.calls[2][2]["head_sha"], OLD)

    @old_base
    def test_exactly_one_comment_marker_and_content(self):
        r = self.reporter()
        f, d, row = item(labels=("hold", "guard:override"), depends_on=(Dependency(9, OPEN),))
        r.tick([(f, d, row)], [1])
        comments = [b["body"] for m, p, b in self.run.calls if p.startswith("issues/")]
        self.assertEqual(len(comments), 1)
        body = comments[0]
        self.assertEqual(body.count(sources.CHECKLIST_MARKER), 1)
        self.assertTrue(body.startswith(sources.CHECKLIST_MARKER))
        for want in ("klasa **A**", "`aaaaaaa`", "rundy **0/2**", "konto Claude: **Max**",
                     "Wejście", "CI", "run_checks", "Recenzja Claude", "Recenzja B",
                     "Ewaluacja", "Następna akcja", "guard:override", "hold, depends-on:#9"):
            self.assertIn(want, body)
        self.assertIn("Recenzja B | — nie dotyczy", body)
        self.assertLess(body.index("Ewaluacja |"), body.index("Recenzja Claude |"))  # HOM-1216

    def test_the_comment_found_on_github_is_patched_not_duplicated(self):
        f, d, row = item()
        f = Facts(**{**f.__dict__, "checklist_id": 55, "checklist_body": "old"})
        self.reporter().tick([(f, d, row)], [1])
        self.assertIn(("PATCH", "issues/comments/55"), [(m, p) for m, p, _ in self.run.calls])
        self.assertNotIn(("POST", "issues/1/comments"), [(m, p) for m, p, _ in self.run.calls])

    def test_an_equal_comment_on_github_is_not_written(self):
        f, d, row = item()
        body = gr.checklist_body(row, "Max", gr.outcome(f, d, row))
        f = Facts(**{**f.__dict__, "checklist_id": 55, "checklist_body": body})
        self.reporter().tick([(f, d, row)], [1])
        self.assertNotIn("issues", [k for _, k in self.run.kinds()])

    def test_match_is_withheld_and_written_once(self):
        """HOM-2029: owner data never leaves, the state and the markers do, and no tick repeats the write."""
        value = "1 234,56 zł"
        real = gr.checklist_body
        with mock.patch.object(gr, "checklist_body", lambda *a: real(*a) + "\n" + value):
            f, d, row = item()
            self.reporter().tick([(f, d, row)], [1])
            comment = next(b["body"] for m, p, b in self.run.calls if p.startswith("issues"))
            self.assertNotIn(value, json.dumps(self.run.calls, ensure_ascii=False))
            self.assertIn(gr.CHECKLIST_MARKER, comment)
            self.assertIn("Treść wstrzymana (HOM-2029): kwota", comment)
            self.run.calls.clear()
            f = Facts(**{**f.__dict__, "checklist_id": 55, "checklist_body": comment})
            for _ in range(2):  # the report file is lost too: only the comment on GitHub is compared
                os.unlink(self.path)
                self.reporter().tick([(f, d, row)], [1])
            self.assertFalse([p for _, p, _ in self.run.calls if p.startswith("issues")])

    def test_every_text_field_of_a_write_is_filtered(self):
        w = gr.Writer("/fake/gh", run=self.run)
        sha = "a" * 40
        w.call("POST", "statuses/" + sha, {"state": "success", "description": "koszt 1 234,56 zł"})
        w.call("POST", "check-runs", {"name": "merge-guard", "head_sha": sha,
                                      "output": {"title": "1 234,56 zł", "summary": "umowa nr 98/7654/X"}})
        status, run = (b for _, _, b in self.run.calls)
        self.assertEqual((status["state"], status["description"]),
                         ("success", "Treść wstrzymana (HOM-2029): kwota (wiersz 1)"))
        self.assertEqual((run["name"], run["head_sha"]), ("merge-guard", sha))
        self.assertIn("kwota (wiersz 1)", run["output"]["title"])
        self.assertIn("numer umowy (wiersz 1)", run["output"]["summary"])
        self.assertNotIn("98/7654", run["output"]["summary"])
        clean = {"body": gr.K5_MARKER + "\nkoszt $1.25, 1 234 tokenów"}
        w.call("POST", "issues/1/comments", clean)
        self.assertEqual(self.run.calls[-1][2], clean)

    def test_a_deleted_comment_is_written_again_once(self):
        run = Recorder(fail={("PATCH", "issues/comments/"): (404, "Not Found")})
        r = self.reporter(run)
        r.tick([item()], [1])
        r.tick([item(labels=("wip",))], [1])
        kinds = [(m, k) for m, k in run.kinds() if k == "issues"]
        self.assertEqual(kinds, [("POST", "issues"), ("PATCH", "issues"), ("POST", "issues")])

    def test_the_plan_is_part_of_the_comment(self):
        self.reporter(plan="Pro").tick([item()], [1])
        self.assertIn("konto Claude: **Pro**", self.run.calls[1][2]["body"])

    def test_draft_and_renovate_get_a_check_but_no_comment(self):
        for f in (facts(draft=True, pr=2), facts(renovate=True, pr=3)):
            self.reporter().tick([item(f)], [2, 3])
        self.assertEqual({k for _, k in self.run.kinds()}, {"check-runs"})

    def test_token_without_check_runs_falls_back_to_a_commit_status(self):
        run = Recorder(fail={("POST", "check-runs"): (403, "Resource not accessible by personal access token")})
        r = self.reporter(run, kind="auto")
        self.assertEqual(r.tick([item()], [1]), 2)
        self.assertEqual(run.kinds(), [("POST", "check-runs"), ("POST", "statuses"),
                                       ("POST", "issues")])
        status = run.calls[1][2]
        self.assertEqual((status["context"], status["state"]), ("merge-guard", "pending"))
        run.calls.clear()
        self.reporter(run, kind="auto").tick([item(labels=("wip",))], [1])  # no second try
        self.assertNotIn(("POST", "check-runs"), run.kinds())

    def test_commit_status_states(self):
        run = Recorder(fail={("POST", "check-runs"): (403, "no")})
        r = self.reporter(run, kind="status")
        cases = (facts(intake(), result(CI), result(RC), result(CLAUDE)),     # success
                 facts(intake(), result(CI, State.FAIL), result(RC)),         # failure
                 # K6 (HOM-832): class C after every gate is `success`, the owner merges
                 facts(intake("C"), result(CI), result(RC), result(CLAUDE)),
                 # an escalation (unknown twice) stays `pending`: a required check never passes
                 facts(intake("C"), result(CI), result(RC), Result(HEAD, CLAUDE, State.UNKNOWN, 1),
                       Result(HEAD, CLAUDE, State.UNKNOWN, 2)))
        self.assertEqual(go(cases[3]).action, Action.ESCALATE)  # not a RETRY (also pending)
        for n, f in enumerate(cases, 1):
            f = Facts(**{**f.__dict__, "pr": n})
            r.tick([item(f)], [1, 2, 3, 4])
        states = [b["state"] for m, p, b in run.calls if p.startswith("statuses/")]
        self.assertEqual(states, ["success", "failure", "success", "pending"])

    def test_the_default_is_a_commit_status_and_never_tries_a_check_run(self):
        self.assertEqual(gr.DEFAULT_KIND, "status")
        run = Recorder()
        r = gr.Reporter(gr.Writer("/fake/gh", run=run), self.path, plan=lambda: "Max", out=print)
        self.assertEqual(r.tick([item()], [1]), 2)
        self.assertEqual(run.kinds(), [("POST", "statuses"), ("POST", "issues")])
        self.assertEqual(run.calls[0][1], "statuses/" + HEAD)
        self.assertEqual((run.calls[0][2]["context"], run.calls[0][2]["state"]), ("merge-guard", "pending"))
        run.calls.clear()
        gr.Reporter(gr.Writer("/fake/gh", run=run), self.path, plan=lambda: "Max", out=print).tick([item()], [1])
        self.assertEqual(run.calls, [])  # unchanged: no call after a restart

    def test_a_forced_kind_does_not_fall_back(self):
        run = Recorder(fail={("POST", "check-runs"): (403, "no")})
        self.reporter(run, kind="checkrun").tick([item()], [1])
        self.assertNotIn("statuses", [k for _, k in run.kinds()])

    def test_a_failing_write_backs_off_and_is_written_when_github_answers(self):
        """HOM-846 A1: a write failing again and again is tried every tick MAX_FAILS times, then
        with a growing gap (up to BACKOFF_MAX); never given up, so the required check cannot stay
        on an old state; once GitHub answers, the same content is written."""
        for kind, target in (("checkrun", "issues"), ("status", "statuses")):
            if os.path.exists(self.path):  # each kind from a clean report file
                os.remove(self.path)
            run = Recorder(fail={("POST", target): (502, "Bad Gateway")})
            now = [1000.0]
            r = self.reporter(run, kind=kind, clock=lambda: now[0])
            tries = []
            for _ in range(40):  # 40 ticks of 5 min
                before = len([1 for m, k in run.kinds() if k == target])
                r.tick([item()], [1])
                tries.append(len([1 for m, k in run.kinds() if k == target]) - before)
                now[0] += 300
            first = tries[:gr.MAX_FAILS]
            self.assertEqual(first, [1] * gr.MAX_FAILS, kind)
            later = [i for i, t in enumerate(tries) if t and i >= gr.MAX_FAILS]
            gaps = [b - a for a, b in zip([gr.MAX_FAILS - 1] + later, later)]
            self.assertTrue(gaps and all(g >= 2 for g in gaps[:1]), (kind, tries))
            self.assertLessEqual(max(gaps), gr.BACKOFF_MAX // 300, (kind, tries))
            self.assertTrue(any("ponowię" in x for x in self.logged))
            run.fail.clear()  # GitHub answers again
            for _ in range(gr.BACKOFF_MAX // 300 + 1):
                r.tick([item()], [1])
                now[0] += 300
            ok = [1 for m, p, b in run.calls if p.split("/")[0] == target]
            self.assertGreater(len(ok), sum(tries), kind)
            self.assertTrue(any("zapisany po" in x for x in self.logged), kind)
            # written: an unchanged state writes nothing more
            n = len(run.calls)
            r.tick([item()], [1])
            self.assertEqual(len(run.calls), n, kind)
            self.logged.clear()

    def test_an_ambiguous_failed_write_never_hides_the_old_state(self):
        """Review B b7f4080b: `success` written; a `pending` state fails three times with 502 (GitHub
        may have applied it); back to the first state: it is written again, not taken as written."""
        for kind, target in (("status", "statuses"), ("checkrun", "check-runs")):
            if os.path.exists(self.path):
                os.remove(self.path)
            run = Recorder()
            r = self.reporter(run, kind=kind)
            r.tick([item()], [1])                              # state 1 written
            run.fail[("POST", target)] = (502, "Bad Gateway")
            run.fail[("PATCH", target)] = (502, "Bad Gateway")
            for _ in range(3):
                r.tick([item(labels=("wip",))], [1])            # state 2 fails (maybe applied)
            run.fail.clear()
            before = len([1 for m, k in run.kinds() if k == target])
            r.tick([item()], [1])                              # back to state 1
            self.assertEqual(len([1 for m, k in run.kinds() if k == target]), before + 1, kind)

    def test_an_old_state_file_with_a_failed_write_is_not_trusted(self):
        """Review B 7659bc29: report.json of the previous version kept the `success` signature next
        to a failed write; loaded now, the state is written again."""
        for kind, target in (("status", "statuses"), ("checkrun", "check-runs")):
            if os.path.exists(self.path):
                os.remove(self.path)
            run = Recorder()
            r = self.reporter(run, kind=kind)
            r.tick([item()], [1])                              # state 1 written (sig kept)
            with open(self.path, encoding="utf-8") as f:
                data = json.load(f)
            rec = data["checks"]["1"]                          # as the previous version left it
            rec.update(fails=3, fail_sig="x" * 40)
            with open(self.path, "w", encoding="utf-8") as f:
                json.dump(data, f)
            run2 = Recorder()
            r2 = self.reporter(run2, kind=kind)                # the new version starts
            r2.tick([item()], [1])
            self.assertEqual([k for m, k in run2.kinds() if k == target], [target], kind)

    def test_a_new_content_is_tried_at_once_after_failures(self):
        run = Recorder(fail={("POST", "issues"): (500, "boom")})
        r = self.reporter(run)
        for _ in range(6):
            r.tick([item()], [1])
        n = len([1 for m, k in run.kinds() if k == "issues"])
        r.tick([item(labels=("wip",))], [1])  # new content: tried at once
        self.assertEqual(len([1 for m, k in run.kinds() if k == "issues"]), n + 1)

    def test_closed_prs_are_forgotten(self):
        r = self.reporter()
        r.tick([item()], [1])
        r.tick([], [])
        with open(self.path, encoding="utf-8") as f:
            self.assertEqual(json.load(f)["checks"], {})

    def test_only_five_write_shapes_pass(self):
        ok = ["/gh", "api", "--method", "POST", "repos/{owner}/{repo}/check-runs", "--input", "-",
              "--jq", gr.JQ]
        self.assertEqual(gr.check_write(ok), ok)
        for method, path in (("PATCH", "check-runs/5"), ("POST", "statuses/" + HEAD),
                             ("POST", "issues/3/comments"), ("PATCH", "issues/comments/9")):
            gr.check_write(ok[:3] + [method, "repos/{owner}/{repo}/" + path] + ok[5:])
        for method, path in (("DELETE", "check-runs/5"), ("PUT", "pulls/1/merge"), ("POST", "pulls/1/merge"),
                             ("POST", "issues/1/labels"), ("PATCH", "issues/comments/x"),
                             ("DELETE", "issues/comments/9"), ("POST", "check-runs/../x"),
                             ("POST", "git/refs")):
            with self.assertRaises(gr.WriteViolation, msg=(method, path)):
                gr.check_write(ok[:3] + [method, "repos/{owner}/{repo}/" + path] + ok[5:])
        with self.assertRaises(gr.WriteViolation):
            gr.check_write(ok + ["--field", "x=1"])


class Loop(unittest.TestCase):
    """K7 (HOM-855): no report flag any more: every tick reports, also under the fuse."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = tmp.name
        self.log = os.path.join(self.dir, "state", "decisions.jsonl")
        self.env = {"HOME": self.dir, "PATH": "", "MERGE_GUARD_GH": "/fake/gh",
                    "MERGE_GUARD_LOG": self.log, "MERGE_GUARD_ETAP2_DIR": self.dir,
                    "MERGE_GUARD_USAGE": os.path.join(self.dir, "usage.json"),
                    # the fuse: the decisions are reported, nothing is executed (no process)
                    "SHADOW_MODE": "all", "MERGE_GUARD_UI_ENV_FILE": os.path.join(self.dir, "none.env")}

    def once(self, extra=None, labels=("hold",), body=""):
        data = github({1: (HEAD, ".ai/okf/a.md", [check("success")], [])})
        data["pulls"][0].update(labels=list(labels), body=body)
        writes = Recorder()

        def runner(argv, **kw):
            return writes(argv, **kw) if "--input" in argv else FakeGh(data)(argv, **kw)

        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = cli.main(["--once"], rounds_file=os.path.join(self.dir, "no-rounds"), env={**self.env, **(extra or {})}, run=runner,
                            eval_reader=None)
        return code, writes

    def test_k7_a2_a_tick_reports_once_without_a_flag(self):
        code, writes = self.once()
        self.assertEqual(code, 0)
        self.assertEqual(writes.kinds(), [("POST", "statuses"), ("POST", "issues")])
        self.assertIn("Wstrzymany", writes.calls[0][2]["description"])
        with open(os.path.join(self.dir, "state", "state.json"), encoding="utf-8") as f:
            snap = json.load(f)
        self.assertTrue(snap["reporting"])
        self.assertNotIn("github_report", snap)
        self.assertEqual(snap["prs"][0]["gates"], ["hold"])
        code, again = self.once()  # the next tick of a new process: nothing changed
        self.assertEqual(again.calls, [])

    def test_hom888_the_fuse_is_read_once_per_tick(self):
        """HOM-888 A2: the owner sets the fuse while a tick starts. The mode, the live classes and
        the merging classes of that tick all come from one read (main 2350483 read it three
        times: `ACTIVE`/LIVE with „scala: nic”, or the reverse)."""
        from merge_guard import tryb
        reads = []

        def flipping(env, path):  # off on the first read, on from the second
            reads.append(path)
            return len(reads) > 1

        env = {k: v for k, v in self.env.items() if k != "SHADOW_MODE"}
        out = io.StringIO()
        real = tryb.fuse_on
        tryb.fuse_on = flipping
        try:
            with contextlib.redirect_stdout(out):
                cli.main(["--once"], rounds_file=os.path.join(self.dir, "no-rounds"), env=env,
                         run=self.hold_runner(), eval_reader=None)
        finally:
            tryb.fuse_on = real
        self.assertEqual(len(reads), 1, out.getvalue())
        self.assertIn("merge-guard: ACTIVE; Klasy A, B, C: LIVE; scala: A, B\n", out.getvalue())

    def hold_runner(self):
        """A PR held by its `hold` label: a live tick executes nothing for it."""
        data = github({1: (HEAD, ".ai/okf/a.md", [check("success")], [])})
        data["pulls"][0].update(labels=["hold"], body="")
        writes = Recorder()
        return lambda argv, **kw: writes(argv, **kw) if "--input" in argv else FakeGh(data)(argv, **kw)

    def test_k7_a1_the_old_report_flag_changes_nothing(self):
        for value in ("0", "1"):
            self.assertEqual(self.once({"MERGE_GUARD_GITHUB_REPORT": value})[1].kinds()[:1],
                             [("POST", "statuses")], value)
            os.remove(os.path.join(self.dir, "state", "report.json"))

    def test_a_head_shared_with_an_unread_or_renovate_pr_is_held(self):
        """HOM-865 (review B5 of 419a88a): the sharing comes from the PR list, so a PR whose own
        reads fail this tick still holds the others on its head; Renovate is held too."""
        data = github({1: (HEAD, ".ai/okf/a.md", [check("success")], [])})
        data["pulls"].append({"number": 9, "sha": HEAD, "draft": False, "user": "x",
                              "labels": [], "body": "", "title": "t"})
        data["pulls"].append({"number": 4, "sha": HEAD, "draft": False, "user": "renovate[bot]"})
        writes = Recorder()

        def runner(argv, **kw):
            return writes(argv, **kw) if "--input" in argv else FakeGh(
                data, broken=("pulls/9/files",))(argv, **kw)

        with contextlib.redirect_stdout(io.StringIO()):
            cli.main(["--once"], rounds_file=os.path.join(self.dir, "no-rounds"), env=self.env,
                     run=runner, eval_reader=None)
        states = [b["state"] for m, p, b in writes.calls if p.startswith("statuses/")]
        self.assertEqual(states, ["pending", "pending"])  # PR 1 and Renovate 4; 9 is unread
        with open(os.path.join(self.dir, "state", "state.json"), encoding="utf-8") as f:
            rows = {r["pr"]: r for r in json.load(f)["prs"]}
        self.assertEqual(rows[1]["gates"], ["wspolny-commit"])

    def renovate_once(self, text):
        """One tick of a Renovate PR; `text` goes into the test's own env file."""
        with open(self.env["MERGE_GUARD_UI_ENV_FILE"], "w", encoding="utf-8") as f:
            f.write(text)
        data = github({4: (HEAD, ".ai/okf/a.md", [check("success")], [])})
        data["pulls"][0]["user"] = "renovate[bot]"
        writes = Recorder()

        def runner(argv, **kw):
            return writes(argv, **kw) if "--input" in argv else FakeGh(data)(argv, **kw)

        with contextlib.redirect_stdout(io.StringIO()):
            code = cli.main(["--once"], rounds_file=os.path.join(self.dir, "no-rounds"), env=self.env, run=runner, eval_reader=None)
        return code, writes

    def test_renovate_gets_success_also_under_the_fuse(self):
        """HOM-832 A3, HOM-1185: a Renovate PR that passed its gates gets `success`, a check
        only, no comment; the fuse SHADOW_MODE=all changes nothing about it (Renovate's own
        automerge or the owner still merge it there)."""
        for text in ("", "SHADOW_MODE=all\n"):
            env = dict(self.env)
            env.pop("SHADOW_MODE", None)
            self.env = env
            code, writes = self.renovate_once(text)
            self.assertEqual(code, 0)
            self.assertEqual(writes.kinds(), [("POST", "statuses")], text)
            body = writes.calls[0][2]
            self.assertEqual((body["state"], body["context"]), ("success", "merge-guard"))
            self.assertNotIn("nie dotyczy", body["description"])
            os.remove(os.path.join(self.dir, "state", "report.json"))

    def test_the_override_is_in_the_decision_log_once(self):
        self.once(labels=("hold", "guard:override"))
        with open(self.log, encoding="utf-8") as f:
            lines = [json.loads(x) for x in f]
        marked = [x for x in lines if x.get("override") is True]
        self.assertTrue(marked)
        self.assertEqual(marked[0]["override_gates"], ["hold"])
        self.assertIn("guard:override", marked[0]["override_reason"])
        self.assertIn("ts", marked[0])


class Account(unittest.TestCase):
    def test_plan_of_the_default_and_the_named_account(self):
        with tempfile.TemporaryDirectory() as tmp:
            os.makedirs(os.path.join(tmp, ".claude"))
            with open(os.path.join(tmp, ".claude", ".credentials.json"), "w") as f:
                json.dump({"claudeAiOauth": {"subscriptionType": "max"}}, f)
            self.assertEqual(account.active_plan({"HOME": tmp}, os.path.join(tmp, "none")), "Max")
            other = os.path.join(tmp, "other")
            os.makedirs(other)
            with open(os.path.join(other, ".credentials.json"), "w") as f:
                json.dump({"claudeAiOauth": {"subscriptionType": "pro"}}, f)
            env_file = os.path.join(tmp, "env")
            with open(env_file, "w") as f:
                f.write("CLAUDE_CONFIG_DIR=%s\n" % other)
            self.assertEqual(account.active_plan({"HOME": tmp}, env_file), "Pro")
            self.assertEqual(account.active_plan({"HOME": os.path.join(tmp, "nobody")},
                                                 os.path.join(tmp, "none")), "unknown")


class SameTextAfterSlimming(unittest.TestCase):
    """HOM-888 A2: removing the K4/K5 paths changes no text. The status and the checklist of a
    head with every gate passed, for class A, B and C live and under the fuse, hash exactly as
    main 2350483 rendered them (`__main__.tick` then still set the row flag `k5`); the live
    footers since HOM-1206 say the eval runs before the reviews, and since HOM-1341 name review B
    „Recenzja B” (only those texts changed). Since HOM-1216 the eval row
    stands above the reviews: same lines, new order."""
    MAIN = {"A-live": "2d4688056e1fb119", "A-shadow": "e9a2b50c2295d6bf",
            "B-live": "83ca316f453e22dd", "B-shadow": "4e014bf747cc936c",
            "C-live": "2eb48c5ddbe64910", "C-shadow": "c09007ad38d737dd"}

    @staticmethod
    def render(klasa, live):
        import hashlib
        passed = [result(I, klasa=klasa, needs_eval=False), result(CI), result(RC), result(CLAUDE)]
        if klasa == "B":
            passed.append(result(Stage.REVIEW_B))
        f = Facts(7, HEAD, tuple(passed), frozenset())
        d = go(f)
        row = shadow.pr_row("Tytuł", f, d, live)
        o = gr.outcome(f, d, row)
        text = {"status": [o.status, o.conclusion, o.title], "body": gr.checklist_body(row, "Max", o)}
        return hashlib.sha256(json.dumps(text, ensure_ascii=False, sort_keys=True).encode()).hexdigest()[:16]

    @old_base
    def test_status_and_checklist_are_unchanged(self):
        for name, want in self.MAIN.items():
            klasa, mode = name.split("-")
            self.assertEqual(self.render(klasa, mode == "live"), want, name)

    def test_the_k5_marker_follows_the_live_merging_classes(self):
        for klasa, live, marked in (("A", True, True), ("B", True, True), ("C", True, False),
                                    ("A", False, False), ("B", False, False)):
            f = facts(intake(klasa), result(CI))
            d = go(f)
            row = shadow.pr_row("t", f, d, live)
            body = gr.checklist_body(row, "Max", gr.outcome(f, d, row))
            self.assertEqual(gr.K5_MARKER in body, marked, (klasa, live))


class ConflictWithMain(unittest.TestCase):
    """HOM-893: PR #859 (class C) at d733a8f had `mergeable` false (`DIRTY`) on GitHub while the
    status said `success` and the checklist „gotowy do scalenia”. The conflict came on the same
    head after main moved; a new head without the conflict goes back to the owner's merge."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = tmp.name

    def read(self, name, pull, broken=()):
        data = github({1: (HEAD, name, [check("success")], [])})
        if pull is not None:
            data["pulls/1"] = [pull]
        gh = FakeGh(data, broken=broken)
        source = sources.Source(sources.GitHub("/fake/gh", run=gh), self.tmp,
                                os.path.join(self.tmp, "u"))
        return source.facts(source.open_prs()[0], NOW), gh

    def test_the_source_reads_mergeable_of_a_class_c_head(self):
        """REST `pulls/N`: only `mergeable` false or `mergeable_state` dirty is a conflict; null
        (GitHub still computing), true, `blocked` (the required check pending), a failed read and
        a missing row are not (fail-open: today's behaviour)."""
        for pull, want in (({"mergeable": False, "mergeable_state": "dirty"}, True),
                           ({"mergeable": None, "mergeable_state": "dirty"}, True),
                           ({"mergeable": None, "mergeable_state": "unknown"}, False),
                           ({"mergeable": True, "mergeable_state": "blocked"}, False),
                           ({"mergeable": True, "mergeable_state": "clean"}, False),
                           (None, False)):
            f, gh = self.read("CLAUDE.md", pull)
            self.assertEqual(f.results[0].klasa, "C")
            self.assertEqual(f.conflict, want, pull)
            for argv in gh.calls:
                sources.check_read_only(argv)
        f, _ = self.read("CLAUDE.md", {"mergeable": False}, broken=("pulls/1",))
        self.assertFalse(f.conflict)

    def test_class_a_reads_no_mergeable(self):
        f, gh = self.read(".ai/okf/a.md", {"mergeable": False, "mergeable_state": "dirty"})
        self.assertFalse(f.conflict)
        self.assertNotIn("pulls/1", [a[5].split("repos/{owner}/{repo}/", 1)[1].split("?")[0]
                                     for a in gh.calls])

    def test_conflict_on_the_same_head_is_pending_and_a_new_head_waits_for_the_owner(self):
        """A1: same head, the next tick sees the conflict: `pending`, the checklist names the
        conflict, never „gotowy do scalenia”. A2: a new head without it: `success` again."""
        new = "c" * 40

        def ready(sha, conflict):
            f = Facts(1, sha, (result(I, klasa="C", needs_eval=False, sha=sha), result(CI, sha=sha),
                               result(RC, sha=sha), result(CLAUDE, sha=sha)), frozenset(),
                      conflict=conflict)
            d = go(f)
            self.assertEqual(d.action, Action.ASK_OWNER_MERGE)
            return f, d, row_of(f, d)

        run = Recorder()
        r = gr.Reporter(gr.Writer("/fake/gh", run=run), os.path.join(self.tmp, "report.json"),
                        plan=lambda: "Max", kind="status", out=lambda *_: None)
        r.tick([ready(HEAD, False)], [1])
        r.tick([ready(HEAD, True)], [1])
        r.tick([ready(new, False)], [1])
        statuses = [(p, b["state"]) for m, p, b in run.calls if p.startswith("statuses/")]
        self.assertEqual(statuses, [("statuses/" + HEAD, "success"), ("statuses/" + HEAD, "pending"),
                                    ("statuses/" + new, "success")])
        bodies = [b["body"] for m, p, b in run.calls if p.startswith("issues")]
        self.assertEqual(len(bodies), 3)
        self.assertIn("konflikt z `main`", bodies[1])
        self.assertIn("Konflikt z `main`", [b["description"] for m, p, b in run.calls
                                            if p.startswith("statuses/")][1])
        self.assertNotIn("gotowy do scalenia", bodies[1])
        self.assertNotIn(gr.OWNER_MERGE_TITLE, bodies[1])
        for body in (bodies[0], bodies[2]):
            self.assertIn("gotowy do scalenia", body)
            self.assertIn(gr.OWNER_MERGE_TITLE, body)

    def test_the_live_checklist_of_a_conflict_promises_no_success_or_merge_button(self):
        """HOM-895 A1, A3: the whole LIVE checklist of a class C head in conflict (review B5 of
        #873): neither the check line nor the footer says `success` or that the plain merge
        button is enough; without the conflict the same head keeps today's footer (A2)."""
        f = Facts(1, HEAD, (result(I, klasa="C", needs_eval=False), result(CI), result(RC),
                            result(CLAUDE)), frozenset(), conflict=True)
        d = go(f)
        self.assertEqual(d.action, Action.ASK_OWNER_MERGE)
        row = shadow.pr_row("t", f, d, live=True)
        out = gr.outcome(f, d, row)
        body = gr.checklist_body(row, "Max", out, gr.conflict(f, d))
        self.assertIn("tryb **LIVE**", body)
        self.assertIn(gr.CONFLICT_TITLE, body)
        self.assertIn(gr.CONFLICT_LINE, body)
        self.assertNotIn("ma stan `success`", body)
        self.assertNotIn("wystarczy zwykły przycisk", body)
        self.assertIn("nie ma stanu `success`", body)
        self.assertNotIn(gr.FOOTER_MERGE_OWNER, body)
        self.assertIn("Klasa C: scala tylko właściciel", body)
        clean = Facts(1, HEAD, f.results, frozenset())
        d = go(clean)
        row = shadow.pr_row("t", clean, d, live=True)
        body = gr.checklist_body(row, "Max", gr.outcome(clean, d, row), gr.conflict(clean, d))
        self.assertIn(gr.FOOTER_MERGE_OWNER, body)


class Unit(unittest.TestCase):
    def test_both_units_read_the_same_environment_file(self):
        for name in ("merge-guard.service", "merge-guard-ui.service"):
            with open(os.path.join(sources.ROOT, ".ai/platform/engine/merge-guard/kod", name), encoding="utf-8") as f:
                self.assertIn("EnvironmentFile=-/etc/default/merge-guard", f.read().splitlines(), name)

    def test_the_report_flag_is_not_switched_on_by_the_unit(self):
        with open(os.path.join(sources.ROOT, ".ai/platform/engine/merge-guard/kod", "merge-guard.service"),
                  encoding="utf-8") as f:
            self.assertEqual([x for x in f.read().splitlines()
                              if "GITHUB_REPORT" in x and not x.startswith("#")], [])


class ReviewRunInRegistry(unittest.TestCase):
    """HOM-2125: the source asks automerge's registry only for a review PASS of a class A/B head."""

    def run_of(self, sha=HEAD, pr=1, rid="25e4acd4" + "0" * 28):
        return {"id": rid, "workflow": "pr-review", "status": "done", "createdAt": "2026-12-29T20:00:00Z",
                "task": "PR: #%d\nHead: %s\n" % (pr, sha)}

    def unseen(self, runs):
        rules = sources.Rules()
        am = rules.module().am
        if isinstance(runs, Exception):
            patch = mock.patch.object(am, "review_runs", side_effect=runs)
        else:
            patch = mock.patch.object(am, "review_runs", return_value=runs)
        with patch:
            return rules.review_unseen(1, HEAD)

    def test_a1_no_run_of_the_head_is_unseen(self):
        self.assertTrue(self.unseen([]))
        self.assertTrue(self.unseen([self.run_of(sha=OLD), self.run_of(pr=2)]))
        self.assertFalse(self.unseen([self.run_of()]))
        self.assertFalse(self.unseen([dict(self.run_of(), status="failed")]))  # seen: automerge refuses

    def test_a2_an_unreadable_registry_is_not_unseen(self):
        self.assertFalse(self.unseen(RuntimeError("Orca run registry: down")))

    def facts(self, state, klasa):
        status = {"context": "Orca review", "state": state, "created_at": "2026-12-29T20:00:00Z",
                  "description": "PASS (przebieg 25e4acd4, koszt 1 USD)"}
        data = github({1: (HEAD, ".ai/okf/a.md", [check("success")], [status])})
        asked = []

        class Rules(sources.Rules):
            def review_unseen(self, number, sha):
                asked.append((number, sha))
                return True

            def intake(self, sha, files, now, base=None, api=None):
                return Result(sha, I, State.PASS, now, klasa=klasa, needs_eval=False)

        with tempfile.TemporaryDirectory() as tmp:
            source = sources.Source(sources.GitHub("/fake/gh", run=FakeGh(data)), tmp,
                                    os.path.join(tmp, "u"), rules=Rules())
            return source.facts(source.open_prs()[0], NOW), asked

    def test_only_a_pass_of_class_a_or_b_is_asked(self):
        for state, klasa, want in (("success", "A", True), ("success", "B", True),
                                   ("success", "C", False), ("failure", "B", False),
                                   ("pending", "B", False)):
            f, asked = self.facts(state, klasa)
            self.assertEqual((f.review_unseen, bool(asked)), (want, want), (state, klasa))


if __name__ == "__main__":
    unittest.main()
