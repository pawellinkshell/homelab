#!/usr/bin/env python3
"""Tests for macierz (HOM-382). Run: python3 scripts/agent/test_macierz.py"""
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
             "files": ["scripts/agent/linear"]}],
    "sessions": [{"id": "s7", "name": "HOM-7 · impl · #1", "state": "working"},
                 {"id": "s8", "name": "homelab-ea", "state": "working"},
                 {"id": "s9", "name": "HOM-11 · impl · #2", "state": "finished"}],
    "events": [ev("REVIEW_FAIL", 10, pr=200, run="r1"), ev("REVIEW_FAIL", 10, pr=200, run="r1"),
               ev("REVIEW_FAIL", 10, pr=200, run="r2"), ev("REVIEW_FAIL", 10, pr=200, run="r3"),
               ev("REVIEW_FAIL", 10, pr=200, run="r4"), ev("REVIEW_PASS", 10, pr=200, run="r5"),
               ev("REVIEW_FAIL", 11, pr=201, run="q1")],
    "paths": {"HOM-1": ["deploy/homepage/**"], "HOM-5": ["deploy/homepage/config/services.yaml"],
              "HOM-6": ["scripts/agent/linear"], "HOM-7": ["docs/agent-handoff.md"],
              "HOM-10": ["docs/agent-handoff.md"], "HOM-11": ["scripts/agent/linear"]},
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

    def test_own_pr_is_no_collision(self):
        self.assertTrue(self.r["HOM-5"]["executable"])   # Closes HOM-5
        self.assertTrue(self.r["HOM-6"]["executable"])   # branch hom-6-z

    def test_live_session_runs_and_collides(self):
        self.assertEqual(self.r["HOM-7"]["status"], "running")
        r = self.r["HOM-10"]           # same file as live HOM-7
        self.assertIn("collision-session", rules(r))

    def test_retry_limit_counts_runs_once(self):
        r = self.r["HOM-10"]           # r1 twice, r2..r5: 5 runs
        self.assertEqual(r["status"], "blocked")
        self.assertIn("retry-limit", rules(r))
        self.assertIn("PR #200: 5/5", r["reasons"][0]["detail"])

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
        e = ev("execution.cezar_run." + ("finished" if status == "done" else status), n, run=run,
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

    def test_owner_answer_starts_a_new_budget(self):
        evs = [self.end(1, f"r{n:07d}", 1.0) for n in range(9)]
        self.assertEqual(mz.over_budget(mz.budget(evs, "HOM-1")),
                         ["9 przebiegów Cezara > 8", "9.00 USD Cezara > 5.00"])
        evs.append(ev(mz.ANSWERED, 1, how="label"))
        evs.append(self.end(1, "zzzzzzzz", 1.0))
        b = mz.budget(evs, "HOM-1")
        self.assertEqual((b["runs"], b["usd"], mz.over_budget(b)), (1, 1.0, []))

    def test_budget_rule_blocks_and_is_logged(self):
        inputs = copy.deepcopy(BASE)
        inputs["events"] += [self.end(5, f"r{n:07d}", 0.1) for n in range(9)]
        inputs["events"] += [ev("RUN_STARTED", 6)] * 13
        r = rows(inputs)
        self.assertEqual((r["HOM-5"]["status"], rules(r["HOM-5"])[0]), ("blocked", "budget"))
        self.assertEqual([x["detail"] for x in r["HOM-6"]["reasons"] if x["rule"] == "budget"],
                         ["13 sesji > 12"])
        self.assertNotIn("budget", rules(r["HOM-10"]))  # 5 reviews, 0 cost: under the limit
        logged = dict((i, d) for t, i, d in mz.changes(list(r.values()), []))
        self.assertIn("budget: 9 przebiegów Cezara > 8", logged["HOM-5"]["key"]["reasons"])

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
               ("deploy/homepage", "deploy/homepage/x"), ("scripts/agent/", "scripts/agent/linear"),
               ("docs/*.md", "docs/a.md"), ("deploy/*/README.md", "deploy/cezar/README.md"),
               ("deploy/cezar/**", "deploy/**"), ("CLAUDE.md", "CLAUDE.md")]
        no = [("deploy/homepage/**", "deploy/home/x"), ("deploy/homepage", "deploy/homepage2"),
              ("docs/a.md", "docs/b.md"), ("scripts/agent/linear", "scripts/agent/linear2")]
        for a, b in yes:
            self.assertTrue(mz.overlap(a, b) and mz.overlap(b, a), (a, b))
        for a, b in no:
            self.assertFalse(mz.overlap(a, b) or mz.overlap(b, a), (a, b))

    def test_collision_paths_precise_first(self):
        found = [{"path": "scripts/agent/macierz", "source": ["text"]},
                 {"path": "deploy/cezar/**", "source": ["stack:cezar"]},
                 {"path": ".ai/cezar/workflows/**", "source": ["card:cezar"]},
                 {"path": ".ai/okf/agent-workflow.md", "source": ["okf:scripts/agent/macierz"]},
                 {"path": "scripts/", "source": ["text"]}]
        self.assertEqual(mz.collision_paths(found), ["deploy/cezar/**", "scripts/agent/macierz"])

    def test_collision_paths_cards_when_nothing_precise(self):
        found = [{"path": ".ai/cezar/workflows/**", "source": ["card:cezar"]},
                 {"path": "docs/dokumenty.md", "source": ["service:paperless"]},
                 {"path": "deploy/**", "source": ["card:x"]}]
        self.assertEqual(mz.collision_paths(found), [".ai/cezar/workflows/**", "docs/dokumenty.md"])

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
        d = tempfile.mkdtemp()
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


class GatherTest(unittest.TestCase):
    def test_linear_issues_blocked_by_from_inverse_blocks(self):
        page = {"issues": {"nodes": [{
            "identifier": "HOM-3", "title": "t", "description": "d", "priority": 2, "updatedAt": "u",
            "state": {"name": "Todo", "type": "unstarted"}, "labels": {"nodes": [{"name": "b"}, {"name": "a"}]},
            "inverseRelations": {"nodes": [
                {"type": "blocks", "issue": {"identifier": "HOM-1", "state": {"name": "Done", "type": "completed"}}},
                {"type": "related", "issue": {"identifier": "HOM-2", "state": {"name": "Todo", "type": "unstarted"}}}]}}],
            "pageInfo": {"hasNextPage": False, "endCursor": None}}}
        got = mz.linear_issues(lambda q, v: page)
        self.assertEqual(got[0]["blocked_by"], [{"issue": "HOM-1", "state": "Done", "state_type": "completed"}])
        self.assertEqual(got[0]["labels"], ["a", "b"])


if __name__ == "__main__":
    unittest.main()
