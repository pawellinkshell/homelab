#!/usr/bin/env python3
"""Tests for scripts/agent/pojemnosc (HOM-443). Run: python3 scripts/agent/test_pojemnosc.py"""
import importlib.machinery
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(HERE, "pojemnosc")
loader = importlib.machinery.SourceFileLoader("pojemnosc", SCRIPT)
pj = importlib.util.module_from_spec(importlib.util.spec_from_loader("pojemnosc", loader))
loader.exec_module(pj)

NOW = 1795165200.0          # 2026-11-20 10:00 +01:00
R1 = NOW + 2 * 3600         # reset of the current 5-hour window
R2 = R1 + 5 * 3600          # next window


def ev(t, okno, reset, pct=50):
    iso = None if reset is None else pj.dt.datetime.fromtimestamp(reset).astimezone().isoformat(
        timespec="minutes")
    return {"type": t, "ts": "x", "issue": None, "data": {"okno": okno, "pct": pct, "reset": iso}}


def types(out):
    return [(t, d["okno"]) for t, d in out]


class TransitionsTest(unittest.TestCase):
    def test_first_reading_opens_both(self):
        out = pj.transitions({}, {"5h": (10, R1), "tydzien": (16, R2)}, NOW)
        self.assertEqual(types(out), [(pj.OPENED, "5h"), (pj.OPENED, "tydzien")])

    def test_same_window_no_event(self):
        st = pj.state([ev(pj.OPENED, "5h", R1)])
        self.assertEqual(pj.transitions(st, {"5h": (60, R1 + 120)}, NOW), [])

    def test_full_once(self):
        st = pj.state([ev(pj.OPENED, "5h", R1)])
        out = pj.transitions(st, {"5h": (100, R1)}, NOW)
        self.assertEqual(types(out), [(pj.EXHAUSTED, "5h")])
        st = pj.state([ev(pj.OPENED, "5h", R1), ev(pj.EXHAUSTED, "5h", R1, 100)])
        self.assertEqual(pj.transitions(st, {"5h": (100, R1)}, NOW), [])

    def test_new_window_after_full_is_renewed(self):
        st = pj.state([ev(pj.EXHAUSTED, "5h", R1, 100)])
        out = pj.transitions(st, {"5h": (3, R2)}, R1 + 60)
        self.assertEqual(types(out), [(pj.RENEWED, "5h")])
        self.assertEqual(out[0][1]["pct"], 3)

    def test_new_window_full_at_once(self):
        st = pj.state([ev(pj.OPENED, "5h", R1)])
        out = pj.transitions(st, {"5h": (100, R2)}, R1 + 60)
        self.assertEqual(types(out), [(pj.OPENED, "5h"), (pj.EXHAUSTED, "5h")])

    def test_reset_passed_without_reading_renews(self):
        st = pj.state([ev(pj.EXHAUSTED, "5h", R1, 100)])
        self.assertEqual(pj.transitions(st, {}, NOW), [])
        out = pj.transitions(st, {}, R1 + 60)
        self.assertEqual(types(out), [(pj.RENEWED, "5h")])
        # then the next reading opens the new window once
        st = pj.state([ev(pj.EXHAUSTED, "5h", R1, 100), ev(pj.RENEWED, "5h", None)])
        self.assertEqual(types(pj.transitions(st, {"5h": (1, R2)}, R1 + 600)), [(pj.OPENED, "5h")])

    def test_exhausted(self):
        st = pj.state([ev(pj.EXHAUSTED, "5h", R1, 100), ev(pj.OPENED, "tydzien", R2)])
        self.assertEqual([o for o, _ in pj.exhausted(st, NOW)], ["5h"])
        self.assertEqual(pj.exhausted(st, R1 + 1), [])
        st = pj.state([ev(pj.EXHAUSTED, "5h", R1, 100), ev(pj.RENEWED, "5h", R2)])
        self.assertEqual(pj.exhausted(st, NOW), [])

    def test_state_ignores_other_events(self):
        st = pj.state([{"type": "TASK_READY", "issue": "HOM-1", "data": {"okno": "5h"}},
                       {"type": pj.OPENED, "data": {"okno": "inne"}}])
        self.assertEqual(st, {})


CEL = {"5h": 90, "tydzien": 98}
STAWKA = {"5h": 3.0, "tydzien": 0.3}


def tempo(rd, now=NOW, mx=4):
    return pj.tempo(rd, now, mx, CEL, STAWKA)


class TempoTest(unittest.TestCase):
    """HOM-383: slots from the spare capacity of both windows and the time to their reset."""

    def test_plenty_of_both_gives_the_maximum(self):
        d = tempo({"5h": (10, NOW + 3 * 3600), "tydzien": (20, NOW + 24 * 3600)})
        self.assertEqual((d["sloty"], d["tanie"]), (4, False))   # 5h: 80/9 = 8, week 78/7.2 = 10

    def test_tight_week_decides_and_is_cheap(self):
        d = tempo({"5h": (0, None), "tydzien": (34, NOW + 81.4 * 3600)})
        self.assertEqual((d["sloty"], d["okno"], d["tanie"]), (2, "tydzien", True))
        self.assertEqual(d["okna"]["5h"]["h"], 5.0)              # not started: a full 5 h

    def test_close_to_reset_with_spare_gives_more(self):
        far = tempo({"5h": (60, NOW + 4 * 3600)})["sloty"]       # 30 / 12 = 2
        near = tempo({"5h": (60, NOW + 1800)})["sloty"]          # 30 / 1.5 = 20 → 4
        self.assertEqual((far, near), (2, 4))

    def test_at_or_over_target_gives_none(self):
        self.assertEqual(tempo({"5h": (90, NOW + 3600)})["sloty"], 0)
        self.assertEqual(tempo({"5h": (95, NOW + 3600)})["sloty"], 0)
        self.assertEqual(tempo({"tydzien": (99, NOW + 3600)})["sloty"], 0)

    def test_past_reset_counts_min_hours(self):
        d = tempo({"5h": (89, NOW - 60)})                         # 1 / (3 * 0.25) = 1
        self.assertEqual(d["sloty"], 1)

    def test_no_reading_keeps_the_maximum(self):
        d = tempo({})
        self.assertEqual((d["sloty"], d["okno"], d["tanie"]), (4, None, False))
        self.assertEqual(tempo({"tydzien": (50, None)})["okno"], None)  # week needs a reset

    def test_maximum_is_configurable(self):
        d = tempo({"5h": (10, NOW + 3 * 3600)}, mx=6)
        self.assertEqual((d["sloty"], d["max"]), (6, 6))
        self.assertEqual(tempo({"5h": (10, NOW + 3 * 3600)}, mx=2)["sloty"], 2)

    def test_bad_env_value_keeps_default(self):
        os.environ["POJEMNOSC_TEST_X"] = "abc"
        try:
            self.assertEqual(pj.env_num("POJEMNOSC_TEST_X", "3.0"), 3.0)
        finally:
            del os.environ["POJEMNOSC_TEST_X"]

    def test_pace_readings_takes_bare_percent_of_5h(self):
        with tempfile.TemporaryDirectory() as d:
            usage = os.path.join(d, "usage.json")
            with open(usage, "w") as f:
                json.dump({"limit_5h": "0%", "limit_tydzien": "34% · odnowienie czw 26.11 15:00"}, f)
            now = time.time()
            rd = pj.pace_readings(now, usage)
            self.assertEqual(rd["5h"], (0, None))
            self.assertEqual(rd["tydzien"][0], 34)
            os.utime(usage, (now - 3600, now - 3600))
            self.assertEqual(pj.pace_readings(now, usage), {})


class CliTest(unittest.TestCase):
    def test_zapisz_from_usage_json(self):
        with tempfile.TemporaryDirectory() as d:
            usage = os.path.join(d, "usage.json")
            ledger = os.path.join(d, "zdarzenia.jsonl")
            with open(usage, "w") as f:
                json.dump({"limit_5h": "100% · odnowienie 23:59",
                           "limit_tydzien": "16% · odnowienie czw 26.11 14:59"}, f)
            env = dict(os.environ, POJEMNOSC_USAGE=usage, ZDARZENIA_PLIK=ledger)

            def run(*a):
                return subprocess.run([sys.executable, SCRIPT, *a], env=env, capture_output=True,
                                      text=True, timeout=30)
            self.assertEqual(run("zapisz").returncode, 0)
            with open(ledger) as f:
                got = [json.loads(line)["type"] for line in f]
            self.assertEqual(got, [pj.OPENED, pj.EXHAUSTED, pj.OPENED])
            self.assertEqual(run("zapisz").returncode, 0)  # idempotent
            with open(ledger) as f:
                self.assertEqual(len(f.readlines()), 3)
            out = run("stan", "--json")
            self.assertTrue(json.loads(out.stdout)["5h"]["wyczerpane"])
            # stale usage.json: no reading, no event
            os.utime(usage, (time.time() - 3600, time.time() - 3600))
            self.assertEqual(run("zapisz", "--dry-run").stdout, "")
            out = run("tempo", "--json", "--max", "3")
            self.assertEqual(out.returncode, 0, out.stderr)
            self.assertEqual(json.loads(out.stdout)["sloty"], 3)   # stale: the maximum


if __name__ == "__main__":
    unittest.main()
