#!/usr/bin/env python3
"""The CT 104 tile's Homepage group is named after Orca, not Cezar (HOM-1118, A1).

Run: python3 .ai/modules/homepage/kod/hoststats/test_grupa_orca.py (needs PyYAML; skipped without it).
"""
import os
import unittest

try:
    import yaml
except ImportError:  # CT 103 has no PyYAML; CI has it
    yaml = None

CONFIG = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "config")


def load(name):
    with open(os.path.join(CONFIG, name), encoding="utf-8") as f:
        return yaml.safe_load(f)


@unittest.skipIf(yaml is None, "no PyYAML")
class Groups(unittest.TestCase):
    def test_orca_tile_group_renamed_in_both_files(self):
        services = {name: entries for group in load("services.yaml") for name, entries in group.items()}
        layout = load("settings.yaml")["layout"]
        self.assertEqual([g for g in [*services, *layout] if "Cezar" in g], [])
        orca = [g for g, entries in services.items() if any("Orca (CT 104)" in e for e in entries or [])]
        self.assertEqual(orca, ["Orca i CI"])
        self.assertIn("Orca i CI", layout)


if __name__ == "__main__":
    unittest.main()
