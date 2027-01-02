#!/usr/bin/env python3
"""Tests for pr-powiadomienia (HOM-351). Run: python3 .ai/platform/engine/pr-flow/kod/test_pr_powiadomienia.py"""
import datetime as dt
import importlib.machinery
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
import unittest.mock

HERE = os.path.dirname(os.path.abspath(__file__))
loader = importlib.machinery.SourceFileLoader("pr_pow", os.path.join(HERE, "pr-powiadomienia"))
spec = importlib.util.spec_from_loader("pr_pow", loader)
pp = importlib.util.module_from_spec(spec)
loader.exec_module(pp)
# HOM-823: never the host's /etc/default/merge-guard; every test gets its own empty file
_MG_DIR = tempfile.TemporaryDirectory()
pp.MERGE_GUARD_ENV = os.path.join(_MG_DIR.name, "merge-guard")
open(pp.MERGE_GUARD_ENV, "w").close()

NOW = 1_800_000_000
MAIN = "m" * 40
ME = {"login": "pawellinkshell"}
BOT = {"login": "app/renovate"}


def pr(n, mergeable="MERGEABLE", sha="h" * 40, who=ME, draft=False, branch=None):
    return {"number": n, "title": "Zmiana (HOM-%d)" % n, "headRefName": branch or "hom-%d" % n,
            "headRefOid": sha, "mergeable": mergeable, "author": who, "isDraft": draft,
            "url": "https://github.com/o/r/pull/%d" % n}


def run(sha, concl, status="completed", at="2026-11-17T10:00:00Z"):
    return {"headSha": sha, "status": status, "conclusion": concl, "createdAt": at}


class Ci(unittest.TestCase):
    def test_newest_finished_run_decides(self):
        runs = [run("a", "failure", at="1"), run("a", "success", at="2")]
        self.assertEqual(pp.ci_state(runs, "a"), "green")
        self.assertEqual(pp.ci_state(list(reversed(runs))[:1] + [run("a", "failure", at="3")], "a"), "red")

    def test_running_or_missing_is_not_judged(self):
        self.assertIsNone(pp.ci_state([run("a", "", status="in_progress")], "a"))
        self.assertIsNone(pp.ci_state([], "a"))
        self.assertIsNone(pp.ci_state([run("a", "cancelled")], "a"))


class Pending(unittest.TestCase):
    def keys(self, state, merged=(), open_prs=(), runs=(), hb=None, fixed=(), ws=None):
        return [i["key"] for i in pp.pending(state, list(merged), list(open_prs), list(runs), MAIN,
                                             ws or {}, hb or {}, NOW, fixed)]

    def test_old_merges_not_news(self):
        # HOM-1204 A2: a backlog queued while the webhook file was missing must not flood the phone
        def m(n, h):
            p = pr(n)
            p["mergedAt"] = dt.datetime.fromtimestamp(NOW - h * 3600, dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
            return p
        self.assertEqual(self.keys({"merged": []}, [m(1, 30), m(2, 2), pr(3)]), ["merged:2", "merged:3"])

    def test_merged_once_renovate_skipped(self):
        st = {"merged": [1]}
        merged = [pr(1), pr(2), pr(3, who=BOT)]
        self.assertEqual(self.keys(st, merged), ["merged:2"])
        st = pp.record(st, pp.pending(st, merged, [], [], MAIN, {}, {}, NOW), set())
        self.assertEqual(self.keys(st, merged), [])

    def test_conflict_once_per_main(self):
        prs = [pr(5, "CONFLICTING")]
        items = pp.pending({}, [], prs, [], MAIN, {}, {}, NOW)
        self.assertEqual([i["key"] for i in items], ["konflikt:5:" + MAIN])
        st = pp.record({}, items, {5})
        self.assertEqual(self.keys(st, open_prs=prs), [])
        self.assertEqual(pp.pending(st, [], prs, [], "n" * 40, {}, {}, NOW)[0]["kind"], "konflikt")

    def test_red_ci_alone_sends_nothing_gave_up_once(self):
        prs = [pr(6, sha="a")]
        runs = [run("a", "failure")]
        self.assertEqual(self.keys({}, open_prs=prs, runs=runs), [])  # goes to an agent instead
        st = {"cifix": {"6": {"gave_up": "a", "attempts": 3}}}
        items = pp.pending(st, [], prs, runs, MAIN, {}, {}, NOW)
        self.assertEqual([i["key"] for i in items], ["poddanie:6:a"])
        self.assertIn("HOM-6", items[0]["message"])
        st = pp.record(st, items, {6})
        self.assertEqual(self.keys(st, open_prs=prs, runs=runs), [])

    def test_ready_after_pass_once_per_sha(self):
        prs = [pr(6, sha="a")]
        runs = [run("a", "success")]
        old = {(6, "a"): NOW - pp.READY_AFTER_MIN * 60}
        items = pp.pending({}, [], prs, runs, MAIN, {}, {}, NOW, passes=old)
        self.assertEqual([i["key"] for i in items], ["gotowy:6:a"])
        st = pp.record({}, items, {6})
        self.assertEqual(pp.pending(st, [], prs, runs, MAIN, {}, {}, NOW, passes=old), [])
        fresh = {(6, "a"): NOW - 60}  # automerge may still take it
        self.assertEqual(pp.pending({}, [], prs, runs, MAIN, {}, {}, NOW, passes=fresh), [])
        for p, r in ((pr(6, "CONFLICTING", sha="a"), runs), (pr(6, sha="a", draft=True), runs),
                     (pr(6, sha="a"), [run("a", "failure")]), (pr(6, sha="b"), runs)):
            items = pp.pending({}, [], [p], r, MAIN, {}, {}, NOW, passes=old)
            self.assertNotIn("gotowy", [i["kind"] for i in items])

    def test_fixed_replaces_conflict_and_suppresses_it(self):
        prs = [pr(7, "CONFLICTING")]
        items = pp.pending({}, [], prs, [], MAIN, {}, {}, NOW, fixed=[7])
        self.assertEqual([i["kind"] for i in items], ["naprawiono"])
        st = pp.record({}, items, {7})
        self.assertEqual(self.keys(st, open_prs=prs), [])

    def test_record_forgets_closed_prs(self):
        st = pp.record({"open": {"8": {"ci": "a"}, "9": {"ci": "b"}}}, [], {9})
        self.assertEqual(list(st["open"]), ["9"])

    def test_conflict_note(self):
        p = pr(5, "CONFLICTING")
        self.assertIn("Renovate", pp.conflict_note(pr(5, who=BOT), {}, {}, NOW))
        self.assertIn("Sesja na tej", pp.conflict_note(p, {}, {"hom-5": {"ts": NOW}}, NOW))
        ws = {"main": MAIN, "handoffs": {"5": {"main": MAIN, "ok": True}}}
        self.assertIn("Uruchomiono", pp.conflict_note(p, ws, {}, NOW))


class Batches(unittest.TestCase):
    def test_single_and_summary(self):
        items = pp.pending({"merged": []}, [pr(n) for n in range(1, 3)], [], [], MAIN, {}, {}, NOW)
        self.assertEqual(len(pp.batches(items)), 2)
        items = pp.pending({"merged": []}, [pr(n) for n in range(1, 6)], [], [], MAIN, {}, {}, NOW)
        b = pp.batches(items)
        self.assertEqual(len(b), 1)
        self.assertEqual(len(b[0][0]), 5)
        self.assertIn("scalone: 5", b[0][1]["title"])
        self.assertTrue(b[0][1]["url"].endswith("/pulls"))


class Autofix(unittest.TestCase):
    def test_candidates(self):
        prs = [pr(1, "CONFLICTING"), pr(2, "CONFLICTING", who=BOT), pr(3), pr(4, "CONFLICTING"),
               pr(5, "CONFLICTING")]
        st = {"autofix": {"4": {"main": MAIN}}}
        hb = {"hom-5": {"ts": NOW}}
        self.assertEqual([p["number"] for p in pp.autofix_candidates(st, prs, MAIN, hb, NOW)], [1])

    def test_hold_is_not_merged_but_still_noticed(self):
        # HOM-2207 A1: a conflicting PR labelled `hold` gets no auto-merge; its conflict notice stays
        p = dict(pr(7, "CONFLICTING"), labels=[{"name": "klasa:B"}, {"name": "hold"}])
        self.assertEqual(pp.autofix_candidates({}, [p], MAIN, {}, NOW), [])
        items = pp.pending({"merged": []}, [], [p], [], MAIN, {}, {}, NOW)
        self.assertEqual([i["key"] for i in items], ["konflikt:7:" + MAIN])
        self.assertIn("hold", items[0]["message"])
        self.assertNotIn("ponowienie", items[0]["message"])
        other = dict(p, labels=[{"name": "klasa:B"}])
        self.assertEqual(pp.autofix_candidates({}, [other], MAIN, {}, NOW), [other])

    def test_main_reads_only_pull_request_runs(self):
        # HOM-2275: a red or hanging push run of branch-checks.yml is not CI of the PR
        asked = []

        def fake(args):
            asked.append(args)
            if args[0] == "run":
                raise RuntimeError("stop after the run list")
            return []
        fake_git = unittest.mock.Mock(return_value=unittest.mock.Mock(stdout=MAIN + "\tx\n"))
        with unittest.mock.patch.object(pp, "gh_json", side_effect=fake), \
                unittest.mock.patch.object(pp, "git", fake_git), \
                unittest.mock.patch.object(pp, "load_pr_watch", side_effect=RuntimeError), \
                unittest.mock.patch.object(pp, "log"):
            self.assertEqual(pp.main(["pr-powiadomienia", "--proba"]), 1)
        self.assertEqual(asked[-1][:4], ["run", "list", "--event", "pull_request"])

    def test_main_asks_github_for_labels(self):
        # HOM-2207 A1: without `labels` in the query the hold check would never see the label
        asked = []

        def fake(args):
            asked.append(args)
            if "open" in args:
                raise RuntimeError("stop after the open PR list")
            return []
        fake_git = unittest.mock.Mock(return_value=unittest.mock.Mock(stdout=MAIN + "\tx\n"))
        with unittest.mock.patch.object(pp, "gh_json", side_effect=fake), \
                unittest.mock.patch.object(pp, "git", fake_git), \
                unittest.mock.patch.object(pp, "load_pr_watch", side_effect=RuntimeError), \
                unittest.mock.patch.object(pp, "log"):
            self.assertEqual(pp.main(["pr-powiadomienia", "--proba"]), 1)
        self.assertIn("labels", asked[-1][asked[-1].index("--json") + 1].split(","))


def red(sha, rid=11):
    return dict(run(sha, "failure"), databaseId=rid)


class CiPlan(unittest.TestCase):
    def actions(self, st, prs, runs, hb=None, now=NOW):
        return [(p["number"], a) for p, a in pp.ci_plan(st, prs, runs, hb or {}, now)]

    def test_who_gets_what(self):
        prs = [pr(1, sha="a"), pr(2, sha="b", draft=True), pr(3, sha="c", who=BOT), pr(4, sha="d"),
               pr(5, sha="e")]
        runs = [red("a"), red("b"), red("c"), run("d", "success"), red("e")]
        hb = {"hom-5": {"ts": NOW - 60}}
        self.assertEqual(self.actions({}, prs, runs, hb), [(1, "handoff"), (5, "note")])
        st = {"cifix": {"5": {"noted": "e"}}}
        self.assertEqual(self.actions(st, prs, runs, hb), [(1, "handoff")])  # noted once per SHA

    def test_once_per_sha_retry_stale_and_limit(self):
        prs, runs = [pr(1, sha="a")], [red("a")]
        st = {"cifix": {"1": {"sha": "a", "ts": NOW - 60, "ok": True, "attempts": 1}}}
        self.assertEqual(self.actions(st, prs, runs), [])
        stale = NOW + pp.CIFIX_STALE_H * 3600
        self.assertEqual(self.actions(st, prs, runs, now=stale), [(1, "handoff")])
        st["cifix"]["1"].update(ok=False)  # refused: retried after CIFIX_RETRY_MIN
        self.assertEqual(self.actions(st, prs, runs), [])
        self.assertEqual(self.actions(st, prs, runs, now=NOW + pp.CIFIX_RETRY_MIN * 60), [(1, "handoff")])
        st = {"cifix": {"1": {"sha": "z", "ok": True, "attempts": pp.AUTOFIX_MAX}}}
        self.assertEqual(self.actions(st, prs, runs), [(1, "give_up")])
        st["cifix"]["1"]["gave_up"] = "a"
        self.assertEqual(self.actions(st, prs, runs), [])
        no_issue = dict(pr(2, sha="a"), title="Bez numeru")
        self.assertEqual(self.actions({}, [no_issue], runs), [(2, "give_up")])

    def test_trim_log(self):
        text = "\n".join("build\tstep\t2026-11-19T10:00:%02d.1234567Z \x1b[31mline %d\x1b[0m" % (i % 60, i)
                         for i in range(200))
        out = pp.trim_log(text)
        self.assertEqual(out.splitlines()[-1], "line 199")
        self.assertEqual(len(out.splitlines()), pp.LOG_LINES)
        self.assertNotIn("\x1b", out)
        self.assertNotIn("2026-11-19T", out)
        self.assertLessEqual(len(pp.trim_log("x" * 9000)), pp.LOG_CHARS)

    def test_owner_ask_shape(self):
        ask = pp.owner_ask(pr(4), {"attempts": 3})
        for part in ("**Dla właściciela**", "**Co:**", "**Po co:**", "**Kroki:**", "1. ",
                     "**Jak sprawdzić:**", "**Co agent zrobi potem:**", "https://github.com/o/r/pull/4"):
            self.assertIn(part, ask)
        self.assertNotIn("docs/", ask)
        inbox = os.path.join(HERE, "owner-inbox")
        r = subprocess.run([sys.executable, inbox, "check", "-"], input=ask, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_review_passes(self):
        with tempfile.NamedTemporaryFile("w", suffix=".jsonl", delete=False) as f:
            f.write('{"type": "REVIEW_PASS", "ts": "2026-11-19T10:00:00+01:00", "data": {"pr": 7, "sha": "s"}}\n')
            f.write('{"type": "REVIEW_PASS", "ts": "2026-11-19T11:00:00+01:00", "data": {"pr": 7, "sha": "s"}}\n')
            f.write('{"type": "REVIEW_FAIL", "ts": "2026-11-19T10:00:00+01:00", "data": {"pr": 8, "sha": "t"}}\n')
            f.write("garbage\n")
        try:
            passes = pp.review_passes(f.name)
        finally:
            os.remove(f.name)
        self.assertEqual(list(passes), [(7, "s")])
        self.assertEqual(passes[(7, "s")], dt.datetime(2026, 11, 19, 9, tzinfo=dt.timezone.utc).timestamp())


def merged_pr(n, minutes_ago, body="Opis.\n\nCloses HOM-%d", sha=None):
    at = dt.datetime.fromtimestamp(NOW - minutes_ago * 60, dt.timezone.utc)
    return {"number": n, "title": "T", "author": ME, "url": "",
            "body": body % n if "%d" in body else body,
            "headRefOid": sha or ("%d" % n) * 3, "mergedAt": at.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "mergedBy": ME}


class OwnerMerges(unittest.TestCase):
    """HOM-494: owner merges in GitHub become PR_MERGED in the ledger."""

    def test_window_known_and_closes(self):
        merged = [merged_pr(1, 30), merged_pr(2, 5), merged_pr(3, 7 * 60), merged_pr(4, 30, body="bez"),
                  merged_pr(5, 30)]
        got = pp.merges_to_record(merged, {(5, "555")}, NOW)
        self.assertEqual([(p["number"], i) for p, i in got], [(1, "HOM-1")])

    def test_record_writes_pr_sha_and_who(self):
        calls = []
        done = pp.record_merges([merged_pr(9, 20)], NOW, known=set(),
                                write=lambda *a, **k: calls.append((a, k)) or True)
        self.assertEqual(done, [9])
        (a, k), = calls
        self.assertEqual(a, ("PR_MERGED", "HOM-9"))
        self.assertEqual((k["pr"], k["sha"], k["merged_by"]), (9, "999", "pawellinkshell"))
        self.assertEqual(k["przyczyna"], "REVIEW_PASS pr=9 sha=999")

    def test_ledger_merges(self):
        with tempfile.NamedTemporaryFile("w", suffix=".jsonl", delete=False) as f:
            f.write('{"type": "PR_MERGED", "data": {"pr": 7, "sha": "s"}}\n')
            f.write('{"type": "PR_MERGED", "data": {"pr": 8}}\n')
            f.write('{"type": "REVIEW_PASS", "data": {"pr": 9, "sha": "t"}}\nnope\n')
        try:
            self.assertEqual(pp.ledger_merges(f.name), {(7, "s")})
        finally:
            os.remove(f.name)

    def test_real_ledger_once_per_pr(self):
        """Through .ai/platform/engine/ledger/kod/zdarzenie: an automerge event blocks a second one; two runs write once."""
        zd = os.path.normpath(os.path.join(HERE, "..", "..", "ledger", "kod", "zdarzenie"))
        d = tempfile.mkdtemp()
        led = os.path.join(d, "z.jsonl")
        env = dict(os.environ, ZDARZENIA_PLIK=led)
        old = (pp.ZDARZENIE, pp.LEDGER, os.environ.get("ZDARZENIA_PLIK"))
        try:
            subprocess.run([sys.executable, zd, "dodaj", "PR_MERGED", "--issue", "HOM-1", "--source",
                            "automerge", "pr=1", "sha=111"], env=env, check=True, capture_output=True)
            pp.ZDARZENIE, pp.LEDGER = zd, led
            os.environ["ZDARZENIA_PLIK"] = led
            merged = [merged_pr(1, 20), merged_pr(2, 20)]
            self.assertEqual(pp.record_merges(merged, NOW), [2])
            self.assertEqual(pp.record_merges(merged, NOW), [])
            with open(led, encoding="utf-8") as f:
                events = [json.loads(x) for x in f]
            self.assertEqual([(e["source"], e["data"]["pr"], e["klucz"]) for e in events],
                             [("automerge", 1, "PR_MERGED:pr=1:sha=111"),
                              ("pr-powiadomienia", 2, "PR_MERGED:pr=2:sha=222")])
        finally:
            pp.ZDARZENIE, pp.LEDGER = old[0], old[1]
            if old[2] is None:
                os.environ.pop("ZDARZENIA_PLIK", None)
            else:
                os.environ["ZDARZENIA_PLIK"] = old[2]
            shutil.rmtree(d)


class CiFix(unittest.TestCase):
    """ci_fix with fake handoff, linear and zdarzenie scripts."""

    def setUp(self):
        self.d = tempfile.mkdtemp()
        self.calls = os.path.join(self.d, "calls")
        for name, rc in (("handoff", "${HANDOFF_RC:-0}"), ("linear", "0"), ("zdarzenie", "0"), ("gh", "0")):
            path = os.path.join(self.d, name)
            with open(path, "w") as f:
                f.write('#!/bin/sh\necho "%s $*${LINEAR_ROLA:+ rola=$LINEAR_ROLA}" >> %s\n[ "%s" = gh ] && printf "j\\ts\\t2026-11-19T10:00:00Z boom\\n"\nexit %s\n'
                        % (name, self.calls, name, rc))
            os.chmod(path, 0o755)
        self.saved = (pp.LINEAR, pp.ZDARZENIE, pp.GH, pp.STATE_DIR, pp.REPO)
        pp.LINEAR, pp.GH, pp.STATE_DIR = os.path.join(self.d, "linear"), os.path.join(self.d, "gh"), self.d
        pp.REPO = self.d  # HOM-731: subprocess cwd; ~/homelab is missing on the laptop and in CT 104
        pp.ZDARZENIE = os.path.join(self.d, "zdarzenie")
        self.notes = os.path.join(self.d, "ci-notes.json")

    def tearDown(self):
        pp.LINEAR, pp.ZDARZENIE, pp.GH, pp.STATE_DIR, pp.REPO = self.saved
        shutil.rmtree(self.d)

    def lines(self, who):
        with open(self.calls) as f:
            return [line for line in f.read().splitlines() if line.startswith(who + " ")]

    def fix(self, st, prs, runs, hb=None, now=NOW):
        # zdarzenie is called as `python3 ZDARZENIE ...`: run the fake through sh instead
        orig = pp.sys.executable
        pp.sys.executable = "/bin/sh"
        try:
            return pp.ci_fix(st, prs, runs, hb or {}, now, os.path.join(self.d, "handoff"), self.notes)
        finally:
            pp.sys.executable = orig

    def test_three_attempts_then_owner(self):
        st, sha = {}, iter("abcd")
        for attempt in (1, 2, 3):
            s = next(sha)
            did = self.fix(st, [pr(9, sha=s)], [red(s)])
            self.assertEqual(did, {"9": "handoff:0"})
            self.assertEqual(st["cifix"]["9"]["attempts"], attempt)
            self.assertEqual(self.fix(st, [pr(9, sha=s)], [red(s)]), {})  # once per head SHA
        h = self.lines("handoff")
        self.assertEqual(len(h), 3)
        self.assertIn("--model sonnet --issue HOM-9 --domain ci CI is red on PR #9", h[0])
        self.assertIn("attempt 3 of 3", h[2])
        with open(self.calls) as f:
            self.assertIn("boom", f.read())  # the trimmed log is in the prompt
        did = self.fix(st, [pr(9, sha="d")], [red("d")])
        self.assertEqual(did, {"9": "give_up"})
        self.assertEqual(st["cifix"]["9"]["gave_up"], "d")
        self.assertEqual(len(self.lines("linear")), 2)
        self.assertIn("--add-label czeka-na-właściciela", self.lines("linear")[1])
        self.assertIn("--key autofix:9:d", self.lines("linear")[0])  # HOM-548: retry = no 2nd ask
        self.assertIn(" rola=pr-powiadomienia", self.lines("linear")[0])  # HOM-623 A2
        self.assertFalse([x for x in self.lines("handoff") if "rola=" in x])  # a started session is „Sesja”
        self.assertEqual(self.fix(st, [pr(9, sha="e")], [red("e")]), {})  # no more tries
        z = self.lines("zdarzenie")
        self.assertEqual(sum("dodaj CI_FAILED" in x for x in z), 5)
        self.assertEqual(sum("dodaj AUTOFIX_STARTED" in x for x in z), 3)
        self.assertEqual(sum("dodaj AUTOFIX_GAVE_UP" in x for x in z), 1)
        self.assertTrue(all("--issue HOM-9" in x for x in z))

    def test_refused_handoff_is_not_an_attempt(self):
        st = {}
        os.environ["HANDOFF_RC"] = "8"
        try:
            self.assertEqual(self.fix(st, [pr(9, sha="a")], [red("a")]), {"9": "handoff:8"})
        finally:
            del os.environ["HANDOFF_RC"]
        self.assertNotIn("attempts", st["cifix"]["9"])
        self.assertEqual(self.lines("zdarzenie")[-1].split()[2], "CI_FAILED")

    def test_green_head_resets_attempts(self):
        st = {}
        self.fix(st, [pr(9, sha="a")], [red("a")])
        self.fix(st, [pr(9, sha="b")], [red("b")])
        self.assertEqual(st["cifix"]["9"]["attempts"], 2)
        self.fix(st, [pr(9, sha="c")], [run("c", "success")])  # fixed: those were not failures
        self.assertEqual(st["cifix"]["9"]["attempts"], 0)
        self.assertEqual(self.fix(st, [pr(9, sha="d")], [red("d")]), {"9": "handoff:0"})
        self.assertEqual(st["cifix"]["9"]["attempts"], 1)

    def test_one_handoff_per_run(self):
        st = {}
        prs, runs = [pr(8, sha="a"), pr(9, sha="b")], [red("a"), red("b")]
        self.assertEqual(self.fix(st, prs, runs), {"8": "handoff:0"})
        self.assertEqual(self.fix(st, prs, runs), {"9": "handoff:0"})

    def test_live_session_gets_note(self):
        hb = {"hom-9": {"ts": NOW - 60}}
        st = {}
        self.assertEqual(self.fix(st, [pr(9, sha="a")], [red("a", 42)], hb), {"9": "note"})
        with open(self.notes) as f:
            notes = json.load(f)
        self.assertEqual(notes["hom-9"]["sha"], "a")
        self.assertEqual(notes["hom-9"]["run"], 42)
        self.assertIn("boom", notes["hom-9"]["log"])
        self.assertEqual(self.lines("handoff") if os.path.exists(self.calls) else [], [])
        self.assertEqual(self.fix(st, [pr(9, sha="a")], [red("a", 42)], hb), {})
        self.fix(st, [], [])  # PR closed: note and state forgotten
        with open(self.notes) as f:
            self.assertEqual(json.load(f), {})
        self.assertEqual(st["cifix"], {})

    def test_hold_starts_no_ci_session_and_no_owner_ask(self):
        # HOM-2228 A1: a red PR labelled `hold`, no live session: no session, no give-up ask; the red CI is still reported
        hold = {"labels": [{"name": "klasa:B"}, {"name": "hold"}]}
        st = {"cifix": {"8": {"sha": "z", "ok": True, "attempts": pp.AUTOFIX_MAX}}}
        prs = [dict(pr(7, sha="a"), **hold), dict(pr(8, sha="b"), **hold),
               dict(pr(9, sha="c"), title="Bez numeru", **hold)]
        runs = [red("a"), red("b"), red("c")]
        self.assertEqual(self.fix(st, prs, runs), {})
        self.assertEqual(self.lines("handoff") + self.lines("linear"), [])
        self.assertEqual([x.split()[2] for x in self.lines("zdarzenie")], ["CI_FAILED"] * 3)
        hb = {"hom-7": {"ts": NOW - 60}}
        self.assertEqual(self.fix(st, prs, runs, hb), {"7": "note"})  # a live session still gets its note

    def test_ci_session_starts_after_hold_is_removed(self):
        # HOM-2228 A2
        st, p, runs = {}, pr(9, sha="a"), [red("a")]
        self.fix(st, [dict(p, labels=[{"name": "hold"}])], runs)
        self.assertEqual(self.fix(st, [p], runs), {"9": "handoff:0"})
        self.assertEqual(len(self.lines("handoff")), 1)


CARD = "---\ntype: Module\ngenerated: {by: claude-code/homelab, at: %sT00:00:00Z}\n---\n# T\n\n%s\n"
CARD_V02 = "---\ntype: Module\nupdated: %s\n---\n# T\n\n%s\n"
GEN = "generated: {by: claude-code/homelab, at: %sT00:00:00Z}\n"


class OkfMerge(unittest.TestCase):
    def test_generated_normalised(self):
        b, o, t = pp.okf_merge_text(CARD % ("2026-11-10", "a"), CARD % ("2026-11-17", "a"),
                                    CARD % ("2026-11-15", "a"))
        self.assertTrue(all(GEN % "2026-11-17" in x for x in (b, o, t)))

    def test_future_generated_not_chosen(self):
        """HOM-1609 A1: a `generated:` more than 5 min after the merge time (UTC) loses to the other one."""
        now = dt.datetime(2026, 12, 21, 12, 0, tzinfo=dt.timezone.utc)
        future = CARD % ("2026-12-22", "a")
        for ours, theirs in ((CARD % ("2026-12-20", "a"), future), (future, CARD % ("2026-12-20", "a"))):
            b, o, t = pp.okf_merge_text(CARD % ("2026-12-10", "a"), ours, theirs, now=now)
            self.assertTrue(all(GEN % "2026-12-20" in x for x in (b, o, t)))

    def test_newest_by_kept(self):
        theirs = (CARD % ("2026-11-18", "a")).replace("claude-code/homelab", "service-facts/1")
        b, o, t = pp.okf_merge_text(CARD % ("2026-11-10", "a"), CARD % ("2026-11-17", "a"), theirs)
        self.assertTrue(all("{by: service-facts/1, at: 2026-11-18T00:00:00Z}" in x for x in (b, o, t)))

    def test_v02_dates_normalised(self):
        b, o, t = pp.okf_merge_text(CARD_V02 % ("2026-11-10 (HOM-1)", "a"), CARD_V02 % ("2026-11-17", "a"),
                                    CARD_V02 % ("2026-11-15", "a"))
        self.assertTrue(all("updated: 2026-11-17\n" in x for x in (b, o, t)))

    def test_driver_in_git_merge(self):
        with tempfile.TemporaryDirectory() as d:
            def g(*a):
                return subprocess.run(["git", "-C", d, *a], capture_output=True, text=True)
            g("init", "-q", "-b", "main")
            g("config", "user.email", "t@t"), g("config", "user.name", "t")
            attrs = os.path.join(d, "..", os.path.basename(d) + ".attrs")
            with open(attrs, "w") as f:  # global attributes file: the branches have no .gitattributes
                f.write("*.md merge=okf\n")
            body = "\n".join("line %d" % i for i in range(20))
            path = os.path.join(d, "c.md")

            def write(date, body):
                with open(path, "w") as f:
                    f.write(CARD % (date, body))
            write("2026-11-10", body)
            g("add", "."), g("commit", "-qm", "base")
            g("checkout", "-qb", "pr")
            write("2026-11-16", body.replace("line 18", "line 18 pr"))
            g("commit", "-qam", "pr")
            g("checkout", "-q", "main")
            write("2026-11-17", body.replace("line 2\n", "line 2 main\n"))
            g("commit", "-qam", "main")
            g("checkout", "-q", "pr")
            plain = g("merge", "--no-edit", "main")
            self.assertNotEqual(plain.returncode, 0)  # both changed the date: plain git conflicts
            g("merge", "--abort")
            driver = "python3 %s okf-merge %%O %%A %%B" % os.path.join(HERE, "pr-powiadomienia")
            r = g("-c", "core.attributesFile=" + attrs, "-c", "merge.okf.driver=" + driver,
                  "merge", "--no-edit", "main")
            os.remove(attrs)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            with open(path) as f:
                text = f.read()
            self.assertIn(GEN % "2026-11-17", text)
            self.assertIn("line 18 pr", text)
            self.assertIn("line 2 main", text)


TRYB = os.path.join(HERE, "..", "..", "merge-guard", "kod", "merge_guard", "tryb.py")


class HostSwitchIsolated(unittest.TestCase):
    """HOM-823, K7 (HOM-855): the „PR gotowy” filter asks merge-guard's tryb.owns_merge with an
    explicit file, never the host's /etc/default/merge-guard."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = tmp.name

    def merges(self, text, klasa, env=None):
        path = os.path.join(self.dir, "merge-guard")
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)
        with unittest.mock.patch.object(pp, "MERGE_GUARD_TRYB", TRYB):
            return pp.merge_guard_merges(1, env=env or {}, klasa_of=lambda n: klasa, path=path)

    def test_the_suite_never_points_at_the_host_file(self):
        self.assertTrue(os.path.exists(TRYB))
        self.assertNotEqual(pp.MERGE_GUARD_ENV, "/etc/default/merge-guard")
        self.assertTrue(pp.MERGE_GUARD_ENV.startswith(_MG_DIR.name))

    def test_the_path_given_is_the_one_read(self):
        seen = []

        class Tryb:
            @staticmethod
            def owns_merge(klasa, env, path):
                seen.append((klasa, path))
                return klasa in ("A", "B")

        with unittest.mock.patch.object(pp, "_load_file", lambda name, path: Tryb):
            self.assertTrue(pp.merge_guard_merges(1, env={}, klasa_of=lambda n: "B", path="/x/mg"))
            self.assertFalse(pp.merge_guard_merges(1, env={}, klasa_of=lambda n: "C", path="/x/mg"))
            self.assertTrue(pp.merge_guard_merges(1, env={}, klasa_of=lambda n: "A"))
        self.assertEqual(seen, [("B", "/x/mg"), ("C", "/x/mg"), ("A", pp.MERGE_GUARD_ENV)])

    def test_unclear_keeps_the_notice(self):
        def broken(n):
            raise RuntimeError("gh down")
        with unittest.mock.patch.object(pp, "MERGE_GUARD_TRYB", TRYB):
            self.assertFalse(pp.merge_guard_merges(1, env={}, klasa_of=broken))
        with unittest.mock.patch.object(pp, "MERGE_GUARD_TRYB", os.path.join(self.dir, "none.py")):
            self.assertFalse(pp.merge_guard_merges(1, env={}, klasa_of=lambda n: "A"))

    def test_fuse_gives_the_notice_back(self):
        # real tryb.py: whatever its version, the fuse means merge-guard merges nothing
        self.assertFalse(self.merges("SHADOW_MODE=all\n", "A"))
        self.assertFalse(self.merges("SHADOW_MODE=all\n", "B"))
        self.assertFalse(self.merges("", "C"))


class NoReviewStarts(unittest.TestCase):
    """K7 (HOM-855) A4: merge-guard starts every review; this timer never runs `pr-review` but to
    collect a finished run (`--result`)."""

    def test_no_review_start_in_the_source(self):
        with open(os.path.join(HERE, "pr-powiadomienia"), encoding="utf-8") as f:
            text = f.read()
        self.assertNotIn("--drugi", text)  # (--no-wait/--issue-file stay: live_collectors reads ps)
        for gone in ("start_review", "review_sweep", "review_plan", "merge_guard_k6", "merge_guard_owns"):
            self.assertFalse(hasattr(pp, gone), gone)
        # the only pr-review call left is the collect of a finished run
        self.assertEqual(text.count("PR_REVIEW, "), 1)
        self.assertIn('[sys.executable, PR_REVIEW, "--result", run8]', text)

    def test_ready_sweep_never_calls_pr_review(self):
        calls = []

        def fake_run(args, **kw):
            calls.append(list(args))
            return subprocess.CompletedProcess(args, 0, "", "")

        prs = [pr(5, draft=True), pr(6)]
        green = [run("h" * 40, "success")]
        with unittest.mock.patch.object(pp.subprocess, "run", fake_run), \
                unittest.mock.patch.object(pp.subprocess, "Popen", side_effect=AssertionError("Popen")):
            state = {}
            pp.ready_sweep(state, prs, green, NOW)
            pp.ready_sweep(state, prs, green, NOW + pp.DRAFT_AFTER_MIN * 60)
        self.assertEqual(calls, [[pp.GH, "pr", "ready", "5"]])
        self.assertFalse(any(pp.PR_REVIEW in c for c in calls))


class DraftReady(unittest.TestCase):
    """HOM-564, K7: a draft with green CI for DRAFT_AFTER_MIN is made ready, once per head SHA."""
    GREEN = [run("h" * 40, "success")]
    LATER = NOW + pp.DRAFT_AFTER_MIN * 60

    def sweep(self, state, prs, now, answers=None, runs=None):
        done = []

        def ready(p):
            done.append(p["number"])
            return (answers or {}).get(p["number"], (True, "ready"))
        did = pp.ready_sweep(state, prs, runs or self.GREEN, now, ready=ready)
        return done, did

    def test_grace_then_once_per_sha(self):
        state, prs = {}, [pr(5, draft=True)]
        self.assertEqual(self.sweep(state, prs, NOW)[0], [])          # first seen green
        self.assertEqual(self.sweep(state, prs, self.LATER - 1)[0], [])
        done, did = self.sweep(state, prs, self.LATER)
        self.assertEqual((done, did), ([5], {"5": "ready"}))
        self.assertEqual(self.sweep(state, prs, self.LATER + 3600)[0], [])  # same SHA: once
        new = [pr(5, sha="n" * 40, draft=True)]
        green_new = [run("n" * 40, "success")]
        t = self.LATER + 3600
        self.assertEqual(self.sweep(state, new, t, runs=green_new)[0], [])
        self.assertEqual(self.sweep(state, new, t + pp.DRAFT_AFTER_MIN * 60, runs=green_new)[0], [5])

    def test_failure_retried_after_retry_min(self):
        state, prs = {}, [pr(5, draft=True)]
        self.sweep(state, prs, NOW)
        bad = {5: (False, "ready: boom")}
        self.assertEqual(self.sweep(state, prs, self.LATER, bad)[1], {"5": "ready: boom"})
        self.assertEqual(self.sweep(state, prs, self.LATER + 60, bad)[0], [])
        self.assertEqual(self.sweep(state, prs, self.LATER + pp.RETRY_MIN * 60)[0], [5])

    def test_skips_non_draft_renovate_red_and_forgets_closed(self):
        state = {"ready": {"99": {"sha": "x", "done": True}}}
        prs = [pr(5), pr(6, who=BOT, draft=True), pr(7, sha="r" * 40, draft=True)]
        runs = self.GREEN + [run("r" * 40, "failure")]
        self.sweep(state, prs, NOW, runs=runs)
        self.assertEqual(self.sweep(state, prs, self.LATER, runs=runs)[0], [])
        self.assertEqual(state["ready"], {})

    def test_proba_plan_changes_nothing(self):
        state = {}
        pp.ready_plan(json.loads(json.dumps(state)), [pr(5, draft=True)], self.GREEN, NOW)
        self.assertEqual(state, {})


class CollectStuck(unittest.TestCase):
    """HOM-758: a finished review started with --no-wait that nobody collected gets its verdict."""
    RUN = "0cc84295"

    def status(self, desc="Recenzja trwa (przebieg 0cc84295)", state="pending", ctx="Orca review"):
        return {"context": ctx, "state": state, "description": desc}

    def stuck(self, statuses, prs=None):
        return pp.stuck_reviews(prs or [pr(783)], lambda sha: statuses)

    def test_a1_finished_run_collected_once(self):
        stuck = self.stuck([self.status(), self.status(ctx="CI", state="success", desc="x")])
        self.assertEqual(stuck, [(783, "h" * 40, "Orca review", self.RUN)])
        calls, state = [], {}
        collect = lambda run: calls.append(run) or "pass"
        did = pp.collect_sweep(state, stuck, NOW, collected=set(), alive=(set(), set()), collect=collect)
        self.assertEqual(did, {"0cc84295": "pass"})
        pp.collect_sweep(state, stuck, NOW + 300, collected=set(), alive=(set(), set()), collect=collect)
        self.assertEqual(calls, [self.RUN])                           # once per run

    def test_a1_second_review_context_and_ledger_known_run(self):
        stuck = self.stuck([self.status(ctx="Orca review B", desc="Recenzja trwa (przebieg b9224432)")])
        self.assertEqual(stuck, [(783, "h" * 40, "Orca review B", "b9224432")])
        calls = []
        did = pp.collect_sweep({}, stuck, NOW, collected={"b9224432-full-id"}, alive=(set(), set()),
                               collect=lambda run: calls.append(run) or "pass")
        self.assertEqual((did, calls), ({}, []))                      # verdict already in the ledger

    def test_hom1618_new_review_names_collected(self):
        """HOM-1618: a stuck status under the new names is collected like the old ones."""
        for ctx in ("Orca review", "Orca review B"):
            self.assertEqual(self.stuck([self.status(ctx=ctx)]), [(783, "h" * 40, ctx, self.RUN)])

    def test_a2_running_run_untouched_and_retried(self):
        stuck = self.stuck([self.status()])
        calls, state = [], {}
        collect = lambda run: calls.append(run) or "running"
        pp.collect_sweep(state, stuck, NOW, collected=set(), alive=(set(), set()), collect=collect)
        pp.collect_sweep(state, stuck, NOW + 300, collected=set(), alive=(set(), set()), collect=collect)
        self.assertEqual(calls, [self.RUN, self.RUN])                 # not marked: asked again later

    def test_a2_limit_stop_and_final_statuses_not_selected(self):
        for st in (self.status(desc="Przerwane limitem; uruchom recenzję ponownie po resecie"),
                   self.status(state="success", desc="PASS (przebieg 0cc84295, $0.50)"),
                   self.status(state="failure", desc="FAIL (przebieg 0cc84295, $0.50)")):
            self.assertEqual(self.stuck([st]), [], st)
        self.assertEqual(self.stuck([self.status()], prs=[pr(1, who=BOT)]), [])

    def test_live_collector_skipped(self):
        stuck = self.stuck([self.status()])
        calls = []
        for alive in (({self.RUN}, set()), (set(), {783})):
            pp.collect_sweep({}, stuck, NOW, collected=set(), alive=alive,
                             collect=lambda run: calls.append(run) or "pass")
        self.assertEqual(calls, [])

    def test_live_collectors_from_ps(self):
        ps = ("/usr/bin/python3 /home/claude/homelab/.ai/platform/engine/pr-flow/kod/pr-review --result 0cc84295-aaaa\n"
              "python3 .ai/platform/engine/pr-flow/kod/pr-review 790 --issue-file /tmp/i.md\n"
              "python3 .ai/platform/engine/pr-flow/kod/pr-review 791 --issue-file /tmp/i.md --no-wait\n"
              "python3 .ai/platform/engine/pr-flow/kod/pr-review --drugi 792 --issue-file f\n"
              "vim .ai/platform/engine/pr-flow/kod/pr-review\n")
        self.assertEqual(pp.live_collectors(ps), ({"0cc84295"}, {790, 792}))

    def test_collect_result_maps_exit_codes(self):
        class R:
            def __init__(self, rc):
                self.returncode, self.stdout, self.stderr = rc, "", ""
        old = pp.subprocess.run
        try:
            for rc, want in ((0, "pass"), (1, "fail"), (7, "interrupted"), (10, "running"),
                             (3, "error 3")):
                calls = []
                pp.subprocess.run = lambda cmd, **kw: calls.append((cmd, kw["env"])) or R(rc)
                self.assertEqual(pp.collect_result(self.RUN), want, rc)
                self.assertEqual(calls[0][0][-2:], ["--result", self.RUN])
                self.assertEqual(calls[0][1]["PR_REVIEW_IF_DONE"], "1")
        finally:
            pp.subprocess.run = old

    def test_error_retried_after_wait_and_per_run_cap(self):
        stuck = [(i, "h" * 40, "Orca review", "%08x" % i) for i in range(1, 8)]
        calls, state = [], {}
        collect = lambda run: calls.append(run) or "error 3"
        pp.collect_sweep(state, stuck, NOW, collected=set(), alive=(set(), set()), collect=collect)
        self.assertEqual(len(calls), pp.COLLECTS_PER_RUN)
        pp.collect_sweep(state, stuck[:1], NOW + 60, collected=set(), alive=(set(), set()), collect=collect)
        self.assertEqual(len(calls), pp.COLLECTS_PER_RUN)            # error waits for the retry
        pp.collect_sweep(state, stuck[:1], NOW + pp.RETRY_MIN * 60, collected=set(),
                         alive=(set(), set()), collect=collect)
        self.assertEqual(len(calls), pp.COLLECTS_PER_RUN + 1)


class StatusScanDeadline(unittest.TestCase):
    def test_slow_status_scan_stops_saves_state_and_logs_deadline(self):
        # HOM-772 A1: 50 slow status reads must not outlive TimeoutStartSec before the state is saved
        clock, asked, logged = [NOW], [], []

        def slow(sha):
            asked.append(sha)
            clock[0] += 59
            return []
        prs = [pr(n) for n in range(1, 51)]
        with tempfile.TemporaryDirectory() as d, \
                unittest.mock.patch.multiple(
                    pp, STATE_DIR=d, log=logged.append, head_statuses=slow,
                    git=unittest.mock.Mock(return_value=unittest.mock.Mock(stdout=MAIN + "\tx\n")),
                    gh_json=lambda args: prs if "open" in args else [],
                    load_pr_watch=unittest.mock.Mock(side_effect=RuntimeError),
                    ci_fix=lambda *a: {}, collected_runs=set, record_merges=lambda *a: [],
                    review_passes=dict, merge_guard_merges=lambda n: True,
                    webhook_url=lambda: (None, "off"), live_collectors=lambda ps: (set(), set())), \
                unittest.mock.patch.object(pp.subprocess, "run"), \
                unittest.mock.patch.object(pp.time, "time", lambda: clock[0]):
            self.assertEqual(pp.main(["pr-powiadomienia"]), 0)
            self.assertTrue(os.path.exists(os.path.join(d, "stan.json")))
        self.assertTrue(asked)
        self.assertLess(len(asked), len(prs))
        self.assertLessEqual(clock[0], NOW + pp.RUN_BUDGET_S - pp.COLLECT_TIMEOUT)
        self.assertEqual(logged[-1]["collect"], {"scan": "deadline"})


class PoCiNoOp(unittest.TestCase):
    """HOM-856 A2: `po-ci` from an old pr-watch hook copy exits 0 at once, without GitHub or a child."""

    def test_in_process_touches_nothing(self):
        boom = unittest.mock.Mock(side_effect=AssertionError("no call expected"))
        with tempfile.TemporaryDirectory() as d, \
                unittest.mock.patch.object(pp, "STATE_DIR", d), \
                unittest.mock.patch.object(pp, "gh_json", boom), \
                unittest.mock.patch.object(pp.subprocess, "Popen", boom), \
                unittest.mock.patch.object(pp.subprocess, "run", boom):
            for argv in (["pr-powiadomienia", "po-ci", "hom-1"], ["pr-powiadomienia", "po-ci", "5", "x"],
                         ["pr-powiadomienia", "po-ci"]):
                self.assertEqual(pp.main(argv), 0)
            self.assertEqual(os.listdir(d), [])
        boom.assert_not_called()
        for name in ("po_ci", "po_ci_decision", "spawn_po_ci", "PO_CI_MAX_MIN"):
            self.assertFalse(hasattr(pp, name), name)

    def test_timer_run_drops_waiter_leftovers(self):
        with tempfile.TemporaryDirectory() as d:
            for name in ("po-ci-5-abc.lock", "po-ci-7-def.lock", "po-ci.log", "stan.json", "collect-x.log",
                         "po-ci-notes.txt"):
                open(os.path.join(d, name), "w").close()
            self.assertEqual(pp.drop_po_ci_leftovers(d), ["po-ci-5-abc.lock", "po-ci-7-def.lock", "po-ci.log"])
            self.assertEqual(sorted(os.listdir(d)), ["collect-x.log", "po-ci-notes.txt", "stan.json"])
            self.assertEqual(pp.drop_po_ci_leftovers(d), [])
        self.assertEqual(pp.drop_po_ci_leftovers(os.path.join(d, "missing")), [])

    def test_process_exits_fast(self):
        with tempfile.TemporaryDirectory() as home:
            env = dict(os.environ, HOME=home, PATH="/nonexistent")
            t0 = time.monotonic()
            r = subprocess.run([sys.executable, os.path.join(HERE, "pr-powiadomienia"), "po-ci", "hom-1"],
                               env=env, capture_output=True, text=True, timeout=20,
                               stdin=subprocess.DEVNULL)
            self.assertEqual((r.returncode, r.stdout, r.stderr), (0, "", ""))
            self.assertLess(time.monotonic() - t0, 10)
            self.assertEqual(os.listdir(home), [])


class PrKlasaLines(unittest.TestCase):  # HOM-1196 A1: gh emits U+2028 and friends raw inside a JSON line
    def test_one_entry_per_file_with_unicode_line_breaks_in_names(self):
        names = ["docs/a.md"] + ["docs/a%sb.md" % c for c in (" ", " ", "\x85")]
        out = "".join(json.dumps({"filename": n, "status": "added", "previous_filename": None},
                                 ensure_ascii=False) + "\n" for n in names)
        klasy = unittest.mock.Mock()
        klasy.klasa.return_value = "A"
        done = subprocess.CompletedProcess([], 0, stdout=out, stderr="")
        with unittest.mock.patch.object(pp.subprocess, "run", return_value=done), \
                unittest.mock.patch.object(pp, "_load_file", return_value=klasy):
            self.assertEqual(pp.pr_klasa(7), "A")
        self.assertEqual([f["filename"] for f in klasy.klasa.call_args.args[0]], names)


class SendViaGate(unittest.TestCase):  # HOM-1240 A1: the agent firewall lets CT 103 reach HA only through the gate :8206
    def setUp(self):
        self.d = tempfile.TemporaryDirectory()
        self.addCleanup(self.d.cleanup)
        self.tok = os.path.join(self.d.name, "bramka-token")
        patch = unittest.mock.patch.object(pp, "BRAMKA_TOKEN_FILE", self.tok)
        patch.start()
        self.addCleanup(patch.stop)
        self.sent = []

    def post(self, req, timeout):
        self.sent.append(req)
        return unittest.mock.MagicMock()

    def test_gate_url_gets_ct103_token(self):
        with open(self.tok, "w") as f:
            f.write("sekret\n")
        self.assertIsNone(pp.send("http://192.168.51.25:8206/api/webhook/abc", {"t": 1}, post=self.post))
        self.assertEqual(self.sent[0].get_header("Authorization"), "Bearer sekret")

    def test_other_host_gets_no_token(self):
        with open(self.tok, "w") as f:
            f.write("sekret\n")
        self.assertIsNone(pp.send("http://192.168.51.11/api/webhook/abc", {"t": 1}, post=self.post))
        self.assertIsNone(self.sent[0].get_header("Authorization"))

    def test_gate_url_without_token_file_is_logged_not_sent(self):
        self.assertEqual(pp.send("http://192.168.51.25:8206/api/webhook/abc", {"t": 1}, post=self.post),
                         "webhook: brak-tokenu-bramki")
        self.assertEqual(self.sent, [])


if __name__ == "__main__":
    unittest.main()
