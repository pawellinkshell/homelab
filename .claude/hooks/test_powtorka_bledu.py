#!/usr/bin/env python3
"""Tests for .claude/hooks/powtorka-bledu.py (HOM-525, Clean Agent M7)."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HOOK = Path(__file__).resolve().parent / "powtorka-bledu.py"


class Hook(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.state = os.path.join(self.tmp.name, "state")
        self.repo = os.path.join(self.tmp.name, "repo")
        os.makedirs(self.repo)
        for args in (["init", "-q"], ["config", "user.email", "t@t"], ["config", "user.name", "t"]):
            subprocess.run(["git", "-C", self.repo, *args], check=True)
        Path(self.repo, "a.txt").write_text("1\n")
        subprocess.run(["git", "-C", self.repo, "add", "."], check=True)
        subprocess.run(["git", "-C", self.repo, "commit", "-qm", "init"], check=True)

    def tearDown(self):
        self.tmp.cleanup()

    def run_hook(self, cmd="pytest -q", error="Exit code 1\nFAILED test_x.py::test_a - AssertionError",
                 session="s1", cwd=None, **extra):
        data = {"session_id": session, "cwd": cwd or self.repo, "hook_event_name": "PostToolUseFailure",
                "tool_name": "Bash", "tool_input": {"command": cmd}, "error": error, "is_interrupt": False}
        data.update(extra)
        env = dict(os.environ, POWTORKA_DIR=self.state)
        r = subprocess.run([sys.executable, str(HOOK)], input=json.dumps(data), text=True,
                           capture_output=True, env=env, timeout=30)
        self.assertEqual(r.returncode, 0, r.stderr)
        if not r.stdout.strip():
            return ""
        out = json.loads(r.stdout)["hookSpecificOutput"]
        self.assertEqual(out["hookEventName"], "PostToolUseFailure")
        return str(out["additionalContext"])

    def test_third_same_error_warns(self):
        self.assertFalse(self.run_hook())
        self.assertFalse(self.run_hook())
        note = self.run_hook()
        self.assertIn("3 times", note)
        self.assertIn("zablokowane", note)
        self.assertIn("4 times", self.run_hook())

    def test_file_change_resets_count(self):
        self.run_hook()
        self.run_hook()
        Path(self.repo, "a.txt").write_text("2\n")
        self.assertFalse(self.run_hook())
        self.assertFalse(self.run_hook())
        self.assertIn("3 times", self.run_hook())

    def test_new_untracked_file_resets_count(self):
        self.run_hook()
        self.run_hook()
        Path(self.repo, "nowy.py").write_text("x = 1\n")
        self.assertFalse(self.run_hook())

    def test_volatile_parts_do_not_change_signature(self):
        self.run_hook(error="Exit code 1\n2026-11-24T01:00:01Z error at /tmp/tmpab12/x pid=123 abc1234def")
        self.run_hook(error="Exit code 1\n2026-11-24T01:05:09Z error at /tmp/tmpzz99/x pid=456 fedc9876abc")
        self.assertTrue(self.run_hook(error="Exit code 1\n2026-11-24T02:00:00Z error at /tmp/q/x pid=7 0123456789"))

    def test_different_errors_counted_apart(self):
        self.run_hook()
        self.run_hook()
        self.assertFalse(self.run_hook(error="Exit code 2\nother failure"))
        self.assertFalse(self.run_hook(cmd="pytest -q tests/b.py"))

    def test_plain_error_with_openssl_or_line_503_not_transient(self):
        err = "Exit code 1\nopenssl: build.py line 503: syntax error"
        self.run_hook(error=err)
        self.run_hook(error=err)
        note = self.run_hook(error=err)
        self.assertIn("3 times", note)
        self.assertNotIn("transient", note)

    def test_http_503_is_transient(self):
        err = "Exit code 22\ncurl: (22) The requested URL returned error: 503"
        for _ in range(3):
            self.assertFalse(self.run_hook(cmd="curl -f x", error=err))
        self.assertIn("transient", self.run_hook(cmd="curl -f x", error=err))

    def test_transient_error_one_retry_free(self):
        err = "Exit code 1\nfatal: unable to access: Could not resolve host: github.com"
        self.assertFalse(self.run_hook(cmd="git push", error=err))
        self.assertFalse(self.run_hook(cmd="git push", error=err))  # the one allowed retry
        self.assertFalse(self.run_hook(cmd="git push", error=err))
        note = self.run_hook(cmd="git push", error=err)
        self.assertIn("transient", note)

    def test_sessions_are_separate(self):
        self.run_hook(session="a")
        self.run_hook(session="a")
        self.assertFalse(self.run_hook(session="b"))

    def test_ignores_interrupt_success_and_other_tools(self):
        for _ in range(4):
            self.assertFalse(self.run_hook(is_interrupt=True))
            self.assertFalse(self.run_hook(error="Exit code 0\n"))
            self.assertFalse(self.run_hook(tool_name="Edit"))
            self.assertFalse(self.run_hook(error="Permission denied by rule"))

    def test_outside_git_still_counts(self):
        plain = os.path.join(self.tmp.name, "plain")
        os.makedirs(plain)
        self.run_hook(cwd=plain)
        self.run_hook(cwd=plain)
        self.assertTrue(self.run_hook(cwd=plain))

    def test_never_blocks_on_bad_input(self):
        env = dict(os.environ, POWTORKA_DIR=self.state)
        r = subprocess.run([sys.executable, str(HOOK)], input="not json", text=True,
                           capture_output=True, env=env, timeout=10)
        self.assertEqual((r.returncode, r.stdout), (0, ""))


if __name__ == "__main__":
    unittest.main()
