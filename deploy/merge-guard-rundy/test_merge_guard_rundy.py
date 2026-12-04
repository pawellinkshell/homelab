#!/usr/bin/env python3
"""Tests of merge-guard-rundy (HOM-1011). Run: python3 deploy/merge-guard-rundy/test_merge_guard_rundy.py"""
import importlib.machinery
import importlib.util
import json
import os
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
loader = importlib.machinery.SourceFileLoader("merge_guard_rundy", os.path.join(HERE, "merge-guard-rundy.py"))
spec = importlib.util.spec_from_loader("merge_guard_rundy", loader)
mgr = importlib.util.module_from_spec(spec)
loader.exec_module(mgr)

sys.path.insert(0, os.path.join(HERE, "..", "..", "scripts", "agent"))
from merge_guard import sources  # noqa: E402  the reader of the rounds file

SECRET = "JBSWY3DPEHPK3PXP"  # base32 of b"Hello!\xde\xad\xbe\xef"
KEY = mgr.decode_secret(SECRET)
NOW = 1_800_000_000.0


def code(now=NOW, shift=0):
    return mgr.hotp(KEY, int(now) // mgr.STEP + shift)


def body(pr=901, n=1, hom="HOM-1011", kod=None):
    return json.dumps({"pr": pr, "n": n, "hom": hom, "kod": kod or code()}).encode()


class Totp(unittest.TestCase):
    def test_rfc4226_vectors(self):
        key = b"12345678901234567890"
        self.assertEqual([mgr.hotp(key, i) for i in range(3)], ["755224", "287082", "359152"])

    def test_rfc6238_sha1_vector(self):
        # RFC 6238 appendix B, T=59 s, 8 digits
        self.assertEqual(mgr.hotp(b"12345678901234567890", 59 // 30, digits=8), "94287082")

    def test_drift_and_replay(self):
        current = int(NOW) // mgr.STEP
        self.assertEqual(mgr.matching_step(KEY, code(shift=-1), NOW, 0), current - 1)
        self.assertIsNone(mgr.matching_step(KEY, code(shift=2), NOW, 0))
        self.assertIsNone(mgr.matching_step(KEY, code(), NOW, current))  # used step


class Grant(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        d = self.dir.name
        self.rounds, self.secret, self.state = (os.path.join(d, x) for x in ("rundy", "totp", "stan.json"))
        with open(self.rounds, "w") as f:
            f.write("901 1 HOM-865 stary wpis\n")
        os.chmod(self.rounds, 0o644)
        with open(self.secret, "w") as f:
            f.write(SECRET + "\n")
        os.chmod(self.secret, 0o600)
        self.old_owner, mgr.OWNER = mgr.OWNER, os.getuid()

    def tearDown(self):
        mgr.OWNER = self.old_owner
        self.dir.cleanup()

    def grant(self, data, now=NOW):
        return mgr.grant(data, now, self.rounds, self.secret, self.state)

    def text(self):
        with open(self.rounds) as f:
            return f.read()

    def refused(self, data, status, now=NOW):
        before = self.text()
        with self.assertRaises(mgr.Refused) as e:
            self.grant(data, now)
        self.assertEqual(e.exception.code, status)
        self.assertEqual(self.text(), before)  # A3: nothing written
        return e.exception

    def test_a2_appends_one_line_the_reader_sees(self):
        reply = self.grant(body(n=3))
        self.assertEqual(reply["przydzial"], 3)
        self.assertEqual(reply["poprzedni"], 1)
        self.assertEqual(self.text().splitlines()[-1], "901 3 HOM-1011 panel 2027-01-15T08:00Z")
        self.assertEqual(sources.extra_rounds(self.rounds, 901, owner=os.getuid()), 3)
        self.assertEqual(os.stat(self.rounds).st_mode & 0o777, 0o644)

    def test_a3_bad_code(self):
        self.refused(body(kod="000000" if code() != "000000" else "111111"), 403)

    def test_a3_replayed_code(self):
        self.grant(body(n=2))
        self.refused(body(n=3), 403)

    def test_a3_grant_not_above_current(self):
        self.refused(body(n=1), 409)

    def test_a3_bad_fields(self):
        for data in (body(n=10), body(n=0), body(n=True), body(pr=0), body(pr="901"),
                     body(hom="HOM-x"), body(hom="hom-5"), body(kod="12345"), b"[]", b"nie json"):
            self.refused(data, 400)

    def test_a3_rounds_file_writable_by_others(self):
        os.chmod(self.rounds, 0o666)
        with self.assertRaises(mgr.Refused) as e:
            self.grant(body(n=3))
        self.assertEqual(e.exception.code, 503)

    def test_a3_secret_readable_by_others(self):
        os.chmod(self.secret, 0o644)
        self.refused(body(n=3), 503)

    def test_a3_symlinked_rounds_file(self):
        link = self.rounds + ".link"
        os.symlink(self.rounds, link)
        with self.assertRaises(mgr.Refused):
            mgr.grant(body(n=3), NOW, link, self.secret, self.state)

    def test_a4_lockout_after_five_bad_codes(self):
        wrong = "000000" if code() != "000000" else "111111"
        for i in range(mgr.MAX_BAD):
            self.refused(body(kod=wrong), 403, now=NOW + i)
        e = self.refused(body(n=3), 429, now=NOW + 10)  # even a good code
        self.assertIn("za dużo", e.text)
        later = NOW + mgr.LOCKOUT + 60
        self.assertEqual(self.grant(body(n=3, kod=code(later)), later)["przydzial"], 3)

    def test_unreadable_state_refuses(self):
        with open(self.state, "w") as f:
            f.write("{zepsute")
        self.refused(body(n=3), 503)


class Http(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        d = self.dir.name
        self.rounds = os.path.join(d, "rundy")
        open(self.rounds, "w").close()
        os.chmod(self.rounds, 0o644)
        secret = os.path.join(d, "totp")
        with open(secret, "w") as f:
            f.write(SECRET)
        os.chmod(secret, 0o600)
        self.old_owner, mgr.OWNER = mgr.OWNER, os.getuid()
        self.server = mgr.make_server("127.0.0.1", 0, "http://panel:8090", self.rounds, secret,
                                      os.path.join(d, "stan.json"))
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.url = "http://127.0.0.1:%d" % self.server.server_address[1]

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        mgr.OWNER = self.old_owner
        self.dir.cleanup()

    def call(self, path, data=None, method=None):
        req = urllib.request.Request(self.url + path, data=data, method=method,
                                     headers={"Content-Type": "text/plain"})
        try:
            with urllib.request.urlopen(req, timeout=5) as r:
                return r.status, r.headers, json.loads(r.read() or b"{}")
        except urllib.error.HTTPError as e:
            return e.code, e.headers, json.loads(e.read() or b"{}")

    def test_good_request_and_cors(self):
        import time as t
        now = t.time()
        status, headers, data = self.call("/dodaj", body(n=2, kod=code(now)))
        self.assertEqual(status, 200, data)
        self.assertEqual(headers["Access-Control-Allow-Origin"], "http://panel:8090")
        with open(self.rounds) as f:
            self.assertRegex(f.read(), r"^901 2 HOM-1011 panel ")

    def test_bad_code_403_and_paths(self):
        status, _, data = self.call("/dodaj", body(kod="abcdef"))
        self.assertEqual((status, data["ok"]), (400, False))
        self.assertEqual(self.call("/zdrowie")[0], 200)
        self.assertEqual(self.call("/inne", b"{}")[0], 404)
        self.assertEqual(self.call("/dodaj", b"x" * (mgr.MAX_BODY + 1))[0], 413)
        self.assertEqual(self.call("/dodaj", method="OPTIONS")[0], 204)


class Setup(unittest.TestCase):
    def test_new_secret_0600_and_no_overwrite(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "totp")
            uri = mgr.new_secret(path)
            self.assertTrue(uri.startswith("otpauth://totp/"))
            self.assertEqual(os.stat(path).st_mode & 0o777, 0o600)
            with open(path) as f:
                self.assertEqual(len(mgr.decode_secret(f.read())), 20)
            with self.assertRaises(SystemExit):
                mgr.new_secret(path)

    def test_reader_regex_is_the_same(self):
        self.assertEqual(mgr.ROUNDS_LINE.pattern, sources.ROUNDS_LINE.pattern)


if __name__ == "__main__":
    unittest.main()
