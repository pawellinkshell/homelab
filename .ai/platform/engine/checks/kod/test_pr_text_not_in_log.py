"""The PR checks never print the PR title or body: the Actions log is public (HOM-2029).
Run: python3 .ai/platform/engine/checks/kod/test_pr_text_not_in_log.py"""
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
S = "SENTINEL"
# Every body line the checks look at, each wrong in its own way.
BODY = """%(s)s
## Zmiany
%(s)s
Klasa: A
Klasa: B
Wdrożenie: %(s)s
Eval: N/A
Eval: %(s)s
Rozmiar: %(s)s
- A1: %(s)s
| A2 | %(s)s |
OKF-delta: %(s)s
CI zielone %(s)s 1234567890abcdef1234567890abcdef12345678
""" % {"s": S}


class PublicLog(unittest.TestCase):
    def run_check(self, script, *args, body=BODY):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "opis.md")
            with open(path, "w", encoding="utf-8") as f:
                f.write(body)
            r = subprocess.run([sys.executable, os.path.join(HERE, script), *args, "--body-file", path],
                               capture_output=True, text=True)
        self.assertEqual(r.returncode, 1, r.stderr)  # findings, not a crash
        self.assertNotIn(S, r.stdout + r.stderr)

    def test_check_forma(self):
        for title in ("WIP " + S, "--" + S, S * 30):
            with self.subTest(title[:8]):
                self.run_check("check_forma.py", "pr", "--title=" + title, "--base", "HEAD")

    def test_check_pr_ci_claim(self):
        self.run_check("check_pr_ci_claim.py", "--head", "a" * 40)


if __name__ == "__main__":
    unittest.main()
