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
        for phase, store in (("job-start", "pbs-wd12"), ("backup-end", "pbs-wd12"),
                             ("job-end", "local")):
            r = self.run_hook(phase, store)
            self.assertEqual((r.returncode, r.stdout), (0, ""), (phase, store))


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

    def test_no_secrets(self):
        for name in os.listdir(HERE):
            if os.path.isfile(path(name)) and not name.endswith(".py"):
                self.assertNotRegex(read(name), r"PBS_PASSWORD=|BEGIN [A-Z ]*PRIVATE KEY", name)

    def test_bash_syntax(self):
        for name in ("immich-after-vzdump", "immich-pbs-backup", "pbs-poweroff",
                     "wait-for-vzdump", "wake-pbs-for-backup"):
            r = subprocess.run(["bash", "-n", path(name)], capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, name + r.stderr)


if __name__ == "__main__":
    unittest.main()
