#!/usr/bin/env python3
"""Tests for deploy/nightly-backup (HOM-92). Run: python3 deploy/nightly-backup/test_nightly_backup.py"""
import os
import re
import subprocess
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))


def path(name):
    return os.path.join(HERE, name)


def read(name):
    with open(path(name)) as f:
        return f.read()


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
        tmp = tempfile.mkdtemp()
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
    """zrzuty-baz with ct()/pull() faked over a temp dir that stands for the CT 101 disk."""

    def setUp(self):
        import sqlite3
        import tempfile
        self.zb = load_dumps()
        self.tmp = tempfile.mkdtemp()
        self.ctroot = os.path.join(self.tmp, "ct")
        self.zb.DEST = os.path.join(self.tmp, "crucial", "zrzuty")
        self.zb.STATE = os.path.join(self.tmp, "crucial", "zrzuty-stan", "stan.json")
        self.zb.KEEP = 2
        self.zb.log = lambda msg, err=False: self.logs.append(msg)
        self.logs, self.calls = [], []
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

    def fake_ct(self, script, timeout=600):
        import hashlib
        import time as t
        self.calls.append(script)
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

    def fake_pull(self, src, dest):
        import shutil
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
        def down(script, timeout=600):
            raise self.zb.Fail("CT 101 is not running")
        self.zb.ct = down
        self.assertEqual(self.zb.main(), 1)
        self.assertTrue(all("niedostępny" in v["blad"] for v in self.state()["pozycje"].values()))


class Wiring(unittest.TestCase):
    def test_poweroff_runs_in_every_case(self):
        unit = read("immich-library-backup.service")
        # "-" so a failed power-off does not skip the vzdump-check ExecStopPost after it
        self.assertIn("ExecStopPost=-/usr/local/sbin/pbs-poweroff", unit)
        self.assertIn("WantsMountsFor=/mnt/crucial/immich", unit)
        self.assertNotIn("RequiresMountsFor", unit)
        m = re.search(r"^TimeoutStopSec=(\d+)h(\d+)min$", unit, re.M)
        self.assertTrue(m and int(m.group(1)) * 60 + int(m.group(2)) > 120)
        self.assertIn("wait-for-vzdump 7200", read("pbs-poweroff"))
        self.assertNotIn("ssh", read("immich-pbs-backup").replace("pbs-poweroff", ""))

    def run_backup(self, media_files=(), fail_on="", doc_files=(), pct_rc=0, mail_files=()):
        """Run immich-pbs-backup with a fake proxmox-backup-client; return (rc, calls, out)."""
        import tempfile
        tmp = tempfile.mkdtemp()
        crucial = os.path.join(tmp, "crucial")
        os.makedirs(os.path.join(crucial, "immich", "library"))
        for rel in media_files:
            os.makedirs(os.path.dirname(os.path.join(crucial, "media", rel)), exist_ok=True)
            open(os.path.join(crucial, "media", rel), "w").close()
        for rel in doc_files:
            os.makedirs(os.path.dirname(os.path.join(crucial, "dokumenty", rel)), exist_ok=True)
            open(os.path.join(crucial, "dokumenty", rel), "w").close()
        for rel in mail_files:
            os.makedirs(os.path.dirname(os.path.join(crucial, "poczta", rel)), exist_ok=True)
            open(os.path.join(crucial, "poczta", rel), "w").close()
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
        env = {**os.environ, "NB_CRUCIAL": crucial, "NB_PBC": pbc, "NB_MOUNTPOINT": "true",
               "NB_PCT": pct,
               "PBS_REPOSITORY": "u@pbs!t@h:wd12"}
        r = subprocess.run(["bash", path("immich-pbs-backup")], capture_output=True, text=True, env=env)
        lines = open(calls).read().splitlines() if os.path.exists(calls) else []
        return r.returncode, lines, r.stdout + r.stderr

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
        self.assertIn("BŁĄD: backup dokumentów", out)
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
        self.assertIn("Poczta:", out)
        self.assertFalse(any("mail-auto" in c for c in calls))

    def test_mail_failure_does_not_skip_media(self):
        rc, calls, out = self.run_backup(media_files=("filmy/x.mkv",), mail_files=("wp/INBOX/cur/1",),
                                         fail_on="mail-auto")
        self.assertEqual(rc, 1)
        self.assertIn("BŁĄD: backup poczty", out)
        self.assertIn("--backup-id media-library-auto", calls[-2])

    def test_no_secrets(self):
        for name in os.listdir(HERE):
            if os.path.isfile(path(name)) and not name.endswith(".py"):
                self.assertNotRegex(read(name), r"PBS_PASSWORD=|BEGIN [A-Z ]*PRIVATE KEY", name)

    def test_bash_syntax(self):
        for name in ("immich-after-vzdump", "immich-pbs-backup", "pbs-poweroff",
                     "wait-for-vzdump", "wake-pbs-for-backup", "vaultwarden-db-backup"):
            r = subprocess.run(["bash", "-n", path(name)], capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, name + r.stderr)


if __name__ == "__main__":
    unittest.main()
