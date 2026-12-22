#!/usr/bin/env python3
"""Tests for claude-usage (HOM-94). Run: python3 .ai/platform/engine/tokens/kod/test_claude_usage.py"""
import datetime as dt
import importlib.machinery
import importlib.util
import json
import os
import tempfile
import unittest
import urllib.error
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
loader = importlib.machinery.SourceFileLoader("claude_usage", os.path.join(HERE, "claude-usage"))
spec = importlib.util.spec_from_loader("claude_usage", loader)
cu = importlib.util.module_from_spec(spec)
loader.exec_module(cu)

NOW = dt.datetime(2026, 11, 8, 22, 0, tzinfo=cu.TZ)
SECRET = "sk-ant-oat01-SECRET-TOKEN-VALUE"
USAGE = {
    "five_hour": {"utilization": 6.0, "resets_at": "2026-11-08T21:39:59+00:00"},
    "seven_day": {"utilization": 71.6, "resets_at": "2026-11-12T13:59:59+00:00"},
    "extra_usage": {"is_enabled": True, "monthly_limit": 1569, "used_credits": 1474.0,
                    "currency": "USD", "decimal_places": 2},
}


def line(ts, msg_id, req, inp=0, cw=0, cr=0, out=0):
    return json.dumps({"timestamp": ts, "requestId": req, "message": {"id": msg_id, "usage": {
        "input_tokens": inp, "cache_creation_input_tokens": cw,
        "cache_read_input_tokens": cr, "output_tokens": out}}}) + "\n"


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        d = self.tmp.name
        self.creds = os.path.join(d, "creds.json")
        with open(self.creds, "w") as f:
            json.dump({"claudeAiOauth": {"accessToken": SECRET, "refreshToken": SECRET + "R"}}, f)
        self.projects = os.path.join(d, "projects", "p")
        os.makedirs(self.projects)
        with open(os.path.join(self.projects, "s.jsonl"), "w") as f:
            f.write(line("2026-11-08T20:00:00Z", "m1", "r1", inp=10, cw=1000, cr=50000, out=200))
            f.write(line("2026-11-08T20:00:00Z", "m1", "r1", inp=10, cw=1000, cr=50000, out=200))
            f.write(line("2026-11-05T10:00:00Z", "m2", "r2", inp=5, cw=2000, out=995))
            f.write(line("2026-10-20T10:00:00Z", "m3", "r3", inp=999999))
            f.write('{"type": "user", "message": {"content": "usage"}}\n')
            f.write("not json with \"usage\"\n")
        self.rejestr = os.path.join(d, "rejestr.py")
        self.orca([{"createdAt": "2026-11-08T19:00:00Z", "tokensUsed": {"input": 50000}, "costUsd": 0.32},
                   {"createdAt": "2026-11-03T19:00:00Z", "tokensUsed": {"input": 1500000}, "costUsd": 2.0},
                   {"createdAt": "2026-10-01T19:00:00Z", "tokensUsed": {"input": 9}, "costUsd": 9.0}])
        self.out = os.path.join(d, "usage.json")
        self.managed = os.path.join(d, "managed-settings.json")
        with open(self.managed, "w") as f:
            json.dump({"permissions": {"ask": ["Bash(ssh *-ask*)", "Bash(scp *pve*)", "Bash(ssh pve -*)",
                                               "Bash(rsync:*)", "Read(/etc/**)"]}}, f)
        self.env = mock.patch.multiple(cu, CREDENTIALS=self.creds, PROJECTS=os.path.dirname(self.projects),
                                       OUT=self.out, MANAGED=self.managed,
                                       REJESTR=self.rejestr)
        self.env.start()
        self.lines = mock.patch.object(cu, "service_lines", return_value=[])
        self.lines.start()

    def orca(self, runs):
        """A fake `rejestr.py`; runs None = the registry does not answer."""
        with open(self.rejestr, "w") as f:
            f.write("raise SystemExit(2)\n" if runs is None else "print(%r)\n" % json.dumps(runs))

    def tearDown(self):
        self.lines.stop()
        self.env.stop()
        self.tmp.cleanup()


class SummaryTest(Base):
    def test_session_tokens_count_advisor_iterations(self):
        # HOM-1095 A1: the top level sums only "message" iterations; advisor tokens come on top.
        u = {"input_tokens": 20, "cache_creation_input_tokens": 100, "cache_read_input_tokens": 9000,
             "output_tokens": 30, "iterations": [
                 {"type": "message", "input_tokens": 10, "cache_creation_input_tokens": 100, "output_tokens": 10},
                 {"type": "advisor_message", "model": "claude-opus-5-5", "input_tokens": 7000,
                  "cache_creation_input_tokens": 0, "cache_read_input_tokens": 500, "output_tokens": 300},
                 {"type": "message", "input_tokens": 10, "output_tokens": 20}]}
        with open(os.path.join(self.projects, "a.jsonl"), "w") as f:
            f.write(json.dumps({"timestamp": "2026-11-08T21:00:00Z", "requestId": "r9",
                                "message": {"id": "m9", "usage": u}}) + "\n")
        self.assertEqual(cu.session_tokens(NOW), (1210 + 150 + 7300, 4210 + 150 + 7300))

    def test_full_summary(self):
        with mock.patch.object(cu, "fetch_usage", return_value=USAGE):
            s = cu.summary(NOW)
        self.assertEqual(s["limit_5h"], "6% · odnowienie 22:39")
        self.assertEqual(s["limit_tydzien"], "72% · odnowienie czw 12.11 14:59")
        self.assertEqual(s["kredyty"], "14,74 / 15,69 USD (94%)")
        # m1 counted once, cache reads left out, m3 older than 7 days.
        self.assertEqual(s["tokeny_ct103"], "dziś 1 tys. · 7 dni 4 tys.")
        self.assertEqual(s["orca_ct104"], "dziś 50 tys., 0,32 USD · 7 dni 1,6 mln, 2,32 USD")
        self.assertEqual(s["aktualizacja"], "22:00")

    def test_http_error_gives_no_data_without_token(self):
        err = urllib.error.HTTPError(cu.USAGE_URL, 401, "Unauthorized", {}, None)
        with mock.patch.object(cu, "fetch_usage", side_effect=err), \
                mock.patch("sys.stderr") as stderr:
            s = cu.summary(NOW)
        self.assertEqual(s["limit_5h"], cu.NO_DATA)
        self.assertEqual(s["kredyty"], cu.NO_DATA)
        self.assertNotEqual(s["tokeny_ct103"], cu.NO_DATA)
        written = "".join(str(c) for c in stderr.write.call_args_list)
        self.assertNotIn(SECRET, written)

    def test_changed_shape_gives_no_data(self):
        with mock.patch.object(cu, "fetch_usage", return_value={"something": "else"}), \
                mock.patch("sys.stderr"):
            s = cu.summary(NOW)
        self.assertEqual(s["limit_tydzien"], cu.NO_DATA)

    def test_null_window_only_blanks_its_line(self):
        partial = dict(USAGE, five_hour=None)
        with mock.patch.object(cu, "fetch_usage", return_value=partial), mock.patch("sys.stderr"):
            s = cu.summary(NOW)
        self.assertEqual(s["limit_5h"], cu.NO_DATA)
        self.assertEqual(s["limit_tydzien"], "72% · odnowienie czw 12.11 14:59")
        self.assertEqual(s["kredyty"], "14,74 / 15,69 USD (94%)")

    def test_services_summed_today_and_week(self):
        def e(ts, n, c, svc="pytania"):
            return json.dumps({"ts": ts, "service": svc, "model": "haiku", "tokens": n, "total_cost_usd": c})
        lines = [e("2026-11-08T20:00:00+00:00", 1000, 0.01), e("2026-11-08T21:00:00Z", 2000, 0.02, "paperless-ocr"),
                 e("2026-11-04T10:00:00+00:00", 3000, 0.5), e("2026-10-01T10:00:00+00:00", 9, 9.0),
                 "garbage", json.dumps({"ts": "x"})]
        with mock.patch.object(cu, "service_lines", return_value=lines), \
                mock.patch.object(cu, "fetch_usage", return_value=USAGE):
            s = cu.summary(NOW)
        self.assertEqual(s["uslugi_ct101"], "dziś 3 tys., 0,03 USD · 7 dni 6 tys., 0,53 USD")

    def test_missing_cost_is_counted_not_zero(self):
        # HOM-2009 A4: null or absent cost keeps the known sum and says how many entries have none.
        def e(**cost):
            return json.dumps(dict({"ts": "2026-11-08T20:00:00+00:00", "service": "x", "tokens": 1000}, **cost))
        run = {"createdAt": "2026-11-08T18:00:00Z", "steps": [], "tokensUsed": {"input": 1000, "output": 0}}
        for lines, runs, services, orca in (
                ([e(total_cost_usd=0.5), e(total_cost_usd=None), e()],
                 [dict(run, costUsd=0.5), dict(run, costUsd=None), dict(run, costUsd=0.25, stepsWithoutCost=1)],
                 "3 tys., 0,50 USD (2 bez kosztu)", "3 tys., 0,75 USD (2 bez kosztu)"),
                ([e(total_cost_usd=None)], [dict(run, costUsd=None)],
                 "1 tys., koszt nieznany (1 bez kosztu)", "1 tys., koszt nieznany (1 bez kosztu)")):
            self.orca(runs)
            with mock.patch.object(cu, "service_lines", return_value=lines), \
                    mock.patch.object(cu, "fetch_usage", return_value=USAGE):
                s = cu.summary(NOW)
            self.assertEqual(s["uslugi_ct101"], "dziś %s · 7 dni %s" % (services, services))
            self.assertEqual(s["orca_ct104"], "dziś %s · 7 dni %s" % (orca, orca))

    def test_services_failure_only_affects_its_line(self):
        with mock.patch.object(cu, "service_lines", side_effect=RuntimeError("ssh exit 255")), \
                mock.patch.object(cu, "fetch_usage", return_value=USAGE), mock.patch("sys.stderr"):
            s = cu.summary(NOW)
        self.assertEqual(s["uslugi_ct101"], cu.NO_DATA)
        self.assertEqual(s["limit_5h"], "6% · odnowienie 22:39")

    def test_orca_runs_add_to_the_ct104_line(self):
        split = {"outputs": {"runner": "claude", "tokens": {"input": 910000, "output": 40000,
                                                           "cacheRead": 800000, "cacheWrite": 100000}}}
        self.orca([
            # new run: cache reads left out (150 000 tokens)
            {"createdAt": "2026-11-08T18:00:00Z", "costUsd": 0.5, "steps": [split],
             "tokensUsed": {"input": 910000, "output": 40000}},
            # run without the split: its totals
            {"createdAt": "2026-11-04T18:00:00Z", "costUsd": 0.1, "steps": [],
             "tokensUsed": {"input": 200000, "output": 60000}},
            {"createdAt": "2026-10-01T18:00:00Z", "costUsd": 9.0, "tokensUsed": {"input": 9, "output": 9}},
        ])
        with mock.patch.object(cu, "fetch_usage", return_value=USAGE):
            s = cu.summary(NOW)
        self.assertEqual(s["orca_ct104"], "dziś 150 tys., 0,50 USD · 7 dni 410 tys., 0,60 USD")

    def test_registry_down_only_affects_its_line(self):
        self.orca(None)
        with mock.patch.object(cu, "fetch_usage", return_value=USAGE), mock.patch("sys.stderr"):
            s = cu.summary(NOW)
        self.assertEqual(s["orca_ct104"], cu.NO_DATA)
        self.assertEqual(s["limit_5h"], "6% · odnowienie 22:39")

    def test_credits_disabled(self):
        self.assertEqual(cu.credits_line({"is_enabled": False}), "wyłączone")
        self.assertEqual(cu.credits_line(None), "wyłączone")


def bash(ts, tool_id, cmd):
    return json.dumps({"timestamp": ts, "message": {"content": [
        {"type": "tool_use", "id": tool_id, "name": "Bash", "input": {"command": cmd}}]}}) + "\n"


class KeptReadingTest(Base):
    """HOM-1000: a failed ask keeps the last good limit reading for 15 min, with its own time."""

    def previous(self, age, **limits):
        data = {"limit_5h": "43% · odnowienie 23:10", "limit_tydzien": "44% · odnowienie czw 10.12 15:00",
                "kredyty": "wyłączone", "ts": int(NOW.timestamp()) - age}
        data.update(limits)
        with open(self.out, "w") as f:
            json.dump(data, f, ensure_ascii=False)
        return data

    def ask_fails(self, code=429):
        err = urllib.error.HTTPError(cu.USAGE_URL, code, "Too Many Requests", {}, None)
        with mock.patch.object(cu, "fetch_usage", side_effect=err), mock.patch("sys.stderr"):
            return cu.summary(NOW)

    def test_a1_a_429_keeps_a_fresh_reading_with_its_time(self):
        """A1: given a good reading 5 min ago, when the ask gets 429, then usage.json still holds
        the limits, and `ts` is the time of that reading, not of this run."""
        before = self.previous(300)
        s = self.ask_fails()
        for key in ("limit_5h", "limit_tydzien", "kredyty", "ts"):
            self.assertEqual(s[key], before[key], key)

    def test_a1_a_good_ask_writes_its_own_time(self):
        self.previous(300)
        with mock.patch.object(cu, "fetch_usage", return_value=USAGE):
            s = cu.summary(NOW)
        self.assertEqual((s["limit_5h"], s["ts"]), ("6% · odnowienie 22:39", int(NOW.timestamp())))

    def test_a1_a_reading_older_than_15_min_is_not_kept(self):
        before = self.previous(cu.KEEP_S + 1)
        s = self.ask_fails()
        self.assertEqual((s["limit_5h"], s["limit_tydzien"], s["kredyty"]), (cu.NO_DATA,) * 3)
        self.assertEqual(s["ts"], before["ts"])  # the age keeps growing for the Gatus probe

    def test_a2_no_reading_ever_gives_ts_zero(self):
        """A2: /wiek/usage.json counts the age from `ts`; with no good reading known it is 0, so
        the probe alarms instead of falling back to the file's fresh mtime."""
        for prev in (None, "{broken", {"limit_5h": cu.NO_DATA}, {"ts": "x"}, {"ts": True}):
            if prev is None:
                if os.path.exists(self.out):
                    os.remove(self.out)
            else:
                with open(self.out, "w") as f:
                    f.write(prev if isinstance(prev, str) else json.dumps(prev))
            s = self.ask_fails()
            self.assertEqual((s["limit_5h"], s["ts"]), (cu.NO_DATA, 0), prev)

    def test_a2_the_age_probe_reads_ts(self):
        """A2: claude-usage-http /wiek/ gives the age of the limit reading, over an hour = alarm."""
        loader = importlib.machinery.SourceFileLoader("cu_http", os.path.join(HERE, "claude-usage-http"))
        spec = importlib.util.spec_from_loader("cu_http", loader)
        http = importlib.util.module_from_spec(spec)
        loader.exec_module(http)
        self.previous(3601)
        with mock.patch.object(cu, "fetch_usage", side_effect=OSError("down")), mock.patch("sys.stderr"):
            self.assertEqual(cu.main(), 0)
        status, body = http.wiek(os.path.dirname(self.out), os.path.basename(self.out),
                                 now=NOW.timestamp())
        self.assertEqual((status, body["zrodlo"]), (200, "ts"))
        self.assertGreaterEqual(body["wiek_s"], 3600)


class AskPromptsTest(Base):
    def write(self, *lines):
        with open(os.path.join(self.projects, "a.jsonl"), "w") as f:
            f.writelines(lines)

    def test_counts_ask_rule_matches(self):
        self.write(
            bash("2026-11-08T20:00:00Z", "t1", "ssh pve-ask 'pct list' # HOM-1"),
            bash("2026-11-08T20:00:00Z", "t1", "ssh pve-ask 'pct list' # HOM-1"),   # same call again
            bash("2026-11-08T20:01:00Z", "t2", "cd /x && scp a pve:/tmp/"),          # second part asks
            bash("2026-11-08T20:02:00Z", "t3", "ssh pve-op status 101"),             # lane 1, no prompt
            bash("2026-11-08T20:03:00Z", "t4", "ssh pve -o X=1 true"),
            bash("2026-11-06T10:00:00Z", "t5", "rsync -a x y"),                      # ":*" prefix rule
            bash("2026-10-20T10:00:00Z", "t6", "ssh pve-ask uptime"),                # older than 7 days
            bash("2026-11-08T20:04:00Z", "t7", "echo ssh pve-ask"),                  # not a prompt
            '{"type": "user", "message": {"content": "tool_use Bash"}}\n',
        )
        self.assertEqual(cu.ask_prompts(NOW), (3, 4))

    def test_summary_line_and_missing_settings(self):
        self.write(bash("2026-11-08T20:00:00Z", "t1", "ssh asus-ask uptime"))
        with mock.patch.object(cu, "fetch_usage", return_value=USAGE):
            self.assertEqual(cu.summary(NOW)["klikniecia"], "dziś 1 · 7 dni 1")
        os.remove(self.managed)
        with mock.patch.object(cu, "fetch_usage", return_value=USAGE):
            self.assertEqual(cu.summary(NOW)["klikniecia"], cu.NO_DATA)


class OutputTest(Base):
    def test_main_writes_file_without_secrets(self):
        with mock.patch.object(cu, "fetch_usage", return_value=USAGE):
            self.assertEqual(cu.main(), 0)
        with open(self.out) as f:
            text = f.read()
        self.assertNotIn(SECRET, text)
        data = json.loads(text)
        # strings for the Homepage tile; `ts` (HOM-1000) is the one number, the reading's time
        self.assertTrue(all(isinstance(v, str) for k, v in data.items() if k != "ts"))
        self.assertIsInstance(data["ts"], int)
        self.assertEqual(oct(os.stat(self.out).st_mode & 0o777), "0o644")
        self.assertFalse(os.path.exists(self.out + ".tmp"))

    def test_request_sends_token_only_to_anthropic(self):
        seen = {}

        class Resp:
            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def read(self):
                return json.dumps(USAGE).encode()

        def fake_urlopen(req, timeout):
            seen["url"], seen["auth"] = req.full_url, req.get_header("Authorization")
            return Resp()

        with mock.patch.object(cu.urllib.request, "urlopen", fake_urlopen):
            self.assertEqual(cu.fetch_usage()["five_hour"]["utilization"], 6.0)
        self.assertEqual(seen["url"], "https://api.anthropic.com/api/oauth/usage")
        self.assertEqual(seen["auth"], "Bearer " + SECRET)



class OpMode(unittest.TestCase):
    """HOM-625: CU_SSH_HOST=docker-op reads each cost log with `czytaj <path>`, no shell."""

    def test_service_lines(self):
        sent = []

        def run(cmd, **kw):
            sent.append(cmd)
            return mock.Mock(returncode=0, stdout="" if len(sent) > 1 else '{"a": 1}\n', stderr="")
        with mock.patch.object(cu, "SSH_HOST", "docker-op"), mock.patch.object(cu.subprocess, "run", run):
            self.assertEqual(cu.service_lines(), ['{"a": 1}'])
        self.assertEqual([c[3:] for c in sent], [["docker-op", "czytaj " + p] for p in cu.SERVICE_LOGS])


if __name__ == "__main__":
    unittest.main()
