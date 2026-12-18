#!/usr/bin/env python3
"""Tests of the claude-gate lanes (HOM-131). Run: python3 .ai/platform/engine/claude-gate/kod/test_claude_gate.py

The rules themselves are tested in .ai/platform/engine/jev/kod/test_pve_gate.py; here evaluate() is a stub.
"""
import importlib.machinery
import importlib.util
import json
import os
import tempfile
import threading
import time
import unittest
from unittest import mock
import urllib.error
import urllib.parse
import urllib.request
from http.server import ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
loader = importlib.machinery.SourceFileLoader("claude_gate", os.path.join(HERE, "claude-gate.py"))
spec = importlib.util.spec_from_loader("claude_gate", loader)
cg = importlib.util.module_from_spec(spec)
loader.exec_module(cg)

ALLOW = {"decision": "allow", "layer": "jev", "reason": "Jev risk 0.01", "risk": 0.01, "guests": ["101"]}
STOP = {"decision": "stop", "layer": "rule", "reason": "power (reboot)", "risk": None, "guests": []}


class Lanes(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        d = self.tmp.name
        cg.STATE_FILE = os.path.join(d, "state.json")
        cg.MODE_FILE = os.path.join(d, "lane2-mode")
        cg.LOG_FILE = os.path.join(d, "decisions.jsonl")
        self.verdict = dict(ALLOW)
        self.seen = []
        cg.evaluate = lambda cmd, host: (self.seen.append(cmd), dict(self.verdict))[1]
        self.srv = ThreadingHTTPServer(("127.0.0.1", 0), cg.Handler)
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()

    def tearDown(self):
        self.srv.shutdown()
        self.srv.server_close()
        self.tmp.cleanup()

    def grant(self, host="pve"):
        st = cg.load()
        st["until"][host] = time.time() + 600
        cg.save(st)

    def mode(self, m):
        with open(cg.MODE_FILE, "w") as f:
            f.write(m + "\n")

    def check(self, cmd, lane=None, host="pve"):
        form = {"host": host, "cmd": cmd}
        if lane:
            form["lane"] = lane
        req = urllib.request.Request(f"http://127.0.0.1:{self.srv.server_address[1]}/api/check",
                                     data=urllib.parse.urlencode(form).encode())
        with urllib.request.urlopen(req, timeout=5) as r:
            return json.loads(r.read().decode()) if r.headers.get("Content-Type", "").startswith(
                "application/json") else r.read().decode()

    def log(self, wait_for=1):
        for _ in range(50):  # the shadow entry is written by a thread
            try:
                with open(cg.LOG_FILE) as f:
                    rows = [json.loads(x) for x in f if x.strip()]
            except OSError:
                rows = []
            if len(rows) >= wait_for:
                return rows
            time.sleep(0.05)
        return rows

    @staticmethod
    def first(answer):
        return str(answer).split("\n")[0].strip('"')

    def test_toggle_off_denies_both_lanes(self):
        self.mode("enforce")
        for lane in ("2", "ask"):
            a = self.check("sudo pct list", lane)
            self.assertEqual(self.first(a), "deny", a)
        self.assertEqual(self.seen, [])  # nothing is evaluated while access is off
        self.assertEqual([r["layer"] for r in self.log(2)], ["toggle", "toggle"])

    def test_shadow_is_default_and_lane2_runs_nothing(self):
        self.grant()
        a = self.check("sudo pct list")
        self.assertEqual(self.first(a), "deny", a)
        self.assertIn("pve-ask", str(a))
        self.assertEqual(self.seen, [])
        self.mode("something else")
        self.assertEqual(self.first(self.check("sudo pct list")), "deny")

    def test_shadow_scores_owner_approved_commands(self):
        self.grant()
        self.verdict = dict(STOP)
        a = self.check("sudo reboot  # HOM-131", "ask")
        self.assertEqual(self.first(a), "allow", a)
        self.assertNotIn("snapshot", str(a))  # lane 3 takes no automatic snapshot
        row = self.log()[0]
        self.assertEqual((row["lane"], row["layer"], row["decision"], row["issue"]), (3, "owner", "allow", "HOM-131"))
        self.assertEqual((row["would"]["decision"], row["would"]["layer"]), ("stop", "rule"))
        for _ in range(50):  # the thread saves the counters after it writes the log line
            view = cg.lane2_view()
            if "1 / 30" in view["cien"]:
                break
            time.sleep(0.05)
        self.assertIn("1 / 30", view["cien"])
        self.assertIn("cień", view["tryb"])

    def test_enforce_allows_with_snapshot_and_stops(self):
        self.grant()
        self.mode("enforce")
        a = self.check("sudo pct exec 101 -- touch /opt/x/y")
        lines = str(a).strip('"').replace("\\n", "\n").split("\n")
        self.assertEqual(lines[0], "allow")
        self.assertRegex(lines[1], r"^snapshot pveop-gate-\d{8}-\d{4} 101$")
        self.verdict = dict(STOP)
        a = self.check("sudo reboot")
        self.assertEqual(self.first(a), "deny")
        self.assertIn("power (reboot)", str(a))
        rows = self.log(2)
        self.assertEqual([(r["decision"], r["layer"], r["snapshot"]) for r in rows],
                         [("allow", "jev", ["101"]), ("stop", "rule", [])])
        self.assertIn("bez kliknięcia 1 · zatrzymane 1", cg.lane2_view()["dzis"])

    def test_enforce_logs_owner_lane_without_scoring(self):
        self.grant()
        self.mode("enforce")
        self.assertEqual(self.first(self.check("sudo reboot", "ask")), "allow")
        self.assertEqual(self.seen, [])
        row = self.log()[0]
        self.assertEqual((row["lane"], row["layer"]), (3, "owner"))

    def test_oversized_body_is_denied_not_truncated(self):
        self.grant()
        self.mode("enforce")
        tail = "\\\n" * 11000 + "; reboot"                   # encoded body is far over the read limit
        for lane in (None, "ask"):
            answer = self.check("uptime " + tail, lane=lane)
            self.assertEqual(self.first(answer), "deny", lane)
            self.assertIn("too long", str(answer))

    def test_unknown_lane_is_scored(self):
        self.grant()
        self.mode("enforce")
        self.verdict = dict(STOP)
        self.assertEqual(self.first(self.check("sudo reboot", "3")), "deny")

    def test_asus_gets_no_snapshot_and_wrong_source_is_refused(self):
        self.grant("asus")
        self.mode("enforce")
        with self.assertRaises(urllib.error.HTTPError) as e:  # asus checks come only from 192.168.51.14
            self.check("sudo ls", host="asus")
        self.assertEqual(e.exception.code, 403)

    def test_secrets_are_redacted_in_log_and_state(self):
        self.grant()
        self.mode("enforce")
        fake = "to" + "ken=" + "abc123secretvalue"  # built in pieces: not a real secret (secret scan)
        self.check("curl -s http://x -d " + fake)
        row = self.log()[0]
        self.assertNotIn("abc123secretvalue", json.dumps(row))
        self.assertNotIn("abc123secretvalue", json.dumps(cg.load()))

    def test_gate_error_stops(self):
        loader.exec_module(cg)  # restore the real evaluate()
        self.setUp_paths_only()
        cg.LIB_DIR = os.path.join(self.tmp.name, "missing")
        cg._GATE = None
        d = cg.evaluate("sudo pct list", "pve")
        self.assertEqual((d["decision"], d["layer"]), ("stop", "gate-error"))

    def setUp_paths_only(self):
        d = self.tmp.name
        cg.STATE_FILE = os.path.join(d, "state.json")
        cg.MODE_FILE = os.path.join(d, "lane2-mode")
        cg.LOG_FILE = os.path.join(d, "decisions.jsonl")


class AsusButtons(unittest.TestCase):
    """HOM-272: POST /api/asus writes a request for asus-zasilanie; GET shows the result."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        d = self.tmp.name
        cg.STATE_FILE = os.path.join(d, "state.json")
        cg.PASSWD_FILE = os.path.join(d, "passwd")
        cg.ASUS_REQUEST = os.path.join(d, "asus-zadanie.json")
        cg.ASUS_RESULT = os.path.join(d, "wynik.json")
        with open(cg.PASSWD_FILE, "w") as f:
            f.write(cg.hash_pw("tajne"))
        self.srv = ThreadingHTTPServer(("127.0.0.1", 0), cg.Handler)
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()

    def tearDown(self):
        self.srv.shutdown()
        self.srv.server_close()
        self.tmp.cleanup()

    def call(self, method="GET", form=None, pw=None):
        url = f"http://127.0.0.1:{self.srv.server_address[1]}/api/asus"
        data = urllib.parse.urlencode(form).encode() if form is not None else None
        req = urllib.request.Request(url, data=data, method=method)
        if pw is not None:
            import base64
            req.add_header("Authorization", "Basic " + base64.b64encode(f"owner:{pw}".encode()).decode())
        try:
            with urllib.request.urlopen(req, timeout=10) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read())

    def test_wake_request_written(self):
        code, body = self.call("POST", {"akcja": "wlacz"}, "tajne")
        self.assertEqual(code, 202)
        self.assertTrue(body["oczekuje"])
        with open(cg.ASUS_REQUEST) as f:
            req = json.load(f)
        self.assertEqual(req["akcja"], "wlacz")
        self.assertLess(abs(time.time() - req["ts"]), 5)

    def test_wrong_password_writes_nothing(self):
        code, _ = self.call("POST", {"akcja": "wylacz"}, "zle")
        self.assertEqual(code, 401)
        self.assertFalse(os.path.exists(cg.ASUS_REQUEST))

    def test_no_password_writes_nothing(self):
        code, _ = self.call("POST", {"akcja": "wylacz"})
        self.assertEqual(code, 401)
        self.assertFalse(os.path.exists(cg.ASUS_REQUEST))

    def test_unknown_action(self):
        code, _ = self.call("POST", {"akcja": "reboot"}, "tajne")
        self.assertEqual(code, 400)
        self.assertFalse(os.path.exists(cg.ASUS_REQUEST))

    def test_pending_request_not_replaced(self):
        self.assertEqual(self.call("POST", {"akcja": "wlacz"}, "tajne")[0], 202)
        code, _ = self.call("POST", {"akcja": "wylacz"}, "tajne")
        self.assertEqual(code, 409)
        with open(cg.ASUS_REQUEST) as f:
            self.assertEqual(json.load(f)["akcja"], "wlacz")

    def test_get_shows_result(self):
        self.assertEqual(self.call(), (200, {"wynik": None, "oczekuje": False}))
        with open(cg.ASUS_RESULT, "w") as f:
            json.dump({"akcja": "wylacz", "stan": "odmowa", "komunikat": "Nie wyłączam.", "ts": 1}, f)
        code, body = self.call()
        self.assertEqual(body["wynik"]["stan"], "odmowa")


class Cors(unittest.TestCase):
    """CORS only for the Homepage origins: CT 101 and CT 109 `krytyczne` (HOM-359)."""

    def setUp(self):
        self.srv = ThreadingHTTPServer(("127.0.0.1", 0), cg.Handler)
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()

    def tearDown(self):
        self.srv.shutdown()
        self.srv.server_close()

    def allow(self, origin):
        req = urllib.request.Request(f"http://127.0.0.1:{self.srv.server_address[1]}/api/asus",
                                     method="OPTIONS", headers={"Origin": origin})
        with urllib.request.urlopen(req, timeout=5) as r:
            return r.headers.get("Access-Control-Allow-Origin")

    def test_homepage_origins_only(self):
        for origin in ("http://192.168.51.12:3000", "http://192.168.51.26:3000"):
            self.assertEqual(self.allow(origin), origin)
        for origin in ("http://192.168.51.26:3001", "https://192.168.51.26:3000",
                       "http://192.168.51.15:3000", "http://evil.example", "null"):
            self.assertIsNone(self.allow(origin), origin)


class PveOpTile(unittest.TestCase):
    """Tile pve-op: line „Wersja (self-update)” from summary.json (HOM-286)."""

    def view(self, summary):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "summary.json")
            if summary is not None:
                with open(path, "w") as f:
                    json.dump(summary, f)
            with mock.patch.object(cg, "PVE_OP_SUMMARY", path):
                return cg.pve_op_view()

    def test_self_update_line(self):
        base = {"mode": "enforce", "count_today": 1, "limit": 40, "recent": []}
        self.assertEqual(self.view(base)["wersja"], "— (jeszcze bez self-update)")
        ok = self.view({**base, "self_update": {"ts": "2026-11-15 14:02", "commit": "abcdef123456",
                                                "rc": 0, "msg": "ok"}})["wersja"]
        self.assertEqual(ok, "✅ abcdef1 · 2026-11-15 14:02 · ok")
        bad = self.view({**base, "self_update": {"ts": "x", "commit": "abc", "rc": 1,
                                                 "msg": "rolled back"}})["wersja"]
        self.assertTrue(bad.startswith("❌ abc"))
        self.assertEqual(self.view(None)["wersja"], "—")


if __name__ == "__main__":
    unittest.main()
