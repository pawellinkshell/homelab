#!/usr/bin/env python3
"""Tests of the merge-guard decision engine (HOM-811): every transition of the table.

python3 .ai/platform/engine/merge-guard/kod/test_merge_guard.py
"""
import itertools
import json
import os
import sys
import tempfile
import unittest
from dataclasses import replace
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
from merge_guard import engine, executor, github_reporter, shadow, web  # noqa: E402
from merge_guard.model import (OPEN, REVIEWS, Action, Dependency, Facts, Result, Stage,  # noqa: E402
                               State, Status, UsageSignal)


def old_base(test):
    """HOM-1252: a test of the round mechanics, written at the old base of 2 rounds (a short
    history); the mechanics do not depend on the number, test_six_rounds_cap_eleven checks it."""
    return mock.patch.multiple(engine, MAX_ROUNDS=2, MAX_EXTRA=9)(test)


HEAD, OLD = "a" * 40, "b" * 40
NOW = 1_000_000.0
I, CI, RC = Stage.INTAKE, Stage.CI, Stage.CHECKS
CLAUDE, CODEX, EVAL, MERGE, DEPLOY = (Stage.REVIEW_CLAUDE, Stage.REVIEW_B, Stage.EVAL,
                                      Stage.MERGE, Stage.DEPLOY)
CHECKS = (CI, RC)
PRE_MERGE = (CI, RC, CLAUDE, CODEX, EVAL)
BEHIND_STAGES = (RC, EVAL)  # HOM-864: the stages that can read a head behind origin/main
ONE = (CLAUDE,)  # the reviewers of class A and C
FREE = UsageSignal(False, NOW)
USED_UP = UsageSignal(True, NOW, NOW + 600)


def result(stage, state=State.PASS, sha=HEAD, at=NOW - 100, **kw):
    return Result(sha, stage, state, at, **kw)


def intake(klasa="A", needs_eval=False, sha=HEAD):
    return result(I, sha=sha, klasa=klasa, needs_eval=needs_eval)


def passed(*stages, sha=HEAD):
    return [result(s, sha=sha) for s in stages]


def facts(*results, running=(), sha=HEAD, pr=1, **kw):
    return Facts(pr, sha, tuple(results), frozenset((sha, s) for s in running), **kw)


def go(f, signal=None, now=NOW):
    return engine.decide(f, now, signal)


def drive(klasa, needs_eval=False, limit=20):
    """A fake executor: carries out each decision with a PASS, up to the merge (A/B) or the
    owner's merge (C): a merged PR leaves the open list (HOM-888: no engine stage after it, the
    class B deploy is the executor's follow-up). Returns [(action, stages)]."""
    results, done, seen = [], set(), []
    for step in range(limit):
        d = go(Facts(1, HEAD, tuple(results), frozenset(), frozenset(done)))
        seen.append((d.action, d.stages))
        done.update(d.keys)
        if d.action in (Action.MERGE, Action.WAIT_OWNER):
            return seen
        if d.action in (Action.START, Action.RETRY):
            results += [intake(klasa, needs_eval) if s == I else result(s, at=NOW - 50 + step)
                        for s in d.stages]
    raise AssertionError("no end: %s" % seen)


class ClassPaths(unittest.TestCase):
    """A1: where each class ends."""

    COMMON = [(Action.START, (I,)), (Action.START, CHECKS)]

    def test_class_a_merges(self):
        self.assertEqual(drive("A"), self.COMMON + [(Action.START, ONE), (Action.MERGE, (MERGE,))])

    def test_class_b_merges_after_both_reviews(self):
        self.assertEqual(drive("B"), self.COMMON + [
            (Action.START, REVIEWS), (Action.MERGE, (MERGE,))])

    def test_class_c_asks_the_owner_once_and_never_merges(self):
        self.assertEqual(drive("C"), self.COMMON + [
            (Action.START, ONE), (Action.ASK_OWNER_MERGE, (MERGE,)), (Action.WAIT_OWNER, (MERGE,))])

    def test_class_c_ignores_a_merge_result(self):
        for state in State:
            merge = result(MERGE, state, at=NOW - 90_000, reset_at=NOW - 80_000)
            d = go(facts(intake("C"), *passed(*CHECKS, *REVIEWS), merge))
            self.assertEqual(d.action, Action.ASK_OWNER_MERGE, state)

    def test_merge_waits_until_github_shows_it(self):
        d = go(facts(intake("B"), *passed(*CHECKS, *REVIEWS, MERGE)))
        self.assertEqual((d.action, d.stages), (Action.WAIT, (MERGE,)))

    def test_merge_in_flight_is_not_repeated(self):
        base = facts(intake("A"), *passed(*CHECKS, *REVIEWS))
        first = go(base)
        again = go(Facts(1, HEAD, base.results, done=frozenset(first.keys)))
        self.assertEqual((first.action, again.action), (Action.MERGE, Action.WAIT))

    def test_the_engine_has_no_deploy_stage(self):
        """HOM-888: the class B deploy is the executor's follow-up (wdrozenie.py) after a merge,
        and a merged PR is not listed, so no decision ever names `wdrozenie` or DEPLOY."""
        self.assertNotIn("merged", Facts.__dataclass_fields__)
        for klasa in ("A", "B", "C"):
            for step in engine.steps(facts(intake(klasa), *passed(*CHECKS, *REVIEWS))):
                self.assertNotIn(DEPLOY, step, klasa)
        self.assertNotIn(Action.DEPLOY, engine.PRIORITY + tuple(engine.AFTER_DONE))

    def test_intake_without_a_class_is_unknown(self):
        for bad in (result(I), result(I, klasa="D", needs_eval=False), result(I, klasa="A")):
            d = go(facts(bad, *passed(*CHECKS)))
            self.assertEqual((d.action, d.stages), (Action.RETRY, (I,)), bad)

    def test_skip_and_done(self):
        self.assertNotEqual(go(facts(renovate=True)).action, Action.SKIP)  # HOM-1185
        d = go(facts(draft=True))  # K2: a draft is held on the entry, not skipped
        self.assertEqual((d.action, d.stages, d.gates), (Action.HOLD_GATE, (I,), ("draft",)))
        self.assertEqual(go(facts(closed=True)).action, Action.DONE)


class Renovate(unittest.TestCase):
    """HOM-1185: a Renovate PR goes intake -> CI -> merge, no reviews, no eval."""

    def test_a_and_b_merge_after_ci_without_reviews(self):
        for klasa in "AB":
            d = go(facts(intake(klasa), *passed(CI), renovate=True))
            self.assertEqual((d.action, d.stages), (Action.MERGE, (MERGE,)), klasa)
            self.assertEqual(engine.steps(facts(intake(klasa), renovate=True)),
                             [(I,), (CI,), (MERGE,)])

    def test_class_c_asks_the_owner(self):
        d = go(facts(intake("C"), *passed(CI), renovate=True))
        self.assertEqual(d.action, Action.ASK_OWNER_MERGE)

    def test_ci_running_waits_and_red_ci_returns(self):
        d = go(facts(intake("B"), running=(CI,), renovate=True))
        self.assertEqual((d.action, d.stages), (Action.WAIT, (CI,)))
        d = go(facts(intake("B"), result(CI, State.FAIL), renovate=True))
        self.assertEqual((d.action, d.stages), (Action.RETURN_FOR_FIX, (CI,)))

    def test_gates_hold_it(self):
        for kw, gate in ((dict(labels=("hold",)), "hold"), (dict(labels=("wip",)), "wip"),
                         (dict(draft=True), "draft"), (dict(conflict=True), "konflikt"),
                         (dict(shared_with=(5,)), "wspolny-commit")):
            d = go(facts(intake("B"), *passed(CI), renovate=True, **kw))
            self.assertEqual((d.action, d.gates), (Action.HOLD_GATE, (gate,)), gate)

    def test_override_never_passes_the_conflict(self):
        d = go(facts(intake("B"), *passed(CI), renovate=True, conflict=True,
                     labels=("guard:override",)))
        self.assertEqual((d.action, d.gates), (Action.HOLD_GATE, ("konflikt",)))

    def test_a_conflict_alone_does_not_hold_other_prs(self):
        d = go(facts(intake("B"), *passed(CI), conflict=True))
        self.assertNotEqual(d.action, Action.HOLD_GATE)


class EntryGateCombinations(unittest.TestCase):
    """HOM-818: every class, every step and every gate: a held PR starts nothing, a released one
    goes on as before."""

    GATES = (dict(draft=True), dict(labels=("wip",)), dict(labels=("hold",)),
             dict(depends_on=(Dependency(9, OPEN),)))

    def test_a_gate_holds_every_class_at_every_point(self):
        points = ([], passed(*CHECKS), passed(*CHECKS, CLAUDE), passed(*CHECKS, CLAUDE, CODEX))
        for klasa, earlier, gate in itertools.product("ABC", points, self.GATES):
            d = go(facts(intake(klasa), *earlier, **gate))
            self.assertEqual((d.action, d.stages), (Action.HOLD_GATE, (I,)), (klasa, gate))
            self.assertFalse(d.keys, (klasa, gate))

    def test_a_released_pr_goes_on_as_without_the_gate(self):
        for klasa, gate in itertools.product("ABC", self.GATES[1:]):
            f = dict(gate, labels=gate.get("labels", ()) + ("guard:override",))
            plain = go(facts(intake(klasa), *passed(*CHECKS)))
            released = go(facts(intake(klasa), *passed(*CHECKS), **f))
            self.assertEqual((released.action, released.stages), (plain.action, plain.stages))
            self.assertTrue(released.override)


class Order(unittest.TestCase):
    """A2: CI and run_checks in parallel, then the reviewers of the class, then the eval."""

    def test_parallel_start_after_intake(self):
        d = go(facts(intake()))
        self.assertEqual((d.action, d.stages), (Action.START, CHECKS))
        self.assertEqual(len(d.keys), 2)

    def test_nothing_before_intake(self):
        d = go(facts(*passed(*CHECKS, *REVIEWS)))
        self.assertEqual((d.action, d.stages), (Action.START, (I,)))

    def test_running_check_does_not_hold_back_the_other(self):
        for running, other in ((CI, RC), (RC, CI)):
            d = go(facts(intake(), running=(running,)))
            self.assertEqual((d.action, d.stages), (Action.START, (other,)))

    def test_reviewers_wait_for_both_checks(self):
        for done, running in ((CI, RC), (RC, CI)):
            d = go(facts(intake(), *passed(done), running=(running,)))
            self.assertEqual((d.action, d.stages), (Action.WAIT, (running,)))

    def test_reviewers_start_together_after_both_checks(self):
        d = go(facts(intake("B"), *passed(*CHECKS)))
        self.assertEqual((d.action, d.stages), (Action.START, REVIEWS))

    def test_hom1206_a1_eval_before_the_reviews(self):
        """HOM-1206 A1: a new model-prompt head gets its eval before any review, so no reviewer
        reads the PR body's eval of an older head as the evidence of this one."""
        base = [intake("B", needs_eval=True)] + passed(*CHECKS)
        d = go(facts(*base))
        self.assertEqual((d.action, d.stages), (Action.START, (EVAL,)))
        d = go(facts(*base, running=(EVAL,)))
        self.assertEqual((d.action, d.stages), (Action.WAIT, (EVAL,)))
        d = go(facts(*base, *passed(EVAL)))
        self.assertEqual((d.action, d.stages), (Action.START, REVIEWS))
        d = go(facts(*base, *passed(EVAL, CLAUDE), running=(CODEX,)))
        self.assertEqual((d.action, d.stages), (Action.WAIT, (CODEX,)))
        self.assertEqual(go(facts(*base, *passed(EVAL, *REVIEWS))).action, Action.MERGE)

    def test_hom1206_no_eval_next_to_a_running_review(self):
        # a review a session or the engine before HOM-1206 started runs out first
        d = go(facts(intake("B", needs_eval=True), *passed(*CHECKS), running=(CLAUDE,)))
        self.assertEqual((d.action, d.stages), (Action.WAIT, (CLAUDE,)))

    def test_hom1206_a_review_fail_of_the_head_returns_before_any_eval(self):
        d = go(facts(intake("A", needs_eval=True), *passed(*CHECKS), result(CLAUDE, State.FAIL)))
        self.assertEqual((d.action, d.stages), (Action.RETURN_FOR_FIX, (CLAUDE,)))

    def test_no_eval_without_prompt_paths(self):
        d = go(facts(intake(needs_eval=False), *passed(*CHECKS, *REVIEWS)))
        self.assertEqual(d.action, Action.MERGE)

    def test_merge_waits_for_the_eval(self):
        base = [intake(needs_eval=True)] + passed(*CHECKS, *REVIEWS)
        self.assertEqual(go(facts(*base, running=(EVAL,))).action, Action.WAIT)
        self.assertEqual(go(facts(*base, *passed(EVAL))).action, Action.MERGE)

    def test_reviewers_never_start_next_to_a_running_eval(self):
        d = go(facts(intake(needs_eval=True), *passed(*CHECKS), running=(EVAL,)))
        self.assertEqual((d.action, d.stages), (Action.WAIT, (EVAL,)))

    def test_start_in_flight_is_not_repeated(self):
        first = go(facts(intake()))
        again = go(facts(intake(), done=frozenset(first.keys)))
        self.assertEqual(again.action, Action.WAIT)


class CodexOnlyForClassB(unittest.TestCase):
    """HOM-816 A3: the second review is needed for class B and for nothing else."""

    def test_reviewers_by_class(self):
        self.assertEqual([engine.reviews_of(k) for k in "ABC"], [ONE, REVIEWS, ONE])

    def test_a_and_c_go_on_after_the_claude_pass(self):
        for klasa, action in (("A", Action.MERGE), ("C", Action.ASK_OWNER_MERGE)):
            d = go(facts(intake(klasa), *passed(*CHECKS, CLAUDE)))
            self.assertEqual((d.action, d.stages), (action, (MERGE,)), klasa)
            self.assertNotIn(CODEX, [s for s, _ in d.statuses], klasa)
            d = go(facts(intake(klasa, True), *passed(*CHECKS, CLAUDE)))
            self.assertEqual((d.action, d.stages), (Action.START, (EVAL,)), klasa)

    def test_b_still_waits_for_codex(self):
        d = go(facts(intake("B"), *passed(*CHECKS, CLAUDE)))
        self.assertEqual((d.action, d.stages), (Action.START, (CODEX,)))

    def test_codex_facts_of_a_and_c_change_nothing(self):
        for klasa in "AC":
            plain = go(facts(intake(klasa), *passed(*CHECKS, CLAUDE)))
            for state in State:
                for kw in (dict(), dict(running=(CODEX,))):
                    d = go(facts(intake(klasa), *passed(*CHECKS, CLAUDE), result(CODEX, state), **kw))
                    self.assertEqual((d.action, d.stages, d.rounds, d.burns_round),
                                     (plain.action, plain.stages, 0, False), (klasa, state, kw))

    def test_codex_fail_of_an_older_head_counts_only_by_its_return(self):
        # HOM-883 A5 (owner D2): an older head's second-review FAIL burned a round only when
        # merge-guard returned that head; the review comment alone (history) burns nothing
        old = result(CODEX, State.FAIL, sha=OLD)
        self.assertEqual([go(facts(old, intake(k))).rounds for k in "ABC"], [0, 0, 0])
        returned = frozenset({"mg:1:%s:return" % OLD})
        self.assertEqual([go(facts(old, intake(k), done=returned)).rounds for k in "ABC"],
                         [1, 1, 1])


class SecondReviewBlocks(unittest.TestCase):
    """HOM-1078 A1 (owner decision 2026-12-05, replaces D2 of HOM-883 for class B): class B
    merges only when both reviews passed on the head, in every round; any Codex FAIL blocks."""

    RETURNED = frozenset({"mg:1:%s:return" % OLD})  # an older head burned a round

    def head(self, *more, **kw):
        return facts(intake("B"), *passed(*CHECKS, CLAUDE), result(CODEX, State.FAIL), *more, **kw)

    def test_hom1078_round_two_waits_for_the_running_second_review(self):
        # the #981 path: a round burned by a run_checks FAIL, the new head has CI, checks and
        # Claude PASS while review B is still pending
        for burned in (dict(done=self.RETURNED), dict()):
            older = () if burned else (result(RC, State.FAIL, sha=OLD),)
            f = facts(intake("B"), *passed(*CHECKS, CLAUDE), *older, running=(CODEX,), **burned)
            d = go(f)
            self.assertEqual(d.action, Action.WAIT, burned)
            self.assertIn(REVIEWS, engine.steps(f), burned)

    def test_hom1078_every_round_starts_both_reviews(self):
        for burned in (dict(done=self.RETURNED), dict()):
            older = () if burned else (result(CLAUDE, State.FAIL, sha=OLD),)
            d = go(facts(intake("B"), *passed(*CHECKS), *older, **burned))
            self.assertEqual((d.action, d.stages), (Action.START, REVIEWS), burned)
            d = go(facts(intake("B"), *passed(*CHECKS, CLAUDE), *older, **burned))
            self.assertEqual((d.action, d.stages), (Action.START, (CODEX,)), burned)

    def test_hom1078_a_codex_fail_without_a_repro_blocks_in_every_round(self):
        for kw in (dict(), dict(done=self.RETURNED)):
            f = self.head(**kw)
            d = go(f)  # round 2 with the budget spent escalates instead of returning: still no merge
            self.assertIn(d.action, (Action.RETURN_FOR_FIX, Action.ESCALATE), kw)
            self.assertEqual((d.stages, d.burns_round), ((CODEX,), True), kw)
            self.assertEqual(engine.stage_status(f, CODEX), Status.FAILED, kw)
            self.assertEqual(engine.failed_shas(f) & {HEAD}, {HEAD}, kw)

    def test_a_returned_head_stays_returned(self):
        first = go(self.head())
        self.assertEqual(first.action, Action.RETURN_FOR_FIX)
        f = self.head(done=frozenset(first.keys))
        self.assertEqual(engine.stage_status(f, CODEX), Status.FAILED)
        self.assertNotEqual(go(f).action, Action.MERGE)

    def test_k1_k3_of_stage_two_still_block(self):
        f = facts(intake("B"), result(CI), result(RC, State.FAIL, detail="K1–K3: K1 x"))
        d = go(f)
        self.assertEqual((d.action, d.stages, d.burns_round), (Action.RETURN_FOR_FIX, (RC,), True))

    def test_claude_still_blocks(self):
        d = go(facts(intake("B"), *passed(*CHECKS, CODEX), result(CLAUDE, State.FAIL)))
        self.assertEqual((d.action, d.stages, d.rounds), (Action.RETURN_FOR_FIX, (CLAUDE,), 1))

    def test_hom1078_no_eval_after_a_codex_fail(self):
        f = facts(intake("B", True), *passed(*CHECKS, CLAUDE), result(CODEX, State.FAIL))
        self.assertEqual(go(f).action, Action.RETURN_FOR_FIX)


class OwnerDismissesB(unittest.TestCase):
    """HOM-1251: the owner dismisses the review B FAIL of the head (TOTP page :8091, a line of the
    rounds file, sources.b_dismissed -> Facts.b_dismissed): the stage reads „odrzucona” and the PR
    goes on to the eval and the merge; nothing else is passed."""

    def head(self, *more, needs_eval=False, **kw):
        return facts(intake("B", needs_eval), *passed(*CHECKS, CLAUDE), result(CODEX, State.FAIL),
                     *more, **kw)

    def test_a1_a_dismissed_codex_fail_merges(self):
        f = self.head(b_dismissed=True)
        self.assertEqual(engine.stage_status(f, CODEX), Status.DISMISSED)
        self.assertEqual(go(f).action, Action.MERGE)
        self.assertNotIn(HEAD, engine.failed_shas(f))

    def test_a1_after_the_return_or_the_used_up_escalation(self):
        returned = go(self.head())
        self.assertEqual(returned.action, Action.RETURN_FOR_FIX)
        older = frozenset("mg:1:%s:return" % s for s in ("c" * 40, "d" * 40, "e" * 40, "f" * 40, OLD))
        escalated = go(self.head(done=older))  # the head's FAIL is the 6th round
        self.assertEqual((escalated.action, escalated.exhausted), (Action.ESCALATE, True))
        for done in (frozenset(returned.keys), older | frozenset(escalated.keys)):
            d = go(self.head(done=done, b_dismissed=True))
            self.assertEqual(d.action, Action.MERGE, done)

    def test_a1_the_eval_runs_before_the_merge(self):
        d = go(self.head(needs_eval=True, b_dismissed=True))
        self.assertEqual((d.action, d.stages), (Action.START, (EVAL,)))
        d = go(self.head(result(EVAL), needs_eval=True, b_dismissed=True))
        self.assertEqual(d.action, Action.MERGE)

    def test_a3_a_new_head_is_not_dismissed(self):
        # sources reads the line of the head SHA only: an old SHA's line gives the new head False
        f = facts(intake("B"), *passed(*CHECKS, CLAUDE), result(CODEX, State.FAIL),
                  result(CODEX, State.FAIL, sha=OLD), done=frozenset({"mg:1:%s:return" % OLD}))
        self.assertEqual(go(f).action, Action.RETURN_FOR_FIX)

    def test_a4_only_the_codex_fail_is_dismissed(self):
        claude = facts(intake("B"), *passed(*CHECKS, CODEX), result(CLAUDE, State.FAIL), b_dismissed=True)
        self.assertEqual(go(claude).action, Action.RETURN_FOR_FIX)
        checks = facts(intake("B"), result(CI), result(RC, State.FAIL), b_dismissed=True)
        self.assertEqual(go(checks).action, Action.RETURN_FOR_FIX)
        running = facts(intake("B"), *passed(*CHECKS, CLAUDE), running=(CODEX,), b_dismissed=True)
        self.assertEqual(go(running).action, Action.WAIT)
        unknown = facts(intake("B"), *passed(*CHECKS, CLAUDE), result(CODEX, State.UNKNOWN), b_dismissed=True)
        self.assertEqual(go(unknown).action, Action.RETRY)
        fresh = facts(intake("B"), *passed(*CHECKS, CLAUDE), b_dismissed=True)
        self.assertEqual((go(fresh).action, go(fresh).stages), (Action.START, (CODEX,)))
        eval_fail = self.head(result(EVAL, State.FAIL), needs_eval=True, b_dismissed=True)
        self.assertEqual(go(eval_fail).action, Action.RETURN_FOR_FIX)

    def test_reported_as_dismissed(self):
        f = self.head(b_dismissed=True)
        self.assertIn("odrzucona przez właściciela", github_reporter.GLYPH["odrzucona"])
        self.assertEqual(dict(go(f).statuses)[CODEX], Status.DISMISSED)


class NoAdvisoryFail(unittest.TestCase):
    """HOM-1088 A1: the advisory Codex FAIL of HOM-883 is gone from merge-guard (HOM-1078)."""

    def test_hom1088_a1_no_advisory_status_or_repro(self):
        from merge_guard import github_reporter, sources, web
        self.assertNotIn("doradczo", {s.value for s in Status})
        self.assertNotIn("repro_shas", Facts.__dataclass_fields__)
        self.assertFalse(hasattr(sources, "repro_shas"))
        self.assertNotIn("doradczo", github_reporter.GLYPH)
        with open(os.path.join(os.path.dirname(web.__file__), "panel.html"), encoding="utf-8") as f:
            self.assertNotIn("doradczo", f.read())


class DocsOnly(unittest.TestCase):
    """HOM-882 (owner D5): a class A head of documentation only gets no model review."""

    def test_docs_only_goes_from_the_checks_to_the_merge(self):
        d = go(facts(result(I, klasa="A", needs_eval=False, docs_only=True), *passed(*CHECKS)))
        self.assertEqual((d.action, d.stages), (Action.MERGE, (MERGE,)))
        self.assertNotIn(CLAUDE, [s for s, _ in d.statuses])
        self.assertEqual(engine.review_step(result(I, klasa="A", needs_eval=False,
                                                   docs_only=True)), ())

    def test_any_other_head_is_reviewed(self):
        for docs_only in (False, None):  # None: an intake that could not tell (fail closed)
            d = go(facts(result(I, klasa="A", needs_eval=False, docs_only=docs_only),
                         *passed(*CHECKS)))
            self.assertEqual((d.action, d.stages), (Action.START, ONE), docs_only)

    def test_an_older_heads_review_fail_still_burns_its_round(self):
        docs = result(I, klasa="A", needs_eval=False, docs_only=True)
        d = go(facts(docs, *passed(*CHECKS), result(CLAUDE, State.FAIL, sha=OLD)))
        self.assertEqual((d.action, d.rounds), (Action.MERGE, 1))

    def test_hom1602_a2_a_review_run_by_hand_on_the_head_still_counts(self):
        # HOM-1602 (#1323): the docs-only head needs no review, but one someone ran on it anyway
        # blocks the merge while it runs and when it failed; a pass or an unknown does not
        docs = result(I, klasa="A", needs_eval=False, docs_only=True)
        d = go(facts(docs, *passed(*CHECKS), result(CLAUDE, State.FAIL)))
        self.assertEqual((d.action, d.stages), (Action.RETURN_FOR_FIX, ONE))
        self.assertEqual(dict(d.statuses)[CLAUDE], Status.FAILED)
        d = go(facts(docs, *passed(*CHECKS), running=ONE))
        self.assertEqual((d.action, d.stages), (Action.WAIT, ONE))
        for state in (State.PASS, State.UNKNOWN):  # never a retry: merge-guard starts no review
            d = go(facts(docs, *passed(*CHECKS), result(CLAUDE, state)))
            self.assertEqual(d.action, Action.MERGE, state)
        # a newer head of documentation only is free of the old head's FAIL
        d = go(facts(result(I, klasa="A", needs_eval=False, docs_only=True, sha=OLD),
                     *passed(*CHECKS, sha=OLD), result(CLAUDE, State.FAIL), sha=OLD))
        self.assertEqual(d.action, Action.MERGE)

    def test_never_outside_class_a(self):
        for klasa, reviewers in (("B", REVIEWS), ("C", ONE)):
            d = go(facts(result(I, klasa=klasa, needs_eval=False, docs_only=True), *passed(*CHECKS)))
            self.assertEqual((d.action, d.stages), (Action.START, reviewers), klasa)

    def test_the_path_end_to_end(self):
        seen, results, done = [], [], set()
        head = result(I, klasa="A", needs_eval=False, docs_only=True)
        for step in range(10):
            d = go(Facts(1, HEAD, tuple(results), frozenset(), frozenset(done)))
            seen.append(d.action)
            done.update(d.keys)
            if d.action == Action.MERGE:
                break
            if d.action == Action.START:
                results += [head if s == I else result(s, at=NOW - 50 + step) for s in d.stages]
        self.assertEqual(seen, [Action.START, Action.START, Action.MERGE])


def build(status, stage):
    """(results, running) that give `stage` the status."""
    old = dict(at=NOW - 90_000, reset_at=NOW - 80_000)
    return {
        Status.NOT_STARTED: ([], []),
        Status.RUNNING: ([], [stage]),
        Status.PASSED: ([result(stage)], []),
        Status.FAILED: ([result(stage, State.FAIL)], []),
        Status.DISMISSED: ([result(stage, State.FAIL)], []),  # HOM-1251: with Facts.b_dismissed
        Status.UNKNOWN_ONCE: ([result(stage, State.UNKNOWN)], []),
        Status.UNKNOWN_AGAIN: ([result(stage, State.UNKNOWN, at=NOW - 200),
                                result(stage, State.UNKNOWN)], []),
        Status.LIMITED: ([result(stage, State.LIMIT, **old)], []),
        Status.BEHIND: ([result(stage, State.BEHIND)], []),  # HOM-864: stage 2 or the eval
        Status.RUN_LIMIT: ([result(stage, State.UNKNOWN, detail="pr-review run limit (exit 5): x")], []),
    }[status]


class EveryCombination(unittest.TestCase):
    """All statuses of all pre-merge stages, all classes, with and without a used up Claude limit:
    the order rules always hold, and the limit changes nothing but the Claude stages."""

    def test_invariants(self):
        starts = (Action.START, Action.RETRY)
        first = (Status.RUNNING, Status.FAILED, Status.RUN_LIMIT, Status.UNKNOWN_AGAIN, Status.BEHIND)
        claude_stages = set(engine.CLAUDE_STAGES)
        without_codex = {}  # class A and C: the codex status must not matter
        count = 0
        for klasa in "ABC":
            needed = engine.reviews_of(klasa)
            for combo in itertools.product(Status, repeat=len(PRE_MERGE)):
                got = dict(zip(PRE_MERGE, combo))
                if any(v == Status.BEHIND for s, v in got.items() if s not in BEHIND_STAGES):
                    continue  # HOM-864: only stage 2 and the eval read `za_main`
                if any(v == Status.RUN_LIMIT for s, v in got.items() if s not in REVIEWS):
                    continue  # HOM-1188: only pr-review has a run limit
                if any(v == Status.DISMISSED for s, v in got.items() if s != CODEX):
                    continue  # HOM-1251: the owner dismisses the Codex review only
                results, running = [intake(klasa, True)], []
                for stage, status in got.items():
                    more, run = build(status, stage)
                    results += more
                    running += run
                f = facts(*results, running=running, b_dismissed=got[CODEX] == Status.DISMISSED)
                d, held = go(f), go(f, USED_UP)
                count += 1
                checks_ok = got[CI] == got[RC] == Status.PASSED
                reviews_ok = all(got[s] in (Status.PASSED, Status.DISMISSED) for s in needed)
                why = "%s %s -> %s %s / held %s %s" % (
                    klasa, [c.value for c in combo], d.action, d.stages, held.action, held.stages)
                for x in (d, held):
                    # HOM-1206: the eval of the head comes first; no review runs, nor
                    # waits to be returned, next to its start
                    if x.action in starts and set(x.stages) & set(REVIEWS):
                        self.assertTrue(checks_ok and got[EVAL] == Status.PASSED, why)
                        self.assertLessEqual(set(x.stages), set(needed), why)
                    if x.action in starts and EVAL in x.stages:
                        self.assertTrue(checks_ok and not any(got[s] in first for s in needed), why)
                        self.assertEqual(x.stages, (EVAL,), why)
                    if x.action in (Action.MERGE, Action.ASK_OWNER_MERGE):
                        self.assertTrue(checks_ok and reviews_ok and got[EVAL] == Status.PASSED, why)
                        self.assertEqual(x.action == Action.MERGE, klasa != "C", why)
                    if klasa != "B":
                        self.assertNotIn(CODEX, x.stages, why)
                    self.assertNotIn(x.action, (Action.DEPLOY, Action.DONE), why)
                    self.assertEqual(x.burns_round, x.action == Action.RETURN_FOR_FIX or any(
                        k.endswith((engine.BURNED, engine.LIMIT_BURNED)) for k in x.keys), why)  # HOM-1188 B3
                    if x.action == Action.SYNC:  # HOM-864: only a head behind main is updated
                        self.assertTrue(all(got[s] == Status.BEHIND for s in x.stages), why)
                        self.assertEqual(x.keys, ("mg:1:%s:sync" % HEAD,), why)
                    if x.action == Action.RETRY:
                        self.assertTrue(all(got[s] == Status.UNKNOWN_ONCE for s in x.stages), why)
                self.assertNotEqual(d.action, Action.HOLD_LIMIT, why)
                # the limit
                if d.action in starts and set(d.stages) & claude_stages:
                    self.assertIn(held.action, (*starts, Action.WAIT, Action.HOLD_LIMIT), why)
                    if held.action in starts:
                        self.assertFalse(set(held.stages) & claude_stages, why)
                    if held.action == Action.HOLD_LIMIT:
                        self.assertLessEqual(set(held.stages), claude_stages, why)
                        self.assertEqual((held.keys, held.until), ((), NOW + 600), why)
                    self.assertFalse([k for k in held.keys
                                      for s in claude_stages if ":%s:" % s.value in k], why)
                else:
                    self.assertEqual(held, d, why)
                if klasa != "B":
                    key = (klasa,) + tuple(v for s, v in got.items() if s != CODEX)
                    seen = [(x.action, x.stages, x.keys, x.rounds) for x in (d, held)]
                    self.assertEqual(without_codex.setdefault(key, seen), seen, why)
        # BEHIND: stage 2 and the eval only
        base = len(Status) - 3  # BEHIND, RUN_LIMIT and DISMISSED (Codex only) added below
        per_stage = {s: base + (s in BEHIND_STAGES) + (s in REVIEWS) + (s == CODEX) for s in PRE_MERGE}
        others = 1
        for s in PRE_MERGE:
            others *= per_stage[s] if s != CODEX else 1
        self.assertEqual(count, 3 * per_stage[CODEX] * others)
        self.assertEqual(len(without_codex), 2 * others)

    def test_build_gives_the_status(self):
        for status in Status:
            stage = {Status.BEHIND: EVAL, Status.RUN_LIMIT: CLAUDE, Status.DISMISSED: CODEX}.get(status, CI)
            results, running = build(status, stage)
            f = facts(intake("B"), *results, running=running, b_dismissed=status == Status.DISMISSED)
            self.assertEqual(engine.stage_status(f, stage), status)

    def test_table_covers_every_status(self):
        self.assertEqual(set(engine.TRANSITIONS), set(Status))


class NewSha(unittest.TestCase):
    """A3: a new SHA starts the run again."""

    def old_run(self, state=State.PASS):
        return [intake("A", sha=OLD)] + [result(s, state, sha=OLD) for s in (*CHECKS, *REVIEWS)]

    def test_old_passes_are_ignored(self):
        d = go(facts(*self.old_run(), result(MERGE, sha=OLD)))
        self.assertEqual((d.action, d.stages), (Action.START, (I,)))
        self.assertTrue(all(s == Status.NOT_STARTED for _, s in d.statuses))

    def test_old_unknown_streak_does_not_carry_over(self):
        f = facts(intake(), result(RC, State.UNKNOWN, sha=OLD, at=1),
                  result(RC, State.UNKNOWN, sha=OLD, at=2), result(RC, State.UNKNOWN), *passed(CI))
        self.assertEqual(go(f).action, Action.RETRY)

    def test_old_running_stage_is_ignored(self):
        f = Facts(1, HEAD, (intake(),), frozenset({(OLD, CI), (OLD, RC)}))
        self.assertEqual((go(f).action, go(f).stages), (Action.START, CHECKS))

    def test_old_keys_do_not_block_the_new_head(self):
        old = go(facts(intake(sha=OLD), result(CI, State.FAIL, sha=OLD), sha=OLD))
        new = go(facts(intake(), result(CI, State.FAIL), done=frozenset(old.keys), extra_rounds=1))
        self.assertEqual((new.action, new.rounds), (Action.RETURN_FOR_FIX, 2))

    def test_burned_rounds_survive_the_new_sha(self):
        d = go(facts(result(CLAUDE, State.FAIL, sha=OLD), intake()))
        self.assertEqual((d.action, d.rounds), (Action.START, 1))


class BehindMain(unittest.TestCase):
    """HOM-864 A6: a model-prompt head that fails only because it lacks origin/main (another PR
    merged first) burns no round: merge-guard updates the branch once (SYNC), a failed update goes
    to the owner, still without a round."""

    SYNC_KEY = "mg:1:%s:sync" % HEAD

    def all_passed(self, *more, **kw):
        return facts(intake("B", needs_eval=True), *passed(*CHECKS, *REVIEWS), *more, **kw)

    def test_eval_behind_main_syncs_without_a_round(self):
        d = go(self.all_passed(result(EVAL, State.BEHIND)))
        self.assertEqual((d.action, d.stages, d.keys, d.burns_round, d.rounds, d.exhausted),
                         (Action.SYNC, (EVAL,), (self.SYNC_KEY,), False, 0, False))
        self.assertEqual(engine.stage_status(self.all_passed(result(EVAL, State.BEHIND)), EVAL),
                         Status.BEHIND)

    def test_stage2_behind_main_syncs_and_a_real_fail_still_returns(self):
        d = go(facts(intake("B", needs_eval=True), result(CI), result(RC, State.BEHIND)))
        self.assertEqual((d.action, d.stages, d.keys, d.burns_round),
                         (Action.SYNC, (RC,), (self.SYNC_KEY,), False))
        d = go(facts(intake("B", needs_eval=True), result(CI, State.FAIL), result(RC, State.BEHIND)))
        self.assertEqual((d.action, d.burns_round), (Action.RETURN_FOR_FIX, True))

    def test_once_per_head_then_wait_for_the_new_head(self):
        d = go(self.all_passed(result(EVAL, State.BEHIND), done=frozenset({self.SYNC_KEY})))
        self.assertEqual((d.action, d.burns_round), (Action.WAIT, False))

    def test_a_failed_update_asks_the_owner_without_a_round(self):
        done = frozenset({self.SYNC_KEY, self.SYNC_KEY + engine.SYNC_FAILED})
        d = go(self.all_passed(result(EVAL, State.BEHIND), done=done))
        self.assertEqual((d.action, d.burns_round, d.exhausted, d.rounds),
                         (Action.ESCALATE, False, False, 0))
        self.assertFalse([k for k in d.keys if k.endswith(engine.ROUND_SUFFIXES)], d.keys)
        later = go(self.all_passed(result(EVAL, State.BEHIND), done=done | frozenset(d.keys)))
        self.assertEqual(later.action, Action.WAIT_OWNER)

    def test_the_863_race_keeps_the_round_budget(self):
        """#863: one round burned earlier, the head passed every gate, then main moved. Before
        HOM-864 the eval read `odmowa` = FAIL and used up the 2nd round (ESCALATE)."""
        before = frozenset({"mg:1:%s:return" % OLD})
        d = go(self.all_passed(result(EVAL, State.BEHIND), done=before))
        self.assertEqual((d.action, d.rounds, d.exhausted), (Action.SYNC, 1, False))
        # the merged head (the update) starts over with the same rounds
        new = "c" * 40
        n = go(facts(*[result(s, State.BEHIND, sha=HEAD) for s in (EVAL,)], intake("B", True, new),
                     sha=new, done=before | {self.SYNC_KEY}))
        self.assertEqual((n.action, n.rounds), (Action.START, 1))
        self.assertEqual(engine.failed_shas(facts(result(EVAL, State.BEHIND), sha=new,
                                                  done=before | {self.SYNC_KEY})), {OLD})

    def test_syncs_per_pr_are_bounded(self):
        """WF-08: main moving faster than the PR's cycle stops after MAX_SYNCS, without a round."""
        self.assertEqual(engine.MAX_SYNCS, 2)
        older = frozenset({"mg:1:%s:sync" % OLD, "mg:1:%s:sync" % ("d" * 40)})
        d = go(self.all_passed(result(EVAL, State.BEHIND), done=older))
        self.assertEqual((d.action, d.keys, d.burns_round, d.exhausted, d.rounds),
                         (Action.ESCALATE, (self.SYNC_KEY + ":escalate",), False, False, 0))
        self.assertIn("po 2 aktualizacjach", d.reason)
        one = go(self.all_passed(result(EVAL, State.BEHIND), done=older - {"mg:1:%s:sync" % OLD}))
        self.assertEqual(one.action, Action.SYNC)
        # another PR's syncs do not count
        other = frozenset(k.replace("mg:1:", "mg:2:") for k in older)
        self.assertEqual(go(self.all_passed(result(EVAL, State.BEHIND), done=other)).action,
                         Action.SYNC)

    def test_hom1951_conflicts_do_not_use_up_the_syncs(self):
        """A conflicted update made no new head: MAX_SYNCS counts only updates that could."""
        old = ["mg:1:%s:sync" % OLD, "mg:1:%s:sync" % ("d" * 40)]
        done = frozenset(old + [k + ":conflict" for k in old])
        self.assertEqual(go(self.all_passed(result(EVAL, State.BEHIND), done=done)).action, Action.SYNC)

    def test_a_refused_merge_then_behind_main_syncs(self):
        """Path (c): automerge refused the head (main moved during the merge) = a `nieznane` of
        `scalenie`; the eval read on the next tick says `za_main`: SYNC, not RETRY or ESCALATE."""
        d = go(self.all_passed(result(EVAL, State.BEHIND), result(MERGE, State.UNKNOWN)))
        self.assertEqual((d.action, d.stages, d.burns_round), (Action.SYNC, (EVAL,), False))

    @old_base
    def test_the_rounds_guard_goes_first(self):
        done = frozenset({"mg:1:%s:return" % OLD, "mg:1:%s:return" % ("d" * 40)})
        d = go(self.all_passed(result(EVAL, State.BEHIND), done=done))
        self.assertEqual((d.action, d.exhausted), (Action.ESCALATE, True))


class FailAndUnknown(unittest.TestCase):
    """A4: FAIL burns a round; `nieznane` is retried once, then the owner."""

    def test_fail_of_any_stage_returns_the_pr(self):
        before = {CI: [], RC: [], CLAUDE: list(CHECKS), CODEX: list(CHECKS),
                  EVAL: [*CHECKS, *REVIEWS], MERGE: [*CHECKS, *REVIEWS, EVAL]}
        for stage, earlier in before.items():
            d = go(facts(intake("B", needs_eval=True), *passed(*earlier), result(stage, State.FAIL)))
            self.assertEqual((d.action, d.burns_round, d.rounds),
                             (Action.RETURN_FOR_FIX, True, 1), stage)

    def test_fail_does_not_wait_for_the_parallel_stage(self):
        d = go(facts(intake(), result(CI, State.FAIL), running=(RC,)))
        self.assertEqual((d.action, d.stages), (Action.RETURN_FOR_FIX, (CI,)))

    def test_one_round_per_sha_and_one_return(self):
        f = facts(intake(), result(CI, State.FAIL), result(RC, State.FAIL))
        d = go(f)
        self.assertEqual((d.rounds, len(d.keys)), (1, 1))
        again = go(Facts(1, HEAD, f.results, done=frozenset(d.keys)))
        self.assertEqual((again.action, again.burns_round, again.rounds),
                         (Action.WAIT_PUSH, False, 1))

    def failed_before(self, n):
        return [result(CLAUDE, State.FAIL, sha=("%x" % (i + 1)) * 40, at=i) for i in range(n)]

    def test_six_rounds_cap_eleven(self):
        """HOM-1252: 6 fix rounds without the owner (was 2, D3 of HOM-860); the hard cap with the
        owner's extra rounds stays 11."""
        self.assertEqual((engine.MAX_ROUNDS, engine.ROUNDS_CAP), (6, 11))
        self.assertEqual(engine.budget(facts(intake(), extra_rounds=9)), 11)
        self.assertEqual(engine.budget(facts(intake(), extra_rounds=2)), 8)
        self.assertEqual(engine.budget(facts(intake(), extra_rounds=engine.MAX_EXTRA)), 11)
        self.assertEqual(engine.budget(facts(intake(), extra_rounds=engine.MAX_EXTRA - 1)), 10)

    def test_a1_the_owner_is_asked_only_after_the_base_rounds(self):
        """HOM-1252 A1: a PR that fails every round goes back for a fix until the base budget is
        used up; only the FAIL of the last round asks the owner."""
        for n in range(engine.MAX_ROUNDS - 1):
            d = go(facts(*self.failed_before(n), intake(), result(CI, State.FAIL)))
            self.assertEqual((d.action, d.exhausted), (Action.RETURN_FOR_FIX, False), n)
        d = go(facts(*self.failed_before(engine.MAX_ROUNDS - 1), intake(), result(CI, State.FAIL)))
        self.assertEqual((d.action, d.rounds, d.exhausted),
                         (Action.ESCALATE, engine.MAX_ROUNDS, True))

    def test_a_pr_asked_at_the_old_limit_goes_on(self):
        """HOM-1252: a PR that escalated at 2/2 before the change gets its next round: its keys
        (a return, a burned head, the owner ask of budget 2) count 2 of 6."""
        old, last = "1" * 40, "2" * 40
        done = frozenset({"mg:1:%s:return" % old, "mg:1:%s:burned" % last, "mg:1:rounds:2"})
        d = go(facts(intake(), result(CI, State.FAIL), done=done))
        self.assertEqual((d.action, d.rounds, d.exhausted), (Action.RETURN_FOR_FIX, 3, False))

    def test_checklist_shows_the_budget_with_owner_rounds(self):
        """HOM-1250 A4: the checklist shows rounds as used/budget, the owner's rounds included
        and capped at ROUNDS_CAP."""
        f = replace(facts(intake(), result(CI, State.FAIL)), extra_rounds=9)
        row = shadow.pr_row("t", f, go(f), live=True)
        self.assertEqual(row["max_rounds"], engine.ROUNDS_CAP)
        body = github_reporter.checklist_body(row, "Max", github_reporter.outcome(f, go(f), row))
        self.assertIn("rundy **1/%d**" % engine.ROUNDS_CAP, body)

    # HOM-1203: past ROUNDS_CAP (the owner's rounds used up) a head with a fix commit gets one
    # round without the owner; the same SHA, an empty commit or a sync merge of main gets none
    MB, LAST = "e" * 40, "f" * 40  # the merge base, the newest head that burned a round

    def past_cap(self, *commits, **kw):
        """A PR whose 11 rounds are spent (LAST the newest), its head history (sha, parents, tree)."""
        spent = [result(CLAUDE, State.FAIL, sha="%02x" % (i + 1) * 20, at=i)
                 for i in range(engine.ROUNDS_CAP - 1)]
        spent.append(result(CLAUDE, State.FAIL, sha=self.LAST, at=50))
        history = ((self.MB, (), "t0"), (self.LAST, (self.MB,), "t1")) + commits
        kw.setdefault("extra_rounds", engine.MAX_EXTRA)
        return lambda *head, **more: facts(*spent, intake(), *head, commits=history, **{**kw, **more})

    def test_hom1203_a1_a_fix_commit_past_the_cap_gets_one_round(self):
        """HOM-1203 A1: 11 rounds spent, a new head with a commit that changes the tree: its review
        starts (no owner ask), its FAIL goes back for a fix under `:return-extra`."""
        pr = self.past_cap((HEAD, (self.LAST,), "t2"))
        self.assertEqual(engine.budget(pr()), engine.ROUNDS_CAP + 1)
        d = go(pr(*passed(*CHECKS)))
        self.assertEqual((d.action, d.stages, d.exhausted), (Action.START, ONE, False))
        d = go(pr(*passed(*CHECKS), result(CLAUDE, State.FAIL)))
        self.assertEqual((d.action, d.keys, d.exhausted),
                         (Action.RETURN_FOR_FIX, ("mg:1:%s:return-extra" % HEAD,), False))
        again = go(pr(*passed(*CHECKS), result(CLAUDE, State.FAIL), done=frozenset(d.keys)))
        self.assertEqual((again.action, again.burns_round, again.exhausted),
                         (Action.WAIT_PUSH, False, False))  # the same SHA: no second round

    def test_hom1203_a1_a_fix_then_a_sync_merge_still_counts(self):
        """The fix stays on the first-parent chain when main is merged in after it."""
        main = "c" * 40
        pr = self.past_cap((main, (self.MB,), "t9"), ("d" * 40, (self.LAST,), "t2"),
                           (HEAD, ("d" * 40, main), "t3"))
        self.assertEqual(go(pr(*passed(*CHECKS))).action, Action.START)

    def test_hom1203_a2_no_round_without_a_fix_commit(self):
        """HOM-1203 A2: an empty commit, a merge of main only (its main commits on the second
        parent change the tree), an empty commit after a fix head returned for its CI, and an
        unread history get 0 extra rounds: the owner is asked as before."""
        main1, main2, fix = "c" * 40, "d" * 40, "9" * 40
        cases = {
            "empty": self.past_cap((HEAD, (self.LAST,), "t1")),
            "merge": self.past_cap((main1, (self.MB,), "t8"), (main2, (main1,), "t9"),
                                   (HEAD, (self.LAST, main2), "t9")),
            "empty after a returned fix": self.past_cap(
                (fix, (self.LAST,), "t2"), (HEAD, (fix,), "t2"),
                done=frozenset({"mg:1:%s:return-extra" % fix})),
            "unread": self.past_cap(),
            "no merge base": self.past_cap((HEAD, ("8" * 40,), "t2")),
        }
        for name, pr in cases.items():
            self.assertEqual(engine.budget(pr()), engine.ROUNDS_CAP, name)
            d = go(pr(*passed(*CHECKS)))
            self.assertEqual((d.action, d.exhausted), (Action.ESCALATE, True), name)

    def test_hom1203_a2_the_owners_rounds_come_first(self):
        """Below ROUNDS_CAP the owner's rounds file still decides: a fix commit gives no round."""
        pr = self.past_cap((HEAD, (self.LAST,), "t2"), extra_rounds=0)
        self.assertEqual(engine.budget(pr()), engine.MAX_ROUNDS)
        self.assertTrue(go(pr(*passed(*CHECKS))).exhausted)

    @old_base
    def test_first_fail_returns_second_asks_the_owner(self):
        d = go(facts(intake(), result(CI, State.FAIL)))
        self.assertEqual((d.action, d.rounds), (Action.RETURN_FOR_FIX, 1))
        d = go(facts(*self.failed_before(1), intake(), result(CI, State.FAIL)))
        self.assertEqual((d.action, d.rounds, d.burns_round, d.exhausted),
                         (Action.ESCALATE, 2, True, True))

    @old_base
    def test_a_returned_head_burns_a_round_whatever_failed(self):
        """HOM-865 (review B5 of #854): an older head that merge-guard returned for a fix counts,
        also when only its CI failed (no review marker of that head exists)."""
        old = "1" * 40
        f = facts(intake("B"), *passed(*CHECKS), result(CLAUDE, State.FAIL, sha="2" * 40),
                  done=frozenset(("mg:1:%s:return" % old, "mg:2:%s:return" % ("3" * 40))))
        self.assertEqual(engine.failed_shas(f), {old, "2" * 40})
        d = go(f)
        self.assertEqual((d.action, d.exhausted), (Action.ESCALATE, True))

    @old_base
    def test_the_head_that_used_up_the_rounds_counts_on_the_next_head(self):
        """HOM-865 (review B3 of b836e05): the FAIL that used up the budget escalates instead of
        returning, so its return key is written too; a new head after it stays with the owner."""
        old = "1" * 40
        last = go(facts(intake(sha=old), result(CI, State.FAIL, sha=old), sha=old,
                        done=frozenset({"mg:1:%s:return" % ("2" * 40)})))
        self.assertEqual((last.action, last.exhausted), (Action.ESCALATE, True))
        self.assertIn("mg:1:%s:burned" % old, last.keys)
        new = go(facts(intake(), result(CI), result(RC),
                       done=frozenset({"mg:1:%s:return" % ("2" * 40)}) | frozenset(last.keys)))
        self.assertTrue(new.exhausted, new)

    @old_base
    def test_the_exhausted_head_stays_with_the_owner_on_the_next_tick(self):
        """HOM-865 (review B5 of c9c5c3a): after the escalation its keys are done; the same failing
        head must stay an owner ask (WAIT_OWNER, exhausted), never turn into WAIT_PUSH."""
        before = frozenset({"mg:1:%s:return" % ("2" * 40)})
        f = facts(intake(), result(CI, State.FAIL), done=before)
        first = go(f)
        self.assertEqual((first.action, first.exhausted), (Action.ESCALATE, True))
        second = go(facts(intake(), result(CI, State.FAIL), done=before | frozenset(first.keys)))
        self.assertEqual((second.action, second.exhausted), (Action.WAIT_OWNER, True))
        normal = go(facts(intake(), result(CI, State.FAIL),
                          done=frozenset({"mg:1:%s:return" % HEAD})))
        self.assertEqual((normal.action, normal.exhausted), (Action.WAIT_PUSH, False))

    @old_base
    def test_a_missing_return_key_is_written_although_the_owner_was_asked(self):
        """HOM-865 (review B5 of bb96e83): the owner ask of this budget is recorded, but the head
        that failed has no return key yet: escalate again so the executor writes it."""
        asked = "mg:1:rounds:%d" % engine.MAX_ROUNDS
        older = "mg:1:%s:return" % ("2" * 40)
        d = go(facts(intake(), result(CI, State.FAIL), done=frozenset({asked, older})))
        self.assertEqual((d.action, d.exhausted), (Action.ESCALATE, True))
        self.assertIn("mg:1:%s:burned" % HEAD, d.keys)
        again = go(facts(intake(), result(CI, State.FAIL),
                         done=frozenset({asked, older}) | frozenset(d.keys)))
        self.assertEqual(again.action, Action.WAIT_OWNER)

    def test_a_new_head_failing_past_the_budget_keeps_its_return_key(self):
        """HOM-865 (review B5 of bb96e83, the reachable case): the budget is spent and its owner
        ask recorded; a new head's CI fails: escalate with its return key, then wait for the
        owner; the head after it counts it."""
        asked = "mg:1:rounds:%d" % engine.MAX_ROUNDS
        spent = self.failed_before(engine.MAX_ROUNDS)
        d = go(facts(*spent, intake(), result(CI, State.FAIL), done=frozenset({asked})))
        self.assertEqual((d.action, d.exhausted), (Action.ESCALATE, True))
        self.assertIn("mg:1:%s:burned" % HEAD, d.keys)
        done = frozenset({asked}) | frozenset(d.keys)
        again = go(facts(*spent, intake(), result(CI, State.FAIL), done=done))
        self.assertEqual((again.action, again.exhausted), (Action.WAIT_OWNER, True))
        later = facts(*spent, intake(sha="9" * 40), sha="9" * 40, done=done, extra_rounds=1)
        self.assertIn(HEAD, engine.failed_shas(later))
        self.assertTrue(go(later).exhausted)  # 3 burned, budget 3

    def test_an_escalation_never_writes_a_return_key(self):
        """HOM-865 (review B4 of ae6c8bf): the escalation keeps the head's round under its own key
        (`burned`), never the RETURN_FOR_FIX key, so a reverted engine still returns that head."""
        spent = self.failed_before(engine.MAX_ROUNDS - 1)
        d = go(facts(*spent, intake(), result(CI, State.FAIL)))
        self.assertEqual((d.action, d.exhausted), (Action.ESCALATE, True))
        self.assertFalse([k for k in d.keys if k.endswith(":return")], d.keys)
        later = facts(intake(sha="9" * 40), sha="9" * 40, done=frozenset(d.keys))
        self.assertIn(HEAD, engine.failed_shas(later))

    def test_a_return_under_a_grant_uses_its_own_key(self):
        """HOM-865 (review B4 of 863f1ef): past MAX_ROUNDS (an owner grant) a return is kept under
        `:return-extra`, which a reverted engine (old limit, no grants) does not read as done, so it
        still escalates that head; the new engine counts it like a return."""
        spent = self.failed_before(engine.MAX_ROUNDS)
        d = go(facts(*spent, intake(), result(CI, State.FAIL), extra_rounds=4))
        self.assertEqual((d.action, d.keys), (Action.RETURN_FOR_FIX, ("mg:1:%s:return-extra" % HEAD,)))
        again = go(facts(*spent, intake(), result(CI, State.FAIL), extra_rounds=4,
                         done=frozenset(d.keys)))
        self.assertEqual(again.action, Action.WAIT_PUSH)
        later = facts(intake(sha="9" * 40), sha="9" * 40, done=frozenset(d.keys))
        self.assertIn(HEAD, engine.failed_shas(later))
        first = go(facts(intake(), result(CI, State.FAIL)))
        self.assertEqual(first.keys, ("mg:1:%s:return" % HEAD,))  # within the limit: as before

    def test_a_returned_head_is_returned_once_whichever_key(self):
        """HOM-865: the return key of a head depends on the rounds; when an older FAIL lands after
        the return (or a grant changes), the head is not returned again under the other key."""
        spent = self.failed_before(engine.MAX_ROUNDS)
        within = go(facts(intake(), result(CI, State.FAIL)))
        self.assertEqual(within.keys, ("mg:1:%s:return" % HEAD,))
        later = go(facts(*spent, intake(), result(CI, State.FAIL), extra_rounds=4,
                         done=frozenset(within.keys)))
        self.assertEqual((later.action, later.burns_round), (Action.WAIT_PUSH, False))
        granted = go(facts(*spent, intake(), result(CI, State.FAIL), extra_rounds=4))
        self.assertEqual(granted.keys, ("mg:1:%s:return-extra" % HEAD,))
        back = go(facts(intake(), result(CI, State.FAIL), done=frozenset(granted.keys)))
        self.assertEqual((back.action, back.burns_round), (Action.WAIT_PUSH, False))

    def test_a_reopened_head_with_a_burned_key_is_not_returned_again(self):
        """HOM-865 (review B5 of 63076d3): a closed PR keeps its return as `:burned`; reopened on
        the same failing head, that counts as the completed return (WAIT_PUSH), not a new one."""
        d = go(facts(intake(), result(CI, State.FAIL), done=frozenset({"mg:1:%s:burned" % HEAD})))
        self.assertEqual((d.action, d.burns_round), (Action.WAIT_PUSH, False))

    @old_base
    def test_no_third_review_without_the_owner(self):
        f = facts(*self.failed_before(2), intake("B"), *passed(*CHECKS))
        d = go(f)
        self.assertEqual((d.action, d.stages), (Action.ESCALATE, REVIEWS))  # HOM-1078: both in every round
        again = go(Facts(1, HEAD, f.results, done=frozenset(d.keys)))
        self.assertEqual(again.action, Action.WAIT_OWNER)
        allowed = go(Facts(1, HEAD, f.results, done=frozenset(d.keys), extra_rounds=1))
        self.assertEqual((allowed.action, allowed.stages), (Action.START, REVIEWS))

    def test_first_unknown_is_retried_and_burns_nothing(self):
        for stage in (CI, RC):
            other = RC if stage == CI else CI
            d = go(facts(intake(), result(stage, State.UNKNOWN), *passed(other)))
            self.assertEqual((d.action, d.stages, d.burns_round, d.rounds),
                             (Action.RETRY, (stage,), False, 0))

    def test_retry_is_decided_once(self):
        f = facts(intake(), result(RC, State.UNKNOWN), *passed(CI))
        first = go(f)
        again = go(Facts(1, HEAD, f.results, done=frozenset(first.keys)))
        self.assertEqual(again.action, Action.WAIT)
        running = go(facts(*f.results, running=(RC,)))
        self.assertEqual(running.action, Action.WAIT)

    def test_second_unknown_in_a_row_escalates_once(self):
        f = facts(intake(), *passed(CI), result(RC, State.UNKNOWN, at=1), result(RC, State.UNKNOWN, at=2))
        first = go(f)
        self.assertEqual((first.action, first.stages, first.burns_round),
                         (Action.ESCALATE, (RC,), False))
        third = f.results + (result(RC, State.UNKNOWN, at=3),)
        for results in (f.results, third):
            again = go(Facts(1, HEAD, results, done=frozenset(first.keys)))
            self.assertEqual(again.action, Action.WAIT_OWNER)

    def test_pass_breaks_the_streak(self):
        d = go(facts(intake(), *passed(CI), result(RC, State.UNKNOWN, at=1), result(RC, at=2),
                     result(RC, State.UNKNOWN, at=3)))
        self.assertEqual(d.action, Action.RETRY)

    def test_the_streak_is_per_stage(self):
        d = go(facts(intake(), result(CI, State.UNKNOWN), result(RC, State.UNKNOWN)))
        self.assertEqual((d.action, d.stages), (Action.RETRY, CHECKS))

    def test_escalated_stage_does_not_stop_the_other(self):
        f = facts(intake(), result(CI, State.UNKNOWN, at=1), result(CI, State.UNKNOWN, at=2))
        first = go(f)
        d = go(Facts(1, HEAD, f.results, done=frozenset(first.keys)))
        self.assertEqual((d.action, d.stages), (Action.START, (RC,)))

    def test_exit_codes_are_four_states(self):
        self.assertEqual([engine.state_from_exit(c) for c in (0, 1, 7)],
                         [State.PASS, State.FAIL, State.LIMIT])
        for code in (None, 2, 3, 4, 5, 6, 8, 10, 11, 12, 69, 75, 124, 137, -9):
            self.assertEqual(engine.state_from_exit(code), State.UNKNOWN, code)
        # HOM-864: `za_main` comes only from the readers of stage 2 and the eval, never an exit
        self.assertEqual([s.value for s in State], ["PASS", "FAIL", "nieznane", "LIMIT", "za_main"])


class ReviewRunLimit(unittest.TestCase):
    """HOM-1188 A1: pr-review exit 5 is shown as „limit recenzji” and the SHA is not retried."""

    def setUp(self):
        _, state, _, self.detail = executor.review_outcome(5, "", "PR #1 already has 5 runs")
        self.stored = result(CLAUDE, state, detail=self.detail)
        self.facts = facts(intake(), *passed(*CHECKS), self.stored)
        self.decision = go(self.facts)
        self.row = shadow.pr_row("t", self.facts, self.decision, live=True)

    def test_escalates_at_once_then_waits_for_the_owner(self):
        d = self.decision
        self.assertEqual((d.action, d.stages, d.rounds, d.burns_round),
                         (Action.ESCALATE, (CLAUDE,), 0, False))
        waiting = go(replace(self.facts, done=frozenset(d.keys)))
        self.assertEqual((waiting.action, waiting.keys), (Action.WAIT_OWNER, d.keys))
        for x in (d, waiting):
            self.assertIn("limit recenzji", x.reason)
            self.assertNotIn("nieznane", x.reason)
        self.assertEqual(self.row["unknown"], {})

    def test_its_ask_has_its_own_key_and_an_older_ask_still_counts(self):
        # a reverted engine escalates under the generic key after its own retry: never taken here
        generic = "mg:1:%s:%s:escalate" % (HEAD, CLAUDE.value)
        self.assertNotIn(generic, self.decision.keys)
        d = go(replace(self.facts, done=frozenset({generic})))
        self.assertEqual((d.action, d.keys), (Action.WAIT_OWNER, (generic,)))

    def test_the_other_review_gets_no_new_run_on_this_sha(self):
        for other in ((), (result(CODEX, State.UNKNOWN),)):  # not started yet, or due a retry
            f = facts(intake("B"), *passed(*CHECKS), self.stored, *other)
            d = go(f)
            self.assertEqual((d.action, d.stages), (Action.ESCALATE, (CLAUDE,)), other)
            waiting = go(replace(f, done=frozenset(d.keys)))
            self.assertEqual((waiting.action, waiting.stages),
                             (Action.WAIT_OWNER, (CLAUDE,)), other)

    def test_a_companion_fail_does_not_hide_the_limit(self):
        f = facts(intake("B"), *passed(*CHECKS), self.stored, result(CODEX, State.FAIL))
        d = go(f)
        self.assertEqual(d.action, Action.ESCALATE)
        self.assertIn("limit recenzji", d.reason)
        self.assertEqual(go(replace(f, done=frozenset(d.keys))).action, Action.WAIT_OWNER)

    def test_the_escalation_next_to_a_fail_keeps_the_spent_round(self):
        # B3: the FAIL's round is burned by the escalation, so a newer head still counts it
        f = facts(intake("B"), *passed(*CHECKS), self.stored, result(CODEX, State.FAIL))
        d = go(f)
        self.assertEqual([k for k in d.keys if k.endswith(engine.ROUND_SUFFIXES)],
                         ["mg:1:%s%s" % (HEAD, engine.LIMIT_BURNED)])
        self.assertTrue(d.burns_round)
        newer = replace(f, sha="d" * 40,
                        results=tuple(replace(r, sha="d" * 40) if r.stage == Stage.INTAKE else r
                                      for r in f.results),
                        done=frozenset(d.keys))
        self.assertIn(HEAD, engine.failed_shas(newer))

    # the suffixes of a reverted engine (main before HOM-1188), a literal on purpose: it must not
    # move with the code under test
    OLD_ROUND_SUFFIXES = (":return", ":return-extra", ":burned")

    def matrix_cell(self, limited, cap, order):
        """(facts, done before the tick) of one cell: which reviewer hit the limit, how many
        rounds older heads burned, and when the companion's FAIL came against the limit question."""
        other = CODEX if limited == CLAUDE else CLAUDE
        stored = result(limited, State.UNKNOWN, detail=self.detail)
        older = {"below": (), "at": (OLD,), "past": (OLD, "c" * 40)}[cap]
        done = {"mg:1:%s:return" % sha for sha in older}
        base = facts(intake("B"), *passed(*CHECKS), stored, done=frozenset(done))
        fail = result(other, State.FAIL)
        if order == "limit asked first":
            done |= set(go(base).keys)
        elif order == "generic ask first":  # an engine before this one asked
            done.add("mg:1:%s:%s:escalate" % (HEAD, limited.value))
        elif order == "already returned":
            done.add("mg:1:%s:return" % HEAD)
        return facts(intake("B"), *passed(*CHECKS), stored, fail, done=frozenset(done)), done

    @old_base
    def test_every_order_of_the_limit_and_a_companion_fail(self):
        """B3, B4 and the forecast of B5 over the whole matrix (HOM-1188 round 3): the limit ask
        wins, the head's round is recorded exactly once whenever the ask is, a reverted engine still
        returns the FAIL below the cap, and the panel shows what the engine decides."""
        for limited, cap, order in itertools.product(
                (CLAUDE, CODEX), ("below", "at", "past"),
                ("fail first", "limit asked first", "generic ask first", "already returned")):
            f, done = self.matrix_cell(limited, cap, order)
            why = "%s %s %s" % (limited.value, cap, order)
            d = go(f)
            self.assertIn(d.action, (Action.ESCALATE, Action.WAIT_OWNER), why)
            self.assertIn("limit recenzji", d.reason, why)
            done2 = frozenset(done | set(d.keys))
            round_keys = [k for k in done2 if k.startswith("mg:1:%s:" % HEAD)
                          and k.endswith(engine.ROUND_SUFFIXES)]
            # one round key of the head; the used-up ask may add its `burned` to an older return
            self.assertEqual(len(round_keys) == 1, not d.exhausted or order != "already returned",
                             (why, sorted(done2)))
            self.assertEqual(d.burns_round, d.action == Action.ESCALATE and any(
                k.endswith(engine.ROUND_SUFFIXES) for k in d.keys), why)
            # the head's FAIL as the last round (or a round budget already spent) is the used-up ask
            self.assertEqual(d.exhausted, cap == "past" or (cap == "at" and order != "already returned"),
                             why)
            # B3: a newer head counts this head's round
            newer = replace(f, sha="d" * 40, done=done2, results=tuple(
                replace(r, sha="d" * 40) if r.stage == Stage.INTAKE else r for r in f.results))
            self.assertIn(HEAD, engine.failed_shas(newer), why)
            # the next tick adds nothing
            again = go(replace(f, done=done2))
            self.assertEqual((again.action, again.burns_round), (Action.WAIT_OWNER, False), why)
            self.assertTrue(set(again.keys) <= done2, why)
            if cap == "below":  # B4: a reverted engine reads none of the new keys as a done return
                self.assertFalse([k for k in done2 - done if k.endswith(self.OLD_ROUND_SUFFIXES)], why)
            if order == "fail first":
                self.assertEqual(self.forecast(limited, cap), d.action, why)

    def forecast(self, limited, cap):
        """The panel's forecast of the tick after both reviews started and `limited` hit the run
        limit while the other reviewer failed, as the engine action it stands for."""
        other = CODEX if limited == CLAUDE else CLAUDE
        done = frozenset() if cap == "below" else frozenset({"mg:1:%s:return" % OLD})
        before = facts(intake("B"), *passed(*CHECKS), done=done)
        started = go(before)
        self.assertEqual(started.stages, REVIEWS)
        row = shadow.pr_row("t", before, started, live=True)
        stored = [{"pr": 1, "sha": HEAD, "stage": limited.value, "at": NOW, "state": "nieznane",
                   "detail": self.detail},
                  {"pr": 1, "sha": HEAD, "stage": other.value, "at": NOW, "state": "FAIL",
                   "detail": ""}]
        with tempfile.TemporaryDirectory() as tmp:
            log = os.path.join(tmp, "log.jsonl")
            with open(executor.state_path(log), "w", encoding="utf-8") as fh:
                json.dump({"keys": {k: {"pr": 1, "outcome": "result", "ts": NOW}
                                    for k in started.keys}, "results": stored}, fh)
            keys, results = web.read_executor(log)
        tick = {"available": True, "at": "2026-12-07T10:00:00Z", "interval": 60}
        item, = web.upcoming([row], keys, tick, results)
        self.assertIn("limit recenzji", item["text"])
        return {"eskalacja": Action.ESCALATE, "poprawka": Action.RETURN_FOR_FIX}[item["kind"]]

    @old_base
    def test_used_up_rounds_still_say_it(self):
        older = result(CLAUDE, State.FAIL, sha="c" * 40), result(CLAUDE, State.FAIL, sha=OLD)
        f = facts(intake(), *passed(*CHECKS), self.stored, *older)
        d = go(f)
        waiting = go(replace(f, done=frozenset(d.keys)))
        self.assertEqual((d.action, waiting.action, d.exhausted),
                         (Action.ESCALATE, Action.WAIT_OWNER, True))
        for x in (d, waiting):
            self.assertIn("limit recenzji", x.reason)
            line = github_reporter.owner_line(shadow.pr_row("t", f, x, live=True))
            self.assertIn("limit recenzji", line)

    def test_the_retry_that_ends_on_the_limit_escalates_too(self):
        f = facts(intake(), *passed(*CHECKS), result(CLAUDE, State.UNKNOWN, at=NOW - 200),
                  self.stored)
        self.assertEqual(go(f).action, Action.ESCALATE)

    def test_checklist_says_it(self):
        shown = dict(github_reporter.stage_rows(self.row))["Recenzja Claude"]
        title = github_reporter.outcome(self.facts, self.decision, self.row).title
        for text in (shown, title, github_reporter.owner_line(self.row)):
            self.assertIn("limit recenzji", text.lower())
            self.assertNotIn("nieznane", text)

    def test_panel_forecast_says_it(self):
        before = facts(intake(), *passed(*CHECKS))
        started = go(before)
        row = shadow.pr_row("t", before, started, live=True)
        with tempfile.TemporaryDirectory() as tmp:
            log = os.path.join(tmp, "log.jsonl")
            with open(executor.state_path(log), "w", encoding="utf-8") as f:
                json.dump({"keys": {started.keys[0]: {"pr": 1, "outcome": "result", "ts": NOW}},
                           "results": [{"pr": 1, "sha": HEAD, "stage": CLAUDE.value, "at": NOW,
                                        "state": "nieznane", "detail": self.detail}]}, f)
            keys, results = web.read_executor(log)
        tick = {"available": True, "at": "2026-12-07T10:00:00Z", "interval": 60}
        item, = web.upcoming([row], keys, tick, results)
        self.assertEqual(item["kind"], "eskalacja")
        self.assertIn("limit recenzji", item["text"])


class Limit(unittest.TestCase):
    """HOM-816 A1, A2: a usage limit pauses what spends it, and only as long as it is real."""

    def limited(self, reset_at=NOW + 600, at=NOW - 60, pr=1, stage=CLAUDE, klasa="B"):
        other = CODEX if stage == CLAUDE else CLAUDE
        return facts(intake(klasa), *passed(*CHECKS, other),
                     result(stage, State.LIMIT, at=at, reset_at=reset_at), pr=pr)

    def at_review(self, klasa="A", pr=1, **kw):
        return facts(intake(klasa, **kw), *passed(*CHECKS), pr=pr)

    def queue(self):
        return [self.limited(),
                facts(pr=2),
                facts(intake(), result(CI, State.FAIL), pr=3),
                facts(intake(), result(RC, State.UNKNOWN), pr=4),
                facts(intake(), pr=5),
                self.at_review("B", pr=6),
                facts(intake("A"), *passed(*CHECKS, CLAUDE), pr=7),
                facts(intake("B"), pr=8, closed=True),
                facts(intake("C"), *passed(*CHECKS, CLAUDE), pr=9),
                self.at_review("A", pr=10),
                facts(intake("A", True), *passed(*CHECKS, CLAUDE), pr=11)]

    def test_only_the_claude_stages_wait(self):
        for tick in range(3):
            got = {d.pr: (d.action, d.stages) for d in engine.decide_queue(self.queue(),
                                                                           NOW + tick * 100)}
            self.assertEqual(got, {
                1: (Action.HOLD_LIMIT, (CLAUDE,)),
                2: (Action.START, (I,)),
                3: (Action.RETURN_FOR_FIX, (CI,)),
                4: (Action.RETRY, (RC,)),
                5: (Action.START, CHECKS),
                6: (Action.HOLD_LIMIT, REVIEWS),
                7: (Action.MERGE, (MERGE,)),
                8: (Action.DONE, ()),
                9: (Action.ASK_OWNER_MERGE, (MERGE,)),
                10: (Action.HOLD_LIMIT, (CLAUDE,)),
                11: (Action.HOLD_LIMIT, (EVAL,))}, tick)

    def test_a_hold_has_no_key_and_burns_nothing(self):
        for d in engine.decide_queue(self.queue(), NOW):
            if d.action == Action.HOLD_LIMIT:
                self.assertEqual((d.keys, d.burns_round, d.until), ((), False, NOW + 600), d)

    def test_a_retry_of_claude_waits_too(self):
        f = facts(intake("B"), *passed(*CHECKS, CODEX), result(CLAUDE, State.UNKNOWN))
        self.assertEqual((go(f).action, go(f, USED_UP).action), (Action.RETRY, Action.HOLD_LIMIT))

    @old_base
    def test_what_spends_no_tokens_is_not_held(self):
        two = facts(intake(), *passed(*CHECKS), result(CLAUDE, State.UNKNOWN, at=1),
                    result(CLAUDE, State.UNKNOWN, at=2))
        self.assertEqual(go(two, USED_UP).action, Action.ESCALATE)
        failed = facts(intake(), *passed(*CHECKS), result(CLAUDE, State.FAIL))
        self.assertEqual(go(failed, USED_UP).action, Action.RETURN_FOR_FIX)
        running = facts(intake(), *passed(*CHECKS), running=(CLAUDE,))
        self.assertEqual(go(running, USED_UP).action, Action.WAIT)
        spent = [result(CLAUDE, State.FAIL, sha=("%x" % (i + 1)) * 40, at=i) for i in range(5)]
        d = go(facts(*spent, intake(), *passed(*CHECKS)), USED_UP)
        self.assertEqual(d.action, Action.ESCALATE)  # the used up rounds go to the owner anyway

    def test_signal_alone_holds_until_its_reset(self):
        d = go(self.at_review(), USED_UP)
        self.assertEqual((d.action, d.until), (Action.HOLD_LIMIT, NOW + 600))
        self.assertEqual(go(self.at_review(), USED_UP, NOW + 601).action, Action.START)

    def test_a_new_reading_lifts_the_signals_pause_at_once(self):
        week = UsageSignal(True, NOW, NOW + 5 * 86400)
        self.assertEqual(go(self.at_review(), week).action, Action.HOLD_LIMIT)
        self.assertEqual(go(self.at_review(), UsageSignal(False, NOW + 1), NOW + 1).action,
                         Action.START)

    def test_after_the_reset_the_stage_starts_again(self):
        d = go(self.limited(), now=NOW + 601)
        self.assertEqual((d.action, d.stages, d.burns_round), (Action.START, (CLAUDE,), False))

    def test_resume_has_a_new_key(self):
        first = go(facts(intake("B"), *passed(*CHECKS, CODEX)))
        later = self.limited()
        d = go(Facts(1, HEAD, later.results, done=frozenset(first.keys)), now=NOW + 601)
        self.assertEqual(d.action, Action.START)

    def test_limit_is_not_unknown(self):
        f = facts(intake(), *passed(*CHECKS),
                  result(CLAUDE, State.UNKNOWN, at=1),
                  result(CLAUDE, State.LIMIT, at=2, reset_at=3))
        self.assertEqual(go(f).action, Action.START)
        f = facts(*f.results, result(CLAUDE, State.UNKNOWN, at=4))
        self.assertEqual(go(f).action, Action.ESCALATE)  # LIMIT does not reset the streak

    def test_a_newer_free_reading_beats_the_results_reset_time(self):
        far = self.limited(reset_at=NOW + 5 * 86400)  # the old account's weekly reset
        self.assertEqual(go(far).action, Action.HOLD_LIMIT)
        self.assertEqual(go(far, FREE).action, Action.START)

    def test_an_older_free_reading_does_not(self):
        for reset_at in (NOW + 600, None):
            d = go(self.limited(reset_at=reset_at), UsageSignal(False, NOW - 120))
            self.assertEqual(d.action, Action.HOLD_LIMIT, reset_at)

    def test_unknown_reset_ends_after_the_window_at_the_latest(self):
        f = self.limited(reset_at=None)
        end = NOW - 60 + engine.LIMIT_WINDOW
        self.assertEqual(go(f, now=end - 1).action, Action.HOLD_LIMIT)
        self.assertEqual(go(f, now=end + 1).action, Action.START)

    def test_a_used_up_reading_gives_the_reset(self):
        d = go(self.limited(reset_at=NOW + 5 * 86400), UsageSignal(True, NOW, NOW + 300))
        self.assertEqual(d.until, NOW + 300)

    def in_a_row(self, count):
        return facts(intake(), *passed(*CHECKS),
                     *[result(CLAUDE, State.LIMIT, at=NOW - 100 * (count - i)) for i in range(count)])

    def test_free_readings_resume_a_bounded_number_of_times(self):
        for count in range(1, engine.FREE_RESUMES + 1):
            self.assertEqual(go(self.in_a_row(count), FREE).action, Action.START, count)
        more = self.in_a_row(engine.FREE_RESUMES + 1)
        self.assertEqual(go(more, FREE).action, Action.HOLD_LIMIT)
        end = NOW - 100 + engine.LIMIT_WINDOW
        self.assertEqual(go(more, UsageSignal(False, end), end + 1).action, Action.START)

    def test_another_result_breaks_the_limit_row(self):
        f = self.in_a_row(engine.FREE_RESUMES)
        f = facts(*f.results, result(CLAUDE, State.UNKNOWN, at=NOW - 50),
                  result(CLAUDE, State.LIMIT, at=NOW - 10))
        self.assertEqual(go(f, FREE).action, Action.START)

    def test_both_reviewers_paused(self):
        f = facts(intake("B"), *passed(*CHECKS),
                  result(CODEX, State.LIMIT, at=NOW - 60, reset_at=NOW + 100))
        d = go(f, USED_UP)
        # one Claude pause: it lasts until the later of the reading's and the result's reset
        self.assertEqual((d.action, d.stages, d.until), (Action.HOLD_LIMIT, REVIEWS, NOW + 600))

    def test_a_stage_that_reports_limit_waits_alone(self):
        for stage in (CI, RC, MERGE):
            earlier = {CI: [], RC: [], MERGE: [*CHECKS, CLAUDE, CODEX]}[stage]
            f = facts(intake("B"), *passed(*earlier),
                      result(stage, State.LIMIT, at=NOW - 60, reset_at=NOW + 600))
            d = go(f, FREE)
            if stage in CHECKS:
                self.assertEqual((d.action, d.stages),
                                 (Action.START, tuple(s for s in CHECKS if s != stage)), stage)
            else:
                self.assertEqual((d.action, d.stages), (Action.HOLD_LIMIT, (stage,)), stage)
            self.assertEqual(engine.limit_hold([f], None, NOW), None, stage)

    # HOM-1341 A1: review B runs on Claude (HOM-1334), so it shares the Claude pause
    def test_hom1341_a1_a_used_up_reading_holds_review_b(self):
        d = go(self.at_review("B"), USED_UP)
        self.assertEqual((d.action, d.stages, d.until), (Action.HOLD_LIMIT, REVIEWS, NOW + 600))

    def test_hom1341_a1_a_newer_free_reading_resumes_review_b(self):
        far = self.limited(stage=CODEX, reset_at=NOW + 5 * 86400)
        self.assertEqual(go(far).action, Action.HOLD_LIMIT)
        self.assertEqual((go(far, FREE).action, go(far, FREE).stages), (Action.START, (CODEX,)))

    def test_hom1341_a1_a_review_b_limit_pauses_every_claude_stage(self):
        queue = [self.limited(stage=CODEX), self.at_review("A", pr=2),
                 facts(intake("A", True), *passed(*CHECKS, CLAUDE), pr=3)]
        got = [(d.action, d.stages) for d in engine.decide_queue(queue, NOW)]
        self.assertEqual(got, [(Action.HOLD_LIMIT, (CODEX,)), (Action.HOLD_LIMIT, (CLAUDE,)),
                               (Action.HOLD_LIMIT, (EVAL,))])

    def test_done_and_skip_stay(self):
        decisions = engine.decide_queue([self.limited(), facts(pr=2, renovate=True),
                                         facts(pr=3, closed=True)], NOW)
        self.assertEqual([d.action for d in decisions],
                         [Action.HOLD_LIMIT, Action.START, Action.DONE])  # HOM-1185: no SKIP


class ReviewNotInRegistry(unittest.TestCase):
    """HOM-2125: a review PASS whose run automerge cannot see (a hand run in CT 104) makes
    merge-guard start its own review of the head, once; then automerge decides."""

    def head(self, klasa="B", *more, **kw):
        stages = (*CHECKS, CLAUDE, CODEX) if klasa == "B" else (*CHECKS, CLAUDE)
        return facts(intake(klasa), *passed(*stages), *more, **kw)

    def test_a1_merge_guard_starts_its_own_review(self):
        for klasa in ("A", "B"):
            d = go(self.head(klasa, review_unseen=True))
            self.assertEqual((d.action, d.stages), (Action.START, (CLAUDE,)), klasa)
            self.assertEqual(go(self.head(klasa)).action, Action.MERGE, klasa)

    def test_a1_only_once_per_head(self):
        first = go(self.head(review_unseen=True))
        d = go(self.head(review_unseen=True, done=frozenset(first.keys)))
        self.assertEqual(d.action, Action.MERGE)  # automerge refuses then, with its reason (A3)

    def test_a1_own_review_running_is_waited_for(self):
        first = go(self.head(review_unseen=True))
        d = go(self.head(review_unseen=True, done=frozenset(first.keys), running=(CLAUDE,)))
        self.assertNotEqual(d.action, Action.MERGE)

    def test_a1_docs_only_needs_no_review(self):
        f = facts(result(I, klasa="A", needs_eval=False, docs_only=True), *passed(*CHECKS, CLAUDE),
                  review_unseen=True)
        self.assertEqual(go(f).action, Action.MERGE)  # automerge reads no review there

    def test_a2_a_fail_is_never_dropped(self):
        f = facts(intake("B"), *passed(*CHECKS, CODEX), result(CLAUDE, State.FAIL), review_unseen=True)
        self.assertEqual((go(f).action, go(f).stages), (Action.RETURN_FOR_FIX, (CLAUDE,)))

    def test_class_c_is_unchanged(self):
        d = go(self.head("C", review_unseen=True))
        self.assertEqual(d.action, Action.ASK_OWNER_MERGE)

    def refused(self, klasa="B"):
        why = "automerge odmówił: no pr-review run in the Orca registry for PR #1 at aaaaaaa"
        tries = [result(MERGE, State.UNKNOWN, at=NOW - 90 + i, detail=why) for i in range(2)]
        return self.head(klasa, *tries)

    def test_a3_the_escalation_names_the_refusal(self):
        f = self.refused()
        d = go(f)
        self.assertEqual((d.action, d.stages), (Action.ESCALATE, (MERGE,)))
        self.assertIn("no pr-review run in the Orca registry", d.reason)
        line = github_reporter.owner_line(shadow.pr_row("t", f, d, live=True))
        self.assertIn("no pr-review run in the Orca registry", line)
        self.assertNotIn("gotowy do scalenia", line)

    def test_a3_class_c_keeps_the_ready_line(self):
        f = self.head("C")
        line = github_reporter.owner_line(shadow.pr_row("t", f, go(f), live=True))
        self.assertIn("gotowy do scalenia przez właściciela", line)


if __name__ == "__main__":
    unittest.main()
