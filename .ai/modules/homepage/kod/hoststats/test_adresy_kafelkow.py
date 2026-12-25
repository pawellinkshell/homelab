#!/usr/bin/env python3
"""Tile addresses in config/services.yaml (HOM-292).

Every app tile on a domain page (Media i pliki, Smart home, Finanse, Dokumenty, Zdrowie) that links
into the home network or the tailnet carries `lan` (IP:port or „brak”) and `tailscale`
(a *.tail5ef6d5.ts.net name or „trasa” = the LAN address over the pve subnet route).
custom.js shows both under the tile description.
Run: python3 .ai/modules/homepage/kod/hoststats/test_adresy_kafelkow.py (needs PyYAML; skipped without it).
"""
import os
import re
import unittest
from urllib.parse import urlsplit

try:
    import yaml
except ImportError:  # CT 103 has no PyYAML; CI has it
    yaml = None

CONFIG = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "config")
APP_TABS = {"Media i pliki", "Smart home", "Finanse", "Dokumenty", "Zdrowie"}
LAN_RE = re.compile(r"^(?:(?:(?:https?|smb)://)?192\.168\.51\.\d{1,3}|https://lab\.home):\d{1,5}$")  # lab.home: HOM-1940
TS_RE = re.compile(r"^[a-z0-9-]+\.tail5ef6d5\.ts\.net(?::\d{1,5})?$")
HOME_RE = re.compile(r"^https?://(?:192\.168\.51\.\d{1,3}|[a-z0-9-]+\.tail5ef6d5\.ts\.net)(?::\d+)?(?:/|$)")


def load(name):
    with open(os.path.join(CONFIG, name), encoding="utf-8") as f:
        return yaml.safe_load(f)


def tiles():
    """Yields (tab, group, tile name, tile body) for every tile in services.yaml."""
    layout = load("settings.yaml").get("layout") or {}
    for group in load("services.yaml"):
        for gname, entries in group.items():
            tab = (layout.get(gname) or {}).get("tab")
            for entry in entries or []:
                for name, body in entry.items():
                    if isinstance(body, dict):
                        yield tab, gname, name, body


@unittest.skipIf(yaml is None, "no PyYAML")
class Addresses(unittest.TestCase):
    def test_app_tiles_have_both_addresses(self):
        missing = []
        for tab, group, name, body in tiles():
            links = [body.get("href", ""), body.get("siteMonitor", "")]
            if tab in APP_TABS and any(HOME_RE.match(str(u)) for u in links):
                if not body.get("lan") or not body.get("tailscale"):
                    missing.append(f"{tab} → {group} → {name}")
        self.assertEqual(missing, [], "tiles without `lan` or `tailscale`")

    def test_address_format(self):
        for _, _, name, body in tiles():
            if "lan" not in body and "tailscale" not in body:
                continue
            lan, ts = str(body.get("lan", "")), str(body.get("tailscale", ""))
            with self.subTest(tile=name):
                self.assertTrue(lan == "brak" or LAN_RE.match(lan), f"lan: {lan!r}")
                self.assertTrue(ts == "trasa" or TS_RE.match(ts), f"tailscale: {ts!r}")
                self.assertFalse(lan == "brak" and ts == "trasa", "no address at all")

    def test_lan_matches_href(self):
        """A tile that links to a LAN address shows that same host and port."""
        for _, _, name, body in tiles():
            href, lan = str(body.get("href", "")), str(body.get("lan", ""))
            if not lan or lan == "brak" or not href.startswith(("http://192.168.51.", "https://192.168.51.")):
                continue
            u = urlsplit(href)
            port = u.port or (443 if u.scheme == "https" else 80)
            with self.subTest(tile=name):
                self.assertEqual(re.sub(r"^[a-z]+://", "", lan), f"{u.hostname}:{port}")

    def test_tailscale_matches_href(self):
        """A tile that links to a tailnet name shows that same name."""
        for _, _, name, body in tiles():
            href, ts = str(body.get("href", "")), str(body.get("tailscale", ""))
            u = urlsplit(href)
            if not ts or ts == "trasa" or not (u.hostname or "").endswith(".ts.net"):
                continue
            with self.subTest(tile=name):
                self.assertEqual(ts, u.netloc)


if __name__ == "__main__":
    unittest.main()
