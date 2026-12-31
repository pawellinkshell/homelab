#!/usr/bin/env python3
"""Tests for inwentarz.py on small hand-made exports (HOM-267). Run: python3 .ai/modules/homeassistant/kod/test_inwentarz.py"""
import hashlib, hmac, json, os, shutil, stat, subprocess, sys, tempfile, unittest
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


class NoweSystemy(unittest.TestCase):
    def test_roomba_manual_entry_and_names(self):
        with tempfile.TemporaryDirectory() as t:
            sek = inv.Sekrety(t)
            self.assertFalse(sek.configured("roomba"))
            inv.roomba_add(sek, "braava", "Braava jet m6", "m613840", "22.29.6")
            self.assertTrue(sek.configured("roomba"))
            self.assertEqual(inv.roomba_names(sek), ["braava"])
            self.assertEqual(stat.S_IMODE(os.stat(sek.p("roomba-braava-opis")).st_mode), 0o600)
            raw = inv.roomba_export(sek)  # manual only: no network call
            d = inv.roomba_normalize(raw)["urzadzenia"][0]
            self.assertEqual((d["model"], d["firmware"], d["online"]), ("m613840", "22.29.6", None))
            self.assertIn("wpis ręczny", d["uwagi"])
            with self.assertRaises(inv.Blad):
                inv.roomba_add(sek, "Zły Robot", "x")

    def test_roomba_reported_state(self):
        raw = {"robots": [{"nazwa": "s9", "opis": {"model": "Roomba s9+"}, "sparowany": True, "reported": {
            "name": "Roomba", "sku": "s955840", "softwareVer": "22.29.10", "batPct": 15, "bin": {"full": True},
            "cleanMissionStatus": {"phase": "charge", "error": 0, "mssnStrtTm": 1763100000}}},
            {"nazwa": "m6", "opis": {}, "sparowany": True, "reported": None}]}
        s9, m6 = inv.roomba_normalize(raw)["urzadzenia"]
        self.assertEqual((s9["online"], s9["bateria"], s9["model"]), (True, 15, "s955840"))
        self.assertIn("pojemnik pełny", s9["uwagi"])
        self.assertIn("ostatnia misja 2025-", s9["uwagi"])
        self.assertEqual((m6["online"], m6["uwagi"]), (False, "brak połączenia MQTT"))

    def test_withings_code_checks_state(self):
        self.assertEqual(inv.withings_code("http://localhost:8765/withings?code=C1&state=S", "S"), "C1")
        with self.assertRaises(inv.Blad):
            inv.withings_code("http://localhost:8765/withings?code=C1&state=X", "S")
        with self.assertRaises(inv.Blad):
            inv.withings_code("http://localhost:8765/withings?error=access_denied&state=S", "S")
        url = inv.withings_url("cid", inv.WITHINGS_CALLBACK, "S")
        self.assertIn("scope=user.info&", url)  # devices only: no user.metrics

    def test_withings_export_rotates_refresh_and_keeps_device_fields_only(self):
        calls = []

        def fake(method, url, headers=None, body=None, form=False):
            calls.append((url, body.get("action")))
            if url.endswith("/v2/oauth2"):
                return {"status": 0, "body": {"access_token": "A", "refresh_token": "R2"}}
            return {"status": 0, "body": {"devices": [{"type": "Blood Pressure Monitor", "model": "BPM Connect",
                                                       "battery": "low", "deviceid": "SERIAL", "mac_address": "M",
                                                       "last_session_date": 1763100000}]}}
        with tempfile.TemporaryDirectory() as t:
            sek = inv.Sekrety(t)
            for k, v in (("withings-client-id", "c"), ("withings-client-secret", "s"), ("withings-refresh", "R1")):
                sek.put(k, v)
            with mock.patch.object(inv, "http_json", side_effect=fake):
                raw = inv.withings_export(sek)
            self.assertEqual(sek.get("withings-refresh"), "R2")
        self.assertEqual([a for _, a in calls], ["requesttoken", "getdevice"])
        self.assertNotIn("deviceid", raw["devices"][0])
        self.assertNotIn("mac_address", raw["devices"][0])
        r = inv.report({"withings": raw})
        self.assertIn("Bateria ≤ 20 % (1)", r)
        self.assertIn("| BPM Connect | Blood Pressure Monitor | BPM Connect | — | ? | low |", r)

    def test_garmin_normalize_last_sync_from_last_used(self):
        raw = {"devices": [{"deviceId": 7, "productDisplayName": "fēnix 7 Pro", "currentFirmwareVersion": "19.18"}],
               "last_used": {"userDeviceId": 7, "lastUsedDeviceUploadTime": 1763100000000}}
        d = inv.garmin_normalize(raw)["urzadzenia"][0]
        self.assertEqual((d["model"], d["firmware"]), ("fēnix 7 Pro", "19.18"))
        self.assertTrue(d["uwagi"].startswith("ostatnia synchronizacja 2025-"))

    def test_missing_dependency_is_one_polish_line(self):
        with self.assertRaises(inv.Blad) as e:
            inv.need("modul_ktorego_nie_ma_hom267")
        self.assertIn("Zależności", str(e.exception))

    def test_aqara_details_give_up_after_streak(self):
        out = {"errors": [], "scene_detail": {}}
        rows = [{"sceneId": str(i)} for i in range(20)]
        with mock.patch.object(inv, "aqara_call", side_effect=inv.Blad("Aqara x: kod 429 Request failed")), \
                mock.patch.object(inv.time, "sleep"):
            inv.aqara_details(None, "t", out, "scene_detail", rows, "sceneId", "query.scene.detail", "scena", 3)
        self.assertEqual(len(out["scene_detail"]), 3)
        self.assertIn("przerwane po 3", out["errors"][-1])


class Cli(unittest.TestCase):
    def test_export_skips_unconfigured_and_report_reads_it(self):
        with tempfile.TemporaryDirectory() as t:
            self.assertEqual(inv.main(["--sekrety", t + "/s", "--katalog", t + "/k", "eksport"]), 0)
            out = t + "/r.md"
            self.assertEqual(inv.main(["--sekrety", t + "/s", "--katalog", t + "/k", "raport", "--wyjscie", out]), 0)
            with open(out, encoding="utf-8") as f:
                self.assertIn("brak kluczy", f.read())
            self.assertEqual(stat.S_IMODE(os.stat(out).st_mode), 0o600)

    def test_manual_entry_listed_in_report(self):
        with tempfile.TemporaryDirectory() as t:
            sek = inv.Sekrety(t)
            self.assertFalse(sek.configured("reczne"))
            inv.reczne_add(sek, "tanita", "Tanita", "RD-545", "My Tanita", "BLE → telefon → chmura My Tanita")
            self.assertTrue(sek.configured("reczne"))
            raw = inv.reczne_export(sek)
        d = inv.reczne_normalize(raw)["urzadzenia"][0]
        self.assertEqual((d["model"], d["producent"], d["online"]), ("RD-545", "Tanita", None))
        self.assertIn("RD-545", inv.report({"reczne": raw}))
        with self.assertRaises(inv.Blad):
            inv.reczne_add(sek, "Zła", "x", "y")

    def test_roomba_tls_allows_robot_certificates(self):
        rp = mock.Mock()
        ctx = inv.roomba_tls(rp)
        self.assertEqual(ctx.verify_mode, inv.ssl.CERT_NONE)
        self.assertFalse(ctx.check_hostname)


class Needs(unittest.TestCase):
    def test_guard_path_comes_from_needs_file(self):
        with tempfile.TemporaryDirectory() as d:
            for sub in (".ai/modules/homeassistant/kod", ".ai/domains/_spiecie/homeassistant", "elsewhere"):
                os.makedirs(os.path.join(d, sub))
            script = shutil.copy(inv.__file__, os.path.join(d, ".ai/modules/homeassistant/kod/inwentarz.py"))
            with open(os.path.join(d, ".ai/domains/_spiecie/homeassistant/potrzeby.json"), "w") as f:
                json.dump({"remote": {"kind": "code", "path": "elsewhere/zdalnie.py"}}, f)
            with open(os.path.join(d, "elsewhere/zdalnie.py"), "w") as f:
                f.write("import sys\ndef tylko_ct103(name):\n    sys.exit('guard ' + name)\n")
            p = subprocess.run([sys.executable, script], capture_output=True, text=True, timeout=60)
        self.assertEqual((p.returncode, p.stderr.strip()), (1, "guard inwentarz.py"))


if __name__ == "__main__":
    unittest.main()
