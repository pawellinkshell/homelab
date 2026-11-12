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
  agents) cat "$FAKE_AGENTS" 2>/dev/null || echo "[]" ;;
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
                    "FAKE_ARGS": str(self.tmp / "args"),
                    "FAKE_AGENTS": str(self.tmp / "agents.json"),
                    "HANDOFF_USAGE_FILE": str(self.tmp / "usage.json"),
                    "CLAUDE_CODE_SESSION_ID": "me000000-0000"}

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

    def test_opus_by_default(self):
        # HOM-178: never rely on the CLI default model
        self.run_h("Continue HOM-82: PR 2 deploy manifests")
        self.assertIn("--model opus", (self.tmp / "args").read_text())
        self.assertEqual(self.log()[0]["model"], "opus")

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

    def agents(self, *rows):
        (self.tmp / "agents.json").write_text(json.dumps(list(rows)))

    def test_one_background_session_at_a_time(self):
        self.assertEqual(self.run_h("Continue HOM-82: PR 2 deploy manifests").returncode, 0)
        self.agents({"id": "abc123", "sessionId": "abc123-1", "kind": "background", "state": "working"})
        r = self.run_h("Continue HOM-83: next unit of work here")
        self.assertEqual(r.returncode, 6)
        self.assertIn("abc123", r.stderr)
        # blocked counts too; idle or done does not
        self.agents({"id": "abc123", "sessionId": "abc123-1", "kind": "background", "state": "blocked"})
        self.assertEqual(self.run_h("--check").returncode, 6)
        self.agents({"id": "abc123", "sessionId": "abc123-1", "kind": "background", "state": "done"})
        self.assertEqual(self.run_h("--check").returncode, 0)
        # the calling session itself never blocks its own handoff
        self.agents({"id": "abc123", "sessionId": "me000000-0000-x", "kind": "background", "state": "working"})
        self.assertEqual(self.run_h("--check").returncode, 0)
        # sessions not started by handoff are ignored
        self.agents({"id": "zzz999", "sessionId": "zzz", "kind": "background", "state": "working"})
        self.assertEqual(self.run_h("--check").returncode, 0)

    def test_broken_agents_output_does_not_block(self):
        self.assertEqual(self.run_h("Continue HOM-82: PR 2 deploy manifests").returncode, 0)
        (self.tmp / "agents.json").write_text("not json")
        self.assertEqual(self.run_h("--check").returncode, 0)
        (self.tmp / "agents.json").write_text("null")
        self.assertEqual(self.run_h("--check").returncode, 0)
        (self.tmp / "usage.json").write_text(json.dumps({"limit_5h": 91}))
        self.assertEqual(self.run_h("--check").returncode, 0)

    def test_five_hour_limit(self):
        u = self.tmp / "usage.json"
        u.write_text(json.dumps({"limit_5h": "91% · odnowienie 21:10"}))
        r = self.run_h("Continue HOM-82: PR 2 deploy manifests")
        self.assertEqual(r.returncode, 7)
        self.assertIn("91%", r.stderr)
        u.write_text(json.dumps({"limit_5h": "40% · odnowienie 21:10"}))
        self.assertEqual(self.run_h("--check").returncode, 0)
        u.write_text(json.dumps({"limit_5h": "brak danych"}))
        self.assertEqual(self.run_h("--check").returncode, 0)
        u.write_text(json.dumps({"limit_5h": "99%"}))
        old = 1_000_000_000
        os.utime(u, (old, old))  # stale file is ignored
        self.assertEqual(self.run_h("--check").returncode, 0)

    def test_check_ok(self):
        r = self.run_h("--check")
        self.assertEqual(r.returncode, 0)
        self.assertIn("0/2", r.stdout)


if __name__ == "__main__":
    unittest.main()
