#!/usr/bin/env python3
"""Tests for the iPhone backup scripts (HOM-120) with fake tools; no phone, CT or PBS needed.

Run: python3 .ai/modules/iphone-kopia/kod/test_iphone_kopia.py
"""
import fcntl
import json
import os
import stat
import subprocess
import tempfile
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
KOPIA = os.path.join(HERE, *[".."] * 3, "infra", "compute", "iphone-kopia", "kod", "ct", "iphone-kopia")
NOC = os.path.join(HERE, "asus", "iphone-kopia-noc")
POWEROFF = os.path.join(HERE, "asus", "asus-poweroff-po-iphone")
UDID = "00008150-000A1B2C3D4E5F60"


def fake(path, body):
    with open(path, "w") as f:
        f.write("#!/bin/bash\n" + body + "\n")
    os.chmod(path, os.stat(path).st_mode | stat.S_IXUSR)
    return path


class KopiaTest(unittest.TestCase):
    """ct/iphone-kopia: one attempt inside CT 201."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        t = self.tmp.name
        self.data = os.path.join(t, "data")
        os.makedirs(os.path.join(self.data, "lockdown"))
        open(os.path.join(self.data, "lockdown", f"{UDID}.plist"), "w").close()
        open(os.path.join(self.data, "lockdown", "SystemConfiguration.plist"), "w").close()
        self.calls = os.path.join(t, "calls")
        self.lock = os.path.join(t, "lock")
        self.env = dict(os.environ, IK_DATA=self.data, IK_WAIT_S="0", IK_SLEEP="true",
                        IK_MOUNTPOINT="true", IK_UDID_FILE=os.path.join(t, "brak"),
                        IK_WEBHOOK_FILE=os.path.join(t, "webhook"), IK_LOCK=self.lock)
        self.set_ids(usb=UDID)
        self.set_encrypt("true")
        self.set_backup(ok=True)
        self.env["IK_CURL"] = fake(os.path.join(t, "curl"), f'echo "curl $*" >> {self.calls}')
        self.env["IK_SYSTEMCTL"] = fake(os.path.join(t, "systemctl"), f'echo "systemctl $*" >> {self.calls}')

    def tearDown(self):
        self.tmp.cleanup()

    def set_ids(self, usb):
        self.env["IK_IDEVICE_ID"] = fake(
            os.path.join(self.tmp.name, "idevice_id"),
            f'[[ "$1" == -l ]] && echo "{usb}"; exit 0')

    def set_encrypt(self, value):
        self.env["IK_IDEVICEINFO"] = fake(os.path.join(self.tmp.name, "ideviceinfo"), f'echo "{value}"')

    def set_backup(self, ok, write=True):
        d = os.path.join(self.data, "kopia", UDID)
        body = f'echo "backup $*" >> {self.calls}\n'
        if write:
            body += (f'mkdir -p {d}; echo x > {d}/Manifest.db; echo x > {d}/Status.plist;'
                     f' echo "<key>IsEncrypted</key><true/>" > {d}/Manifest.plist\n')
        body += "exit 0" if ok else "exit 1"
        self.env["IK_IDEVICEBACKUP2"] = fake(os.path.join(self.tmp.name, "idevicebackup2"), body)

    def run_kopia(self):
        return subprocess.run([KOPIA], env=self.env, capture_output=True, text=True, timeout=30)

    def state(self):
        with open(os.path.join(self.data, "stan.json")) as f:
            return json.load(f)

    def calls_text(self):
        if not os.path.exists(self.calls):
            return ""
        with open(self.calls) as f:
            return f.read()

    def test_usb_backup_ok(self):
        r = self.run_kopia()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn(f"backup -u {UDID} backup {self.data}/kopia", self.calls_text())
        s = self.state()
        self.assertEqual((s["wynik"], s["polaczenie"]), ("ok", "usb"))
        self.assertAlmostEqual(s["ostatnia_udana"], time.time(), delta=60)

    def test_restarts_usbmuxd_until_phone_shows_up(self):
        # No USB uevents in the CT: usbmuxd sees a newly plugged phone only after a restart.
        marker = os.path.join(self.tmp.name, "restarted")
        self.env["IK_SYSTEMCTL"] = fake(os.path.join(self.tmp.name, "systemctl"),
                                        f'echo "systemctl $*" >> {self.calls}; touch {marker}')
        self.env["IK_IDEVICE_ID"] = fake(os.path.join(self.tmp.name, "idevice_id"),
                                         f'[[ "$1" == -l && -e {marker} ]] && echo "{UDID}"; exit 0')
        self.env["IK_WAIT_S"] = "60"
        r = self.run_kopia()
        self.assertEqual(r.returncode, 0, r.stderr)
        calls = self.calls_text()
        self.assertIn("systemctl restart usbmuxd.service", calls)
        self.assertLess(calls.index("systemctl restart"), calls.index("backup -u"))

    def test_no_bridge_restart_when_phone_visible(self):
        self.assertEqual(self.run_kopia().returncode, 0)
        self.assertNotIn("systemctl", self.calls_text())

    def test_backup_ignoring_sigterm_is_killed(self):
        pidfile = os.path.join(self.tmp.name, "pid")
        self.env["IK_IDEVICEBACKUP2"] = fake(os.path.join(self.tmp.name, "idevicebackup2"),
                                             f"trap '' TERM; echo $$ > {pidfile}; while :; do :; done")
        self.env.update(IK_BACKUP_TIMEOUT="1", IK_KILL_AFTER="1")
        t0 = time.time()
        try:
            r = self.run_kopia()
            self.assertEqual(r.returncode, 1)
            self.assertLess(time.time() - t0, 15)
            self.assertEqual(self.state()["wynik"], "blad")
            with open(pidfile) as f:
                pid = int(f.read())
            time.sleep(0.2)
            with self.assertRaises(ProcessLookupError):
                os.kill(pid, 0)
        finally:
            if os.path.exists(pidfile):
                with open(pidfile) as f:
                    try:
                        os.kill(int(f.read()), 9)
                    except (ProcessLookupError, ValueError):
                        pass

    def test_second_run_while_one_holds_lock_changes_nothing(self):
        with open(self.lock, "w") as held:
            fcntl.flock(held, fcntl.LOCK_EX | fcntl.LOCK_NB)
            r = self.run_kopia()
        self.assertEqual(r.returncode, 1)
        self.assertIn("trwa", r.stderr)
        self.assertFalse(os.path.exists(os.path.join(self.data, "stan.json")))
        self.assertEqual(self.calls_text(), "")

    def test_phone_absent_exit_3_keeps_last_success(self):
        with open(os.path.join(self.data, "stan.json"), "w") as f:
            json.dump({"ostatnia_udana": 1700000000}, f)
        self.set_ids(usb="")
        r = self.run_kopia()
        self.assertEqual(r.returncode, 3)
        self.assertEqual(self.state()["wynik"], "brak_telefonu")
        self.assertEqual(self.state()["ostatnia_udana"], 1700000000)
        self.assertNotIn("backup", self.calls_text())

    def test_unencrypted_refused(self):
        self.set_encrypt("false")
        r = self.run_kopia()
        self.assertEqual(r.returncode, 4)
        self.assertNotIn("backup", self.calls_text())

    def test_backup_error(self):
        self.set_backup(ok=False)
        self.assertEqual(self.run_kopia().returncode, 1)
        self.assertEqual(self.state()["wynik"], "blad")

    def test_exit_0_without_fresh_result_is_error(self):
        self.set_backup(ok=True, write=False)
        self.assertEqual(self.run_kopia().returncode, 1)

    def test_two_paired_devices_need_udid_file(self):
        open(os.path.join(self.data, "lockdown", "inny.plist"), "w").close()
        self.assertEqual(self.run_kopia().returncode, 1)
        with open(self.env["IK_UDID_FILE"], "w") as f:
            f.write(UDID + "\n")
        self.assertEqual(self.run_kopia().returncode, 0)

    def test_webhook_only_after_success(self):
        with open(self.env["IK_WEBHOOK_FILE"], "w") as f:
            f.write("http://192.168.51.11/api/webhook/x\n")
        self.set_ids(usb="")
        self.run_kopia()
        self.assertNotIn("curl", self.calls_text())
        self.set_ids(usb=UDID)
        self.assertEqual(self.run_kopia().returncode, 0)
        self.assertIn("curl", self.calls_text())


class NocTest(unittest.TestCase):
    """asus/iphone-kopia-noc: retries, PBS copy, CT updates."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        t = self.tmp.name
        self.src = os.path.join(t, "src")
        os.makedirs(os.path.join(self.src, "lockdown"))
        self.calls = os.path.join(t, "calls")
        self.results = os.path.join(t, "results")
        self.env = dict(os.environ, IKN_SRC=self.src, IKN_WD12=t, IKN_MOUNTPOINT="true",
                        IKN_SLEEP="true", IKN_RETRY_S="1200", PBS_REPOSITORY="x@pbs@localhost:wd12",
                        PBS_PASSWORD="nie-sekret")
        # Fake pct: `exec CT -- iphone-kopia` returns the next code from the results file.
        self.env["IKN_PCT"] = fake(os.path.join(t, "pct"), f'''echo "pct $*" >> {self.calls}
if [[ "$1" == status ]]; then echo "status: running"; exit 0; fi
if [[ "$*" == */usr/local/sbin/iphone-kopia* ]]; then
  code=$(head -n1 {self.results}); sed -i 1d {self.results}; exit "${{code:-3}}"
fi
exit 0''')
        self.env["IKN_PBC"] = fake(os.path.join(t, "pbc"), f'echo "pbc $*" >> {self.calls}')
        self.env["IKN_SYSTEMCTL"] = fake(os.path.join(t, "systemctl"), f'echo "systemctl $*" >> {self.calls}')
        self.tasks = os.path.join(t, "tasks")
        self.pbs_tasks("[]")
        self.env["IKN_PBM"] = fake(os.path.join(t, "pbm"), f'cat {self.tasks}')
        self.env["IKN_PGREP"] = fake(os.path.join(t, "pgrep"), "exit 1")
        self.env.pop("TRIGGER_UNIT", None)
        self.window(attempts=10)

    def tearDown(self):
        self.tmp.cleanup()

    def window(self, attempts):
        # Fake clock: each call moves one retry interval forward (the fake sleep does not wait).
        now = int(time.time())
        tick = os.path.join(self.tmp.name, "tick")
        self.env["IKN_NOW"] = fake(os.path.join(self.tmp.name, "now"), f'''n=$(cat {tick} 2>/dev/null || echo 0)
echo $((n + 1)) > {tick}
echo $(({now} + n * 1200))''')
        self.env["IKN_DEADLINE_TS"] = str(now + attempts * 1200 - 1)

    def pbs_tasks(self, text):
        with open(self.tasks, "w") as f:
            f.write(text + "\n")

    def evening(self, boot_in_window=True, before_off=True):
        # Timer start (systemd sets TRIGGER_UNIT); window and power-off limit around the fake clock.
        now = int(time.time())
        self.env.update(TRIGGER_UNIT="iphone-kopia-noc.timer", IKN_BOOT_TS=str(now - 180),
                        IKN_WIN_FROM_TS=str(now - 600 if boot_in_window else now + 600),
                        IKN_WIN_TO_TS=str(now + 3600),
                        IKN_OFF_TS=str(now + 86400 if before_off else now - 1))

    def results_seq(self, *codes):
        with open(self.results, "w") as f:
            f.write("\n".join(str(c) for c in codes) + "\n")

    def run_noc(self):
        r = subprocess.run([NOC], env=self.env, capture_output=True, text=True, timeout=30)
        calls = ""
        if os.path.exists(self.calls):
            with open(self.calls) as f:
                calls = f.read()
        return r, calls

    def test_success_first_try_copies_to_pbs_and_updates_ct(self):
        self.results_seq(0)
        r, calls = self.run_noc()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn(f"pbc backup iphone.pxar:{self.src} --backup-type host --backup-id iphone-auto", calls)
        self.assertIn("--change-detection-mode metadata", calls)
        self.assertIn("pbc prune host/iphone-auto --keep-daily 7 --keep-weekly 4 --keep-monthly 6", calls)
        self.assertIn("unattended-upgrade", calls)
        self.assertEqual(calls.count("iphone-kopia"), 1)

    def test_absent_phone_retries_until_deadline(self):
        self.results_seq(3, 3, 0)
        r, calls = self.run_noc()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(calls.count("/usr/local/sbin/iphone-kopia"), 3)

    def test_deadline_stops_retries_no_pbs_copy(self):
        self.window(attempts=2)
        self.results_seq(3, 3, 3, 3)
        r, calls = self.run_noc()
        self.assertEqual(r.returncode, 1)
        self.assertEqual(calls.count("/usr/local/sbin/iphone-kopia"), 2)
        self.assertNotIn("pbc", calls)
        self.assertIn("unattended-upgrade", calls)

    def test_encryption_off_no_retry(self):
        self.results_seq(4, 0)
        r, calls = self.run_noc()
        self.assertEqual(r.returncode, 1)
        self.assertEqual(calls.count("/usr/local/sbin/iphone-kopia"), 1)

    def test_two_errors_stop(self):
        self.results_seq(1, 1, 0)
        r, calls = self.run_noc()
        self.assertEqual(r.returncode, 1)
        self.assertEqual(calls.count("/usr/local/sbin/iphone-kopia"), 2)

    def test_missing_pbs_credentials_fail(self):
        self.results_seq(0)
        del self.env["PBS_PASSWORD"]
        r, calls = self.run_noc()
        self.assertEqual(r.returncode, 1)
        self.assertNotIn("pbc", calls)

    def test_unpaired_stops_early(self):
        os.rmdir(os.path.join(self.src, "lockdown"))
        r, calls = self.run_noc()
        self.assertEqual(r.returncode, 1)
        self.assertEqual(calls, "")

    def test_timer_start_outside_evening_window_does_nothing(self):
        self.evening(boot_in_window=False)
        self.results_seq(0)
        r, calls = self.run_noc()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(calls, "")

    def test_evening_run_sends_start_event_then_powers_off(self):
        self.evening()
        self.results_seq(0)
        r, calls = self.run_noc()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn('\\"wynik\\":\\"start\\"', calls)
        self.assertLess(calls.index("ha.webhook"), calls.index("/usr/local/sbin/iphone-kopia"))
        self.assertIn("systemctl poweroff --no-block", calls)

    def test_manual_run_no_start_event_no_poweroff(self):
        self.results_seq(0)
        r, calls = self.run_noc()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertNotIn("ha.webhook", calls)
        self.assertNotIn("poweroff", calls)

    def test_evening_no_poweroff_while_pbs_busy(self):
        self.evening()
        self.pbs_tasks('[{"upid":"UPID:pbs:x"}]')
        self.results_seq(0)
        r, calls = self.run_noc()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertNotIn("poweroff", calls)

    def test_evening_no_poweroff_while_manual_backup_runs(self):
        self.evening()
        self.env["IKN_PGREP"] = fake(os.path.join(self.tmp.name, "pgrep"),
                                     f'echo "pgrep $*" >> {self.calls}; echo 4242')
        self.results_seq(1, 1)
        r, calls = self.run_noc()
        self.assertIn("pgrep -x iphone-kopia|idevicebackup2", calls)
        self.assertNotIn("poweroff", calls)

    def test_evening_no_poweroff_after_limit(self):
        self.evening(before_off=False)
        self.results_seq(3)
        r, calls = self.run_noc()
        self.assertEqual(r.returncode, 1)
        self.assertNotIn("poweroff", calls)

    def test_ha_start_event_does_not_set_last_backup(self):
        with open(os.path.join(HERE, "ha", "iphone-kopia.yaml"), encoding="utf-8") as f:
            webhook = f.read().split("\n---\n", 1)[0]
        ok, start = webhook.index("wynik == 'ok'"), webhook.index("wynik == 'start'")
        # The helper is set only inside the "ok" branch of the choose.
        self.assertLess(ok, webhook.index("input_datetime.set_datetime"))
        self.assertLess(webhook.index("input_datetime.set_datetime"), start)
        self.assertEqual(webhook.count("input_datetime.set_datetime"), 1)
        self.assertIn("notify.mobile_app_iphone", webhook[start:])


class PoweroffTest(unittest.TestCase):
    """asus/asus-poweroff-po-iphone: Lenovo's power-off waits for the iPhone backup."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        t = self.tmp.name
        self.calls = os.path.join(t, "calls")
        self.active = os.path.join(t, "active")
        self.state = os.path.join(t, "state")
        self.env = dict(os.environ, APPI_SLEEP="true", APPI_WAIT_S="90")
        # Like systemctl is-active: prints the state; exit 0 only for "active" (a running
        # oneshot unit is "activating", exit 3).
        self.env["APPI_SYSTEMCTL"] = fake(os.path.join(t, "systemctl"), f'''echo "systemctl $*" >> {self.calls}
if [[ "$1" == is-active ]]; then
  n=$(cat {self.active} 2>/dev/null || echo 0)
  if (( n > 0 )); then
    echo $((n - 1)) > {self.active}; st=$(cat {self.state}); echo "$st"
    [[ "$st" == active ]] && exit 0 || exit 3
  fi
  echo inactive; exit 3
fi
exit 0''')
        self.env["APPI_SYSTEMD_RUN"] = fake(os.path.join(t, "systemd-run"), f'echo "run $*" >> {self.calls}')
        # Fake pgrep: a manual backup in CT 201 (visible from the host) for the next N calls.
        self.procs = os.path.join(t, "procs")
        self.env["APPI_PGREP"] = fake(os.path.join(t, "pgrep"), f'''echo "pgrep $*" >> {self.calls}
n=$(cat {self.procs} 2>/dev/null || echo 0)
if (( n > 0 )); then echo $((n - 1)) > {self.procs}; echo 4242; exit 0; fi
exit 1''')

    def tearDown(self):
        self.tmp.cleanup()

    def run_po(self, *args, active=0, procs=0, state="active"):
        with open(self.active, "w") as f:
            f.write(str(active))
        with open(self.state, "w") as f:
            f.write(state)
        with open(self.procs, "w") as f:
            f.write(str(procs))
        r = subprocess.run([POWEROFF, *args], env=self.env, capture_output=True, text=True, timeout=30)
        with open(self.calls) as f:
            return r, f.read()

    def test_idle_powers_off_now(self):
        r, calls = self.run_po()
        self.assertEqual(r.returncode, 0)
        self.assertIn("systemctl poweroff --no-block", calls)
        self.assertNotIn("run ", calls)

    def test_backup_running_defers(self):
        r, calls = self.run_po(active=5)
        self.assertEqual(r.returncode, 0)
        self.assertIn("run --unit=asus-poweroff-po-iphone", calls)
        self.assertNotIn("poweroff --no-block", calls)

    def test_running_oneshot_unit_defers(self):
        # iphone-kopia-noc.service is Type=oneshot: "activating" for its whole run.
        r, calls = self.run_po(active=5, state="activating")
        self.assertEqual(r.returncode, 0)
        self.assertIn("run --unit=asus-poweroff-po-iphone", calls)
        self.assertNotIn("poweroff --no-block", calls)

    def test_wait_mode_waits_for_activating_unit(self):
        r, calls = self.run_po("--czekaj", active=2, state="activating")
        self.assertEqual(r.returncode, 0)
        self.assertEqual(calls.count("is-active"), 3)
        self.assertIn("poweroff --no-block", calls)

    def test_wait_mode_powers_off_after_unit_ends(self):
        r, calls = self.run_po("--czekaj", active=2)
        self.assertEqual(r.returncode, 0)
        self.assertEqual(calls.count("is-active"), 3)
        self.assertIn("poweroff --no-block", calls)

    def test_manual_backup_in_ct_defers(self):
        r, calls = self.run_po(procs=5)
        self.assertEqual(r.returncode, 0)
        self.assertIn("pgrep -x iphone-kopia|idevicebackup2", calls)
        self.assertIn("run --unit=asus-poweroff-po-iphone", calls)
        self.assertNotIn("poweroff --no-block", calls)

    def test_wait_mode_waits_for_manual_backup(self):
        r, calls = self.run_po("--czekaj", procs=2)
        self.assertEqual(r.returncode, 0)
        self.assertEqual(calls.count("pgrep"), 3)
        self.assertIn("poweroff --no-block", calls)
        self.assertNotIn("UWAGA", r.stderr)

    def test_wait_mode_gives_up_after_limit(self):
        r, calls = self.run_po("--czekaj", active=100)
        self.assertIn("poweroff --no-block", calls)
        self.assertEqual(calls.count("is-active"), 4)  # 90 s limit, 30 s steps
        self.assertIn("UWAGA", r.stderr)


if __name__ == "__main__":
    unittest.main()
