#!/usr/bin/env python3
"""Tests of .ai/platform/engine/orca/kod/orca-rejestr-http, the Orca run registry server for CT 103 (HOM-659)."""
import importlib.machinery
import importlib.util
import json
import os
import re
import subprocess
import tempfile
import threading
import unittest
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))


def load():
    loader = importlib.machinery.SourceFileLoader("orca_rejestr_http", os.path.join(HERE, "orca-rejestr-http"))
    spec = importlib.util.spec_from_loader(loader.name, loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod


srv = load()


def git(cwd, *args):
    subprocess.run(["git"] + list(args), cwd=cwd, check=True, capture_output=True)


FAKE_ENGINE = """import json, os, sys
json.dump([sys.argv[1:], os.environ['ORCA_RUNS_DIR'], os.getcwd()], open(os.environ['FAKE_LOG'], 'w'))
print('run 0123456789ab  workflow x  worktree /w')
sys.exit(3)
"""


class ServerTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        t = self.tmp.name
        srv.RUNS = os.path.join(t, "runs")
        os.makedirs(srv.RUNS)
        for rid, status, created in (("aaaaaaaaaaaa", "done", "2026-11-25T00:00:00Z"),
                                     ("bbbbbbbbbbbb", "running", "2026-11-26T00:00:00Z"),
                                     ("abcabcabcabc", "failed", "2026-11-24T00:00:00Z")):
            with open(os.path.join(srv.RUNS, rid + ".json"), "w") as f:
                json.dump({"id": rid, "status": status, "createdAt": created, "workflow": "proba"}, f)
        # origin with the engine on main, and the server repo cloned from it
        origin = os.path.join(t, "origin")
        os.makedirs(os.path.join(origin, "scripts", "orca"))
        git(origin, "init", "-q", "-b", "main")
        git(origin, "config", "user.email", "t@example.invalid")
        git(origin, "config", "user.name", "t")
        with open(os.path.join(origin, "scripts", "orca", "przebieg"), "w") as f:
            f.write("raise SystemExit('old engine')\n")
        git(origin, "add", ".")
        git(origin, "commit", "-qm", "init")
        srv.REPO = os.path.join(t, "repo")
        git(t, "clone", "-q", origin, srv.REPO)
        with open(os.path.join(origin, "scripts", "orca", "przebieg"), "w") as f:
            f.write(FAKE_ENGINE)
        git(origin, "commit", "-qam", "new engine")   # the server must fast-forward to this
        self.log = os.path.join(t, "engine.json")
        os.environ["FAKE_LOG"] = self.log
        self.httpd = srv.ThreadingHTTPServer(("127.0.0.1", 0), srv.Handler)
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        self.base = "http://127.0.0.1:%d" % self.httpd.server_port

    def tearDown(self):
        self.httpd.shutdown()
        self.httpd.server_close()
        os.environ.pop("FAKE_LOG", None)
        self.tmp.cleanup()

    def call(self, method, path, body=None, raw=None):
        data = raw if raw is not None else (json.dumps(body).encode() if body is not None else None)
        req = urllib.request.Request(self.base + path, data=data, method=method)
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read())

    def test_health(self):  # HOM-1106: Homepage and Gatus probe it without a password
        # HOM-1186 A4: the probe also covers orcad, through `orcad-start health` next to the server
        self.assertEqual(srv.ORCAD_START, os.path.join(HERE, "orcad-start"))
        self.addCleanup(setattr, srv, "ORCAD_START", srv.ORCAD_START)
        srv.ORCAD_START = os.path.join(self.tmp.name, "orcad-start")
        for code, want in (("0", (200, {"ok": True})), ("'SECRET'", (503, {"ok": False}))):
            with open(srv.ORCAD_START, "w") as f:
                f.write("import sys; sys.exit(%s if sys.argv[1:] == ['health'] else 9)" % code)
            self.assertEqual(self.call("GET", "/zdrowie"), want)
        self.assertEqual(self.call("POST", "/zdrowie", body={})[0], 404)

    def test_list_newest_first(self):
        code, data = self.call("GET", "/api/v1/runs")
        self.assertEqual(code, 200)
        self.assertEqual([r["id"] for r in data], ["bbbbbbbbbbbb", "aaaaaaaaaaaa", "abcabcabcabc"])

    def test_one_run_by_id_and_prefix(self):
        self.assertEqual(self.call("GET", "/api/v1/runs/aaaaaaaaaaaa")[1]["status"], "done")
        self.assertEqual(self.call("GET", "/api/v1/runs/abcabc")[1]["status"], "failed")
        self.assertEqual(self.call("GET", "/api/v1/runs/a")[0], 400)     # too short for an id
        with open(os.path.join(srv.RUNS, "aaaaaa000000.json"), "w") as f:
            json.dump({"id": "aaaaaa000000", "status": "done"}, f)
        self.assertEqual(self.call("GET", "/api/v1/runs/aaaaaa")[0], 404)   # two runs match
        self.assertEqual(self.call("GET", "/api/v1/runs/aaaaaa000000")[0], 200)  # exact id wins
        self.assertEqual(self.call("GET", "/api/v1/runs/..%2f..")[0], 400)
        self.assertEqual(self.call("GET", "/api/v1/other")[0], 404)

    def test_review_file(self):  # HOM-807: the full review report for pr-review in CT 103
        kept = os.path.join(srv.RUNS, "aaaaaaaaaaaa.files")
        os.makedirs(kept)
        text = "PR: #7\nHead: %s\n" % ("a" * 40) + "| x |\n" * 5000 + "VERDICT: pass\n"
        with open(os.path.join(kept, "orca-review.md"), "w") as f:
            f.write(text)
        with open(os.path.join(kept, "inny.md"), "w") as f:
            f.write("x")
        os.symlink("/etc/hostname", os.path.join(kept, "orca-review-b.md"))
        code, data = self.call("GET", "/api/v1/runs/aaaaaa/files/orca-review.md")   # prefix
        self.assertEqual((code, data), (200, {"name": "orca-review.md", "text": text}))
        self.assertEqual(self.call("GET", "/api/v1/runs/aaaaaaaaaaaa/files/orca-review-b.md")[0], 404)
        self.assertEqual(self.call("GET", "/api/v1/runs/aaaaaaaaaaaa/files/inny.md")[0], 404)
        self.assertEqual(self.call("GET", "/api/v1/runs/aaaaaaaaaaaa/files/..%2f..%2fx.json")[0], 404)
        self.assertEqual(self.call("GET", "/api/v1/runs/bbbbbbbbbbbb/files/orca-review.md")[0], 404)
        self.assertEqual(self.call("GET", "/api/v1/runs/ffffffffffff/files/orca-review.md")[0], 404)

    def test_start_fast_forwards_and_runs_engine(self):
        code, data = self.call("POST", "/api/v1/runs", {"workflow": "pr-review", "task": "PR: #7\n", "pr": 7})
        self.assertEqual((code, data), (201, {"id": "0123456789ab"}))
        with open(self.log) as f:
            args, runs_dir, cwd = json.load(f)
        self.assertEqual(args[:4], ["start", "--workflow", "pr-review", "--detach"])
        self.assertEqual(args[args.index("--pr") + 1], "7")
        self.assertEqual((runs_dir, cwd), (srv.RUNS, srv.REPO))

    def engine_on_main(self, new, old):  # HOM-1798: new and old path of the engine; None = no file
        origin = os.path.join(self.tmp.name, "origin")
        for rel, text in ((".ai/platform/engine/orca/kod/przebieg", new), ("scripts/orca/przebieg", old)):
            path = os.path.join(origin, rel)
            if text is None:
                git(origin, "rm", "-q", rel)
                continue
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w") as f:
                f.write(text)
            git(origin, "add", rel)
        git(origin, "commit", "-qm", "move")

    def test_start_takes_the_engine_from_the_new_path_first(self):
        self.engine_on_main(FAKE_ENGINE, "raise SystemExit('old engine')\n")
        code, data = self.call("POST", "/api/v1/runs", {"workflow": "pr-review", "task": "PR: #7\n", "pr": 7})
        self.assertEqual((code, data), (201, {"id": "0123456789ab"}))

    def test_start_without_an_engine_fails(self):
        self.engine_on_main(FAKE_ENGINE, None)
        git(os.path.join(self.tmp.name, "origin"), "rm", "-q", ".ai/platform/engine/orca/kod/przebieg")
        git(os.path.join(self.tmp.name, "origin"), "commit", "-qm", "gone")
        code, _ = self.call("POST", "/api/v1/runs", {"workflow": "pr-review", "task": "PR: #7\n", "pr": 7})
        self.assertEqual(code, 503)

    def test_start_eval_allowed(self):  # HOM-761: the merge gate needs a run per PR head
        code, data = self.call("POST", "/api/v1/runs",
                               {"workflow": "agent-eval-rfc", "task": "PR: #7\n", "pr": 7})
        self.assertEqual((code, data), (201, {"id": "0123456789ab"}))

    def test_start_refuses(self):
        cases = [({"workflow": "host-op", "task": "x"}, 403),
                 ({"workflow": "pr-review"}, 400),
                 ({"workflow": "pr-review", "pr": "7; rm"}, 400),
                 ({"workflow": "pr-review", "pr": True}, 400),
                 ({"workflow": "higiena", "issue": "HOM-1 x"}, 400),
                 ({"workflow": "higiena", "task": "x", "title": 5}, 400),
                 ({"workflow": "pr-review", "pr": 7, "issue": "HOM-1"}, 400),
                 ({"workflow": "higiena", "task": "--here"}, 400)]
        for body, want in cases:
            self.assertEqual(self.call("POST", "/api/v1/runs", body)[0], want, body)
        self.assertEqual(self.call("POST", "/api/v1/runs", raw=b"not json")[0], 400)
        self.assertEqual(self.call("POST", "/api/v1/runs", raw=b"[1]")[0], 400)
        self.assertFalse(os.path.exists(self.log))

    def test_body_too_large(self):
        big = json.dumps({"workflow": "higiena", "task": "x" * (srv.MAX_BODY + 1)}).encode()
        self.assertEqual(self.call("POST", "/api/v1/runs", raw=big)[0], 413)

    def test_archive_only_finished(self):
        code, data = self.call("POST", "/api/v1/runs/aaaaaaaaaaaa/archive", {"archived": True})
        self.assertEqual((code, data["archived"]), (200, True))
        self.assertTrue(self.call("GET", "/api/v1/runs/aaaaaaaaaaaa")[1]["archived"])
        self.assertEqual(self.call("POST", "/api/v1/runs/bbbbbbbbbbbb/archive", {"archived": True})[0], 409)


class ConfigTest(unittest.TestCase):
    def test_manifest_and_unit_agree(self):
        with open(os.path.join(HERE, "manifest.json")) as f:
            files = {e["src"]: e for e in json.load(f)["files"]}
        self.assertEqual(files["orca-rejestr-http"]["dest"], "/usr/local/lib/orca-rejestr/orca-rejestr-http")
        self.assertIn("orca-rejestr.service", files["orca-rejestr.service"]["enable"])
        with open(os.path.join(HERE, "orca-rejestr.service")) as f:
            unit = f.read()
        self.assertIn("ExecStart=/usr/bin/python3 -I /usr/local/lib/orca-rejestr/orca-rejestr-http", unit)
        self.assertIn("User=dev", unit)
        self.assertIn("KillMode=process", unit)

    def test_caddy_routes_registry_for_agent_login(self):
        with open(os.path.join(HERE, "Caddyfile")) as f:
            caddy = f.read()
        self.assertIn("handle_path /orca/*", caddy)
        self.assertIn("reverse_proxy 127.0.0.1:%d" % srv.PORT, caddy)
        self.assertIn('!path("/orca/api/v1/*")', caddy)
        # basic auth comes before every proxy
        self.assertLess(caddy.index("basicauth"), caddy.index("handle_path /orca/*"))

    def test_caddy_health_is_the_only_path_without_password(self):  # HOM-1106
        with open(os.path.join(HERE, "Caddyfile")) as f:
            caddy = f.read()
        free = re.search(r"(?ms)^\thandle /orca/zdrowie \{\n(.*?)^\t\}", caddy)
        self.assertIsNotNone(free, "exact-path block handle /orca/zdrowie missing")
        self.assertEqual([l.strip() for l in free.group(1).splitlines() if l.strip()],
                         ["rewrite * /zdrowie", "reverse_proxy 127.0.0.1:%d" % srv.PORT])
        # everything else falls into the catch-all handle with basic auth
        self.assertRegex(caddy, r"(?ms)^\thandle \{\n\t\troute \{\n\t\t\tbasicauth \{")
        self.assertEqual(caddy.count("\thandle "), 2)


if __name__ == "__main__":
    unittest.main()
