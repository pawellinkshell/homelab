#!/usr/bin/env python3
"""No Homepage tile, bookmark or lab.home route leads to the Cezar panel (HOM-1102, K7 of HOM-662).

Cezar is being stopped (K6); the CT 104 tile and Gatus check the Orca registry health route (HOM-1106).
Run: python3 .ai/modules/homepage/kod/hoststats/test_bez_panelu_cezara.py (needs PyYAML; skipped without it).
"""
import os
import re
import unittest

try:
    import yaml
except ImportError:  # CT 103 has no PyYAML; CI has it
    yaml = None

HERE = os.path.dirname(os.path.abspath(__file__))
CONFIG = os.path.join(HERE, "..", "config")
LAB = os.path.join(HERE, "..", "..", "..", "..", "..", "deploy", "lab")
CEZAR_UI = re.compile(r"^(?:https?://(?:cezar\.home|192\.168\.51\.16)(?::80)?/?$"
                      r"|https?://cezar\.tail5ef6d5\.ts\.net|https://lab\.home:4321)")
ORCA_HEALTH = "http://192.168.51.16/orca/zdrowie"


def read(*path):
    with open(os.path.join(*path), encoding="utf-8") as f:
        return f.read()


def links(node):
    """Yields every href and siteMonitor value anywhere in a parsed YAML tree."""
    if isinstance(node, dict):
        for key, value in node.items():
            if key in ("href", "siteMonitor") and isinstance(value, str):
                yield value
            else:
                yield from links(value)
    elif isinstance(node, list):
        for item in node:
            yield from links(item)


def tile(name):
    for group in yaml.safe_load(read(CONFIG, "services.yaml")):
        for entries in group.values():
            for entry in entries or []:
                if name in entry:
                    return entry[name]
    return None


@unittest.skipIf(yaml is None, "no PyYAML")
class Homepage(unittest.TestCase):
    def test_no_link_to_cezar_panel(self):
        for name in ("services.yaml", "bookmarks.yaml"):
            with self.subTest(file=name):
                bad = [u for u in links(yaml.safe_load(read(CONFIG, name))) if CEZAR_UI.match(u)]
                self.assertEqual(bad, [])

    def test_ct104_tile_monitors_orca_health(self):
        # HOM-1106: the only password-free path in CT 104 Caddy; 401 on any other path would count as up
        body = tile("Orca (CT 104)")
        self.assertIsNotNone(body, "tile „Orca (CT 104)” missing")
        self.assertEqual(body.get("proxmoxVMID"), 104)
        self.assertEqual(body.get("siteMonitor"), ORCA_HEALTH)

    def test_gatus_checks_orca_registry_not_cezar(self):
        # after K6 Caddy answers 502 on /, so Gatus checks the registry health route (HOM-1106)
        endpoints = yaml.safe_load(read(HERE, "..", "gatus", "config.yaml"))["endpoints"]
        self.assertEqual([e["name"] for e in endpoints if CEZAR_UI.match(e.get("url", ""))], [])
        orca = [e for e in endpoints if e.get("url") == ORCA_HEALTH]
        self.assertEqual(len(orca), 1)
        self.assertIn("[STATUS] == 200", orca[0]["conditions"])

    def test_cost_label_names_ct104_runs(self):
        labels = [m.get("label") for m in tile("Claude — limity")["widget"]["mappings"]
                  if m.get("field") == "cezar_ct104"]
        self.assertEqual(labels, ["Przebiegi CT 104 (wycena API)"])


class Lab(unittest.TestCase):
    def test_no_route_to_cezar(self):
        self.assertIsNone(re.search(r"(?m)^https://lab\.home:4321\b", read(LAB, "Caddyfile")))
        self.assertNotIn("lab.home:4321", read(LAB, "strona", "index.html"))


if __name__ == "__main__":
    unittest.main()
