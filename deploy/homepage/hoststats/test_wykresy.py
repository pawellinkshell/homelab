#!/usr/bin/env python3
"""Tests for the history charts in hoststats (GET /wykres/<nazwa>, HOM-243).
Run: python3 deploy/homepage/hoststats/test_wykresy.py"""
import importlib.util
import json
import os
import sqlite3
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
NOW = 1_800_000_000.0
LIMITS = {"temp": (70, 85), "batt": 20, "lat": 80, "disk": (80, 90)}
HOSTS = [("lenovo", "Lenovo", False), ("asus", "ASUS", True)]
ORIGIN = "http://192.168.51.12:3000"


def load(name):
    spec = importlib.util.spec_from_file_location(name, os.path.join(HERE, f"{name}.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class Charts(unittest.TestCase):
    def setUp(self):
        self.w = load("wykresy")
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = os.path.join(tmp.name, "x.db")
        con = self.connect()
        self.addCleanup(con.close)
        con.execute("CREATE TABLE samples (host TEXT, ts REAL, temp REAL, battery REAL, on_batt INTEGER)")
        con.execute("CREATE TABLE router (ts REAL, inet_ok INTEGER, inet_ms REAL, dns_ok INTEGER)")
        for i in range(0, 24 * 60, 5):  # co 5 min przez dobę
            ts = NOW - i * 60
            temp = 90 if i == 30 else 75 if i == 60 else 50
            con.execute("INSERT INTO samples VALUES (?,?,?,?,?)", ("lenovo", ts, temp, 15 if i == 90 else 100, int(i == 90)))
            con.execute("INSERT INTO router VALUES (?,?,?,1)", (ts, 0 if i == 120 else 1, 120 if i == 10 else 12))
        con.commit()
        self.con = con

    def connect(self):
        return sqlite3.connect(self.path)

    def get(self, path):
        code, body, headers = self.w.page(path, self.connect, LIMITS, HOSTS, ORIGIN, now=NOW)
        return code, body.decode(), headers

    def test_temperature_uses_threshold_colours(self):
        code, body, headers = self.get("/wykres/temperatura")
        self.assertEqual(code, 200)
        for color in (self.w.GREEN, self.w.YELLOW, self.w.RED):
            self.assertIn(f'stroke="{color}" class="ln"', body)
        self.assertIn(">50 °C<", body)          # teraz
        self.assertIn("50–90 °C", body)        # zakres 24 h
        self.assertIn("uśpiony", body)         # ASUS bez odczytów
        self.assertIn('class=on>24 h', body)

    def test_no_external_resources_and_frame_only_in_panel(self):
        _, body, headers = self.get("/wykres/internet?zakres=7d")
        self.assertNotIn("<script", body)
        self.assertNotIn("http", body.replace('http-equiv', ''))
        csp = headers["Content-Security-Policy"]
        self.assertIn("default-src 'none'", csp)
        self.assertIn(f"frame-ancestors {ORIGIN}", csp)
        self.assertIn('class=on>7 dni', body)

    def test_internet_availability(self):
        _, body, _ = self.get("/wykres/internet")
        self.assertIn("bez internetu ok. 1 min", body)
        self.assertIn(f'fill="{self.w.RED}"', body)      # kubełek z przerwą
        self.assertIn(f'stroke="{self.w.YELLOW}" class="ln"', body)  # 120 ms > 80 ms

    def test_battery_low_and_on_battery(self):
        _, body, _ = self.get("/wykres/bateria")
        self.assertIn(f'stroke="{self.w.RED}" class="ln"', body)
        self.assertIn("na baterii", body)

    def test_battery_value_yellow_while_discharging(self):
        self.con.execute("UPDATE samples SET battery = 80, on_batt = 1 WHERE host = 'lenovo' AND ts = ?", (NOW,))
        self.con.commit()
        _, body, _ = self.get("/wykres/bateria")
        self.assertIn(f'color:{self.w.YELLOW}">80 %', body)

    def test_disk_line_joins_10_min_samples(self):
        for k in range(6):
            self.w._LAST_DISK.clear()
            self.w.record_disks(self.con, "lenovo", {"fs_root": {"percent": 40 + k}, "fs_data": None}, now=NOW - 3600 + k * 600)
        self.con.commit()
        _, body, _ = self.get("/wykres/dyski")
        svg = body.split("Lenovo — systemowy", 1)[1].split("</svg>")[0]
        self.assertEqual(svg.count("M"), 6)  # pierwsza kreska + 5 odcinków, bez przerw

    def test_disks_sampled_every_10_min(self):
        fs = {"fs_root": {"percent": 41.0}, "fs_data": {"percent": 85.0}}
        self.assertTrue(self.w.record_disks(self.con, "lenovo", fs, now=NOW - 3600))
        self.assertFalse(self.w.record_disks(self.con, "lenovo", fs, now=NOW - 3300))
        fs["fs_data"]["percent"] = 85.5
        self.assertTrue(self.w.record_disks(self.con, "lenovo", fs, now=NOW - 2900))
        self.assertTrue(self.w.record_disks(self.con, "asus", {"fs_root": None, "fs_data": {"percent": 7.0}}, now=NOW - 2900))
        self.con.commit()
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM disks").fetchone()[0], 5)
        _, body, _ = self.get("/wykres/dyski")
        self.assertIn(f'color:{self.w.YELLOW}">85,5 %', body)
        self.assertIn("zmiana +0,5 pkt", body)
        self.assertIn(">7,0 %<", body)

    def test_unknown(self):
        self.assertEqual(self.get("/wykres/procesor")[0], 404)
        self.assertEqual(self.get("/wykres/temperatura?zakres=1r")[0], 404)


class Route(unittest.TestCase):
    """hoststats serves /wykres/... as HTML next to the JSON API."""

    def test_route(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        with mock.patch.dict(os.environ, {"HOSTSTATS_DB": os.path.join(tmp.name, "x.db")}):
            h = load("hoststats")
        h.db().close()
        srv = ThreadingHTTPServer(("127.0.0.1", 0), h.Handler)
        self.addCleanup(srv.server_close)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.shutdown)
        base = f"http://127.0.0.1:{srv.server_address[1]}"
        with urllib.request.urlopen(f"{base}/wykres/dyski?zakres=7d") as r:
            self.assertTrue(r.headers["Content-Type"].startswith("text/html"))
            self.assertIn("frame-ancestors", r.headers["Content-Security-Policy"])
            self.assertIn("WD 12 TB", r.read().decode())
        with self.assertRaises(urllib.error.HTTPError):
            urllib.request.urlopen(f"{base}/wykres/nic")
        with urllib.request.urlopen(f"{base}/health") as r:
            self.assertEqual(json.load(r), {"ok": True})


if __name__ == "__main__":
    unittest.main()
