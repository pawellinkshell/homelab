#!/usr/bin/env python3
"""deploy/smoke installs copies of scripts/smoke; they must not drift (HOM-174)."""
import json
import os
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, "..", "..", "scripts", "smoke")


class Copies(unittest.TestCase):
    def test_copies_match_scripts_smoke(self):
        for name in ("smoke.py", "smoke.json"):
            with open(os.path.join(HERE, name), "rb") as a, open(os.path.join(SRC, name), "rb") as b:
                self.assertEqual(a.read(), b.read(), f"cp scripts/smoke/{name} deploy/smoke/")

    def test_manifest_installs_every_file_and_writes_the_tile_file(self):
        with open(os.path.join(HERE, "manifest.json"), encoding="utf-8") as f:
            m = json.load(f)
        self.assertEqual(m["targets"], ["103"])
        srcs = {x["src"] for x in m["files"]}
        self.assertEqual(srcs, {"smoke.py", "smoke.json", "homelab-smoke.service", "homelab-smoke.timer"})
        with open(os.path.join(HERE, "homelab-smoke.service"), encoding="utf-8") as f:
            unit = f.read()
        self.assertIn("--zapisz /var/lib/claude-usage/smoke.json", unit)
        self.assertIn("User=claude", unit)


if __name__ == "__main__":
    unittest.main()
