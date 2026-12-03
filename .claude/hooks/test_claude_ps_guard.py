#!/usr/bin/env python3
"""Tests for claude-ps-guard.py and claude-path.py (HOM-346). Run: python3 .claude/hooks/test_claude_ps_guard.py"""
import json
import os
import subprocess
import sys
import tempfile
import unittest
import atexit
import shutil


def _mkdtemp():  # HOM-848: a temp dir of this test module, removed when the process exits
    d = tempfile.mkdtemp()
    atexit.register(shutil.rmtree, d, True)
    return d


D = os.path.dirname(os.path.abspath(__file__))
GUARD = os.path.join(D, "claude-ps-guard.py")
PATHH = os.path.join(D, "claude-path.py")


def run(script, stdin="", env=None):
    return subprocess.run([sys.executable, script], input=stdin, capture_output=True, text=True,
                          env=env or os.environ)


def bash(cmd):
    return json.dumps({"tool_name": "Bash", "tool_input": {"command": cmd}})


class GuardTest(unittest.TestCase):
    def denied(self, cmd):
        r = run(GUARD, bash(cmd))
        self.assertEqual(r.returncode, 0)
        if not r.stdout:
            return False
        out = json.loads(r.stdout)["hookSpecificOutput"]
        self.assertEqual(out["permissionDecision"], "deny")
        self.assertIn("sesje-stan", out["permissionDecisionReason"])
        self.assertIn("claude agents", out["permissionDecisionReason"])
        return True

    def test_denied(self):
        for c in ["claude ps", "claude -p ps", "claude -p 'ps'", "claude --print ps", "~/.local/bin/claude ps",
                  "cd /x && claude ps", "echo a; claude -p ps | head", "claude ps\n", "x=$(claude ps)",
                  "gh pr edit 1 --body \"see `claude ps`\"", "echo \"$(claude ps)\"",
                  "cat <<EOF\nrun `claude ps`\nEOF", "cat <<EOF\nrun $(claude -p ps)\nEOF"]:
            self.assertTrue(self.denied(c), c)

    def test_allowed(self):
        for c in ["claude agents", "claude agents --json", "claude -p 'list the ps output'", "ls",
                  "echo claude ps", "ps aux | grep claude", "claude logs abc", "claude psx", "claude --bg ps-tool",
                  "git commit -m 'Deny `claude ps` and `claude -p ps`'",
                  "gh pr edit 1 --body 'Hook for `claude ps`; (claude ps) too'",
                  "echo \"claude ps in text\"",
                  "cat > f <<'EOF'\nuse `claude ps` or (claude ps)\nEOF\nls"]:
            self.assertFalse(self.denied(c), c)

    def test_bad_input_passes(self):
        for s in ["", "not json", "{}", json.dumps({"tool_input": None})]:
            r = run(GUARD, s)
            self.assertEqual((r.returncode, r.stdout), (0, ""))

    def test_non_bash_tool(self):
        r = run(GUARD, json.dumps({"tool_name": "Read", "tool_input": {"command": "claude ps"}}))
        self.assertEqual(r.stdout, "")


class PathTest(unittest.TestCase):
    def setUp(self):
        self.tmp = _mkdtemp()
        os.makedirs(os.path.join(self.tmp, ".local/bin"))
        self.envf = os.path.join(self.tmp, "env")
        self.env = {"HOME": self.tmp, "PATH": "/nonexistent", "CLAUDE_ENV_FILE": self.envf}

    def test_adds_path(self):
        c = os.path.join(self.tmp, ".local/bin/claude")
        with open(c, "w") as f:
            f.write("#!/bin/sh\n")
        os.chmod(c, 0o755)
        run(PATHH, env=self.env)
        with open(self.envf) as f:
            self.assertIn(".local/bin", f.read())

    def test_no_binary_no_write(self):
        run(PATHH, env=self.env)
        self.assertFalse(os.path.exists(self.envf))

    def test_no_env_file(self):
        env = dict(self.env)
        del env["CLAUDE_ENV_FILE"]
        self.assertEqual(run(PATHH, env=env).returncode, 0)


if __name__ == "__main__":
    unittest.main()
