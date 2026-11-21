#!/usr/bin/env python3
"""Tests for the tile address rule in check_homepage.py (HOM-297).

Run: python3 scripts/checks/test_check_homepage.py (needs PyYAML; skipped without it).
"""
import os
import sys
import unittest

try:
    import yaml  # noqa: F401  (check_homepage exits at import without it)
except ImportError:
    yaml = None

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
if yaml is not None:
    import check_homepage as ch

LAYOUT = {"Dom": {"tab": "Smart home"}, "Hosty": {"tab": "Infrastruktura"}}


def services(body, group="Dom"):
    return [{group: [{"App": body}]}]


@unittest.skipIf(yaml is None, "no PyYAML")
class AddressRule(unittest.TestCase):
    def errs(self, body, group="Dom"):
        return ch.address_errors(LAYOUT, services(body, group))

    def test_app_tile_without_addresses_fails(self):
        self.assertEqual(len(self.errs({"href": "http://192.168.51.11:8123"})), 1)

    def test_app_tile_with_addresses_passes(self):
        self.assertEqual(self.errs({"href": "http://192.168.51.11:8123", "lan": "192.168.51.11:8123",
                                    "tailscale": "ha.tail5ef6d5.ts.net"}), [])

    def test_trasa_and_brak(self):
        self.assertEqual(self.errs({"href": "https://x.tail5ef6d5.ts.net", "lan": "brak",
                                    "tailscale": "x.tail5ef6d5.ts.net"}), [])
        self.assertEqual(len(self.errs({"href": "https://example.com", "lan": "brak", "tailscale": "trasa"})), 1)

    def test_lan_must_match_href(self):
        e = self.errs({"href": "http://192.168.51.12:8000", "lan": "192.168.51.12:8001", "tailscale": "trasa"})
        self.assertEqual(len(e), 1)
        self.assertIn("href", e[0])

    def test_default_ports_and_scheme(self):
        self.assertEqual(self.errs({"href": "https://192.168.51.10", "lan": "https://192.168.51.10:443",
                                    "tailscale": "trasa"}), [])

    def test_tailscale_must_match_href(self):
        e = self.errs({"href": "https://a.tail5ef6d5.ts.net", "lan": "brak", "tailscale": "b.tail5ef6d5.ts.net"})
        self.assertEqual(len(e), 1)

    def test_bad_format(self):
        self.assertEqual(len(self.errs({"href": "https://example.com", "lan": "10.0.0.1:80", "tailscale": "trasa"})), 1)
        self.assertEqual(len(self.errs({"href": "https://example.com", "lan": "brak", "tailscale": "x.ts.net"})), 1)

    def test_other_pages_need_no_addresses(self):
        self.assertEqual(self.errs({"href": "http://192.168.51.10:8006"}, group="Hosty"), [])

    def test_external_link_needs_no_addresses(self):
        self.assertEqual(self.errs({"href": "https://github.com"}), [])


@unittest.skipIf(yaml is None, "PyYAML missing")
class BookmarkRule(unittest.TestCase):
    """Zakładki „Poza domem” (HOM-445)."""

    SERVICES = [{"Dom": [{"App": {"tailscale": "app.tail5ef6d5.ts.net"}},
                         {"Port": {"tailscale": "app.tail5ef6d5.ts.net:8443"}},
                         {"Trasa": {"tailscale": "trasa"}}]}]

    def marks(self, *hrefs, group="Poza domem (Tailscale)"):
        return [{group: [{f"B{i}": [{"href": h}]} for i, h in enumerate(hrefs)]}]

    def test_all_present(self):
        marks = self.marks("https://app.tail5ef6d5.ts.net", "https://app.tail5ef6d5.ts.net:8443/x")
        self.assertEqual(ch.bookmark_errors(self.SERVICES, marks), [])

    def test_missing_port_variant(self):
        errs = ch.bookmark_errors(self.SERVICES, self.marks("https://app.tail5ef6d5.ts.net"))
        self.assertEqual(len(errs), 1)
        self.assertIn("app.tail5ef6d5.ts.net:8443", errs[0])

    def test_other_group_does_not_count(self):
        marks = self.marks("https://app.tail5ef6d5.ts.net", "https://app.tail5ef6d5.ts.net:8443", group="Linki")
        self.assertEqual(len(ch.bookmark_errors(self.SERVICES, marks)), 2)


if __name__ == "__main__":
    unittest.main()
