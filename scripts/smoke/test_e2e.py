#!/usr/bin/env python3
"""Tests for scripts/smoke/e2e.py (HOM-234). Run: python3 scripts/smoke/test_e2e.py"""
import json
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import e2e  # noqa: E402
import smoke  # noqa: E402


class FakeClient:
    """Answers browser_navigate / browser_snapshot from a dict url -> (snapshot, is_error)."""

    def __init__(self, pages):
        self.pages, self.url, self.calls = pages, None, []

    def call(self, tool, args=None):
        self.calls.append(tool)
        if tool == "browser_navigate":
            self.url = args["url"]
            snap, err = self.pages[self.url]
            return (f"### Error\n{snap}", True) if err else ("### Page\n- Page URL: x", False)
        if tool == "browser_snapshot":
            return self.pages[self.url][0], False
        raise AssertionError(tool)


def run_with(pages, check):
    with mock.patch.object(e2e, "client", return_value=FakeClient(pages)):
        return check()


class Replies(unittest.TestCase):
    def test_json_body(self):
        body = json.dumps({"jsonrpc": "2.0", "id": 3, "result": {"ok": 1}})
        self.assertEqual(e2e.find_reply(body, 3)["result"], {"ok": 1})
        self.assertIsNone(e2e.find_reply(body, 4))

    def test_sse_stream_picks_matching_id(self):
        body = ("event: message\ndata: {\"jsonrpc\":\"2.0\",\"method\":\"notifications/x\"}\n\n"
                "event: message\ndata: {\"jsonrpc\":\"2.0\",\"id\":2,\"result\":{\"a\":1}}\n\n")
        self.assertEqual(e2e.find_reply(body, 2)["result"], {"a": 1})

    def test_garbage_is_no_reply(self):
        self.assertIsNone(e2e.find_reply("data: not json\n\n", 1))
        self.assertIsNone(e2e.find_reply("", 1))


class Pages(unittest.TestCase):
    def test_expected_element_passes(self):
        url = e2e.STRONY["paperless"][0]
        snap = "- Page Title: Paperless-ngx sign in\n- button \"Sign in\""
        self.assertIn("Paperless-ngx sign in", run_with({url: (snap, False)}, e2e.strona("paperless")))

    def test_missing_element_fails(self):
        url = e2e.STRONY["pve"][0]
        with self.assertRaises(smoke.Fail):
            run_with({url: ("- Page Title: Something else", False)}, e2e.strona("pve"))

    def test_gate_without_credential_skips(self):
        url = e2e.STRONY["immich"][0]
        snap = "Bramka podglądu: brak danych logowania do usługi"
        with self.assertRaises(smoke.Skip):
            run_with({url: (snap, False)}, e2e.strona("immich"))

    def test_gate_refusal_fails_even_if_pattern_matches(self):
        url = e2e.STRONY["homeassistant"][0]
        snap = "Bramka podglądu: tylko odczyt (GET zablokowane) Home Assistant"
        with self.assertRaises(smoke.Fail):
            run_with({url: (snap, False)}, e2e.strona("homeassistant"))

    def test_client_side_app_is_snapshotted_again_until_rendered(self):
        # HOM-310: Immich renders after load; the first snapshot is an empty tree.
        url = e2e.STRONY["immich"][0]
        empty = "### Page\n- Page URL: x\n### Snapshot\n```yaml\n\n```"
        rendered = "### Page\n- Page Title: Login - Immich\n### Snapshot\n```yaml\n- heading \"Login\"\n```"
        fake = FakeClient({url: (rendered, False)})
        snaps = iter([empty, empty, rendered])
        fake_call = fake.call
        fake.call = lambda tool, args=None: (next(snaps), False) if tool == "browser_snapshot" \
            else fake_call(tool, args)
        with mock.patch.object(e2e.time, "sleep"), mock.patch.object(e2e, "client", return_value=fake):
            self.assertIn("Login - Immich", e2e.strona("immich")())

    def test_empty_snapshot(self):
        self.assertTrue(e2e.empty_snapshot("```yaml\n\n```"))
        self.assertFalse(e2e.empty_snapshot("```yaml\n- generic [ref=e3]\n```"))
        self.assertFalse(e2e.empty_snapshot("Bramka podglądu: brak danych logowania do usługi"))

    def test_navigation_error_fails(self):
        url = e2e.STRONY["bramka"][0]
        with self.assertRaises(smoke.Fail):
            run_with({url: ("net::ERR_TIMED_OUT ok", True)}, e2e.strona("bramka"))


class Blocked(unittest.TestCase):
    def test_gate_refusal_passes(self):
        url = e2e.ZAKAZANE["internet"]
        snap = "Bramka podglądu: przeglądarka agentów sięga tylko bramki (...)"
        self.assertEqual(run_with({url: (snap, False)}, e2e.zakazane("internet")), "odmowa bramki")

    def test_tunnel_failure_passes(self):
        url = e2e.ZAKAZANE["HTTPS"]
        res = run_with({url: ("page.goto: net::ERR_TUNNEL_CONNECTION_FAILED", True)}, e2e.zakazane("HTTPS"))
        self.assertIn("ERR_TUNNEL_CONNECTION_FAILED", res)

    def test_page_outside_gate_fails(self):
        url = e2e.ZAKAZANE["LAN poza bramką"]
        with self.assertRaises(smoke.Fail):
            run_with({url: ("- heading \"Homepage\"", False)}, e2e.zakazane("LAN poza bramką"))

    def test_other_error_fails(self):
        url = e2e.ZAKAZANE["internet"]
        with self.assertRaises(smoke.Fail):
            run_with({url: ("Target page has been closed", True)}, e2e.zakazane("internet"))


class Run(unittest.TestCase):
    def test_results_use_smoke_format_and_restore_stacks(self):
        before = smoke.STACKS
        stacks = {"przegladarka": [("a", lambda: "x"), ("b", mock.Mock(side_effect=smoke.Skip("s")))]}
        with mock.patch.object(e2e, "STACKS", stacks):
            res = e2e.run(["przegladarka"])
        self.assertIs(smoke.STACKS, before)
        self.assertEqual([r["result"] for r in res], ["PASS", "SKIP"])
        self.assertTrue(all(r["stack"] == "przegladarka" for r in res))

    def test_every_check_is_listed(self):
        labels = [label for label, _ in e2e.STACKS["przegladarka"]]
        self.assertEqual(len(labels), len(e2e.STRONY) + len(e2e.ZAKAZANE))
        for url, _ in e2e.STRONY.values():
            self.assertRegex(url, r"^http://192\.168\.51\.25:820[0-47]/")



class Budget(unittest.TestCase):
    def test_exhausted_budget_fails_instead_of_hanging(self):
        with mock.patch.object(e2e, "_client", object()), \
                mock.patch.object(e2e, "_started", 0), \
                mock.patch.object(e2e.time, "monotonic", return_value=e2e.BUDGET + 1):
            with self.assertRaises(smoke.Fail):
                e2e.client()


if __name__ == "__main__":
    unittest.main()
