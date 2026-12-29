#!/usr/bin/env python3
"""Tests for the tile address rule in check_homepage.py (HOM-297).

Run: python3 .ai/platform/engine/checks/kod/test_check_homepage.py (needs PyYAML; skipped without it).
"""
import os
import sys
import unittest
from pathlib import Path

try:
    import yaml  # noqa: F401  (check_homepage exits at import without it)
except ImportError:
    yaml = None

ROOT = next((p for p in Path(__file__).resolve().parents if (p / ".ai").is_dir()), Path(__file__).resolve().parents[2])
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

    def test_lab_home_port_must_match_href(self):
        body = {"href": "https://lab.home:8120", "lan": "https://lab.home:8120", "tailscale": "trasa"}
        self.assertEqual(self.errs(body), [])
        e = self.errs({**body, "lan": "https://lab.home:8121"})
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



@unittest.skipIf(yaml is None, "no PyYAML")
class ProbeRule(unittest.TestCase):
    def errs(self, body, group="Dom", name="App"):
        return ch.probe_errors([{group: [{name: body}]}])

    def test_address_without_probe_fails(self):
        self.assertEqual(len(self.errs({"lan": "192.168.51.1:80", "tailscale": "trasa"})), 1)
        self.assertEqual(len(self.errs({"tailscale": "x.tail5ef6d5.ts.net"})), 1)

    def test_any_probe_passes(self):
        for k, v in (("siteMonitor", "http://x"), ("widget", {}), ("widgets", []), ("ping", "x"), ("proxmoxVMID", 1)):
            self.assertEqual(self.errs({"lan": "192.168.51.1:80", k: v}), [])

    def test_brak_without_tailscale_needs_no_probe(self):
        self.assertEqual(self.errs({"lan": "brak"}), [])
        self.assertEqual(self.errs({"href": "https://x"}), [])

    def test_exceptions(self):
        self.assertEqual(self.errs({"lan": "192.168.51.1:80"}, name="Hasła do PDF-ów"), [])
        self.assertEqual(self.errs({"lan": "192.168.51.1:80"}, group="Audyt homelaba"), [])

    def test_repo_services_pass(self):
        svc = yaml.safe_load(open(os.path.join(ROOT, ch.BASE, "config", "services.yaml"), encoding="utf-8"))
        self.assertEqual(ch.probe_errors(svc), [])


if __name__ == "__main__":
    unittest.main()
