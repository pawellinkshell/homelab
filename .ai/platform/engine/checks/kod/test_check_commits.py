import os
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import check_commits as cc  # noqa: E402


class MessageTests(unittest.TestCase):
    def test_english_with_issue(self):  # PR #376 commits
        self.assertEqual(cc.check_message(
            "Receipts: skip duplicates of a read receipt and hide documents deleted in Paperless (HOM-338)", ""), [])

    def test_issue_in_body(self):
        self.assertEqual(cc.check_message("Receipts: hide deleted documents", "Closes HOM-338"), [])

    def test_polish_pr_375_commit(self):
        p = cc.check_message("Paragony: duplikat tego samego pliku nie jest czytany ani pokazywany drugi raz (HOM-338)", "")
        self.assertEqual(len(p), 1)
        self.assertIn("subject is not English", p[0])

    def test_diacritics_only(self):
        self.assertTrue(cc.check_message("Fix łódź mapping (HOM-1)", ""))

    def test_missing_issue(self):
        self.assertEqual(cc.check_message("Receipts: hide deleted documents", ""), ["no HOM-xx in subject or body"])

    def test_quoted_label_allowed(self):
        self.assertEqual(cc.check_message("Rename tab to „Zdrowie i dom” in settings (HOM-9)", ""), [])

    def test_quoted_label_does_not_hide_polish_outside(self):
        self.assertTrue(cc.check_message("Rename „Faza 4” zmiany (HOM-9)", ""))

    def test_code_span_and_trailer(self):
        self.assertEqual(cc.check_message("Fix `usługi` key (HOM-9)", "Co-Authored-By: Zażółć <a@b.c>"), [])

    def test_polish_body(self):
        p = cc.check_message("Fix thing (HOM-9)", "Poprawka: dodano plik")
        self.assertEqual(len(p), 1)
        self.assertIn("body", p[0])

    def test_english_words_not_flagged(self):
        self.assertEqual(cc.check_message("Add tile for the new panel, only once (HOM-9)", "Used a plan to test."), [])


class GitTests(unittest.TestCase):
    def test_range_and_merge_skipped(self):
        with tempfile.TemporaryDirectory() as d:
            def g(*a):
                subprocess.run(["git", "-C", d, "-c", "user.name=t", "-c", "user.email=t@t", *a],
                               check=True, capture_output=True)
            g("init", "-q", "-b", "main")
            g("commit", "--allow-empty", "-m", "Początek bez numeru")  # before the range: ignored
            g("checkout", "-q", "-b", "pr")
            g("commit", "--allow-empty", "-m", "Add thing (HOM-1)")
            g("commit", "--allow-empty", "-m", "Dodaj rzecz (HOM-1)")
            cwd = os.getcwd()
            os.chdir(d)
            try:
                got = [(s, p) for _, s, b in cc.commits("main..HEAD") for p in cc.check_message(s, b)]
            finally:
                os.chdir(cwd)
            self.assertEqual(len(got), 1)
            self.assertEqual(got[0][0], "Dodaj rzecz (HOM-1)")


if __name__ == "__main__":
    unittest.main()
