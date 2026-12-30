#!/usr/bin/env python3
"""A replay over the time limit ends with a message and exit 1, not a traceback (HOM-2139)."""
import contextlib
import io
import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import check_macierz_replay as replay  # noqa: E402


class TimeoutTest(unittest.TestCase):
    def test_replay_over_the_limit_fails_with_a_message(self):
        with tempfile.TemporaryDirectory() as tmp:
            slow = os.path.join(tmp, "slow.py")
            with open(slow, "w") as f:
                f.write("import time\ntime.sleep(30)\n")
            out = io.StringIO()
            with mock.patch.multiple(replay, MACIERZ=slow, LEDGER=slow, TIMEOUT=0.2, create=True), \
                    contextlib.redirect_stdout(out):
                rc = replay.main()
        self.assertEqual(rc, 1)
        self.assertIn("FAIL macierz replay: over the time limit of 0.2 s", out.getvalue())


if __name__ == "__main__":
    unittest.main()
