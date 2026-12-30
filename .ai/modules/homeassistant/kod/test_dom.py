#!/usr/bin/env python3
"""Tests for dom.py (HOM-265) on a hand-made registry. Run: python3 .ai/modules/homeassistant/kod/test_dom.py"""
import importlib.machinery
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import dom  # noqa: E402


def load_gate():
    path = os.path.join(os.path.dirname(dom.HA_ADMIN), "ha_admin.py")  # the gate server lies next to its client
    loader = importlib.machinery.SourceFileLoader("ha_admin_dom_test", path)
    spec = importlib.util.spec_from_loader(loader.name, loader)
    assert spec
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod


AQARA = {"positions": [{"positionId": "p1", "positionName": "Kitchen"},
                       {"positionId": "p2", "positionName": "Mobile"}],
         "devices": [{"did": "lumi.ABC1", "deviceName": "Wall Outlet Oven Kitchen", "positionId": "p1"},
                     {"did": "lumi.abc2", "deviceName": "Temperature Sensor Bedroom", "positionId": "p2"},
                     {"did": "lumi.abc3", "deviceName": "Light Switch Kitchen", "positionId": "p1"}]}

DEVICES = [
    {"id": "d1", "manufacturer": "Aqara", "name": "Smart Plug", "serial_number": "abc1", "area_id": None},
    {"id": "d2", "manufacturer": "Aqara", "name": "Temp", "name_by_user": "Mój czujnik",
     "serial_number": "ABC2", "area_id": None},
    {"id": "d3", "manufacturer": "Aqara", "name": "Aqara Light Switch H2 EU", "name_by_user": "Przekaźnik", "model": "Aqara Light Switch H2 EU",
     "serial_number": "abc3", "area_id": "kitchen"},
    {"id": "d4", "manufacturer": "IKEA of Sweden", "name": "TRADFRI bulb", "area_id": None},
    {"id": "d5", "manufacturer": "IKEA of Sweden", "name": "Tradfri Working Room", "area_id": "working_room"},
    {"id": "d6", "manufacturer": "Samsung", "name": "Pralka Naprawiona", "area_id": "bathroom"},
    {"id": "d7", "manufacturer": "Apple", "name": "iPhone", "area_id": None},
    {"id": "d8", "manufacturer": "Home Assistant", "name": "Supervisor", "entry_type": "service"},
    {"id": "d9", "manufacturer": "tuya", "name": "ghost", "disabled_by": "user"},
    {"id": "h1", "manufacturer": "Signify", "name": "Kuchnia", "model": "Room", "area_id": "kitchen"},
]

ENTITIES = [
    {"entity_id": "light.swiatlo_kuchnia", "platform": "template", "area_id": "kitchen"},
    {"entity_id": "light.aqara_light_switch_h2_eu", "platform": "matter", "device_id": "d3"},
    {"entity_id": "light.kuchnia", "platform": "hue", "device_id": "h1"},
    {"entity_id": "switch.smart_plug", "platform": "matter", "device_id": "d1",
     "name": "Wall Outlet Oven Kitchen"},
    {"entity_id": "sensor.temp_temperatura", "platform": "matter", "device_id": "d2",
     "original_name": "Temperatura"},
    {"entity_id": "sensor.temp_bateria", "platform": "matter", "device_id": "d2",
     "original_name": "Bateria", "entity_category": "diagnostic"},
    {"entity_id": "sensor.hall_samsung_washer_da_wm_tp2_20_common_postep", "platform": "localthings",
     "device_id": "d6"},
]


class PlanTest(unittest.TestCase):
    def setUp(self):
        self.rooms = dom.aqara_rooms(AQARA)
        self.changes, self.without = dom.plan(DEVICES, self.rooms)
        self.by = {d["id"]: (a, n) for d, a, n in self.changes}

    def test_aqara_room_and_name(self):
        self.assertEqual(self.by["d1"], ("kitchen", "Wall Outlet Oven Kitchen"))

    def test_mobile_room_from_suffix_keeps_user_name(self):
        self.assertEqual(self.by["d2"], ("bedroom", None))

    def test_unchanged_device_not_in_plan(self):
        self.assertNotIn("d3", self.by)
        self.assertNotIn("d5", self.by)        # existing area of a non-Aqara device stays

    def test_fixed_and_override(self):
        self.assertEqual(self.by["d4"], ("kitchen", None))
        self.assertEqual(self.by["d6"], ("hall", None))

    def test_without_room_skips_services_and_disabled(self):
        self.assertEqual([d["id"] for d in self.without], ["d7"])


class DashboardTest(unittest.TestCase):
    def setUp(self):
        changes, _ = dom.plan(DEVICES, dom.aqara_rooms(AQARA))
        devs = {d["id"]: dict(d) for d in DEVICES}
        for d, a, n in changes:
            devs[d["id"]]["area_id"] = a
            if n:
                devs[d["id"]]["name_by_user"] = n
        areas = [{"area_id": a, "name": n} for n, a in dom.ROOMS.items()]
        self.cfg = dom.build_dashboard(ENTITIES, devs, areas)
        self.text = json.dumps(self.cfg, ensure_ascii=False)

    def test_gate_accepts_config(self):
        self.assertTrue(load_gate().dashboard_config(self.cfg))

    def test_views(self):
        paths = [v["path"] for v in self.cfg["views"]]
        self.assertEqual(paths[:2], ["dom", "agd"])
        self.assertIn("kitchen", paths)
        self.assertIn("bedroom", paths)

    def test_relays_groups_and_diagnostics_hidden(self):
        self.assertNotIn("light.aqara_light_switch_h2_eu", self.text)
        self.assertNotIn('"light.kuchnia"', self.text)
        self.assertNotIn("sensor.temp_bateria", self.text)

    def test_kitchen_overview(self):
        dom_view = self.cfg["views"][0]
        kitchen = next(s for s in dom_view["sections"] if s["cards"][0]["heading"] == "Kuchnia")
        head = kitchen["cards"][0]
        self.assertEqual(head["tap_action"]["navigation_path"], "/dashboard-dom/kitchen")
        self.assertEqual(kitchen["cards"][1]["entity"], "light.swiatlo_kuchnia")

    def test_outlet_name_without_room_suffix(self):
        kitchen = next(v for v in self.cfg["views"] if v["path"] == "kitchen")
        names = [c.get("name") for s in kitchen["sections"] for c in s["cards"]]
        self.assertIn("Wall Outlet Oven", names)

    def test_bedroom_badge(self):
        dom_view = self.cfg["views"][0]
        bedroom = next(s for s in dom_view["sections"] if s["cards"][0]["heading"] == "Sypialnia")
        self.assertEqual(bedroom["cards"][0]["badges"][0]["entity"], "sensor.temp_temperatura")


class Needs(unittest.TestCase):
    def test_client_path_comes_from_needs_file(self):
        with tempfile.TemporaryDirectory() as d:
            kod = os.path.join(d, ".ai/modules/homeassistant/kod")
            os.makedirs(kod)
            os.makedirs(os.path.join(d, ".ai/domains/_spiecie/homeassistant"))
            shutil.copy(dom.__file__, kod)
            with open(os.path.join(d, ".ai/domains/_spiecie/homeassistant/potrzeby.json"), "w") as f:
                json.dump({"ha-admin": {"kind": "code", "path": "elsewhere/client"}}, f)
            p = subprocess.run([sys.executable, "-c", "import dom, os; print(os.path.relpath(dom.HA_ADMIN, dom.REPO))"],
                               cwd=kod, capture_output=True, text=True, timeout=60)
        self.assertEqual(p.stdout.strip().replace(os.sep, "/"), "elsewhere/client", p.stderr)


if __name__ == "__main__":
    unittest.main()
