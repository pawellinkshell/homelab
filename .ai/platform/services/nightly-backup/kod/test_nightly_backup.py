#!/usr/bin/env python3
"""Tests for .ai/platform/services/nightly-backup/kod (HOM-92). Run: python3 .ai/platform/services/nightly-backup/kod/test_nightly_backup.py"""
import os
import re
import sys
import subprocess
import time
import unittest
import atexit
import shutil
import tempfile
import types


def _mkdtemp():  # HOM-848: a temp dir of this test module, removed when the process exits
    d = tempfile.mkdtemp()
    atexit.register(shutil.rmtree, d, True)
    return d


HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, *[".."] * 5)  # .ai/platform/services/nightly-backup/kod
# the gate module ha_admin: deploy/bramka until its lane moves it next to its card
BRAMKA = next(d for d in (os.path.join(ROOT, ".ai/platform/engine/bramka/kod"),
                          os.path.join(ROOT, "deploy/bramka")) if os.path.isdir(d))


def path(name):
    return os.path.join(HERE, name)


def read(name):
    with open(path(name)) as f:
        return f.read()


DATA = os.path.join(HERE, "moduly.json")


def pattern():
    return re.search(r"^pattern='(.*)'$", read("wait-for-vzdump"), re.M).group(1)


class VzdumpPattern(unittest.TestCase):
    MATCH = [
        "task UPID:pve:0011ECF2:0097AF8B:6AEFC994:vzdump::root@pam:",   # scheduled job
        "/usr/bin/perl -T /usr/bin/vzdump 104 --storage pbs-wd12",     # manual run
        "vzdump 104",
    ]
    NO_MATCH = [
        "/usr/bin/python3 /usr/local/sbin/vzdump-check",
        "/bin/bash /usr/local/sbin/wait-for-vzdump 7200",
        "/bin/bash /usr/local/sbin/immich-after-vzdump job-end",
        "task UPID:pve:000E3CEB:007C4514:6AEF8365:vncshell::root@pam:",
        "/bin/bash /usr/local/sbin/pbs-poweroff",
    ]

    def test_pattern(self):
        rx = re.compile(pattern())
        for s in self.MATCH:
            self.assertTrue(rx.search(s), s)
        for s in self.NO_MATCH:
            self.assertFalse(rx.search(s), s)

    def test_wait_no_vzdump(self):
        r = subprocess.run(["bash", path("wait-for-vzdump"), "0"], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_wait_times_out_on_scheduled_task(self):
        title = "task UPID:test:1:2:3:vzdump::root@pam:"
        p = subprocess.Popen(["bash", "-c", f'exec -a "{title}" sleep 30'])
        try:
            for _ in range(50):   # wait until the fake task is visible to pgrep
                if subprocess.run(["pgrep", "-f", "^task UPID:test:"], capture_output=True).returncode == 0:
                    break
                time.sleep(0.1)
            r = subprocess.run(["bash", path("wait-for-vzdump"), "1"], capture_output=True, text=True)
            self.assertEqual(r.returncode, 1)
            self.assertIn("BŁĄD", r.stderr)
        finally:
            p.kill()
            p.wait()


class Hook(unittest.TestCase):
    def run_hook(self, phase, store):
        env = {"PATH": "/usr/bin:/bin", "HOOK_DRY_RUN": "1", "STOREID": store}
        return subprocess.run(["bash", path("immich-after-vzdump"), phase], env=env,
                              capture_output=True, text=True)

    def test_job_end_and_abort_start_backup(self):
        for phase in ("job-end", "job-abort"):
            r = self.run_hook(phase, "pbs-wd12")
            self.assertEqual(r.returncode, 0)
            self.assertIn("TEST OK", r.stdout, phase)

    def test_other_phase_or_store_does_nothing(self):
        for phase, store in (("job-start", "local"), ("backup-end", "pbs-wd12"),
                             ("job-end", "local")):
            r = self.run_hook(phase, store)
            self.assertEqual((r.returncode, r.stdout), (0, ""), (phase, store))


    def test_job_start_copies_vaultwarden(self):
        r = self.run_hook("job-start", "pbs-wd12")
        self.assertEqual(r.returncode, 0)
        self.assertIn("vaultwarden-db-backup", r.stdout)
        self.assertIn("zrzuty-baz", r.stdout)

    def test_dumps_run_after_vault_copy(self):
        hook = read("immich-after-vzdump")
        self.assertLess(hook.index("vaultwarden-db-backup}"), hook.index("zrzuty-baz}"))

    def test_job_start_failure_never_stops_vzdump(self):
        env = {"PATH": "/usr/bin:/bin", "STOREID": "pbs-wd12", "VW_BACKUP": "/bin/false",
               "ZRZUTY": "/bin/false"}
        r = subprocess.run(["bash", path("immich-after-vzdump"), "job-start"], env=env,
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 0)


class VaultwardenCopy(unittest.TestCase):
    """vaultwarden-db-backup with a fake pct: docker prints the CLI line, python3 runs locally."""

    def run_copy(self, cli_line="Backup to 'data/{name}' was successful", users=1, keep=2,
                 old=("db_20261101_010000.sqlite3", "db_20261102_010000.sqlite3")):
        import sqlite3
        import tempfile
        tmp = _mkdtemp()
        data = os.path.join(tmp, "vw-data")
        os.makedirs(os.path.join(data, "kopie"))
        for n in old:
            open(os.path.join(data, "kopie", n), "w").close()
        name = "db_20261114_010000.sqlite3"
        con = sqlite3.connect(os.path.join(tmp, name))
        con.execute("CREATE TABLE users (uuid TEXT)")
        con.execute("CREATE TABLE ciphers (uuid TEXT)")
        con.executemany("INSERT INTO users VALUES (?)", [("u%d" % i,) for i in range(users)])
        con.commit()
        con.close()
        pct = os.path.join(tmp, "pct")
        with open(pct, "w") as f:
            f.write("#!/bin/bash\nshift 3\n"
                    'if [[ "$1" == docker ]]; then mv %s %s/; echo "%s"; exit 0; fi\n'
                    'args=("${@//\\/opt\\/vaultwarden\\/vw-data/%s}")\nexec "${args[@]}"\n'
                    % (os.path.join(tmp, name), data, cli_line.format(name=name),
                       data.replace("/", "\\/")))
        os.chmod(pct, 0o755)
        env = {**os.environ, "NB_PCT": pct, "VW_KEEP": str(keep)}
        r = subprocess.run(["bash", path("vaultwarden-db-backup")], capture_output=True,
                           text=True, env=env)
        return r, data, name

    def test_copy_moved_checked_and_pruned(self):
        r, data, name = self.run_copy()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("integrity ok, użytkownicy 1", r.stdout)
        self.assertEqual(sorted(os.listdir(os.path.join(data, "kopie"))),
                         ["db_20261102_010000.sqlite3", name])
        self.assertFalse(os.path.exists(os.path.join(data, name)))
        self.assertEqual(os.stat(os.path.join(data, "kopie")).st_mode & 0o777, 0o700)
        self.assertEqual(os.stat(os.path.join(data, "kopie", name)).st_mode & 0o777, 0o600)

    def test_empty_users_is_an_error(self):
        r, _, _ = self.run_copy(users=0)
        self.assertEqual(r.returncode, 1)
        self.assertIn("BŁĄD", r.stderr)

    def test_runs_in_ct_109(self):   # HOM-370: vault moved to CT 109 krytyczne
        self.assertIn('\nCT="109"', read("vaultwarden-db-backup"))

    def test_unexpected_cli_output_is_an_error(self):
        r, _, _ = self.run_copy(cli_line="Something else")
        self.assertEqual(r.returncode, 1)
        self.assertIn("nieoczekiwany", r.stderr)


def load_dumps():
    import importlib.machinery
    import importlib.util
    loader = importlib.machinery.SourceFileLoader("zrzuty_baz", path("zrzuty-baz"))
    spec = importlib.util.spec_from_loader("zrzuty_baz", loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod


class Dumps(unittest.TestCase):
    """zrzuty-baz with ct()/pull() faked over a temp dir that stands for the CT 101 and 109 disks."""

    def setUp(self):
        import sqlite3
        import tempfile
        self.zb = load_dumps()
        self.tmp = _mkdtemp()
        self.ctroot = os.path.join(self.tmp, "ct")
        self.zb.DEST = os.path.join(self.tmp, "crucial", "zrzuty")
        self.zb.STATE = os.path.join(self.tmp, "crucial", "zrzuty-stan", "stan.json")
        self.zb.KEEP = 2
        self.zb.DATA = DATA
        self.zb.log = lambda msg, err=False: self.logs.append(msg)
        self.logs, self.calls, self.where = [], [], []
        self.vw_age, self.tables, self.magic, self.pull_corrupt = 60, "12", b"PGDMP", False
        kopie = self.ct_path(self.zb.VW + "/kopie")
        os.makedirs(kopie)
        con = sqlite3.connect(os.path.join(kopie, "db_20261114_010000.sqlite3"))
        con.execute("CREATE TABLE users (uuid TEXT)")
        con.execute("CREATE TABLE ciphers (uuid TEXT)")
        con.execute("INSERT INTO users VALUES ('u')")
        con.commit()
        con.close()
        self.zb.ct, self.zb.pull = self.fake_ct, self.fake_pull

    def ct_path(self, p):
        return os.path.join(self.ctroot, p.lstrip("/"))

    def put(self, script, data):
        target = script.rsplit("> ", 1)[1].split()[0]
        with open(self.ct_path(target), "wb") as f:
            f.write(data)

    def fake_ct(self, script, timeout=600, ctid="101"):
        import hashlib
        import time as t
        self.calls.append(script)
        self.where.append((ctid, script))
        if script.startswith("rm -rf") and "mkdir" in script:
            os.makedirs(self.ct_path(self.zb.STAGE), exist_ok=True)
            return ""
        if "stat -c" in script:
            src = self.zb.VW + "/kopie/db_20261114_010000.sqlite3"
            return f"{int(t.time()) - self.vw_age} {src}\n"
        if script.startswith("sha256sum "):
            with open(self.ct_path(script.split()[1]), "rb") as f:
                return hashlib.sha256(f.read()).hexdigest() + "  x\n"
        if "pg_dump" in script:
            if not self.tables.isdigit():
                raise self.zb.Fail("pg_dump: connection refused")
            self.put(script, self.magic + b"dump")
            return self.tables + "\n"
        if "tar " in script:
            self.put(script, b"tar")
            return ""
        return ""

    def fake_pull(self, src, dest, ctid="101"):
        import shutil
        self.where.append((ctid, "pull " + src))
        shutil.copy(self.ct_path(src), dest)
        if self.pull_corrupt:
            with open(dest, "ab") as f:
                f.write(b"x")

    def state(self):
        import json
        with open(self.zb.STATE) as f:
            return json.load(f)

    def test_all_ok(self):
        old = os.path.join(self.zb.DEST, "firefly")
        os.makedirs(old)
        for n in ("firefly_20261101_020000.dump", "firefly_20261102_020000.dump"):
            open(os.path.join(old, n), "w").close()
        self.assertEqual(self.zb.main(), 0, self.logs)
        s = self.state()
        self.assertEqual(s["wynik"], "ok")
        self.assertEqual(sorted(s["pozycje"]), ["firefly", "spliit", "vaultwarden"])
        self.assertIn("integrity ok", s["pozycje"]["vaultwarden"]["opis"])
        self.assertEqual(os.stat(self.zb.DEST).st_mode & 0o777, 0o700)
        self.assertEqual(os.stat(os.path.dirname(self.zb.STATE)).st_mode & 0o777, 0o755)
        vw = os.listdir(os.path.join(self.zb.DEST, "vaultwarden"))
        self.assertIn("db_20261114_010000.sqlite3", vw)
        self.assertTrue(any(n.startswith("vaultwarden-pliki_") for n in vw))
        for n in vw:
            p = os.path.join(self.zb.DEST, "vaultwarden", n)
            self.assertEqual(os.stat(p).st_mode & 0o777, 0o600, n)
        ff = sorted(os.listdir(old))
        self.assertEqual(len([n for n in ff if n.endswith(".dump")]), 2)  # KEEP=2
        self.assertNotIn("firefly_20261101_020000.dump", ff)
        self.assertTrue(any(n.startswith("firefly-pliki_") for n in ff))
        self.assertFalse(any(n.startswith("spliit-pliki") for n in
                             os.listdir(os.path.join(self.zb.DEST, "spliit"))))
        self.assertTrue(self.calls[-1].startswith("rm -rf"))

    def test_stale_vault_copy_fails_only_vault(self):
        self.vw_age = 5 * 3600
        self.assertEqual(self.zb.main(), 1)
        s = self.state()
        self.assertEqual(s["wynik"], "blad")
        self.assertIn("starsza", s["pozycje"]["vaultwarden"]["blad"])
        self.assertTrue(s["pozycje"]["firefly"]["ok"])

    def test_pg_dump_error_recorded(self):
        self.tables = "x"
        self.assertEqual(self.zb.main(), 1)
        self.assertIn("connection refused", self.state()["pozycje"]["spliit"]["blad"])

    def test_not_a_dump_is_removed(self):
        self.magic = b"HELLO"
        self.assertEqual(self.zb.main(), 1)
        self.assertEqual([n for n in os.listdir(os.path.join(self.zb.DEST, "spliit"))
                          if n.endswith(".dump")], [])

    def test_checksum_mismatch(self):
        self.pull_corrupt = True
        self.assertEqual(self.zb.main(), 1)
        self.assertIn("sha256", self.state()["pozycje"]["firefly"]["blad"])
        self.assertEqual([n for n in os.listdir(os.path.join(self.zb.DEST, "firefly"))
                          if n.startswith(".")], [])

    def test_ct_down(self):
        def down(script, timeout=600, ctid="101"):
            raise self.zb.Fail(f"CT {ctid} is not running")
        self.zb.ct = down
        self.assertEqual(self.zb.main(), 1)
        self.assertTrue(all("niedostępny" in v["blad"] for v in self.state()["pozycje"].values()))

    def test_vault_in_ct_109_databases_in_ct_101(self):   # HOM-370
        self.assertEqual(self.zb.main(), 0, self.logs)
        vw = {c for c, x in self.where if "vaultwarden" in x or self.zb.VW in x}
        pg = {c for c, x in self.where if "firefly" in x or "spliit" in x}
        self.assertEqual(vw, {"109"})
        self.assertEqual(pg, {"101"})
        self.assertEqual({c for c, x in self.where if x.startswith("rm -rf")}, {"101", "109"})

    def test_exact_call_sequence(self):   # HOM-1031: the data file changes nothing
        self.assertEqual(self.zb.main(), 0, self.logs)
        got = [(c, re.sub(r"\d{8}_\d{6}", "T", x)) for c, x in self.where]
        got = [(c, x) for c, x in got if c == "101"]
        s = "/var/tmp/zrzuty-baz"
        dc = "docker compose -f /opt/%s/docker-compose.yml exec -T"
        dump = [("101", dc % n + " db sh -c 'pg_dump -U %s -d %s -Fc -f /tmp/zrzut.dump " % (n, n)
                 + "&& pg_restore --list /tmp/zrzut.dump | grep -c \"TABLE DATA\"' "
                 + "&& %s db cat /tmp/zrzut.dump > %s/%s_T.dump " % (dc % n, s, n)
                 + "&& %s db rm -f /tmp/zrzut.dump" % (dc % n)) for n in ("firefly", "spliit")]
        fetched = lambda f: [("101", f"sha256sum {s}/{f}"), ("101", f"pull {s}/{f}")]
        tar = ("101", dc % "firefly" + f" app tar -C /var/www/html/storage/upload -czf - . > {s}/firefly-pliki_T.tar.gz")
        self.assertEqual(got, [("101", f"rm -rf {s} && mkdir -m 700 {s}"),
                               dump[0], *fetched("firefly_T.dump"), tar, *fetched("firefly-pliki_T.tar.gz"),
                               dump[1], *fetched("spliit_T.dump"), ("101", f"rm -rf {s}")])
        self.assertEqual(list(self.state()["pozycje"]), ["vaultwarden", "firefly", "spliit"])

    def test_missing_data_file_is_an_error(self):   # HOM-1031
        self.zb.DATA = os.path.join(self.tmp, "brak.json")
        self.assertEqual(self.zb.main(), 1)
        self.assertEqual(self.where, [])
        s = self.state()
        self.assertEqual(s["wynik"], "blad")
        self.assertIn("brak.json", s["pozycje"]["dane"]["blad"])

    def test_one_ct_down_fails_only_its_items(self):   # HOM-370
        real = self.zb.ct

        def ct(script, timeout=600, ctid="101"):
            if ctid == "109":
                raise self.zb.Fail("CT 109 is not running")
            return real(script, timeout, ctid=ctid)
        self.zb.ct = ct
        self.assertEqual(self.zb.main(), 1)
        p = self.state()["pozycje"]
        self.assertEqual(list(p), ["vaultwarden", "firefly", "spliit"])
        self.assertIn("CT 109 niedostępny", p["vaultwarden"]["blad"])
        self.assertTrue(p["firefly"]["ok"] and p["spliit"]["ok"])


class Wiring(unittest.TestCase):
    def test_poweroff_runs_in_every_case(self):
        unit = read("immich-library-backup.service")
        # "-" so a failed power-off does not skip the vzdump-check ExecStopPost after it
        self.assertIn("ExecStopPost=-/usr/local/sbin/pbs-poweroff", unit)
        self.assertIn("WantsMountsFor=/mnt/crucial/immich", unit)
        self.assertIn("WantsMountsFor=/mnt/szybki", unit)   # HOM-281
        self.assertNotIn("RequiresMountsFor", unit)
        m = re.search(r"^TimeoutStopSec=(\d+)h(\d+)min$", unit, re.M)
        self.assertTrue(m and int(m.group(1)) * 60 + int(m.group(2)) > 120)
        self.assertIn("wait-for-vzdump 7200", read("pbs-poweroff"))
        self.assertNotIn("ssh", read("immich-pbs-backup").replace("pbs-poweroff", ""))

    def run_backup(self, media_files=(), fail_on="", doc_files=(), pct_rc=0, mail_files=(),
                   health_files=(), nas_files=None, nas_mounted=True, data=DATA, immich=True):
        """Run immich-pbs-backup with a fake proxmox-backup-client; return (rc, calls, out)."""
        import tempfile
        tmp = _mkdtemp()
        crucial = os.path.join(tmp, "crucial")
        os.makedirs(os.path.join(crucial, "immich", "library") if immich else crucial)
        for rel in media_files:
            os.makedirs(os.path.dirname(os.path.join(crucial, "media", rel)), exist_ok=True)
            open(os.path.join(crucial, "media", rel), "w").close()
        for rel in doc_files:
            os.makedirs(os.path.dirname(os.path.join(crucial, "dokumenty", rel)), exist_ok=True)
            open(os.path.join(crucial, "dokumenty", rel), "w").close()
        for rel in mail_files:
            os.makedirs(os.path.dirname(os.path.join(crucial, "poczta", rel)), exist_ok=True)
            open(os.path.join(crucial, "poczta", rel), "w").close()
        for rel in health_files:
            os.makedirs(os.path.dirname(os.path.join(crucial, "zdrowie", rel)), exist_ok=True)
            open(os.path.join(crucial, "zdrowie", rel), "w").close()
        nas = os.path.join(tmp, "szybki")
        fstab = os.path.join(tmp, "fstab")
        if nas_files is not None:   # HOM-281: None = disk not set up (no fstab entry)
            with open(fstab, "w") as f:
                f.write("# comment %s\nUUID=abc %s ext4 defaults,nofail 0 2\n" % (nas, nas))
            os.makedirs(os.path.join(nas, "lost+found"))
            for rel in nas_files:
                os.makedirs(os.path.dirname(os.path.join(nas, rel)), exist_ok=True)
                open(os.path.join(nas, rel), "w").close()
        mp = os.path.join(tmp, "mountpoint")
        with open(mp, "w") as f:
            f.write('#!/bin/bash\n[[ "$2" == "%s" ]] && exit %d\nexit 0\n' % (nas, 0 if nas_mounted else 1))
        os.chmod(mp, 0o755)
        calls = os.path.join(tmp, "calls")
        pct = os.path.join(tmp, "pct")
        with open(pct, "w") as f:
            f.write('#!/bin/bash\necho "pct $*" >> %s\nexit %d\n' % (calls, pct_rc))
        os.chmod(pct, 0o755)
        pbc = os.path.join(tmp, "pbc")
        with open(pbc, "w") as f:
            f.write('#!/bin/bash\necho "$*" >> %s\n[[ -n "%s" && "$*" == *%s* ]] && exit 1\nexit 0\n'
                    % (calls, fail_on, fail_on or "NONE"))
        os.chmod(pbc, 0o755)
        env = {**os.environ, "NB_CRUCIAL": crucial, "NB_PBC": pbc, "NB_MOUNTPOINT": mp,
               "NB_PCT": pct, "NB_NAS": nas, "NB_FSTAB": fstab, "NB_DANE": data,
               "PBS_REPOSITORY": "u@pbs!t@h:wd12"}
        r = subprocess.run(["bash", path("immich-pbs-backup")], capture_output=True, text=True, env=env)
        lines = open(calls).read().splitlines() if os.path.exists(calls) else []
        return r.returncode, lines, r.stdout + r.stderr

    FULL = dict(media_files=("muzyka/a.mp3",), doc_files=("media/a.pdf",), mail_files=("wp/INBOX/cur/1",),
                health_files=("surowe/withings/2026/11/a.json",), nas_files=("wspolne/a",))

    def test_exact_call_sequence(self):   # HOM-1031: the data file changes nothing
        rc, calls, out = self.run_backup(**self.FULL)
        self.assertEqual(rc, 0, out)
        tmp = calls[0].split()[1].split(":", 1)[1].rsplit("/crucial/immich", 1)[0]
        repo = "--repository u@pbs!t@h:wd12"
        long = "--keep-daily 14 --keep-weekly 8 --keep-monthly 12"
        media = "--keep-daily 7 --keep-weekly 4"

        def copy(archive, folder, bid, keep, extra=""):
            return [f"backup {archive}:{tmp}/{folder} {repo} --backup-type host --backup-id {bid} "
                    f"--crypt-mode none{extra}", f"prune host/{bid} {repo} {keep}"]
        export = ("pct exec 101 -- docker compose -f /opt/paperless/docker-compose.yml exec -T webserver "
                  "document_exporter ../export --delete --no-thumbnail --no-progress-bar")
        self.assertEqual(calls, [
            *copy("immich-library.pxar", "crucial/immich", "immich-library-auto", long),
            export,
            *copy("documents.pxar", "crucial/dokumenty", "documents-auto", long),
            *copy("mail.pxar", "crucial/poczta", "mail-auto", long),
            *copy("health.pxar", "crucial/zdrowie/surowe", "zdrowie-auto", long),
            *copy("nas.pxar", "szybki", "nas-auto", long, " --exclude lost+found"),
            *copy("media-library.pxar", "crucial/media", "media-library-auto", media)])

    def test_required_copy_stops_the_run(self):   # HOM-1031: immich is required
        for fail_on, n in (("immich-library-auto", 1), ("host/immich-library-auto", 2)):
            rc, calls, out = self.run_backup(fail_on=fail_on, **self.FULL)
            self.assertEqual((rc, len(calls)), (1, n), out)
        rc, calls, out = self.run_backup(immich=False)
        self.assertEqual((rc, calls), (1, []), out)
        self.assertIn("nie istnieje albo jest pusty", out)

    def test_missing_or_broken_data_file_is_an_error(self):   # HOM-1031
        tmp = _mkdtemp()
        bad = [os.path.join(tmp, "brak.json")]
        entry = '{"folder": "immich", "id": "a", "archive": "a.pxar", "keep": "long", "order": 1%s}'
        for i, text in enumerate(("", "{}", '{"pbs": []}', '{"pbs": [{"folder": "immich"}]}',
                                  '{"pbs": [%s]}' % (entry % ', "before": "nope"'),
                                  '{"pbs": [%s]}' % (entry % "").replace("long", "short"))):
            bad.append(os.path.join(tmp, f"{i}.json"))
            with open(bad[-1], "w") as f:
                f.write(text)
        for data in bad:
            rc, calls, out = self.run_backup(data=data, **self.FULL)
            self.assertEqual((rc, calls), (1, []), data + out)
            self.assertIn("BŁĄD", out)

    def test_media_skipped_when_empty(self):
        rc, calls, out = self.run_backup()
        self.assertEqual(rc, 0, out)
        self.assertEqual(len(calls), 2)  # Immich backup + prune only
        self.assertIn("pomijam", out)

    def test_media_backed_up_after_immich(self):
        rc, calls, out = self.run_backup(media_files=("muzyka/a.mp3",))
        self.assertEqual(rc, 0, out)
        self.assertEqual(len(calls), 4)
        self.assertIn("--backup-id immich-library-auto", calls[0])
        self.assertIn("media-library.pxar:", calls[2])
        self.assertIn("--backup-id media-library-auto", calls[2])
        self.assertIn("prune host/immich-library-auto", calls[1])
        self.assertIn("--keep-daily 14 --keep-weekly 8 --keep-monthly 12", calls[1])  # HOM-26
        self.assertIn("prune host/media-library-auto", calls[3])
        self.assertTrue(calls[3].endswith("--keep-daily 7 --keep-weekly 4"), calls[3])

    def test_media_failure_exits_1(self):
        rc, calls, out = self.run_backup(media_files=("filmy/x.mkv",), fail_on="media-library-auto")
        self.assertEqual(rc, 1)
        self.assertIn("BŁĄD: backup mediów", out)
        self.assertIn("immich-library-auto", calls[0])

    def test_documents_export_then_backup_before_media(self):
        rc, calls, out = self.run_backup(media_files=("muzyka/a.mp3",),
                                         doc_files=("media/documents/originals/0001.pdf",))
        self.assertEqual(rc, 0, out)
        self.assertEqual(len(calls), 7)
        self.assertIn("pct exec 101 -- docker compose -f /opt/paperless/docker-compose.yml", calls[2])
        self.assertIn("document_exporter ../export --delete", calls[2])
        self.assertIn("documents.pxar:", calls[3])
        self.assertIn("--backup-id documents-auto", calls[3])
        self.assertIn("prune host/documents-auto", calls[4])
        self.assertIn("--keep-daily 14 --keep-weekly 8 --keep-monthly 12", calls[4])
        self.assertIn("--backup-id media-library-auto", calls[5])

    def test_documents_export_failure_still_backs_up(self):
        rc, calls, out = self.run_backup(doc_files=("media/a.pdf",), pct_rc=1)
        self.assertEqual(rc, 1)
        self.assertIn("BŁĄD: eksport Paperlessa", out)
        self.assertIn("--backup-id documents-auto", calls[3])

    def test_documents_failure_does_not_skip_media(self):
        rc, calls, out = self.run_backup(media_files=("filmy/x.mkv",), doc_files=("media/a.pdf",),
                                         fail_on="documents-auto")
        self.assertEqual(rc, 1)
        self.assertIn("BŁĄD: kopia documents-auto", out)
        self.assertIn("--backup-id media-library-auto", calls[-2])

    def test_mail_backed_up_before_media(self):
        rc, calls, out = self.run_backup(media_files=("muzyka/a.mp3",),
                                         mail_files=("gmail/[Gmail]/All Mail/cur/1:2,S",))
        self.assertEqual(rc, 0, out)
        self.assertEqual(len(calls), 6)
        self.assertIn("mail.pxar:", calls[2])
        self.assertIn("--backup-id mail-auto", calls[2])
        self.assertIn("prune host/mail-auto", calls[3])
        self.assertIn("--keep-daily 14 --keep-weekly 8 --keep-monthly 12", calls[3])
        self.assertIn("--backup-id media-library-auto", calls[4])

    def test_mail_skipped_when_empty(self):
        rc, calls, out = self.run_backup()
        self.assertIn("Kopia mail-auto:", out)
        self.assertFalse(any("mail-auto" in c for c in calls))

    def test_mail_failure_does_not_skip_media(self):
        rc, calls, out = self.run_backup(media_files=("filmy/x.mkv",), mail_files=("wp/INBOX/cur/1",),
                                         fail_on="mail-auto")
        self.assertEqual(rc, 1)
        self.assertIn("BŁĄD: kopia mail-auto", out)
        self.assertIn("--backup-id media-library-auto", calls[-2])

    def test_health_archive_backed_up_before_media(self):   # HOM-278
        rc, calls, out = self.run_backup(media_files=("muzyka/a.mp3",),
                                         health_files=("surowe/garmin/2026/11/2026-11-10-sen.json",
                                                       "do-importu/garmin/eksport.zip"))
        self.assertEqual(rc, 0, out)
        self.assertEqual(len(calls), 6)
        self.assertIn("health.pxar:", calls[2])
        self.assertTrue(calls[2].split()[1].endswith("/zdrowie/surowe"), calls[2])
        self.assertIn("--backup-id zdrowie-auto", calls[2])
        self.assertIn("prune host/zdrowie-auto", calls[3])
        self.assertIn("--keep-daily 14 --keep-weekly 8 --keep-monthly 12", calls[3])
        self.assertIn("--backup-id media-library-auto", calls[4])

    def test_health_skipped_when_empty_failure_does_not_skip_media(self):
        rc, calls, out = self.run_backup()
        self.assertIn("Kopia zdrowie-auto:", out)
        self.assertFalse(any("zdrowie-auto" in c for c in calls))
        rc, calls, out = self.run_backup(media_files=("filmy/x.mkv",),
                                         health_files=("surowe/withings/2026/11/a.json",),
                                         fail_on="zdrowie-auto")
        self.assertEqual(rc, 1)
        self.assertIn("BŁĄD: kopia zdrowie-auto", out)
        self.assertIn("--backup-id media-library-auto", calls[-2])

    def test_nas_backed_up_before_media(self):   # HOM-281
        rc, calls, out = self.run_backup(media_files=("muzyka/a.mp3",),
                                         nas_files=("wspolne/plan.pdf", "prywatne-pawel/a.txt"))
        self.assertEqual(rc, 0, out)
        self.assertEqual(len(calls), 6)
        self.assertIn("nas.pxar:", calls[2])
        self.assertTrue(calls[2].split()[1].endswith("/szybki"), calls[2])
        self.assertIn("--backup-id nas-auto", calls[2])
        self.assertIn("--exclude lost+found", calls[2])
        self.assertIn("prune host/nas-auto", calls[3])
        self.assertIn("--keep-daily 14 --keep-weekly 8 --keep-monthly 12", calls[3])
        self.assertIn("--backup-id media-library-auto", calls[4])

    def test_nas_not_set_up_or_empty_is_skipped(self):
        rc, calls, out = self.run_backup()
        self.assertEqual(rc, 0, out)
        self.assertIn("Dysk sieciowy:", out)
        self.assertIn("nie jest skonfigurowany", out)
        self.assertFalse(any("nas-auto" in c for c in calls))
        rc, calls, out = self.run_backup(nas_files=())   # only empty lost+found
        self.assertEqual(rc, 0, out)
        self.assertIn("pusty", out)
        self.assertFalse(any("nas-auto" in c for c in calls))

    def test_nas_unmounted_or_failed_is_an_error_media_still_runs(self):
        rc, calls, out = self.run_backup(media_files=("filmy/x.mkv",), nas_files=("wspolne/a",),
                                         nas_mounted=False)
        self.assertEqual(rc, 1)
        self.assertIn("nie jest zamontowany", out)
        self.assertFalse(any("nas-auto" in c for c in calls))
        self.assertIn("--backup-id media-library-auto", calls[-2])
        rc, calls, out = self.run_backup(media_files=("filmy/x.mkv",), nas_files=("wspolne/a",),
                                         fail_on="nas-auto")
        self.assertEqual(rc, 1)
        self.assertIn("BŁĄD: backup dysku sieciowego", out)
        self.assertIn("--backup-id media-library-auto", calls[-2])

    def test_data_file_is_installed_where_the_runners_read_it(self):   # HOM-1031
        import json
        files = json.loads(read("manifest.json"))["files"]
        self.assertEqual(files[0]["src"], "moduly.json")   # before the scripts that need it
        for name in ("immich-pbs-backup", "zrzuty-baz", "kopia-poza-domem"):
            self.assertIn(files[0]["dest"], read(name), name)

    def test_no_secrets(self):
        for name in os.listdir(HERE):
            if os.path.isfile(path(name)) and not name.endswith(".py"):
                self.assertNotRegex(read(name), r"PBS_PASSWORD=|BEGIN [A-Z ]*PRIVATE KEY", name)

    def test_bash_syntax(self):
        for name in ("immich-after-vzdump", "immich-pbs-backup", "pbs-poweroff",
                     "wait-for-vzdump", "wake-pbs-for-backup", "vaultwarden-db-backup"):
            r = subprocess.run(["bash", "-n", path(name)], capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, name + r.stderr)


class Listwa(unittest.TestCase):
    """HOM-602: wake-pbs-for-backup switches the ASUS power strip on via an HA webhook."""

    def call(self, webhook_text=None, status=200):
        import http.server
        import tempfile
        import threading
        seen = []

        class H(http.server.BaseHTTPRequestHandler):
            def do_POST(self):
                seen.append((self.path, self.rfile.read(int(self.headers["Content-Length"]))))
                self.send_response(status)
                self.end_headers()

            def log_message(self, *a):
                pass

        srv = http.server.HTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        with tempfile.TemporaryDirectory() as d:
            f = os.path.join(d, "webhook")
            if webhook_text is not None:
                with open(f, "w") as fh:
                    fh.write(webhook_text)
            env = dict(os.environ, ASUS_LISTWA_WEBHOOK=f,
                       ASUS_LISTWA_HA=f"http://127.0.0.1:{srv.server_port}")
            r = subprocess.run(["bash", "-c", 'source "$1"; wlacz_listwe', "_",
                                path("wake-pbs-for-backup")],
                               capture_output=True, text=True, env=env, timeout=30)
        srv.shutdown()
        return r.returncode, r.stdout + r.stderr, seen

    def test_switches_on_through_webhook(self):
        rc, out, seen = self.call("asus-listwa_Ab1\n")
        self.assertEqual(rc, 0, out)
        self.assertEqual(seen, [("/api/webhook/asus-listwa_Ab1", b"{}")])
        self.assertIn("HA przyjął", out)

    def test_id_is_sanitised(self):
        rc, _, seen = self.call("ab/../c d?x=1")
        self.assertEqual(seen[0][0], "/api/webhook/abcdx1")

    def test_missing_or_empty_file_uses_built_in_id(self):
        for text in (None, "  \n"):
            rc, out, seen = self.call(text)
            self.assertEqual(rc, 0, out)
            self.assertEqual(seen, [("/api/webhook/asus-listwa-wlacz-hom602-lenovo-wol", b"{}")])

    def test_built_in_id_matches_gate(self):
        import re
        sys.path.insert(0, BRAMKA)
        import ha_admin
        built_in = re.search(r'LISTWA_ID_DOMYSLNY="([^"]+)"', read("wake-pbs-for-backup")).group(1)
        self.assertEqual(built_in, ha_admin.ASUS_LISTWA_WEBHOOK)

    def test_ha_error_only_warns(self):
        rc, out, _ = self.call("abc", status=500)
        self.assertEqual(rc, 1)
        self.assertIn("WoL mimo to", out)

    def test_wiring(self):
        s = read("wake-pbs-for-backup")
        main = s[s.index("main() {"):]
        # switch-on before the first WoL, repeated on resends, never fatal
        self.assertLess(main.index("wlacz_listwe"), main.index("send_wol"))
        self.assertIn("wlacz_listwe || true", main)
        # id goes through the environment; python reads the script from stdin, no URL in argv
        self.assertRegex(s, r'LISTWA_URL="[^"]*\$id" /usr/bin/python3 - <<')


class BudzenieDo(unittest.TestCase):
    """HOM-1470 A1: the night wake keeps switching on and sending WoL until 02:00."""

    STUBS = r'''
source "$1"
sleep() { SECONDS=$((SECONDS + $1)); }
timeout() { return 1; }
wlacz_listwe() { echo "ON $SECONDS"; }
send_wol() { echo "WOL $SECONDS"; }
date() {
  if [[ $1 == -d ]]; then command date -d "2026-12-12 $2" +%s; else command date -d "2026-12-12 $FAKE_NOW" +%s; fi
}
SECONDS=0
main
'''

    def last_wol(self, now, do):
        env = dict(os.environ, FAKE_NOW=now)
        env.pop("ASUS_BUDZENIE_DO", None)
        if do:
            env["ASUS_BUDZENIE_DO"] = do
        r = subprocess.run(["bash", "-c", self.STUBS, "_", path("wake-pbs-for-backup")],
                           capture_output=True, text=True, env=env, timeout=120)
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        at = {k: [int(x.split()[-1]) for x in r.stdout.splitlines() if x.startswith(k + " ")]
              for k in ("ON", "WOL")}
        return at["ON"][-1], at["WOL"][-1]

    def test_retries_until_two(self):
        on, wol = self.last_wol("01:00", "02:00")
        for at in (on, wol):
            self.assertGreater(at, 3600 - 120)
            self.assertLess(at, 3600 + 30)

    def test_fifteen_minutes_without_target_or_after_it(self):
        for now, do in (("12:30", None), ("14:00", "02:00"), ("01:55", "02:00")):
            _, wol = self.last_wol(now, do)
            self.assertGreater(wol, 900 - 120, (now, do))
            self.assertLess(wol, 900 + 30, (now, do))

    def test_unit_and_timer_start_at_one(self):
        self.assertIn("Environment=ASUS_BUDZENIE_DO=02:00", read("wake-pbs-for-backup.service"))
        for f in ("wake-pbs-for-backup.timer", "wake-pbs-for-backup-time.conf"):
            self.assertIn("OnCalendar=*-*-* 01:00:00", read(f))


def load_strip_off():
    import importlib.machinery
    import importlib.util
    loader = importlib.machinery.SourceFileLoader("listwa_asus_wylacz", path("listwa-asus-wylacz"))
    spec = importlib.util.spec_from_loader("listwa_asus_wylacz", loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod


class ListwaWylacz(unittest.TestCase):
    """HOM-20: the strip goes off only after silence + margin, never 01:40-05:00, never during a wake."""

    def setUp(self):
        import datetime
        self.dt = datetime
        self.m = load_strip_off()

    def sim(self, alive, start="10:00", wake=False, post_ok=True):
        """alive(t) -> bool for simulated seconds t; returns (rc, posted at t or None, log)."""
        clock = [0.0]
        posted = []
        base = self.dt.datetime(2026, 11, 25, *map(int, start.split(":")))

        def sleep(s):
            clock[0] += s

        def post():
            posted.append(clock[0])
            return post_ok

        rc = self.m.run(answers=lambda: alive(clock[0]),
                        now=lambda: base + self.dt.timedelta(seconds=clock[0]),
                        sleep=sleep, wake_running=lambda: wake, post_off=post, clock=lambda: clock[0])
        return rc, (posted[0] if posted else None), clock[0]

    def test_off_after_silence_and_margin(self):
        rc, at, _ = self.sim(lambda t: t < 300)   # ASUS answers for 5 min, then goes quiet
        self.assertEqual(rc, 0)
        self.assertGreaterEqual(at, 300 + self.m.CISZA_S + self.m.MARGINES_S)
        self.assertLess(at, 300 + self.m.CISZA_S + self.m.MARGINES_S + 3 * self.m.KROK_S)

    def test_blip_restarts_count(self):
        rc, at, _ = self.sim(lambda t: t < 60 or 150 <= t < 160)
        self.assertGreaterEqual(at, 180 + self.m.CISZA_S + self.m.MARGINES_S)

    def test_never_in_night_window(self):
        rc, at, _ = self.sim(lambda t: t < 60, start="04:47")
        self.assertEqual(rc, 0)
        self.assertGreaterEqual(at, 13 * 60)   # not before 05:00

    def test_wake_running_aborts(self):
        rc, at, _ = self.sim(lambda t: False, wake=True)
        self.assertEqual((rc, at), (0, None))

    def test_asus_never_quiet_gives_up(self):
        rc, at, t = self.sim(lambda t: True)
        self.assertEqual((rc, at), (0, None))
        self.assertGreaterEqual(t, self.m.MAX_S)

    def test_ha_refusal_is_error(self):
        rc, at, _ = self.sim(lambda t: False, post_ok=False)
        self.assertEqual(rc, 1)

    def test_not_off_from_wake_start(self):
        # HOM-1470 A2: nothing is cut between the 01:00 wake start and 05:00
        rc, at, _ = self.sim(lambda t: t < 60, start="00:58")
        self.assertEqual(rc, 0)
        self.assertGreaterEqual(at, (4 * 60 + 2) * 60)   # not before 05:00

    def test_activating_oneshot_is_a_wake(self):
        # HOM-1470: the wake unit is oneshot, so it is `activating` for the whole run
        import unittest.mock as mock
        done = subprocess.CompletedProcess([], 3, stdout="activating\n")
        with mock.patch.object(self.m.subprocess, "run", return_value=done):
            self.assertTrue(self.m.wake_running())

    def test_window_bounds(self):
        d = self.dt.datetime
        self.assertTrue(self.m.in_window(d(2026, 11, 25, 0, 45)))
        self.assertTrue(self.m.in_window(d(2026, 11, 25, 1, 0)))
        self.assertTrue(self.m.in_window(d(2026, 11, 25, 4, 59)))
        self.assertFalse(self.m.in_window(d(2026, 11, 25, 5, 0)))
        self.assertFalse(self.m.in_window(d(2026, 11, 25, 0, 44)))

    def test_ids_and_window_match_gate(self):
        sys.path.insert(0, BRAMKA)
        import ha_admin
        self.assertEqual(self.m.WEBHOOK_ID_DOMYSLNY, ha_admin.ASUS_LISTWA_WYLACZ_WEBHOOK)
        # the pve window covers HA's own (HOM-1470: it starts earlier, with the wake)
        start, end = (t.strftime("%H:%M:%S") for t in self.m.OKNO)
        self.assertLessEqual(start, ha_admin.ASUS_LISTWA_OKNO[0])
        self.assertEqual(end, ha_admin.ASUS_LISTWA_OKNO[1])
        self.assertTrue(ha_admin.WEBHOOK_ID.match(self.m.WEBHOOK_ID_DOMYSLNY))

    def test_webhook_override_sanitised(self):
        import tempfile
        with tempfile.NamedTemporaryFile("w", delete=False) as f:
            f.write("abc/../def\n")
        self.m.WEBHOOK_PLIK = f.name
        try:
            self.assertEqual(self.m.webhook_id(), "abcdef")
        finally:
            os.unlink(f.name)
        self.m.WEBHOOK_PLIK = "/nonexistent/x"
        self.assertEqual(self.m.webhook_id(), self.m.WEBHOOK_ID_DOMYSLNY)

    def test_wiring(self):
        po = read("pbs-poweroff")
        self.assertIn("LISTWA_WYLACZ_PO_NOCY=1", po)   # night path on (owner 2026-12-05, HOM-20)
        tail = po[po.index('if [[ "$LISTWA_WYLACZ_PO_NOCY" == 1 ]]'):]
        self.assertIn("systemctl start --no-block listwa-asus-wylacz.service", tail)
        self.assertLess(po.index("pbs-poweroff-auto"), po.index('if [[ "$LISTWA_WYLACZ_PO_NOCY"'))
        unit = read("listwa-asus-wylacz.service")
        self.assertIn("ExecStart=/usr/local/sbin/listwa-asus-wylacz", unit)
        self.assertNotIn("[Install]", unit)
        import json
        srcs = [f["src"] for f in json.loads(read("manifest.json"))["files"]]
        self.assertIn("listwa-asus-wylacz", srcs)
        self.assertIn("listwa-asus-wylacz.service", srcs)


def load_offsite():
    import importlib.machinery
    import importlib.util
    loader = importlib.machinery.SourceFileLoader("kopia_poza_domem", path("kopia-poza-domem"))
    spec = importlib.util.spec_from_loader("kopia_poza_domem", loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod


FAKE_RESTIC = r"""#!/bin/sh
# fake restic (HOM-251 tests): logs its args, behaviour from files next to it
d=$(dirname "$0")
echo "$*" >> "$d/args.log"
case "$*" in
  *" cat config"*) exit $(cat "$d/cat.code" 2>/dev/null || echo 0) ;;
  *" backup "*)
    echo '{"message_type":"status","percent_done":0.5,"bytes_done":5,"total_bytes":10}'
    echo 'not json'
    echo '{"message_type":"error","error":{"message":"permission denied"},"item":"/mnt/crucial/poczta/x"}'
    echo '{"message_type":"summary","snapshot_id":"ab12cd34ef","data_added":1234,"total_bytes_processed":99,"files_new":3,"total_duration":42.4}'
    exit $(cat "$d/backup.code" 2>/dev/null || echo 0) ;;
esac
exit 0
"""


class Offsite(unittest.TestCase):
    """kopia-poza-domem (HOM-251) with a fake restic and a temp dir for /etc and Crucial."""

    def setUp(self):
        import tempfile
        self.tmp = _mkdtemp()
        self.k = load_offsite()
        k, t = self.k, self.tmp
        k.CONF_DIR = os.path.join(t, "etc")
        k.PASSWORD_FILE = os.path.join(k.CONF_DIR, "haslo")
        k.RCLONE_CONF = os.path.join(k.CONF_DIR, "rclone.conf")
        k.BIN_DIR = os.path.join(t, "bin")
        k.RESTIC = os.path.join(k.BIN_DIR, "restic")
        k.RCLONE = os.path.join(k.BIN_DIR, "rclone")
        k.STATE_DIR = os.path.join(t, "stan")
        k.STATE = os.path.join(k.STATE_DIR, "poza-domem.json")
        k.TOOLS_STATE = os.path.join(k.STATE_DIR, "poza-domem-narzedzia.json")
        k.CRUCIAL = os.path.join(t, "crucial")
        k.CACHE = os.path.join(t, "cache")
        k.is_mount = lambda p: p == k.CRUCIAL
        k.wait_for_night_backup = lambda: True
        k.BACKUP_PAUSE = 0
        k.DATA = DATA
        for s in ("immich", "dokumenty", "poczta", "zrzuty"):
            os.makedirs(os.path.join(k.CRUCIAL, s))
            open(os.path.join(k.CRUCIAL, s, "plik"), "w").close()
        os.makedirs(k.BIN_DIR)
        for name in ("restic", "rclone"):
            with open(os.path.join(k.BIN_DIR, name), "w") as f:
                f.write(FAKE_RESTIC)
            os.chmod(os.path.join(k.BIN_DIR, name), 0o755)

    def tearDown(self):
        import shutil
        shutil.rmtree(self.tmp)

    def configure(self):
        os.makedirs(self.k.CONF_DIR, mode=0o700)
        for p in (self.k.PASSWORD_FILE, self.k.RCLONE_CONF):
            with open(p, "w") as f:
                f.write("x")
            os.chmod(p, 0o600)

    def state(self):
        import json
        with open(self.k.STATE) as f:
            return json.load(f)

    def args(self):
        with open(os.path.join(self.k.BIN_DIR, "args.log")) as f:
            return f.read().splitlines()

    def put(self, name, text):
        with open(os.path.join(self.k.BIN_DIR, name), "w") as f:
            f.write(text)

    def run_at(self, date="2026-11-18 05:00"):  # a Wednesday
        import datetime
        ts = datetime.datetime.strptime(date, "%Y-%m-%d %H:%M").timestamp()
        return self.k.Run(clock=lambda: ts).run()

    def test_short_keeps_tail_and_drops_notice(self):
        notice = "2026/11/14 18:46:01 NOTICE: Google drive root 'x': Shared client_id in use\n"
        out = self.k.short(notice + "x" * 500 + "\nCRITICAL: real error")
        self.assertTrue(out.endswith("CRITICAL: real error"))
        self.assertNotIn("NOTICE", out)
        self.assertEqual(self.k.clean(notice), "")

    def test_causes_skip_cancelled_uploads_and_urls(self):   # HOM-251 16.11
        pid = "fa44cec3f46a29701de1619541f30102f7db74ffe835b3226baa6f5726094aa4"
        text = "\n".join([
            "rclone: 2026/11/16 05:00:01 NOTICE: Google drive root 'x': Shared client_id",
            f"Save(<data/{pid[:10]}>) returned error, retrying after 1s: unexpected HTTP response (500)",
            f"rclone: 2026/11/16 05:01:02 ERROR : data/fa/{pid}: Post request put error: googleapi: "
            "Error 403: Rate Limit Exceeded, rateLimitExceeded",
            f"rclone: 2026/11/16 05:02:02 ERROR : data/fa/{pid.replace('a', 'b')}: Post request put "
            "error: googleapi: Error 403: Rate Limit Exceeded, rateLimitExceeded",
            "rclone: 2026/11/16 05:15:52 ERROR : data/fa/x: Post \"https://www.googleapis.com/upload/"
            "drive/v3/files?upload_id=ABC&session_crd=X\": context canceled",
            '{"message_type":"exit_error","code":1,"message":"Fatal: unable to save snapshot"}'])
        found = self.k.causes(text)
        self.assertEqual(len(found), 1)
        self.assertTrue(found[0].startswith("ERROR : data/fa/"))
        self.assertIn("rateLimitExceeded", found[0])
        stderr = "przyczyna: " + found[0] + "\n" + "x" * 500 + " Fatal"
        self.assertIn("rateLimitExceeded", self.k.headline(stderr, 300))
        self.assertTrue(self.k.headline("tail Fatal").endswith("Fatal"))

    def test_restic_returns_stdout_and_stderr(self):
        self.k.restic_cmd = lambda *a: ["sh", "-c",
            "echo 'created restic repository abc'; echo 'x NOTICE: client_id' >&2; echo oops >&2"]
        code, out = self.k.restic("init")
        self.assertIn("created restic repository abc", out)
        self.assertIn("oops", out)
        self.assertNotIn("NOTICE", out)

    def test_not_configured_is_not_an_error(self):
        self.assertEqual(self.run_at(), 0)
        st = self.state()
        self.assertEqual(st["wynik"], "brak-konfiguracji")
        self.assertIn("haslo", st["opis"])

    def test_world_readable_password_refused(self):
        self.configure()
        os.chmod(self.k.PASSWORD_FILE, 0o644)
        self.assertEqual(self.run_at(), 0)
        self.assertIn("600", self.state()["opis"])

    def test_unmounted_crucial_is_an_error(self):
        self.configure()
        self.k.is_mount = lambda p: False
        self.assertEqual(self.run_at(), 1)
        self.assertIn("nie jest zamontowany", self.state()["opis"])

    def test_empty_source_is_an_error(self):
        self.configure()
        os.remove(os.path.join(self.k.CRUCIAL, "immich", "plik"))
        self.assertEqual(self.run_at(), 1)
        self.assertIn("immich jest pusty", self.state()["opis"])

    def test_missing_repo(self):
        self.configure()
        self.put("cat.code", "10")
        self.assertEqual(self.run_at(), 0)
        self.assertEqual(self.state()["wynik"], "brak-repozytorium")

    def test_ok_run(self):
        self.configure()
        self.assertEqual(self.run_at(), 0)
        st = self.state()
        self.assertEqual(st["wynik"], "ok")
        self.assertEqual(st["snapshot"], "ab12cd34")
        self.assertEqual(st["dodane_bajty"], 1234)
        self.assertTrue(st["ostatni_sukces"])
        self.assertNotIn("postep", st)
        backup = [a for a in self.args() if " backup " in a][0]
        self.assertIn("--limit-upload 1500", backup)
        self.assertIn("--bwlimit 1500k:off", backup)
        self.assertIn("--tpslimit 8", backup)
        self.assertIn("--drive-chunk-size 32M", backup)
        self.assertIn("rclone.connections=2", backup)
        self.assertIn("--exclude /mnt/crucial/immich/thumbs", backup)
        paths = " ".join(os.path.join(self.k.CRUCIAL, s) for s in ("immich", "dokumenty", "poczta", "zrzuty"))
        self.assertTrue(backup.endswith(   # HOM-1031: exact sources and excludes
            " backup --json --tag nocna --host pve --exclude-caches --exclude /mnt/crucial/immich/thumbs "
            "--exclude /mnt/crucial/immich/encoded-video " + paths), backup)
        forget = [a for a in self.args() if " forget " in a][0]
        self.assertIn("--keep-daily 7", forget)
        self.assertNotIn("--prune", forget)
        self.assertFalse([a for a in self.args() if " check " in a])

    def test_health_archive_offsite_only_when_not_empty(self):   # HOM-278
        health = os.path.join(self.k.CRUCIAL, "zdrowie", "surowe")
        self.assertNotIn(health, self.k.backup_paths())          # missing: no refusal, not sent
        os.makedirs(health)
        self.assertNotIn(health, self.k.backup_paths())          # empty
        self.assertIsNone(self.k.sources_problem())
        open(os.path.join(health, "plik"), "w").close()
        self.assertEqual(self.k.backup_paths()[-1], health)

    def test_missing_data_file_is_an_error(self):   # HOM-1031
        self.configure()
        self.k.DATA = os.path.join(self.tmp, "brak.json")
        self.assertEqual(self.run_at(), 1)
        st = self.state()
        self.assertEqual(st["wynik"], "blad")
        self.assertIn("brak.json", st["opis"])
        self.assertFalse(os.path.exists(os.path.join(self.k.BIN_DIR, "args.log")))
        self.assertEqual(self.k.main(["x", "stan"]), 0)   # commands without sources need no data

    def test_sunday_prunes_and_checks(self):
        self.configure()
        self.assertEqual(self.run_at("2026-11-22 05:00"), 0)
        self.assertIn("--prune", [a for a in self.args() if " forget " in a][0])
        self.assertIn("--read-data-subset=0.5%", [a for a in self.args() if " check " in a][0])
        self.assertTrue(self.state()["przeglad"]["ok"])

    def test_unreadable_files_warn(self):
        self.configure()
        self.put("backup.code", "3")
        self.assertEqual(self.run_at(), 3)
        st = self.state()
        self.assertEqual(st["wynik"], "ostrzezenie")
        self.assertIn("permission denied", st["opis"])
        self.assertTrue(st["ostatni_sukces"])

    def test_backup_failure_keeps_last_success(self):
        self.configure()
        self.run_at("2026-11-17 05:00")
        first = self.state()["ostatni_sukces"]
        self.put("backup.code", "1")
        self.assertEqual(self.run_at(), 1)
        st = self.state()
        self.assertEqual(st["wynik"], "blad")
        self.assertEqual(st["ostatni_sukces"], first)

    def test_transient_backup_error_is_retried(self):   # HOM-251: Drive HTTP 500 on 15.11
        self.configure()
        real, calls = self.k.Run.backup, []

        def flaky(run):
            calls.append(1)
            if len(calls) < 3:
                return 1, None, [], "Fatal: unable to save snapshot: unexpected HTTP response (500)"
            return real(run)
        self.k.Run.backup = flaky
        try:
            self.assertEqual(self.run_at(), 0)
        finally:
            self.k.Run.backup = real
        self.assertEqual(len(calls), 3)
        self.assertEqual(self.state()["wynik"], "ok")
        self.assertEqual(len([a for a in self.args() if " unlock" in a]), 3)  # start + 2 retries

    def test_stop_during_retry_pause(self):   # review C1: SIGTERM between tries
        self.configure()
        real, calls = self.k.Run.backup, []
        real_time, runs = self.k.time, []

        def failing(run):
            runs.append(run)
            calls.append(1)
            return 1, None, [], "Fatal: unexpected HTTP response (500)"

        def term_sleep(sec):
            runs[0].on_term()
        pause = self.k.BACKUP_PAUSE
        self.k.BACKUP_PAUSE = 10
        self.k.Run.backup = failing
        # only the script's `time`: subprocess in this process also calls time.sleep (flaky, HOM-1044)
        fake = types.SimpleNamespace(**{n: getattr(time, n) for n in dir(time) if not n.startswith("_")})
        fake.sleep = term_sleep
        self.k.time = fake
        try:
            self.assertEqual(self.run_at(), 0)
        finally:
            self.k.Run.backup = real
            self.k.time = real_time
            self.k.BACKUP_PAUSE = pause
        self.assertEqual(len(calls), 1)
        self.assertEqual(self.state()["wynik"], "przerwane")

    def test_stop_during_retry_unlock(self):   # review C1: SIGTERM while unlock runs
        self.configure()
        real, real_restic, calls, runs = self.k.Run.backup, self.k.restic, [], []

        def failing(run):
            runs.append(run)
            calls.append(1)
            return 1, None, [], "Fatal: unexpected HTTP response (500)"

        def restic(*a, **kw):
            out = real_restic(*a, **kw)
            if a[0] == "unlock" and runs:
                runs[0].on_term()
            return out
        pause = self.k.BACKUP_PAUSE
        self.k.BACKUP_PAUSE = 0
        self.k.Run.backup = failing
        self.k.restic = restic
        try:
            self.assertEqual(self.run_at(), 0)
        finally:
            self.k.Run.backup = real
            self.k.restic = real_restic
            self.k.BACKUP_PAUSE = pause
        self.assertEqual(len(calls), 1)
        self.assertEqual(self.state()["wynik"], "przerwane")

    def test_backup_error_after_all_tries(self):
        self.configure()
        self.put("backup.code", "1")
        self.assertEqual(self.run_at(), 1)
        self.assertEqual(len([a for a in self.args() if " backup " in a]), self.k.BACKUP_TRIES)

    def test_tools_install_checks_sha(self):
        import bz2
        import hashlib
        import io
        import json
        import zipfile
        os.remove(self.k.RESTIC)
        os.remove(self.k.RCLONE)
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as z:
            z.writestr("rclone-v1.76.0-linux-amd64/rclone", "#!/bin/sh\necho rclone v1.76.0\n")
        blobs = {"restic": bz2.compress(b"#!/bin/sh\necho restic 0.19.1 compiled\n"),
                 "rclone": buf.getvalue()}
        self.k.PINS = {n: (v, n, hashlib.sha256(blobs[n]).hexdigest())
                       for n, (v, _, _) in self.k.PINS.items()}

        def opener(url, sha):
            if hashlib.sha256(blobs[url]).hexdigest() != sha:
                raise ValueError("sha")
            return blobs[url]
        self.assertEqual(self.k.tools(opener=opener), 0)
        with open(self.k.TOOLS_STATE) as f:
            st = json.load(f)
        self.assertEqual(st["restic"]["wersja"], "0.19.1")
        self.assertEqual(st["rclone"]["wersja"], "1.76.0")
        os.remove(self.k.RESTIC)          # a tampered download installs nothing
        blobs["restic"] = b"evil"
        self.assertEqual(self.k.tools(opener=opener), 1)
        self.assertFalse(os.path.exists(self.k.RESTIC))

    def test_tools_self_update_when_present(self):
        calls = []

        def runner(cmd, **kw):
            calls.append(cmd)
            return subprocess.CompletedProcess(cmd, 0, "", "")
        self.assertEqual(self.k.tools(runner=runner), 0)
        self.assertEqual([c[1] for c in calls], ["self-update", "selfupdate"])

    def test_units_stop_before_backup_window(self):
        self.assertIn("OnCalendar=*-*-* 05:00", read("kopia-poza-domem.timer"))
        unit = read("kopia-poza-domem.service")
        self.assertIn("TimeoutStartSec=20h30min", unit)   # 05:00 + 20 h 30 min = 01:30 < 01:55
        self.assertNotIn("\nRuntimeMaxSec", unit)          # ignored with Type=oneshot
        self.assertIn("KillMode=mixed", unit)
        self.assertIn("Environment=KOPIA_LIMIT_KIB=", unit)


if __name__ == "__main__":
    unittest.main()
