#!/usr/bin/env python3
"""Tests for the Verifiability Matrix (HOM-394): .ai/verifiability-matrix.json, matrix.py,
check_syntax.py and the oracle selection and ledger events of run_checks.py."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from unittest import mock
import atexit
import shutil


def _mkdtemp():  # HOM-848: a temp dir of this test module, removed when the process exits
    d = tempfile.mkdtemp()
    atexit.register(shutil.rmtree, d, True)
    return d


HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import check_syntax  # noqa: E402
import matrix  # noqa: E402
import run_checks  # noqa: E402

M = matrix.load()


def scripts(changed, removed=()):
    return {s for _, s, _ in run_checks.select(changed, set(removed), m=M) if s}


def oracles(changed, removed=()):
    return {o for o, _, _ in run_checks.select(changed, set(removed), m=M)}


class TestMatrixFile(unittest.TestCase):
    def test_valid(self):
        self.assertEqual(matrix.validate(M), [])

    def test_every_type_has_static_and_behavioral_or_reason(self):
        for t in M["types"]:
            with self.subTest(t["id"]):
                self.assertTrue(t["static"], "static")
                b = t["behavioral"]
                self.assertTrue(b if isinstance(b, list) else b.get("none", "").strip(), "behavioral")
                self.assertTrue(t["cross"])

    def test_okf_card_review_asks_for_generated_at(self):
        """HOM-732 A5: the card-date row names generated.at, not the v0.2 key check_okf rejects."""
        row = next(t for t in M["types"] if t["id"] == "okf-card")
        text = " ".join(row["review"])
        self.assertNotIn("updated:", text)
        self.assertIn("generated.at", text)

    def test_issue_change_types_present(self):
        ids = {t["id"] for t in M["types"]}
        for want in ("okf-card", "script", "agent-script", "app-stack", "cezar-workflow", "docs", "class-c"):
            self.assertIn(want, ids)

    def test_validate_catches_problems(self):
        bad = {"oracles": {"s": {"kind": "static", "stage": "checks", "run": ["nope/*.py"]},
                           "x": {"kind": "magic", "stage": "later"}},
               "types": [{"id": "a", "paths": ["*"], "static": ["s"], "behavioral": [], "cross": ["s"]},
                         {"id": "a", "static": ["zz"], "behavioral": {"none": " "}, "cross": ["s"]}]}
        errs = "\n".join(matrix.validate(bad))
        for frag in ("match no file", "kind must be", "stage must be", "no behavioral",
                     "is static, listed as cross", "duplicate id", "needs paths", "unknown oracle zz",
                     "behavioral must list oracles or give"):
            self.assertIn(frag, errs)


class TestSelection(unittest.TestCase):
    def test_always(self):
        self.assertTrue({"ip-map", "okf", "secrets", "commits", "syntax"} <= oracles(["foo.txt"]))

    def test_docs(self):
        o = oracles(["docs/a.md"])
        self.assertIn("links", o)
        self.assertNotIn("mkdocs-build", o)  # stage ci, not run here
        self.assertNotIn("manifests", o)

    def test_removed_file_checks_links(self):
        self.assertIn("links", oracles(["x.txt"], ["x.txt"]))
        self.assertNotIn("links", oracles(["x.txt"]))

    def test_stack(self):
        o = oracles(["deploy/paperless/terminy/x.py"])
        self.assertTrue({"manifests", "deploy-docs", "paperless-tests"} <= o)
        self.assertIn("deploy/paperless/terminy/test_terminy.py", scripts(["deploy/paperless/terminy/x.py"]))

    def test_service_folders(self):
        self.assertIn("service-facts", oracles(["foo.txt"]))  # HOM-380: always
        self.assertNotIn("service-folder-tests", oracles(["foo.txt"]))
        self.assertIn("service-folder-tests", oracles([".ai/cezar/services/paperless/card.md"]))
        self.assertIn("service-folder-tests", oracles(["scripts/okf/service_facts.py"]))

    def test_poczta_by_shared_files(self):
        self.assertIn("poczta-tests", oracles(["scripts/jev/jev.py"]))
        self.assertIn("poczta-tests", oracles(["deploy/homepage/hoststats/hoststats.py"]))

    def test_macierz_change_runs_replay(self):  # HOM-384
        self.assertIn("macierz-replay", oracles(["scripts/agent/macierz"]))
        self.assertIn("macierz-replay", oracles(["scripts/agent/pojemnosc"]))
        self.assertNotIn("macierz-replay", oracles(["scripts/agent/handoff"]))

    def test_replay_check_skips_without_ledger(self):
        env = {**os.environ, "ZDARZENIA_PLIK": os.path.join(_mkdtemp(), "none.jsonl")}
        r = subprocess.run([sys.executable, os.path.join(HERE, "check_macierz_replay.py")],
                           capture_output=True, text=True, env=env)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("SKIP no ledger", r.stdout)

    def test_checks_change_runs_everything(self):
        every = {o for o, d in M["oracles"].items() if d["stage"] == "checks"}
        self.assertEqual(oracles(["scripts/checks/check_links.py"]), every)
        self.assertEqual(oracles([".ai/verifiability-matrix.json"]), every)

    def test_all_flag(self):
        got = {s for _, s, _ in run_checks.select([], set(), True, M) if s}
        self.assertIn("scripts/agent/test_zdarzenie.py", got)
        self.assertIn("scripts/checks/test_matrix.py", got)

    def test_class_c_excludes_okf_cards(self):
        ids = [t["id"] for t in matrix.types_for(M, [".ai/okf/backup.md"])]
        self.assertIn("okf-card", ids)
        self.assertNotIn("class-c", ids)
        self.assertIn("class-c", [t["id"] for t in matrix.types_for(M, [".ai/cezar/workflows/x.yaml"])])

    def test_workflow_type_rows(self):  # HOM-535: process changes get the WF review rows
        for path in (".ai/cezar/workflows/homelab-pr.yaml", "scripts/agent/automerge",
                     "scripts/agent/handoff", "scripts/smoke/renowacja.py", "scripts/agent/macierz",
                     ".ai/verifiability-matrix.json", ".claude/hooks/macierz-akcji.py"):
            with self.subTest(path):
                self.assertIn("workflow", [t["id"] for t in matrix.types_for(M, [path])])
        for path in ("scripts/agent/zdarzenie", "docs/clean-ai-workflow.md", ".ai/okf/verifiability.md"):
            with self.subTest(path):
                self.assertNotIn("workflow", [t["id"] for t in matrix.types_for(M, [path])])
        rows = [r for tid, r in matrix.review_rows(matrix.types_for(M, ["scripts/agent/automerge"]))
                if tid == "workflow"]
        for want in ("WF-03", "WF-04", "WF-07", "WF-08", "HOM-527"):
            self.assertEqual(sum(want in r for r in rows), 1, want)

    def test_review_rows_deduplicated(self):
        types = matrix.types_for(M, ["docs/a.md", "README.md"])
        rows = matrix.review_rows(types)
        self.assertEqual(len(rows), len({r for _, r in rows}))
        self.assertEqual(rows[0][0], "any")


class TestSyntax(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.TemporaryDirectory()

    def tearDown(self):
        self.d.cleanup()

    def put(self, name, text):
        p = os.path.join(self.d.name, name)
        with open(p, "w") as f:
            f.write(text)
        return p

    def test_kinds_and_errors(self):
        self.assertIsNone(check_syntax.check(self.put("a.py", "x = 1\n")))
        self.assertIn("line 1", check_syntax.check(self.put("b.py", "def (:\n")))
        self.assertIsNotNone(check_syntax.check(self.put("tool", "#!/usr/bin/env python3\nif\n")))
        self.assertIsNotNone(check_syntax.check(self.put("c.sh", "if then fi\n")))
        self.assertIsNone(check_syntax.check(self.put("d.sh", "echo ok\n")))
        self.assertIsNotNone(check_syntax.check(self.put("run", "#!/bin/bash\nfi\n")))
        self.assertIsNotNone(check_syntax.check(self.put("e.json", "{,}")))
        err = check_syntax.check(self.put("f.yaml", "a:\n\tb: 1\n"))
        self.assertIsNotNone(err)  # PyYAML error with PyYAML, tab lint without it
        if check_syntax.yaml is None:
            self.assertIn("tab", err)
        self.assertIsNone(check_syntax.check(self.put("h.yaml", "a:\n  b: 1\n")))
        self.assertIsNone(check_syntax.check(self.put("i.yaml", "p: !include_dir_named x\nq: !!python/name:m.f\n")))
        self.assertIsNone(check_syntax.check(self.put("g.txt", "def (:")))

    def test_yaml_lint_without_pyyaml(self):
        with mock.patch.object(check_syntax, "yaml", None):
            self.assertIn("tab", check_syntax.check(self.put("f.yaml", "a:\n\tb: 1\n")))

    def test_cli_exit(self):
        bad = self.put("b.py", "def (:\n")
        out = subprocess.run([sys.executable, os.path.join(HERE, "check_syntax.py"), bad],
                             capture_output=True, text=True)
        self.assertEqual(out.returncode, 1)
        self.assertIn("FAIL", out.stdout)


class TestShown(unittest.TestCase):
    """HOM-779: a passing check prints its warnings and last line, a failing one everything."""

    TEXT = "start\nWARN a\nnoise\n\nOK all\n"

    def test_pass_is_short(self):
        self.assertEqual(run_checks.shown(self.TEXT, 0), ["WARN a", "OK all"])
        self.assertEqual(run_checks.shown("", 0), [])

    def test_warnings_are_capped(self):
        text = "\n".join(["WARN %d" % i for i in range(30)] + ["x" * 1000])
        out = run_checks.shown(text, 0)
        self.assertEqual((len(out), len(out[-1])), (11, 300))

    def test_failure_is_complete(self):
        self.assertEqual(run_checks.shown(self.TEXT, 1), ["start", "WARN a", "noise", "", "OK all"])

    def captured(self, argv, env):
        """True when main() captures the output of the check it runs."""
        done = subprocess.CompletedProcess([], 0, "OK\n")
        with mock.patch.dict(os.environ, env), \
             mock.patch.object(sys, "argv", ["run_checks.py", "--no-events", *argv]), \
             mock.patch.object(run_checks, "changed_files", return_value=(["README.md"], set())), \
             mock.patch.object(run_checks, "select", return_value=[("links", "scripts/checks/x.py", "t")]), \
             mock.patch.object(run_checks.subprocess, "run", return_value=done) as run, \
             mock.patch("builtins.print"):
            self.assertEqual(run_checks.main(), 0)
        return "stdout" in run.call_args.kwargs

    def test_ci_and_verbose_print_everything(self):
        self.assertTrue(self.captured([], {"CI": ""}))
        self.assertFalse(self.captured([], {"CI": "true"}))
        self.assertFalse(self.captured(["--verbose"], {"CI": ""}))


class TestLedger(unittest.TestCase):
    def test_events_pass_first_then_fail(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "z.jsonl")
            with mock.patch.dict(os.environ, {"ZDARZENIA_PLIK": path, "CLAUDE_CODE_SESSION_ID": "s1"}):
                # the module reads ZDARZENIA_PLIK at import, so record() loads it fresh
                run_checks.record([("links", "static", "check_links.py", False, "exit 1"),
                                   ("agent-tests", "behavioral", "test_a.py", True, ""),
                                   ("agent-tests", "behavioral", "test_b.py", False, "exit 1"),
                                   ("syntax", "static", "check_syntax.py", True, "")], "main", "HOM-394")
            with open(path) as f:
                ev = [json.loads(x) for x in f]
        self.assertEqual([(e["type"], e["data"]["oracle"]) for e in ev],
                         [("CHECK_PASSED", "syntax"), ("CHECK_FAILED", "links"), ("CHECK_FAILED", "agent-tests")])
        self.assertEqual(ev[2]["data"]["failed"], ["test_b.py"])
        self.assertEqual({e["issue"] for e in ev}, {"HOM-394"})
        self.assertEqual(ev[0]["session"], "s1")
        self.assertEqual(ev[0]["source"], "run_checks")

    def test_ledger_error_only_warns(self):
        with mock.patch.object(run_checks, "ZDARZENIE", "/nonexistent/zdarzenie"), \
                mock.patch("sys.stderr") as err:
            run_checks.record([("x", "static", "a", True, "")], "main", "HOM-1")
        self.assertTrue(err.write.called)

    def test_issue_from_branch(self):
        with mock.patch.object(run_checks, "git", side_effect=lambda *a: "pawel/hom-394-macierz\n"):
            self.assertEqual(run_checks.issue_of("main"), "HOM-394")
        with mock.patch.object(run_checks, "git",
                               side_effect=lambda *a: "main\n" if a[0] == "rev-parse" else "x\n\nCloses HOM-12\n"):
            self.assertEqual(run_checks.issue_of("main"), "HOM-12")


if __name__ == "__main__":
    unittest.main()
