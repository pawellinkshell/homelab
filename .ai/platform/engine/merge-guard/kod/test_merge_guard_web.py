#!/usr/bin/env python3
"""Tests of the read-only merge-guard panel (HOM-813). A local server, no network: the usage
request of claude-usage is answered by a fake urlopen.

python3 .ai/platform/engine/merge-guard/kod/test_merge_guard_web.py
"""
import contextlib
import io
import json
import os
import shutil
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
UNIT = os.path.join(sources.ROOT, ".ai/platform/engine/merge-guard/kod", "merge-guard-ui.service")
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
        # HOM-891: the stage-2 results, the matrix and the nightly replay of CT 103 never leak in
        self.etap2_dir = os.path.join(self.dir, "etap2")
        self.matrix_file = os.path.join(self.dir, "matrix.json")
        self.replay_file = os.path.join(self.dir, "claude-usage", "macierz-replay.json")
        for name, value in (("ETAP2_DIR", self.etap2_dir), ("MATRIX", self.matrix_file),
                            ("MACIERZ_PODSUMOWANIE", self.replay_file)):
            patcher = mock.patch.object(web, name, value, create=True)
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
        thread = threading.Thread(target=self.server.serve_forever, args=(0.01,), daemon=True)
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

    def test_page_shows_the_eval_before_the_reviews(self):  # HOM-1216: the engine's order
        page = self.get("/")[2].decode()
        for before, after in (("<th class=\"step w1\">Ewaluacja", "<th class=\"step w2\">Recenzenci"),
                              ('["Ewaluacja", [', '["Recenzenci", ['),
                              ("<th class=\"num\">Ewaluacja", "<th class=\"num\">Claude"),
                              ('"run_checks", "ewaluacja", "recenzja_claude"', '"scalenie"]')):
            self.assertIn(before, page)
            self.assertLess(page.index(before), page.rindex(after), before)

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

    def test_only_known_paths_and_only_reads(self):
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


# HOM-1077: runs the page's own <script> on a DOM stub and prints prRow(row) as a tree
PANEL_VM = r"""
const vm = require("vm"), fs = require("fs");
const [page, rows] = JSON.parse(fs.readFileSync(0, "utf8"));
class Node {
  constructor(tag) {
    Object.assign(this, { tag, className: "", childNodes: [], attrs: {}, dataset: {}, style: {} });
  }
  append(...c) { this.childNodes.push(...c); }
  replaceChildren(...c) { this.childNodes = c; }
  setAttribute(k, v) { this.attrs[k] = String(v); }
  addEventListener() {}
  querySelector() { return null; }
  querySelectorAll() { return []; }
  get firstChild() { return this.childNodes[0] || null; }
  set textContent(v) { this.childNodes = [String(v)]; }
}
const context = vm.createContext({
  Node, location: { hash: "", hostname: "x", search: "" },
  document: { getElementById: () => new Node("div"), createElement: tag => new Node(tag),
    querySelector: () => null, querySelectorAll: () => [], addEventListener() {} },
  window: { addEventListener() {} }, AbortSignal: { timeout: () => undefined },
  fetch: () => new Promise(() => {}), setInterval() {}, setTimeout() {},
});
vm.runInContext(page.split("<script>")[1].split("</script>")[0], context);
context.rows = rows;
const dump = n => typeof n === "string" ? n : { cls: n.className, ok: n.dataset.ok ?? n.attrs["data-ok"] ?? null,
  children: n.childNodes.map(dump) };
console.log(JSON.stringify(vm.runInContext("rows.map(prRow)", context).map(dump)));
"""


def walk(node):
    if isinstance(node, dict):
        yield node
        for child in node["children"]:
            yield from walk(child)


def text(node):
    return node if isinstance(node, str) else " ".join(map(text, node["children"]))


def marks(tree):
    return [n for n in walk(tree) if "block" in n["cls"].split()]


class PanelNeedsNode(unittest.TestCase):
    def test_a_gate_without_node_fails_and_never_skips(self):
        # HOM-1100 A2: a skip leaves run_checks at OK
        with mock.patch.object(shutil, "which", return_value=None):
            result = unittest.TestResult()
            unittest.defaultTestLoader.loadTestsFromTestCase(PanelBlocks).run(result)
        self.assertEqual(result.skipped, [])
        self.assertGreater(result.testsRun, 0)
        self.assertEqual(len(result.failures), result.testsRun)
        for _, trace in result.failures:
            self.assertIn("node not found", trace)


class PanelBlocks(unittest.TestCase):
    def rows(self, *rows):
        with open(web.PAGE, encoding="utf-8") as f:
            page = f.read()
        # HOM-1100: a skip would leave the gate at OK without these tests
        self.assertIsNotNone(shutil.which("node"), "node not found on PATH: the panel was not tested")
        done = subprocess.run(["node", "-e", PANEL_VM], input=json.dumps([page, rows]),
                              capture_output=True, text=True, encoding="utf-8", timeout=30)
        self.assertEqual(done.returncode, 0, done.stderr)
        return json.loads(done.stdout)

    def row(self, *labels, klasa="B", draft=False):
        facts = Facts(1, HEAD, (Result(HEAD, Stage.INTAKE, State.PASS, 1, klasa=klasa,
                                       needs_eval=False),), labels=labels, draft=draft)
        return shadow.pr_row("t", facts, engine.decide(facts, NOW))

    def test_a_hold_of_unknown_origin_says_so_and_guesses_nothing(self):
        # HOM-1101 A1: the row carries only the label, whatever the class: no origin, no remover
        rows = [self.row(label, klasa=klasa) for label in ("hold", "wip") for klasa in "AB"]
        for row, tree in zip(rows, self.rows(*rows)):
            [found] = marks(tree)
            shown = text(found).lower()
            for want in ("pochodzenie nieznane", "nie wiadomo, kto ma"):
                self.assertIn(want, shown, row["klasa"])
            for guess in ("najpewniej", "reguła", "ręczn", "nałożył", "recenzja"):
                self.assertNotIn(guess, shown, row["klasa"])
            self.assertEqual([n["ok"] for n in walk(found) if n["ok"] is not None], ["false"])

    def test_a_block_of_known_origin_names_origin_and_remover(self):
        # HOM-1101 A2: a gate the engine derives itself (a draft)
        row = self.row(draft=True)
        self.assertEqual(row["gates"], ["draft"])
        [tree] = self.rows(row)
        [found] = marks(tree)
        shown = text(found)
        for want in ("Autor otworzył go jako niegotowy.", "Robi to autor PR-a."):
            self.assertIn(want, shown)
        self.assertNotIn("nieznane", shown.lower())

    def test_no_block_or_an_override_shows_no_marker(self):
        # HOM-1077 A2
        free, overridden = self.row(), self.row("hold", "guard:override")
        self.assertEqual((free["gates"], overridden["gates"]), ([], []))
        self.assertIn("hold", overridden["override"])
        for tree in self.rows(free, overridden):
            self.assertEqual(marks(tree), [])


class PanelLabels(unittest.TestCase):
    def test_every_stage_status_has_a_label(self):
        # HOM-883: a stage status the panel does not know shows as a raw value
        import re
        from merge_guard.model import Status
        with open(os.path.join(os.path.dirname(web.__file__), "panel.html"), encoding="utf-8") as f:
            html = f.read()
        table = html[html.index("const STATUS = {"):html.index("};", html.index("const STATUS = {"))]
        labels = set(re.findall(r'"([^"]+)": \[', table))
        self.assertLessEqual({s.value for s in Status} | {shadow.NOT_NEEDED}, labels)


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
        # an account apart from the timer's (HOM-1000: the timer's own is read from usage.json)
        directory = self.login("cfg", "pro", token="token-of-pro")
        account = self.account({"HOME": self.dir, "CLAUDE_CONFIG_DIR": directory})
        first = account.read()
        self.login("cfg", "max", token="token-of-max-longer", rateLimitTier="default_claude_max_5x")
        self.answer = usage(five=77.0)
        second = account.read()  # no time passed: the new login is asked at once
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
        # one loaded claude-usage for the 14400 reads, its CREDENTIALS as fresh as in a new copy
        module = self.acc._module()
        fresh = module.CREDENTIALS

        def reset():
            module.CREDENTIALS = fresh
            return module

        self.acc._module = reset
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
        # HOM-1000: the default account is never asked; usage.json is its one reading
        acc = self.default_account()
        self.usage_json(age=sources.USAGE_MAX_AGE - 1)
        with mock.patch.dict(os.environ,
                             {"CU_CREDENTIALS": os.path.join(self.dir, ".claude/.credentials.json")}):
            got = acc.read()
        self.assertEqual((got["state"], got["used_pct"], got["source"], got["stale"]),
                         ("OK", 31, "usage.json", True))
        self.assertEqual(got["windows"]["7d"]["used_pct"], 44)
        self.assertEqual(got["read_at"], shadow.iso(self.now - sources.USAGE_MAX_AGE + 1))
        self.assertEqual((got["error"], self.asked), (None, []))

    def test_hom890_a3_an_old_usage_json_or_another_account_is_not_used(self):
        self.usage_json(age=sources.USAGE_MAX_AGE + 1)
        self.answer = urllib.error.HTTPError("u", 429, "slow down", {}, None)
        acc = self.default_account()
        with mock.patch.dict(os.environ,
                             {"CU_CREDENTIALS": os.path.join(self.dir, ".claude/.credentials.json")}):
            self.assertEqual(acc.read()["state"], "nieznane")
        self.usage_json()
        self.assertEqual(self.acc.read()["state"], "nieznane")  # CLAUDE_CONFIG_DIR: not the timer's

    def test_hom1000_a1_the_default_account_is_read_from_usage_json_only(self):
        """HOM-1000 A1: one reading per account. For the timer's account the panel takes the
        timer's usage.json and never asks the endpoint (its asks every 60 s, kept up by the
        Homepage tile, made the timer's ask get 429 from 2026-12-01 19:40 on)."""
        acc = self.default_account()
        self.usage_json(age=30)
        with mock.patch.dict(os.environ,
                             {"CU_CREDENTIALS": os.path.join(self.dir, ".claude/.credentials.json")}):
            for _ in range(3):
                got = acc.read()
                self.now += web.USAGE_TTL
        self.assertEqual(self.asked, [])
        self.assertEqual((got["state"], got["used_pct"], got["source"], got["error"]),
                         ("OK", 31, "usage.json", None))

    def test_hom1000_a1_the_reading_time_is_the_timers_ts(self):
        """A kept reading carries its own time in `ts`; the file's mtime is only the write."""
        acc = self.default_account()
        path = self.usage_json(age=10)
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        data["ts"] = int(self.now - 600)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f)
        os.utime(path, (self.now - 10, self.now - 10))
        with mock.patch.dict(os.environ,
                             {"CU_CREDENTIALS": os.path.join(self.dir, ".claude/.credentials.json")}):
            got = acc.read()
        self.assertEqual((got["read_at"], got["stale"]), (shadow.iso(int(self.now - 600)), True))

    def test_hom1000_a1_retry_after_zero_is_not_a_said_wait(self):
        """The endpoint answers 429 with `Retry-After: 0`: the gap must still double."""
        self.assertIsNone(web.retry_after({"Retry-After": "0"}, self.now))
        self.answer = urllib.error.HTTPError("u", 429, "slow down", {"Retry-After": "0"}, None)
        self.acc.read()
        self.now += 2 * web.USAGE_TTL - 1
        self.acc.read()
        self.assertEqual(len(self.asked), 1)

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
            "recenzja_claude": "brak", "recenzja_b": "brak", "ewaluacja": "nie_dotyczy"})
        self.assertEqual((first["unknown"], first["rounds"], first["max_rounds"]), ({"ci": 1}, 0, engine.MAX_ROUNDS))
        self.assertEqual((second["pr"], second["title"], second["action"]),
                         (8, "eight", "NO_DECISION"))
        self.assertEqual((data["snapshot"]["available"], data["snapshot"]["stale"]), (True, False))
        self.assertEqual(data["decisions"][0]["ts"], shadow.iso(NOW))
        self.now = NOW + 700
        self.assertTrue(self.panel().status()["snapshot"]["stale"])

    def test_a_status_change_reaches_the_snapshot_without_a_new_log_line(self):
        decision = Decision(1, HEAD, Action.WAIT, (Stage.REVIEW_B,), "why", "A")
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
        for want in ("HOLD_GATE", "blockView", "guard:override"):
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
                results.append(Result(HEAD, Stage.REVIEW_B, State.PASS, 3))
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
        self.assertEqual(stored("PASS"), ("start", ["recenzja_b"], due))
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
                keys[codex] = {"pr": 7, "sha": HEAD, "stage": "recenzja_b",
                               "outcome": "started", "ts": self.TS}
            else:  # Codex passed already
                keys[codex] = {"pr": 7, "sha": HEAD, "stage": "recenzja_b",
                               "outcome": "result", "ts": self.TS}
            self.write("state/executor.json", {"keys": keys, "results": [
                {"pr": 7, "sha": HEAD, "stage": "recenzja_b", "state": "PASS", "at": self.TS},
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
        self.assertEqual((item["kind"], item["stages"]), ("w_toku", ["recenzja_b"]))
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
        Claude pause; since HOM-1341 review B is a Claude stage and waits too."""
        (start,) = self.tick(self.facts(klasa="B", reviewed=False))
        data = json.load(open(os.path.join(self.dir, "state", "state.json")))
        data["hold"] = {"until": shadow.iso(self.TS + 1000), "reason": "claude-usage"}
        self.write("state/state.json", data)
        self.write("state/executor.json", {"keys": {}, "results": []})  # both keys released
        (item,) = self.upcoming()
        self.assertEqual((item["kind"], item["stages"], item["at"]),
                         ("pauza", ["recenzja_claude", "recenzja_b"], shadow.iso(self.TS + 1200)))
        claude, codex = start.keys
        self.write("state/executor.json", {"keys": {codex: {
            "pr": 7, "sha": HEAD, "stage": "recenzja_b", "outcome": "result", "ts": self.TS}},
            "results": [{"pr": 7, "sha": HEAD, "stage": "recenzja_b", "state": "PASS",
                         "at": self.TS}]})
        (item,) = self.upcoming()  # only Claude is left: it pauses until the hold ends
        self.assertEqual((item["kind"], item["stages"], item["at"], item["until"]),
                         ("pauza", ["recenzja_claude"], shadow.iso(self.TS + 1200),
                          shadow.iso(self.TS + 1000)))

    def test_a2_a_released_start_names_only_its_stage(self):
        b = self.facts(klasa="B", reviewed=False)
        (start,) = self.tick(b)
        self.assertEqual(start.stages, (Stage.REVIEW_CLAUDE, Stage.REVIEW_B))
        self.keys({start.keys[0]: (7, "started")})  # Codex's key was released (api_transient)
        (item,) = self.upcoming()
        self.assertEqual((item["kind"], item["stages"]), ("start", ["recenzja_b"]))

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


OTHER = "b" * 40
MATRIX = {"oracles": {"st": {"kind": "static", "stage": "checks"},
                      "be": {"kind": "behavioral", "stage": "checks"},
                      "gh": {"kind": "behavioral", "stage": "ci"},
                      "ad": {"kind": "behavioral", "stage": "advisory"}},
          "types": [{"id": "any", "name": "every change", "static": ["st"],
                     "behavioral": {"none": "repo-wide"}, "review": ["r1"]},
                    {"id": "merge-guard", "name": "merge-guard", "static": ["st"],
                     "behavioral": ["be", "gh", "ad"], "review": ["r1", "r2"]},
                    {"id": "docs", "name": "documentation", "static": [], "behavioral": ["be"]}]}
SITO = {"pliki": [".ai/platform/engine/merge-guard/kod/merge_guard/web.py", "x.md"], "plikow": 2, "usuniete": ["x.md"],
        "typy": ["any", "merge-guard"],
        "wybrane": [{"ok": True, "rodzaj": "static", "id": "st", "nazwa": "okf", "powod": "typ any",
                     "cache": True, "inne": "drop me"}],
        "pozniej": [{"etap": "ci", "id": "gh"}], "nieznane_pole": "drop me"}


class Views(Base):
    """HOM-891: the per-PR view (`/api/pr?n=`), its stage times, the sieve and the matrix view.
    Every source is a file merge-guard or etap2 already writes; no GitHub, model or usage call."""

    TS = NOW - 100

    def setUp(self):
        super().setUp()
        self.write("merge-guard.env", "")  # no fuse, as in CT 103

    def test_the_host_environment_file_never_leaks_in(self):
        os.remove(self.env_file)
        super().test_the_host_environment_file_never_leaks_in()

    def row(self, pr=7, sha=HEAD, action="WAIT", stages=("recenzja_claude",), keys=(), **statuses):
        base = {"wejscie": "PASS", "ci": "PASS", "run_checks": "PASS", "recenzja_claude": "w_toku",
                "recenzja_b": "nie_dotyczy", "ewaluacja": "nie_dotyczy"}
        return {"pr": pr, "title": "t%d" % pr, "sha": sha, "klasa": "B", "statuses": {**base, **statuses},
                "unknown": {}, "rounds": 0, "max_rounds": 2, "action": action, "gates": [],
                "override": [], "draft": False, "exhausted": False, "stages": list(stages),
                "reason": "r", "keys": list(keys), "until": None, "mode": "LIVE"}

    def snapshot(self, *rows):
        self.write("state/state.json", {"ts": shadow.iso(self.TS), "interval": 300, "prs": list(rows)})

    def executor(self, keys=None, results=(), wdrozenia=None):
        self.write("state/executor.json", {"keys": keys or {}, "results": list(results),
                                           "wdrozenia": wdrozenia or {}})

    def key(self, stage, ts, outcome="started", detail="", action="start", pr=7, sha=HEAD):
        return {"mg:%d:%s:%s:%s" % (pr, sha, stage, action): {
            "pr": pr, "sha": sha, "stage": stage, "action": action.upper(), "ts": ts,
            "outcome": outcome, "detail": detail}}

    def etap2(self, sha, result=None, ext="json", at=None):
        path = self.write("etap2/%s.%s" % (sha, ext), result if result is not None else "")
        if at:
            os.utime(path, (at, at))
        return path

    def view(self, pr=7, **kw):
        return self.panel(**kw).pr(pr)

    def panel(self, account=None, env=None, alive=lambda pid: False):
        return web.Panel(self.log, account or self.account(), env or {}, clock=lambda: self.now,
                         env_file=self.env_file, alive=alive)

    # ---------- HOM-1011: „Dodaj rundy” ----------
    def test_hom1011_offer_only_for_used_up_rounds(self):
        self.snapshot(self.row())
        self.assertIsNone(self.view()["dodaj_rundy"])
        self.snapshot(dict(self.row(action="ESCALATE"), exhausted=True, rounds=2,
                           title="Coś (HOM-45)"))
        self.assertEqual(self.view()["dodaj_rundy"],
                         {"od": 1, "do": engine.MAX_EXTRA, "bazowe": engine.MAX_ROUNDS,
                          "hom": "HOM-45", "port": 8091})
        # 7 burned at base 6 against a grant of 1: the reporter's rule names the grant
        self.snapshot(dict(self.row(action="WAIT_OWNER"), exhausted=True, rounds=8, max_rounds=7,
                           title=None))
        offer = self.view()["dodaj_rundy"]
        self.assertEqual((offer["od"], offer["hom"]), (3, None))
        # an escalation that is not about rounds, or a non-owner action: no offer
        self.snapshot(dict(self.row(action="ESCALATE"), exhausted=False))
        self.assertIsNone(self.view()["dodaj_rundy"])
        self.snapshot(dict(self.row(action="WAIT"), exhausted=True))
        self.assertIsNone(self.view()["dodaj_rundy"])

    def test_hom1011_status_rows_carry_the_offer_per_pr(self):
        self.snapshot(dict(self.row(pr=7, action="WAIT_OWNER"), exhausted=True, rounds=2,
                           title="A (HOM-5)"), self.row(pr=8))
        rows = {r["pr"]: r for r in self.panel().status()["prs"]}
        self.assertEqual(rows[7]["dodaj_rundy"]["od"], 1)
        self.assertEqual(rows[7]["dodaj_rundy"]["hom"], "HOM-5")
        self.assertIsNone(rows[8]["dodaj_rundy"])

    # ---------- HOM-1251: „Odrzuć uwagi B” ----------
    def test_hom1251_b_offer_only_for_a_codex_fail_of_class_b(self):
        self.snapshot(dict(self.row(action="RETURN_FOR_FIX", recenzja_b="FAIL"), title="X (HOM-9)"))
        self.assertEqual(self.view()["odrzuc_b"], {"sha": HEAD, "hom": "HOM-9", "port": 8091})
        rows = {r["pr"]: r for r in self.panel().status()["prs"]}
        self.assertEqual(rows[7]["odrzuc_b"]["sha"], HEAD)
        for row in (self.row(recenzja_b="PASS"), self.row(recenzja_b="odrzucona"),
                    dict(self.row(recenzja_b="FAIL"), klasa="C"),
                    dict(self.row(recenzja_b="FAIL"), sha="abc")):
            self.snapshot(row)
            self.assertIsNone(self.view()["odrzuc_b"], row)

    def test_hom1011_offer_matches_the_owner_line(self):
        row = dict(self.row(action="WAIT_OWNER"), exhausted=True, rounds=3, max_rounds=3)
        self.assertIn("`7 %d HOM-n`" % web.rounds_offer(row)["od"],
                      web.github_reporter.owner_line(row))

    # ---------- A2: the eval ----------
    def test_a2_eval_state_with_the_run_id_only(self):
        for status, want in (("brak", "brak"), ("PASS", "przeszla"), ("FAIL", "odmowa"),
                             ("za_main", "za_main"), ("nie_dotyczy", "nie_dotyczy"),
                             ("nieznane_1", "nieznane"), ("LIMIT", "LIMIT")):
            self.snapshot(self.row(ewaluacja=status))
            self.assertEqual(self.view()["ewaluacja"]["stan"], want, status)
        self.snapshot(self.row(ewaluacja="w_toku"))
        self.executor(self.key("ewaluacja", self.TS, detail="ewaluacja: started run 0123abcd4567 "
                               + TOKEN))
        view = self.view()
        self.assertEqual(view["ewaluacja"], {"stan": "trwa", "przebieg": "0123abcd4567"})
        self.assertNotIn("sk-ant", json.dumps(view))

    def test_unknown_pr_and_no_snapshot(self):
        self.assertIsNone(self.view())
        self.snapshot(self.row(pr=8))
        self.assertIsNone(self.view(7))
        self.assertEqual(self.view(8)["pr"], 8)

    # ---------- A3, A7: stage 2 and its sieve ----------
    def result(self, sito=SITO, **more):
        return {"sha": HEAD, "pr": 7, "klasa": "B", "czas": "2027-01-15T08:00:00Z", "ok": True,
                "findings": ["x"], "przebieg": "123-abc", "main": OTHER,
                "run_checks": {"ok": True, "exit": 0, "failed": None, "koniec": "2027-01-15T08:01:08Z",
                               "tail": "SECRET-TAIL " + TOKEN, **({"sito": sito} if sito else {})},
                "k1_k3": {"wymagany": True, "ok": True, "exit": 0, "findings": ["K1 " + TOKEN]},
                "model_prompt": {"paths": ["CLAUDE.md"], "zawiera_main": True, "ok": True},
                "plan_wdrozenia": {"wymagany": False, "ok": True, "cele": [], "braki": []}, **more}

    def test_a3_a7_stage2_result_with_the_sieve(self):
        self.snapshot(self.row())
        self.etap2(HEAD, self.result(), at=self.TS - 50)
        view = self.view()
        e = view["etap2"]
        self.assertEqual((e["stan"], e["ok"], e["exit"], e["czas"], e["koniec"]),
                         ("wynik", True, 0, "2027-01-15T08:00:00Z", "2027-01-15T08:01:08Z"))
        # review B 3c0f63bf (B3): K1-K3 findings are script output: only whether it passed
        self.assertEqual(e["k1_k3"], {"wymagany": True, "ok": True})
        self.assertEqual(e["model_prompt"], {"paths": ["CLAUDE.md"]})
        self.assertEqual(e["sito"]["typy"], ["any", "merge-guard"])
        self.assertEqual(e["sito"]["wybrane"], [{"ok": True, "rodzaj": "static", "id": "st",
                                                 "nazwa": "okf", "powod": "typ any", "cache": True}])
        self.assertEqual(e["sito"]["pozniej"], [{"etap": "ci", "id": "gh"}])
        self.assertEqual((e["sito"]["plikow"], e["sito"]["usuniete"]), (2, ["x.md"]))
        self.assertNotIn("nieznane_pole", e["sito"])
        text = json.dumps(view)
        for banned in ("SECRET-TAIL", "sk-ant", "tail", "123-abc"):
            self.assertNotIn(banned, text)

    def test_a7_capped_lists(self):
        sito = dict(SITO, pliki=["f%d" % i for i in range(500)], plikow=500,
                    typy=["t" * 500] * 300)
        self.snapshot(self.row())
        self.etap2(HEAD, self.result(sito=sito, plan_wdrozenia={
            "wymagany": True, "ok": False, "braki": ["b" * 900] * 50}))
        e = self.view()["etap2"]
        self.assertEqual((len(e["sito"]["pliki"]), e["sito"]["plikow"]), (100, 500))
        self.assertLessEqual(len(e["sito"]["typy"]), 100)
        self.assertLessEqual(max(len(t) for t in e["sito"]["typy"]), 120)
        self.assertLessEqual(len(e["plan_wdrozenia"]["braki"]), 10)
        self.assertLessEqual(max(len(b) for b in e["plan_wdrozenia"]["braki"]), 200)

    def test_a7_a_result_before_hom894_has_no_sieve(self):
        self.snapshot(self.row())
        self.etap2(HEAD, self.result(sito=None))
        e = self.view()["etap2"]
        self.assertEqual((e["stan"], e["sito"], e["koniec"]), ("wynik", None, "2027-01-15T08:01:08Z"))
        old = self.result(sito=None)
        del old["run_checks"]["koniec"]
        self.etap2(HEAD, old)
        self.assertIsNone(self.view()["etap2"]["koniec"])
        with open(web.PAGE, encoding="utf-8") as f:
            self.assertIn("brak sita", f.read())

    def test_a3_running_failed_missing_and_broken(self):
        self.snapshot(self.row())
        self.assertEqual(self.view()["etap2"]["stan"], "brak")
        self.etap2(HEAD, "4242", ext="lock", at=self.TS - 30)
        self.assertEqual(self.view(alive=lambda pid: pid == 4242)["etap2"],
                         {"stan": "trwa", "od": shadow.iso(self.TS - 30)})
        self.assertEqual(self.view()["etap2"]["stan"], "brak")  # a dead pid: not running
        self.etap2(HEAD, TOKEN, ext="err")
        view = self.view()
        self.assertEqual(view["etap2"]["stan"], "blad")
        self.assertNotIn("sk-ant", json.dumps(view))
        for broken in ("{", "[]", json.dumps(dict(self.result(), sha=OTHER)),
                       json.dumps(dict(self.result(), run_checks="x", k1_k3=[1]))):
            self.etap2(HEAD, broken)
            self.assertIn(self.view()["etap2"]["stan"], ("blad", "wynik"), broken[:30])

    def test_a3_a_row_with_a_bad_sha_reads_no_file(self):
        self.snapshot(dict(self.row(), sha="../../" + HEAD))
        self.write("x/../../%s.json" % HEAD, self.result())
        self.assertEqual(self.view()["etap2"]["stan"], "brak")

    # ---------- A4: the times of the current head ----------
    def test_a4_stage_times_of_the_current_head(self):
        self.snapshot(self.row(recenzja_b="FAIL"))
        keys = {**self.key("run_checks", self.TS - 400),
                **self.key("recenzja_claude", self.TS - 200, detail="przebieg 3f2a9c1d"),
                **self.key("recenzja_b", self.TS - 200, outcome="result")}
        self.executor(keys, [{"pr": 7, "sha": HEAD, "stage": "recenzja_b", "state": "FAIL",
                              "at": self.TS - 80, "detail": TOKEN}])
        self.etap2(HEAD, self.result(), at=self.TS - 300)
        self.logged(self.record(pr=7, stage="ci", status="w_toku", ts=shadow.iso(self.TS - 900)),
                    self.record(pr=7, stage="ci", status="PASS", ts=shadow.iso(self.TS - 600)))
        view = self.view()
        times = {e["etap"]: e for e in view["etapy"]}
        self.assertEqual([e["etap"] for e in view["etapy"]],
                         ["wejscie", "ci", "run_checks", "ewaluacja", "recenzja_claude",
                          "recenzja_b", "scalenie"])
        rc = times["run_checks"]
        self.assertEqual((rc["start"], rc["koniec"], rc["trwa_s"], rc["przyblizony"]),
                         (shadow.iso(self.TS - 400), shadow.iso(self.TS - 300), 100, False))
        claude = times["recenzja_claude"]
        self.assertEqual((claude["koniec"], claude["trwa_s"], claude["w_toku"], claude["przebieg"]),
                         (None, 300, True, "3f2a9c1d"))
        codex = times["recenzja_b"]
        self.assertEqual((codex["status"], codex["trwa_s"], codex["przyblizony"]), ("FAIL", 120, False))
        ci = times["ci"]  # no key: both ends from the log, approximate
        self.assertEqual((ci["start"], ci["trwa_s"], ci["przyblizony"]),
                         (shadow.iso(self.TS - 900), 300, True))
        ev = times["ewaluacja"]
        self.assertEqual((ev["status"], ev["start"], ev["trwa_s"]), ("nie_dotyczy", None, None))
        self.assertNotIn("sk-ant", json.dumps(view))

    def test_a4_the_log_of_this_head_only(self):
        self.snapshot(self.row())
        self.logged(self.record(pr=7, ts="2027-01-15T08:00:00Z"),
                    dict(self.record(pr=7, ts="2027-01-15T08:01:00Z"), sha=OTHER),
                    self.record(pr=8, ts="2027-01-15T08:02:00Z"),
                    self.record(pr=7, stage="run_checks", ts="2027-01-15T08:03:00Z"))
        self.assertEqual([r["ts"] for r in self.view()["log"]],
                         ["2027-01-15T08:03:00Z", "2027-01-15T08:00:00Z"])

    def test_a4_merged_prs_history_from_the_log(self):
        self.snapshot()
        self.executor(wdrozenia={
            "7": {"pr": 7, "sha": HEAD, "klasa": "B", "merged_at": self.TS, "status": "wdrozone"},
            "8": {"pr": 8, "sha": OTHER, "klasa": "A", "merged_at": self.TS - 10, "status": "brak"}})
        self.logged(self.record(pr=7, stage="ci", status="w_toku", ts=shadow.iso(self.TS - 1000)),
                    self.record(pr=7, stage="ci", status="PASS", ts=shadow.iso(self.TS - 700)),
                    self.record(pr=7, stage="run_checks", status="w_toku", ts=shadow.iso(self.TS - 700)),
                    self.record(pr=7, stage="run_checks", status="PASS", ts=shadow.iso(self.TS - 400)),
                    self.record(pr=7, stage="scalenie", action="MERGE", status="brak",
                                ts=shadow.iso(self.TS - 120)))
        history = {h["pr"]: h for h in self.panel().status()["historia"]}
        seven = history[7]
        self.assertEqual((seven["w_dzienniku"], seven["calosc_s"], seven["przyblizony"]),
                         (True, 1000, True))
        self.assertEqual((seven["etapy"]["ci"], seven["etapy"]["run_checks"]), (300, 300))
        self.assertIsNone(seven["etapy"]["recenzja_claude"])
        # review B 3c0f63bf (B5): the merge too, from the first MERGE line of the head to the merge
        self.assertEqual(seven["etapy"]["scalenie"], 120)
        eight = history[8]  # older than the log tail: said so, never zeros
        self.assertEqual((eight["w_dzienniku"], eight["calosc_s"], eight["etapy"]), (False, None, None))

    def test_hom1088_a1_a_removed_status_in_the_old_log_still_ends_a_stage(self):
        """Retained log lines keep statuses the engine no longer has (review B of #1006, B1)."""
        def line(status, ago):
            return self.record(pr=7, stage="recenzja_b", status=status,
                               ts=shadow.iso(self.TS - ago))
        self.snapshot(self.row(recenzja_b="PASS"))
        self.executor(wdrozenia={
            "7": {"pr": 7, "sha": HEAD, "klasa": "B", "merged_at": self.TS, "status": "wdrozone"}})
        self.logged(line("w_toku", 900), line("doradczo", 700), line("PASS", 100))
        history = self.panel().status()["historia"][0]
        self.assertEqual(history["etapy"]["recenzja_b"], 200)
        codex = {e["etap"]: e for e in self.view()["etapy"]}["recenzja_b"]
        self.assertEqual(codex["trwa_s"], 200)

    # ---------- the first line: what now, does the owner act ----------
    def test_the_owner_line(self):
        self.snapshot(self.row(action="ESCALATE", stages=("recenzja_claude",)))
        view = self.view()
        self.assertEqual((view["teraz"]["kind"], view["wlasciciel"]), ("eskalacja", True))
        self.snapshot(self.row())
        view = self.view()
        self.assertEqual((view["teraz"]["kind"], view["wlasciciel"]), ("w_toku", False))

    def test_a5_views_ask_no_usage_and_start_nothing(self):
        self.snapshot(self.row())
        self.etap2(HEAD, self.result())
        self.write("matrix.json", MATRIX)

        def forbidden(*a, **kw):
            raise AssertionError("a started process: %r" % (a,))
        panel = self.panel()
        with mock.patch("subprocess.Popen", forbidden):
            for _ in range(3):
                panel.pr(7)
                panel.macierz()
        self.assertEqual(self.asked, [])

    # ---------- owed from v1: SYNC and the retry text ----------
    def test_sync_is_announced(self):
        self.snapshot(self.row(action="SYNC", stages=("run_checks",)))
        self.executor()
        (item,) = [u for u in self.panel().status()["upcoming"] if u["pr"] == 7]
        self.assertEqual((item["kind"], item["at"]), ("sync", shadow.iso(self.TS + 300)))
        sync = "mg:7:%s%s" % (HEAD, engine.SYNC)
        self.executor({sync: {"pr": 7, "sha": HEAD, "outcome": "synced", "ts": self.TS}})
        (item,) = [u for u in self.panel().status()["upcoming"] if u["pr"] == 7]
        self.assertEqual((item["kind"], item["at"]), ("sync", None))
        self.executor({sync: {"pr": 7, "sha": HEAD, "outcome": "failed", "ts": self.TS},
                       sync + engine.SYNC_FAILED: {"pr": 7, "sha": HEAD, "outcome": "failed",
                                                   "ts": self.TS}})
        (item,) = [u for u in self.panel().status()["upcoming"] if u["pr"] == 7]
        self.assertEqual(item["kind"], "eskalacja")
        self.executor({sync: {"pr": 7, "sha": HEAD, "outcome": "conflict", "ts": self.TS},
                       sync + ":conflict": {"pr": 7, "sha": HEAD, "outcome": "conflict",
                                            "ts": self.TS}})
        (item,) = [u for u in self.panel().status()["upcoming"] if u["pr"] == 7]
        self.assertEqual(item["kind"], "poprawka")

    def test_retry_budget_for_the_page(self):
        self.assertEqual(self.panel().status()["retries"], engine.MAX_UNKNOWN_RETRIES)
        with open(web.PAGE, encoding="utf-8") as f:
            page = f.read()
        self.assertIn("ponowienie ", page)
        self.assertNotIn('"nieznane: "', page)

    # ---------- A8: the matrix view ----------
    def test_a8_types_with_the_open_prs_that_hit_them(self):
        self.write("matrix.json", MATRIX)
        self.snapshot(self.row(pr=7), self.row(pr=8, sha=OTHER), self.row(pr=9, sha="c" * 40))
        self.etap2(HEAD, self.result())
        self.etap2(OTHER, dict(self.result(sito=None), sha=OTHER))
        m = self.panel().macierz()
        types = {t["id"]: t for t in m["typy"]}
        self.assertEqual([t["id"] for t in m["typy"]], ["any", "merge-guard", "docs"])
        self.assertEqual(types["merge-guard"]["wyrocznie"], {"checks": 2, "ci": 1, "advisory": 1})
        self.assertEqual(types["any"]["wyrocznie"], {"checks": 1})
        self.assertEqual((types["merge-guard"]["recenzja"], types["merge-guard"]["prs"]), (2, [7]))
        self.assertEqual((types["any"]["prs"], types["docs"]["prs"]), ([7], []))
        self.assertEqual(m["bez_sita"], [8, 9])

    def test_a8_nightly_replay_summary(self):
        self.assertIsNone(self.panel().macierz()["powtorka"])
        self.write("claude-usage/macierz-replay.json", {
            "ts": 1800000000, "aktualizacja": "04.12 05:05", "zakres": "a .. b", "wersja": "x" * 900,
            "starty": "3 z 3 zgodne", "decyzje": "5 z 6 zgodne", "roznice": "1: HOM-1",
            "punkty": 40, "bez_stanu": 2, "czas": "6,1 s", "sekret": TOKEN})
        r = self.panel().macierz()["powtorka"]
        self.assertEqual((r["starty"], r["punkty"], r["bez_stanu"], r["roznice"]),
                         ("3 z 3 zgodne", 40, 2, "1: HOM-1"))
        self.assertNotIn("sekret", r)
        self.assertLessEqual(len(r["wersja"]), 200)

    def test_a8_broken_files_are_not_a_500(self):
        for matrix in ("{", "[]", {"types": "x"}, {"types": [1, {"id": 5}], "oracles": []}):
            self.write("matrix.json", matrix)
            self.write("claude-usage/macierz-replay.json", "[1]")
            m = self.panel().macierz()
            self.assertEqual((m["typy"], m["powtorka"]), ([], None))


class ViewsServer(Server):
    """HOM-891: the two new GET paths, their bad requests, and that they write nothing."""

    def test_new_paths_and_bad_numbers(self):
        for path in ("/api/pr?n=x", "/api/pr?n=", "/api/pr", "/api/pr?n=1&n=2", "/api/pr?n=1234567",
                     "/api/pr?n=-1", "/api/pr?n=%2e%2e"):
            self.assertEqual(self.get(path)[0], 400, path)
        self.assertEqual(self.get("/api/pr?n=5")[0], 404)
        for path in ("/api/pr/", "/api/pr/..", "/api/macierz/x"):
            self.assertEqual(self.get(path)[0], 404, path)
        for method in ("POST", "PUT", "DELETE"):
            self.assertEqual(self.get("/api/pr?n=5", method)[0], 501, method)
        code, headers, body = self.get("/api/macierz")
        self.assertEqual((code, headers["Content-Type"]), (200, "application/json"))
        self.assertIn("typy", json.loads(body))

    def test_views_write_and_start_nothing(self):
        self.write("state/state.json", {"ts": shadow.iso(NOW), "interval": 300, "prs": [
            {"pr": 7, "sha": HEAD, "mode": "LIVE", "action": "WAIT", "statuses": {}}]})
        self.write("etap2/%s.json" % HEAD, {"sha": HEAD, "ok": True})

        def tree():
            return {os.path.join(b, n): os.path.getmtime(os.path.join(b, n))
                    for b, _, names in os.walk(self.dir) for n in names}

        def forbidden(*a, **kw):
            raise AssertionError("a started process: %r" % (a,))
        before = tree()
        with mock.patch("subprocess.Popen", forbidden), mock.patch("os.system", forbidden):
            self.assertEqual(self.get("/api/pr?n=7")[0], 200)
            self.assertEqual(self.get("/api/macierz")[0], 200)
        self.assertEqual(tree(), before)

    def test_page_has_the_views(self):
        page = self.get("/")[2].decode()
        for want in ("#pr=", "/api/pr?n=", "/api/macierz", "Przebieg PR-a", "Sito", "Macierz",
                     "brak sita", "historia", "trwa od"):
            self.assertIn(want, page)

    def test_hom1011_page_only_links_to_the_rounds_service(self):
        status, headers, body = self.get("/")
        page = body.decode()
        for want in ("roundsControl", "dodaj_rundy", "/?pr=", "&n=", "o.port", "aria-pressed",
                     "odrzuc_b", "/b?pr=", "&sha="):  # HOM-1251
            self.assertIn(want, page)
        # the TOTP code is never typed into this page (an agent can change it): no field, no POST
        for never in ("one-time-code", "/dodaj", "method: \"POST\""):
            self.assertNotIn(never, page)
        self.assertIn("connect-src 'self';", headers["Content-Security-Policy"])
        self.assertIn("form-action 'none'", headers["Content-Security-Policy"])
        # the panel itself still serves no write: a POST is 501
        self.assertEqual(self.get("/dodaj", "POST")[0], 501)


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

    def test_stage2_and_replay_paths_as_the_dispatcher(self):
        """HOM-891: the panel reads the etap2 dir the dispatcher reads (same env file, same HOME)."""
        for env, want in ((self.env(HOME="/h"), "/h/.local/state/homelab/etap2"),
                          (self.env(HOME="/h", ETAP2_DIR="/e"), "/e"),
                          (self.env(HOME="/h", ETAP2_DIR="/e", MERGE_GUARD_ETAP2_DIR="/m"), "/m")):
            with contextlib.redirect_stdout(io.StringIO()), \
                    mock.patch.object(web, "make_server") as make, mock.patch("threading.Thread"):
                self.assertEqual(web.main([], env), 0)
            self.assertEqual(os.path.normpath(make.call_args[0][0].etap2_dir), os.path.normpath(want))
        with contextlib.redirect_stdout(io.StringIO()), \
                mock.patch.object(web, "make_server") as make, mock.patch("threading.Thread"):
            web.main([], self.env(HOME="/h", MACIERZ_PODSUMOWANIE="/r.json"))
        self.assertEqual(make.call_args[0][0].replay, "/r.json")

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
        r = subprocess.run([sys.executable, "-B", "-m", "merge_guard.web", "--help"], cwd=sources.ROOT,
                           env={**os.environ, "PYTHONPATH": os.path.dirname(sources.HERE)},
                           capture_output=True, timeout=60)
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


class UsageScriptFromResolver(unittest.TestCase):
    """HOM-1157: the panel loads claude-usage from the directory .ai/platform/services/smoke/kod/stosy.py names."""

    def loaded(self):
        """The file the panel's Account loads."""
        return os.path.normpath(web.Account({})._module().__file__)

    def test_today_the_same_file(self):
        self.assertEqual(self.loaded(),
                         os.path.join(sources.ROOT, ".ai", "platform", "engine", "tokens", "kod", "claude-usage"))

    def test_new_root_gives_the_new_file(self):
        real = web.usage_script
        with tempfile.TemporaryDirectory() as root:
            for d in (".ai/modules/tokens/kod", "deploy/tokens"):
                os.makedirs(os.path.join(root, d))
                with open(os.path.join(root, d, "claude-usage"), "w") as f:
                    f.write("X = 1\n")
            with mock.patch.object(web, "usage_script", lambda: real(root)):
                self.assertEqual(self.loaded(), os.path.join(
                    root, ".ai", "modules", "tokens", "kod", "claude-usage"))


if __name__ == "__main__":
    unittest.main()
