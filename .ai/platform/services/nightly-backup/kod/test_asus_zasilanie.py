#!/usr/bin/env python3
"""Tests for asus-zasilanie (HOM-272). Run: python3 .ai/platform/services/nightly-backup/kod/test_asus_zasilanie.py"""
import importlib.machinery
import importlib.util
import json
import os
import socket
import tempfile
import threading
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
loader = importlib.machinery.SourceFileLoader("asus_zasilanie", os.path.join(HERE, "asus-zasilanie"))
spec = importlib.util.spec_from_loader("asus_zasilanie", loader)
az = importlib.util.module_from_spec(spec)
loader.exec_module(az)


class Helper(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        d = self.tmp.name
        az.REQUEST = os.path.join(d, "asus-zadanie.json")
        az.RESULT = os.path.join(d, "run", "wynik.json")
        az.WAKE = self.script("wake", "echo woken; exit ${WAKE_RC:-0}")
        az.PVE_OP = self.script("pve-op", 'echo "$@" > "%s/pve-op.args"\n'
                                'if [ -n "$MSG" ]; then echo "pve-op: $MSG" >&2; fi\n'
                                'exit ${PVE_OP_RC:-0}' % d)
        az.SYSTEMCTL = [self.script("systemctl", 'echo "$@" >> "%s/systemctl.args"' % d)]
        az.POLL = 0.05
        az.OFF_WAIT = 1
        az.HOST = "127.0.0.1"
        self.srv = None
        az.PORT = self.free_port()
        for k in ("WAKE_RC", "PVE_OP_RC", "MSG"):
            os.environ.pop(k, None)

    def tearDown(self):
        self.stop_pbs()
        self.tmp.cleanup()

    def script(self, name, body):
        p = os.path.join(self.tmp.name, name)
        with open(p, "w") as f:
            f.write("#!/bin/sh\n" + body + "\n")
        os.chmod(p, 0o755)
        return p

    @staticmethod
    def free_port():
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            return s.getsockname()[1]

    def start_pbs(self):
        self.srv = socket.socket()
        self.srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.srv.bind(("127.0.0.1", az.PORT))
        self.srv.listen()
        threading.Thread(target=self._accept, args=(self.srv,), daemon=True).start()

    @staticmethod
    def _accept(srv):
        while True:
            try:
                c, _ = srv.accept()
                c.close()
            except OSError:
                return

    def stop_pbs(self):
        if self.srv:
            self.srv.close()
            self.srv = None

    def request(self, action, age=0):
        with open(az.REQUEST, "w") as f:
            json.dump({"akcja": action, "ts": time.time() - age}, f)

    def systemctl_calls(self):
        p = os.path.join(self.tmp.name, "systemctl.args")
        return open(p).read().splitlines() if os.path.exists(p) else []

    def result(self):
        with open(az.RESULT) as f:
            return json.load(f)

    # --- request file ---
    def test_take_removes_request(self):
        self.request("wlacz")
        self.assertEqual(az.take_request(), "wlacz")
        self.assertFalse(os.path.exists(az.REQUEST))
        self.assertIsNone(az.take_request())

    def test_stale_request_ignored(self):
        self.request("wylacz", age=az.MAX_AGE + 5)
        self.assertIsNone(az.take_request())
        self.assertFalse(os.path.exists(az.REQUEST))

    def test_unknown_or_broken_request_ignored(self):
        self.request("reboot")
        self.assertIsNone(az.take_request())
        with open(az.REQUEST, "w") as f:
            f.write("not json")
        self.assertIsNone(az.take_request())

    # --- wake ---
    def test_wake_when_already_up(self):
        self.start_pbs()
        az.handle("wlacz")
        r = self.result()
        self.assertEqual((r["akcja"], r["stan"]), ("wlacz", "ok"))
        self.assertIn("już działa", r["komunikat"])

    def test_wake_runs_script(self):
        az.handle("wlacz")
        self.assertEqual(self.result()["stan"], "ok")
        self.assertEqual(self.systemctl_calls(), [])

    def test_wake_failure(self):
        os.environ["WAKE_RC"] = "1"
        az.handle("wlacz")
        self.assertEqual(self.result()["stan"], "blad")
        self.assertEqual(oct(os.stat(az.RESULT).st_mode & 0o777), "0o644")

    # --- power off ---
    def test_poweroff_when_already_off(self):
        az.handle("wylacz")
        self.assertEqual(self.result()["stan"], "ok")
        self.assertFalse(os.path.exists(os.path.join(self.tmp.name, "pve-op.args")))
        # HOM-20: the strip still goes off (the unit checks silence itself)
        self.assertEqual(self.systemctl_calls(), ["start --no-block listwa-asus-wylacz.service"])

    def test_poweroff_uses_pve_op(self):
        self.start_pbs()
        threading.Timer(0.2, self.stop_pbs).start()  # the ASUS goes down after the command
        az.handle("wylacz")
        with open(os.path.join(self.tmp.name, "pve-op.args")) as f:
            self.assertEqual(f.read().split(), ["asus-poweroff"])
        r = self.result()
        self.assertEqual(r["stan"], "ok")
        self.assertIn("wyłączony", r["komunikat"])
        self.assertEqual(self.systemctl_calls(), ["start --no-block listwa-asus-wylacz.service"])

    def test_poweroff_refused_in_polish(self):
        self.start_pbs()
        os.environ.update(PVE_OP_RC="4", MSG="precondition pbs-idle: 1 running PBS task(s)")
        az.handle("wylacz")
        r = self.result()
        self.assertEqual(r["stan"], "odmowa")
        self.assertEqual(self.systemctl_calls(), [])
        self.assertIn("PBS ma uruchomione zadanie", r["komunikat"])

    def test_poweroff_refused_backup_window(self):
        self.start_pbs()
        os.environ.update(PVE_OP_RC="3", MSG="denied: backup window 01:00-04:47: no asus-poweroff from the wake start")
        az.handle("wylacz")
        self.assertIn("okno nocnej kopii (01:00–04:47)", self.result()["komunikat"])
        self.assertEqual(self.systemctl_calls(), [])   # refused: the strip stays on

    def test_poweroff_still_answering(self):
        self.start_pbs()
        az.handle("wylacz")
        self.assertEqual(self.result()["stan"], "blad")


if __name__ == "__main__":
    unittest.main()
