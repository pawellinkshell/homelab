#!/usr/bin/env python3
"""Tests of ha_admin.py and of the agent CLI ha-admin (HOM-354): allow-list, agent token, 503 without HA token, websocket
round trip against a fake Home Assistant, audit log without tokens. Stdlib only."""
import base64
import contextlib
import hashlib
import http.client
import importlib.machinery
import importlib.util
import io
import json
import os
import re
import socket
import struct
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ha_admin  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
loader = importlib.machinery.SourceFileLoader("ha_admin_cli", os.path.join(HERE, "ha-admin"))
spec = importlib.util.spec_from_loader("ha_admin_cli", loader)
cli = importlib.util.module_from_spec(spec)
loader.exec_module(cli)

AGENT = "agent-token-123"
ADMIN = "ha-admin-token-456"


class FakeHA:
    """Server side of the HA websocket API: auth, then one result per command."""

    def __init__(self, token=ADMIN, success=True, big=False):
        self.token, self.success, self.big = token, success, big
        self.result = None   # overrides the default result (area list)
        self.commands = []
        self.srv = socket.socket()
        self.srv.bind(("127.0.0.1", 0))
        self.srv.listen(5)
        self.port = self.srv.getsockname()[1]
        threading.Thread(target=self.serve, daemon=True).start()

    def serve(self):
        while True:
            try:
                conn, _ = self.srv.accept()
            except OSError:
                return
            threading.Thread(target=self.session, args=(conn,), daemon=True).start()

    @staticmethod
    def read_exact(conn, n):
        out = b""
        while len(out) < n:
            chunk = conn.recv(n - len(out))
            if not chunk:
                raise OSError("closed")
            out += chunk
        return out

    def recv(self, conn):
        b1, b2 = self.read_exact(conn, 2)
        n = b2 & 0x7F
        if n == 126:
            n = struct.unpack("!H", self.read_exact(conn, 2))[0]
        elif n == 127:
            n = struct.unpack("!Q", self.read_exact(conn, 8))[0]
        assert b2 & 0x80, "client frames must be masked"
        mask = self.read_exact(conn, 4)
        data = bytes(b ^ mask[i % 4] for i, b in enumerate(self.read_exact(conn, n)))
        return b1 & 0x0F, data

    @staticmethod
    def send(conn, obj, ping=False):
        if ping:
            conn.sendall(b"\x89\x00")
        data = json.dumps(obj).encode()
        n = len(data)
        if n < 126:
            head = struct.pack("!BB", 0x81, n)
        elif n < 65536:
            head = struct.pack("!BBH", 0x81, 126, n)
        else:
            head = struct.pack("!BBQ", 0x81, 127, n)
        conn.sendall(head + data)

    def session(self, conn):
        try:
            head = b""
            while b"\r\n\r\n" not in head:
                head += conn.recv(4096)
            key = [ln.split(":", 1)[1].strip() for ln in head.decode().split("\r\n")
                   if ln.lower().startswith("sec-websocket-key")][0]
            accept = base64.b64encode(hashlib.sha1(key.encode() + ha_admin.Ws.GUID).digest()).decode()
            conn.sendall(("HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\n"
                          f"Connection: Upgrade\r\nSec-WebSocket-Accept: {accept}\r\n\r\n").encode())
            self.send(conn, {"type": "auth_required", "ha_version": "2026.11.0"})
            _, data = self.recv(conn)
            if json.loads(data).get("access_token") != self.token:
                self.send(conn, {"type": "auth_invalid", "message": "Invalid access token"})
                return
            self.send(conn, {"type": "auth_ok"})
            _, data = self.recv(conn)
            cmd = json.loads(data)
            self.commands.append(cmd)
            if not self.success:
                self.send(conn, {"id": cmd["id"], "type": "result", "success": False,
                                 "error": {"code": "not_found", "message": "Area not found"}})
                return
            result = [{"area_id": "living_room", "name": "Living room", "aliases": []}]
            if self.result is not None:
                result = self.result
            if self.big:
                result = [{"entity_id": f"light.x{i}", "name": "x" * 50} for i in range(3000)]
            self.send(conn, {"id": cmd["id"], "type": "event", "event": {}}, ping=True)
            self.send(conn, {"id": cmd["id"], "type": "result", "success": True, "result": result})
            self.recv(conn)  # close frame
        except (OSError, AssertionError, IndexError, ValueError):
            pass
        finally:
            conn.close()

    def stop(self):
        self.srv.close()


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.logfile = os.path.join(self.tmp.name, "ha-admin.log")
        ha_admin.log.handlers.clear()
        ha_admin.setup_log(self.logfile)
        ha_admin.log.handlers[:] = [h for h in ha_admin.log.handlers
                                    if isinstance(h, ha_admin.logging.FileHandler)]
        self.ha = FakeHA()
        self.env = mock.patch.dict(os.environ, {"BRAMKA_TOKEN": AGENT, "HA_ADMIN_TOKEN": ADMIN})
        self.env.start()
        self.hp = mock.patch.multiple(ha_admin, HA_HOST="127.0.0.1", HA_PORT=self.ha.port)
        self.hp.start()
        # ha_call has default args bound at import: route through the patched module values.
        real = ha_admin.ha_call
        self.call = mock.patch.object(ha_admin, "ha_call",
                                      lambda token, cmd: real(token, cmd, "127.0.0.1", self.ha.port))
        self.call.start()
        self.srv = ThreadingHTTPServer(("127.0.0.1", 0), ha_admin.Handler)
        threading.Thread(target=self.srv.serve_forever, args=(0.01,), daemon=True).start()

    def tearDown(self):
        self.srv.shutdown()
        self.srv.server_close()
        self.call.stop()
        self.hp.stop()
        self.env.stop()
        self.ha.stop()
        for h in ha_admin.log.handlers:
            h.close()
        ha_admin.log.handlers.clear()
        self.tmp.cleanup()

    def post(self, cmd, token=AGENT, path="/ha", raw=None):
        c = http.client.HTTPConnection("127.0.0.1", self.srv.server_address[1], timeout=10)
        body = raw if raw is not None else json.dumps(cmd).encode()
        headers = {"Content-Type": "application/json"}
        if token:
            headers["Authorization"] = f"Bearer {token}"
        c.request("POST", path, body=body, headers=headers)
        r = c.getresponse()
        return r.status, r.read().decode()

    def log_lines(self):
        with open(self.logfile) as f:
            return [json.loads(ln) for ln in f if ln.strip()]


class AllowList(Base):
    def test_read_passes(self):
        status, body = self.post({"type": "config/area_registry/list"})
        self.assertEqual(status, 200, body)
        self.assertEqual(json.loads(body)["result"][0]["area_id"], "living_room")
        self.assertEqual(self.ha.commands, [{"id": 1, "type": "config/area_registry/list"}])

    def test_unknown_operation_403(self):
        for op in ("config/area_registry/delete", "config/device_registry/remove_config_entry",
                   "config/entity_registry/remove", "auth/delete_refresh_token", "homeassistant/restart",
                   "lovelace/dashboards/delete", "lovelace/config/delete", "config/automation/config",
                   "execute_script", None, 5):
            status, body = self.post({"type": op, "domain": "light", "service": "turn_on"})
            self.assertEqual(status, 403, op)
            self.assertTrue(body.startswith("Bramka podglądu:"), body)
        self.assertEqual(self.ha.commands, [])

    def test_extra_field_403(self):
        cases = [{"type": "config/area_registry/update", "area_id": "living_room", "aliases": ["salon"],
                  "name": "Salon"},
                 {"type": "config/entity_registry/update", "entity_id": "light.a", "disabled_by": "user"},
                 {"type": "config/entity_registry/update", "entity_id": "light.a", "new_entity_id": "light.b"},
                 {"type": "config/area_registry/list", "id": 7}]
        for cmd in cases:
            self.assertEqual(self.post(cmd)[0], 403, cmd)
        self.assertEqual(self.ha.commands, [])

    def test_bad_values_400(self):
        cases = [{"type": "config/area_registry/update", "area_id": "living_room"},
                 {"type": "config/area_registry/update", "area_id": "Living Room", "aliases": ["x"]},
                 {"type": "config/area_registry/update", "area_id": "x", "aliases": "salon"},
                 {"type": "config/area_registry/update", "area_id": "x", "aliases": [""]},
                 {"type": "config/entity_registry/update", "entity_id": "light.a"},
                 {"type": "config/entity_registry/update", "entity_id": "nodot", "aliases": ["x"]},
                 {"type": "homeassistant/expose_entity", "assistants": ["cloud.alexa"],
                  "entity_ids": ["light.a"], "should_expose": True},
                 {"type": "homeassistant/expose_entity", "assistants": ["conversation"],
                  "entity_ids": ["light.a"], "should_expose": "yes"}]
        for cmd in cases:
            self.assertEqual(self.post(cmd)[0], 400, cmd)
        self.assertEqual(self.post(None, raw=b"{not json")[0], 400)
        self.assertEqual(self.ha.commands, [])

    def test_write_logged_without_tokens(self):
        cmd = {"type": "config/area_registry/update", "area_id": "living_room", "aliases": ["salon", "pokój dzienny"]}
        status, body = self.post(cmd)
        self.assertEqual(status, 200, body)
        self.assertEqual(self.ha.commands[0], {"id": 1, **cmd})
        self.post({"type": "homeassistant/restart"})
        lines = self.log_lines()
        self.assertEqual(lines[0]["op"], "config/area_registry/update")
        self.assertEqual(lines[0]["area_id"], "living_room")
        self.assertEqual(lines[0]["pola"]["aliases"], ["salon", "pokój dzienny"])
        self.assertEqual(lines[0]["status"], 200)
        self.assertEqual(lines[1]["status"], 403)
        with open(self.logfile) as f:
            text = f.read()
        self.assertNotIn(ADMIN, text)
        self.assertNotIn(AGENT, text)

    def test_reads_not_logged(self):
        self.post({"type": "config/entity_registry/list"})
        self.assertEqual(self.log_lines(), [])

    def test_entity_update_and_expose(self):
        self.assertEqual(self.post({"type": "config/entity_registry/update", "entity_id": "light.lampa_1",
                                    "aliases": ["lampa", None], "area_id": "living_room"})[0], 200)
        self.assertEqual(self.post({"type": "config/entity_registry/update", "entity_id": "light.lampa_1",
                                    "area_id": None})[0], 200)
        self.assertEqual(self.post({"type": "homeassistant/expose_entity", "assistants": ["conversation"],
                                    "entity_ids": ["light.lampa_1"], "should_expose": True})[0], 200)
        self.assertEqual(len(self.ha.commands), 3)

    def test_device_area_and_new_area(self):
        dev = "0123456789abcdef0123456789abcdef"
        self.assertEqual(self.post({"type": "config/device_registry/update", "device_id": dev,
                                    "area_id": "kitchen"})[0], 200)
        self.assertEqual(self.post({"type": "config/area_registry/create", "name": "Outdoor"})[0], 200)
        self.assertEqual(self.post({"type": "config/device_registry/update", "device_id": dev,
                                    "area_id": "kitchen", "disabled_by": "user"})[0], 403)
        self.assertEqual(self.post({"type": "config/device_registry/update", "device_id": dev,
                                    "name_by_user": "Gniazdko lodówki"})[0], 200)
        self.assertEqual(self.post({"type": "config/device_registry/update", "device_id": dev,
                                    "labels": ["x"], "area_id": "kitchen"})[0], 403)
        self.assertEqual(self.post({"type": "config/area_registry/create", "name": "Out", "icon": "mdi:x"})[0], 403)
        for bad in ({"type": "config/device_registry/update", "device_id": "XYZ", "area_id": "kitchen"},
                    {"type": "config/device_registry/update", "device_id": dev},
                    {"type": "config/device_registry/update", "device_id": dev, "name_by_user": "{{ x }}"},
                    {"type": "config/area_registry/create", "name": "{{ x }}"},
                    {"type": "config/area_registry/create", "name": ""}):
            self.assertEqual(self.post(bad)[0], 400, bad)
        self.assertEqual(len(self.ha.commands), 3)
        self.assertEqual(self.log_lines()[0]["device_id"], dev)

    def test_dashboard_only_dom_and_safe(self):
        view = {"title": "Dom", "type": "sections", "sections": [{"type": "grid", "cards": [
            {"type": "heading", "heading": "Kuchnia"},
            {"type": "tile", "entity": "light.swiatlo_kuchnia", "features": [{"type": "light-brightness"}],
             "tap_action": {"action": "toggle"}},
            {"type": "area", "area": "kitchen", "navigation_path": "/dashboard-dom/kuchnia"}]}]}
        ok = {"type": "lovelace/config/save", "url_path": "dashboard-dom", "config": {"views": [view]}}
        self.assertEqual(self.post(ok)[0], 200)
        self.assertEqual(self.post({"type": "lovelace/config", "url_path": "dashboard-dom"})[0], 200)
        self.assertEqual(self.post({"type": "lovelace/dashboards/create", "url_path": "dashboard-dom",
                                    "title": "Dom", "icon": "mdi:home", "show_in_sidebar": True,
                                    "require_admin": False})[0], 200)
        bad_cards = [{"type": "tile", "entity": "lock.drzwi",
                      "tap_action": {"action": "perform-action", "perform_action": "lock.unlock"}},
                     {"type": "button", "tap_action": {"action": "url", "url_path": "https://x"}},
                     {"type": "custom:button-card", "entity": "light.a"},
                     {"type": "iframe", "url": "http://x"},
                     {"type": "markdown", "content": "{{ states('sensor.x') }}"},
                     {"type": "markdown", "content": "[x](https://evil) ![](https://evil/p.png)"},
                     {"type": "tile", "entity": "light.a",
                      "tap_action": {"action": "navigate", "navigation_path": "https://evil"}},
                     {"type": "tile", "entity": "light.a", "hold_action": {"action": "call-service",
                                                                          "service": "light.turn_on"}}]
        for card in bad_cards:
            cmd = {"type": "lovelace/config/save", "url_path": "dashboard-dom",
                   "config": {"views": [{"cards": [card]}]}}
            self.assertEqual(self.post(cmd)[0], 400, card)
        for bad in ({"type": "lovelace/config/save", "url_path": "lovelace", "config": {"views": [view]}},
                    {"type": "lovelace/config", "url_path": "dashboard-energy"},
                    {"type": "lovelace/dashboards/create", "url_path": "dashboard-dom", "title": "Inny"},
                    {"type": "lovelace/dashboards/create", "url_path": "dashboard-dom", "title": "Dom",
                     "require_admin": True},
                    {"type": "lovelace/config/save", "url_path": "dashboard-dom", "config": {"views": []}}):
            self.assertEqual(self.post(bad)[0], 400, bad)
        self.assertEqual(len(self.ha.commands), 3)
        line = self.log_lines()[0]
        self.assertEqual(line["pola"]["url_path"], "dashboard-dom")
        self.assertNotIn("config", line["pola"])

    def test_large_result(self):
        self.ha.big = True
        status, body = self.post({"type": "config/entity_registry/list"})
        self.assertEqual(status, 200)
        self.assertEqual(len(json.loads(body)["result"]), 3000)


class FakeRest:
    """REST side of HA: config entry flow for template helpers, entry delete."""

    def __init__(self, final="create_entry"):
        self.calls, self.final, self.step = [], final, "light"
        outer = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def answer(self, status, obj):
                body = json.dumps(obj).encode()
                self.send_response(status)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def handle_any(self):
                n = int(self.headers.get("Content-Length") or 0)
                body = json.loads(self.rfile.read(n)) if n else None
                outer.calls.append((self.command, self.path, body, self.headers.get("Authorization")))
                if self.headers.get("Authorization") != f"Bearer {ADMIN}":
                    return self.answer(401, {"message": "unauthorized"})
                if self.command == "DELETE":
                    return self.answer(200, {"require_restart": False})
                if self.path.startswith("/api/config/automation/config/"):   # HOM-602
                    return self.answer(200 if outer.final == "create_entry" else 400, {"result": "ok"})
                if self.path == "/api/config/config_entries/options/flow":
                    return self.answer(200, {"type": "form", "flow_id": "opt456", "step_id": outer.step})
                if self.path.startswith("/api/config/config_entries/options/flow/"):
                    if outer.final == "create_entry":
                        return self.answer(200, {"type": "create_entry", "result": True})
                    return self.answer(400, {"message": "bad"})
                if self.path.endswith("/flow"):
                    return self.answer(200, {"type": "menu", "flow_id": "abc123", "step_id": "user"})
                if isinstance(body, dict) and set(body) == {"next_step_id"}:
                    return self.answer(200, {"type": "form", "flow_id": "abc123", "step_id": body["next_step_id"]})
                if outer.final == "create_entry":
                    return self.answer(200, {"type": "create_entry", "result": {
                        "entry_id": "E1", "title": body["name"]}})
                return self.answer(400, {"message": "bad"})

            do_POST = do_DELETE = handle_any

        self.srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=self.srv.serve_forever, args=(0.01,), daemon=True).start()

    def stop(self):
        self.srv.shutdown()
        self.srv.server_close()


class RoomLight(Base):
    """HOM-357: light on/off, rename, state reads, template room lights."""

    def setUp(self):
        super().setUp()
        self.rest = FakeRest()
        real = ha_admin.ha_rest
        self.rp = mock.patch.object(ha_admin, "ha_rest", lambda token, method, path, body=None:
                                    real(token, method, path, body, "127.0.0.1", self.rest.srv.server_address[1]))
        self.rp.start()

    def tearDown(self):
        self.rp.stop()
        self.rest.stop()
        super().tearDown()

    def test_light_service_allowed_and_logged(self):
        cmd = {"type": "call_service", "domain": "light", "service": "turn_off",
               "target": {"entity_id": ["light.aqara_1", "light.aqara_2"]}}
        self.assertEqual(self.post(cmd)[0], 200)
        self.assertEqual(self.ha.commands[0], {"id": 1, **cmd})
        line = self.log_lines()[0]
        self.assertEqual((line["op"], line["target"], line["status"]),
                         ("call_service", {"entity_id": ["light.aqara_1", "light.aqara_2"]}, 200))

    def test_light_service_limits(self):
        forbidden = [  # extra fields: 403
            {"type": "call_service", "domain": "light", "service": "turn_on",
             "target": {"entity_id": ["light.a"]}, "return_response": True}]
        bad = [  # bad values: 400
            {"type": "call_service", "domain": "switch", "service": "turn_off", "target": {"entity_id": ["switch.a"]}},
            {"type": "call_service", "domain": "lock", "service": "unlock", "target": {"entity_id": ["lock.a"]}},
            {"type": "call_service", "domain": "light", "service": "toggle", "target": {"entity_id": ["light.a"]}},
            {"type": "call_service", "domain": "light", "service": "turn_on", "target": {"entity_id": ["switch.a"]}},
            {"type": "call_service", "domain": "light", "service": "turn_on", "target": {"area_id": ["salon"]}},
            {"type": "call_service", "domain": "light", "service": "turn_on",
             "target": {"entity_id": ["light.a"], "area_id": ["salon"]}},
            {"type": "call_service", "domain": "light", "service": "turn_on", "target": {"entity_id": "light.a"}},
            {"type": "call_service", "domain": "light", "service": "turn_on", "target": {"entity_id": []}},
            {"type": "call_service", "domain": "light", "service": "turn_on"},
            # HOM-651/652: service_data only kelvin/brightness_pct in range, only light.turn_on
            {"type": "call_service", "domain": "light", "service": "turn_on",
             "target": {"entity_id": ["light.a"]}, "service_data": {"brightness": 1}},
            {"type": "call_service", "domain": "light", "service": "turn_on",
             "target": {"entity_id": ["light.a"]}, "service_data": {"color_temp_kelvin": 9000}},
            {"type": "call_service", "domain": "light", "service": "turn_on",
             "target": {"entity_id": ["light.a"]}, "service_data": {"color_temp_kelvin": "4000"}},
            {"type": "call_service", "domain": "light", "service": "turn_on",
             "target": {"entity_id": ["light.a"]}, "service_data": {"brightness_pct": 0}},
            {"type": "call_service", "domain": "light", "service": "turn_on",
             "target": {"entity_id": ["light.a"]}, "service_data": {}},
            {"type": "call_service", "domain": "light", "service": "turn_off",
             "target": {"entity_id": ["light.a"]}, "service_data": {"color_temp_kelvin": 4000}},
            {"type": "call_service", "domain": "switch", "service": "turn_on",
             "target": {"entity_id": ["switch.swiatlo_adaptacyjne_salon"]},
             "service_data": {"color_temp_kelvin": 4000}},
            {"type": "call_service", "domain": "light", "service": "turn_on",
             "target": {"entity_id": ["switch.swiatlo_adaptacyjne_salon"]}},
            {"type": "call_service", "domain": "switch", "service": "turn_on",
             "target": {"entity_id": ["light.a"]}}]
        for cmd in forbidden:
            self.assertEqual(self.post(cmd)[0], 403, cmd)
        for cmd in bad:
            self.assertEqual(self.post(cmd)[0], 400, cmd)
        self.assertEqual(self.ha.commands, [])

    def test_reads_and_rename(self):
        self.assertEqual(self.post({"type": "get_states"})[0], 200)
        self.assertEqual(self.post({"type": "config_entries/get", "domain": "template"})[0], 200)
        self.assertEqual(self.post({"type": "config_entries/get", "domain": "hue"})[0], 400)
        self.assertEqual(self.post({"type": "config_entries/get"})[0], 400)
        self.assertEqual(self.post({"type": "config/entity_registry/update", "entity_id": "light.aqara_1",
                                    "name": "Przekaźnik salon"})[0], 200)
        self.assertEqual(self.post({"type": "config/entity_registry/update", "entity_id": "light.aqara_1",
                                    "name": None})[0], 200)
        self.assertEqual(self.post({"type": "config/entity_registry/update", "entity_id": "light.aqara_1",
                                    "name": "{{ 1 }}"})[0], 400)
        self.assertEqual(len(self.ha.commands), 4)
        self.assertEqual([x["op"] for x in self.log_lines()],
                         ["config_entries/get"] * 2 + ["config/entity_registry/update"] * 3)

    def test_get_states_only_lights(self):
        self.ha.result = [
            {"entity_id": "light.hue_a", "state": "unavailable", "last_changed": "t",
             "attributes": {"friendly_name": "Hue A", "xy_color": [0.1, 0.2]}},
            {"entity_id": "camera.drzwi", "state": "idle", "attributes": {"access_token": "sekret"}},
            {"entity_id": "device_tracker.telefon", "state": "home", "attributes": {"latitude": 52.1}}]
        status, body = self.post({"type": "get_states"})
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body)["result"], [{"entity_id": "light.hue_a", "state": "unavailable",
                                                      "last_changed": "t",
                                                      "attributes": {"friendly_name": "Hue A"}}])
        self.assertNotIn("sekret", body)

    def test_room_light_create(self):
        self.ha.result = [{"entry_id": "X", "title": "Światło kuchnia"}]
        cmd = {"type": "bramka/swiatlo_pomieszczenia", "nazwa": "Światło salon",
               "przekazniki": ["light.aqara_1"], "lampy": ["light.hue_a", "light.hue_b"]}
        status, body = self.post(cmd)
        self.assertEqual(status, 200, body)
        self.assertEqual(json.loads(body)["result"], {"entry_id": "E1", "title": "Światło salon"})
        self.assertEqual(self.ha.commands, [{"id": 1, "type": "config_entries/get", "domain": "template"}])
        steps = [(m, path, b) for m, path, b, _ in self.rest.calls]
        self.assertEqual(steps[0], ("POST", "/api/config/config_entries/flow",
                                    {"handler": "template", "show_advanced_options": False}))
        self.assertEqual(steps[1], ("POST", "/api/config/config_entries/flow/abc123", {"next_step_id": "light"}))
        opts = steps[2][2]
        self.assertEqual(set(opts), {"name", "state", "turn_on", "turn_off", "level", "set_level",
                                     "temperature", "set_temperature"})
        self.assertEqual(opts["set_level"][-1], {"action": "light.turn_on",
                                                 "target": {"entity_id": ["light.hue_a", "light.hue_b"]},
                                                 "continue_on_error": True,
                                                 "data": {"brightness": "{{ brightness }}"}})
        self.assertEqual(opts["set_level"][1]["target"]["entity_id"], ["light.aqara_1"])
        self.assertNotIn("data", opts["turn_on"][-1])
        self.assertTrue(opts["state"].startswith(ha_admin.ROOM_MARK))
        self.assertIn('["light.aqara_1"]', opts["state"])
        self.assertEqual(opts["turn_off"], [{"action": "light.turn_off",
                                             "target": {"entity_id": ["light.aqara_1"]}}])
        actions = [a.get("action") for a in opts["turn_on"] if "action" in a]
        self.assertEqual(actions, ["light.turn_on", "light.turn_on"])
        self.assertEqual(opts["turn_on"][-1]["target"]["entity_id"], ["light.hue_a", "light.hue_b"])
        line = self.log_lines()[0]
        self.assertEqual((line["op"], line["nazwa"], line["status"]),
                         ("bramka/swiatlo_pomieszczenia", "Światło salon", 200))

    def test_automation_deploy(self):
        """HOM-421: only a repo file name; same alias keeps the id, else homelab_<nazwa>."""
        d = os.path.join(os.path.dirname(os.path.abspath(__file__)), "automatyki")
        with mock.patch.object(ha_admin, "AUTOMATIONS_DIR", d):
            self.ha.result = [{"entity_id": "automation.pranie", "state": "on",
                               "attributes": {"friendly_name": "Pranie skończone", "id": "1700000000001"}}]
            st, body = self.post({"type": "bramka/automatyka", "nazwa": "pranie"})
            self.assertEqual(st, 200, body)
            self.assertEqual(json.loads(body)["result"]["id"], "1700000000001")
            st, body = self.post({"type": "bramka/automatyka", "nazwa": "zmywanie"})
            self.assertEqual(json.loads(body)["result"]["id"], "homelab_zmywanie")
            paths = [(m, path) for m, path, _, _ in self.rest.calls]
            self.assertEqual(paths, [("POST", "/api/config/automation/config/1700000000001"),
                                     ("POST", "/api/config/automation/config/homelab_zmywanie")])
            self.assertEqual(self.rest.calls[0][2]["alias"], "Pranie skończone")
            st, body = self.post({"type": "bramka/automatyka", "nazwa": "../etc/passwd"})
            self.assertEqual(st, 400, body)
            st, body = self.post({"type": "bramka/automatyka", "nazwa": "nie_ma"})
            self.assertEqual(st, 422, body)
            st, body = self.post({"type": "bramka/automatyka", "nazwa": "pranie", "config": {}})
            self.assertEqual(st, 403, body)

    def test_automation_files_valid(self):
        d = os.path.join(os.path.dirname(os.path.abspath(__file__)), "automatyki")
        for n in sorted(os.listdir(d)):
            self.assertRegex(n[:-5], ha_admin.AUTOMATION_NAME)
            cfg = json.load(open(os.path.join(d, n), encoding="utf-8"))
            self.assertTrue(cfg["alias"] and cfg["triggers"] and cfg["actions"], n)

    def test_doorbell_automations(self):
        """HOM-1421: offline > 1 h + recovery, low battery; HA state only, so no stream is opened."""
        d = os.path.dirname(os.path.abspath(__file__))
        man = json.load(open(os.path.join(d, "manifest.json"), encoding="utf-8"))
        shipped = {f["src"] for f in man["files"]}
        cfg = {}
        for n in ("wizjer_siec", "wizjer_bateria"):
            self.assertIn(f"automatyki/{n}.json", shipped)
            cfg[n] = json.load(open(os.path.join(d, "automatyki", n + ".json"), encoding="utf-8"))
        sensor = "sensor.hall_bialowieska_bateria"
        off, back = cfg["wizjer_siec"]["triggers"]
        self.assertEqual((off["entity_id"], off["to"], off["for"]), (sensor, "unavailable", {"hours": 1}))
        self.assertEqual((back["entity_id"], back["from"]), (sensor, "unavailable"))
        [low] = cfg["wizjer_bateria"]["triggers"]
        self.assertEqual((low["trigger"], low["entity_id"], low["below"]), ("numeric_state", sensor, 20))
        for c in cfg.values():
            self.assertEqual([a["action"] for a in c["actions"]], ["notify.mobile_app_iphonejan"])

    def test_room_light_existing_title_updates_options(self):
        """HOM-477: same name again = options flow of that entry (entity id, area, aliases stay)."""
        self.ha.result = [{"entry_id": "X1", "title": "Światło salon"}]
        cmd = {"type": "bramka/swiatlo_pomieszczenia", "nazwa": "Światło salon",
               "przekazniki": ["light.aqara_1"], "lampy": ["light.hue_a"]}
        status, body = self.post(cmd)
        self.assertEqual(status, 200, body)
        self.assertEqual(json.loads(body)["result"], {"entry_id": "X1", "title": "Światło salon",
                                                      "zmienione": True})
        steps = [(m, path, b) for m, path, b, _ in self.rest.calls]
        self.assertEqual(steps[0], ("POST", "/api/config/config_entries/options/flow",
                                    {"handler": "X1", "show_advanced_options": False}))
        self.assertEqual(steps[1][1], "/api/config/config_entries/options/flow/opt456")
        self.assertEqual(set(steps[1][2]), {"state", "turn_on", "turn_off", "level", "set_level",
                                              "temperature", "set_temperature"})
        self.assertEqual(len(steps), 2)
        self.rest.final = "error"
        self.assertEqual(self.post(cmd)[0], 422)
        self.assertEqual(self.rest.calls[-1][0:2], ("DELETE", "/api/config/config_entries/options/flow/opt456"))

    def test_room_light_flow_error(self):
        self.ha.result = [{"entry_id": "X", "title": "Światło kuchnia"}]
        cmd = {"type": "bramka/swiatlo_pomieszczenia", "nazwa": "Światło salon",
               "przekazniki": ["light.aqara_1"], "lampy": ["light.hue_a"]}
        self.rest.final = "error"
        self.assertEqual(self.post(cmd)[0], 422)
        self.assertEqual(self.rest.calls[-1][0:2], ("DELETE", "/api/config/config_entries/flow/abc123"))

    def test_room_light_validation(self):
        base = {"type": "bramka/swiatlo_pomieszczenia", "nazwa": "Światło salon",
                "przekazniki": ["light.aqara_1"], "lampy": ["light.hue_a"]}
        bad = [{"nazwa": "Salon"}, {"nazwa": "Światło "}, {"nazwa": "Światło {{ x }}"},
               {"przekazniki": []}, {"przekazniki": ["switch.a"]}, {"lampy": ["light.aqara_1"]},
               {"lampy": ["light.a", "light.a"]}, {"przekazniki": "light.aqara_1"},
               {"lampy": ["light.x' ~ states('y') ~ '"]}]
        for change in bad:
            self.assertEqual(self.post({**base, **change})[0], 400, change)
        self.assertEqual(self.post({**base, "turn_on": []})[0], 403)
        self.assertEqual(self.ha.commands, [])
        self.assertEqual(self.rest.calls, [])

    def test_room_light_delete_only_own(self):
        self.ha.result = [{"entry_id": "E1", "title": "Światło salon"},
                          {"entry_id": "E2", "title": "Temperatura średnia"}]
        self.assertEqual(self.post({"type": "bramka/swiatlo_pomieszczenia/usun", "entry_id": "E1"})[0], 200)
        self.assertEqual(self.rest.calls[-1][0:2], ("DELETE", "/api/config/config_entries/entry/E1"))
        n = len(self.rest.calls)
        for eid in ("E2", "E9"):
            status, body = self.post({"type": "bramka/swiatlo_pomieszczenia/usun", "entry_id": eid})
            self.assertEqual(status, 422, body)
        self.assertEqual(self.post({"type": "bramka/swiatlo_pomieszczenia/usun", "entry_id": "../x"})[0], 400)
        self.assertEqual(len(self.rest.calls), n)

    def test_options_render_valid_structure(self):
        o = ha_admin.room_light_options("Światło salon", ["light.r1", "light.r2"], ["light.h1"])
        self.assertEqual(o["turn_off"][0]["target"]["entity_id"], ["light.r1", "light.r2"])
        wait = next(a for a in o["turn_on"] if "wait_template" in a)
        self.assertTrue(wait["continue_on_timeout"])
        self.assertEqual(o["state"].count("{{"), 1)
        self.assertIn('["light.h1"]', o["level"])
        self.assertTrue(o["level"].endswith("if b else 0 }}"))


    def test_light_service_kelvin_and_adaptive_switch(self):
        """HOM-651/652: kelvin read-back test and the gate's adaptive switches pass, logged."""
        cmd = {"type": "call_service", "domain": "light", "service": "turn_on",
               "target": {"entity_id": ["light.swiatlo_salon"]},
               "service_data": {"color_temp_kelvin": 6535, "brightness_pct": 80}}
        self.assertEqual(self.post(cmd)[0], 200)
        self.assertEqual(self.ha.commands[-1], {"id": 1, **cmd})
        sw = {"type": "call_service", "domain": "switch", "service": "turn_off",
              "target": {"entity_id": ["switch.swiatlo_adaptacyjne_salon"]}}
        self.assertEqual(self.post(sw)[0], 200)
        self.assertEqual([x["op"] for x in self.log_lines()], ["call_service"] * 2)

    def test_room_light_temperature(self):
        """HOM-651: temperature in mireds (template light), set_temperature = power then lamps at kelvin;
        brightness rides along only when HA sends it (one script per call)."""
        o = ha_admin.room_light_options("Światło salon", ["light.r1"], ["light.h1", "light.h2"])
        self.assertIn('["light.h1", "light.h2"]', o["temperature"])
        self.assertIn("color_temp_kelvin", o["temperature"])
        self.assertTrue(o["temperature"].endswith("| max if k else None }}"))
        st = o["set_temperature"]
        self.assertEqual(st[1], {"action": "light.turn_on", "target": {"entity_id": ["light.r1"]}})
        last = st[-1]
        self.assertEqual(last["if"][0]["value_template"], "{{ brightness is defined }}")
        self.assertEqual(last["then"][0]["data"], {"color_temp_kelvin": "{{ color_temp_kelvin }}",
                                                   "brightness": "{{ brightness }}"})
        self.assertEqual(last["else"][0], {"action": "light.turn_on", "target": {"entity_id": ["light.h1", "light.h2"]},
                                           "continue_on_error": True,
                                           "data": {"color_temp_kelvin": "{{ color_temp_kelvin }}"}})
        self.assertNotIn("if", o["set_level"][-1])

    def test_color_sensor_create(self):
        self.ha.result = [{"entry_id": "X", "title": "Światło salon"}]
        cmd = {"type": "bramka/barwa_pomieszczenia", "nazwa": "Barwa salon", "swiatlo": "light.swiatlo_salon"}
        status, body = self.post(cmd)
        self.assertEqual(status, 200, body)
        steps = [(m, path, b) for m, path, b, _ in self.rest.calls]
        self.assertEqual(steps[1][2], {"next_step_id": "sensor"})
        opts = steps[2][2]
        self.assertEqual(opts["name"], "Barwa salon")
        self.assertEqual((opts["unit_of_measurement"], opts["state_class"]), ("K", "measurement"))
        self.assertIn("state_attr(\"light.swiatlo_salon\", 'color_temp_kelvin')", opts["state"])
        self.assertIn("is_state(\"light.swiatlo_salon\", 'on')", opts["state"])
        line = self.log_lines()[0]
        self.assertEqual((line["op"], line["nazwa"], line["swiatlo"], line["status"]),
                         ("bramka/barwa_pomieszczenia", "Barwa salon", "light.swiatlo_salon", 200))
        bad = [{"nazwa": "Barwa "}, {"nazwa": "Światło salon"}, {"nazwa": "Barwa {{ x }}"},
               {"swiatlo": "light.aqara_1"}, {"swiatlo": "sensor.swiatlo_salon"}]
        n = len(self.rest.calls)
        for change in bad:
            self.assertEqual(self.post({**cmd, **change})[0], 400, change)
        self.assertEqual(self.post({**cmd, "state": "{{ 1 }}"})[0], 403)
        self.assertEqual(len(self.rest.calls), n)

    def test_color_sensor_existing_updates(self):
        self.ha.result = [{"entry_id": "S1", "title": "Barwa salon"}]
        self.rest.step = "sensor"
        cmd = {"type": "bramka/barwa_pomieszczenia", "nazwa": "Barwa salon", "swiatlo": "light.swiatlo_salon"}
        status, body = self.post(cmd)
        self.assertEqual(status, 200, body)
        self.assertEqual(json.loads(body)["result"], {"entry_id": "S1", "title": "Barwa salon", "zmienione": True})
        self.assertNotIn("name", self.rest.calls[1][2])

    def test_adaptive_switch(self):
        """HOM-652: only a Hue smart scene (is_active) and an existing room light; switch template."""
        self.ha.result = [
            {"entity_id": "light.swiatlo_salon", "state": "off", "attributes": {}},
            {"entity_id": "scene.salon_swiatlo_naturalne", "state": "x", "attributes": {"is_active": False}},
            {"entity_id": "scene.salon_czytanie", "state": "x", "attributes": {"is_dynamic": False}},
            {"entry_id": "X", "title": "Światło salon"}]
        cmd = {"type": "bramka/swiatlo_adaptacyjne", "nazwa": "Światło adaptacyjne salon",
               "swiatlo": "light.swiatlo_salon", "scena": "scene.salon_swiatlo_naturalne"}
        status, body = self.post(cmd)
        self.assertEqual(status, 200, body)
        steps = [(m, path, b) for m, path, b, _ in self.rest.calls]
        self.assertEqual(steps[1][2], {"next_step_id": "switch"})
        opts = steps[2][2]
        self.assertEqual(set(opts), {"name", "value_template", "turn_on", "turn_off"})
        self.assertEqual(opts["turn_on"], [
            {"action": "light.turn_on", "target": {"entity_id": "light.swiatlo_salon"}},
            {"action": "scene.turn_on", "target": {"entity_id": "scene.salon_swiatlo_naturalne"}}])
        self.assertIn("is_state_attr(\"scene.salon_swiatlo_naturalne\", 'is_active', true)", opts["value_template"])
        off = opts["turn_off"][0]["then"][0]
        self.assertEqual((off["action"], off["target"]), ("light.turn_on", {"entity_id": "light.swiatlo_salon"}))
        self.assertIn("color_temp_kelvin", off["data"])
        n = len(self.rest.calls)
        for change in ({"scena": "scene.salon_czytanie"}, {"scena": "scene.brak"},
                       {"swiatlo": "light.swiatlo_brak"}):
            status, body = self.post({**cmd, **change})
            self.assertEqual(status, 422, (change, body))
        for change in ({"scena": "light.swiatlo_salon"}, {"nazwa": "Światło salon"}, {"swiatlo": "light.hue_a"}):
            self.assertEqual(self.post({**cmd, **change})[0], 400, change)
        self.assertEqual(len(self.rest.calls), n)

    def test_get_states_colour_attributes(self):
        """HOM-651/652: lights keep colour attributes; Hue smart scenes, „Barwa …” sensors and adaptive
        switches are shown; other scenes, sensors and switches are not."""
        self.ha.result = [
            {"entity_id": "light.swiatlo_salon", "state": "on", "last_changed": "t", "attributes": {
                "friendly_name": "Światło salon", "color_mode": "color_temp", "color_temp_kelvin": 6535,
                "min_color_temp_kelvin": 2000, "max_color_temp_kelvin": 6535, "brightness": 255,
                "supported_color_modes": ["color_temp"], "effect_list": ["x"]}},
            {"entity_id": "scene.salon_swiatlo_naturalne", "state": "x", "last_changed": "t",
             "attributes": {"friendly_name": "Światło naturalne", "is_active": True, "group_name": "Living room",
                            "id": "abc"}},
            {"entity_id": "scene.salon_czytanie", "state": "x", "attributes": {"friendly_name": "Czytanie"}},
            {"entity_id": "sensor.barwa_salon", "state": "6535", "last_changed": "t",
             "attributes": {"friendly_name": "Barwa salon", "unit_of_measurement": "K"}},
            {"entity_id": "sensor.telefon_gps", "state": "1", "attributes": {"friendly_name": "Telefon"}},
            {"entity_id": "switch.swiatlo_adaptacyjne_salon", "state": "on", "last_changed": "t",
             "attributes": {"friendly_name": "Światło adaptacyjne salon"}},
            {"entity_id": "switch.aqara_plug", "state": "on", "attributes": {"friendly_name": "Plug"}}]
        status, body = self.post({"type": "get_states"})
        self.assertEqual(status, 200)
        res = {s["entity_id"]: s["attributes"] for s in json.loads(body)["result"]}
        self.assertEqual(set(res), {"light.swiatlo_salon", "scene.salon_swiatlo_naturalne", "sensor.barwa_salon",
                                    "switch.swiatlo_adaptacyjne_salon"})
        self.assertEqual(res["light.swiatlo_salon"]["color_temp_kelvin"], 6535)
        self.assertNotIn("effect_list", res["light.swiatlo_salon"])
        self.assertEqual(res["scene.salon_swiatlo_naturalne"],
                         {"friendly_name": "Światło naturalne", "is_active": True, "group_name": "Living room"})
        self.assertEqual(res["sensor.barwa_salon"]["unit_of_measurement"], "K")

    def test_get_states_asus_strip(self):
        """HOM-1471: the ASUS strip plug (state, last_changed) and both strip automations (state,
        last_triggered) are shown with no other attribute; other switches and automations stay hidden."""
        self.ha.result = [
            {"entity_id": "switch.aqara_power_plug_h2_eu_2", "state": "unavailable", "last_changed": "t1",
             "attributes": {"friendly_name": "ASUS Backup Power Plug RGB", "power": 3}},
            {"entity_id": "automation.asus_wlacz_listwe_przed_wybudzeniem_hom_602", "state": "on",
             "last_changed": "t2", "attributes": {"friendly_name": "ASUS – włącz", "id": "hom602_asus_listwa",
                                                  "last_triggered": "t3", "current": 0}},
            {"entity_id": "automation.asus_wylacz_listwe_po_wylaczeniu_asus_a_hom_20", "state": "on",
             "last_changed": "t4", "attributes": {"last_triggered": None, "mode": "single"}},
            {"entity_id": "switch.aqara_power_plug_h2_eu_3", "state": "on", "attributes": {}},
            {"entity_id": "automation.dzwonek", "state": "on", "attributes": {"last_triggered": "t5"}}]
        status, body = self.post({"type": "get_states"})
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body)["result"], [
            {"entity_id": "switch.aqara_power_plug_h2_eu_2", "state": "unavailable", "last_changed": "t1",
             "attributes": {}},
            {"entity_id": "automation.asus_wlacz_listwe_przed_wybudzeniem_hom_602", "state": "on",
             "last_changed": "t2", "attributes": {"last_triggered": "t3"}},
            {"entity_id": "automation.asus_wylacz_listwe_po_wylaczeniu_asus_a_hom_20", "state": "on",
             "last_changed": "t4", "attributes": {"last_triggered": None}}])

    def test_delete_color_sensor_allowed(self):
        self.ha.result = [{"entry_id": "S1", "title": "Barwa salon"}]
        self.assertEqual(self.post({"type": "bramka/swiatlo_pomieszczenia/usun", "entry_id": "S1"})[0], 200)


class Gate(Base):
    def test_agent_token_required(self):
        self.assertEqual(self.post({"type": "config/area_registry/list"}, token=None)[0], 401)
        self.assertEqual(self.post({"type": "config/area_registry/list"}, token="wrong")[0], 401)
        self.assertEqual(self.ha.commands, [])

    def test_no_admin_token_503_after_allow_list(self):
        with mock.patch.dict(os.environ, {"HA_ADMIN_TOKEN": ""}):
            status, body = self.post({"type": "config/area_registry/list"})
            self.assertEqual(status, 503)
            self.assertIn("brak danych logowania", body)
            # The allow-list still answers first, so smoke can test it before the token exists.
            self.assertEqual(self.post({"type": "homeassistant/restart"})[0], 403)

    def test_ha_rejects_token_502(self):
        self.ha.token = "other"
        status, body = self.post({"type": "config/area_registry/update", "area_id": "x", "aliases": ["y"]})
        self.assertEqual(status, 502)
        self.assertIn("auth_invalid", body)
        self.assertEqual(self.log_lines()[0]["status"], 502)

    def test_ha_error_422(self):
        self.ha.success = False
        status, body = self.post({"type": "config/area_registry/update", "area_id": "x", "aliases": ["y"]})
        self.assertEqual(status, 422)
        self.assertEqual(json.loads(body)["error"]["code"], "not_found")

    def test_other_paths_and_methods(self):
        self.assertEqual(self.post({"type": "config/area_registry/list"}, path="/api/websocket")[0], 404)
        c = http.client.HTTPConnection("127.0.0.1", self.srv.server_address[1], timeout=5)
        c.request("DELETE", "/ha")
        self.assertEqual(c.getresponse().status, 405)
        c = http.client.HTTPConnection("127.0.0.1", self.srv.server_address[1], timeout=5)
        c.request("GET", "/zdrowie")
        self.assertEqual(c.getresponse().read(), b"ok")


class AsusStrip(RoomLight):
    """HOM-602: one fixed automation that switches the ASUS strip plug on."""
    WID = "a1B2c3D4e5F6a1B2c3D4e5F6a1B2c3D4e5F6a1B2c3D4e5F6"

    def test_writes_fixed_automation_and_hides_id_in_log(self):
        status, body = self.post({"type": "bramka/listwa_asus", "webhook_id": self.WID})
        self.assertEqual(status, 200, body)
        method, path, sent, auth = self.rest.calls[-2]
        self.assertEqual((method, path), ("POST", "/api/config/automation/config/hom602_asus_listwa"))
        self.assertEqual(sent["actions"], [{"action": "switch.turn_on",
                                            "target": {"entity_id": "switch.aqara_power_plug_h2_eu_2"}}])
        hook = sent["triggers"][0]
        self.assertEqual((hook["webhook_id"], hook["local_only"], hook["allowed_methods"]),
                         (self.WID, True, ["POST"]))
        self.assertEqual(sent["triggers"][1], {"trigger": "time", "at": "01:45:00"})
        self.assertEqual(self.ha.commands, [])
        with open(self.logfile) as f:
            text = f.read()
        self.assertNotIn(self.WID, text)
        self.assertIn("webhook_sha256", text)

    def test_only_webhook_id_accepted(self):
        for cmd, code in [({"type": "bramka/listwa_asus", "webhook_id": "short"}, 400),
                          ({"type": "bramka/listwa_asus", "webhook_id": self.WID + "/../x"}, 400),
                          ({"type": "bramka/listwa_asus", "webhook_id": 5}, 400),
                          ({"type": "bramka/listwa_asus", "webhook_wylacz_id": "x/../y"}, 400),
                          ({"type": "bramka/listwa_asus", "webhook_id": self.WID,
                            "entity_id": "lock.drzwi"}, 403)]:
            self.assertEqual(self.post(cmd)[0], code, cmd)
        self.assertEqual(self.rest.calls, [])

    def test_default_id(self):
        self.assertEqual(self.post({"type": "bramka/listwa_asus"})[0], 200)
        self.assertEqual(self.rest.calls[-2][2]["triggers"][0]["webhook_id"], ha_admin.ASUS_LISTWA_WEBHOOK)
        self.assertEqual(self.rest.calls[-1][2]["triggers"][0]["webhook_id"], ha_admin.ASUS_LISTWA_WYLACZ_WEBHOOK)

    def test_off_automation_fixed_and_refused_in_night_window(self):   # HOM-20
        wid_off = self.WID[::-1]
        status, body = self.post({"type": "bramka/listwa_asus", "webhook_id": self.WID,
                                  "webhook_wylacz_id": wid_off})
        self.assertEqual(status, 200, body)
        method, path, sent, _ = self.rest.calls[-1]
        self.assertEqual((method, path), ("POST", "/api/config/automation/config/hom020_asus_listwa_wylacz"))
        self.assertEqual(sent["actions"], [{"action": "switch.turn_off",
                                            "target": {"entity_id": "switch.aqara_power_plug_h2_eu_2"}}])
        self.assertEqual(sent["triggers"], [{"trigger": "webhook", "webhook_id": wid_off,
                                             "allowed_methods": ["POST"], "local_only": True}])
        # HA time condition with after > before wraps midnight: allowed 05:00 -> 01:40 only
        self.assertEqual(sent["conditions"], [{"condition": "time", "after": "05:00:00", "before": "01:40:00"}])
        with open(self.logfile) as f:
            text = f.read()
        self.assertNotIn(wid_off, text)
        self.assertIn("webhook_wylacz_sha256", text)

    def test_same_id_for_on_and_off_refused(self):
        status, _ = self.post({"type": "bramka/listwa_asus", "webhook_id": self.WID, "webhook_wylacz_id": self.WID})
        self.assertEqual(status, 422)
        self.assertEqual(self.rest.calls, [])

    def test_ha_refusal_is_422(self):
        self.rest.final = "bad"
        self.assertEqual(self.post({"type": "bramka/listwa_asus", "webhook_id": self.WID})[0], 422)


class Files(unittest.TestCase):
    here = os.path.dirname(os.path.abspath(__file__))

    def read(self, name):
        with open(os.path.join(self.here, name)) as f:
            return f.read()

    def test_port_8206_only_ct103_and_not_in_browser_proxy(self):
        caddy = self.read("Caddyfile")
        block = caddy.split(":8206 {", 1)[1].split("\n}\n", 1)[0]
        self.assertIn("@obcy not remote_ip 192.168.51.15\n", block)
        self.assertIn("reverse_proxy ha-admin:8080", block)
        # The browser proxy :8299 reaches 8200–8204, the panel 8207 (HOM-554) and the start pages
        # 8208–8218 (HOM-620), never 8205/8206.
        rx = re.search(r"header_regexp Host (\S+)", caddy.split(":8299 {", 1)[1]).group(1)
        for port in (8200, 8201, 8202, 8203, 8204, *range(8207, 8219)):
            self.assertRegex(f"192.168.51.25:{port}", rx)
        for port in (8205, 8206, 8219, 8220, 8299, 18208):
            self.assertNotRegex(f"192.168.51.25:{port}", rx)

    def test_start_pages_read_only(self):
        # HOM-620: 8208–8218 are GET/HEAD only, refuse with the gate's own 403, add no credential.
        caddy = self.read("Caddyfile")
        snippet = caddy.split("(podglad) {", 1)[1].split("\n}\n", 1)[0]
        for line in ("import wejscie", "@zapis not method GET HEAD", "import odmowy",
                     "header_up -Authorization", "header_up -Cookie", "header_down -Set-Cookie"):
            self.assertIn(line, snippet)
        self.assertNotIn("{$", snippet)
        self.assertIn("\nimport strony.caddy\n", caddy)
        pages = self.read("strony.caddy")
        for port in range(8208, 8219):
            block = pages.split(f":{port} {{", 1)[1].split("\n}\n", 1)[0]
            self.assertRegex(block.strip(), r"^import podglad 192\.168\.51\.\d+:\d+ # .+$")
        self.assertNotIn(":8219 {", caddy + pages)
        self.assertIn('"192.168.51.25:8208-8218:8208-8218"', self.read("docker-compose.yml"))

    def test_shipped_everywhere(self):
        self.assertIn('"src": "ha_admin.py"', self.read("manifest.json"))
        self.assertIn("ha_admin.py", self.read("utworz-ct.sh"))
        self.assertIn("ha_admin.py", self.read("ct/setup.sh"))
        compose = self.read("docker-compose.yml")
        self.assertIn('"192.168.51.25:8206:8206"', compose)
        self.assertIn("HA_ADMIN_TOKEN: ${HA_ADMIN_TOKEN:-}", compose)


class Cli(unittest.TestCase):
    """The CLI: commands it sends to the gate, output, errors."""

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
