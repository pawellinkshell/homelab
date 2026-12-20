#!/usr/bin/env python3
"""Tests for kursor.py (HOM-219): python3 .claude/hooks/test_kursor.py"""
import importlib.util
import json
import os
import subprocess
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("kursor", os.path.join(HERE, "kursor.py"))
k = importlib.util.module_from_spec(spec)
spec.loader.exec_module(k)

NOW = 1_800_000_000.0


class Kursor(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        p = mock.patch.object(k, "STATE_DIR", os.path.join(self.tmp.name, "stan"))
        p.start()
        self.addCleanup(p.stop)
        env = mock.patch.dict(os.environ, {"KURSOR_ALIVE": "100,200"})
        env.start()
        self.addCleanup(env.stop)
        self.repo = os.path.join(self.tmp.name, "repo")
        subprocess.run(["git", "init", "-q", "-b", "pawellinkshell/hom-219-kursor", self.repo], check=True)
        self.transcript = os.path.join(self.tmp.name, "t.jsonl")
        with open(self.transcript, "w") as f:
            for text in ("Pierwszy krok.", "PR #214 jest otwarty. Czekam na CI."):
                f.write(json.dumps({"type": "assistant", "message": {"content": [
                    {"type": "tool_use", "name": "Bash"}, {"type": "text", "text": text}]}}) + "\n")
            f.write(json.dumps({"type": "user", "message": {"content": "assistant"}}) + "\n")

    def tool(self, win, tool_input, session="s1", cwd=None, now=NOW, name=None):
        name = name or ("Bash" if "command" in tool_input else "mcp__claude_ai_Linear__save_comment")
        k.hook({"hook_event_name": "PostToolUse", "session_id": session, "cwd": cwd or self.repo,
                "transcript_path": self.transcript, "tool_name": name, "tool_input": tool_input}, now, win)

    def prompt(self, win, text, session="s2", now=NOW + 60):
        out = k.hook({"hook_event_name": "UserPromptSubmit", "session_id": session, "prompt": text}, now, win)
        return out["hookSpecificOutput"]["additionalContext"] if out else None

    def test_after_clear_continue_resumes_this_windows_issue(self):
        self.tool(("100", "a"), {"issueId": "HOM-216", "body": "x"})
        self.tool(("100", "a"), {"command": "git status"})   # no issue named: the last one stays
        note = self.prompt(("100", "a"), "kontynuuj")
        self.assertIn("To okno pracowało nad: HOM-216", note)
        self.assertIn("gałąź pawellinkshell/hom-219-kursor", note)
        self.assertIn("Ostatni krok: PR #214 jest otwarty. Czekam na CI.", note)

    def test_only_task_calls_count_not_file_text(self):
        self.tool(("100", "a"), {"issueId": "HOM-216", "body": "jak w HOM-171"})
        self.tool(("100", "a"), {"file_path": "docs/x.md", "new_string": "HOM-999 i HOM-998"}, name="Edit")
        self.tool(("100", "a"), {"command": "git commit -m 'Mail: x (HOM-216)\n\nThe note comes with HOM-215'"})
        self.assertIn("pracowało nad: HOM-216", self.prompt(("100", "a"), "kontynuuj"))
        self.tool(("100", "a"), {"command": ".ai/platform/engine/handoff/kod/handoff --issue HOM-224 'after HOM-215'"})
        self.assertIn("pracowało nad: HOM-224", self.prompt(("100", "a"), "kontynuuj"))

    def test_branch_gives_the_issue_when_no_tool_names_one(self):
        self.tool(("100", "a"), {"command": "ls"})
        self.assertIn("pracowało nad: HOM-219", self.prompt(("100", "a"), "dalej"))

    def test_other_live_windows_and_a_busy_issue(self):
        self.tool(("100", "a"), {"issueId": "HOM-216"})
        self.tool(("200", "b"), {"command": "git commit -m 'x (HOM-171)'"})
        self.tool(("300", "c"), {"issueId": "HOM-99"})   # dead window: not listed
        note = self.prompt(("100", "a"), "kontynuuj HOM-171")
        self.assertIn("Wznów HOM-171", note)
        self.assertIn("HOM-171 jest w pracy w innym żywym oknie", note)
        self.assertNotIn("HOM-99", note)
        self.assertIn("Inne żywe okna: HOM-171", note)

    def test_no_cursor_means_ask_not_guess(self):
        self.tool(("200", "b"), {"issueId": "HOM-171"})
        note = self.prompt(("100", "a"), "Kontynuuj")
        self.assertIn("nie ma kursora", note)
        self.assertIn("zapytaj jednym zdaniem", note)
        self.assertIn("HOM-171", note)

    def test_other_prompts_and_reused_pid_are_ignored(self):
        self.tool(("100", "a"), {"issueId": "HOM-216"})
        self.assertIsNone(self.prompt(("100", "a"), "napraw test w odsiewie"))
        self.assertIsNone(self.prompt(("100", "a"), "kontynuuj " + "x" * 100))   # a long instruction
        self.assertIn("nie ma kursora", self.prompt(("100", "other-start"), "kontynuuj"))

    def test_main_never_fails(self):
        with mock.patch("sys.stdin") as stdin:
            stdin.read.return_value = "not json"
            self.assertEqual(k.main(), 0)


if __name__ == "__main__":
    unittest.main()
