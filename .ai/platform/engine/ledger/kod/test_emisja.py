"""Tests for .ai/platform/engine/ledger/kod/emisja.py (HOM-1455)."""
import contextlib
import io
import json
import subprocess
import unittest
from unittest import mock

import emisja


class Dodaj(unittest.TestCase):
    def run_(self, result=None, error=None, **kw):
        err = io.StringIO()
        with mock.patch.object(emisja.subprocess, "run", return_value=result, side_effect=error) as run, \
                contextlib.redirect_stderr(err):
            emisja.dodaj("bin", "handoff", "RUN_STARTED", {"model": "opus"}, **kw)
        return run.call_args, err.getvalue()

    def test_command_and_timeout(self):
        call, err = self.run_(subprocess.CompletedProcess([], 0, "", "noise"),
                              issue="HOM-1", session="s1", przyczyna="e1")
        self.assertEqual(call.args[0][1:6], ["bin", "dodaj", "RUN_STARTED", "--source", "handoff"])
        self.assertEqual(json.loads(call.args[0][7]), {"model": "opus"})
        self.assertEqual(call.args[0][8:], ["--issue", "HOM-1", "--session", "s1", "--przyczyna", "e1"])
        self.assertEqual((call.kwargs["timeout"], err), (15, ""))

    def test_failure_only_warns(self):
        for kw in ({"result": subprocess.CompletedProcess([], 3, "", "boom\n")},
                   {"error": OSError("boom")}):
            _, err = self.run_(**kw)
            self.assertEqual(err, "handoff: ledger RUN_STARTED: boom\n")


if __name__ == "__main__":
    unittest.main()
