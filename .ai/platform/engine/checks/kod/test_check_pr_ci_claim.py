import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import check_pr_ci_claim as cc  # noqa: E402

HEAD = "d9b6f5d0123456789abcdef0123456789abcdef0"
OLD = "67e920b0123456789abcdef0123456789abcdef0"


class AcceptanceTests(unittest.TestCase):
    """HOM-526 „Kryteria akceptacji”."""

    def test_claim_without_sha_fails(self):
        errs = cc.check("Closes HOM-1\n\nCI zielone.", HEAD)
        self.assertEqual(len(errs), 1)
        self.assertIn("nie podaje SHA głowy PR d9b6f5d", errs[0])

    def test_error_does_not_quote_the_body(self):
        """HOM-2029: the log of the check is public."""
        [err] = cc.check("SENTINEL CI zielone SENTINEL.", HEAD)
        self.assertNotIn("SENTINEL", err)

    def test_claim_with_head_sha_ok(self):
        self.assertEqual(cc.check("Closes HOM-1\n\nCI zielone na `d9b6f5d`.", HEAD), [])
        self.assertEqual(cc.check("CI green on " + HEAD + ".", HEAD), [])

    def test_claim_with_older_sha_fails(self):
        errs = cc.check("Closes HOM-1\n\nCI zielone na 67e920b.", HEAD)
        self.assertEqual(len(errs), 1)
        self.assertIn("inny commit (67e920b)", errs[0])


class ClaimTests(unittest.TestCase):
    def test_phrases(self):
        for text in ("CI green", "CI is green", "CI: OK", "CI przeszło", "CI passed",
                     "All checks passed", "Wszystkie sprawdzenia przeszły", "checks are green",
                     "Sprawdzenia PR zielone", "✅ CI", "CI i pr-review zielone"):
            with self.subTest(text=text):
                self.assertTrue(cc.claims(text), text)

    def test_not_claims(self):
        for text in ("Closes HOM-1", "Dodaje krok CI do sprawdzeń.", "CI jeszcze nie przeszło",
                     "CI not green yet", "CI czeka na runner", "`CI zielone` w cudzysłowie kodu",
                     "```\nCI green\n```", "węzeł github.wait-ci doszedł do `ci.green`",
                     "Odpowiedź ok.", "Testy: python3 -m unittest"):
            with self.subTest(text=text):
                self.assertEqual(cc.claims(text), [], text)

    def test_quoted_mention_not_claim(self):  # PR #578 body quotes the rule
        for text in ("Akapit twierdzi np. „CI zielone”, „all checks passed”.",
                     'A paragraph says "CI green" without a SHA.',
                     "Trafienia („wszystkie sprawdzenia zielone” w #516)."):
            with self.subTest(text=text):
                self.assertEqual(cc.claims(text), [], text)
        self.assertTrue(cc.claims("CI „Sprawdzenia PR” success"))  # PR #561: label quoted, claim not

    def test_sha_must_be_in_same_paragraph(self):
        body = "Commit d9b6f5d dodaje skrypt.\n\nCI zielone."
        self.assertEqual(len(cc.check(body, HEAD)), 1)

    def test_head_and_older_sha_ok(self):
        self.assertEqual(cc.check("Review PASS na 67e920b, CI zielone na d9b6f5d.", HEAD), [])

    def test_each_paragraph_checked(self):
        body = "CI zielone na d9b6f5d.\n\nAll checks passed."
        self.assertEqual(len(cc.check(body, HEAD)), 1)

    def test_digits_only_run_id_is_not_sha(self):
        self.assertEqual(len(cc.check("CI zielone (run 19234567890).", HEAD)), 1)

    def test_fence_with_blank_line(self):  # review dbe5d343 note
        self.assertEqual(cc.check("Diff:\n\n```\nline\n\nCI green\n```\n", HEAD), [])
        self.assertEqual(len(cc.check("```\na\n\nb\n```\n\nCI green", HEAD)), 1)

    def test_crlf_and_empty(self):
        self.assertEqual(cc.check("", HEAD), [])
        self.assertEqual(cc.check(None, HEAD), [])
        self.assertEqual(len(cc.check("Opis\r\n\r\nCI green\r\n", HEAD)), 1)

    def test_bad_head(self):
        with self.assertRaises(ValueError):
            cc.check("CI green", "d9b6f5d")


class CliTests(unittest.TestCase):
    def run_cli(self, body, head=HEAD, *args):
        env = dict(os.environ, PR_BODY=body, HEAD_SHA=head)
        return subprocess.run([sys.executable, os.path.join(HERE, "check_pr_ci_claim.py"), *args],
                              env=env, capture_output=True, text=True)

    def test_env_exit_codes(self):
        self.assertEqual(self.run_cli("CI zielone na d9b6f5d").returncode, 0)
        r = self.run_cli("CI zielone")
        self.assertEqual(r.returncode, 1)
        self.assertIn("::error::", r.stdout)
        self.assertEqual(self.run_cli("CI zielone", "zly").returncode, 2)

    def test_body_file(self):
        with tempfile.NamedTemporaryFile("w", suffix=".md", delete=False) as f:
            f.write("All checks passed on 67e920b.")
        try:
            r = self.run_cli("", HEAD, "--body-file", f.name)
            self.assertEqual(r.returncode, 1)
        finally:
            os.unlink(f.name)


if __name__ == "__main__":
    unittest.main()
