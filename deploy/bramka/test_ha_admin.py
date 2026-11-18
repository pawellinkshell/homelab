#!/usr/bin/env python3
"""Tests of ha_admin.py (HOM-354): allow-list, agent token, 503 without HA token, websocket
round trip against a fake Home Assistant, audit log without tokens. Stdlib only."""
import base64
import hashlib
import http.client
import json
import os
import socket
import struct
import sys
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ha_admin  # noqa: E402

AGENT = "agent-token-123"
ADMIN = "ha-admin-token-456"


class FakeHA:
    """Server side of the HA websocket API: auth, then one result per command."""

    def __init__(self, token=ADMIN, success=True, big=False):
        self.token, self.success, self.big = token, success, big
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
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()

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
        for op in ("call_service", "config/area_registry/delete", "config/area_registry/create",
                   "config/entity_registry/remove", "auth/delete_refresh_token", "homeassistant/restart",
                   "config/device_registry/update", "execute_script", None, 5):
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
        self.post({"type": "call_service"})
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

    def test_large_result(self):
        self.ha.big = True
        status, body = self.post({"type": "config/entity_registry/list"})
        self.assertEqual(status, 200)
        self.assertEqual(len(json.loads(body)["result"]), 3000)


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
            self.assertEqual(self.post({"type": "call_service"})[0], 403)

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
        self.assertIn(r"^192\.168\.51\.25:820[0-4]$", caddy)

    def test_shipped_everywhere(self):
        self.assertIn('"src": "ha_admin.py"', self.read("manifest.json"))
        self.assertIn("ha_admin.py", self.read("utworz-ct.sh"))
        self.assertIn("ha_admin.py", self.read("ct/setup.sh"))
        compose = self.read("docker-compose.yml")
        self.assertIn('"192.168.51.25:8206:8206"', compose)
        self.assertIn("HA_ADMIN_TOKEN: ${HA_ADMIN_TOKEN:-}", compose)


if __name__ == "__main__":
    unittest.main()
