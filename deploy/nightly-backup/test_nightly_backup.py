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

    def test_job_start_failure_never_stops_vzdump(self):
        env = {"PATH": "/usr/bin:/bin", "STOREID": "pbs-wd12", "VW_BACKUP": "/bin/false"}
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
