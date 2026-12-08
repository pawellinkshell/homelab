#!/usr/bin/env python3
"""HOM-1278: automerge lets a pure stack move deploy/<x>/ -> .ai/modules/<x>/kod/ through as class B,
with the same rule as pr-etykiety klasa(). Separate from test_automerge.py (HOM-662 PR1 edits it)."""
import importlib.machinery
import importlib.util
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent


def _load(name, path):
    loader = importlib.machinery.SourceFileLoader(name, str(path))
    spec = importlib.util.spec_from_loader(name, loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod


am = _load("automerge", HERE / "automerge")
pe = _load("pr_etykiety", HERE / "pr-etykiety")

OLD, NEW = "deploy/filebrowser/docker-compose.yml", ".ai/modules/filebrowser/kod/docker-compose.yml"


def mv(new, old, changes=0):
    return {"filename": new, "status": "renamed", "previous_filename": old, "changes": changes}


CASES = [
    [mv(NEW, OLD)],
    [mv(".ai/modules/filebrowser/kod/x.md", "deploy/filebrowser/x.md")],
    [mv(NEW, OLD, changes=2)],
    [mv(".ai/modules/filebrowser/kod/x.yml", "deploy/other/x.yml")],
    [mv(".ai/modules/immich/kod/ts-config/serve.json", "deploy/immich/ts-config/serve.json")],
    [mv(".ai/modules/pve-op/kod/x", "deploy/pve-op/x")],
    [mv(".ai/modules/filebrowser/kod/x", "nieznane/x")],
    [mv("scripts/y.py", "scripts/x.py")],
    [mv(NEW, OLD), {"filename": "docs/x.md", "status": "modified", "changes": 1}],
]


class PureStackMove(unittest.TestCase):
    def test_pure_stack_move_passes_as_class_b(self):  # HOM-1278 A1
        files = [mv(NEW, OLD)]
        self.assertEqual(am.file_reasons(files), [])
        self.assertEqual(am.pr_class(files), "B")

    def test_rename_from_class_c_or_unlisted_or_edited_still_blocks(self):  # HOM-1278 A2
        for files in CASES[2:8]:
            with self.subTest(files=files):
                self.assertTrue(am.file_reasons(files))

    def test_automerge_agrees_with_pr_etykiety_klasa(self):  # HOM-1278 A3
        for files in CASES:
            with self.subTest(files=files):
                self.assertEqual(not am.file_reasons(files), pe.klasa(files) != "C")


if __name__ == "__main__":
    unittest.main()
