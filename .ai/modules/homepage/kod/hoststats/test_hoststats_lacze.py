#!/usr/bin/env python3
"""Tests for the Lenovo network cards on the tile (karta_1/karta_2, GET /api/lacze, HOM-649).
Run: python3 .ai/modules/homepage/kod/hoststats/test_hoststats_lacze.py"""
import json
import os
import tempfile
import unittest

import laduj  # świeże moduły hoststats w każdym teście (HOM-448)

NOW = 1_800_000_000
USB = "enx6c1ff7d340ad"


def card(name, **kw):
    base = {"karta": name, "rola": "zapasowa", "usb": False, "istnieje": True, "nosna": True,
            "predkosc_mbps": 1000, "w_bondzie": True, "aktywna": False, "wylaczona": False,
            "link_failure_count": 0, "tx71_2min": None, "rx_bytes": 2_500_000_000, "tx_bytes": 1000,
            "rx_errors": 0, "tx_errors": 0, "rx_dropped": 0, "tx_dropped": 0, "carrier_changes": 2}
    base.update(kw)
    return base


class NicTile(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.h = laduj.hoststats({"HOSTSTATS_ZRZUTY": self.tmp.name, "HOSTSTATS_DB": os.path.join(self.tmp.name, "x.db")})

    def write(self, cards, ts=NOW - 30, off=None):
        with open(os.path.join(self.tmp.name, "lacze.json"), "w") as f:
            json.dump({"ts": ts, "czas": "12:00", "kod": 0, "bond": "bond0", "primary_reselect": "failure",
                       "aktywna": next((c["karta"] for c in cards if c.get("aktywna")), None),
                       "usb_wylaczona": off, "ostatni_ok": ts, "karty": cards}, f)

    def test_missing_file(self):
        f = self.h.nic_fields(NOW)
        self.assertIn("brak lacze.json", f["karta_1"])
        self.assertEqual(f["karta_2"], "—")
        self.assertFalse(self.h.nic_render(NOW)["ok"])

    def test_stale_file(self):
        self.write([card("nic1")], ts=NOW - 3600)
        self.assertIn("strażnik łącza nie działa", self.h.nic_fields(NOW)["karta_1"])
        self.assertFalse(self.h.nic_render(NOW)["ok"])

    def test_healthy_primary_first(self):
        self.write([card("nic1"), card(USB, rola="podstawowa", usb=True, predkosc_mbps=2500, aktywna=True, tx71_2min=0)])
        f = self.h.nic_fields(NOW)
        self.assertTrue(f["karta_1"].startswith("🟢 aktywna · 2,5 Gb/s"), f["karta_1"])
        self.assertIn(USB, f["karta_1"])
        self.assertTrue(f["karta_2"].startswith("⚪ czeka w rezerwie · 1 Gb/s"), f["karta_2"])

    def test_disabled_usb_and_backup_active(self):
        off = {"karta": USB, "od": "2026-11-25 09:50:00", "powod": "nic1 aktywna", "alert": True}
        self.write([card("nic1", aktywna=True),
                    card(USB, rola="podstawowa", usb=True, istnieje=False, nosna=None, w_bondzie=False, wylaczona=True)], off=off)
        f = self.h.nic_fields(NOW)
        self.assertIn("🔴 wyłączona po awarii", f["karta_1"])
        self.assertIn("powrót tylko ręcznie", f["karta_1"])
        self.assertIn("od 09:50", f["karta_1"])
        self.assertTrue(f["karta_2"].startswith("🟡 aktywna · 1 Gb/s"), f["karta_2"])
        r = self.h.nic_render(NOW)
        bond = {m["etykieta"]: m for m in r["bond_metryki"]}
        self.assertEqual(bond["Karta wyłączona"]["poziom"], 2)
        self.assertIn("straznik-lacza-usb-wroc.service", bond["Powrót ręczny"]["wartosc"])
        self.assertIn("pve-op run-unit", bond["Powrót ręczny"]["wartosc"])
        usb = {m["etykieta"]: m for m in r["karty"][0]["metryki"]}
        self.assertEqual(usb["Karta istnieje"]["wartosc"], "nie")

    def test_tx71_warns(self):
        self.write([card(USB, rola="podstawowa", usb=True, predkosc_mbps=2500, aktywna=True, tx71_2min=12), card("nic1")])
        self.assertIn("⚠ 12 × Tx -71", self.h.nic_fields(NOW)["karta_1"])
        m = {x["etykieta"]: x for x in self.h.nic_render(NOW)["karty"][0]["metryki"]}
        self.assertEqual(m["Błędy USB Tx -71 (2 min)"]["poziom"], 2)
        self.assertEqual(m["Odebrane"]["wartosc"], "2,5 GB")

    def test_lenovo_render_has_cards_even_without_glances(self):
        self.write([card("nic1", aktywna=True)])
        out = self.h.render("lenovo")
        self.assertIn("nic1", out["karta_1"])
        self.assertNotIn("karta_1", self.h.render("asus"))


if __name__ == "__main__":
    unittest.main()
