#!/usr/bin/env python3
"""Tests for .ai/platform/services/smoke/kod/notatki.py (HOM-302). Run: python3 .ai/platform/services/smoke/kod/test_notatki.py"""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import notatki as n  # noqa: E402

BODY = """This PR contains the following updates:

| Package | Update | Change |
|---|---|---|
| x | minor | `1.0` → `1.1` |

---

### Release Notes

<details>

### [`v1.1`](https://example)

- Breaking: config key renamed

</details>

---

### Configuration

📅 **Schedule**: x
"""


def fake(scores):
    calls = []

    def decide(questions, state, timeout=None):
        calls.append(state)
        return {"answers": {"manual": {"type": "noul", "noul": scores[len(calls) - 1]}}}
    return decide, calls


class Notes(unittest.TestCase):
    def test_split_header_and_notes(self):
        head, notes = n.split_pr_body(BODY)
        self.assertIn("`1.0` → `1.1`", head)
        self.assertTrue(notes.startswith("### Release Notes"))
        self.assertIn("config key renamed", notes)
        self.assertNotIn("Schedule", notes)

    def test_no_notes(self):
        head, notes = n.split_pr_body(BODY.split("### Release Notes")[0] + "### Configuration\n")
        self.assertEqual(notes, "")
        self.assertEqual(n.chunks(notes), ["(no release notes)"])

    def test_chunks_cover_text_and_respect_size(self):
        text = "".join(f"### v{i}\n" + "- fix line\n" * 300 + "\n" for i in range(10))
        parts = n.chunks(text, size=2000)
        self.assertTrue(all(len(p) <= 2000 for p in parts))
        self.assertEqual("".join(parts), text)

    def test_score_is_max_over_chunks(self):
        notes = "### a\n" + "x" * 5000 + "\n### b\n" + "y" * 5000 + "\n"
        decide, calls = fake([0.2, 0.9])
        score, where = n.ocena("### Release Notes\n" + notes, decide=decide)
        self.assertEqual(len(calls), 2)
        self.assertEqual(score, 0.9)
        self.assertTrue(where.startswith("### b"))
        self.assertIn("update", calls[0])

    def test_too_long_notes_hold_without_calling_jev(self):
        decide, calls = fake([])
        score, _ = n.ocena("### Release Notes\n" + ("### v\n" + "z" * 5990 + "\n") * 20,
                           decide=decide)
        self.assertEqual((score, calls), (1.0, []))

    def test_deployed_layout_imports_under_isolated_python(self):
        """.ai/platform/services/smoke/kod: renowacja.py, moduly.json, notatki.py and jev.py in one directory, -I."""
        import shutil
        import subprocess
        import tempfile
        root = os.path.join(HERE, *[".."] * 5)
        with tempfile.TemporaryDirectory() as d:
            for f in ("renowacja.py", "moduly.json", "notatki.py", "jev.py", "stosy.py", "public_text.py"):
                shutil.copy(os.path.join(root, ".ai", "platform", "services", "smoke", "kod", f), d)
            code = ("import sys; sys.path.insert(0, sys.argv[1]); import renowacja, notatki; "
                    "print(notatki.jev.__file__)")
            out = subprocess.run([sys.executable, "-I", "-c", code, d], cwd="/",
                                 capture_output=True, text=True)
            self.assertEqual(out.returncode, 0, out.stderr)
            self.assertTrue(out.stdout.strip().startswith(d))

    def test_question_and_chunking_match_the_measurement(self):
        sys.path.insert(0, os.path.join(HERE, "..", "..", "..", "engine", "jev", "kod"))
        import renovate_notes
        self.assertEqual(renovate_notes.Q_PLAIN, n.PYTANIE)
        self.assertIs(renovate_notes.chunks, n.chunks)
        self.assertEqual(n.PROG, 0.5)


if __name__ == "__main__":
    unittest.main()
