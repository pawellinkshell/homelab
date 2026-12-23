#!/usr/bin/env python3
"""Tests of .ai/platform/engine/orca/kod/rejestr.py, the Orca run registry client (HOM-659)."""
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
            "ORCA_REJESTR_CONF": os.path.join(self.tmp.name, "none")}, clear=False)
        self.env.start()
        os.environ.pop("ORCA_REJESTR_URL", None)
        # a local start needs claude on PATH (HOM-1002); CI has none
        stub = os.path.join(self.tmp.name, "bin", "claude.exe" if os.name == "nt" else "claude")
        os.makedirs(os.path.dirname(stub))
        open(stub, "w").close()
        os.chmod(stub, 0o755)
        os.environ["PATH"] = os.path.dirname(stub) + os.pathsep + os.environ["PATH"]

    def tearDown(self):
        self.env.stop()
        self.tmp.cleanup()


class RunCostTest(unittest.TestCase):
    """HOM-2010 A1, A2: a missing cost is unknown, a sum names the steps without one."""

    def test_unknown_is_never_zero(self):
        for run, want, text in (
                ({"costUsd": None, "stepsWithoutCost": 2}, (None, 2), "unknown, 2 steps without cost"),
                ({}, (None, 0), "unknown"), ({"costUsd": True}, (None, 0), "unknown"),
                ({"costUsd": "abc"}, (None, 0), "unknown"),
                ({"costUsd": 0.0, "tokensUsed": {"input": 9}}, (None, 0), "unknown"),  # HOM-773
                ({"costUsd": 0}, (0, 0), "0.0000 USD"),
                ({"costUsd": 0.5, "stepsWithoutCost": 1}, (0.5, 1), "0.5000 USD, 1 steps without cost")):
            with self.subTest(run):
                self.assertEqual(rejestr.run_cost(run), want)
                self.assertEqual(rejestr.usd_text(run), text)


class ZrodloTest(Base):
    def test_local_when_dir_exists(self):
        self.assertEqual(rejestr.zrodlo(), ("local", self.dir))

    def test_env_url_forces_http(self):
        os.environ["ORCA_REJESTR_URL"] = "http://x/orca/api/v1/"
        self.assertEqual(rejestr.zrodlo(), ("http", "http://x/orca/api/v1", "", ""))

    def test_conf_gives_url_and_login(self):
        os.environ["ORCA_RUNS_DIR"] = os.path.join(self.tmp.name, "missing")
        conf = os.path.join(self.tmp.name, "orca-rejestr")
        with open(conf, "w") as f:
            f.write('ORCA_REJESTR_URL="http://192.168.51.16/orca/api/v1/"\nORCA_REJESTR_USER=agent\nORCA_REJESTR_PASS=s3\n')
        os.environ["ORCA_REJESTR_CONF"] = conf
        self.assertEqual(rejestr.zrodlo(), ("http", "http://192.168.51.16/orca/api/v1", "agent", "s3"))

    def test_env_url_keeps_conf_login(self):
        conf = os.path.join(self.tmp.name, "orca-rejestr")
        with open(conf, "w") as f:
            f.write("export ORCA_REJESTR_URL=http://c/orca/api/v1\nORCA_REJESTR_USER=u\nORCA_REJESTR_PASS='p'\n")
        os.environ["ORCA_REJESTR_CONF"] = conf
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

    def test_hom1898_find_run_none_or_runtime_error(self):
        write(self.dir, RUN)
        self.assertEqual(rejestr.find_run("abc123")["pr"], 7)
        self.assertIsNone(rejestr.find_run("ffffff"))  # local: no single run
        self.assertIsNone(rejestr.find_run("../etc"))  # bad run id
        for msg, gone in (("orca-rejestr GET /runs/x: HTTP 404 {}", True),
                          ("orca-rejestr GET /runs/x: HTTP 502 {}", False)):
            with mock.patch.object(rejestr, "run", side_effect=rejestr.RejestrError(msg)):
                if gone:
                    self.assertIsNone(rejestr.find_run("abc123def456"))
                else:
                    with self.assertRaises(RuntimeError):
                        rejestr.find_run("abc123def456")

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
        os.makedirs(os.path.join(repo, ".ai", "platform", "engine", "orca", "kod"))
        log = os.path.join(self.tmp.name, "args.json")
        with open(os.path.join(repo, ".ai", "platform", "engine", "orca", "kod", "przebieg"), "w") as f:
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

    def test_hom1450_a1_local_start_eval_needs_mains_workflow(self):
        """HOM-1406 p. 3: a local start-eval from a clone whose agent-eval-rfc.yaml differs from
        origin/main gives an untrusted run (workflowSha), so it is refused; a git error refuses too."""
        import subprocess
        repo = os.path.join(self.tmp.name, "repo")
        wf = os.path.join(repo, ".ai", "orca", "workflows", "agent-eval-rfc.yaml")
        os.makedirs(os.path.dirname(wf))
        os.makedirs(os.path.join(repo, ".ai", "platform", "engine", "orca", "kod"))
        started = os.path.join(self.tmp.name, "started")
        with open(os.path.join(repo, ".ai", "platform", "engine", "orca", "kod", "przebieg"), "w") as f:
            f.write("open(%r, 'w').close()\nprint('run 0123456789ab  workflow agent-eval-rfc')\n" % started)
        os.environ["ORCA_REPO"] = repo
        self.addCleanup(os.environ.pop, "ORCA_REPO", None)
        head = "d" * 40
        with self.assertRaisesRegex(rejestr.RejestrError, "origin/main"):  # not a git repo yet
            rejestr.start_eval(7, head)
        git = lambda *a: subprocess.run(["git", "-C", repo, "-c", "core.autocrlf=false", "-c", "user.name=t", "-c", "user.email=t@t"]
                                        + list(a), check=True, capture_output=True)
        with open(wf, "w") as f:
            f.write("name: agent-eval-rfc\n")
        git("init", "-q")
        git("add", "-A")
        git("commit", "-q", "-m", "main")
        git("update-ref", "refs/remotes/origin/main", "HEAD")
        with open(wf, "a") as f:
            f.write("# branch change\n")
        with self.assertRaisesRegex(rejestr.RejestrError, "differs from origin/main"):
            rejestr.start_eval(7, head)
        self.assertFalse(os.path.exists(started))
        git("checkout", "-q", "--", ".ai")
        self.assertEqual(rejestr.start_eval(7, head), "0123456789ab")
        self.assertTrue(os.path.exists(started))

    def test_hom1002_a1_start_eval_without_claude_starts_no_run(self):
        """A run without claude ends with exit 127 in every agent step and still burns one of the
        two tries per SHA, so start-eval refuses before the engine is called."""
        repo = os.path.join(self.tmp.name, "repo")
        os.makedirs(os.path.join(repo, ".ai", "platform", "engine", "orca", "kod"))
        started = os.path.join(self.tmp.name, "started")
        with open(os.path.join(repo, ".ai", "platform", "engine", "orca", "kod", "przebieg"), "w") as f:
            f.write("open(%r, 'w').close()\nprint('run 0123456789ab  workflow agent-eval-rfc')\n" % started)
        empty = os.path.join(self.tmp.name, "empty")
        os.makedirs(empty)
        with mock.patch.dict(os.environ, {"ORCA_REPO": repo, "PATH": empty}), \
                mock.patch.object(rejestr, "_main_workflow"), \
                mock.patch("sys.stderr") as err:
            self.assertEqual(rejestr.main(["start-eval", "--pr", "7", "--head", "d" * 40]), 2)
        self.assertFalse(os.path.exists(started))
        self.assertIn("PATH=$HOME/.npm-global/bin:$PATH",
                      "".join(c.args[0] for c in err.write.call_args_list))

    def test_start_refuses_other_workflows(self):
        with self.assertRaises(rejestr.RejestrError):
            rejestr.start("host-op", task="x")

    def test_cli_tekst(self):
        write(self.dir, RUN)
        with mock.patch("sys.stdout") as out:
            self.assertEqual(rejestr.main(["tekst", "abc123", "--znacznik", "VERDICT:"]), 0)
        self.assertIn("VERDICT: pass", "".join(c.args[0] for c in out.write.call_args_list))


LONG = "PR: #7\nHead: %s\n| R1 | PASS |\n" % ("a" * 40) + "| Bx | PASS | %s |\n" % ("y" * 60) * 400 \
    + "VERDICT: pass\n"
LONG_RUN = dict(RUN, steps=[{"id": "review-opus", "outputs": {
    "runner": "claude", "summary": LONG.rstrip("\n")[-rejestr.OUTPUT_LIMIT:]}}])


def keep(d, run_id, name, text):
    kept = os.path.join(d, run_id + ".files")
    os.makedirs(kept, exist_ok=True)
    with open(os.path.join(kept, name), "w", encoding="utf-8") as f:
        f.write(text)


class ReviewTextTest(Base):
    """HOM-807: the full review report instead of the run record cut to 20000 characters."""

    def test_limit_matches_engine(self):
        with open(os.path.join(HERE, "silnik.py"), encoding="utf-8") as f:
            src = f.read()
        self.assertIn("OUTPUT_LIMIT = %d" % rejestr.OUTPUT_LIMIT, src)
        for name in rejestr.REVIEW_FILES.values():
            self.assertIn('"%s"' % name, src)

    def test_a1_full_file_local(self):
        self.assertGreater(len(LONG), rejestr.OUTPUT_LIMIT)
        write(self.dir, LONG_RUN)
        keep(self.dir, RUN["id"], "orca-review.md", LONG)
        text = rejestr.review_text(LONG_RUN)
        self.assertEqual(text, LONG)
        self.assertTrue(text.startswith("PR: #7\nHead: "))
        self.assertIn("| R1 | PASS |", text)

    def test_a1_second_review_reads_its_own_file(self):
        run_b = dict(LONG_RUN, workflow="pr-review-b")
        write(self.dir, run_b)
        keep(self.dir, RUN["id"], "orca-review.md", "PR: #7\nVERDICT: fail\n")
        keep(self.dir, RUN["id"], "orca-review-b.md", LONG)
        self.assertEqual(rejestr.review_text(run_b), LONG)

    def test_a3_no_file_marks_cut_text(self):
        write(self.dir, LONG_RUN)
        text = rejestr.review_text(LONG_RUN)
        self.assertTrue(text.startswith("> **Raport obcięty:**"))
        self.assertIn("orca-review.md", text.split("\n")[0])
        self.assertTrue(text.endswith(LONG_RUN["steps"][0]["outputs"]["summary"]))
        self.assertEqual(text.rstrip().splitlines()[-1], "VERDICT: pass")   # verdict line stays last

    def test_a3_short_text_without_file_is_unchanged(self):
        write(self.dir, RUN)
        self.assertEqual(rejestr.review_text(RUN), "PR: #7\nVERDICT: pass")

    def test_a3_file_without_marker_or_link_is_not_used(self):
        write(self.dir, LONG_RUN)
        keep(self.dir, RUN["id"], "orca-review.md", "half a report")
        self.assertTrue(rejestr.review_text(LONG_RUN).startswith("> **Raport obcięty:**"))
        os.remove(os.path.join(self.dir, RUN["id"] + ".files", "orca-review.md"))
        target = os.path.join(self.tmp.name, "elsewhere.md")
        with open(target, "w") as f:
            f.write(LONG)
        os.symlink(target, os.path.join(self.dir, RUN["id"] + ".files", "orca-review.md"))
        self.assertTrue(rejestr.review_text(LONG_RUN).startswith("> **Raport obcięty:**"))

    def test_other_workflows_keep_last_marked(self):
        run = dict(RUN, workflow="higiena")
        write(self.dir, run)
        keep(self.dir, RUN["id"], "orca-review.md", "PR: #1\nVERDICT: fail\n")
        self.assertTrue(rejestr.review_text(run).endswith("VERDICT: pass"))

    def test_review_file_refuses_other_names(self):
        write(self.dir, RUN)
        with self.assertRaises(rejestr.RejestrError):
            rejestr.review_file(RUN["id"], "../abc123def456.json")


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
        elif self.path == "/orca/api/v1/runs/abc123def456/files/orca-review.md":
            self._send(200, {"name": "orca-review.md", "text": LONG})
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

    def test_a2_full_file_over_http(self):  # HOM-807: CT 103 reads the kept file over HTTP
        self.assertEqual(rejestr.review_text(LONG_RUN, src=self.src), LONG)
        self.assertIn(("GET", "/orca/api/v1/runs/abc123def456/files/orca-review.md",
                       "Basic " + base64.b64encode(b"agent:pw").decode()), FakeServer.seen)

    def test_a3_http_404_marks_cut_text(self):
        run_b = dict(LONG_RUN, workflow="pr-review-b")   # the fake server has no orca-review-b.md
        text = rejestr.review_text(run_b, src=self.src)
        self.assertTrue(text.startswith("> **Raport obcięty:** pełnego pliku `orca-review-b.md`"))
        self.assertIn("HTTP 404", text.split("\n")[0])
        self.assertEqual(text.rstrip().splitlines()[-1], "VERDICT: pass")

    def test_unreachable(self):
        with self.assertRaises(rejestr.RejestrError):
            rejestr.runs(("http", "http://127.0.0.1:9/x", "", ""))



if __name__ == "__main__":
    unittest.main()
