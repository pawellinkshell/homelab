"""Tests for stan.py (HOM-367): fixed file list, bad files as null, client allow-list."""

import http.client
import json
import os
import sys
import tempfile
import threading
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import stan  # noqa: E402


class Bundle(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        r = self.tmp.name
        for d in stan.PLIKI:
            os.makedirs(os.path.join(r, d))
        with open(os.path.join(r, "poczta", "wp.json"), "w") as f:
            json.dump({"wiadomosci": 5}, f)
        with open(os.path.join(r, "zdrowie", "stan.json"), "w") as f:
            f.write("{zepsuty")
        with open(os.path.join(r, "poczta", "odsiew.db"), "w") as f:
            f.write("nie do wysłania")
        with open(os.path.join(r, "finanse", "eb-sync.json"), "w") as f:
            f.write(" " * (stan.MAX_BYTES + 10))

    def tearDown(self):
        self.tmp.cleanup()

    def test_only_listed_files_and_null_for_bad(self):
        b = stan.bundle(self.tmp.name, now=100)
        self.assertEqual(b["czas"], 100)
        self.assertEqual(b["pliki"]["poczta/wp.json"], {"wiadomosci": 5})
        self.assertIsNone(b["pliki"]["zdrowie/stan.json"])      # broken JSON
        self.assertIsNone(b["pliki"]["poczta/gmail.json"])      # missing
        self.assertIsNone(b["pliki"]["finanse/eb-sync.json"])   # too big
        self.assertNotIn("poczta/odsiew.db", b["pliki"])
        self.assertEqual(len(b["pliki"]), sum(len(v) for v in stan.PLIKI.values()))


class Server(unittest.TestCase):
    def setUp(self):
        self.srv = stan.http.server.ThreadingHTTPServer(("127.0.0.1", 0), stan.Handler)
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.port = self.srv.server_address[1]
        self.old = stan.KLIENCI

    def tearDown(self):
        stan.KLIENCI = self.old
        self.srv.shutdown()
        self.srv.server_close()

    def get(self, path):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        c.request("GET", path)
        r = c.getresponse()
        return r.status, json.loads(r.read())

    def test_allow_list(self):
        stan.KLIENCI = {"192.168.51.26"}
        self.assertEqual(self.get("/stan.json")[0], 403)
        self.assertEqual(self.get("/zdrowie"), (200, {"ok": True}))
        self.assertEqual(self.get("/inne")[0], 404)
        stan.KLIENCI = {"127.0.0.1"}
        code, body = self.get("/stan.json")
        self.assertEqual(code, 200)
        self.assertIn("poczta/wp.json", body["pliki"])


if __name__ == "__main__":
    unittest.main()
