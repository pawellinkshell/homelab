"""Tests of uzycie.py (HOM-740). Run: python3 -m unittest discover -s .claude/evals"""
import unittest

import uzycie


def session(cwd, *tools):
    s = uzycie.new_session("claude")
    uzycie.claude_event(s, {"timestamp": "2026-11-20T10:00:00Z", "cwd": cwd, "type": "assistant",
                            "message": {"content": [{"type": "tool_use", "name": n, "input": i}
                                                    for n, i in tools]}})
    return s


CALL = ("Skill", {"skill": "writing-plans"})


class Counting(unittest.TestCase):
    def test_ab_runs_are_left_out_under_any_eval_root(self):
        for cwd in ("/home/dev/instr-eval/runs/okf-x-cur-1",
                    "/home/dev/orca-dev-hom-1/runs/writing-plans-plan-malej-zmiany-slim-2",
                    "/home/dev/other/runs/claude-md-nowa-aplikacja-bez-1"):
            self.assertTrue(session(cwd, CALL)["eval"], cwd)

    def test_normal_work_is_counted(self):
        for cwd in ("/home/claude/homelab", "/home/dev/orca/homelab/.ai/orca/worktrees/ab12cd34",
                    "/home/dev/orca/workspaces/homelab/walrus", "/home/dev/x/runs/nightly-1"):
            self.assertFalse(session(cwd, CALL)["eval"], cwd)
        row = uzycie.summarise("h", [session("/home/claude/homelab", CALL)])
        self.assertEqual(row["skills"]["writing-plans"]["calls"], 1)

    def test_a_session_that_edits_a_skill_is_left_out(self):
        edit = ("Edit", {"file_path": "/r/.claude/skills/okf/SKILL.md"})
        out = uzycie.summarise("h", [session("/home/claude/homelab", CALL, edit)])
        self.assertEqual(out["sessions"], 0)
        self.assertEqual(out["left_out"]["edit_skills"], 1)


if __name__ == "__main__":
    unittest.main()
