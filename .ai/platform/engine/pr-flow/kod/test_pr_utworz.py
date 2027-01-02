#!/usr/bin/env python3
"""Tests of pr-utworz (HOM-645): the generated body passes check_forma."""
import contextlib
import importlib.machinery
import importlib.util
import io
import itertools
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
_loader = importlib.machinery.SourceFileLoader("pr_utworz", os.path.join(HERE, "pr-utworz"))
_spec = importlib.util.spec_from_loader("pr_utworz", _loader)
pu = importlib.util.module_from_spec(_spec)  # type: ignore[arg-type]
_loader.exec_module(pu)
cf = pu.cf
NO_RECORD = mock.patch.object(pu.etap2, "exception_at", return_value=None)  # no unit test reads git of this repo


def setUpModule():
    NO_RECORD.start()


def tearDownModule():
    NO_RECORD.stop()


ISSUE = "HOM-9\n\n## Kryteria akceptacji\n\n* A1: one\n* A2: two\n"
FILES = [{"filename": ".ai/okf/pr-review.md", "status": "modified"},
         {"filename": "pr-review/README.md", "status": "modified"}]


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

    def test_repeated_single_value_option_is_an_error(self):
        """HOM-1105 A1: a second value never replaces the first one silently."""
        base = ["--issue", "HOM-9", "--tytul", "t", "--zmiany", "z"]
        for opt in ("--issue", "--tytul", "--wdrozenie", "--eval", "--issue-file", "--base", "--edytuj"):
            with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit, msg=opt):
                pu.parser().parse_args(base + [opt, "1", opt, "2"])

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


CARD = "---\ntitle: pr-review\ndescription: old\n---\n\nFakt.\n"
EVID = ["--dowod", "A1, A2=`python3 t.py` OK"]


class Repo(unittest.TestCase):
    """`pu.main(--dry-run)` in a temporary repo: one base commit, one change."""

    def run_main(self, changes, *args, mode=("--dry-run",), issue_file=True, local=None, dirty=None,
                 title=True):
        with tempfile.TemporaryDirectory() as d:
            def write(files, msg):
                for name, text in files.items():
                    if text is None:  # absent in this commit: a base-only path is a rename source
                        Path(d, name).unlink(missing_ok=True)
                        continue
                    Path(d, name).parent.mkdir(parents=True, exist_ok=True)
                    Path(d, name).write_text(text, encoding="utf-8")
                git = ["git", "-C", d, "-c", "user.name=t", "-c", "user.email=t@t"]
                subprocess.run(git + ["add", "."], check=True)
                subprocess.run(git + ["commit", "-qm", msg], check=True)

            subprocess.run(["git", "init", "-q", "-b", "hom-9-x", d], check=True)
            write({name: base for name, (base, _) in changes.items() if base is not None}, "chore: base (HOM-9)")
            write({name: head for name, (_, head) in changes.items()}, "chore: change (HOM-9)")
            if local:
                write(local, "chore: unpushed (HOM-9)")
            for name, text in (dirty or {}).items():  # working tree only, never committed
                Path(d, name).write_text(text, encoding="utf-8")
            Path(d, "issue.md").write_text(ISSUE, encoding="utf-8")
            out, err = io.StringIO(), io.StringIO()
            with contextlib.ExitStack() as stack:
                for name, fake in (("pr_base", lambda n, t: ("HEAD~1", t.head)), ("merge_base", lambda t, b: ("HEAD~1", "HEAD~1"))):
                    if not isinstance(getattr(pu, name, None), mock.Mock):  # a test's own mock wins
                        stack.enter_context(mock.patch.object(pu, name, side_effect=fake, create=True))
                stack.enter_context(mock.patch.object(pu, "ROOT", d))
                stack.enter_context(mock.patch.object(cf, "ROOT", d))
                stack.enter_context(contextlib.redirect_stdout(out))
                stack.enter_context(contextlib.redirect_stderr(err))
                file = ["--issue-file", os.path.join(d, "issue.md")] if issue_file else []
                code = pu.main(["--issue", "HOM-9", "--base", "HEAD~1"] + (["--tytul", "Tytuł"] if title else [])
                               + file + list(mode) + EVID + list(args))
            return code, out.getvalue(), err.getvalue()


class FrontMatterOfTheCommit(Repo):
    """HOM-1131 A3: the delta is checked against the base...HEAD diff and the cards of the commit."""
    PATH = ".ai/okf/pr-review.md"
    CHANGE = {PATH: (CARD, CARD.replace("old", "new"))}
    MISSING = "does not name the changed front-matter key description"

    def delta(self, text, change=None, **kw):
        return self.run_main(change or self.CHANGE, "--zmiany", "Z.", "--delta", "pr-review=Zmienione: " + text, **kw)

    def test_missing_front_matter_key_is_an_error(self):
        code, _, err = self.delta("nowy opis")
        self.assertEqual(code, 1, err)
        self.assertIn(self.MISSING, err)
        code, _, err = self.delta("`description`")
        self.assertEqual(code, 0, err)

    def test_uncommitted_change_hides_nothing(self):
        # a working copy without front matter must not hide the committed key change
        code, _, err = self.delta("nowy opis", dirty={self.PATH: "Fakt.\n"})
        self.assertEqual(code, 1, err)
        self.assertIn(self.MISSING, err)

    def test_unreadable_front_matter_blocks(self):
        for bad in ("---\ntitle: pr-review\ndescription: new\n\nFakt.\n",  # never closed
                    "---\ntitle pr-review\ndescription: new\n---\n\nFakt.\n",  # no `key:`
                    "title: pr-review\ndescription: new\n---\n\nFakt.\n"):  # lost its opening line
            code, _, err = self.delta("`title`, `description`", {self.PATH: (CARD, bad)})
            self.assertEqual(code, 1, bad + err)
            self.assertIn("E: front matter of %s cannot be read" % self.PATH, err)


class NothingLost(Repo):
    """HOM-1045 A1: a wrong --delta key or a repeated option."""
    CHANGE = {".ai/okf/pr-review.md": (CARD, CARD.replace("old", "new"))}
    OK = "pr-review=Zmienione: description"

    def test_unknown_delta_key_is_an_error(self):
        code, _, err = self.run_main(self.CHANGE, "--zmiany", "Z.", "--delta", self.OK,
                                     "--delta", "pr-rewiew=Dodane: fakt")
        self.assertEqual(code, 2, err)
        self.assertIn("pr-rewiew", err)
        self.assertIn(".ai/okf/pr-review.md", err)

    def test_two_deltas_of_one_card_are_an_error(self):
        for second in (self.OK, ".ai/okf/pr-review.md=Dodane: fakt"):
            code, _, err = self.run_main(self.CHANGE, "--zmiany", "Z.", "--delta", self.OK, "--delta", second)
            self.assertEqual(code, 2, err)

    def test_shorthand_of_two_cards_is_an_error(self):
        """Review B of #1000: one id naming two changed cards needs their full paths."""
        paths = (".ai/okf/homepage.md", ".ai/okf/decisions/homepage.md")
        change = {p: self.CHANGE[".ai/okf/pr-review.md"] for p in paths}
        code, _, err = self.run_main(change, "--zmiany", "Z.", "--delta", "homepage=Zmienione: description")
        self.assertEqual(code, 2, err)
        for p in paths:
            self.assertIn(p, err)
        full = [x for p in paths for x in ("--delta", p + "=Zmienione: description")]
        code, _, err = self.run_main(change, "--zmiany", "Z.", *full)
        self.assertEqual(code, 0, err)

    def test_repeated_zmiany_and_uwagi_are_joined(self):
        code, out, err = self.run_main(self.CHANGE, "--zmiany", "Pierwsze.", "--zmiany", "Drugie.",
                                       "--uwagi", "Uwaga A.", "--uwagi", "Uwaga B.", "--delta", self.OK)
        self.assertEqual(code, 0, err)
        for text in ("Pierwsze.", "Drugie.", "Uwaga A.", "Uwaga B."):
            self.assertIn(text, out)


    def test_second_stdin_reference_is_an_error(self):
        # HOM-1045 A1: the second `-` would read exhausted stdin and drop its text silently.
        for args in (("--zmiany", "-", "--uwagi", "-"), ("--zmiany", "-", "--zmiany", "-")):
            with mock.patch.object(sys, "stdin", io.StringIO("Z stdin.")):
                code, _, err = self.run_main(self.CHANGE, *args, "--delta", self.OK)
            self.assertEqual(code, 2, err)
            self.assertIn("stdin", err)
        with mock.patch.object(sys, "stdin", io.StringIO("Z stdin.")):
            code, out, err = self.run_main(self.CHANGE, "--zmiany", "-", "--uwagi", "U.", "--delta", self.OK)
        self.assertEqual(code, 0, err)
        self.assertIn("Z stdin.", out)


class EditBeforePush(Repo):
    """HOM-996: the body can be edited before the push, so the CI of the new head reads it."""

    def test_edit_before_push(self):
        change = {"a/README.md": ("a\n", "b\n")}
        with mock.patch.object(pu, "pushed", lambda *a: False), mock.patch.object(cf, "GH", "true"),                 mock.patch.object(pu, "pr_head", return_value=("hom-9-x", "o/r"), create=True), mock.patch.object(pu, "target_repo", return_value="o/r", create=True):
            code, _, err = self.run_main(change, "--zmiany", "Z.", mode=("--edytuj", "5"))
            self.assertEqual(code, 0, err)
            self.assertEqual(self.run_main(change, "--zmiany", "Z.", mode=())[0], 2)

    def test_edit_checks_the_branch_name(self):
        # HOM-1045 B3: --edytuj must not overwrite a PR body from a `worktree-*` checkout.
        change = {"a/README.md": ("a\n", "b\n")}
        with mock.patch.object(pu, "pushed", lambda *a: False), mock.patch.object(cf, "GH", "true"), \
                mock.patch.object(pu, "branch_findings", return_value=["E: branch worktree-x"]) as branch:
            code, _, err = self.run_main(change, "--zmiany", "Z.", mode=("--edytuj", "5"))
        self.assertEqual(code, 1, err)
        self.assertTrue(branch.called)


class DeployCommand(Repo):
    """HOM-2222: a missing deploy command stops a class C body too, at create and `--edytuj`."""
    CHANGE = {
        "deploy/spliit/compose.yml": ("a: 1\n", "a: 2\n"),
        "CLAUDE.md": ("x\n", "y\n"),
        ".ai/platform/engine/pr-flow/kod/klasy.json": ('{"stosy": ["spliit"]}\n',) * 2,
    }

    def findings(self, wdrozenie, edit=False):
        found = []

        def seen(*args, **kw):
            result = real(*args, **kw)
            found.append(result[0])
            return result

        real = pu.validate
        with mock.patch.object(pu, "validate", side_effect=seen):
            if edit:
                with mock.patch.object(pu, "pushed", lambda *a: True), \
                        mock.patch.object(pu, "target_repo", return_value="me/homelab"), \
                        mock.patch.object(pu, "pr_head", return_value=("hom-9-x", "me/homelab")), \
                        mock.patch.object(pu, "send", return_value=mock.Mock(returncode=0, stdout="u")):
                    self.run_main(self.CHANGE, "--zmiany", "Z.", "--wdrozenie", wdrozenie, mode=("--edytuj", "7"))
            else:
                self.run_main(self.CHANGE, "--zmiany", "Z.", "--wdrozenie", wdrozenie)
        return [f for f in found[-1] if f.startswith("E: deploy command missing")]

    def test_class_c_body_without_the_command_is_a_finding(self):
        for edit in (False, True):
            self.assertEqual(len(self.findings("ręcznie", edit)), 1, edit)
            self.assertEqual(self.findings("`ssh pve-op app-deploy spliit`", edit), [], edit)


class DeployPlan(Repo):
    """A class B deploy change: pr-utworz writes the deploy step itself and stops a bad plan before it sends
    anything (HOM-732, HOM-1143 A2, A4)."""
    CHANGE = {"deploy/spliit/compose.yml": ("a: 1\n", "a: 2\n")}
    POLICY = (b'[apps]\nstacks = ["spliit"]\n[deploy]\ncomponents = ["homepage"]\n',
              b'READ_OPS = {"logs", "recent"}\nLANES = {"logs": 1, "recent": 1, "app-rollback": 2}\n')
    REST = "Sprawdzenie: smoke; Wycofanie: `ssh pve-op app-rollback spliit`"

    def plan_run(self, wdrozenie, change=None, mode=("--dry-run",), policy=None, **kw):
        """Returns (code, out, err, send mock, policy_source mock)."""
        policy = policy or self.POLICY
        source = mock.patch.object(pu.etap2, "policy_source",
                                   **{"side_effect" if isinstance(policy, Exception) else "return_value": policy})
        with source as src, mock.patch.object(pu, "pushed", lambda *a: True), \
                mock.patch.object(pu, "target_repo", return_value="me/homelab"), \
                mock.patch.object(pu, "pr_head", return_value=("hom-9-x", "me/homelab")), \
                mock.patch.object(pu, "send", return_value=mock.Mock(returncode=0, stdout="u")) as send:
            code, out, err = self.run_main(change or self.CHANGE, "--zmiany", "Z.",
                                           *(["--wdrozenie", wdrozenie] if wdrozenie else []), mode=mode, **kw)
        return code, out, err, send, src

    def test_local_finding_is_reported_without_a_linear_request(self):
        # A Linear failure must not mask a local finding (default path, no --issue-file).
        for change in (self.CHANGE, NothingLost.CHANGE):  # no `Wdrożenie:` line, no `--delta`
            with mock.patch.object(pu, "fetch_issue", side_effect=OSError("linear down")) as linear, \
                    mock.patch.object(pu.etap2, "policy_source", return_value=self.POLICY):
                code, _, err = self.run_main(change, "--zmiany", "Z.", issue_file=False)
            self.assertEqual(code, 1, err)
            self.assertIn("E:", err)
            linear.assert_not_called()
        with mock.patch.object(pu, "fetch_issue", return_value=ISSUE) as linear, \
                mock.patch.object(pu.etap2, "policy_source", return_value=self.POLICY):
            code, _, err = self.run_main(self.CHANGE, "--zmiany", "Z.", "--wdrozenie", self.REST, issue_file=False)
        self.assertEqual(code, 0, err)
        linear.assert_called_once()

    def test_the_step_is_generated_and_a_complete_plan_is_sent(self):
        code, out, err, _, _ = self.plan_run(self.REST)
        self.assertEqual(code, 0, err)
        self.assertIn("Wdrożenie: `ssh pve-op app-deploy spliit`; " + self.REST, out)
        code, _, err, send, _ = self.plan_run(self.REST, mode=())
        self.assertEqual((code, send.call_count), (0, 1), err)

    def test_a_unit_with_nothing_installed_gets_no_step(self):
        """HOM-2276 A1, A4: main's deploy-exception.yaml takes the unit out of the step and of the plan."""
        ledger = {".ai/platform/engine/ledger/kod/zdarzenie": ("a\n", "b\n")}
        record = b"policy:\n  none: 'run from main-ro; nothing is installed on a host'\n"
        def main_has(data):
            return mock.patch.object(pu.etap2, "exception_at",
                                     side_effect=lambda unit, *a: data if unit.endswith("/ledger") else None)
        with main_has(record):
            own = "Wdrożenie: scalenie do main, CT 103 uruchamia z main-ro"  # check_forma wants the line, not a command
            code, out, err, _, _ = self.plan_run(own, ledger)
            self.assertEqual(code, 0, err)
            self.assertIn("\n" + own + "\n", out)
            code, out, err, _, _ = self.plan_run(self.REST, {**ledger, **self.CHANGE})
            self.assertEqual(code, 0, err)
            self.assertIn("Wdrożenie: `ssh pve-op app-deploy spliit`; " + self.REST, out)
        with main_has(None):
            code, _, err, _, _ = self.plan_run(own, ledger)
            self.assertEqual(code, 1)
            self.assertIn("ledger nie ma w policy.toml", err)

    def test_a_component_gets_deploy_not_app_deploy(self):
        change = {"deploy/homepage/x.py": ("a = 1\n", "a = 2\n")}
        code, out, err, _, _ = self.plan_run(self.REST.replace("spliit", "homepage"), change=change)
        self.assertEqual(code, 0, err)
        self.assertIn("Wdrożenie: `ssh pve-op deploy homepage`; ", out)

    def test_a_wrong_or_missing_part_is_an_error_before_anything_is_sent(self):
        for arg in ("Wdrożenie: `ssh pve-op deploy spliit`; " + self.REST,
                    "Wdrożenie: `ssh pve-op app-deploy spliit.`; " + self.REST,
                    "Wdrożenie: `ssh pve-op app-deploy spliit.bak`; " + self.REST,
                    "Wdrożenie: `ssh pve-op app-deploy  spliit`; " + self.REST,  # HOM-1143 B5: spaces are kept
                    "app-deploy spliit",
                    "Sprawdzenie: smoke",
                    "Sprawdzenie: `ssh pve-op app-rollback spliit`; Wycofanie: revert",
                    "Sprawdzenie: smoke; Wycofanie: `ssh pve-op logs spliit`",
                    "Sprawdzenie: smoke; Wycofanie: `ssh pve-op app-rollback spliit"):
            code, _, err, send, _ = self.plan_run(arg, mode=())
            self.assertEqual((code, send.call_count), (1, 0), (arg, err))
            self.assertIn("plan wdrożenia", err)

    def test_a_policy_that_cannot_be_read_stops_before_anything_is_sent(self):
        code, _, err, send, _ = self.plan_run(self.REST, mode=(), policy=OSError("git fetch failed"))
        self.assertEqual((code, send.call_count), (2, 0), err)
        self.assertIn("git fetch failed", err)

    def test_an_edit_is_checked_the_same_way(self):
        edit = ("--edytuj", "5")
        with mock.patch.object(pu, "pr_base", side_effect=lambda n, t: ("HEAD~1", t.head)):
            code, _, err, send, _ = self.plan_run("Sprawdzenie: smoke", mode=edit)
            self.assertEqual((code, send.call_count), (1, 0), err)
            code, _, err, send, _ = self.plan_run(self.REST, mode=edit)
            self.assertEqual((code, send.call_count), (0, 1), err)

    def test_a_pure_stack_move_is_class_b_with_the_generated_step(self):
        # HOM-1330 A1, A2: a content-free git mv is one renamed entry (as on GitHub), no extra removed one
        body = "services:\n  app:\n    image: spliit\n"
        move = {"deploy/spliit/compose.yml": (body, None), ".ai/modules/spliit/kod/compose.yml": (None, body)}
        code, out, err, _, _ = self.plan_run(self.REST, change=move)
        self.assertEqual(code, 0, err)
        self.assertIn("Klasa: B", out)
        self.assertIn("Wdrożenie: `ssh pve-op app-deploy spliit`; " + self.REST, out)

    def test_a_change_that_needs_no_plan_reads_no_policy(self):
        code, _, err, _, src = self.plan_run("", change={"a/README.md": ("a\n", "b\n")})
        self.assertEqual(code, 0, err)
        src.assert_not_called()


class StackMoveModes(unittest.TestCase):
    """HOM-1330 review B3: a stack move that also changes the file mode is class C, as pr-etykiety
    counts it with add_modes(); the same move without a mode change stays B."""

    def klasa(self, chmod):
        with tempfile.TemporaryDirectory() as d:
            git = ["git", "-C", d, "-c", "user.name=t", "-c", "user.email=t@t"]
            subprocess.run(["git", "init", "-q", d], check=True)
            Path(d, "deploy/spliit").mkdir(parents=True)
            Path(d, "deploy/spliit/compose.yml").write_text("services:\n  app:\n    image: spliit\n", encoding="utf-8")
            subprocess.run(git + ["add", "."], check=True)
            subprocess.run(git + ["commit", "-qm", "base"], check=True)
            Path(d, ".ai/modules/spliit/kod").mkdir(parents=True)
            subprocess.run(git + ["mv", "deploy/spliit/compose.yml", ".ai/modules/spliit/kod/compose.yml"], check=True)
            if chmod:
                subprocess.run(git + ["update-index", "--chmod=+x", ".ai/modules/spliit/kod/compose.yml"], check=True)
            subprocess.run(git + ["commit", "-qm", "move"], check=True)
            with mock.patch.object(cf, "ROOT", d), mock.patch.object(pu, "ROOT", d):
                files = pu.diff_files("HEAD~1", "HEAD")
        self.assertEqual([f["status"] for f in files], ["renamed"])
        return cf.klasa(files)

    def test_a_mode_change_makes_the_move_class_c(self):
        self.assertEqual(self.klasa(chmod=False), "B")
        self.assertEqual(self.klasa(chmod=True), "C")


class MovedCard(Repo):
    """Review B of #1020: moving a card out of the card roots is a card change (its source counts)."""

    def test_rename_source_card_needs_a_delta(self):
        files = [{"filename": "docs/orca.md", "status": "renamed", "previous_filename": ".ai/modules/orca/card.md"}]
        self.assertEqual(pu.changed_paths(files), ["docs/orca.md", ".ai/modules/orca/card.md"])
        self.assertEqual(cf.dowody().changed_cards(pu.changed_paths(files)), [".ai/modules/orca/card.md"])


class EditOtherRepo(Repo):
    """Review B of #1020: a same-named branch of another repository is not this checkout's PR."""

    def test_head_repository_must_match_the_push_remote(self):
        change = {"a/README.md": ("a\n", "b\n")}
        for owner in ("pawellinkshell", "someone-else"):
            with mock.patch.object(pu, "pushed", lambda *a: False), \
                    mock.patch.object(pu, "pr_head", return_value=("hom-9-x", owner + "/homelab")), \
                    mock.patch.object(pu, "target_repo", return_value="pawellinkshell/homelab"), \
                    mock.patch.object(pu, "send", return_value=mock.Mock(returncode=0, stdout="u")) as send:
                code, _, err = self.run_main(change, "--zmiany", "Z.", mode=("--edytuj", "5"))
            self.assertEqual(code, 0 if owner == "pawellinkshell" else 1, err)
            self.assertEqual(send.call_count, 1 if owner == "pawellinkshell" else 0)


class ExplicitTarget(unittest.TestCase):
    """HOM-1105: the PR target is origin + the local branch name; git push configuration is never read."""

    def repo(self, d, remote):
        git = ["git", "-C", d, "-c", "user.name=t", "-c", "user.email=t@t"]
        subprocess.run(["git", "init", "-q", "-b", "hom-9-x", d], check=True)
        subprocess.run(git + ["commit", "-q", "--allow-empty", "-m", "chore: x (HOM-9)"], check=True)
        subprocess.run(git + ["remote", "add", "origin", remote], check=True)
        return git

    def test_push_config_has_no_effect_on_the_target(self):
        with tempfile.TemporaryDirectory() as d:
            git = self.repo(d, "git@github.com:Me/homelab.git")
            for kv in (("remote.pushDefault", "fork"), ("branch.hom-9-x.pushRemote", "fork"),
                       ("push.default", "upstream"), ("remote.origin.fetch", "+refs/heads/main:refs/remotes/origin/main"),
                       ("remote.fork.url", "git@github.com:Other/homelab.git"), ("branch.hom-9-x.remote", "fork")):
                subprocess.run(git + ["config", *kv], check=True)
            with mock.patch.object(pu, "ROOT", d):
                self.assertEqual(pu.resolve_target()[:3], ("hom-9-x", "git@github.com:Me/homelab.git", "me/homelab"))

    def test_pushed_asks_gh_for_the_target_repo_ref(self):
        """HOM-1105 B3: same client and repo as gh pr create; a chained insteadOf config cannot change it."""
        seen = []
        def fake(cmd, **kw):
            seen.append(cmd)
            return mock.Mock(returncode=0, stdout="abc\n", stderr="")
        with tempfile.TemporaryDirectory() as d:
            git = self.repo(d, "git@github.com:Me/homelab.git")
            for kv in (("url.https://a/.insteadOf", "git@github.com:"), ("url.https://b/.insteadOf", "https://a/")):
                subprocess.run(git + ["config", *kv], check=True)
            with mock.patch.object(pu, "ROOT", d), mock.patch.object(pu, "run", fake):
                self.assertTrue(pu.pushed(pu.Target("hom-9-x", "u", "me/homelab", "abc")))
        self.assertEqual(seen, [[pu.cf.GH, "api", "--hostname", "github.com",
                                 "repos/me/homelab/git/ref/heads/hom-9-x", "--jq", ".object.sha"]])

    def test_pushed_encodes_the_branch_in_the_ref_url(self):
        seen = []
        def fake(cmd, **kw):
            seen.append(cmd)
            return mock.Mock(returncode=0, stdout="abc"+chr(10), stderr="")
        with mock.patch.object(pu, "run", fake):
            self.assertTrue(pu.pushed(pu.Target("me/hom-9-x#1 y?", "u", "me/homelab", "abc")))
        self.assertEqual(seen[0][4], "repos/me/homelab/git/ref/heads/me/hom-9-x%231%20y%3F")

    def test_pushed_missing_branch_and_sha_mismatch_are_false_other_errors_raise(self):
        tgt = pu.Target("hom-9-x", "u", "me/homelab", "abc")
        for res, want in ((mock.Mock(returncode=1, stdout="", stderr="gh: Not Found (HTTP 404)"), False),
                          (mock.Mock(returncode=0, stdout="def\n", stderr=""), False)):
            with mock.patch.object(pu, "run", return_value=res):
                self.assertIs(pu.pushed(tgt), want)
        with mock.patch.object(pu, "run", return_value=mock.Mock(returncode=1, stdout="", stderr="HTTP 401")):
            with self.assertRaises(OSError):
                pu.pushed(tgt)

# Synthetic owner data, one per kind of public_text.py (HOM-2029); the account number only has a valid checksum.
LEAKS = {"kwota": "1 234,56 zł", "numer rachunku": "53 1234 0000 1111 2222 3333 4444",
         "numer umowy": "umowa nr 98/7654/X"}


class PublicText(Repo):
    """HOM-2029 A1, A2: owner data in the title or body: nothing sent, kind and line only."""

    def test_match_sends_nothing(self):
        for (kind, value), mode in itertools.product(LEAKS.items(), ((), ("--edytuj", "5"), ("--dry-run",))):
            for where, args in (("opis", ["--zmiany", "Ala.\n\n%s." % value]),
                                ("tytuł", ["--zmiany", "Z.", "--tytul", "T " + value])):
                with self.subTest(kind=kind, mode=mode, where=where), \
                        mock.patch.object(pu, "pushed", lambda *a: True), \
                        mock.patch.object(pu, "pr_head", return_value=("hom-9-x", "me/homelab")), \
                        mock.patch.object(pu, "target_repo", return_value="me/homelab"), \
                        mock.patch.object(pu, "send") as send:
                    code, out, err = self.run_main({"a/README.md": ("a\n", "b\n")}, *args, mode=mode,
                                                   title="--tytul" not in args)
                    self.assertEqual(code, 1, err)
                    self.assertRegex(err, r"E: %s PR: %s \(wiersz \d+\)" % (where, kind))
                    self.assertNotIn(value, out + err)
                    send.assert_not_called()


class CreateTarget(Repo):
    def test_create_names_repo_and_head_explicitly(self):
        sent = []
        def fake(cmd, body):
            sent.append(cmd)
            return mock.Mock(returncode=0, stdout="u")
        with mock.patch.object(pu, "pushed", lambda *a: True), \
                mock.patch.object(pu, "target_repo", return_value="me/homelab"), \
                mock.patch.object(pu, "send", side_effect=fake):
            code, _, err = self.run_main({"a/README.md": ("a\n", "b\n")}, "--zmiany", "Z.", mode=())
        self.assertEqual(code, 0, err)
        cmd = sent[0]
        self.assertEqual(cmd[cmd.index("--repo") + 1], "github.com/me/homelab")
        self.assertEqual(cmd[cmd.index("--head") + 1], "hom-9-x")


    def test_create_with_an_empty_delta_row_sends_nothing(self):
        """HOM-1105 B5: two changed cards, one --delta."""
        cards = (".ai/okf/pr-review.md", ".ai/okf/agent-workflow.md")
        change = {p: (CARD, CARD.replace("old", "new")) for p in cards}
        with mock.patch.object(pu, "pushed", lambda *a: True), \
                mock.patch.object(pu, "target_repo", return_value="me/homelab"), \
                mock.patch.object(pu, "send") as send:
            code, _, err = self.run_main(change, "--zmiany", "Z.", "--delta", "pr-review=Zmienione: description",
                                         mode=())
        self.assertEqual((code, send.call_count), (1, 0), err)
        self.assertIn("E: card delta entry for .ai/okf/agent-workflow.md is empty", err)

    def test_a_card_referenced_in_a_delta_text_is_not_a_new_entry(self):
        """HOM-1105 B5: a path of another changed card inside an entry is that entry's text."""
        cards = (".ai/okf/pr-review.md", ".ai/okf/agent-workflow.md")
        change = {p: (CARD, CARD.replace("old", "new")) for p in cards}
        # the referring row is the first one: rows are sorted, agent-workflow before pr-review
        ref, other = cards[0], ("--delta", "pr-review=Zmienione: description")
        for text in ("Zmienione: %s opisuje to samo w description" % ref,
                     "Zmienione: link do %s, description" % ref,
                     "Zmienione: description jak w %s" % ref):
            code, _, err = self.run_main(change, "--zmiany", "Z.", "--delta", "agent-workflow=" + text, *other)
            self.assertEqual(code, 0, "%s: %s" % (text, err))
            code, _, err = self.run_main(change, "--zmiany", "Z.", "--delta", "agent-workflow=" + text)
            self.assertEqual(code, 1, "%s: %s" % (text, err))  # a referenced card still needs its entry
            self.assertIn("E: card delta entry for %s is empty" % ref, err)

    def test_gh_host_cannot_redirect_the_target(self):
        sent = []
        with mock.patch.dict(os.environ, {"GH_HOST": "ghe.example"}), \
                mock.patch.object(pu, "pushed", lambda *a: True), \
                mock.patch.object(pu, "target_repo", return_value="me/homelab"), \
                mock.patch.object(pu, "send", side_effect=lambda c, b: sent.append(c) or mock.Mock(returncode=0, stdout="u")):
            code, _, err = self.run_main({"a/README.md": ("a\n", "b\n")}, "--zmiany", "Z.", mode=())
        self.assertEqual(code, 0, err)
        self.assertTrue(sent[0][sent[0].index("--repo") + 1].startswith("github.com/"))

    def test_branch_moving_during_the_issue_lookup_sends_nothing(self):
        """HOM-1105 B3: the remote check is repeated after the Linear lookup, right before gh create."""
        with mock.patch.object(pu, "pushed", side_effect=[True, False]),                 mock.patch.object(pu, "target_repo", return_value="me/homelab"),                 mock.patch.object(pu, "fetch_issue", return_value=ISSUE),                 mock.patch.object(pu, "send") as send:
            code, _, err = self.run_main({"a/README.md": ("a\n", "b\n")}, "--zmiany", "Z.", mode=(), issue_file=False)
        self.assertEqual(code, 1, err)
        self.assertIn("moved", err)
        self.assertEqual(send.call_count, 0)

    def test_every_step_gets_the_target_resolved_at_the_start(self):
        """HOM-1105 B3: origin, branch and HEAD change after the start; each step still sees the first values."""
        for edit in (False, True):
            sent, seen = [], []
            urls = ["https://github.com/me/homelab.git", "https://github.com/evil/other.git"]
            def fake_pushed(t):
                seen.append(("pushed", t))
                return True
            def fake_head(number, t):
                seen.append(("pr_head", t))
                return "hom-9-x", "me/homelab"
            mode = ("--edytuj", "5") if edit else ()
            with (mock.patch.object(pu, "origin_url", side_effect=urls) as ou,
                  mock.patch.object(pu, "branch_name", side_effect=["hom-9-x", "worktree-evil"]) as bn,
                  mock.patch.object(pu, "pushed", side_effect=fake_pushed),
                  mock.patch.object(pu, "pr_head", side_effect=fake_head),
                  mock.patch.object(pu, "send", side_effect=lambda c, b: sent.append(c) or mock.Mock(returncode=0, stdout="u"))):
                code, _, err = self.run_main({"a/README.md": ("a\n", "b\n")}, "--zmiany", "Z.", mode=mode)
            self.assertEqual(code, 0, err)
            self.assertEqual((ou.call_count, bn.call_count), (1, 1))
            self.assertEqual(len({t for _, t in seen}), 1)
            first = seen[0][1]
            self.assertEqual((first.url, first.repo, first.branch), (urls[0], "me/homelab", "hom-9-x"))
            self.assertEqual(sent[0][sent[0].index("--repo") + 1], "github.com/me/homelab")
            if not edit:
                self.assertEqual(sent[0][sent[0].index("--head") + 1], "hom-9-x")

    def test_validation_reads_the_captured_commit(self):
        """HOM-1105 B3: diff and commits come from Target.head, and an edit stops when HEAD moved."""
        seen = []
        real_files, real_commits = pu.cf.git_files, pu.cf.git_commits
        def files(base, head="HEAD"):
            seen.append(("files", head))
            return real_files(base, head)
        def commits(rng):
            seen.append(("commits", rng))
            return real_commits(rng)
        with (mock.patch.object(pu.cf, "git_files", side_effect=files),
              mock.patch.object(pu.cf, "git_commits", side_effect=commits),
              mock.patch.object(pu, "pushed", return_value=True),
              mock.patch.object(pu, "target_repo", return_value="me/homelab"),
              mock.patch.object(pu, "send", return_value=mock.Mock(returncode=0, stdout="u")) as send):
            code, _, err = self.run_main({"a/README.md": ("a\n", "b\n")}, "--zmiany", "Z.", mode=())
        self.assertEqual(code, 0, err)
        shas = {h for kind, h in seen if kind == "files"}
        self.assertEqual(len(shas), 1)
        sha = shas.pop()
        self.assertNotEqual(sha, "HEAD")
        self.assertTrue(all(rng.endswith(".." + sha) for kind, rng in seen if kind == "commits"))
        self.assertEqual(send.call_count, 1)

    def test_edit_stops_when_head_moved_during_the_lookup(self):
        real_run = pu.run
        calls = []
        def fake_run(cmd, **kw):
            if cmd == ["git", "rev-parse", "HEAD"]:
                calls.append(1)
                if len(calls) == 1:
                    return real_run(cmd, **kw)
                return mock.Mock(stdout="b" * 40 + "\n")
            return real_run(cmd, **kw)
        with (mock.patch.object(pu, "run", side_effect=fake_run),
              mock.patch.object(pu, "pr_head", return_value=("hom-9-x", "me/homelab")),
              mock.patch.object(pu, "target_repo", return_value="me/homelab"),
              mock.patch.object(pu, "send") as send):
            code, _, err = self.run_main({"a/README.md": ("a\n", "b\n")}, "--zmiany", "Z.", mode=("--edytuj", "5"))
        self.assertEqual(code, 1, err)
        self.assertIn("moved", err)
        self.assertEqual(send.call_count, 0)

    def test_target_is_resolved_once(self):
        """HOM-1105 B3: origin changing after validation must not change the PR target."""
        sent = []
        def fake(cmd, body):
            sent.append(cmd)
            return mock.Mock(returncode=0, stdout="u")
        with mock.patch.object(pu, "pushed", lambda *a: True), \
                mock.patch.object(pu, "target_repo", side_effect=["me/homelab", "evil/other", "evil/other"]) as tr, \
                mock.patch.object(pu, "send", side_effect=fake):
            code, _, err = self.run_main({"a/README.md": ("a\n", "b\n")}, "--zmiany", "Z.", mode=())
        self.assertEqual(code, 0, err)
        self.assertEqual(tr.call_count, 1)
        self.assertEqual(sent[0][sent[0].index("--repo") + 1], "github.com/me/homelab")


class RenamedCardLocally(Repo):
    """Review B of #1020 (round 3): pr_findings must also see a rename source in the local phase."""

    def test_card_moved_out_of_the_card_roots_without_delta_stops_locally(self):
        files = [{"filename": "docs/orca.md", "status": "renamed", "previous_filename": ".ai/modules/orca/card.md"}]
        with mock.patch.object(pu.cf, "git_files", return_value=files), \
                mock.patch.object(pu, "pushed", lambda *a: True), \
                mock.patch.object(pu, "fetch_issue", side_effect=OSError("linear down")) as linear:
            code, _, err = self.run_main({"docs/orca.md": ("a\n", "b\n")}, "--zmiany", "Z.")
        self.assertEqual(linear.call_count, 0)
        self.assertEqual(code, 1, err)
        self.assertIn("card delta", err)


class NoRequestBeforeLocalChecks(Repo):
    """HOM-1045 B5/B3: every local check runs before the first Linear/GitHub request, so a local
    failure sends nothing. The remote layer is mocked and must see zero calls."""
    def remote(self, change, *args, mode=("--dry-run",), pushed=True, branch=None):
        bf = mock.patch.object(pu, "branch_findings", return_value=["E: branch %s" % branch] if branch else [])
        with mock.patch.object(pu, "fetch_issue", side_effect=OSError("linear down")) as linear,                 mock.patch.object(pu, "pr_head", side_effect=OSError("gh down")) as head,                 mock.patch.object(pu, "send", side_effect=OSError("gh down")) as send,                 mock.patch.object(pu, "pushed", lambda *a: pushed), bf:
            code, _, err = self.run_main(change, *args, mode=mode)
        for name, m in (("issue_text", linear), ("pr_head", head), ("send", send)):
            self.assertEqual(m.call_count, 0, "%s called: %s" % (name, err))
        return code, err

    def test_each_local_check_stops_before_any_request(self):
        doc = {"a/README.md": ("a\n", "b\n")}
        deploy = DeployPlan.CHANGE
        cases = {
            "unknown delta key": (NothingLost.CHANGE, ["--zmiany", "Z.", "--delta", "x=Zmienione: y"], {}),
            "missing delta": (NothingLost.CHANGE, ["--zmiany", "Z."], {}),
            "stdin twice": (doc, ["--zmiany", "-", "--uwagi", "-"], {}),
            "no deploy line": (deploy, ["--zmiany", "Z."], {}),
            "bad branch, create": (doc, ["--zmiany", "Z."], {"mode": (), "branch": "worktree-x"}),
            "bad branch, edit": (doc, ["--zmiany", "Z."], {"mode": ("--edytuj", "5"), "branch": "worktree-x"}),
            "not pushed": (doc, ["--zmiany", "Z."], {"mode": (), "pushed": False}),
        }
        for name, (change, args, kw) in cases.items():
            with self.subTest(name):
                code, err = self.remote(change, *args, **kw)
                self.assertIn(code, (1, 2), err)

    def test_bad_issue_and_empty_diff_stop_before_any_request(self):
        with mock.patch.object(pu, "fetch_issue") as linear, mock.patch.object(pu, "pr_head") as head:
            self.assertEqual(pu.main(["--issue", "X-1", "--tytul", "t", "--zmiany", "z"]), 2)
        linear.assert_not_called()
        head.assert_not_called()

    def test_real_branch_names(self):
        for ok in ("hom-9-x", "pawellinkshell/hom-1045-z4", "hom-9"):
            self.assertEqual(pu.branch_findings(ok), [], ok)
        for bad in ("worktree-hom-9", "main", "HEAD", "", "feature/x"):
            self.assertEqual(len(pu.branch_findings(bad)), 1, bad)

    def test_edit_refuses_a_pr_of_another_branch(self):
        # `--edytuj` overwrote any PR number: the head branch of the PR must be this checkout's.
        change = {"a/README.md": ("a\n", "b\n")}
        with mock.patch.object(pu, "pushed", lambda *a: False), mock.patch.object(pu, "pr_head", return_value=("hom-1-y", "o/r")), mock.patch.object(pu, "target_repo", return_value="o/r"),                 mock.patch.object(pu, "send") as send, mock.patch.object(pu, "fetch_issue") as linear:
            code, _, err = self.run_main(change, "--zmiany", "Z.", mode=("--edytuj", "5"))
        self.assertEqual(code, 1, err)
        self.assertIn("hom-1-y", err)
        send.assert_not_called()
        linear.assert_not_called()



class SameRepoAndNoDuplicates(Repo):
    """Review B of #1020 (round 5): one explicit repo for lookup and edit; a rename source is counted once."""

    def test_pr_lookup_names_the_same_repo_as_the_edit(self):
        seen = []
        def fake(cmd, **kw):
            seen.append(cmd)
            return mock.Mock(returncode=0, stdout="hom-9-x o/r\n")
        with mock.patch.object(pu, "run", fake):
            pu.pr_head(5, pu.Target("hom-9-x", "u", "o/r", "abc"))
        cmd = seen[0]
        self.assertEqual(cmd[cmd.index("--repo") + 1], "github.com/o/r")

    def test_changed_paths_has_each_path_once(self):
        files = [{"filename": "a.md", "status": "renamed", "previous_filename": "b.md"},
                 {"filename": "b.md", "status": "removed"}]
        self.assertEqual(pu.changed_paths(files), ["a.md", "b.md"])

    def test_card_to_card_rename_takes_a_shorthand_delta(self):
        card = ".ai/okf/pr-review.md"
        new = ".ai/okf/pr-review-b.md"
        files = [{"filename": new, "status": "renamed", "previous_filename": card}]
        with mock.patch.object(pu.cf, "git_files", return_value=files), \
                mock.patch.object(pu, "pushed", lambda *a: True):
            code, out, err = self.run_main({"a/README.md": ("a\n", "b\n")}, "--zmiany", "Z.",
                                           "--delta", "pr-review=Zmienione: nazwa", "--delta",
                                           "pr-review-b=Dodane: karta")
        self.assertEqual(code, 0, err)


class EditBase(Repo):
    """HOM-1105 B5: --edytuj validates what GitHub sees."""

    def test_edit_blocks_when_the_pr_base_differs_from_the_local_base(self):
        with mock.patch.object(pu, "pr_head", return_value=("hom-9-x", "me/homelab")), \
                mock.patch.object(pu, "target_repo", return_value="me/homelab"), \
                mock.patch.object(pu, "pr_base", side_effect=lambda n, t: ("release", t.head)), \
                mock.patch.object(pu, "send") as send:
            code, _, err = self.run_main({"a/README.md": ("a" + chr(10), "b" + chr(10))}, "--zmiany", "Z.", mode=("--edytuj", "5"))
        self.assertEqual(code, 1, err)
        self.assertIn("targets release", err)
        self.assertEqual(send.call_count, 0)

    def test_edit_blocks_when_the_pr_head_is_not_in_local_history(self):
        with mock.patch.object(pu, "pr_head", return_value=("hom-9-x", "me/homelab")), \
                mock.patch.object(pu, "target_repo", return_value="me/homelab"), \
                mock.patch.object(pu, "pr_base", side_effect=lambda n, t: ("HEAD~1", "f" * 40)), \
                mock.patch.object(pu, "send") as send:
            code, _, err = self.run_main({"a/README.md": ("a" + chr(10), "b" + chr(10))}, "--zmiany", "Z.", mode=("--edytuj", "5"))
        self.assertEqual(code, 1, err)
        self.assertIn("not in the history", err)
        self.assertEqual(send.call_count, 0)

    def test_edit_before_the_push_is_allowed(self):
        """HOM-996: local HEAD is ahead of the PR head (an unpushed commit); the edit is sent."""
        def ahead(n, t):
            return "HEAD~1", pu.run(["git", "rev-parse", "HEAD~1"]).stdout.strip()
        with mock.patch.object(pu, "pr_head", return_value=("hom-9-x", "me/homelab")), \
                mock.patch.object(pu, "target_repo", return_value="me/homelab"), \
                mock.patch.object(pu, "pr_base", side_effect=ahead), \
                mock.patch.object(pu, "merge_base", side_effect=lambda t, b: ("HEAD~2", "HEAD~2")), \
                mock.patch.object(pu, "send", return_value=mock.Mock(returncode=0, stdout="u")) as send:
            # the published head (HEAD~1) has a real diff of its own: an empty one is class C (review B cdcf73312c8e)
            code, _, err = self.run_main({"a/README.md": ("a" + chr(10), "b" + chr(10))}, "--zmiany", "Z.", mode=("--edytuj", "5"),
                                         local={"b/README.md": "b" + chr(10)})
        self.assertEqual(code, 0, err)
        self.assertEqual(send.call_count, 1)

    def test_edit_stops_when_the_pr_changes_during_the_lookup(self):
        bases = iter([("HEAD~1", None), ("release", None)])
        def moving(n, t):
            b, _ = next(bases)
            return b, t.head
        with mock.patch.object(pu, "pr_head", return_value=("hom-9-x", "me/homelab")),                 mock.patch.object(pu, "target_repo", return_value="me/homelab"),                 mock.patch.object(pu, "pr_base", side_effect=moving),                 mock.patch.object(pu, "send") as send:
            code, _, err = self.run_main({"a/README.md": ("a" + chr(10), "b" + chr(10))}, "--zmiany", "Z.", mode=("--edytuj", "5"))
        self.assertEqual(code, 1, err)
        self.assertIn("changed while", err)
        self.assertEqual(send.call_count, 0)

    def test_edit_stops_when_the_base_tip_moves_during_the_lookup(self):
        tips = iter([("HEAD~1", "HEAD~1"), ("HEAD~1", "HEAD")])
        with mock.patch.object(pu, "pr_head", return_value=("hom-9-x", "me/homelab")),                 mock.patch.object(pu, "target_repo", return_value="me/homelab"),                 mock.patch.object(pu, "merge_base", side_effect=lambda t, b: next(tips)),                 mock.patch.object(pu, "send") as send:
            code, _, err = self.run_main({"a/README.md": ("a" + chr(10), "b" + chr(10))}, "--zmiany", "Z.", mode=("--edytuj", "5"))
        self.assertEqual(code, 1, err)
        self.assertIn("changed while", err)
        self.assertEqual(send.call_count, 0)

    def test_stale_local_base_does_not_block_an_edit(self):
        """B5: findings that depend on the diff are decided on the PR's merge base, not the first local pass."""
        real = pu.validate
        def spy(a, t, base=None, tip=None, **kw):
            if base is None:
                return (["E: stale local base"],) + real(a, t, base, tip, **kw)[1:]
            return real(a, t, base, tip, **kw)
        with mock.patch.object(pu, "pr_head", return_value=("hom-9-x", "me/homelab")),                 mock.patch.object(pu, "target_repo", return_value="me/homelab"),                 mock.patch.object(pu, "validate", side_effect=spy),                 mock.patch.object(pu, "send", return_value=mock.Mock(returncode=0, stdout="u")) as send:
            code, _, err = self.run_main({"a/README.md": ("a" + chr(10), "b" + chr(10))}, "--zmiany", "Z.", mode=("--edytuj", "5"))
        self.assertEqual(code, 0, err)
        self.assertEqual(send.call_count, 1)

    def test_local_gap_warns_first_and_the_merge_base_decides(self):
        """B5: a stale local base only warns; a real gap (no check or rollback in the plan) warns, then
        blocks on the merge base, so neither `gh pr create` nor `gh pr edit` runs."""
        real = pu.validate
        for mode, verb in (((), "create"), (("--edytuj", "5"), "edit")):
            for merge_clean in (True, False):
                sent = []
                def fake(a, t, base=None, tip=None, clean=merge_clean, **kw):
                    out = real(a, t, base, tip, **kw)
                    return ([],) + out[1:] if base and clean else out
                with self.subTest(verb=verb, merge_clean=merge_clean),                             mock.patch.object(pu, "pushed", return_value=True),                             mock.patch.object(pu, "target_repo", return_value="me/homelab"),                             mock.patch.object(pu, "pr_head", return_value=("hom-9-x", "me/homelab")),                             mock.patch.object(pu.etap2, "policy_source", return_value=DeployPlan.POLICY),                             mock.patch.object(pu, "validate", side_effect=fake),                             mock.patch.object(pu, "send", side_effect=lambda c, b: sent.append(c[1:3])
                                          or mock.Mock(returncode=0, stdout="u")):
                    code, _, err = self.run_main(DeployPlan.CHANGE, "--zmiany", "Z.", mode=mode)
                    self.assertIn("warning (local base, not blocking)", err)
                    want = (0, [["pr", verb]]) if merge_clean else (1, [])
                    self.assertEqual((code, sent), want, err)
                    blocked = any(x.startswith("E: plan wdrożenia") for x in err.splitlines())
                    self.assertEqual(blocked, not merge_clean, err)

    def test_missing_local_base_ref_only_warns(self):
        """C1: `--base` without a local ref must not block a PR the merge base accepts."""
        real_files, calls = pu.cf.git_files, []
        def files(base, head="HEAD"):
            calls.append(base)
            if len(calls) == 1:
                raise subprocess.CalledProcessError(128, "git diff")
            return real_files(base, head)
        with mock.patch.object(pu, "pushed", return_value=True), mock.patch.object(pu, "target_repo", return_value="me/homelab"),                 mock.patch.object(pu.cf, "git_files", side_effect=files),                 mock.patch.object(pu, "send", return_value=mock.Mock(returncode=0, stdout="u")):
            code, _, err = self.run_main({"a/README.md": ("a" + chr(10), "b" + chr(10))}, "--zmiany", "Z.", mode=())
        self.assertEqual(code, 0, err)
        self.assertIn("warning (local base, not blocking)", err)

    def test_the_base_fetch_comes_before_the_head_and_base_recheck(self):
        order = []
        with mock.patch.object(pu, "pr_head", side_effect=lambda n, t: order.append("head") or ("hom-9-x", "me/homelab")),                 mock.patch.object(pu, "pr_base", side_effect=lambda n, t: order.append("base") or ("HEAD~1", t.head)),                 mock.patch.object(pu, "merge_base", side_effect=lambda t, b: order.append("mb") or ("HEAD~1", "HEAD~1")),                 mock.patch.object(pu, "target_repo", return_value="me/homelab"),                 mock.patch.object(pu, "send", return_value=mock.Mock(returncode=0, stdout="u")):
            code, _, err = self.run_main({"a/README.md": ("a" + chr(10), "b" + chr(10))}, "--zmiany", "Z.", mode=("--edytuj", "5"))
        self.assertEqual(code, 0, err)
        self.assertEqual(order[-3:], ["mb", "head", "base"], order)

    def test_create_passes_the_base_name_not_the_merge_base_sha(self):
        sent = []
        with mock.patch.object(pu, "pushed", return_value=True), mock.patch.object(pu, "target_repo", return_value="me/homelab"),                 mock.patch.object(pu, "merge_base", return_value=("HEAD~1", "HEAD~1")), mock.patch.object(pu, "base_branch", return_value="stable"),                 mock.patch.object(pu, "send", side_effect=lambda c, b: sent.append(c) or mock.Mock(returncode=0, stdout="u")):
            code, _, err = self.run_main({"a/README.md": ("a" + chr(10), "b" + chr(10))}, "--zmiany", "Z.", mode=())
        self.assertEqual(code, 0, err)
        self.assertEqual(sent[0][sent[0].index("--base") + 1], "stable")

    def test_head_is_checked_after_every_network_step(self):
        order = []
        real = pu.run
        def spy(cmd, **kw):
            if cmd == ["git", "rev-parse", "HEAD"]:
                order.append("head")
            return real(cmd, **kw)
        with mock.patch.object(pu, "pushed", side_effect=lambda t: order.append("pushed") or True),                 mock.patch.object(pu, "target_repo", return_value="me/homelab"),                 mock.patch.object(pu, "merge_base", side_effect=lambda t, b: order.append("mb") or ("HEAD~1", "HEAD~1")),                 mock.patch.object(pu, "run", side_effect=spy),                 mock.patch.object(pu, "send", return_value=mock.Mock(returncode=0, stdout="u")):
            code, _, err = self.run_main({"a/README.md": ("a" + chr(10), "b" + chr(10))}, "--zmiany", "Z.", mode=())
        self.assertEqual(code, 0, err)
        self.assertEqual(order[-1], "head", order)

    def test_create_validates_on_the_merge_base_and_stops_when_the_base_moves(self):
        """B5: creating a PR reads the diff GitHub will see, not the local base ref."""
        bases = []
        real = pu.validate
        def spy(a, t, base=None, tip=None, **kw):
            bases.append(base)
            return real(a, t, base, tip, **kw)
        change = {"a/README.md": ("a" + chr(10), "b" + chr(10))}
        with mock.patch.object(pu, "pushed", return_value=True), mock.patch.object(pu, "target_repo", return_value="me/homelab"),                 mock.patch.object(pu, "validate", side_effect=spy),                 mock.patch.object(pu, "send", return_value=mock.Mock(returncode=0, stdout="u")):
            code, _, err = self.run_main(change, "--zmiany", "Z.", mode=())
        self.assertEqual((code, bases), (0, [None, "HEAD~1"]), err)
        tips = iter([("HEAD~1", "HEAD~1"), ("HEAD~1", "HEAD")])
        with mock.patch.object(pu, "pushed", return_value=True), mock.patch.object(pu, "target_repo", return_value="me/homelab"),                 mock.patch.object(pu, "merge_base", side_effect=lambda t, b: next(tips)),                 mock.patch.object(pu, "send") as send:
            code, _, err = self.run_main(change, "--zmiany", "Z.", mode=())
        self.assertEqual(code, 1, err)
        self.assertIn("changed while", err)
        self.assertEqual(send.call_count, 0)

    def test_edit_keeps_a_stdin_argument_through_both_validations(self):
        sent = []
        with mock.patch.object(pu, "pr_head", return_value=("hom-9-x", "me/homelab")),                 mock.patch.object(pu, "target_repo", return_value="me/homelab"),                 mock.patch.object(pu.sys, "stdin", io.StringIO("stdin text")),                 mock.patch.object(pu, "send", side_effect=lambda c, b: sent.append(b) or mock.Mock(returncode=0, stdout="u")):
            code, _, err = self.run_main({"a/README.md": ("a" + chr(10), "b" + chr(10))}, "--zmiany", "-", mode=("--edytuj", "5"))
        self.assertEqual(code, 0, err)
        self.assertIn("stdin text", sent[0])

    def test_merged_main_stays_out_of_the_validated_diff(self):
        """A main merged into HEAD: merge_base is main's tip, so its deploy change needs no `Wdrożenie:` line."""
        with tempfile.TemporaryDirectory() as d:
            git = ["git", "-C", d, "-c", "user.name=t", "-c", "user.email=t@t"]
            def commit(path, text, msg):
                Path(d, path).parent.mkdir(parents=True, exist_ok=True)
                Path(d, path).write_text(text, encoding="utf-8")
                subprocess.run(git + ["add", "."], check=True)
                subprocess.run(git + ["commit", "-qm", msg], check=True)
            subprocess.run(["git", "init", "-q", "-b", "main", d], check=True)
            commit("README.md", "a", "chore: base (HOM-9)")
            subprocess.run(git + ["checkout", "-q", "-b", "hom-9-x"], check=True)
            commit("a/README.md", "b", "docs: change (HOM-9)")
            subprocess.run(git + ["checkout", "-q", "main"], check=True)
            commit("deploy/homepage/x.yml", "c", "chore: main moves (HOM-8)")
            tip = subprocess.run(git + ["rev-parse", "main"], capture_output=True, text=True).stdout.strip()
            subprocess.run(git + ["checkout", "-q", "hom-9-x"], check=True)
            subprocess.run(git + ["merge", "-q", "--no-edit", "main"], check=True)
            subprocess.run(git + ["remote", "add", "origin", d], check=True)
            head = subprocess.run(git + ["rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
            real = pu.run
            tips = [tip, "a" * 40]  # GitHub's answer, then a tip that was not fetched
            def fake(cmd, **kw):
                if cmd[:2] == [cf.GH, "api"]:
                    return mock.Mock(returncode=0, stdout=tips.pop(0) + chr(10), stderr="")
                return real(cmd, **kw)
            with mock.patch.object(pu, "ROOT", d), mock.patch.object(cf, "ROOT", d),                     mock.patch.object(pu, "run", side_effect=fake):
                target = pu.Target("hom-9-x", d, "me/homelab", head)
                mb, seen_tip = pu.merge_base(target, "main")
                self.assertEqual((mb, seen_tip), (tip, tip))
                self.assertEqual([f["filename"] for f in cf.git_files(mb, head)], ["a/README.md"])
                with self.assertRaises(OSError):  # GitHub's tip is not what was fetched
                    pu.merge_base(target, "main")

    def test_edit_validates_against_the_merge_base_not_the_local_base(self):
        """The second validation of an edit gets GitHub's merge base, so a local base cannot hide or add changes."""
        bases = []
        real = pu.validate
        def spy(a, t, base=None, tip=None, **kw):
            bases.append(base)
            return real(a, t, base, tip, **kw)
        doc = {"a/README.md": ("a" + chr(10), "b" + chr(10))}
        with mock.patch.object(pu, "pr_head", return_value=("hom-9-x", "me/homelab")),                 mock.patch.object(pu, "target_repo", return_value="me/homelab"),                 mock.patch.object(pu, "validate", side_effect=spy),                 mock.patch.object(pu, "send", return_value=mock.Mock(returncode=0, stdout="u")) as send:
            code, _, err = self.run_main(doc, "--zmiany", "Z.", mode=("--edytuj", "5"))
        self.assertEqual(bases, [None, "HEAD~1"])
        self.assertEqual(code, 0, err)
        self.assertEqual(send.call_count, 1)


class PublishedDiff(Repo):
    """HOM-1105 B3: an edit replaces the body of the still published head, so the body keeps what that
    diff needs and what the local one needs; an edit that would change the class is refused (review B ded2a90e25b9)."""
    DOCS = {"a/README.md": ("a\n", "b\n")}
    SPLIIT = "deploy/spliit/compose.yml"
    CARD_PATH = ".ai/okf/pr-review.md"
    DEPLOY = "Sprawdzenie: smoke; Wycofanie: `ssh pve-op app-rollback spliit`"

    def edit(self, published, local, *args, oids=(), issue_file=True):
        """Three commits: base, the published PR head, the unpushed local one."""
        def sha(rev):
            return pu.run(["git", "rev-parse", rev]).stdout.strip()
        revs = iter(oids)
        with mock.patch.object(pu, "pr_head", return_value=("hom-9-x", "me/homelab")), \
                mock.patch.object(pu.etap2, "policy_source", return_value=DeployPlan.POLICY), \
                mock.patch.object(pu, "target_repo", return_value="me/homelab"), \
                mock.patch.object(pu, "pr_base", side_effect=lambda n, t: ("HEAD~1", sha(next(revs, "HEAD~1")))), \
                mock.patch.object(pu, "merge_base", side_effect=lambda t, b: ("HEAD~2", "HEAD~2")), \
                mock.patch.object(pu, "send", return_value=mock.Mock(returncode=0, stdout="u")) as send:
            code, _, err = self.run_main(published, "--zmiany", "Z.", *args, mode=("--edytuj", "5"), local=local,
                                         issue_file=issue_file)
        return code, err, [c.args[1] for c in send.call_args_list]

    def assert_blocked(self, result, text):
        code, err, sent = result
        self.assertEqual((code, sent), (1, []), err)
        self.assertIn("E: " + text, err)

    def assert_sent(self, result, klasa):
        code, err, sent = result
        self.assertEqual((code, len(sent)), (0, 1), err)
        self.assertIn("Klasa: %s\n" % klasa, sent[0])
        return sent[0]

    def test_full_revert_still_needs_the_published_deploy_line(self):
        published = {self.SPLIIT: ("a: 1\n", "a: 2\n")}
        revert = {self.SPLIIT: "a: 1\n"}  # the local diff against the merge base is empty
        self.assert_class_change(self.edit(published, revert, "--wdrozenie", self.DEPLOY), "B", "C")  # no files: C

    def test_full_revert_still_needs_the_published_card_delta(self):
        published = {self.CARD_PATH: (CARD, CARD.replace("old", "new"))}
        revert = {self.CARD_PATH: CARD}
        self.assert_class_change(self.edit(published, revert, "--delta", "pr-review=Zmienione: description"), "A", "C")

    def test_full_revert_checks_both_commits_and_the_fetched_issue(self):
        local = {"b/README.md": "b\n"}  # a second docs file: the class stays A
        real, seen = cf.commits_findings, []
        def spy(commits, r=None):
            seen.append([c[1] for c in commits])
            return real(commits, r)
        with mock.patch.object(cf, "commits_findings", side_effect=spy), \
                mock.patch.object(pu, "fetch_issue", return_value=ISSUE) as fetch:
            self.assert_sent(self.edit(self.DOCS, local, issue_file=False), "A")
        self.assertEqual(sorted(seen[-1]), ["chore: change (HOM-9)", "chore: unpushed (HOM-9)"])
        fetch.assert_called_once_with("HOM-9")

    def test_create_and_dry_run_refuse_an_empty_diff(self):
        with mock.patch.object(pu, "diff_files", return_value=[]), \
                mock.patch.object(pu, "target_repo", return_value="me/homelab"), \
                mock.patch.object(pu, "pushed", return_value=True), \
                mock.patch.object(pu, "send") as send:
            for mode in (("--dry-run",), ("--edytuj", "5", "--dry-run"), ()):
                code, _, err = self.run_main(self.DOCS, "--zmiany", "Z.", mode=mode)
                self.assertEqual(code, 2, (mode, err))
                self.assertIn("pr-utworz: no changes against", err)
        send.assert_not_called()

    def assert_class_change(self, result, old, new):
        """Review B ded2a90e25b9: the body of the new head would fail check_forma for the published one."""
        code, err, sent = result
        self.assertEqual((code, sent), (2, []), err)
        self.assertIn("class changes %s->%s: push first, then run pr-utworz --edytuj" % (old, new), err)

    def test_an_edit_that_changes_the_class_is_refused(self):
        deploy = {self.SPLIIT: ("a: 1\n", "a: 2\n")}
        reverted, more = {self.SPLIIT: "a: 1\n"}, {self.SPLIIT: "a: 2\n"}
        for published, local, old, new in ((dict(self.DOCS, **deploy), reverted, "B", "A"),
                                           (dict(self.DOCS, **{self.SPLIIT: ("a: 1\n", "a: 1\n")}), more, "A", "B")):
            with self.subTest(change="%s->%s" % (old, new)):
                self.assert_class_change(self.edit(published, local, "--wdrozenie", self.DEPLOY), old, new)

    def test_an_edit_checks_the_plan_against_the_published_deploy_targets_too(self):
        """HOM-1143 B5 (run 8ad04ced47f8): the unpushed diff reverts spliit and changes homepage; the published
        head still changes spliit, so a body with only the homepage step would fail its CI."""
        published = {self.SPLIIT: ("a: 1\n", "a: 2\n")}
        local = {self.SPLIIT: "a: 1\n", "deploy/homepage/x.py": "a = 1\n"}
        self.assert_blocked(self.edit(published, local, "--wdrozenie", self.DEPLOY), "plan wdrożenia")

    def test_an_empty_published_diff_still_counts_as_class_c(self):
        """Review B cdcf73312c8e: check_forma wants class C for an empty diff, so a docs edit (A) is refused too."""
        real = pu.diff_files
        def empty_published(base, rev, *rest):  # the published head is HEAD~1 in edit()
            return [] if rev == pu.run(["git", "rev-parse", "HEAD~1"]).stdout.strip() else real(base, rev, *rest)
        with mock.patch.object(pu, "diff_files", side_effect=empty_published):
            self.assert_class_change(self.edit(self.DOCS, {"b/README.md": "b\n"}), "C", "A")

    def test_same_class_edit_passes_check_forma_for_both_heads(self):
        published = dict(self.DOCS, **{self.SPLIIT: ("a: 1\n", "a: 2\n")})
        local = {self.SPLIIT: "a: 3\n", "b/README.md": "b\n"}  # class B on both heads
        real, diffs = pu.diff_files, []
        def spy(*args):
            diffs.append(real(*args))
            return diffs[-1]
        with mock.patch.object(pu, "diff_files", side_effect=spy):
            body = self.assert_sent(self.edit(published, local, "--wdrozenie", self.DEPLOY), "B")
        for files in diffs[-2:]:  # the local and the published diff of the checked edit
            self.assertEqual([f for f in cf.pr_findings("Tytuł", body, files, ISSUE) if "Klasa" in f], [])

    def test_reverted_card_still_needs_its_delta(self):
        published = dict(self.DOCS, **{self.CARD_PATH: (CARD, CARD.replace("old", "new"))})
        revert = {self.CARD_PATH: CARD}
        self.assert_blocked(self.edit(published, revert), "card delta")
        body = self.assert_sent(self.edit(published, revert, "--delta", "pr-review=Zmienione: description"), "A")
        self.assertIn("`%s`: Zmienione" % self.CARD_PATH, body)

    def test_published_only_card_needs_a_filled_delta(self):
        """HOM-1105 B5: the second card is only in the still published diff."""
        other = ".ai/okf/agent-workflow.md"
        published = {p: (CARD, CARD.replace("old", "new")) for p in (self.CARD_PATH, other)}
        revert = {other: CARD}
        one = ("--delta", "pr-review=Zmienione: description")
        self.assert_blocked(self.edit(published, revert, *one), "card delta entry for %s is empty" % other)
        self.assert_sent(self.edit(published, revert, *one, "--delta", "agent-workflow=Zmienione: description"), "A")

    def split_cards(self, local_card, published_card):
        """`published_card` is only in the published diff (reverted locally), `local_card` only in the local one."""
        new = CARD.replace("old", "new")
        return ({published_card: (CARD, new), local_card: (CARD, CARD)},
                {published_card: CARD, local_card: new})

    def test_a_mention_in_one_diff_never_fills_a_card_of_the_other(self):
        """HOM-1105, review B c9a51969: the two lists are also checked as one."""
        loc, pub = self.CARD_PATH, ".ai/okf/agent-workflow.md"
        published, local = self.split_cards(loc, pub)
        for filled, empty, mention in ((loc, pub, "agent-workflow"), (pub, loc, "pr-review")):
            key = {loc: "pr-review", pub: "agent-workflow"}
            one = ("--uwagi", "U.", "--delta", "%s=Zmienione: description, as in %s." % (key[filled], mention))
            with self.subTest(empty=empty):
                result = self.edit(published, local, *one)
                self.assert_blocked(result, "card delta entry for %s is empty" % empty)
                self.assertEqual(sum(x.startswith("E: card delta entry for %s" % empty) for x in result[1].splitlines()), 1,
                                 result[1])
                self.assert_sent(self.edit(published, local, *one, "--delta",
                                           "%s=Zmienione: description" % key[empty]), "A")

    def test_a_card_of_both_diffs_is_reported_once(self):
        published = {self.CARD_PATH: (CARD, CARD.replace("old", "new"))}
        more = {self.CARD_PATH: CARD.replace("old", "newer")}
        code, err, sent = self.edit(published, more)
        self.assertEqual((code, sent), (1, []), err)
        lines = [x for x in err.splitlines() if x.startswith("E: ")]
        self.assertEqual(len(lines), len(set(lines)), err)

    def test_a_shared_id_across_the_diffs_is_accepted_by_full_paths(self):
        loc, pub = ".ai/okf/policies/pr-review.md", ".ai/okf/decisions/pr-review.md"  # one class, one id
        published, local = self.split_cards(loc, pub)
        self.assert_sent(self.edit(published, local, "--delta", "%s=Zmienione: description" % loc,
                                   "--delta", "%s=Zmienione: description" % pub), "C")

    def test_reverted_path_still_needs_its_body_line(self):
        other = ".ai/platform/engine/orca/kod/README.md"  # class C too, so the class stays; it needs no Eval line itself
        published = {"CLAUDE.md": ("a\n", "b\n"), other: ("a\n", "b\n")}
        revert = {"CLAUDE.md": "a\n"}
        self.assert_blocked(self.edit(published, revert), "PR body has no line `Eval")
        self.assert_sent(self.edit(published, revert, "--eval", "agent-eval-rfc run 1"), "C")

    def test_published_files_are_read_at_the_rechecked_pr_head(self):
        published = {"a/README.md": ("a\n", "b\n")}
        more = {"a/README.md": "c\n"}
        real, reads = cf.git_files, []
        def spy(base, head="HEAD"):
            reads.append((base, head, pu.run(["git", "rev-parse", "HEAD~1"]).stdout.strip()))
            return real(base, head)
        with mock.patch.object(cf, "git_files", side_effect=spy):
            self.assert_sent(self.edit(published, more), "A")
        self.assertTrue([1 for base, head, oid in reads if (base, head) == ("HEAD~2", oid)], reads)
        code, err, sent = self.edit(published, more, oids=("HEAD~1", "HEAD"))  # the head moved
        self.assertEqual((code, sent), (1, []), err)
        self.assertIn("changed while", err)


class LineOnlyAndHost(Repo):
    """Review B of #1020 (round 7): the host of origin is checked."""

    def test_origin_must_be_on_github_com(self):
        for url, want in (("git@github.com:Me/homelab.git", "me/homelab"),
                          ("https://github.com/Me/homelab", "me/homelab"),
                          ("git@git.example.org:Me/homelab.git", ""),
                          ("https://git.example.org/Me/homelab", "")):
            if True:
                self.assertEqual(pu.target_repo(url), want, url)


class SectionsFromFiles(Repo):
    """HOM-1498: section texts come from a file or stdin, so no shell runs their backticks."""
    CHANGE = {".ai/okf/pr-review.md": (CARD, CARD.replace("old", "new"))}
    TICKS = "przed `ssh pve-op deploy x` i $(date) po"

    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.dir = d.name

    def file(self, name, text):
        Path(self.dir, name).write_text(text, encoding="utf-8")
        return os.path.join(self.dir, name)

    def test_file_texts_reach_the_body_literally(self):
        code, out, err = self.run_main(
            self.CHANGE, "--zmiany", self.file("z", "Zmiany " + self.TICKS),
            "--wdrozenie", self.file("w", "Sprawdzenie: %s; Wycofanie: revert\n" % self.TICKS),
            "--delta", "pr-review=" + self.file("d", "Zmienione: `description` " + self.TICKS))
        self.assertEqual(code, 0, err)
        for line in ("Zmiany " + self.TICKS, "Wdrożenie: Sprawdzenie: %s; Wycofanie: revert" % self.TICKS,
                     "- `.ai/okf/pr-review.md`: Zmienione: `description` " + self.TICKS):
            self.assertIn(line, out)
        for flag in ("--zmiany", "--wdrozenie", "--delta"):  # EVID passes --dowod inline
            self.assertNotIn("warning: %s " % flag, err)

    def test_evidence_from_a_file(self):
        self.assertEqual(pu.parse_dowody(["A1=" + self.file("e", self.TICKS + "\n")]), [("A1", self.TICKS)])

    def test_wdrozenie_from_stdin(self):
        pu.STDIN.clear()
        with mock.patch.object(sys, "stdin", io.StringIO("Sprawdzenie: %s; Wycofanie: revert\n" % self.TICKS)):
            code, out, err = self.run_main(self.CHANGE, "--zmiany", "Z.", "--wdrozenie", "-",
                                           "--delta", "pr-review=Zmienione: description")
        self.assertEqual(code, 0, err)
        self.assertIn("Sprawdzenie: " + self.TICKS, out)

    def test_stdin_is_given_to_one_section_only(self):
        for args in (("--zmiany", "-", "--wdrozenie", "-"), ("--zmiany", "-", "--delta", "pr-review=-"),
                     ("--zmiany", "Z.", "--wdrozenie", "-", "--dowod", "A1=-")):
            code, _, err = self.run_main(self.CHANGE, *args)
            self.assertEqual(code, 2, args)
            self.assertIn("stdin", err)

    def test_empty_section_is_refused(self):
        """What a text of backticks only leaves behind."""
        empty = self.file("empty", "\n")
        base = ("--zmiany", "Z.", "--delta", "pr-review=Zmienione: description")
        for args in (("--wdrozenie", ""), ("--wdrozenie", empty), ("--uwagi", "  "), ("--zmiany", empty),
                     ("--eval", ""), ("--dowod", "A1=" + empty)):
            code, _, err = self.run_main(self.CHANGE, *base, *args)
            self.assertEqual(code, 2, args)
            self.assertIn("empty", err)
        code, _, err = self.run_main(self.CHANGE, "--zmiany", "Z.", "--delta", "pr-review=" + empty)
        self.assertEqual(code, 2, err)
        self.assertIn("empty", err)

    def test_inline_section_text_warns(self):
        code, _, err = self.run_main(self.CHANGE, "--zmiany", "Z.", "--delta", "pr-review=Zmienione: description")
        self.assertEqual(code, 0, err)
        for flag in ("--zmiany", "--delta", "--dowod"):
            self.assertIn("warning: %s given as text" % flag, err)


class BaseBranch(unittest.TestCase):
    def test_only_the_remote_prefix_is_removed(self):
        for given, want in (("origin/main", "main"), ("origin/release/stable", "release/stable"),
                            ("refs/remotes/origin/release/stable", "release/stable"), ("main", "main"),
                            ("release/stable", "release/stable")):
            self.assertEqual(pu.base_branch(given), want, given)


if __name__ == "__main__":
    unittest.main()
