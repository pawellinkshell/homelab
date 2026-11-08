#!/usr/bin/env python3
"""Tests for scripts/agent/handoff with a fake `claude` binary (HOM-85)."""
import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

HANDOFF = Path(__file__).with_name("handoff")

FAKE_CLAUDE = """#!/bin/sh
case "$1" in
  --bg) echo "$@" >> "$FAKE_ARGS"; [ -n "$FAKE_FAIL" ] && exit 1; echo "backgrounded · abc123" ;;
  logs) printf '\\033[38m/rc active\\033[39m https://claude.ai/code/session_01XYZ\\n' ;;
esac
"""


class HandoffTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        fake = self.tmp / "claude"
        fake.write_text(FAKE_CLAUDE)
        fake.chmod(0o755)
        self.env = {**os.environ,
                    "HANDOFF_CLAUDE": str(fake),
                    "HANDOFF_DISABLED_FILE": str(self.tmp / "disabled"),
                    "HANDOFF_LOG": str(self.tmp / "log.jsonl"),
                    "HANDOFF_DAILY_LIMIT": "2",
                    "FAKE_ARGS": str(self.tmp / "args")}

    def run_h(self, *args, **env):
        return subprocess.run([str(HANDOFF), *args], capture_output=True, text=True,
                              env={**self.env, **env})

    def log(self):
        p = self.tmp / "log.jsonl"
        return [json.loads(l) for l in p.read_text().splitlines()] if p.exists() else []

    def test_starts_session_and_logs_url(self):
        r = self.run_h("--issue", "HOM-82", "Continue HOM-82: PR 2 deploy manifests")
        self.assertEqual(r.returncode, 0, r.stderr)
        out = json.loads(r.stdout)
        self.assertEqual(out["id"], "abc123")
        self.assertEqual(out["url"], "https://claude.ai/code/session_01XYZ")
        self.assertTrue(out["name"].startswith("homelab-hom-82-"))
        args = (self.tmp / "args").read_text()
        self.assertIn("--remote-control", args)
        self.assertIn("--permission-mode auto", args)
        self.assertIn("HOM-85", args)  # preamble
        self.assertEqual(self.log()[0]["result"], "started")

    def test_model_flag(self):
        r = self.run_h("--model", "sonnet", "Continue HOM-95: docs page for model routing")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("--model sonnet", (self.tmp / "args").read_text())
        self.assertEqual(self.log()[0]["model"], "sonnet")
        r = self.run_h("--model", "gpt", "Continue HOM-95: docs page for model routing")
        self.assertEqual(r.returncode, 2)

    def test_no_model_flag_by_default(self):
        self.run_h("Continue HOM-82: PR 2 deploy manifests")
        self.assertNotIn("--model", (self.tmp / "args").read_text())

    def test_kill_switch(self):
        (self.tmp / "disabled").touch()
        r = self.run_h("Continue HOM-82: PR 2 deploy manifests")
        self.assertEqual(r.returncode, 3)
        self.assertFalse((self.tmp / "args").exists())

    def test_daily_limit(self):
        for _ in range(2):
            self.assertEqual(self.run_h("Continue HOM-82: PR 2 deploy manifests").returncode, 0)
        r = self.run_h("Continue HOM-82: PR 2 deploy manifests")
        self.assertEqual(r.returncode, 4)
        self.assertEqual(self.run_h("--check").returncode, 4)

    def test_bad_input(self):
        self.assertEqual(self.run_h("too short").returncode, 2)
        self.assertEqual(self.run_h("--issue", "rm -rf /", "Continue HOM-82: PR 2 deploy").returncode, 2)
        self.assertFalse((self.tmp / "args").exists())

    def test_failed_start_not_counted(self):
        r = self.run_h("Continue HOM-82: PR 2 deploy manifests", FAKE_FAIL="1")
        self.assertEqual(r.returncode, 5)
        self.assertEqual(self.log()[0]["result"], "failed")
        self.assertEqual(self.run_h("--check").returncode, 0)

    def test_check_ok(self):
        r = self.run_h("--check")
        self.assertEqual(r.returncode, 0)
        self.assertIn("0/2", r.stdout)


if __name__ == "__main__":
    unittest.main()
