#!/usr/bin/env python3
"""Tests for router_replay.py (HOM-301). No network, no transcripts.

    python3 .ai/platform/engine/jev/kod/test_router_replay.py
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
        st = rr.build_state("token=xxxxxxxxxxxx ```sh\nrm -rf /\n```", [], "", 1, 0, "")
        self.assertNotIn("xxxxxxxxxxxx", st["request"])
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

    def test_advisor_turn_context_and_cost(self):
        # HOM-1095 A1+A2: context from the last "message" iteration; each advisor iteration priced
        # by task-cost on its own model (Haiku long prompt, 5 min / 1 h cache write), the same in
        # the actual and the routed run; a row without "advisor_usd" (extracted before) loads.
        import json
        import tempfile
        u = {"input_tokens": 20, "cache_read_input_tokens": 9000, "cache_creation_input_tokens": 600,
             "output_tokens": 30, "iterations": [
                 {"type": "message", "input_tokens": 10, "cache_read_input_tokens": 4000,
                  "cache_creation_input_tokens": 500, "output_tokens": 10},
                 {"type": "advisor_message", "model": "claude-opus-5-5", "input_tokens": 7000, "output_tokens": 300},
                 {"type": "advisor_message", "model": "claude-haiku-5-5", "input_tokens": 1000,
                  "cache_read_input_tokens": 150000, "output_tokens": 1000,
                  "cache_creation_input_tokens": 3000,
                  "cache_creation": {"ephemeral_5m_input_tokens": 1000, "ephemeral_1h_input_tokens": 2000}},
                 {"type": "message", "input_tokens": 10, "cache_read_input_tokens": 5000,
                  "cache_creation_input_tokens": 100, "output_tokens": 20}]}
        lines = [{"type": "user", "timestamp": "2026-11-26T10:00:00Z", "origin": {"kind": "human"},
                  "message": {"content": "zrób to"}},
                 {"type": "assistant", "timestamp": "2026-11-26T10:00:05Z",
                  "message": {"id": "m1", "model": "claude-haiku-5-5", "usage": u, "content": []}}]
        with tempfile.NamedTemporaryFile("w", suffix=".jsonl") as f:
            f.write("\n".join(json.dumps(x) for x in lines) + "\n")
            f.flush()
            (t,), _ = rr.parse_session(f.name)
        self.assertEqual(t["ctx"], 10 + 5000 + 100)
        # one request per "message" iteration, so a model switch rewrites the cache on the first only
        self.assertEqual(t["calls"], [[10, 4000, 500, 10], [10, 5000, 100, 20]])
        pin, pcr, pcw, pout = rr.PRICE["fast"]
        cold = ((10 * pin + (4000 + 500) * pcw + 10 * pout) + (10 * pin + 5000 * pcr + 100 * pcw + 20 * pout)) / 1e6
        self.assertAlmostEqual(rr.cost(t["calls"], "fast", cold_first=True), cold)
        opus = (7000 * 4 + 300 * 20) / 1e6
        haiku_long = (1000 * 0.5 + 1000 * 2.5 + 1000 * 0.625 + 2000 * 1 + 150000 * 0.05) / 1e6  # >100k prompt
        self.assertAlmostEqual(t["advisor_usd"], opus + haiku_long)
        row = self.turn(1, 0, "a", model="claude-haiku-5-5", calls=t["calls"])
        row["advisor_usd"] = t["advisor_usd"]
        agg, _ = rr.simulate([row], {"a": ans({"mechanical": 1})})
        self.assertAlmostEqual(agg["actual"], rr.cost(t["calls"], "fast") + t["advisor_usd"])
        self.assertAlmostEqual(agg["routed"], agg["actual"])
        old = self.turn(1, 0, "a", model="claude-haiku-5-5", calls=t["calls"])  # no "advisor_usd"
        agg, _ = rr.simulate([old], {"a": ans({"mechanical": 1})})
        self.assertAlmostEqual(agg["actual"], rr.cost(t["calls"], "fast"))

    def test_context_from_latest_record_with_advisor_in_second_call(self):
        # HOM-1095 B5: the advisor shows up only in the turn's second assistant record; the context
        # is the last "message" iteration of that latest record, not the first call's.
        import json
        import tempfile
        u1 = {"input_tokens": 1, "cache_read_input_tokens": 1000, "output_tokens": 1}
        u2 = {"input_tokens": 3, "cache_read_input_tokens": 9000, "output_tokens": 5, "iterations": [
            {"type": "message", "input_tokens": 1, "cache_read_input_tokens": 2000, "output_tokens": 1},
            {"type": "advisor_message", "model": "claude-opus-5-5", "input_tokens": 500, "output_tokens": 10},
            {"type": "message", "input_tokens": 2, "cache_read_input_tokens": 3000, "output_tokens": 4}]}
        lines = [{"type": "user", "timestamp": "2026-11-26T10:00:00Z", "origin": {"kind": "human"},
                  "message": {"content": "zrób to"}},
                 {"type": "assistant", "timestamp": "2026-11-26T10:00:05Z",
                  "message": {"id": "m1", "model": "claude-haiku-5-5", "usage": u1, "content": []}},
                 {"type": "assistant", "timestamp": "2026-11-26T10:00:09Z",
                  "message": {"id": "m2", "model": "claude-haiku-5-5", "usage": u2, "content": []}}]
        with tempfile.NamedTemporaryFile("w", suffix=".jsonl") as f:
            f.write("\n".join(json.dumps(x) for x in lines) + "\n")
            f.flush()
            (t,), _ = rr.parse_session(f.name)
        self.assertEqual(t["ctx"], 2 + 3000)
        self.assertEqual(t["ctx_max"], 3002)
        self.assertEqual(len(t["calls"]), 3)

    def test_advisor_without_price_is_flagged(self):
        # HOM-1095 B5: an advisor model with no price adds no USD but its tokens are kept, so the
        # report can say both totals are incomplete.
        import json
        import tempfile
        u = {"input_tokens": 1, "output_tokens": 1, "iterations": [
            {"type": "message", "input_tokens": 1, "output_tokens": 1},
            {"type": "advisor_message", "model": "unknown-model-x", "input_tokens": 700, "output_tokens": 30}]}
        lines = [{"type": "user", "timestamp": "2026-11-26T10:00:00Z", "origin": {"kind": "human"},
                  "message": {"content": "zrób to"}},
                 {"type": "assistant", "timestamp": "2026-11-26T10:00:05Z",
                  "message": {"id": "m1", "model": "claude-haiku-5-5", "usage": u, "content": []}}]
        with tempfile.NamedTemporaryFile("w", suffix=".jsonl") as f:
            f.write("\n".join(json.dumps(x) for x in lines) + "\n")
            f.flush()
            (t,), _ = rr.parse_session(f.name)
        self.assertEqual(t["advisor_usd"], 0.0)
        self.assertEqual(t["advisor_unpriced"], 730)

    def test_fast_window_uses_largest_request(self):
        # HOM-1095 B3: an earlier request over 200k counts even when the final one fits.
        t = self.turn(1, 0, "a")
        t["ctx"], t["ctx_max"] = 5000, 250000
        agg, _ = rr.simulate([t], {"a": ans({"mechanical": 1})})
        self.assertEqual(agg["fast_over_200k"], 1)

    def test_background_sessions_ignored(self):
        t = self.turn(1, 0, "a")
        t["bg"] = True
        agg, _ = rr.simulate([t], {"a": ans({"mechanical": 1})})
        self.assertEqual(agg["actual"], 0)


if __name__ == "__main__":
    unittest.main()
