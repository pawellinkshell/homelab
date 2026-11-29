#!/usr/bin/env python3
"""Tests of pr-utworz (HOM-645): the generated body passes check_forma."""
import importlib.machinery
import importlib.util
import os
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
_loader = importlib.machinery.SourceFileLoader("pr_utworz", os.path.join(HERE, "pr-utworz"))
_spec = importlib.util.spec_from_loader("pr_utworz", _loader)
pu = importlib.util.module_from_spec(_spec)  # type: ignore[arg-type]
_loader.exec_module(pu)
cf = pu.cf

ISSUE = "HOM-9\n\n## Kryteria akceptacji\n\n* A1: one\n* A2: two\n"
FILES = [{"filename": ".ai/okf/pr-review.md", "status": "modified"},
         {"filename": "docs/pr-review.md", "status": "modified"}]


class BodyTests(unittest.TestCase):
    def body(self, dowody, delty):
        cards = cf.dowody().changed_cards([f["filename"] for f in FILES])
        return pu.build_body("HOM-9", "Zmiana opisu.", pu.parse_dowody(dowody), pu.parse_delty(delty),
                             "", cf.klasa(FILES), cards)

    def test_generated_body_passes(self):
        b = self.body(["A1=`python3 t.py` OK", "A2=N/A: needs the host"], ["pr-review=Zmienione: forma"])
        self.assertEqual(cf.pr_findings("Tytuł PR", b, FILES, ISSUE), [], b)
        self.assertIn("Klasa: A", b)
        self.assertTrue(b.startswith("Closes HOM-9\n"))

    def test_missing_evidence_is_caught(self):
        b = self.body(["A1=`python3 t.py` OK"], ["pr-review=Zmienione: forma"])
        out = cf.pr_findings("Tytuł PR", b, FILES, ISSUE)
        self.assertEqual(len(out), 1)
        self.assertTrue(out[0].startswith("E: A2 has no evidence"))

    def test_missing_delta_is_caught(self):
        b = self.body(["A1, A2=`python3 t.py` OK"], [])
        self.assertTrue(any("card delta" in x for x in cf.pr_findings("T", b, FILES, ISSUE)))

    def test_deploy_and_eval_lines(self):
        """HOM-732 A4: --wdrozenie and --eval add `Wdrożenie: …` and `Eval: …` above `Klasa:`."""
        cards = cf.dowody().changed_cards([f["filename"] for f in FILES])
        b = pu.build_body("HOM-9", "Z.", pu.parse_dowody(["A1, A2=`python3 t.py` OK"]), pu.parse_delty(["pr-review=Zmienione: x"]),
                          "", cf.klasa(FILES), cards, wdrozenie="brak (tylko dokumentacja)",
                          eval_="nie dotyczy: brak zmiany promptu")
        lines = b.splitlines()
        self.assertIn("Wdrożenie: brak (tylko dokumentacja)", lines)
        self.assertIn("Eval: nie dotyczy: brak zmiany promptu", lines)
        self.assertLess(lines.index("Eval: nie dotyczy: brak zmiany promptu"), lines.index("Klasa: A"))
        self.assertEqual(cf.pr_findings("Tytuł PR", b, FILES, ISSUE), [], b)
        plain = self.body(["A1, A2=`python3 t.py` OK"], ["pr-review=Zmienione: x"])
        self.assertNotIn("Wdrożenie:", plain)
        self.assertNotIn("Eval:", plain)

    def test_deploy_and_eval_flags_parse(self):
        a = pu.parser().parse_args(["--issue", "HOM-9", "--tytul", "t", "--zmiany", "z",
                                    "--wdrozenie", "app-deploy x", "--eval", "redakcyjna: literówka"])
        self.assertEqual((a.wdrozenie, a.eval), ("app-deploy x", "redakcyjna: literówka"))

    def test_bad_arguments(self):
        with self.assertRaises(pu.Usage):
            pu.parse_dowody(["evidence without a criterion"])
        with self.assertRaises(pu.Usage):
            pu.parse_delty(["pr-review"])

    def test_dry_run_bad_issue(self):
        self.assertEqual(pu.main(["--issue", "X-1", "--tytul", "t", "--zmiany", "z"]), 2)


class BranchTests(unittest.TestCase):
    """HOM-648 A4: no PR from a `worktree-*` branch."""

    def test_worktree_branch_refused(self):
        self.assertEqual(len(pu.branch_findings("worktree-hom-12")), 1)
        self.assertEqual(pu.branch_findings("hom-12-opis"), [])


if __name__ == "__main__":
    unittest.main()
