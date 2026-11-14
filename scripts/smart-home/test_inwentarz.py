#!/usr/bin/env python3
"""Tests for inwentarz.py on small hand-made exports (HOM-267). Run: python3 scripts/smart-home/test_inwentarz.py"""
import hashlib, hmac, json, os, stat, sys, tempfile, unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import inwentarz as inv  # noqa: E402

HUE = {"resources": [
    {"id": "d1", "type": "device", "metadata": {"name": "Lampa salon"}, "product_data": {
        "product_name": "Hue color lamp", "manufacturer_name": "Signify", "software_version": "1.122.2",
        "product_archetype": "sultan_bulb"}, "services": [{"rid": "l1", "rtype": "light"}]},
    {"id": "d2", "type": "device", "metadata": {"name": "Czujnik korytarz"}, "product_data": {
        "product_name": "Hue motion sensor"}, "services": [{"rid": "m2", "rtype": "motion"}]},
    {"id": "z1", "type": "zigbee_connectivity", "owner": {"rid": "d1"}, "status": "connected"},
    {"id": "z2", "type": "zigbee_connectivity", "owner": {"rid": "d2"}, "status": "connectivity_issue"},
    {"id": "p2", "type": "device_power", "owner": {"rid": "d2"}, "power_state": {"battery_level": 9}},
    {"id": "u1", "type": "device_software_update", "owner": {"rid": "d1"}, "state": "ready_to_install"},
    {"id": "r1", "type": "room", "metadata": {"name": "Salon"}, "children": [{"rid": "d1", "rtype": "device"}]},
    {"id": "s1", "type": "scene", "metadata": {"name": "Wieczór"}, "group": {"rid": "r1", "rtype": "room"}},
    {"id": "bs", "type": "behavior_script", "metadata": {"name": "Natural light"}},
    {"id": "b1", "type": "behavior_instance", "metadata": {"name": "Ruch w nocy"}, "enabled": True,
     "script_id": "bs", "dependees": [{"target": {"rid": "m2", "rtype": "motion"}}]},
]}

DIRIGERA = {"devices": [
    {"id": "i1", "deviceType": "light", "isReachable": True, "room": {"id": "rk", "name": "Kuchnia"},
     "attributes": {"customName": "Lampa salon", "model": "TRADFRI bulb", "firmwareVersion": "1.0", "otaStatus": "upToDate"}},
    {"id": "i2", "deviceType": "lightController", "isReachable": False, "room": None,
     "attributes": {"customName": "Pilot", "batteryPercentage": 15}},
], "rooms": [{"id": "rk", "name": "Kuchnia"}],
    "scenes": [
        {"id": "sc1", "info": {"name": "Gotowanie"}, "triggers": [{"type": "app"}], "actions": [{"deviceId": "i1"}]},
        {"id": "sc2", "info": {"name": "Rano"}, "triggers": [{"type": "time"}], "actions": [{"deviceId": "i2"}]}]}

AQARA = {"positions": [{"positionId": "p1", "positionName": "Salon"}],
         "devices": [{"did": "lumi.1", "deviceName": "Gniazdko TV", "model": "lumi.plug", "state": 1, "positionId": "p1"},
                     {"did": "lumi.2", "deviceName": "Czujnik okna", "model": "lumi.magnet", "state": 0, "positionId": "p1"}],
         "scenes": [{"sceneId": "AL.1", "name": "Kino", "positionId": "p1"}],
         "scene_detail": {"AL.1": {"action": [{"subjectId": "lumi.1"}]}},
         "automations": [{"linkageId": "L.1", "name": "Okno → wyłącz", "enable": 1}],
         "automation_detail": {"L.1": {"conditions": {"condition": [{"subjectId": "lumi.2"}]}}}}

TUYA = {"devices": [{"id": "t1", "name": "Czujnik dymu", "category": "ywbj", "online": True, "owner_id": "h1",
                     "sub": True, "local_key": "SECRET"}],
        "homes": {"h1": {"rooms": {"rooms": [{"room_id": 5, "name": "Salon"}]},
                         "room_devices": {"5": [{"id": "t1"}]}, "scenes": [], "automations": []}}}


class Normalize(unittest.TestCase):
    def test_hue(self):
        n = inv.hue_normalize(HUE)
        d = {x["id"]: x for x in n["urzadzenia"]}
        self.assertEqual((d["d1"]["pokoj"], d["d1"]["online"], d["d1"]["aktualizacja"]), ("Salon", True, True))
        self.assertEqual((d["d2"]["online"], d["d2"]["bateria"], d["d2"]["uwagi"]), (False, 9, "connectivity_issue"))
        self.assertEqual(n["sceny"][0]["pokoj"], "Salon")
        self.assertEqual(n["automatyzacje"][0]["urzadzenia"], ["d2"])  # service rid mapped to device

    def test_dirigera_scene_with_schedule_is_automation(self):
        n = inv.dirigera_normalize(DIRIGERA)
        self.assertEqual([s["nazwa"] for s in n["sceny"]], ["Gotowanie"])
        self.assertEqual(n["automatyzacje"][0]["urzadzenia"], ["i2"])
        self.assertIs(n["urzadzenia"][1]["online"], False)

    def test_aqara(self):
        n = inv.aqara_normalize(AQARA)
        self.assertEqual(n["sceny"][0]["urzadzenia"], ["lumi.1"])
        self.assertEqual(n["automatyzacje"][0]["urzadzenia"], ["lumi.2"])
        self.assertIs(n["urzadzenia"][1]["online"], False)

    def test_tuya(self):
        n = inv.tuya_normalize(inv.scrub(TUYA))
        self.assertEqual(n["urzadzenia"][0]["pokoj"], "Salon")


class Report(unittest.TestCase):
    def test_report_sections(self):
        r = inv.report({"hue": HUE, "dirigera": DIRIGERA, "aqara": AQARA, "tuya": TUYA,
                        "lg": {"blad": "HTTP 401"}}, "2026-11-14")
        self.assertIn("| Philips Hue | 2 | 1 | 1 |", r)
        self.assertIn("| LG ThinQ | błąd |", r)
        self.assertIn("| Electrolux | — |", r)
        self.assertIn("Czujnik korytarz", r.split("## Co nie działa")[1].split("## Automatyzacje")[0])
        self.assertIn("„lampa salon”: IKEA DIRIGERA, Philips Hue", r)
        self.assertIn("| Gniazdko TV | Salon | 1 |", r)          # driven by an Aqara scene
        self.assertIn("| Aqara | Okno → wyłącz | offline: Czujnik okna |", r)
        self.assertIn("| Salon | 4 | Aqara, Philips Hue, SmartGateway (Tuya) |", r)
        self.assertNotIn("SECRET", r)

    def test_pipe_in_name_does_not_break_table(self):
        d = json.loads(json.dumps(DIRIGERA))
        d["devices"][1]["attributes"]["customName"] = "Pilot | stary\nlinia"
        r = inv.report({"dirigera": d})
        self.assertIn("Pilot \\| stary linia", r)
        self.assertNotIn("Pilot | stary", r)


class Secrets(unittest.TestCase):
    def test_scrub_drops_keys(self):
        self.assertNotIn("SECRET", json.dumps(inv.scrub(TUYA)))

    def test_put_mode_600(self):
        with tempfile.TemporaryDirectory() as t:
            s = inv.Sekrety(os.path.join(t, "s"))
            s.put("hue-key", "abc")
            self.assertEqual(stat.S_IMODE(os.stat(s.p("hue-key")).st_mode), 0o600)
            self.assertEqual(stat.S_IMODE(os.stat(s.path).st_mode), 0o700)
            self.assertEqual(s.get("hue-key"), "abc")
            self.assertFalse(s.configured("hue"))

    def test_tuya_sign(self):
        class S:
            def get(self, n, d=None):
                return {"tuya-api-key": "cid", "tuya-api-secret": "sec"}.get(n, d)
        tu = inv.Tuya(S())
        body = b""
        want_str = "GET\n" + hashlib.sha256(body).hexdigest() + "\n\n/v1.0/token?grant_type=1"
        want = hmac.new(b"sec", ("cid" + "1" + "n" + want_str).encode(), hashlib.sha256).hexdigest().upper()
        self.assertEqual(tu.sign("GET", "/v1.0/token?grant_type=1", body, "1", "n", None), want)

    def test_tuya_page_query_sorted_for_signing(self):
        self.assertEqual(inv.tuya_devices_path(""), "/v1.0/iot-01/associated-users/devices?size=100")
        self.assertEqual(inv.tuya_devices_path("R2"),
                         "/v1.0/iot-01/associated-users/devices?last_row_key=R2&size=100")

    def test_aqara_sign_without_token(self):
        want = hashlib.md5("appid=a&keyid=k&nonce=n&time=1x".encode()).hexdigest()
        self.assertEqual(inv.aqara_sign(None, "a", "k", "n", "1", "X"), want)

    def test_aqara_call_retries_429(self):
        answers = [{"code": 429}, {"code": 429}, {"code": 0, "result": {"ok": 1}}]
        sek = type("S", (), {"get": lambda self, k, d=None: d or "x"})()
        with mock.patch.object(inv, "http_json", side_effect=lambda *a, **k: answers.pop(0)), \
                mock.patch.object(inv.time, "sleep") as slept:
            self.assertEqual(inv.aqara_call(sek, "query.scene.detail", {}, "t"), {"ok": 1})
        self.assertEqual(slept.call_count, 2)

    def test_aqara_call_gives_up_after_retries(self):
        sek = type("S", (), {"get": lambda self, k, d=None: d or "x"})()
        with mock.patch.object(inv, "http_json", return_value={"code": 429}), mock.patch.object(inv.time, "sleep"):
            with self.assertRaises(inv.Blad):
                inv.aqara_call(sek, "query.scene.detail", {}, "t", retry=(1,))


class Cli(unittest.TestCase):
    def test_export_skips_unconfigured_and_report_reads_it(self):
        with tempfile.TemporaryDirectory() as t:
            self.assertEqual(inv.main(["--sekrety", t + "/s", "--katalog", t + "/k", "eksport"]), 0)
            out = t + "/r.md"
            self.assertEqual(inv.main(["--sekrety", t + "/s", "--katalog", t + "/k", "raport", "--wyjscie", out]), 0)
            with open(out, encoding="utf-8") as f:
                self.assertIn("brak kluczy", f.read())
            self.assertEqual(stat.S_IMODE(os.stat(out).st_mode), 0o600)


if __name__ == "__main__":
    unittest.main()
