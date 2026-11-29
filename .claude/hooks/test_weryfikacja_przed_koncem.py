#!/usr/bin/env python3
"""Tests for weryfikacja-przed-koncem.py (HOM-742 A4). Run: python3 .claude/hooks/test_weryfikacja_przed_koncem.py"""
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

HOOK = os.path.join(os.path.dirname(os.path.abspath(__file__)), "weryfikacja-przed-koncem.py")
spec = importlib.util.spec_from_file_location("weryfikacja", HOOK)
wk = importlib.util.module_from_spec(spec)
spec.loader.exec_module(wk)


def prompt(text):
    return {"type": "user", "message": {"role": "user", "content": text}}


def tool_result():
    return {"type": "user", "message": {"role": "user", "content": [
        {"type": "tool_result", "tool_use_id": "t", "content": "ok"}]}}


def tool(name, **inp):
    return {"type": "assistant", "message": {"role": "assistant", "content": [
        {"type": "tool_use", "id": "t", "name": name, "input": inp}]}}


def say(text):
    return {"type": "assistant", "message": {"role": "assistant", "content": [{"type": "text", "text": text}]}}


EDIT = tool("Edit", file_path="/x/a.py", old_string="a", new_string="b")
CHECKS = tool("Bash", command="python3 scripts/checks/run_checks.py")


class DecideTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.p = [
            mock.patch.object(wk, "STATE_DIR", self.tmp.name),
            mock.patch.object(wk, "STATE", os.path.join(self.tmp.name, "seen.json")),
            mock.patch.dict(os.environ, {k: "" for k in wk.CEZAR_ENV}),
        ]
        for p in self.p:
            p.start()
        self.transcript = os.path.join(self.tmp.name, "t.jsonl")

    def tearDown(self):
        for p in self.p:
            p.stop()
        self.tmp.cleanup()

    def decide(self, rows, **kw):
        with open(self.transcript, "w") as f:
            for r in rows:
                f.write(json.dumps(r) + "\n")
            f.write("{broken line\n")
        data = {"session_id": "s1", "transcript_path": self.transcript, "stop_hook_active": False}
        data.update(kw)
        return wk.decide(data, 1000.0)

    def test_claim_after_edit_without_proof_blocks_once(self):
        rows = [prompt("napraw"), EDIT, tool_result(), say("Naprawione, PR gotowy.")]
        out = self.decide(rows)
        self.assertEqual(out["decision"], "block")
        self.assertIn("run_checks.py", out["reason"])
        self.assertIsNone(self.decide(rows))  # second stop of the same session goes through

    def test_proof_after_last_edit_lets_stop_through(self):
        rows = [prompt("x"), EDIT, tool_result(), CHECKS, tool_result(), say("Gotowe, checki PASS.")]
        self.assertIsNone(self.decide(rows))

    def test_edit_after_proof_blocks(self):
        rows = [prompt("x"), CHECKS, tool_result(), EDIT, tool_result(), say("All green, done.")]
        self.assertEqual(self.decide(rows)["decision"], "block")

    def test_other_proofs(self):
        for cmd in ("gh run list --branch b", "python3 -m unittest discover -s .claude/evals",
                    "python3 scripts/smoke/wdroz.py homepage", "ssh pve-op app-deploy wiki",
                    "python3 .claude/hooks/test_kursor.py"):
            with self.subTest(cmd=cmd):
                rows = [prompt("x"), EDIT, tool("Bash", command=cmd), say("Wdrożone.")]
                self.assertIsNone(self.decide(rows, session_id=cmd))

    def test_no_edit_no_block(self):
        rows = [prompt("jaki stan HOM-1?"), tool("Bash", command="git log -1"), say("HOM-1 jest gotowe.")]
        self.assertIsNone(self.decide(rows))

    def test_no_claim_no_block(self):
        rows = [prompt("x"), EDIT, say("Zmieniłem plik, teraz uruchomię testy.")]
        self.assertIsNone(self.decide(rows))

    def test_negated_or_quoted_claim_does_not_count(self):
        for text in ("To jeszcze nie jest gotowe.", "CI is not green yet.",
                     "Statusy: `gotowe`, `częściowo`.", "```\nStatus: gotowe\n```"):
            with self.subTest(text=text):
                self.assertIsNone(self.decide([prompt("x"), EDIT, say(text)], session_id=text[:30]))

    def test_only_the_turns_last_reply_counts(self):
        rows = [prompt("a"), EDIT, say("Gotowe."), prompt("b"), say("Czekam na decyzję.")]
        self.assertIsNone(self.decide(rows))

    def test_stop_hook_active(self):
        rows = [prompt("x"), EDIT, say("Done.")]
        self.assertIsNone(self.decide(rows, stop_hook_active=True))

    def test_cezar_session_skipped(self):
        rows = [prompt("x"), EDIT, say("Done.")]
        with mock.patch.dict(os.environ, {"CEZ_TREE_DIR": "/t"}):
            self.assertIsNone(self.decide(rows))

    def test_edit_outside_cwd_does_not_count(self):
        """HOM-748 A1: agent memory or a scratchpad is not a repo change."""
        for t in (tool("Write", file_path="/home/u/.claude/projects/p/memory/m.md", content="x"),
                  tool("Edit", file_path="/tmp/claude-1000/s/scratchpad/n.md", old_string="a", new_string="b"),
                  tool("NotebookEdit", notebook_path="/home/u/other/n.ipynb", new_source="x"),
                  tool("Edit", file_path="/repo-other/a.py", old_string="a", new_string="b")):
            with self.subTest(t=t):
                rows = [prompt("x"), t, tool_result(), say("Gotowe.")]
                self.assertIsNone(self.decide(rows, cwd="/repo", session_id=str(t)[-40:]))

    def test_edit_in_cwd_counts(self):
        """HOM-748 A2: absolute or relative path inside cwd, and edits without cwd as before."""
        for kw, t in (({"cwd": "/repo"}, tool("Edit", file_path="/repo/.claude/hooks/a.py")),
                      ({"cwd": "/repo"}, tool("Write", file_path="docs/a.md", content="x")),
                      ({"cwd": "/repo/"}, tool("MultiEdit", file_path="/repo/sub/../b.py")),
                      ({}, tool("Write", file_path="/home/u/.claude/projects/p/memory/m.md"))):
            with self.subTest(kw=kw, t=t):
                rows = [prompt("x"), t, tool_result(), say("Gotowe.")]
                out = self.decide(rows, session_id=str(t)[-40:] + str(kw), **kw)
                self.assertEqual((out or {}).get("decision"), "block")

    def test_outside_edit_after_repo_edit_keeps_it_unproven(self):
        rows = [prompt("x"), tool("Edit", file_path="/repo/a.py"), CHECKS,
                tool("Write", file_path="/home/u/mem.md"), tool("Edit", file_path="/repo/b.py"),
                tool("Write", file_path="/home/u/mem.md"), say("Done.")]
        self.assertEqual(self.decide(rows, cwd="/repo")["decision"], "block")
        rows = [prompt("x"), tool("Edit", file_path="/repo/a.py"), CHECKS,
                tool("Write", file_path="/home/u/mem.md"), say("Done.")]
        self.assertIsNone(self.decide(rows, cwd="/repo", session_id="s2"))

    def test_missing_transcript_path(self):
        self.assertIsNone(wk.decide({"session_id": "s"}, 1.0))


class MainTest(unittest.TestCase):
    def run_hook(self, stdin):
        with tempfile.TemporaryDirectory() as d:
            env = dict(os.environ, WERYFIKACJA_DIR=d)
            return subprocess.run([sys.executable, HOOK], input=stdin, capture_output=True, text=True,
                                  env=env, timeout=30)

    def test_error_lets_stop_through(self):
        r = self.run_hook(json.dumps({"session_id": "s", "transcript_path": "/nonexistent/t.jsonl"}))
        self.assertEqual((r.returncode, r.stdout.strip()), (0, ""))

    def test_bad_input(self):
        r = self.run_hook("not json")
        self.assertEqual((r.returncode, r.stdout), (0, ""))


if __name__ == "__main__":
    unittest.main()
