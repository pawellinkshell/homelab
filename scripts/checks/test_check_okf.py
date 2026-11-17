#!/usr/bin/env python3
"""Tests for check_okf.py (HOM-185)."""
import datetime as dt
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import check_okf as c  # noqa: E402

CARD = """---
type: Module
description: Test card.
code_refs: [deploy/foo/**, docs/foo.md]
docs: [docs/foo.md]
updated: 2026-11-13
stale_after: 2027-02-11T00:00:00Z
---
# Foo
"""
NOW = dt.datetime(2026, 11, 13, tzinfo=dt.timezone.utc)


def cards(text=CARD, cid="foo"):
    fm, err = c.parse_card(text)
    return {cid: (fm, len(text.rstrip("\n").split("\n")), err)}


class Parse(unittest.TestCase):
    def test_flat_frontmatter(self):
        fm, err = c.parse_card(CARD)
        self.assertIsNone(err)
        self.assertEqual(fm["type"], "Module")
        self.assertEqual(fm["code_refs"], ["deploy/foo/**", "docs/foo.md"])

    def test_no_frontmatter(self):
        self.assertIsNotNone(c.parse_card("# Foo\n")[1])

    def test_instant(self):
        self.assertEqual(c.parse_instant("2027-02-11T00:00:00Z").year, 2027)
        self.assertIsNone(c.parse_instant("soon"))


class Validate(unittest.TestCase):
    tracked = ["deploy/foo/a.py", "docs/foo.md"]

    def test_valid(self):
        self.assertEqual(c.validate(cards(), ["foo"], self.tracked), [])

    def test_missing_type(self):
        errs = c.validate(cards(CARD.replace("type: Module\n", "")), ["foo"], self.tracked)
        self.assertTrue(any("type" in e for e in errs))

    def test_updated_with_issue_list_fails(self):
        errs = c.validate(cards(CARD.replace("updated: 2026-11-13", "updated: 2026-11-13 (HOM-1)")), ["foo"], self.tracked)
        self.assertTrue(any("bare date" in e for e in errs))

    def test_too_long(self):
        errs = c.validate(cards(CARD + "x\n" * 60), ["foo"], self.tracked)
        self.assertTrue(any("limit 60" in e for e in errs))

    def test_not_in_index_and_dead_link(self):
        errs = c.validate(cards(), ["bar"], self.tracked)
        self.assertTrue(any("not listed" in e for e in errs))
        self.assertTrue(any("missing card bar.md" in e for e in errs))

    def test_ref_matches_nothing(self):
        errs = c.validate(cards(), ["foo"], ["docs/foo.md"])
        self.assertTrue(any("deploy/foo/**" in e for e in errs))


class Drift(unittest.TestCase):
    def test_code_change_without_card_fails(self):
        errs, touched = c.drift(["deploy/foo/a.py"], cards(), set())
        self.assertEqual(len(errs), 1)
        self.assertIn("OKF-unchanged: foo", errs[0])
        self.assertEqual(touched, {"foo"})

    def test_code_change_with_card_passes(self):
        errs, _ = c.drift(["deploy/foo/a.py", ".ai/okf/foo.md"], cards(), set())
        self.assertEqual(errs, [])

    def test_waiver(self):
        self.assertEqual(c.drift(["deploy/foo/a.py"], cards(), {"foo"})[0], [])
        self.assertEqual(c.drift(["deploy/foo/a.py"], cards(), {"all"})[0], [])

    def test_unrelated_change(self):
        errs, touched = c.drift(["deploy/bar/a.py"], cards(), set())
        self.assertEqual((errs, touched), ([], set()))


class Staleness(unittest.TestCase):
    def test_fresh(self):
        self.assertEqual(c.staleness(cards(), {"foo"}, NOW), ([], []))

    def test_warn_within_14_days(self):
        errs, warns = c.staleness(cards(), set(), dt.datetime(2027, 2, 1, tzinfo=dt.timezone.utc))
        self.assertEqual(errs, [])
        self.assertEqual(len(warns), 1)

    def test_past_fails_only_when_touched(self):
        later = dt.datetime(2027, 3, 1, tzinfo=dt.timezone.utc)
        self.assertEqual(len(c.staleness(cards(), {"foo"}, later)[0]), 1)
        errs, warns = c.staleness(cards(), set(), later)
        self.assertEqual((len(errs), len(warns)), (0, 1))


class RepoCards(unittest.TestCase):
    def test_repo_cards_valid(self):
        tracked = c.git("ls-files").splitlines()
        self.assertEqual(c.validate(c.load_cards(), c.index_links(), tracked), [])


if __name__ == "__main__":
    unittest.main()
