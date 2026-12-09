#!/usr/bin/env python3
"""HOM-1280: K3 of recenzja-b (and automerge k_reasons) judges a clean stack move
deploy/<x>/ -> .ai/modules/<x>/kod/ by its target, not by its deploy/ source."""
import importlib.machinery
import importlib.util
import subprocess
import unittest
from pathlib import Path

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
    base = {".github/CODEOWNERS": CODEOWNERS, "scripts/checks/check_secrets.py": SECRETS,
            ".ai/modules": '[{"name": "filebrowser", "type": "dir"}]', AGENT_YAML: AGENT}
    return base.get


def move(src=SRC, dst=DST, changes=0):
    return {"filename": dst, "previous_filename": src, "status": "renamed", "changes": changes,
            "patch": "" if not changes else "@@ -1 +1 @@\n+b: 2\n"}


def k3(found):
    return [x for x in found if "K3" in x]


class FindingsTest(unittest.TestCase):
    def test_a1_clean_move_passes_k3(self):
        self.assertEqual(rb.findings([move()], reader(), ["filebrowser"]), [])

    def test_a1_automerge_k_reasons(self):
        fetch = lambda path, ref, strict=False: reader()(path)  # noqa: E731
        self.assertEqual(am.k_reasons([move()], fetch, ["filebrowser"]), [])

    def test_a2_source_still_judged(self):
        miss = "K3 no Cezar agent has %s in write_paths"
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
                         ["K3 no Cezar agent has .ai/modules/jellyfin/kod/a.yaml in write_paths"])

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
                           ("scripts/checks/check_secrets.py", SECRETS),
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
        self.assertIn("K3 no Cezar agent has %s in write_paths" % SRC, r.stdout)

    def test_a2_reordered_lines_r100_keeps_source_k3(self):
        # review B of #1120: git scores reordered lines R100, yet the content changed
        self.write(DST, "services:\n  fb:\n    restart: always\n    image: x\n")
        self.git("add", DST)
        r = self.run_cli()
        moved = subprocess.run(["git", "-C", str(self.d), "diff", "--name-status", "-M", "main", "pr"],
                               capture_output=True, text=True).stdout
        self.assertIn("R100", moved)
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("K3 no Cezar agent has %s in write_paths" % SRC, r.stdout)

    def test_a2_mode_change_keeps_source_k3(self):
        # review B of #1120 round 2: the same blob with an added executable bit is no clean move
        (self.d / DST).chmod(0o755)  # core.fileMode=true (Linux): commit -a reads this
        self.git("update-index", "--chmod=+x", DST)  # core.fileMode=false (Windows)
        r = self.run_cli()
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("K3 no Cezar agent has %s in write_paths" % SRC, r.stdout)

if __name__ == "__main__":
    unittest.main()
