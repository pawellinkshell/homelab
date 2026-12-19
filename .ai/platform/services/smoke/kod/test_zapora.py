#!/usr/bin/env python3
"""Tests for zapora.py and the firewall files it checks (HOM-247)."""
import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import zapora  # noqa: E402

FW_DIR = os.path.join(HERE, *[".."] * 5, ".ai", "platform", "engine", "zapora-agentow", "kod")
CT = {"192.168.51.15": "103.fw", "192.168.51.16": "104.fw"}
RULE = re.compile(r"^OUT (ACCEPT|REJECT) -dest (\S+)(?: -p (\w+))?(?: -dport (\S+))?")


def rules(name):
    out = []
    with open(os.path.join(FW_DIR, name), encoding="utf-8") as f:
        for line in f:
            m = RULE.match(line)
            if m:
                out.append(m.groups())
    return out


def ports(spec):
    if spec is None:
        return None
    out = set()
    for part in spec.split(","):
        lo, _, hi = part.partition(":")
        out |= set(range(int(lo), int(hi or lo) + 1))
    return out


def verdict(fw, host, port):
    """First matching rule for a TCP connect; ACCEPT when none matches (policy_out ACCEPT)."""
    for action, dest, proto, dport in fw:
        if dest.endswith("/24") and not host.startswith(dest.rsplit(".", 1)[0] + "."):
            continue
        if not dest.endswith("/24") and dest != host:
            continue
        if proto not in (None, "tcp"):
            continue
        if dport is not None and port not in ports(dport):
            continue
        return action
    return "ACCEPT"


class FirewallFiles(unittest.TestCase):
    def test_probe_lists_match_the_rules(self):
        """Every door zapora.py expects open is accepted by the rule file, every closed one rejected."""
        for ip, name in CT.items():
            fw = rules(name)
            for host, port, label in zapora.EXPECT[ip]["open"]:
                self.assertEqual(verdict(fw, host, port), "ACCEPT", f"{name}: {label}")
            for host, port, label in zapora.EXPECT[ip]["closed"]:
                self.assertEqual(verdict(fw, host, port), "REJECT", f"{name}: {label}")

    def test_files_enable_filtering_and_end_with_a_lan_reject(self):
        for name in CT.values():
            text = open(os.path.join(FW_DIR, name), encoding="utf-8").read()
            self.assertIn("enable: 1", text)
            self.assertIn("policy_out: ACCEPT", text)  # internet stays open
            v4 = [r for r in rules(name) if ":" not in r[1]]
            self.assertEqual(v4[-1][:2], ("REJECT", "192.168.51.0/24"), name)
        self.assertIn("enable: 0", open(os.path.join(FW_DIR, "host.fw"), encoding="utf-8").read())

    def test_orca_ssh_from_laptop_stays_open(self):
        """HOM-660: Orca on the owner's laptop (DHCP address) reaches its server in CT 104 over SSH;
        incoming traffic is not filtered and no IN rule narrows it."""
        text = open(os.path.join(FW_DIR, "104.fw"), encoding="utf-8").read()
        self.assertIn("policy_in: ACCEPT", text)
        self.assertNotRegex(text, r"(?m)^IN ")
        self.assertIn("Orca", text)

    def test_internet_is_not_touched(self):
        for name in CT.values():
            self.assertEqual(verdict(rules(name), "160.79.104.10", 443), "ACCEPT")


class Probe(unittest.TestCase):
    def test_check_marks_mismatches(self):
        rows = zapora.check("192.168.51.16", connect=lambda h, p: "open")
        self.assertTrue(all(r["ok"] == (r["oczekiwano"] == "open") for r in rows))
        self.assertEqual(zapora.main(["--ip", "10.0.0.1"]), 2)

    def test_probe_closed_port(self):
        self.assertEqual(zapora.probe("127.0.0.1", 9, timeout=0.5), "closed")


if __name__ == "__main__":
    unittest.main()
