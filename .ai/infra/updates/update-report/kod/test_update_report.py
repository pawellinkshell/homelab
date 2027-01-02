#!/usr/bin/env python3
"""Tests for update-report: VM versions (HOM-2239) and agent activity counters (HOM-133).
Run: python3 .ai/infra/updates/update-report/kod/test_update_report.py"""
import datetime
import importlib.machinery
import importlib.util
import json
import os
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
loader = importlib.machinery.SourceFileLoader("update_report", os.path.join(HERE, "update-report"))
spec = importlib.util.spec_from_loader("update_report", loader)
ur = importlib.util.module_from_spec(spec)
loader.exec_module(ur)

NOW = datetime.datetime(2026, 11, 13, 12, 0).timestamp()


def jsonl(path, rows, junk=False):
    with open(path, "w") as f:
        if junk:
            f.write("not json\n")
        for r in rows:
            f.write(json.dumps(r) + "\n")


class VmGuests(unittest.TestCase):
    LIST = ("      VMID NAME                 STATUS     MEM(MB)    BOOTDISK(GB) PID\n"
            "       100 first                running    4096              32.00 1234\n"
            "       120 second               stopped    2048              16.00 0\n"
            "       121 no-agent             running    2048              16.00 99")

    def fake_run(self, cmd, timeout=60):
        if cmd == ["qm", "list"]:
            return 0, self.LIST
        if cmd == ["qm", "agent", "100", "get-osinfo"]:
            return 0, json.dumps({"result": {"pretty-name": "Some OS 18.4", "version-id": "18.4"}})
        return 255, "QEMU guest agent is not running"

    def test_running_vms_by_vmid(self):
        with mock.patch.object(ur, "run", self.fake_run):
            self.assertEqual(ur.vm_guests(), {"100": {"os": "Some OS 18.4", "os_version": "18.4"},
                                              "121": {"os": None}})

    def test_qm_failure_is_empty(self):
        with mock.patch.object(ur, "run", lambda cmd, timeout=60: (1, "error")):
            self.assertEqual(ur.vm_guests(), {})


class Agents(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.ops = os.path.join(self.tmp.name, "pve-op.jsonl")
        self.gate = os.path.join(self.tmp.name, "decisions.jsonl")
        ur.PVE_OP_LOG, ur.GATE_LOG = self.ops, self.gate

    def test_missing_logs_mean_not_installed(self):
        a = ur.agents(NOW)
        self.assertEqual(a["days"][0], "2026-11-13")
        self.assertEqual(len(a["days"]), 7)
        self.assertIsNone(a["lane1"])
        self.assertIsNone(a["lane2"])

    def test_lane1(self):
        jsonl(self.ops, [
            {"ts": "2026-11-13T01:00:00+01:00", "request": "status 101", "decision": "executed", "rc": 0},
            {"ts": "2026-11-13T02:00:00+01:00", "request": "deploy x", "decision": "executed", "rc": 1},
            {"ts": "2026-11-13T03:00:00+01:00", "request": "rm -rf /", "decision": "denied", "rc": 3},
            {"ts": "2026-11-13T04:00:00+01:00", "request": "can-i deploy x", "decision": "executed", "rc": 0},
            {"ts": "2026-11-12T04:00:00+01:00", "request": "status 101", "decision": "shadow", "rc": 0},
            {"ts": "2026-11-01T04:00:00+01:00", "request": "status 101", "decision": "executed", "rc": 0},
        ], junk=True)
        l1 = ur.agents(NOW)["lane1"]
        self.assertEqual(l1["2026-11-13"], {"all": 3, "ok": 1, "failed": 1, "denied": 1, "shadow": 0, "checks": 1})
        self.assertEqual(l1["2026-11-12"]["shadow"], 1)
        self.assertNotIn("2026-11-01", l1)

    def test_lane2_and_3(self):
        jsonl(self.gate, [
            {"ts": "2026-11-13T01:00:00+0100", "lane": 2, "decision": "allow", "layer": "readlist"},
            {"ts": "2026-11-13T01:01:00+0100", "lane": 2, "decision": "allow", "layer": "jev"},
            {"ts": "2026-11-13T01:02:00+0100", "lane": 2, "decision": "stop", "layer": "jev"},
            {"ts": "2026-11-13T01:03:00+0100", "lane": 2, "decision": "stop", "layer": "jev-error"},
            {"ts": "2026-11-13T01:04:00+0100", "lane": 2, "decision": "stop", "layer": "rule"},
            {"ts": "2026-11-13T01:05:00+0100", "lane": 2, "decision": "stop", "layer": "gate-error"},
            {"ts": "2026-11-13T01:06:00+0100", "lane": 2, "decision": "stop", "layer": "toggle"},
            {"ts": "2026-11-13T01:07:00+0100", "lane": 2, "decision": "allow", "layer": "shadow"},
            {"ts": "2026-11-13T01:08:00+0100", "lane": 3, "decision": "allow", "layer": "owner",
             "would": {"decision": "stop", "layer": "jev"}},
            {"ts": "2026-11-13T01:09:00+0100", "lane": 3, "decision": "allow", "layer": "owner",
             "would": {"decision": "allow", "layer": "readlist"}},
        ])
        c = ur.agents(NOW)["lane2"]["2026-11-13"]
        self.assertEqual(c, {"auto": 2, "stopped": 4, "jev": 2, "rule": 1, "off": 1, "shadow": 1,
                             "ask": 2, "ask_would_stop": 1})

    def test_tail_skips_cut_first_line(self):
        rows = [{"ts": "2026-11-13T01:00:00+01:00", "request": "status %d" % i, "decision": "executed", "rc": 0}
                for i in range(50)]
        jsonl(self.ops, rows)
        got = ur.tail_jsonl(self.ops, max_bytes=500)
        self.assertTrue(0 < len(got) < 50)
        self.assertEqual(got[-1]["request"], "status 49")


if __name__ == "__main__":
    unittest.main()
