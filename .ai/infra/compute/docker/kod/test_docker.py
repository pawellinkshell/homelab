#!/usr/bin/env python3
"""Tests of ct101-op (HOM-625): the closed list refuses anything off it and builds fixed argv."""
import importlib.machinery
import importlib.util
import io
import json
import os
import tempfile
import unittest
from contextlib import contextmanager, redirect_stderr, redirect_stdout
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
SMOKE = os.path.join(HERE, *[".."] * 4, "platform", "services", "smoke", "kod")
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


@contextmanager
def modules(d, data):
    """ct101-op reads this module list instead of the installed one."""
    p = os.path.join(d, "moduly.json")
    with open(p, "w", encoding="utf-8") as f:
        f.write(data if isinstance(data, str) else json.dumps(data))
    with mock.patch.object(op, "MODULES", p):
        yield


@contextmanager
def dumps(data):
    """ct101-op reads this dump list instead of the installed one."""
    with tempfile.TemporaryDirectory() as d:
        p = os.path.join(d, "dumps.json")
        with open(p, "w", encoding="utf-8") as f:
            f.write(data if isinstance(data, str) else json.dumps(data))
        with mock.patch.object(op, "DUMPS", p):
            yield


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

    def test_sonda_pipes_the_probe_of_the_stack(self):
        with tempfile.TemporaryDirectory() as d:
            os.makedirs(os.path.join(d, "demo"))
            with open(os.path.join(d, "demo", "demo_probe.py"), "w") as f:
                f.write("print(1)\n")
            with mock.patch.object(op, "APPS", d):
                rc, _, _, calls, fake = call("sonda demo")
                self.assertEqual(rc, 0)
                self.assertEqual(calls, [["docker", "exec", "-i", "demo-webserver-1", "python3", "-"]])
                self.assertEqual(fake.calls[0][1], "print(1)\n")
                for raw in ("sonda other", "sonda ../demo", "sonda demo/../demo", "sonda .."):
                    with self.subTest(raw=raw):
                        rc, _, _, calls, _ = call(raw)
                        self.assertEqual((rc, calls), (2, []))

    def test_sonda_dovecot_from_the_module_list(self):
        with tempfile.TemporaryDirectory() as d:
            users = os.path.join(d, "u.passwd")
            with open(users, "w") as f:
                f.write("ja@dom.pl:{BLF-CRYPT}$2y$xx\n")
            with modules(d, {"files": [], "probes": {"mail": {"kind": "dovecot", "container": "mail-imap",
                                                                "users": "/opt/mail/u.passwd"}}}), \
                    mock.patch.object(op, "open", lambda p, *a, **kw: open(users if p == "/opt/mail/u.passwd" else p,
                                                                          *a, **kw), create=True):
                calls = call("sonda mail")[3]
                self.assertEqual(call("czytaj /opt/mail/u.passwd")[0], 2)   # users is never printed
        self.assertEqual(calls, [["docker", "exec", "mail-imap", "doveadm", "mailbox", "list", "-u", "ja@dom.pl"]])

    def test_module_list_allows_less_when_bad(self):
        good = {"files": ["/opt/demo/stan/a.jsonl"], "probes": {}}
        with tempfile.TemporaryDirectory() as d:
            with modules(d, good):
                self.assertEqual(call("czytaj /opt/demo/stan/a.jsonl")[0], 0)
            bad = ("{", {"files": ["/opt/demo/stan/../../etc/shadow"], "probes": {}},
                   {"files": ["/etc/shadow"], "probes": {}}, {"files": ["/opt/demo/stan/a.jsonl"]},
                   {**good, "probes": {"demo": {"kind": "dovecot", "container": "x;y", "users": "/opt/demo/u"}}})
            for data in bad:
                with self.subTest(data=data), modules(d, data):
                    self.assertEqual(call("czytaj /opt/demo/stan/a.jsonl")[0], 2)
            with mock.patch.object(op, "MODULES", os.path.join(d, "brak.json")):
                self.assertEqual(call("czytaj /opt/demo/stan/a.jsonl")[0], 2)
                self.assertEqual(call("df")[0], 0)   # the rest still works
            with modules(d, {"files": [], "probes": {"demo": {"kind": "other", "container": "c", "users": "/opt/demo/u"}}}):
                rc, _, _, calls, _ = call("sonda demo")
                self.assertEqual((rc, calls), (2, []))


class Dump(unittest.TestCase):
    """HOM-2156: the caller names a stack of the list and nothing else."""
    SPEC = [{"service": "app", "kind": "sqlite", "path": "/data/app.db"}]

    def setUp(self):
        m = dumps({"demo": self.SPEC})
        m.__enter__()
        self.addCleanup(m.__exit__, None, None, None)

    def test_runs_the_installed_script_with_the_listed_databases(self):
        run = [op.sys.executable, "-I", op.DUMP]
        self.assertEqual(call("zrzut demo")[3], [[*run, "dump", "demo", json.dumps(self.SPEC)]])
        self.assertEqual(call("potwierdz demo 0123456789ab")[3], [[*run, "confirm", "demo", "0123456789ab"]])

    def test_failure_passes_through(self):
        with mock.patch.object(Fake, "__call__", lambda *a, **kw: mock.Mock(returncode=1)):
            self.assertEqual(call("zrzut demo")[0], 1)

    def test_refuses(self):
        for raw in ("zrzut", "zrzut other", "zrzut ../demo", "zrzut demo /data/other.db", "zrzut demo '[]'",
                    "zrzut -h", "potwierdz demo", "potwierdz other 0123456789ab", "potwierdz demo main",
                    "potwierdz demo '0123456;id'", "potwierdz demo 0123456789ab x"):
            with self.subTest(raw=raw):
                self.assertEqual(call(raw)[::3], (2, []))

    def test_bad_list_means_no_dump(self):
        for data in ("{", [], {"demo": []}, {"demo": ["db"]}, {"demo": [{"service": "a;b"}]},
                     {"demo": self.SPEC, "../x": self.SPEC}):
            with self.subTest(data=data), dumps(data):
                self.assertEqual(call("zrzut demo")[::3], (2, []))
        with mock.patch.object(op, "DUMPS", os.path.join(HERE, "brak.json")):
            self.assertEqual(call("zrzut demo")[::3], (2, []))

    def test_list_is_what_the_module_contracts_say(self):
        """wdroz.py asks with the databases of its own generated list; another list here = no deploy."""
        with open(os.path.join(SMOKE, "moduly.json"), encoding="utf-8") as f:
            want = {s: e["deploy"]["dumps"] for s, e in json.load(f).items() if "dumps" in e.get("deploy", {})}
        with mock.patch.object(op, "DUMPS", os.path.join(HERE, "dumps.json")):
            self.assertEqual(op.dump_list(), want, "copy deploy.dumps of each stack from the smoke moduly.json to dumps.json")
        self.assertEqual(set(want), {"firefly", "jellyfin", "navidrome", "paperless", "poczta", "spliit"})

    def test_same_script_as_the_smoke_component(self):
        with open(os.path.join(SMOKE, "pre_deploy_dump.py"), "rb") as a, open(os.path.join(HERE, "pre_deploy_dump.py"), "rb") as b:
            self.assertEqual(a.read(), b.read(), "copy the smoke file over the one in this folder")


# What ct101-op allowed before its list came from the module contracts (HOM-2123 A2).
TODAY_READ = {
    "/mnt/crucial/zrzuty-stan/kopia-zdarzenia.jsonl",
    "/opt/pytania/stan/przejecia.jsonl",
    "/opt/paperless/stan/claude-koszty.jsonl",
    "/opt/poczta/stan/claude-koszty.jsonl",
    "/opt/pytania/stan/claude-koszty.jsonl",
}
TODAY_USERS = "/opt/poczta/webmail/sekrety/webmail.passwd"


class SameAsBefore(unittest.TestCase):
    """The generated list (moduly.json in this folder, as installed) allows exactly what the old code did."""

    def setUp(self):
        p = mock.patch.object(op, "MODULES", os.path.join(HERE, "moduly.json"), create=True)
        p.start()
        self.addCleanup(p.stop)

    def test_read_list(self):
        files, probes = op.modules()
        self.assertEqual(set(op.READ) | set(files), TODAY_READ)
        self.assertEqual(len(op.READ) + len(files), len(TODAY_READ))
        self.assertEqual(probes, {"poczta": {"kind": "dovecot", "container": "poczta-dovecot", "users": TODAY_USERS}})
        for path in sorted(TODAY_READ):
            with self.subTest(path=path):
                self.assertEqual(call(f"czytaj {path}")[0], 0)
        for path in (TODAY_USERS, "/opt/poczta/stan/inny.jsonl", "/opt/pytania/stan/claude-koszty.jsonl.1",
                     "/opt/pytania/stan/../stan/przejecia.jsonl", "/opt/pytania/.env"):
            with self.subTest(path=path):
                self.assertEqual(call(f"czytaj {path}")[0], 2)

    def test_dovecot_probe(self):
        opened, real = [], open

        def fake_open(path, *a, **kw):
            opened.append(path)
            return io.StringIO("ja@dom.pl:{BLF-CRYPT}$2y$xx\n") if path == TODAY_USERS else real(path, *a, **kw)

        with mock.patch.object(op, "open", fake_open, create=True):
            calls = call("sonda poczta")[3]
        self.assertEqual([p for p in opened if p != getattr(op, "MODULES", None)], [TODAY_USERS])
        self.assertEqual(calls, [["docker", "exec", "poczta-dovecot", "doveadm", "mailbox", "list", "-u", "ja@dom.pl"]])


class Files(unittest.TestCase):
    def test_manifest(self):
        with open(os.path.join(HERE, "manifest.json"), encoding="utf-8") as f:
            m = json.load(f)
        self.assertEqual(m["targets"], ["101"])
        self.assertEqual({x["src"]: x["dest"] for x in m["files"]},
                         {"moduly.json": op.MODULES, "dumps.json": op.DUMPS, "pre_deploy_dump.py": op.DUMP, "ct101-op": "/usr/local/sbin/ct101-op"})


if __name__ == "__main__":
    unittest.main()
