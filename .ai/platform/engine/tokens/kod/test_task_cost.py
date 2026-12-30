#!/usr/bin/env python3
"""Tests for task-cost (HOM-175). Run: python3 .ai/platform/engine/tokens/kod/test_task_cost.py"""
import ast
import datetime as dt
import importlib.machinery
import importlib.util
import io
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
PASS = "<!-- orca-pr-review run=r1 sha=abc verdict=pass -->"
FAIL = "<!-- orca-pr-review run=r0 sha=abb verdict=fail -->"
ORCA_PASS = "<!-- orca-pr-review run=o1 sha=abc verdict=pass -->"
REPO_ROOT = os.path.abspath(os.path.join(HERE, "..", "..", "..", "..", ".."))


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

    def test_prices_match_recorded_turns(self):
        # Real turns (2026-11-13): the recorded costUsd for the same tokens.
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

    def test_one_price_list(self):
        # HOM-2009 A1: no reader of the main path assigns a price table of its own.
        engine = ".ai/platform/engine/"
        for path in (engine + "tokens/kod/task-cost", engine + "tokens/kod/baseline.py",
                     engine + "tokens/kod/session-cost", engine + "tokens/kod/handoff-cost",
                     engine + "tokens/kod/claude-usage", engine + "langfuse/kod/langfuse-import",
                     engine + "langfuse/kod/langfuse-zrodla", engine + "orca/kod/silnik.py",
                     ".claude/hooks/cache-guard.py"):
            with open(os.path.join(REPO_ROOT, path), encoding="utf-8") as f:
                tree = ast.parse(f.read())
            for node in ast.walk(tree):
                if isinstance(node, ast.Dict) and any(
                        isinstance(k, ast.Constant) and str(k.value).startswith(("claude-", "gpt-"))
                        and isinstance(v, (ast.Tuple, ast.List, ast.Dict)) for k, v in zip(node.keys, node.values)):
                    self.fail("%s:%d has its own price table" % (path, node.lineno))
        self.assertEqual(os.path.basename(tc.PRICING_FILE), "pricing.yaml")

    def test_model_5_6_and_codex_come_from_pricing_yaml(self):
        # HOM-2009 A2, regression of PR #1557: the Codex prices moved, they did not change.
        u = {"input_tokens": 1_000_000, "output_tokens": 1_000_000, "cache_read_input_tokens": 1_000_000,
             "cache_creation": {"ephemeral_5m_input_tokens": 1_000_000, "ephemeral_1h_input_tokens": 1_000_000}}
        for model, usd in (("claude-opus-5-6", 4 + 20 + 0.2 + 5 + 8), ("claude-sonnet-5-6", 2 + 10 + 0.1 + 2.5 + 4),
                           ("gpt-6.2-sol", 2 + 10 + 0.1 + 2.5 + 5)):
            self.assertAlmostEqual(tc.line_usd(model, u, "2026-12-22"), usd, msg=model)
        self.assertEqual(tc.ORCA_MODELS["opus"], "claude-opus-5-6")

    def test_price_of_the_usage_day(self):
        # HOM-2009 A2: the newest entry not younger than the usage; older usage takes the first one.
        def entry(day, price):
            return dict({k: price for k in tc.PRICE_KEYS}, effective_date=day)
        table = {"models": {"m": [entry("2026-01-10", 1), entry("2026-02-10", 3)]}}
        with mock.patch.object(tc, "PRICING", table):
            for day, usd in (("2025-12-31", 1), ("2026-02-09T23:59:59Z", 1), ("2026-02-10T00:00:00Z", 3),
                             ("2026-05-01", 3), (None, 3)):
                self.assertEqual(tc.line_usd("m", {"input_tokens": 1_000_000}, day), usd, day)

    def test_unknown_model_or_missing_price_is_unknown(self):
        # HOM-2009 A3: None, never 0 and never the price of a similar model.
        u = {"input_tokens": 1000}
        for model in ("claude-opus-9-9", "claude-haiku-4-5", "opus", "", None):
            self.assertIsNone(tc.line_usd(model, u), model)
            self.assertIsNone(tc.line_usd_by_type(model, u), model)
        row = {k: 1 for k in tc.PRICE_KEYS}
        for broken in ({k: v for k, v in row.items() if k != "cache_read"}, dict(row, cache_read=None)):
            with mock.patch.object(tc, "PRICING", {"models": {"m": [dict(broken, effective_date="2026-01-01")]}}):
                self.assertIsNone(tc.line_usd("m", u))

    def test_pricing_dates_are_strings(self):
        days = [tc.PRICING["checked"]] + [e["effective_date"] for r in tc.PRICING["models"].values() for e in r]
        self.assertEqual({type(d) for d in days}, {str})
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "p.yaml")
            for checked, day in (("2026-12-22", "'2026-12-22'"), ("'2026-12-22'", "2026-12-22"),
                                 ("'22.12.2026'", "'2026-12-22'")):  # unquoted YAML dates parse as date
                with open(path, "w") as f:
                    f.write("checked: %s\nmodels: {m: [{effective_date: %s, input: 1}]}\n" % (checked, day))
                with self.assertRaises(ValueError):
                    tc.load_pricing(path)

    def test_old_check_of_the_prices_warns(self):
        checked = dt.date.fromisoformat(tc.PRICING["checked"])
        self.assertIsNone(tc.stale_pricing((checked + dt.timedelta(days=90)).isoformat()))
        self.assertIn("91 days ago", tc.stale_pricing((checked + dt.timedelta(days=91)).isoformat()))

    def test_observation_without_a_price_gets_it_at_read(self):
        # HOM-2009: 5.6 usage imported before pricing.yaml has no totalCost in Langfuse.
        def o(**kw):
            return dict({"startTime": "2026-12-22T10:00:00Z", "model": "claude-opus-5-6", "totalCost": None,
                         "usageDetails": {"input": 1_000_000, "cache_creation_input_tokens": 1_000_000},
                         "metadata": {"cache_write_5m": 1_000_000}}, **kw)
        self.assertAlmostEqual(tc.priced_at_read(o())["totalCost"], 4 + 5)
        for left in (o(totalCost=1.5), o(usageDetails={"total": 5}), o(model="claude-new-9"),
                     o(model="claude-haiku-5-5"), o(usageDetails={"input": 5, "advisor_input": 5})):
            self.assertEqual(tc.priced_at_read(left), left)

    def test_only_issues_with_a_pass(self):
        t = tc.tasks_of([pr(1, "HOM-1"), pr(2, "HOM-2", comments=(FAIL,)),
                         pr(3, "HOM-2", comments=()), pr(4, "HOM-3", comments=(FAIL, PASS))])
        self.assertEqual(sorted(t), ["HOM-1", "HOM-3"])

    def test_orca_pass_counts_second_review_marker_does_not(self):
        t = tc.tasks_of([pr(1, "HOM-1", comments=(ORCA_PASS,)),
                         pr(2, "HOM-2", comments=("<!-- orca-pr-review-b run=o sha=a verdict=pass -->",))])
        self.assertEqual(sorted(t), ["HOM-1"])

    def test_pass_marker_of_any_engine_name_counts(self):  # HOM-1664: old PR comments keep their engine name
        t = tc.tasks_of([pr(1, "HOM-1", comments=("<!-- abc-pr-review run=x sha=a verdict=pass -->",)),
                         pr(2, "HOM-2", comments=("<!-- abc-pr-review-b run=x sha=a verdict=pass -->",))])
        self.assertEqual(sorted(t), ["HOM-1"])

    def test_orca_issue_field_branch_pr_field_pr_line(self):
        self.assertEqual(tc.orca_issue(orca("o", issue="HOM-3", branch="x/hom-4-a"), {}), "HOM-3")
        self.assertEqual(tc.orca_issue(orca("o", branch="x/hom-4-a"), {}), "HOM-4")
        self.assertEqual(tc.orca_issue(orca("o", pr=12), {12: "HOM-9"}), "HOM-9")
        self.assertEqual(tc.orca_issue(orca("o", pr="12"), {12: "HOM-9"}), "HOM-9")
        self.assertEqual(tc.orca_issue(orca("o", task="PR: #12"), {12: "HOM-9"}), "HOM-9")
        self.assertIsNone(tc.orca_issue(orca("o", pr=13), {12: "HOM-9"}))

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
            with mock.patch.object(tc, "REJESTR", os.path.join(REPO_ROOT, ".ai/platform/engine/orca/kod/rejestr.py")), \
                    mock.patch.dict(os.environ, {"ORCA_RUNS_DIR": d, "ORCA_REJESTR_URL": "", "ZDALNIE_OSRELEASE": os.devnull}):  # not the laptop: rejestr.py refuses there (HOM-769)
                self.assertEqual([r["id"] for r in tc.orca_runs()], ["abcdef"])
        with mock.patch.object(tc, "REJESTR", "/nonexistent/rejestr.py"):
            with self.assertRaises(RuntimeError):
                tc.orca_runs()

    def test_rejestr_from_the_main_worktree(self):
        env = {k: v for k, v in os.environ.items() if k != "CU_REJESTR"}
        with mock.patch.dict(os.environ, dict(env, HOME="/h"), clear=True):
            m = importlib.util.module_from_spec(spec)
            loader.exec_module(m)
        self.assertEqual(m.REJESTR, "/h/homelab/.claude/worktrees/main-ro/.ai/platform/engine/orca/kod/rejestr.py")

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


class ModelName(unittest.TestCase):
    def test_model_name_is_read_from_either_field(self):
        # HOM-1538: the v2 API returns "model" today; "providedModelName" is its other name.
        named = dict(obs("a", model=None), providedModelName="claude-fable-5-2")
        per = tc.usage_of([named, obs("b")], {}, {}, NOW)
        self.assertEqual(sorted(per[None]["models"]), ["claude-fable-5-2", "claude-opus-5-5"])


class Build(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        tree = "/home/dev/orca/workspaces/homelab/pr-review-2"
        self.orca = [
            orca("a1", branch="pawellinkshell/hom-5-a", status="failed", steps=[step(), step()]),
            dict(orca("a2", issue="HOM-5"), worktree=tree),
            orca("a3", pr=50, status="failed", taken=("review.failed->failed",),
                 steps=[step(status="failed", cost=0.0, summary="You've hit your 5-hour limit")]),
            orca("a4", issue="HOM-5", status="cancelled"),
            orca("b1", branch="other", task="PR: #51\nHead: x", workflow="homelab-pr"),
            orca("c1", branch="main", cost=2.0),
            orca("c2", branch="main", cost=9.0, created="2026-10-01T00:00:00Z"),
        ]

        def step_obs(oid, run, usd, tags=()):
            return obs(oid, env="orca", trace=tc.trace_id(run), tags=tags, usd=usd,
                       usage={"input": 1000, "output": 100, "cache_read": 700, "cache_write": 200})
        self.observations = [
            obs("m1", branch="pawellinkshell/hom-5-a", session="s1", usd=6.0,
                usage={"input": 1_000_000, "output": 100_000}),
            obs("m2", env="laptop", tags=["HOM-5", "laptop"], session="s2", usd=16.0,
                model="claude-fable-5-2", usage={"cache_creation_input_tokens": 1_000_000}),
            obs("m3", branch="main", usd=20.0, usage={"output": 1_000_000}),
            obs("m5", branch="pawellinkshell/hom-8-z", usd=20.0),  # issue without a PASS PR
            obs("h1", branch="pawellinkshell/hom-5-a", session="s1", usd=1.0, start="2026-11-02T10:00:00Z"),
            obs("h2", env="wsl", tags=["HOM-2", "wsl"], usd=3.0, start="2026-11-03T10:00:00Z"),
            step_obs("a1-1", "a1", 0.5), step_obs("a1-2", "a1", 0.5), step_obs("a2-1", "a2", 0.5),
            step_obs("a4-1", "a4", 0.5), step_obs("b1-1", "b1", 0.5), step_obs("c1-1", "c1", 2.0),
            obs("twin", env="ct104", cwd=tree, usd=0.5),
        ]
        self.prs = [pr(50, "HOM-5", files=("deploy/media/a", "deploy/media/b", "docs/x.md")),
                    pr(51, "HOM-6", files=("scripts/agent/x",)),
                    pr(52, "HOM-8", comments=(FAIL,))]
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

    def reports(self):
        registry = (mock.patch.object(tc, "orca_runs", side_effect=RuntimeError("rejestr exit 1"))
                    if self.orca is None else mock.patch.object(tc, "orca_runs", return_value=self.orca))
        with mock.patch.object(tc, "langfuse_generations", return_value=self.observations), \
                mock.patch.object(tc, "merged_prs", return_value=self.prs), registry:
            return tc.build(NOW, 7, ledger=self.ledger, usage_json=self.usage)

    def build(self):
        return self.reports()[0]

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
        # HOM-1538 A1: the laptop counts, and the CT 104 twin of run a2 does not.
        self.assertEqual(t["by_source"], {"ct103": 7.0, "laptop": 16.0, "orca": 2.0})
        self.assertEqual((t["usd"], t["usd_ct103"], t["usd_ct104"], t["usd_window"]), (25.0, 7.0, 2.0, 24.0))
        self.assertEqual(t["model"], "claude-fable-5-2")
        self.assertEqual(t["tokens"], {"input": 1_000_000 + 100 + 4 * 100, "output": 100_000 + 4 * 100,
                                       "cache_read": 4 * 700, "cache_write": 1_000_000 + 4 * 200})
        self.assertEqual(tasks["HOM-6"]["runs"], 1)
        self.assertEqual(tasks["HOM-6"]["usd"], 0.5)  # issue from the PR of its run
        self.assertEqual(tasks["HOM-6"]["type"], "agenci")

    def test_tag_of_a_run_beats_its_pr_mapping(self):
        # HOM-1538 A1: a PR closing two issues must not move a run's cost away from its tag.
        self.observations.append(obs("b2", env="orca", trace=tc.trace_id("b1"), tags=["HOM-5"], usd=4.0))
        tasks = {t["issue"]: t for t in self.build()["tasks"]}
        self.assertEqual((tasks["HOM-5"]["usd"], tasks["HOM-6"]["usd"]), (29.0, 0.5))  # untagged b1-1 still follows its PR

    def test_window_sums_tasks_other_issues_and_unattributed(self):
        # HOM-1538 A4
        w = self.build()["window"]
        self.assertEqual((w["usd_tasks"], w["usd_other_issues"], w["usd_unattributed"]), (24.5, 20.0, 22.0))
        self.assertEqual(w["usd_total"], 66.5)
        self.assertEqual(w["by_source"], {"ct103": 46.0, "laptop": 16.0, "orca": 4.5})
        self.assertEqual(w["duplicates_usd"], 0.5)

    def test_history_holds_every_issue_with_its_total(self):
        # HOM-1538 A3: HOM-2 was worked on before the window and has no PR in it.
        h = self.reports()[1]
        tasks = {t["issue"]: t for t in h["tasks"]}
        self.assertEqual(sorted(tasks), ["HOM-2", "HOM-5", "HOM-6", "HOM-8"])
        self.assertEqual((tasks["HOM-2"]["usd"], tasks["HOM-2"]["by_source"]), (3.0, {"wsl": 3.0}))
        self.assertEqual(tasks["HOM-5"]["usd"], 25.0)
        self.assertEqual(tasks["HOM-5"]["first"], "2026-11-02T10:00:00Z")
        self.assertEqual(h["unattributed"]["by_source"], {"ct103": 20.0, "orca": 2.0})
        self.assertEqual(h["usd_total"], 70.5)

    def test_main_writes_both_files(self):
        # HOM-1538 A3
        out = os.path.join(self.tmp.name, "tasks.json")
        with mock.patch.object(tc, "build", return_value=({"days": 7}, {"tasks": []})):
            tc.main(["--out", out])
        with open(os.path.join(self.tmp.name, "tasks-all.json")) as f:
            self.assertEqual(json.load(f), {"tasks": []})
        with open(out) as f:
            self.assertEqual(json.load(f), {"days": 7})

    def test_registry_down_fails(self):
        self.orca = None
        with self.assertRaisesRegex(RuntimeError, "rejestr"):
            self.build()

    def test_ci_share_limit_and_why(self):
        d = self.build()
        t = {x["issue"]: x for x in d["tasks"]}
        self.assertEqual(t["HOM-5"]["ci_reruns"], 2)
        self.assertEqual(t["HOM-6"]["ci_reruns"], 1)
        # HOM-1538: the share is of the window (all sources), not of the listed tasks.
        self.assertAlmostEqual(t["HOM-5"]["share_pct"], 100 * 24.0 / 66.5, delta=0.1)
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
        self.assertEqual(u["ct104_runs"], 1)  # c2 is older than the window
        self.assertEqual(u["ct104_usd"], 2.0)
        self.assertEqual(u["ct103_tokens"], 1_000_000)  # m3 only; m5 has an issue
        self.assertEqual(u["by_source"], {"ct103": 20.0, "orca": 2.0})

    def test_note_says_estimate(self):
        self.assertIn("szacunek", self.build()["note"])


class Langfuse(unittest.TestCase):
    def test_reads_every_page_and_fails_loud(self):
        with tempfile.NamedTemporaryFile("w", delete=False) as f:
            f.write("LANGFUSE_PUBLIC_KEY=p\nLANGFUSE_SECRET_KEY=s\n")
        self.addCleanup(os.unlink, f.name)
        pages = [{"data": [{"id": "1"}], "meta": {"cursor": "c"}}, {"data": [{"id": "2"}], "meta": {}}]
        with mock.patch.object(tc, "LANGFUSE_KEYS", f.name), mock.patch.object(
                tc.urllib.request, "urlopen",
                side_effect=[io.BytesIO(json.dumps(p).encode()) for p in pages]) as urlopen:
            self.assertEqual(tc.langfuse_generations(), [{"id": "1"}, {"id": "2"}])
        self.assertIn("cursor=c", urlopen.call_args_list[1][0][0].full_url)
        with mock.patch.object(tc, "LANGFUSE_KEYS", "/nonexistent/k"):
            with self.assertRaisesRegex(RuntimeError, "Langfuse"):
                tc.langfuse_generations()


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
