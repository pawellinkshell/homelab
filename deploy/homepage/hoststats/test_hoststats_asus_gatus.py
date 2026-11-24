#!/usr/bin/env python3
"""Tests for the ASUS availability probe that Gatus reads (HOM-308).
Run: python3 deploy/homepage/hoststats/test_hoststats_asus_gatus.py"""
import datetime
import os
import tempfile
import unittest
from unittest import mock

import laduj  # świeże moduły hoststats w każdym teście (HOM-448)

HERE = os.path.dirname(os.path.abspath(__file__))


def at(hour, minute):
    return datetime.datetime(2026, 11, 15, hour, minute).timestamp()


class AsusGatus(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        env = {"HOSTSTATS_DOKUMENTY": self.tmp.name, "HOSTSTATS_DB": os.path.join(self.tmp.name, "x.db")}
        self.h = laduj.hoststats(env)

    def probe(self, service, up, ts):
        with mock.patch.object(self.h.kopie, "port_open", return_value=up) as po:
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


class AsusGatusPush(unittest.TestCase):
    """HOM-608: wyniki wpychane do Gatusa tylko gdy ASUS działa albo w oknie backupu."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        env = {"HOSTSTATS_DOKUMENTY": self.tmp.name, "HOSTSTATS_DB": os.path.join(self.tmp.name, "x.db")}
        self.h = laduj.hoststats(env)
        self.k = self.h.kopie

    def results(self, up, ts):
        with mock.patch.object(self.k, "port_open", return_value=up):
            return [(s, ok, bool(err)) for s, ok, err, _ in self.k.asus_push_results(ts)]

    def test_asleep_outside_window_sends_nothing(self):
        self.assertEqual(self.results(False, at(18, 37)), [])
        self.assertEqual(self.results(False, at(1, 50)), [])

    def test_up_sends_success_any_time(self):
        for ts in (at(3, 0), at(18, 39)):
            self.assertEqual(self.results(True, ts), [("pve", True, False), ("pbs", True, False)])

    def test_down_in_window_sends_failure(self):
        self.assertEqual(self.results(False, at(3, 0)), [("pve", False, True), ("pbs", False, True)])

    def test_key_matches_gatus(self):
        self.assertEqual(self.k.gatus_key("ASUS", "Proxmox Backup Server"),
                         "asus_proxmox-backup-server")

    def test_token_placeholder_disables_push(self):
        for val in ("", "nieustawiony"):
            with mock.patch.dict(os.environ, {"GATUS_ASUS_TOKEN": val}):
                self.assertEqual(self.k.gatus_token(), "")
        with mock.patch.dict(os.environ, {"GATUS_ASUS_TOKEN": "abc"}):
            self.assertEqual(self.k.gatus_token(), "abc")

    def test_push_request(self):
        seen = {}

        class Resp:
            status = 200

            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

        def fake(req, timeout):
            seen["url"], seen["auth"], seen["method"] = req.full_url, req.get_header("Authorization"), req.method
            return Resp()

        with mock.patch.object(self.k.urllib.request, "urlopen", fake):
            self.assertEqual(self.k.gatus_push("pbs", False, "x y", 2001, "tok"), 200)
        self.assertEqual(seen["method"], "POST")
        self.assertEqual(seen["auth"], "Bearer tok")
        self.assertIn("/api/v1/endpoints/asus_proxmox-backup-server/external?", seen["url"])
        self.assertIn("success=false", seen["url"])
        self.assertIn("duration=2001ms", seen["url"])


if __name__ == "__main__":
    unittest.main()
