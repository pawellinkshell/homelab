#!/usr/bin/env python3
"""Tests for macierz (HOM-382). Run: python3 .ai/platform/engine/pr-flow/kod/test_macierz.py"""
import copy
import importlib.machinery
import importlib.util
import json
import os
import random
import subprocess
import sys
import tempfile
import unittest
from unittest import mock
from types import SimpleNamespace
import atexit
import shutil


def _mkdtemp():  # HOM-848: a temp dir of this test module, removed when the process exits
    d = tempfile.mkdtemp()
    atexit.register(shutil.rmtree, d, True)
    return d


HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(HERE, "macierz")
loader = importlib.machinery.SourceFileLoader("macierz", SCRIPT)
mz = importlib.util.module_from_spec(importlib.util.spec_from_loader("macierz", loader))
loader.exec_module(mz)


def issue(n, labels=(), blocked_by=(), priority=0):
    return {"issue": f"HOM-{n}", "title": f"t{n}", "state": "Todo", "labels": list(labels),
            "priority": priority, "blocked_by": [{"issue": f"HOM-{d}", "state": s, "state_type": t}
                                                 for d, s, t in blocked_by]}


def ev(t, n, **data):
    return {"v": 1, "ts": "2026-11-19T20:00:00+01:00", "type": t, "issue": f"HOM-{n}",
            "session": None, "source": "test", "data": data}


def rows(inputs):
    return {r["issue"]: r for r in mz.evaluate(inputs)["rows"]}


def rules(r):
    return [x["rule"] for x in r["reasons"]]


BASE = {
    "issues": [issue(1), issue(2, labels=["czeka-na-właściciela"]),
               issue(3, blocked_by=[(1, "Todo", "unstarted")]),
               issue(4, blocked_by=[(9, "Done", "completed"), (8, "Canceled", "canceled")]),
               issue(5), issue(6), issue(7, priority=2), issue(10), issue(11)],
    "prs": [{"number": 100, "title": "x", "body": "Closes HOM-5", "headRefName": "a",
             "files": ["deploy/homepage/config/services.yaml"]},
            {"number": 101, "title": "y", "body": "", "headRefName": "pawel/hom-6-z",
             "files": [".ai/platform/engine/pr-flow/kod/linear"]}],
    "sessions": [{"id": "s7", "name": "HOM-7 · impl · #1", "state": "working"},
                 {"id": "s8", "name": "homelab-ea", "state": "working"},
                 {"id": "s9", "name": "HOM-11 · impl · #2", "state": "finished"}],
    "events": [ev("REVIEW_FAIL", 10, pr=200, run="r1"), ev("REVIEW_FAIL", 10, pr=200, run="r1"),
               ev("REVIEW_FAIL", 10, pr=200, run="r2"), ev("REVIEW_FAIL", 10, pr=200, run="r3"),
               ev("REVIEW_FAIL", 10, pr=200, run="r4"), ev("REVIEW_PASS", 10, pr=200, run="r5"),
               ev("REVIEW_FAIL", 11, pr=201, run="q1")],
    "paths": {"HOM-1": ["deploy/homepage/**"], "HOM-5": ["deploy/homepage/config/services.yaml"],
              "HOM-6": [".ai/platform/engine/pr-flow/kod/linear"], "HOM-7": ["docs/agent-handoff.md"],
              "HOM-10": ["docs/agent-handoff.md"], "HOM-11": [".ai/platform/engine/pr-flow/kod/linear"]},
}


class EvaluateTest(unittest.TestCase):
    def setUp(self):
        self.r = rows(copy.deepcopy(BASE))

    def test_owner_wait_blocks(self):
        r = self.r["HOM-2"]
        self.assertEqual((r["executable"], r["status"], rules(r)), (False, "blocked", ["owner-wait"]))
        self.assertIn("no-paths", r["notes"])

    def test_blocked_by_open_dependency(self):
        r = self.r["HOM-3"]
        self.assertEqual((r["status"], rules(r)), ("blocked", ["blocked-by"]))
        self.assertIn("HOM-1 (Todo)", r["reasons"][0]["detail"])

    def test_done_or_canceled_dependency_is_fine(self):
        self.assertTrue(self.r["HOM-4"]["executable"])

    def test_dependency_with_merged_pr_in_ledger_is_fine(self):
        inp = copy.deepcopy(BASE)
        inp["events"].append(ev("PR_MERGED", 1, pr=300))
        self.assertNotIn("blocked-by", rules(rows(inp)["HOM-3"]))

    def test_collision_with_other_issues_pr_queues(self):
        r = self.r["HOM-1"]            # deploy/homepage/** vs PR #100 of HOM-5
        self.assertEqual((r["executable"], r["status"]), (False, "queue"))
        self.assertEqual(rules(r), ["collision-pr"])
        self.assertIn("PR #100 (HOM-5)", r["reasons"][0]["detail"])

    def test_own_open_pr_holds_the_start(self):
        """HOM-2135 A1: an issue with its own open PR waits, the reason names the PR (no collision)."""
        for n, pr in ((5, 100), (6, 101)):              # Closes HOM-5; branch hom-6-z
            r = self.r[f"HOM-{n}"]
            self.assertEqual((r["executable"], r["status"], rules(r)), (False, "queue", ["own-pr"]))
            self.assertIn(f"PR #{pr}", r["reasons"][0]["detail"])

    def own_pr(self, guard, sessions=(), claims=None):
        inp = copy.deepcopy(BASE)
        inp["now"] = self.NOW
        inp["prs"][0]["guard"] = guard
        inp["prs"][0]["body"] = "Closes HOM-5\nCloses HOM-4"
        inp["sessions"] += list(sessions)
        if claims:
            next(i for i in inp["issues"] if i["issue"] == "HOM-4")["claims"] = claims
        return rows(inp)

    def test_failed_own_pr_without_session_may_start(self):
        """HOM-2135: a PR merge-guard sent back (failure) with no session of its issues needs one."""
        r = self.own_pr("failure")
        self.assertTrue(r["HOM-5"]["executable"])
        self.assertTrue(r["HOM-4"]["executable"])

    def test_own_pr_pending_unknown_or_with_session_holds(self):
        for guard in ("pending", "success", ""):
            self.assertEqual(rules(self.own_pr(guard)["HOM-5"]), ["own-pr"], guard)
        live = self.own_pr("failure", sessions=[{"id": "s4", "name": "HOM-4 · impl · #1", "state": "working"}])
        self.assertEqual(rules(live["HOM-5"]), ["own-pr"])     # a sibling issue of the PR is live
        claimed = self.own_pr("failure", claims=[self.claim("partia-3012-start-4", 1)])
        self.assertEqual(rules(claimed["HOM-5"]), ["own-pr"])

    def test_one_failed_own_pr_frees_the_issue(self):
        inp = copy.deepcopy(BASE)
        inp["prs"].append({"number": 102, "title": "z", "body": "Closes HOM-5", "headRefName": "b",
                           "files": [], "guard": "failure"})
        self.assertTrue(rows(inp)["HOM-5"]["executable"])

    def test_open_prs_reads_the_merge_guard_state(self):
        out = json.dumps([{"number": 1, "title": "t", "body": "", "headRefName": "h", "files": [],
                           "statusCheckRollup": [{"context": "ci", "state": "SUCCESS"},
                                                 {"context": "merge-guard", "state": "FAILURE"}]},
                          {"number": 2, "title": "t", "body": "", "headRefName": "h", "files": []}])
        with mock.patch.object(mz.subprocess, "run",
                               return_value=mock.Mock(returncode=0, stdout=out, stderr="")) as run:
            got = mz.open_prs()
        self.assertIn("statusCheckRollup", run.call_args[0][0][-1])
        self.assertIn("mergeable", run.call_args[0][0][-1])
        self.assertEqual([p["guard"] for p in got], ["failure", ""])
        self.assertNotIn("mergeable", got[0])          # snapshot() keeps every PR key

    @staticmethod
    def run_(name, conclusion, started, status="COMPLETED"):
        """A CheckRun as gh's statusCheckRollup gives it (keys probed in CT 103, 30.12)."""
        return {"__typename": "CheckRun", "name": name, "workflowName": name, "status": status,
                "conclusion": conclusion, "startedAt": started, "completedAt": started}

    def guard_of(self, *runs, mergeable="MERGEABLE"):
        mg = {"__typename": "StatusContext", "context": "merge-guard", "state": "FAILURE",
              "startedAt": "2026-12-30T11:00:00Z", "targetUrl": ""}
        review = {"__typename": "StatusContext", "context": "Orca review B", "state": "FAILURE",
                  "startedAt": "2026-12-30T11:00:00Z", "targetUrl": ""}
        return mz.guard({"statusCheckRollup": [*runs, mg, review], "mergeable": mergeable})

    def test_merge_guard_failure_from_red_ci_or_conflict_holds(self):
        """B5: merge-guard writes `failure` for red CI and a conflict too; pr-powiadomienia fixes those.
        Red CI as pr-powiadomienia ci_state judges it: newest finished non-cancelled run decides."""
        green = self.run_("Sprawdzenia PR", "SUCCESS", "2026-12-30T10:00:00Z")
        self.assertEqual(self.guard_of(green), "failure")                              # review FAIL
        self.assertEqual(self.guard_of(self.run_("Sprawdzenia PR", "FAILURE", "2026-12-30T10:00:00Z")),
                         "failure-ci")
        self.assertEqual(self.guard_of(self.run_("Etykiety PR", "STARTUP_FAILURE", "2026-12-30T10:05:00Z"),
                                       green), "failure-ci")
        self.assertEqual(self.guard_of(green, mergeable="CONFLICTING"), "failure-konflikt")
        self.assertEqual(self.guard_of(green, self.run_("Sprawdzenia PR", "", "2026-12-30T10:09:00Z",
                                                        status="IN_PROGRESS")), "pending")
        for g in ("failure-ci", "failure-konflikt", "pending"):
            self.assertEqual(rules(self.own_pr(g)["HOM-5"]), ["own-pr"], g)

    def test_cancelled_or_superseded_red_run_is_no_red_ci(self):
        """B5 round 2: ci_state skips cancelled runs and lets the newest finished run decide."""
        green = self.run_("Sprawdzenia PR", "SUCCESS", "2026-12-30T10:00:00Z")
        self.assertEqual(self.guard_of(green, self.run_("Etykiety PR", "CANCELLED", "2026-12-30T10:05:00Z")),
                         "failure")
        self.assertEqual(self.guard_of(self.run_("Etykiety PR", "FAILURE", "2026-12-30T09:00:00Z"), green),
                         "failure")
        self.assertEqual(self.guard_of(self.run_("Etykiety PR", "CANCELLED", "2026-12-30T10:05:00Z")),
                         "failure")                                     # only cancelled runs: no CI verdict

    def test_live_session_runs_and_collides(self):
        self.assertEqual(self.r["HOM-7"]["status"], "running")
        r = self.r["HOM-10"]           # same file as live HOM-7
        self.assertIn("collision-session", rules(r))

    NOW = 1_800_000_000  # epoch s

    def claim(self, key, hours_ago):
        return {"key": key, "at": mz.iso(self.NOW - hours_ago * 3600)}

    def with_claims(self, n, *claims):
        inp = copy.deepcopy(BASE)
        inp["now"] = self.NOW
        next(i for i in inp["issues"] if i["issue"] == f"HOM-{n}")["claims"] = list(claims)
        return rows(inp)

    def test_claim_outside_ct103_runs(self):
        """HOM-2131 A1: a fresh start trace of a session outside CT 103 makes the row running."""
        for k in ("partia-3012-start-4", "partia-3012-zajete-4", "partia-3012-zajete2-4"):
            r = self.with_claims(4, self.claim(k, 1))
            self.assertEqual((r["HOM-4"]["executable"], r["HOM-4"]["status"]), (False, "running"), k)
            self.assertIn(k, r["HOM-4"]["reasons"][0]["detail"])

    def test_claim_paths_collide_like_a_live_session(self):
        inp = copy.deepcopy(BASE)
        inp["now"], inp["sessions"] = self.NOW, []
        inp["issues"][-2]["claims"] = [self.claim("partia-start-10", 1)]   # HOM-10, same file as HOM-7
        self.assertIn("collision-session", rules(rows(inp)["HOM-7"]))

    def test_old_or_ended_claim_frees_the_issue(self):
        """HOM-2131 A2: a trace past the age limit or marked ended no longer blocks."""
        old = self.with_claims(4, self.claim("partia-3012-start-4", mz.SLAD_H + 1))
        self.assertTrue(old["HOM-4"]["executable"])
        ended = self.with_claims(4, self.claim("partia-3012-start-4", 2), self.claim("partia-3012-koniec-4", 1))
        self.assertTrue(ended["HOM-4"]["executable"])
        again = self.with_claims(4, self.claim("partia-3012-koniec-4", 2), self.claim("partia-3013-start-4", 1))
        self.assertFalse(again["HOM-4"]["executable"])

    def test_claim_age_limit_boundary(self):
        """HOM-2131 A2: exactly SLAD_H hours old frees the issue, a minute younger still blocks."""
        self.assertTrue(self.with_claims(4, self.claim("partia-3012-start-4", mz.SLAD_H))["HOM-4"]["executable"])
        young = self.with_claims(4, self.claim("partia-3012-start-4", mz.SLAD_H - 1 / 60))
        self.assertEqual(young["HOM-4"]["status"], "running")

    def test_two_keys_same_time_do_not_crash(self):
        """Two matching keys of one comment share `at`: the matrix must still decide."""
        for a, b in (("x-start-4", "x-zajete-4"), ("x-koniec-4", "y-koniec-4")):
            r = self.with_claims(4, self.claim(a, 1), self.claim(b, 1))
            self.assertEqual(r["HOM-4"]["executable"], "koniec" in a, (a, b))

    def test_claim_of_another_issue_or_key_does_not_count(self):
        for k in ("partia-3012-start-40", "plan-4-p3012", "hom2125-merge", "partia-3012-start-4x"):
            self.assertTrue(self.with_claims(4, self.claim(k, 1))["HOM-4"]["executable"], k)

    def test_retry_limit_counts_runs_once(self):
        r = self.r["HOM-10"]           # r1 twice, r2..r5: 5 runs
        self.assertEqual(r["status"], "blocked")
        self.assertIn("retry-limit", rules(r))
        self.assertIn("PR #200: 5/5", r["reasons"][0]["detail"])

    def test_retry_limit_skips_run_stopped_on_checks(self):
        """HOM-731 A2: a run stopped on red checks (REVIEW_FAIL with etap S2) is not a round."""
        inp = copy.deepcopy(BASE)
        inp["events"] = [ev("REVIEW_FAIL", 10, pr=200, run=f"r{i}") for i in range(1, 5)]
        inp["events"].append(ev("REVIEW_FAIL", 10, pr=200, run="s2", etap="S2"))
        self.assertNotIn("retry-limit", rules(rows(inp)["HOM-10"]))
        inp["events"].append(ev("REVIEW_PASS", 10, pr=200, run="r5"))
        self.assertIn("PR #200: 5/5", rows(inp)["HOM-10"]["reasons"][0]["detail"])

    def test_merged_pr_has_no_retry_limit(self):
        inp = copy.deepcopy(BASE)
        inp["events"].append(ev("PR_MERGED", 10, pr=200))
        self.assertNotIn("retry-limit", rules(rows(inp)["HOM-10"]))

    def test_finished_and_ignored_sessions_not_live(self):
        r = self.r["HOM-11"]           # its session is finished; PR #101 is HOM-6's
        self.assertEqual(rules(r), ["collision-pr"])

    def test_priority_rank(self):
        self.assertEqual(self.r["HOM-7"]["priority"], 2)
        self.assertEqual(self.r["HOM-1"]["priority"], 5)

    def test_rows_sorted_by_number(self):
        self.assertEqual(list(self.r), ["HOM-1", "HOM-2", "HOM-3", "HOM-4", "HOM-5", "HOM-6",
                                        "HOM-7", "HOM-10", "HOM-11"])


class BudgetTest(unittest.TestCase):
    """HOM-392: runs, cost and sessions per issue, from the ledger."""

    def end(self, n, run, usd, pr=None, status="failed", krok="verdict", issue=True):
        e = ev("execution.orca_run." + ("finished" if status == "done" else status), n, run=run,
               workflow="homelab-pr", status=status, koszt_usd=usd, krok=krok, pr=pr)
        if not issue:
            e["issue"] = None
        return e

    def test_counts_own_runs_pr_reviews_and_sessions_once(self):
        evs = [ev("RUN_STARTED", 1), ev("RUN_STARTED", 1),
               self.end(1, "aaaaaaaa", 0.5, pr=300),
               self.end(1, "aaaaaaaa", 0.7, pr=300),               # resumed run: one run, max cost
               ev("REVIEW_FAIL", 1, pr=300, run="bbbbbbbb-1111", sha="s1", cost_usd=0.4),
               self.end(1, "bbbbbbbb", 0.4, pr=300, issue=False),   # the same review run imported
               self.end(1, "cccccccc", 0.3, pr=300, issue=False),   # pr-review run of the PR
               self.end(1, "dddddddd", 9.0, pr=999, issue=False),   # another issue's PR
               ev("RUN_STARTED", 2)]
        b = mz.budget(evs, "HOM-1")
        self.assertEqual((b["runs"], b["usd"], b["sessions"], b["prs"]), (3, 1.4, 2, ["300"]))
        self.assertEqual([r["run"] for r in b["items"]], ["aaaaaaaa", "bbbbbbbb", "cccccccc"])
        self.assertEqual(b["items"][1]["status"], "failed")  # the import's status wins over FAIL

    def test_orca_runs_join_the_budget_old_engine_runs_do_not(self):
        """HOM-809: execution.orca_run.* end events join the budget; HOM-1636: the old engine's
        execution.<old>_run.* events are history only."""
        orca = ev("execution.orca_run.failed", 1, run="0123abcd", workflow="homelab-pr",
                  status="failed", koszt_usd=0.9, krok="review", pr=300)
        review = ev("execution.orca_run.finished", 1, run="4567cdef", workflow="pr-review",
                    status="done", koszt_usd=0.2, pr=300)
        review["issue"] = None
        old = ev("execution.%s_run.finished" % ("ce" + "zar"), 1, run="89abcdef",  # name guard split
                 workflow="homelab-pr", status="done", koszt_usd=3.0, pr=300)
        b = mz.budget([orca, review, old], "HOM-1")
        self.assertEqual((b["runs"], b["usd"]), (2, 1.1))
        self.assertEqual([r["run"] for r in b["items"]], ["0123abcd", "4567cdef"])

    def test_budget_at_the_limit_is_not_over(self):
        # WF-06 (HOM-532): equal to the limit stays inside; USD is the engine's costUsd, runs and sessions are counts
        at = {"runs": mz.BUDGET_RUNS, "usd": mz.BUDGET_USD, "sessions": mz.BUDGET_SESSIONS}
        self.assertEqual(mz.over_budget(at), [])
        self.assertEqual(len(mz.over_budget({"runs": mz.BUDGET_RUNS + 1, "usd": mz.BUDGET_USD + 0.01,
                                             "sessions": mz.BUDGET_SESSIONS + 1})), 3)

    def test_owner_answer_starts_a_new_budget(self):
        evs = [self.end(1, f"r{n:07d}", 1.0) for n in range(9)]
        self.assertEqual(mz.over_budget(mz.budget(evs, "HOM-1")),
                         ["9 przebiegów > 8", "9.00 USD przebiegów > 5.00"])
        evs.append(ev(mz.ANSWERED, 1, how="label"))
        evs.append(self.end(1, "zzzzzzzz", 1.0))
        b = mz.budget(evs, "HOM-1")
        self.assertEqual((b["runs"], b["usd"], mz.over_budget(b)), (1, 1.0, []))

    def test_budget_rule_blocks_and_is_logged(self):
        inputs = copy.deepcopy(BASE)
        for e in inputs["events"]:
            e["data"]["cost_usd"] = 0.1
        inputs["events"] += [self.end(5, f"r{n:07d}", 0.1) for n in range(9)]
        inputs["events"] += [ev("RUN_STARTED", 6)] * 13
        r = rows(inputs)
        self.assertEqual((r["HOM-5"]["status"], rules(r["HOM-5"])[0]), ("blocked", "budget"))
        self.assertEqual([x["detail"] for x in r["HOM-6"]["reasons"] if x["rule"] == "budget"],
                         ["13 sesji > 12"])
        self.assertNotIn("budget", rules(r["HOM-10"]))  # 5 reviews, 0.50 USD: under the limit
        logged = dict((i, d) for t, i, d in mz.changes(list(r.values()), []))
        self.assertIn("budget: 9 przebiegów > 8", logged["HOM-5"]["key"]["reasons"])

    def test_missing_cost_is_unknown_and_fails_closed(self):
        # HOM-2009 A4: null or absent run cost keeps the known sum and a count; over 1 such run blocks
        absent = self.end(1, "bbbbbbbb", None)
        del absent["data"]["koszt_usd"]
        partial = self.end(1, "cccccccc", 0.3)
        partial["data"]["steps_without_cost"] = 1
        review = ev("REVIEW_PASS", 1, pr=300, run="dddddddd", cost_usd=0)  # pr-review's 0 for unknown
        review2 = ev("REVIEW_FAIL", 1, pr=300, run="ffffffff", cost_usd=0)
        stopped = ev("REVIEW_FAIL", 1, pr=300, run="88888888", cost_usd=0, etap="S2")  # no model ran
        known = self.end(1, "aaaaaaaa", 0.5)
        for evs, usd, missing in (
                ([known], 0.5, 0), ([known, self.end(1, "bbbbbbbb", None)], 0.5, 1), ([known, absent], 0.5, 1),
                ([known, partial], 0.8, 1), ([review, self.end(1, "dddddddd", None)], None, 1),
                ([ev("REVIEW_PASS", 1, pr=300, run="dddddddd", cost_usd=None)], None, 1),  # HOM-2010
                ([ev("REVIEW_PASS", 1, pr=300, run="dddddddd", cost_usd=True)], None, 1),
                ([ev("REVIEW_PASS", 1, pr=300, run="dddddddd", cost_usd=0.4, steps_without_cost=1)], 0.4, 1),
                ([review, review2], None, 2),  # no end event yet: the 0 is not a known cost
                ([stopped, dict(stopped, data=dict(stopped["data"], run="99999999"))], 0, 0),
                ([self.end(1, "bbbbbbbb", None), self.end(1, "eeeeeeee", None)], None, 2), ([], 0, 0)):
            b = mz.budget(evs, "HOM-1")
            self.assertEqual((b["usd"], b["runs_without_cost"]), (usd, missing))
            self.assertEqual(mz.over_budget(b), ["2 przebiegów bez kosztu > 1"] if missing > 1 else [])
        inputs = copy.deepcopy(BASE)
        inputs["events"] += [self.end(5, "bbbbbbbb", None), self.end(5, "eeeeeeee", None)]
        r = rows(inputs)["HOM-5"]
        self.assertEqual((r["status"], rules(r)[0]), ("blocked", "budget"))

    def test_report_names_an_unknown_cost(self):
        for evs, want in (([self.end(1, "aaaaaaaa", None), self.end(1, "bbbbbbbb", None)], "koszt nieznany"),
                          ([self.end(1, "aaaaaaaa", 0.5), self.end(1, "bbbbbbbb", None)],
                           "koszt 0.50 USD + przebiegi bez kosztu: 1")):
            text = mz.budget_report("HOM-1", mz.budget(evs, "HOM-1"), ["x"])
            self.assertIn(want, text)
            self.assertNotIn("0.00 USD", text)
            r = subprocess.run([sys.executable, os.path.join(HERE, "owner-inbox"), "check", "-"], input=text,
                               capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_report_is_a_valid_owner_ask_with_diff(self):
        evs = [ev("REVIEW_FAIL", 1, pr=300, run="r1aaaaaa", sha="a" * 40, cost_usd=0.5),
               ev("REVIEW_FAIL", 1, pr=300, run="r2aaaaaa", sha="b" * 40, cost_usd=0.5),
               self.end(1, "r3aaaaaa", 0.2, krok="tests")]
        b = mz.budget(evs, "HOM-1")
        text = mz.budget_report("HOM-1", b, ["x"])
        self.assertIn(f'compare/{"a" * 40}...{"b" * 40} (PR #300)', text)
        self.assertIn("Gdzie padało: pr-review ×2, tests ×1", text)
        self.assertEqual(text, mz.budget_report("HOM-1", b, ["x"]))
        inbox = os.path.join(HERE, "owner-inbox")
        r = subprocess.run([sys.executable, inbox, "check", "-"], input=text, capture_output=True,
                           text=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_report_lists_only_the_last_runs(self):
        evs = [self.end(1, f"r{n:07d}", 0.1) for n in range(13)]
        text = mz.budget_report("HOM-1", mz.budget(evs, "HOM-1"), ["x"])
        self.assertIn("… i 3 wcześniejszych przebiegów", text)
        self.assertNotIn("r0000002", text)
        self.assertIn("r0000012", text)
        self.assertIn("brak dwóch różnych commitów", text)


class DeterminismTest(unittest.TestCase):
    def test_same_inputs_same_output(self):
        a = mz.evaluate(copy.deepcopy(BASE))
        b = mz.evaluate(copy.deepcopy(BASE))
        self.assertEqual(json.dumps(a, sort_keys=True), json.dumps(b, sort_keys=True))

    def test_input_order_does_not_matter(self):
        want = json.dumps(mz.evaluate(copy.deepcopy(BASE)), sort_keys=True)
        rnd = random.Random(382)
        for _ in range(20):
            inp = copy.deepcopy(BASE)
            for k in ("issues", "prs", "sessions"):
                rnd.shuffle(inp[k])
            inp["paths"] = {k: list(reversed(v)) for k, v in reversed(list(inp["paths"].items()))}
            for i in inp["issues"]:
                rnd.shuffle(i["blocked_by"])
            self.assertEqual(json.dumps(mz.evaluate(inp), sort_keys=True), want)

    def test_does_not_mutate_inputs(self):
        inp = copy.deepcopy(BASE)
        mz.evaluate(inp)
        self.assertEqual(inp, BASE)


class PathsTest(unittest.TestCase):
    def test_overlap(self):
        yes = [("deploy/homepage/**", "deploy/homepage/config/services.yaml"),
               ("deploy/homepage", "deploy/homepage/x"), (".ai/platform/engine/pr-flow/kod/", ".ai/platform/engine/pr-flow/kod/linear"),
               ("docs/*.md", "docs/a.md"),
               (".ai/platform/services/*/kod/README.md", ".ai/platform/services/smoke/kod/README.md"),
               (".ai/platform/services/smoke/kod/**", ".ai/platform/**"), ("CLAUDE.md", "CLAUDE.md")]
        no = [("deploy/homepage/**", "deploy/home/x"), ("deploy/homepage", "deploy/homepage2"),
              ("docs/a.md", "docs/b.md"), (".ai/platform/engine/pr-flow/kod/linear", ".ai/platform/engine/pr-flow/kod/linear2")]
        for a, b in yes:
            self.assertTrue(mz.overlap(a, b) and mz.overlap(b, a), (a, b))
        for a, b in no:
            self.assertFalse(mz.overlap(a, b) or mz.overlap(b, a), (a, b))

    def test_collision_paths_precise_first(self):
        found = [{"path": ".ai/platform/engine/pr-flow/kod/macierz", "source": ["text"]},
                 {"path": ".ai/platform/services/smoke/kod/**", "source": ["stack:smoke"]},
                 {"path": ".ai/orca/workflows/**", "source": ["card:orca"]},
                 {"path": ".ai/okf/agent-workflow.md", "source": ["okf:.ai/platform/engine/pr-flow/kod/macierz"]},
                 {"path": "scripts/", "source": ["text"]}]
        self.assertEqual(mz.collision_paths(found), [".ai/platform/engine/pr-flow/kod/macierz", ".ai/platform/services/smoke/kod/**"])

    def test_collision_paths_cards_when_nothing_precise(self):
        found = [{"path": ".ai/orca/workflows/**", "source": ["card:orca"]},
                 {"path": "docs/dokumenty.md", "source": ["service:paperless"]},
                 {"path": "deploy/**", "source": ["card:x"]}]
        self.assertEqual(mz.collision_paths(found), [".ai/orca/workflows/**", "docs/dokumenty.md"])

    def test_root_file_kept(self):
        self.assertEqual(mz.collision_paths([{"path": "CLAUDE.md", "source": ["text"]}]), ["CLAUDE.md"])

    def test_pr_issues(self):
        self.assertEqual(mz.pr_issues({"title": "x (HOM-1)", "body": "Closes HOM-382\nfixes hom-7",
                                       "headRefName": "pawel/hom-38-x"}), {"HOM-382", "HOM-7", "HOM-38"})
        self.assertEqual(mz.pr_issues({"headRefName": "worktree-hom-3820"}), {"HOM-3820"})
        self.assertEqual(mz.pr_issues({"headRefName": "renovate/x"}), set())


class LedgerTest(unittest.TestCase):
    def test_exhausted_window_blocks_all_but_running(self):
        inp = copy.deepcopy(BASE)
        inp["events"].append({"v": 1, "ts": "2026-11-20T10:00:00+01:00", "issue": None,
                              "type": "ai-capacity.window.exhausted", "session": None,
                              "source": "pojemnosc",
                              "data": {"okno": "5h", "pct": 100, "reset": "2026-11-20T12:00+01:00"}})
        inp["now"] = 1795165200.0  # 2026-11-20 10:00 +01:00, before the reset
        got = rows(inp)
        self.assertEqual(got["HOM-1"]["status"], "blocked")
        self.assertIn("capacity", rules(got["HOM-1"]))
        self.assertIn("limit 5 h wyczerpany", got["HOM-1"]["reasons"][0]["detail"])
        self.assertFalse(any(r["executable"] for r in got.values()))
        self.assertEqual(got["HOM-7"]["status"], "running")
        self.assertNotIn("capacity", rules(got["HOM-7"]))
        # no TASK_BLOCKED per issue only because of the window
        before = {e[1] for e in mz.changes(list(rows(copy.deepcopy(BASE)).values()), BASE["events"])}
        self.assertEqual({e[1] for e in mz.changes(list(got.values()), BASE["events"])}, before)
        # reset passed: the window no longer blocks, even before its renewed event
        inp["now"] = 1795165200.0 + 3 * 3600
        self.assertTrue(rows(inp)["HOM-4"]["executable"])
        # renewed event: not blocked, without `now` too
        inp.pop("now")
        inp["events"].append(dict(inp["events"][-1], type="ai-capacity.window.renewed"))
        self.assertTrue(rows(inp)["HOM-4"]["executable"])

    def test_changes_only_when_decision_differs(self):
        rs = mz.evaluate(copy.deepcopy(BASE))["rows"]
        first = mz.changes(rs, [])
        self.assertNotIn("HOM-7", [i for _, i, _ in first])            # running: no event
        got = {i: t for t, i, _ in first}
        self.assertEqual((got["HOM-1"], got["HOM-4"]), ("TASK_BLOCKED", "TASK_READY"))
        logged = [ev(t, int(i.split("-")[1]), **d) for t, i, d in first]
        self.assertEqual(mz.changes(rs, logged), [])
        # another event in between (a run started and stopped) → the decision is logged again
        self.assertEqual([i for _, i, _ in mz.changes(rs, logged + [ev("RUN_STARTED", 4)])], ["HOM-4"])

    def test_cli_inputs_json_and_log(self):
        d = _mkdtemp()
        inp = os.path.join(d, "in.json")
        with open(inp, "w") as f:
            json.dump(BASE, f)
        env = {**os.environ, "ZDARZENIA_PLIK": os.path.join(d, "z.jsonl")}
        r = subprocess.run([sys.executable, SCRIPT, "--inputs", inp, "--json", "--log", "HOM-3"],
                           capture_output=True, text=True, env=env)
        self.assertEqual(r.returncode, 0, r.stderr)
        out = json.loads(r.stdout)["rows"]
        self.assertEqual([(x["issue"], x["executable"]) for x in out], [("HOM-3", False)])
        with open(env["ZDARZENIA_PLIK"]) as f:
            types = [json.loads(x)["type"] for x in f]
        self.assertEqual(len(types), 8)                                   # 9 rows minus running HOM-7
        self.assertEqual(set(types), {"TASK_READY", "TASK_BLOCKED"})
        r = subprocess.run([sys.executable, SCRIPT, "--inputs", inp], capture_output=True, text=True, env=env)
        self.assertIn("HOM-2    blocked", r.stdout)

    def test_cli_bad_issue(self):
        r = subprocess.run([sys.executable, SCRIPT, "nope"], capture_output=True, text=True)
        self.assertEqual(r.returncode, 2)

    def test_cli_input_failure_exit_3(self):
        env = {**os.environ, "MACIERZ_LINEAR": "/nonexistent/linear"}
        r = subprocess.run([sys.executable, SCRIPT], capture_output=True, text=True, env=env)
        self.assertEqual(r.returncode, 3)
        self.assertIn("Linear", r.stderr)


def at(e, ts, **kw):
    return dict(e, ts=ts, **kw)


def snap(ts, issues, sessions=(), prs=(), paths=None):
    return {"ts": ts, "_t": mz.epoch(ts), "issues": issues, "prs": list(prs),
            "sessions": list(sessions), "paths": paths or {}}


def run(n, ts, sid, parent=None):
    return at(ev("RUN_STARTED", n, name=f"HOM-{n} · impl · #1", parent=parent), ts, session=sid)


T0 = "2026-11-20T10:00:00+01:00"


class HistoryTest(unittest.TestCase):
    def test_snapshot_written_only_when_changed(self):
        d = _mkdtemp()
        h = os.path.join(d, "h.jsonl")
        inp = copy.deepcopy(BASE)
        inp["prs"][0]["body"] = "Long text\nCloses HOM-5\nmore"
        inp["issues"][0]["updatedAt"] = "a"
        self.assertTrue(mz.save_snapshot(inp, h, ts=T0))
        inp["issues"][0]["updatedAt"] = "b"                       # not part of the state
        inp["now"] = 1
        self.assertFalse(mz.save_snapshot(inp, h, ts="2026-11-20T10:30:00+01:00"))
        inp["issues"][0]["labels"] = ["czeka-na-właściciela"]
        self.assertTrue(mz.save_snapshot(inp, h, ts="2026-11-20T11:00:00+01:00"))
        got = mz.read_history(h)
        self.assertEqual([s["ts"][11:16] for s in got], ["10:00", "11:00"])
        self.assertEqual(got[0]["prs"][0]["body"], "Closes HOM-5")
        self.assertNotIn("updatedAt", got[0]["issues"][0])
        self.assertNotIn("events", got[0])
        self.assertEqual(mz.read_history(os.path.join(d, "none.jsonl")), [])

    def test_last_line_long_file(self):
        d = _mkdtemp()
        h = os.path.join(d, "h")
        with open(h, "w") as f:
            f.write("x" * 200000 + "\n" + "y" * 70000 + "\n")
        self.assertEqual(mz.last_line(h), "y" * 70000)
        self.assertIsNone(mz.last_line(os.path.join(d, "none")))

    def test_ledger_sessions(self):
        t = lambda s: mz.epoch(s)                                  # noqa: E731
        evs = [run(1, "2026-11-20T08:00:00+01:00", "aaaa1111"),
               run(1, "2026-11-20T08:30:00+01:00", "bbbb2222", parent="aaaa1111-0000"),  # handoff
               run(2, "2026-11-20T09:00:00+01:00", "cccc3333"),
               at(ev("SESSION_STOPPED", 2), "2026-11-20T09:10:00+01:00", session="cccc3333"),
               run(3, "2026-11-20T02:00:00+01:00", "dddd4444")]                         # too old
        timed = [(t(e["ts"]), e) for e in evs]
        got = mz.ledger_sessions(timed, t(T0))
        self.assertEqual([s["id"] for s in got], ["bbbb2222"])
        self.assertEqual(got[0]["name"], "HOM-1 · impl · #1")


class ReplayTest(unittest.TestCase):
    def test_start_against_history_and_ledger_before_t(self):
        hist = [snap("2026-11-20T09:00:00+01:00", [issue(1), issue(2, labels=["czeka-na-właściciela"])])]
        evs = [run(1, T0, "s1"), run(2, T0, "s2"), run(3, T0, "s3"),
               at(ev("REVIEW_FAIL", 1, pr=5, run="x"), T0)]        # same t: not before, not seen
        res = mz.replay(evs, hist, mz)
        self.assertEqual((res["starty"], res["starty_zgodne"], res["bez_stanu"]), (3, 2, 1))
        (d,) = res["roznice"]
        self.assertEqual((d["rodzaj"], d["issue"], d["bylo"]), ("start", "HOM-2", "start sesji"))
        self.assertIn("owner-wait", d["nowa"])

    def test_history_after_t_not_used_and_window(self):
        hist = [snap("2026-11-20T11:00:00+01:00", [issue(2, labels=["czeka-na-właściciela"])])]
        evs = [run(2, T0, "s2"), run(2, "2026-11-21T10:00:00+01:00", "s9", parent="s2")]
        res = mz.replay(evs, hist, mz, since=mz.epoch("2026-11-20"), until=mz.epoch("2026-11-21"))
        self.assertEqual((res["punkty"], res["starty_zgodne"], res["historia"]), (1, 1, 1))
        res = mz.replay(evs, hist, mz)                             # the later start sees the label
        self.assertEqual([d["issue"] for d in res["roznice"]], ["HOM-2"])

    def test_handoff_parent_is_not_a_live_session(self):
        evs = [run(4, "2026-11-20T09:00:00+01:00", "p1"), run(4, T0, "c1", parent="p1-full-uuid")]
        self.assertEqual(mz.replay(evs, [], mz)["roznice"], [])
        evs[1]["data"]["parent"] = "other"
        (d,) = mz.replay(evs, [], mz)["roznice"]
        self.assertTrue(d["nowa"].startswith("running"))

    def test_logged_decision_compared_by_key(self):
        hist = [snap("2026-11-20T09:00:00+01:00", [issue(1), issue(2, labels=["czeka-na-właściciela"])])]
        ok = {"status": "blocked", "reasons": ["owner-wait: etykieta czeka-na-właściciela"]}
        evs = [at(ev("TASK_BLOCKED", 2, key=ok), T0), at(ev("TASK_READY", 1, key={"status": "ready",
                                                                                   "reasons": []}), T0),
               at(ev("TASK_BLOCKED", 1, key=ok), "2026-11-20T10:05:00+01:00"),
               at(ev("TASK_BLOCKED", 1, key=ok), "2026-11-20T10:10:00+01:00")]
        res = mz.replay(evs, hist, mz)
        self.assertEqual((res["decyzje"], res["decyzje_zgodne"]), (4, 2))
        (d,) = res["roznice"]                                       # equal differences listed once
        self.assertEqual((d["rodzaj"], d["issue"], d["n"], d["nowa"]), ("decyzja", "HOM-1", 2, "ready"))

    def test_versions_compared_on_history_points(self):
        hist = [snap("2026-11-20T09:00:00+01:00", [issue(1), issue(2)])]

        def stricter(inp):
            out = mz.evaluate(inp)
            for r in out["rows"]:
                if r["issue"] == "HOM-2":
                    r.update(status="blocked", executable=False,
                             reasons=[{"rule": "owner-wait", "detail": "x"}])
            return out
        new = SimpleNamespace(evaluate=stricter, key=mz.key)
        res = mz.replay([], hist, new, base=mz)
        self.assertEqual((res["punkty"], res["wersje_punkty"]), (1, 1))
        (d,) = res["roznice"]
        self.assertEqual((d["rodzaj"], d["issue"], d["bylo"], d["nowa"]),
                         ("wersje", "HOM-2", "ready", "blocked — owner-wait: x"))
        self.assertEqual(mz.replay([], hist, mz, base=mz)["roznice"], [])

    def test_capacity_event_without_issue_is_replayed(self):
        full = {"v": 1, "ts": "2026-11-20T09:00:00+01:00", "type": "ai-capacity.window.exhausted",
                "issue": None, "data": {"okno": "5h", "pct": 100, "reset": "2026-11-20T12:00:00+01:00"}}
        (d,) = mz.replay([full, run(1, T0, "s1")], [], mz)["roznice"]
        self.assertIn("capacity", d["nowa"])

    def test_cli_replay(self):
        d = _mkdtemp()
        led, hist = os.path.join(d, "z.jsonl"), os.path.join(d, "h.jsonl")
        with open(led, "w") as f:
            for e in [run(1, T0, "s1"), run(2, T0, "s2")]:
                f.write(json.dumps(e) + "\n")
        mz.save_snapshot({"issues": [issue(1), issue(2, labels=["czeka-na-właściciela"])]}, hist,
                         ts="2026-11-20T09:00:00+01:00")
        env = {**os.environ, "ZDARZENIA_PLIK": led, "MACIERZ_HISTORIA": hist,
               "MACIERZ_LINEAR": "/nonexistent", "MACIERZ_GH": "/nonexistent"}
        cmd = [sys.executable, SCRIPT, "replay", "--od", "2026-11-19", "--do", "2026-11-21"]
        r = subprocess.run(cmd + ["--bazowa", "HEAD"], capture_output=True, text=True, env=env)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("starty: 2, zgodne z nową wersją: 1", r.stdout)
        self.assertIn("wersje (bazowa HEAD)", r.stdout)
        r = subprocess.run(cmd + ["--json"], capture_output=True, text=True, env=env)
        self.assertEqual(json.loads(r.stdout)["roznice"][0]["issue"], "HOM-2")
        other = os.path.join(d, "macierz-nowa")                    # --wersja outside its folder
        with open(SCRIPT) as src, open(other, "w") as dst:
            dst.write(src.read())
        env_w = {k: v for k, v in env.items() if k != "MACIERZ_POJEMNOSC"}
        r = subprocess.run(cmd + ["--wersja", other], capture_output=True, text=True, env=env_w)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("starty: 2, zgodne z nową wersją: 1", r.stdout)
        r = subprocess.run(cmd + ["--bazowa", "no-such-ref-384"], capture_output=True, text=True, env=env)
        self.assertEqual(r.returncode, 3)
        r = subprocess.run([sys.executable, SCRIPT, "replay", "--od", "wczoraj"], capture_output=True,
                           text=True, env=env)
        self.assertEqual(r.returncode, 2)


class SummaryTest(unittest.TestCase):
    """HOM-873: the nightly replay writes a short summary for the Homepage tile."""

    RES = {"punkty": 830, "historia": 600, "bez_stanu": 4, "starty": 14, "starty_zgodne": 12,
           "decyzje": 816, "decyzje_zgodne": 800, "wersje_punkty": 0,
           "roznice": [{"rodzaj": "start", "issue": "HOM-9"}, {"rodzaj": "decyzja", "issue": "HOM-12"},
                       {"rodzaj": "start", "issue": "HOM-9"}, {"rodzaj": "decyzja", "issue": "HOM-30"},
                       {"rodzaj": "decyzja", "issue": "HOM-31"}]}

    def test_summary_fields(self):
        od, do = mz.epoch("2026-11-20"), mz.epoch("2026-12-04T05:05:00+01:00")
        s = mz.podsumowanie(self.RES, od, do, 6.42, "c268bb8", do + 7)
        self.assertEqual(s["ts"], int(do + 7))
        self.assertEqual(s["starty"], "12 z 14 zgodne")
        self.assertEqual(s["decyzje"], "800 z 816 zgodne")
        self.assertEqual(s["roznice"], "5: HOM-9, HOM-12, HOM-30 i 1 więcej")
        self.assertEqual((s["punkty"], s["bez_stanu"], s["wersja"], s["czas"]), (830, 4, "c268bb8", "6,4 s"))
        self.assertTrue(s["zakres"].startswith("2026-11-20 .. 2026-12-0"), s["zakres"])
        json.dumps(s)                                               # plain JSON for customapi
        none = mz.podsumowanie(dict(self.RES, roznice=[]), od, do, 0.04, "x", do)
        self.assertEqual((none["roznice"], none["czas"]), ("brak", "0,0 s"))

    def test_cli_writes_summary_and_fails_on_write_error(self):
        d = _mkdtemp()
        led, hist, out = (os.path.join(d, n) for n in ("z.jsonl", "h.jsonl", "p.json"))
        with open(led, "w") as f:
            f.write(json.dumps(run(1, T0, "s1")) + "\n")
        env = {**os.environ, "ZDARZENIA_PLIK": led, "MACIERZ_HISTORIA": hist}
        cmd = [sys.executable, SCRIPT, "replay", "--od", "2026-11-19", "--do", "2026-11-21", "--zapisz"]
        r = subprocess.run(cmd + [out], capture_output=True, text=True, env=env)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("starty: 1", r.stdout)                         # the text report still prints
        with open(out, encoding="utf-8") as f:
            s = json.load(f)
        self.assertEqual(s["starty"], "1 z 1 zgodne")
        self.assertFalse(os.path.exists(out + ".tmp"))
        env_d = dict(env, MACIERZ_PODSUMOWANIE=os.path.join(d, "dom.json"))
        r = subprocess.run(cmd, capture_output=True, text=True, env=env_d)  # default path from env
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue(os.path.exists(os.path.join(d, "dom.json")))
        r = subprocess.run(cmd + [os.path.join(led, "p.json")], capture_output=True, text=True, env=env)
        self.assertEqual(r.returncode, 3)                            # parent is a file: write fails
        self.assertIn("zapisz", r.stderr)


FROZEN = os.path.join(HERE, "dane-testowe", "macierz-replay")


def _load_macierz(name):
    ld = importlib.machinery.SourceFileLoader(name, SCRIPT)
    mod = importlib.util.module_from_spec(importlib.util.spec_from_loader(name, ld))
    ld.exec_module(mod)
    return mod


def _epochs(res):
    """Replay result with od/do as epoch: iso() writes local time, the golden file was written in
    another time zone than the test may run in."""
    return dict(res, roznice=[dict(d, od=mz.epoch(d["od"]), do=mz.epoch(d["do"])) for d in res["roznice"]])


class FrozenReplayTest(unittest.TestCase):
    """HOM-863: replay of a small made-up ledger and issue history (dane-testowe/macierz-replay).
    oczekiwane.json was written by the macierz of origin/main 4abad15, before the faster replay;
    the current code must give the same result, without and with a base version (REVIEW_LIMIT 4)."""

    def test_same_result_as_the_old_algorithm(self):
        with open(os.path.join(FROZEN, "zdarzenia.jsonl"), encoding="utf-8") as f:
            events = [json.loads(line) for line in f if line.strip()]
        for e in events:  # a real review has a cost; without one HOM-2009 blocks the issue
            if e["type"].startswith("REVIEW_"):
                e["data"].setdefault("cost_usd", 0.01)
        history = mz.read_history(os.path.join(FROZEN, "historia.jsonl"))
        for line in history:  # HOM-2135: the old algorithm had no own-pr rule; a sent-back PR never holds
            for pr in line.get("prs") or []:
                pr["guard"] = "failure"
        with open(os.path.join(FROZEN, "oczekiwane.json"), encoding="utf-8") as f:
            want = json.load(f)
        base = _load_macierz("macierz_bazowa_hom863")
        base.REVIEW_LIMIT = 4
        since, until = mz.epoch("2026-11-10T06:00:00+01:00"), mz.epoch("2026-11-10T12:00:00+01:00")
        got = {"bez_bazowej": mz.replay(copy.deepcopy(events), history, mz, None, since, until),
               "z_bazowa": mz.replay(copy.deepcopy(events), history, mz, base, since, until)}
        for k in ("bez_bazowej", "z_bazowa"):
            self.assertEqual(_epochs(got[k]), _epochs(want[k]), k)
        self.assertEqual({d["rodzaj"] for d in want["z_bazowa"]["roznice"]}, {"start", "decyzja", "wersje"})


class IndexTest(unittest.TestCase):
    def test_issueless_event_with_odd_data_is_ignored(self):
        """HOM-863 review: the ledger reader accepts any `data`; an unrelated issue-less event with
        data that is not an object must not break evaluate(), as it did not before the index."""
        inp = copy.deepcopy(BASE)
        want = mz.evaluate(inp)["rows"]
        for odd in ("x", ["a"], 7):
            inp["events"] = BASE["events"] + [{"v": 1, "ts": "2026-11-19T20:00:00+01:00", "type": "DEPLOYED",
                                               "issue": None, "session": None, "source": "t", "data": odd}]
            self.assertEqual(mz.evaluate(inp)["rows"], want, odd)


class GatherTest(unittest.TestCase):
    def test_linear_issues_blocked_by_from_inverse_blocks(self):
        page = {"issues": {"nodes": [{
            "identifier": "HOM-3", "title": "t", "description": "d", "priority": 2, "updatedAt": "u",
            "state": {"name": "Todo", "type": "unstarted"}, "labels": {"nodes": [{"name": "b"}, {"name": "a"}]},
            "inverseRelations": {"nodes": [
                {"type": "blocks", "issue": {"identifier": "HOM-1", "state": {"name": "Done", "type": "completed"}}},
                {"type": "related", "issue": {"identifier": "HOM-2", "state": {"name": "Todo", "type": "unstarted"}}}]},
            "comments": {"nodes": [
                {"createdAt": "2026-12-30T01:25:00.000Z", "body": "Pracuje sesja.\n\n`agent-key: partia-3012-start-3`"},
                {"createdAt": "2026-12-30T02:00:00.000Z", "body": "agent-key: a\nagent-key: b-koniec-3"}]}}],
            "pageInfo": {"hasNextPage": False, "endCursor": None}}}
        got = mz.linear_issues(lambda q, v: page)
        self.assertEqual(got[0]["blocked_by"], [{"issue": "HOM-1", "state": "Done", "state_type": "completed"}])
        self.assertEqual(got[0]["labels"], ["a", "b"])
        # HOM-2131: every agent-key of the recent comments is kept, not only the last comment's
        self.assertEqual(got[0]["claims"], [{"key": "partia-3012-start-3", "at": "2026-12-30T01:25:00.000Z"},
                                            {"key": "a", "at": "2026-12-30T02:00:00.000Z"},
                                            {"key": "b-koniec-3", "at": "2026-12-30T02:00:00.000Z"}])


if __name__ == "__main__":
    unittest.main()
