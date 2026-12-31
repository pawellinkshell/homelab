#!/usr/bin/env python3
"""HOM-1280: K3 of recenzja-b (and automerge k_reasons) judges a clean stack move
deploy/<x>/ -> .ai/modules/<x>/kod/ by its target, not by its deploy/ source."""
import importlib.machinery
import importlib.util
import json
import os
import subprocess
import unittest
from pathlib import Path
from unittest import mock

from test_recenzja_b import CODEOWNERS, SECRETS, SCRIPT, _mkdtemp, rb

HERE = Path(__file__).resolve().parent
_loader = importlib.machinery.SourceFileLoader("automerge", str(HERE / "automerge"))
_spec = importlib.util.spec_from_loader("automerge", _loader)
am = importlib.util.module_from_spec(_spec)
_loader.exec_module(am)

AGENT_YAML = ".ai/modules/filebrowser/agent/agent.yaml"
AGENT = "write_paths: [.ai/modules/filebrowser/kod/**]\n"
SRC, DST = "deploy/filebrowser/compose.yaml", ".ai/modules/filebrowser/kod/compose.yaml"


def reader():
    base = {".github/CODEOWNERS": CODEOWNERS, ".ai/platform/engine/checks/kod/check_secrets.py": SECRETS,
            ".ai/modules": '[{"name": "filebrowser", "type": "dir"}]', AGENT_YAML: AGENT}
    return base.get


BASE, HEAD, BLOB = "b" * 40, "d" * 40, "c" * 40


def move(src=SRC, dst=DST, changes=0):
    return {"filename": dst, "previous_filename": src, "status": "renamed", "changes": changes,
            "patch": "" if not changes else "@@ -1 +1 @@\n+b: 2\n", "sha": BLOB,
            "contents_url": "https://api.github.com/repos/o/r/contents/%s?ref=%s" % (dst, HEAD)}


def gh(src_mode="100644", dst_mode="100644", fail=False, calls=None, blob=BLOB):
    """`gh api` as GitHub answers it: merge base of main and HEAD, then both trees (HOM-1280).
    A mode of None leaves `mode` out of the entry; `calls` collects every requested path."""
    for name in ("gh_tree", "gh_merge_base"):  # per-PR memo of recenzja-b; am loads its own copy
        getattr(getattr(rb, name, None), "cache_clear", lambda: None)()

    def run(cmd, **kw):
        path, out = cmd[-1], None
        if calls is not None:
            calls.append(path)
        if path == "repos/{owner}/{repo}/compare/main...%s" % HEAD:
            out = {"merge_base_commit": {"sha": BASE}}
        elif path == "repos/{owner}/{repo}/git/trees/%s?recursive=1" % BASE:
            out = {"truncated": False, "tree": [{"path": p, "mode": src_mode, "type": "blob", "sha": blob}
                                                for p in (SRC, "deploy/other/compose.yaml",
                                                          "deploy/jellyfin/a.yaml",
                                                          "deploy/filebrowser/ts-config/serve.json")]}
        elif path == "repos/{owner}/{repo}/git/trees/%s?recursive=1" % HEAD:
            out = {"truncated": False, "tree": [{"path": DST, "mode": dst_mode, "type": "blob", "sha": blob}] + [
                {"path": p, "mode": "100644", "type": "blob", "sha": BLOB}
                for p in (".ai/modules/jellyfin/kod/a.yaml", ".ai/modules/filebrowser/kod/ts-config/serve.json")]}
        for e in (out or {}).get("tree", []):
            for k in ("mode", "sha"):
                if e[k] is None:
                    del e[k]
        ok = out is not None and not fail
        return subprocess.CompletedProcess(cmd, 0 if ok else 1, json.dumps(out) if ok else "", "HTTP 404")
    return mock.patch.object(rb.subprocess, "run", run)


def setUpModule():
    env = mock.patch.dict(os.environ, {"AUTOMERGE_GH": "gh"})
    env.start()
    unittest.addModuleCleanup(env.stop)


def k3(found):
    return [x for x in found if "K3" in x]


class FindingsTest(unittest.TestCase):
    def setUp(self):
        p = gh()
        p.start()
        self.addCleanup(p.stop)

    def test_a1_clean_move_passes_k3(self):
        self.assertEqual(rb.findings([move()], reader(), ["filebrowser"]), [])

    def test_a1_automerge_k_reasons(self):
        fetch = lambda path, ref, strict=False: reader()(path)  # noqa: E731
        self.assertEqual(am.k_reasons([move()], fetch, ["filebrowser"]), [])

    def test_a2_github_mode_change_keeps_source_k3(self):
        # review B of #1120 round 3: GitHub's changes 0 counts lines, not the executable bit
        miss = "K3 no agent has %s in write_paths" % SRC
        fetch = lambda path, ref, strict=False: reader()(path)  # noqa: E731
        with gh(dst_mode="100755"):
            self.assertIn(miss, k3(rb.findings([move()], reader(), ["filebrowser"])))
            self.assertIn("second review check " + miss, am.k_reasons([move()], fetch, ["filebrowser"]))

    def test_a2_github_mode_unknown_keeps_source_k3(self):
        miss = "K3 no agent has %s in write_paths" % SRC
        with gh(fail=True):
            self.assertIn(miss, k3(rb.findings([move()], reader(), ["filebrowser"])))
        no_ref = dict(move(), contents_url=None)
        self.assertIn(miss, k3(rb.findings([no_ref], reader(), ["filebrowser"])))
        # review B of #1120 round 5: entries without `mode` on both sides are no match
        with gh(src_mode=None, dst_mode=None):
            self.assertIn(miss, k3(rb.findings([move()], reader(), ["filebrowser"])))

    def test_a2_github_blob_unknown_keeps_source_k3(self):
        # review B of #1120 round 6: no blob SHA in the trees and in the PR entry is no match
        miss = "K3 no agent has %s in write_paths" % SRC
        with gh(blob=None):
            self.assertIn(miss, k3(rb.findings([dict(move(), sha=None)], reader(), ["filebrowser"])))

    def test_a1_multi_file_move_reads_each_tree_once(self):
        # review B of #1120 round 5: one compare and one read per tree for the whole PR
        calls = []
        fetch = lambda path, ref, strict=False: reader()(path)  # noqa: E731
        ts = move(src="deploy/filebrowser/ts-config/serve.json",
                  dst=".ai/modules/filebrowser/kod/ts-config/serve.json")
        with gh(calls=calls):
            self.assertEqual(am.k_reasons([move(), ts], fetch, ["filebrowser"]), [])
        self.assertEqual(sorted(calls), sorted(set(calls)), calls)
        self.assertEqual(len(calls), 3, calls)

    def test_a2_source_still_judged(self):
        miss = "K3 no agent has %s in write_paths"
        cases = [
            (move(changes=2), SRC),                                    # content changed
            (move(src="deploy/other/compose.yaml"), "deploy/other/compose.yaml"),  # other stack
            ({"filename": "deploy/other/x.yaml", "status": "modified",
              "patch": "@@ -1 +1 @@\n+a: 1\n"}, "deploy/other/x.yaml"),
            (move(src="deploy/other/a.yaml", dst="deploy/other/b.yaml"), "deploy/other/a.yaml"),
        ]
        for f, path in cases:
            self.assertIn(miss % path, k3(rb.findings([f], reader(), ["filebrowser"])), f)

    def test_a1_target_still_judged(self):
        f = move(src="deploy/jellyfin/a.yaml", dst=".ai/modules/jellyfin/kod/a.yaml")
        self.assertEqual(k3(rb.findings([f], reader(), ["filebrowser"])),
                         ["K3 no agent has .ai/modules/jellyfin/kod/a.yaml in write_paths"])

    def test_a3_consistent_with_automerge_stack_move(self):
        # every move automerge treats as a stack move, K3 exempts too; recenzja-b drops only the
        # class part of the rule (K1 and automerge keep it)
        cases = [move(), move(changes=1), move(src="deploy/other/compose.yaml"),
                 move(src="deploy/filebrowser/ts-config/serve.json",
                      dst=".ai/modules/filebrowser/kod/ts-config/serve.json"),
                 move(src="docs/a.md", dst=".ai/modules/filebrowser/kod/a.md"),
                 move(dst=".ai/modules/filebrowser/card.md"),
                 {"filename": DST, "status": "added", "changes": 0}]
        for f in cases:
            if am.stack_move(f):
                self.assertTrue(rb.stack_move(f), f)
            if not (f.get("previous_filename") or "").startswith("deploy/filebrowser/") \
                    or f.get("changes") or not f["filename"].startswith(".ai/modules/filebrowser/kod/"):
                self.assertFalse(rb.stack_move(f), f)
        self.assertTrue(am.stack_move(move()))

    def test_domain_target_is_a_stack_move_in_both(self):  # HOM-2177 A1
        clean = dict(move(dst=".ai/domains/filebrowser/kod/compose.yaml"), same_entry=True)
        self.assertTrue(am.stack_move(clean))
        self.assertTrue(rb.stack_move(clean))
        other = dict(clean, previous_filename="deploy/other/compose.yaml")
        self.assertFalse(am.stack_move(other))
        self.assertFalse(rb.stack_move(other))


class SameEntryTest(unittest.TestCase):
    def test_a2_failed_ls_tree_is_no_match(self):
        # review B of #1120 round 7: a failed lookup is an unverified move, so K3 judges the source
        def git(*args, text=True):
            raise RuntimeError("git ls-tree: fatal")
        with mock.patch.object(rb, "git", git):
            self.assertFalse(rb.same_entry("a" * 40, SRC, "b" * 40, DST))


class GitModeTest(unittest.TestCase):
    """The CLI as pr-review-b runs it: a pure `git mv` (R100) is a clean move."""
    def git(self, *a):
        subprocess.run(["git", "-C", str(self.d), *a], check=True, capture_output=True)

    def write(self, path, text):
        p = self.d / path
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)

    def setUp(self):
        self.d = Path(_mkdtemp())
        self.git("init", "-q", "-b", "main")
        self.git("config", "user.email", "t@example.invalid")
        self.git("config", "user.name", "t")
        for path, text in ((".github/CODEOWNERS", CODEOWNERS), (AGENT_YAML, AGENT),
                           (".ai/platform/engine/checks/kod/check_secrets.py", SECRETS),
                           (SRC, "services:\n  fb:\n    image: x\n    restart: always\n")):
            self.write(path, text)
        self.git("add", "-A")
        self.git("commit", "-qm", "base")
        self.git("checkout", "-qb", "pr")
        (self.d / DST).parent.mkdir(parents=True)
        self.git("mv", SRC, DST)

    def run_cli(self):
        self.git("commit", "-qam", "pr")
        return subprocess.run(["python3", "-I", str(SCRIPT), "--base", "main"], cwd=self.d, capture_output=True,
                              text=True)

    def test_a1_pure_git_mv_passes(self):
        r = self.run_cli()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_a2_changed_content_keeps_source_k3(self):
        self.write(DST, "services:\n  fb:\n    image: x\n    restart: always\n    ports: [80]\n")
        r = self.run_cli()
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("K3 no agent has %s in write_paths" % SRC, r.stdout)

    def test_a2_reordered_lines_r100_keeps_source_k3(self):
        # review B of #1120: git scores reordered lines R100, yet the content changed
        self.write(DST, "services:\n  fb:\n    restart: always\n    image: x\n")
        self.git("add", DST)
        r = self.run_cli()
        moved = subprocess.run(["git", "-C", str(self.d), "diff", "--name-status", "-M", "main", "pr"],
                               capture_output=True, text=True).stdout
        self.assertIn("R100", moved)
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("K3 no agent has %s in write_paths" % SRC, r.stdout)

    def test_a2_mode_change_keeps_source_k3(self):
        # review B of #1120 round 2: the same blob with an added executable bit is no clean move
        (self.d / DST).chmod(0o755)  # core.fileMode=true (Linux): commit -a reads this
        self.git("update-index", "--chmod=+x", DST)  # core.fileMode=false (Windows)
        r = self.run_cli()
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("K3 no agent has %s in write_paths" % SRC, r.stdout)

if __name__ == "__main__":
    unittest.main()
