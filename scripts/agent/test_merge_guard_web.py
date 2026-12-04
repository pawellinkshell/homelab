#!/usr/bin/env python3
"""Tests of the read-only merge-guard panel (HOM-813). A local server, no network: the usage
request of claude-usage is answered by a fake urlopen.

python3 scripts/agent/test_merge_guard_web.py
"""
import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
from merge_guard import __main__ as cli  # noqa: E402
from merge_guard import engine, github_reporter, shadow, sources, tryb, web  # noqa: E402
from merge_guard.model import Action, Decision, Facts, Result, Stage, State  # noqa: E402

HEAD = "a" * 40
TOKEN = "sk-ant-oat01-TEST-ONLY-not-a-real-token"
NOW = 1_800_000_000.0
SOON, LATER = "2027-01-15T09:00:00+00:00", "2027-01-20T09:00:00+00:00"
UNIT = os.path.join(sources.ROOT, "deploy", "merge-guard", "merge-guard-ui.service")
REAL_URLOPEN = urllib.request.urlopen


def usage(five=12.0, week=40.0):
    return {"five_hour": {"utilization": five, "resets_at": SOON},
            "seven_day": {"utilization": week, "resets_at": LATER}}


class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = tmp.name
        self.log = os.path.join(self.dir, "state", "decisions.jsonl")
        self.env_file = os.path.join(self.dir, "merge-guard.env")
        # HOM-823: the host's default environment file holds the fuse; no test may read it, so
        # every panel gets the test's own file
        self.host_file = os.path.join(self.dir, "host-merge-guard")
        with open(self.host_file, "w", encoding="utf-8") as f:
            f.write("SHADOW_MODE=all\n")
        for module in (tryb, web):
            patcher = mock.patch.object(module, "ENV_FILE", self.host_file)
            patcher.start()
            self.addCleanup(patcher.stop)
        # HOM-890: CT 103 has a fresh usage.json of the timer; no test may fall back to it
        self.usage_file = os.path.join(self.dir, "claude-usage", "usage.json")
        patcher = mock.patch.object(web, "USAGE_FILE", self.usage_file)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.now = NOW
        self.answer = usage()   # what the usage endpoint says; an Exception is raised
        self.asked = []         # the Authorization header of every usage request

        def urlopen(request, *a, **kw):  # the test's own calls use REAL_URLOPEN
            if request.full_url != "https://api.anthropic.com/api/oauth/usage":
                raise AssertionError("an unexpected outside call: " + request.full_url)
            self.asked.append(request.get_header("Authorization"))
            if isinstance(self.answer, Exception):
                raise self.answer
            return io.BytesIO(json.dumps(self.answer).encode())

        patch = mock.patch("urllib.request.urlopen", urlopen)
        patch.start()
        self.addCleanup(patch.stop)

    def write(self, name, content):
        path = os.path.join(self.dir, name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as f:
            if isinstance(content, bytes):
                f.write(content)
            else:
                f.write((content if isinstance(content, str) else json.dumps(content)).encode())
        return path

    def login(self, directory, kind, token=TOKEN, **more):
        """A Claude config directory logged in with a subscription of `kind` (None: not said)."""
        oauth = {"accessToken": token, "refreshToken": token + "-refresh", **more}
        if kind is not None:
            oauth["subscriptionType"] = kind
        self.write(os.path.join(directory, ".credentials.json"), {"claudeAiOauth": oauth})
        return os.path.join(self.dir, directory)

    def account(self, env=None, **kw):
        env = {"HOME": self.dir} if env is None else env
        return web.Account(env, env_file=self.env_file, clock=lambda: self.now, **kw)

    def panel(self, account=None, env=None):
        return web.Panel(self.log, account or self.account(), env or {}, clock=lambda: self.now,
                         env_file=self.env_file)

    def test_the_host_environment_file_never_leaks_in(self):
        """HOM-823: a switch in CT 103's file made this suite fail in etap2."""
        self.assertEqual(self.panel().status()["mode"], "ACTIVE")
        leaky = web.Panel(self.log, self.account(), {}, clock=lambda: self.now)
        self.assertEqual(leaky.status()["mode"], "SHADOW_MODE=all")  # reading the host file

    def logged(self, *records):
        self.write("state/decisions.jsonl", "".join(json.dumps(r) + "\n" for r in records))

    def record(self, pr=1, stage="ci", action="WAIT", status="w_toku", ts="2027-01-15T08:00:00Z",
               **more):
        return {"ts": ts, "mode": "shadow", "pr": pr, "sha": HEAD, "stage": stage,
                "action": action, "statuses": {stage: status}, **more}


class Server(Base):
    def setUp(self):
        super().setUp()
        self.config = self.login("config", "max")
        self.write("merge-guard.env", "CLAUDE_CONFIG_DIR=%s\n" % self.config)
        self.server = web.make_server(self.panel(), "127.0.0.1", 0)
        thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.url = "http://127.0.0.1:%d" % self.server.server_address[1]

    def get(self, path, method="GET"):
        quiet = contextlib.redirect_stderr(io.StringIO())
        request = urllib.request.Request(self.url + path, method=method)
        try:
            with quiet, REAL_URLOPEN(request, timeout=10) as r:
                return r.status, dict(r.headers), r.read()
        except urllib.error.HTTPError as e:
            with e:
                return e.code, dict(e.headers), e.read()

    def status(self):
        code, headers, body = self.get("/api/status")
        self.assertEqual((code, headers["Content-Type"]), (200, "application/json"))
        return json.loads(body)

    def test_main_page(self):
        code, headers, body = self.get("/")
        self.assertEqual((code, headers["Content-Type"]), (200, "text/html; charset=utf-8"))
        page = body.decode()
        for want in ("/api/status", "const REFRESH_MS = 3000", "SHADOW_MODE", "LIVE",
                     'data-filter="FAIL"', 'data-filter="nieznane"', 'data-filter="LIMIT"',
                     "W TOKU", "run_checks", "Ewaluacja"):
            self.assertIn(want, page)
        # nothing from outside, and untrusted text never becomes markup
        for banned in ("<script src", "<link", "@import", "innerHTML", "cdn."):
            self.assertNotIn(banned, page)
        self.assertIn("default-src 'none'", headers["Content-Security-Policy"])

    def test_status_before_the_dispatcher_wrote_anything(self):
        data = self.status()
        self.assertEqual((data["prs"], data["decisions"]), ([], []))
        self.assertEqual((data["mode"], data["fuse"]), ("ACTIVE", False))
        self.assertFalse(data["snapshot"]["available"])
        claude = data["claude"]
        self.assertEqual((claude["plan"], claude["state"], claude["used_pct"], claude["resets_at"]),
                         ("Max", "OK", 12.0, SOON))
        self.assertEqual(claude["seconds_to_reset"], int(sources.epoch(SOON) - NOW))
        self.assertIs(claude["queue"]["held"], False)

    def test_the_token_never_leaves(self):
        for answer in (usage(), ValueError(TOKEN),
                       urllib.error.HTTPError("u", 401, TOKEN, {}, None)):
            self.answer = answer
            self.now += 3600
            code, _, body = self.get("/api/status")
            self.assertEqual(code, 200)
            self.assertNotIn(b"sk-ant", body)

    def test_only_two_paths_and_only_reads(self):
        for path in ("/x", "/panel.html", "/../web.py", "/api/status/..", "//etc/passwd"):
            self.assertEqual(self.get(path)[0], 404, path)
        for method in ("POST", "PUT", "DELETE", "PATCH"):
            self.assertEqual(self.get("/api/status", method)[0], 501, method)
        code, _, body = self.get("/", "HEAD")
        self.assertEqual((code, body), (200, b""))

    def test_a_panel_request_writes_and_starts_nothing(self):
        self.logged(self.record())

        def tree():
            return {os.path.join(b, n): os.path.getmtime(os.path.join(b, n))
                    for b, _, names in os.walk(self.dir) for n in names}

        def forbidden(*a, **kw):
            raise AssertionError("a started process: %r" % (a,))
        before = tree()
        with mock.patch("subprocess.Popen", forbidden), mock.patch("os.system", forbidden):
            self.status()
        self.assertEqual(tree(), before)

    def test_broken_log_is_not_a_500(self):
        good = json.dumps(self.record()).encode()
        for content in (b"", b"\n\n", good[:25], b"\xff\xfe\x00broken\n",
                        b'[1, 2]\n"text"\n{"no": "ts"}\n' + b"[" * 100000 + b"\n"):
            self.write("state/decisions.jsonl", content)
            self.assertEqual(self.status()["decisions"], [], content[:40])
        self.write("state/decisions.jsonl", good + b"\n" + good[:40])  # a cut last line
        self.assertEqual([r["pr"] for r in self.status()["decisions"]], [1])

    def test_log_path_that_is_a_directory(self):
        os.makedirs(self.log)
        self.assertEqual(self.status()["decisions"], [])

    def test_broken_snapshot_is_not_a_500(self):
        for content in ("", "{cut", "[]", '{"prs": {}}', '{"ts": 5, "prs": []}',
                        '{"ts": "2027-01-15T08:00:00Z", "prs": [1, "x"], "hold": "x", "interval": "x"}'):
            self.write("state/state.json", content)
            self.assertEqual(self.status()["prs"], [], content)


class PanelLabels(unittest.TestCase):
    def test_every_stage_status_has_a_label(self):
        # HOM-883: a stage status the panel does not know shows as a raw value; `doradczo` (an
        # advisory Codex FAIL) counts as a done step like PASS
        import re
        from merge_guard.model import Status
        with open(os.path.join(os.path.dirname(web.__file__), "panel.html"), encoding="utf-8") as f:
            html = f.read()
        table = html[html.index("const STATUS = {"):html.index("};", html.index("const STATUS = {"))]
        labels = set(re.findall(r'"([^"]+)": \[', table))
        self.assertLessEqual({s.value for s in Status} | {shadow.NOT_NEEDED}, labels)
        self.assertIn('v === "doradczo"', html)


class Decisions(Base):
    def test_newest_fifty_with_their_time(self):
        self.logged(*[self.record(pr=n) for n in range(1, 61)])
        got = web.read_decisions(self.log)
        self.assertEqual([r["pr"] for r in got], list(range(60, 10, -1)))
        self.assertEqual(got[0]["ts"], "2027-01-15T08:00:00Z")

    def test_only_a_bounded_tail_is_read(self):
        self.logged(*[self.record(pr=n) for n in range(1, 31)])
        size = len(json.dumps(self.record(pr=30)) + "\n")
        self.assertEqual([r["pr"] for r in web.read_decisions(self.log, tail=3 * size)],
                         [30, 29, 28])  # the tail starts exactly at a line
        self.assertEqual([r["pr"] for r in web.read_decisions(self.log, tail=3 * size - 5)],
                         [30, 29])      # and in the middle of one

    def test_filter_states(self):
        for record, want in (
                (self.record(status="FAIL", action="RETURN_FOR_FIX"), "FAIL"),
                (self.record(status="brak", action="ESCALATE", burns_round=True), "FAIL"),
                (self.record(status="nieznane_1", action="RETRY"), "nieznane"),
                (self.record(status="nieznane_2", action="ESCALATE"), "nieznane"),
                ({"action": "NO_DECISION", "stage": None}, "nieznane"),
                ({"action": "HOLD_LIMIT", "stage": None, "prs": [1]}, "LIMIT"),
                (self.record(status="LIMIT", action="START"), "LIMIT"),
                (self.record(status="brak", action="START"), None),
                ({"action": "DONE", "stage": ["odd"], "statuses": "odd"}, None)):
            self.assertEqual(web.record_state(record), want, record)


class Plans(Base):
    def test_pro_then_max_without_a_restart(self):
        account = self.account()
        self.login(".claude", "pro", token="token-of-pro")
        first = self.read_default(account)
        self.login(".claude", "max", token="token-of-max-longer", rateLimitTier="default_claude_max_5x")
        self.answer = usage(five=77.0)
        second = self.read_default(account)  # no time passed: the new login is asked at once
        self.assertEqual((first["plan"], first["used_pct"]), ("Pro", 12.0))
        self.assertEqual((second["plan"], second["used_pct"]), ("Max", 77.0))
        self.assertEqual(self.asked, ["Bearer token-of-pro", "Bearer token-of-max-longer"])

    def read_default(self, account):
        """The default account: claude-usage's own login path, here inside the sandbox."""
        with mock.patch.dict(os.environ,
                             {"CU_CREDENTIALS": os.path.join(self.dir, ".claude/.credentials.json")}):
            return account.read()

    def test_switching_claude_config_dir_in_the_file(self):
        pro = self.login("pro", "pro", token="token-of-pro")
        top = self.login("max", "max", token="token-of-max")
        self.write("merge-guard.env", "# account\nCLAUDE_CONFIG_DIR=%s\n" % pro)
        account = self.account({"HOME": self.dir, "CLAUDE_CONFIG_DIR": pro})  # as systemd starts it
        self.assertEqual(account.read()["plan"], "Pro")
        self.write("merge-guard.env", 'CLAUDE_CONFIG_DIR="%s"\n' % top)
        got = account.read()
        self.assertEqual((got["plan"], got["config_dir"]), ("Max", top))
        self.write("merge-guard.env", "MERGE_GUARD_UI_PORT=8090\n")  # removed: the default again
        self.assertIsNone(account.config_dir())
        self.assertEqual(self.asked, ["Bearer token-of-pro", "Bearer token-of-max"])

    def test_claude_config_dir_of_the_process(self):
        top = self.login("max", "max")
        account = self.account({"HOME": self.dir, "CLAUDE_CONFIG_DIR": top})  # no file
        self.assertEqual((account.read()["plan"], account.config_dir()), ("Max", top))

    def test_unknown_plan(self):
        empty = os.path.join(self.dir, "empty")
        for kind in ("team", "enterprise", 7, ""):
            directory = self.login("other-%s" % kind, kind)
            account = self.account({"HOME": self.dir, "CLAUDE_CONFIG_DIR": directory})
            self.assertEqual(account.read()["plan"], "unknown", kind)
        got = self.account({"HOME": self.dir, "CLAUDE_CONFIG_DIR": empty}).read()  # no login
        self.assertEqual((got["plan"], got["state"], got["used_pct"]), ("unknown", "nieznane", None))
        self.assertIn("FileNotFoundError", got["error"])

    def test_plan_from_the_session_metadata(self):
        directory = self.login("meta", None)
        account = self.account({"HOME": self.dir, "CLAUDE_CONFIG_DIR": directory})
        self.assertEqual(account.read()["plan"], "unknown")
        for kind, plan in (("claude_pro", "Pro"), ("claude_max", "Max"), ("claude_team", "unknown")):
            self.write("meta/.claude.json", {"oauthAccount": {"organizationType": kind}})
            self.assertEqual(account.read()["plan"], plan, kind)


class Limits(Base):
    def setUp(self):
        super().setUp()
        self.config = self.login("config", "pro")
        self.acc = self.account({"HOME": self.dir, "CLAUDE_CONFIG_DIR": self.config})

    def test_used_up_five_hour_window(self):
        self.answer = usage(five=100.0)
        got = self.acc.read()
        self.assertEqual((got["state"], got["window"], got["resets_at"]), ("LIMIT", "5h", SOON))
        queue = web.queue_state(None, got, self.now)
        self.assertEqual((queue["held"], queue["until"], queue["source"]), (True, SOON, "konto"))

    def test_the_window_that_frees_last_counts(self):
        self.answer = usage(five=100.0, week=101.0)
        got = self.acc.read()
        self.assertEqual((got["state"], got["window"], got["resets_at"]), ("LIMIT", "7d", LATER))

    def test_no_threshold_below_the_full_window(self):
        self.answer = usage(five=99.0, week=99.0)
        self.assertEqual(self.acc.read()["state"], "OK")

    def test_asked_again_only_after_the_ttl(self):
        self.acc.read()
        self.answer = usage(five=50.0)
        self.now += web.USAGE_TTL - 1
        self.assertEqual(self.acc.read()["used_pct"], 12.0)
        self.now += 2
        self.assertEqual(self.acc.read()["used_pct"], 50.0)
        self.assertEqual(len(self.asked), 2)

    def test_an_error_is_unknown_and_not_asked_in_a_loop(self):
        self.answer = urllib.error.HTTPError("u", 429, "slow down", {}, None)
        for _ in range(5):
            got = self.acc.read()
        self.assertEqual((got["state"], got["plan"], got["error"]),
                         ("nieznane", "Pro", "usage endpoint: HTTP 429"))
        self.assertEqual(len(self.asked), 1)
        self.assertIsNone(web.queue_state(None, got, self.now)["held"])

    def test_hom890_a1_a_failed_ask_keeps_the_last_good_reading(self):
        """HOM-890 A1: a 429 or a network error after a good reading shows that reading with its
        age, not "Brak odczytu"; past USAGE_MAX_AGE (15 min) it is gone."""
        first = self.acc.read()
        self.assertEqual((first["state"], first["stale"], first["source"]), ("OK", False, "endpoint"))
        for error in (urllib.error.HTTPError("u", 429, "slow down", {}, None),
                      urllib.error.URLError("down")):
            self.answer = error
            self.now += web.USAGE_TTL
            got = self.acc.read()
            self.assertEqual((got["state"], got["used_pct"], got["stale"], got["source"]),
                             ("OK", 12.0, True, "endpoint"), error)
            self.assertEqual(got["read_at"], shadow.iso(NOW))
            self.assertTrue(got["error"].startswith("usage endpoint: "), got["error"])
            self.assertEqual(set(got["windows"]), {"5h", "7d"})
        self.now = NOW + sources.USAGE_MAX_AGE + 1
        got = self.acc.read()
        self.assertEqual((got["state"], got["windows"], got["source"]), ("nieznane", {}, None))

    def test_hom890_a1_another_login_never_shows_the_old_reading(self):
        self.acc.read()
        self.login("config", "pro", token="token-of-another-login")
        self.answer = urllib.error.HTTPError("u", 429, "slow down", {}, None)
        self.now += 1
        got = self.acc.read()
        self.assertEqual((got["state"], got["windows"]), ("nieznane", {}))

    def test_hom890_a2_retry_after_is_kept(self):
        self.answer = urllib.error.HTTPError("u", 429, "slow down", {"Retry-After": "300"}, None)
        self.acc.read()
        self.answer = usage(five=50.0)
        self.now += 299
        self.assertEqual(self.acc.read()["state"], "nieznane")
        self.assertEqual(len(self.asked), 1)
        self.now += 2
        self.assertEqual(self.acc.read()["used_pct"], 50.0)
        self.assertEqual(len(self.asked), 2)

    def test_hom890_a2_without_retry_after_the_gap_doubles_up_to_15_min(self):
        self.answer = urllib.error.HTTPError("u", 429, "slow down", {}, None)
        start, gaps = self.now, []
        while self.now - start < 4 * 3600:
            before = len(self.asked)
            self.acc.read()
            if len(self.asked) > before:
                gaps.append(self.now)
            self.now += 1
        steps = [b - a for a, b in zip(gaps, gaps[1:])]
        self.assertEqual(steps[:5], [120, 240, 480, 900, 900])
        self.assertTrue(all(s <= 900 for s in steps), steps)

    def test_hom890_a2_retry_after_is_capped_and_floored(self):
        for header, gap in (("100000", 900), ("1", web.USAGE_TTL)):
            acc = self.account({"HOME": self.dir, "CLAUDE_CONFIG_DIR": self.config})
            self.answer = urllib.error.HTTPError("u", 429, "x", {"Retry-After": header}, None)
            self.asked.clear()
            acc.read()
            self.now += gap - 1
            acc.read()
            self.assertEqual(len(self.asked), 1, header)
            self.now += 1
            acc.read()
            self.assertEqual(len(self.asked), 2, header)

    def usage_json(self, age=60, five="31% · odnowienie 10:00", week="44% · odnowienie pt 22.01 09:00"):
        path = self.write("claude-usage/usage.json", {"limit_5h": five, "limit_tydzien": week})
        os.utime(path, (self.now - age, self.now - age))
        return path

    def default_account(self):
        """claude-usage's default login (HOME/.claude), the one account the timer reads."""
        self.login(".claude", "max")
        return self.account({"HOME": self.dir})

    def test_hom890_a3_no_good_reading_takes_a_fresh_usage_json(self):
        acc = self.default_account()
        self.usage_json()
        self.answer = urllib.error.HTTPError("u", 429, "slow down", {}, None)
        with mock.patch.dict(os.environ,
                             {"CU_CREDENTIALS": os.path.join(self.dir, ".claude/.credentials.json")}):
            got = acc.read()
        self.assertEqual((got["state"], got["used_pct"], got["source"], got["stale"]),
                         ("OK", 31, "usage.json", True))
        self.assertEqual(got["windows"]["7d"]["used_pct"], 44)
        self.assertEqual(got["read_at"], shadow.iso(self.now - 60))
        self.assertEqual(got["error"], "usage endpoint: HTTP 429")

    def test_hom890_a3_an_old_usage_json_or_another_account_is_not_used(self):
        self.usage_json(age=sources.USAGE_MAX_AGE + 1)
        self.answer = urllib.error.HTTPError("u", 429, "slow down", {}, None)
        acc = self.default_account()
        with mock.patch.dict(os.environ,
                             {"CU_CREDENTIALS": os.path.join(self.dir, ".claude/.credentials.json")}):
            self.assertEqual(acc.read()["state"], "nieznane")
        self.usage_json()
        self.assertEqual(self.acc.read()["state"], "nieznane")  # CLAUDE_CONFIG_DIR: not the timer's

    def test_reshaped_answer(self):
        for answer in ([], {"five_hour": None}, {"five_hour": {"utilization": "x"}}):
            self.answer = answer
            self.now += 3600
            self.assertEqual(self.acc.read()["state"], "nieznane", answer)

    def test_missing_claude_usage(self):
        got = self.account(script=os.path.join(self.dir, "gone")).read()
        self.assertEqual((got["state"], got["plan"]), ("nieznane", "unknown"))


class Dispatcher(Base):
    """state.json: what one tick of merge-guard writes is what the panel shows."""

    def test_a_tick_gives_the_table(self):
        def intake(needs_eval):
            return Result(HEAD, Stage.INTAKE, State.PASS, 1, klasa="B", needs_eval=needs_eval)

        class Source:
            def open_prs(self):
                return [{"number": 7, "title": "<b>seven</b>", "sha": HEAD},
                        {"number": 8, "title": "eight", "sha": "8" * 40}]  # own head (HOM-865)

            def facts(self, pr, now):
                if pr["number"] == 8:
                    raise sources.ReadError("HTTP 502")
                return Facts(7, HEAD, (intake(False), Result(HEAD, Stage.CI, State.UNKNOWN, 2)),
                             frozenset({(HEAD, Stage.CHECKS)}))

            def signal(self, now):
                return None

        effector = shadow.make_effector({}, self.log, out=lambda line: None, clock=lambda: NOW)
        cli.tick(Source(), effector, NOW, out=lambda line: None, interval=300)
        data = self.panel().status()
        first, second = data["prs"]
        self.assertEqual((first["pr"], first["title"], first["klasa"], first["action"]),
                         (7, "<b>seven</b>", "B", "RETRY"))
        self.assertEqual(first["statuses"], {
            "wejscie": "PASS", "ci": "nieznane_1", "run_checks": "w_toku",
            "recenzja_claude": "brak", "recenzja_codex": "brak", "ewaluacja": "nie_dotyczy"})
        self.assertEqual((first["unknown"], first["rounds"], first["max_rounds"]), ({"ci": 1}, 0, engine.MAX_ROUNDS))
        self.assertEqual((second["pr"], second["title"], second["action"]),
                         (8, "eight", "NO_DECISION"))
        self.assertEqual((data["snapshot"]["available"], data["snapshot"]["stale"]), (True, False))
        self.assertEqual(data["decisions"][0]["ts"], shadow.iso(NOW))
        self.now = NOW + 700
        self.assertTrue(self.panel().status()["snapshot"]["stale"])

    def test_a_status_change_reaches_the_snapshot_without_a_new_log_line(self):
        decision = Decision(1, HEAD, Action.WAIT, (Stage.REVIEW_CODEX,), "why", "A")
        effector = shadow.ShadowEffector(self.log, out=lambda line: None, clock=lambda: NOW)
        for state in (State.UNKNOWN, State.PASS):
            facts = Facts(1, HEAD, (Result(HEAD, Stage.CI, state, 1),))
            effector.snapshot([shadow.pr_row("t", facts, decision)])
        self.assertEqual(self.panel().status()["prs"][0]["statuses"]["ci"], "PASS")

    def test_the_entry_gates_reach_the_status_and_the_page(self):
        """HOM-818: gates and the override are in /api/status; the page shows them."""
        facts = Facts(4, HEAD, (), labels=("hold", "guard:override"), draft=False)
        held = Facts(5, HEAD, (), draft=True)
        effector = shadow.ShadowEffector(self.log, out=lambda line: None, clock=lambda: NOW)
        from merge_guard import engine
        rows = [shadow.pr_row("t", f, engine.decide(f, NOW)) for f in (facts, held)]
        effector.snapshot(rows, reporting=True)
        data = self.panel().status()
        by_pr = {r["pr"]: r for r in data["prs"]}
        self.assertEqual((by_pr[4]["override"], by_pr[4]["gates"]), (["hold"], []))
        self.assertEqual((by_pr[5]["action"], by_pr[5]["gates"], by_pr[5]["draft"]),
                         ("HOLD_GATE", ["draft"], True))
        self.assertNotIn("github_report", data["snapshot"])
        with open(web.PAGE, encoding="utf-8") as f:
            page = f.read()
        for want in ("HOLD_GATE", "Brama: ", "guard:override"):
            self.assertIn(want, page)

    def test_the_dispatchers_pause(self):
        hold = {"until": shadow.iso(NOW + 600), "reason": "claude-usage: the limit is used up"}
        account = {"state": "OK", "resets_at": None}
        queue = web.queue_state(hold, account, NOW)
        self.assertEqual((queue["held"], queue["source"]), (True, "merge-guard"))
        self.assertIs(web.queue_state(hold, account, NOW + 601)["held"], False)

    def test_k7_a5_banner_mode_is_active_or_the_fuse(self):
        self.assertEqual(self.panel().status()["mode"], "ACTIVE")
        self.logged(self.record())  # an old shadow line in the log changes nothing
        self.assertEqual(self.panel().status()["mode"], "ACTIVE")
        self.assertEqual(self.panel(env={"SHADOW_MODE": "all"}).status()["mode"], "SHADOW_MODE=all")
        self.write("merge-guard.env", "SHADOW_MODE=all\n")
        status = self.panel().status()
        self.assertEqual((status["mode"], status["fuse"], status["merging"]),
                         ("SHADOW_MODE=all", True, []))

    def test_k7_a5_an_old_snapshot_still_renders(self):
        """state.json written before K7 (github_report, classes_text) until the first tick."""
        self.write("state/state.json", {"ts": shadow.iso(NOW - 60), "mode": "live", "interval": 300,
                                        "github_report": True, "classes_text": "Klasy A, B, C: LIVE",
                                        "classes": {"A": "LIVE", "B": "LIVE", "C": "LIVE"},
                                        "automerge": True, "merging": ["A", "B"], "prs": []})
        data = self.panel().status()
        self.assertTrue(data["snapshot"]["available"])
        self.assertEqual(data["mode"], "ACTIVE")


class Upcoming(Base):
    """HOM-852: the countdown to the next tick, the upcoming actions and the timeline.

    A snapshot row says what merge-guard did in its last tick (decide, execute, snapshot); what
    comes next is read from that row and the keys of executor.json."""

    TS = NOW - 100  # the last tick ended 100 s ago

    def setUp(self):
        super().setUp()
        # the file the next tick reads (the test's own, never the host's): no fuse, as in CT 103
        self.write("merge-guard.env", "")

    def test_the_host_environment_file_never_leaks_in(self):
        os.remove(self.env_file)  # Base's check needs no switch file of the test either
        super().test_the_host_environment_file_never_leaks_in()

    def facts(self, pr=7, klasa="A", done=(), reviewed=True, **more):
        results = [Result(HEAD, Stage.INTAKE, State.PASS, 1, klasa=klasa, needs_eval=False),
                   Result(HEAD, Stage.CI, State.PASS, 2), Result(HEAD, Stage.CHECKS, State.PASS, 2)]
        if reviewed:
            results.append(Result(HEAD, Stage.REVIEW_CLAUDE, State.PASS, 3))
            if klasa == "B":
                results.append(Result(HEAD, Stage.REVIEW_CODEX, State.PASS, 3))
        return Facts(pr, HEAD, tuple(results), done=frozenset(done), **more)

    def tick(self, *facts, live=True, interval=300, signal=None):
        """The snapshot one tick writes for these facts, decided by the real engine."""
        from merge_guard import engine
        decisions = engine.decide_queue(list(facts), self.TS, signal)
        rows = [shadow.pr_row("t", f, d, live) for f, d in zip(facts, decisions)]
        self.items = list(zip(facts, decisions, rows))  # what the reporter gets in that tick
        effector = shadow.ShadowEffector(self.log, out=lambda line: None, clock=lambda: self.TS)
        effector.snapshot(rows, engine.limit_hold(list(facts), signal, self.TS), interval,
                          live=frozenset({"A", "B", "C"}) if live else frozenset())
        return decisions

    def keys(self, keys):
        """executor.json with these keys: key -> (pr, outcome)."""
        self.write("state/executor.json", {"keys": {
            k: {"pr": pr, "sha": HEAD, "outcome": outcome, "ts": self.TS}
            for k, (pr, outcome) in keys.items()}, "results": []})

    def upcoming(self, pr=7):
        return [u for u in self.panel().status()["upcoming"] if u["pr"] == pr]

    def test_a1_countdown_to_the_next_tick_and_overdue(self):
        self.tick(self.facts())
        nxt = self.panel().status()["next_tick"]
        self.assertEqual((nxt["available"], nxt["at"], nxt["interval"], nxt["assumed"],
                          nxt["overdue"]), (True, shadow.iso(self.TS + 300), 300, False, False))
        self.now = self.TS + 300 + 61  # the tick is late: the service stands or the list failed
        self.assertTrue(self.panel().status()["next_tick"]["overdue"])

    def test_a1_no_or_partial_snapshot(self):
        self.assertEqual(self.panel().status()["next_tick"]["available"], False)
        self.write("state/state.json", {"ts": shadow.iso(self.TS), "prs": [], "interval": "x"})
        nxt = self.panel().status()["next_tick"]
        self.assertEqual((nxt["at"], nxt["interval"], nxt["assumed"]),
                         (shadow.iso(self.TS + web.DEFAULT_INTERVAL), web.DEFAULT_INTERVAL, True))

    def test_a2_a3_k5_merge_from_candidate_to_the_timeline(self):
        # tick N: every gate passed, MERGE marks its key, the reporter writes success
        (merge,) = self.tick(self.facts())
        self.assertEqual(merge.action, Action.MERGE)
        self.handed_over(merge)
        (item,) = self.upcoming()
        self.assertEqual((item["kind"], item["sha"], item["klasa"], item["at"]),
                         ("scalenie", HEAD[:7], "A", shadow.iso(self.TS + 300)))
        self.assertIn("merge-guard", item["text"])
        # tick N+1: WAIT on scalenie, the executor runs automerge and the PR is merged
        (wait,) = self.tick(self.facts(done=merge.keys))
        self.assertEqual((wait.action, wait.stages), (Action.WAIT, (Stage.MERGE,)))
        self.keys({"mg:7:%s:automerge" % HEAD: (7, "starting")})
        self.assertEqual(self.upcoming()[0]["kind"], "sprawdzenie")
        self.keys({"mg:7:%s:automerge" % HEAD: (7, "merged")})
        self.logged(self.record(pr=7, stage="scalenie", action="AUTOMERGE", status="PASS",
                                executed=True, key="mg:7:%s:automerge" % HEAD, outcome="merged",
                                ts=shadow.iso(self.TS + 10)))
        data = self.panel().status()
        self.assertEqual([u for u in data["upcoming"] if u["pr"] == 7], [])
        self.assertEqual((data["timeline"][0]["action"], data["timeline"][0]["outcome"],
                          data["timeline"][0]["pr"]), ("AUTOMERGE", "merged", 7))

    def written(self):
        """The report.json entry the real reporter leaves after writing the last tick's status."""
        return {"sha": HEAD, "sig": github_reporter.outcome(*self.items[0]).signature(),
                "how": "status"}

    def handed_over(self, merge, report=None):
        """What tick N leaves behind a MERGE: its key (outcome `automerge`) and the status write
        of this head in report.json (`report`: the entry, None = the reporter's real write)."""
        self.write("state/executor.json", {"keys": {merge.keys[0]: {
            "pr": 7, "sha": HEAD, "stage": "scalenie", "outcome": "automerge", "ts": self.TS}},
            "results": []})
        entry = self.written() if report is None else report
        self.write("state/report.json", {"checks": {"7": entry}, "comments": {}} if entry else {})

    def test_a2_a_k5_merge_waits_for_its_confirmed_success(self):
        """Review B 556933aa (B5): a K5 merge is announced for the next tick only when tick N
        handed the head over (key `automerge`) and report.json holds a written status of that
        head; else the merge waits, with no time."""
        (merge,) = self.tick(self.facts())
        for report in ({}, {"sha": "b" * 40, "sig": "s"}, {"sha": HEAD, "fails": 1, "fail_sig": "s"}):
            self.handed_over(merge, report)
            (item,) = self.upcoming()
            self.assertEqual((item["kind"], item["at"]), ("scalenie_czeka", None), report)
        self.write("state/executor.json", {"keys": {}, "results": []})  # not handed over
        self.write("state/report.json", {"checks": {"7": self.written()}})
        self.assertEqual(self.upcoming()[0]["kind"], "scalenie_czeka")
        self.handed_over(merge)
        self.assertEqual(self.upcoming()[0]["kind"], "scalenie")

    def test_a4_malformed_results_and_far_dates_are_not_a_500(self):
        """Review B 556933aa: unhashable result ids, a year-9999 snapshot or pause end."""
        (start,) = self.tick(self.facts(reviewed=False))
        self.write("state/executor.json", {
            "keys": {start.keys[0]: {"pr": 7, "sha": HEAD, "outcome": "result", "ts": self.TS}},
            "results": [{"pr": [7], "sha": {"a": 1}, "stage": ["x"], "state": "nieznane"},
                        {"pr": 7, "sha": HEAD, "stage": "recenzja_claude", "state": "FAIL"}]})
        self.assertIn("FAIL", self.upcoming()[0]["text"])
        self.write("state/report.json", {"checks": {"7": [1], "8": {"sha": HEAD, "sig": 5}}})
        self.panel().status()
        self.write("state/state.json", {"ts": shadow.iso(self.TS), "interval": 300, "prs": [
            {"pr": 1, "mode": "LIVE", "klasa": []}, {"pr": 2, "mode": "LIVE", "klasa": "A",
                                                     "action": "MERGE", "stages": ["x"], "keys": 3}]})
        self.panel().status()
        self.write("state/state.json", {"ts": "9999-12-31T23:59:00Z", "interval": 300, "prs": [
            {"pr": 6, "mode": "LIVE", "action": "HOLD_LIMIT", "until": "9999-12-31T23:59:59Z"}]})
        self.assertEqual(self.panel().status()["next_tick"]["available"], False)
        self.write("state/state.json", {"ts": shadow.iso(self.TS), "interval": 10 ** 12, "prs": []})
        nxt = self.panel().status()["next_tick"]  # not believed: the default interval
        self.assertEqual((nxt["available"], nxt["interval"], nxt["assumed"]),
                         (True, web.DEFAULT_INTERVAL, True))
        self.write("state/state.json", {"ts": shadow.iso(self.TS), "interval": 300, "prs": [
            {"pr": 6, "klasa": "A", "mode": "LIVE", "action": "HOLD_LIMIT", "until": "9999-12-31T23:59:59Z"}]})
        (item,) = self.upcoming(6)
        self.assertEqual((item["kind"], item["at"]), ("pauza", None))

    def test_a2_the_previous_ticks_status_of_the_head_confirms_nothing(self):
        """Review B (second pass): inside a tick the snapshot comes before the reporter, so
        report.json may still hold the previous tick's `in_progress` of the same head; only the
        `success` the reporter makes of this very row confirms the handover."""
        self.tick(self.facts(reviewed=False))  # tick N-1: the review runs, status in_progress
        previous = self.written()
        (merge,) = self.tick(self.facts())
        self.handed_over(merge, previous)
        self.assertEqual(self.upcoming()[0]["kind"], "scalenie_czeka")
        self.handed_over(merge)
        self.assertEqual(self.upcoming()[0]["kind"], "scalenie")

    def test_a2_switches_of_now_win_over_the_snapshot(self):
        """The fuse set in the environment file since the last tick: the next tick reads the
        file anew, so nothing of it is announced; lifted again, the merge is."""
        (merge,) = self.tick(self.facts())
        self.handed_over(merge)
        self.assertEqual(self.upcoming()[0]["kind"], "scalenie")
        self.write("merge-guard.env", "SHADOW_MODE=all\n")
        self.assertEqual(self.upcoming(), [])
        self.write("merge-guard.env", "")  # lifted: the merge is announced again
        self.assertEqual(self.upcoming()[0]["kind"], "scalenie")

    def test_a2_a_parallel_step_follows_the_engines_priority(self):
        """Review B df0ff5a1 (B5): Claude's launch stored a result while Codex's key was released;
        the next tick takes the engine's priority over both stages (FAIL > second `nieznane` >
        first `nieznane` > a start), so the forecast does too."""
        (start,) = self.tick(self.facts(klasa="B", reviewed=False))
        claude, codex = start.keys

        def stored(state, unknown_before=0):
            if unknown_before:  # the snapshot row already counted earlier `nieznane`
                data = json.load(open(os.path.join(self.dir, "state", "state.json")))
                data["prs"][0]["unknown"] = {"recenzja_claude": unknown_before}
                self.write("state/state.json", data)
            self.write("state/executor.json", {
                "keys": {claude: {"pr": 7, "sha": HEAD, "stage": "recenzja_claude",
                                  "outcome": "result", "ts": self.TS}},
                "results": [{"pr": 7, "sha": HEAD, "stage": "recenzja_claude", "state": state,
                             "at": self.TS}]})
            (item,) = self.upcoming()
            return item["kind"], item["stages"], item["at"]

        due = shadow.iso(self.TS + 300)
        self.assertEqual(stored("nieznane"), ("ponowienie", ["recenzja_claude"], due))
        self.assertEqual(stored("FAIL"), ("poprawka", ["recenzja_claude"], due))
        self.assertEqual(stored("PASS"), ("start", ["recenzja_codex"], due))
        self.assertEqual(stored("nieznane", unknown_before=1), ("eskalacja", ["recenzja_claude"], due))

    def test_hom888_a3_the_panel_reads_the_engines_retry_rule(self):
        """HOM-888 A3: the panel's forecast after a `nieznane` (a stage and the merge) comes from
        `engine.after_unknown`, not from a copy: a changed rule changes the forecast too."""
        (start,) = self.tick(self.facts(reviewed=False))
        (claude,) = start.keys
        self.write("state/executor.json", {
            "keys": {claude: {"pr": 7, "sha": HEAD, "stage": "recenzja_claude", "outcome": "result",
                              "ts": self.TS}},
            "results": [{"pr": 7, "sha": HEAD, "stage": "recenzja_claude", "state": "nieznane",
                         "at": self.TS}]})
        self.assertEqual(self.upcoming()[0]["kind"], "ponowienie")
        with mock.patch.object(engine, "after_unknown", lambda streak: Action.ESCALATE):
            self.assertEqual(self.upcoming()[0]["kind"], "eskalacja")
        (merge,) = self.tick(self.facts())
        self.tick(self.facts(done=merge.keys))  # WAIT on `scalenie`: the merge was called
        self.write("state/executor.json", {"keys": {
            "mg:7:%s:automerge" % HEAD: {"pr": 7, "sha": HEAD, "stage": "scalenie",
                                         "outcome": "nieudane", "ts": self.TS}}})
        self.assertEqual(self.upcoming()[0]["kind"], "ponowienie")
        with mock.patch.object(engine, "after_unknown", lambda streak: Action.ESCALATE):
            self.assertEqual(self.upcoming()[0]["kind"], "eskalacja")

    def test_a2_a_fail_on_the_last_round_and_a_limit_follow_the_engine(self):
        """Review (pre-round limit): a FAIL that uses up the rounds escalates (engine._exhausted); a
        LIMIT is dropped before the priority (the running Codex review is the WAIT), and alone it
        pauses until its reset (else 5 h after the result), the first tick after it at the latest."""
        (start,) = self.tick(self.facts(klasa="B", reviewed=False))
        claude, codex = start.keys
        data = json.load(open(os.path.join(self.dir, "state", "state.json")))

        def stored(state, rounds=0, codex_running=False, reset_at=None):
            data["prs"][0]["rounds"] = rounds
            self.write("state/state.json", data)
            keys = {claude: {"pr": 7, "sha": HEAD, "stage": "recenzja_claude", "outcome": "result",
                             "ts": self.TS}}
            if codex_running:
                keys[codex] = {"pr": 7, "sha": HEAD, "stage": "recenzja_codex",
                               "outcome": "started", "ts": self.TS}
            else:  # Codex passed already
                keys[codex] = {"pr": 7, "sha": HEAD, "stage": "recenzja_codex",
                               "outcome": "result", "ts": self.TS}
            self.write("state/executor.json", {"keys": keys, "results": [
                {"pr": 7, "sha": HEAD, "stage": "recenzja_codex", "state": "PASS", "at": self.TS},
                {"pr": 7, "sha": HEAD, "stage": "recenzja_claude", "state": state, "at": self.TS,
                 "reset_at": reset_at}] if not codex_running else [
                {"pr": 7, "sha": HEAD, "stage": "recenzja_claude", "state": state, "at": self.TS,
                 "reset_at": reset_at}]})
            (item,) = self.upcoming()
            return item

        last = engine.MAX_ROUNDS - 1  # HOM-860 D3: 2 rounds
        self.assertEqual(stored("FAIL", rounds=last - 1)["kind"], "poprawka")
        self.assertEqual(stored("FAIL", rounds=last)["kind"], "eskalacja")  # 2/2 after this FAIL
        item = stored("LIMIT", codex_running=True)
        self.assertEqual((item["kind"], item["stages"]), ("w_toku", ["recenzja_codex"]))
        item = stored("LIMIT", reset_at=self.TS + 1000)
        self.assertEqual((item["kind"], item["at"], item["until"]),
                         ("pauza", shadow.iso(self.TS + 1200), shadow.iso(self.TS + 1000)))
        item = stored("LIMIT")  # no reset time: 5 h after the result
        self.assertEqual(item["until"], shadow.iso(self.TS + 5 * 3600))
        item = stored("LIMIT", reset_at=self.TS - 500)  # a reset before the result: 5 h too
        self.assertEqual(item["until"], shadow.iso(self.TS + 5 * 3600))
        # the Claude pause is one for the whole queue: a later end of the snapshot's hold wins
        data["hold"] = {"until": shadow.iso(self.TS + 2000), "reason": "PR #9 stopped"}
        item = stored("LIMIT", reset_at=self.TS + 1000)
        self.assertEqual((item["at"], item["until"]),
                         (shadow.iso(self.TS + 2100), shadow.iso(self.TS + 2000)))

    def test_a2_the_queue_wide_claude_pause_holds_a_pending_claude_attempt(self):
        """Review B c16b55a6 (B5): a Claude start or retry still to come waits for the queue-wide
        Claude pause; the other stage of the step goes on (engine: paused stages are dropped)."""
        (start,) = self.tick(self.facts(klasa="B", reviewed=False))
        data = json.load(open(os.path.join(self.dir, "state", "state.json")))
        data["hold"] = {"until": shadow.iso(self.TS + 1000), "reason": "claude-usage"}
        self.write("state/state.json", data)
        self.write("state/executor.json", {"keys": {}, "results": []})  # both keys released
        (item,) = self.upcoming()
        self.assertEqual((item["kind"], item["stages"], item["at"]),
                         ("start", ["recenzja_codex"], shadow.iso(self.TS + 300)))
        claude, codex = start.keys
        self.write("state/executor.json", {"keys": {codex: {
            "pr": 7, "sha": HEAD, "stage": "recenzja_codex", "outcome": "result", "ts": self.TS}},
            "results": [{"pr": 7, "sha": HEAD, "stage": "recenzja_codex", "state": "PASS",
                         "at": self.TS}]})
        (item,) = self.upcoming()  # only Claude is left: it pauses until the hold ends
        self.assertEqual((item["kind"], item["stages"], item["at"], item["until"]),
                         ("pauza", ["recenzja_claude"], shadow.iso(self.TS + 1200),
                          shadow.iso(self.TS + 1000)))

    def test_a2_a_released_start_names_only_its_stage(self):
        b = self.facts(klasa="B", reviewed=False)
        (start,) = self.tick(b)
        self.assertEqual(start.stages, (Stage.REVIEW_CLAUDE, Stage.REVIEW_CODEX))
        self.keys({start.keys[0]: (7, "started")})  # Codex's key was released (api_transient)
        (item,) = self.upcoming()
        self.assertEqual((item["kind"], item["stages"]), ("start", ["recenzja_codex"]))

    def test_a4_a_huge_interval_is_not_a_500(self):
        self.write("state/state.json", {"ts": shadow.iso(self.TS), "interval": 10 ** 400, "prs": []})
        nxt = self.panel().status()["next_tick"]
        self.assertEqual((nxt["interval"], nxt["assumed"]), (web.DEFAULT_INTERVAL, True))

    def test_a2_a_failed_merge_is_retried_next_tick(self):
        (merge,) = self.tick(self.facts())
        self.tick(self.facts(done=merge.keys))
        self.keys({"mg:7:%s:automerge" % HEAD: (7, "nieudane")})
        (item,) = self.upcoming()
        self.assertEqual((item["kind"], item["at"]), ("ponowienie", shadow.iso(self.TS + 300)))

    def test_a2_class_c_waits_for_the_owner(self):
        (ask,) = self.tick(self.facts(klasa="C"))
        self.assertEqual(ask.action, Action.ASK_OWNER_MERGE)
        (item,) = self.upcoming()
        self.assertEqual((item["kind"], item["klasa"], item["at"]), ("wlasciciel_scala", "C", None))

    def test_a2_a_started_stage_waits_for_its_result(self):
        (start,) = self.tick(self.facts(reviewed=False))
        self.assertEqual((start.action, start.stages), (Action.START, (Stage.REVIEW_CLAUDE,)))
        (item,) = self.upcoming()  # its key is not in executor.json: it starts next tick
        self.assertEqual((item["kind"], item["at"], item["stages"]),
                         ("start", shadow.iso(self.TS + 300), ["recenzja_claude"]))
        self.keys({start.keys[0]: (7, "started")})
        (item,) = self.upcoming()
        self.assertEqual((item["kind"], item["at"], item["since"]),
                         ("w_toku", None, shadow.iso(self.TS)))

    def test_a2_a_failed_launch_is_a_result_not_a_running_stage(self):
        """Review B f90d011c (B5): a start key with outcome `result` (the launch failed, a stored
        `nieznane`) is no running stage: the next tick retries it (engine: first `nieznane`)."""
        (start,) = self.tick(self.facts(reviewed=False))
        for outcome in ("result", "watchdog"):
            self.write("state/executor.json", {
                "keys": {start.keys[0]: {"pr": 7, "sha": HEAD, "outcome": outcome, "ts": self.TS}},
                "results": [{"pr": 7, "sha": HEAD, "stage": "recenzja_claude", "state": "nieznane",
                             "at": self.TS}]})
            (item,) = self.upcoming()
            self.assertEqual((item["kind"], item["at"], item["stages"]),
                             ("ponowienie", shadow.iso(self.TS + 300), ["recenzja_claude"]))
        self.write("state/executor.json", {  # a state the panel cannot read: no guess
            "keys": {start.keys[0]: {"pr": 7, "sha": HEAD, "outcome": "result", "ts": self.TS}},
            "results": []})
        self.assertEqual(self.upcoming()[0]["kind"], "wynik")
        for outcome in ("started", "starting", "exists", "noop"):
            self.keys({start.keys[0]: (7, outcome)})
            self.assertEqual(self.upcoming()[0]["kind"], "w_toku")

    def test_a2_a_class_b_merge_escalation_is_not_an_owner_merge(self):
        """Two failed merges of a class B head ask the owner: an escalation, not class C's merge."""
        twice = self.facts(klasa="B")
        twice = Facts(7, HEAD, twice.results + (Result(HEAD, Stage.MERGE, State.UNKNOWN, 5),
                                                Result(HEAD, Stage.MERGE, State.UNKNOWN, 6)))
        (escalate,) = self.tick(twice)
        self.assertEqual((escalate.action, escalate.stages), (Action.ESCALATE, (Stage.MERGE,)))
        self.assertEqual(self.upcoming()[0]["kind"], "eskalacja")
        (wait,) = self.tick(Facts(7, HEAD, twice.results, done=frozenset(escalate.keys)))
        self.assertEqual(wait.action, Action.WAIT_OWNER)
        self.assertEqual(self.upcoming()[0]["kind"], "eskalacja")

    def test_a2_retry_and_escalation(self):
        unknown = self.facts(reviewed=False)
        once = Facts(7, HEAD, unknown.results + (Result(HEAD, Stage.REVIEW_CLAUDE, State.UNKNOWN, 3),))
        (retry,) = self.tick(once)
        self.assertEqual(retry.action, Action.RETRY)
        self.assertEqual(self.upcoming()[0]["kind"], "ponowienie")
        twice = Facts(7, HEAD, once.results + (Result(HEAD, Stage.REVIEW_CLAUDE, State.UNKNOWN, 4),))
        (escalate,) = self.tick(twice)
        self.assertEqual(escalate.action, Action.ESCALATE)
        (item,) = self.upcoming()
        self.assertEqual((item["kind"], item["at"]), ("eskalacja", None))

    def test_a2_claude_pause_ends_at_the_first_tick_after_it(self):
        from merge_guard.model import UsageSignal
        signal = UsageSignal(True, self.TS, reset_at=self.TS + 1000)
        (hold,) = self.tick(self.facts(reviewed=False), signal=signal)
        self.assertEqual(hold.action, Action.HOLD_LIMIT)
        (item,) = self.upcoming()
        # ticks at TS+300, +600, +900, +1200: the first one after the reset
        self.assertEqual((item["kind"], item["at"], item["until"]),
                         ("pauza", shadow.iso(self.TS + 1200), shadow.iso(self.TS + 1000)))

    def test_a2_shadow_rows_announce_nothing(self):
        self.tick(self.facts(), live=False)
        self.assertEqual(self.upcoming(), [])

    def test_a3_the_timeline_is_not_crowded_out_by_decisions(self):
        executed = self.record(pr=3, stage="scalenie", action="AUTOMERGE", executed=True,
                               outcome="api_transient", key="mg:3:%s:automerge" % HEAD)
        self.logged(executed, *[self.record(pr=9, ts="2027-01-15T09:%02d:00Z" % i)
                                for i in range(60)])
        data = self.panel().status()
        self.assertNotIn("api_transient", [d.get("outcome") for d in data["decisions"]])
        self.assertEqual([(t["pr"], t["outcome"]) for t in data["timeline"]], [(3, "api_transient")])

    def test_a4_broken_executor_state_and_rows_are_not_a_500(self):
        self.tick(self.facts())
        for broken in (b"{", b"[]", json.dumps({"keys": [1]}).encode(),
                       json.dumps({"keys": {"k": "x", "j": {"pr": "7"}}}).encode()):
            self.write("state/executor.json", broken)
            self.assertEqual(self.upcoming()[0]["kind"], "scalenie_czeka")
        self.write("state/state.json", {"ts": shadow.iso(self.TS), "interval": 300,
                                        "prs": [{"pr": 5}, {"action": "MERGE", "mode": "LIVE"},
                                                {"pr": 6, "mode": "LIVE", "action": "HOLD_LIMIT",
                                                 "until": "soon", "sha": 4, "stages": "x"}]})
        data = self.panel().status()
        self.assertIsInstance(data["upcoming"], list)

    def test_a5_the_page_shows_the_new_parts(self):
        with open(web.PAGE, encoding="utf-8") as f:
            page = f.read()
        for want in ("Najbliższe akcje", "Oś zdarzeń", "next_tick", "upcoming", "timeline",
                     "Następny przebieg", "spóźniony"):
            self.assertTrue(want in page, want)


class Start(unittest.TestCase):
    def setUp(self):
        """HOM-823: main() reads the environment file named by MERGE_GUARD_UI_ENV_FILE: always a
        fixture of the test, never the host's /etc/default/merge-guard."""
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.env_file = os.path.join(tmp.name, "merge-guard")
        with open(self.env_file, "w", encoding="utf-8") as f:
            f.write("MERGE_GUARD_UI_PORT=8090\n")

    def env(self, **kw):
        return dict(kw, MERGE_GUARD_UI_ENV_FILE=self.env_file)

    def test_bad_settings_start_nothing(self):
        for env in (self.env(MERGE_GUARD_UI_PORT="x"), self.env(MERGE_GUARD_UI_PORT="70000"),
                    self.env(MERGE_GUARD_UI_USAGE_TTL="1")):
            with contextlib.redirect_stderr(io.StringIO()), \
                    mock.patch.object(web, "make_server", side_effect=AssertionError):
                self.assertEqual(web.main([], env), 2, env)

    def test_default_address_and_port(self):
        for env, want in ((self.env(), ("0.0.0.0", 8090)),
                          (self.env(MERGE_GUARD_UI_PORT="9001"), ("0.0.0.0", 9001))):
            with contextlib.redirect_stdout(io.StringIO()), \
                    mock.patch.object(web, "make_server") as make, \
                    mock.patch("threading.Thread"):
                self.assertEqual(web.main([], env), 0)
            self.assertEqual(make.call_args[0][1:], want)
            panel = make.call_args[0][0]
            # the startup path uses the fixture for the account and the live classes
            self.assertEqual((panel.env_file, panel.account.env_file), (self.env_file, self.env_file))

    def test_restart_after_a_code_change(self):
        server, states = mock.Mock(), iter(["old", OSError(), "new"])

        def current():
            value = next(states)
            if isinstance(value, Exception):
                raise value
            return value
        with contextlib.redirect_stdout(io.StringIO()):
            web.watch(server, "old", sleep=lambda s: None, current=current)
        server.shutdown.assert_called_once_with()

    def test_module_path_from_the_repo_root(self):
        r = subprocess.run([sys.executable, "-B", "-m", "scripts.agent.merge_guard.web", "--help"],
                           cwd=sources.ROOT, capture_output=True, timeout=60)
        self.assertEqual(r.returncode, 2, r.stderr)
        self.assertIn(b"merge-guard panel", r.stderr)

    def test_unit_file(self):
        with open(UNIT, encoding="utf-8") as f:
            lines = f.read().splitlines()
        for want in ("ExecStart=/usr/bin/python3 -m merge_guard.web", "User=claude",
                     "EnvironmentFile=-/etc/default/merge-guard", "Restart=always",
                     "RestartPreventExitStatus=2", "NoNewPrivileges=yes", "ProtectSystem=strict",
                     "ProtectHome=read-only",
                     "Environment=MERGE_GUARD_LOG=/var/lib/merge-guard/decisions.jsonl"):
            self.assertIn(want, lines)
        self.assertFalse([x for x in lines if x.startswith("StateDirectory")])


if __name__ == "__main__":
    unittest.main()
