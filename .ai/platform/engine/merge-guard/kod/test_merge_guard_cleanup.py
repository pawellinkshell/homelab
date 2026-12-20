#!/usr/bin/env python3
"""Tests of the one-time label cleanup (HOM-816). No network, no gh.

python3 .ai/platform/engine/merge-guard/kod/test_merge_guard_cleanup.py
"""
import ast
import os
import subprocess
import sys
import unittest
import urllib.parse

HERE = os.path.dirname(os.path.realpath(__file__))
sys.path.insert(0, HERE)
from merge_guard import cleanup_labels as cl  # noqa: E402

LIST = "repos/{owner}/{repo}/labels?per_page=100"
LABELS = ["klasa:A", "obszar:okf", "obszar:media", "Obszar/backup", "obszar", "OBSZAR:x",
          "nie-obszar:y", "czeka-na-właściciela", "obszar:a b/ć?#"]
DEAD = ["obszar:a b/ć?#", "obszar:media", "obszar:okf"]


class FakeRepo:
    """The runner of cleanup_labels: a label list that DELETE really changes."""

    def __init__(self, labels=LABELS, refuse=(), vanished=(), broken_list=False):
        self.labels, self.refuse, self.vanished = list(labels), set(refuse), set(vanished)
        self.broken_list, self.calls = broken_list, []

    def __call__(self, argv, **kw):
        self.calls.append((list(argv), kw))
        method, args = argv[3], argv[4:]
        if method == "GET":
            if self.broken_list:
                return subprocess.CompletedProcess(argv, 1, "", "gh: Bad Gateway (HTTP 502)")
            out = "".join('"%s"\n' % n for n in self.labels)
            return subprocess.CompletedProcess(argv, 0, out, "")
        name = urllib.parse.unquote(args[0].rsplit("/", 1)[1])
        if name in self.refuse:
            return subprocess.CompletedProcess(argv, 1, "", "gh: Resource not accessible (HTTP 403)")
        if name in self.vanished:
            self.labels.remove(name)
            return subprocess.CompletedProcess(argv, 1, "", "gh: Not Found (HTTP 404)")
        self.labels.remove(name)
        return subprocess.CompletedProcess(argv, 0, "", "")

    def deletes(self):
        return [argv[4] for argv, _ in self.calls if argv[3] == "DELETE"]


def go(argv, repo, env=None):
    lines = []
    code = cl.main(argv, env={"MERGE_GUARD_GH": "/fake/gh"} if env is None else env, run=repo,
                   out=lines.append)
    return code, lines


class DryRun(unittest.TestCase):
    def test_default_and_flag_only_list(self):
        for argv in ([], ["--dry-run"]):
            repo = FakeRepo()
            code, lines = go(argv, repo)
            self.assertEqual(code, 0, lines)
            self.assertEqual(lines[:-1], ["found %s" % n for n in DEAD], argv)
            self.assertIn("found 3 obszar:* labels, deleted 0", lines[-1])
            self.assertEqual((repo.deletes(), repo.labels), ([], LABELS), argv)

    def test_the_only_call_is_one_get_of_the_repo(self):
        repo = FakeRepo()
        go([], repo)
        (argv, kw), = repo.calls
        self.assertEqual(argv, ["/fake/gh", "api", "--method", "GET", "--paginate", LIST, "--jq",
                                ".[] | .name | @json"])
        self.assertEqual(kw["cwd"], cl.ROOT)
        self.assertTrue(os.path.isfile(os.path.join(cl.ROOT, ".ai/platform/engine/pr-flow/kod/pr-etykiety")))

    def test_apply_must_be_typed_in_full_and_alone(self):
        for argv in (["--app"], ["--appl"], ["--apply", "--dry-run"], ["--yes"], ["apply"]):
            repo = FakeRepo()
            with open(os.devnull, "w") as null:
                old, sys.stderr = sys.stderr, null
                try:
                    code, _ = go(argv, repo)
                finally:
                    sys.stderr = old
            self.assertEqual((code, repo.calls), (2, []), argv)


class Apply(unittest.TestCase):
    def test_deletes_exactly_the_obszar_labels(self):
        repo = FakeRepo()
        code, lines = go(["--apply"], repo)
        self.assertEqual(code, 0, lines)
        self.assertEqual(repo.labels, [n for n in LABELS if n not in DEAD])
        self.assertEqual(repo.deletes()[0],
                         "repos/{owner}/{repo}/labels/obszar%3Aa%20b%2F%C4%87%3F%23")
        self.assertEqual(lines[-1], "cleanup_labels: found 3, deleted 3, already gone 0, "
                                    "failed 0, still there 0")

    def test_a_second_run_finds_nothing(self):
        repo = FakeRepo()
        go(["--apply"], repo)
        repo.calls.clear()
        code, lines = go(["--apply"], repo)
        self.assertEqual((code, repo.deletes()), (0, []))
        self.assertIn("found 0, deleted 0", lines[-1])

    def test_a_refused_label_fails_and_the_others_go_on(self):
        repo = FakeRepo(refuse=["obszar:media"])
        code, lines = go(["--apply"], repo)
        self.assertEqual(code, 1)
        self.assertEqual([n for n in repo.labels if n in DEAD], ["obszar:media"])
        self.assertIn("deleted 2, already gone 0, failed 1, still there 1", lines[-1])

    def test_a_404_counts_as_gone_only_when_it_is_gone(self):
        repo = FakeRepo(vanished=["obszar:okf"])
        code, lines = go(["--apply"], repo)
        self.assertEqual(code, 0, lines)
        self.assertIn("deleted 2, already gone 1, failed 0, still there 0", lines[-1])

        class NoAccess(FakeRepo):  # GitHub's 404 for a token without the permission
            def __call__(self, argv, **kw):
                if argv[3] == "DELETE":
                    return subprocess.CompletedProcess(argv, 1, "", "gh: Not Found (HTTP 404)")
                return super().__call__(argv, **kw)

        code, lines = go(["--apply"], NoAccess())
        self.assertEqual(code, 1)
        self.assertIn("still there 3", lines[-1])


class Errors(unittest.TestCase):
    def test_unread_list_deletes_nothing(self):
        repo = FakeRepo(broken_list=True)
        code, lines = go(["--apply"], repo)
        self.assertEqual((code, repo.deletes()), (3, []))
        self.assertIn("HTTP 502", lines[0])

    def test_missing_or_broken_gh(self):
        self.assertEqual(go([], FakeRepo(), env={"PATH": ""})[0], 2)

        def broken(argv, **kw):
            raise OSError("no such file")

        self.assertEqual(go([], broken)[0], 3)


class NotPartOfTheDispatcher(unittest.TestCase):
    """The dispatcher and the panel stay read only: they never load the cleanup."""

    def test_nothing_imports_it(self):
        package = os.path.join(HERE, "merge_guard")
        for name in os.listdir(package):
            if not name.endswith(".py") or name == "cleanup_labels.py":
                continue
            with open(os.path.join(package, name), encoding="utf-8") as f:
                tree = ast.parse(f.read())
            for node in ast.walk(tree):
                if isinstance(node, (ast.Import, ast.ImportFrom)):
                    names = [a.name for a in node.names] + [getattr(node, "module", None)]
                    self.assertNotIn("cleanup_labels", " ".join(filter(None, names)), name)


if __name__ == "__main__":
    unittest.main()
