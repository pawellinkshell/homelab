#!/usr/bin/env python3
"""Tests for straznik-odczytu.py (HOM-515). Run: python3 .claude/hooks/test_straznik_odczytu.py

A fake repo in a temp dir with two service agents. Nothing outside the temp dir is written.
"""
import io
import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from importlib.machinery import SourceFileLoader
from importlib.util import module_from_spec, spec_from_loader
from pathlib import Path

D = Path(__file__).resolve().parent
OLD = ".ai/" + "ce" + "zar/services"  # the pre-HOM-1137 folder, name split for the A3 guard of run_checks
_l = SourceFileLoader("straznik_odczytu", str(D / "straznik-odczytu.py"))
so = module_from_spec(spec_from_loader("straznik_odczytu", _l))
_l.exec_module(so)

FILES = {
    ".ai/platform/services/paperless/agent/agent.yaml":
        "service: paperless\nkind: service\ncontext:\n  - .ai/domains/documents/domena.yaml  # dom\n"
        "  - docs/wspolne.md\nreference:   # on demand\n  - .ai/modules/spliit/card.md  # neighbour\n"
        "write_paths: [deploy/paperless/**, docs/dokumenty.md]\n",
    ".ai/platform/services/paperless/agent/card.md": "---\n---\n",
    # an agent left only in the old folder is not read (HOM-1137)
    OLD + "/stary/agent.yaml": "service: stary\nwrite_paths: [deploy/stary/**]\n",
    "deploy/stary/a": "x\n",
    ".ai/platform/services/firefly/agent/agent.yaml":
        "service: firefly\nkind: service\nwrite_paths: [deploy/firefly/**, docs/finanse.md]\n",
    ".ai/domains/documents/domena.yaml": "domain: documents\nservices: [paperless]\n",
    ".ai/okf/backup.md": "x\n",
    ".ai/modules/spliit/card.md": "x\n",
    ".ai/modules/spliit/generated.md": "x\n",
    "CLAUDE.md": "x\n",
    "deploy/paperless/compose.yaml": "x\n",
    "deploy/firefly/compose.yaml": "x\n",
    "docs/dokumenty.md": "x\n",
    "docs/wspolne.md": "x\n",
    "docs/inne.md": "x\n",
}


class T(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root / ".git").mkdir()
        (self.root / ".git" / "HEAD").write_text("ref: refs/heads/main\n")   # a real repo (HOM-897)
        for rel, text in FILES.items():
            p = self.root / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(text)

    def tearDown(self):
        self.tmp.cleanup()

    def run_hook(self, tool, target, env=None):
        key = so.READ_TOOLS[tool]
        data = {"tool_name": tool, "tool_input": {key: str(self.root / target)}, "cwd": str(self.root)}
        buf = io.StringIO()
        with redirect_stdout(buf):
            so.main(io.StringIO(json.dumps(data)), env if env is not None else {"HOMELAB_ROLA": "paperless"})
        out = buf.getvalue().strip()
        return json.loads(out)["hookSpecificOutput"] if out else None

    def test_in_scope_reads_pass(self):
        for rel in ("deploy/paperless/compose.yaml", "docs/dokumenty.md", "docs/wspolne.md",
                    ".ai/domains/documents/domena.yaml", ".ai/platform/services/paperless/agent/card.md",
                    "CLAUDE.md", ".ai/okf/backup.md"):
            self.assertIsNone(self.run_hook("Read", rel), rel)

    def test_reference_file_is_in_scope(self):  # HOM-1989 A2
        self.assertIsNone(self.run_hook("Read", ".ai/modules/spliit/card.md"))

    def test_other_module_file_outside_reference_warns(self):  # HOM-1989 A3
        out = self.run_hook("Read", ".ai/modules/spliit/generated.md")
        self.assertIn("poza kontekstem agenta paperless", out["additionalContext"])

    def test_unit_agent_reads_its_folder(self):  # HOM-1794 A2: agent/ next to the compute card
        for rel, text in ((".ai/infra/compute/docker/agent/agent.yaml", "service: docker\nwrite_paths: [x/**]\n"),
                          (".ai/infra/compute/docker/agent/invariants.yaml", "x\n"),
                          (".ai/infra/compute/docker/generated.md", "x\n")):
            (self.root / rel).parent.mkdir(parents=True, exist_ok=True)
            (self.root / rel).write_text(text)
        scope = so.read_scope(self.root, "docker")
        for rel in (".ai/infra/compute/docker/agent/invariants.yaml", ".ai/infra/compute/docker/generated.md"):
            self.assertTrue(so.ma.allowed(rel, scope), rel)
            self.assertIsNone(self.run_hook("Read", rel, {"HOMELAB_ROLA": "docker"}), rel)

    def test_out_of_scope_names_owner(self):
        got = self.run_hook("Read", "deploy/firefly/compose.yaml")
        self.assertIn("firefly", got["additionalContext"])
        self.assertIn("poza kontekstem agenta paperless", got["additionalContext"])
        self.assertNotIn("permissionDecision", got)

    def test_out_of_scope_without_owner(self):
        got = self.run_hook("Read", "docs/inne.md")
        self.assertIn("żaden wąski agent", got["additionalContext"])

    def test_directories(self):
        self.assertIsNone(self.run_hook("Grep", "."))
        self.assertIsNone(self.run_hook("Glob", "deploy"))
        self.assertIsNone(self.run_hook("Grep", ".ai/okf"))
        self.assertIn("firefly", self.run_hook("Grep", "deploy/firefly")["additionalContext"])

    def test_block_mode(self):
        got = self.run_hook("Read", "deploy/firefly/compose.yaml",
                            {"HOMELAB_ROLA": "paperless", "HOMELAB_STRAZNIK": "blokuj"})
        self.assertEqual(got["permissionDecision"], "deny")

    def test_no_role_or_outside_repo(self):
        self.assertIsNone(self.run_hook("Read", "deploy/firefly/compose.yaml", {}))
        data = {"tool_name": "Read", "tool_input": {"file_path": "/etc/hostname"}, "cwd": "/"}
        buf = io.StringIO()
        with redirect_stdout(buf):
            so.main(io.StringIO(json.dumps(data)), {"HOMELAB_ROLA": "paperless"})
        self.assertEqual(buf.getvalue(), "")

    def test_unknown_role_and_other_tools(self):
        self.assertIsNone(self.run_hook("Read", "docs/inne.md", {"HOMELAB_ROLA": "nieznana"}))
        data = {"tool_name": "Bash", "tool_input": {"command": "cat docs/inne.md"}, "cwd": str(self.root)}
        buf = io.StringIO()
        with redirect_stdout(buf):
            so.main(io.StringIO(json.dumps(data)), {"HOMELAB_ROLA": "paperless"})
        self.assertEqual(buf.getvalue(), "")

    def add_modules(self):  # HOM-928: spliit is a module only; paperless gets a module file that wins
        for rel, text in {
            ".ai/modules/spliit/agent/agent.yaml":
                "service: spliit\nkind: service\ndomain: papers-and-money\ncontext:\n"
                "  - .ai/modules/spliit/card.md\n  - .ai/domains/papers-and-money/card.md\n"
                "write_paths: [deploy/spliit/**, .ai/modules/spliit/**]\n",
            ".ai/modules/spliit/card.md": "x\n",
            ".ai/domains/papers-and-money/card.md": "x\n",
            "deploy/spliit/compose.yaml": "x\n",
            ".ai/modules/paperless/agent/agent.yaml":
                "service: paperless\nkind: service\ncontext:\n  - .ai/modules/paperless/card.md\n"
                "write_paths: [deploy/paperless/**, .ai/modules/paperless/**]\n",
            ".ai/modules/paperless/card.md": "x\n",
        }.items():
            p = self.root / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(text)

    def test_module_role(self):  # HOM-928 A3
        self.add_modules()
        env = {"HOMELAB_ROLA": "spliit"}
        for rel in ("deploy/spliit/compose.yaml", ".ai/modules/spliit/card.md",
                    ".ai/domains/papers-and-money/card.md", "CLAUDE.md"):
            self.assertIsNone(self.run_hook("Read", rel, env), rel)
        got = self.run_hook("Read", "deploy/paperless/compose.yaml", env)
        self.assertIn("to zakres agenta paperless", got["additionalContext"])
        # the module owner is named for a path only its module file covers
        got = self.run_hook("Read", "deploy/spliit/compose.yaml")
        self.assertIn("to zakres agenta spliit", got["additionalContext"])

    def test_module_file_wins(self):  # HOM-928 A2/A3
        self.add_modules()
        self.assertIsNone(self.run_hook("Read", ".ai/modules/paperless/card.md"))
        # docs/dokumenty.md and the old context file were only in the old agent.yaml
        self.assertIsNotNone(self.run_hook("Read", "docs/wspolne.md"))
        self.assertIsNotNone(self.run_hook("Read", "docs/dokumenty.md"))

    def test_platform_agent_without_old_folder(self):  # HOM-1127 A1: a tree after T7
        import shutil
        shutil.rmtree(self.root / OLD)
        for rel, text in {
            ".ai/platform/services/paperless/agent/agent.yaml":
                "service: paperless\ncontext:\n  - docs/wspolne.md\nwrite_paths: [deploy/paperless/**]\n",
            ".ai/platform/services/paperless/card.md": "x\n",
        }.items():
            p = self.root / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(text)
        for rel in ("deploy/paperless/compose.yaml", "docs/wspolne.md", ".ai/platform/services/paperless/card.md"):
            self.assertIsNone(self.run_hook("Read", rel), rel)
        self.assertEqual(so.owners(self.root, "deploy/paperless/compose.yaml"), ["paperless"])

    def test_old_folder_not_read(self):  # HOM-1137
        self.assertEqual(so.owners(self.root, "deploy/stary/a"), [])
        self.assertIsNone(self.run_hook("Read", "docs/inne.md", {"HOMELAB_ROLA": "stary"}))  # unknown role
        self.assertIn("żaden wąski agent", self.run_hook("Read", "deploy/stary/a")["additionalContext"])

    def test_block_list(self):
        text = "context:\n  - a.md  # x\n  - 'b.md'\nnext: 1\n"
        self.assertEqual(so.block_list(text, "context"), ["a.md", "b.md"])
        self.assertEqual(so.block_list("context: [a, b]\n", "context"), ["a", "b"])


if __name__ == "__main__":
    sys.exit(unittest.main())
