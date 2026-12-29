#!/usr/bin/env python3
"""Tests for check_manifests.py: a stack under .ai/modules/<x>/kod/ (D12) is checked like deploy/<x>/ (HOM-1254)."""
import contextlib
import io
import os
import shutil
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import check_manifests as cm  # noqa: E402


class ModuleCode(unittest.TestCase):
    def run_in(self, stack_dir, drop=None):
        root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, root)
        pve_op = os.path.join(".ai", "platform", "services", "pve-op", "kod")
        os.makedirs(os.path.join(root, pve_op))
        shutil.copy(os.path.join(cm.ROOT, pve_op, "policy.toml"), os.path.join(root, pve_op))
        shutil.copytree(os.path.join(cm.ROOT, ".ai", "modules", "wymiana", "kod"), os.path.join(root, stack_dir))
        if drop:
            os.remove(os.path.join(root, stack_dir, drop))
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            rc = cm.main(root)
        return rc, out.getvalue().splitlines()

    def test_manifest_in_module_code_is_checked(self):
        # A2: zakładając manifest w .ai/modules/<x>/kod/, wtedy walidowany jak w deploy/<x>/
        _, lines = self.run_in(".ai/modules/wymiana/kod")
        self.assertIn("OK   .ai/modules/wymiana/kod/manifest.json: 2 file(s) -> 101:/opt/wymiana", lines)
        self.assertFalse([x for x in lines if x.startswith("FAIL") and "wymiana" in x], lines)

    def test_manifest_in_infra_code_is_checked(self):
        # HOM-1678 A1: zakładając manifest w .ai/infra/compute/<x>/kod/, wtedy komponent <x> jest obecny
        rc, lines = self.run_in(".ai/infra/compute/wymiana/kod")
        self.assertIn("OK   .ai/infra/compute/wymiana/kod/manifest.json: 2 file(s) -> 101:/opt/wymiana", lines)
        self.assertFalse([x for x in lines if x.startswith("FAIL") and "wymiana" in x], lines)

    def test_missing_src_in_module_code_fails(self):
        rc, lines = self.run_in(".ai/modules/wymiana/kod", drop="docker-compose.yml")
        self.assertEqual(rc, 1)
        self.assertIn("FAIL .ai/modules/wymiana/kod/manifest.json: src docker-compose.yml is not a regular file "
                      "in .ai/modules/wymiana/kod/", lines)


class Copies(unittest.TestCase):
    def run_with(self, *bodies):
        # HOM-2121: zakładając grupę kopii z COPIES, gdy treści się różnią, wtedy FAIL z listą plików
        root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, root)
        pve_op = os.path.join(".ai", "platform", "services", "pve-op", "kod")
        os.makedirs(os.path.join(root, pve_op))
        with open(os.path.join(root, pve_op, "policy.toml"), "w", encoding="utf-8") as f:
            f.write("")
        group = ("a/x.py", "b/x.py")
        for path, body in zip(group, bodies):
            os.makedirs(os.path.join(root, os.path.dirname(path)), exist_ok=True)
            with open(os.path.join(root, path), "wb") as f:
                f.write(body)
        out = io.StringIO()
        old, cm.COPIES = cm.COPIES, [group]
        try:
            with contextlib.redirect_stdout(out):
                rc = cm.main(root)
        finally:
            cm.COPIES = old
        return rc, out.getvalue().splitlines()

    def test_different_copies_fail(self):
        rc, lines = self.run_with(b"1\n", b"2\n")
        self.assertEqual(rc, 1)
        self.assertIn("FAIL copies differ, edit one and copy it over the others: a/x.py, b/x.py", lines)

    def test_identical_or_missing_copies_pass(self):
        self.assertEqual(self.run_with(b"1\n", b"1\n")[0], 0)
        self.assertEqual(self.run_with(b"1\n")[0], 0)

    def test_repo_copies_are_listed(self):
        for group in cm.COPIES:
            for path in group:
                self.assertTrue(os.path.isfile(os.path.join(cm.ROOT, path)), path)


if __name__ == "__main__":
    unittest.main()
