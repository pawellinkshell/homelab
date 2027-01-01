#!/usr/bin/env python3
"""Tests for nadzorca (HOM-341). Run: python3 .ai/platform/engine/pr-flow/kod/test_nadzorca.py"""
import contextlib
import datetime as dt
import importlib.machinery
import importlib.util
import io
import json
import os
import tempfile
import unittest
from unittest import mock
import atexit
import shutil


def _mkdtemp():  # HOM-848: a temp dir of this test module, removed when the process exits
    d = tempfile.mkdtemp()
    atexit.register(shutil.rmtree, d, True)
    return d


HERE = os.path.dirname(os.path.abspath(__file__))
loader = importlib.machinery.SourceFileLoader("nadzorca", os.path.join(HERE, "nadzorca"))
spec = importlib.util.spec_from_loader("nadzorca", loader)
nz = importlib.util.module_from_spec(spec)
loader.exec_module(nz)
# HOM-379: ledger events of every test go to a temp file, through this checkout's script
LEDGER_DIR = _mkdtemp()
os.environ["ZDARZENIA_PLIK"] = os.path.join(LEDGER_DIR, "zdarzenia.jsonl")
nz.ZDARZENIE = os.path.join(HERE, "..", "..", "ledger", "kod", "zdarzenie")
nz.MACIERZ, nz.PR_POWIADOMIENIA = (os.path.join(HERE, n) for n in ("macierz", "pr-powiadomienia"))


def ledger_events():
    try:
        with open(os.environ["ZDARZENIA_PLIK"]) as f:
            return [json.loads(x) for x in f]
    except FileNotFoundError:
        return []

NOW = dt.datetime(2026, 11, 17, 12, 0, tzinfo=dt.timezone.utc)


def sess(sid, state, name, reason=""):
    return {"id": sid, "name": name, "state": state, "age": "5m", "reason": reason}


class FakeLinear:
    def __init__(self, parked=(), open_=(), waiting=None, status=None):
        self._parked, self._open = set(parked), list(open_)
        self.detail_calls = []
        self._waiting = waiting if isinstance(waiting, Exception) else dict(waiting or {})
        self._status = dict(status or {})

    def waiting(self):
        if isinstance(self._waiting, Exception):
            raise self._waiting
        return dict(self._waiting)

    def wait_status(self, issue):
        return self._status.get(issue)

    def parked(self, issue):
        return issue in self._parked

    def open_issues(self, limit=50):
        return list(self._open)

    def details(self, issue):
        self.detail_calls.append(issue)
        for i in self._open:
            if i["issue"] == issue:
                return {**i, "description": "d", "last_comment": "c"}
        return {"issue": issue, "title": "?", "updatedAt": "", "labels": [], "description": "",
                "last_comment": ""}


def iss(n, upd="2026-11-17T10:00:00Z", labels=()):
    return {"issue": f"HOM-{n}", "title": f"t{n}", "updatedAt": upd, "state": "Todo",
            "labels": list(labels)}


class AllReady(dict):
    """Matrix stub: every issue executable unless set otherwise (HOM-382)."""

    def get(self, issue, default=None):
        return dict.get(self, issue, {"issue": issue, "executable": True, "status": "ready",
                                      "priority": 5, "paths": [], "reasons": []})

    def __getitem__(self, issue):
        return self.get(issue)


def row(issue, executable=True, priority=5, paths=(), status=None):
    return {"issue": issue, "executable": executable, "priority": priority, "paths": list(paths),
            "status": status or ("ready" if executable else "blocked"), "reasons": []}


class FakeActs:
    def __init__(self, check=0, start_codes=None, matrix=None):
        self.stopped, self.parked, self.started = [], [], []
        self._check, self._start = check, start_codes or {}
        self._matrix = AllReady(matrix or {})
        self.matrix_logged, self.restarted, self._restart = [], [], 0
        self._held, self.held_calls = (), []

    def matrix(self, sessions):
        if isinstance(self._matrix.get("boom"), Exception):
            raise self._matrix.get("boom")
        return self._matrix, []

    def log_matrix(self, rows, events):
        self.matrix_logged.append(len(rows))

    def stop(self, sid):
        self.stopped.append(sid)
        return True

    def park(self, issue, ask):
        self.parked.append((issue, ask))
        return ""

    def check(self):
        return self._check, "ok"

    def affected(self, issue):
        self.affected_calls = getattr(self, "affected_calls", []) + [issue]
        if issue == "HOM-21":
            raise RuntimeError("exit 3: Linear read failed")
        return {"class": "C", "paths": [".ai/platform/engine/ledger/kod/zdarzenie"]}

    def start(self, s):
        self.started.append(s["issue"])
        return self._start.get(s["issue"], 0), "msg"

    def restart(self, r):
        self.restarted.append((r["id"], r["issue"]))
        return self._restart, "msg"

    def held(self, issue):
        self.held_calls.append(issue)
        if isinstance(self._held, Exception):
            raise self._held
        return issue in self._held

    def log_tail(self, sid):
        return "log of " + sid


class NoModel:
    def __call__(self, prompt, model):
        raise AssertionError("model must not be called")


class Model:
    def __init__(self, reply):
        self.reply, self.calls = reply, []

    def __call__(self, prompt, model):
        self.calls.append((prompt, model))
        return nz.parse_reply(json.dumps(self.reply)), 0.05


def state():
    d = _mkdtemp()
    return nz.State(os.path.join(d, "state.json"))


FULL = [sess(f"w{i}", "working", f"HOM-{i} · impl · #1") for i in range(1, 5)]


class TickTest(unittest.TestCase):
    def setUp(self):
        try:
            os.remove(os.environ["ZDARZENIA_PLIK"])
        except FileNotFoundError:
            pass

    def test_ledger_stop_park_skip(self):
        ss = FULL[:2] + [sess("f1", "finished", "HOM-7 · ops · #1"),
                         sess("a1", "asking-owner", "HOM-8 · impl · #2", "PR #9 merge")]
        m = Model({"sessions": [{"id": "a1", "action": "stop", "ask": "**Dla właściciela**\nx"}],
                   "start": [], "skip": [{"issue": "HOM-9", "reason": "czeka na HOM-8"}]})
        nz.tick(ss, FakeLinear(open_=[iss(9)]), state(), FakeActs(), NOW, m)
        got = [(e["type"], e["issue"], e["session"], e["source"]) for e in ledger_events()]
        self.assertEqual(got, [("SESSION_STOPPED", "HOM-7", "f1", "nadzorca"),
                               ("OWNER_ASKED", "HOM-8", "a1", "nadzorca"),
                               ("SESSION_STOPPED", "HOM-8", "a1", "nadzorca"),
                               ("TASK_SKIPPED", "HOM-9", None, "nadzorca")])
        ask = ledger_events()[1]  # HOM-404: the Linear comment has an idempotency key
        self.assertRegex(ask["klucz"], r"^OWNER_ASKED:session=a1:ask=[0-9a-f]{12}$")

    def test_ledger_not_written_in_dry_run(self):
        acts = FakeActs(check=7)
        acts.dry = True
        nz.tick(FULL[:3] + [sess("f1", "finished", "HOM-7 · ops · #1")], FakeLinear(), state(),
                acts, NOW, NoModel())
        self.assertEqual(acts.stopped, ["f1"])
        self.assertEqual(ledger_events(), [])

    def test_ledger_failure_does_not_break_tick(self):
        old = os.environ["ZDARZENIA_PLIK"]
        os.environ["ZDARZENIA_PLIK"] = "/proc/nope/z.jsonl"
        try:
            acts = FakeActs(check=7)
            rec = nz.tick(FULL[:3] + [sess("f1", "finished", "HOM-7 · ops · #1")], FakeLinear(),
                          state(), acts, NOW, NoModel())
        finally:
            os.environ["ZDARZENIA_PLIK"] = old
        self.assertEqual(acts.stopped, ["f1"])
        self.assertEqual(rec["stopped"], ["f1 HOM-7 (finished)"])
    def test_nothing_changed_no_model(self):
        rec = nz.tick(FULL, FakeLinear(open_=[iss(9)]), state(), FakeActs(), NOW, NoModel())
        self.assertEqual(rec["summary"], "bez zmian")
        self.assertIsNone(rec["model"])

    def test_ignore_list_and_finished_stop_without_model(self):
        ss = FULL[:3] + [sess("ea", "stalled", "homelab-ea"), sess("f1", "finished", "HOM-7 · ops · #1")]
        acts = FakeActs(check=7)
        rec = nz.tick(ss, FakeLinear(), state(), acts, NOW, NoModel())
        self.assertEqual(acts.stopped, ["f1"])
        self.assertIn("exit 7", rec["notes"][0])

    def test_asking_owner_parked_is_stopped_without_model(self):
        ss = FULL[:3] + [sess("a1", "asking-owner", "HOM-8 · impl · #2")]
        acts = FakeActs(check=7)
        nz.tick(ss, FakeLinear(parked={"HOM-8"}), state(), acts, NOW, NoModel())
        self.assertEqual(acts.stopped, ["a1"])

    def test_asking_owner_unparked_goes_to_sonnet_and_parks(self):
        ss = FULL[:3] + [sess("a1", "asking-owner", "HOM-8 · impl · #2", "PR #9 merge")]
        m = Model({"sessions": [{"id": "a1", "action": "stop", "ask": "**Dla właściciela**\nx"}],
                   "summary": "zatrzymana HOM-8"})
        acts = FakeActs(check=7)
        rec = nz.tick(ss, FakeLinear(), state(), acts, NOW, m)
        self.assertEqual(m.calls[0][1], "sonnet")
        self.assertEqual(acts.parked, [("HOM-8", "**Dla właściciela**\nx")])
        self.assertEqual(acts.stopped, ["a1"])
        self.assertEqual(rec["cost_usd"], 0.05)

    def test_stalled_restarts_from_last_good_state_without_model(self):  # HOM-396
        ss = FULL[:3] + [sess("s1", "stalled", "HOM-5 · ci · #2")]
        acts = FakeActs(check=7)
        rec = nz.tick(ss, FakeLinear(), state(), acts, NOW, NoModel())
        self.assertEqual(acts.stopped, ["s1"])
        self.assertEqual(acts.restarted, [("s1", "HOM-5")])
        self.assertEqual(rec["restarted"], ["HOM-5 ci"])
        self.assertIn("wznowione: 1", rec["summary"])
        # a failed restart frees the slot and is noted
        acts = FakeActs(check=7)
        acts._restart = 7
        st = state()
        rec = nz.tick(ss, FakeLinear(), st, acts, NOW, NoModel())
        self.assertIn("HOM-5: restart exit 7: msg", rec["notes"])
        # a second restart is allowed, the third in 24 h goes to the model
        nz.tick(ss, FakeLinear(), st, FakeActs(check=7), NOW + dt.timedelta(minutes=20), NoModel())
        self.assertEqual(len(st.d["restarts"]["HOM-5"]), 2)
        m = Model({"sessions": [{"id": "s1", "action": "leave"}]})
        acts = FakeActs(check=7)
        nz.tick(ss, FakeLinear(), st, acts, NOW + dt.timedelta(minutes=40), m)
        self.assertEqual((acts.restarted, m.calls[0][1]), ([], "opus"))
        # after 24 h the issue may be restarted again
        acts = FakeActs(check=7)
        nz.tick(ss, FakeLinear(), st, acts, NOW + dt.timedelta(hours=25), NoModel())
        self.assertEqual(acts.restarted, [("s1", "HOM-5")])

    def test_stalled_ci_or_conflict_with_held_pr_is_stopped_not_restarted(self):  # HOM-2232 A1
        for domain in ("ci", "conflict"):
            for used in (0, nz.MAX_RESTARTS):  # also past the restart limit: no model either
                with self.subTest(domain=domain, used=used):
                    acts, st = FakeActs(check=7), state()
                    acts._held = {"HOM-5"}
                    st.d["restarts"]["HOM-5"] = [nz.iso(NOW)] * used
                    rec = nz.tick(FULL[:3] + [sess("s1", "stalled", f"HOM-5 · {domain} · #2")],
                                  FakeLinear(), st, acts, NOW, NoModel())
                    self.assertEqual((acts.stopped, acts.restarted, acts.started), (["s1"], [], []))
                    self.assertEqual(rec["stopped"], ["s1 HOM-5 (stalled, PR hold)"])
                    self.assertEqual(len(st.d["restarts"]["HOM-5"]), used)

    def test_stalled_without_hold_restarts_as_before(self):  # HOM-2232 A2
        for domain, held in (("ci", ()), ("conflict", {"HOM-6"}), ("impl", {"HOM-5"})):
            with self.subTest(domain=domain):
                acts = FakeActs(check=7)
                acts._held = held
                nz.tick(FULL[:3] + [sess("s1", "stalled", f"HOM-5 · {domain} · #2")],
                        FakeLinear(), state(), acts, NOW, NoModel())
                self.assertEqual((acts.stopped, acts.restarted), (["s1"], [("s1", "HOM-5")]))
                self.assertEqual(acts.held_calls, [] if domain == "impl" else ["HOM-5"])

    def test_unreadable_hold_leaves_the_session_for_the_next_tick(self):  # HOM-2232
        acts, st = FakeActs(check=7), state()
        acts._held = RuntimeError("gh: boom")
        rec = nz.tick(FULL[:3] + [sess("s1", "stalled", "HOM-5 · ci · #2")], FakeLinear(), st, acts,
                      NOW, NoModel())
        self.assertEqual((acts.stopped, acts.restarted), ([], []))
        self.assertIn("HOM-5: hold: gh: boom", rec["notes"])

    def test_held_reads_open_prs_of_the_issue(self):  # HOM-2232
        def pr(title="x", body="", branch="b", labels=("hold",)):
            return {"number": 1, "title": title, "body": body, "headRefName": branch,
                    "labels": [{"name": n} for n in labels]}
        for p, want in ((pr(title="Opis (HOM-5)"), True), (pr(body="Closes HOM-5"), True),
                        (pr(branch="u/hom-5-x"), True), (pr(title="Opis (HOM-5)", labels=()), False),
                        (pr(title="Opis (HOM-55)", branch="hom-55"), False)):
            with self.subTest(p=p), tempfile.TemporaryDirectory() as d:
                gh = os.path.join(d, "gh")
                with open(gh, "w") as f:
                    f.write("#!/bin/sh\ncat <<'EOF'\n%s\nEOF\n" % json.dumps([p]))
                os.chmod(gh, 0o755)
                with mock.patch.dict(os.environ, {"GH": gh, "PR_POW_REPO": d}):
                    self.assertIs(nz.Actions(dry=True).held("HOM-5"), want)

    def test_restart_uses_od_dobry_then_plain_handoff(self):  # HOM-396
        calls = []

        def runner(cmd, stdin=None, timeout=120):
            calls.append(cmd)
            return (2 if "--od" in cmd else 0), "ok", ""
        act = nz.Actions(runner=runner)
        code, _ = act.restart({"id": "s1", "issue": "HOM-5", "name": "HOM-5 · docs · #3",
                               "reason": "quiet 40 min"})
        self.assertEqual(code, 0)
        self.assertEqual(calls[0][1:9], ["--model", "sonnet", "--issue", "HOM-5", "--domain", "docs",
                                         "--od", "dobry"])
        self.assertNotIn("--od", calls[1])
        self.assertIn("stalled (quiet 40 min)", calls[1][-1])
        self.assertEqual(nz.domain_of("odd name"), "impl")
        self.assertEqual(nz.restart_model("impl"), "opus")

    def test_uncertain_uses_opus_with_log_and_leave_snoozes(self):
        ss = FULL[:3] + [sess("s1", "uncertain", "HOM-5 · impl · #1")]
        st = state()
        m = Model({"sessions": [{"id": "s1", "action": "leave"}]})
        nz.tick(ss, FakeLinear(), st, FakeActs(check=7), NOW, m)
        self.assertEqual(m.calls[0][1], "opus")
        self.assertIn("log of s1", m.calls[0][0])
        self.assertIn("s1", st.d["snooze"])
        # next tick within the snooze: no model
        nz.tick(ss, FakeLinear(), st, FakeActs(check=7), NOW + dt.timedelta(minutes=20), NoModel())

    def test_free_slot_starts_candidate_and_skips_rest(self):
        st = state()
        lin = FakeLinear(open_=[iss(1), iss(20), iss(21), iss(22, labels=[nz.WAIT_LABEL])])
        m = Model({"start": [{"issue": "HOM-20", "model": "sonnet", "domain": "docs", "prompt": "Do it."}],
                   "skip": [{"issue": "HOM-21", "reason": "waits on merge"}], "summary": "start HOM-20"})
        acts = FakeActs()
        rec = nz.tick(FULL[:3], lin, st, acts, NOW, m)
        prompt = m.calls[0][0]
        self.assertIn("HOM-20", prompt)
        self.assertNotIn("HOM-22", prompt)        # waiting label
        self.assertNotIn("- HOM-1 ", prompt)      # live
        self.assertEqual(acts.started, ["HOM-20"])
        self.assertEqual(rec["started"], ["HOM-20 docs sonnet"])
        self.assertEqual(st.d["skip"]["HOM-21"]["upd"], "2026-11-17T10:00:00Z")
        # same Linear state next tick: HOM-20 now live, HOM-21 skipped → no model
        ss = FULL[:3] + [sess("n", "working", "HOM-20 · docs · #1")]
        nz.tick(ss, lin, st, FakeActs(), NOW, NoModel())
        # skip expires after SKIP_H even without an update
        m3 = Model({"skip": [{"issue": "HOM-21", "reason": "still waits"}]})
        nz.tick(ss[:3], lin, st, FakeActs(), NOW + dt.timedelta(hours=13), m3)
        self.assertEqual(len(m3.calls), 1)
        # HOM-21 updated → candidate again
        lin._open[2] = iss(21, upd="2026-11-17T11:00:00Z")
        m2 = Model({"skip": [{"issue": "HOM-21", "reason": "still waits"}]})
        nz.tick(FULL[:3], lin, st, FakeActs(), NOW, m2)
        self.assertEqual(len(m2.calls), 1)

    def test_start_limited_to_free_slots_and_candidates(self):
        lin = FakeLinear(open_=[iss(20), iss(21)])
        m = Model({"start": [{"issue": "HOM-20", "model": "opus", "domain": "impl", "prompt": "a"},
                             {"issue": "HOM-21", "model": "opus", "domain": "impl", "prompt": "b"},
                             {"issue": "HOM-99", "model": "opus", "domain": "impl", "prompt": "c"}]})
        acts = FakeActs()
        nz.tick(FULL[:3], lin, state(), acts, NOW, m)
        self.assertEqual(acts.started, ["HOM-20"])

    def test_exit7_stops_starting_exit8_skips(self):
        lin = FakeLinear(open_=[iss(20), iss(21), iss(22)])
        st = state()
        m = Model({"start": [{"issue": f"HOM-{n}", "model": "sonnet", "domain": "ops", "prompt": "x"}
                             for n in (20, 21, 22)]})
        acts = FakeActs(start_codes={"HOM-20": 8, "HOM-21": 7})
        rec = nz.tick(FULL[:1], lin, st, acts, NOW, m)
        self.assertEqual(acts.started, ["HOM-20", "HOM-21"])
        self.assertIn("HOM-20", st.d["skip"])
        self.assertNotIn("HOM-21", st.d["skip"])
        self.assertEqual(rec["started"], [])

    def test_queue_first_and_removed_after_start(self):
        st = state()
        st.d["kolejka"] = [{"issue": "HOM-50", "prompt": "deploy after merge"}]
        lin = FakeLinear(open_=[iss(20, upd="2026-11-17T11:00:00Z"), iss(50)])
        m = Model({"start": [{"issue": "HOM-50", "model": "sonnet", "domain": "deploy", "prompt": "x"}]})
        nz.tick(FULL[:3], lin, st, FakeActs(), NOW, m)
        self.assertLess(m.calls[0][0].index("HOM-50"), m.calls[0][0].index("HOM-20"))
        self.assertIn("deploy after merge", m.calls[0][0])
        self.assertEqual(st.d["kolejka"], [])

    def test_skipped_queue_item_waits(self):
        st = state()
        st.d["kolejka"] = [{"issue": "HOM-50", "prompt": ""}]
        lin = FakeLinear(open_=[iss(50)])
        nz.tick(FULL[:3], lin, st, FakeActs(), NOW, Model({"skip": [{"issue": "HOM-50", "reason": "r"}]}))
        nz.tick(FULL[:3], lin, st, FakeActs(), NOW + dt.timedelta(hours=1), NoModel())
        self.assertEqual(st.d["kolejka"][0]["issue"], "HOM-50")

    def test_closed_queue_item_dropped_and_unknown_upd_skip_holds(self):
        st = state()
        st.d["kolejka"] = [{"issue": "HOM-60", "prompt": ""}]
        lin = FakeLinear(open_=[iss(61)])
        lin.details = lambda issue: (_ for _ in ()).throw(RuntimeError("boom"))
        m = Model({"skip": [{"issue": "HOM-61", "reason": "r"}]})
        nz.tick(FULL[:3], lin, st, FakeActs(), NOW, m)
        self.assertEqual(st.d["kolejka"], [])                 # HOM-60 not open any more
        self.assertIsNone(st.d["skip"]["HOM-61"]["upd"])      # details failed
        nz.tick(FULL[:3], lin, st, FakeActs(), NOW + dt.timedelta(hours=1), NoModel())

    def test_model_error_is_logged(self):
        def bad(prompt, model):
            raise ValueError("no JSON object in the reply")
        rec = nz.tick(FULL[:3], FakeLinear(open_=[iss(20)]), state(), FakeActs(), NOW, bad)
        self.assertIn("model:", rec["notes"][0])

    def test_unparked_asking_owner_holds_slot(self):
        ss = FULL[:3] + [sess("a1", "asking-owner", "HOM-8 · impl · #2")]
        m = Model({"sessions": [{"id": "a1", "action": "leave"}]})
        nz.tick(ss, FakeLinear(open_=[iss(20)]), state(), FakeActs(), NOW, m)
        self.assertIn("Free slots: 0", m.calls[0][0])
        self.assertNotIn("HOM-20", m.calls[0][0])

    def test_check_not_ok_no_candidates(self):
        rec = nz.tick(FULL[:2], FakeLinear(open_=[iss(20)]), state(), FakeActs(check=4), NOW, NoModel())
        self.assertIn("exit 4", rec["notes"][0])


class WaitTest(unittest.TestCase):
    """HOM-441: owner answers in the ledger and the wait report."""

    def setUp(self):
        try:
            os.remove(os.environ["ZDARZENIA_PLIK"])
        except FileNotFoundError:
            pass

    def answered(self):
        return [e for e in ledger_events() if e["type"] == nz.ANSWERED]

    def test_label_seen_then_removed_writes_one_event(self):
        st = state()
        lin = FakeLinear(waiting={"HOM-5": "2026-11-17T09:00:00Z", "HOM-6": None})
        nz.tick(FULL, lin, st, FakeActs(), NOW, NoModel())
        self.assertEqual(st.d["czeka"], {"HOM-5": "2026-11-17T09:00:00Z",
                                         "HOM-6": "2026-11-17T12:00:00Z"})
        self.assertEqual(self.answered(), [])
        later = NOW + dt.timedelta(hours=2)
        lin = FakeLinear(waiting={"HOM-6": None}, status={"HOM-5": "label"})
        rec = nz.tick(FULL, lin, st, FakeActs(), later, NoModel())
        got = self.answered()
        self.assertEqual(len(got), 1)
        self.assertEqual((got[0]["issue"], got[0]["source"], got[0]["data"]),
                         ("HOM-5", "nadzorca", {"how": "label", "since": "2026-11-17T09:00:00Z",
                                                "waited_min": 300}))
        self.assertEqual(rec["answered"], ["HOM-5 (label, 300 min)"])
        self.assertEqual(st.d["czeka"], {"HOM-6": "2026-11-17T12:00:00Z"})
        nz.tick(FULL, lin, st, FakeActs(), later, NoModel())   # no repeat
        self.assertEqual(len(self.answered()), 1)

    def test_closed_issue_and_unknown_status(self):
        st = state()
        st.d["czeka"] = {"HOM-7": "2026-11-17T11:00:00Z", "HOM-8": "2026-11-17T11:00:00Z"}
        nz.tick(FULL, FakeLinear(status={"HOM-7": "closed"}), st, FakeActs(), NOW, NoModel())
        self.assertEqual([(e["issue"], e["data"]["how"]) for e in self.answered()],
                         [("HOM-7", "closed")])
        self.assertEqual(list(st.d["czeka"]), ["HOM-8"])   # still labelled: keeps waiting

    def test_linear_error_keeps_state_and_dry_run_writes_nothing(self):
        st = state()
        st.d["czeka"] = {"HOM-7": "2026-11-17T11:00:00Z"}
        rec = nz.tick(FULL, FakeLinear(waiting=RuntimeError("down")), st, FakeActs(), NOW,
                      NoModel())
        self.assertEqual(st.d["czeka"], {"HOM-7": "2026-11-17T11:00:00Z"})
        self.assertTrue(any(n.startswith("czekanie:") for n in rec["notes"]))
        acts = FakeActs()
        acts.dry = True
        nz.tick(FULL, FakeLinear(status={"HOM-7": "label"}), st, acts, NOW, NoModel())
        self.assertEqual(self.answered(), [])

    def test_report_median_longest_and_now(self):
        def ev(issue, w):
            return {"type": nz.ANSWERED, "issue": issue, "ts": "2026-11-16T10:00:00+01:00",
                    "data": {"waited_min": w}}
        events = [ev("HOM-1", 30), ev("HOM-2", 600), ev("HOM-3", 90),
                  dict(ev("HOM-4", 99999), ts="2026-09-01T10:00:00+02:00")]
        line = nz.wait_report(events, {"HOM-9": "2026-11-15T12:00:00Z"}, NOW, 30)
        self.assertEqual(line, "czekanie na właściciela (30 dni): odpowiedzi 3, mediana 1,5 h, "
                               "najdłużej 10,0 h (HOM-2); czeka teraz 1, najdłużej 2,0 dni (HOM-9)")
        self.assertEqual(nz.wait_report([], {}, NOW, 30),
                         "czekanie na właściciela (30 dni): brak odpowiedzi")


class PaceActs(FakeActs):
    def __init__(self, pace, **kw):
        super().__init__(**kw)
        self._pace = pace

    def tempo(self):
        if isinstance(self._pace, Exception):
            raise self._pace
        return self._pace


def pace(n, tanie=False, okno="tydzien"):
    return {"sloty": n, "max": nz.PAR, "okno": okno, "tanie": tanie, "powod": f"{okno}: test",
            "okna": {okno: {"pct": 50, "reset": None, "h": 10.0, "zapas": 40, "sloty": n}}}


class PaceTest(unittest.TestCase):
    """HOM-383: free slots follow the limit windows; a changed decision goes to the ledger."""

    def setUp(self):
        try:
            os.remove(os.environ["ZDARZENIA_PLIK"])
        except FileNotFoundError:
            pass

    def starts(self):
        return Model({"start": [{"issue": f"HOM-{n}", "model": "sonnet", "domain": "ops",
                                 "prompt": "x"} for n in (20, 21, 22)]})

    def lin(self):
        return FakeLinear(open_=[iss(20), iss(21), iss(22)])

    def test_slots_from_pace(self):
        acts = PaceActs(pace(3))
        rec = nz.tick(FULL[:1], self.lin(), state(), acts, NOW, self.starts())
        self.assertEqual(acts.started, ["HOM-20", "HOM-21"])          # 3 slots, 1 live
        self.assertEqual(rec["tempo"]["sloty"], 3)
        self.assertIn("tempo: 3/", nz.line(rec))

    def test_no_slots_no_check_no_model(self):
        acts = PaceActs(pace(1))
        rec = nz.tick(FULL[:2], self.lin(), state(), acts, NOW, NoModel())
        self.assertEqual((acts.started, rec["summary"]), ([], "bez zmian"))

    def test_low_capacity_tells_the_model_to_prefer_sonnet(self):
        m = self.starts()
        nz.tick([], self.lin(), state(), PaceActs(pace(1, tanie=True)), NOW, m)
        self.assertIn("prefer model sonnet", m.calls[0][0])
        m2 = self.starts()
        nz.tick([], self.lin(), state(), PaceActs(pace(4)), NOW, m2)
        self.assertNotIn("prefer model sonnet", m2.calls[0][0])

    def test_error_falls_back_to_par(self):
        acts = PaceActs(RuntimeError("no usage"))
        rec = nz.tick([], self.lin(), state(), acts, NOW, self.starts())
        self.assertEqual(len(acts.started), min(3, nz.PAR))
        self.assertTrue(any(n.startswith("tempo:") for n in rec["notes"]))

    def test_ledger_only_on_change_and_not_in_dry_run(self):
        st = state()
        for p in (pace(2), pace(2), pace(3), pace(3, okno="5h")):
            nz.tick(FULL[:4], self.lin(), st, PaceActs(p), NOW, NoModel())
        got = [e for e in ledger_events() if e["type"] == nz.PACE]
        self.assertEqual([(e["data"]["sloty"], e["data"]["okno"]) for e in got],
                         [(2, "tydzien"), (3, "tydzien"), (3, "5h")])
        self.assertEqual(got[0]["data"]["pct_tydzien"], 50)
        dry = PaceActs(pace(1))
        dry.dry = True
        st2 = state()
        nz.tick(FULL[:4], self.lin(), st2, dry, NOW, NoModel())
        self.assertEqual(len([e for e in ledger_events() if e["type"] == nz.PACE]), 3)
        self.assertNotIn("tempo", st2.d)


class MatrixTest(unittest.TestCase):
    """HOM-382: candidates only from executable rows; the script orders the starts."""

    def start(self, n):
        return {"issue": f"HOM-{n}", "model": "opus", "domain": "impl", "prompt": "x"}

    def test_not_executable_never_a_candidate(self):
        lin = FakeLinear(open_=[iss(20), iss(21)])
        acts = FakeActs(matrix={"HOM-21": row("HOM-21", executable=False)})
        m = Model({"start": [self.start(20), self.start(21)]})
        rec = nz.tick(FULL[:2], lin, state(), acts, NOW, m)
        self.assertNotIn("HOM-21", m.calls[0][0])
        self.assertEqual(acts.started, ["HOM-20"])
        self.assertEqual(rec["matrix"]["ready"], 0)  # AllReady holds only HOM-21 explicitly
        self.assertEqual(acts.matrix_logged, [1])

    def test_queue_item_not_executable_waits_in_queue(self):
        st = state()
        st.d["kolejka"] = [{"issue": "HOM-50", "prompt": ""}]
        acts = FakeActs(matrix={"HOM-50": row("HOM-50", executable=False)})
        nz.tick(FULL[:3], FakeLinear(open_=[iss(50)]), st, acts, NOW, NoModel())
        self.assertEqual(st.d["kolejka"][0]["issue"], "HOM-50")

    def test_matrix_error_fails_closed(self):
        acts = FakeActs(matrix={"boom": RuntimeError("Linear down")})
        rec = nz.tick(FULL[:2], FakeLinear(open_=[iss(20)]), state(), acts, NOW, NoModel())
        self.assertIn("macierz: Linear down", rec["notes"][0])
        self.assertEqual(acts.started, [])

    def test_priority_beats_model_order_model_breaks_ties(self):
        lin = FakeLinear(open_=[iss(20), iss(21), iss(22)])
        acts = FakeActs(matrix={"HOM-20": row("HOM-20", priority=4), "HOM-21": row("HOM-21", priority=2),
                                "HOM-22": row("HOM-22", priority=4)})
        m = Model({"start": [self.start(22), self.start(20), self.start(21)]})
        nz.tick([], lin, state(), acts, NOW, m)
        self.assertEqual(acts.started, ["HOM-21", "HOM-22", "HOM-20"])

    def test_queue_beats_priority(self):
        st = state()
        st.d["kolejka"] = [{"issue": "HOM-50", "prompt": ""}]
        acts = FakeActs(matrix={"HOM-20": row("HOM-20", priority=1)})
        m = Model({"start": [self.start(20), self.start(50)]})
        nz.tick(FULL[:3], FakeLinear(open_=[iss(20), iss(50)]), st, acts, NOW, m)
        self.assertEqual(acts.started, ["HOM-50"])

    def test_collision_between_starts_in_one_tick(self):
        lin = FakeLinear(open_=[iss(20), iss(21), iss(22)])
        acts = FakeActs(matrix={"HOM-20": row("HOM-20", paths=["deploy/homepage/**"]),
                                "HOM-21": row("HOM-21", paths=["deploy/homepage/config/services.yaml"]),
                                "HOM-22": row("HOM-22", paths=["docs/x.md"])})
        m = Model({"start": [self.start(20), self.start(21), self.start(22)]})
        rec = nz.tick(FULL[:2], lin, state(), acts, NOW, m)
        self.assertEqual(acts.started, ["HOM-20", "HOM-22"])
        self.assertTrue(any("HOM-21: kolejka" in n for n in rec["notes"]))

    def test_overlap_same_as_macierz(self):
        mac = os.path.join(HERE, "macierz")
        ld = importlib.machinery.SourceFileLoader("macierz_t", mac)
        mz = importlib.util.module_from_spec(importlib.util.spec_from_loader("macierz_t", ld))
        ld.exec_module(mz)
        paths = ["deploy/homepage/**", "deploy/homepage/config/services.yaml", "deploy/homepage",
                 "deploy/home/x", ".ai/platform/engine/pr-flow/kod/", ".ai/platform/engine/pr-flow/kod/macierz", "docs/*.md", "docs/a.md",
                 ".ai/okf/orca.md", "CLAUDE.md", "deploy/*/README.md", "deploy/smoke/README.md"]
        for a in paths:
            for b in paths:
                self.assertEqual(nz.overlap(a, b), mz.overlap(a, b), (a, b))


class ParseTest(unittest.TestCase):
    def test_parse_drops_invalid(self):
        r = nz.parse_reply('Sure:\n{"sessions":[{"id":"a","action":"kill"}],'
                           '"start":[{"issue":"HOM-1","model":"fable","domain":"impl","prompt":"x"},'
                           '{"issue":"HOM-2","model":"opus","domain":"impl","prompt":" "},'
                           '{"issue":"HOM-3","model":"opus","domain":"impl","prompt":"go"}],'
                           '"skip":[{"issue":"bad"}]}')
        self.assertEqual(r["sessions"], [])
        self.assertEqual([s["issue"] for s in r["start"]], ["HOM-3"])
        self.assertEqual(r["skip"], [])

    def test_parse_no_json(self):
        with self.assertRaises(ValueError):
            nz.parse_reply("nothing")

    def test_ask_model_command(self):
        seen = {}

        def runner(cmd, stdin=None, timeout=0):
            seen["cmd"] = cmd
            return 0, json.dumps({"result": '{"summary":"bez zmian"}', "total_cost_usd": 0.01}), ""
        reply, cost = nz.ask_model("p", "sonnet", runner)
        for flag in ("-p", "--strict-mcp-config", "--no-session-persistence", "--tools"):
            self.assertIn(flag, seen["cmd"])
        self.assertEqual(seen["cmd"][seen["cmd"].index("--model") + 1], "sonnet")
        self.assertEqual((reply["summary"], cost), ("bez zmian", 0.01))
        for cost in ({"total_cost_usd": None}, {}, {"total_cost_usd": True}, {"total_cost_usd": "abc"}):  # HOM-2010
            out = json.dumps(dict({"result": '{"summary":"x"}'}, **cost))
            self.assertIsNone(nz.ask_model("p", "sonnet", lambda *a, **k: (0, out, ""))[1])

    def test_affected_paths_before_start(self):  # HOM-393
        lin = FakeLinear(open_=[iss(20), iss(21)])
        m = Model({"start": [{"issue": f"HOM-{n}", "model": "sonnet", "domain": "impl", "prompt": "x"}
                             for n in (20, 21)]})
        acts = FakeActs()
        rec = nz.tick(FULL[:1], lin, state(), acts, NOW, m)
        self.assertEqual(acts.affected_calls, ["HOM-20", "HOM-21"])
        self.assertEqual(acts.started, ["HOM-20", "HOM-21"])   # an error does not stop the start
        self.assertEqual(rec["classes"], {"HOM-20": "C"})
        self.assertTrue(any("HOM-21: affected-paths: exit 3" in n for n in rec["notes"]))

    def test_affected_runs_script_with_log(self):  # HOM-393
        seen = []
        out = json.dumps({"issue": "HOM-1", "class": "B", "paths": [
            {"path": "deploy/x/**", "class": "B", "new": False, "source": ["text"]}]})

        def runner(cmd, stdin=None, timeout=0):
            seen.append(cmd)
            return 0, out, ""
        self.assertEqual(nz.Actions(runner=runner).affected("HOM-1"),
                         {"class": "B", "paths": ["deploy/x/**"]})
        self.assertEqual(seen[0][1:], [nz.AFFECTED, "HOM-1", "--json", "--log"])
        nz.Actions(runner=runner, dry=True).affected("HOM-1")
        self.assertNotIn("--log", seen[1])
        with self.assertRaises(RuntimeError):
            nz.Actions(runner=lambda c, stdin=None, timeout=0: (3, "", "boom")).affected("HOM-1")

    def test_start_appends_tail(self):
        seen = {}

        def runner(cmd, stdin=None, timeout=0):
            seen["cmd"] = cmd
            return 0, "ok", ""
        nz.Actions(runner=runner).start({"issue": "HOM-1", "model": "opus", "domain": "impl",
                                         "prompt": "Do X."})
        self.assertTrue(seen["cmd"][-1].startswith("Do X. Owner override 2026-11-14"))
        self.assertIn("--issue", seen["cmd"])

    def test_koszt(self):
        recs = [{"ts": "2026-11-17T10:00:00Z", "model": None},
                {"ts": "2026-11-17T10:20:00Z", "model": "sonnet", "cost_usd": 0.1},
                {"ts": "2026-11-17T10:40:00Z", "model": "opus", "cost_usd": 0.3, "dry_run": True},
                {"ts": "2026-11-01T10:00:00Z", "model": "opus", "cost_usd": 9}]
        out = nz.koszt(recs, 7, NOW)
        self.assertEqual(list(out), ["2026-11-17"])
        self.assertEqual(out["2026-11-17"][:2], [2, 1])
        self.assertAlmostEqual(out["2026-11-17"][2], 0.1)
        self.assertEqual(out["2026-11-17"][3], 0)
        recs += [{"ts": "2026-11-17T11:00:00Z", "model": "opus", "cost_usd": None},  # HOM-2010
                 {"ts": "2026-11-16T11:00:00Z", "model": "opus"}]
        out = nz.koszt(recs, 7, NOW)
        self.assertEqual((out["2026-11-17"][1], round(out["2026-11-17"][2], 2), out["2026-11-17"][3]), (2, 0.1, 1))
        with mock.patch.object(nz, "koszt", return_value=out), mock.patch.object(nz, "read_log", return_value=[]), \
                contextlib.redirect_stdout(io.StringIO()) as text:
            nz.cmd_koszt(mock.Mock(days=7))
        self.assertIn("unknown  calls without cost: 1", text.getvalue())
        self.assertIn("0.10 USD  calls without cost: 1", text.getvalue())


class QuarantineTest(unittest.TestCase):
    """HOM-392: an issue over budget is parked with the report, once."""

    def setUp(self):
        open(os.environ["ZDARZENIA_PLIK"], "w").close()

    def acts(self, matrix):
        a = FakeActs(matrix=matrix)
        a.budget_ask = lambda issue, events: f"**Dla właściciela**\nraport {issue}"
        return a

    def test_over_budget_parked_and_logged(self):
        m = {"HOM-5": {**row("HOM-5", executable=False), "reasons": [
                 {"rule": "budget", "detail": "9 przebiegów > 8"}]},
             "HOM-6": {**row("HOM-6", executable=False), "reasons": [
                 {"rule": "owner-wait", "detail": "etykieta"},
                 {"rule": "budget", "detail": "13 sesji > 12"}]}}
        acts = self.acts(m)
        rec = nz.tick(FULL[:3], FakeLinear(), state(), acts, NOW, NoModel())
        self.assertEqual(acts.parked, [("HOM-5", "**Dla właściciela**\nraport HOM-5")])
        self.assertEqual(rec["quarantined"], ["HOM-5"])
        self.assertIn("kwarantanna: 1", rec["summary"])
        e = [x for x in ledger_events() if x["type"] == "OWNER_ASKED"]
        self.assertEqual(len(e), 1)
        self.assertEqual((e[0]["issue"], e[0]["data"]["why"], e[0]["data"]["reasons"]),
                         ("HOM-5", "budget", ["9 przebiegów > 8"]))

    def test_dry_run_writes_nothing(self):
        acts = self.acts({"HOM-5": {**row("HOM-5", executable=False), "reasons": [
            {"rule": "budget", "detail": "x"}]}})
        acts.dry = True
        nz.tick(FULL[:3], FakeLinear(), state(), acts, NOW, NoModel())
        self.assertEqual(ledger_events(), [])

    def test_budget_ask_uses_macierz(self):
        import types
        a = nz.Actions(dry=True)
        self.assertIsNone(a.budget_ask("HOM-1", []))
        mz = types.SimpleNamespace(budget=lambda ev, i: {"n": len(ev)},
                                   over_budget=lambda b: ["x"] if b["n"] else [],
                                   budget_report=lambda i, b, o: f"ask {i} {o}")
        a._macierz = mz
        self.assertIsNone(a.budget_ask("HOM-1", []))
        self.assertEqual(a.budget_ask("HOM-1", [{}]), "ask HOM-1 ['x']")


class ParkRealLinearTest(unittest.TestCase):
    """HOM-808: park() with the real .ai/platform/engine/pr-flow/kod/linear module, only gql stubbed."""

    def test_park_writes_comment_and_label(self):
        repo_linear = os.path.join(HERE, "linear")
        with mock.patch.object(nz, "LINEAR", repo_linear):
            lin = nz.load_linear()
        self.assertEqual(lin.ROLA, "Nadzorca")  # HOM-623 A2: set in the module, not in the environment
        self.assertNotIn("LINEAR_ROLA", os.environ)  # a session it starts signs as „Sesja”
        calls = []
        issue = {"identifier": "HOM-8", "title": "t", "url": "u", "priority": 0,
                 "updatedAt": "", "state": {"name": "Todo", "type": "unstarted"},
                 "labels": {"nodes": [{"name": nz.WAIT_LABEL, "parent": None}]},
                 "project": None, "assignee": None, "parent": None, "dueDate": None}
        team = {"id": "team-1", "states": {"nodes": []},
                "labels": {"nodes": [{"id": "lab-wait", "name": nz.WAIT_LABEL, "parent": None},
                                     {"id": "lab-bug", "name": "Bug", "parent": None}]}}

        def fake_gql(query, variables=None):
            calls.append((query, variables))
            if "commentCreate" in query:
                return {"commentCreate": {"success": True, "comment": {"url": "u"}}}
            if "issueUpdate" in query:
                return {"issueUpdate": {"success": True, "issue": issue}}
            if "team(" in query:
                return {"team": team}
            if "issue(id: $id) { id" in query:
                return {"issue": {"id": "uuid-" + variables["id"]}}
            raise AssertionError("unexpected query: " + query)

        lin.gql = fake_gql  # the only stub: label and issue lookups run for real
        acts = nz.Actions(lin, runner=lambda cmd, **kw: (0, "", ""))
        with contextlib.redirect_stdout(io.StringIO()):
            note = acts.park("HOM-8", "**Dla właściciela**\nask")
        self.assertEqual(note, "")
        comment = [v for q, v in calls if "commentCreate" in q]
        update = [v for q, v in calls if "issueUpdate" in q]
        self.assertEqual(comment[0]["i"], {"issueId": "uuid-HOM-8", "body": "**Dla właściciela**\nask"})
        self.assertEqual(update[0]["id"], "HOM-8")
        self.assertEqual(update[0]["i"]["addedLabelIds"], ["lab-wait"])


if __name__ == "__main__":
    unittest.main()
