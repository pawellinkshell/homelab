#!/usr/bin/env python3
"""Tests for ct104-codex.py (HOM-1125, HOM-1046 A1). Run: python3 .claude/hooks/test_ct104_codex.py"""
import json
import os
import subprocess
import sys
import unittest

HOOK = os.path.join(os.path.dirname(os.path.abspath(__file__)), "ct104-codex.py")


def decision(cmd, tool="Bash"):
    r = subprocess.run([sys.executable, HOOK], capture_output=True, text=True,
                       input=json.dumps({"tool_name": tool, "tool_input": {"command": cmd}}))
    if r.returncode != 0 or not r.stdout.strip():
        return None
    return json.loads(r.stdout)["hookSpecificOutput"]


class Ct104CodexTest(unittest.TestCase):
    # HOM-1125 A1: a laptop command aimed at CT 104 that names .codex is denied, citing HOM-1046.
    def test_ct104_command_naming_codex_is_denied(self):
        for tool, cmd in [("Bash", "ssh ct104-orca 'ls ~/.codex'"),
                          ("PowerShell", "ssh ct104-orca 'ls ~/.codex'"),
                          ("Bash", "scp ct104-orca:.codex/config.toml /tmp/"),
                          ("Bash", "ssh dev@cezar.home cat /home/dev/.codex/auth.json"),
                          ("Bash", "ssh 192.168.51.16 'ls -la ~/.codex/'")]:
            out = decision(cmd, tool)
            self.assertIsNotNone(out, cmd)
            self.assertEqual(out["permissionDecision"], "deny", cmd)
            self.assertIn("HOM-1046", out["permissionDecisionReason"])

    def test_other_commands_pass(self):
        for cmd in ["ssh ct104-orca 'ls ~/orca-dev-1'", "ls ~/.codex", "codex login status",
                    "ssh ct103-orca 'cd ~/homelab && git log -1'", "ssh ct104-orca 'cat ~/.codexrc-notes'",
                    "ssh 192.168.51.160 'ls ~/.codex'"]:
            self.assertIsNone(decision(cmd), cmd)

    def test_other_tools_and_bad_input_pass(self):
        r = subprocess.run([sys.executable, HOOK], input="not json", capture_output=True, text=True)
        self.assertEqual((r.returncode, r.stdout), (0, ""))
        self.assertIsNone(decision("ssh ct104-orca 'ls ~/.codex'", tool="Read"))


if __name__ == "__main__":
    unittest.main()
