#!/usr/bin/env python3
"""Tests for .ai/platform/engine/okf/kod/warstwy.py: an update card reaches one layer (HOM-1719, A3 of HOM-1660)."""
import json
import os
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import warstwy  # noqa: E402

MAP = {"deploy": {"smoke": {"unit": "platform/services/smoke"}, "iphone-kopia": {"unit": "split"}},
       "scripts": {"audyt": {"unit": "modules/homepage"}, "orca": {"unit": "platform/engine/orca"}}}


class Warstwy(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.root)
        self.write(warstwy.MAP, json.dumps(MAP))

    def write(self, rel, text):
        path = os.path.join(self.root, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)

    def card(self, rel, refs):
        self.write(rel, f"---\ntype: Module\ndescription: x\ncode_refs: [{', '.join(refs)}]\n---\n# x\n")

    def test_update_card_over_two_layers_fails(self):
        self.card(".ai/platform/services/updates/card.md",
                  [".ai/infra/updates/uu/kod/**", ".ai/modules/wud/kod/**"])
        found = warstwy.problems(self.root)
        self.assertEqual(len(found), 1)
        self.assertIn("infra, modules", found[0])

    def test_layer_from_unit_map_and_renovate(self):
        self.card(".ai/okf/updates.md", ["renovate.json", "scripts/audyt/x.py"])
        self.assertIn("modules, platform", warstwy.problems(self.root)[0])
        self.assertEqual(warstwy.layer(".ai/platform/engine/orca/kod/x", MAP), "engine")
        self.assertIsNone(warstwy.layer("deploy/iphone-kopia/ct/setup.sh", MAP))

    def test_one_layer_own_folder_and_other_topics_pass(self):
        self.card(".ai/platform/services/update-report/agent/card.md",
                  [".ai/infra/updates/update-report/kod/**",
                   ".ai/platform/services/update-report/agent/agent.yaml"])
        self.card(".ai/okf/smoke.md", [".ai/infra/x/kod/a", ".ai/modules/y/kod/b"])
        self.card(".ai/platform/standards/updates/card.md", ["docs/aktualizacje.md"])
        self.assertEqual(warstwy.problems(self.root), [])

    def test_exception_list_skips_card(self):
        self.card(".ai/okf/updates-tools.md", [".ai/platform/services/smoke/kod/a", "scripts/audyt/b"])
        old = dict(warstwy.WYJATKI)
        self.addCleanup(lambda: (warstwy.WYJATKI.clear(), warstwy.WYJATKI.update(old)))
        warstwy.WYJATKI[".ai/okf/updates-tools.md"] = "HOM-1"
        self.assertEqual(warstwy.problems(self.root), [])

    def test_repo_has_no_update_card_over_two_layers(self):
        """A3: no card in the repo describes updates of more than one layer."""
        self.assertEqual(warstwy.problems(), [])
        for rel, issue in warstwy.WYJATKI.items():
            self.assertRegex(issue, r"^HOM-\d+$", rel)
            self.assertTrue(os.path.exists(os.path.join(warstwy.ROOT, rel)), f"{rel}: drop it from WYJATKI")


if __name__ == "__main__":
    unittest.main()
