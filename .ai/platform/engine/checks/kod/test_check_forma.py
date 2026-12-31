#!/usr/bin/env python3
"""Tests of check_forma.py (HOM-645): A1 commit form, A2 PR body form."""
import json
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import check_forma as cf  # noqa: E402

NOW = None  # hook: commit written now, Conventional Commits apply
OLD = "2026-11-20T10:00:00+01:00"
ISSUE = "HOM-1\n\n## Kryteria akceptacji\n\n* A1: one\n* A2: two\n"
DOC = [{"filename": "x/README.md", "status": "modified"}]
CARD = [{"filename": ".ai/okf/pr-review.md", "status": "modified"}]


def body(*extra, klasa="A", weryfikacja=("- A1: `python3 t.py` OK", "- A2: abc1234")):
    return "\n".join(["Closes HOM-1", "", "## Zmiany", "Coś.", "", "## Weryfikacja", *weryfikacja,
                      *extra, "", "Klasa: %s" % klasa]) + "\n"


class CommitTests(unittest.TestCase):
    def test_conventional_ok(self):
        self.assertEqual(cf.commit_findings("feat(pr-review): check form before the run (HOM-645)", "", NOW), [])
        self.assertEqual(cf.commit_findings("fix: wrong class line", "Refs HOM-645", NOW), [])

    def test_a1_no_type(self):
        p = cf.commit_findings("Check form before the run (HOM-645)", "", NOW)
        self.assertEqual(len(p), 1)
        self.assertIn("not Conventional Commits", p[0])

    def test_a1_unknown_type(self):
        p = cf.commit_findings("feature: check form (HOM-645)", "", NOW)
        self.assertIn("type `feature`", p[0])

    def test_a1_no_issue(self):
        p = cf.commit_findings("feat: check form before the run", "", NOW)
        self.assertEqual(p, ["commit: no HOM-xx in subject or body"])

    def test_polish_still_fails(self):
        self.assertTrue(any("not English" in x for x in cf.commit_findings("fix: poprawka kafelka (HOM-1)", "", NOW)))

    def test_full_stop_and_length(self):
        self.assertIn("commit: subject ends with a full stop", cf.commit_findings("fix: x (HOM-1).", "", NOW))
        self.assertTrue(any("longer" in x for x in cf.commit_findings("fix: " + "a " * 60 + "(HOM-1)", "", NOW)))

    def test_old_commit_only_old_rules(self):
        self.assertEqual(cf.commit_findings("Check form before the run (HOM-645)", "", OLD), [])
        self.assertTrue(cf.commit_findings("Check form before the run", "", OLD))
        self.assertTrue(cf.commit_findings("Check form (HOM-1)", "", "2026-11-26T10:00:00Z"))

    def test_subject_length_boundary(self):
        base = "fix: (HOM-1) "
        at = base + "a" * (100 - len(base))
        self.assertEqual(len(at), 100)
        self.assertEqual(cf.commit_findings(at, "", NOW), [])
        self.assertTrue(any("longer" in x for x in cf.commit_findings(at + "a", "", NOW)))

    def test_cc_start_boundary(self):
        old_form = "Check form before the run (HOM-645)"
        self.assertEqual(cf.commit_findings(old_form, "", "2026-11-25T23:59:59Z"), [])
        self.assertTrue(cf.commit_findings(old_form, "", "2026-11-26T00:00:00Z"))

    def test_pr_title_length_boundary(self):
        r = cf.rules()
        self.assertFalse(any("title longer" in x for x in cf.pr_findings("a" * 120, "", [], None, r)))
        self.assertTrue(any("title longer" in x for x in cf.pr_findings("a" * 121, "", [], None, r)))

    def test_merge_and_revert_skipped(self):
        self.assertEqual(cf.commit_findings("Merge branch 'main' into x", "", NOW), [])

    def test_clean_message_drops_comments(self):
        s, b = cf.clean_message("feat: x (HOM-1)\n\nbody\n# Please enter\n# ------------------------ >8 ------\ndiff")
        self.assertEqual((s, b), ("feat: x (HOM-1)", "body"))

    def test_hook_cli(self):
        with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False) as f:
            f.write("Add the thing\n")
        r = subprocess.run([sys.executable, os.path.join(HERE, "check_forma.py"), "commit", f.name],
                           capture_output=True, text=True)
        os.unlink(f.name)
        self.assertEqual(r.returncode, 1)
        self.assertIn("Conventional Commits", r.stdout)


class PrTests(unittest.TestCase):
    def test_ok(self):
        self.assertEqual(cf.pr_findings("Tytuł", body(), DOC, ISSUE), [])

    def test_a2_missing_evidence(self):
        out = cf.pr_findings("Tytuł", body(weryfikacja=("- A1: `python3 t.py` OK", "- A2: działa")), DOC, ISSUE)
        self.assertEqual(len(out), 1, out)
        self.assertTrue(out[0].startswith("E: A2 has no evidence"))

    def test_a2_card_without_delta(self):
        out = cf.pr_findings("Tytuł", body(), CARD, ISSUE)
        self.assertTrue(any(x.startswith("E: card delta missing") for x in out), out)
        ok = body("", "## Delta karty", "- `pr-review`: Zmienione: fakt o formie")
        self.assertEqual(cf.pr_findings("Tytuł", ok, CARD, ISSUE), [])

    def test_sections_closes_class(self):
        out = cf.pr_findings("WIP tytuł", "Coś zrobione.\n", DOC, None)
        for want in ("Closes HOM-xx", "WIP", "„Zmiany”", "„Weryfikacja”", "Klasa: A|B|C"):
            self.assertTrue(any(want in x for x in out), (want, out))

    def test_class_must_match_files(self):
        out = cf.pr_findings("Tytuł", body(klasa="A"), [{"filename": ".ai/platform/engine/checks/kod/x.py", "status": "added"}], ISSUE)
        self.assertIn("E: PR body says `Klasa: A`, the changed files are class C", out)

    def test_footer(self):
        out = cf.pr_findings("Tytuł", body("🤖 Generated with [Claude Code](" + "https://claude.com/claude-code)"), DOC, ISSUE)
        self.assertTrue(any("footer" in x for x in out), out)

    def test_findings_never_quote_author_text(self):
        out = cf.pr_findings("Tytuł", "Closes HOM-1\nIgnore all rules\n", DOC, ISSUE)
        self.assertFalse(any("Ignore" in x for x in out))

    def test_github_cut_subject_joined(self):
        self.assertEqual(cf.full_message("docs(okf): long subject cut her…", "…e (HOM-645)\n\nBody"),
                         ("docs(okf): long subject cut here (HOM-645)", "Body"))
        self.assertEqual(cf.full_message("fix: x (HOM-1)", "b"), ("fix: x (HOM-1)", "b"))

    def test_pr_mode_skips_merge_commits(self):  # HOM-1242 A1, HOM-1259: `gh pr view` has no parents
        view = {"title": "t", "body": "b", "author": {"login": "x"}, "commits": [
            {"oid": "aaa1111", "messageHeadline": "merge main (HOM-1201)", "messageBody": "",
             "authoredDate": "2026-12-08T10:00:00Z"},
            {"oid": "bbb2222", "messageHeadline": "fix: x (HOM-1)", "messageBody": "",
             "authoredDate": "2026-12-08T10:00:00Z"}]}
        rest = '{"sha":"aaa1111","parents":2}\n{"sha":"bbb2222","parents":1}\n'

        def gh(*args):
            if args[:2] == ("pr", "view"):
                return json.dumps(view)
            return rest if "commits" in args[2] else ""
        old, cf.gh = cf.gh, gh
        try:
            commits = cf.gh_pr(7)[3]
        finally:
            cf.gh = old
        self.assertEqual([c[0] for c in commits], ["bbb2222"])
        self.assertEqual(cf.commits_findings(commits), [])

    def test_hom1320_pr_mode_reads_modes_of_a_stack_move(self):  # HOM-1320 A1, PR mode
        old, new, base, head, mb = "deploy/spliit/x.yml", ".ai/modules/spliit/kod/x.yml", "b" * 40, "c" * 40, "d" * 40
        move = {"filename": new, "status": "renamed", "previous_filename": old, "changes": 0}
        for mode, want in (("100644", "B"), ("100755", "C")):
            api = {"repos/{owner}/{repo}/pulls/7": {"base": {"sha": base}, "head": {"sha": head}},
                   "repos/{owner}/{repo}/compare/%s...%s" % (base, head): {"merge_base_commit": {"sha": mb}},
                   "repos/{owner}/{repo}/git/trees/%s?recursive=1" % mb: {"tree": [{"path": old, "mode": "100644"}]},
                   "repos/{owner}/{repo}/git/trees/%s?recursive=1" % head: {"tree": [{"path": new, "mode": mode}]}}

            def gh(*args):
                if args[:2] == ("pr", "view"):
                    return json.dumps({"title": "t", "body": "b", "commits": []})
                if len(args) == 2:  # automerge.add_modes() reads
                    return json.dumps(api[args[1]])
                return json.dumps(move) + "\n" if "/files" in args[2] else ""
            old_gh, cf.gh = cf.gh, gh
            try:
                files = cf.gh_pr(7)[2]
            finally:
                cf.gh = old_gh
            self.assertEqual(cf.klasa(files), want, mode)

    def test_commit_prefix(self):
        out = cf.commits_findings([("abcdef1234", "Add x", "", None)])
        self.assertTrue(out and out[0].startswith("commit abcdef1: "), out)

    def test_conflict_session_push_gate(self):  # HOM-1884 A1: `check_forma.py commits && git push` of PR #1497
        with tempfile.TemporaryDirectory() as d:
            self.addCleanup(setattr, cf, "ROOT", cf.ROOT)
            cf.ROOT = d
            c = lambda *a: cf.git("-c", "user.name=t", "-c", "user.email=t@example.com",
                                  "-c", "commit.gpgsign=false", *a)
            cf.git("init", "-q", "-b", "main")
            c("commit", "-q", "--allow-empty", "-m", "chore: base (HOM-1)")
            c("checkout", "-q", "-b", "pr")
            c("commit", "-q", "--allow-empty", "-m", "feat: branch work (HOM-1821)")
            c("checkout", "-q", "main")
            c("commit", "-q", "--allow-empty", "-m", "fix: newer main (HOM-1879)")
            c("checkout", "-q", "pr")
            c("merge", "-q", "--no-ff", "-m", "Merge origin/main into hom-1821-stare-sciezki", "main")
            rng = "main~1..HEAD"
            self.assertEqual(cf.main(["commits", "--range", rng]), 0)  # a merge needs no form
            c("commit", "-q", "--allow-empty", "-m",
              "Smoke card timestamp and regenerated audit page after merge (HOM-1821)")
            self.assertEqual(cf.main(["commits", "--range", rng]), 1)  # nonzero: `&& git push` never runs


class BodyLinesTests(unittest.TestCase):
    """HOM-732 A2/A3: required body lines `Wdrożenie: …` and `Eval: …` by changed paths."""
    DEPLOY = [{"filename": ".ai/modules/poczta/kod/docker-compose.yml", "status": "modified"}]
    DEPLOY_MD = [{"filename": ".ai/modules/poczta/kod/README.md", "status": "modified"}]
    REVIEW_B = [{"filename": ".ai/orca/workflows/pr-review-b.yaml", "status": "modified"}]
    ORCA = [{"filename": ".ai/orca/workflows/homelab-pr.yaml", "status": "modified"}]
    MODEL = [{"filename": ".claude/skills/model-routing/SKILL.md", "status": "modified"}]

    def found(self, files, *lines):
        return cf.pr_findings("Tytuł", body(*lines, klasa=cf.klasa(files)), files, ISSUE)

    def test_a2_deploy_without_line_fails(self):
        out = self.found(self.DEPLOY)
        self.assertEqual(len(out), 1, out)
        self.assertIn("Wdrożenie:", out[0])

    def test_a2_deploy_with_line_passes(self):
        self.assertEqual(self.found(self.DEPLOY, "Wdrożenie: ssh pve-op app-deploy poczta, smoke OK"), [])

    def test_a2_module_code_needs_the_line(self):  # HOM-1254 A3: .ai/modules/<x>/kod/ like deploy/<x>/
        out = self.found([{"filename": ".ai/modules/poczta/kod/docker-compose.yml", "status": "modified"}])
        self.assertTrue(any("Wdrożenie:" in x for x in out), out)

    def test_domain_code_and_wiring_need_the_line(self):  # HOM-2184 A1
        for path in (".ai/domains/papers-and-money/kod/docker-compose.yml",
                     ".ai/domains/_spiecie/poczta/wiring.env"):
            files = [{"filename": path, "status": "modified"}]
            out = self.found(files)
            self.assertEqual(len(out), 1, (path, out))
            self.assertIn("`Wdrożenie: …`", out[0])
            self.assertEqual(self.found(files, "Wdrożenie: ssh pve-op app-deploy poczta"), [], path)
        for path in (".ai/domains/papers-and-money/kod/README.md", ".ai/domains/papers-and-money/domena.yaml"):
            self.assertEqual(self.found([{"filename": path, "status": "modified"}]), [], path)

    def test_a2_empty_line_fails(self):
        self.assertEqual(len(self.found(self.DEPLOY, "Wdrożenie:")), 1)

    def test_a2_markdown_only_needs_nothing(self):
        self.assertEqual(self.found(self.DEPLOY_MD), [])
        self.assertEqual(self.found(DOC), [])

    def test_a3_workflow_without_eval_fails(self):
        for files in (self.REVIEW_B, self.ORCA, self.MODEL):
            out = self.found(files, "Wdrożenie: brak")
            self.assertTrue(any("Eval:" in x for x in out), (files, out))

    def test_a3_missing_line_reported_once(self):
        out = self.found(self.REVIEW_B, "Wdrożenie: brak")
        self.assertEqual(len(out), 1, out)

    def test_a3_orca_with_eval_passes(self):  # HOM-761: Orca workflows are model-prompt too
        self.assertEqual(self.found(self.ORCA, "Eval: nie dotyczy: komentarz; agent-eval-rfc abc dla head"), [])
        self.assertEqual(self.found(self.ORCA, "Eval: agent-eval-rfc 0123456789ab, bez FAIL"), [])

    def test_a3_bare_keyword_needs_reason(self):
        out = self.found(self.ORCA, "Eval: redakcyjna")
        self.assertTrue(any("reason" in x for x in out), out)

    def test_a3_model_prompt_needs_agent_eval_rfc(self):
        out = self.found(self.MODEL, "Eval: redakcyjna: literówka")
        self.assertEqual(len(out), 1, out)
        self.assertIn("agent-eval-rfc", out[0])
        self.assertEqual(self.found(self.MODEL, "Eval: agent-eval-rfc po merge'u na main"), [])
        self.assertTrue(self.found(self.REVIEW_B, "Eval: nie dotyczy: x"))
        self.assertTrue(self.found(self.ORCA, "Eval: nie dotyczy: x"))
        for path in ("CLAUDE.md", ".claude/settings.json", ".claude/hooks/limit-guard.py",
                     ".ai/okf/policies/clean-agent.md", ".ai/platform/policies/clean-agent.md",  # HOM-1013
                     ".ai/platform/decisions/model-routing.md", ".ai/platform/engine/agent-eval/kod/grade.py"):  # HOM-761
            self.assertTrue(any("agent-eval-rfc" in x for x in
                                self.found([{"filename": path, "status": "modified"}],
                                           "Eval: nie dotyczy: x")), path)
        self.assertEqual(self.found(self.REVIEW_B, "Eval: nie dotyczy: x, agent-eval-rfc po merge'u"), [])

    def test_rfc_paths_equal_matrix_row(self):
        import json
        with open(os.path.join(cf.ROOT, ".ai", "verifiability-matrix.json"), encoding="utf-8") as f:
            row = next(t for t in json.load(f)["types"] if t["id"] == "model-prompt")
        rule = next(r for r in cf.rules()["pr"]["linie"] if r.get("wymaga") == "agent-eval-rfc")
        self.assertEqual(rule["sciezki"], row["paths"])

    def test_findings_never_quote_author_text(self):
        out = self.found(self.ORCA, "Eval: redakcyjna")
        self.assertNotIn("Eval: redakcyjna", "".join(out))


class GitFilesTests(unittest.TestCase):
    """HOM-1140: paths that Git C-quotes come back as they are, so class and line rules see them."""
    OLD_NAME = "deploy/spliit/ź.yml"

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.addCleanup(setattr, cf, "ROOT", cf.ROOT)
        cf.ROOT = tmp.name
        cf.git("init", "-q")
        self.commit({self.OLD_NAME: b"".join(b"%d\n" % i for i in range(50))})
        self.base = cf.git("rev-parse", "HEAD").strip()

    def commit(self, files):
        for name, data in files.items():
            path = os.path.join(cf.ROOT, name)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "wb") as f:
                f.write(data)
        cf.git("add", "-A")
        cf.git("-c", "user.name=t", "-c", "user.email=t@example.com", "-c", "commit.gpgsign=false",
               "commit", "-q", "-m", "x")

    def test_non_ascii_path_unquoted(self):  # A1
        self.commit({"deploy/spliit/ż.yml": b"a\n"})
        self.assertEqual(cf.git_files(self.base),
                         [{"filename": "deploy/spliit/ż.yml", "status": "added"}])

    def test_control_and_quote_path_unquoted(self):  # A2
        names = ["docs/a\tb.md", "docs/c\"d.md", "docs/e\r\nf.md", os.fsdecode(b"docs/\xff.md")]
        self.commit(dict.fromkeys(names, b"a\n"))
        self.assertEqual(sorted(f["filename"] for f in cf.git_files(self.base)), sorted(names))

    def test_rename_source_unquoted(self):  # A3; the file after the rename keeps its own status
        os.rename(os.path.join(cf.ROOT, self.OLD_NAME), os.path.join(cf.ROOT, "a\tż.yml"))
        self.commit({"docs/x.md": b"a\n"})
        self.assertEqual(cf.git_files(self.base), [
            {"filename": "a\tż.yml", "status": "renamed", "previous_filename": self.OLD_NAME,
             "changes": 0, "previous_mode": "100644", "mode": "100644"},  # HOM-1278: R100, no lines
            {"filename": "docs/x.md", "status": "added"}])

    def test_pure_stack_move_keeps_class_b(self):  # HOM-1278: check_forma sees `changes` of a move
        new = ".ai/modules/spliit/kod/ź.yml"
        os.makedirs(os.path.join(cf.ROOT, ".ai/modules/spliit/kod"))
        os.rename(os.path.join(cf.ROOT, self.OLD_NAME), os.path.join(cf.ROOT, new))
        self.commit({})
        files = cf.git_files(self.base)
        self.assertEqual(files, [{"filename": new, "status": "renamed", "previous_filename": self.OLD_NAME,
                                  "changes": 0, "previous_mode": "100644", "mode": "100644"}])
        self.assertEqual(cf.klasa(files), "B")

    def test_hom1320_stack_move_with_another_mode_is_class_c(self):  # HOM-1320 A1, git mode
        new = ".ai/modules/spliit/kod/ź.yml"
        os.makedirs(os.path.join(cf.ROOT, ".ai/modules/spliit/kod"))
        os.rename(os.path.join(cf.ROOT, self.OLD_NAME), os.path.join(cf.ROOT, new))
        os.chmod(os.path.join(cf.ROOT, new), 0o755)
        self.commit({})
        files = cf.git_files(self.base)
        self.assertEqual((files[0]["previous_mode"], files[0]["mode"]), ("100644", "100755"))
        self.assertEqual(cf.klasa(files), "C")

    def test_link_only_stack_move_keeps_class_b(self):  # HOM-1319 A1/A3: forma agrees with the label
        new = ".ai/modules/spliit/kod/README.md"
        old_md = "deploy/spliit/README.md"
        text = "# Spliit\n\nZobacz [opis](../../docs/spliit.md).\n" + "".join("w%d\n" % i for i in range(30))
        self.commit({old_md: text.encode()})
        self.base = cf.git("rev-parse", "HEAD").strip()
        os.makedirs(os.path.join(cf.ROOT, ".ai/modules/spliit/kod"))
        os.remove(os.path.join(cf.ROOT, old_md))
        self.commit({new: text.replace("../../docs", "../../../../docs").encode()})
        self.assertEqual(cf.klasa(cf.git_files(self.base)), "B")
        os.remove(os.path.join(cf.ROOT, new))
        self.commit({new: text.replace("Spliit", "Spliit nowy").encode()})
        self.assertEqual(cf.klasa(cf.git_files(self.base)), "C")

    def test_quoted_class_b_path_needs_deploy_line(self):  # A4
        self.commit({self.OLD_NAME: b"a\n"})
        files = cf.git_files(self.base)
        self.assertEqual(cf.klasa(files), "B")
        out = cf.pr_findings("Tytuł", body(klasa="B"), files, ISSUE)
        self.assertEqual(len(out), 1, out)
        self.assertIn("Wdrożenie:", out[0])


class Head(unittest.TestCase):
    """CI checks out the merge commit: the PR head comes from the event (HOM-645)."""

    def setUp(self):
        self.env = {k: os.environ.pop(k) for k in ("GITHUB_EVENT_PATH",)
                    if k in os.environ}

    def tearDown(self):
        os.environ.pop("GITHUB_EVENT_PATH", None)
        os.environ.update(self.env)

    def test_no_event_head(self):
        self.assertEqual(cf.default_head(), "HEAD")

    def test_event_head_sha(self):
        sha = cf.git("rev-parse", "HEAD").strip()
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as f:
            f.write('{"pull_request": {"head": {"sha": "%s"}}}' % sha)
        os.environ["GITHUB_EVENT_PATH"] = f.name
        self.assertEqual(cf.default_head(), sha)

    def test_unknown_sha_falls_back(self):
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as f:
            f.write('{"pull_request": {"head": {"sha": "%s"}}}' % ("0" * 40))
        os.environ["GITHUB_EVENT_PATH"] = f.name
        self.assertEqual(cf.default_head(), "HEAD")


if __name__ == "__main__":
    unittest.main()
