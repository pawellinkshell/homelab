#!/usr/bin/env python3
"""Tests for vzdump-check (HOM-21, HOM-103). Run: python3 .ai/platform/services/vzdump-check/kod/test_vzdump_check.py"""
import importlib.machinery
import importlib.util
import os
import time
import unittest
import atexit
import shutil
import tempfile


def _mkdtemp():  # HOM-848: a temp dir of this test module, removed when the process exits
    d = tempfile.mkdtemp()
    atexit.register(shutil.rmtree, d, True)
    return d


os.environ["TZ"] = "Europe/Warsaw"
time.tzset()

HERE = os.path.dirname(os.path.abspath(__file__))
loader = importlib.machinery.SourceFileLoader("vzdump_check", os.path.join(HERE, "vzdump-check"))
spec = importlib.util.spec_from_loader("vzdump_check", loader)
vc = importlib.util.module_from_spec(spec)
loader.exec_module(vc)


def at(h, m, day=9):
    return time.mktime((2026, 11, day, h, m, 0, 0, 0, -1))


NOW = at(6, 0)          # vzdump-check.timer
START = at(2, 0)        # nightly vzdump job


def task(**kw):
    t = {"upid": "UPID:pve:1:2:3:vzdump::root@pam:", "starttime": START, "endtime": START + 185,
         "status": "OK", "type": "vzdump"}
    t.update(kw)
    return {k: v for k, v in t.items() if v is not None}


def no_log(node, upid):
    raise AssertionError("log must not be read")


class NightStart(unittest.TestCase):
    def test_morning(self):
        self.assertEqual(vc.night_start(NOW), at(1, 55))

    def test_before_window_uses_previous_night(self):
        self.assertEqual(vc.night_start(at(1, 0)), at(1, 55, day=8))

    def test_evening(self):
        self.assertEqual(vc.night_start(at(23, 0)), at(1, 55))


class Check(unittest.TestCase):
    def test_ok(self):
        code, lines = vc.check("pve", NOW, [task()], no_log)
        self.assertEqual(code, 0)
        self.assertEqual(lines, ["vzdump OK: zadanie z 2026-11-09 02:00, trwało 3 min 5 s"])

    def test_ok_ignores_older_tasks(self):
        old = task(starttime=at(2, 0, day=8), endtime=at(2, 3, day=8), status="job errors")
        code, lines = vc.check("pve", NOW, [task(), old], no_log)
        self.assertEqual(code, 0)
        self.assertEqual(len(lines), 1)

    def test_wake_ok_is_silent(self):
        code, lines = vc.check("pve", NOW, [task()], no_log, ("success", at(1, 55)))
        self.assertEqual((code, len(lines)), (0, 1))

    def test_failed_shows_log_lines(self):
        code, lines = vc.check("pve", NOW, [task(status="job errors")],
                               lambda n, u: ["101: ERROR: Backup of VM 101 failed"])
        self.assertEqual(code, 1)
        self.assertTrue(all(l.startswith("<3>") for l in lines))
        self.assertIn("brak późniejszego udanego", lines[0])
        self.assertIn("job errors", lines[1])
        self.assertIn("Backup of VM 101 failed", lines[2])

    def test_night_2026_11_09_failure_not_masked(self):
        """HOM-103: 02:00 failed (pbs-wd12 No route to host), manual 03:05 OK."""
        failed = task(upid="UPID:a", status="could not activate storage 'pbs-wd12'")
        manual = task(upid="UPID:b", starttime=at(3, 5), endtime=at(3, 8))
        code, lines = vc.check("pve", NOW, [manual, failed],
                               lambda n, u: ["ERROR: could not activate storage 'pbs-wd12': "
                                             "No route to host"],
                               ("exit-code", at(1, 55)))
        self.assertEqual(code, 1)
        text = "\n".join(lines)
        self.assertTrue(lines[0].startswith("<3>BŁĄD WoL"))
        self.assertIn("wake-pbs-for-backup.service", lines[0])
        self.assertIn("1 z 2 zadań", lines[1])
        self.assertIn("później udany przebieg z 2026-11-09 03:05", lines[1])
        self.assertIn("zadanie z 2026-11-09 02:00 zakończone", text)
        self.assertIn("No route to host", text)
        self.assertIn("zadanie z 2026-11-09 03:05: OK", text)
        self.assertNotIn("vzdump OK", text)
        self.assertLess(text.index("02:00 zakończone"), text.index("03:05: OK"))

    def test_wake_failed_vzdump_ok(self):
        code, lines = vc.check("pve", NOW, [task()], no_log, ("exit-code", at(1, 55)))
        self.assertEqual(code, 1)
        self.assertIn("BŁĄD WoL", lines[0])
        self.assertIn("vzdump OK", lines[1])

    def test_wake_failure_at_one_is_reported(self):
        # HOM-1470: the wake starts at 01:00, before the 01:55 night start
        code, lines = vc.check("pve", NOW, [task()], no_log, ("exit-code", at(1, 0)))
        self.assertEqual(code, 1)
        self.assertIn("BŁĄD WoL", lines[0])

    def test_wake_failure_from_previous_night_ignored(self):
        code, lines = vc.check("pve", NOW, [task()], no_log, ("exit-code", at(1, 55, day=8)))
        self.assertEqual((code, len(lines)), (0, 1))

    def test_warnings(self):
        code, lines = vc.check("pve", NOW, [task(status="WARNINGS: 1")], lambda n, u: [])
        self.assertEqual(code, 1)
        self.assertTrue(lines[0].startswith("<4>OSTRZEŻENIE"))

    def test_running(self):
        code, lines = vc.check("pve", NOW, [task(status=None, endtime=None)], no_log)
        self.assertEqual(code, 1)
        self.assertIn("wciąż trwa", lines[1])

    def test_stale(self):
        stale = task(starttime=NOW - 50 * 3600, endtime=NOW - 50 * 3600 + 60)
        code, lines = vc.check("pve", NOW, [stale], no_log)
        self.assertEqual(code, 1)
        self.assertIn("nie odbył", lines[0])

    def test_no_tasks(self):
        code, lines = vc.check("pve", NOW, [], no_log)
        self.assertEqual(code, 1)


class WakeResult(unittest.TestCase):
    def test_parses_systemctl_show(self):
        class R:
            returncode = 0
            stdout = "Result=exit-code\nExecMainStartTimestamp=@1794120000\n"
        orig = vc.subprocess.run
        vc.subprocess.run = lambda *a, **k: R()
        try:
            self.assertEqual(vc.wake_result(), ("exit-code", 1794120000.0))
        finally:
            vc.subprocess.run = orig

    def test_never_ran(self):
        class R:
            returncode = 0
            stdout = "Result=success\nExecMainStartTimestamp=\n"
        orig = vc.subprocess.run
        vc.subprocess.run = lambda *a, **k: R()
        try:
            self.assertIsNone(vc.wake_result())
        finally:
            vc.subprocess.run = orig


class Dumps(unittest.TestCase):
    def check(self, state):
        import json
        import tempfile
        p = os.path.join(_mkdtemp(), "stan.json")
        if state is not None:
            with open(p, "w") as f:
                json.dump(state, f)
        return vc.dumps_check(NOW, p)

    def ok_state(self, **kw):
        s = {"ts": START, "wynik": "ok",
             "pozycje": {"vaultwarden": {"ok": True}, "firefly": {"ok": True}}}
        s.update(kw)
        return s

    def test_ok(self):
        code, lines = self.check(self.ok_state())
        self.assertEqual(code, 0)
        self.assertIn("zrzuty baz OK: firefly, vaultwarden", lines[0])

    def test_missing_state(self):
        code, lines = self.check(None)
        self.assertEqual(code, 1)
        self.assertIn("brak stanu", lines[0])

    def test_previous_night(self):
        code, lines = self.check(self.ok_state(ts=at(2, 0, day=8)))
        self.assertEqual(code, 1)
        self.assertIn("tej nocy nie powstały", lines[0])

    def test_failed_item(self):
        code, lines = self.check(self.ok_state(wynik="blad", pozycje={
            "vaultwarden": {"ok": True}, "spliit": {"ok": False, "blad": "pg_dump: x"}}))
        self.assertEqual(code, 1)
        self.assertEqual(lines, ["<3>BŁĄD zrzuty baz z 2026-11-09 02:00: spliit: pg_dump: x"])


class Offsite(unittest.TestCase):
    """kopia-poza-domem state (HOM-251); NOW = 06:00, the 05:00 run of the same day."""

    def check(self, state):
        import json
        import tempfile
        p = os.path.join(_mkdtemp(), "poza-domem.json")
        if state is not None:
            with open(p, "w") as f:
                json.dump(state, f)
        return vc.offsite_check(NOW, p)

    def test_missing_state_is_a_warning(self):
        code, lines = self.check(None)
        self.assertEqual(code, 0)
        self.assertTrue(lines[0].startswith("<4>"), lines)

    def test_not_configured_is_a_warning(self):
        code, lines = self.check({"wynik": "brak-konfiguracji", "opis": "brak /etc/x", "ts": at(5, 0)})
        self.assertEqual(code, 0)
        self.assertIn("nieskonfigurowana: brak /etc/x", lines[0])

    def test_ok_yesterday_run_still_fresh(self):
        code, lines = self.check({"wynik": "ok", "ostatni_sukces": at(5, 40, day=8),
                                  "start": at(5, 0, day=8), "snapshot": "ab12cd34"})
        self.assertEqual(code, 0)
        self.assertIn("kopia poza domem OK: snapshot ab12cd34", lines[0])

    def test_running_with_recent_success(self):
        code, lines = self.check({"wynik": "w-toku", "start": at(5, 0),
                                  "ostatni_sukces": at(5, 30, day=7)})
        self.assertEqual(code, 0)
        self.assertIn("trwa", lines[0])

    def test_first_upload_interrupted_is_fine(self):
        code, lines = self.check({"wynik": "przerwane", "start": at(5, 0, day=8),
                                  "ts": at(1, 30), "ostatni_sukces": None})
        self.assertEqual(code, 0)
        self.assertIn("pierwsze wysyłanie", lines[0])

    def test_first_upload_stuck_is_an_error(self):
        code, _ = self.check({"wynik": "w-toku", "start": at(5, 0, day=6), "ostatni_sukces": None})
        self.assertEqual(code, 1)

    def test_error(self):
        code, lines = self.check({"wynik": "blad", "opis": "repozytorium niedostępne",
                                  "ts": at(5, 1), "ostatni_sukces": at(5, 30, day=8)})
        self.assertEqual(code, 1)
        self.assertIn("repozytorium niedostępne", lines[0])

    def test_stale_success(self):
        code, lines = self.check({"wynik": "przerwane", "start": at(5, 0, day=8),
                                  "ostatni_sukces": at(5, 30, day=6)})
        self.assertEqual(code, 1)
        self.assertIn("brak udanej kopii od 2026-11-06", lines[0])

    def test_unreadable_files_warn(self):
        code, lines = self.check({"wynik": "ostrzezenie", "opis": "x: permission denied",
                                  "ostatni_sukces": at(5, 50)})
        self.assertEqual(code, 0)
        self.assertTrue(lines[0].startswith("<4>"), lines)


class Nas(unittest.TestCase):   # HOM-281
    GOOD = {"smart_status": {"passed": True}, "power_on_time": {"hours": 1200},
            "ata_smart_attributes": {"table": [{"id": 5, "raw": {"value": 0}},
                                               {"id": 197, "raw": {"value": 0}}]},
            "ata_smart_self_test_log": {"standard": {"table": [
                {"type": {"string": "Extended offline"},
                 "status": {"string": "Completed without error", "passed": True}}]}}}

    def test_not_set_up_is_silent(self):
        self.assertEqual(vc.nas_check(False, False, None, None), (0, []))

    def test_ok(self):
        code, lines = vc.nas_check(True, True, (40.0, 400.0), self.GOOD)
        self.assertEqual(code, 0)
        self.assertIn("dysk sieciowy OK", lines[0])

    def test_unmounted(self):
        code, lines = vc.nas_check(True, False, None, None)
        self.assertEqual(code, 1)
        self.assertIn("nie jest zamontowany", lines[0])

    def test_over_85_percent(self):
        code, lines = vc.nas_check(True, True, (86.0, 90.0), self.GOOD)
        self.assertEqual(code, 1)
        self.assertTrue(lines[0].startswith("<4>OSTRZEŻENIE"), lines)
        self.assertEqual(len(lines), 1)

    def test_nas_full_boundary(self):
        """HOM-551: `used > NAS_FULL`, so exactly 85 % is still OK; anything above warns."""
        self.assertEqual(vc.NAS_FULL, 85)
        code, lines = vc.nas_check(True, True, (85.0, 90.0), self.GOOD)
        self.assertEqual(code, 0)
        self.assertIn("dysk sieciowy OK", lines[0])
        for used in (85.1, 86.0):
            with self.subTest(used=used):
                code, lines = vc.nas_check(True, True, (used, 90.0), self.GOOD)
                self.assertEqual(code, 1)
                self.assertTrue(lines[0].startswith("<4>OSTRZEŻENIE"), lines)

    def test_reallocated_sectors(self):
        smart = dict(self.GOOD, ata_smart_attributes={"table": [{"id": 5, "raw": {"value": 8}}]})
        code, lines = vc.nas_check(True, True, (10.0, 600.0), smart)
        self.assertEqual(code, 1)
        self.assertIn("realokowane sektory 8", lines[0])

    def test_failed_health_and_selftest(self):
        smart = dict(self.GOOD, smart_status={"passed": False},
                     ata_smart_self_test_log={"standard": {"table": [
                         {"status": {"string": "Completed: read failure", "passed": False}}]}})
        code, lines = vc.nas_check(True, True, (10.0, 600.0), smart)
        self.assertEqual(code, 1)
        self.assertIn("zdrowie FAILED", lines[0])
        self.assertIn("read failure", lines[0])

    def test_unreadable_smart(self):
        code, lines = vc.nas_check(True, True, (10.0, 600.0), None)
        self.assertEqual(code, 1)
        self.assertIn("SMART nieczytelny", lines[-1])

    def test_fstab_parsing(self):
        import tempfile
        with tempfile.NamedTemporaryFile("w", delete=False) as f:
            f.write("# UUID=x /mnt/szybki ext4\nUUID=a /mnt/crucial ext4 defaults 0 2\n")
        self.assertFalse(vc.nas_in_fstab(f.name))
        with open(f.name, "a") as g:
            g.write("UUID=b /mnt/szybki ext4 defaults,nofail 0 2\n")
        self.assertTrue(vc.nas_in_fstab(f.name))
        os.unlink(f.name)


if __name__ == "__main__":
    unittest.main()
