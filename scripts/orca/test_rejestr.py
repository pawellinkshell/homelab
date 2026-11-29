#!/usr/bin/env python3
"""Tests of scripts/orca/rejestr.py, the Orca run registry client (HOM-659)."""
import base64
import http.server
import json
import os
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import rejestr  # noqa: E402

RUN = {"id": "abc123def456", "workflow": "pr-review", "status": "done", "pr": 7,
       "createdAt": "2026-11-26T10:00:00Z", "costUsd": 0.5,
       "steps": [{"id": "checkout", "outputs": {"output": "ok"}},
                 {"id": "review-opus", "outputs": {"runner": "claude", "summary": "PR: #7\nVERDICT: fail"}},
                 {"id": "verdict", "outputs": {"output": "VERDICT: no"}},
                 {"id": "review-opus", "outputs": {"runner": "claude", "summary": "PR: #7\nVERDICT: pass"}}]}


def write(d, run):
    with open(os.path.join(d, run["id"] + ".json"), "w", encoding="utf-8") as f:
        json.dump(run, f)


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = os.path.join(self.tmp.name, "runs")
        os.makedirs(self.dir)
        self.env = mock.patch.dict(os.environ, {
            "ORCA_RUNS_DIR": self.dir,
            "CEZAR_API_CONF": os.path.join(self.tmp.name, "none")}, clear=False)
        self.env.start()
        os.environ.pop("ORCA_REJESTR_URL", None)

    def tearDown(self):
        self.env.stop()
        self.tmp.cleanup()


class ZrodloTest(Base):
    def test_local_when_dir_exists(self):
        self.assertEqual(rejestr.zrodlo(), ("local", self.dir))

    def test_env_url_forces_http(self):
        os.environ["ORCA_REJESTR_URL"] = "http://x/orca/api/v1/"
        self.assertEqual(rejestr.zrodlo(), ("http", "http://x/orca/api/v1", "", ""))

    def test_cezar_conf_gives_url_and_login(self):
        os.environ["ORCA_RUNS_DIR"] = os.path.join(self.tmp.name, "missing")
        conf = os.path.join(self.tmp.name, "cezar-api")
        with open(conf, "w") as f:
            f.write('CEZAR_API_URL="http://cezar.home/api/v1"\nCEZAR_API_USER=agent\nCEZAR_API_PASS=s3\n')
        os.environ["CEZAR_API_CONF"] = conf
        self.assertEqual(rejestr.zrodlo(), ("http", "http://cezar.home/orca/api/v1", "agent", "s3"))

    def test_env_url_keeps_cezar_login(self):
        conf = os.path.join(self.tmp.name, "cezar-api")
        with open(conf, "w") as f:
            f.write("export CEZAR_API_URL=http://c/api/v1\nCEZAR_API_USER=u\nCEZAR_API_PASS='p'\n")
        os.environ["CEZAR_API_CONF"] = conf
        os.environ["ORCA_REJESTR_URL"] = "http://h/r"
        self.assertEqual(rejestr.zrodlo(), ("http", "http://h/r", "u", "p"))

    def test_nothing_set_up(self):
        os.environ["ORCA_RUNS_DIR"] = os.path.join(self.tmp.name, "missing")
        with self.assertRaises(rejestr.RejestrError):
            rejestr.zrodlo()

    def test_default_dir_matches_engine(self):
        os.environ.pop("ORCA_RUNS_DIR")
        self.assertEqual(os.path.expanduser(rejestr.DEFAULT_DIR), rejestr.katalog())
        with open(os.path.join(HERE, "silnik.py"), encoding="utf-8") as f:
            self.assertIn('"%s"' % rejestr.DEFAULT_DIR, f.read())


class LocalTest(Base):
    def test_runs_newest_first_and_broken_file_skipped(self):
        write(self.dir, RUN)
        write(self.dir, dict(RUN, id="000000000001", createdAt="2026-11-27T00:00:00Z"))
        with open(os.path.join(self.dir, "ffffffffffff.json"), "w") as f:
            f.write("{half")
        self.assertEqual([r["id"] for r in rejestr.runs()], ["000000000001", "abc123def456"])

    def test_run_by_prefix(self):
        write(self.dir, RUN)
        self.assertEqual(rejestr.run("abc123")["pr"], 7)
        with self.assertRaises(rejestr.RejestrError):
            rejestr.run("ffffff")
        with self.assertRaises(rejestr.RejestrError):
            rejestr.run("../etc")

    def test_messages_only_agent_steps(self):
        self.assertEqual(len(rejestr.messages(RUN)), 2)
        self.assertTrue(rejestr.last_marked(RUN, "VERDICT:").endswith("VERDICT: pass"))
        self.assertEqual(rejestr.last_marked(RUN, "HYGIENE:", "none"), "none")

    def test_archive_only_finished(self):
        write(self.dir, RUN)
        write(self.dir, dict(RUN, id="000000000002", status="running"))
        self.assertTrue(rejestr.archive("abc123def456")["archived"])
        self.assertTrue(rejestr.run("abc123def456")["archived"])
        with self.assertRaises(rejestr.RejestrError):
            rejestr.archive("000000000002")

    def test_start_runs_engine_detached(self):
        repo = os.path.join(self.tmp.name, "repo")
        os.makedirs(os.path.join(repo, "scripts", "orca"))
        log = os.path.join(self.tmp.name, "args.json")
        with open(os.path.join(repo, "scripts", "orca", "przebieg"), "w") as f:
            f.write("import json, os, sys\njson.dump([sys.argv[1:], os.environ['ORCA_RUNS_DIR']], "
                    "open(%r, 'w'))\nprint('run 0123456789ab  workflow pr-review  worktree /w')\n"
                    "print('run 0123456789ab runs in the background')\nsys.exit(3)\n" % log)
        os.environ["ORCA_REPO"] = repo
        try:
            rid = rejestr.start("pr-review", task="PR: #7\nHead: x\n", pr=7)
        finally:
            os.environ.pop("ORCA_REPO")
        self.assertEqual(rid, "0123456789ab")
        with open(log) as f:
            args, runs_dir = json.load(f)
        self.assertEqual(args[:4], ["start", "--workflow", "pr-review", "--detach"])
        self.assertIn("--task", args)
        self.assertEqual(args[args.index("--pr") + 1], "7")
        self.assertEqual(runs_dir, self.dir)

    def test_start_refuses_other_workflows(self):
        with self.assertRaises(rejestr.RejestrError):
            rejestr.start("host-op", task="x")

    def test_cli_tekst(self):
        write(self.dir, RUN)
        with mock.patch("sys.stdout") as out:
            self.assertEqual(rejestr.main(["tekst", "abc123", "--znacznik", "VERDICT:"]), 0)
        self.assertIn("VERDICT: pass", "".join(c.args[0] for c in out.write.call_args_list))


class FakeServer(http.server.BaseHTTPRequestHandler):
    seen = []
    slow = None    # HOM-728: dict = a run this slow POST starts; {} = it starts none
    started = []

    def log_message(self, *a):
        pass

    def _send(self, code, body):
        data = json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        FakeServer.seen.append(("GET", self.path, self.headers.get("Authorization")))
        if self.path == "/orca/api/v1/runs":
            self._send(200, FakeServer.started + [RUN])
        elif self.path == "/orca/api/v1/runs/abc123def456":
            self._send(200, RUN)
        else:
            self._send(404, {"error": "no run"})

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        FakeServer.seen.append(("POST", self.path, body))
        if FakeServer.slow is not None:  # the run starts, the answer comes too late
            if FakeServer.slow:
                FakeServer.started.append(dict(FakeServer.slow, task=body.get("task"),
                                               workflow=body["workflow"],
                                               title=body.get("title")))
            time.sleep(1)
        self._send(201, {"id": "0123456789ab"})


class HttpTest(Base):
    def setUp(self):
        super().setUp()
        self.srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), FakeServer)
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.src = ("http", "http://127.0.0.1:%d/orca/api/v1" % self.srv.server_port, "agent", "pw")
        FakeServer.seen, FakeServer.slow, FakeServer.started = [], None, []

    def tearDown(self):
        self.srv.shutdown()
        self.srv.server_close()
        super().tearDown()

    def test_runs_and_run_with_basic_auth(self):
        self.assertEqual(rejestr.runs(self.src)[0]["id"], RUN["id"])
        self.assertEqual(rejestr.run("abc123def456", self.src)["pr"], 7)
        auth = "Basic " + base64.b64encode(b"agent:pw").decode()
        self.assertEqual(FakeServer.seen[0][2], auth)

    def test_missing_run_is_error(self):
        with self.assertRaisesRegex(rejestr.RejestrError, "HTTP 404"):
            rejestr.run("ffffffffffff", self.src)

    def test_start_posts_body(self):
        self.assertEqual(rejestr.start("higiena", task="scan", src=self.src), "0123456789ab")
        method, path, body = FakeServer.seen[-1]
        self.assertEqual((method, path), ("POST", "/orca/api/v1/runs"))
        self.assertEqual({k: body[k] for k in ("workflow", "task")},
                         {"workflow": "higiena", "task": "scan"})
        # HOM-728 (review 81926eb1 B1): a start tag per request, recovery matches it
        self.assertRegex(body["title"], r"^scan \[start:[0-9a-f]{8}\]$")

    def test_start_timeout_recovers_the_started_run(self):
        """HOM-728 (review 2226b67c B1): the POST answer times out, but the server started the
        run: start() finds it by workflow and task and returns its id instead of failing."""
        old = (rejestr.TIMEOUT, rejestr.RECOVER_S)
        rejestr.TIMEOUT, rejestr.RECOVER_S = 0.3, 2
        now = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        FakeServer.slow = {"id": "fedcba987654", "createdAt": now, "status": "running"}
        try:
            self.assertEqual(rejestr.start("higiena", task="scan 2", src=self.src), "fedcba987654")
            FakeServer.slow = {}  # nothing started: the timeout stays an error
            with self.assertRaisesRegex(rejestr.RejestrError, "timed out"):
                rejestr.start("higiena", task="scan 3", src=self.src)
        finally:
            rejestr.TIMEOUT, rejestr.RECOVER_S = old

    def test_start_timeout_ignores_an_older_run(self):
        """HOM-728 (review 398ccadd B5): a matching run that existed before the POST is not
        the one this POST started; with none new the timeout stays an error."""
        old = (rejestr.TIMEOUT, rejestr.RECOVER_S)
        rejestr.TIMEOUT, rejestr.RECOVER_S = 0.3, 1
        now = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        # same workflow and task: an earlier start, or another caller's overlapping one
        FakeServer.started = [{"id": "aaaaaaaaaaaa", "createdAt": now, "status": "running",
                               "workflow": "higiena", "task": "scan 4",
                               "title": "scan 4 [start:0badc0de]"}]
        FakeServer.slow = {}
        try:
            with self.assertRaisesRegex(rejestr.RejestrError, "timed out"):
                rejestr.start("higiena", task="scan 4", src=self.src)
        finally:
            rejestr.TIMEOUT, rejestr.RECOVER_S = old

    def test_start_eval_names_the_head(self):  # HOM-761
        head = "d" * 40
        self.assertEqual(rejestr.start_eval(7, head, src=self.src), "0123456789ab")
        body = dict(FakeServer.seen[-1][2])
        self.assertRegex(body.pop("title"), r"^agent-eval-rfc: PR #7 ddddddd \[start:[0-9a-f]{8}\]$")
        self.assertEqual(body, {
            "workflow": "agent-eval-rfc", "task": "PR: #7\nHead: %s\n" % head, "pr": 7})
        for bad in ("d" * 7, None):
            with self.assertRaises(rejestr.RejestrError):
                rejestr.start_eval(7, bad, src=self.src)

    def test_unreachable(self):
        with self.assertRaises(rejestr.RejestrError):
            rejestr.runs(("http", "http://127.0.0.1:9/x", "", ""))


class CezarTest(unittest.TestCase):
    SSE = ('event: x\ndata: {"type":"item.completed","item":{"kind":"message","text":"a VERDICT: fail"}}\n\n'
           'data: {"type":"item.completed","item":{"kind":"tool","text":"VERDICT: x"}}\n\n'
           'data: not json\n\n'
           'data: {"type":"item.completed","item":{"kind":"message","text":"b VERDICT: pass"}}\n\n')

    def test_last_marked(self):
        self.assertEqual(rejestr.cezar_messages(self.SSE), ["a VERDICT: fail", "b VERDICT: pass"])
        self.assertEqual(rejestr.cezar_last_marked(self.SSE, "VERDICT:"), "b VERDICT: pass")
        self.assertEqual(rejestr.cezar_last_marked("", "VERDICT:", "d"), "d")


if __name__ == "__main__":
    unittest.main()
