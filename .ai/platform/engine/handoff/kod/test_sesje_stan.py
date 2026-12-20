#!/usr/bin/env python3
"""Tests for .ai/platform/engine/handoff/kod/sesje-stan with fake job dirs, transcripts and a fake claude (HOM-305)."""
import contextlib
import importlib.machinery
import importlib.util
import io
import json
import os
import tempfile
import time
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock
import atexit
import shutil


def _mkdtemp():  # HOM-848: a temp dir of this test module, removed when the process exits
    d = tempfile.mkdtemp()
    atexit.register(shutil.rmtree, d, True)
    return d


SCRIPT = Path(__file__).with_name("sesje-stan")


def load():
    loader = importlib.machinery.SourceFileLoader("sesje_stan", str(SCRIPT))
    spec = importlib.util.spec_from_loader("sesje_stan", loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod


def iso(t):
    return datetime.fromtimestamp(t, timezone.utc).isoformat().replace("+00:00", "Z")


class Rules(unittest.TestCase):
    def setUp(self):
        self.m = load()

    def test_limit_detail(self):
        st, _ = self.m.rules({"state": "blocked", "detail": "You've hit your 5-hour limit · resets 9pm"}, "", 5)
        self.assertEqual(st, "limit-or-error")

    def test_tool_output_with_limit_word_is_not_limit(self):
        tail = "● Bash(gh run list --limit 4)\n  ⎿ Linear API error: Label not on issue"
        self.assertIsNone(self.m.rules_tail(tail))

    def test_needs_ask(self):
        st, _ = self.m.rules({"state": "stopped", "needsAsk": {"text": "Scal PR #1"}}, "", 10)
        self.assertEqual(st, "asking-owner")

    def test_done_with_owner_text(self):
        st, _ = self.m.rules({"state": "done", "detail": "PR #311 green; owner-only merge"}, "", 10)
        self.assertEqual(st, "asking-owner")

    def test_done_plain(self):
        st, _ = self.m.rules({"state": "done", "detail": "replied OK", "output": {"result": "OK"}}, "", 10)
        self.assertEqual(st, "finished")

    def test_working_fresh_never_stops_even_with_final_words(self):
        tail = "● Archiwizuję sesję po raporcie.\n● Bash(claude stop abc)"
        st, _ = self.m.rules({"state": "working", "detail": "x"}, tail, 30)
        self.assertEqual(st, "working")

    def test_working_quiet_is_stalled(self):
        st, _ = self.m.rules({"state": "working", "detail": "Running ssh pve-op help"}, "● Bash(ssh pve-op help)", 3600)
        self.assertEqual(st, "stalled")

    def test_working_quiet_with_in_flight_task_is_working(self):
        h = {"state": "working", "inFlight": {"tasks": 1, "queued": 0}}
        st, _ = self.m.rules(h, "", 3600)
        self.assertEqual(st, "working")

    def test_working_quiet_with_final_report(self):
        tail = "● HOM-1 gotowe. Kończę sesję.\n● Bash(claude stop abc)\n  ⎿ claude: command not found"
        st, _ = self.m.rules({"state": "working"}, tail, 3600)
        self.assertEqual(st, "finished")

    def test_working_without_transcript_is_uncertain(self):
        st, _ = self.m.rules({"state": "working", "detail": "x"}, "", None)
        self.assertEqual(st, "uncertain")

    def test_blocked_without_report_is_uncertain(self):
        st, _ = self.m.rules({"state": "blocked", "detail": "checking"}, "● Bash(ls)", 60)
        self.assertEqual(st, "uncertain")


class Listing(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(_mkdtemp())
        self.jobs = self.tmp / "jobs"
        self.now = time.time()
        live = [{"id": "aaaa1111", "kind": "background", "name": "HOM-1 · impl · #1", "state": "working"},
                {"id": "bbbb2222", "kind": "background", "name": "HOM-2 · ops · #1", "state": "done"},
                {"id": "cccc3333", "kind": "background", "name": "HOM-3 · impl · #1", "state": "working"},
                {"sessionId": "dddd", "kind": "interactive", "name": "homelab-ea"}]
        fake = self.tmp / "claude"
        fake.write_text("#!/bin/sh\ncat <<'EOF'\n" + json.dumps(live) + "\nEOF\n")
        fake.chmod(0o755)
        self.job("aaaa1111", {"state": "working", "detail": "running tests"}, self.now - 60, "● Bash(pytest)")
        self.job("bbbb2222", {"state": "done", "detail": "PR #9 czeka na Twój merge"}, self.now - 7200,
                 "● Raport. Zamykam sesję.")
        self.job("cccc3333", {"state": "working", "detail": "Running ssh pve-op help"}, self.now - 3600,
                 "● Bash(ssh pve-op help)")
        env = {"SESJE_CLAUDE": str(fake), "SESJE_JOBS": str(self.jobs)}
        with mock.patch.dict(os.environ, env):
            self.m = load()

    def job(self, sid, state, last_t, text):
        d = self.jobs / sid
        d.mkdir(parents=True)
        tr = self.tmp / f"{sid}.jsonl"
        entries = [{"type": "assistant", "timestamp": iso(last_t),
                    "message": {"content": [{"type": "text", "text": text}]}},
                   {"type": "cost-state"}]
        tr.write_text("\n".join(json.dumps(e) for e in entries) + "\n")
        state = dict(state, linkScanPath=str(tr), name=sid)
        (d / "state.json").write_text(json.dumps(state))
        (d / "timeline.jsonl").write_text(json.dumps({"state": state["state"], "detail": state["detail"],
                                                      "text": text}) + "\n")

    def run_main(self, *argv):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = self.m.main(list(argv))
        return rc, buf.getvalue()

    def test_json(self):
        rc, out = self.run_main("--json")
        self.assertEqual(rc, 0)
        rows = {r["id"]: r for r in json.loads(out)}
        self.assertEqual(set(rows), {"aaaa1111", "bbbb2222", "cccc3333"})   # no interactive
        self.assertEqual(rows["aaaa1111"]["state"], "working")
        self.assertEqual(rows["aaaa1111"]["age"], "1m")
        self.assertEqual(rows["bbbb2222"]["state"], "asking-owner")
        self.assertEqual(rows["cccc3333"]["state"], "stalled")

    def test_text_one_line_each(self):
        _, out = self.run_main()
        lines = out.strip().splitlines()
        self.assertEqual(len(lines), 3)
        self.assertTrue(lines[0].startswith("aaaa1111  working"))
        self.assertIn("HOM-2 · ops · #1", lines[1])

    def test_missing_state_never_finished(self):
        (self.jobs / "bbbb2222" / "state.json").unlink()
        _, out = self.run_main("--json")
        row = next(r for r in json.loads(out) if r["id"] == "bbbb2222")
        self.assertNotIn(row["state"], ("finished", "asking-owner"))

    def test_claude_missing_falls_back_to_jobs(self):
        self.m.CLAUDE = str(self.tmp / "nope")
        rc, out = self.run_main("--json")
        self.assertEqual(rc, 0)
        self.assertEqual(len(json.loads(out)), 3)


class Eval(unittest.TestCase):
    def test_eval_on_small_set(self):
        tmp = Path(_mkdtemp())
        jobs = tmp / "jobs"
        (jobs / "e1").mkdir(parents=True)
        (jobs / "e1" / "state.json").write_text(json.dumps({"state": "stopped"}))
        (jobs / "e1" / "timeline.jsonl").write_text(json.dumps(
            {"state": "done", "detail": "HOM-1 done", "text": "Gotowe."}) + "\n")
        data = tmp / "d.jsonl"
        items = [{"id": "e1-end", "cut": "end", "label": "done", "tail": "● Gotowe. Archiwizuję sesję."},
                 {"id": "e1-mid", "cut": "mid", "label": "working", "tail": "● Bash(ls)"}]
        data.write_text("\n".join(json.dumps(i) for i in items) + "\n")
        with mock.patch.dict(os.environ, {"SESJE_JOBS": str(jobs)}):
            m = load()
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = m.main(["score", str(data)])
        self.assertEqual(rc, 0, buf.getvalue())
        self.assertIn("right 2/2", buf.getvalue())


class Ticks(unittest.TestCase):
    def test_tick_stats(self):
        tmp = Path(_mkdtemp())
        tr = tmp / "ea.jsonl"
        usage = {"input_tokens": 10, "cache_read_input_tokens": 1000, "output_tokens": 5}

        def asst(mid, *blocks):
            return {"type": "assistant", "timestamp": "2026-11-15T10:00:01Z",
                    "message": {"id": mid, "usage": usage, "content": list(blocks)}}
        rows = [
            {"type": "user", "timestamp": "2026-11-15T10:00:00Z", "message": {"content": "Supervisor tick (x)"}},
            asst("m1", {"type": "thinking", "thinking": "."}),
            asst("m1", {"type": "tool_use", "name": "Bash",
                        "input": {"command": "~/.local/bin/claude logs abc | tail -40"}}),
            {"type": "user", "message": {"content": [{"type": "tool_result", "content": "x"}]}},
            asst("m2", {"type": "tool_use", "name": "Bash",
                        "input": {"command": "~/homelab/.ai/platform/engine/handoff/kod/sesje-stan"}}),
            asst("m3", {"type": "tool_use", "name": "Bash",
                        "input": {"command": "handoff-par --issue HOM-1 'use .ai/platform/engine/handoff/kod/sesje-stan, claude logs'"}}),
            {"type": "user", "timestamp": "2026-11-15T10:05:00Z", "message": {"content": "pytanie właściciela"}},
            asst("m4", {"type": "text", "text": "odpowiedź"}),
        ]
        tr.write_text("\n".join(json.dumps(r) for r in rows) + "\n")
        m = load()
        ticks = m.tick_stats([str(tr)])
        self.assertEqual(len(ticks), 1)
        t = ticks[0]
        self.assertEqual(t["calls"], 3)              # m1 counted once; m4 is not a tick
        self.assertEqual(t["tokens"], 3 * 1015)
        self.assertEqual(t["log_reads"], 1)          # the handoff prompt text does not count
        self.assertEqual(t["sesje_stan"], 1)

    def test_tick_stats_count_advisor_iterations(self):
        # HOM-1095 A1: advisor tokens are not in the top-level usage; tick_stats adds them.
        tr = Path(_mkdtemp()) / "adv.jsonl"
        usage = {"input_tokens": 10, "cache_read_input_tokens": 1000, "output_tokens": 5, "iterations": [
            {"type": "message", "input_tokens": 10, "cache_read_input_tokens": 1000, "output_tokens": 5},
            {"type": "advisor_message", "model": "claude-opus-5-5", "input_tokens": 7000, "output_tokens": 300}]}
        rows = [{"type": "user", "timestamp": "2026-11-15T10:00:00Z", "message": {"content": "Supervisor tick (x)"}},
                {"type": "assistant", "timestamp": "2026-11-15T10:00:01Z",
                 "message": {"id": "m1", "usage": usage, "content": [{"type": "text", "text": "ok"}]}}]
        tr.write_text("\n".join(json.dumps(r) for r in rows) + "\n")
        t, = load().tick_stats([str(tr)])
        self.assertEqual((t["calls"], t["tokens"]), (1, 1015 + 7300))


if __name__ == "__main__":
    unittest.main()
