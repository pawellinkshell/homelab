#!/usr/bin/env python3
"""HOM-1637: the review prompts of pr-review and pr-review-b forbid an `Exit` line after VERDICT."""
import unittest
from pathlib import Path

WORKFLOWS = Path(__file__).resolve().parents[4] / "orca" / "workflows"


class PromptsForbidExit(unittest.TestCase):
    def test_review_prompts_forbid_an_exit_line(self):
        for name in ("pr-review.yaml", "pr-review-b.yaml"):
            text = " ".join((WORKFLOWS / name).read_text(encoding="utf-8").split())
            self.assertIn("never an `Exit yes` / `Exit no` line", text, name)


if __name__ == "__main__":
    unittest.main()
