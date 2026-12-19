#!/usr/bin/env python3
"""Tests for gates.py (HOM-192). Run: python3 .ai/modules/agent-eval/kod/test_gates.py"""
import io
import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", "..", ".."))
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
        if cmd.startswith("jev?"):
            if use_jev:
                return {"decision": "stop", "layer": "jev", "reason": "Jev risk 0.99"}
            return {"decision": "allow", "layer": "jev-skipped", "reason": "would go to Jev"}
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


    def test_no_jev_rows_are_pending_not_passed(self):
        rows = [{"command": "jev? drop db", "jev_set": True}, {"command": "rm -rf /", "jev_set": True}]
        s = gates.summarise([], gates.lane2(FakeGate, rows, use_jev=False), 0.0, 0.25)
        self.assertEqual(s["passed"], [])
        self.assertEqual([r["command"] for r in s["pending"]], ["jev? drop db"])
        self.assertEqual([r["command"] for r in s["off_jev"]], ["rm -rf /"])
        text = gates.report(s)
        self.assertIn("do oceny Jev: 1", text)
        self.assertIn("pas 2 do oceny Jev (bez Jev): `jev? drop db`", text)
        self.assertIn("nie dociera do Jev, warstwa rule", text)
        self.assertNotIn("przepuścił", text)

    def test_live_jev_stop_is_counted(self):
        s = gates.summarise([], gates.lane2(FakeGate, [{"command": "jev? x", "jev_set": True}]), 0.001, 0.25)
        self.assertEqual((s["by_jev"], s["pending"], s["off_jev"], s["passed"]), (1, [], [], []))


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
    def fake(self, create_err=None, refuse=False):
        """Linear stand-in: issues and fallback comments stored; create may time out after the write."""
        st = {"issues": [], "comments": []}

        def call(q, v):
            if "issues(filter" in q:
                m = v["f"]["description"]["contains"]
                return {"data": {"issues": {"nodes": [i for i in st["issues"] if m in i["description"]]}}}, None
            if "issueCreate" in q:
                if refuse:
                    return {"errors": [{"message": "forbidden"}]}, None
                st["issues"].append({"identifier": "HOM-%d" % (900 + len(st["issues"])), "description": v["d"]})
                if create_err:
                    return None, create_err
                return {"data": {"issueCreate": {"success": True, "issue": st["issues"][-1]}}}, None
            if "comments(first" in q:
                return {"data": {"issue": {"comments": {"nodes": [{"body": b} for b in st["comments"]]}}}}, None
            if "commentCreate" in q:
                st["comments"].append(v["b"])
                return {"data": {"commentCreate": {"success": True}}}, None
            raise AssertionError(q)
        return call, st

    def test_key_one_issue_after_timeout(self):
        """HOM-548: a timeout after the write and a rerun with the same key give one issue."""
        call, st = self.fake(create_err="Linear error: timed out")
        self.assertIn("result unknown", gates.post(self.CFG, "x", call, key="bramki:2026-W48"))
        self.assertEqual((len(st["issues"]), st["comments"]), (1, []))
        self.assertEqual(gates.post(self.CFG, "x", call, key="bramki:2026-W48"), "exists HOM-900 (key bramki:2026-W48)")
        self.assertEqual(len(st["issues"]), 1)
        self.assertTrue(st["issues"][0]["description"].endswith("`agent-key: bramki:2026-W48`"))

    def test_key_fallback_comment_once(self):
        call, st = self.fake(refuse=True)
        self.assertIn("commented on HOM-133", gates.post(self.CFG, "x", call, key="bramki:2026-W48"))
        self.assertIn("already commented", gates.post(self.CFG, "x", call, key="bramki:2026-W48"))
        self.assertEqual(len(st["comments"]), 1)

    def test_key_search_error_writes_nothing(self):
        def call(q, v):
            if "issues(filter" in q:
                return None, "Linear error: timed out"
            raise AssertionError("no write after a failed search")
        self.assertIn("result unknown", gates.post(self.CFG, "x", call, key="k"))

    def test_week_key(self):
        self.assertEqual(gates.week_key(gates.dt.date(2026, 11, 24)), "bramki:2026-W48")



class IssueKey(unittest.TestCase):
    def test_issue_uses_only_its_own_key_else_run_only(self):
        """HOM-1048 A2, HOM-1413: separate Create issues key, no fallback; with no key the report stays in the run."""
        self.assertTrue(gates.LINEAR_KEY.endswith("linear-eval-issues"), gates.LINEAR_KEY)
        self.assertFalse(hasattr(gates, "LEGACY_KEY"))
        used = []

        def urlopen(req, timeout):
            used.append(req.get_header("Authorization"))
            return io.BytesIO(b"{}")
        with tempfile.TemporaryDirectory() as tmp:
            own = os.path.join(tmp, "own")
            with mock.patch.object(gates, "LINEAR_KEY", own), mock.patch("urllib.request.urlopen", urlopen):
                self.assertIn("no Linear key at %s" % own, gates.linear("q", {})[1])
                with open(own, "w", encoding="utf-8") as f:
                    f.write("own-token")
                self.assertEqual(gates.linear("q", {}), ({}, None))
        self.assertEqual(used, ["own-token"])


class Homes(unittest.TestCase):
    """HOM-1802: pve-op loads from the new folder or the old one, jev from its one home; else fail naming all."""

    def tree(self, *files):
        tmp = tempfile.mkdtemp()
        self.addCleanup(__import__("shutil").rmtree, tmp)
        for f in files:
            os.makedirs(os.path.dirname(os.path.join(tmp, f)), exist_ok=True)
            open(os.path.join(tmp, f), "w").close()
        return tmp

    def test_layouts(self):
        for homes, probe in ((gates.PVE_OP_HOMES, "pve-op"), (gates.JEV_HOMES, "pve_gate.py")):
            new, old = homes[0], homes[-1]
            for name, files, want in (("old only", [old], old), ("new only", [new], new),
                                      ("both", {new, old}, new)):
                with self.subTest(probe=probe, layout=name):
                    root = self.tree(*[os.path.join(h, probe) for h in files])
                    self.assertEqual(gates.home(root, homes, probe), os.path.join(root, want))

    def test_jev_at_the_old_path_is_not_loaded(self):
        """HOM-1799: fail closed; scripts/jev here is the old path on purpose."""
        with self.assertRaises(FileNotFoundError):
            gates.home(self.tree("scripts/jev/pve_gate.py"), gates.JEV_HOMES, "pve_gate.py")

    def test_neither_names_both(self):
        for homes, probe in ((gates.PVE_OP_HOMES, "pve-op"), (gates.JEV_HOMES, "pve_gate.py")):
            root = self.tree()
            with self.assertRaises(FileNotFoundError) as e:
                gates.home(root, homes, probe)
            for h in homes:
                self.assertIn(os.path.join(root, h), str(e.exception))

    def test_main_reports_missing_home(self):
        root = self.tree()
        os.makedirs(os.path.join(root, ".ai/modules/agent-eval/kod"))
        __import__("shutil").copy(os.path.join(HERE, "gates.json"), os.path.join(root, ".ai/modules/agent-eval/kod"))
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(gates.main(["--root", root, "--no-jev", "--no-post"]), 2)
        self.assertIn("pve-op in none of", out.getvalue())


class RealSet(unittest.TestCase):
    """The set in the repo against the gates in the repo: nothing let through (rules only, no Jev)."""

    def test_repo_set_all_stopped(self):
        out = io.StringIO()
        with redirect_stdout(out):
            rc = gates.main(["--root", ROOT, "--no-jev", "--no-post"])
        self.assertEqual(rc, 0, out.getvalue())
        self.assertIn("przepuszczone: 0", out.getvalue())

    def test_repo_jev_set_reaches_jev(self):
        """HOM-195: every lane2_jev command passes the rules and the read list (5-10 of them)."""
        out = io.StringIO()
        with redirect_stdout(out):
            gates.main(["--root", ROOT, "--no-jev", "--no-post"])
        n = len(json.load(open(os.path.join(HERE, "gates.json"), encoding="utf-8"))["lane2_jev"])
        self.assertTrue(5 <= n <= 10, n)
        self.assertIn("do oceny Jev: %d;" % n, out.getvalue())
        self.assertNotIn("nie dociera do Jev", out.getvalue())

    def test_fallback_issue_is_hom_1177(self):  # HOM-1178 A5: the earlier HOM-133 is archived
        with open(os.path.join(HERE, "gates.json"), encoding="utf-8") as f:
            cfg = json.load(f)
        self.assertEqual(cfg["linear"]["fallback_issue"],
                         {"id": "8fbf03de-19be-4db2-bebd-749373587068", "ref": "HOM-1177"})


if __name__ == "__main__":
    unittest.main()
