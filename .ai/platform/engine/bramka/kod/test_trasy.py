#!/usr/bin/env python3
"""Tests of trasy.py (HOM-2144). Run: python3 .ai/platform/engine/bramka/kod/test_trasy.py"""
import json
import re
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
AI = HERE.parents[3]
sys.path[:0] = [str(HERE), str(AI / "platform/engine/okf/kod")]
import miniyaml  # noqa: E402
import trasy  # noqa: E402


def row(offer, **fields):
    return {"unit": "modules/x", "offer": offer, "url": "http://192.168.51.12:80", **fields}


class Committed(unittest.TestCase):
    catalog = json.loads(trasy.CATALOG.read_text(encoding="utf-8"))

    def test_files_follow_the_offers(self):
        for name, text in trasy.render(self.catalog).items():
            self.assertEqual((HERE / name).read_text(encoding="utf-8"), text, f"run trasy.py --write ({name})")

    def test_port_of_a_start_page_is_the_one_its_e2e_test_opens(self):
        for port, r in enumerate(self.catalog["start-pages"], trasy.FIRST):
            unit = miniyaml.loads((AI / r["unit"] / "module.yaml").read_text(encoding="utf-8"))
            self.assertEqual(unit["smoke"]["e2e"]["port"], port, r["unit"])

    def test_no_route_by_hand_repeats_an_offer(self):
        by_hand = re.findall(r"^\s*import zdrowie_aplikacji (\S+)", (HERE / "Caddyfile").read_text(encoding="utf-8"), re.M)
        self.assertEqual(set(by_hand) & {r["offer"] for r in self.catalog["health"]}, set())

    def test_shipped_everywhere(self):
        caddy = (HERE / "Caddyfile").read_text(encoding="utf-8")
        files = json.loads((HERE / "manifest.json").read_text(encoding="utf-8"))["files"]
        for name in trasy.render(self.catalog):
            self.assertRegex(caddy, rf"(?m)^\s*import {name}$")
            self.assertIn({"src": name, "dest": f"/usr/local/lib/bramka/{name}", "mode": "0644",
                           "restart": ["bramka.service"]}, files)
            for other in ("docker-compose.yml", "ct/setup.sh", "utworz-ct.sh"):
                self.assertIn(name, (HERE / other).read_text(encoding="utf-8"), other)


class Refused(unittest.TestCase):
    def test_health(self):
        for rows in ([row("a")],
                     [row("a", health="http://192.168.51.12:80/x"), row("a", health="http://192.168.51.12:80/y")],
                     [row("a", health="http://192.168.51.12:80/x y")], [row("a", health="http://192.168.51.12:80/{env.X}")],
                     [row("a", health="https://192.168.51.12:80/")]):
            with self.assertRaises(ValueError, msg=str(rows)):
                trasy.health(rows)

    def test_pages(self):
        with self.assertRaises(ValueError):
            trasy.pages([row("a", url="http://192.168.51.12:80/sub")])
        trasy.pages([row("a")] * 11)
        with self.assertRaises(ValueError):
            trasy.pages([row("a")] * 12)


if __name__ == "__main__":
    unittest.main()
