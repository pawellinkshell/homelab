#!/usr/bin/env python3
"""Tests for check_okf.py (HOM-185)."""
import datetime as dt
import os
import shutil
import sys
import tempfile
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
        self.assertTrue(any("missing card .ai/okf/bar.md" in e for e in errs))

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


MOVED = """---
type: Module
description: Moved.
moved_to: .ai/cezar/services/foo/card.md
updated: 2026-11-19
---
# Moved
"""
SERVICE_CARD = CARD.replace("type: Module\n", "type: Module\nservice: foo\ndomain: things\n")


class ServiceFolders(unittest.TestCase):
    """HOM-380: .ai/cezar/services/<service>/ with card id services/<service>."""

    def test_ids_and_paths(self):
        self.assertEqual(c.card_file("services/foo"), ".ai/cezar/services/foo/card.md")
        self.assertEqual(c.card_id(".ai/cezar/services/foo/card.md"), "services/foo")
        self.assertEqual(c.card_id(".ai/okf/foo.md"), "foo")
        self.assertIsNone(c.card_id(".ai/cezar/services/foo/generated.md"))

    def test_drift_counts_service_card(self):
        svc = cards(SERVICE_CARD, "services/foo")
        self.assertEqual(c.drift(["deploy/foo/a.py", ".ai/cezar/services/foo/card.md"], svc, set())[0], [])
        errs, _ = c.drift(["deploy/foo/a.py"], svc, set())
        self.assertIn(".ai/cezar/services/foo/card.md not updated", errs[0])

    def test_moved_card(self):
        tracked = ["deploy/foo/a.py", "docs/foo.md", ".ai/cezar/services/foo/card.md"]
        self.assertEqual(c.validate(cards(MOVED, "old"), ["old"], tracked), [])
        errs = c.validate(cards(MOVED, "old"), ["old"], tracked[:2])
        self.assertTrue(any("moved_to" in e for e in errs))
        self.assertEqual(c.staleness(cards(MOVED, "old"), {"old"}, NOW), ([], []))
        self.assertEqual(c.drift(["deploy/foo/a.py"], cards(MOVED, "old"), set())[0], [])

    def make(self, files):
        root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, root)
        for rel, text in files.items():
            path = os.path.join(root, rel)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", encoding="utf-8") as f:
                f.write(text)
        return root

    def folder(self, **over):
        base = ".ai/cezar/services/foo/"
        files = {base + "card.md": SERVICE_CARD, base + "generated.md": "x\n",
                 base + "invariants.yaml": "service: foo\ninvariants: []\n",
                 base + "events.yaml": "service: foo\nemits: []\n", base + "agent.yaml": "service: foo\n",
                 ".ai/cezar/domains/things.yaml": "domain: things\nservices: [foo]\n", ".ai/okf/x.md": CARD}
        files.update({base + k.replace("_", "."): v for k, v in over.items()})
        return {k: v for k, v in files.items() if v is not None}

    def test_valid_folder(self):
        root = self.make(self.folder())
        self.assertEqual(c.validate_services(root), [])
        self.assertIn("services/foo", c.load_cards(root))

    def test_missing_file_and_wrong_service(self):
        errs = c.validate_services(self.make(self.folder(agent_yaml=None, events_yaml="service: bar\n")))
        self.assertTrue(any("agent.yaml missing" in e for e in errs), errs)
        self.assertTrue(any("events.yaml: needs top-level 'service: foo'" in e for e in errs), errs)

    def test_domain_must_list_service(self):
        files = self.folder()
        files[".ai/cezar/domains/things.yaml"] = "domain: things\nservices: [bar]\n"
        errs = c.validate_services(self.make(files))
        self.assertTrue(any("bar has no folder" in e for e in errs), errs)
        self.assertTrue(any("domain things has no" in e for e in errs), errs)

    def test_index_links_service_cards(self):
        root = self.make({".ai/okf/index.md": "* [a](a.md)\n* [foo](../cezar/services/foo/card.md)\n"})
        self.assertEqual(c.index_links(root), ["a", "services/foo"])


class RepoCards(unittest.TestCase):
    def test_repo_cards_valid(self):
        tracked = c.git("ls-files").splitlines()
        self.assertEqual(c.validate(c.load_cards(), c.index_links(), tracked), [])

    def test_repo_service_folders_valid(self):
        self.assertEqual(c.validate_services(), [])


if __name__ == "__main__":
    unittest.main()
