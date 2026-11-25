#!/usr/bin/env python3
"""Tests for .claude/hooks/pr-etykiety.py (HOM-462)."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HOOK = Path(__file__).resolve().parent / "pr-etykiety.py"


class Hook(unittest.TestCase):
    def run_hook(self, cmd, stdout, tool="Bash"):
        with tempfile.TemporaryDirectory() as d:
            mark = Path(d) / "called"
            fake = Path(d) / "fake"
            fake.write_text("import sys, pathlib\npathlib.Path(%r).write_text(' '.join(sys.argv[1:]))\n" % str(mark))
            env = {k: v for k, v in os.environ.items() if not k.startswith("CEZ_")}
            env["PR_ETYKIETY_BIN"] = str(fake)
            data = {"tool_name": tool, "tool_input": {"command": cmd},
                    "tool_response": {"stdout": stdout, "stderr": ""}}
            r = subprocess.run([sys.executable, str(HOOK)], input=json.dumps(data), text=True,
                               capture_output=True, env=env, timeout=20)
            for _ in range(50):
                if mark.exists():
                    break
                subprocess.run(["sleep", "0.1"])
            return r.stdout, (mark.read_text() if mark.exists() else None)

    def test_labels_new_pr(self):
        out, called = self.run_hook('gh pr create --title "x" --body-file /tmp/b',
                                    "https://github.com/o/r/pull/482\n")
        self.assertEqual(called, "482")
        self.assertIn("PR #482", json.loads(out)["hookSpecificOutput"]["additionalContext"])

    def test_ignores_other_commands(self):
        out, called = self.run_hook("gh pr view 482", "https://github.com/o/r/pull/482\n")
        self.assertEqual((out, called), ("", None))

    def test_pr_utworz_labels(self):
        """HOM-645: pr-utworz creates the PR; --dry-run and --edytuj create none."""
        url = "https://github.com/o/r/pull/695\n"
        _, called = self.run_hook('scripts/agent/pr-utworz --issue HOM-1 --tytul "x" --zmiany z', url)
        self.assertEqual(called, "695")
        for flag in ("--dry-run", "--edytuj 695"):
            out, called = self.run_hook('scripts/agent/pr-utworz %s --issue HOM-1 --tytul x' % flag, url)
            self.assertEqual((out, called), ("", None), flag)

    def test_no_url_no_call(self):
        out, called = self.run_hook("gh pr create --fill", "error: no commits\n")
        self.assertEqual((out, called), ("", None))


if __name__ == "__main__":
    unittest.main()
