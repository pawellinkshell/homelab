#!/usr/bin/env python3
"""Tests for .claude/hooks/pr-etykiety.py (HOM-462)."""
import functools
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

HOOK = Path(__file__).resolve().parent / "pr-etykiety.py"


URL = "https://github.com/o/r/pull/%d\n"
PR_UTWORZ = ".ai/platform/engine/pr-flow/kod/pr-utworz %s --issue HOM-1 --tytul x"
QUIET_WAIT = 5  # s; the hook starts the labeller detached, so a wrong call can show up late
QUIET = {  # cases where the labeller must not be called: name -> (command, stdout)
    "other command": ("gh pr view 482", URL % 482),
    "--dry-run": (PR_UTWORZ % "--dry-run", URL % 695),
    "--edytuj 695": (PR_UTWORZ % "--edytuj 695", URL % 695),
    "no url": ("gh pr create --fill", "error: no commits\n"),
}


def start_hook(d, cmd, stdout):
    """Run the hook with a fake labeller; returns its stdout and the file a call leaves."""
    d.mkdir()
    mark, fake = d / "called", d / "fake"
    fake.write_text("import sys, pathlib\npathlib.Path(%r).write_text(' '.join(sys.argv[1:]))\n" % str(mark))
    data = {"tool_name": "Bash", "tool_input": {"command": cmd},
            "tool_response": {"stdout": stdout, "stderr": ""}}
    r = subprocess.run([sys.executable, str(HOOK)], input=json.dumps(data), text=True,
                       capture_output=True, env={**os.environ, "PR_ETYKIETY_BIN": str(fake)}, timeout=20)
    return r.stdout, mark


def called(mark):
    return mark.read_text() if mark.exists() else None


@functools.lru_cache(maxsize=None)
def quiet_results():
    """All QUIET cases share one wait, which starts after the last hook has returned."""
    with tempfile.TemporaryDirectory() as d:
        runs = [start_hook(Path(d) / str(i), *case) for i, case in enumerate(QUIET.values())]
        time.sleep(QUIET_WAIT)
        return {name: (out, called(mark)) for name, (out, mark) in zip(QUIET, runs)}


class Hook(unittest.TestCase):
    def run_hook(self, cmd, stdout):
        with tempfile.TemporaryDirectory() as d:
            out, mark = start_hook(Path(d) / "run", cmd, stdout)
            for _ in range(50):
                if mark.exists():
                    break
                time.sleep(0.1)
            return out, called(mark)

    def test_labels_new_pr(self):
        out, called = self.run_hook('gh pr create --title "x" --body-file /tmp/b',
                                    "https://github.com/o/r/pull/482\n")
        self.assertEqual(called, "482")
        self.assertIn("PR #482", json.loads(out)["hookSpecificOutput"]["additionalContext"])

    def test_ignores_other_commands(self):
        self.assertEqual(quiet_results()["other command"], ("", None))

    def test_pr_utworz_labels(self):
        """HOM-645: pr-utworz creates the PR; --dry-run and --edytuj create none."""
        url = "https://github.com/o/r/pull/695\n"
        _, called = self.run_hook('.ai/platform/engine/pr-flow/kod/pr-utworz --issue HOM-1 --tytul "x" --zmiany z', url)
        self.assertEqual(called, "695")
        for flag in ("--dry-run", "--edytuj 695"):
            self.assertEqual(quiet_results()[flag], ("", None), flag)

    def test_no_url_no_call(self):
        self.assertEqual(quiet_results()["no url"], ("", None))


if __name__ == "__main__":
    unittest.main()
