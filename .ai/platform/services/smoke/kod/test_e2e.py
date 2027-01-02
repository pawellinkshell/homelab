#!/usr/bin/env python3
"""Tests for .ai/platform/services/smoke/kod/e2e.py (HOM-234). Run: python3 .ai/platform/services/smoke/kod/test_e2e.py"""
import io
import json
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import e2e  # noqa: E402
import smoke  # noqa: E402


# browser_evaluate result as Playwright MCP prints it: a JSON string, newlines escaped.
GATE_403 = ('### Result\n"POST 403 Bramka podglądu: tylko odczyt (POST zablokowane)\\n'
            'PUT 403 Bramka podglądu: przeglądarka agentów sięga tylko bramki\\n'
            'DELETE 403 Bramka podglądu: przeglądarka agentów sięga tylko bramki"\n')


class FakeClient:
    """Answers browser_navigate / browser_snapshot from a dict url -> (snapshot, is_error)."""

    def __init__(self, pages, console="", network=None, evaluate=None):
        self.pages, self.url, self.calls = pages, None, []
        self.console, self.network = console, network
        self.evaluate = GATE_403 if evaluate is None else evaluate

    def call(self, tool, args=None):
        self.calls.append(tool)
        if tool == "browser_console_messages":
            return self.console, False
        if tool == "browser_network_requests":
            if self.network is None:  # the page's own request, as Playwright MCP lists it
                return f"1. [GET] {self.url} => [200] OK\n", False
            return self.network, False
        if tool == "browser_evaluate":
            return self.evaluate, False
        if tool == "browser_navigate":
            self.url = args["url"]
            snap, err = self.pages[self.url]
            return (f"### Error\n{snap}", True) if err else ("### Page\n- Page URL: x", False)
        if tool == "browser_snapshot":
            return self.pages[self.url][0], False
        raise AssertionError(tool)


def run_with(pages, check):
    # a page that never gets its content is still asked again, for 0.05 s instead of RENDER_WAIT
    with mock.patch.object(e2e, "client", return_value=FakeClient(pages)), \
            mock.patch.object(e2e, "RENDER_WAIT", 0.05), mock.patch.object(e2e.time, "sleep"):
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


PANEL = "http://192.168.51.25:8207/"
PANEL_SNAP = "- Page Title: Homelab Pawła\n- heading \"Infrastruktura\""


def panel_with(console="", network=None):
    fake = FakeClient({PANEL: (PANEL_SNAP, False)}, console, network)
    with mock.patch.object(e2e, "client", return_value=fake):
        return e2e.strona("panel")()


class PageErrors(unittest.TestCase):
    """HOM-561: console errors and failed/5xx requests of the page's own origin fail it."""

    def test_sandbox_errors_of_other_origins_pass(self):
        # Seen live on the panel 2026-11-25: CDN icons and other LAN hosts outside the gate.
        console = (
            "### Result\nTotal messages: 3 (Errors: 3, Warnings: 0)\n\n"
            "[ERROR] Failed to load resource: net::ERR_TUNNEL_CONNECTION_FAILED @ "
            "https://cdn.jsdelivr.net/npm/@mdi/svg@7.4.47/svg/server.svg:1\n"
            "[ERROR] Access to fetch at 'http://192.168.51.26:8080/api/summary' from origin "
            "'http://192.168.51.25:8207' has been blocked by CORS policy: No header. "
            "@ http://192.168.51.25:8207/:1\n"
            "[ERROR] Failed to load resource: net::ERR_FAILED @ http://192.168.51.26:8080/api/summary:1\n")
        network = ("### Result\n81. [GET] http://192.168.51.25:8207/ => [200] OK\n"
                   "145. [GET] http://192.168.51.26:8080/api/summary => [FAILED] net::ERR_FAILED\n")
        self.assertIn("Homelab Pawła", panel_with(console, network))

    def test_own_js_error_fails(self):
        console = ("[ERROR] TypeError: Cannot read properties of undefined @ "
                   "http://192.168.51.25:8207/_next/static/chunks/main.js:1\n")
        with self.assertRaisesRegex(smoke.Fail, "konsola: TypeError"):
            panel_with(console=console)

    def test_error_without_url_fails(self):
        with self.assertRaisesRegex(smoke.Fail, "konsola: Uncaught"):
            panel_with(console="[ERROR] Uncaught ReferenceError: x is not defined\n")

    def test_4xx_abort_and_permissions_policy_pass(self):
        console = ("[ERROR] Failed to load resource: the server responded with a status of 401 () "
                   "@ http://192.168.51.25:8207/api/me:1\n"
                   "[ERROR] Failed to load resource: net::ERR_ABORTED @ http://192.168.51.25:8207/x:1\n"
                   "[ERROR] Permissions policy violation: unload is not allowed in this document. "
                   "@ http://192.168.51.25:8207/ext-all.js:1\n")
        network = ("3. [GET] http://192.168.51.25:8207/api/me => [401] Unauthorized\n"
                   "4. [GET] http://192.168.51.25:8207/x => [FAILED] net::ERR_ABORTED\n")
        self.assertIn("Homelab Pawła", panel_with(console, network))

    def test_error_logged_without_message_passes(self):
        # HOM-1342: Navidrome's login page logs console.error(undefined), seen live 2026-12-09.
        console = "[ERROR] undefined @ http://192.168.51.25:8207/app/assets/index-7wbOXZOY.js:33\n"
        self.assertIn("Homelab Pawła", panel_with(console=console))
        with self.assertRaisesRegex(smoke.Fail, "konsola: undefined is not a function"):
            panel_with(console="[ERROR] undefined is not a function @ http://192.168.51.25:8207/a.js:1\n")

    def test_own_5xx_or_failed_request_fails(self):
        for line in ("7. [GET] http://192.168.51.25:8207/api/services => [502] Bad Gateway",
                     "8. [GET] http://192.168.51.25:8207/app.js => [FAILED] net::ERR_EMPTY_RESPONSE"):
            with self.subTest(line=line), self.assertRaisesRegex(smoke.Fail, "zapytanie /"):
                panel_with(network=line + "\n")

    def test_unknown_network_format_fails(self):
        """Without one own-origin line the parser no longer understands the list: never a silent pass."""
        with self.assertRaisesRegex(smoke.Fail, "zmieniony format"):
            panel_with(network="1 GET http://192.168.51.25:8207/ 200\n")

    def test_many_problems_are_shortened(self):
        network = "".join(f"{i}. [GET] http://192.168.51.25:8207/a{i} => [500] Error\n" for i in range(5))
        with self.assertRaisesRegex(smoke.Fail, r"\(\+2\)$"):
            panel_with(network=network)


class Stosy(unittest.TestCase):
    def test_every_stack_label_is_a_check(self):
        labels = {label for label, _ in e2e.STACKS["przegladarka"]}
        for stack, names in e2e.STOSY.items():
            self.assertTrue(names and set(names) <= labels, stack)
            self.assertNotIn(stack, e2e.BEZ_E2E)

    def test_run_stos_uses_stack_name_and_prefix(self):
        before = smoke.STACKS
        fake = FakeClient({PANEL: (PANEL_SNAP, False)})
        with mock.patch.object(e2e, "client", return_value=fake), \
                mock.patch.object(e2e, "close_client"):
            res = e2e.run_stos("homepage")
        self.assertIs(smoke.STACKS, before)
        self.assertEqual([(r["stack"], r["check"], r["result"]) for r in res],
                         [("homepage", "e2e panel strona", "PASS")])
        self.assertIn("zapis → 403", res[0]["detail"])

    def test_stack_without_pages_runs_nothing(self):
        with mock.patch.object(e2e, "client") as c:
            self.assertEqual(e2e.run_stos("beets"), [])
        c.assert_not_called()

    def test_missing_gate_token_is_skip_not_crash(self):
        """Review of #672 (C1): smoke.token raises Skip, which must not escape into wdroz.py."""
        with mock.patch.object(e2e, "client", side_effect=smoke.Skip("brak tokenu")):
            res = e2e.run_stos("homepage")
        self.assertEqual([r["result"] for r in res], ["SKIP"])

    def test_browser_down_is_skip_not_fail(self):
        with mock.patch.object(e2e, "client", side_effect=smoke.Fail("MCP: brak połączenia")):
            res = e2e.run_stos("bramka")
        self.assertEqual({r["result"] for r in res}, {"SKIP"})
        self.assertEqual(len(res), 1 + len(e2e.ZAKAZANE))

    def test_cli_stack_without_pages_exits_0(self):
        with mock.patch("sys.stdout", new_callable=io.StringIO) as out:
            self.assertEqual(e2e.main(["--stos", "beets"]), 0)
        self.assertIn("brak testów e2e", out.getvalue())


class Zapis(unittest.TestCase):
    def run_strona(self, evaluate):
        fake = FakeClient({PANEL: (PANEL_SNAP, False)}, evaluate=evaluate)
        with mock.patch.object(e2e, "client", return_value=fake):
            return e2e.strona("panel")(), fake

    def test_gate_403_on_every_method_passes(self):
        res, fake = self.run_strona(None)
        self.assertIn("zapis → 403", res)
        self.assertIn("browser_evaluate", fake.calls)

    def test_write_let_through_or_403_from_app_fails(self):
        bad = ['### Result\n"POST 404 Not found\\nPUT 403 Bramka podglądu: x\\nDELETE 403 Bramka podglądu: x"',
               '### Result\n"POST 403 Forbidden\\nPUT 403 Forbidden\\nDELETE 403 Forbidden"',
               '### Result\n"POST 200 {}\\nPUT 200 {}\\nDELETE 200 {}"',
               '### Result\n"POST ERR TypeError: Failed to fetch"',
               '### Result\n"nic"']
        for reply in bad:
            with self.subTest(reply=reply), self.assertRaises(smoke.Fail):
                self.run_strona(reply)

    def test_new_port_write_needs_gate_403(self):
        # HOM-620: a start page on a new port passes only when POST/PUT/DELETE got the gate's 403.
        for name in sorted(e2e.NOWE_PORTY & set(e2e.ZAPIS)):
            url = e2e.STRONY[name][0]
            snap = "- Page Title: Navidrome Jellyfin Poczta Pocket ID Wiedza Firefly Spliit Grafana " \
                   "FileBrowser Power Tools Langfuse"
            for reply, ok in ((None, True), ('### Result\n"POST 200 {}\\nPUT 200 {}\\nDELETE 200 {}"', False)):
                fake = FakeClient({url: (snap, False)}, evaluate=reply)
                with self.subTest(name=name, ok=ok), mock.patch.object(e2e, "client", return_value=fake):
                    if ok:
                        self.assertIn("zapis → 403", e2e.strona(name)())
                    else:
                        self.assertRaises(smoke.Fail, e2e.strona(name))

    def test_new_port_before_gate_deploy_skips(self):
        # The :8299 proxy refuses a port the deployed gate does not know yet: SKIP, never a rollback.
        url = e2e.STRONY["navidrome"][0]
        snap = "Bramka podglądu: przeglądarka agentów sięga tylko bramki (http://192.168.51.25:8200–8204, 8207)"
        with self.assertRaises(smoke.Skip):
            run_with({url: (snap, False), url + "login": (snap, False)}, e2e.strona("navidrome"))
        with self.assertRaises(smoke.Fail):
            run_with({e2e.STRONY["panel"][0]: (snap, False)}, e2e.strona("panel"))

    def test_start_page_redirected_past_the_gate_falls_back_to_login(self):
        # HOM-1485: / redirects to the app's own address, which the gate refuses; /login stays behind it.
        url = e2e.STRONY["navidrome"][0]
        refused = "Bramka podglądu: przeglądarka agentów sięga tylko bramki (...)"
        fake = FakeClient({url: (refused, False), url + "login": ("- Page Title: Navidrome Login", False)})
        with mock.patch.object(e2e, "client", return_value=fake):
            self.assertIn("zapis → 403", e2e.strona("navidrome")())

    def test_gate_health_page_has_no_probe(self):
        self.assertNotIn("bramka", e2e.ZAPIS)
        self.assertEqual(set(e2e.ZAPIS), set(e2e.STRONY) - {"bramka", "wiedza"})
        url = e2e.STRONY["bramka"][0]
        fake = FakeClient({url: ("- text: ok", False)}, evaluate="### Result\n\"nic\"")
        with mock.patch.object(e2e, "client", return_value=fake):
            self.assertNotIn("zapis", e2e.strona("bramka")())
        self.assertNotIn("browser_evaluate", fake.calls)


class Blocked(unittest.TestCase):
    def test_app_address_past_the_gate_is_an_escape(self):
        # HOM-1485: an app on CT 101 redirects / to its own address; the browser must never open it.
        self.assertEqual(e2e.ZAKAZANE["aplikacja CT 101 poza bramką"], f"http://{smoke.APPS}:8100/login")

    def test_https_escape_runs_last(self):
        # after the HTTPS tunnel failure every navigation is interrupted by chrome-error://, even about:blank
        self.assertEqual(list(e2e.ZAKAZANE)[-1], "HTTPS")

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
            self.assertRegex(url, r"^http://192\.168\.51\.25:82(0[0-47-9]|1[0-8])/")

    def test_new_ports_are_stacks_with_write_probe(self):
        # HOM-620: each of the 10 start pages is the e2e check of its own stack, with the write probe.
        self.assertEqual(len(e2e.NOWE_PORTY), 10)
        for name in e2e.NOWE_PORTY:
            self.assertEqual(e2e.STOSY[name], [f"{name} strona"])
            # HOM-1342: wiedza's CSP (default-src 'none') makes the browser refuse any fetch
            self.assertEqual(name in e2e.ZAPIS, name != "wiedza")
            self.assertNotIn(name, e2e.BEZ_E2E)
        ports = [e2e.STRONY[n][0].rsplit(":", 1)[1] for n in e2e.STRONY]
        self.assertEqual(len(ports), len(set(ports)), "dwie strony na jednym porcie")



class Console(unittest.TestCase):
    def test_grafana_openfeature_error_is_ignored(self):
        self.assertTrue(e2e.CONSOLE_IGNORED.search("[ERROR] Failed to initialize OpenFeature provider X"))
        self.assertFalse(e2e.CONSOLE_IGNORED.search("[ERROR] Failed to load the dashboard"))
        self.assertTrue(e2e.CONSOLE_IGNORED.search(
            '[ERROR] Error starting auth flow SyntaxError: Unexpected token, "Bramka pod"... is not valid JSON'))


class Budget(unittest.TestCase):
    def test_exhausted_budget_fails_instead_of_hanging(self):
        with mock.patch.object(e2e, "_client", object()), \
                mock.patch.object(e2e, "_started", 0), \
                mock.patch.object(e2e.time, "monotonic", return_value=e2e.BUDGET + 1):
            with self.assertRaises(smoke.Fail):
                e2e.client()


if __name__ == "__main__":
    unittest.main()
