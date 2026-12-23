#!/usr/bin/env python3
"""Tests for .ai/platform/engine/ledger/kod/zdarzenie (HOM-379)."""
import importlib.machinery
import importlib.util
import json
import multiprocessing
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
SCRIPT = HERE / "zdarzenie"
_loader = importlib.machinery.SourceFileLoader("zdarzenie", str(SCRIPT))
_spec = importlib.util.spec_from_loader("zdarzenie", _loader)
zd = importlib.util.module_from_spec(_spec)
_loader.exec_module(zd)


def _writer(path, n, tag):
    for i in range(n):
        zd.append(zd.make("TASK_READY", "HOM-1", data={"w": tag, "i": i, "pad": "x" * 2000}), path)


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.tmp.name, "sub", "zdarzenia.jsonl")
        self.env = {**os.environ, "ZDARZENIA_PLIK": self.path}
        self.env.pop("CLAUDE_CODE_SESSION_ID", None)

    def tearDown(self):
        self.tmp.cleanup()

    def cli(self, *args, **env):
        return subprocess.run([sys.executable, str(SCRIPT), *args], capture_output=True,
                              text=True, env={**self.env, **env})

    def lines(self):
        with open(self.path) as f:
            return [json.loads(x) for x in f]


class TestAppend(Base):
    def test_dodaj_writes_one_json_line(self):
        r = self.cli("dodaj", "RUN_STARTED", "--issue", "HOM-7", "--session", "abc",
                     "--source", "handoff", "--data", '{"model": "opus"}', "seq=2", "domain=impl")
        self.assertEqual(r.returncode, 0, r.stderr)
        [e] = self.lines()
        self.assertEqual(e["v"], 1)
        self.assertEqual((e["type"], e["issue"], e["session"], e["source"]),
                         ("RUN_STARTED", "HOM-7", "abc", "handoff"))
        self.assertEqual(e["data"], {"model": "opus", "seq": 2, "domain": "impl"})
        self.assertRegex(e["ts"], r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d[+-]\d\d:\d\d$")

    def test_session_only_when_given(self):
        self.cli("dodaj", "REVIEW_PASS", "--issue", "HOM-7", CLAUDE_CODE_SESSION_ID="s-1")
        self.assertIsNone(self.lines()[0]["session"])

    def test_never_overwrites(self):
        os.makedirs(os.path.dirname(self.path))
        with open(self.path, "w") as f:
            f.write('{"old": true}\n')
        for t in ("TASK_READY", "PR_MERGED"):
            self.assertEqual(self.cli("dodaj", t, "--issue", "HOM-7").returncode, 0)
        with open(self.path) as f:
            raw = f.read().splitlines()
        self.assertEqual(raw[0], '{"old": true}')
        self.assertEqual([json.loads(x).get("type") for x in raw[1:]], ["TASK_READY", "PR_MERGED"])

    def test_torn_last_line_does_not_swallow_event(self):
        os.makedirs(os.path.dirname(self.path))
        with open(self.path, "w") as f:
            f.write('{"type": "TASK_RE')
        self.cli("dodaj", "DEPLOYED", "--issue", "HOM-7")
        events, bad = zd.read(self.path)
        self.assertEqual([e["type"] for e in events], ["DEPLOYED"])
        self.assertEqual(bad, 1)

    def test_unknown_type_is_an_error(self):
        r = self.cli("dodaj", "SOMETHING", "--issue", "HOM-7")
        self.assertEqual(r.returncode, 2)
        self.assertIn("unknown event type", r.stderr)
        self.assertFalse(os.path.exists(self.path))

    def test_bad_issue_and_data(self):
        self.assertEqual(self.cli("dodaj", "TASK_READY", "--issue", "hom-7").returncode, 2)
        self.assertEqual(self.cli("dodaj", "TASK_READY", "--data", "[1]").returncode, 2)
        self.assertEqual(self.cli("dodaj", "TASK_READY", "novalue").returncode, 2)
        self.assertFalse(os.path.exists(self.path))

    def test_unwritable_path_exit_3(self):
        r = self.cli("dodaj", "TASK_READY", ZDARZENIA_PLIK="/proc/nope/zdarzenia.jsonl")
        self.assertEqual(r.returncode, 3)
        self.assertIn("zdarzenie:", r.stderr)

    def test_concurrent_writers_keep_every_line_whole(self):
        procs = [multiprocessing.Process(target=_writer, args=(self.path, 50, w)) for w in range(4)]
        os.makedirs(os.path.dirname(self.path))
        for p in procs:
            p.start()
        for p in procs:
            p.join()
        events, bad = zd.read(self.path)
        self.assertEqual(bad, 0)
        self.assertEqual(len(events), 200)
        for w in range(4):
            self.assertEqual([e["data"]["i"] for e in events if e["data"]["w"] == w], list(range(50)))

    def test_types_in_one_place(self):
        r = self.cli("typy")
        self.assertEqual(r.returncode, 0)
        for t in ("TASK_READY", "RUN_STARTED", "CHECK_FAILED", "REVIEW_PASS", "REVIEW_FAIL",
                  "PR_MERGED", "DEPLOYED", "SESSION_STOPPED", "INVARIANT_VIOLATED"):
            self.assertIn(t, zd.TYPES)
            self.assertIn(t, r.stdout)

    def test_new_names_hom442(self):
        # every old UPPER_CASE type has a new name; every other type already is one
        for t in zd.TYPES:
            if t in zd.NEW_NAMES:
                self.assertRegex(t, r"^[A-Z_]+$")
            else:
                self.assertRegex(t, zd.NAME_RE, "new types use <context>.<noun>.<past verb>")
        self.assertLessEqual(set(zd.NEW_NAMES), set(zd.TYPES))
        names = [zd.new_name(t) for t in zd.TYPES]
        self.assertEqual(len(names), len(set(names)), "two types share a new name")
        for n in names:
            self.assertRegex(n, zd.NAME_RE)
            self.assertNotIn(n, zd.TYPES.keys() - {n}, "a new name is an old type")
        r = self.cli("typy", "--json")
        rows = {x["type"]: x["name"] for x in json.loads(r.stdout)}
        self.assertEqual(rows["PR_MERGED"], "integration.pr.merged")
        self.assertEqual(rows[zd.ANSWERED], zd.ANSWERED)

    def test_new_names_match_service_events(self):
        # `ledger: OLD` in a service events.yaml names the same event as NEW_NAMES[OLD]
        ai = Path(zd.ROOT) / ".ai"
        seen = 0
        for f in sorted(f for r in ("platform/services", "platform/engine", "infra/compute") for f in (ai / r).glob("*/agent/events.yaml")):
            name = None
            for line in f.read_text().splitlines():
                s = line.strip()
                if s.startswith("- name:"):
                    name = s.split(":", 1)[1].strip()
                elif s.startswith("ledger:") and name:
                    old = s.split(":", 1)[1].strip()
                    self.assertIn(old, zd.TYPES, f)
                    self.assertEqual(zd.new_name(old), name, "%s: %s" % (f.parent.name, old))
                    seen += 1
        self.assertGreater(seen, 0)

    def test_old_lines_stay_readable(self):
        # no rename in place: a line written with an old type is read and projected as before
        zd.append(zd.make("PR_MERGED", issue="HOM-1", source="t"), self.path)
        events, bad = zd.read(self.path)
        self.assertEqual((bad, events[-1]["type"]), (0, "PR_MERGED"))
        self.assertEqual(zd.project(events, "HOM-1")["state"], "merged")


class TestRestoreTested(Base):
    DATA = {"gosc": "CT 102", "kopia": "ct/102/2026-11-22T01:00:04Z", "odtworzenie_s": 22,
            "start_s": 6, "wynik": "ok"}

    def test_valid_event_has_key(self):
        e = zd.make("backup.restore.tested", source="t", data=dict(self.DATA))
        self.assertEqual(e["klucz"], "backup.restore.tested:gosc=CT 102:kopia=ct/102/2026-11-22T01:00:04Z")
        self.assertEqual(zd.new_name(e["type"]), "backup.restore.tested")

    def test_bad_data_refused(self):
        for k, v in (("gosc", ""), ("kopia", None), ("odtworzenie_s", "22"), ("start_s", -1),
                     ("wynik", "dobrze")):
            with self.assertRaises(ValueError, msg=k):
                zd.make("backup.restore.tested", data=dict(self.DATA, **{k: v}))
        d = dict(self.DATA)
        del d["start_s"]
        with self.assertRaises(ValueError):
            zd.make("backup.restore.tested", data=d)

    def test_cli_is_idempotent(self):
        args = ["dodaj", "backup.restore.tested", "gosc=CT 102", "kopia=ct/102/x",
                "odtworzenie_s=22", "start_s=6", "wynik=ok"]
        self.assertEqual(self.cli(*args).returncode, 0)
        self.assertEqual(self.cli(*args).returncode, 0)
        events, _ = zd.read(self.path)
        self.assertEqual(len([e for e in events if e["type"] == "backup.restore.tested"]), 1)
        self.assertEqual(self.cli("dodaj", "backup.restore.tested", "gosc=x").returncode, 2)


class TestPathsComputed(Base):
    """HOM-393: affected-paths --log writes planning.task.paths_computed (no state change)."""
    T = "planning.task.paths_computed"

    def test_valid_event_keeps_state(self):
        e = zd.make(self.T, "HOM-7", data={"class": "C", "paths": [".ai/platform/engine/ledger/kod/zdarzenie"]})
        self.assertEqual(e["data"]["class"], "C")
        self.assertIsNone(zd.TYPES[self.T][0])
        self.assertEqual(zd.new_name(self.T), self.T)
        start = zd.make("RUN_STARTED", "HOM-7", "s1")
        self.assertEqual(zd.project([start, e], "HOM-7")["state"], "running")

    def test_bad_data_refused(self):
        for d in ({"paths": []}, {"class": "D", "paths": []}, {"class": "A"},
                  {"class": "A", "paths": "x"}, {"class": "A", "paths": [""]}):
            with self.assertRaises(ValueError, msg=str(d)):
                zd.make(self.T, "HOM-7", data=d)

    def test_affected_paths_log_lands_in_ledger(self):
        text = os.path.join(self.tmp.name, "issue.txt")
        with open(text, "w") as f:
            f.write("Change `.ai/platform/engine/ledger/kod/zdarzenie`.")
        r = subprocess.run([sys.executable, zd._pr_flow("affected-paths"), "HOM-7", "--text", text,
                            "--log", "--json"], capture_output=True, text=True,
                           env={**self.env, "ZDARZENIE_BIN": str(SCRIPT), "AFFECTED_PATHS_LOG_CMD": ""})
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertNotIn("ledger", r.stderr)
        (e,) = self.lines()
        self.assertEqual((e["type"], e["issue"], e["source"]), (self.T, "HOM-7", "affected-paths"))
        self.assertEqual(e["data"]["class"], json.loads(r.stdout)["class"])
        self.assertIn(".ai/platform/engine/ledger/kod/zdarzenie", e["data"]["paths"])


class TestProjection(Base):
    def seq(self, *events):
        out = []
        for i, (t, issue, sid, data) in enumerate(events):
            out.append(zd.make(t, issue, sid, "test", data, ts="2026-11-19T10:%02d:00+01:00" % i))
        return out

    def test_fold(self):
        ev = self.seq(
            ("TASK_READY", "HOM-5", None, {}),
            ("RUN_STARTED", "HOM-5", "j1", {"model": "opus"}),
            ("RUN_STARTED", "HOM-6", "j9", {}),
            ("REVIEW_FAIL", "HOM-5", None, {"pr": 40, "run": "r1"}),
            ("REVIEW_FAIL", "HOM-5", None, {"pr": 40, "run": "r1"}),
            ("REVIEW_PASS", "HOM-5", None, {"pr": 40, "run": "r2"}),
            ("MERGE_REFUSED", "HOM-5", None, {"pr": 40}),
            ("SESSION_STOPPED", "HOM-5", "j1", {"why": "finished"}),
            ("INVARIANT_VIOLATED", "HOM-5", None, {"rule": "max-5-reviews", "detail": "6th"}),
        )
        st = zd.project(ev, "HOM-5")
        self.assertEqual(st["state"], "waiting-owner-merge")
        self.assertEqual(st["since"], "2026-11-19T10:06:00+01:00")
        self.assertEqual(st["events"], 8)
        self.assertEqual(st["runs"], 1)
        self.assertEqual(st["live_sessions"], [])
        self.assertEqual(st["prs"], {"40": {"reviews": ["fail", "pass"], "merged": False}})
        self.assertEqual(st["violations"][0]["rule"], "max-5-reviews")
        self.assertEqual(st["last"]["type"], "INVARIANT_VIOLATED")
        ev += self.seq(("PR_MERGED", "HOM-5", None, {"pr": 40}), ("DEPLOYED", "HOM-5", None, {}))
        st = zd.project(ev, "HOM-5")
        self.assertEqual(st["state"], "deployed")
        self.assertTrue(st["prs"]["40"]["merged"])
        self.assertEqual(zd.project(ev, "HOM-6")["live_sessions"], ["j9"])
        self.assertEqual(zd.project(ev, "HOM-99")["state"], "unknown")

    def test_oracle_checks(self):
        """HOM-394: per-oracle results; the last failing oracle passing ends check-failed."""
        ev = self.seq(
            ("RUN_STARTED", "HOM-7", "j1", {}),
            ("CHECK_PASSED", "HOM-7", None, {"oracle": "syntax", "kind": "static"}),
            ("CHECK_FAILED", "HOM-7", None, {"oracle": "agent-tests", "kind": "behavioral"}),
            ("CHECK_FAILED", "HOM-7", None, {"oracle": "links", "kind": "static"}),
        )
        st = zd.project(ev, "HOM-7")
        self.assertEqual(st["state"], "check-failed")
        self.assertEqual(st["checks"], {"syntax": "pass", "agent-tests": "fail", "links": "fail"})
        ev += self.seq(("CHECK_PASSED", "HOM-7", None, {"oracle": "agent-tests"}))
        self.assertEqual(zd.project(ev, "HOM-7")["state"], "check-failed")
        ev += self.seq(("CHECK_PASSED", "HOM-7", None, {"oracle": "links"}))
        st = zd.project(ev, "HOM-7")
        self.assertEqual(st["state"], "checks-passed")
        self.assertEqual(set(st["checks"].values()), {"pass"})
        ev += self.seq(("REVIEW_PASS", "HOM-7", None, {"pr": 1, "run": "r"}),
                       ("CHECK_PASSED", "HOM-7", None, {"oracle": "syntax"}))
        self.assertEqual(zd.project(ev, "HOM-7")["state"], "review-pass")  # a pass never moves it back
        red_ci = self.seq(("CI_FAILED", "HOM-8", None, {"pr": 2, "sha": "a"}),
                          ("CHECK_PASSED", "HOM-8", None, {"oracle": "syntax"}))
        self.assertEqual(zd.project(red_ci, "HOM-8")["state"], "check-failed")  # local pass ≠ green CI

    def test_stan_cli(self):
        self.cli("dodaj", "RUN_STARTED", "--issue", "HOM-3", "--session", "j1", "--source", "handoff")
        self.cli("dodaj", "REVIEW_PASS", "--issue", "HOM-3", "pr=12")
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        with open(self.path, "a") as f:
            f.write("not json\n")
        r = self.cli("stan", "HOM-3", "--json")
        self.assertEqual(r.returncode, 0, r.stderr)
        st = json.loads(r.stdout)
        self.assertEqual((st["state"], st["live_sessions"], st["prs"]["12"]["reviews"]),
                         ("review-pass", ["j1"], ["pass"]))
        self.assertIn("skipped 1", r.stderr)
        r = self.cli("stan", "HOM-3")
        self.assertIn("HOM-3  review-pass", r.stdout)
        self.assertIn("PR #12: reviews pass", r.stdout)
        self.assertEqual(self.cli("stan", "HOM-4").returncode, 4)

    def test_lista(self):
        for i in range(3):
            self.cli("dodaj", "TASK_READY", "--issue", "HOM-%d" % (i + 1))
        r = self.cli("lista", "-n", "2")
        self.assertEqual(len(r.stdout.splitlines()), 2)
        r = self.cli("lista", "--issue", "HOM-1")
        self.assertIn("HOM-1", r.stdout)
        self.assertNotIn("HOM-2", r.stdout)


class TestOwnerWaits(Base):
    """HOM-441: factory.owner_ask.answered and the wait statistics."""

    def ans(self, issue, waited, ts="2026-11-19T10:00:00+01:00"):
        return zd.make(zd.ANSWERED, issue, None, "nadzorca",
                       {"how": "label", "since": "x", "waited_min": waited}, ts=ts)

    def test_type_known_and_projected(self):
        self.assertIn(zd.ANSWERED, zd.TYPES)
        self.assertIn("OWNER_ASKED", zd.TYPES)  # old type keeps working
        ev = [zd.make("OWNER_ASKED", "HOM-5", None, "nadzorca", {}, ts="2026-11-19T09:00:00+01:00"),
              self.ans("HOM-5", 60)]
        st = zd.project(ev, "HOM-5")
        self.assertEqual((st["state"], st["owner_asks"], st["owner_answers"]),
                         ("owner-answered", 1, 1))

    def test_median_and_longest(self):
        ev = [self.ans("HOM-1", 30), self.ans("HOM-2", 600), self.ans("HOM-3", 90),
              self.ans("HOM-4", 120), zd.make("OWNER_ASKED", "HOM-9", data={"waited_min": 9999}),
              self.ans("HOM-5", None)]
        w = zd.owner_waits(ev)
        self.assertEqual(w, {"n": 4, "median_min": 105.0, "max_min": 600, "max_issue": "HOM-2"})
        self.assertEqual(zd.owner_waits([])["median_min"], None)
        self.assertEqual(zd.owner_waits(ev[:3])["median_min"], 90)

    def test_since_filter(self):
        import datetime as dt
        ev = [self.ans("HOM-1", 30, ts="2026-10-01T10:00:00+02:00"),
              self.ans("HOM-2", 50, ts="2026-11-19T10:00:00+01:00")]
        since = dt.datetime(2026, 11, 1, tzinfo=dt.timezone.utc)
        self.assertEqual(zd.owner_waits(ev, since)["n"], 1)

    def test_fmt_min(self):
        self.assertEqual([zd.fmt_min(x) for x in (None, 45, 210, 3024)],
                         ["-", "45 min", "3,5 h", "2,1 dni"])

    def test_cli(self):
        self.assertEqual(self.cli("czekanie").returncode, 4)
        r = self.cli("dodaj", zd.ANSWERED, "--issue", "HOM-3", "--source", "nadzorca",
                     "how=label", "waited_min=120")
        self.assertEqual(r.returncode, 0, r.stderr)
        r = self.cli("czekanie", "--days", "0")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("mediana 2,0 h", r.stdout)
        self.assertIn("(HOM-3)", r.stdout)
        self.assertIn(zd.ANSWERED, self.cli("typy").stdout)


class TestIdsCauseKeys(Base):
    """HOM-404: event id, cause (przyczyna) and idempotency key (klucz)."""

    def test_every_new_event_has_a_unique_id(self):
        a, b = zd.make("TASK_READY", "HOM-1"), zd.make("TASK_READY", "HOM-1")
        self.assertRegex(a["id"], zd.UUID_RE)
        self.assertNotEqual(a["id"], b["id"])
        self.assertIsNone(a["przyczyna"])
        self.assertNotIn("klucz", a)  # no outside effect, no key

    def test_dodaj_prints_id_and_sets_cause(self):
        r = self.cli("dodaj", "CI_FAILED", "--issue", "HOM-5", "pr=12", "sha=abc")
        self.assertEqual(r.returncode, 0, r.stderr)
        red = r.stdout.strip()
        self.assertEqual(self.lines()[0]["id"], red)
        # a selector finds the latest matching event of the same issue
        r = self.cli("dodaj", "AUTOFIX_STARTED", "--issue", "HOM-5", "--przyczyna",
                     "CI_FAILED pr=12 sha=abc", "pr=12", "sha=abc", "attempt=1")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.lines()[-1]["przyczyna"], red)
        # an id is taken as is; a selector with no match leaves the cause empty
        cid = "11111111-2222-4333-8444-555555555555"
        self.cli("dodaj", "TASK_READY", "--issue", "HOM-5", "--przyczyna", cid)
        self.assertEqual(self.lines()[-1]["przyczyna"], cid)
        self.cli("dodaj", "TASK_READY", "--issue", "HOM-6", "--przyczyna", "CI_FAILED pr=12")
        self.assertIsNone(self.lines()[-1]["przyczyna"])  # other issue
        r = self.cli("dodaj", "TASK_READY", "--przyczyna", "NOPE x=1")
        self.assertEqual(r.returncode, 2)
        self.assertIn("unknown event type", r.stderr)

    def test_find_cause(self):
        old = {"type": "RUN_STARTED", "issue": "HOM-1", "session": "s"}  # before HOM-404: no id
        run = zd.make("RUN_STARTED", "HOM-1", "job1", data={"session_uuid": "uuid-1"})
        rev = zd.make("REVIEW_PASS", "HOM-1", data={"pr": 7, "sha": "a", "run": "r"})
        ev = [old, run, rev]
        self.assertEqual(zd.find_cause(ev, ["RUN_STARTED"], {"session": "uuid-1"}, "HOM-1"), run["id"])
        self.assertEqual(zd.find_cause(ev, ["RUN_STARTED"], {"session": "job1"}), run["id"])
        self.assertIsNone(zd.find_cause([old], ["RUN_STARTED"], {"session": "s"}))
        self.assertEqual(zd.find_cause(ev, ["REVIEW_PASS", "REVIEW_FAIL"], {"pr": "7", "sha": "a"}),
                         rev["id"])
        self.assertIsNone(zd.find_cause(ev, ["REVIEW_PASS"], {"pr": "8"}))
        with self.assertRaises(ValueError):
            zd.parse_selector("REVIEW_PASS pr")

    def test_keys_for_outside_effects(self):
        self.assertEqual(zd.make("PR_MERGED", "HOM-1", data={"pr": 7, "sha": "a"})["klucz"],
                         "PR_MERGED:pr=7:sha=a")
        self.assertEqual(zd.make("RUN_STARTED", "HOM-1", "job1")["klucz"], "RUN_STARTED:session=job1")
        self.assertNotIn("klucz", zd.make("PR_MERGED", "HOM-1", data={"pr": 7}))  # field missing
        self.assertEqual(zd.make("TASK_READY", klucz="own")["klucz"], "own")
        self.assertEqual(zd.make("OWNER_ASKED", "HOM-1", "s1", data={"ask": "ab12"})["klucz"],
                         "OWNER_ASKED:session=s1:ask=ab12")
        for t in zd.KEY_FIELDS:
            self.assertIn(t, zd.TYPES)

    def test_same_key_is_written_once(self):
        first = zd.append(zd.make("PR_MERGED", "HOM-1", data={"pr": 7, "sha": "a"}), self.path)
        again = zd.make("PR_MERGED", "HOM-1", data={"pr": 7, "sha": "a"})
        self.assertEqual(zd.append(again, self.path)["id"], first["id"])
        self.assertEqual(len(self.lines()), 1)
        r = self.cli("dodaj", "PR_MERGED", "--issue", "HOM-1", "pr=7", "sha=a")
        self.assertEqual((r.returncode, r.stdout.strip()), (0, first["id"]))
        self.assertIn("already recorded", r.stderr)
        self.assertEqual(len(self.lines()), 1)

    def test_klucz_command(self):
        self.assertEqual(self.cli("klucz", "PR_MERGED:pr=7:sha=a").returncode, 4)
        self.cli("dodaj", "PR_MERGED", "--issue", "HOM-1", "pr=7", "sha=a")
        r = self.cli("klucz", "PR_MERGED:pr=7:sha=a")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn(self.lines()[0]["id"], r.stdout)
        r = self.cli("klucz", "PR_MERGED:pr=7:sha=a", "--json")
        self.assertEqual(json.loads(r.stdout)["type"], "PR_MERGED")

    def test_lines_without_id_still_read(self):
        os.makedirs(os.path.dirname(self.path))
        with open(self.path, "w") as f:
            f.write(json.dumps({"v": 1, "ts": "2026-11-19T10:00:00+01:00", "type": "PR_MERGED",
                                "issue": "HOM-1", "session": None, "source": "automerge",
                                "data": {"pr": 7}}) + "\n")
        zd.append(zd.make("REVIEW_PASS", "HOM-1", data={"pr": 7, "run": "r"}), self.path)
        events, bad = zd.read(self.path)
        self.assertEqual((len(events), bad), (2, 0))
        self.assertEqual(zd.project(events, "HOM-1")["state"], "review-pass")
        self.assertEqual(self.cli("lista").returncode, 0)
        self.assertEqual(self.cli("klucz", "x").returncode, 4)


class TestMetrics(Base):
    """HOM-406: zdarzenie metryki (FPY, fixes, owner asks, cost) and the weekly publication."""

    def ev(self, etype, issue, ts, **data):
        return zd.make(etype, issue, None, "t", data, ts="2026-11-%sT10:00:00+01:00" % ts)

    def sample(self):
        return [
            self.ev("RUN_STARTED", "HOM-1", "17"), self.ev("RUN_STARTED", "HOM-2", "17"),
            self.ev("RUN_STARTED", "HOM-3", "18"), self.ev("RUN_STARTED", "HOM-4", "18"),
            # PR 1: PASS the first time, merged
            self.ev("REVIEW_PASS", "HOM-1", "17", pr=1, run="a", cost_usd=0.5),
            self.ev("PR_MERGED", "HOM-1", "17", pr=1, sha="x"),
            # PR 2: red CI, FAIL, then PASS, merged; a later FAIL does not count as a fix
            self.ev("CI_FAILED", "HOM-2", "18", pr=2, sha="y"),
            self.ev("REVIEW_FAIL", "HOM-2", "18", pr=2, run="b", cost_usd=1.0),
            self.ev("REVIEW_PASS", "HOM-2", "19", pr=2, run="c", cost_usd=1.0),
            self.ev("PR_MERGED", "HOM-2", "19", pr=2, sha="z"),
            # PR 3: class C, the owner merges; PR 4 refused only for pending CI
            self.ev("REVIEW_PASS", "HOM-3", "19", pr=3, run="d"),
            self.ev("MERGE_REFUSED", "HOM-3", "19", pr=3, reasons=["class C (owner only): x"]),
            self.ev("MERGE_REFUSED", "HOM-4", "19", pr=4, reasons=["CI Sprawdzenia PR"]),
            self.ev("AUTOFIX_GAVE_UP", "HOM-4", "20", pr=4, sha="q"),
            self.ev("OWNER_ASKED", "HOM-9", "20"),  # no RUN_STARTED in the window
            # previous week: one PR with a fail
            self.ev("REVIEW_FAIL", "HOM-8", "10", pr=8, run="e"),
        ]

    def test_metrics_week(self):
        _, start, end = zd.week_bounds("2026-W47")
        m = zd.metrics(self.sample(), start, end, {"HOM-1": 3.0})
        self.assertEqual(m["fpy"], {"prs": 3, "pierwszy_raz": 2, "pct": 66.7})
        self.assertEqual(m["poprawki"], {"zmergowane": 2, "suma": 2, "na_pr": 1.0})
        self.assertEqual(m["wlasciciel"], {"zadania": 4, "z_prosba": 2, "pct": 50.0,
                                           "powody": {"merge klasy C": 1, "czerwone CI": 1}})
        self.assertEqual(m["koszt"], {"przeglad_usd_na_pr": 1.25, "zadanie_usd_na_pr": 3.0,
                                      "zadania_z_kosztem": 1, "reviews_without_cost": 0})
        prev = zd.metrics(self.sample(), start - zd.dt.timedelta(days=7), start)
        self.assertEqual(prev["fpy"], {"prs": 1, "pierwszy_raz": 0, "pct": 0.0})
        self.assertIsNone(prev["poprawki"]["na_pr"])
        text = zd.render(m, prev, "T")
        self.assertIn("First-Pass Yield: 67% (2 z 3 PR", text)
        self.assertIn("↑ +66,7 pp, lepiej", text)
        self.assertIn("merge klasy C: 1, czerwone CI: 1", text)
        self.assertIn("całe zadanie 3,00 USD", text)

    def test_reviews_without_cost_are_counted_not_zero(self):  # HOM-2010
        _, start, end = zd.week_bounds("2026-W47")
        for data, avg, missing in (
                ([{"cost_usd": None}], None, 1), ([{}], None, 1), ([{"cost_usd": 0}], None, 1),
                ([{"cost_usd": 0, "etap": "S2"}], 0, 0), ([{"cost_usd": 0.5}, {"cost_usd": None}], 0.5, 1),
                ([{"cost_usd": 0.5, "steps_without_cost": 1}], 0.5, 1)):
            evs = [self.ev("REVIEW_PASS", "HOM-1", "17", pr=1, run=str(i), **d) for i, d in enumerate(data)]
            m = zd.metrics(evs + [self.ev("PR_MERGED", "HOM-1", "18", pr=1, sha="x")], start, end)
            self.assertEqual((m["koszt"]["przeglad_usd_na_pr"], m["koszt"]["reviews_without_cost"]), (avg, missing))
            self.assertEqual("przeglądy bez kosztu: 1" in zd.render(m, None, "T"), bool(missing))
        del m["koszt"]["reviews_without_cost"]  # a metrics file from before HOM-2010
        zd.render(m, None, "T")

    def test_top5_section(self):
        _, start, end = zd.week_bounds("2026-W47")
        m = zd.metrics(self.sample(), start, end)
        self.assertNotIn("najdroższych", zd.render(m, None, "T"))
        with tempfile.NamedTemporaryFile("w", suffix=".json") as f:
            json.dump({"summary": {"top": [{"issue": "HOM-9", "usd": 12.5, "share_pct": 8.0,
                       "limit_week_pct": 5.0, "sessions": 6, "review_rounds": 4, "ci_reruns": 2,
                       "why": ["4 rund pr-review", "2 czerwone CI"]}]}}, f)
            f.flush()
            m["najdrozsze"] = zd.load_top(f.name)
        text = zd.render(m, None, "T")
        self.assertIn("5 najdroższych zadań i dlaczego", text)
        self.assertIn("HOM-9: 12,50 USD, 8,00% okna, ok. 5,00% limitu; 6 sesji, 4 rund pr-review, "
                      "2 czerwonych CI; 4 rund pr-review; 2 czerwone CI", text)
        self.assertEqual(zd.load_top("/nonexistent"), [])

    def test_owner_merge_counted(self):
        """HOM-494: PR_MERGED from pr-powiadomienia (owner merge) counts like automerge's."""
        _, start, end = zd.week_bounds("2026-W47")
        ev = self.sample() + [zd.make("PR_MERGED", "HOM-3", None, "pr-powiadomienia",
                                      {"pr": 3, "sha": "w", "merged_by": "o"},
                                      ts="2026-11-20T10:00:00+01:00")]
        m = zd.metrics(ev, start, end)
        self.assertEqual(m["poprawki"], {"zmergowane": 3, "suma": 2, "na_pr": 0.67})
        self.assertIn("scalenia właściciela w GitHubie", zd.render(m, None, "T"))

    def test_ct103_load(self):
        """HOM-544: weekly CT 103 load line from the zasoby history."""
        _, start, end = zd.week_bounds("2026-W47")
        t0 = start.timestamp()
        hist = os.path.join(self.tmp.name, "zasoby.jsonl")
        with open(hist, "w") as f:
            for r in ({"ts": t0 - 60, "cpu300": 99.0, "swap": 100},          # week before
                      {"ts": t0 + 60, "cpu300": 10.0, "mem300": 3.0, "load5": 3.1, "swap": 50,
                       "hamulec": 0},
                      {"ts": t0 + 3600, "cpu300": 50.0, "mem300": 0.5, "load5": 7.25, "swap": 95,
                       "hamulec": 1}):
                f.write(json.dumps(r) + "\n")
            f.write("bad\n")
        c = zd.ct103_load(hist, start, end)
        self.assertEqual(c, {"probki": 2, "psi_cpu_sr": 30.0, "psi_cpu_max": 50.0,
                             "psi_pam_max": 3.0, "load5_max": 7.25,
                             "swap_max": 95, "hamulec_pct": 50.0})
        self.assertIsNone(zd.ct103_load(os.path.join(self.tmp.name, "brak"), start, end))
        self.assertIsNone(zd.ct103_load(hist, end, end + zd.dt.timedelta(days=7)))
        m = zd.metrics(self.sample(), start, end)
        m["ct103"] = c
        prev = dict(m, ct103=dict(c, psi_cpu_sr=40.0))
        text = zd.render(m, prev, "T")
        self.assertIn("CT 103 (sesje agentów): ciśnienie CPU średnio 30%, szczyt 50%", text)
        self.assertIn("ciśnienie pamięci szczyt 3%; obciążenie (5 min) szczyt 7.25", text)
        self.assertIn("↓ -10 pp, lepiej", text)
        self.assertNotIn("CT 103", zd.render(dict(m, ct103=None), None, "T"))

    def test_ask_reason(self):
        r = lambda t, **d: zd.ask_reason({"type": t, "data": d})
        self.assertEqual(r("MERGE_REFUSED", reasons=["not class A or B"]), "merge klasy C")
        self.assertEqual(r("MERGE_REFUSED", reasons=["compose, Dockerfile, .env.example"]),
                         "merge plików runtime")
        self.assertIsNone(r("MERGE_REFUSED", reasons=["no pr-review run"]))
        self.assertEqual(r("MERGE_REFUSED", reasons=["YAML/JSON that could be a compose file"]),
                         "merge plików runtime")
        self.assertEqual(r("MERGE_REFUSED", reasons=["removal outside docs/: x"]), "merge klasy C")  # before HOM-1874
        self.assertEqual(r("MERGE_REFUSED", reasons=["removal (owner only): x"]), "merge klasy C")
        self.assertEqual(r("MERGE_REFUSED", reasons=["rename away (owner only): x"]), "merge klasy C")
        self.assertIsNone(r("MERGE_REFUSED", reasons=["CI Sprawdzenia PR"]))
        self.assertEqual(r(zd.ANSWERED), "prośba w Linear")
        self.assertIsNone(r("REVIEW_FAIL"))

    def test_week_bounds(self):
        import datetime as dt
        label, start, end = zd.week_bounds(today=dt.date(2026, 11, 23))
        self.assertEqual(label, "2026-W47")
        self.assertEqual((start.isoformat(), end.isoformat()),
                         ("2026-11-16T00:00:00+01:00", "2026-11-23T00:00:00+01:00"))
        self.assertEqual(zd.week_bounds(today=dt.date(2026, 11, 29))[0], "2026-W47")
        with self.assertRaises(ValueError):
            zd.week_bounds("2026-47")

    def test_publish_once_per_week(self):
        posted = []
        old = zd.PATH
        zd.PATH = self.path
        try:
            st = zd.publish("2026-W47", "body", [], post=lambda b: posted.append(b) or "u1")
            self.assertEqual(st, ("posted", "u1"))
            events, _ = zd.read(self.path)
            st = zd.publish("2026-W47", "body", events, post=lambda b: posted.append(b))
            self.assertEqual(st, ("seen", "u1"))
        finally:
            zd.PATH = old
        self.assertEqual(posted, ["body"])
        [e] = self.lines()
        self.assertEqual((e["type"], e["klucz"]),
                         (zd.PUBLISHED, "factory.metrics.published:tydzien=2026-W47"))

    def test_cli(self):
        self.assertEqual(self.cli("metryki", "--koszty", "/nonexistent").returncode, 4)
        self.assertEqual(self.cli("metryki", "--opublikuj").returncode, 2)
        self.assertEqual(self.cli("metryki", "--tydzien", "x").returncode, 2)
        os.makedirs(os.path.dirname(self.path))
        for e in self.sample():
            zd.append(e, self.path)
        r = self.cli("metryki", "--tydzien", "2026-W47", "--json", "--koszty", "/nonexistent",
                     "--repo", os.path.join(self.tmp.name, "brak-repo"))
        self.assertEqual(r.returncode, 0, r.stderr)
        d = json.loads(r.stdout)
        self.assertEqual((d["teraz"]["tydzien"], d["teraz"]["fpy"]["pct"],
                          d["poprzednio"]["fpy"]["prs"]), ("2026-W47", 66.7, 1))
        self.assertNotIn("kaizen_ralph", d["teraz"])  # no repo: no line, metrics unharmed
        r = self.cli("metryki", "--koszty", "/nonexistent")
        self.assertIn("Poprawki na zmergowany PR: 1,00", r.stdout)


class TestKaizenRalph(Base):
    """HOM-680: Kaizen (factory) / Ralph (product) / documentation commits in the weekly metrics."""

    W = zd.kaizen_patterns()

    def kr(self, *commits):
        return zd.kaizen_ralph([("s%d" % i, paths) for i, paths in enumerate(commits)], self.W)

    def test_split(self):
        self.assertEqual(self.kr(["docs/a.md", ".ai/okf/orca.md", "deploy/x/README.md",
                                  ".ai/platform/services/s/agent/card.md"]),
                         {"kaizen": 0, "ralph": 0, "dokumentacja": 1, "ralph_pct": None})
        self.assertEqual(self.kr([".ai/platform/engine/ledger/kod/zdarzenie"])["kaizen"], 1)
        self.assertEqual(self.kr(["CLAUDE.md"])["kaizen"], 1)                       # class C
        self.assertEqual(self.kr([".ai/okf/policies/clean-agent.md"])["kaizen"], 1)  # class C
        self.assertEqual(self.kr([".ai/orca/workflows/x.yaml"])["kaizen"], 1)
        # factory + its card in the same PR: still Kaizen
        self.assertEqual(self.kr([".ai/platform/engine/orca/kod/przebieg", ".ai/okf/orca.md"])["kaizen"], 1)
        self.assertEqual(self.kr([".ai/modules/homepage/kod/config/services.yaml"])["ralph"], 1)
        self.assertEqual(self.kr([".ai/modules/homepage/kod/audyt/fabryka.html"])["kaizen"], 1)
        self.assertEqual(self.kr([".ai/modules/homepage/kod/audyt-budowa/buduj.py"])["kaizen"], 1)  # HOM-1712
        self.assertEqual(self.kr([".ai/platform/services/audit/kod/www/factory.html"])["kaizen"], 1)  # HOM-2007
        self.assertEqual(self.kr([".ai/platform/services/audit/kod/build.py"])["kaizen"], 1)
        self.assertEqual(self.kr([".ai/modules/paperless/kod/docker-compose.yml"])["ralph"], 1)  # D12 stack code
        self.assertEqual(self.kr([".ai/platform/services/s/agent/agent.yaml"])["kaizen"], 1)  # not a card
        # mixed: one product path makes it Ralph
        m = self.kr([".ai/platform/engine/ledger/kod/zdarzenie", "deploy/homepage/x.py", "docs/a.md"])
        self.assertEqual((m["kaizen"], m["ralph"]), (0, 1))
        # a commit with no paths is not counted
        self.assertEqual(self.kr([]), {"kaizen": 0, "ralph": 0, "dokumentacja": 0,
                                       "ralph_pct": None})
        m = self.kr(["scripts/agent/x"], ["deploy/a/b"], ["deploy/c/d"], ["docs/x.md"])
        self.assertEqual(m, {"kaizen": 1, "ralph": 2, "dokumentacja": 1, "ralph_pct": 66.7})

    def test_render(self):
        m = zd.metrics([])
        cur = dict(m, kaizen_ralph={"kaizen": 7, "ralph": 12, "dokumentacja": 3,
                                    "ralph_pct": 63.2})
        prev = dict(m, kaizen_ralph={"kaizen": 5, "ralph": 5, "dokumentacja": 0,
                                     "ralph_pct": 50.0})
        text = zd.render(cur, prev, "T")
        self.assertIn("* Kaizen / Ralph: 7 / 12 commitów (Ralph 63%, dokumentacja 3) "
                      "(↑ +13,2 pp, lepiej)", text)
        self.assertNotIn("Kaizen", zd.render(m, None, "T"))

    def git(self, repo, *args, date=None):
        env = {**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t",
               "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t"}
        if date:
            env.update(GIT_AUTHOR_DATE=date, GIT_COMMITTER_DATE=date)
        subprocess.run(["git", "-C", repo, *args], check=True, capture_output=True, env=env)

    def commit(self, repo, path, date):
        full = os.path.join(repo, path)
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, "a") as f:
            f.write(date + "\n")
        self.git(repo, "add", "-A")
        self.git(repo, "commit", "-qm", path, date=date)

    def test_git_commits_and_cli(self):
        repo = os.path.join(self.tmp.name, "repo")
        os.makedirs(repo)
        self.git(repo, "init", "-q")
        self.commit(repo, "deploy/a/x", "2026-11-12T10:00:00+01:00")         # W46: Ralph
        self.commit(repo, "scripts/agent/y", "2026-11-13T10:00:00+01:00")    # W46: Kaizen
        self.commit(repo, "scripts/agent/y", "2026-11-17T10:00:00+01:00")    # W47: Kaizen
        self.commit(repo, "deploy/a/x", "2026-11-18T10:00:00+01:00")         # W47: Ralph
        self.commit(repo, "deploy/b/x", "2026-11-19T10:00:00+01:00")         # W47: Ralph
        self.commit(repo, "docs/ż.md", "2026-11-22T23:30:00+01:00")          # W47: docs
        self.commit(repo, "deploy/a/x", "2026-11-23T00:30:00+01:00")         # W48
        self.git(repo, "update-ref", "refs/remotes/origin/main", "HEAD")
        _, start, end = zd.week_bounds("2026-W47")
        commits = zd.git_commits(repo, start, end)
        self.assertEqual(sorted(p for _, ps in commits for p in ps),
                         ["deploy/a/x", "deploy/b/x", "docs/ż.md", "scripts/agent/y"])
        self.assertIsNone(zd.git_commits(os.path.join(self.tmp.name, "brak"), start, end))
        old = zd.git_commits
        try:
            zd.git_commits = lambda *a: [("s", None)]  # odd git output: no line, no crash
            self.assertIsNone(zd.kaizen_week(repo, start, end))
        finally:
            zd.git_commits = old
        r = self.cli("metryki", "--tydzien", "2026-W47", "--koszty", "/nonexistent",
                     "--repo", repo)
        self.assertEqual(r.returncode, 4, r.stderr)  # empty ledger, the line still printed
        self.assertIn("* Kaizen / Ralph: 1 / 2 commitów (Ralph 67%, dokumentacja 1) "
                      "(↑ +16,7 pp, lepiej)", r.stdout)


class TestRestartPoint(Base):
    """HOM-396: last known good state and replay points."""

    def ev(self, etype, issue="HOM-9", **data):
        return zd.append(zd.make(etype, issue, data=data), self.path)

    def test_good_state_is_latest_verified_event_with_sha(self):
        self.assertIsNone(zd.good_state([], "HOM-9"))
        self.ev("CHECK_PASSED", oracle="o1", sha="aaa", branch="hom-9")
        plan = self.ev("execution.stage.reached", stage="plan", sha="aaa", branch="hom-9")
        self.ev("REVIEW_PASS", pr=5, run="r1")                  # no sha: not a restart point
        rev = self.ev("REVIEW_PASS", pr=5, run="r2", sha="bbb")
        self.ev("CHECK_PASSED", "HOM-8", oracle="o1", sha="zzz")  # other issue
        self.ev("REVIEW_FAIL", pr=5, run="r3", sha="ccc")        # not good
        events, _ = zd.read(self.path)
        self.assertEqual(zd.good_state(events, "HOM-9")["id"], rev["id"])
        self.assertEqual(zd.project(events, "HOM-9")["good"]["sha"], "bbb")
        # a red run of the same SHA does not count as good
        self.ev("CHECK_PASSED", oracle="o1", sha="ddd")
        self.ev("CHECK_FAILED", oracle="o2", sha="ddd")
        events, _ = zd.read(self.path)
        self.assertEqual(zd.good_state(events, "HOM-9")["data"]["sha"], "bbb")
        # replay points: an id, a selector, the default
        self.assertEqual(zd.point(events, "HOM-9", plan["id"])["id"], plan["id"])
        self.assertEqual(zd.point(events, "HOM-9", "execution.stage.reached stage=plan")["id"], plan["id"])
        self.assertIsNone(zd.point(events, "HOM-9", "execution.stage.reached stage=pr"))
        self.assertEqual(zd.point(events, "HOM-9")["data"]["sha"], "bbb")
        with self.assertRaises(ValueError):
            zd.point(events, "HOM-9", "NOPE")

    def test_cli_punkt_and_stan(self):
        self.assertEqual(self.cli("punkt", "HOM-9").returncode, 4)
        e = self.ev("PR_MERGED", pr=5, sha="abc1234def")
        r = self.cli("punkt", "HOM-9", "--json")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(json.loads(r.stdout), {"id": e["id"], "type": "PR_MERGED", "ts": e["ts"],
                                                "sha": "abc1234def", "branch": None, "pr": 5,
                                                "stage": None})
        r = self.cli("stan", "HOM-9")
        self.assertIn("last good: PR_MERGED", r.stdout)
        self.assertIn("sha abc1234def PR #5", r.stdout)
        self.assertEqual(self.cli("punkt", "HOM-9", "BAD_TYPE").returncode, 2)


if __name__ == "__main__":
    unittest.main()
