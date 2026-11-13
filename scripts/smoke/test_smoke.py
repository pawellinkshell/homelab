#!/usr/bin/env python3
"""Tests for scripts/smoke/smoke.py (HOM-174). Run: python3 scripts/smoke/test_smoke.py"""
import json
import os
import struct
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import smoke  # noqa: E402


def dns_answer(qid, ips, rcode=0):
    q = b"\x06immich\x04home\x00" + struct.pack(">HH", 1, 1)
    data = struct.pack(">HHHHHH", qid, 0x8180 | rcode, 1, len(ips), 0, 0) + q
    for ip in ips:
        data += b"\xc0\x0c" + struct.pack(">HHIH", 1, 1, 60, 4) + bytes(int(x) for x in ip.split("."))
    return data


class Dns(unittest.TestCase):
    def test_parse_a(self):
        self.assertEqual(smoke.parse_a(dns_answer(7, ["192.168.51.12"]), 7), ["192.168.51.12"])
        self.assertEqual(smoke.parse_a(dns_answer(7, []), 7), [])

    def test_wrong_id_and_rcode_fail(self):
        with self.assertRaises(smoke.Fail):
            smoke.parse_a(dns_answer(7, ["1.2.3.4"]), 8)
        with self.assertRaises(smoke.Fail):
            smoke.parse_a(dns_answer(7, [], rcode=3), 7)

    def test_truncated_answer_fails(self):
        with self.assertRaises(smoke.Fail):
            smoke.parse_a(dns_answer(7, ["1.2.3.4"])[:30], 7)

    def test_home_name_must_match(self):
        with mock.patch.object(smoke, "dns_query", return_value=["10.0.0.9"]):
            with self.assertRaises(smoke.Fail):
                smoke.adguard_home_name()

    def test_router_must_agree(self):
        answers = {smoke.ADGUARD: ["192.168.51.10"], smoke.ROUTER: []}
        with mock.patch.object(smoke, "dns_query", side_effect=lambda s, n: answers[s]):
            with self.assertRaises(smoke.Fail):
                smoke.router_same_answer()


class Tokens(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        p = mock.patch.object(smoke, "TOKEN_DIR", self.tmp.name)
        p.start()
        self.addCleanup(p.stop)

    def test_missing_or_empty_token_skips(self):
        with self.assertRaises(smoke.Skip):
            smoke.token("immich")
        open(os.path.join(self.tmp.name, "smoke-immich"), "w").close()
        with self.assertRaises(smoke.Skip):
            smoke.token("immich")

    def test_paperless_search_counts(self):
        with open(os.path.join(self.tmp.name, "smoke-paperless"), "w") as f:
            f.write("abc\n")
        seen = {}

        def fake(url, headers=None):
            seen["url"], seen["auth"] = url, headers["Authorization"]
            return {"count": 0}
        with mock.patch.object(smoke, "known", return_value="polisa OC"), \
                mock.patch.object(smoke, "get_json", fake):
            with self.assertRaises(smoke.Fail):
                smoke.paperless_search()
        self.assertEqual(seen["auth"], "Token abc")
        self.assertIn("query=polisa%20OC", seen["url"])


class Runner(unittest.TestCase):
    def test_results_and_exit_code(self):
        def ok():
            return "fine"

        def bad():
            raise smoke.Fail("broken")

        def skip():
            raise smoke.Skip("no token")

        def crash():
            raise KeyError("x")
        with mock.patch.dict(smoke.STACKS, {"a": [("ok", ok), ("skip", skip)], "b": [("bad", bad), ("crash", crash)]},
                             clear=True):
            res = smoke.run(["a", "b"])
            self.assertEqual([r["result"] for r in res], ["PASS", "SKIP", "FAIL", "FAIL"])
            self.assertIn("błąd testu: KeyError", res[3]["detail"])
            self.assertIn("1 ✅ · 2 ❌ · 1 ⏭️", smoke.report(res))
            with mock.patch("sys.stdout"):
                self.assertEqual(smoke.main(["a"]), 0)
                self.assertEqual(smoke.main(["b"]), 1)
                self.assertEqual(smoke.main(["nope"]), 2)

    def test_simple_check_body(self):
        with mock.patch.object(smoke, "http", return_value=(200, {}, b"Healthy")):
            self.assertEqual(smoke.simple("http://x/health", b"Healthy")(), "HTTP 200")
        with mock.patch.object(smoke, "http", return_value=(200, {}, b"Degraded")):
            with self.assertRaises(smoke.Fail):
                smoke.simple("http://x/health", b"Healthy")()
        with mock.patch.object(smoke, "http", return_value=(502, {}, b"")):
            with self.assertRaises(smoke.Fail):
                smoke.simple("http://x/health")()

    def test_known_objects_file_has_no_secrets(self):
        with open(os.path.join(smoke.HERE, "smoke.json"), encoding="utf-8") as f:
            data = json.load(f)
        self.assertEqual(set(data), {"immich", "paperless"})


if __name__ == "__main__":
    unittest.main()
