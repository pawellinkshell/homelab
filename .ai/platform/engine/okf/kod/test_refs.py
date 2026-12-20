#!/usr/bin/env python3
"""Tests for .ai/platform/engine/okf/kod/refs.py: the anchor @/ and the id okf:<root>/<path> (HOM-892)."""
import os
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import refs  # noqa: E402


class Refs(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.root)

    def write(self, rel, text="x\n"):
        path = os.path.join(self.root, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)

    def test_anchor_resolves_from_nearest_card_ancestor(self):
        # HOM-892 A1
        self.write("modules/m/card.md")
        self.write("modules/m/skills/s/SKILL.md", "[d](@/deploy/DEPLOY.md)\n")
        self.assertEqual(refs.resolve_anchor("modules/m/skills/s/SKILL.md", "@/deploy/DEPLOY.md", self.root),
                         ("modules/m/deploy/DEPLOY.md", None))
        # the file's own directory counts, a fragment is dropped
        self.assertEqual(refs.resolve_anchor("modules/m/card.md", "@/agent/agent.yaml#x", self.root),
                         ("modules/m/agent/agent.yaml", None))

    def test_anchor_without_card_ancestor_is_an_error(self):
        # HOM-892 A2 (resolver level)
        self.write("modules/m/notes.md")
        path, err = refs.resolve_anchor("modules/m/notes.md", "@/x.md", self.root)
        self.assertIsNone(path)
        self.assertIn("card.md", err)

    def test_anchor_cannot_leave_its_unit(self):
        self.write("modules/m/card.md")
        path, err = refs.resolve_anchor("modules/m/card.md", "@/../n/card.md", self.root)
        self.assertIsNone(path)
        self.assertIsNotNone(err)

    def test_okf_id(self):
        # HOM-892 A3 (resolver level): neither, one form, both forms
        path, err = refs.resolve_okf_id("okf:platform/secrets", self.root)
        self.assertIsNone(path)
        self.assertIn("no card", err)
        self.write(".ai/platform/secrets.md")
        self.assertEqual(refs.resolve_okf_id("okf:platform/secrets", self.root), (".ai/platform/secrets.md", None))
        self.write(".ai/platform/secrets/card.md")
        path, err = refs.resolve_okf_id("okf:platform/secrets#a", self.root)
        self.assertIsNone(path)
        self.assertIn("both", err)
        self.write(".ai/infra/nodes/pve/card.md")
        self.assertEqual(refs.resolve_okf_id("okf:infra/nodes/pve", self.root), (".ai/infra/nodes/pve/card.md", None))

    def test_okf_id_needs_a_known_root(self):
        for bad in ("okf:okf/secrets", "okf:platform", "okf:platform/", "okf:modules/../x"):
            self.assertIsNotNone(refs.resolve_okf_id(bad, self.root)[1], bad)

    def test_bare_tier_0_root_id(self):
        # HOM-904 A2 (resolver level): okf:infra / okf:platform name the root card
        self.assertIn("no card", refs.resolve_okf_id("okf:infra", self.root)[1])
        self.write(".ai/infra/card.md")
        self.write(".ai/platform/card.md")
        self.write(".ai/domains/card.md")
        self.assertEqual(refs.resolve_okf_id("okf:infra", self.root), (".ai/infra/card.md", None))
        self.assertEqual(refs.resolve_okf_id("okf:platform#x", self.root), (".ai/platform/card.md", None))
        self.assertIsNotNone(refs.resolve_okf_id("okf:domains", self.root)[1])

    def test_is_ref_and_dispatch(self):
        self.assertTrue(refs.is_ref("@/a.md") and refs.is_ref("okf:infra/x"))
        self.assertFalse(refs.is_ref("a.md") or refs.is_ref("https://x") or refs.is_ref("/okf/a.md"))
        self.write(".ai/modules/m/card.md")
        self.assertEqual(refs.resolve_ref(".ai/modules/m/card.md", "okf:modules/m", self.root),
                         (".ai/modules/m/card.md", None))
        self.assertEqual(refs.resolve_ref(".ai/modules/m/card.md", "@/x.md", self.root), (".ai/modules/m/x.md", None))


if __name__ == "__main__":
    unittest.main()
