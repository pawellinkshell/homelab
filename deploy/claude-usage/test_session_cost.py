#!/usr/bin/env python3
"""Tests for session-cost (HOM-347). Run: python3 deploy/claude-usage/test_session_cost.py"""
import json
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))


def asst(ts, mid, model="claude-opus-5-5", out=1000000):
    return {"type": "assistant", "timestamp": ts, "requestId": "r" + mid,
            "message": {"id": mid, "model": model, "usage": {"output_tokens": out}}}


def user(ts, text):
    return {"type": "user", "timestamp": ts, "userType": "external", "message": {"content": text}}


class SessionCost(unittest.TestCase):
    def run_script(self, sessions, *args):
        with tempfile.TemporaryDirectory() as home:
            d = os.path.join(home, ".claude", "projects", "p")
            os.makedirs(d)
            for name, lines in sessions.items():
                with open(os.path.join(d, name + ".jsonl"), "w") as f:
                    f.write("\n".join(json.dumps(x) for x in lines) + "\n")
            r = subprocess.run([sys.executable, "-I", os.path.join(HERE, "session-cost"), *args],
                               env={"HOME": home}, capture_output=True, text=True, check=True)
            return r.stdout

    def test_classes_dedup_and_cost(self):
        ts = "2026-11-17T16:00:00Z"
        out = self.run_script({
            "a": [user(ts, "hej"), asst(ts, "m1"), asst(ts, "m1"), asst(ts, "m2", "claude-sonnet-5-5")],
            "b": [user(ts, "Session HOM-1 · ops · #1: x"), asst(ts, "m3")],
            "c": [user(ts, "tick homelab-ea"), asst(ts, "m4")],
        }, "2026-11-17T00:00")
        self.assertIn("owner: sessions=1 calls=2 cost=$30", out)
        self.assertIn("handoff: sessions=1 calls=1 cost=$20", out)
        self.assertIn("supervisor: sessions=1 calls=1", out)

    def test_haiku_long_prompt_price(self):
        ts = "2026-11-17T16:00:00Z"
        def call(mid, prompt):
            e = asst(ts, mid, "claude-haiku-5-5", 10_000_000)
            e["message"]["usage"]["cache_read_input_tokens"] = prompt
            return e
        out = self.run_script({"a": [user(ts, "hej"), call("m1", 100_000)]}, "2026-11-17T00:00")
        self.assertIn("cost=$5 ", out)
        out = self.run_script({"a": [user(ts, "hej"), call("m1", 100_001)]}, "2026-11-17T00:00")
        self.assertIn("cost=$25 ", out)

    def test_older_haiku_keeps_its_price(self):
        ts = "2026-11-17T16:00:00Z"
        out = self.run_script({"a": [user(ts, "hej"), asst(ts, "m1", "claude-haiku-4-5", 10_000_000)]},
                              "2026-11-17T00:00")
        self.assertIn("cost=$50 ", out)

    def test_since_bounds_calls_and_prompts(self):
        out = self.run_script({"a": [
            user("2026-11-17T10:00:00Z", "stare"), asst("2026-11-17T10:00:01Z", "m1"),
            user("2026-11-17T16:00:00Z", "nowe"), asst("2026-11-17T16:00:01Z", "m2"),
        ]}, "2026-11-17T15:00")
        self.assertIn("calls=1 ", out)
        self.assertIn("owner_prompts=1 calls/prompt=1.0", out)


if __name__ == "__main__":
    unittest.main()
