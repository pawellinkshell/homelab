#!/usr/bin/env python3
"""Tests for pre_deploy_dump.py (HOM-1990) against a fake docker. Linux only (fcntl).
Run: python3 .ai/platform/services/smoke/kod/test_pre_deploy_dump.py"""
import io
import json
import os
import sqlite3
import subprocess
import sys
import tarfile
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pre_deploy_dump as p  # noqa: E402

DATABASES = [{"service": "db", "files": {"service": "app", "path": "/data"}}]


class Docker:
    """The containers of one stack; `fail` = the first word(s) of the command that fails."""

    def __init__(self):
        self.image = {"db": "postgres:18@sha256:d", "app": "x/app:1@sha256:a", "cron": "homelab/cron:local"}
        self.status = {"db": "running", "app": "running", "cron": "running"}
        self.health, self.fail, self.log, self.tags = {}, None, [], []
        self.tables, self.toc = ["public.a|3", "public.b|0"], 2

    def inspect(self):
        return [{"Id": f"id-{s}", "Image": f"sha256:{self.image[s]}", "Config": {"Image": self.image[s], "Labels": {
                    "com.docker.compose.service": s}},
                 "State": {"Status": self.status[s], **({"Health": {"Status": self.health[s]}} if s in self.health else {})}}
                for s in self.image]

    def check(self, args):
        line = " ".join(args)
        self.log.append(line)
        if self.fail and self.fail in line:
            raise p.Fail(f"fake: {self.fail}")
        return line

    def run(self, args, stdin=None):
        line = self.check(args)
        if args[0] == "ps":
            return "id-db id-app id-cron"
        if args[0] == "inspect":
            return json.dumps(self.inspect())
        if args[0] in ("stop", "start"):
            for i in args[1:]:
                if i.startswith("id-"):
                    self.status[i[3:]] = "exited" if args[0] == "stop" else "running"
        if args[0] == "tag":
            self.tags.append(args[2])
        if "psql" in line:
            return "\n".join(self.tables) + "\n"
        if "--list" in line:
            return "1; 0 0 TABLE DATA public a x\n" * self.toc
        return ""

    def save(self, args, path):
        self.check(args)
        # the dump and the files must be of one moment: nobody but the database runs
        assert [s for s, v in self.status.items() if v == "running"] == ["db"], self.status
        if args[0] == "cp":
            with tarfile.open(path, "w") as t:
                for name in ("data/1.pdf", "data/2.pdf"):
                    t.addfile(tarfile.TarInfo(name), io.BytesIO())
        else:
            open(path, "wb").close()
        return "sha"

    def raw(self, args, **kw):
        """subprocess.run of the best-effort calls (docker rmi, docker start of broken services)."""
        self.log.append(" ".join(args[1:]))
        if args[1] == "rmi":
            self.tags = [t for t in self.tags if t != args[2]]
        return subprocess.CompletedProcess(args, 0)


class Case(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.d, self.n = Docker(), 0
        self.base = os.path.join(d.name, "x")
        clock = mock.Mock(wraps=p.datetime.datetime)
        clock.now.side_effect = self.now
        self.free = 100 * 10**9
        for target, name, value in (
                (p, "ROOT", d.name), (p, "run", self.d.run), (p, "save", self.d.save), (p.time, "sleep", lambda s: None),
                (p.subprocess, "run", self.d.raw), (p.signal, "signal", lambda *a: None), (p.os, "umask", lambda m: 0),
                (p.datetime, "datetime", clock), (p.shutil, "disk_usage", lambda _: mock.Mock(free=self.free))):
            m = mock.patch.object(target, name, value)
            m.start()
            self.addCleanup(m.stop)

    def now(self, tz):
        self.n += 1
        return mock.Mock(strftime=lambda f: f"20261222T0000{self.n:02d}Z")

    def call(self, *argv):
        """(exit code, parsed last line of stdout)."""
        out, self.err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(self.err):
            rc = p.main(list(argv))
        return rc, json.loads(out.getvalue().splitlines()[-1]) if rc == 0 else None

    def dump(self):
        rc, done = self.call("dump", "x", json.dumps(DATABASES))
        self.assertEqual(rc, 0, self.err.getvalue())
        return done

    def folders(self):
        return sorted(f for f in os.listdir(self.base) if f[0] == "2")


class Dump(Case):
    def test_counts_and_a_running_stack_afterwards(self):
        done = self.dump()
        self.assertEqual({k: done[k] for k in ("tables", "rows", "files", "commit")},
                         {"tables": 2, "rows": 3, "files": 2, "commit": None})
        self.assertEqual(done["restore"], done["id"])
        self.assertEqual(set(self.d.status.values()), {"running"})
        self.assertEqual(sorted(os.listdir(os.path.join(self.base, done["id"]))),
                         ["db-db.dump", "files-app.tar", "meta.json"])
        self.assertIn(f"homelab/cron:lkg-{done['id']}", self.d.tags)   # built on the host: only a tag keeps it
        self.assertFalse([t for t in self.d.tags if t.startswith("x/app")])

    def test_every_failure_exits_1_without_a_dump_and_with_the_stack_running(self):
        for fail in ("stop", "psql", "pg_dump", "--list", "/dev/null", "cp ", "tag"):
            with self.subTest(fail):
                self.d.fail = fail
                self.assertEqual(self.call("dump", "x", json.dumps(DATABASES))[0], 1)
                self.assertEqual(self.folders(), [])
                self.assertEqual(set(self.d.status.values()), {"running"})

    def test_failed_restart_is_a_failed_dump(self):
        self.d.fail = "start"
        self.assertEqual(self.call("dump", "x", json.dumps(DATABASES))[0], 1)
        self.assertEqual(self.folders(), [])

    def test_service_not_healthy_again_is_a_failed_dump(self):
        self.d.health["app"] = "healthy"
        stop = self.d.run

        def sick(args, stdin=None):
            if args[0] == "start":
                self.d.health["app"] = "unhealthy"
            return stop(args, stdin)
        ticks = iter(range(0, 10**6, 100))
        with mock.patch.object(p, "run", sick), mock.patch.object(p.time, "monotonic", lambda: next(ticks)):
            self.assertEqual(self.call("dump", "x", json.dumps(DATABASES))[0], 1)
        self.assertIn("not up after the dump: app", self.err.getvalue())
        self.assertEqual(self.folders(), [])

    def test_service_broken_before_does_not_block_its_repair(self):
        self.d.health["app"] = "unhealthy"
        self.dump()
        self.assertIn("start id-app", self.d.log)

    def test_incomplete_dump_or_empty_database_is_refused(self):
        for tables, toc in ((["public.a|3", "public.b|0"], 1), ([], 0)):
            with self.subTest(toc=toc):
                self.d.tables, self.d.toc = tables, toc
                self.assertEqual(self.call("dump", "x", json.dumps(DATABASES))[0], 1)

    def test_low_disk_stops_nothing(self):
        self.free = p.MIN_FREE - 1
        self.assertEqual(self.call("dump", "x", json.dumps(DATABASES))[0], 1)
        self.assertFalse([c for c in self.d.log if c.startswith("stop")])

    def test_bad_spec_is_refused(self):
        for spec in ("[]", "{}", "x", '[{"service": "none"}]', '[{"service": "db", "files": {"service": "none", "path": "/"}}]'):
            with self.subTest(spec):
                self.assertEqual(self.call("dump", "x", spec)[0], 1)
        for argv in ((), ("dump", "x"), ("dump", "../x", "[]"), ("restore", "x", "[]")):
            with self.subTest(argv):
                self.assertEqual(self.call(*argv)[0], 2)

    def test_leftover_of_a_killed_run_is_removed(self):
        os.makedirs(os.path.join(self.base, "20261221T000000Z.part"))
        done = self.dump()
        self.assertEqual(self.folders(), [done["id"]])


class LastGood(Case):
    def deploy(self, version):
        """The dump before an image change, then the change."""
        done = self.dump()
        self.d.image["app"] = f"x/app:{version}@sha256:{version}"
        return done

    def test_two_failed_deploys_restore_the_dump_before_the_first(self):
        self.assertEqual(self.call("confirm", "x", "aaaaaaaaaaaa")[0], 0)
        before_b = self.deploy("b")
        before_c = self.deploy("c")   # b failed: this dump holds a database that b migrated
        self.assertEqual((before_c["restore"], before_c["commit"]), (before_b["id"], "aaaaaaaaaaaa"))
        self.assertNotEqual(before_c["id"], before_c["restore"])

    def test_images_changed_without_a_dump_are_never_paired_with_the_old_commit(self):
        self.call("confirm", "x", "aaaaaaaaaaaa")
        self.d.image["app"] = "x/app:b@sha256:b"   # a bare app-deploy: b migrated, nobody dumped
        before_c = self.deploy("c")
        self.assertEqual((before_c["restore"], before_c["commit"]), (before_c["id"], None))
        before_d = self.deploy("d")   # c failed: still the state before c
        self.assertEqual((before_d["restore"], before_d["commit"]), (before_c["id"], None))

    def test_green_deploy_moves_the_last_good_state(self):
        before_b = self.deploy("b")
        self.call("confirm", "x", "bbbbbbbbbbbb")
        before_c = self.deploy("c")
        self.assertEqual((before_c["restore"], before_c["commit"]), (before_c["id"], "bbbbbbbbbbbb"))
        self.assertIn(before_b["id"], self.folders())
        self.assertIn(f"homelab/cron:lkg-{before_b['id']}", self.d.tags)

    def test_old_dumps_go_but_never_the_one_to_restore(self):
        first = self.deploy("b")["id"]
        for i in range(p.KEEP + 2):
            last = self.deploy(f"c{i}")
        self.assertEqual(last["restore"], first)
        self.assertEqual(len(self.folders()), p.KEEP + 1)
        self.assertEqual(self.folders()[0], first)
        self.assertEqual(sorted(t for t in self.d.tags if "lkg-" in t),
                         [f"homelab/cron:lkg-{i}" for i in self.folders()])


class SqliteDocker(Docker):
    """`cp` gives the files of a real SQLite database; only its service may be stopped meanwhile."""
    files, down = {}, ["app"]

    def save(self, args, path, stderr=None):
        self.check(args)
        assert [s for s, v in self.status.items() if v != "running"] == self.down, self.status
        source = args[1].split(":", 1)[1]
        if source not in self.files:
            open(path, "wb").close()
            stderr.write(f"Error response from daemon: Could not find the file {source} in container x".encode())
            raise p.Fail("docker cp: exit 1")
        with tarfile.open(path, "w") as t:
            member = tarfile.TarInfo(os.path.basename(source))
            member.size = len(self.files[source])
            t.addfile(member, io.BytesIO(self.files[source]))
        return "sha"


class Sqlite(Case):
    """HOM-2156: a real database, as a service killed in the middle leaves it (rows only in the -wal)."""
    SPEC = [{"service": "app", "kind": "sqlite", "path": "/data/app.db"}]

    def setUp(self):
        with mock.patch.object(sys.modules[__name__], "Docker", SqliteDocker):
            super().setUp()
        self.d.files = self.database()

    def database(self, name="/data/app.db"):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "app.db")
            db = sqlite3.connect(path)
            db.executescript("PRAGMA journal_mode = WAL; PRAGMA wal_autocheckpoint = 0;"
                             "CREATE TABLE a (x); INSERT INTO a VALUES (1), (2);"
                             "CREATE TABLE \"b \"\"q\" (x); CREATE VIRTUAL TABLE f USING fts5(x, content='');"
                             "INSERT INTO f (rowid, x) VALUES (1, 'secret word');"
                             "PRAGMA wal_checkpoint(TRUNCATE); INSERT INTO a VALUES (3);")
            files = {}
            for side in ("", "-wal", "-shm"):
                with open(path + side, "rb") as f:
                    files[name + side] = f.read()
            db.close()
        self.assertTrue(files[name + "-wal"])
        return files

    def sqlite(self, spec=None):
        return self.call("dump", "x", json.dumps(spec or self.SPEC))

    def refused(self, text, spec=None):
        self.assertEqual(self.sqlite(spec)[0], 1)
        self.assertIn(text, self.err.getvalue())
        self.assertEqual(os.listdir(self.base), [".lock"])
        self.assertEqual(set(self.d.status.values()), {"running"})

    def test_the_copy_is_whole_and_only_its_service_stopped(self):
        """A1"""
        rc, done = self.sqlite()
        self.assertEqual(rc, 0, self.err.getvalue())
        self.assertEqual([c for c in self.d.log if c.startswith(("stop", "start"))], ["stop -t 60 id-app", "start id-app"])
        self.assertEqual(set(self.d.status.values()), {"running"})
        self.assertEqual((done["tables"], done["rows"], done["databases"]), (2, 3, self.SPEC))
        folder = os.path.join(self.base, done["id"])
        self.assertEqual(sorted(os.listdir(folder)), ["db-app.sqlite", "meta.json"])
        meta = p.read_json(os.path.join(folder, "meta.json"))["databases"]["app"]
        self.assertEqual(meta["rows"], {"a": 3, 'b "q': 0})   # row 3 was only in the -wal
        with open(os.path.join(folder, "db-app.sqlite"), "rb") as f:
            self.assertEqual(meta["sha256"], p.hashlib.sha256(f.read()).hexdigest())
        db = sqlite3.connect(os.path.join(folder, "db-app.sqlite"))
        self.addCleanup(db.close)
        self.assertEqual(db.execute("SELECT count(*) FROM a").fetchone(), (3,))

    def test_no_side_files(self):
        path = self.SPEC[0]["path"]
        self.d.files = {path: self.d.files[path]}   # a clean stop: -wal gone, all in the main file
        rc, done = self.sqlite()
        self.assertEqual((rc, done["rows"]), (0, 2))

    def test_bad_database_leaves_no_dump_and_a_running_service(self):
        """A2"""
        path, good = self.SPEC[0]["path"], self.d.files
        empty = b""   # SQLite opens an empty file as a database without tables
        page = 4096
        torn = good[path][:page] + b"\xff" * page + good[path][2 * page:]
        for name, files, text in (
                ("missing", {}, "Could not find the file"), ("not a database", {path: b"x" * 9000}, "not a database"),
                ("no tables", {path: empty}, "no tables"), ("damaged", {path: torn}, "")):
            with self.subTest(name):
                self.d.files = files
                self.refused(text)

    def test_no_space_for_the_copy(self):
        """A2: also when the database is bigger than what is left."""
        size = len(self.d.files[self.SPEC[0]["path"]])
        self.free = p.MIN_FREE + size - 1
        self.refused("GB free")
        self.free = p.MIN_FREE - 1
        self.refused("GB free")

    def test_failed_side_file_or_restart(self):
        for fail in ("app.db-wal", "stop"):
            with self.subTest(fail):
                self.d.fail = fail
                self.refused("fake: ")
        self.d.fail = "start"
        self.assertEqual(self.sqlite()[0], 1)
        self.assertEqual(self.folders(), [])

    def test_service_stopped_before_stays_stopped(self):
        self.d.status["app"] = "exited"
        self.assertEqual(self.sqlite()[0], 0, self.err.getvalue())
        self.assertFalse([c for c in self.d.log if c.startswith(("stop", "start"))])
        self.assertEqual(self.d.status["app"], "exited")

    def test_two_databases_of_two_services(self):
        self.d.down = ["app", "cron"]
        self.d.files.update(self.database("/c/c.db"))
        rc, done = self.sqlite([*self.SPEC, {"service": "cron", "kind": "sqlite", "path": "/c/c.db"}])
        self.assertEqual((rc, done["tables"], done["rows"]), (0, 4, 6), self.err.getvalue())
        self.assertEqual(set(self.d.status.values()), {"running"})


class Stream(unittest.TestCase):
    """The real save() against a fake `docker` on PATH."""

    def save(self, script, free=100 * 10**9):
        with tempfile.TemporaryDirectory() as d:
            exe = os.path.join(d, "docker")
            with open(exe, "w", encoding="utf-8") as f:
                f.write("#!/bin/sh\n" + script)
            os.chmod(exe, 0o755)
            with mock.patch.dict(os.environ, {"PATH": f"{d}:{os.environ['PATH']}"}), \
                    mock.patch.object(p, "ROOT", d), \
                    mock.patch.object(p.shutil, "disk_usage", lambda _: mock.Mock(free=free)):
                sha = p.save(["exec"], os.path.join(d, "out"))
                with open(os.path.join(d, "out"), "rb") as f:
                    return sha, f.read()

    def test_checksum_of_what_was_written(self):
        self.assertEqual(self.save("printf abc"),
                         ("ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad", b"abc"))

    def test_cut_output_and_full_disk_fail(self):
        with self.assertRaisesRegex(p.Fail, "exit 3"):
            self.save("printf abc; exit 3")
        with self.assertRaisesRegex(p.Fail, "free"):
            self.save("printf abc", free=1)


if __name__ == "__main__":
    unittest.main()
