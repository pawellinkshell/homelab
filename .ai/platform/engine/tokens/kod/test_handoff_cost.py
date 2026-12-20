#!/usr/bin/env python3
"""Tests for .ai/platform/engine/tokens/kod/handoff-cost (HOM-343) on fixture transcripts."""
import contextlib
import importlib.util
import io
import json
import tempfile
import unittest
from importlib.machinery import SourceFileLoader
from pathlib import Path
from unittest import mock
import atexit
import shutil


def _mkdtemp():  # HOM-848: a temp dir of this test module, removed when the process exits
    d = tempfile.mkdtemp()
    atexit.register(shutil.rmtree, d, True)
    return d


PATH = str(Path(__file__).resolve().with_name("handoff-cost"))
_loader = SourceFileLoader("handoff_cost", PATH)
hc = importlib.util.module_from_spec(importlib.util.spec_from_loader("handoff_cost", _loader))
_loader.exec_module(hc)

OPUS = "claude-opus-5-5"


def user(sid, text):
    return {"type": "user", "sessionId": sid, "message": {"role": "user", "content": text}}


def call(sid, n, ts, out_tokens, model=OPUS):
    return {"type": "assistant", "sessionId": sid, "requestId": f"r{n}", "timestamp": ts,
            "message": {"id": f"m{sid}{n}", "model": model,
                        "usage": {"output_tokens": out_tokens}}}


class HandoffCostTest(unittest.TestCase):
    def setUp(self):
        self.dir = Path(_mkdtemp())
        lines = [user("a", "Session HOM-9 · research · #1: research work on HOM-9 ...\n\n"
                      "Issue state, collected by handoff at ...")]
        lines += [call("a", i, f"2026-11-18T10:{i:02d}:00Z", 1000) for i in range(12)]
        lines.append(call("a", 0, "2026-11-18T10:00:00Z", 1000))   # duplicate line: counted once
        lines += [user("b", "hello, owner chat"), call("b", 0, "2026-11-18T09:00:00Z", 5000)]
        lines += [user("c", [{"type": "text", "text": "Session HOM-8 · deploy · #2: x"}]),
                  call("c", 0, "2026-11-10T09:00:00Z", 1000, "claude-sonnet-5-5")]
        (self.dir / "p").mkdir()
        (self.dir / "p" / "s.jsonl").write_text(
            "\n".join(json.dumps(l) for l in lines) + "\nnot json\n")
        sub = self.dir / "p" / "a" / "subagents"
        sub.mkdir(parents=True)
        (sub / "x.jsonl").write_text(json.dumps(call("a", 99, "2026-11-18T11:00:00Z", 10**6)) + "\n")

    def rows(self, since, until):
        return hc.build(hc.sessions(str(self.dir), hc.task_cost().line_cost), since, until)

    def test_first_calls_share_and_filters(self):
        rows = self.rows("2026-11-18", "2026-11-25")
        self.assertEqual(len(rows), 1)  # owner chat, subagent and the earlier session are out
        r = rows[0]
        self.assertEqual((r["issue"], r["domain"], r["model"], r["calls"]),
                         ("HOM-9", "research", "opus", 12))
        self.assertTrue(r["state_block"])
        self.assertAlmostEqual(r["usd"], 12 * 1000 * 20 / 1e6)
        rep = hc.report(rows, 10)
        self.assertAlmostEqual(rep["all"]["first_share"], 10 / 12, places=3)
        self.assertEqual(rep["state_block=True"]["sessions"], 1)

    def test_tokens_to_first_change(self):
        # HOM-381: tokens of the calls up to the first Edit/Write; the edit block can sit on a
        # later line of the same message (one line per content block, usage repeated)
        lines = [user("d", "Session HOM-7 · impl · #1: x\n\nBounded Context (HOM-381): Obszar/paperless")]
        for i in range(4):
            c = call("d", i, f"2026-11-20T10:0{i}:00Z", 100)
            c["message"]["usage"]["cache_read_input_tokens"] = 1000
            lines.append(c)
        edit = call("d", 2, "2026-11-20T10:02:00Z", 100)
        edit["message"]["content"] = [{"type": "tool_use", "name": "Edit", "input": {}}]
        lines.append(edit)
        lines += [user("e", "Session HOM-7 · impl · #2: x"), call("e", 0, "2026-11-20T11:00:00Z", 50)]
        (self.dir / "p" / "d.jsonl").write_text("\n".join(json.dumps(l) for l in lines) + "\n")
        rows = {r["session"]: r for r in self.rows("2026-11-20", "2026-11-21")}
        self.assertEqual((rows["d"]["change_tokens"], rows["d"]["change_calls"]), (3 * 1100, 3))
        self.assertTrue(rows["d"]["bounded"])
        self.assertIsNone(rows["e"]["change_tokens"])  # no edit
        self.assertFalse(rows["e"]["bounded"])
        rep = hc.report(list(rows.values()), 10)
        self.assertEqual(rep["bounded=True"]["change_tokens_mean"], 3300)

    def test_transcript_with_advisor_turn_fills_token_column(self):
        # HOM-1095 A1: handoff-cost reads a transcript file; the first edit's token column adds the advisor.
        adv = call("e", 0, "2026-11-18T10:00:00Z", 30)
        adv["message"]["usage"] = {"input_tokens": 20, "output_tokens": 30, "cache_read_input_tokens": 9000,
                                   "iterations": [{"type": "message", "input_tokens": 10, "output_tokens": 10},
                                                  {"type": "advisor_message", "model": OPUS,
                                                   "input_tokens": 7000, "output_tokens": 300},
                                                  {"type": "message", "input_tokens": 10, "output_tokens": 20}]}
        adv["message"]["content"] = [{"type": "tool_use", "name": "Edit", "input": {}}]
        d = Path(_mkdtemp())
        (d / "p").mkdir()
        (d / "p" / "e.jsonl").write_text("\n".join(json.dumps(l) for l in [
            user("e", "Session HOM-6 · impl · #1: x\n\nBounded Context (HOM-381): Obszar/paperless"), adv]) + "\n")
        rows = hc.build(hc.sessions(str(d), hc.task_cost().line_cost), "2026-11-18", "2026-11-25")
        self.assertEqual(rows[0]["change_tokens"], 9050 + 7300)
        self.assertEqual(rows[0]["unpriced_requests"], 0)

    def test_tokens_count_advisor_iterations(self):
        # HOM-1095 A1: the token column adds the advisor iterations the top level leaves out.
        u = {"input_tokens": 20, "output_tokens": 30, "cache_read_input_tokens": 9000, "iterations": [
            {"type": "message", "input_tokens": 10, "output_tokens": 10, "cache_read_input_tokens": 4500},
            {"type": "advisor_message", "model": OPUS, "input_tokens": 7000, "output_tokens": 300},
            {"type": "message", "input_tokens": 10, "output_tokens": 20, "cache_read_input_tokens": 4500}]}
        self.assertEqual(hc.tokens(u), 9050 + 7300)

    def test_unpriced_advisor_keeps_priced_requests_and_says_incomplete(self):
        # HOM-1081 (review B5): an advisor without a price must not zero the whole reply silently
        c = call("f", 0, "2026-11-22T10:00:00Z", 1000)
        c["message"]["usage"]["iterations"] = [
            {"type": "message", "output_tokens": 1000},
            {"type": "advisor_message", "model": "claude-new-9", "output_tokens": 500}]
        lines = [user("f", "Session HOM-6 · impl · #1: x"), c]
        (self.dir / "p" / "f.jsonl").write_text("\n".join(json.dumps(l) for l in lines) + "\n")

        def run(*args):
            out = io.StringIO()
            with mock.patch.object(hc, "PROJECTS", str(self.dir)), contextlib.redirect_stdout(out):
                hc.main(["--since", "2026-11-22", "--until", "2026-11-23", *args])
            return out.getvalue()

        rep = json.loads(run("--json"))["groups"]["all"]
        self.assertEqual((rep["usd"], rep.get("unpriced_requests")), (0.02, 1))
        self.assertIn("INCOMPLETE: 1 request", run())
        self.assertIn("INCOMPLETE: 1 request", run("--sessions"))

    def test_list_content_prompt(self):
        rows = self.rows("2026-11-01", "2026-11-11")
        self.assertEqual([(r["issue"], r["domain"], r["model"]) for r in rows],
                         [("HOM-8", "deploy", "sonnet")])


if __name__ == "__main__":
    unittest.main()
