#!/usr/bin/env python3
"""HOM-725: the review prompts read a large diff whole, through commands the Jev gate allows."""
import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
GATE = ROOT / "scripts" / "jev" / "gate.py"
PROMPTS = (".ai/cezar/workflows/pr-review.yaml", ".ai/cezar/workflows/pr-review-b.yaml",
           ".ai/orca/workflows/pr-review.yaml", ".ai/orca/workflows/pr-review-b.yaml")
OUTPUT_LIMIT = 15000  # BASH_MAX_OUTPUT_LENGTH, deploy/claude-code/managed-settings.d
STEP = 12000
CHUNK = re.compile(r"^\s*`(git diff origin/main\.\.\.HEAD \| [^`]+)`\s*$", re.M)


def commands(prompt):
    return CHUNK.findall((ROOT / prompt).read_text())


def gate(command):
    out = subprocess.run([sys.executable, str(GATE), "--check", "--no-jev", command],
                         capture_output=True, text=True, check=False).stdout
    return json.loads(out.strip().splitlines()[0])


class ReviewDiffChunksTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.tmp.cleanup)
        cls.sh("git init -q -b main && git config user.email t@example.invalid && git config user.name t"
               " && echo base > a && git add a && git commit -qm base"
               " && git update-ref refs/remotes/origin/main HEAD")
        # About 45 KB of diff, with one line longer than a whole chunk.
        lines = ["line %04d %s" % (i, "x" * 60) for i in range(400)]
        lines.insert(200, "long " + "y" * 14000 + " end")
        (Path(cls.tmp.name) / "big").write_text("\n".join(lines) + "\n")
        cls.sh("git add big && git commit -qm big")

    @classmethod
    def sh(cls, command):
        return subprocess.run(["bash", "-c", command], cwd=cls.tmp.name, capture_output=True,
                              check=True).stdout

    def test_prompt_chunks_rebuild_the_whole_diff(self):
        full = self.sh("git diff origin/main...HEAD")
        self.assertGreater(len(full), 3 * STEP)
        for prompt in PROMPTS:
            with self.subTest(prompt):
                found = commands(prompt)
                self.assertEqual([c.split(" | ", 1)[1] for c in found],
                                 ["wc -c", "head -c 12000", "tail -c +12001 | head -c 12000"])
                size = int(self.sh(found[0]))
                parts = [self.sh(found[1]), self.sh(found[2])]
                for start in range(2 * STEP, size, STEP):
                    parts.append(self.sh(found[2].replace("+12001", "+%d" % (start + 1))))
                self.assertEqual(b"".join(parts), full)
                self.assertLess(max(map(len, parts)), OUTPUT_LIMIT)

    def test_gate_allows_the_chunks_without_jev(self):
        for prompt in PROMPTS:
            found = commands(prompt)
            self.assertTrue(found, prompt)
            later = found[-1].replace("+12001", "+240001").replace("origin/main...HEAD", "0123abc..HEAD")
            for command in found + [later]:
                with self.subTest(prompt=prompt, command=command):
                    result = gate(command)
                    self.assertEqual((result["decision"], result["layer"]), ("allow", "allowlist"))

    def test_gate_still_blocks_saved_output(self):
        result = gate("cat /home/dev/.claude/projects/x/tool-results/a.txt")
        self.assertEqual(result["decision"], "deny")


if __name__ == "__main__":
    unittest.main()
