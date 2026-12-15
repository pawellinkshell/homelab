#!/usr/bin/env python3
"""Tests for kontekst-prog.py (HOM-1008). Run: python3 .claude/hooks/test_kontekst_prog.py"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

HOOK = os.path.join(os.path.dirname(os.path.abspath(__file__)), "kontekst-prog.py")


def entry(ctx, sidechain=False):
    return {"type": "assistant", "isSidechain": sidechain, "timestamp": "2026-12-05T12:00:00Z",
            "message": {"usage": {"input_tokens": 2, "cache_creation_input_tokens": 1000,
                                  "cache_read_input_tokens": ctx - 1002}}}


class KontekstProgTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)  # HOM-850
        self.transcript = os.path.join(self.tmp, "t.jsonl")
        self.env = {k: v for k, v in os.environ.items() if not k.startswith("CEZ_")}
        self.env["HOME"] = self.env["USERPROFILE"] = self.tmp  # USERPROFILE: ~ on Windows

    def write(self, *entries):
        with open(self.transcript, "w") as f:
            for e in entries:
                f.write(json.dumps(e) + "\n")

    def run_hook(self, env=None):
        payload = {"transcript_path": self.transcript, "session_id": "s1", "hook_event_name": "PostToolUse"}
        r = subprocess.run([sys.executable, HOOK], input=json.dumps(payload), capture_output=True,
                           text=True, env=env or self.env)
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout) if r.stdout.strip() else None

    def test_small_context_is_silent(self):
        self.write(entry(140_000))
        self.assertIsNone(self.run_hook())

    def test_warns_once_per_step_above_150k(self):
        self.write(entry(160_000))
        out = self.run_hook()
        self.assertIn("160k", out["hookSpecificOutput"]["additionalContext"])
        self.assertEqual(out["hookSpecificOutput"]["hookEventName"], "PostToolUse")
        self.assertIn("160 tys.", out["systemMessage"])
        self.write(entry(190_000))
        self.assertIsNone(self.run_hook())  # same 50k step: already warned
        self.write(entry(205_000))
        self.assertIn("205k", self.run_hook()["hookSpecificOutput"]["additionalContext"])

    def test_warns_again_after_compaction(self):
        self.write(entry(260_000))
        self.assertIsNotNone(self.run_hook())
        self.write(entry(60_000))  # /compact dropped below the threshold
        self.assertIsNone(self.run_hook())
        self.write(entry(160_000))
        self.assertIn("160k", self.run_hook()["hookSpecificOutput"]["additionalContext"])

    def test_warns_after_compaction_that_stays_above_150k(self):
        self.write(entry(310_000))
        self.assertIsNotNone(self.run_hook())
        self.write(entry(170_000))
        self.assertIn("170k", self.run_hook()["hookSpecificOutput"]["additionalContext"])

    def test_sidechain_usage_is_ignored(self):
        self.write(entry(100_000), entry(400_000, sidechain=True))
        self.assertIsNone(self.run_hook())

    def test_engine_is_exempt(self):
        self.write(entry(300_000))
        self.assertIsNone(self.run_hook(env=dict(self.env, CEZ_REMOTE="1")))

    def test_missing_transcript_never_fails(self):
        self.assertIsNone(self.run_hook())


if __name__ == "__main__":
    unittest.main()
