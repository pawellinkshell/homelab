#!/usr/bin/env python3
"""HOM-723 A4: the README command that prunes user settings removes only the shared keys."""
import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path

REPO = next(p for p in Path(__file__).resolve().parents if (p / ".ai").is_dir())
README = REPO / ".ai/platform/engine/claude-code/kod/README.md"
SHARED = REPO / ".ai/platform/engine/claude-code/kod/managed-settings.d/10-wspolne.json"
OWN = {
    "theme": "dark",
    "skillOverrides": {"update-config": "name-only", "anthropic-skills:docx": "off"},
    "env": {"HANDOFF_DAILY_LIMIT": "1"},
    "deniedMcpServers": [{"serverName": "own server"}],
}


@unittest.skipUnless(shutil.which("jq"), "jq not installed")
class PrzycinanieUstawienTest(unittest.TestCase):
    def prune(self, settings):
        programs = re.findall(r"jq '\n(.*?)\n' ", README.read_text(), re.S)
        self.assertEqual(len(programs), 1, "README needs exactly one multi-line jq prune command")
        r = subprocess.run(["jq", programs[0]], input=json.dumps(settings),
                           capture_output=True, text=True, timeout=30)
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout)

    def test_only_keys_of_the_shared_file_are_removed(self):
        # built from the shared file, so a key added there must be added to the README command
        mixed = json.loads(json.dumps(OWN))
        for key, value in json.loads(SHARED.read_text()).items():
            if isinstance(value, dict):
                mixed[key] = {**mixed.get(key, {}), **value}
            elif isinstance(value, list):
                mixed[key] = mixed.get(key, []) + value
            else:
                mixed[key] = value
        self.assertEqual(self.prune(mixed), OWN)

    def test_emptied_containers_are_dropped(self):
        self.assertEqual(self.prune({"theme": "dark", **json.loads(SHARED.read_text())}), {"theme": "dark"})
        self.assertEqual(self.prune({"theme": "dark"}), {"theme": "dark"})


if __name__ == "__main__":
    unittest.main()
