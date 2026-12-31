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


def mv(new, old, changes=0, **modes):
    return {"filename": new, "status": "renamed", "previous_filename": old, "changes": changes, **modes}


CASES = [
    [mv(NEW, OLD)],
    [mv(".ai/modules/filebrowser/kod/x.md", "deploy/filebrowser/x.md")],
    [mv(NEW, OLD, changes=2)],
    [mv(".ai/modules/filebrowser/kod/x.yml", "deploy/other/x.yml")],
    [mv(".ai/modules/immich/kod/ts-config/serve.json", "deploy/immich/ts-config/serve.json")],
    [mv(".ai/modules/pve-op/kod/x", "deploy/pve-op/x")],
    [mv(".ai/modules/filebrowser/kod/x", "nieznane/x")],
    [mv("scripts/y.py", "scripts/x.py")],
    [mv(NEW, OLD), {"filename": ".ai/okf/x.md", "status": "modified", "changes": 1}],
    [mv(NEW, OLD, previous_mode="100644", mode="100644")],
    [mv(NEW, OLD, previous_mode="100644", mode="100755")],  # HOM-1290: same blob, +x
    [mv(NEW, OLD, previous_mode="100644", mode=None)],      # HOM-1290: mode unreadable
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


class DomainMove(unittest.TestCase):
    """HOM-2177 A1: the kod/ of a domain is a stack home like the other roots."""
    NEW = ".ai/domains/filebrowser/kod/docker-compose.yml"

    def test_a1_kod_re_covers_domain_code(self):
        self.assertEqual(am.KOD_RE.match(self.NEW).group(1), "filebrowser")
        self.assertIsNone(am.KOD_RE.match(".ai/domains/filebrowser/card.md"))
        self.assertIsNone(am.KOD_RE.match(".ai/domains/_spiecie/filebrowser/docker-compose.yml"))

    def test_a1_pure_move_to_domain_code_is_class_b(self):
        files = [mv(self.NEW, OLD)]
        self.assertEqual(am.file_reasons(files), [])
        self.assertEqual((am.pr_class(files), pe.klasa(files)), ("B", "B"))

    def test_a1_other_stack_edit_or_mode_change_still_blocks(self):
        for f in (mv(self.NEW, "deploy/other/docker-compose.yml"), mv(self.NEW, OLD, changes=2),
                  mv(self.NEW, OLD, previous_mode="100644", mode="100755")):
            with self.subTest(f=f):
                self.assertFalse(am.stack_move(f))
                self.assertTrue(am.file_reasons([f]))


class ModeChange(unittest.TestCase):
    """HOM-1290: a rename with the same blob but another file mode is no clean stack move."""

    def test_a1_mode_change_is_no_stack_move(self):
        self.assertTrue(am.stack_move(CASES[9][0]))
        for files in CASES[10:]:
            with self.subTest(files=files):
                self.assertFalse(am.stack_move(files[0]))
                self.assertIn("rename away (owner only): " + OLD, am.file_reasons(files))

    def test_a3_pr_etykiety_klasa_same_rule(self):
        self.assertEqual(pe.klasa(CASES[9]), "B")
        self.assertEqual(pe.klasa(CASES[10]), "C")
        self.assertEqual(pe.klasa(CASES[11]), "C")

    def test_add_modes_from_trees(self):
        calls = []
        trees = {"mb": {"truncated": False, "tree": [{"path": OLD, "mode": "100644"}]},
                 "head": {"truncated": False, "tree": [{"path": NEW, "mode": "100755"}]}}

        def api(path):
            calls.append(path)
            if path.startswith("repos/{owner}/{repo}/compare/"):
                return {"merge_base_commit": {"sha": "mb"}}
            return trees[path.split("/git/trees/")[1].split("?")[0]]
        other = {"filename": ".ai/okf/x.md", "status": "modified", "changes": 1}
        files = am.add_modes([mv(NEW, OLD), other], "base", "head", api)
        self.assertEqual((files[0]["previous_mode"], files[0]["mode"]), ("100644", "100755"))
        self.assertNotIn("mode", files[1])
        self.assertEqual(len(calls), 3)
        self.assertEqual(am.add_modes([other], "base", "head", api), [other])
        self.assertEqual(len(calls), 3)  # no move candidate: no API call
        trees["head"]["truncated"] = True
        self.assertIsNone(am.add_modes([mv(NEW, OLD)], "base", "head", api)[0]["mode"])

        def broken(path):
            raise RuntimeError("gh api: HTTP 502")
        self.assertIsNone(am.add_modes([mv(NEW, OLD)], "base", "head", broken)[0]["previous_mode"])


if __name__ == "__main__":
    unittest.main()
