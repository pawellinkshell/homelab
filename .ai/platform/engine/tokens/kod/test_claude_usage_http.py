#!/usr/bin/env python3
"""Tests for claude-usage-http (HOM-547). Run: python3 .ai/platform/engine/tokens/kod/test_claude_usage_http.py"""
import functools
import http.server
import importlib.machinery
import importlib.util
import json
import os
import tempfile
import threading
import unittest
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
loader = importlib.machinery.SourceFileLoader("claude_usage_http", os.path.join(HERE, "claude-usage-http"))
spec = importlib.util.spec_from_loader("claude_usage_http", loader)
cuh = importlib.util.module_from_spec(spec)
loader.exec_module(cuh)

NOW = 1_790_000_000


class Wiek(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = self.tmp.name

    def tearDown(self):
        self.tmp.cleanup()

    def put(self, name, text, mtime=None):
        p = os.path.join(self.dir, name)
        with open(p, "w") as f:
            f.write(text)
        if mtime is not None:
            os.utime(p, (mtime, mtime))
        return p

    def test_fresh_from_ts(self):
        self.put("zasoby.json", json.dumps({"ts": NOW - 120}), mtime=NOW - 5000)
        status, body = cuh.wiek(self.dir, "zasoby.json", now=NOW)
        self.assertEqual(status, 200)
        self.assertEqual(body["wiek_s"], 120)
        self.assertEqual(body["zrodlo"], "ts")

    def test_stale_from_ts(self):
        self.put("zasoby.json", json.dumps({"ts": NOW - 1200}))
        status, body = cuh.wiek(self.dir, "zasoby.json", now=NOW)
        self.assertEqual((status, body["wiek_s"]), (200, 1200))
        self.assertFalse(body["wiek_s"] < 900)  # the Gatus condition fails

    def test_mtime_when_no_ts(self):
        self.put("usage.json", json.dumps({"x": 1}), mtime=NOW - 300)
        status, body = cuh.wiek(self.dir, "usage.json", now=NOW)
        self.assertEqual((status, body["wiek_s"], body["zrodlo"]), (200, 300, "mtime"))

    def test_bad_json_and_bool_ts_use_mtime(self):
        self.put("a.json", "{nie json", mtime=NOW - 60)
        self.put("b.json", json.dumps({"ts": True}), mtime=NOW - 70)
        self.assertEqual(cuh.wiek(self.dir, "a.json", now=NOW)[1]["zrodlo"], "mtime")
        self.assertEqual(cuh.wiek(self.dir, "b.json", now=NOW)[1]["wiek_s"], 70)

    def test_future_ts_is_zero(self):
        self.put("zasoby.json", json.dumps({"ts": NOW + 50}))
        self.assertEqual(cuh.wiek(self.dir, "zasoby.json", now=NOW)[1]["wiek_s"], 0)

    def test_missing_file_404(self):
        self.assertEqual(cuh.wiek(self.dir, "zasoby.json", now=NOW)[0], 404)

    def test_names_outside_directory_rejected(self):
        for name in ("../etc/passwd", "..%2Fx.json", "a/b.json", "x.txt", "", ".json"):
            self.assertEqual(cuh.wiek(self.dir, name, now=NOW)[0], 400, name)


class Serwer(unittest.TestCase):
    """End to end on a loopback port: static files still served, /wiek/ answers JSON."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        with open(os.path.join(cls.tmp.name, "zasoby.json"), "w") as f:
            json.dump({"ts": 1, "obciazenie": "x"}, f)
        class Cichy(cuh.Handler):
            def log_message(self, *_):
                pass
        h = functools.partial(Cichy, directory=cls.tmp.name)
        cls.srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), h)
        cls.port = cls.srv.server_address[1]
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()
        cls.srv.server_close()
        cls.tmp.cleanup()

    def get(self, path):
        url = "http://127.0.0.1:%d%s" % (self.port, path)
        try:
            with urllib.request.urlopen(url, timeout=5) as r:
                return r.status, r.read()
        except urllib.error.HTTPError as e:
            return e.code, e.read()

    def test_static_file(self):
        status, data = self.get("/zasoby.json")
        self.assertEqual((status, json.loads(data)["obciazenie"]), (200, "x"))

    def test_wiek_stale(self):
        status, data = self.get("/wiek/zasoby.json")
        body = json.loads(data)
        self.assertEqual(status, 200)
        self.assertGreater(body["wiek_s"], 900)

    def test_wiek_missing_and_bad(self):
        self.assertEqual(self.get("/wiek/brak.json")[0], 404)
        self.assertEqual(self.get("/wiek/..%2F..%2Fetc%2Fpasswd")[0], 400)


if __name__ == "__main__":
    unittest.main()
