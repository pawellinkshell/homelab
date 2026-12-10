#!/usr/bin/env python3
"""Unit tests for poczta.py (HOM-123). Run: python3 .ai/modules/poczta/kod/test_poczta.py"""
import importlib.util
import json
import os
import stat
import subprocess
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))


def load(tmp):
    env = {"POCZTA_SEKRETY": os.path.join(tmp, "sekrety"), "POCZTA_STAN": os.path.join(tmp, "stan"),
           "POCZTA_DANE": os.path.join(tmp, "poczta"), "POCZTA_MS_CLIENT_ID": "cid-123",
           "POCZTA_CO_ILE": "300"}
    for d in ("sekrety", "stan", "poczta"):
        os.makedirs(os.path.join(tmp, d), exist_ok=True)
    with mock.patch.dict(os.environ, env):
        spec = importlib.util.spec_from_file_location("poczta", os.path.join(HERE, "poczta.py"))
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
    return mod


class Base(unittest.TestCase):
    def setUp(self):
        self.tmpdir = tempfile.TemporaryDirectory()
        self.tmp = self.tmpdir.name
        self.p = load(self.tmp)
        env = mock.patch.dict(os.environ, {"POCZTA_MS_CLIENT_ID": "cid-123"})
        env.start()
        self.addCleanup(env.stop)

    def tearDown(self):
        self.tmpdir.cleanup()

    def sekret(self, name, data):
        path = os.path.join(self.tmp, "sekrety", name)
        with open(path, "w") as f:
            f.write(json.dumps(data) if isinstance(data, dict) else data)
        return path

    def stan(self, konto):
        with open(os.path.join(self.tmp, "stan", f"{konto}.json")) as f:
            return json.load(f)


class TokenTest(Base):
    def test_cached_token_is_reused(self):
        self.sekret("outlook.oauth.json", {"refresh_token": "R", "access_token": "A", "wygasa": 10_000})
        with mock.patch.object(self.p, "_post") as post:
            self.assertEqual(self.p.token("outlook", now=1000), "A")
        post.assert_not_called()

    def test_refresh_stores_rotated_token_with_mode_600(self):
        path = self.sekret("outlook.oauth.json", {"refresh_token": "R1", "access_token": "A", "wygasa": 1100})
        odp = {"access_token": "A2", "expires_in": 3600, "refresh_token": "R2"}
        with mock.patch.object(self.p, "_post", return_value=odp) as post:
            self.assertEqual(self.p.token("outlook", now=1000), "A2")
        sent = post.call_args[0][1]
        self.assertEqual(sent["grant_type"], "refresh_token")
        self.assertEqual(sent["refresh_token"], "R1")
        self.assertEqual(sent["client_id"], "cid-123")
        self.assertIn("IMAP.AccessAsUser.All", sent["scope"])
        with open(path) as f:
            dane = json.load(f)
        self.assertEqual((dane["refresh_token"], dane["access_token"], dane["wygasa"]), ("R2", "A2", 4600))
        self.assertEqual(stat.S_IMODE(os.stat(path).st_mode), 0o600)

    def test_invalid_grant_asks_for_login_without_leaking_token(self):
        self.sekret("hotmail.oauth.json", {"refresh_token": "SECRET-R"})
        odp = {"error": "invalid_grant", "error_description": "AADSTS70000: expired\nTrace ID: x"}
        with mock.patch.object(self.p, "_post", return_value=odp):
            with self.assertRaises(self.p.BladTokenu) as cm:
                self.p.token("hotmail", now=1000)
        msg = str(cm.exception)
        self.assertIn("login hotmail", msg)
        self.assertNotIn("SECRET-R", msg)
        self.assertNotIn("Trace ID", msg)

    def test_missing_token_file(self):
        with self.assertRaises(self.p.BladTokenu):
            self.p.token("outlook")

    def test_missing_client_id(self):
        self.sekret("outlook.oauth.json", {"refresh_token": "R"})
        with mock.patch.dict(os.environ, {"POCZTA_MS_CLIENT_ID": ""}):
            with self.assertRaises(self.p.BladTokenu):
                self.p.token("outlook", now=1000)


class LoginTest(Base):
    def test_device_code_flow_waits_then_saves(self):
        odp = [{"device_code": "D", "user_code": "ABC", "verification_uri": "https://microsoft.com/devicelogin",
                "interval": 1, "expires_in": 900},
               {"error": "authorization_pending"},
               {"error": "slow_down"},
               {"access_token": "A", "refresh_token": "R", "expires_in": 3600}]
        out = []
        with mock.patch.object(self.p, "_post", side_effect=odp):
            self.assertEqual(self.p.login("outlook", wypisz=out.append, czekaj=lambda s: None), 0)
        self.assertIn("ABC", out[0])
        path = os.path.join(self.tmp, "sekrety", "outlook.oauth.json")
        self.assertEqual(json.load(open(path))["refresh_token"], "R")
        self.assertEqual(stat.S_IMODE(os.stat(path).st_mode), 0o600)
        self.assertFalse(any("R" == line or "\"R\"" in line for line in out))

    def test_login_refused_for_password_account(self):
        with self.assertRaises(self.p.BladTokenu):
            self.p.login("gmail")

    def test_declined_consent_raises(self):
        odp = [{"device_code": "D", "user_code": "ABC", "verification_uri": "u", "interval": 1},
               {"error": "authorization_declined"}]
        with mock.patch.object(self.p, "_post", side_effect=odp):
            with self.assertRaises(self.p.BladTokenu):
                self.p.login("hotmail", wypisz=lambda s: None, czekaj=lambda s: None)


class SyncTest(Base):
    def run_ok(self, *a, **kw):
        return subprocess.CompletedProcess(a[0], 0, "", "")

    def test_extra_account_without_address_is_unused(self):
        with mock.patch.dict(os.environ, {"POCZTA_GMAIL2_LOGIN": ""}):
            self.assertFalse(self.p.synchronizuj("gmail2", now=lambda: 100.0))
        s = self.stan("gmail2")
        self.assertEqual(s["wynik"], "nieuzywane")
        self.assertNotIn("blad", s)
        self.sekret("gmail2.haslo", "x")
        with mock.patch.dict(os.environ, {"POCZTA_GMAIL2_LOGIN": "e@gmail.com"}):
            self.assertTrue(self.p.synchronizuj("gmail2", now=lambda: 100.0, run=self.run_ok))
        self.assertEqual(self.stan("gmail2")["wynik"], "ok")

    def test_missing_secret_is_reported(self):
        self.assertFalse(self.p.synchronizuj("wp", now=lambda: 100.0))
        s = self.stan("wp")
        self.assertEqual(s["wynik"], "brak-sekretu")
        self.assertIn("wp.haslo", s["blad"])

    def test_success_counts_messages_and_clears_error(self):
        self.sekret("gmail.haslo", "x")
        for d in ("[Gmail]/All Mail/cur", "[Gmail]/All Mail/new", "[Gmail]/All Mail/tmp"):
            os.makedirs(os.path.join(self.tmp, "poczta", "gmail", d))
        for name in ("cur/1", "cur/2", "new/3", "tmp/4"):
            open(os.path.join(self.tmp, "poczta", "gmail", "[Gmail]/All Mail", name), "w").close()
        with open(os.path.join(self.tmp, "stan", "gmail.json"), "w") as f:
            json.dump({"konto": "gmail", "wynik": "blad", "blad": "old", "bledy_z_rzedu": 3}, f)
        calls = []

        def run(cmd, **kw):
            calls.append(cmd)
            return self.run_ok(cmd)
        t = iter([100.0, 160.0])
        self.assertTrue(self.p.synchronizuj("gmail", now=lambda: next(t), run=run))
        self.assertEqual(calls[0][-1], "gmail")
        self.assertIn("-q", calls[0])
        s = self.stan("gmail")
        self.assertEqual((s["wynik"], s["wiadomosci"], s["ostatni_sukces"], s["czas_s"], s["bledy_z_rzedu"]),
                         ("ok", 3, 160.0, 60, 0))
        self.assertNotIn("blad", s)

    def test_failure_keeps_last_success_and_counts_errors(self):
        self.sekret("wp.haslo", "x")
        with open(os.path.join(self.tmp, "stan", "wp.json"), "w") as f:
            json.dump({"konto": "wp", "wynik": "ok", "ostatni_sukces": 50.0, "bledy_z_rzedu": 0}, f)

        def run(cmd, **kw):
            return subprocess.CompletedProcess(cmd, 1, "", "IMAP command 'LOGIN' returned an error: NO\n"
                                                           "Error: authentication failed\n")
        self.assertFalse(self.p.synchronizuj("wp", now=lambda: 100.0, run=run))
        s = self.stan("wp")
        self.assertEqual((s["wynik"], s["ostatni_sukces"], s["bledy_z_rzedu"]), ("blad", 50.0, 1))
        self.assertIn("authentication failed", s["blad"])

    def test_timeout(self):
        self.sekret("wp.haslo", "x")

        def run(cmd, **kw):
            raise subprocess.TimeoutExpired(cmd, 1)
        self.assertFalse(self.p.synchronizuj("wp", now=lambda: 100.0, run=run))
        self.assertIn("limit czasu", self.stan("wp")["blad"])

    def test_backoff(self):
        self.assertEqual(self.p.przerwa(0), 300)
        self.assertEqual(self.p.przerwa(1), 600)
        self.assertEqual(self.p.przerwa(3), 2400)
        self.assertEqual(self.p.przerwa(50), 6 * 3600)


class ConfigTest(unittest.TestCase):
    """mbsyncrc: every channel pulls only; no work mailboxes."""

    def test_channels_are_read_only(self):
        with open(os.path.join(HERE, "mbsyncrc")) as f:
            text = f.read()
        channels = [b for b in text.split("\nChannel ")[1:]]
        self.assertEqual(sorted(b.split("\n", 1)[0] for b in channels),
                         ["gmail", "gmail2", "gmail3", "hotmail", "outlook", "wp"])
        for b in channels:
            lines = [l.strip() for l in b.split("\n\n")[0].splitlines()]
            self.assertIn("Sync PullNew PullFlags", lines)
            self.assertIn("Create Near", lines)
            self.assertIn("Remove None", lines)
            self.assertIn("Expunge None", lines)
            self.assertFalse(any("Push" in l or l.startswith("Create Far") or l.startswith("Create Both")
                                 for l in lines))
        for word in ("capgemini", "allianz"):
            self.assertNotIn(word, text.lower())


class WebmailConfigTest(unittest.TestCase):
    """HOM-136: Dovecot must never write into the mbsync Maildir."""

    def read(self, name):
        with open(os.path.join(HERE, name)) as f:
            return f.read()

    def service(self, compose, name):
        block = compose.split("\n  %s:\n" % name, 1)[1]
        return block.split("\n\n", 1)[0]

    def test_dovecot_mounts_maildir_read_only_and_indexes_elsewhere(self):
        dovecot = self.service(self.read("docker-compose.yml"), "dovecot")
        self.assertIn("- /mnt/crucial/poczta:/poczta:ro\n", dovecot)
        self.assertIn("- /mnt/crucial/poczta-indeks:/indeks\n", dovecot)
        self.assertIn("read_only: true", dovecot)

    def test_every_account_namespace_keeps_indexes_out_of_maildir(self):
        conf = self.read("dovecot.conf")
        ns = {b.split(" {", 1)[0]: b.split("\n}", 1)[0] for b in conf.split("\nnamespace ")[1:]}
        self.assertEqual(sorted(ns), ["gmail", "gmail2", "gmail3", "hotmail", "inbox", "outlook", "wp"])
        for name in ("gmail", "gmail2", "gmail3", "hotmail", "outlook", "wp"):
            block = ns[name]
            self.assertIn("mail_path = /poczta/%s\n" % name, block)
            self.assertIn("mailbox_list_layout = fs", block)  # mbsync SubFolders Verbatim
            self.assertIn("mail_index_path = ~/konta/%s/indeks" % name, block)
            self.assertIn("mail_control_path = ~/konta/%s/kontrola" % name, block)
        self.assertIn("mail_home = /indeks/", conf)

    def test_mbsync_and_odsiew_are_not_on_the_webmail_network(self):
        compose = self.read("docker-compose.yml")
        for name in ("poczta", "odsiew"):
            self.assertNotIn("networks:", self.service(compose, name))
        self.assertNotIn("ports:", self.service(compose, "dovecot"))


if __name__ == "__main__":
    unittest.main()
