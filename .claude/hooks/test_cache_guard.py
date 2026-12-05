#!/usr/bin/env python3
"""Tests for cache-guard.py (HOM-179). Run: python3 .claude/hooks/test_cache_guard.py"""
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from datetime import datetime, timezone

HOOK = os.path.join(os.path.dirname(os.path.abspath(__file__)), "cache-guard.py")


def entry(minutes_ago, ctx, sidechain=False):
    ts = datetime.fromtimestamp(time.time() - minutes_ago * 60, timezone.utc)
    return {"type": "assistant", "isSidechain": sidechain, "timestamp": ts.isoformat().replace("+00:00", "Z"),
            "message": {"usage": {"input_tokens": 2, "cache_creation_input_tokens": 1000,
                                  "cache_read_input_tokens": ctx - 1002}}}


class CacheGuardTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.transcript = os.path.join(self.tmp, "t.jsonl")
        self.env = {k: v for k, v in os.environ.items() if not k.startswith("CEZ_")}
        self.env["HOME"] = self.tmp

    def write(self, *entries):
        with open(self.transcript, "w") as f:
            f.write('{"type":"user","message":{"content":"hi"}}\n')
            for e in entries:
                f.write(json.dumps(e) + "\n")

    def run_hook(self, payload=None, env=None):
        payload = payload or {"transcript_path": self.transcript, "session_id": "s1"}
        r = subprocess.run([sys.executable, HOOK], input=json.dumps(payload), capture_output=True,
                           text=True, env=env or self.env)
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout) if r.stdout.strip() else None

    def test_blocks_once_after_long_break_in_big_session(self):
        self.write(entry(90, 300_000))
        out = self.run_hook()
        self.assertEqual(out["decision"], "block")
        self.assertIn("300 tys.", out["reason"])
        self.assertIsNone(self.run_hook())  # resent prompt goes through

    def test_advisor_turn_counts_last_message_iteration(self):  # HOM-1080 A1
        e = entry(90, 180_000)  # top level adds up both message iterations
        e["message"]["usage"]["iterations"] = [
            {"type": "message", "input_tokens": 2, "cache_read_input_tokens": 119_000},
            {"type": "message", "input_tokens": 2, "cache_read_input_tokens": 80_000},
            {"type": "advisor_message", "input_tokens": 150_000}]
        self.write(e)
        self.assertIsNone(self.run_hook())  # real context is 80k, under MIN_CONTEXT

    def test_empty_iterations_keeps_top_level(self):  # HOM-1080 A2
        e = entry(90, 300_000)
        e["message"]["usage"]["iterations"] = []
        self.write(e)
        self.assertIn("300 tys.", self.run_hook()["reason"])

    def test_short_break_passes(self):
        self.write(entry(20, 300_000))
        self.assertIsNone(self.run_hook())

    def test_small_context_passes(self):
        self.write(entry(90, 50_000))
        self.assertIsNone(self.run_hook())

    def test_sidechain_entries_are_ignored(self):
        self.write(entry(90, 300_000), entry(1, 300_000, sidechain=True))
        self.assertEqual(self.run_hook()["decision"], "block")

    def test_cezar_environment_never_blocks(self):
        self.write(entry(90, 300_000))
        self.assertIsNone(self.run_hook(env=dict(self.env, CEZ_REMOTE="1")))

    def test_bad_input_never_blocks(self):
        self.assertIsNone(self.run_hook({"transcript_path": "/nonexistent"}))
        self.write()
        self.assertIsNone(self.run_hook())

    def test_old_markers_are_pruned(self):
        state = os.path.join(self.tmp, ".cache", "claude-cache-guard")
        os.makedirs(state)
        old = os.path.join(state, "old-1")
        open(old, "w").close()
        os.utime(old, (time.time() - 8 * 86400,) * 2)
        self.write(entry(90, 300_000))
        self.run_hook()
        self.assertFalse(os.path.exists(old))


if __name__ == "__main__":
    unittest.main()
