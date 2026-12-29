"""Tests for stan.py (HOM-367): fixed file list, bad files as null, client allow-list."""

import datetime
import http.client
import json
import os
import sys
import tempfile
import threading
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import published  # noqa: E402
import stan  # noqa: E402


class Bundle(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        r = self.tmp.name
        for d in stan.PLIKI:
            os.makedirs(os.path.join(r, d))
        with open(os.path.join(r, "zrzuty", "poza-domem.json"), "w") as f:
            json.dump({"raty": 5}, f)
        with open(os.path.join(r, "zrzuty", "stan.json"), "w") as f:
            f.write("{zepsuty")
        with open(os.path.join(r, "zrzuty", "stan.db"), "w") as f:
            f.write("nie do wysłania")
        with open(os.path.join(r, "zrzuty", "poza-domem-narzedzia.json"), "w") as f:
            f.write(" " * (stan.MAX_BYTES + 10))

    def tearDown(self):
        self.tmp.cleanup()

    def test_only_listed_files_and_null_for_bad(self):
        b = stan.bundle(self.tmp.name, now=100)
        self.assertEqual(b["czas"], 100)
        self.assertEqual(b["pliki"]["zrzuty/poza-domem.json"], {"raty": 5})
        self.assertIsNone(b["pliki"]["zrzuty/stan.json"])      # broken JSON
        self.assertIsNone(b["pliki"]["zrzuty/lacze.json"])      # missing
        self.assertIsNone(b["pliki"]["zrzuty/poza-domem-narzedzia.json"])   # too big
        self.assertNotIn("zrzuty/stan.db", b["pliki"])
        self.assertEqual(len(b["pliki"]), sum(len(v) for v in stan.PLIKI.values()))


class Published(unittest.TestCase):
    """HOM-1992: files the modules publish; the module names here are made up."""
    NOW, HOUR = 1_800_000_000, 3600

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = tmp.name
        self.spec = {"path": "summary.json", "schema": 2, "max_age": 26 * self.HOUR, "title": "Alfa",
                     "view": "key-value", "link": ""}

    def put(self, module="alfa", raw=None, age=0, **fields):
        at = datetime.datetime.fromtimestamp(self.NOW - age, datetime.timezone.utc).isoformat()
        doc = {"schema": 2, "generated_at": at, "pairs": [["a", "1"]], **fields}
        os.makedirs(os.path.join(self.root, module), exist_ok=True)
        with open(os.path.join(self.root, module, "summary.json"), "w", encoding="utf-8") as f:
            f.write(json.dumps({k: v for k, v in doc.items() if v is not ...}) if raw is None else raw)

    def state(self, **spec):
        got = stan.module_state("alfa", {**self.spec, **spec}, self.root, self.NOW)
        self.assertEqual(bool(got["rows"]), got["status"] in ("ok", "stale"))      # never old data as an error
        self.assertEqual(bool(got["reason"]), got["status"] in ("missing", "error"))
        return got["status"]

    def test_age(self):
        limit = 26 * self.HOUR
        for age, want in ((-200, "ok"), (0, "ok"), (limit, "ok"), (limit + 1, "stale"), (3 * limit, "stale"),
                          (3 * limit + 1, "error"), (-3600, "error")):
            with self.subTest(age=age):
                self.put(age=age)
                self.assertEqual(self.state(), want)
        self.put(generated_at=...)              # freshness unknown: never shown as fresh
        self.assertEqual(self.state(), "stale")

    def test_bad_files(self):
        self.assertEqual(self.state(), "missing")
        cases = {"broken": {"raw": '{"schema": 2, "pai'}, "empty": {"raw": ""}, "list": {"raw": "[]"},
                 "deep": {"raw": "[" * 8000}, "not utf-8 text": {"raw": '"\\ud800"'}, "big": {"x": "y" * 9000},
                 "newer schema": {"schema": 3}, "old schema": {"schema": 0}, "bool schema": {"schema": True},
                 "no schema": {"schema": ...}, "naive date": {"generated_at": "2027-01-15T08:00:00"},
                 "bad date": {"generated_at": "yesterday"}, "date type": {"generated_at": 5},
                 "no pairs": {"pairs": ...}, "pair type": {"pairs": [["a", 1]]}, "pair size": {"pairs": [["a"]]},
                 "13 pairs": {"pairs": [["a", "b"]] * 13}, "long text": {"pairs": [["a", "b" * 121]]},
                 "own error": {"error": "OSError"}, "empty error": {"error": ""}}
        for name, fields in cases.items():
            with self.subTest(name):
                self.put(**fields)
                self.assertEqual(self.state(), "error")
        self.put(schema=1)
        self.assertEqual(self.state(), "ok")    # N-1

    def test_views(self):
        self.put(lines=["x", "y"], rows=[["a", "1", "2"], ["b"]])
        for view, want in (("key-value", [["a", "1"]]), ("lines", [["x", ""], ["y", ""]]),
                           ("table", [["a", "1 · 2"], ["b", ""]])):
            got = stan.module_state("alfa", {**self.spec, "view": view}, self.root, self.NOW)
            self.assertEqual((got["status"], got["rows"]), ("ok", want))

    def test_one_bad_module_does_not_hide_the_others(self):
        self.put("alfa")
        self.put("beta", raw="{")
        with mock.patch.object(stan, "PUBLISHED", {m: self.spec for m in ("beta", "gamma", "alfa")}):
            got = stan.bundle(self.root, now=self.NOW, pub=self.root)
        self.assertEqual([m["status"] for m in got["modules"]], ["error", "missing", "ok"])
        self.assertIn("zrzuty/poza-domem.json", got["pliki"])


class PublishedBlock(unittest.TestCase):
    """HOM-1992: PUBLISHED is generated from the module.yaml files."""
    CONTRACT = {"publish": [{"name": "raw", "path": "raw.json", "schema": 9, "max_age": "5m"},
                            {"name": "sum", "path": "summary.json", "schema": 1, "max_age": "26h"}],
                "tile": {"title": "Alfa", "view": "lines", "from": "sum"}}

    def expected(self, ct):
        with tempfile.TemporaryDirectory() as root:
            for name in ("alfa", "beta"):
                path = os.path.join(root, published.module_contracts.stosy.manifest(name, root=root))
                os.makedirs(os.path.dirname(path))
                with open(path, "w", encoding="utf-8") as f:
                    json.dump({"ct": ct}, f)
            owners = {".ai/modules/alfa": ("alfa", self.CONTRACT), ".ai/modules/beta": ("beta", {})}
            with mock.patch.object(published.module_contracts, "load", return_value=(owners, [])):
                return published.expected(root)

    def test_block_equals_module_yaml(self):
        want, errors = published.expected()
        self.assertEqual(errors, [])
        self.assertEqual(stan.PUBLISHED, want)
        self.assertEqual(published.main([]), 0)

    def test_only_the_file_behind_a_tile(self):
        self.assertEqual(self.expected("101"), ({"alfa": {
            "path": "summary.json", "schema": 1, "max_age": 26 * 3600, "title": "Alfa", "view": "lines",
            "link": ""}}, []))
        self.assertIn("only for a stack in CT 101", self.expected("109")[1][0])

    def test_a_changed_module_yaml_fails_the_check(self):
        with mock.patch.object(published, "expected", return_value=({"alfa": {}}, [])), \
                mock.patch.object(sys, "stderr"):
            self.assertEqual(published.main([]), 1)

    def test_block_markers(self):
        text = f"A = 1\n{published.BEGIN}old\n{published.END}B = 2\n"
        got = published.with_block(text, {"alfa": {"link": ""}})
        self.assertTrue(got.startswith("A = 1\n") and got.endswith("B = 2\n") and "old" not in got)
        with self.assertRaises(ValueError):
            published.with_block("A = 1\n", {})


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
        self.assertIn("zrzuty/poza-domem.json", body["pliki"])


if __name__ == "__main__":
    unittest.main()
