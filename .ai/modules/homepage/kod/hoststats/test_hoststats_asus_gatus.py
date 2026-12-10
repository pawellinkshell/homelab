#!/usr/bin/env python3
"""Tests for the ASUS availability probe that Gatus reads (HOM-308).
Run: python3 .ai/modules/homepage/kod/hoststats/test_hoststats_asus_gatus.py"""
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

    def results(self, up, ts, ct201=None):
        ct201 = up if ct201 is None else ct201
        with mock.patch.object(self.k, "port_open", return_value=up), \
                mock.patch.object(self.k, "icmp_ok", return_value=ct201) as ping:
            out = [(s, ok, bool(err)) for s, ok, err, _ in self.k.asus_push_results(ts)]
        ping.assert_called_once_with("192.168.51.18")
        return out

    def test_asleep_outside_window_sends_nothing(self):
        self.assertEqual(self.results(False, at(18, 37)), [])
        self.assertEqual(self.results(False, at(1, 50)), [])

    def test_up_sends_success_any_time(self):
        for ts in (at(3, 0), at(18, 39)):
            self.assertEqual(self.results(True, ts),
                             [("pve", True, False), ("pbs", True, False), ("ct201", True, False)])

    def test_down_inside_window_sends_failure(self):
        self.assertEqual(self.results(False, at(3, 0)),
                         [("pve", False, True), ("pbs", False, True), ("ct201", False, True)])

    def test_ct201_down_while_asus_up(self):
        # HOM-609: ASUS działa w dzień (ręczne okno), CT 201 nie: brak wyniku dla CT 201 poza oknem
        self.assertEqual(self.results(True, at(18, 0), ct201=False), [("pve", True, False), ("pbs", True, False)])
        self.assertEqual(self.results(True, at(3, 0), ct201=False)[-1], ("ct201", False, True))

    def test_push_names_match_gatus_config(self):
        cfg = open(os.path.join(HERE, "..", "gatus", "config.yaml"), encoding="utf-8").read()
        ext = cfg[cfg.index("external-endpoints:"):]
        for group, name in self.k.GATUS_PUSH_ENDPOINTS.values():
            self.assertIn(f'- name: {name}\n    group: "{group}"', ext)

    def test_ct201_key(self):
        self.assertEqual(self.k.gatus_key(*self.k.GATUS_PUSH_ENDPOINTS["ct201"]),
                         "asus-·-ct-201-kopia-iphone'a_kopia-iphone'a-(ping)")

    def test_icmp_ok_without_permission(self):
        with mock.patch.object(self.k.socket, "socket", side_effect=PermissionError(13, "denied")):
            self.assertFalse(self.k.icmp_ok("192.168.51.18"))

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
