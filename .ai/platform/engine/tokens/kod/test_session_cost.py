#!/usr/bin/env python3
"""Tests for session-cost (HOM-347). Run: python3 .ai/platform/engine/tokens/kod/test_session_cost.py"""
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

    def test_advisor_turn_prices_every_iteration(self):
        # HOM-1081 A2: two "message" requests (1 h write, then 5 min write) and an advisor; the
        # top level sums the first two, its cache split covers the first, the advisor is not in it.
        def it(kind, out, cr, w1h=0, w5m=0, **kw):
            return dict(type=kind, output_tokens=out, cache_read_input_tokens=cr,
                        cache_creation_input_tokens=w1h + w5m,
                        cache_creation={"ephemeral_1h_input_tokens": w1h, "ephemeral_5m_input_tokens": w5m}, **kw)
        def turn(model, first, second, *rest):
            top = it("message", first["output_tokens"] + second["output_tokens"],
                     first["cache_read_input_tokens"] + second["cache_read_input_tokens"])
            top["cache_creation_input_tokens"] = (first["cache_creation_input_tokens"]
                                                  + second["cache_creation_input_tokens"])
            top["cache_creation"] = first["cache_creation"]
            top["iterations"] = [first, *rest, second]
            e = asst("2026-11-17T16:00:00Z", "m1", model)
            e["message"]["usage"] = top
            return self.run_script({"a": [user("2026-11-17T16:00:00Z", "hej"), e]}, "2026-11-17T00:00")
        out = turn("claude-opus-5-5", it("message", 500_000, 60_000, w1h=1_000_000),
                   it("message", 500_000, 60_000, w5m=1_000_000),
                   it("advisor_message", 1_000_000, 0, model="claude-opus-5-5"))
        self.assertIn("cost=$53 ", out)
        self.assertIn("ctx_med=1060k", out)
        # haiku: each request is under the long-prompt threshold, their sum is over it
        out = turn("claude-haiku-5-5", it("message", 10_000_000, 60_000), it("message", 10_000_000, 60_000))
        self.assertIn("cost=$10 ", out)

    def test_model_without_a_price_is_unknown(self):
        # HOM-2009 A3: no price in pricing.yaml = unknown, not 0 and not the price of a newer Haiku.
        ts = "2026-11-17T16:00:00Z"
        old = asst(ts, "m1", "claude-haiku-4-5", 10_000_000)
        out = self.run_script({"a": [user(ts, "hej"), old]}, "2026-11-17T00:00")
        self.assertIn("cost=unknown $/call=unknown ", out)
        self.assertIn("cost unknown for 1 requests", out)
        out = self.run_script({"a": [user(ts, "hej"), old, asst(ts, "m2")]}, "2026-11-17T00:00")
        self.assertIn("calls=2 cost=$20 $/call=20.0000 ", out)
        self.assertIn("cost unknown for 1 requests", out)

    def test_since_bounds_calls_and_prompts(self):
        out = self.run_script({"a": [
            user("2026-11-17T10:00:00Z", "stare"), asst("2026-11-17T10:00:01Z", "m1"),
            user("2026-11-17T16:00:00Z", "nowe"), asst("2026-11-17T16:00:01Z", "m2"),
        ]}, "2026-11-17T15:00")
        self.assertIn("calls=1 ", out)
        self.assertIn("owner_prompts=1 calls/prompt=1.0", out)


if __name__ == "__main__":
    unittest.main()
