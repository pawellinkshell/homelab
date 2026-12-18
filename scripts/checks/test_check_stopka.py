import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import check_stopka as c  # noqa: E402

LINE = "🤖 Generated with [Claude Code](" + "https://claude.com/claude-code)"


class TestStopka(unittest.TestCase):
    def test_settings(self):
        self.assertEqual(c.settings_errors('{"attribution": {"pr": "", "commit": ""}}'), [])
        self.assertTrue(c.settings_errors('{"attribution": {"pr": ""}}'))
        self.assertTrue(c.settings_errors('{"attribution": {"pr": "", "commit": "x"}}'))
        self.assertTrue(c.settings_errors('{}'))
        self.assertTrue(c.settings_errors('{"attribution": {"pr": "x"}}'))
        self.assertTrue(c.settings_errors('nie json'))

    def test_footer(self):
        files = {"a.py": "x\n" + LINE + "\n", "b.md": "Generated with Claude Code\n",
                 ".ai/platform/engine/jev/kod/data/x.jsonl": LINE}
        errs = c.footer_errors(list(files), files.__getitem__)
        self.assertEqual(errs, ["a.py:2: Claude Code PR footer (HOM-613)"])


if __name__ == "__main__":
    unittest.main()
