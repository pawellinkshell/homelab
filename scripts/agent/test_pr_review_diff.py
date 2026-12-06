#!/usr/bin/env python3
"""HOM-725, HOM-746: the review prompts read a large diff whole, through commands the Jev gate
allows, with the first chunks issued as parallel calls of one turn."""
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
FIRST_TURN = ["wc -c", "head -c 12000"] + ["tail -c +%d | head -c 12000" % (n * STEP + 1)
                                           for n in range(1, 4)]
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
        # About 65 KB of diff, with one line longer than a whole chunk.
        lines = ["line %04d %s" % (i, "x" * 60) for i in range(400)]
        lines.insert(200, "long " + "y" * 34000 + " end")
        (Path(cls.tmp.name) / "big").write_text("\n".join(lines) + "\n")
        cls.sh("git add big && git commit -qm big")

    @classmethod
    def sh(cls, command):
        return subprocess.run(["bash", "-c", command], cwd=cls.tmp.name, capture_output=True,
                              check=True).stdout

    def test_prompt_chunks_rebuild_the_whole_diff(self):
        full = self.sh("git diff origin/main...HEAD")
        self.assertGreater(len(full), 5 * STEP)
        for prompt in PROMPTS:
            with self.subTest(prompt):
                found = commands(prompt)
                self.assertEqual([c.split(" | ", 1)[1] for c in found], FIRST_TURN)
                size = int(self.sh(found[0]))
                parts = [self.sh(c) for c in found[1:]]
                for start in range(len(parts) * STEP, size, STEP):
                    parts.append(self.sh(found[2].replace("+12001", "+%d" % (start + 1))))
                self.assertEqual(b"".join(parts), full)
                self.assertLess(max(map(len, parts)), OUTPUT_LIMIT)

    def test_prompt_asks_for_parallel_calls_in_one_turn(self):
        # HOM-746 A1: every turn resends the whole context, so one chunk per turn is the costly way.
        for prompt in PROMPTS:
            with self.subTest(prompt):
                text = " ".join((ROOT / prompt).read_text().split())
                self.assertNotIn("one command per call:", text)
                self.assertIn("one command per Bash call, the calls of one turn in parallel", text)
                self.assertIn("The first turn issues exactly these 5 calls together", text)
                self.assertIn("issue the remaining chunks (`+48001`, `+60001` and so on, 12000 "
                              "more each time) in batches of at most 8 parallel calls per turn", text)
                self.assertNotIn("all the remaining chunks", text)
                self.assertIn("Never put two chunks in one call", text)

    def test_unread_chunk_never_passes(self):
        # Second review 5d9e000c (B3): a PASS needs every chunk read.
        for prompt in PROMPTS:
            with self.subTest(prompt):
                text = " ".join((ROOT / prompt).read_text().split())
                self.assertIn("The byte count is valid only when its call prints one number and no Git "
                              "error; for `origin/main...HEAD` the number must be above 0.", text)
                self.assertIn("Run an invalid count again once, and when it is still not valid, write "
                              "that row with `no byte count`", text)
                self.assertIn("A chunk past the byte count is empty, which is fine.", text)
                self.assertIn("When a chunk within "
                              "the count returns an error or was cut, run that one call again once; "
                              "when it still cannot be read, or not all of it, write the row `| S3 | FAIL | unread chunk +<N>: <reason> |`"
                              " and `VERDICT: fail`, then stop", text)

    def test_pipe_close_and_empty_increment_are_not_errors(self):
        # Sixth second review 210ba7fb: B1 `head` closing the pipe after a full chunk (status 141,
        # `Broken pipe`) is no unread chunk; B5 a 0-byte `P..HEAD` count is a valid empty increment.
        for prompt in PROMPTS:
            with self.subTest(prompt):
                text = " ".join((ROOT / prompt).read_text().split())
                self.assertIn("Exit status 141 or a `Broken pipe` message alone only means `head` closed "
                              "the pipe after its bytes and is no error.", text)
                self.assertIn("For an incremental `P..HEAD` range a count of 0 is valid: the new "
                              "commits change no file, so there is no chunk to read.", text)

    def test_codex_reads_batched_chunks_without_a_cut(self):
        # HOM-1109 A1: Codex runs a turn's chunks in one script with one output cap (about 10k
        # tokens): `original token count: 12041` cut chunk +36001 of PR #999, and a retry with a
        # lower `max_output_tokens` cut it again (S3). Only the Codex prompt needs the rule.
        rule = ("In Codex the calls of one script share one output cap: give every call that reads "
                "chunks `max_output_tokens` of at least 5000 per chunk (40000 for 8), never lower it "
                "on a retry; a `Warning: truncated output` line means that call was cut, so read its "
                "chunks again one call each at the same or a higher limit.")
        for prompt in PROMPTS:
            with self.subTest(prompt):
                text = " ".join((ROOT / prompt).read_text().split())
                if prompt == ".ai/orca/workflows/pr-review-b.yaml":
                    self.assertIn(rule, text)
                else:
                    self.assertNotIn("max_output_tokens", text)

    def test_codex_cap_model_reads_the_long_line_diff_whole(self):
        # HOM-1109 A1 (second review a1c1f021 B5): replay the first turn and the later batches on
        # the long-line diff through a model of Codex' cap. Old default 10000 tokens cut the middle
        # (as on PR #999); the prompt's per-chunk limit keeps every chunk whole.
        # shortcut: tokens = ceil(bytes / 3), denser than PR #999's 48170 B -> 12041 tokens;
        # upgrade to a real tokenizer if Codex logs show a denser chunk.
        def tokens(data):
            return -(-len(data) // 3)

        def run_script(outputs, cap):  # Codex cuts the middle of a script's joined output
            joined = b"".join(outputs)
            if tokens(joined) <= cap:
                return outputs, False
            keep = cap * 3 // 2
            return [joined[:keep], joined[-keep:]], True

        text = " ".join((ROOT / ".ai/orca/workflows/pr-review-b.yaml").read_text().split())
        per_chunk = int(re.search(r"`max_output_tokens` of at least (\d+) per chunk", text).group(1))
        found = commands(".ai/orca/workflows/pr-review-b.yaml")
        size = int(self.sh(found[0]))
        starts = list(range(0, size, STEP))
        chunk = [self.sh(found[1] if s == 0 else found[2].replace("+12001", "+%d" % (s + 1)))
                 for s in starts]
        _, cut = run_script(chunk[:4], 10000)
        self.assertTrue(cut, "the fixture must exceed the old default cap")
        read = []
        for batch in [chunk[:4]] + [chunk[i:i + 8] for i in range(4, len(chunk), 8)]:
            out, cut = run_script(batch, per_chunk * len(batch))
            self.assertFalse(cut)
            read += out
        self.assertEqual(b"".join(read), self.sh("git diff origin/main...HEAD"))

    def test_gate_allows_the_chunks_without_jev(self):
        for prompt in PROMPTS:
            found = commands(prompt)
            self.assertTrue(found, prompt)
            later = found[-1].replace("+36001", "+240001").replace("origin/main...HEAD", "0123abc..HEAD")
            for command in found + [later]:
                with self.subTest(prompt=prompt, command=command):
                    result = gate(command)
                    self.assertEqual((result["decision"], result["layer"]), ("allow", "allowlist"))

    def test_gate_still_blocks_saved_output(self):
        result = gate("cat /home/dev/.claude/projects/x/tool-results/a.txt")
        self.assertEqual(result["decision"], "deny")


if __name__ == "__main__":
    unittest.main()
