#!/usr/bin/env python3
"""Tests for the history charts in hoststats (GET /wykres/<nazwa>, HOM-243).
Run: python3 .ai/modules/homepage/kod/hoststats/test_wykresy.py"""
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

import laduj  # świeże moduły hoststats w każdym teście (HOM-448)

HERE = os.path.dirname(os.path.abspath(__file__))
NOW = 1_800_000_000.0
LIMITS = {"temp": (70, 85), "batt": 20, "lat": 80, "disk": (80, 90)}
HOSTS = [("lenovo", "Lenovo", False), ("asus", "ASUS", True)]
ORIGIN = "http://192.168.51.26:3000"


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

    def test_guests_view(self):
        def g(kind, vmid, name, disk, maxdisk=100):
            return {"kind": kind, "vmid": vmid, "name": name, "disk": disk, "maxdisk": maxdisk}
        self.w._LAST_DISK.clear()
        self.w.record_disks(self.con, "lenovo", {"fs_root": {"percent": 40}, "fs_data": None,
                                                 "guests": [g("ct", 101, "docker", 85), g("ct", 102, "adguard", 30),
                                                            g("vm", 100, "homeassistant", 0)]}, now=NOW - 1200)
        self.w.record_disks(self.con, "lenovo", {"fs_root": {"percent": 40}, "fs_data": None,
                                                 "guests": [g("ct", 101, "docker", 92), g("vm", 100, "homeassistant", 20)]},
                            now=NOW - 600)
        self.w.record_disks(self.con, "asus", {"fs_root": {"percent": 55}, "fs_data": {"percent": 7},
                                               "guests": [g("ct", 201, "iphone", 10)]}, now=NOW - 7 * 3600)
        self.con.commit()
        _, body, _ = self.get("/wykres/goscie?zakres=7d")
        self.assertIn(f'color:{self.w.RED}">92,0 %', body)         # CT 101 ≥ 90 %
        self.assertIn(">CT 102 adguard<", body)
        self.assertIn("wyłączony", body)                              # CT 102 bez ostatniej próbki
        self.assertIn(f'color:{self.w.GREEN}">20,0 %', body)          # VM 100 z agenta
        self.assertIn(">10,0 %<", body)                               # ASUS: ostatni nocny odczyt
        self.assertLess(body.index("CT 102"), body.index("VM 100"))   # najpierw CT
        self.assertLess(body.index(">Lenovo<"), body.index(">ASUS<"))
        self.assertIn('href="dyski?zakres=7d"', body)
        self.assertIn('class=on>CT i VM', body)
        self.assertEqual(self.con.execute("SELECT COUNT(*) FROM disks WHERE mount = 'vm100'").fetchone()[0], 1)
        _, body, _ = self.get("/wykres/dyski")
        self.assertIn("ASUS — systemowy", body)
        self.assertIn(">55,0 %<", body)
        self.assertIn('href="goscie?zakres=24h"', body)

    def test_memory_view(self):
        def g(vmid, name, mem, maxmem=100):
            return {"kind": "ct", "vmid": vmid, "name": name, "disk": 1, "maxdisk": 100, "mem": mem, "maxmem": maxmem}
        self.w._LAST_DISK.clear()
        self.w.record_disks(self.con, "lenovo", {"fs_root": None, "fs_data": None,
                                                 "guests": [g(101, "docker", 90), g(103, "agenci", 40)]}, now=NOW - 600)
        self.con.commit()
        _, body, _ = self.get("/wykres/pamiec")
        self.assertIn(f'color:{self.w.YELLOW}">90,0 %', body)     # CT 101 ≥ 85 %
        self.assertIn(">CT 103 agenci<", body)
        self.assertIn('class=on>Pamięć CT', body)
        _, body, _ = self.get("/wykres/goscie")                  # wiersze pamięci nie trafiają do CT i VM
        self.assertNotIn("mem101", body)
        self.assertEqual(body.count(">CT 101 docker<"), 1)

    def test_guests_empty(self):
        _, body, _ = self.get("/wykres/goscie")
        self.assertIn("brak danych o CT i VM", body)

    def test_unknown(self):
        self.assertEqual(self.get("/wykres/procesor")[0], 404)
        self.assertEqual(self.get("/wykres/temperatura?zakres=1r")[0], 404)


class VmAgent(unittest.TestCase):
    """VM disk usage comes from the QEMU guest agent; read-only images and missing agents are skipped."""

    def test_read_vm_disks(self):
        h = laduj.hoststats()
        fsinfo = {"data": {"result": [
            {"mountpoint": "/", "type": "erofs", "used-bytes": 200, "total-bytes": 200, "disk": [{"dev": "/dev/sda5"}]},
            {"mountpoint": "/mnt/data", "type": "ext4", "used-bytes": 30, "total-bytes": 100, "disk": [{"dev": "/dev/sda8"}]},
            {"mountpoint": "/tmp", "type": "ext4", "used-bytes": 1, "total-bytes": 10, "disk": []},
        ]}}
        guests = [{"kind": "vm", "vmid": 100, "disk": 0, "maxdisk": 999}, {"kind": "vm", "vmid": 300, "disk": 0, "maxdisk": 50},
                  {"kind": "ct", "vmid": 101, "disk": 5, "maxdisk": 10}]

        def fake(url, headers):
            if "/qemu/100/agent/get-fsinfo" in url:
                return fsinfo
            raise urllib.error.HTTPError(url, 500, "No QEMU guest agent configured", None, None)

        with mock.patch.object(h.hosty, "_get", side_effect=fake) as get:
            h.read_vm_disks(h.HOSTS["lenovo"], guests)
        self.assertEqual((guests[0]["disk"], guests[0]["maxdisk"]), (30, 100))
        self.assertEqual(guests[1]["disk"], 0)                 # bez agenta: brak odczytu
        self.assertEqual(guests[2]["disk"], 5)                 # CT: z listy PVE, bez agenta
        self.assertEqual(get.call_count, 2)


class Route(unittest.TestCase):
    """hoststats serves /wykres/... as HTML next to the JSON API."""

    def test_route(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        h = laduj.hoststats({"HOSTSTATS_DB": os.path.join(tmp.name, "x.db")})
        h.db().close()
        srv = ThreadingHTTPServer(("127.0.0.1", 0), h.Handler)
        self.addCleanup(srv.server_close)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.shutdown)
        base = f"http://127.0.0.1:{srv.server_address[1]}"
        with urllib.request.urlopen(f"{base}/wykres/dyski?zakres=7d") as r:
            self.assertTrue(r.headers["Content-Type"].startswith("text/html"))
            csp = r.headers["Content-Security-Policy"]
            # HOM-337/621: the admin panel embeds charts from https://lab.home:3000 (first) and LAN http://
            self.assertIn("frame-ancestors https://lab.home:3000 http://192.168.51.26:3000", csp)
            self.assertIn("WD 12 TB", r.read().decode())
        with self.assertRaises(urllib.error.HTTPError):
            urllib.request.urlopen(f"{base}/wykres/nic")
        with urllib.request.urlopen(f"{base}/health") as r:
            self.assertEqual(json.load(r), {"ok": True})

    def test_cors_both_panel_origins(self):
        """HOM-337: CORS answers the panel's own origin, LAN http:// or https://lab.home:3000."""
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        h = laduj.hoststats({"HOSTSTATS_DB": os.path.join(tmp.name, "x.db")})
        for origin in ("http://192.168.51.26:3000", "https://lab.home:3000"):
            self.assertEqual(h.cors(origin)["Access-Control-Allow-Origin"], origin)
        self.assertEqual(h.cors("https://zly.example")["Access-Control-Allow-Origin"], "https://lab.home:3000")
        self.assertEqual(h.cors(None)["Vary"], "Origin")


if __name__ == "__main__":
    unittest.main()
