#!/usr/bin/env python3
"""Tests for vzdump-check (HOM-21). Run: python3 deploy/vzdump-check/test_vzdump_check.py"""
import importlib.machinery
import importlib.util
import os
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
loader = importlib.machinery.SourceFileLoader("vzdump_check", os.path.join(HERE, "vzdump-check"))
spec = importlib.util.spec_from_loader("vzdump_check", loader)
vc = importlib.util.module_from_spec(spec)
loader.exec_module(vc)

NOW = 1794120000
START = NOW - 3 * 3600


def task(**kw):
    t = {"upid": "UPID:pve:1:2:3:vzdump::root@pam:", "starttime": START, "endtime": START + 185,
         "status": "OK", "type": "vzdump"}
    t.update(kw)
    return {k: v for k, v in t.items() if v is not None}


def no_log(node, upid):
    raise AssertionError("log must not be read")


class Check(unittest.TestCase):
    def test_ok(self):
        code, lines = vc.check("pve", NOW, [task()], no_log)
        self.assertEqual(code, 0)
        self.assertIn("vzdump OK", lines[0])
        self.assertIn("3 min 5 s", lines[0])

    def test_failed_shows_log_lines(self):
        code, lines = vc.check("pve", NOW, [task(status="job errors")],
                               lambda n, u: ["101: ERROR: Backup of VM 101 failed"])
        self.assertEqual(code, 1)
        self.assertTrue(all(l.startswith("<3>") for l in lines))
        self.assertIn("job errors", lines[0])
        self.assertIn("Backup of VM 101 failed", lines[1])

    def test_warnings(self):
        code, lines = vc.check("pve", NOW, [task(status="WARNINGS: 1")], lambda n, u: [])
        self.assertEqual(code, 1)
        self.assertTrue(lines[0].startswith("<4>OSTRZEŻENIE"))

    def test_running(self):
        code, lines = vc.check("pve", NOW, [task(status=None, endtime=None)], no_log)
        self.assertEqual(code, 1)
        self.assertIn("wciąż trwa", lines[0])

    def test_stale(self):
        code, lines = vc.check("pve", NOW, [task(starttime=NOW - 50 * 3600, endtime=NOW - 50 * 3600 + 60)],
                               no_log)
        self.assertEqual(code, 1)
        self.assertIn("nie odbył", lines[0])

    def test_no_tasks(self):
        code, lines = vc.check("pve", NOW, [], no_log)
        self.assertEqual(code, 1)


if __name__ == "__main__":
    unittest.main()
