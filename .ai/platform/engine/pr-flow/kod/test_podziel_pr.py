#!/usr/bin/env python3
"""Tests for .ai/platform/engine/pr-flow/kod/podziel-pr (HOM-585): sorting, hints and a real split in a temp repo."""
import importlib.machinery
import importlib.util
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent


def load(name, file):
    loader = importlib.machinery.SourceFileLoader(name, str(HERE / file))
    spec = importlib.util.spec_from_loader(name, loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod


pp = load("podziel_pr", "podziel-pr")


def f(name, status="modified", **kw):
    return {"filename": name, "status": status, **kw}


def names(entries):
    return [e["filename"] for e in entries]


class Podziel(unittest.TestCase):
    def test_mixed_change_splits(self):
        owner, agent, notes = pp.podziel([f("CLAUDE.md"), f(".ai/okf/x.md"), f(".ai/okf/pr-review.md"),
                                          f("deploy/homepage/config/settings.yaml")])
        self.assertEqual(names(owner), ["CLAUDE.md"])
        self.assertEqual(names(agent), [".ai/okf/x.md", ".ai/okf/pr-review.md",
                                        "deploy/homepage/config/settings.yaml"])
        self.assertEqual(notes, [])

    def test_owner_side_follows_automerge_path_rules(self):
        owner, agent, _ = pp.podziel([
            f("deploy/immich/docker-compose.yml"), f("deploy/unknown/x.conf"),
            f(".ai/platform/engine/okf/kod/old.py", "removed"), f(".ai/okf/a.md", "removed"),
            f(".ai/okf/new.md", "renamed", previous_filename=".ai/platform/engine/pr-flow/kod/linear")])
        # HOM-584: stack compose files are class B (pipeline + smoke + rollback)
        self.assertEqual(names(owner), ["deploy/unknown/x.conf", ".ai/platform/engine/okf/kod/old.py",
                                        ".ai/okf/a.md", ".ai/okf/new.md"])
        self.assertEqual(names(agent), ["deploy/immich/docker-compose.yml"])

    def test_stack_yaml_goes_to_agent_side(self):
        # HOM-584: stack files are class B, automerge has no content check
        _, agent, _ = pp.podziel([f("deploy/homepage/config/services.yaml")])
        self.assertEqual(names(agent), ["deploy/homepage/config/services.yaml"])

    def test_test_of_class_c_script_goes_with_it(self):
        owner, agent, notes = pp.podziel([f(".ai/platform/engine/jev/kod/jev.py"), f(".ai/platform/engine/jev/kod/test_jev.py"),
                                          f(".ai/platform/engine/pr-flow/kod/test_linear.py"), f(".ai/okf/x.md")])
        self.assertEqual(names(owner), [".ai/platform/engine/jev/kod/jev.py", ".ai/platform/engine/jev/kod/test_jev.py"])
        self.assertEqual(names(agent), [".ai/platform/engine/pr-flow/kod/test_linear.py", ".ai/okf/x.md"])
        self.assertEqual(len(notes), 1)

    def test_gh_pr_view_entries(self):
        self.assertTrue(pp.mixed([{"path": "CLAUDE.md"}, {"path": ".ai/okf/x.md"}]))

    def test_hint_only_when_mixed(self):
        self.assertIsNone(pp.wskazowka([f("CLAUDE.md")], "cmd"))
        self.assertIsNone(pp.wskazowka([f(".ai/okf/x.md")], "cmd"))
        h = pp.wskazowka([f("CLAUDE.md"), f(".ai/okf/x.md")], ".ai/platform/engine/pr-flow/kod/podziel-pr --pr 7 --wykonaj")
        self.assertIn("CLAUDE.md", h)
        self.assertTrue(h.endswith("--pr 7 --wykonaj"))

    def test_hom1449_a3_no_hint_when_the_owner_part_is_a_move(self):
        """HOM-1406 p. 4 (#1181): a moved class C file and the A/B files fixing references to it
        belong together; splitting them breaks the A/B part."""
        for moved in (f(".ai/platform/engine/agent-eval/kod/grade.py", "renamed", previous_filename="a/grade.py"),
                      {"path": ".ai/platform/engine/agent-eval/kod/grade.py", "changeType": "RENAMED"}):
            self.assertIsNone(pp.wskazowka([moved, f(".ai/okf/agent-eval.md")], "cmd"), moved)
        self.assertIsNotNone(pp.wskazowka([f("CLAUDE.md"), f(".ai/okf/x.md")], "cmd"))

    def test_name_status(self):
        self.assertEqual(pp.parse_name_status("M\0docs/a.md\0D\0x\0R087\0old\0new\0A\0n\0"),
                         [f("docs/a.md"), f("x", "removed"),
                          f("new", "renamed", previous_filename="old"), f("n", "added")])


def git(cwd, *args):
    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True).stdout


class Wykonaj(unittest.TestCase):
    ENV = {"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t", "GIT_COMMITTER_NAME": "t",
           "GIT_COMMITTER_EMAIL": "t@t", "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}

    def setUp(self):
        self.td = tempfile.TemporaryDirectory()
        self.repo = Path(self.td.name)
        self.old_env = {k: os.environ.get(k) for k in self.ENV}
        os.environ.update(self.ENV)
        git(self.repo, "init", "-q", "-b", "main")
        (self.repo / ".ai/okf").mkdir(parents=True)
        (self.repo / ".ai/okf/a.md").write_text("a\n")
        (self.repo / ".ai/okf/gone.md").write_text("g\n")
        (self.repo / "CLAUDE.md").write_text("c\n")
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-q", "-m", "base")
        git(self.repo, "checkout", "-q", "-b", "hom-1-x")
        (self.repo / ".ai/okf/a.md").write_text("a2\n")
        (self.repo / "CLAUDE.md").write_text("c2\n")
        (self.repo / ".ai/okf/b.md").write_text("b\n")
        git(self.repo, "rm", "-q", ".ai/okf/gone.md")
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-q", "-m", "mixed")

    def tearDown(self):
        for k, v in self.old_env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        self.td.cleanup()

    def test_builds_two_branches(self):
        files = pp.zmiany("main", "hom-1-x", cwd=self.repo)
        owner, agent, _ = pp.podziel(files)
        sha = git(self.repo, "rev-parse", "hom-1-x").strip()
        pp.apply(owner, "main", sha, "hom-1-x-c", "c part", cwd=self.repo)
        pp.apply(agent, "main", sha, "hom-1-x-ab", "ab part", cwd=self.repo)
        self.assertEqual(git(self.repo, "diff", "--name-only", "main", "hom-1-x-c").split(),
                         [".ai/okf/gone.md", "CLAUDE.md"])  # a removal goes to the owner
        self.assertEqual(sorted(git(self.repo, "diff", "--name-only", "main", "hom-1-x-ab").split()),
                         [".ai/okf/a.md", ".ai/okf/b.md"])
        self.assertEqual(git(self.repo, "show", "hom-1-x-ab:.ai/okf/a.md"), "a2\n")
        self.assertEqual(git(self.repo, "show", "hom-1-x-c:CLAUDE.md"), "c2\n")
        # the working copy and branch are untouched, no worktree is left behind
        self.assertEqual(git(self.repo, "rev-parse", "--abbrev-ref", "HEAD").strip(), "hom-1-x")
        self.assertEqual(len(git(self.repo, "worktree", "list").splitlines()), 1)

    def test_changed_files_have_unquoted_names(self):
        # HOM-1149 A1: Git C-quotes such names without -z, also the source of a rename
        (self.repo / "deploy/spliit").mkdir(parents=True)
        for name in ("ż.yml", 'tab\t"ż".yml'):
            (self.repo / "deploy/spliit" / name).write_text("text of %s\n" % name, encoding="utf-8")
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-q", "-m", "names")
        (self.repo / "deploy/spliit/ż.yml").write_text("new\n", encoding="utf-8")
        git(self.repo, "mv", 'deploy/spliit/tab\t"ż".yml', "deploy/spliit/ó.yml")
        git(self.repo, "commit", "-qam", "change")
        self.assertCountEqual(pp.zmiany("HEAD~1", "HEAD", cwd=self.repo), [
            f("deploy/spliit/ż.yml"),
            f("deploy/spliit/ó.yml", "renamed", previous_filename='deploy/spliit/tab\t"ż".yml')])

    def test_apply_moves_exactly_names_starting_with_colon(self):
        # HOM-1150 A2: Git read a leading ":" as pathspec magic and moved or removed other files
        changed = [":x.yml", ":(glob)*.md", ":!y"]
        for name in changed + [":gone", "gone", ":old", "other.md"]:
            (self.repo / name).write_text("base %s\n" % name)
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-q", "-m", "names")
        for name in changed + ["other.md"]:
            (self.repo / name).write_text("new %s\n" % name)
        (self.repo / ":gone").unlink()
        (self.repo / ":old").rename(self.repo / ":new")
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-q", "-m", "change")
        base, sha = git(self.repo, "rev-parse", "HEAD~1", "HEAD").split()
        for i, one in enumerate([f(n) for n in changed] + [
                f(":gone", "removed"), f(":new", "renamed", previous_filename=":old")]):
            pp.apply([one], base, sha, "part-%d" % i, "part", cwd=self.repo)
            got = git(self.repo, "diff", "--name-only", "--no-renames", base, "part-%d" % i).split()
            self.assertCountEqual(got, [n for n in (one.get("previous_filename"), one["filename"]) if n])


class Wskazowki(unittest.TestCase):
    """Handoff and pr-review hint at a split when a change mixes classes."""

    def test_handoff_split_line(self):
        ho = load("handoff_mod", "../../handoff/kod/handoff")
        diffs = {"hom-1-mix": [f("CLAUDE.md"), f(".ai/okf/x.md")], "hom-1-docs": [f(".ai/okf/x.md")]}
        out = ho.split_lines(["hom-1-mix", "hom-1-docs"], diff=diffs.get)
        self.assertEqual(len(out), 1)
        self.assertTrue(out[0].startswith("- Split: branch hom-1-mix mixes 1 owner-only"))
        self.assertIn("podziel-pr --head origin/hom-1-mix --prefix hom-1-mix --wykonaj", out[0])

    def test_handoff_split_line_never_fails(self):
        ho = load("handoff_mod2", "../../handoff/kod/handoff")

        def boom(_):
            raise RuntimeError("no git")
        self.assertEqual(ho.split_lines(["hom-1-x"], diff=boom), [])

    def test_pr_review_hint(self):
        pr = load("pr_review_mod", "pr-review")
        self.assertIn("--pr 9 --wykonaj", pr.split_hint(9, [{"path": "CLAUDE.md"}, {"path": ".ai/okf/x.md"}]))
        self.assertIsNone(pr.split_hint(9, [{"path": ".ai/okf/x.md"}]))


if __name__ == "__main__":
    unittest.main()
