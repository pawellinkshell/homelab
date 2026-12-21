#!/usr/bin/env python3
"""Tests of ct101-op (HOM-625): the closed list refuses anything off it and builds fixed argv."""
import importlib.machinery
import importlib.util
import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
_loader = importlib.machinery.SourceFileLoader("ct101op", os.path.join(HERE, "ct101-op"))
_spec = importlib.util.spec_from_loader("ct101op", _loader)
op = importlib.util.module_from_spec(_spec)
_loader.exec_module(op)


class Fake:
    """Records argv of subprocess.run; answers by the first words."""

    def __init__(self, answers=None):
        self.calls, self.answers = [], answers or {}

    def __call__(self, cmd, input=None, **kw):
        self.calls.append((cmd, input))
        key = " ".join(cmd[:3])
        return mock.Mock(returncode=0, stdout=self.answers.get(key, ""), stderr="")


def call(raw, answers=None):
    fake = Fake(answers)
    o, e = io.StringIO(), io.StringIO()
    with mock.patch.object(op.subprocess, "run", fake), mock.patch.object(op, "log"), \
            mock.patch.dict(os.environ, {"SSH_ORIGINAL_COMMAND": raw}), redirect_stdout(o), redirect_stderr(e):
        rc = op.main(["--ssh"])
    return rc, o.getvalue(), e.getvalue(), [c for c, _ in fake.calls], fake


class Refuses(unittest.TestCase):
    def test_off_list(self):
        for raw in ("bash", "docker ps", "cat /etc/shadow", "czytaj /etc/shadow",
                    "czytaj /mnt/crucial/zrzuty-stan/../../etc/passwd", "ps a;b", "ps 'a b'",
                    "ps $(id)", "logs -f", "logs x 99999", "logs x --since=1h", "inspect --format=x",
                    "sonda bash", "usun-obraz -f", "usun-obraz --force x:1", "cache-prune -a",
                    "df /", "obrazy x", "ps 'unterminated", "usun-obraz $(id):1"):
            with self.subTest(raw=raw):
                rc, _, err, calls, _ = call(raw)
                self.assertEqual(rc, 2, err)
                self.assertEqual(calls, [])

    def test_too_long(self):
        self.assertEqual(call("ps " + "a" * 5000)[0], 2)

    def test_empty_is_help(self):
        rc, out, _, calls, _ = call("")
        self.assertEqual((rc, calls), (0, []))
        self.assertIn("czytaj", out)


class Builds(unittest.TestCase):
    def test_ps(self):
        rc, _, _, calls, _ = call("ps paperless")
        self.assertEqual(rc, 0)
        self.assertEqual(calls, [["docker", "ps", "-a", "--filter", "label=com.docker.compose.project=paperless",
                                  "--format", "{{.Names}}\t{{.Status}}"]])

    def test_logs(self):
        self.assertEqual(call("logs immich_server 30")[3], [["docker", "logs", "--since", "30m", "--", "immich_server"]])
        self.assertEqual(call("logs immich_server")[3], [["docker", "logs", "--tail", "200", "--", "immich_server"]])

    def test_inspect_drops_env(self):
        data = [{"Name": "/x", "Image": "sha256:1", "Config": {"Env": ["TOKEN=s"], "Image": "a:1",
                                                              "Labels": {"com.docker.compose.project": "p", "o": "v"}},
                 "State": {"Status": "running", "Health": {"Status": "healthy", "Log": [{"Output": "pw=s"}]}},
                 "Mounts": [{"Source": "/opt"}]}]
        rc, out, _, _, _ = call("inspect x", {"docker inspect --type": json.dumps(data)})
        self.assertEqual(rc, 0)
        self.assertNotIn("TOKEN", out)
        self.assertNotIn("Mounts", out)
        self.assertNotIn("pw=s", out)
        self.assertEqual(json.loads(out)[0]["State"]["Health"], {"Status": "healthy"})
        self.assertEqual(json.loads(out)[0]["Labels"], {"com.docker.compose.project": "p"})

    def test_usun_obraz_never_force(self):
        sha = "sha256:" + "a" * 64
        calls = call(f"usun-obraz {sha} ghcr.io/immich-app/immich-server:v2.1.0 lscr.io:443/x/y:1")[3]
        self.assertEqual(calls, [["docker", "image", "rm", "--", sha, "ghcr.io/immich-app/immich-server:v2.1.0",
                                  "lscr.io:443/x/y:1"]])

    def test_cache_prune(self):
        self.assertEqual(call("cache-prune")[3], [["docker", "builder", "prune", "-af", "--filter", "until=168h"]])
        self.assertEqual(call("cache-prune wszystko")[3], [["docker", "builder", "prune", "-af"]])

    def test_obrazy(self):
        img = {"Id": "sha256:b", "RepoTags": ["a:1"], "RepoDigests": [], "Created": "2026", "Size": 5, "Config": {"Env": ["S=1"]}}
        rc, out, _, _, _ = call("obrazy", {"docker ps -aq": "c1\n", "docker inspect -f": "sha256:b\n",
                                           "docker image ls": "sha256:b\n", "docker image inspect": json.dumps([img])})
        self.assertEqual(rc, 0)
        got = json.loads(out)
        self.assertEqual(got["used"], ["sha256:b"])
        self.assertEqual(got["images"], [{"Id": "sha256:b", "RepoTags": ["a:1"], "RepoDigests": [], "Created": "2026",
                                          "Size": 5}])  # sprzatanie.py label() needs Size (HOM-1929)

    def test_czytaj(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "log.jsonl")
            with open(p, "w") as f:
                f.write('{"a": 1}\n')
            with mock.patch.object(op, "READ", (p, os.path.join(d, "brak"))):
                self.assertEqual(call(f"czytaj {p}")[1], '{"a": 1}\n')
                self.assertEqual(call(f"czytaj {d}/brak")[:2], (0, ""))

    def test_sonda_paperless_pipes_installed_probe(self):
        with tempfile.TemporaryDirectory() as d:
            with open(os.path.join(d, "sonda_paperless.py"), "w") as f:
                f.write("print(1)\n")
            with mock.patch.object(op, "HERE", d):
                rc, _, _, calls, fake = call("sonda paperless")
        self.assertEqual(rc, 0)
        self.assertEqual(calls, [["docker", "exec", "-i", "paperless-webserver-1", "python3", "-"]])
        self.assertEqual(fake.calls[0][1], "print(1)\n")

    def test_sonda_poczta(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "webmail.passwd")
            with open(p, "w") as f:
                f.write("ja@dom.pl:{BLF-CRYPT}$2y$xx\n")
            with mock.patch.object(op, "POCZTA_PASSWD", p):
                calls = call("sonda poczta")[3]
        self.assertEqual(calls, [["docker", "exec", "poczta-dovecot", "doveadm", "mailbox", "list", "-u", "ja@dom.pl"]])


class Files(unittest.TestCase):
    def test_probe_copy_matches_smoke(self):
        with open(os.path.join(HERE, "sonda_paperless.py"), "rb") as a, \
                open(os.path.join(HERE, *[".."] * 5, ".ai", "platform", "services", "smoke", "kod", "sonda_paperless_gotenberg.py"), "rb") as b:
            self.assertEqual(a.read(), b.read(), "cp .ai/platform/services/smoke/kod/sonda_paperless_gotenberg.py .ai/infra/compute/docker/kod/sonda_paperless.py")

    def test_manifest(self):
        with open(os.path.join(HERE, "manifest.json"), encoding="utf-8") as f:
            m = json.load(f)
        self.assertEqual(m["targets"], ["101"])
        self.assertEqual({x["src"] for x in m["files"]}, {"ct101-op", "sonda_paperless.py"})


if __name__ == "__main__":
    unittest.main()
