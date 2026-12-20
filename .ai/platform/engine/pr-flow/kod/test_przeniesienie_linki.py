#!/usr/bin/env python3
"""HOM-1319: a stack move deploy/<x>/ -> .ai/modules/<x>/kod/ whose diff changes only relative
Markdown link targets `](…)` keeps the stack class (B) in pr-etykiety, automerge and K3 of
recenzja-b; any other change, including link fixes in a non-.md file (it may be deployed), stays
class C. Own file: #1127/#1129 edit test_automerge*.py."""
import os
import subprocess
import unittest
from pathlib import Path
from unittest import mock

import json

from test_k3_stack_move import AGENT, AGENT_YAML, CODEOWNERS, SECRETS, SCRIPT, _mkdtemp, am, gh, rb, reader

import importlib.machinery
import importlib.util

HERE = Path(__file__).resolve().parent
_loader = importlib.machinery.SourceFileLoader("pr_etykiety", str(HERE / "pr-etykiety"))
_spec = importlib.util.spec_from_loader("pr_etykiety", _loader)
pe = importlib.util.module_from_spec(_spec)
_loader.exec_module(pe)

SRC, DST = "deploy/filebrowser/compose.yaml", ".ai/modules/filebrowser/kod/compose.yaml"
README_SRC, README_DST = "deploy/filebrowser/README.md", ".ai/modules/filebrowser/kod/README.md"
HEAD, BLOB2 = "d" * 40, "e" * 40

MD_LINK = ("@@ -3 +3 @@\n-Zobacz [opis](../../docs/x.md) i [kartę](../../.ai/okf/a.md#b).\n"
           "+Zobacz [opis](../../../../docs/x.md) i [kartę](../../../okf/a.md#b).")
YAML_COMMENT = ("@@ -1 +1 @@\n-# Opis: [README](../../docs/filebrowser.md)\n"
                "+# Opis: [README](../../../../docs/filebrowser.md)\n"
                "@@ -9 +9 @@\n-  # [port](../../docs/service-addresses.md)\n"
                "+  # [port](../../../../docs/service-addresses.md)")


def mv(patch, dst=DST, src=SRC, changes=None, **extra):
    n = sum(1 for l in patch.split("\n") if l[:1] in "+-" and not l.startswith(("+++", "---"))) \
        if changes is None else changes
    return {"filename": dst, "previous_filename": src, "status": "renamed", "changes": n,
            "patch": patch, "sha": BLOB2,
            "contents_url": "https://api.github.com/repos/o/r/contents/%s?ref=%s" % (dst, HEAD), **extra}


A1_FILES = [mv(MD_LINK, README_DST, README_SRC)]

A2_FILES = {
    "code": mv("@@ -2 +2 @@\n-    image: x\n+    image: y"),
    "comment text": mv("@@ -1 +1 @@\n-# stary opis\n+# nowy opis"),
    "comment text in .py": mv("@@ -1 +1 @@\n-# stary opis\n+# nowy opis", dst=DST[:-4] + "py",
                              src=SRC[:-4] + "py"),
    "link in a deployed file": mv(YAML_COMMENT),
    "link in config.yaml": mv(YAML_COMMENT, dst=DST.replace("compose", "config"),
                              src=SRC.replace("compose", "config")),
    "link and text": mv("@@ -1 +1 @@\n-# Opis: [README](../a.md)\n+# Nowy opis: [README](../../a.md)"),
    "call in code": mv("@@ -4 +4 @@\n-handlers[0](x)\n+handlers[0](y)", dst=DST[:-4] + "py",
                       src=SRC[:-4] + "py"),
    "link in code line": mv("@@ -4 +4 @@\n-  image: x  # [a](../a.md)\n+  image: x  # [a](../b.md)"),
    "absolute url": mv("@@ -3 +3 @@\n-[a](https://a.example/x)\n+[a](https://b.example/x)",
                       README_DST, README_SRC),
    "added line": mv("@@ -3 +3,2 @@\n-[a](../a.md)\n+[a](../../a.md)\n+nowa linia", README_DST, README_SRC),
    "no patch": dict(mv(MD_LINK, README_DST, README_SRC), patch=None),
    "count mismatch": mv(MD_LINK, README_DST, README_SRC, changes=4),
    "newline at end": mv("@@ -3 +3 @@\n-[a](../a.md)\n\\ No newline at end of file\n+[a](../../a.md)",
                         README_DST, README_SRC),
    "mode": mv(MD_LINK, README_DST, README_SRC, previous_mode="100644", mode="100755"),
    "mode unreadable": mv(MD_LINK, README_DST, README_SRC, previous_mode="100644", mode=None),
    "not a stack move": mv(MD_LINK, ".ai/modules/filebrowser/kod/README.md", "deploy/other/README.md"),
    "rename outside kod": mv(MD_LINK, "docs/fb.md", README_SRC),
}


def gh_md(dst_mode="100644", fail=False):
    """gh() of test_k3_stack_move with README_SRC/README_DST in the base and head trees."""
    inner = gh(dst_mode=dst_mode, fail=fail, blob=BLOB2)
    run = inner.new

    def wrap(cmd, **kw):
        r = run(cmd, **kw)
        if r.returncode == 0 and "/git/trees/" in cmd[-1]:
            out = json.loads(r.stdout)
            head = cmd[-1].split("/git/trees/")[1].startswith(HEAD)
            out["tree"].append({"path": README_DST if head else README_SRC, "type": "blob", "sha": BLOB2,
                                "mode": dst_mode if head else "100644"})
            r = subprocess.CompletedProcess(cmd, 0, json.dumps(out), "")
        return r
    inner.new = wrap
    return inner


def setUpModule():
    env = mock.patch.dict(os.environ, {"AUTOMERGE_GH": "gh"})
    env.start()
    unittest.addModuleCleanup(env.stop)


class ClassTest(unittest.TestCase):
    def test_a1_link_only_move_keeps_stack_class(self):  # HOM-1319 A1
        for f in A1_FILES:
            with self.subTest(f=f["filename"]):
                self.assertTrue(rb.links_only(f["filename"], f["patch"], f["changes"]))
                self.assertTrue(am.stack_move(f))
                self.assertEqual(pe.klasa([f]), "B")
                self.assertEqual(am.file_reasons([f]), [])
                same = dict(f, previous_mode="100644", mode="100644")  # add_modes() of HOM-1290
                self.assertEqual(pe.klasa([same]), "B")

    def test_a2_other_change_is_class_c(self):  # HOM-1319 A2
        for why, f in A2_FILES.items():
            with self.subTest(why):
                self.assertFalse(am.stack_move(f))
                self.assertEqual(pe.klasa([f]), "C")
                self.assertTrue(am.file_reasons([f]))

    def test_a2_parser_fails_closed(self):  # HOM-1319 A2: the shared parser alone
        for patch in (None, "", "@@ -1 +1 @@", "old mode 100644\nnew mode 100755\n" + MD_LINK,
                      "garbage\n" + MD_LINK, MD_LINK + "\n?dziwna linia"):
            with self.subTest(patch=patch):
                self.assertFalse(rb.links_only(README_DST, patch, None))
        git = ("diff --git a/%s b/%s\nsimilarity index 91%%\nrename from %s\nrename to %s\n"
               "index 1111111..2222222 100644\n--- a/%s\n+++ b/%s\n%s\n"
               % (README_SRC, README_DST, README_SRC, README_DST, README_SRC, README_DST, MD_LINK))
        self.assertTrue(rb.links_only(README_DST, git, None))  # git mode of recenzja-b and check_forma


class K3Test(unittest.TestCase):
    """HOM-1319 A3: K3 of recenzja-b judges a link-only move by its target, with the same mode."""
    MISS = "K3 no agent has %s in write_paths" % SRC
    MISS_MD = "K3 no agent has %s in write_paths" % README_SRC

    def k3(self, f):
        return [x for x in rb.findings([f], reader(), ["filebrowser"]) if "K3" in x]

    def test_a1_link_only_move_passes_k3(self):
        with gh_md():
            self.assertEqual(self.k3(A1_FILES[0]), [])

    def test_a2_mode_or_content_keeps_source_k3(self):
        with gh_md(dst_mode="100755"):
            self.assertIn(self.MISS_MD, self.k3(A1_FILES[0]))
        with gh_md(fail=True):
            self.assertIn(self.MISS_MD, self.k3(A1_FILES[0]))
        with gh(blob=BLOB2):
            for why in ("code", "comment text", "link in code line", "link in a deployed file"):
                self.assertIn(self.MISS, self.k3(A2_FILES[why]), why)

    def test_a3_same_rule_as_automerge(self):
        with gh_md():
            for f in A1_FILES + list(A2_FILES.values()):
                if f["filename"] in (DST, README_DST) and "mode" not in f:
                    self.assertEqual(rb.stack_move(f), am.stack_move(f), f["patch"])


class GitModeTest(unittest.TestCase):
    """The CLI as pr-review-b runs it: a `git mv` plus link fixes in .md is a clean move."""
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
        body = "".join("    k%d: v\n" % i for i in range(20))
        self.compose = "# Opis: [README](../../docs/fb.md)\nservices:\n  fb:\n" + body
        self.readme = "# fb\n\nZobacz [opis](../../docs/fb.md).\n" + body
        for path, text in ((".github/CODEOWNERS", CODEOWNERS), (AGENT_YAML, AGENT),
                           (".ai/platform/engine/checks/kod/check_secrets.py", SECRETS), (SRC, self.compose),
                           (README_SRC, self.readme)):
            self.write(path, text)
        self.git("add", "-A")
        self.git("commit", "-qm", "base")
        self.git("checkout", "-qb", "pr")
        (self.d / DST).parent.mkdir(parents=True)

    def run_cli(self, text, src=SRC, dst=DST):
        self.git("mv", src, dst)
        self.write(dst, text)
        self.git("commit", "-qam", "pr")
        return subprocess.run(["python3", "-I", str(SCRIPT), "--base", "main"], cwd=self.d,
                              capture_output=True, text=True)

    def test_a1_link_fix_passes(self):
        r = self.run_cli(self.readme.replace("../../docs", "../../../../docs"), README_SRC, README_DST)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_a2_link_fix_in_deployed_file_keeps_source_k3(self):
        r = self.run_cli(self.compose.replace("../../docs", "../../../../docs"))
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn(K3Test.MISS, r.stdout)

    def test_a2_other_change_keeps_source_k3(self):
        r = self.run_cli(self.compose.replace("k3: v", "k3: w"))
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn(K3Test.MISS, r.stdout)


if __name__ == "__main__":
    unittest.main()
