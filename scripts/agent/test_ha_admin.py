#!/usr/bin/env python3
"""Tests of scripts/agent/ha-admin (HOM-354): commands it sends to the gate, output, errors."""
import contextlib
import importlib.machinery
import importlib.util
import io
import os
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
loader = importlib.machinery.SourceFileLoader("ha_admin_cli", os.path.join(HERE, "ha-admin"))
spec = importlib.util.spec_from_loader("ha_admin_cli", loader)
cli = importlib.util.module_from_spec(spec)
loader.exec_module(cli)


class Cli(unittest.TestCase):
    def run_cli(self, argv, results=None):
        sent = []

        def fake(cmd):
            sent.append(cmd)
            return (results or {}).get(cmd["type"])
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.object(cli, "call", fake), contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = cli.main(argv)
        return code, sent, out.getvalue(), err.getvalue()

    def test_area_alias(self):
        code, sent, out, _ = self.run_cli(["alias-obszaru", "living_room", "salon", "pokój dzienny"])
        self.assertEqual(code, 0)
        self.assertEqual(sent, [{"type": "config/area_registry/update", "area_id": "living_room",
                                 "aliases": ["salon", "pokój dzienny"]}])

    def test_area_alias_clear(self):
        _, sent, _, _ = self.run_cli(["alias-obszaru", "living_room", ""])
        self.assertEqual(sent[0]["aliases"], [])

    def test_entity_alias_keeps_own_name(self):
        _, sent, _, _ = self.run_cli(["alias-encji", "light.lampa", "@nazwa", "lampa"])
        self.assertEqual(sent[0]["aliases"], [None, "lampa"])

    def test_entity_area_none(self):
        _, sent, _, _ = self.run_cli(["obszar-encji", "light.lampa", "-"])
        self.assertEqual(sent[0], {"type": "config/entity_registry/update", "entity_id": "light.lampa", "area_id": None})

    def test_expose(self):
        _, sent, _, _ = self.run_cli(["udostepnij", "light.a", "light.b", "--nie"])
        self.assertEqual(sent[0], {"type": "homeassistant/expose_entity", "assistants": ["conversation"],
                                   "entity_ids": ["light.a", "light.b"], "should_expose": False})

    def test_rename_and_light(self):
        _, sent, _, _ = self.run_cli(["nazwa-encji", "light.aqara_1", "-"])
        self.assertEqual(sent[0], {"type": "config/entity_registry/update", "entity_id": "light.aqara_1", "name": None})
        _, sent, _, _ = self.run_cli(["swiatlo", "wylacz", "light.aqara_1"])
        self.assertEqual(sent[0], {"type": "call_service", "domain": "light", "service": "turn_off",
                                   "target": {"entity_id": ["light.aqara_1"]}})

    def test_room_light(self):
        code, sent, out, _ = self.run_cli(
            ["swiatlo-pomieszczenia", "Światło salon", "--przekaznik", "light.r", "--lampa", "light.h1",
             "--lampa", "light.h2"],
            {"bramka/swiatlo_pomieszczenia": {"entry_id": "E1", "title": "Światło salon"}})
        self.assertEqual(code, 0)
        self.assertEqual(sent[0], {"type": "bramka/swiatlo_pomieszczenia", "nazwa": "Światło salon",
                                   "przekazniki": ["light.r"], "lampy": ["light.h1", "light.h2"]})
        self.assertIn("E1", out)

    def test_states_filter(self):
        states = [{"entity_id": "light.aqara_1", "state": "on", "attributes": {"friendly_name": "T1"}},
                  {"entity_id": "sensor.x", "state": "1", "attributes": {}}]
        _, _, out, _ = self.run_cli(["stany", "--domena", "light"], {"get_states": states})
        self.assertEqual(out, "light.aqara_1\ton\tT1\n")

    def test_states_strip(self):
        """HOM-1471: the ASUS plug shows since when, a strip automation when it last fired."""
        states = [{"entity_id": "switch.aqara_power_plug_h2_eu_2", "state": "unavailable", "last_changed": "t1",
                   "attributes": {}},
                  {"entity_id": "automation.asus_wylacz_listwe_po_wylaczeniu_asus_a_hom_20", "state": "on",
                   "last_changed": "t2", "attributes": {"last_triggered": None}}]
        _, _, out, _ = self.run_cli(["stany"], {"get_states": states})
        self.assertEqual(out.splitlines(), [
            "automation.asus_wylacz_listwe_po_wylaczeniu_asus_a_hom_20\ton\t\tod t2; ostatnio None",
            "switch.aqara_power_plug_h2_eu_2\tunavailable\t\tod t1"])

    def test_colour_commands(self):
        """HOM-651/652: kelvin and brightness, adaptive switch, colour sensor, colour in stany."""
        _, sent, _, _ = self.run_cli(["swiatlo", "wlacz", "light.swiatlo_salon", "--kelwiny", "6535",
                                      "--jasnosc", "80"])
        self.assertEqual(sent[0], {"type": "call_service", "domain": "light", "service": "turn_on",
                                   "target": {"entity_id": ["light.swiatlo_salon"]},
                                   "service_data": {"color_temp_kelvin": 6535, "brightness_pct": 80}})
        _, sent, _, _ = self.run_cli(["przelacznik", "wylacz", "switch.swiatlo_adaptacyjne_salon"])
        self.assertEqual(sent[0], {"type": "call_service", "domain": "switch", "service": "turn_off",
                                   "target": {"entity_id": ["switch.swiatlo_adaptacyjne_salon"]}})
        _, sent, _, _ = self.run_cli(["barwa-pomieszczenia", "Barwa salon", "light.swiatlo_salon"],
                                     {"bramka/barwa_pomieszczenia": {"entry_id": "S1", "title": "Barwa salon"}})
        self.assertEqual(sent[0], {"type": "bramka/barwa_pomieszczenia", "nazwa": "Barwa salon",
                                   "swiatlo": "light.swiatlo_salon"})
        _, sent, _, _ = self.run_cli(["swiatlo-adaptacyjne", "Światło adaptacyjne salon", "light.swiatlo_salon",
                                      "scene.n"], {"bramka/swiatlo_adaptacyjne": {"entry_id": "A1"}})
        self.assertEqual(sent[0]["scena"], "scene.n")
        states = [{"entity_id": "light.swiatlo_salon", "state": "on", "attributes": {
            "friendly_name": "Światło salon", "color_temp_kelvin": 6535, "min_color_temp_kelvin": 2000,
            "max_color_temp_kelvin": 6535, "supported_color_modes": ["color_temp"], "brightness": 255}}]
        _, _, out, _ = self.run_cli(["stany", "--wzor", "salon"], {"get_states": states})
        self.assertEqual(out, "light.swiatlo_salon\ton\tŚwiatło salon\t6535 K; zakres 2000–6535 K; "
                              "tryby color_temp; jasność 255\n")

    def test_areas_table(self):
        res = {"config/area_registry/list": [{"area_id": "kitchen", "name": "Kitchen", "aliases": ["kuchnia"]},
                                             {"area_id": "bedroom", "name": "Bedroom", "aliases": []}]}
        _, _, out, _ = self.run_cli(["obszary"], res)
        self.assertEqual(out.splitlines(), ["bedroom\tBedroom\t", "kitchen\tKitchen\tkuchnia"])

    def test_entities_by_device_area(self):
        res = {"config/entity_registry/list": [
                   {"entity_id": "light.a", "device_id": "d1", "area_id": None, "name": None, "original_name": "A"},
                   {"entity_id": "light.b", "device_id": "d2", "area_id": None, "original_name": "B"},
                   {"entity_id": "switch.c", "device_id": "d1", "area_id": None, "original_name": "C",
                    "disabled_by": "user"}],
               "config/device_registry/list": [{"id": "d1", "area_id": "kitchen"}, {"id": "d2", "area_id": "hall"}]}
        _, _, out, _ = self.run_cli(["encje", "--obszar", "kitchen"], res)
        self.assertEqual(out.splitlines(), ["light.a\tkitchen\tA\t"])

    def test_refusal_exit_1(self):
        def boom(cmd):
            raise cli.Error("HTTP 403: Bramka podglądu: …")
        err = io.StringIO()
        with mock.patch.object(cli, "call", boom), contextlib.redirect_stderr(err):
            self.assertEqual(cli.main(["obszary"]), 1)
        self.assertIn("403", err.getvalue())

    def test_raw_bad_json(self):
        code, sent, _, _ = self.run_cli(["raw", "{x"])
        self.assertEqual((code, sent), (2, []))

    def test_missing_token_file(self):
        with self.assertRaisesRegex(cli.Error, "brak tokenu agenta"):
            cli.call({"type": "x"}, token_file="/nonexistent/bramka-token")


if __name__ == "__main__":
    unittest.main()
