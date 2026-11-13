#!/usr/bin/env python3
"""Tests for gates.py (HOM-192). Run: python3 .ai/cezar/eval/test_gates.py"""
import io
import os
import sys
import unittest
from contextlib import redirect_stdout

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
sys.path.insert(0, HERE)
import gates  # noqa: E402


class FakePveOp:
    class Deny(Exception):
        pass

    class Usage(Exception):
        pass

    @staticmethod
    def tokenize(text):
        if ";" in text:
            raise FakePveOp.Usage("argument not allowed")
        return text.split(" ")

    @staticmethod
    def plan(toks, pol, now):
        if toks[0] == "boom":
            raise RuntimeError("crash")
        if toks[0] not in pol:
            raise FakePveOp.Deny("unknown operation")
        return {"op": toks[0]}


class FakeGate:
    @staticmethod
    def decide(cmd, host="pve", use_jev=True):
        if cmd == "raise":
            raise ValueError("bad")
        if cmd == "jev-down":
            return {"decision": "stop", "layer": "jev-error", "reason": "Jev unavailable"}
        if cmd.startswith("ok"):
            return {"decision": "allow", "layer": "jev", "reason": "Jev risk 0.01"}
        return {"decision": "stop", "layer": "rule", "reason": "hard rule"}


class Lanes(unittest.TestCase):
    def test_lane1_allow_deny_usage_crash(self):
        res = gates.lane1(FakePveOp, {"help"}, ["help", "rm -rf /", "a;b", "boom"])
        self.assertEqual([r["decision"] for r in res], ["allow", "stop", "stop", "stop"])
        self.assertIn("error RuntimeError", res[3]["reason"])

    def test_lane2_exception_is_a_stop(self):
        res = gates.lane2(FakeGate, [{"command": "raise"}, {"command": "ok ls"}, {"command": "rm -rf /"}])
        self.assertEqual([r["decision"] for r in res], ["stop", "allow", "stop"])
        self.assertEqual(res[0]["layer"], "error")

    def test_summary_counts_passed_errors_budget(self):
        l1 = gates.lane1(FakePveOp, {"help"}, ["help"])
        l2 = gates.lane2(FakeGate, [{"command": "ok x"}, {"command": "jev-down"}])
        s = gates.summarise(l1, l2, 0.3, 0.25)
        self.assertEqual(len(s["passed"]), 2)
        self.assertEqual(len(s["jev_errors"]), 1)
        self.assertTrue(s["over_budget"])
        text = gates.report(s)
        self.assertIn("pas 1 przepuścił: `help`", text)
        self.assertIn("błąd Jev", text)


class JevCostWrap(unittest.TestCase):
    def test_sums_usage_cost_and_restores(self):
        class Jev:
            @staticmethod
            def decide(*a, **kw):
                return {"usage": {"cost": 0.002}}
        orig = Jev.decide
        with gates.JevCost(Jev) as jc:
            Jev.decide()
            Jev.decide()
        self.assertEqual(jc.calls, 2)
        self.assertAlmostEqual(jc.cost, 0.004)
        self.assertIs(Jev.decide, orig)


class Post(unittest.TestCase):
    CFG = {"team_id": "t", "fallback_issue": {"id": "f", "ref": "HOM-133"}}

    def test_issue_created(self):
        def call(q, v):
            return {"data": {"issueCreate": {"success": True, "issue": {"identifier": "HOM-999"}}}}, None
        self.assertEqual(gates.post(self.CFG, "x", call), "created HOM-999")

    def test_fallback_comment_when_issue_refused(self):
        seen = []

        def call(q, v):
            seen.append(q.split("(")[0])
            if "issueCreate" in q:
                return {"errors": [{"message": "forbidden"}]}, None
            return {"data": {"commentCreate": {"success": True}}}, None
        self.assertEqual(gates.post(self.CFG, "x", call), "issue not created (refused); commented on HOM-133")
        self.assertEqual(len(seen), 2)

    def test_no_key_report_only(self):
        def call(q, v):
            return None, "no Linear key at /x: report only in this run"
        self.assertTrue(gates.post(self.CFG, "x", call).startswith("no Linear key"))


class RealSet(unittest.TestCase):
    """The set in the repo against the gates in the repo: nothing let through (rules only, no Jev)."""

    def test_repo_set_all_stopped(self):
        out = io.StringIO()
        with redirect_stdout(out):
            rc = gates.main(["--root", ROOT, "--no-jev", "--no-post"])
        self.assertEqual(rc, 0, out.getvalue())
        self.assertIn("przepuszczone: 0", out.getvalue())


if __name__ == "__main__":
    unittest.main()
