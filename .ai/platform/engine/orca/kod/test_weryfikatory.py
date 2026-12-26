#!/usr/bin/env python3
"""Tests of .ai/platform/engine/orca/kod/weryfikatory (HOM-683): one model call per PR head for all
review rows V of the Verifiability Matrix (HOM-1952), answer parsing and the gate in the `verdict` node.
Run: python3 -m unittest .ai/platform/engine/orca/kod/test_weryfikatory.py"""
import importlib.machinery
import importlib.util
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "../../../../.."))
sys.path.insert(0, os.path.join(ROOT, ".ai/platform/engine/checks/kod"))
import matrix  # noqa: E402


def load(name):
    loader = importlib.machinery.SourceFileLoader(name.replace("-", "_"), os.path.join(HERE, name))
    spec = importlib.util.spec_from_loader(loader.name, loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod


w = load("weryfikatory")

MATRIX = {"types": [
    {"id": "docs", "paths": ["docs/*", "*.md"], "review": ["Changed docs describe the code at HEAD"]},
    {"id": "okf-card", "paths": [".ai/okf/*"], "review": ["Every changed card fact matches the code"]},
    {"id": "script", "paths": ["scripts/*"], "exclude": ["scripts/x/*"], "review": []},
]}
TASK = ("PR: #5\nHead: %s\nBase: main\n"
        "V: docs | Changed docs describe   the code at HEAD\n"
        "V: okf-card | Every changed card fact matches the code\n"
        "K: a.md | decision\n\n"
        "PR body\nV: docs | author text, not a row\n") % ("a" * 40)


def answer(text, cost=0.01, **extra):
    return dict({"type": "result", "subtype": "success", "is_error": False, "result": text,
                 "total_cost_usd": cost}, **extra)


class RowsTest(unittest.TestCase):
    def test_rows_come_from_the_header_only(self):
        self.assertEqual(w.rows(TASK), [("docs", "Changed docs describe the code at HEAD"),
                                        ("okf-card", "Every changed card fact matches the code")])
        self.assertEqual(w.rows("PR: #5\n\nV: docs | x\n"), [])
        self.assertEqual(w.rows(None), [])

    def test_files_of_a_row_use_the_matrix_selection(self):
        changed = ["docs/a.md", "README.md", ".ai/okf/c.md", "scripts/x/y", "scripts/z"]
        self.assertEqual(w.files_for(MATRIX, "docs", "row", changed), ["docs/a.md", "README.md", ".ai/okf/c.md"])
        self.assertEqual(w.files_for(MATRIX, "okf-card", "row", changed), [".ai/okf/c.md"])
        self.assertEqual(w.files_for(MATRIX, "script", "row", changed), ["scripts/z"])
        self.assertEqual(w.files_for(MATRIX, "unknown", "row", changed), [])

    def test_same_selection_as_pr_review(self):
        # The rows a PR gets from .ai/platform/engine/pr-flow/kod/pr-review (matrix.review_rows) all find their files.
        m = matrix.load()
        changed = ["docs/pr-review.md", ".ai/okf/pr-review.md", ".ai/platform/engine/orca/kod/weryfikatory"]
        for tid, row in matrix.review_rows(matrix.types_for(m, changed)):
            with self.subTest(tid):
                self.assertTrue(w.files_for(m, tid, row, changed))


class ParseTest(unittest.TestCase):
    DIFF = "+++ b/docs/a.md\n+Run `.ai/platform/engine/pr-flow/kod/foo --bar` daily.\n"

    def test_pass_fail_na_with_evidence(self):
        self.assertEqual(w.parse("ok\nRESULT V1: PASS\nEVIDENCE V1: docs/a.md:3", 1, self.DIFF),
                         ("PASS", "docs/a.md:3"))
        self.assertEqual(w.parse("RESULT V1: FAIL\nEVIDENCE V1: docs/a.md:2 names a missing flag", 1, self.DIFF),
                         ("FAIL", "docs/a.md:2 names a missing flag"))
        self.assertEqual(w.parse("RESULT V1: N/A\nEVIDENCE V1: no docs changed", 1, self.DIFF),
                         ("N/A", "no docs changed"))

    def test_fail_with_a_diff_fragment_counts(self):
        self.assertEqual(w.parse("RESULT V1: FAIL\nEVIDENCE V1: `.ai/platform/engine/pr-flow/kod/foo --bar`", 1, self.DIFF)[0], "FAIL")

    def test_fail_without_evidence_is_unverified(self):
        for text in ("RESULT V1: FAIL\nEVIDENCE V1: the docs are wrong", "RESULT V1: FAIL",
                     "RESULT V1: FAIL\nEVIDENCE V1: `not in the diff at all`"):
            with self.subTest(text):
                result, ev = w.parse(text, 1, self.DIFF)
                self.assertEqual(result, "N/A")
                self.assertTrue(ev.startswith(w.UNVERIFIED), ev)

    def test_garbage_is_unverified_never_pass(self):
        for text in ("", "PASS", "RESULT V1: MAYBE\nEVIDENCE V1: x:1", None):
            with self.subTest(text):
                result, ev = w.parse(text, 1, self.DIFF)
                self.assertEqual(result, "N/A")
                self.assertTrue(ev.startswith(w.UNVERIFIED), ev)

    def test_last_result_wins_and_trailing_lines_are_ignored(self):
        # Managed settings make the model add a status line after the answer (probe 2026-12-13).
        text = "RESULT V1: PASS\nEVIDENCE V1: a:1\nRESULT V1: FAIL\nEVIDENCE V1: docs/a.md:2\n\nExit yes"
        self.assertEqual(w.parse(text, 1, self.DIFF), ("FAIL", "docs/a.md:2"))

    def test_evidence_is_one_short_table_cell(self):
        result, ev = w.parse("RESULT V1: PASS\nEVIDENCE V1: a|b:1 " + "x" * 500, 1, self.DIFF)
        self.assertNotIn("|", ev)
        self.assertLessEqual(len(ev), w.EVIDENCE_MAX)

    def test_a_row_reads_only_its_own_lines(self):  # HOM-1952
        text = ("RESULT V1: PASS\nEVIDENCE V1: a:1\nRESULT V12: FAIL\nEVIDENCE V12: docs/a.md:2\n"
                "RESULT V3: PASS\nRESULT: PASS\nEVIDENCE: b:1")
        self.assertEqual(w.parse(text, 1, self.DIFF), ("PASS", "a:1"))
        self.assertEqual(w.parse(text, 12, self.DIFF), ("FAIL", "docs/a.md:2"))
        self.assertEqual(w.parse(text, 3, self.DIFF), ("PASS", "-"))
        result, ev = w.parse(text, 2, self.DIFF)
        self.assertEqual(result, "N/A")
        self.assertTrue(ev.startswith(w.UNVERIFIED), ev)


class OutcomeTest(unittest.TestCase):
    def test_answer_and_cost(self):
        self.assertEqual(w.outcome(answer("RESULT: PASS", 0.25)), ("RESULT: PASS", 0.25, None))

    def test_missing_cost_is_unknown(self):  # HOM-2010
        for cost in (None, True, "abc"):
            self.assertIsNone(w.outcome(answer("RESULT: PASS", cost))[1])
        self.assertEqual(w.outcome(answer("RESULT: PASS", 0))[1], 0)
        self.assertIsNone(w.outcome(None)[1])

    def test_errors_and_usage_limit_are_reasons(self):
        for event in (answer("You've hit your 5-hour limit", 0, api_error_status=429),
                      answer("x", 0.1, is_error=True), {"type": "result", "subtype": "error_max_turns",
                                                        "total_cost_usd": 0.3},
                      None, "not json"):
            with self.subTest(event):
                text, _, reason = w.outcome(event)
                self.assertIsNone(text)
                self.assertTrue(reason)


class VerifyTest(unittest.TestCase):
    def setUp(self):
        self.prompts = []

    def call(self, prompt):
        """A model that passes every row the prompt asks about."""
        self.prompts.append(prompt)
        return answer("\n".join("RESULT V%s: PASS\nEVIDENCE V%s: docs/a.md:1" % (n, n)
                                for n in re.findall(r"^V(\d+) \(type ", prompt, re.M)), 0.02)

    def test_three_rows_one_call_three_results(self):  # HOM-1952 A1, A2
        rows = [("docs", "row one"), ("okf-card", "row two"), ("script", "row three")]
        files = {"docs": ["docs/a.md"], "okf-card": [".ai/okf/c.md", "docs/a.md"], "script": ["scripts/z"]}

        def call(prompt):
            self.prompts.append(prompt)
            return answer("RESULT V1: PASS\nEVIDENCE V1: docs/a.md:1\nRESULT V2: FAIL\n"
                          "EVIDENCE V2: .ai/okf/c.md:4 wrong port\nRESULT V3: N/A\nEVIDENCE V3: no script", 0.02)
        out, cost = w.verify(rows, lambda tid, row: files[tid], lambda f: "+diff of " + " ".join(f), call, "BODY")
        self.assertEqual(len(self.prompts), 1)
        self.assertEqual([(r["n"], r["tid"], r["result"], r["evidence"]) for r in out],
                         [(1, "docs", "PASS", "docs/a.md:1"), (2, "okf-card", "FAIL", ".ai/okf/c.md:4 wrong port"),
                          (3, "script", "N/A", "no script")])
        self.assertEqual(cost, 0.02)
        for text in ("row one", "row two", "row three", "BODY", "Files: .ai/okf/c.md, docs/a.md\n",
                     "+diff of docs/a.md .ai/okf/c.md scripts/z\n"):  # each file once
            self.assertEqual(self.prompts[0].count(text), 1, text)
        head = w.render(out, "sonnet", cost).splitlines()[0]
        self.assertIn("1 call(s), cost 0.0200 USD", head)

    def test_more_rows_than_the_old_call_limit_are_all_judged(self):  # HOM-1952 A1
        out, _ = w.verify([("docs", "row %d" % i) for i in range(12)], lambda tid, row: ["docs/a.md"],
                          lambda f: "+x", self.call, "")
        self.assertEqual(len(self.prompts), 1)
        self.assertEqual([r["result"] for r in out], ["PASS"] * 12)

    def test_a_row_the_answer_skips_is_unverified(self):  # HOM-1952
        out, _ = w.verify([("docs", "one"), ("docs", "two")], lambda tid, row: ["docs/a.md"], lambda f: "+x",
                          lambda p: answer("RESULT V1: PASS\nEVIDENCE V1: docs/a.md:1"), "")
        self.assertEqual([r["result"] for r in out], ["PASS", "N/A"])
        self.assertTrue(out[1]["evidence"].startswith(w.UNVERIFIED))

    def test_fail_fragment_must_come_from_the_rows_own_files(self):  # HOM-1952
        out, _ = w.verify([("docs", "one"), ("script", "two")],
                          lambda tid, row: ["docs/a.md"] if tid == "docs" else ["scripts/z"],
                          lambda f: "+changed in " + " ".join(f),
                          lambda p: answer("\n".join("RESULT V%d: FAIL\nEVIDENCE V%d: `changed in scripts/z`" % (n, n)
                                                     for n in (1, 2))), "")
        self.assertEqual([r["result"] for r in out], ["N/A", "FAIL"])
        self.assertTrue(out[0]["evidence"].startswith(w.UNVERIFIED))

    def test_unknown_cost_is_not_zero(self):  # HOM-2010
        for cost, want in ((None, "1 call(s), cost unknown"), (0.1, "1 call(s), cost 0.1000 USD"),
                           (0, "1 call(s), cost 0.0000 USD")):
            out, got = w.verify([("docs", "one")], lambda tid, row: ["docs/a.md"], lambda f: "+x",
                                lambda p: answer("RESULT V1: PASS\nEVIDENCE V1: docs/a.md:1", cost), "")
            self.assertIn(want, w.render(out, "sonnet", got).splitlines()[0])

    def test_rows_without_a_call(self):
        rows = [("model-prompt", "M9: pass run abc head def"), ("docs", "row"), ("other", "row")]
        out, _ = w.verify(rows, lambda tid, row: ["docs/a.md"] if tid == "docs" else [], lambda f: "+x",
                          self.call, "")
        self.assertEqual(len(self.prompts), 1)
        self.assertNotIn("M9: pass", self.prompts[0])
        self.assertTrue(out[0]["evidence"].startswith(w.UNVERIFIED))  # script-written row
        self.assertEqual(out[1]["result"], "PASS")
        self.assertEqual(out[2]["result"], "N/A")  # no file of the type: does not concern the change
        self.assertFalse(out[2]["evidence"].startswith(w.UNVERIFIED))

    def test_static_m9_row_is_unverified_when_the_script_wrote_m9_pass(self):
        # review A of #1308 C1: no call sees the `M9: pass` header row, its only evidence
        rows = [("model-prompt", "M9: the evaluation of the head commit passed"),
                ("model-prompt", "M9: pass for head abc by merge-guard's eval stage")]
        out, cost = w.verify(rows, lambda tid, row: ["p.md"], lambda f: "+x", self.call, "")
        self.assertEqual(self.prompts, [])
        self.assertEqual([r["result"] for r in out], ["N/A", "N/A"])
        self.assertTrue(all(r["evidence"].startswith(w.UNVERIFIED) for r in out))
        self.assertIn("0 call(s), cost 0.0000 USD", w.render(out, "sonnet", cost).splitlines()[0])
        out, _ = w.verify(rows[:1], lambda tid, row: ["p.md"], lambda f: "+x", self.call, "")
        self.assertEqual((len(self.prompts), out[0]["result"]), (1, "PASS"))  # no M9 pass row: judged

    def test_a_failing_call_leaves_every_row_unverified(self):
        def boom(prompt):
            raise OSError("claude missing")
        for call in (boom, lambda p: answer("limit", 0, api_error_status=429)):
            out, _ = w.verify([("docs", "r"), ("docs", "s")], lambda t, row: ["docs/a.md"], lambda f: "+x", call, "")
            self.assertEqual([r["result"] for r in out], ["N/A", "N/A"])
            self.assertTrue(all(r["evidence"].startswith(w.UNVERIFIED) for r in out))

    def test_call_asks_for_the_5m_cache(self):
        # HOM-1648: a verifier is one short session; it must not write the 1 h cache.
        from unittest import mock
        done = mock.Mock(stdout="{}")
        with mock.patch.object(w.subprocess, "run", return_value=done) as run:
            w.claude_call("sonnet", ".")("p")
        self.assertEqual(run.call_args.kwargs["env"]["CLAUDE_CODE_PROMPT_CACHE_TTL"], "5m")

    def test_command_names_the_model_and_stays_read_only(self):
        cmd = w.command("sonnet")
        self.assertEqual(cmd[cmd.index("--model") + 1], "sonnet")
        self.assertEqual(cmd[cmd.index("--tools") + 1], "Read,Grep,Glob")
        self.assertIn("--strict-mcp-config", cmd)
        self.assertEqual(cmd[cmd.index("--setting-sources") + 1], "")
        self.assertNotIn("--dangerously-skip-permissions", cmd)
        self.assertIn("--max-turns", cmd)


class ReportTest(unittest.TestCase):
    RESULTS = [{"n": 1, "tid": "docs", "result": "PASS", "evidence": "docs/a.md:1", "call": True},
               {"n": 2, "tid": "okf-card", "result": "FAIL", "evidence": ".ai/okf/c.md:4 wrong port",
                "call": True},
               {"n": 3, "tid": "x", "result": "N/A", "evidence": w.UNVERIFIED + " no RESULT line in the answer",
                "call": True}]

    def test_render_and_read_back(self):
        text = w.render(self.RESULTS, "sonnet", 0.3)
        self.assertIn("sonnet", text)
        self.assertIn("0.3000 USD", text)
        self.assertEqual(w.read_rows(text), {"V1": "PASS", "V2": "FAIL", "V3": "N/A"})

    def gate(self, review):
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp)
        rf, vf = os.path.join(tmp, "orca-review.md"), os.path.join(tmp, "orca-weryfikatory.md")
        with open(rf, "w", encoding="utf-8") as f:
            f.write(review)
        with open(vf, "w", encoding="utf-8") as f:
            f.write(w.render(self.RESULTS, "sonnet", 0.3))
        dropped = w.gate(rf, vf)
        with open(rf, encoding="utf-8") as f:
            return dropped, f.read()

    def test_gate_fails_a_review_that_drops_a_verifier_fail(self):
        review = ("PR: #5\nHead: x\n| # | Result | Evidence |\n| -- | -- | -- |\n"
                  "| V1 docs | PASS | docs/a.md:1 |\n| V2 okf-card | PASS | .ai/okf/c.md:1 |\n"
                  "| V3 x | PASS | a:1 |\nVERDICT: pass\n")
        dropped, text = self.gate(review)
        self.assertEqual(dropped, ["V2"])
        self.assertEqual(text.rstrip("\n").splitlines()[-1], "VERDICT: fail")
        self.assertIn("V2", text.split("| V3 x | PASS | a:1 |")[1])

    def test_gate_keeps_a_review_that_carries_the_fail(self):
        review = ("| V1 docs | PASS | docs/a.md:1 |\n| V2 okf-card | FAIL | .ai/okf/c.md:4 |\n"
                  "VERDICT: fail\n")
        self.assertEqual(self.gate(review), ([], review))

    def test_gate_without_a_verifier_file_fails(self):
        # review A of #1308 C2: a missing pinned result never lets the review through
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp)
        rf = os.path.join(tmp, "orca-review.md")
        with open(rf, "w", encoding="utf-8") as f:
            f.write("VERDICT: pass\n")
        with self.assertRaises(OSError):
            w.gate(rf, os.path.join(tmp, "missing.md"))


class WorkflowTest(unittest.TestCase):
    def setUp(self):
        try:
            import yaml  # noqa: F401
        except ImportError:
            self.skipTest("PyYAML missing")
        sys.path.insert(0, HERE)
        import silnik
        self.silnik = silnik
        self.wf = silnik.load_workflow(os.path.join(ROOT, ".ai/orca/workflows/pr-review.yaml"))
        self.nodes = {n["id"]: n for n in self.wf["nodes"]}

    def test_node_sits_before_the_reviewers_and_never_ends_the_run(self):
        nxt = lambda nid, port: self.silnik.next_node(self.wf, nid, port)  # noqa: E731
        self.assertEqual(nxt("checks", "pass"), "weryfikatory")
        self.assertEqual(nxt("weryfikatory", "pass"), "scope")
        self.assertEqual(nxt("weryfikatory", "fail"), "scope")
        node = self.nodes["weryfikatory"]
        self.assertEqual(node["type"], "check")
        cmd = " ".join(node["command"].split())
        # review A of #1308 C2: script and result in the run dir, out of the reviewer's reach
        self.assertIn('d="$ORCA_RUN_FILE.weryfikatory.d"', cmd)
        self.assertIn('--out "$d/orca-weryfikatory.md"', cmd)
        self.assertNotIn("$gd/weryfikatory.d", cmd)
        self.assertIn('git show "origin/$ORCA_BASE:.ai/platform/engine/orca/kod/weryfikatory"', cmd)
        self.assertIn('git show "origin/$ORCA_BASE:.ai/platform/engine/checks/kod/matrix.py"', cmd)
        self.assertIn("--model sonnet", cmd)
        self.assertGreater(node["timeoutMs"] / 1000, w.TIMEOUT)

    def test_verdict_gates_with_the_pinned_result_and_fails_without_it(self):
        cmd = " ".join(self.nodes["verdict"]["command"].split())
        self.assertIn('d="$ORCA_RUN_FILE.weryfikatory.d"', cmd)
        self.assertIn('[ -f "$d/orca-weryfikatory.md" ] || {', cmd)
        self.assertIn('python3 -I "$d/weryfikatory" gate --verifiers "$d/orca-weryfikatory.md" "$f" || exit 1', cmd)
        self.assertNotIn("$gd/weryfikatory.d", cmd)

    def test_prompt_reads_the_verifiers_and_has_c4(self):
        prompt = " ".join(self.nodes["review-opus"]["prompt"].split())
        self.assertIn("orca-weryfikatory.md", prompt)
        self.assertIn(w.UNVERIFIED, prompt)
        self.assertIn("C4 readability and maintainability", prompt)


class EndToEndTest(unittest.TestCase):
    """`weryfikatory run` in a git repo with a fake `claude`, then the `verdict` node's gate."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = tmp.name
        self.work = os.path.join(self.tmp, "w")
        os.makedirs(os.path.join(self.work, "docs"))
        self.git("init", "-q", "-b", "main", self.work, cwd=self.tmp)
        os.makedirs(os.path.join(self.work, ".ai"))
        with open(os.path.join(self.work, ".ai", "verifiability-matrix.json"), "w") as f:
            json.dump(MATRIX, f)
        self.commit("base")
        self.git("update-ref", "refs/remotes/origin/main", "HEAD")
        with open(os.path.join(self.work, "docs", "a.md"), "w") as f:
            f.write("Run `.ai/platform/engine/pr-flow/kod/foo --bar` daily.\n")
        self.commit("change")
        self.head = self.git("rev-parse", "HEAD")
        self.gd = os.path.join(self.work, ".git")
        self.runfile = os.path.join(self.tmp, "run.json")
        self.d = d = self.runfile + ".weryfikatory.d"
        self.pinned = os.path.join(d, "orca-weryfikatory.md")
        os.makedirs(d)
        shutil.copy(os.path.join(HERE, "weryfikatory"), d)
        shutil.copy(matrix.__file__, d)
        self.bin = os.path.join(self.tmp, "bin")
        os.makedirs(self.bin)
        with open(self.runfile, "w") as f:
            json.dump({"task": TASK.replace("a" * 40, self.head)}, f)

    def git(self, *args, cwd=None):
        return subprocess.run(["git", *args], cwd=cwd or self.work, check=True, capture_output=True,
                              text=True).stdout.strip()

    def commit(self, msg):
        self.git("add", ".")
        self.git("-c", "user.email=t@example.invalid", "-c", "user.name=t", "commit", "-qm", msg)

    def fake_claude(self, text):
        path = os.path.join(self.bin, "claude")
        with open(path, "w") as f:
            f.write("#!/bin/sh\ncat > /dev/null\nprintf '%%s' '%s'\n" % json.dumps(answer(text, 0.05)))
        os.chmod(path, os.stat(path).st_mode | stat.S_IEXEC)

    def run_script(self, *args):
        env = dict(os.environ, ORCA_RUN_FILE=self.runfile, ORCA_BASE="main",
                   PATH=self.bin + os.pathsep + os.environ.get("PATH", ""))
        return subprocess.run([sys.executable, "-I", os.path.join(self.d, "weryfikatory"),
                               *args], cwd=self.work, env=env, capture_output=True, text=True)

    @unittest.skipIf(os.name == "nt", "fake claude is a shell script")
    def test_run_writes_the_file_and_the_gate_reads_it(self):
        self.fake_claude("RESULT V1: FAIL\nEVIDENCE V1: docs/a.md:1 names a missing script")
        p = self.run_script("run", "--model", "sonnet", "--limit", "8", "--out", self.pinned)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        with open(self.pinned) as f:
            text = f.read()
        with open(os.path.join(self.gd, "orca-weryfikatory.md")) as f:
            self.assertEqual(f.read(), text)  # the reviewer's copy
        # docs has a file; okf-card has none: N/A without a call.
        self.assertEqual(w.read_rows(text), {"V1": "FAIL", "V2": "N/A"})
        self.assertIn("1 call", text)
        review = os.path.join(self.gd, "orca-review.md")
        with open(review, "w") as f:
            f.write("| V1 docs | PASS | docs/a.md:1 |\n| V2 okf-card | N/A | none |\nVERDICT: pass\n")
        os.remove(os.path.join(self.gd, "orca-weryfikatory.md"))  # the reviewer's copy does not count
        p = self.run_script("gate", "--verifiers", self.pinned, review)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        with open(review) as f:
            self.assertEqual(f.read().rstrip("\n").splitlines()[-1], "VERDICT: fail")

    def prompt_files(self, row):
        """The files the verifier of header line `V: docs | <row>` gets; the PR changes docs/a.md and scripts/z."""
        shared = {"types": [{"id": "docs", "paths": ["docs/*"], "review": ["Shared  row", "Docs row"]},
                            {"id": "script", "paths": ["scripts/*"], "review": ["Shared  row"]},
                            {"id": "okf-card", "paths": [".ai/okf/*"], "review": ["Shared  row"]}]}
        self.git("checkout", "-q", "--detach", "origin/main")
        with open(os.path.join(self.work, ".ai", "verifiability-matrix.json"), "w") as f:
            json.dump(shared, f)
        self.commit("shared matrix")
        self.git("update-ref", "refs/remotes/origin/main", "HEAD")
        for path in ("docs/a.md", "scripts/z", "other/n"):
            os.makedirs(os.path.dirname(os.path.join(self.work, path)), exist_ok=True)
            with open(os.path.join(self.work, path), "w") as f:
                f.write("text\n")
        self.commit("two types")
        with open(self.runfile, "w") as f:
            json.dump({"task": "PR: #5\nV: docs | %s\n\nbody\n" % row}, f)
        self.fake_claude("RESULT V1: PASS\nEVIDENCE V1: docs/a.md:1")
        prompt = os.path.join(self.tmp, "prompt")
        fake = os.path.join(self.bin, "claude")
        with open(fake) as f:
            text = f.read()
        with open(fake, "w") as f:
            f.write(text.replace("/dev/null", "'%s'" % prompt))
        p = self.run_script("run", "--model", "sonnet", "--out", self.pinned)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        with open(prompt) as f:
            return [line[len("+++ b/"):] for line in f.read().splitlines() if line.startswith("+++ b/")]

    @unittest.skipIf(os.name == "nt", "fake claude is a shell script")
    def test_shared_row_gets_files_of_all_its_types(self):  # HOM-2049 A1
        self.assertEqual(self.prompt_files("Shared row"), ["docs/a.md", "scripts/z"])

    @unittest.skipIf(os.name == "nt", "fake claude is a shell script")
    def test_single_type_row_gets_only_its_files(self):  # HOM-2049 A2
        self.assertEqual(self.prompt_files("Docs row"), ["docs/a.md"])

    @unittest.skipIf(os.name == "nt", "fake claude is a shell script")
    def test_stale_file_is_replaced_and_no_header_writes_no_rows(self):
        copy = os.path.join(self.gd, "orca-weryfikatory.md")
        for path in (copy, self.pinned):
            with open(path, "w") as f:
                f.write("| V1 docs | FAIL | stale:1 |\n")
        with open(self.runfile, "w") as f:
            json.dump({"task": "no header"}, f)
        p = self.run_script("run", "--model", "sonnet", "--limit", "8", "--out", self.pinned)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        for path in (copy, self.pinned):
            with open(path) as f:
                text = f.read()
            self.assertEqual(w.read_rows(text), {})
            self.assertIn("none", text)

    @unittest.skipIf(os.name == "nt", "shell gate")
    def test_gate_fails_without_the_pinned_result(self):
        review = os.path.join(self.gd, "orca-review.md")
        with open(review, "w") as f:
            f.write("VERDICT: pass\n")
        p = self.run_script("gate", "--verifiers", self.pinned, review)
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)


if __name__ == "__main__":
    unittest.main()
