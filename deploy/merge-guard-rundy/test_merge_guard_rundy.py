#!/usr/bin/env python3
"""Tests of merge-guard-rundy (HOM-1011). Run: python3 deploy/merge-guard-rundy/test_merge_guard_rundy.py"""
import importlib.machinery
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.parse
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
loader = importlib.machinery.SourceFileLoader("merge_guard_rundy", os.path.join(HERE, "merge-guard-rundy.py"))
spec = importlib.util.spec_from_loader("merge_guard_rundy", loader)
mgr = importlib.util.module_from_spec(spec)
loader.exec_module(mgr)

sys.path.insert(0, os.path.join(HERE, "..", "..", "scripts", "agent"))
from merge_guard import engine, sources  # noqa: E402  the reader of the rounds file

SECRET = "JBSWY3DPEHPK3PXP"  # base32 of b"Hello!\xde\xad\xbe\xef"
KEY = mgr.decode_secret(SECRET)
NOW = 1_800_000_000.0


def code(now=NOW, shift=0):
    return mgr.hotp(KEY, int(now) // mgr.STEP + shift)


def body(pr=901, n=1, hom="HOM-1011", kod=None):
    return urllib.parse.urlencode({"pr": pr, "n": n, "hom": hom, "kod": kod or code()}).encode()


SHA = "ab" * 20


def bbody(pr=901, sha=SHA, hom="HOM-1251", kod=None):
    return urllib.parse.urlencode({"pr": pr, "sha": sha, "hom": hom, "kod": kod or code()}).encode()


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
        for data in (body(n=10), body(n=0), body(n="1.0"), body(pr=0), body(pr="9x"),
                     body(pr="1234567"), body(hom="HOM-x"), body(hom="hom-5"), body(kod="12345"),
                     b"pr=901&n=2&hom=HOM-1&kod=1&kod=2", b"pr=901&n=2", b"\xff", b"[]"):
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

    def dismiss(self, data, now=NOW):
        return mgr.dismiss_b(data, now, self.rounds, self.secret, self.state)

    def test_hom1251_a1_dismissal_appends_the_line_the_reader_sees(self):
        reply = self.dismiss(bbody())
        self.assertEqual(self.text().splitlines()[-1], "901 B %s HOM-1251 panel 2027-01-15T08:00Z" % SHA)
        self.assertEqual(reply["sha"], SHA)
        self.assertTrue(sources.b_dismissed(self.rounds, 901, SHA, owner=os.getuid()))
        self.assertFalse(sources.b_dismissed(self.rounds, 901, "cd" * 20, owner=os.getuid()))
        self.assertEqual(sources.extra_rounds(self.rounds, 901, owner=os.getuid()), 1)  # rounds kept

    def test_hom1251_a2_a_bad_replayed_or_malformed_request_writes_nothing(self):
        before = self.text()
        wrong = "000000" if code() != "000000" else "111111"
        for data, status in ((bbody(kod=wrong), 403), (bbody(sha="ab" * 19), 400),
                             (bbody(sha="AB" * 20), 400), (bbody(pr=0), 400), (bbody(hom="x"), 400),
                             (bbody() + b"&sha=" + SHA.encode(), 400)):
            with self.assertRaises(mgr.Refused) as e:
                self.dismiss(data)
            self.assertEqual(e.exception.code, status, data)
        self.assertEqual(self.text(), before)
        self.dismiss(bbody())
        with self.assertRaises(mgr.Refused) as e:  # the same code again: replay
            self.dismiss(bbody(sha="cd" * 20))
        self.assertEqual(e.exception.code, 403)
        self.assertNotIn("cd" * 20, self.text())

    def test_hom1251_a2_dismissal_shares_the_lockout(self):
        wrong = "000000" if code() != "000000" else "111111"
        for i in range(mgr.MAX_BAD):
            self.refused(body(kod=wrong), 403, now=NOW + i)
        with self.assertRaises(mgr.Refused) as e:
            self.dismiss(bbody(), now=NOW + 10)
        self.assertEqual(e.exception.code, 429)

    def test_unreadable_state_refuses(self):
        with open(self.state, "w") as f:
            f.write("{zepsute")
        self.refused(body(n=3), 503)


class Http(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        d = self.dir.name
        self.rounds = os.path.join(d, "rundy")
        with open(self.rounds, "w") as f:
            f.write("901 2 HOM-865\n")
        os.chmod(self.rounds, 0o644)
        secret = os.path.join(d, "totp")
        with open(secret, "w") as f:
            f.write(SECRET)
        os.chmod(secret, 0o600)
        self.old_owner, mgr.OWNER = mgr.OWNER, os.getuid()
        self.server = mgr.make_server("127.0.0.1", 0, self.rounds, secret, os.path.join(d, "stan.json"))
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.url = "http://127.0.0.1:%d" % self.server.server_address[1]

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        mgr.OWNER = self.old_owner
        self.dir.cleanup()

    def call(self, path, data=None, method=None):
        req = urllib.request.Request(self.url + path, data=data, method=method)
        try:
            with urllib.request.urlopen(req, timeout=5) as r:
                return r.status, r.headers, r.read().decode()
        except urllib.error.HTTPError as e:
            return e.code, e.headers, e.read().decode()

    def test_form_page_shows_the_grant_and_escapes(self):
        status, headers, text = self.call("/?pr=901&od=4&hom=HOM-77")
        self.assertEqual(status, 200)
        self.assertIn("Limit rund poprawek: 8 (bazowe 6, dodane wcześniej 2)", text)
        self.assertIn('<span class="plate">#901</span>', text)
        # od: grants below it are not offered, the smallest useful one is chosen
        self.assertIn('id="n4" value="4" checked>', text)
        self.assertNotIn('id="n3"', text)
        self.assertIn('title="limit 10: +2 rundy"', text)
        self.assertIn('value="HOM-77"', text)
        self.assertNotIn("<script", text)
        csp = headers["Content-Security-Policy"]
        for want in ("default-src 'none'", "form-action 'self'", "frame-ancestors 'none'"):
            self.assertIn(want, csp)
        self.assertNotIn("Access-Control-Allow-Origin", headers)
        # bad query values are dropped, never echoed
        text = self.call("/?pr=%3Cb%3E&hom=%22%3E%3Cscript%3E")[2]
        self.assertNotIn("<script>", text)
        self.assertNotIn("<b>", text)
        self.assertIn('name="pr" required', text)

    def test_form_page_preselects_the_panel_choice(self):
        text = self.call("/?pr=901&od=3&n=5")[2]
        self.assertIn('id="n5" value="5" checked>', text)
        self.assertEqual(text.count(" checked>"), 1)
        # a choice below the smallest useful grant falls back to it
        self.assertIn('id="n3" value="3" checked>', self.call("/?pr=901&od=3&n=1")[2])

    def test_panel_link_uses_a_checked_host(self):
        self.assertIn('href="http://192.168.51.15:8090/#pr=5"', mgr.panel_link("192.168.51.15:8091", 5))
        self.assertIn('href="http://192.168.51.15:8090/"', mgr.panel_link('"><script>:1'))
        self.assertIn('href="http://192.168.51.15:8090/"', mgr.panel_link(None))

    def test_rounds_word(self):
        self.assertEqual([mgr.rounds_word(n) for n in (1, 2, 4, 5, 9, 12, 22)],
                         ["rundę", "rundy", "rundy", "rund", "rund", "rund", "rundy"])

    def test_form_page_at_nine_offers_only_closing(self):
        with open(self.rounds, "a") as f:
            f.write("901 9 HOM-1\n")
        text = self.call("/?pr=901")[2]
        self.assertIn("Więcej rund się nie da: zamknij PR", text)
        self.assertNotIn("<form", text)

    def test_good_request_shows_the_line(self):
        import time as t
        status, _, text = self.call("/dodaj", body(n=3, kod=code(t.time())))
        self.assertEqual(status, 200, text)
        self.assertIn("Dodano 1 rundę", text)
        self.assertIn("Nowy limit: 9 (przydział 3, był 2).", text)
        with open(self.rounds) as f:
            self.assertRegex(f.read().splitlines()[-1], r"^901 3 HOM-1011 panel ")

    def test_hom1251_b_form_shows_the_sha_and_posts_to_odrzuc_b(self):
        status, headers, text = self.call("/b?pr=901&sha=%s&hom=HOM-77" % SHA)
        self.assertEqual(status, 200)
        self.assertIn('<form method="post" action="/odrzuc-b">', text)
        self.assertIn('<input type="hidden" name="sha" value="%s">' % SHA, text)
        self.assertIn("<code>%s</code>" % SHA, text)
        self.assertIn('value="HOM-77"', text)
        self.assertNotIn("<script", text)
        # without a full SHA of a PR there is nothing to dismiss: no form
        for query in ("/b?pr=901&sha=abc", "/b?sha=%s" % SHA, "/b?pr=901&sha=%3Cscript%3E"):
            text = self.call(query)[2]
            self.assertNotIn("<form", text)
            self.assertNotIn("<script>", text)

    def test_hom1251_good_dismissal_shows_the_line(self):
        import time as t
        status, _, text = self.call("/odrzuc-b", bbody(kod=code(t.time())))
        self.assertEqual(status, 200, text)
        self.assertIn("Uwagi recenzji B odrzucone", text)
        with open(self.rounds) as f:
            self.assertRegex(f.read().splitlines()[-1], r"^901 B %s HOM-1251 panel " % SHA)
        self.assertEqual(self.call("/odrzuc-b", bbody(kod="abcdef"))[0], 400)

    def test_refusals_and_paths(self):
        status, _, text = self.call("/dodaj", body(kod="abcdef"))
        self.assertEqual(status, 400)
        self.assertIn("kod TOTP to 6 cyfr", text)
        self.assertEqual(self.call("/zdrowie")[0], 200)
        self.assertEqual(self.call("/inne")[0], 404)
        self.assertEqual(self.call("/inne", b"x=1")[0], 404)
        self.assertEqual(self.call("/dodaj", b"x" * (mgr.MAX_BODY + 1))[0], 413)

    def test_a_slow_client_does_not_block(self):
        import socket
        self.assertEqual(mgr.Handler.timeout, mgr.TIMEOUT)
        old, mgr.Handler.timeout = mgr.Handler.timeout, 1
        try:
            slow = socket.create_connection(self.server.server_address)
            slow.sendall(b"POST /dodaj HTTP/1.1\r\nHost: x\r\nContent-Length: 500\r\n\r\n")
            self.assertEqual(self.call("/zdrowie")[0], 200)  # served after the slow one times out
            slow.close()
        finally:
            mgr.Handler.timeout = old

    def test_a_trickling_client_is_cut_at_the_deadline(self):
        """C2 of review 936bb384: a byte every 0.3 s never trips the per-read timeout; the
        connection deadline frees the one thread anyway."""
        import socket
        import time as t
        old = mgr.DEADLINE
        mgr.DEADLINE = 1
        stop = threading.Event()

        def trickle():
            s = socket.create_connection(self.server.server_address)
            s.sendall(b"POST /dodaj HTTP/1.1\r\nHost: x\r\nContent-Length: 500\r\n\r\n")
            try:
                while not stop.is_set():
                    s.sendall(b"a")
                    t.sleep(0.3)
            except OSError:
                pass
            finally:
                s.close()
        try:
            threading.Thread(target=trickle, daemon=True).start()
            t.sleep(0.2)
            started = t.monotonic()
            self.assertEqual(self.call("/zdrowie")[0], 200)
            self.assertLess(t.monotonic() - started, 4)
        finally:
            stop.set()
            mgr.DEADLINE = old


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

    def test_reader_regex_and_base_are_the_same(self):
        self.assertEqual(mgr.ROUNDS_LINE.pattern, sources.ROUNDS_LINE.pattern)
        self.assertEqual(mgr.B_LINE.pattern, sources.B_LINE.pattern)
        self.assertEqual((mgr.BASE_ROUNDS, mgr.MAX_N), (engine.MAX_ROUNDS, engine.MAX_EXTRA))


class Installer(unittest.TestCase):
    """HOM-1791: zainstaluj takes the whole set from one folder, the new one first, or changes nothing."""
    NEW, OLD = ".ai/platform/engine/merge-guard-rundy/kod", "deploy/merge-guard-rundy"
    FILES = ("merge-guard-rundy.py", "merge-guard-rundy.service", "merge-guard-rundy-sync.service",
             "merge-guard-rundy-sync.timer", "zainstaluj")
    STUBS = {
        "id": "echo 0",
        "cmp": "exit 1",  # every target differs
        "curl": 'while [ $# -gt 1 ]; do [ "$1" = -o ] && out=$2; shift; done\n'
                'f=$REMOTE/${1#https://raw.githubusercontent.com/pawellinkshell/homelab/main/}\n'
                '[ -f "$f" ] || exit 22\ncat "$f" > "$out"',
        "install": 'while [ $# -gt 2 ]; do shift; done\n'
                   'echo "install $2 $(cat "$1" 2>/dev/null)" >> "$CALLS"',
        **{n: f'echo "{n} $*" >> "$CALLS"' for n in ("chown", "chmod", "systemctl")},
    }

    def run_installer(self, *sets):
        """sets: (folder, files, content); returns (exit code, recorded changes)."""
        with tempfile.TemporaryDirectory() as d:
            stubs, remote, calls = (os.path.join(d, x) for x in ("bin", "remote", "calls"))
            os.mkdir(stubs)
            for name, text in self.STUBS.items():
                with open(os.path.join(stubs, name), "w", encoding="utf-8") as f:
                    f.write(f"#!/bin/sh\n{text}\n")
                os.chmod(f.name, 0o755)
            for folder, files, content in sets:
                os.makedirs(os.path.join(remote, folder))
                for name in files:
                    with open(os.path.join(remote, folder, name), "w", encoding="utf-8") as f:
                        f.write(content)
            open(calls, "w").close()
            env = dict(os.environ, PATH=stubs + os.pathsep + os.environ["PATH"], REMOTE=remote, CALLS=calls)
            r = subprocess.run(["sh", os.path.join(HERE, "zainstaluj"), "--kod"], env=env,
                               capture_output=True, text=True, timeout=60)
            with open(calls, encoding="utf-8") as f:
                return r.returncode, f.read()

    def assert_installed(self, result, content):
        code_, calls = result
        self.assertEqual(code_, 0)
        sources_ = [line.split(" ", 2)[2] for line in calls.splitlines()
                    if line.startswith("install /") and "merge-guard-rundy" in line and "# " in line]
        self.assertEqual(sources_, [content] * len(self.FILES), calls)

    def test_old_folder_only(self):
        self.assert_installed(self.run_installer((self.OLD, self.FILES, "# old")), "# old")

    def test_new_folder_only(self):
        self.assert_installed(self.run_installer((self.NEW, self.FILES, "# new")), "# new")

    def test_new_folder_wins(self):
        self.assert_installed(self.run_installer((self.OLD, self.FILES, "# old"),
                                                 (self.NEW, self.FILES, "# new")), "# new")

    def test_incomplete_new_folder_is_never_mixed_with_the_old(self):
        self.assert_installed(self.run_installer((self.NEW, self.FILES[:-1], "# new"),
                                                 (self.OLD, self.FILES, "# old")), "# old")

    def test_no_complete_set_changes_nothing(self):
        for sets in ((), ((self.NEW, self.FILES[:-1], "# new"), (self.OLD, self.FILES[1:], "# old")),
                     ((self.OLD, self.FILES, ""),)):
            with self.subTest(sets=sets):
                self.assertEqual(self.run_installer(*sets), (1, ""))


if __name__ == "__main__":
    unittest.main()
