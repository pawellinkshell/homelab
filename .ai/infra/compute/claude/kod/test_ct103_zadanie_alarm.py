#!/usr/bin/env python3
"""Tests for ct103-zadanie-alarm (HOM-1532). Run: python3 .ai/infra/compute/claude/kod/test_ct103_zadanie_alarm.py"""
import importlib.machinery
import importlib.util
import os
import unittest
import unittest.mock

HERE = os.path.dirname(os.path.abspath(__file__))
loader = importlib.machinery.SourceFileLoader("alarm", os.path.join(HERE, "ct103-zadanie-alarm"))
spec = importlib.util.spec_from_loader("alarm", loader)
alarm = importlib.util.module_from_spec(spec)
loader.exec_module(alarm)

ENV = {"MONITOR_SERVICE_RESULT": "exit-code", "MONITOR_EXIT_CODE": "exited",
       "MONITOR_EXIT_STATUS": "2", "MONITOR_INVOCATION_ID": "abc123"}


class Wiadomosc(unittest.TestCase):
    def test_exit_code_names_job_code_and_tail(self):
        p = alarm.payload("modules-weekly", ENV, "linia 1\nTraceback: zle")
        self.assertIn("modules-weekly", p["title"])
        self.assertIn("kod 2", p["message"])
        self.assertIn("Traceback: zle", p["message"])
        self.assertTrue(p["url"].startswith("https://"))

    def test_timeout_says_timeout(self):
        env = dict(ENV, MONITOR_SERVICE_RESULT="timeout", MONITOR_EXIT_CODE="killed", MONITOR_EXIT_STATUS="TERM")
        self.assertIn("przekroczony czas", alarm.payload("langfuse", env, "")["message"])

    def test_long_tail_is_capped(self):
        p = alarm.payload("higiena", ENV, "x" * 5000)
        self.assertLessEqual(len(p["message"]), alarm.MAX_MSG)


class Wysylka(unittest.TestCase):
    def run_main(self, url, err=None, send_err=None):
        pp = unittest.mock.Mock()
        pp.webhook_url.return_value = (url, err)
        pp.send.return_value = send_err
        with unittest.mock.patch.object(alarm, "pr_pow", return_value=pp), \
                unittest.mock.patch.object(alarm, "tail", return_value="ostatnia linia"), \
                unittest.mock.patch.dict(os.environ, ENV):
            rc = alarm.main(["ct103-zadanie-alarm", "metryki"])
        return rc, pp

    def test_one_send_per_failure(self):
        rc, pp = self.run_main("http://192.168.51.25:8206/api/webhook/x")
        self.assertEqual(rc, 0)
        pp.send.assert_called_once()
        self.assertIn("metryki", pp.send.call_args[0][1]["title"])

    def test_missing_webhook_fails_without_send(self):
        rc, pp = self.run_main(None, "brak-webhooka")
        self.assertNotEqual(rc, 0)
        pp.send.assert_not_called()

    def test_refused_send_fails(self):
        rc, _ = self.run_main("http://h/api/webhook/x", send_err="webhook: URLError")
        self.assertNotEqual(rc, 0)

    def test_tail_reads_this_invocation_only(self):
        with unittest.mock.patch.object(alarm.subprocess, "run") as run:
            run.return_value.stdout = "a\nb\n"
            self.assertEqual(alarm.tail("abc123"), "a\nb")
        self.assertIn("_SYSTEMD_INVOCATION_ID=abc123", run.call_args[0][0])


if __name__ == "__main__":
    unittest.main()
