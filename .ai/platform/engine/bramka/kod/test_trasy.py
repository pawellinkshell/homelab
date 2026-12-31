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


# Every address the gate opens without a credential. A literal list on purpose: an offer that moves or adds one needs a change here (class C).
HEALTH = {
    "homepage": "192.168.51.26:3000/",
    "hoststats": "192.168.51.26:8080/api/summary",
    "beszel": "192.168.51.26:8160/api/health",
    "gatus": "192.168.51.26:8170/health",
    "immich": "192.168.51.12:2283/api/server/ping",
    "paperless": "192.168.51.12:8000/api/",
    "firefly": "192.168.51.12:8100/login",
    "firefly-api": "192.168.51.12:8100/api/v1/about",
    "poczta": "192.168.51.12:8110/",
    "jellyfin": "192.168.51.12:8096/health",
    "navidrome": "192.168.51.12:4533/ping",
    "spliit": "192.168.51.12:8120/api/health",
    "pocket-id": "192.168.51.26:1411/healthz",
    "sso": "192.168.51.26:4180/ping",
    "pytania": "192.168.51.12:11434/api/tags",
    "filebrowser": "192.168.51.12:8090/",
    "wiedza": "192.168.51.12:8175/zdrowie",
    "wiedza-strona": "192.168.51.12:8175/",
    "homeassistant": "192.168.51.11:80/manifest.json",
}
PAGES = {
    8208: "192.168.51.12:4533",
    8209: "192.168.51.12:8096",
    8210: "192.168.51.12:8110",
    8211: "192.168.51.26:1411",
    8212: "192.168.51.12:8175",
    8213: "192.168.51.12:8100",
    8214: "192.168.51.12:8120",
    8215: "192.168.51.12:8150",
    8216: "192.168.51.12:8090",
    8217: "192.168.51.12:8001",
    8218: "192.168.51.27:3000",
}

# A second page of a module: module.yaml holds one e2e, and immich's opens Immich itself (HOM-2159).
NO_E2E = {"immich-power-tools"}


def row(offer, **fields):
    return {"unit": "modules/x", "offer": offer, "url": "http://192.168.51.12:80", **fields}


class Committed(unittest.TestCase):
    catalog = json.loads(trasy.CATALOG.read_text(encoding="utf-8"))

    def test_files_follow_the_offers(self):
        for name, text in trasy.render(self.catalog).items():
            self.assertEqual((HERE / name).read_text(encoding="utf-8"), text, f"run trasy.py --write ({name})")

    def test_port_of_a_start_page_is_the_one_its_e2e_test_opens(self):
        for port, r in enumerate(self.catalog["start-pages"], trasy.FIRST):
            if r["offer"] in NO_E2E:
                continue
            unit = miniyaml.loads((AI / r["unit"] / "module.yaml").read_text(encoding="utf-8"))
            self.assertEqual(unit["smoke"]["e2e"]["port"], port, r["unit"])

    def test_addresses_are_the_listed_ones(self):
        files = trasy.render(self.catalog)
        health = re.findall(r"(?m)^import zdrowie_aplikacji (\S+) (\S+) (\S+)$", files["zdrowie.caddy"])
        self.assertEqual({name: host + path for name, host, path in health}, HEALTH)
        pages = re.findall(r"(?m)^:(\d+) \{\n\timport podglad (\S+) #", files["strony.caddy"])
        self.assertEqual({int(port): host for port, host in pages}, PAGES)

    def test_no_route_by_hand(self):
        caddy = (HERE / "Caddyfile").read_text(encoding="utf-8")
        self.assertEqual(re.findall(r"(?m)^\s*import zdrowie_aplikacji (\S+)", caddy), [])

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
