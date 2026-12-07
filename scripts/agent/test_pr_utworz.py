#!/usr/bin/env python3
"""Tests of pr-utworz (HOM-645): the generated body passes check_forma."""
import contextlib
import importlib.machinery
import importlib.util
import io
import os
import unittest
from unittest import mock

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


POLICY = (b'[apps]\nstacks = ["spliit"]\n[deploy]\ncomponents = ["homepage"]\n',
          b'READ_OPS = {"logs", "recent"}\nLANES = {"logs": 1, "recent": 1, "app-rollback": 2}\n')
CHANGE = [{"filename": "deploy/spliit/compose.yml", "status": "modified"}]
REST = "Sprawdzenie: smoke; Wycofanie: `ssh pve-op app-rollback spliit`"


class DeployPlan(unittest.TestCase):
    """HOM-1143 A2, A4: pr-utworz writes the deploy step itself and stops a bad plan before it sends anything."""

    def run_main(self, wdrozenie, files=CHANGE, extra=(), policy=POLICY):
        argv = ["--issue", "HOM-9", "--tytul", "Tytuł PR", "--zmiany", "Z.", "--dowod", "A1, A2=`t.py` OK",
                "--wdrozenie", wdrozenie] + list(extra)
        err, out = io.StringIO(), io.StringIO()
        ok = mock.Mock(returncode=0, stdout="u", stderr="")
        with contextlib.ExitStack() as stack:
            for target, name, kw in ((cf, "git_files", {"return_value": files}),
                                     (cf, "git_commits", {"return_value": []}),
                                     (cf, "default_base", {"return_value": "origin/main"}),
                                     (pu, "issue_text", {"return_value": ISSUE}),
                                     (pu, "pushed", {"return_value": True})):
                stack.enter_context(mock.patch.object(target, name, **kw))
            source = stack.enter_context(mock.patch.object(pu.etap2, "policy_source",
                                                                   **{"side_effect" if isinstance(policy, Exception) else "return_value": policy}))
            run = stack.enter_context(mock.patch.object(pu, "run", return_value=ok))
            stack.enter_context(contextlib.redirect_stderr(err))
            stack.enter_context(contextlib.redirect_stdout(out))
            code = pu.main(argv)
        sent = [c for c in run.call_args_list if "create" in c[0][0] or "edit" in c[0][0]]
        return code, out.getvalue(), err.getvalue(), sent, source

    def test_the_step_is_generated_and_a_complete_plan_is_sent(self):
        code, out, err, _, _ = self.run_main(REST, extra=["--dry-run"])
        self.assertEqual(code, 0, err)
        self.assertIn("Wdrożenie: `ssh pve-op app-deploy spliit`; " + REST, out)
        code, _, err, sent, _ = self.run_main(REST)
        self.assertEqual((code, len(sent)), (0, 1), err)

    def test_a_component_gets_deploy_not_app_deploy(self):
        files = [{"filename": "deploy/homepage/x.py", "status": "modified"}]
        code, out, err, _, _ = self.run_main(REST.replace("spliit", "homepage"), files=files, extra=["--dry-run"])
        self.assertEqual(code, 0, err)
        self.assertIn("Wdrożenie: `ssh pve-op deploy homepage`; ", out)

    def test_a_wrong_or_missing_part_is_an_error_before_anything_is_sent(self):
        for arg in ("Wdrożenie: `ssh pve-op deploy spliit`; " + REST,
                    "Wdrożenie: `ssh pve-op app-deploy spliit.`; " + REST,
                    "Wdrożenie: `ssh pve-op app-deploy spliit.bak`; " + REST,
                    "Sprawdzenie: smoke",
                    "Sprawdzenie: `ssh pve-op app-rollback spliit`; Wycofanie: revert",
                    "Sprawdzenie: smoke; Wycofanie: `ssh pve-op logs spliit`",
                    "Sprawdzenie: smoke; Wycofanie: `ssh pve-op app-rollback spliit"):
            code, _, err, sent, _ = self.run_main(arg)
            self.assertEqual((code, sent), (1, []), (arg, err))
            self.assertIn("plan wdrożenia", err)

    def test_a_policy_that_cannot_be_read_stops_before_anything_is_sent(self):
        code, _, err, sent, _ = self.run_main(REST, policy=OSError("git fetch failed"))
        self.assertEqual((code, sent), (2, []), err)
        self.assertIn("git fetch failed", err)

    def test_an_edit_is_checked_the_same_way(self):
        code, _, err, sent, _ = self.run_main("Sprawdzenie: smoke", extra=["--edytuj", "5"])
        self.assertEqual((code, sent), (1, []), err)
        code, _, err, sent, _ = self.run_main(REST, extra=["--edytuj", "5"])
        self.assertEqual((code, len(sent)), (0, 1), err)

    def test_a_change_that_needs_no_plan_reads_no_policy(self):
        code, _, err, _, source = self.run_main("", files=FILES, extra=["--delta", "pr-review=Zmienione: x"])
        self.assertEqual(code, 0, err)
        source.assert_not_called()


if __name__ == "__main__":
    unittest.main()
