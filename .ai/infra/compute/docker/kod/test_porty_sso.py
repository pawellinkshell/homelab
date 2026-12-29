#!/usr/bin/env python3
"""HOM-1940: an app behind `import sso` in Caddy has its direct LAN port closed by a firewall unit."""
import pathlib
import re
import unittest

AI = pathlib.Path(__file__).resolve().parents[4]
CADDY = AI / "infra/compute/lab/kod/Caddyfile"
UNITS = [AI / "infra/compute/docker/kod/ct/porty-sso.service",
         AI / "infra/compute/krytyczne/kod/ct/panel-3000.service",
         AI / "infra/compute/krytyczne/kod/ct/panel-3001.service"]


def behind_sso():
    """ip:port of every upstream in a Caddy site that imports sso."""
    out = set()
    for block in re.split(r"(?m)^(?=\S)", CADDY.read_text(encoding="utf-8")):
        if block.startswith("https://") and re.search(r"(?m)^\s*import sso ", block):
            out.update(re.findall(r"reverse_proxy (192\.168\.51\.\d+:\d+)", block))
    return out - {"192.168.51.26:4180"}  # oauth2-proxy is the login itself


def closed():
    """ip:port -> allowed sources, read from the units."""
    out = {}
    for unit in UNITS:
        text = unit.read_text(encoding="utf-8")
        ip = re.search(r"--ctorigdst (\S+)", text)[1]
        ports = (re.search(r"for p in ([\d ]+);", text) or re.search(r"--ctorigdstport (\d+)", text))[1].split()
        sources = set(re.findall(r"-s (192\.168\.51\.\d+) -j RETURN", text))
        for port in ports:
            out[f"{ip}:{port}"] = sources
    return out


class PortySso(unittest.TestCase):
    def test_every_sso_upstream_is_closed(self):
        self.assertTrue(behind_sso())
        self.assertEqual(behind_sso() - set(closed()), set())

    def test_caddy_and_gate_stay_allowed(self):
        for port, sources in closed().items():
            self.assertLessEqual({"192.168.51.24", "192.168.51.25"}, sources, port)

    def test_monitor_and_screenshots_stay_allowed(self):
        for port in ("8120", "1984", "8175", "8001"):
            self.assertIn("192.168.51.26", closed()[f"192.168.51.12:{port}"])  # Gatus, tiles
        self.assertIn("192.168.51.12", closed()["192.168.51.26:3001"])  # zrzuty.py --panel dom

    def test_only_outside_traffic(self):
        # containers of the same CT (paragony -> Spliit) are not filtered
        for unit in (UNITS[0], UNITS[2]):
            self.assertIn("-i eth0", unit.read_text(encoding="utf-8"))

    def test_docker_restart_keeps_the_rule(self):
        # HOM-2070: these directives stop the unit with dockerd, and ExecStop lifts the rule
        firewall = {u for u in AI.rglob("*.service") if "DOCKER-USER" in u.read_text(encoding="utf-8")}
        self.assertLessEqual(set(UNITS), firewall)
        for unit in sorted(firewall):
            with self.subTest(unit=unit.name):
                self.assertNotRegex(unit.read_text(encoding="utf-8"),
                                    r"(?m)^\s*(Requires|BindsTo|PartOf)\s*=.*\bdocker\.service\b")


if __name__ == "__main__":
    unittest.main()
