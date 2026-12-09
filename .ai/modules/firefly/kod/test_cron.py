#!/usr/bin/env python3
"""Unit tests for cron.py (HOM-124): python3 .ai/modules/firefly/kod/test_cron.py"""
import contextlib
import datetime
import importlib.util
import io
import os
import unittest
import urllib.error
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("cron", os.path.join(HERE, "cron.py"))
c = importlib.util.module_from_spec(spec)
spec.loader.exec_module(c)

TOKEN = "t" * 32  # fake, low entropy on purpose (gitleaks)


class FakeResponse:
    status = 200

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class NextRun(unittest.TestCase):
    def test_before_three(self):
        now = datetime.datetime(2026, 11, 11, 1, 30)
        self.assertEqual(c.seconds_until_next_run(now), 90 * 60)

    def test_exactly_three_waits_a_day(self):
        now = datetime.datetime(2026, 11, 11, 3, 0)
        self.assertEqual(c.seconds_until_next_run(now), 24 * 3600)

    def test_after_three(self):
        now = datetime.datetime(2026, 11, 11, 4, 0)
        self.assertEqual(c.seconds_until_next_run(now), 23 * 3600)


class RunOnce(unittest.TestCase):
    def run_captured(self, side_effect):
        out = io.StringIO()
        with mock.patch.object(c.urllib.request, "urlopen", side_effect=side_effect) as m, \
                contextlib.redirect_stdout(out):
            ok = c.run_once(TOKEN)
        return ok, out.getvalue(), m

    def test_success(self):
        ok, out, m = self.run_captured(lambda *a, **k: FakeResponse())
        self.assertTrue(ok)
        self.assertIn("HTTP 200", out)
        self.assertEqual(m.call_args[0][0], c.URL + TOKEN)
        self.assertNotIn(TOKEN, out)

    def test_error_does_not_raise_or_leak_token(self):
        for exc in (urllib.error.URLError("refused"),
                    urllib.error.HTTPError(c.URL + TOKEN, 500, "boom", {}, None),
                    RuntimeError(f"failed for {c.URL}{TOKEN}")):
            ok, out, _ = self.run_captured(exc)
            self.assertFalse(ok)
            self.assertIn("ERROR", out)
            self.assertNotIn(TOKEN, out)


class Retry(unittest.TestCase):
    def test_retries_until_success(self):
        sleeps = []
        with mock.patch.object(c, "run_once", side_effect=[False, False, True]) as m:
            self.assertTrue(c.run_with_retry(TOKEN, sleep=sleeps.append))
        self.assertEqual(m.call_count, 3)
        self.assertEqual(sleeps, [c.RETRY_SECONDS] * 2)

    def test_gives_up(self):
        sleeps = []
        with mock.patch.object(c, "run_once", return_value=False) as m:
            self.assertFalse(c.run_with_retry(TOKEN, sleep=sleeps.append))
        self.assertEqual(m.call_count, c.ATTEMPTS)
        self.assertEqual(len(sleeps), c.ATTEMPTS - 1)


if __name__ == "__main__":
    unittest.main()
