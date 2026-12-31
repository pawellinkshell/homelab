#!/usr/bin/env python3
"""Tests for .ai/platform/services/smoke/kod/smoke.py (HOM-174). Run: python3 .ai/platform/services/smoke/kod/test_smoke.py"""
import ast
import base64
import json
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
import urllib.error
import urllib.parse
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import smoke  # noqa: E402
import stosy  # noqa: E402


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


class FakeUdp:
    """UDP socket stand-in: each recv() takes the next step, None = timeout, else the A records."""

    def __init__(self, steps):
        self.steps, self.sent, self.timeouts = list(steps), [], []

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def settimeout(self, t):
        self.timeouts.append(t)

    def sendto(self, q, addr):
        self.sent.append(q)

    def recv(self, n):
        step = self.steps.pop(0)
        if step is None:
            raise TimeoutError
        return dns_answer(struct.unpack(">H", self.sent[-1][:2])[0], step)


class DnsResend(unittest.TestCase):
    """HOM-1069: AdGuard silently drops queries above ~20/s per client, so one lost packet must not fail."""

    def query(self, steps):
        fake = FakeUdp(steps)
        with mock.patch.object(smoke.socket, "socket", return_value=fake):
            try:
                return smoke.dns_query(smoke.ADGUARD, "immich.home"), fake
            except smoke.Fail as e:
                return e, fake

    def test_a1_answer_to_resent_query_passes(self):
        got, fake = self.query([None, ["192.168.51.12"]])
        self.assertEqual(got, ["192.168.51.12"])
        self.assertEqual(len(fake.sent), 2)
        self.assertEqual(fake.sent[0], fake.sent[1])  # same qid: a late first answer still matches

    def test_a2_two_lost_queries_fail_within_5_s(self):
        got, fake = self.query([None, None])
        self.assertIsInstance(got, smoke.Fail)
        self.assertEqual(len(fake.sent), 2)
        self.assertLessEqual(sum(fake.timeouts), 5)


class Tokens(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        p = mock.patch.object(smoke, "TOKEN_DIR", self.tmp.name)
        p.start()
        self.addCleanup(p.stop)

    def test_missing_or_empty_token_skips(self):
        with self.assertRaises(smoke.Skip):
            smoke.token("bramka")
        open(os.path.join(self.tmp.name, "bramka-token"), "w").close()
        with self.assertRaises(smoke.Skip):
            smoke.token("bramka")

    def test_paperless_search_counts_through_the_gate(self):
        self.gate_token()
        seen = {}

        def fake(url, headers=None, show=None):
            seen["url"], seen["auth"], seen["show"] = url, headers["Authorization"], show
            return {"count": 0}
        with mock.patch.object(smoke, "known", return_value="polisa OC"), \
                mock.patch.object(smoke, "get_json", fake):
            with self.assertRaises(smoke.Fail) as e:
                dict(smoke.STACKS["paperless"])["wyszukiwanie"]()
        self.assertNotIn("polisa", str(e.exception) + seen["show"])
        self.assertEqual(seen["auth"], "Bearer tok")
        self.assertTrue(seen["url"].startswith(f"http://{smoke.BRAMKA_HOST}:8202/api/documents/"))
        self.assertIn("query=polisa%20OC", seen["url"])

    def test_app_checks_go_through_the_gate(self):
        """HOM-247: with the egress firewall on, CT 103 reaches CT 101 only on the gate ports,
        Paperless MCP, ssh and the login-test ports (HOM-642), plus Langfuse in CT 110 and Caddy in CT 104; HA not at all. Every HTTP check must use one of those."""
        self.gate_token()
        os.makedirs(os.path.join(self.tmp.name, "e2e"))
        for app in ("firefly-iii", "langfuse", "paperless", "immich"):  # HOM-642: login tests run too
            with open(os.path.join(self.tmp.name, "e2e", f"{app}.haslo"), "w") as f:
                f.write("pw\n")
        urls = []

        def fake(url, headers=None, limit=65536, method="GET", data=None, cookies=None, show=None):
            urls.append(url)
            raise smoke.Fail("stop")
        with mock.patch.object(smoke, "http", fake), mock.patch.object(smoke, "known", return_value="x"), \
                mock.patch.object(smoke.subprocess, "run", side_effect=OSError("no ssh in tests")):
            smoke.run([n for n in smoke.STACKS if n != "adguard"])
        allowed = tuple(f"http://{smoke.BRAMKA_HOST}:{p}/" for p in (8200, 8201, 8202, 8203, 8204, 8206))
        allowed += (f"http://{smoke.APPS}:8130/", "http://192.168.51.27:3000/")  # HOM-519: own 103.fw rule
        allowed += ("http://192.168.51.16/orca/zdrowie",)  # HOM-1186: 103.fw opens .16:80
        allowed += (f"http://{smoke.APPS}:8100/",)  # HOM-642: login test, 103.fw Firefly rule
        allowed += (f"http://{smoke.APPS}:8000/", f"http://{smoke.APPS}:2283/")  # HOM-1943: 103.fw rules (SKIP until then)
        self.assertTrue(urls)
        self.assertEqual([u for u in urls if not u.startswith(allowed)], [])

    def test_gate_health_502_names_the_app(self):
        with mock.patch.object(smoke, "http", return_value=(502, {}, b"")):
            with self.assertRaisesRegex(smoke.Fail, "nie dostała odpowiedzi"):
                smoke.STACKS["jellyfin"][0][1]()

    def gate_token(self):
        with open(os.path.join(self.tmp.name, "bramka-token"), "w") as f:
            f.write("tok\n")

    def test_gate_write_needs_gate_403(self):
        self.gate_token()
        calls = []

        def fake(url, headers=None, limit=65536, method="GET", data=None):
            calls.append((method, headers["Authorization"]))
            return 403, {}, "Bramka podglądu: tylko odczyt".encode()
        with mock.patch.object(smoke, "http", fake):
            self.assertIn("403", smoke.bramka_zapis("pve")())
        self.assertEqual({m for m, _ in calls}, {"DELETE", "POST", "PUT"})
        self.assertEqual({a for _, a in calls}, {"Bearer tok"})
        # 403 from the app itself (no gate text) or a pass-through is a failure
        for answer in ((403, {}, b"Forbidden"), (404, {}, b"")):
            with mock.patch.object(smoke, "http", return_value=answer):
                with self.assertRaises(smoke.Fail):
                    smoke.bramka_zapis("immich")()

    def test_gate_read_skips_without_credentials(self):
        self.gate_token()
        with mock.patch.object(smoke, "http", return_value=(503, {}, "Bramka podglądu: brak".encode())):
            with self.assertRaises(smoke.Skip):
                smoke.bramka_odczyt("paperless")()
        with mock.patch.object(smoke, "http", return_value=(401, {}, b"")):
            with self.assertRaises(smoke.Fail):
                smoke.bramka_odczyt("paperless")()
        with mock.patch.object(smoke, "http", return_value=(200, {}, b"{}")):
            self.assertIn("200", smoke.bramka_odczyt("paperless")())

    def test_gate_without_agent_token_skips(self):
        with self.assertRaises(smoke.Skip):
            smoke.bramka_zapis("immich")()


class FakeWyoming:
    """Socket stand-in: records what was sent and replies with `reply` bytes."""
    def __init__(self, reply):
        self.reply, self.sent = reply, b""

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def sendall(self, data):
        self.sent += data

    def makefile(self, mode):
        import io
        return io.BytesIO(self.reply)


def wyoming_reply(kind, data):
    body = json.dumps(data).encode()
    return json.dumps({"type": kind, "data_length": len(body)}).encode() + b"\n" + body


class Wyoming(unittest.TestCase):
    def run_check(self, reply, want=b"pl_PL"):
        fake = FakeWyoming(reply)
        with mock.patch.object(smoke.socket, "create_connection", return_value=fake) as conn:
            result = smoke.wyoming(10200, want)()
        conn.assert_called_once_with((smoke.APPS, 10200), timeout=10)
        self.assertEqual(json.loads(fake.sent)["type"], "describe")
        return result

    def test_info_with_polish_voice_passes(self):
        reply = wyoming_reply("info", {"tts": [{"voices": [{"name": "pl_PL-gosia-medium"}]}]})
        self.assertIn("pl_PL", self.run_check(reply))

    def test_info_without_polish_fails(self):
        reply = wyoming_reply("info", {"tts": [{"voices": [{"name": "en_US-lessac-medium"}]}]})
        with self.assertRaises(smoke.Fail):
            self.run_check(reply)

    def test_polish_only_after_header_counts(self):
        """`pl` sits in the data part, which is read by data_length."""
        reply = wyoming_reply("info", {"asr": [{"models": [{"languages": ["pl"]}]}]})
        self.run_check(reply, want=b'"pl')

    def test_wrong_type_fails(self):
        with self.assertRaises(smoke.Fail):
            self.run_check(wyoming_reply("error", {"text": "pl_PL"}))

    def test_garbage_or_no_connection_fails(self):
        with self.assertRaises(smoke.Fail):
            self.run_check(b"not json\n")
        with mock.patch.object(smoke.socket, "create_connection", side_effect=OSError("refused")):
            with self.assertRaises(smoke.Fail):
                smoke.wyoming(10300, b"pl")()

    def test_glos_stack_checks_both_ports(self):
        self.assertEqual([n for n, _ in smoke.STACKS["glos"]], ["Piper", "Speech-to-Phrase"])

    def test_pytania_reads_only_the_free_model_list(self):
        # HOM-315: /api/chat would spend one of the 30 daily questions
        self.assertEqual([n for n, _ in smoke.STACKS["pytania"]], ["model claude", "Whisper"])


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
        self.assertEqual(set(data), {"wylaczone", "oczekiwane"})  # known objects: module.yaml
        self.assertTrue(all(isinstance(v, str) for v in data["wylaczone"].values()))

    def test_disabled_stack_skips_without_calling(self):
        called = []

        def check():
            called.append(1)
            return "fine"
        with mock.patch.dict(smoke.STACKS, {"a": [("x", check)], "b": [("y", check)]}, clear=True), \
                mock.patch.object(smoke, "config", return_value={"wylaczone": {"a": "nie wdrożony"}}):
            res = smoke.run(["a", "b"])
        self.assertEqual([r["result"] for r in res], ["SKIP", "PASS"])
        self.assertIn("nie wdrożony", res[0]["detail"])
        self.assertEqual(len(called), 1)

    def test_expected_failure_is_skip_but_pass_stays_pass(self):
        def bad():
            raise smoke.Fail("klucz")

        with mock.patch.dict(smoke.STACKS, {"a": [("x", bad), ("y", bad), ("z", lambda: "ok")]},
                             clear=True), \
                mock.patch.object(smoke, "config",
                                  return_value={"oczekiwane": {"a": {"x": "HOM-247", "z": "HOM-247"}}}):
            res = smoke.run(["a"])
        self.assertEqual([r["result"] for r in res], ["SKIP", "FAIL", "PASS"])
        self.assertIn("oczekiwany błąd (HOM-247)", res[0]["detail"])

    def test_e2e_stack_is_listed_and_immich_page_is_not_parked(self):
        smoke.load_e2e()
        labels = [label for label, _ in smoke.STACKS["przegladarka"]]
        self.assertIn("immich strona", labels)
        # HOM-310: the page renders (Immich login), so the failure is no longer parked.
        self.assertNotIn("immich strona", smoke.config()["oczekiwane"].get("przegladarka", {}))

    def test_bad_config_file_means_no_config(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(smoke, "HERE", d):
            self.assertEqual(smoke.config(), {})
            with open(os.path.join(d, "smoke.json"), "w") as f:
                f.write("[1, 2]")
            self.assertEqual(smoke.config(), {})


POLICY = os.path.join(smoke.HERE, *[".."] * 5, ".ai", "platform", "services", "pve-op", "kod", "policy.toml")


def policy():
    import tomllib
    with open(POLICY, "rb") as f:
        return tomllib.load(f)


class LocalBinLinks(unittest.TestCase):
    """HOM-1879: a broken ~/.local/bin link, or one outside main-ro, fails the claude smoke."""

    def setUp(self):
        self.d = tempfile.TemporaryDirectory()
        self.addCleanup(self.d.cleanup)
        self.bin = os.path.join(self.d.name, "bin")
        self.main = os.path.join(self.d.name, "homelab", ".claude", "worktrees", "main-ro")
        os.makedirs(self.bin)
        os.makedirs(os.path.join(self.main, "x"))
        open(os.path.join(self.main, "x", "ok"), "w").close()

    def link(self, name, target):
        try:
            os.symlink(target, os.path.join(self.bin, name))
        except OSError:
            self.skipTest("no symlinks here")

    def check(self):
        return smoke.dowiazania_local_bin(self.bin)()

    def test_missing_dir_is_skip(self):
        with self.assertRaises(smoke.Skip):
            smoke.dowiazania_local_bin(os.path.join(self.d.name, "none"))()

    def test_good_links_and_plain_files_pass(self):
        self.link("handoff-par", os.path.join(self.main, "x", "ok"))
        open(os.path.join(self.bin, "gh"), "w").close()
        self.assertIn("1", self.check())

    def test_broken_link_fails(self):
        self.link("handoff-par", os.path.join(self.main, "x", "gone"))
        with self.assertRaisesRegex(smoke.Fail, "handoff-par"):
            self.check()

    def test_link_into_another_worktree_fails(self):
        other = os.path.join(self.d.name, "homelab", ".claude", "worktrees", "hom-1", "x")
        os.makedirs(other)
        open(os.path.join(other, "ok"), "w").close()
        self.link("handoff-par", os.path.join(other, "ok"))
        with self.assertRaisesRegex(smoke.Fail, "handoff-par"):
            self.check()


class LocalUnit(unittest.TestCase):
    """HOM-811: the owner installs merge-guard.service by hand: no red row before that."""

    def check(self, installed, out=""):
        calls = []

        def fake(args, **kw):
            calls.append(args)
            return mock.Mock(returncode=0 if out == "active" else 3, stdout=out, stderr="")
        with tempfile.TemporaryDirectory() as d:
            if installed:
                open(os.path.join(d, "x.service"), "w").close()
            stacks = {"x": [("u", smoke.usluga_lokalna("x.service", d))]}
            with mock.patch.object(smoke.subprocess, "run", fake), \
                    mock.patch.object(smoke, "config", return_value={}), \
                    mock.patch.dict(smoke.STACKS, stacks):
                return calls, smoke.run(["x"])[0]["result"]

    def test_not_installed_is_skip_without_a_call(self):
        self.assertEqual(self.check(False), ([], "SKIP"))

    def test_installed_must_be_active(self):
        calls, result = self.check(True, "active")
        self.assertEqual((calls, result), ([["systemctl", "is-active", "x.service"]], "PASS"))
        for state in ("inactive", "failed", "activating"):
            self.assertEqual(self.check(True, state)[1], "FAIL", state)

    def test_merge_guard_is_checked(self):
        self.assertEqual([n for n, _ in smoke.STACKS["merge-guard"]],
                         ["103 merge-guard.service", "103 merge-guard-ui.service",
                          "103 merge-guard-rundy.service"])  # HOM-1011

    def test_each_merge_guard_row_asks_for_its_own_unit(self):
        """HOM-813: the panel has its own row, so a stopped panel is red on its own."""
        calls = []

        def fake(args, **kw):
            calls.append(args[-1])
            return mock.Mock(returncode=0, stdout="active", stderr="")
        with mock.patch.object(smoke.os.path, "exists", return_value=True), \
                mock.patch.object(smoke.subprocess, "run", fake):
            for _, check in smoke.STACKS["merge-guard"]:
                check()
        self.assertEqual(calls, ["merge-guard.service", "merge-guard-ui.service",
                                 "merge-guard-rundy.service"])


class Coverage(unittest.TestCase):
    """HOM-583: every [apps] stack and [deploy] component has smoke checks, so a failed deploy
    has something to roll back on. A new stack or component without an entry in STACKS fails here."""

    def test_every_stack_and_component_has_checks(self):
        p = policy()
        names = p["apps"]["stacks"] + p["deploy"]["components"]
        self.assertIn("homepage", names)
        self.assertIn("smoke", names)
        self.assertEqual([n for n in names if not smoke.STACKS.get(n)], [])

    def run_checks(self, name, out, rc=0):
        calls = []

        def fake(args, **kw):
            calls.append(args)
            return mock.Mock(returncode=rc, stdout=out, stderr="")
        with mock.patch.object(smoke.subprocess, "run", fake), \
                mock.patch.object(smoke, "config", return_value={}), \
                mock.patch.object(smoke, "in_backup_window", return_value=False):
            return calls, smoke.run([name])

    def test_unit_checks_use_read_units_of_the_policy(self):
        """`pve-op status` refuses a unit outside read_units: every unit check must be allowed."""
        p = policy()
        for name in p["deploy"]["components"]:
            calls, _ = self.run_checks(name, "   Active: active (running) since x")
            for args in calls:
                if args[1] != "pve-op":
                    continue
                op, target, unit = args[2].split()
                self.assertEqual(op, "status")
                self.assertIn(unit, p["targets"][target].get("read_units", []), f"{name}: {target} {unit}")

    def test_a_oneshot_unit_passes_between_its_runs_but_not_when_failed(self):
        """HOM-848: homelab-tmp-clean.service is a oneshot: `inactive` passes, `failed` is a FAIL."""
        _, res = self.run_checks("orca", "   Active: inactive (dead) since x", rc=3)
        by = {r["check"]: r["result"] for r in res}
        self.assertEqual(by["104 homelab-tmp-clean.service"], "PASS")
        self.assertEqual(by["104 homelab-repo-sync.service"], "PASS")  # HOM-1523
        _, res = self.run_checks("orca", "   Active: failed (Result: exit-code)", rc=3)
        by = {r["check"]: r["result"] for r in res}
        self.assertEqual(by["104 homelab-tmp-clean.service"], "FAIL")
        self.assertEqual(by["104 homelab-repo-sync.service"], "FAIL")

    def test_orca_component_checks_the_sync_timers(self):
        # HOM-1032 A2, HOM-1556: the CT 104 timers under their new names
        _, res = self.run_checks("orca", "   Active: active (running) since x")
        names = {r["check"] for r in res}
        self.assertLessEqual({"104 homelab-repo-sync.timer", "104 homelab-npm-update.timer"}, names)

    def test_unit_state(self):
        _, res = self.run_checks("lab", "   Active: active (running) since x")
        self.assertEqual(res[0]["result"], "PASS")
        _, res = self.run_checks("lab", "   Active: failed (Result: exit-code)", rc=3)
        self.assertEqual(res[0]["result"], "FAIL")
        _, res = self.run_checks("lab", "   Active: inactive (dead)", rc=3)
        self.assertEqual(res[0]["result"], "FAIL")
        _, res = self.run_checks("lab", "denied: not in read_units", rc=1)
        self.assertEqual(res[0]["result"], "FAIL")
        _, res = self.run_checks("lab", "Connection refused", rc=255)
        self.assertEqual(res[0]["result"], "SKIP")
        _, res = self.run_checks("lab", "denied: backup window 01:55-04:47: no operations", rc=3)
        self.assertEqual(res[0]["result"], "SKIP")

    def test_guest_units_outside_pve_op_deploy(self):
        """HOM-2019: a guest whose deploy-exception.yaml names its own stack is checked by its main service."""
        units = {"gh-runner": ("105", "actions.runner.pawellinkshell-homelab.gh-runner.service"),
                 "krytyczne": ("109", "docker.service")}
        for name, (target, unit) in units.items():
            self.assertIn(unit, policy()["targets"][target]["read_units"])
            for out, rc, want in (("   Active: active (running) since x", 0, "PASS"),
                                  ("   Active: failed (Result: exit-code)", 3, "FAIL"),
                                  ("   Active: inactive (dead)", 3, "FAIL"),
                                  ("Connection refused", 255, "SKIP")):
                with self.subTest(name=name, out=out):
                    calls, res = self.run_checks(name, out, rc)
                    self.assertEqual([c[1:3] for c in calls], [["pve-op", f"status {target} {unit}"]])
                    self.assertEqual([r["result"] for r in res], [want])

    def test_backup_window_skips_without_calling_pve_op(self):
        """pve-op refuses everything 01:55–04:47: no false ❌ and no refused calls at night."""
        import datetime as dt
        self.assertTrue(smoke.in_backup_window(dt.datetime(2026, 11, 25, 1, 55)))
        self.assertTrue(smoke.in_backup_window(dt.datetime(2026, 11, 25, 4, 46)))
        self.assertFalse(smoke.in_backup_window(dt.datetime(2026, 11, 25, 4, 47)))
        self.assertFalse(smoke.in_backup_window(dt.datetime(2026, 11, 25, 1, 54)))
        with mock.patch.object(smoke.subprocess, "run") as run, \
                mock.patch.object(smoke, "config", return_value={}), \
                mock.patch.object(smoke, "in_backup_window", return_value=True):
            res = smoke.run(["orca"])
        run.assert_not_called()
        self.assertEqual({r["result"] for r in res}, {"SKIP"})

    def test_orca_registry_probe(self):
        """HOM-659, HOM-1531: GET <ORCA_REJESTR_URL>/runs with the orca-rejestr login; no file = SKIP."""
        import tempfile
        with tempfile.TemporaryDirectory() as d, \
                mock.patch.object(smoke, "in_backup_window", return_value=False):
            with mock.patch.object(smoke, "TOKEN_DIR", d):
                with self.assertRaises(smoke.Skip):
                    smoke.rejestr_orca()
                with open(os.path.join(d, "orca-rejestr"), "w") as f:
                    f.write('ORCA_REJESTR_URL="http://192.168.51.16/orca/api/v1"\nORCA_REJESTR_USER=a\nORCA_REJESTR_PASS=b\n')
                with mock.patch.object(smoke, "http", return_value=(200, {}, b'[{"id": "x"}]')) as h:
                    self.assertIn("HTTP 200", smoke.rejestr_orca())
                url, = h.call_args.args
                self.assertEqual(url, "http://192.168.51.16/orca/api/v1/runs")
                self.assertEqual(h.call_args.kwargs["headers"]["Authorization"], "Basic YTpi")
                with mock.patch.object(smoke, "http", return_value=(502, {}, b"")):
                    with self.assertRaises(smoke.Fail):
                        smoke.rejestr_orca()
                with mock.patch.object(smoke, "http", return_value=(200, {}, b"<html>")):
                    with self.assertRaises(smoke.Fail):
                        smoke.rejestr_orca()

    def test_orcad_probe_fails_when_the_server_is_down(self):
        """HOM-1186 A4: the orca smoke reads /orca/zdrowie; 503 = orcad is down."""
        check = dict(smoke.STACKS["orca"]).get("serwer Orca (orcad)")
        self.assertIsNotNone(check, "no orcad check in the orca smoke")
        with mock.patch.object(smoke, "in_backup_window", return_value=False):
            with mock.patch.object(smoke, "http", return_value=(200, {}, b'{"ok": true}')) as h:
                self.assertIn("HTTP 200", check())
            self.assertEqual(h.call_args.args[0], "http://192.168.51.16/orca/zdrowie")
            with mock.patch.object(smoke, "http", return_value=(503, {}, b'{"ok": false}')):
                with self.assertRaises(smoke.Fail):
                    check()

    def test_uu_targets_follow_the_manifest(self):
        with open(os.path.join(smoke.HERE, *[".."] * 5, ".ai", "infra", "updates", "unattended-upgrades", "kod", "manifest.json")) as f:
            self.assertEqual(smoke.UU_CTS, json.load(f)["targets"])

    def test_container_checks_use_the_stack_ct(self):
        """The ssh alias of a container check matches the stack's manifest "ct" (101 docker, 109 krytyczne)."""
        hosts = {"101": "docker", "109": "krytyczne"}
        for name in policy()["apps"]["stacks"]:
            calls, _ = self.run_checks(name, "")
            for args in calls:
                if "com.docker.compose.project" not in args[-1]:
                    continue
                with open(os.path.join(stosy.REPO, stosy.manifest(name))) as f:
                    ct = json.load(f).get("ct", "101")
                self.assertEqual(args[1], hosts[ct], name)
                self.assertIn(f"com.docker.compose.project={name}", args[-1])

    def test_container_state(self):
        _, res = self.run_checks("beets", "beets\tUp 2 hours\nbeets-x\tUp 1 hour (healthy)\n")
        self.assertEqual(res[0]["result"], "PASS")
        _, res = self.run_checks("beets", "beets\tUp 2 hours (unhealthy)\n")
        self.assertEqual(res[0]["result"], "FAIL")
        _, res = self.run_checks("beets", "beets\tUp 5 seconds (health: starting)\n")
        self.assertIn("health: starting", res[0]["detail"])
        _, res = self.run_checks("beets", "beets\tExited (1) 3 minutes ago\n")
        self.assertEqual(res[0]["result"], "FAIL")
        _, res = self.run_checks("beets", "")
        self.assertEqual(res[0]["result"], "FAIL")
        _, res = self.run_checks("beets", "", rc=255)
        self.assertEqual(res[0]["result"], "SKIP")


class HaAdminGate(unittest.TestCase):
    """HOM-663: a gate refusal is 403 or 400 with the gate mark (`bad value` is 400, HOM-651)."""

    def answer(self, status, mark=True):
        body = smoke.BRAMKA_MARK + b": x" if mark else b'{"error": "x"}'
        return mock.patch.object(smoke, "ha_admin", return_value=(status, {}, body))

    def test_gate_refusal_as_400_or_403_passes_forbidden_check(self):
        # A1
        for status in (400, 403):
            with self.answer(status):
                self.assertIn("poza listy", smoke.ha_admin_zakazane())
        for status, mark in ((400, False), (200, False), (502, True)):
            with self.answer(status, mark), self.assertRaises(smoke.Fail):
                smoke.ha_admin_zakazane()

    def test_allowed_light_data_fails_only_on_gate_refusal(self):
        # A2
        check = dict(smoke.STACKS["bramka"])["ha-admin dozwolone"]
        for status, mark in ((200, False), (422, False), (502, True)):
            with self.answer(status, mark) as sent:
                check()
            cmd = sent.call_args.args[0]
            self.assertEqual((cmd["domain"], cmd["service"], cmd["service_data"]),
                             ("light", "turn_on", {"brightness_pct": 50}))
            self.assertEqual(cmd["target"], {"entity_id": ["light.zz_bramka"]})
        for status in (400, 403):
            with self.answer(status), self.assertRaises(smoke.Fail):
                check()
        with self.answer(503), self.assertRaises(smoke.Skip):
            check()


class PocztaImap(unittest.TestCase):
    def run_imap(self, rc, out):
        r = mock.Mock(returncode=rc, stdout=out, stderr="err")
        with mock.patch.object(smoke.subprocess, "run", return_value=r) as m:
            return m, smoke.sonda("poczta")()

    def test_pass_and_asks_the_closed_list_of_ct101(self):
        m, d = self.run_imap(0, "INBOX\nSent\n")
        self.assertIn("2 folderów", d)
        self.assertEqual(m.call_args[0][0], ["ssh", "docker-op", "sonda poczta"])

    def test_fail_without_inbox_or_on_error(self):
        with self.assertRaises(smoke.Fail):
            self.run_imap(0, "Sent\n")
        with self.assertRaises(smoke.Fail):
            self.run_imap(1, "")


class Ct101Thresholds(unittest.TestCase):
    """HOM-551: CT 101 disk and memory are host state, so ⚠️ (no rollback), tested at the threshold."""

    def hoststats(self, **fields):
        return mock.patch.object(smoke, "get_json", return_value=fields)

    def test_boundaries(self):
        rows = dict(smoke.STACKS["homepage"])
        for row, field, rest in (("pamięć CT 101", "pamiec_ct101", {"uzyte_gib": 1, "limit_gib": 2}),
                                 ("dysk CT 101", "dysk_ct101", {"wolne_gb": 9})):
            with self.hoststats(**{field: {**rest, "procent": 84}}):
                self.assertIn("procent: 84", rows[row]())
            for pct in (85, 86):
                with self.subTest(row=row, pct=pct), self.hoststats(**{field: {**rest, "procent": pct}}), \
                        self.assertRaises(smoke.Warn):
                    rows[row]()

    def test_warn_is_not_a_failure(self):
        def full():
            raise smoke.Warn("pamięć CT 101 zajęta w 90 %")
        with mock.patch.dict(smoke.STACKS, {"homepage": [("pamięć CT 101", full)]}, clear=True), \
                mock.patch.object(smoke, "load_e2e"):
            res = smoke.run(["homepage"])
            self.assertEqual([r["result"] for r in res], ["WARN"])
            self.assertIn("⚠️ homepage: pamięć CT 101", smoke.report(res))
            self.assertIn("0 ❌ · 0 ⏭️ · 1 ⚠️", smoke.report(res))
            s = smoke.summary(res)
            self.assertEqual((s["stan"], s["bledy"]), ("ostrzeżenie: homepage: pamięć CT 101", "brak"))
            with mock.patch("sys.stdout"):
                self.assertEqual(smoke.main(["homepage"]), 0)


class Summary(unittest.TestCase):
    RES = [{"stack": "a", "check": "x", "result": "PASS", "detail": ""},
           {"stack": "b", "check": "y", "result": "FAIL", "detail": "HTTP 502"},
           {"stack": "c", "check": "z", "result": "SKIP", "detail": "no token"}]

    def test_summary_fields(self):
        import datetime as dt
        s = smoke.summary(self.RES, dt.datetime(2026, 11, 13, 7, 5))
        self.assertEqual(s["stan"], "błędy")
        self.assertEqual(s["wynik"], "1 ✅ · 1 ❌ · 1 ⏭️")
        self.assertEqual(s["bledy"], "b: y")
        self.assertEqual(s["pominiete"], "c")
        self.assertEqual(s["czas"], "2026-11-13 07:05")
        self.assertEqual(s["testy"], self.RES)
        ok = smoke.summary(self.RES[:1])
        self.assertEqual((ok["stan"], ok["bledy"], ok["pominiete"]), ("OK", "brak", "brak"))

    def test_many_warnings_are_shortened(self):
        res = [{"stack": "s", "check": str(i), "result": "WARN", "detail": ""} for i in range(3)]
        self.assertEqual(smoke.summary(res)["stan"], "ostrzeżenie: s: 0, s: 1 i 1 więcej")

    def test_many_failures_are_shortened(self):
        res = [{"stack": "s", "check": str(i), "result": "FAIL", "detail": ""} for i in range(6)]
        self.assertTrue(smoke.summary(res)["bledy"].endswith("i 2 więcej"))

    def test_save_is_atomic_and_readable(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "smoke.json")
            # load_e2e: no live agent browser in a unit test (it would add stack `przegladarka`).
            with mock.patch.dict(smoke.STACKS, {"a": [("x", lambda: "ok")]}, clear=True), \
                    mock.patch.object(smoke, "load_e2e"), mock.patch("sys.stdout"):
                self.assertEqual(smoke.main(["--zapisz", path]), 0)
            self.assertEqual(os.listdir(d), ["smoke.json"])
            self.assertEqual(os.stat(path).st_mode & 0o777, 0o644)
            with open(path, encoding="utf-8") as f:
                self.assertEqual(json.load(f)["stan"], "OK")


class OpMode(unittest.TestCase):
    """HOM-625: with SMOKE_SSH_HOST=docker-op CT 101 checks send ct101-op words."""

    def test_kontenery_and_poczta(self):
        sent = []

        def run(cmd, **kw):
            sent.append(cmd)
            out = "INBOX\nSent\n" if cmd[2] == "sonda poczta" else "a\tUp 1 hour"
            return mock.Mock(returncode=0, stdout=out, stderr="")
        with mock.patch.object(smoke, "CT101", "docker-op"), mock.patch.object(smoke.subprocess, "run", run):
            smoke.kontenery("beets")()
            smoke.kontenery("wud-krytyczne", "krytyczne")()
            smoke.sonda("poczta")()
        self.assertEqual([c[1:] for c in sent], [["docker-op", "ps beets"],
                                                 ["krytyczne", sent[1][2]], ["docker-op", "sonda poczta"]])
        self.assertTrue(sent[1][2].startswith("docker ps -a"))


class GarminRestartLoop(unittest.TestCase):
    """HOM-1613 A1: the HOM-480 loop (link down) never rolls zdrowie back; with the link up it does."""

    LINK = {"service": "garmin-fetch-data", "host": "connect.garmin.com"}

    def check(self, rows, online, link=LINK):
        with mock.patch.object(smoke, "ssh", return_value=(0, rows)), \
                mock.patch.object(smoke, "lacze", return_value=online):
            return smoke.kontenery("zdrowie", link=link)()

    LOOP = "zdrowie-garmin-fetch-data-1\tRestarting (1) 5 seconds ago\nzdrowie-grafana-1\tUp 1 hour"

    def test_contract_names_the_link(self):
        (check,) = [c for c in smoke.MODULY["zdrowie"]["checks"] if c["kind"] == "containers"]
        self.assertEqual(check["link"], self.LINK)

    def test_loop_with_link_down_warns(self):
        with self.assertRaises(smoke.Warn):
            self.check(self.LOOP, False)

    def test_loop_with_link_up_fails(self):
        with self.assertRaises(smoke.Fail):
            self.check(self.LOOP, True)

    def test_other_bad_container_fails_with_link_down(self):
        with self.assertRaises(smoke.Fail):
            self.check(self.LOOP.replace("Up 1 hour", "Exited (1) 1 minute ago"), False)
        with self.assertRaises(smoke.Fail):
            self.check(self.LOOP, False, link=None)


class LinkFromCt101(unittest.TestCase):
    """HOM-1625 (review of PR #1342): the Garmin link is probed from CT 101, where the container runs."""
    ADDR = ("connect.garmin.com", 443)

    def test_probe_runs_in_ct101(self):
        for rc, want in ((0, True), (1, False), (124, False)):
            with mock.patch.object(smoke, "ssh", return_value=(rc, "")) as ssh, \
                    mock.patch.object(smoke.socket, "create_connection") as local:
                self.assertEqual(smoke.lacze(self.ADDR, host="docker"), want)
            self.assertEqual(ssh.call_args.args[0], "docker")
            self.assertIn("exec 3<>/dev/tcp/connect.garmin.com/443", ssh.call_args.args[1])
            local.assert_not_called()

    def test_no_ssh_or_closed_list_probes_locally(self):
        with mock.patch.object(smoke, "ssh", return_value=(255, "no route")), \
                mock.patch.object(smoke.socket, "create_connection") as local:
            self.assertTrue(smoke.lacze(self.ADDR, host="docker"))
        with mock.patch.object(smoke, "ssh") as ssh, \
                mock.patch.object(smoke.socket, "create_connection", side_effect=OSError):
            self.assertFalse(smoke.lacze(self.ADDR, host="docker-op"))
        ssh.assert_not_called()
        local.assert_called_once()


class E2eCoverage(unittest.TestCase):
    """HOM-561: every stack and component wdroz.py deploys has browser checks after the deploy
    (e2e.STOSY) or a reason why not (e2e.BEZ_E2E). A new web stack must pick one."""

    def test_every_deployable_has_e2e_or_a_reason(self):
        import tomllib
        import e2e
        policy = os.path.join(os.path.dirname(os.path.abspath(__file__)), *[".."] * 5,
                              ".ai", "platform", "services", "pve-op", "kod", "policy.toml")
        with open(policy, "rb") as f:
            p = tomllib.load(f)
        names = set(p["apps"]["stacks"]) | set(p["deploy"]["components"])
        missing = sorted(n for n in names if n not in e2e.STOSY and not e2e.BEZ_E2E.get(n))
        self.assertEqual(missing, [], "dodaj stronę do e2e.STOSY albo powód do e2e.BEZ_E2E")
        self.assertEqual(sorted(set(e2e.BEZ_E2E) - names), [], "BEZ_E2E zna nieistniejący stos")
        self.assertEqual(sorted(set(e2e.STOSY) - names), [], "STOSY zna nieistniejący stos")


class ContractChecks(unittest.TestCase):
    """HOM-2144: the check kinds a module.yaml describes as data."""

    def result(self, check, status=200, body=b"", headers=None):
        """PASS or the name of the exception, with one HTTP answer."""
        with mock.patch.object(smoke, "http", return_value=(status, headers or {}, body)), \
                mock.patch.object(smoke, "bramka_auth", return_value={}), \
                mock.patch.object(smoke, "known", return_value="secret id"):
            try:
                check()
            except (smoke.Fail, smoke.Skip, smoke.Warn) as e:
                self.assertNotIn("secret", str(e))
                return type(e).__name__
        return "PASS"

    def test_http_answer_rules(self):
        check = smoke.kontrakt("x", {"name": "a", "kind": "http", "port": 1, "path": "/", "body": ["One", "two"],
                                     "ignore_case": True, "status": [200, 302], "json": True})[1]
        js = {"Content-Type": "application/json"}
        self.assertEqual(self.result(check, 200, b"ONE Two", js), "PASS")
        self.assertEqual(self.result(check, 302, b"one two", js), "PASS")
        self.assertEqual(self.result(check, 401, b"one two", js), "Fail")
        self.assertEqual(self.result(check, 200, b"one", js), "Fail")
        self.assertEqual(self.result(check, 200, b"one two"), "Fail")

    def test_json_rules(self):
        def got(doc, **rule):
            return self.result(smoke.pole_json({"path": "x", **rule}), 200, json.dumps(doc).encode())
        self.assertEqual([got(d) for d in ({"a": 1}, {}, [1])], ["PASS", "Fail", "Fail"])
        self.assertEqual([got(d, field="res", **{"is": "pong"}) for d in ({"res": "pong"}, {"res": "x"}, [1])],
                         ["PASS", "Fail", "Fail"])
        self.assertEqual([got(d, field="o.v", fail_above=600) for d in
                          ({"o": {"v": 600}}, {"o": {"v": 601}}, {"o": {"v": None}}, {"o": {"w": 1}}, {"o": None}, {}, [])],
                         ["PASS", "Fail", "Fail", "Fail", "Skip", "Skip", "Skip"])

    def test_gate_read_bytes(self):
        read = smoke.odczyt_bramki("immich", {"paths": ["/a/{asset_id}/original"], "bytes": 100})
        self.assertEqual([self.result(read, *a) for a in ((206, b"x"), (200, b"x"), (200, b""), (404, b"x"))],
                         ["PASS", "PASS", "Fail", "Fail"])

    def test_skip(self):
        self.assertEqual(self.result(smoke.kontrakt("x", {"name": "a", "kind": "skip", "why": "b"})[1]), "Skip")

    def test_custom_refused(self):   # HOM-2163: STACKS is built at import, so such a contract stops smoke.py and its tests
        with self.assertRaisesRegex(ValueError, "x: nieznany rodzaj testu 'custom'"):
            smoke.kontrakt("x", {"name": "a", "kind": "custom", "fn": "main"})


class Contracts(unittest.TestCase):
    """HOM-1027: what a module.yaml owner has comes only from the generated moduly.json."""

    def by_hand(self):
        """Keys written literally in the runner's stack lists."""
        out = set()
        for name, lists in (("smoke.py", ("STACKS",)), ("e2e.py", ("STRONY", "STOSY", "BEZ_E2E")),
                            ("renowacja.py", ("AUTO", "SCALENIA", "KOMPONENTY", "RECZNE"))):
            with open(os.path.join(smoke.HERE, name), encoding="utf-8") as f:
                body = ast.parse(f.read()).body
            for node in body:
                if isinstance(node, ast.Assign) and getattr(node.targets[0], "id", None) in lists:
                    for part in ast.walk(node.value):
                        keys = part.keys if isinstance(part, ast.Dict) else \
                            part.elts if isinstance(part, ast.Set) else []
                        out |= {k.value for k in keys if isinstance(k, ast.Constant)}
        return out

    def test_no_owner_entry_by_hand(self):
        pages = {m["e2e"]["name"] for m in smoke.MODULY.values() if "name" in m.get("e2e", {})}
        hand = self.by_hand()
        self.assertLessEqual({"adguard", "pve", "lab", "docker"}, hand)
        self.assertEqual(sorted(hand & (set(smoke.MODULY) | pages)), [])

    def test_missing_data_file_fails(self):
        with tempfile.TemporaryDirectory() as d:
            for name in ("smoke.py", "e2e.py", "renowacja.py", "stosy.py", "public_text.py"):
                shutil.copy(os.path.join(smoke.HERE, name), d)
            for name in ("smoke", "e2e", "renowacja"):
                code = f"import sys; sys.path.insert(0, sys.argv[1]); import {name}"
                r = subprocess.run([sys.executable, "-I", "-c", code, d], capture_output=True, timeout=30)
                self.assertNotEqual(r.returncode, 0, name)
                self.assertIn(b"moduly.json", r.stderr, name)


class HaWebhookGate(unittest.TestCase):
    """HOM-1240 A2: through :8206 only POST /api/webhook/<allowed id> reaches HA; any other HA path is refused."""

    def setUp(self):
        auth = mock.patch.object(smoke, "bramka_auth", return_value={"Authorization": "Bearer t"})
        auth.start()
        self.addCleanup(auth.stop)
        ip = mock.patch.object(smoke, "own_ip", return_value=smoke.CT103_IP)
        ip.start()
        self.addCleanup(ip.stop)

    def answer(self, status, mark=True):
        body = smoke.BRAMKA_MARK + b": x" if mark else b""
        return mock.patch.object(smoke, "http", return_value=(status, {}, body))

    def test_other_ha_paths_refused_by_gate(self):
        with self.answer(403) as h:
            self.assertIn("odmowa bramki", smoke.ha_webhook_poza_lista())
        urls = [c.args[0] for c in h.call_args_list]
        self.assertTrue(any(u.endswith(":8206/api/states") for u in urls), urls)
        self.assertTrue(any("/api/webhook/" in u for u in urls), urls)
        self.assertTrue(all(c.kwargs.get("method") == "POST" for c in h.call_args_list))
        for status, mark in ((200, False), (404, False), (401, True)):
            with self.answer(status, mark), self.assertRaises(smoke.Fail):
                smoke.ha_webhook_poza_lista()

    def test_check_runs_in_bramka_group(self):
        self.assertIn("ha webhook poza listą", [n for n, _ in smoke.STACKS["bramka"]])


class HaAdminHost(unittest.TestCase):
    """HOM-1939: 104.fw closes :8206 (HOM-354), so off CT 103 its four checks are SKIP, on CT 103 FAIL."""

    NAMES = ("ha-admin odczyt", "ha-admin poza listą", "ha-admin dozwolone", "ha webhook poza listą")

    def rows(self, ip):
        checks = [c for c in smoke.STACKS["bramka"] if c[0] in self.NAMES]
        refused = urllib.error.URLError(ConnectionRefusedError())
        with mock.patch.dict(smoke.STACKS, {"bramka": checks}), \
             mock.patch.object(smoke, "own_ip", return_value=ip), \
             mock.patch.object(smoke, "bramka_auth", return_value={}), \
             mock.patch("urllib.request.OpenerDirector.open", side_effect=refused) as sent:
            return smoke.run(["bramka"]), sent

    def test_off_ct103_is_skip_and_sends_nothing(self):
        # A1
        rows, sent = self.rows("192.168.51.16")
        self.assertEqual([r["result"] for r in rows], ["SKIP"] * 4, rows)
        self.assertTrue(all("tylko z CT 103" in r["detail"] for r in rows), rows)
        sent.assert_not_called()

    def test_refused_connection_on_ct103_stays_fail(self):
        # A2
        rows, _ = self.rows(smoke.CT103_IP)
        self.assertEqual([r["result"] for r in rows], ["FAIL"] * 4, rows)


class Logowanie(unittest.TestCase):
    """HOM-642 / HOM-1942: login tests of the agent-e2e accounts, straight over the LAN."""
    PW = "S3ntinel-haslo-642"
    APPS = ("firefly-iii", "langfuse", "paperless", "immich")
    WHO = "agent-e2e@lab.home"

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        p = mock.patch.object(smoke, "TOKEN_DIR", self.tmp.name)
        p.start()
        self.addCleanup(p.stop)
        self.calls = []

    def passwords(self, pw=None):
        os.makedirs(os.path.join(self.tmp.name, "e2e"), exist_ok=True)
        for app in self.APPS:
            with open(os.path.join(self.tmp.name, "e2e", f"{app}.haslo"), "w") as f:
                f.write((pw or self.PW) + "\n")

    def fake(self, url, headers=None, limit=65536, method="GET", data=None, cookies=None):
        """The four apps as seen from CT 103; a wrong password is refused the way each app does."""
        u = urllib.parse.urlsplit(url)
        self.calls.append((method, f"{u.port}{u.path}"))
        sent = (data or b"").decode() + str(headers or {})
        ok = urllib.parse.quote(self.PW) in sent or self.PW in sent or \
            base64.b64encode(f"agent-e2e:{self.PW}".encode()).decode() in sent
        key = (method, u.port, u.path)
        if key == ("GET", 8100, "/login"):
            cookies["firefly_iii_session"] = "s"
            return 200, {}, b'<input type="hidden" name="_token" value="T1"><input name="password">'
        if key == ("POST", 8100, "/login"):
            return 302, {"Location": f"http://{smoke.APPS}:8100" if ok else f"http://{smoke.APPS}:8100/login"}, b""
        if key == ("GET", 8100, "/"):
            return 302, {"Location": f"http://{smoke.APPS}:8100/new-user"}, b""
        if key == ("GET", 8100, "/new-user"):
            return 200, {}, f"<p>{self.WHO}</p>".encode()
        if key == ("GET", 3000, "/api/auth/csrf"):
            cookies["next-auth.csrf-token"] = "c"
            return 200, {}, b'{"csrfToken": "c1"}'
        if key == ("POST", 3000, "/api/auth/callback/credentials"):
            if not ok:
                return 401, {}, b'{"url": "/auth/error"}'
            cookies["next-auth.session-token"] = "jwt"
            return 200, {}, b'{"url": "/"}'
        if key == ("GET", 3000, "/api/auth/session"):
            user = {"email": self.WHO, "organizations": [{"name": "Homelab", "projects": [{"name": "Agenci"}]}]}
            return 200, {}, json.dumps({"user": user} if "next-auth.session-token" in cookies else {}).encode()
        if key == ("GET", 8000, "/api/ui_settings/"):
            return (200, {}, b'{"user": {"username": "agent-e2e"}}') if ok else (401, {}, b"{}")
        if key == ("POST", 2283, "/api/auth/login"):
            if json.loads(data).get("email") != self.WHO:  # Immich logs in by email only (review C1, #1536)
                return 400, {}, b'{"message": ["email must be an email"]}'
            return (201, {}, json.dumps({"accessToken": "at", "userEmail": self.WHO}).encode()) if ok else (401, {}, b"{}")
        if key == ("GET", 2283, "/api/users/me"):
            return 200, {}, json.dumps({"email": self.WHO}).encode()
        if key == ("POST", 2283, "/api/auth/logout"):
            return 200, {}, b'{"successful": true}'
        return 404, {}, b""

    def run_stack(self):
        with mock.patch.object(smoke, "http", self.fake):
            return {r["check"]: r for r in smoke.run(["logowanie"])}

    def test_a2_login_sends_only_login_and_reads(self):
        """A2: one login request per app, the rest GET; never another path."""
        self.passwords()
        got = self.run_stack()
        for app in self.APPS:
            self.assertEqual(got[app]["result"], "PASS", got[app])
        self.assertEqual(self.calls, [
            ("GET", "8100/login"), ("POST", "8100/login"), ("GET", "8100/"), ("GET", "8100/new-user"),
            # Immich has no stateless login: the session it opens is closed again
            ("POST", "2283/api/auth/login"), ("GET", "2283/api/users/me"), ("POST", "2283/api/auth/logout"),
            ("GET", "3000/api/auth/csrf"), ("POST", "3000/api/auth/callback/credentials"),
            ("GET", "3000/api/auth/session"),
            ("GET", "8000/api/ui_settings/")])

    def test_a2_wrong_password_fails(self):
        self.passwords("zle-haslo")
        got = self.run_stack()
        for app in self.APPS:
            self.assertEqual(got[app]["result"], "FAIL", got[app])

    def test_a3_password_never_in_results_report_or_tile(self):
        """A3: neither the password nor its Basic form reaches any output, on PASS or FAIL."""
        import contextlib
        import io
        secrets = (self.PW, urllib.parse.quote(self.PW), base64.b64encode(f"agent-e2e:{self.PW}".encode()).decode())
        for pw in (None, "zle-haslo"):
            self.passwords(pw)
            path = os.path.join(self.tmp.name, "smoke.json")
            out = io.StringIO()
            with mock.patch.object(smoke, "http", self.fake), contextlib.redirect_stdout(out):
                smoke.main(["logowanie", "--zapisz", path])
            with open(path, encoding="utf-8") as f:
                text = out.getvalue() + f.read()
            self.assertIn("logowanie", text)
            for s in secrets:
                self.assertNotIn(s, text)

    def test_a5_missing_password_or_closed_port_skips(self):
        """A5: no password file → SKIP without a request; port refused (103.fw REJECT) → SKIP."""
        got = self.run_stack()
        self.assertEqual(self.calls, [])
        self.assertEqual({got[a]["result"] for a in self.APPS}, {"SKIP"})
        self.passwords()
        with mock.patch("urllib.request.OpenerDirector.open", side_effect=ConnectionRefusedError(111, "refused")):
            got = {r["check"]: r for r in smoke.run(["logowanie"])}
        for app in self.APPS:
            self.assertEqual(got[app]["result"], "SKIP", got[app])
            self.assertIn("zapor", got[app]["detail"])

    def test_a5_other_apps_skip_with_reason(self):
        """A1 of HOM-1942: the six apps behind the closed firewall are SKIP rows with the reason."""
        got = self.run_stack()
        others = {c for c in got if c not in self.APPS}
        self.assertEqual(others, {"pve", "jellyfin", "navidrome", "filebrowser", "grafana-zdrowie", "beszel"})
        for app in others:
            self.assertEqual(got[app]["result"], "SKIP")
            self.assertIn("zapor", got[app]["detail"])

    def test_a5_logowanie_is_never_deployed(self):
        """A5: wdroz.py runs smoke only for a deployed stack, so `logowanie` must never be one."""
        import tomllib
        import e2e
        policy = os.path.join(smoke.HERE, *[".."] * 5, ".ai", "platform", "services", "pve-op", "kod", "policy.toml")
        with open(policy, "rb") as f:
            p = tomllib.load(f)
        self.assertIn("logowanie", sorted(smoke.STACKS))
        self.assertNotIn("logowanie", set(p["apps"]["stacks"]) | set(p["deploy"]["components"]))
        self.assertNotIn("logowanie", smoke.MODULY)
        self.assertNotIn("logowanie", e2e.STOSY)


class ExceptionUnits(unittest.TestCase):
    """HOM-2018: units outside policy.toml. Each check FAILs on a named fault and SKIPs a dead host."""

    def setUp(self):
        for name, value in (("config", {}), ("in_backup_window", False), ("own_ip", smoke.CT103_IP)):
            patcher = mock.patch.object(smoke, name, return_value=value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def ssh_result(self, stack, rc, out="", err=""):
        """(commands sent, result of the only row)."""
        calls = []

        def fake(args, **kw):
            calls.append(args)
            return mock.Mock(returncode=rc, stdout=out, stderr=err)
        with mock.patch.object(smoke.subprocess, "run", fake):
            (row,) = smoke.run([stack])
        return calls, row["result"]

    def test_pve_op_help(self):
        ok = "Deploy components: update-report, glances"
        self.assertEqual(self.ssh_result("pve-op", 0, ok), ([["ssh", "pve-op", "help"]], "PASS"))
        for rc, out, err in ((3, "pve-op disabled (/etc/pve-op/disabled)", ""),
                             (0, "Linux pve 6.17 a shell banner", ""),
                             (255, "", "pve-agent@192.168.51.10: Permission denied (publickey).")):
            self.assertEqual(self.ssh_result("pve-op", rc, out, err)[1], "FAIL", out + err)
        self.assertEqual(self.ssh_result("pve-op", 255, "", "connect to host: No route to host")[1], "SKIP")

    def test_claude_gate_unit(self):
        self.assertIn("claude-gate.service", policy()["targets"]["pve"]["read_units"])
        self.assertEqual(self.ssh_result("claude-gate", 0, "   Active: active (running) since x"),
                         ([["ssh", "pve-op", "status pve claude-gate.service"]], "PASS"))
        self.assertEqual(self.ssh_result("claude-gate", 3, "   Active: failed (Result: exit-code)")[1], "FAIL")
        self.assertEqual(self.ssh_result("claude-gate", 255, "", "No route to host")[1], "SKIP")

    def test_claude_code_managed_settings(self):
        with tempfile.TemporaryDirectory() as d:
            etc, repo = os.path.join(d, "etc"), os.path.join(d, "repo")

            def put(where, text):
                os.makedirs(where, exist_ok=True)
                with open(os.path.join(where, "x.json"), "w", encoding="utf-8") as f:
                    f.write(text)

            def result():
                with mock.patch.dict(smoke.STACKS, {"x": [("x", smoke.ustawienia_zarzadzane("x.json", etc, repo))]}):
                    return smoke.run(["x"])[0]["result"]
            put(repo, "{}")
            self.assertEqual(result(), "FAIL", "not installed")
            put(etc, "{}")
            self.assertEqual(result(), "PASS")
            put(etc, '{"old": 1}')
            self.assertEqual(result(), "FAIL", "differs from main")
            put(etc, "{}")
            os.remove(os.path.join(repo, "x.json"))
            self.assertEqual(result(), "FAIL", "no reference: a silent SKIP would hide the lost control")
            with mock.patch.object(smoke, "own_ip", return_value="192.168.51.16"):
                self.assertEqual(result(), "SKIP")

    def test_claude_code_rows_name_files_of_the_repo(self):
        root = os.path.join(smoke.HERE, *[".."] * 5)
        kod = os.path.join(root, smoke.CLAUDE_CODE_REPO.split("/main-ro/")[1])
        rows = [n.removeprefix("103 ") for n, _ in smoke.STACKS["claude-code"]]
        self.assertEqual(rows, ["managed-settings.json", "managed-settings.d/10-wspolne.json"])
        for name in rows:
            self.assertTrue(os.path.isfile(os.path.join(kod, name)), name)

    def firewall(self, *answering):
        def connect(addr, timeout=None):
            if addr[1] not in answering:
                raise ConnectionRefusedError(111, "refused")
            return mock.MagicMock()
        with mock.patch.object(smoke.socket, "create_connection", connect):
            return smoke.run(["zapora-agentow"])[0]["result"]

    def test_firewall_tells_a_closed_port_from_a_dead_host(self):
        self.assertEqual(self.firewall(22), "PASS")
        self.assertEqual(self.firewall(22, 8006), "FAIL")
        self.assertEqual(self.firewall(8006), "FAIL", "an open forbidden port is a FAIL on its own")
        self.assertEqual(self.firewall(), "SKIP")
        with mock.patch.object(smoke, "own_ip", return_value="192.168.51.16"):
            self.assertEqual(self.firewall(22, 8006), "SKIP")

    def test_firewall_doors_agree_with_the_full_probe_list(self):
        import zapora
        doors = {want: {(h, p) for h, p, _ in zapora.EXPECT[smoke.CT103_IP][want]} for want in ("open", "closed")}
        self.assertIn((smoke.ZAPORA_HOST, smoke.ZAPORA_OTWARTY), doors["open"])
        self.assertIn((smoke.ZAPORA_HOST, smoke.ZAPORA_ZAMKNIETY), doors["closed"])

    def test_never_deployed(self):
        """wdroz.py runs smoke for deployed names only, so a red row here never rolls anything back."""
        p = policy()
        names = {"pve-op", "claude-gate", "claude-code", "zapora-agentow"}
        self.assertLessEqual(names, set(smoke.STACKS))
        self.assertFalse(names & (set(p["apps"]["stacks"]) | set(p["deploy"]["components"]) | set(smoke.MODULY)))


class SladPracy(unittest.TestCase):
    """HOM-2017 A2: the last-run checks of the units pve-op does not deploy."""
    STACKS = {"ledger": {"type": "BACKUP_STEP_DONE", "source": "zdarzenia-hostow", "data": {}},
              "higiena": {"type": "factory.hygiene.reported", "source": "higiena", "data": {}},
              "linear": {"type": "planning.tracker.tidied", "source": "linear", "data": {}},
              "triaz": {"type": "execution.orca_run.finished", "source": "zdarzenia-hostow",
                        "data": {"workflow": "linear-triaz"}},
              "agent-eval": {"type": "execution.orca_run.finished", "source": "zdarzenia-hostow",
                             "data": {"workflow": "agent-eval"}}}

    def result(self, stack, *events, ip=smoke.CT103_IP, tail=""):
        """The row of `stack` over a ledger of (event, age in days); None instead of events = no file."""
        now = smoke.dt.datetime.now(smoke.dt.timezone.utc)
        with tempfile.TemporaryDirectory() as home:
            if events != (None,):
                path = os.path.join(home, ".local", "state", "homelab")
                os.makedirs(path)
                with open(os.path.join(path, "zdarzenia.jsonl"), "w", encoding="utf-8") as f:
                    for e, age in events:
                        f.write(json.dumps({**e, "ts": (now - smoke.dt.timedelta(days=age)).isoformat()}) + "\n")
                    f.write(tail)
            with mock.patch.dict(os.environ, {"HOME": home, "USERPROFILE": home}), \
                    mock.patch.object(smoke, "own_ip", return_value=ip):
                (row,) = smoke.run([stack])
        return row["result"], row["detail"]

    def test_fresh_event_passes_and_survives_a_two_day_outage(self):
        for stack, event in self.STACKS.items():
            with self.subTest(stack):
                self.assertEqual(self.result(stack, (event, 20), (event, 2.5), tail='{"ts": "20')[0], "PASS")

    def test_stale_event_fails(self):
        for stack, event in self.STACKS.items():
            with self.subTest(stack):
                result, detail = self.result(stack, (event, 17))
                self.assertEqual(result, "FAIL")
                self.assertIn("sprzed 17.0 dnia", detail)

    def test_other_events_do_not_count(self):
        failed = {**self.STACKS["triaz"], "type": "execution.orca_run.failed"}
        started = {**self.STACKS["agent-eval"], "type": "execution.orca_run.started"}
        rfc = {**self.STACKS["agent-eval"], "data": {"workflow": "agent-eval-rfc"}}
        for stack, event in (("triaz", failed), ("agent-eval", started), ("agent-eval", rfc),
                             ("ledger", self.STACKS["higiena"])):
            with self.subTest(stack, event=event):
                result, detail = self.result(stack, (event, 0.1))
                self.assertEqual(result, "FAIL")
                self.assertIn("brak zdarzenia", detail)

    def test_missing_ledger_fails_in_ct103_and_skips_elsewhere(self):
        for stack in self.STACKS:
            with self.subTest(stack):
                self.assertEqual(self.result(stack, None)[0], "FAIL")
                self.assertEqual(self.result(stack, None, ip="192.168.51.25")[0], "SKIP")


if __name__ == "__main__":
    unittest.main()
