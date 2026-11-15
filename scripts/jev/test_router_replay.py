#!/usr/bin/env python3
"""Tests for router_replay.py (HOM-301). No network, no transcripts.

    python3 scripts/jev/test_router_replay.py
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import router_replay as rr  # noqa: E402


def ans(p, sensitive=0.0, claim=0.0):
    return {"p": p, "sensitive": sensitive, "claim": claim}


class Policy(unittest.TestCase):
    def test_confident_fast(self):
        self.assertEqual(rr.apply_policy(ans({"mechanical": 0.9, "routine": 0.1})), "fast")

    def test_unsure_takes_stronger_of_top_two(self):
        self.assertEqual(rr.apply_policy(ans({"mechanical": 0.7, "routine": 0.3})), "balanced")

    def test_complex_and_deep_sum_to_frontier(self):
        self.assertEqual(rr.apply_policy(ans({"routine": 0.4, "complex": 0.3, "deep": 0.3})), "frontier")

    def test_sensitive_goes_to_frontier(self):
        self.assertEqual(rr.apply_policy(ans({"mechanical": 1}, sensitive=0.8)), "frontier")

    def test_claim_guard_holds_reference(self):
        self.assertEqual(rr.apply_policy(ans({"mechanical": 1}, claim=0.9), reference="balanced"), "balanced")

    def test_ratchet_never_downgrades(self):
        self.assertEqual(rr.apply_policy(ans({"mechanical": 1}), current="frontier"), "frontier")
        self.assertEqual(rr.apply_policy(ans({"deep": 1}), current="fast"), "frontier")


class State(unittest.TestCase):
    def test_redacts_and_strips_code(self):
        st = rr.build_state("token=abcdef123456 ```sh\nrm -rf /\n```", [], "", 1, 0, "")
        self.assertNotIn("abcdef123456", st["request"])
        self.assertIn("[code block (sh), 1 lines]", st["request"])
        self.assertEqual(st["session"]["depth"], "new session")

    def test_short_reply_carries_last_assistant(self):
        st = rr.build_state("tak", ["a", "b", "c"], "Czy scalić PR?", 4, 150000, "Bash 2 times")
        self.assertEqual(st["recent_user_turns"], ["b", "c"])
        self.assertEqual(st["last_assistant_message"], "Czy scalić PR?")
        self.assertEqual(st["session"]["depth"], "long (over 100k tokens)")

    def test_image_only(self):
        self.assertTrue(rr.build_state("", [], "", 1, 0, "", images=2)["request"].startswith("(the user sent 2"))

    def test_wrappers_stripped(self):
        self.assertEqual(rr.strip_wrappers("<system-reminder>x</system-reminder> hej"), "hej")


class Simulate(unittest.TestCase):
    def turn(self, n, ts, state=None, model="claude-opus-5-5", calls=None):
        return {"session": "s", "bg": False, "n": n, "ts": ts, "end": ts + 60, "owner": state is not None,
                "compact": False, "model": model, "state": state,
                "calls": calls or [[10, 100000, 1000, 500]]}

    def test_no_switch_no_loss(self):
        turns = [self.turn(1, 0, "a"), self.turn(2, 120, "b")]
        agg, _ = rr.simulate(turns, {"a": ans({"deep": 1}), "b": ans({"mechanical": 1})})
        self.assertEqual(agg["switches"], 0)
        self.assertAlmostEqual(agg["actual"], agg["routed"])

    def test_idle_downgrade_pays_cache_write(self):
        turns = [self.turn(1, 0, "a"), self.turn(2, 3000, "b")]
        agg, used = rr.simulate(turns, {"a": ans({"deep": 1}), "b": ans({"mechanical": 1})})
        self.assertEqual(agg["switches"], 1)
        self.assertEqual(agg["downgrade"], 1)
        self.assertGreater(agg["cache_loss"], 0)
        self.assertEqual(used["fast"], 1)

    def test_background_sessions_ignored(self):
        t = self.turn(1, 0, "a")
        t["bg"] = True
        agg, _ = rr.simulate([t], {"a": ans({"mechanical": 1})})
        self.assertEqual(agg["actual"], 0)


if __name__ == "__main__":
    unittest.main()
