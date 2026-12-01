#!/usr/bin/env python3
"""Tests of the merge-guard decision engine (HOM-811): every transition of the table.

python3 scripts/agent/test_merge_guard.py
"""
import itertools
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
from merge_guard import engine  # noqa: E402
from merge_guard.model import (REVIEWS, Action, Facts, Result, Stage, State, Status,  # noqa: E402
                               UsageSignal)

HEAD, OLD = "a" * 40, "b" * 40
NOW = 1_000_000.0
I, CI, RC = Stage.INTAKE, Stage.CI, Stage.CHECKS
CLAUDE, CODEX, EVAL, MERGE, DEPLOY = (Stage.REVIEW_CLAUDE, Stage.REVIEW_CODEX, Stage.EVAL,
                                      Stage.MERGE, Stage.DEPLOY)
CHECKS = (CI, RC)
PRE_MERGE = (CI, RC, CLAUDE, CODEX, EVAL)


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
    """A fake executor: carries out each decision with a PASS; the owner merges class C.
    Returns [(action, stages)]."""
    results, done, merged, seen = [], set(), False, []
    for step in range(limit):
        d = go(Facts(1, HEAD, tuple(results), frozenset(), frozenset(done), merged=merged,
                     closed=merged))
        seen.append((d.action, d.stages))
        done.update(d.keys)
        if d.action == Action.DONE:
            return seen
        if d.action in (Action.START, Action.RETRY, Action.DEPLOY):
            results += [intake(klasa, needs_eval) if s == I else result(s, at=NOW - 50 + step)
                        for s in d.stages]
        elif d.action == Action.MERGE:
            merged = True
        elif d.action == Action.WAIT_OWNER:
            merged = True  # the owner clicked merge
    raise AssertionError("no end: %s" % seen)


class ClassPaths(unittest.TestCase):
    """A1: where each class ends."""

    COMMON = [(Action.START, (I,)), (Action.START, CHECKS), (Action.START, REVIEWS)]

    def test_class_a_merges_and_is_done(self):
        self.assertEqual(drive("A"), self.COMMON + [(Action.MERGE, (MERGE,)), (Action.DONE, ())])

    def test_class_b_merges_then_triggers_the_deploy_worker(self):
        self.assertEqual(drive("B"), self.COMMON + [
            (Action.MERGE, (MERGE,)), (Action.DEPLOY, (DEPLOY,)), (Action.DONE, ())])

    def test_class_c_asks_the_owner_once_and_never_merges_or_deploys(self):
        self.assertEqual(drive("C"), self.COMMON + [
            (Action.ASK_OWNER_MERGE, (MERGE,)), (Action.WAIT_OWNER, (MERGE,)), (Action.DONE, ())])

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

    def test_deploy_triggered_once(self):
        base = dict(merged=True, closed=True)
        first = go(facts(intake("B"), **base))
        again = go(facts(intake("B"), done=frozenset(first.keys), **base))
        self.assertEqual((first.action, again.action), (Action.DEPLOY, Action.WAIT))

    def test_failed_deploy_goes_to_the_owner_not_back_to_the_pr(self):
        f = facts(intake("B"), result(DEPLOY, State.FAIL), merged=True, closed=True)
        d = go(f)
        self.assertEqual((d.action, d.burns_round, d.rounds), (Action.ESCALATE, False, 0))
        again = go(Facts(1, HEAD, f.results, done=frozenset(d.keys), merged=True, closed=True))
        self.assertEqual(again.action, Action.WAIT_OWNER)

    def test_unknown_deploy_is_retried_once(self):
        f = facts(intake("B"), result(DEPLOY, State.UNKNOWN), merged=True, closed=True)
        self.assertEqual(go(f).action, Action.RETRY)

    def test_intake_without_a_class_is_unknown(self):
        for bad in (result(I), result(I, klasa="D", needs_eval=False), result(I, klasa="A")):
            d = go(facts(bad, *passed(*CHECKS)))
            self.assertEqual((d.action, d.stages), (Action.RETRY, (I,)), bad)

    def test_skip_and_done(self):
        self.assertEqual(go(facts(renovate=True)).action, Action.SKIP)
        self.assertEqual(go(facts(draft=True)).action, Action.SKIP)
        self.assertEqual(go(facts(closed=True)).action, Action.DONE)


class Order(unittest.TestCase):
    """A2: CI and run_checks in parallel, then both reviewers, then the eval."""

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
        d = go(facts(intake(), *passed(*CHECKS)))
        self.assertEqual((d.action, d.stages), (Action.START, REVIEWS))

    def test_eval_only_after_both_reviewers(self):
        base = [intake(needs_eval=True)] + passed(*CHECKS, CLAUDE)
        d = go(facts(*base))
        self.assertEqual((d.action, d.stages), (Action.START, (CODEX,)))
        d = go(facts(*base, running=(CODEX,)))
        self.assertEqual((d.action, d.stages), (Action.WAIT, (CODEX,)))
        d = go(facts(*base, *passed(CODEX)))
        self.assertEqual((d.action, d.stages), (Action.START, (EVAL,)))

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


def build(status, stage):
    """(results, running) that give `stage` the status."""
    old = dict(at=NOW - 90_000, reset_at=NOW - 80_000)
    return {
        Status.NOT_STARTED: ([], []),
        Status.RUNNING: ([], [stage]),
        Status.PASSED: ([result(stage)], []),
        Status.FAILED: ([result(stage, State.FAIL)], []),
        Status.UNKNOWN_ONCE: ([result(stage, State.UNKNOWN)], []),
        Status.UNKNOWN_AGAIN: ([result(stage, State.UNKNOWN, at=NOW - 200),
                                result(stage, State.UNKNOWN)], []),
        Status.LIMITED: ([result(stage, State.LIMIT, **old)], []),
    }[status]


class EveryCombination(unittest.TestCase):
    """All statuses of all pre-merge stages, all classes: the order rules always hold."""

    def test_invariants(self):
        starts = (Action.START, Action.RETRY)
        count = 0
        for klasa in "ABC":
            for combo in itertools.product(Status, repeat=len(PRE_MERGE)):
                got = dict(zip(PRE_MERGE, combo))
                results, running = [intake(klasa, True)], []
                for stage, status in got.items():
                    more, run = build(status, stage)
                    results += more
                    running += run
                d = go(facts(*results, running=running))
                count += 1
                checks_ok = got[CI] == got[RC] == Status.PASSED
                reviews_ok = got[CLAUDE] == got[CODEX] == Status.PASSED
                why = "%s %s -> %s %s" % (klasa, [c.value for c in combo], d.action, d.stages)
                if d.action in starts and set(d.stages) & set(REVIEWS):
                    self.assertTrue(checks_ok and got[EVAL] != Status.RUNNING, why)
                    self.assertLessEqual(set(d.stages), set(REVIEWS), why)
                if d.action in starts and EVAL in d.stages:
                    self.assertTrue(checks_ok and reviews_ok, why)
                    self.assertEqual(d.stages, (EVAL,), why)
                if d.action in (Action.MERGE, Action.ASK_OWNER_MERGE):
                    self.assertTrue(checks_ok and reviews_ok and got[EVAL] == Status.PASSED, why)
                    self.assertEqual(d.action == Action.MERGE, klasa != "C", why)
                self.assertNotIn(d.action, (Action.DEPLOY, Action.DONE, Action.HOLD_LIMIT), why)
                self.assertEqual(d.burns_round, d.action == Action.RETURN_FOR_FIX, why)
                if d.action == Action.RETRY:
                    self.assertTrue(all(got[s] == Status.UNKNOWN_ONCE for s in d.stages), why)
        self.assertEqual(count, 3 * len(Status) ** len(PRE_MERGE))

    def test_build_gives_the_status(self):
        for status in Status:
            results, running = build(status, CI)
            self.assertEqual(engine.stage_status(facts(*results, running=running), CI), status)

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
        new = go(facts(intake(), result(CI, State.FAIL), done=frozenset(old.keys)))
        self.assertEqual(new.action, Action.RETURN_FOR_FIX)

    def test_burned_rounds_survive_the_new_sha(self):
        d = go(facts(result(CLAUDE, State.FAIL, sha=OLD), intake()))
        self.assertEqual((d.action, d.rounds), (Action.START, 1))


class FailAndUnknown(unittest.TestCase):
    """A4: FAIL burns a round; `nieznane` is retried once, then the owner."""

    def test_fail_of_any_stage_returns_the_pr(self):
        before = {CI: [], RC: [], CLAUDE: list(CHECKS), CODEX: list(CHECKS),
                  EVAL: [*CHECKS, *REVIEWS], MERGE: [*CHECKS, *REVIEWS, EVAL]}
        for stage, earlier in before.items():
            d = go(facts(intake(needs_eval=True), *passed(*earlier), result(stage, State.FAIL)))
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

    def test_fourth_fail_returns_fifth_asks_the_owner(self):
        d = go(facts(*self.failed_before(3), intake(), result(CI, State.FAIL)))
        self.assertEqual((d.action, d.rounds), (Action.RETURN_FOR_FIX, 4))
        d = go(facts(*self.failed_before(4), intake(), result(CI, State.FAIL)))
        self.assertEqual((d.action, d.rounds, d.burns_round), (Action.ESCALATE, 5, True))

    def test_no_sixth_review_without_the_owner(self):
        f = facts(*self.failed_before(5), intake(), *passed(*CHECKS))
        d = go(f)
        self.assertEqual((d.action, d.stages), (Action.ESCALATE, REVIEWS))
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
        self.assertEqual([s.value for s in State], ["PASS", "FAIL", "nieznane", "LIMIT"])


class Limit(unittest.TestCase):
    """A5: LIMIT holds the whole queue until the reset; no retry, no escalation."""

    def limited(self, reset_at=NOW + 600, at=NOW - 60, pr=1):
        return facts(intake(), *passed(*CHECKS, CODEX),
                     result(CLAUDE, State.LIMIT, at=at, reset_at=reset_at), pr=pr)

    def test_holds_every_pr_for_three_ticks(self):
        queue = [self.limited(), facts(pr=2), facts(intake(), result(CI, State.FAIL), pr=3),
                 facts(intake(), result(RC, State.UNKNOWN), pr=4)]
        for tick in range(3):
            decisions = engine.decide_queue(queue, NOW + tick * 100)
            self.assertEqual([d.action for d in decisions], [Action.HOLD_LIMIT] * 4)
            self.assertEqual({d.until for d in decisions}, {NOW + 600})
            self.assertFalse(any(d.burns_round or d.keys or d.stages for d in decisions))

    def test_after_the_reset_the_stage_starts_again(self):
        d = go(self.limited(), now=NOW + 601)
        self.assertEqual((d.action, d.stages, d.burns_round), (Action.START, (CLAUDE,), False))

    def test_resume_has_a_new_key(self):
        first = go(facts(intake(), *passed(*CHECKS, CODEX)))
        later = self.limited()
        d = go(Facts(1, HEAD, later.results, done=frozenset(first.keys)), now=NOW + 601)
        self.assertEqual(d.action, Action.START)

    def test_limit_is_not_unknown(self):
        f = facts(intake(), *passed(*CHECKS, CODEX),
                  result(CLAUDE, State.UNKNOWN, at=1),
                  result(CLAUDE, State.LIMIT, at=2, reset_at=3))
        self.assertEqual(go(f).action, Action.START)
        f = facts(*f.results, result(CLAUDE, State.UNKNOWN, at=4))
        self.assertEqual(go(f).action, Action.ESCALATE)  # LIMIT does not reset the streak

    def test_signal_alone_holds_the_queue(self):
        signal = UsageSignal(True, NOW, NOW + 900)
        d = go(facts(intake()), signal)
        self.assertEqual((d.action, d.until), (Action.HOLD_LIMIT, NOW + 900))
        self.assertEqual(go(facts(intake()), signal, NOW + 901).action, Action.START)

    def test_unknown_reset_ends_with_a_newer_free_signal(self):
        f = self.limited(reset_at=None)
        self.assertEqual(go(f).action, Action.HOLD_LIMIT)
        self.assertEqual(go(f, UsageSignal(False, NOW - 120)).action, Action.HOLD_LIMIT)
        self.assertEqual(go(f, UsageSignal(False, NOW)).action, Action.START)

    def test_unknown_reset_ends_after_the_window_at_the_latest(self):
        f = self.limited(reset_at=None)
        end = NOW - 60 + engine.LIMIT_WINDOW
        self.assertEqual(go(f, now=end - 1).action, Action.HOLD_LIMIT)
        self.assertEqual(go(f, now=end + 1).action, Action.START)

    def test_unknown_reset_follows_the_signals_reset(self):
        d = go(self.limited(reset_at=None), UsageSignal(True, NOW, NOW + 300))
        self.assertEqual(d.until, NOW + 300)

    def test_second_limit_in_a_row_ignores_a_free_signal(self):
        f = facts(intake(), *passed(*CHECKS, CODEX), result(CLAUDE, State.LIMIT, at=NOW - 900),
                  result(CLAUDE, State.LIMIT, at=NOW - 60))
        self.assertEqual(go(f, UsageSignal(False, NOW)).action, Action.HOLD_LIMIT)

    def test_done_and_skip_stay(self):
        decisions = engine.decide_queue([self.limited(), facts(pr=2, renovate=True),
                                         facts(pr=3, closed=True)], NOW)
        self.assertEqual([d.action for d in decisions],
                         [Action.HOLD_LIMIT, Action.SKIP, Action.DONE])


if __name__ == "__main__":
    unittest.main()
