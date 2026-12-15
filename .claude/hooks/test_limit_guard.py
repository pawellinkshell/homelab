#!/usr/bin/env python3
"""Tests for limit-guard.py (HOM-183). Run: python3 .claude/hooks/test_limit_guard.py"""
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
HOOK = os.path.join(HERE, "limit-guard.py")
spec = importlib.util.spec_from_file_location("limit_guard", HOOK)
lg = importlib.util.module_from_spec(spec)
spec.loader.exec_module(lg)

# 2026-11-12 22:00 CET; the limit resets at 23:59.
NOW = datetime(2026, 11, 12, 21, 0, tzinfo=timezone.utc).timestamp()
RESET = datetime(2026, 11, 12, 22, 59, tzinfo=timezone.utc).timestamp()


def readings(pcts, step_min=5, end=NOW, reset=RESET):
    n = len(pcts)
    return [{"ts": end - (n - 1 - i) * step_min * 60, "pct": p, "reset": reset} for i, p in enumerate(pcts)]


class ParseTest(unittest.TestCase):
    def test_time_today(self):
        pct, reset = lg.parse_usage("9% · odnowienie 23:59", NOW)
        self.assertEqual(pct, 9)
        self.assertEqual(reset, RESET)

    def test_time_after_midnight_is_tomorrow(self):
        pct, reset = lg.parse_usage("40% · odnowienie 01:10", NOW)
        self.assertEqual(datetime.fromtimestamp(reset, lg.TZ).strftime("%d %H:%M"), "13 01:10")

    def test_day_and_date(self):
        pct, reset = lg.parse_usage("15% · odnowienie czw 19.11 14:59", NOW)
        self.assertEqual(datetime.fromtimestamp(reset, lg.TZ).strftime("%Y-%m-%d %H:%M"), "2026-11-19 14:59")

    def test_no_data(self):
        self.assertIsNone(lg.parse_usage("brak danych", NOW))
        self.assertIsNone(lg.parse_usage("", NOW))


class ForecastTest(unittest.TestCase):
    def test_incident_2026_11_12(self):
        # Shape of the HOM-178 incident: on Pro the 5-hour limit was gone in about 30 min.
        # The 5-minute readings were not kept then; these follow that pace (~3.3 %/min).
        fc = lg.forecast(readings([10, 27, 43, 60]), NOW)
        self.assertAlmostEqual(fc["rate"], 3.33, places=1)
        self.assertTrue(10 <= fc["to_full"] <= 14, fc)
        self.assertAlmostEqual(fc["to_reset"], 119, delta=1)

    def test_quiet_window(self):
        # 2026-11-13 night: 9% for an hour.
        fc = lg.forecast(readings([9] * 7), NOW)
        self.assertEqual(fc["rate"], 0)
        self.assertIsNone(fc["to_full"])

    def test_integer_steps_are_smoothed(self):
        fc = lg.forecast(readings([30, 30, 31, 31, 32, 32, 33]), NOW)  # ~0.1 %/min
        self.assertTrue(0.08 <= fc["rate"] <= 0.12, fc)

    def test_too_few_or_stale_readings(self):
        self.assertIsNone(lg.forecast(readings([10, 20]), NOW))
        self.assertIsNone(lg.forecast(readings([10, 20, 30], step_min=2), NOW))  # spans 4 min
        self.assertIsNone(lg.forecast(readings([10, 20, 30], end=NOW - 3600), NOW))
        self.assertIsNone(lg.forecast([], NOW))

    def test_previous_window_ignored(self):
        old = readings([90, 95, 99], end=NOW - 1200, reset=RESET - 5 * 3600)
        new = readings([1, 2, 3, 4], reset=RESET)
        fc = lg.forecast(old + new, NOW)
        self.assertAlmostEqual(fc["rate"], 0.2, places=2)


class SampleTest(unittest.TestCase):
    def test_age_and_time_from_ts(self):
        """HOM-1647 A1: a fresh write that kept old lines is aged by its `ts`, not the mtime."""
        with tempfile.TemporaryDirectory() as d:
            usage, hist = os.path.join(d, "usage.json"), os.path.join(d, "h.jsonl")
            now = time.time()
            with open(usage, "w") as f:
                json.dump({"limit_5h": "40% · odnowienie 23:59", "ts": int(now - 20 * 60)}, f)
            self.assertEqual(lg.sample(now, hist, usage=usage), [])
            with open(usage, "w") as f:
                json.dump({"limit_5h": "40% · odnowienie 23:59", "ts": int(now - 60)}, f)
            got = lg.sample(now, hist, usage=usage)
            self.assertEqual([(r["ts"], r["pct"]) for r in got], [(int(now - 60), 40)])
            self.assertEqual(len(lg.sample(now, hist, usage=usage)), 1)  # same reading, no duplicate
            with open(usage, "w") as f:
                json.dump({"limit_5h": "41% · odnowienie 23:59"}, f)  # no ts: the mtime
            self.assertEqual(lg.sample(now, hist, usage=usage)[-1]["pct"], 41)


class DecideTest(unittest.TestCase):
    def fc(self, to_full, to_reset=200, pct=50):
        return {"pct": pct, "rate": 1.0, "to_full": to_full, "to_reset": to_reset}

    def test_small_context_or_no_data(self):
        self.assertIsNone(lg.decide(50_000, self.fc(5), 60, 10)[0])
        self.assertIsNone(lg.decide(300_000, None, 60, 10)[0])

    def test_enough_limit(self):
        self.assertEqual(lg.decide(300_000, self.fc(100), 60, 10)[0], "continue")
        self.assertEqual(lg.decide(300_000, self.fc(None), 60, 10)[0], "continue")

    def test_cache_outlives_the_wait(self):
        self.assertEqual(lg.decide(300_000, self.fc(10, to_reset=55), 60, 10)[0], "continue")

    def test_short_compact_before_pr_handoff_after(self):
        self.assertEqual(lg.decide(300_000, self.fc(20), 60, 30)[0], "compact")
        self.assertEqual(lg.decide(300_000, self.fc(20), 60, 65)[0], "handoff")

    def test_borderline(self):
        self.assertEqual(lg.decide(300_000, self.fc(60), 60, 30)[0], "borderline")


class NeedTest(unittest.TestCase):
    def test_no_progress_file(self):
        self.assertEqual(lg.need_minutes(None, NOW), (lg.UNIT_MIN, None))

    def test_own_pace(self):
        need, pct = lg.need_minutes({"stage": "pr", "started": NOW - 55 * 60}, NOW)
        self.assertEqual(pct, 55)
        self.assertAlmostEqual(need, 45, delta=0.5)  # 55 min for 55% → 45 min for the rest

    def test_criteria_inside_implement(self):
        self.assertEqual(lg.progress_pct({"stage": "implement", "criteria": [2, 4]}), 30)
        self.assertEqual(lg.need_minutes({"stage": "done", "started": NOW - 60}, NOW)[0], 0)

    def test_pace_needs_ten_minutes(self):
        # First progress call already at "ci": the pace is unknown, use the unit estimate.
        need, _ = lg.need_minutes({"stage": "ci", "started": NOW - 60}, NOW)
        self.assertAlmostEqual(need, lg.UNIT_MIN * 0.35)


H = 3600
WRESET = NOW + 47 * H  # the weekly limit resets in 47 h: the week started 121 h ago


def week(pcts, step_h=1.0, end=NOW, reset=WRESET):
    n = len(pcts)
    return [{"ts": end - (n - 1 - i) * step_h * H, "pct": p, "reset": reset} for i, p in enumerate(pcts)]


class WeekForecastTest(unittest.TestCase):
    def test_incident_2026_11_17(self):
        # 87% after 121 h of the week, one reading: average 0.72 %/h → about 121% at the reset.
        fw = lg.week_forecast(week([87]), NOW)
        self.assertEqual((fw["source"], fw["state"]), ("average", "over"))
        self.assertAlmostEqual(fw["rate"], 0.719, places=2)
        self.assertEqual(fw["projected"], 121)
        self.assertAlmostEqual(fw["to_full"], 18.1, delta=0.2)

    def test_average_under_the_limit(self):
        fw = lg.week_forecast(week([50]), NOW)  # 0.41 %/h × 47 h → 69%
        self.assertEqual((fw["state"], fw["projected"]), ("ok", 69))

    def test_threshold(self):
        # 0.5 %/h trend over 10 h, 47 h left: 76.5 + 23.5 = 100 → over; a bit flatter → ok.
        over = lg.week_forecast(week([71.5 + 0.5 * i for i in range(11)]), NOW)
        self.assertEqual((over["source"], over["projected"], over["state"]), ("trend", 100, "over"))
        ok = lg.week_forecast(week([71.5 + 0.45 * i for i in range(11)]), NOW)
        self.assertEqual(ok["state"], "ok")

    def test_quiet_trend_beats_a_busy_start(self):
        # High average (87% in 121 h) but no growth in the last 10 h: trend says ok.
        fw = lg.week_forecast(week([87] * 11), NOW)
        self.assertEqual((fw["source"], fw["rate"], fw["state"], fw["to_full"]), ("trend", 0.0, "ok", None))

    def test_short_span_falls_back_to_average(self):
        fw = lg.week_forecast(week([86, 86, 87], step_h=1), NOW)  # 2 h < 6 h
        self.assertEqual(fw["source"], "average")

    def test_previous_week_ignored(self):
        old = week([95, 97, 99], step_h=3, end=NOW - 10 * H, reset=NOW - 9 * H)
        fw = lg.week_forecast(old + week([2], reset=NOW + 159 * H), NOW)
        self.assertEqual((fw["source"], fw["state"]), ("average", "ok"))

    def test_first_day_never_over(self):
        # 8% in the first 6 h → ~215% projected, but the week is too young to cut sessions.
        fw = lg.week_forecast(week([8], reset=NOW + 162 * H), NOW)
        self.assertEqual((fw["source"], fw["state"]), ("average", "ok"))
        self.assertGreater(fw["projected"], 200)
        fw = lg.week_forecast(week([8 + 0.8 * i for i in range(11)], reset=NOW + 138 * H), NOW)
        self.assertEqual(fw["state"], "over")  # 30 h in, the trend still says > 100%

    def test_full_or_no_data(self):
        self.assertEqual(lg.week_forecast(week([100]), NOW)["state"], "over")
        self.assertIsNone(lg.week_forecast([], NOW))
        self.assertIsNone(lg.week_forecast(week([50], end=NOW - 3 * H), NOW))  # stale
        self.assertIsNone(lg.week_forecast(week([50], reset=NOW - 60), NOW))  # reset passed

    def test_parse_weekly_value(self):
        pct, reset = lg.parse_usage("87% · odnowienie czw 19.11 14:59", NOW)
        self.assertEqual((pct, datetime.fromtimestamp(reset, lg.TZ).strftime("%d.%m %H:%M")),
                         (87, "19.11 14:59"))


class HookTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)  # HOM-850
        self.env = {k: v for k, v in os.environ.items() if not k.startswith("CEZ_")}
        self.env.update(HOME=self.tmp, LIMIT_GUARD_USAGE=os.path.join(self.tmp, "usage.json"),
                        HANDOFF_LOG=os.path.join(self.tmp, "handoff.jsonl"),
                        JEV_KEY_FILE=os.path.join(self.tmp, "no-key"), CLAUDE_CODE_SESSION_ID="sess-1234")
        self.state = os.path.join(self.tmp, ".cache/claude-limit-guard")
        self.transcript = os.path.join(self.tmp, "t.jsonl")

    def setup_usage(self, pcts, ctx=300_000, reset_in_min=200, week=None):
        now = time.time()
        reset = now + reset_in_min * 60
        os.makedirs(self.state, exist_ok=True)
        with open(os.path.join(self.state, "usage-history.jsonl"), "w") as f:
            for r in readings(pcts[:-1], end=now - 300, reset=reset):
                f.write(json.dumps(r) + "\n")
        hhmm = datetime.fromtimestamp(reset, lg.TZ).strftime("%H:%M")
        day = datetime.fromtimestamp(reset, lg.TZ).strftime("pt %d.%m ")
        with open(self.env["LIMIT_GUARD_USAGE"], "w") as f:
            data = {"limit_5h": "%d%% · odnowienie %s%s" % (pcts[-1], day, hhmm)}
            if week is not None:  # (pct, hours to the weekly reset)
                wr = datetime.fromtimestamp(now + week[1] * 3600, lg.TZ).strftime("czw %d.%m %H:%M")
                data["limit_tydzien"] = "%d%% · odnowienie %s" % (week[0], wr)
            json.dump(data, f)
        ts = datetime.fromtimestamp(now - 30, timezone.utc).isoformat().replace("+00:00", "Z")
        with open(self.transcript, "w") as f:
            f.write(json.dumps({"type": "assistant", "timestamp": ts, "message": {"usage": {
                "input_tokens": 2, "cache_creation_input_tokens": 1000,
                "cache_read_input_tokens": ctx - 1002}}}) + "\n")

    def run_hook(self, sid="sess-1234", event="PostToolUse", env=None):
        payload = {"transcript_path": self.transcript, "session_id": sid, "hook_event_name": event}
        r = subprocess.run([sys.executable, HOOK], input=json.dumps(payload), capture_output=True,
                           text=True, env=env or self.env)
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout) if r.stdout.strip() else None

    def progress(self, *args):
        r = subprocess.run([sys.executable, HOOK, "progress", *args], capture_output=True, text=True,
                           env=self.env)
        return r

    def unthrottle(self, sid="sess-1234"):
        p = os.path.join(self.state, "state", sid + ".json")
        with open(p) as f:
            st = json.load(f)
        st["checked"] = 0
        with open(p, "w") as f:
            json.dump(st, f)

    def decisions(self):
        with open(os.path.join(self.tmp, ".local/state/claude-limit-guard/decisions.jsonl")) as f:
            return [json.loads(line) for line in f]

    def test_owner_session_warned_once(self):
        self.setup_usage([10, 27, 43, 60])
        out = self.run_hook()
        self.assertIn("/compact", out["hookSpecificOutput"]["additionalContext"])
        self.assertEqual(out["hookSpecificOutput"]["hookEventName"], "PostToolUse")
        self.assertIn("Strażnik limitu", out["systemMessage"])
        self.assertIsNone(self.run_hook())  # throttled
        self.unthrottle()
        self.assertIsNone(self.run_hook())  # same decision: no repeat
        log = self.decisions()
        self.assertEqual(len(log), 1)
        self.assertEqual((log[0]["decision"], log[0]["source"]), ("compact", "rule"))

    def test_after_pr_handoff(self):
        self.setup_usage([10, 27, 43, 60])
        self.assertEqual(self.progress("ci", "--issue", "HOM-183").returncode, 0)
        p = os.path.join(self.state, "progress", "sess-1234.json")
        with open(p) as f:
            rec = json.load(f)
        rec["started"] -= 90 * 60  # 65% in 90 min → about 48 min left, ~12 min of limit
        with open(p, "w") as f:
            json.dump(rec, f)
        out = self.run_hook()
        self.assertIn("scripts/agent/handoff", out["hookSpecificOutput"]["additionalContext"])

    def test_background_session_hands_off_without_warning(self):
        self.setup_usage([10, 27, 43, 60])
        with open(self.env["HANDOFF_LOG"], "w") as f:
            f.write(json.dumps({"result": "started", "id": "bg123456"}) + "\n")
        out = self.run_hook(sid="bg123456-aaaa")
        self.assertIn("scripts/agent/handoff", out["hookSpecificOutput"]["additionalContext"])
        self.assertNotIn("systemMessage", out)

    def test_enough_limit_or_small_context(self):
        self.setup_usage([30, 30, 31, 31])
        self.assertIsNone(self.run_hook())
        self.assertEqual(self.decisions()[0]["decision"], "continue")
        self.setup_usage([10, 27, 43, 60], ctx=50_000)
        self.assertIsNone(self.run_hook(sid="other"))

    def test_borderline_without_jev_defaults_to_compact(self):
        # ~1 %/min with 50% left → ~50 min to 100%; no progress → task needs 60 min: borderline.
        self.setup_usage([35, 40, 45, 50])
        out = self.run_hook(event="UserPromptSubmit")
        self.assertEqual(out["hookSpecificOutput"]["hookEventName"], "UserPromptSubmit")
        self.assertEqual(self.decisions()[0]["source"], "default: Jev unavailable")

    def test_week_over_warns_owner_once_small_context_too(self):
        self.setup_usage([30, 30, 31, 31], ctx=50_000, week=(87, 47))
        out = self.run_hook()
        self.assertIn("weekly limit will reach 100%", out["hookSpecificOutput"]["additionalContext"])
        self.assertIn("limit tygodniowy", out["systemMessage"])
        self.unthrottle()
        self.assertIsNone(self.run_hook())  # same state: no repeat
        self.assertIsNotNone(self.run_hook(sid="other"))  # each session hears it once
        week_log = [d for d in self.decisions() if d.get("kind") == "week"]
        self.assertEqual(len(week_log), 1)  # the shared state changed once
        self.assertEqual((week_log[0]["decision"], week_log[0]["projected"]), ("week-over", 121))
        with open(os.path.join(self.state, "week.json")) as f:
            self.assertEqual(json.load(f)["state"], "over")

    def test_week_with_five_hour_decision_background(self):
        self.setup_usage([10, 27, 43, 60], week=(87, 47))
        with open(self.env["HANDOFF_LOG"], "w") as f:
            f.write(json.dumps({"result": "started", "id": "bg123456"}) + "\n")
        out = self.run_hook(sid="bg123456-aaaa")
        ctx = out["hookSpecificOutput"]["additionalContext"]
        self.assertIn("scripts/agent/handoff for the rest", ctx)
        self.assertIn("HOM-340", ctx)
        self.assertNotIn("systemMessage", out)

    def test_week_ok_is_silent(self):
        self.setup_usage([30, 30, 31, 31], ctx=50_000, week=(40, 47))
        self.assertIsNone(self.run_hook())

    def test_engine_and_broken_input(self):
        self.setup_usage([10, 27, 43, 60])
        self.assertIsNone(self.run_hook(env=dict(self.env, CEZ_REMOTE="1")))
        r = subprocess.run([sys.executable, HOOK], input="not json", capture_output=True, text=True,
                           env=self.env)
        self.assertEqual((r.returncode, r.stdout), (0, ""))

    def test_progress_cli(self):
        r = self.progress("implement", "--criteria", "2/4", "--issue", "HOM-183")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("30%", r.stdout)
        with open(os.path.join(self.state, "progress", "sess-1234.json")) as f:
            rec = json.load(f)
        self.assertEqual((rec["stage"], rec["criteria"], rec["issue"]), ("implement", [2, 4], "HOM-183"))
        started = rec["started"]
        self.progress("tests")
        with open(os.path.join(self.state, "progress", "sess-1234.json")) as f:
            self.assertEqual(json.load(f)["started"], started)
        self.assertEqual(self.progress("bogus").returncode, 2)
        self.assertEqual(self.progress("implement", "--criteria", "x").returncode, 2)

    def test_progress_writes_stage_event(self):
        # HOM-396: a stage with an issue is a replay point in the ledger
        ledger = os.path.join(self.tmp, "zdarzenia.jsonl")
        self.env["ZDARZENIA_PLIK"] = ledger
        self.assertEqual(self.progress("plan", "--issue", "HOM-396").returncode, 0)
        with open(ledger) as f:
            ev = [json.loads(l) for l in f]
        self.assertEqual([(e["type"], e["issue"], e["session"], e["data"]["stage"]) for e in ev],
                         [("execution.stage.reached", "HOM-396", "sess-1234", "plan")])
        self.assertEqual(ev[0]["source"], "limit-guard")


if __name__ == "__main__":
    unittest.main()
