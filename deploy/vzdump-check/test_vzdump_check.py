#!/usr/bin/env python3
"""Tests for vzdump-check (HOM-21, HOM-103). Run: python3 deploy/vzdump-check/test_vzdump_check.py"""
import importlib.machinery
import importlib.util
import os
import time
import unittest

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
        p = os.path.join(tempfile.mkdtemp(), "stan.json")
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
        p = os.path.join(tempfile.mkdtemp(), "poza-domem.json")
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


if __name__ == "__main__":
    unittest.main()
