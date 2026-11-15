#!/usr/bin/env python3
"""Tests for the ASUS availability probe that Gatus reads (HOM-308).
Run: python3 deploy/homepage/hoststats/test_hoststats_asus_gatus.py"""
import datetime
import importlib.util
import os
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))


def at(hour, minute):
    return datetime.datetime(2026, 11, 15, hour, minute).timestamp()


class AsusGatus(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        env = {"HOSTSTATS_DOKUMENTY": self.tmp.name, "HOSTSTATS_DB": os.path.join(self.tmp.name, "x.db")}
        with mock.patch.dict(os.environ, env):
            spec = importlib.util.spec_from_file_location("hoststats", os.path.join(HERE, "hoststats.py"))
            self.h = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(self.h)

    def probe(self, service, up, ts):
        with mock.patch.object(self.h, "port_open", return_value=up) as po:
            code, body = self.h.asus_availability(service, ts)
        po.assert_called_once_with("192.168.51.14", self.h.ASUS_PORTS[service])
        return code, body

    def test_up_is_healthy_any_time(self):
        for ts in (at(3, 0), at(18, 39)):
            self.assertEqual(self.probe("pve", True, ts), (200, {"stan": "działa", "port": 8006}))

    def test_asleep_outside_window_is_healthy(self):
        code, body = self.probe("pbs", False, at(18, 37))
        self.assertEqual(code, 200)
        self.assertIn("uśpiony", body["stan"])
        self.assertEqual(body["port"], 8007)

    def test_down_inside_window_fails(self):
        code, body = self.probe("pve", False, at(3, 0))
        self.assertEqual(code, 503)
        self.assertIn("nie odpowiada", body["stan"])

    def test_window_edges(self):
        w = self.h.asus_in_window
        self.assertFalse(w(at(1, 55)))
        self.assertFalse(w(at(2, 4)))
        self.assertTrue(w(at(2, 5)))
        self.assertTrue(w(at(4, 39)))
        self.assertFalse(w(at(4, 40)))

    def test_port_open_refused(self):
        with mock.patch.object(self.h.socket, "create_connection", side_effect=OSError("no route to host")):
            self.assertFalse(self.h.port_open("192.168.51.14", 8006))


if __name__ == "__main__":
    unittest.main()
