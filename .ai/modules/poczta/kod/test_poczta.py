#!/usr/bin/env python3
"""Unit tests for poczta.py (HOM-123). Run: python3 .ai/modules/poczta/kod/test_poczta.py"""
import datetime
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
           "POCZTA_CO_ILE": "300", "POCZTA_PUB": os.path.join(tmp, "pub")}
    for d in ("sekrety", "stan", "poczta", "pub"):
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


NOW = 1_800_000_000


class SummaryTest(Base):
    """The published summary.json (HOM-1995)."""

    def accounts(self, **changed):
        ok = {"wynik": "ok", "ostatni_sukces": NOW - 60, "wiadomosci": 17117, "bledy_z_rzedu": 0}
        return {**{k: dict(ok, konto=k) for k in self.p.ACCOUNTS}, **changed}

    def summary(self, triage=None, **changed):
        return self.p.summary(self.accounts(**changed), triage, NOW)

    def test_only_allowed_fields_pass(self):
        """A1: addresses, senders, subjects and unknown keys of the state files never get out."""
        leak = "jan@example.com"
        triage = {"ts": NOW, "co_ile": 600, "blad": leak, "temat": leak, "dzis": {"szum": 26, leak: 3, "wazne": leak},
                  "raport": {"blad": leak, "nadawca": leak}}
        got = self.summary(triage, wp={"wynik": "blad", "blad": leak, "konto": leak, "login": leak,
                                       "ostatni_sukces": NOW - 600, "wiadomosci": leak},
                           gmail={"wynik": "ok", "ostatni_sukces": NOW, "wiadomosci": leak, "temat": leak})
        self.assertEqual(set(got), {"schema", "pairs", "generated_at", "error"})
        self.assertNotIn("example", json.dumps(got))
        self.assertEqual([name for name, _ in got["pairs"]],
                         ["WP", "Gmail", "Gmail 2", "Gmail 3", "Outlook", "Hotmail", "Odsiew",
                          "Dziś, ważniejsze", "Dziś, pozostałe", "Raport"])
        rows = dict(got["pairs"])
        self.assertEqual((rows["Odsiew"], rows["Dziś, ważniejsze"], rows["Dziś, pozostałe"], rows["Raport"]),
                         ("❌ błąd oceny", "brak", "26 szum", "⚠️ błąd wysyłki"))

    def test_one_failed_account_keeps_the_others(self):
        """A2; the failure also stays visible while the next try of that account runs."""
        for state in ({"wynik": "blad", "bledy_z_rzedu": 1}, {"wynik": "w-toku", "bledy_z_rzedu": 1},
                      {"wynik": "brak-sekretu"}):
            got = self.summary(outlook={**state, "ostatni_sukces": NOW - 7200, "wiadomosci": 5})
            rows = dict(got["pairs"])
            self.assertEqual(got["error"], "błąd synchronizacji: Outlook")
            self.assertTrue(rows["Outlook"].startswith("błąd, ostatnio OK "), rows)
            for name in ("WP", "Gmail", "Hotmail"):
                self.assertRegex(rows[name], r"^OK \d\d\.\d\d \d\d:\d\d · 17 117 wiad\.$")

    def test_date_is_the_oldest_success(self):
        got = self.summary(hotmail={"wynik": "ok", "ostatni_sukces": NOW - 9000, "wiadomosci": 1},
                           gmail2={"wynik": "nieuzywane", "ostatni_sukces": 5},
                           gmail3={"wynik": "brak-sekretu"})
        date = datetime.datetime.fromisoformat(got["generated_at"])
        self.assertEqual((date.timestamp(), date.utcoffset()), (NOW - 9000, datetime.timedelta(0)))
        self.assertNotIn("error", got)
        self.assertEqual(dict(got["pairs"])["Gmail 2"], "nieużywane")
        self.assertEqual(dict(got["pairs"])["Gmail 3"], "czeka na konfigurację")
        self.assertNotIn("generated_at", self.summary(wp=None))      # a missing state is never fresh
        self.assertNotIn("generated_at", self.p.summary({}, None, NOW))

    def test_texts_fit_the_contract(self):
        labels = [key for key, _ in self.p.TRIAGE_FIRST + self.p.TRIAGE_REST]
        bad = {k: {"wynik": "blad"} for k in self.p.ACCOUNTS}
        got = self.p.summary(bad, {"ts": 1, "dzis": dict.fromkeys(labels, 10 ** 9)}, NOW)
        self.assertLessEqual(len(got["pairs"]), 12)
        self.assertLessEqual(max(len(text) for pair in got["pairs"] + [[got["error"]]] for text in pair), 120)
        self.assertIn("nie działa", dict(got["pairs"])["Odsiew"])

    def test_publish_replaces_the_file_and_never_raises(self):
        for name, state in self.accounts().items():
            self.p.zapisz_json(os.path.join(self.tmp, "stan", f"{name}.json"), state)
        self.p.publish(lambda: NOW)
        self.assertEqual(os.listdir(self.p.PUB_DIR), ["summary.json"])
        with open(os.path.join(self.p.PUB_DIR, "summary.json"), encoding="utf-8") as f:
            self.assertEqual(json.load(f), json.loads(json.dumps(self.summary())))
        for broken in ({"zapisz_json": mock.Mock(side_effect=OSError("full"))},
                       {"summary": mock.Mock(side_effect=TypeError("bad state"))}):
            with mock.patch.multiple(self.p, **broken):
                self.p.publish(lambda: NOW)

    def test_only_the_sync_container_mounts_its_own_folder(self):
        with open(os.path.join(HERE, "docker-compose.yml"), encoding="utf-8") as f:
            compose = f.read()
        self.assertEqual(compose.count("source: /opt/pub/poczta\n"), 1)
        self.assertEqual(compose.count("source: /opt/pub"), 1)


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
