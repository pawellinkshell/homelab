#!/usr/bin/env python3
"""Tests of tokeny-claude (HOM-1964). No vault, SSH or Claude: a fake host in memory.
Run: python3 .ai/platform/services/vaultwarden/kod/test_tokeny_claude.py"""
import contextlib
import importlib.machinery
import importlib.util
import io
import json
import os
import subprocess
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(HERE, "tokeny-claude")
OLD, NEW = "sk-ant-oat01-" + "o" * 40, "sk-ant-oat01-" + "n" * 40
NOW = 1_800_000_000


def load():
    loader = importlib.machinery.SourceFileLoader("tokeny_claude", SCRIPT)
    mod = importlib.util.module_from_spec(importlib.util.spec_from_loader("tokeny_claude", loader))
    loader.exec_module(mod)
    return mod


class FakeHost:
    """CT 101: two token files per service, a set of working tokens, a log of effects."""

    def __init__(self, tc):
        self.tc = tc
        self.files = {s.name: {"claude": OLD, "claude.max": OLD} for s in tc.SERVICES}
        self.good, self.limited, self.fail_restart = {OLD, NEW}, set(), False
        self.log = []

    def in_place(self, svc, value):
        return all(v == value for v in self.files[svc.name].values())

    def write(self, svc, value):
        self.log.append(("write", svc.name))
        self.files[svc.name] = {"claude": value, "claude.max": value}

    def restart(self, svc):
        if self.fail_restart:
            raise self.tc.Problem("restart nieudany")
        self.log.append(("restart", svc.name))

    def ask(self, svc, value=None):
        token = value or self.files[svc.name]["claude"]
        self.log.append(("ask", svc.name))
        if token in self.limited:
            return "limit", "You've hit your limit"
        return ("ok", "") if token in self.good else ("bad", "401 " + token)


class Services(unittest.TestCase):
    def test_from_the_offers(self):
        # HOM-2144: the same rows as before; the names are keys in the live state file.
        self.assertEqual([tuple(s) for s in load().SERVICES], [
            ("Paperless", "Token Claude — Paperless", "/opt/paperless", "terminy", "sekrety/terminy"),
            ("odsiew", "Token Claude — odsiew", "/opt/poczta", "odsiew", "sekrety/odsiew"),
            ("pytania", "Token Claude — pytania", "/opt/pytania", "claude", "sekrety")])

    def test_other_offers_are_refused(self):
        good = {"unit": "modules/x", "offer": "a", "ct": "101", "path": "/opt/x/sekrety", "format": "Token Claude — x"}
        load().services([good])
        for bad in ({"ct": "109"}, {"path": "/mnt/x/sekrety"}, {"path": "/opt/x"}, {"path": "/opt/x/../y"}, {"format": "x"}):
            with self.assertRaises(ValueError, msg=str(bad)):
                load().services([{**good, **bad}])


class Base(unittest.TestCase):
    def setUp(self):
        self.tc = load()
        self.host = FakeHost(self.tc)
        self.vault = {s.item: OLD for s in self.tc.SERVICES}
        self.state = {"tested": {s.name: self.tc.day(NOW) for s in self.tc.SERVICES}}
        self.svc = self.tc.SERVICES[0]

    def run_once(self, now=NOW):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            code = self.tc.cycle(self.vault, self.host, self.state, now)
        self.assertNotIn(OLD, out.getvalue())
        self.assertNotIn(NEW, out.getvalue())
        self.assertNotIn(NEW, json.dumps(self.state))
        self.out = out.getvalue()
        return code


class Sync(Base):
    def test_changed_token_is_installed_and_service_restarted(self):  # A1
        self.vault[self.svc.item] = NEW
        self.assertEqual(self.run_once(), 0)
        self.assertEqual(self.host.files[self.svc.name], {"claude": NEW, "claude.max": NEW})
        n = self.svc.name
        self.assertEqual(self.host.log, [("ask", n), ("write", n), ("restart", n), ("ask", n)])

    def test_unchanged_token_has_no_effect(self):  # A1
        self.assertEqual(self.run_once(), 0)
        self.assertEqual(self.host.log, [])

    def test_stale_max_copy_counts_as_changed(self):  # A1: the dead copies of 21.12
        self.host.files[self.svc.name]["claude.max"] = NEW
        self.assertEqual(self.run_once(), 0)
        self.assertTrue(self.host.in_place(self.svc, OLD))

    def test_failed_restart_is_retried_next_run(self):
        self.vault[self.svc.item], self.host.fail_restart = NEW, True
        self.assertEqual(self.run_once(), 1)
        self.host.fail_restart = False
        self.assertEqual(self.run_once(NOW + 1800), 0)
        self.assertIn(("restart", self.svc.name), self.host.log)

    def test_bad_new_token_leaves_files_and_alerts(self):  # A2
        self.vault[self.svc.item], self.host.good = NEW, {OLD}
        self.assertEqual(self.run_once(), 1)
        self.assertTrue(self.host.in_place(self.svc, OLD))
        self.assertEqual(self.run_once(NOW + 1800), 0)          # same problem: no second notice
        self.assertEqual(self.run_once(NOW + 25 * 3600), 1)     # still there a day later
        self.host.good.add(NEW)
        self.assertEqual(self.run_once(NOW + 26 * 3600), 0)
        self.assertTrue(self.host.in_place(self.svc, NEW))

    def test_another_bad_token_alerts_again(self):  # A2
        self.host.good = {OLD}
        self.vault[self.svc.item] = NEW
        self.assertEqual(self.run_once(), 1)
        self.vault[self.svc.item] = NEW + "x"
        self.assertEqual(self.run_once(NOW + 1800), 1)

    def test_missing_empty_or_malformed_item_leaves_files_and_alerts(self):  # A2
        for value in (None, "", "to nie token", NEW + "\nx"):
            with self.subTest(value=value):
                self.setUp()
                self.vault[self.svc.item] = value
                self.assertEqual(self.run_once(), 1)
                self.assertEqual(self.host.log, [])

    def test_unreachable_vault_alerts_and_still_tests(self):  # A2, A3
        self.vault, self.state = None, {}
        self.assertEqual(self.run_once(), 1)
        self.assertEqual(len(self.host.log), len(self.tc.SERVICES))


class Daily(Base):
    def test_each_token_is_tested_once_a_day(self):  # A3
        self.state = {}
        self.assertEqual(self.run_once(), 0)
        self.assertEqual(self.host.log, [("ask", s.name) for s in self.tc.SERVICES])
        self.assertEqual(self.run_once(NOW + 60), 0)
        self.assertEqual(len(self.host.log), len(self.tc.SERVICES))
        self.run_once(NOW + 86400)
        self.assertEqual(len(self.host.log), 2 * len(self.tc.SERVICES))

    def test_dead_token_alerts(self):  # A3
        self.state, self.host.good = {}, set()
        self.assertEqual(self.run_once(), 1)
        for s in self.tc.SERVICES:
            self.assertIn(s.item, self.out)

    def test_usage_limit_is_not_a_dead_token_and_is_retried(self):  # A3
        self.state, self.host.limited = {}, {OLD}
        self.assertEqual(self.run_once(), 0)
        self.host.limited = set()
        self.run_once(NOW + 60)
        self.assertEqual(len(self.host.log), 2 * len(self.tc.SERVICES))

    def test_one_broken_service_does_not_stop_the_others(self):
        self.state = {}
        ask = self.host.ask

        def broken(svc, value=None):
            if svc is self.svc:
                raise subprocess.TimeoutExpired("ssh " + OLD, 1)
            return ask(svc, value)
        self.host.ask = broken
        self.assertEqual(self.run_once(), 1)
        self.assertEqual(len(self.host.log), len(self.tc.SERVICES) - 1)


class Tries(Base):
    """At most MAX_TRIES tries of one value a day; a new value or the next day starts again."""

    def count(self, what):
        return self.host.log.count((what, self.svc.name))

    def test_rejected_token_below_at_and_above_the_limit(self):
        self.vault[self.svc.item], self.host.good = NEW, {OLD}
        for run, asks in enumerate((1, 2, 3, 3, 3)):
            self.run_once(NOW + run * 60)
            self.assertEqual(self.count("ask"), asks)
        self.assertIn("wyczerpane", self.out)

    def test_last_try_can_still_succeed(self):
        self.vault[self.svc.item], self.host.good = NEW, {OLD}
        for run in range(self.tc.MAX_TRIES - 1):
            self.run_once(NOW + run)
        self.host.good.add(NEW)
        self.assertEqual(self.run_once(NOW + 60), 0)
        self.assertTrue(self.host.in_place(self.svc, NEW))

    def test_pending_service_is_not_restarted_without_limit(self):
        self.vault[self.svc.item], self.host.fail_restart = NEW, True
        for run in range(6):
            self.run_once(NOW + run * 60)
        self.assertEqual(self.count("write"), self.tc.MAX_TRIES)

    def test_new_value_and_next_day_start_again(self):
        self.vault[self.svc.item], self.host.good = NEW, {OLD}
        for run in range(5):
            self.run_once(NOW + run * 60)
        self.vault[self.svc.item] = NEW + "x"
        self.run_once(NOW + 360)
        self.assertEqual(self.count("ask"), self.tc.MAX_TRIES + 1)
        self.state["tested"] = {s.name: self.tc.day(NOW + 86400) for s in self.tc.SERVICES}
        self.run_once(NOW + 86400)
        self.assertEqual(self.count("ask"), self.tc.MAX_TRIES + 2)

    def test_dead_installed_token_is_tried_at_most_the_limit(self):
        self.state, self.host.good = {}, set()
        codes = [self.run_once(NOW + run * 60) for run in range(6)]
        self.assertEqual(self.count("ask"), self.tc.MAX_TRIES)
        self.assertEqual(codes, [1, 0, 0, 0, 0, 0])

    def test_usage_limit_all_day_never_alerts(self):
        self.state, self.host.limited = {}, {OLD}
        self.assertEqual([self.run_once(NOW + run * 60) for run in range(6)], [0] * 6)
        self.assertEqual(self.count("ask"), self.tc.MAX_TRIES)


class RealHost(Base):
    """The commands the real host class sends: the value only on stdin."""

    def call(self, result, method, *args):
        with mock.patch.object(self.tc.subprocess, "run", return_value=result) as run, \
                mock.patch.object(self.tc.time, "sleep"):
            value = getattr(self.tc.Host("docker"), method)(self.svc, *args)
        for c in run.call_args_list:
            self.assertNotIn(NEW, " ".join(c.args[0]))
        return value, run

    def done(self, out="", code=0, err=""):
        return subprocess.CompletedProcess([], code, out, err)

    def test_ask_sends_the_token_on_stdin_only(self):
        (status, _), run = self.call(self.done('{"is_error": false, "result": "OK"}'), "ask", NEW)
        self.assertEqual(status, "ok")
        self.assertEqual(run.call_args.kwargs["input"], NEW + "\n")

    def test_ask_classifies_and_redacts_errors(self):
        for text, want in (("You've hit your limit", "limit"), ("401 bad " + NEW, "bad")):
            (status, detail), _ = self.call(
                self.done(json.dumps({"is_error": True, "result": text}), 1), "ask", NEW)
            self.assertEqual(status, want)
            self.assertNotIn(NEW, detail)
        (status, detail), _ = self.call(self.done("", 255, "ssh: " + NEW), "ask", NEW)
        self.assertEqual(status, "bad")
        self.assertNotIn(NEW, detail)

    def test_in_place_needs_both_files_mode_and_owner(self):
        h = self.tc.digest(NEW)
        good = [[h, "600", 1000], [h, "600", 1000]]
        self.assertTrue(self.call(self.done(json.dumps(good)), "in_place", NEW)[0])
        for bad in ([[h, "600", 1000], [h, "644", 1000]], [[h, "600", 1000], [h, "600", 0]],
                    [[h, "600", 1000], None], [[h, "600", 1000], [self.tc.digest(OLD), "600", 1000]]):
            self.assertFalse(self.call(self.done(json.dumps(bad)), "in_place", NEW)[0])

    def test_remote_state_script_reads_files(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "claude")
            with open(p, "w") as f:
                f.write(NEW + "\n")
            os.chmod(p, 0o600)
            r = subprocess.run(["python3", "-c", self.tc.FILE_STATE, p, p + ".max"], capture_output=True, text=True)
        self.assertEqual(json.loads(r.stdout), [[self.tc.digest(NEW), "600", os.getuid()], None])

    def test_container_script_passes_the_token_in_the_environment(self):
        with tempfile.TemporaryDirectory() as d:
            fake = os.path.join(d, "claude")
            with open(fake, "w") as f:
                f.write('#!/bin/sh\n[ "$CLAUDE_CODE_OAUTH_TOKEN" = "%s" ] && [ -z "$ANTHROPIC_API_KEY" ] && echo OK\n' % NEW)
            os.chmod(fake, 0o755)
            r = subprocess.run(["sh", "-c", self.tc.ASK, "sh", "stdin"], input=NEW + "\n", capture_output=True,
                               text=True, env={"PATH": d + ":" + os.environ["PATH"], "ANTHROPIC_API_KEY": "x"})
        self.assertEqual(r.stdout.strip(), "OK", r.stderr)


if __name__ == "__main__":
    unittest.main()
