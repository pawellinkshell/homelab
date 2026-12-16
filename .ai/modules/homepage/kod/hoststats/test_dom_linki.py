#!/usr/bin/env python3
"""Panel „Dom” shortcuts take one route (HOM-446): https://lab.home (HTTPS with the home CA, SSO).
No http://, no IP address. The only exception is Vaultwarden, which stays tailnet-only by the
owner's decision (HOM-230, .ai/infra/compute/lab/kod/README.md: „Vaultwarden zostaje przy Tailscale”).
Run: python3 .ai/modules/homepage/kod/hoststats/test_dom_linki.py (needs PyYAML; skipped without it).
"""
import os
import re
import unittest
from urllib.parse import urlsplit

try:
    import yaml
except ImportError:  # CT 103 has no PyYAML; CI has it
    yaml = None

DOM = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "dom")
EXCEPTIONS = {"vault.tail5ef6d5.ts.net": "Vaultwarden: tylko Tailscale (HOM-230)"}
IP_RE = re.compile(r"^\d{1,3}(\.\d{1,3}){3}$")


def hrefs():
    """(file, name, href) of every service and bookmark on the Dom panel."""
    out = []
    for fname in ("services.yaml", "bookmarks.yaml"):
        data = yaml.safe_load(open(os.path.join(DOM, fname), encoding="utf-8")) or []
        for group in data:
            for _, items in group.items():
                for item in items or []:
                    for name, body in item.items():
                        if isinstance(body, list):  # bookmarks: list of {abbr, href}
                            body = {k: v for d in body for k, v in d.items()}
                        if isinstance(body, dict) and body.get("href"):
                            out.append((fname, name, str(body["href"])))
    return out


@unittest.skipIf(yaml is None, "PyYAML missing")
class DomLinks(unittest.TestCase):
    def test_there_are_links(self):
        self.assertGreater(len(hrefs()), 5)

    def test_one_route(self):
        for fname, name, href in hrefs():
            u = urlsplit(href)
            with self.subTest(file=fname, shortcut=name, href=href):
                self.assertEqual(u.scheme, "https", "no http:// or other schemes")
                self.assertFalse(IP_RE.match(u.hostname or ""), "no IP address")
                self.assertIn(u.hostname, {"lab.home", *EXCEPTIONS}, "only lab.home (or a listed exception)")


if __name__ == "__main__":
    unittest.main()
