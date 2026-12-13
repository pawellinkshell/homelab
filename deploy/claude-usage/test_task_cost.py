#!/usr/bin/env python3
"""Tests for task-cost (HOM-175). Run: python3 deploy/claude-usage/test_task_cost.py"""
import ast
import datetime as dt
import importlib.machinery
import importlib.util
import json
import os
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
loader = importlib.machinery.SourceFileLoader("task_cost", os.path.join(HERE, "task-cost"))
spec = importlib.util.spec_from_loader("task_cost", loader)
tc = importlib.util.module_from_spec(spec)
loader.exec_module(tc)

NOW = dt.datetime(2026, 11, 13, 12, 0, tzinfo=dt.timezone.utc)
PASS = "<!-- cezar-pr-review run=r1 sha=abc verdict=pass -->"
FAIL = "<!-- cezar-pr-review run=r0 sha=abb verdict=fail -->"
ORCA_PASS = "<!-- orca-pr-review run=o1 sha=abc verdict=pass -->"
REPO_ROOT = os.path.dirname(os.path.dirname(HERE))


def tline(ts, mid, branch="", cwd="/home/claude/homelab", model="claude-opus-5-5", session="s1",
          inp=0, out=0, cr=0, w1h=0, w5m=0):
    return json.dumps({
        "timestamp": ts, "requestId": "q" + mid, "gitBranch": branch, "cwd": cwd,
        "sessionId": session,
        "message": {"id": mid, "model": model, "usage": {
            "input_tokens": inp, "output_tokens": out, "cache_read_input_tokens": cr,
            "cache_creation_input_tokens": w1h + w5m,
            "cache_creation": {"ephemeral_1h_input_tokens": w1h, "ephemeral_5m_input_tokens": w5m}}},
    }) + "\n"


def advisor_usage():
    """Shape of a real advisor turn (HOM-1081): the top level adds up the "message" iterations,
    its cache_creation split covers the first only, "advisor_message" is not in it."""
    def it(kind, inp, out, cr, w1h, w5m, **kw):
        return dict(type=kind, input_tokens=inp, output_tokens=out, cache_read_input_tokens=cr,
                    cache_creation_input_tokens=w1h + w5m,
                    cache_creation={"ephemeral_1h_input_tokens": w1h, "ephemeral_5m_input_tokens": w5m}, **kw)
    return {"input_tokens": 2000, "output_tokens": 2000, "cache_read_input_tokens": 120_000,
            "cache_creation_input_tokens": 2000,
            "cache_creation": {"ephemeral_1h_input_tokens": 1000, "ephemeral_5m_input_tokens": 0},
            "iterations": [it("message", 1000, 1000, 60_000, 1000, 0),
                           it("advisor_message", 70_000, 3000, 0, 0, 0, model="claude-opus-5-5"),
                           it("message", 1000, 1000, 60_000, 0, 1000)]}


def step(sid="review", model="opus", cost=0.5, status="done", summary="", tokens=(1000, 100, 700, 200)):
    out = {"runner": "claude", "model": model, "costUsd": cost, "summary": summary}
    if tokens:
        out["tokens"] = dict(zip(("input", "output", "cacheRead", "cacheWrite"), tokens))
    return {"id": sid, "type": "agent", "status": status, "outputs": out}


def orca(rid, workflow="pr-review", status="done", issue=None, pr=None, branch="", task="",
         steps=None, taken=("review.done->verdict", "verdict.true->ok"), error=None,
         cost=0.5, created="2026-11-12T10:00:00Z"):
    return {"id": rid, "workflow": workflow, "status": status, "issue": issue, "pr": pr,
            "branch": branch, "task": task, "createdAt": created, "costUsd": cost, "error": error,
            "tokensUsed": {"input": 1000, "output": 100},
            "steps": [step()] if steps is None else steps, "graphState": {"taken": list(taken)}}


def pr(number, closes, comments=(PASS,), files=("docs/a.md",), merged="2026-11-12T12:00:00Z",
       branch="pawellinkshell/x"):
    return {"number": number, "title": "PR %d" % number, "body": "Opis\n\nCloses %s\n" % closes,
            "mergedAt": merged, "headRefName": branch,
            "files": [{"path": f} for f in files], "comments": [{"body": c} for c in comments]}


class Pure(unittest.TestCase):
    def test_issue_from_branch_or_worktree(self):
        self.assertEqual(tc.issue_of_line({"gitBranch": "pawellinkshell/hom-175-koszt"}), "HOM-175")
        self.assertEqual(tc.issue_of_line(
            {"gitBranch": "HEAD", "cwd": "/home/claude/homelab/.claude/worktrees/cf-hom-133-x"}),
            "HOM-133")
        self.assertIsNone(tc.issue_of_line({"gitBranch": "main", "cwd": "/home/claude/homelab"}))

    def test_task_type_by_most_files(self):
        self.assertEqual(tc.task_type(["deploy/media/compose.yaml", "deploy/media/x", "docs/m.md"]),
                         "usługi")
        self.assertEqual(tc.task_type(["scripts/agent/pr-review", "docs/pr-review.md"]), "agenci")
        self.assertEqual(tc.task_type(["deploy/cezar/x", "deploy/claude-usage/y"]), "agenci")
        self.assertEqual(tc.task_type(["deploy/orca/x", "deploy/claude-usage/y"]), "agenci")  # HOM-1275
        self.assertEqual(tc.task_type(["docs/a.md"]), "dokumentacja")
        self.assertEqual(tc.task_type([]), "inne")

    def test_line_usd_uses_cache_split(self):
        u = {"input_tokens": 1_000_000, "output_tokens": 1_000_000,
             "cache_read_input_tokens": 1_000_000, "cache_creation_input_tokens": 2_000_000,
             "cache_creation": {"ephemeral_1h_input_tokens": 1_000_000,
                                "ephemeral_5m_input_tokens": 1_000_000}}
        self.assertAlmostEqual(tc.line_usd("claude-opus-5-5", u), 4 + 20 + 0.2 + 8 + 5)
        no_split = {"cache_creation_input_tokens": 1_000_000}
        self.assertAlmostEqual(tc.line_usd("claude-fable-5-2", no_split), 16)
        self.assertIsNone(tc.line_usd("claude-new-9", u))

    def test_prices_match_cezar_turns(self):
        # Real turns (2026-11-13): Cezar costUsd for the same tokens.
        for model, (inp, out, cr, cw, usd) in {
                "claude-opus-5-5": (12, 5062, 223561, 37394, 0.4451522),
                "claude-fable-5-2": (18, 20150, 567154, 84850, 2.2771748),
                "claude-sonnet-5-5": (8, 2064, 137391, 32064, 0.1626511)}.items():
            u = {"input_tokens": inp, "output_tokens": out, "cache_read_input_tokens": cr,
                 "cache_creation_input_tokens": cw}
            self.assertAlmostEqual(tc.line_usd(model, u), usd, places=6)

    def test_haiku_price_depends_on_prompt_length(self):
        # HOM-751: over 100,000 prompt tokens (cache included) the whole request pays 5x.
        def u(prompt):
            return {"input_tokens": 1000, "output_tokens": 1000, "cache_read_input_tokens": prompt - 3000,
                    "cache_creation_input_tokens": 2000,
                    "cache_creation": {"ephemeral_1h_input_tokens": 1000,
                                       "ephemeral_5m_input_tokens": 1000}}
        for prompt, price in ((50_000, (0.1, 0.5, 0.125, 0.2, 0.01)), (100_000, (0.1, 0.5, 0.125, 0.2, 0.01)),
                              (100_001, (0.5, 2.5, 0.625, 1, 0.05))):
            want = (1000 * sum(price[:4]) + (prompt - 3000) * price[4]) / 1e6
            self.assertAlmostEqual(tc.line_usd("claude-haiku-5-5", u(prompt)), want, places=9, msg=prompt)

    def test_advisor_turn_prices_every_iteration(self):
        # HOM-1081 A2: haiku main model, each request under the long-prompt threshold although
        # their sum is over it; the 5 min write stays 5 min; the advisor pays its own model.
        main = (2000 * 0.1 + 2000 * 0.5 + 120_000 * 0.01 + 1000 * 0.2 + 1000 * 0.125) / 1e6
        advisor = (70_000 * 4 + 3000 * 20) / 1e6
        self.assertAlmostEqual(tc.line_usd("claude-haiku-5-5", advisor_usage()), main + advisor, places=9)
        u = advisor_usage()
        u["iterations"][1]["model"] = "claude-new-9"
        self.assertIsNone(tc.line_usd("claude-haiku-5-5", u))

    def test_transcripts_book_advisor_under_its_model(self):
        # HOM-1081 A2
        line = json.loads(tline("2026-11-13T10:00:00Z", "a1", "hom-7", model="claude-haiku-5-5"))
        line["message"]["usage"] = advisor_usage()
        with tempfile.TemporaryDirectory() as d:
            with open(os.path.join(d, "s.jsonl"), "w") as f:
                f.write((json.dumps(line) + chr(10)) * 2)  # one line per content block
            os.utime(os.path.join(d, "s.jsonl"), (NOW.timestamp(), NOW.timestamp()))
            with mock.patch.object(tc, "PROJECTS", d):
                models = tc.transcripts(NOW, NOW - dt.timedelta(days=7))["HOM-7"]["models"]
        self.assertEqual({m: (v["input"], v["output"], v["cache_read"], v["cache_write"], v["unpriced"])
                          for m, v in models.items()},
                         {"claude-haiku-5-5": (2000, 2000, 120_000, 2000, 0),
                          "claude-opus-5-5": (70_000, 3000, 0, 0, 0)})
        self.assertAlmostEqual(models["claude-opus-5-5"]["usd"], 0.34)

    def test_price_tables_agree(self):
        # HOM-751: baseline.py and session-cost hold copies of the table in task-cost.
        def consts(path, *names):
            with open(os.path.join(REPO_ROOT, path)) as f:
                body = ast.parse(f.read()).body
            got = {t.id: ast.literal_eval(n.value) for n in body if isinstance(n, ast.Assign)
                   for t in n.targets if isinstance(t, ast.Name) and t.id in names}
            return [got[n] for n in names]
        self.assertEqual(consts("scripts/tokeny/baseline.py", "PRICES", "LONG_PROMPT", "PRICES_LONG"),
                         [tc.PRICES, tc.LONG_PROMPT, tc.PRICES_LONG])

        def family(table):
            return {"haiku-5-5" if "haiku-5-5" in k else k.split("-")[1]: v for k, v in table.items()}
        p, long_prompt, p_long = consts("deploy/claude-usage/session-cost", "P", "LONG_PROMPT", "P_LONG")
        p.pop("haiku")  # older Haiku versions, not in task-cost
        self.assertEqual([p, long_prompt, p_long],
                         [family(tc.PRICES), tc.LONG_PROMPT, family(tc.PRICES_LONG)])

    def test_only_issues_with_a_pass(self):
        t = tc.tasks_of([pr(1, "HOM-1"), pr(2, "HOM-2", comments=(FAIL,)),
                         pr(3, "HOM-2", comments=()), pr(4, "HOM-3", comments=(FAIL, PASS))])
        self.assertEqual(sorted(t), ["HOM-1", "HOM-3"])

    def test_orca_pass_counts_second_review_marker_does_not(self):
        t = tc.tasks_of([pr(1, "HOM-1", comments=(ORCA_PASS,)),
                         pr(2, "HOM-2", comments=("<!-- orca-pr-review-b run=o sha=a verdict=pass -->",))])
        self.assertEqual(sorted(t), ["HOM-1"])

    def test_orca_issue_field_branch_pr_field_pr_line(self):
        self.assertEqual(tc.orca_issue(orca("o", issue="HOM-3", branch="x/hom-4-a"), {}), "HOM-3")
        self.assertEqual(tc.orca_issue(orca("o", branch="x/hom-4-a"), {}), "HOM-4")
        self.assertEqual(tc.orca_issue(orca("o", pr=12), {12: "HOM-9"}), "HOM-9")
        self.assertEqual(tc.orca_issue(orca("o", pr="12"), {12: "HOM-9"}), "HOM-9")
        self.assertEqual(tc.orca_issue(orca("o", task="PR: #12"), {12: "HOM-9"}), "HOM-9")
        self.assertIsNone(tc.orca_issue(orca("o", pr=13), {12: "HOM-9"}))

    def test_orca_usage_per_step_model(self):
        m = tc.orca_usage(orca("o", steps=[step(), step("second", model="sonnet", cost=0.1)]))
        self.assertEqual(m["claude-opus-5-5"], {"input": 100, "output": 100, "cache_read": 700,
                                                "cache_write": 200, "usd": 0.5, "unpriced": 0})
        self.assertEqual(m["claude-sonnet-5-5"]["usd"], 0.1)

    def test_orca_usage_of_old_steps_uses_run_totals_once(self):
        m = tc.orca_usage(orca("o", steps=[step(cost=0.1, model="sonnet", tokens=None),
                                           step(tokens=None)]))
        self.assertEqual((m["claude-opus-5-5"]["input"], m["claude-opus-5-5"]["output"]), (1000, 100))
        self.assertEqual(m["claude-sonnet-5-5"]["input"], 0)
        self.assertEqual(tc.orca_usage(orca("o", steps=[])), {})

    def test_orca_limit_stop_only_without_a_verdict(self):
        stopped = orca("o", status="failed", taken=("review.failed->failed",),
                       steps=[step(status="failed", summary="You've hit your session limit")])
        self.assertTrue(tc.orca_limit_stop(stopped))
        quoted = dict(stopped, graphState={"taken": ["verdict.false->failed"]})
        self.assertFalse(tc.orca_limit_stop(quoted))
        self.assertFalse(tc.orca_limit_stop(dict(stopped, status="done")))

    def test_orca_runs_reads_the_registry_through_rejestr(self):
        with tempfile.TemporaryDirectory() as d:
            with open(os.path.join(d, "abcdef.json"), "w") as f:
                json.dump(orca("abcdef"), f)
            with mock.patch.object(tc, "REJESTR", os.path.join(REPO_ROOT, "scripts/orca/rejestr.py")), \
                    mock.patch.dict(os.environ, {"ORCA_RUNS_DIR": d, "ORCA_REJESTR_URL": ""}):
                self.assertEqual([r["id"] for r in tc.orca_runs()], ["abcdef"])
        with mock.patch.object(tc, "REJESTR", "/nonexistent/rejestr.py"):
            with self.assertRaises(RuntimeError):
                tc.orca_runs()

def obs(oid, env="ct103", trace="t", tags=(), cwd="", branch="", usd=1.0, start="2026-11-12T10:00:00Z",
        model="claude-opus-5-5", session=None, usage=None):
    """One GENERATION observation of the Langfuse v2 API."""
    return {"id": oid, "traceId": trace, "environment": env, "tags": list(tags),
            "metadata": {"cwd": cwd, "gitBranch": branch}, "model": model, "totalCost": usd,
            "startTime": start, "sessionId": session, "usageDetails": usage or {"input": 100}}


class Dedupe(unittest.TestCase):
    def test_run_seen_as_orca_and_ct104_counts_once(self):
        # HOM-1538 A2: the agent step is in Langfuse as "orca", its transcript as "ct104".
        rid = "11111111-2222-3333-4444-555555555555"
        tree = "/home/dev/orca/workspaces/homelab/pr-review-7"
        runs = [dict(orca(rid), worktree=tree),
                dict(orca("not-imported"), worktree=tree + "0")]
        step_cost = obs("a", env="orca", trace=rid.replace("-", ""), tags=["ct104", "orca"])
        same = obs("b", env="ct104", cwd=tree + "/sub")
        kept, dropped = tc.dedupe([step_cost, same,
                                   obs("c", env="ct104", cwd=tree + "0"),  # run without orca cost
                                   obs("d", env="ct104", cwd="/home/dev/.orca/bots/x"),
                                   obs("e", env="default", tags=["ct104"], cwd=tree),  # pre HOM-1007
                                   obs("c", env="ct104", cwd=tree + "0")], runs)  # resent id
        self.assertEqual([o["id"] for o in kept], ["a", "c", "d"])
        self.assertEqual([o["id"] for o in dropped], ["b", "e"])


class Build(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        proj = os.path.join(self.tmp.name, "projects", "p")
        os.makedirs(proj)
        with open(os.path.join(proj, "s.jsonl"), "w") as f:
            f.write(tline("2026-11-12T10:00:00Z", "m1", branch="pawellinkshell/hom-5-a",
                          inp=1_000_000, out=100_000, session="s1"))
            f.write(tline("2026-11-12T10:00:00Z", "m1", branch="pawellinkshell/hom-5-a",
                          inp=1_000_000, out=100_000, session="s1"))  # same message again
            f.write(tline("2026-11-12T11:00:00Z", "m2", branch="pawellinkshell/hom-5-a",
                          model="claude-fable-5-2", w1h=1_000_000, session="s2"))
            f.write(tline("2026-11-12T11:00:00Z", "m3", branch="main", out=1_000_000))
            f.write(tline("2026-10-01T11:00:00Z", "m4", branch="main", out=1_000_000))  # old
            f.write(tline("2026-11-12T11:00:00Z", "m5", branch="pawellinkshell/hom-8-z",
                          out=1_000_000))  # issue without a PASS PR
        self.prs = [pr(50, "HOM-5", files=("deploy/media/a", "deploy/media/b", "docs/x.md")),
                    pr(51, "HOM-6", files=("scripts/agent/x",)),
                    pr(52, "HOM-8", comments=(FAIL,))]
        self.orca = [
            orca("a1", branch="pawellinkshell/hom-5-a", status="failed", steps=[step(), step()]),
            orca("a2", issue="HOM-5"),
            orca("a3", pr=50, status="failed", taken=("review.failed->failed",),
                 steps=[step(status="failed", cost=0.0, summary="You've hit your 5-hour limit")]),
            orca("a4", issue="HOM-5", status="cancelled"),
            orca("b1", branch="other", task="PR: #51\nHead: x", workflow="homelab-pr"),
            orca("c1", branch="main", cost=2.0),
            orca("c2", branch="main", cost=9.0, created="2026-10-01T00:00:00Z"),
        ]
        self.ledger = os.path.join(self.tmp.name, "z.jsonl")
        with open(self.ledger, "w") as f:
            for typ, issue in (("CI_FAILED", "HOM-5"), ("verification.ci.failed", "HOM-5"),
                               ("CI_FAILED", "HOM-6"), ("REVIEW_FAIL", "HOM-5")):
                f.write(json.dumps({"type": typ, "issue": issue}) + "\n")
        self.usage = os.path.join(self.tmp.name, "usage.json")
        with open(self.usage, "w") as f:
            json.dump({"limit_tydzien": "50% · odnowienie czw 26.11 15:00"}, f)

    def tearDown(self):
        self.tmp.cleanup()

    def build(self):
        registry = (mock.patch.object(tc, "orca_runs", side_effect=RuntimeError("rejestr exit 1"))
                    if self.orca is None else mock.patch.object(tc, "orca_runs", return_value=self.orca))
        with mock.patch.object(tc, "PROJECTS", os.path.join(self.tmp.name, "projects")), \
                mock.patch.object(tc, "merged_prs", return_value=self.prs), registry:
            return tc.build(NOW, 7, ledger=self.ledger, usage_json=self.usage)

    def test_task_metrics(self):
        d = self.build()
        tasks = {t["issue"]: t for t in d["tasks"]}
        self.assertEqual(sorted(tasks), ["HOM-5", "HOM-6"])
        t = tasks["HOM-5"]
        self.assertEqual(t["type"], "usługi")
        self.assertEqual(t["sessions"], 2)
        self.assertEqual(t["runs"], 4)
        self.assertEqual(t["review_rounds"], 2)  # limit stop and cancelled run are not rounds
        self.assertEqual(t["retries"], 4)  # failed, limit stop, cancelled, one repeated step
        # CT 103: opus 1M in + 0.1M out = 4 + 2; fable 1M 1 h write = 16; CT 104: 4 steps x 0.5.
        self.assertAlmostEqual(t["usd_ct103"], 22.0)
        self.assertAlmostEqual(t["usd_cezar"], 2.0)
        self.assertEqual(t["model"], "claude-fable-5-2")
        self.assertEqual(t["tokens"]["input"], 1_000_000 + 5 * 100)
        self.assertEqual(t["tokens"]["cache_read"], 5 * 700)
        self.assertEqual(t["tokens"]["cache_write"], 1_000_000 + 5 * 200)
        self.assertEqual(tasks["HOM-6"]["runs"], 1)
        self.assertEqual(tasks["HOM-6"]["type"], "agenci")

    def test_registry_down_fails(self):
        self.orca = None
        with self.assertRaisesRegex(RuntimeError, "rejestr"):
            self.build()

    def test_ci_share_limit_and_why(self):
        d = self.build()
        t = {x["issue"]: x for x in d["tasks"]}
        self.assertEqual(t["HOM-5"]["ci_reruns"], 2)
        self.assertEqual(t["HOM-6"]["ci_reruns"], 1)
        total = sum(x["usd"] for x in d["tasks"]) + d["unattributed"]["ct103_usd"] \
            + d["unattributed"]["cezar_usd"]
        self.assertAlmostEqual(t["HOM-5"]["share_pct"], 100 * t["HOM-5"]["usd"] / total, delta=0.1)
        self.assertAlmostEqual(t["HOM-5"]["limit_week_pct"], t["HOM-5"]["share_pct"] / 2, delta=0.1)
        self.assertIn("2 czerwone CI", t["HOM-5"]["why"])
        top = d["summary"]["top"][0]
        self.assertEqual((top["ci_reruns"], top["why"]), (2, t["HOM-5"]["why"]))

    def test_missing_ledger_and_usage(self):
        self.ledger, self.usage = "/nonexistent/a", "/nonexistent/b"
        t = self.build()["tasks"][0]
        self.assertEqual(t["ci_reruns"], 0)
        self.assertIsNone(t["limit_week_pct"])

    def test_summary_and_unattributed(self):
        d = self.build()
        s = d["summary"]
        self.assertEqual(s["tasks"], 2)
        self.assertEqual(s["top"][0]["issue"], "HOM-5")
        self.assertEqual(set(s["by_type"]), {"usługi", "agenci"})
        self.assertIn("claude-opus-5-5", s["by_model"])
        u = d["unattributed"]
        self.assertEqual(u["cezar_runs"], 1)  # c2 is older than the window
        self.assertEqual(u["cezar_usd"], 2.0)
        self.assertEqual(u["ct103_tokens"], 1_000_000)  # m3 only; m4 too old; m5 has an issue

    def test_note_says_estimate(self):
        self.assertIn("szacunek", self.build()["note"])


class MergedPrs(unittest.TestCase):
    def pr(self, n, merged):
        return {"number": n, "mergedAt": merged}

    def test_day_by_day_dedupe_and_cutoff(self):
        days = []
        data = {dt.date(2026, 11, 12): [self.pr(1, "2026-11-12T08:00:00Z"), self.pr(2, "2026-11-12T23:30:00Z")],
                dt.date(2026, 11, 13): [self.pr(2, "2026-11-12T23:30:00Z"), self.pr(3, "2026-11-13T09:00:00Z")]}

        def fetch(day):
            days.append(day)
            return data.get(day, [])
        since = dt.datetime(2026, 11, 12, 9, 0, tzinfo=dt.timezone.utc)
        got = tc.merged_prs(since, NOW, fetch=fetch)
        self.assertEqual(days, [dt.date(2026, 11, 12), dt.date(2026, 11, 13)])
        self.assertEqual([p["number"] for p in got], [2, 3])

    def test_retry_then_fail(self):
        bad = mock.Mock(returncode=1, stderr="HTTP 504: 504 Gateway Timeout", stdout="")
        good = mock.Mock(returncode=0, stderr="", stdout='[{"number": 7}]')
        sleeps = []
        with mock.patch.object(tc.subprocess, "run", side_effect=[bad, bad, good]):
            self.assertEqual(tc.gh_merged_on(dt.date(2026, 11, 13), sleep=sleeps.append), [{"number": 7}])
        self.assertEqual(sleeps, [15, 30])
        with mock.patch.object(tc.subprocess, "run", return_value=bad):
            with self.assertRaisesRegex(RuntimeError, "504"):
                tc.gh_merged_on(dt.date(2026, 11, 13), tries=2, sleep=lambda s: None)


if __name__ == "__main__":
    unittest.main()
