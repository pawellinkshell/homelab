"""Tests for scripts/audyt/buduj.py (HOM-415)."""
import subprocess
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import buduj  # noqa: E402


class CalendarTest(unittest.TestCase):
    def test_daily_time(self):
        r = buduj.parse_calendar("*-*-* 03:30:00")
        self.assertEqual(r["at"], [[3, 30]])
        self.assertIsNone(r["days"])

    def test_weekday(self):
        r = buduj.parse_calendar("Mon *-*-* 06:40")
        self.assertEqual(r["at"], [[6, 40]])
        self.assertEqual(len(r["days"]), 1)

    def test_every(self):
        r = buduj.parse_calendar("*:00/15")
        self.assertEqual(r["every"], 15)

    def test_unknown(self):
        self.assertIsNone(buduj.parse_calendar("hourly"))

    def test_span(self):
        self.assertEqual(buduj.parse_span("15min"), 15)
        self.assertEqual(buduj.parse_span("2h"), 120)
        self.assertEqual(buduj.parse_span("900s"), 15)
        self.assertIsNone(buduj.parse_span("soon"))


class FreshnessTest(unittest.TestCase):
    def test_page_is_up_to_date(self):
        r = subprocess.run([sys.executable, str(Path(buduj.__file__)), "--sprawdz"],
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)


if __name__ == "__main__":
    unittest.main()
