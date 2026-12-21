#!/usr/bin/env python3
"""HOM-587: the four smoke units share one allow list of ~/.config/homelab/ secrets."""
import os
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
UNITS = ("homelab-renowacja", "homelab-smoke", "homelab-drift", "homelab-sprzatanie")
KEYS = ("TemporaryFileSystem=", "BindReadOnlyPaths=")


def secret_lines(name):
    with open(os.path.join(HERE, name + ".service"), encoding="utf-8") as f:
        return [l.strip() for l in f if l.startswith(KEYS)]


class AllowList(unittest.TestCase):
    def test_units_share_allow_list(self):
        first = secret_lines(UNITS[0])
        self.assertIn("TemporaryFileSystem=/home/claude/.config/homelab:ro", first)
        self.assertTrue(any(l.startswith("BindReadOnlyPaths=") for l in first))
        # HOM-642 A4: the login tests read ~/.config/homelab/e2e/<app>.haslo
        binds = " ".join(l for l in first if l.startswith("BindReadOnlyPaths=")).split()
        self.assertIn("-/home/claude/.config/homelab/e2e", binds)
        for name in UNITS[1:]:
            self.assertEqual(secret_lines(name), first, name)

    def test_no_deny_list(self):
        for name in UNITS:
            with open(os.path.join(HERE, name + ".service"), encoding="utf-8") as f:
                self.assertNotIn("InaccessiblePaths=", f.read(), name)


if __name__ == "__main__":
    unittest.main()
