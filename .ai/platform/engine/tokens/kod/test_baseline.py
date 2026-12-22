"""Tests of .ai/platform/engine/tokens/kod/baseline.py (HOM-694): python3 .ai/platform/engine/tokens/kod/test_baseline.py"""
import csv
import importlib.util
import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stdout

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("baseline", os.path.join(HERE, "baseline.py"))
b = importlib.util.module_from_spec(spec)
spec.loader.exec_module(b)


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        f.write(text)


def read(path):
    with open(path) as f:
        return f.read()


def stream(model="claude-opus-5-5", tools=2, cost=0.5, is_error=False, thinking=30):
    lines = [{"type": "system", "subtype": "init"}]
    for i in range(tools):
        lines.append({"type": "assistant", "message": {"id": "m%d" % i, "model": model, "content": [
            {"type": "text", "text": "SECRET-PROMPT-TEXT"},
            {"type": "tool_use", "id": "t%d" % i, "name": "Bash", "input": {"command": "ls"}}]}})
    lines.append({"type": "result", "is_error": is_error, "num_turns": tools + 1,
                  "total_cost_usd": cost, "result": "SECRET-ANSWER",
                  "usage": {"input_tokens": 10, "cache_read_input_tokens": 1000,
                            "cache_creation_input_tokens": 200, "output_tokens": 50,
                            "output_tokens_details": {"thinking_tokens": thinking}},
                  "modelUsage": {model: {"costUSD": cost, "thinkingTokens": thinking}}})
    return "\n".join(json.dumps(x) for x in lines) + "\nnot json\n"


class Baseline(unittest.TestCase):
    def test_usd_haiku_depends_on_prompt_length(self):
        # HOM-751: cache counts toward the 100,000-token threshold.
        u = {"input_tokens": 1, "cache_read_input_tokens": 99_999, "output_tokens": 1000}
        self.assertAlmostEqual(b.tc.request_usd("claude-haiku-5-5", u), (0.1 + 99_999 * 0.01 + 500) / 1e6, places=9)
        u["input_tokens"] = 2
        self.assertAlmostEqual(b.tc.request_usd("claude-haiku-5-5", u), (1 + 99_999 * 0.05 + 2500) / 1e6, places=9)

    def test_advisor_turn_prices_every_iteration(self):
        # HOM-1081 A2: per request price and 5 min / 1 h split; advisor tokens and cost counted
        # under the advisor model.
        def it(kind, inp, out, cr, w1h, w5m, **kw):
            return dict(type=kind, input_tokens=inp, output_tokens=out, cache_read_input_tokens=cr,
                        cache_creation_input_tokens=w1h + w5m,
                        cache_creation={"ephemeral_1h_input_tokens": w1h, "ephemeral_5m_input_tokens": w5m}, **kw)
        u = it("message", 2000, 2000, 120_000, 1000, 1000)
        u["cache_creation"] = {"ephemeral_1h_input_tokens": 1000, "ephemeral_5m_input_tokens": 0}
        u["iterations"] = [it("message", 1000, 1000, 60_000, 1000, 0),
                           it("advisor_message", 70_000, 3000, 0, 0, 0, model="claude-opus-5-5"),
                           it("message", 1000, 1000, 60_000, 0, 1000)]
        main = (2000 * 0.1 + 2000 * 0.5 + 120_000 * 0.01 + 1000 * 0.2 + 1000 * 0.125) / 1e6
        line = {"type": "assistant", "requestId": "r1", "timestamp": "2026-11-26T10:00:00Z",
                "message": {"id": "m1", "model": "claude-haiku-5-5", "usage": u}}
        with tempfile.TemporaryDirectory() as d:
            write(os.path.join(d, "p", "s.jsonl"), (json.dumps(line) + chr(10)) * 2)
            row, = b.transcript_rows(d)
        self.assertEqual((row["requests"], row["input"], row["output"], row["cache_read"], row["cache_write"]),
                         (1, 72_000, 5000, 120_000, 2000))
        self.assertAlmostEqual(row["cost_usd"], main + 0.34, places=6)
        self.assertEqual(row["models"], "claude-haiku-5-5:%.4f;claude-opus-5-5:0.3400" % main)

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.d = self.tmp.name
        self.runs = os.path.join(self.d, "runs")
        self.git = os.path.join(self.d, "git")
        run = {"id": "aaaaaaaaaaaa", "workflow": "homelab-pr", "status": "done", "end": "ok",
               "createdAt": "2026-11-26T10:00:00Z", "costUsd": 0.9,
               "steps": [{"id": "implement", "type": "agent", "outputs": {"model": "opus", "costUsd": 0.3}},
                         {"id": "implement", "type": "agent", "outputs": {"model": "opus", "costUsd": 0.5}},
                         {"id": "pr-text", "type": "agent", "outputs": {"model": "sonnet", "costUsd": 0.1}},
                         {"id": "checks", "type": "check"}]}
        write(os.path.join(self.runs, "aaaaaaaaaaaa.json"), json.dumps(run))
        write(os.path.join(self.runs, "bbbbbbbbbbbb.json"), json.dumps(
            {"id": "bbbbbbbbbbbb", "workflow": "pr-review", "status": "failed", "end": "failed",
             "costUsd": 0.7, "createdAt": "2026-11-26T11:00:00Z",
             "steps": [{"id": "review-opus", "type": "agent", "outputs": {"model": "opus"}}]}))
        wt = os.path.join(self.git, "worktrees", "hom-1-aaaaaa", "orca")
        write(os.path.join(wt, "aaaaaaaaaaaa-implement.result"), stream(cost=0.5))
        write(os.path.join(wt, "aaaaaaaaaaaa-pr-text.result"), stream("claude-sonnet-5-5", 1, 0.1))
        write(os.path.join(self.git, "worktrees", "pr-review-cccccc", "orca",
                           "cccccccccccc-review-opus.result"), stream(cost=0.6, is_error=True))

    def tearDown(self):
        self.tmp.cleanup()

    def rows(self):
        return {r["run_id"]: r for r in b.orca_rows(self.runs, b.index_results([self.git]))}

    def test_orca_run_sums_steps_and_counts_retries(self):
        r = self.rows()["aaaaaaaaaaaa"]
        self.assertEqual((r["agent_steps"], r["steps_with_usage"], r["retries"]), (3, 2, 1))
        self.assertEqual((r["tool_calls"], r["requests"], r["turns"]), (3, 3, 5))
        self.assertEqual((r["cache_read"], r["cache_write"], r["output"], r["thinking"]),
                         (2000, 400, 100, 60))
        self.assertEqual((r["model"], r["success"], r["cost_usd"]), ("opus+sonnet", 1, 0.9))

    def test_run_without_step_file_keeps_model_and_registry_cost(self):
        r = self.rows()["bbbbbbbbbbbb"]
        self.assertEqual((r["model"], r["success"], r["steps_with_usage"], r["cost_usd"]),
                         ("opus", 0, 0, 0.7))

    def test_step_file_without_registry_entry_is_a_row(self):
        r = self.rows()["cccccccccccc"]
        self.assertEqual((r["source"], r["workflow"], r["success"], r["cost_usd"]),
                         ("orca-file", "pr-review", 0, 0.6))

    def test_missing_cost_is_unknown_not_zero(self):
        # HOM-2009 A4: null in the registry, null in a result file and a model without a price.
        write(os.path.join(self.runs, "dddddddddddd.json"), json.dumps(
            {"id": "dddddddddddd", "workflow": "pr-review", "status": "done", "end": "ok", "costUsd": None,
             "createdAt": "2026-11-26T11:00:00Z",
             "steps": [{"id": "review", "type": "agent", "outputs": {"model": "opus", "costUsd": None}}]}))
        write(os.path.join(self.git, "worktrees", "pr-review-eeeeee", "orca",
                           "eeeeeeeeeeee-review-opus.result"), stream(cost=None))
        rows = self.rows()
        self.assertEqual([rows[k * 12]["cost_usd"] for k in "de"], [None, None])
        line = {"type": "assistant", "requestId": "r1", "timestamp": "2026-11-26T10:00:00Z",
                "message": {"id": "m1", "model": "claude-new-9", "usage": {"input_tokens": 5}}}
        write(os.path.join(self.d, "proj", "p", "s.jsonl"), json.dumps(line))
        [row] = b.transcript_rows(os.path.join(self.d, "proj"))
        self.assertEqual((row["cost_usd"], row["models"]), (None, "claude-new-9:unknown"))
        with redirect_stdout(io.StringIO()) as s:
            b.main(["--runs", self.runs, "--results", self.git])
        self.assertIn("without cost)", s.getvalue())

    def test_percentiles_nearest_rank(self):
        self.assertEqual(b.pct([5, 1, 3, 2, 4], 90), 5)
        self.assertEqual(b.pct(list(range(1, 11)), 90), 9)
        self.assertEqual(b.median([4, 1, 3, 2]), 2.5)
        self.assertEqual(b.pct([], 90), 0)

    def test_transcripts_dedupe_requests_and_never_keep_text(self):
        u = {"input_tokens": 1, "cache_read_input_tokens": 1000, "cache_creation_input_tokens": 0,
             "output_tokens": 10}
        lines = [{"type": "user", "message": {"content": "Session HOM-5 · impl · #1 SECRET"}},
                 {"type": "assistant", "requestId": "r1", "timestamp": "2026-11-20T00:00:00Z",
                  "message": {"id": "m1", "model": "claude-opus-5-5", "usage": u,
                              "content": [{"type": "tool_use", "id": "t1"}]}},
                 {"type": "assistant", "requestId": "r1",
                  "message": {"id": "m1", "model": "claude-opus-5-5", "usage": u,
                              "content": [{"type": "tool_use", "id": "t2"}]}}]
        write(os.path.join(self.d, "proj", "p", "s1.jsonl"), "\n".join(json.dumps(x) for x in lines))
        [r] = b.transcript_rows(os.path.join(self.d, "proj"))
        self.assertEqual((r["workflow"], r["requests"], r["tool_calls"], r["cache_read"]),
                         ("handoff", 1, 2, 1000))
        self.assertAlmostEqual(r["cost_usd"], (1 * 4 + 10 * 20 + 1000 * 0.2) / 1e6)
        self.assertNotIn("SECRET", json.dumps(r))

    def test_outputs_are_deterministic_and_text_free(self):
        out = []
        for i in range(2):
            c, j = os.path.join(self.d, "o%d.csv" % i), os.path.join(self.d, "o%d.json" % i)
            with redirect_stdout(io.StringIO()) as s:
                b.main(["--runs", self.runs, "--results", self.git, "--csv", c, "--json", j])
            out.append((read(c), read(j), s.getvalue()))
        self.assertEqual(out[0], out[1])
        self.assertNotIn("SECRET", out[0][0] + out[0][1])
        rows = list(csv.DictReader(io.StringIO(out[0][0])))
        self.assertEqual([r["run_id"] for r in rows], ["aaaaaaaaaaaa", "bbbbbbbbbbbb", "cccccccccccc"])
        self.assertIn("| orca | homelab-pr | opus+sonnet | 1 | 100% |", out[0][2])



if __name__ == "__main__":
    unittest.main()
