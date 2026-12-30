#!/usr/bin/env python3
"""HOM-1634: a verdict reader tolerates trailing `Exit yes|no` lines and nothing else.
Run: python3 -m unittest .ai/platform/engine/orca/kod/test_verdict_exit.py"""
import contextlib
import glob
import importlib.machinery
import importlib.util
import io
import os
import re
import shutil
import subprocess
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "../../../../.."))
WORKFLOWS = os.path.join(ROOT, ".ai", "orca", "workflows")
READER = re.compile(r'^\s*(\[ "\$\(.*= "VERDICT: pass" \])\s*$', re.M)

# (review text, passes)
CASES = [
    ("T\nVERDICT: pass\n", True),
    ("T\nVERDICT: pass\nExit yes\n", True),
    ("T\nVERDICT: pass\nExit no\n\n", True),
    ("T\nVERDICT: pass\nExit yes\nExit no\n", True),
    ("T\nVERDICT: fail\nExit yes\n", False),
    ("T\nVERDICT: fail\n", False),
    ("T\nVERDICT: pass\nthanks\n", False),
    ("T\nVERDICT: pass\nExit yes\nthanks\n", False),
    ("T\nVERDICT: pass\nExit maybe\n", False),
    ("T\nVERDICT: pass\nExit yes please\n", False),
    ("T\nExit yes\nVERDICT: fail\n", False),
    ("Exit yes\n", False),
]


def load(path):
    loader = importlib.machinery.SourceFileLoader("m" + str(abs(hash(path))), path)
    spec = importlib.util.spec_from_loader(loader.name, loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod


class Readers(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp)

    def write(self, text, name="orca-review.md"):
        p = os.path.join(self.tmp, name)
        with open(p, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
        return p

    def test_no_workflow_keeps_the_last_line_reader(self):
        """HOM-805: every review workflow reads the verdict with werdykt (below), none by its last line."""
        for p in sorted(glob.glob(os.path.join(WORKFLOWS, "*.yaml"))):
            with open(p, encoding="utf-8") as f:
                self.assertIsNone(READER.search(f.read()), os.path.basename(p))

    def test_werdykt_tolerates_trailing_exit_lines_after_a_matrix(self):
        w = load(WERDYKT)
        for text, ok in CASES:
            self.assertEqual(w.verdict(MATRIX + text)[0] == "pass", ok, repr(text))
            self.assertEqual(w.main([self.write(MATRIX + text)]) == 0, ok, repr(text))

    def test_every_review_workflow_reads_the_verdict_with_werdykt(self):
        """HOM-805 A3: the verdict step of each review workflow calls the pinned werdykt with its own
        name (werdykt.ROWS), and the old last-line reader is gone."""
        for wf in ("pr-review", "pr-review-b", "homelab-pr", "host-op", "pve-diagnoza"):
            with open(os.path.join(WORKFLOWS, wf + ".yaml"), encoding="utf-8") as f:
                text = f.read()
            self.assertIsNone(READER.search(text), wf)
            self.assertRegex(text, r'python3 -I "\$[\w/$.]*werdykt[^"]*" --workflow %s "\$f"' % wf, wf)

    def test_hostop_review_ok(self):
        """HOM-2138: hostop judges with werdykt (installed next to it; here the repo copy)."""
        hostop = load(os.path.join(ROOT, ".ai", "orca", "host-op", "hostop.py"))
        hostop.WERDYKT = WERDYKT
        rows = "".join("| %s | PASS | x |\n" % r for r in ("A1", "P1", "P2", "P3", "P4", "P5"))
        for text, ok in CASES:
            d = os.path.join(self.tmp, "h")
            os.makedirs(d, exist_ok=True)
            with open(os.path.join(d, hostop.REVIEW), "w", encoding="utf-8") as f:
                f.write("Plan: abc\n| # | Result | Evidence |\n|---|---|---|\n" + rows + text)
            self.assertEqual(hostop.review_ok(d, "abc") is None, ok, repr(text))

    def test_weryfikatory_gate_replaces_the_verdict_before_exit_lines(self):
        w = load(os.path.join(HERE, "weryfikatory"))
        ver = self.write("| V1 docs | FAIL | a:1 |\nVERDICT: fail\n", "ver.md")
        rev = self.write("| V1 docs | PASS | a:1 |\nVERDICT: pass\nExit yes\n")
        self.assertEqual(w.gate(rev, ver), ["V1"])
        with open(rev, encoding="utf-8") as f:
            lines = f.read().splitlines()
        self.assertEqual(lines[-1], "VERDICT: fail")
        self.assertNotIn("VERDICT: pass", lines)


WERDYKT = os.path.join(HERE, "werdykt")
# HOM-805: a matrix with every row the strictest workflow requires
MATRIX = "PR: #1\nHead: abc\n\n| # | Result | Evidence |\n| -- | -- | -- |\n" + "".join(
    "| %s | PASS | a:1 |\n" % r for r in "A1 R1 R2 R3 R4 R5 R6 R7 R8 C1 C2 C3 C4".split())
REQ = ("R1", "C1")


class Werdykt(unittest.TestCase):
    """HOM-805: the verdict counted from the matrix rows (A1, A2)."""

    def setUp(self):
        self.w = load(WERDYKT)
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp)

    def v(self, text, rows=REQ):
        return self.w.verdict(text, rows)

    def test_a1_fail_row_with_verdict_pass_fails(self):
        text = MATRIX.replace("| C1 | PASS |", "| C1 | FAIL |") + "\nVERDICT: pass\n"
        self.assertEqual(self.v(text), ("fail", "row C1 is FAIL, the last line is 'VERDICT: pass'"))

    def test_a2_no_matrix_missing_rows_or_odd_results_fail(self):
        cases = {
            "no matrix": "PR: #1\nHead: abc\n\nall good\n\nVERDICT: pass\n",
            "table without Result column": "| # | Wynik |\n| -- | -- |\n| R1 | PASS |\n| C1 | PASS |\nVERDICT: pass\n",
            "missing row": MATRIX.replace("| C1 | PASS | a:1 |\n", "") + "VERDICT: pass\n",
            "row outside the matrix": MATRIX.replace("| C1 | PASS | a:1 |\n", "") + "\nC1 below\n| C1 | PASS | a:1 |\nVERDICT: pass\n",
            "unknown result": MATRIX.replace("| C1 | PASS |", "| C1 | OK |") + "VERDICT: pass\n",
            "empty result": MATRIX.replace("| C1 | PASS |", "| C1 |  |") + "VERDICT: pass\n",
            "short row": MATRIX + "| C9 |\nVERDICT: pass\n",
            "result in another column": MATRIX.replace("| C1 | PASS | a:1 |", "| C1 | maybe | PASS |") + "VERDICT: pass\n",
            "empty text": "",
        }
        for name, text in cases.items():
            with self.subTest(name):
                got, why = self.v(text)
                self.assertEqual(got, "fail")
                self.assertTrue(why, "a fail the report does not state prints its reason")

    def test_a2_pr_review_without_an_a_row_fails(self):
        """The pr-review prompt always demands at least one A<n> row (review 3990b478, A2)."""
        rows = self.w.ROWS["pr-review"]
        no_a = MATRIX.replace("| A1 | PASS | a:1 |\n", "") + "VERDICT: pass\n"
        self.assertEqual(self.v(no_a, rows), ("fail", "missing rows: A<n>"))
        derived = MATRIX.replace("| A1 |", "| A3 (derived: goal) |") + "VERDICT: pass\n"
        self.assertEqual(self.v(derived, rows), ("pass", ""))

    def test_a2_a_rows_follow_the_issue_labels_in_every_workflow(self):
        """A report whose only A row is A3 passes; prompts number A rows by the issue (review 91c474a3, C1)."""
        for wf, rows in self.w.ROWS.items():
            if wf == "pr-review-b":
                continue
            with self.subTest(wf):
                body = "".join("| %s | PASS | a:1 |\n" % r for r in rows if r != "A<n>")
                head = "| # | Result | Evidence |\n|---|---|---|\n"
                self.assertEqual(self.v(head + "| A3 | PASS | a:1 |\n" + body + "VERDICT: pass\n", rows), ("pass", ""))
                self.assertEqual(self.v(head + body + "VERDICT: pass\n", rows), ("fail", "missing rows: A<n>"))

    def test_an_escaped_pipe_in_a_cell_keeps_the_columns(self):
        """A criterion copied with `\\|` stays one cell (review ed4f6e3e, C1)."""
        rows = self.w.ROWS["host-op"]
        text = "| # | Criterion | Result | Evidence |\n|---|---|---|---|\n" + "".join(
            "| %s | a \\| b | PASS | e:1 |\n" % r for r in ["A2"] + list(rows[1:]))
        self.assertEqual(self.v(text + "VERDICT: pass\n", rows), ("pass", ""))
        self.assertEqual(self.v(text.replace("| P3 | a \\| b | PASS |", "| P3 | a \\| b | FAIL |")
                                + "VERDICT: pass\n", rows)[0], "fail")

    def test_a1_a_fail_row_is_never_hidden(self):
        """Coordinator's limits on the loosened header (separator optional)."""
        bad = "| C2 | FAIL | x:1 |\n"
        cases = {
            "no separator": MATRIX.replace("| -- | -- | -- |\n", "") + bad,
            "second table": MATRIX + "\n## More\n\n| # | Result | Evidence |\n| -- | -- | -- |\n" + bad,
            "indented row": MATRIX + "   " + bad,
            "required row twice, PASS and FAIL": MATRIX + "| C1 | FAIL | x:1 |\n",
            "4-column table": "| # | Criterion | Result | Evidence |\n| -- | -- | -- | -- |\n"
                              "| R1 | a | PASS | a:1 |\n| C1 | b | FAIL | b:1 |\n",
        }
        for name, text in cases.items():
            with self.subTest(name):
                self.assertEqual(self.v(text + "\nVERDICT: pass\n")[0], "fail")

    def test_valid_matrices_pass(self):
        cases = {
            "3 columns": MATRIX,
            "no separator under the header (run 34f31d21)": MATRIX.replace("| -- | -- | -- |\n", ""),
            "4 columns, result in column 3": "| # | Criterion | Result | Evidence |\n|---|---|---|---|\n"
                                             "| R1 | a | PASS | a:1 |\n| C1 | b | N/A | docs only |\n",
            "row ID with a type word": MATRIX + "| V1 docs | PASS | a:1 |\n",
            "a table without Result column is not a matrix": MATRIX + "\n| a | b |\n| -- | -- |\n| x | FAIL |\n",
        }
        for name, text in cases.items():
            with self.subTest(name):
                self.assertEqual(self.v(text + "\nVERDICT: pass\nExit yes\n"), ("pass", ""))

    def test_a_report_that_states_its_fail_prints_nothing(self):
        """HOM-2024: the verdict step's output then ends with the report's own `VERDICT: fail`."""
        for text in (MATRIX.replace("| C1 | PASS |", "| C1 | FAIL |") + "VERDICT: fail\n",
                     "| S1 | FAIL | head checkout: abc |\nVERDICT: fail\n"):
            self.assertEqual(self.v(text), ("fail", ""))
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                self.assertEqual(self.w.main(["--workflow", "pr-review", self.write(text)]), 1)
            self.assertEqual(out.getvalue(), "")

    write = Readers.write


class HomelabPrStaleReview(unittest.TestCase):
    """HOM-805 A4: in homelab-pr the reviewer writes orca-review.md itself, so a file left by an
    earlier round or planted by branch code must not reach `verdict`. Runs the real `checks` and
    `verdict` nodes in a throwaway repo, with run_checks.py stubbed to pass."""

    def setUp(self):
        try:
            import yaml
        except ImportError:
            self.skipTest("PyYAML missing")
        with open(os.path.join(WORKFLOWS, "homelab-pr.yaml"), encoding="utf-8") as f:
            self.nodes = {n["id"]: n for n in yaml.safe_load(f)["nodes"]}
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)  # Windows: git objects are read-only
        self.origin, self.work = os.path.join(self.tmp, "o.git"), os.path.join(self.tmp, "w")
        git = lambda *a, cwd=None: subprocess.run(["git", *a], cwd=cwd or self.work, check=True,  # noqa: E731
                                                  capture_output=True, text=True).stdout.strip()
        git("init", "-q", "-b", "main", self.work, cwd=self.tmp)
        kod = os.path.join(self.work, ".ai", "platform", "engine")
        os.makedirs(os.path.join(kod, "checks", "kod"))
        os.makedirs(os.path.join(kod, "orca", "kod"))
        with open(os.path.join(kod, "checks", "kod", "run_checks.py"), "w") as f:
            f.write("print('checks ok')\n")
        if os.path.exists(WERDYKT):  # absent at the red commit: the test must fail, not error
            shutil.copy(WERDYKT, os.path.join(kod, "orca", "kod", "werdykt"))
        git("add", ".")
        git("-c", "user.email=t@example.invalid", "-c", "user.name=t", "commit", "-qm", "init")
        git("clone", "-q", "--bare", self.work, self.origin, cwd=self.tmp)
        git("remote", "add", "origin", self.origin)
        git("fetch", "-q", "origin")
        self.review = os.path.join(self.work, ".git", "orca-review.md")

    def node(self, nid):
        return subprocess.run(["bash", "-c", self.nodes[nid]["command"]], cwd=self.work,
                              env=dict(os.environ, ORCA_BASE="main"), capture_output=True, text=True)

    def test_a4_stale_pass_from_an_earlier_round_fails(self):
        with open(self.review, "w", encoding="utf-8") as f:
            f.write("Task: HOM-1\n" + MATRIX + "VERDICT: pass\n")
        self.assertEqual(self.node("verdict").returncode, 0)  # a fresh review of this round passes
        p = self.node("checks")  # next round: the branch code ran, the reviewer wrote nothing
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertFalse(os.path.exists(self.review))
        self.assertEqual(self.node("verdict").returncode, 1)

    def test_a1_fail_row_with_verdict_pass_fails(self):
        with open(self.review, "w", encoding="utf-8") as f:
            f.write("Task: HOM-1\n" + MATRIX.replace("| R4 | PASS |", "| R4 | FAIL |") + "VERDICT: pass\n")
        p = self.node("verdict")
        self.assertEqual(p.returncode, 1)
        self.assertIn("row R4 is FAIL", p.stdout)
        self.assertEqual(p.stdout.strip().splitlines()[-1], "VERDICT: pass")  # complaint before the report


if __name__ == "__main__":
    unittest.main()
