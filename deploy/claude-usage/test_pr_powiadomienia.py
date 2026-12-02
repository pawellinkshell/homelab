#!/usr/bin/env python3
"""Tests for pr-powiadomienia (HOM-351). Run: python3 deploy/claude-usage/test_pr_powiadomienia.py"""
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
# HOM-823: never the host's /etc/default/merge-guard (CT 103 may run class C live) nor a
# MERGE_GUARD_LIVE_CLASSES of the environment (merge-guard.service passes it to etap2): an existing
# empty file wins over the environment, so every test sees class C in shadow mode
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
        inbox = os.path.join(HERE, "../../scripts/agent/owner-inbox")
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
        """Through scripts/agent/zdarzenie: an automerge event blocks a second one; two runs write once."""
        zd = os.path.normpath(os.path.join(HERE, "..", "..", "scripts", "agent", "zdarzenie"))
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
                f.write('#!/bin/sh\necho "%s $*" >> %s\n[ "%s" = gh ] && printf "j\\ts\\t2026-11-19T10:00:00Z boom\\n"\nexit %s\n'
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


CARD = "---\ntype: Module\ngenerated: {by: claude-code/homelab, at: %sT00:00:00Z}\n---\n# T\n\n%s\n"
CARD_V02 = "---\ntype: Module\nupdated: %s\n---\n# T\n\n%s\n"
GEN = "generated: {by: claude-code/homelab, at: %sT00:00:00Z}\n"


class OkfMerge(unittest.TestCase):
    def test_generated_normalised(self):
        b, o, t = pp.okf_merge_text(CARD % ("2026-11-10", "a"), CARD % ("2026-11-17", "a"),
                                    CARD % ("2026-11-15", "a"))
        self.assertTrue(all(GEN % "2026-11-17" in x for x in (b, o, t)))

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


class HostSwitchIsolated(unittest.TestCase):
    """HOM-823: neither the host file nor the environment turns class C live in these tests."""

    def test_environment_does_not_leak_in(self):
        tryb = os.path.join(HERE, "..", "..", "scripts", "agent", "merge_guard", "tryb.py")
        self.assertTrue(os.path.exists(tryb))
        # a controlled environment: C asked for, no inherited SHADOW_MODE fuse of the host
        env = {"MERGE_GUARD_LIVE_CLASSES": "C"}
        with tempfile.TemporaryDirectory() as d, \
                unittest.mock.patch.object(pp, "MERGE_GUARD_TRYB", tryb):
            live = os.path.join(d, "merge-guard")
            with open(live, "w", encoding="utf-8") as f:
                f.write("MERGE_GUARD_LIVE_CLASSES=C\n")
            # the lookup itself works: a file with C makes class C merge-guard's ...
            with unittest.mock.patch.object(pp, "MERGE_GUARD_ENV", live):
                self.assertTrue(pp.merge_guard_owns(1, env=env, klasa_of=lambda n: "C"))
            # ... and the suite's empty file keeps it off, whatever the environment says
            self.assertFalse(pp.merge_guard_owns(1, env=env, klasa_of=lambda n: "C"))
            with unittest.mock.patch.dict(os.environ, env):  # the default: the process env
                self.assertFalse(pp.merge_guard_owns(1, klasa_of=lambda n: "C"))
        self.assertNotEqual(pp.MERGE_GUARD_ENV, "/etc/default/merge-guard")


class MergeGuardK6(unittest.TestCase):
    """HOM-832 (merge-guard K6) A4: MERGE_GUARD_K6=1 with A, B and C live retires every pr-review
    start of this timer; a draft is still made ready; 0, a missing line, a class in shadow or the
    fuse give the old start back. Only the test's own switch file, never the host's (A5)."""
    TRYB = os.path.join(HERE, "..", "..", "scripts", "agent", "merge_guard", "tryb.py")

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.file = os.path.join(tmp.name, "merge-guard")
        for name, value in (("MERGE_GUARD_ENV", self.file), ("MERGE_GUARD_TRYB", self.TRYB),
                            ("STATE_DIR", os.path.join(tmp.name, "state"))):
            p = unittest.mock.patch.object(pp, name, value)
            p.start()
            self.addCleanup(p.stop)

    def switch(self, text):
        with open(self.file, "w", encoding="utf-8") as f:
            f.write(text)

    def start(self, p):
        """start_review with a recorded subprocess.run: (answer, commands)."""
        class R:
            returncode, stdout, stderr = 0, "issue text long enough for the check", ""
        calls = []
        with unittest.mock.patch.object(pp.subprocess, "run",
                                        lambda cmd, **kw: calls.append(cmd) or R()), \
                unittest.mock.patch.object(pp.subprocess, "Popen",
                                           lambda cmd, **kw: calls.append(cmd)):
            return pp.start_review(p, "HOM-1"), calls

    def test_on_no_review_start_and_no_class_read(self):
        self.switch("MERGE_GUARD_LIVE_CLASSES=A,B,C\nMERGE_GUARD_K6=1\n")
        self.assertTrue(pp.merge_guard_k6(env={}))
        answer, calls = self.start(pr(1))
        self.assertEqual(answer, (False, "merge-guard K6"))
        self.assertEqual(calls, [])  # no gh api files, no linear, no pr-review

    def test_on_a_draft_is_still_made_ready(self):
        self.switch("MERGE_GUARD_LIVE_CLASSES=A,B,C\nMERGE_GUARD_K6=1\n")
        answer, calls = self.start(pr(1, draft=True))
        self.assertEqual(answer, (False, "merge-guard K6"))
        self.assertEqual([c[1:3] for c in calls], [["pr", "ready"]])
        self.assertFalse(any(pp.PR_REVIEW in c for c in calls))

    def test_off_in_every_unclear_case(self):
        for text in ("MERGE_GUARD_LIVE_CLASSES=A,B,C\nMERGE_GUARD_K6=0\n",
                     "MERGE_GUARD_LIVE_CLASSES=A,B,C\n",
                     "MERGE_GUARD_LIVE_CLASSES=A,C\nMERGE_GUARD_K6=1\n",
                     "MERGE_GUARD_LIVE_CLASSES=A,B,C\nMERGE_GUARD_K6=true\n",
                     "MERGE_GUARD_LIVE_CLASSES=A,B,C\nMERGE_GUARD_K6=1\nSHADOW_MODE=all\n"):
            self.switch(text)
            self.assertFalse(pp.merge_guard_k6(env={}), text)
        self.switch("MERGE_GUARD_LIVE_CLASSES=A,B,C\nMERGE_GUARD_K6=1\n")
        self.assertFalse(pp.merge_guard_k6(env={"SHADOW_MODE": "all"}))  # the fuse of the env
        with unittest.mock.patch.object(pp, "MERGE_GUARD_TRYB", self.TRYB + ".missing"):
            self.assertFalse(pp.merge_guard_k6(env={}))

    def test_off_gives_the_old_start_back(self):
        self.switch("MERGE_GUARD_K6=0\n")
        answer, calls = self.start(pr(1))
        self.assertTrue(any(pp.PR_REVIEW in c for c in calls), calls)

    def test_the_host_file_is_never_read(self):
        self.assertNotEqual(pp.MERGE_GUARD_ENV, "/etc/default/merge-guard")
        with unittest.mock.patch.object(pp, "MERGE_GUARD_ENV", _MG_DIR.name + "/merge-guard"):
            self.assertFalse(pp.merge_guard_k6(env={"MERGE_GUARD_K6": "1",
                                                     "MERGE_GUARD_LIVE_CLASSES": "A,B,C"}))

    def test_the_sweep_asks_the_head_again_after_the_retry_time(self):
        """Not handled: a rollback of the switch reaches heads asked while K6 was on."""
        self.switch("MERGE_GUARD_LIVE_CLASSES=A,B,C\nMERGE_GUARD_K6=1\n")
        green = [run("h" * 40, "success")]
        state, seen = {}, []
        start = lambda p, issue: seen.append(p["number"]) or pp.start_review(p, issue)
        later = NOW + pp.REVIEW_AFTER_MIN * 60
        with unittest.mock.patch.object(pp.subprocess, "run", lambda *a, **k: self.fail(a)):
            did = pp.review_sweep(state, [pr(7)], green, NOW, reviewed=set(), start=start,
                                  clock=lambda: NOW)
            did = pp.review_sweep(state, [pr(7)], green, later, reviewed=set(), start=start,
                                  clock=lambda: later)
        self.assertEqual(did, {"7": "merge-guard K6"})
        self.assertFalse(state["review"]["7"]["done"])


class ReviewSweep(unittest.TestCase):
    """HOM-564: every PR gets a Cezar review, drafts and worktree-* branches too (PR #602)."""
    GREEN = [run("h" * 40, "success")]
    LATER = NOW + pp.REVIEW_AFTER_MIN * 60

    def setUp(self):
        tmp, old = tempfile.TemporaryDirectory(), pp.STATE_DIR
        self.addCleanup(setattr, pp, "STATE_DIR", old)
        self.addCleanup(tmp.cleanup)
        pp.STATE_DIR = tmp.name

    def plan(self, state, prs, reviewed=(), now=None):
        return [(p["number"], i) for p, i in
                pp.review_plan(state, prs, self.GREEN, set(reviewed), now or self.LATER)]

    def test_draft_worktree_branch_reviewed_after_grace(self):
        prs, state = [pr(602, draft=True, branch="worktree-hom-562")], {}
        self.assertEqual(self.plan(state, prs, now=NOW), [])          # first sight: grace starts
        self.assertEqual(self.plan(state, prs), [(602, "HOM-602")])

    def test_skips_reviewed_red_renovate(self):
        state = {}
        prs = [pr(1), pr(2, who=BOT), pr(3, sha="r" * 40)]
        self.plan(state, prs, reviewed={1}, now=NOW)
        self.assertEqual(self.plan(state, prs, reviewed={1}), [])

    def test_issue_from_body_or_none(self):
        p = pr(5)
        p["title"], p["body"] = "Bez numeru", "Closes HOM-77"
        q = pr(6)
        q["title"] = "Bez numeru"
        state = {}
        self.plan(state, [p, q], now=NOW)
        self.assertEqual(self.plan(state, [p, q]), [(5, "HOM-77"), (6, None)])

    def test_sweep_marks_once_and_retries_failures(self):
        calls = []

        def start(p, issue):
            calls.append((p["number"], bool(p.get("isDraft"))))
            return (p["number"] != 8), ("started abcd1234" if p["number"] != 8 else "pr-review exit 3")
        prs, state = [pr(7, draft=True, branch="worktree-hom-7"), pr(8)], {}
        pp.review_sweep(state, prs, self.GREEN, NOW, reviewed=set(), start=start)
        did = pp.review_sweep(state, prs, self.GREEN, self.LATER, reviewed=set(), start=start)
        self.assertEqual(did, {"7": "started abcd1234", "8": "pr-review exit 3"})
        self.assertEqual(calls, [(7, True), (8, False)])
        pp.review_sweep(state, prs, self.GREEN, self.LATER + 60, reviewed=set(), start=start)
        self.assertEqual(len(calls), 2)                               # 7 done, 8 waits for retry
        later = self.LATER + pp.REVIEW_RETRY_MIN * 60
        pp.review_sweep(state, prs, self.GREEN, later, reviewed=set(), start=start)
        self.assertEqual(calls[-1], (8, False))

    def test_sweep_counts_timed_out_starts(self):
        """HOM-728 (review abf05ec2 B1): a start that timed out used START_TIMEOUT of the run, so
        it counts toward REVIEWS_PER_RUN; the sweep stays inside the unit's TimeoutStartSec."""
        calls = []

        def start(p, issue):
            calls.append(p["number"])
            if p["number"] == 11:
                raise subprocess.TimeoutExpired("pr-review", pp.START_TIMEOUT)
            return False, "pr-review timeout"
        prs, state = [pr(n) for n in (10, 11, 12, 13)], {}
        pp.review_sweep(state, prs, self.GREEN, NOW, reviewed=set(), start=start)
        did = pp.review_sweep(state, prs, self.GREEN, self.LATER, reviewed=set(), start=start)
        self.assertEqual(len(calls), pp.REVIEWS_PER_RUN, did)

    def test_sweep_stops_at_the_run_deadline(self):
        """HOM-728 round 8 B1: one deadline for the timer run; a start that may not end before it
        is not tried (slow failures included), so the state is still written."""
        calls = []

        def start(p, issue):
            calls.append(p["number"])
            return False, "pr-review exit 3"
        prs, state = [pr(n) for n in (20, 21, 22)], {}
        pp.review_sweep(state, prs, self.GREEN, NOW, reviewed=set(), start=start)
        deadline = 1000 + pp.START_TIMEOUT + 10
        clock = iter([1000, 1000 + pp.START_TIMEOUT - 5, 1000 + 2 * pp.START_TIMEOUT]).__next__
        did = pp.review_sweep(state, prs, self.GREEN, self.LATER, reviewed=set(), start=start,
                              deadline=deadline, clock=clock)
        self.assertEqual(calls, [20])
        self.assertEqual(did, {"20": "pr-review exit 3", "21": "deadline"})

    def test_collect_stops_at_the_run_deadline(self):
        calls = []
        stuck = [(1, "h" * 40, "Cezar review", "aaaaaaaa"), (2, "h" * 40, "Cezar review", "bbbbbbbb")]
        clock = iter([0, pp.COLLECT_TIMEOUT]).__next__
        did = pp.collect_sweep({}, stuck, NOW, collected=set(), alive=(set(), set()),
                               collect=lambda r: calls.append(r) or "pass",
                               deadline=pp.COLLECT_TIMEOUT + 10, clock=clock)
        self.assertEqual(calls, ["aaaaaaaa"])
        self.assertEqual(did, {"aaaaaaaa": "pass", "bbbbbbbb": "deadline"})

    def test_exit_6_names_the_run(self):
        """HOM-728 round 8 B5: exit 6 names the run that reviewed the head."""
        class R:
            def __init__(self, rc, out="issue text long enough for the check", err=""):
                self.returncode, self.stdout, self.stderr = rc, out, err
        err = ("pr-review: PR #1 head hhhhhhh was already reviewed (run 93076e67b52d, running). "
               "Push the fixes first")
        old = pp.subprocess.run
        try:
            pp.subprocess.run = lambda cmd, **kw: R(0) if pp.LINEAR in cmd else R(6, "", err)
            self.assertEqual(pp.start_review(pr(1), "HOM-1"), (True, "already reviewed 93076e67"))
        finally:
            pp.subprocess.run = old

    def test_exit_6_run_is_queued_for_collect(self):
        """B5: the run of an exit 6 is collected even without a pending status on the head; a new
        head or a closed PR drops it."""
        start = lambda p, issue: (True, "already reviewed 93076e67")
        prs, state = [pr(30)], {}
        pp.review_sweep(state, prs, self.GREEN, NOW, reviewed=set(), start=start)
        pp.review_sweep(state, prs, self.GREEN, self.LATER, reviewed=set(), start=start)
        self.assertEqual(pp.queued_reviews(state, prs), [(30, "h" * 40, "exit 6", "93076e67")])
        stuck = [(30, "h" * 40, "Cezar review", "93076e67")]
        self.assertEqual(len(pp.collect_targets(stuck, pp.queued_reviews(state, prs))), 1)
        self.assertEqual(pp.queued_reviews(state, [pr(30, sha="n" * 40)]), [])
        self.assertEqual(pp.queued_reviews(state, []), [])

    def test_new_head_resets_and_closed_pr_forgotten(self):
        state = {"review": {"9": {"sha": "old", "green": 0, "done": True}, "99": {"sha": "x"}}}
        self.plan(state, [pr(9)], now=NOW)
        self.assertEqual(state["review"], {"9": {"sha": "h" * 40, "green": NOW}})

    def test_ledger_reviewed_prs(self):
        with tempfile.NamedTemporaryFile("w", suffix=".jsonl", delete=False) as f:
            for t, d in (("REVIEW_FAIL", {"pr": 3}), ("REVIEW_PASS", {"pr": "4"}),
                         ("CI_FAILED", {"pr": 5}), ("REVIEW_PASS", {})):
                f.write(json.dumps({"type": t, "data": d}) + "\n")
            f.write("broken\n")
        try:
            self.assertEqual(pp.reviewed_prs(f.name), {3, 4})
        finally:
            os.remove(f.name)

    def test_start_review_no_issue_is_handled(self):
        self.assertEqual(pp.start_review(pr(1), None), (True, "no HOM-xx"))

    def sweep(self, state, prs, runs, now, start):
        return pp.review_sweep(state, prs, runs, now, reviewed=set(), start=start, clock=lambda: now)

    def test_eval_retried_after_ten_minutes_at_most_six_times(self):
        """HOM-788 A5: exit 11 (eval not finished) is asked again after EVAL_RETRY_MIN, then the
        head is left alone; a new head starts from zero."""
        calls = []
        start = lambda p, issue: calls.append(p["headRefOid"]) or (False, "eval")
        prs, state = [pr(40)], {}
        t = self.LATER
        self.sweep(state, prs, self.GREEN, NOW, start)
        self.sweep(state, prs, self.GREEN, t, start)
        self.assertEqual(len(calls), 1)
        self.sweep(state, prs, self.GREEN, t + pp.EVAL_RETRY_MIN * 60 - 1, start)
        self.assertEqual(len(calls), 1)
        for i in range(1, 12):
            self.sweep(state, prs, self.GREEN, t + i * pp.EVAL_RETRY_MIN * 60, start)
        self.assertEqual((pp.EVAL_RETRY_MIN, pp.EVAL_RETRIES), (10, 6))
        self.assertEqual(len(calls), 1 + pp.EVAL_RETRIES)
        new = [pr(40, sha="n" * 40)]
        green = [run("n" * 40, "success")]
        end = t + 12 * pp.EVAL_RETRY_MIN * 60
        self.sweep(state, new, green, end, start)
        self.sweep(state, new, green, end + pp.REVIEW_AFTER_MIN * 60, start)
        self.assertEqual(calls[-1], "n" * 40)

    def test_eval_cap_is_kept_per_head(self):
        """Review c22ce3f9 B5: the attempts are kept per PR and SHA, so a head that comes back
        after another one was asked about keeps its used-up budget."""
        calls = []
        start = lambda p, issue: calls.append(p["headRefOid"]) or (False, "eval")
        a, b = [pr(41)], [pr(41, sha="n" * 40)]
        green_b = [run("n" * 40, "success")]
        state, t = {}, self.LATER
        for i in range(12):
            self.sweep(state, a, self.GREEN, t + i * pp.EVAL_RETRY_MIN * 60, start)
        self.assertEqual(len(calls), 1 + pp.EVAL_RETRIES)
        t += 12 * pp.EVAL_RETRY_MIN * 60
        self.sweep(state, b, green_b, t, start)
        self.sweep(state, b, green_b, t + pp.REVIEW_AFTER_MIN * 60, start)
        self.assertEqual(calls[-1], "n" * 40)
        used = len(calls)
        t += pp.REVIEW_AFTER_MIN * 60
        for i in range(1, 12):
            self.sweep(state, a, self.GREEN, t + i * pp.EVAL_RETRY_MIN * 60, start)
        self.assertEqual(len(calls), used)
        self.assertEqual(pp.eval_asked(41, "n" * 40)[0], 1)

    def test_eval_then_another_error_waits_the_usual_time(self):
        """HOM-788 A5: an error after an eval answer goes back to REVIEW_RETRY_MIN."""
        answers = [(False, "eval"), (False, "pr-review exit 3"), (True, "started abcd1234")]
        calls = []
        start = lambda p, issue: calls.append(1) or answers[len(calls) - 1]
        prs, state, t = [pr(41)], {}, self.LATER
        self.sweep(state, prs, self.GREEN, NOW, start)
        self.sweep(state, prs, self.GREEN, t, start)
        t += pp.EVAL_RETRY_MIN * 60
        self.sweep(state, prs, self.GREEN, t, start)
        self.sweep(state, prs, self.GREEN, t + pp.EVAL_RETRY_MIN * 60, start)
        self.assertEqual(len(calls), 2)
        self.sweep(state, prs, self.GREEN, t + pp.REVIEW_RETRY_MIN * 60, start)
        self.assertEqual(len(calls), 3)

    def test_eval_end_is_not_done_for_a_reverted_timer(self):
        """HOM-788 (review cba0863d B4): a head left alone because of the eval has its own field;
        a timer without the eval logic (it reads only `done`) reviews it again."""
        for n, answer in ((42, (False, "eval")), (54, (True, "eval refused (HOM-788)"))):
            calls = []
            start = lambda p, issue: calls.append(1) or answer
            prs, state = [pr(n)], {}
            self.sweep(state, prs, self.GREEN, NOW, start)
            for i in range(12):
                self.sweep(state, prs, self.GREEN, self.LATER + i * 3600, start)
            self.assertEqual(len(calls), 1 + (pp.EVAL_RETRIES if answer[1] == "eval" else 0))
            self.assertFalse(state["review"][str(n)].get("done"))

    def test_eval_asked_by_po_ci_is_due_after_ten_minutes(self):
        """HOM-788 (review cba0863d B5): exit 11 of the CI-triggered start counts as the first
        attempt: next one 10 minutes later, six retries in all; another head ignores it."""
        calls = []
        start = lambda p, issue: calls.append(1) or (False, "eval")
        old = pp.STATE_DIR
        with tempfile.TemporaryDirectory() as d:
            pp.STATE_DIR = d
            try:
                asked = pp.po_ci(43, clock=lambda: NOW, view=lambda: pr(43), runs_of=lambda s: self.GREEN,
                                 reviewed=lambda: set(), start=lambda p, i: (False, "eval"))
                self.assertEqual(asked["wynik"], "review:eval")
                state, prs = {}, [pr(43)]
                due = NOW + pp.EVAL_RETRY_MIN * 60
                self.sweep(state, prs, self.GREEN, due - 1, start)
                self.assertEqual(len(calls), 0)
                self.sweep(state, prs, self.GREEN, due, start)
                self.assertEqual(len(calls), 1)
                for i in range(1, 12):
                    self.sweep(state, prs, self.GREEN, due + i * 600, start)
                self.assertEqual(len(calls), pp.EVAL_RETRIES)
                new, calls[:] = [pr(43, sha="n" * 40)], []
                self.sweep(state, new, [run("n" * 40, "success")], due + 9000, start)
                self.assertEqual(calls, [])
            finally:
                pp.STATE_DIR = old

    def test_eval_retry_cap_counts_other_errors_too(self):
        """HOM-788 A5 (review 297fca59 B5): after exit 11 every attempt counts toward the cap."""
        calls = []
        start = lambda p, issue: calls.append(1) or (False, "eval" if len(calls) % 2 else "pr-review exit 3")
        prs, state = [pr(44)], {}
        self.sweep(state, prs, self.GREEN, NOW, start)
        for i in range(30):
            self.sweep(state, prs, self.GREEN, self.LATER + i * 3600, start)
        self.assertEqual(len(calls), 1 + pp.EVAL_RETRIES)
        self.assertFalse(state["review"]["44"].get("done"))

    def test_eval_retry_waits_from_the_answer(self):
        """HOM-788 A5 (review b00e28ee B5): ten minutes from the exit 11, not from the sweep's start."""
        calls, t = [], [self.LATER]

        def start(p, issue):
            calls.append(1)
            t[0] += 400  # a slow answer
            return False, "eval"
        prs, state = [pr(45)], {}
        go = lambda now: pp.review_sweep(state, prs, self.GREEN, now, reviewed=set(), start=start,
                                         clock=lambda: t[0])
        go(NOW)
        go(self.LATER)
        answered = t[0]
        go(answered + pp.EVAL_RETRY_MIN * 60 - 1)
        self.assertEqual(len(calls), 1)
        t[0] = answered + pp.EVAL_RETRY_MIN * 60
        go(t[0])
        self.assertEqual(len(calls), 2)

    def po_ci(self, n, start, sha="h" * 40, now=NOW):
        return pp.po_ci(n, clock=lambda: now, view=lambda: pr(n, sha=sha),
                        runs_of=lambda s: [run(s, "success")], reviewed=set, start=start)["wynik"]

    def test_eval_asked_by_the_sweep_stops_the_ci_start(self):
        """HOM-788 A5 (review 111d6e33 B5): after the sweep got exit 11 the CI-triggered start of
        that head asks nothing: the sweep owns the delay and the cap. A new head is free."""
        prs, state, calls = [pr(46)], {}, []
        self.sweep(state, prs, self.GREEN, NOW, None)
        self.sweep(state, prs, self.GREEN, self.LATER, lambda p, i: (False, "eval"))
        start = lambda p, i: calls.append(1) or (False, "eval")
        self.assertEqual(self.po_ci(46, start, now=self.LATER + 60), "stop:eval asked")
        self.assertEqual(calls, [])
        self.assertEqual(self.po_ci(46, start, sha="n" * 40), "review:eval")

    def test_eval_start_in_progress_is_not_doubled(self):
        """HOM-788 A5 (review 111d6e33 B5): sweep and CI-triggered start never ask at once; an
        answer that came in between counts for the other side."""
        prs, state, inner = [pr(47)], {}, []
        self.sweep(state, prs, self.GREEN, NOW, None)

        def slow(p, i):
            inner.append(self.po_ci(47, lambda p, i: self.fail("doubled")))
            return False, "eval"
        self.sweep(state, prs, self.GREEN, self.LATER, slow)
        self.assertEqual(inner, ["stop:start in progress"])

        prs, state, did = [pr(48)], {}, []
        self.sweep(state, prs, self.GREEN, NOW, None)

        def slow_ci(p, i):
            did.append(self.sweep(state, prs, self.GREEN, self.LATER, lambda p, i: self.fail("doubled")))
            return False, "eval"
        self.assertEqual(self.po_ci(48, slow_ci), "review:eval")
        self.assertEqual(did, [{"48": "start in progress"}])

        # the sweep planned its start before the CI-triggered one answered
        prs, state, did = [pr(49)], {}, []
        self.sweep(state, prs, self.GREEN, NOW, None)
        plan = pp.review_plan

        def late(*a):
            out = plan(*a)
            self.po_ci(49, lambda p, i: (False, "eval"))
            return out
        pp.review_plan = late
        try:
            did = self.sweep(state, prs, self.GREEN, self.LATER, lambda p, i: self.fail("doubled"))
        finally:
            pp.review_plan = plan
        self.assertEqual(did, {"49": "eval asked"})

    def test_eval_attempts_survive_a_killed_sweep(self):
        """HOM-788 A5 (review 111d6e33 B5): the count is on disk after every answer, so a timer run
        killed before it saved its state (or a lost state) does not start from zero."""
        calls = []
        start = lambda p, i: calls.append(1) or (False, "eval")
        prs, saved, t = [pr(51)], {}, self.LATER
        self.sweep(saved, prs, self.GREEN, NOW, start)
        for i in range(12):
            self.sweep(json.loads(json.dumps(saved)), prs, self.GREEN, t + i * 600, start)
        self.assertEqual(len(calls), 1 + pp.EVAL_RETRIES)

    def test_eval_mark_goes_with_the_closed_pr(self):
        """HOM-788: marks and locks of PRs that are no longer open are removed, open ones stay
        (a mark deleted by age would reset the cap)."""
        for n in (52, 53):
            self.po_ci(n, lambda p, i: (False, "eval"))
        self.sweep({}, [], self.GREEN, NOW, None)  # fresh: maybe a PR newer than the list
        self.assertIn("eval-asked-53", os.listdir(pp.STATE_DIR))
        old = time.time() - 3 * 86400
        for name in os.listdir(pp.STATE_DIR):
            os.utime(os.path.join(pp.STATE_DIR, name), (old, old))
        self.po_ci(52, lambda p, i: self.fail("asked again"))
        self.sweep({}, [pr(52)], self.GREEN, NOW, None)
        names = os.listdir(pp.STATE_DIR)
        self.assertIn("eval-asked-52", names)
        self.assertEqual([n for n in names if n.endswith("-53")], [])

    def test_eval_start_uses_a_start_slot(self):
        """HOM-788 (review 297fca59 B1): an exit 11 may have started an eval, so it takes a slot."""
        calls = []
        start = lambda p, issue: calls.append(p["number"]) or (False, "eval")
        prs, state = [pr(n) for n in range(50, 55)], {}
        self.sweep(state, prs, self.GREEN, NOW, start)
        self.sweep(state, prs, self.GREEN, self.LATER, start)
        self.assertEqual(len(calls), pp.REVIEWS_PER_RUN)

    def test_start_names_the_scheduled_head(self):
        """HOM-788 A5 (review 23164258 B5): pr-review gets the scheduled SHA; another head (exit
        12) is no attempt of the old one."""
        class R:
            def __init__(self, rc, out="issue text long enough for the check"):
                self.returncode, self.stdout, self.stderr = rc, out, ""
        seen, old = [], pp.subprocess.run

        def fake(cmd, **kw):
            if pp.LINEAR in cmd:
                return R(0)
            seen.append(kw["env"])
            return R(12, "")
        try:
            pp.subprocess.run = fake
            self.assertEqual(pp.start_review(pr(1), "HOM-1"), (False, "head moved"))
        finally:
            pp.subprocess.run = old
        self.assertEqual(seen[0]["PR_REVIEW_GLOWICA"], "h" * 40)
        self.assertIn("PATH", seen[0])

    def test_head_moved_is_no_eval_attempt(self):
        answers = iter([(False, "eval"), (False, "head moved")])
        prs, state, t = [pr(55)], {}, self.LATER
        self.sweep(state, prs, self.GREEN, NOW, None)
        self.sweep(state, prs, self.GREEN, t, lambda p, i: next(answers))
        self.sweep(state, prs, self.GREEN, t + 600, lambda p, i: next(answers))
        self.assertEqual(state["review"]["55"]["eval"], 1)
        self.assertEqual(pp.eval_asked(55, "h" * 40)[0], 1)

    def test_exit_8_of_the_eval_is_named(self):
        """HOM-788 A5: exit 8 tells form findings and a refused eval apart."""
        class R:
            def __init__(self, rc, out="issue text long enough for the check", err=""):
                self.returncode, self.stdout, self.stderr = rc, out, err
        old = pp.subprocess.run
        try:
            pp.subprocess.run = lambda cmd, **kw: R(0) if pp.LINEAR in cmd else R(
                8, "", "pr-review: PR #1 ewaluacja: agent-eval-rfc FAIL")
            self.assertEqual(pp.start_review(pr(1), "HOM-1"), (True, "eval refused (HOM-788)"))
        finally:
            pp.subprocess.run = old

    def test_start_review_exit_codes(self):
        """Exit 5, 6 and 8 (HOM-645 form findings) are handled for the head; others retry."""
        class R:
            def __init__(self, rc, out="issue text long enough for the check"):
                self.returncode, self.stdout, self.stderr = rc, out, ""
        old = pp.subprocess.run
        try:
            for rc, want in ((5, (True, "run limit")), (6, (True, "already reviewed")),
                             (8, (True, "form findings (HOM-645)")),
                             (11, (False, "eval")), (3, (False, "pr-review exit 3"))):
                calls = []
                pp.subprocess.run = lambda cmd, **kw: calls.append(cmd) or (
                    R(0) if pp.LINEAR in cmd else R(rc, ""))
                self.assertEqual(pp.start_review(pr(1), "HOM-1"), want, rc)
        finally:
            pp.subprocess.run = old


class StartTimeout(unittest.TestCase):
    """HOM-728 (review ab97957a B1): an Orca start may wait for the registry (rejestr TIMEOUT)
    and then recover the run (RECOVER_S); the timer must not kill pr-review before that, and a
    start that still times out is a retry for this PR, not an error for the whole sweep."""

    def test_start_timeout_covers_orca_start_recovery(self):
        sys.path.insert(0, os.path.join(HERE, "..", "..", "scripts", "orca"))
        try:
            import rejestr
        finally:
            sys.path.pop(0)
        # Cezar GET /runs, Orca GET /runs, POST /runs, recovery, plus gh and margin
        self.assertGreaterEqual(pp.START_TIMEOUT, 3 * rejestr.TIMEOUT + rejestr.RECOVER_S + 60)
        self.assertLess(pp.START_TIMEOUT * pp.REVIEWS_PER_RUN, 1800)  # TimeoutStartSec

    def test_start_timeout_is_a_retry(self):
        class R:
            returncode, stdout, stderr = 0, "issue text long enough for the check", ""
        seen = []

        def run(cmd, **kw):
            if pp.LINEAR in cmd:
                return R()
            seen.append(kw.get("timeout"))
            raise subprocess.TimeoutExpired(cmd, kw.get("timeout"))
        old = pp.subprocess.run
        try:
            pp.subprocess.run = run
            self.assertEqual(pp.start_review(pr(1), "HOM-1"), (False, "pr-review timeout"))
        finally:
            pp.subprocess.run = old
        self.assertEqual(seen, [pp.START_TIMEOUT])


class CollectStuck(unittest.TestCase):
    """HOM-758: a finished review started with --no-wait that nobody collected gets its verdict."""
    RUN = "0cc84295"

    def status(self, desc="Recenzja trwa (przebieg 0cc84295)", state="pending", ctx="Cezar review"):
        return {"context": ctx, "state": state, "description": desc}

    def stuck(self, statuses, prs=None):
        return pp.stuck_reviews(prs or [pr(783)], lambda sha: statuses)

    def test_a1_finished_run_collected_once(self):
        stuck = self.stuck([self.status(), self.status(ctx="CI", state="success", desc="x")])
        self.assertEqual(stuck, [(783, "h" * 40, "Cezar review", self.RUN)])
        calls, state = [], {}
        collect = lambda run: calls.append(run) or "pass"
        did = pp.collect_sweep(state, stuck, NOW, collected=set(), alive=(set(), set()), collect=collect)
        self.assertEqual(did, {"0cc84295": "pass"})
        pp.collect_sweep(state, stuck, NOW + 300, collected=set(), alive=(set(), set()), collect=collect)
        self.assertEqual(calls, [self.RUN])                           # once per run

    def test_a1_second_review_context_and_ledger_known_run(self):
        stuck = self.stuck([self.status(ctx="Cezar review B", desc="Recenzja trwa (przebieg b9224432)")])
        self.assertEqual(stuck, [(783, "h" * 40, "Cezar review B", "b9224432")])
        calls = []
        did = pp.collect_sweep({}, stuck, NOW, collected={"b9224432-full-id"}, alive=(set(), set()),
                               collect=lambda run: calls.append(run) or "pass")
        self.assertEqual((did, calls), ({}, []))                      # verdict already in the ledger

    def test_a2_running_run_untouched_and_retried(self):
        stuck = self.stuck([self.status()])
        calls, state = [], {}
        collect = lambda run: calls.append(run) or "running"
        pp.collect_sweep(state, stuck, NOW, collected=set(), alive=(set(), set()), collect=collect)
        pp.collect_sweep(state, stuck, NOW + 300, collected=set(), alive=(set(), set()), collect=collect)
        self.assertEqual(calls, [self.RUN, self.RUN])                 # not marked: asked again later

    def test_a2_limit_stop_and_final_statuses_not_selected(self):
        for st in (self.status(desc="Przerwane limitem; Cezar wznowi przebieg 0cc84295"),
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
        ps = ("/usr/bin/python3 /home/claude/homelab/scripts/agent/pr-review --result 0cc84295-aaaa\n"
              "python3 scripts/agent/pr-review 790 --issue-file /tmp/i.md\n"
              "python3 scripts/agent/pr-review 791 --issue-file /tmp/i.md --no-wait\n"
              "python3 scripts/agent/pr-review --drugi 792 --issue-file f\n"
              "vim scripts/agent/pr-review\n")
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
        stuck = [(i, "h" * 40, "Cezar review", "%08x" % i) for i in range(1, 8)]
        calls, state = [], {}
        collect = lambda run: calls.append(run) or "error 3"
        pp.collect_sweep(state, stuck, NOW, collected=set(), alive=(set(), set()), collect=collect)
        self.assertEqual(len(calls), pp.COLLECTS_PER_RUN)
        pp.collect_sweep(state, stuck[:1], NOW + 60, collected=set(), alive=(set(), set()), collect=collect)
        self.assertEqual(len(calls), pp.COLLECTS_PER_RUN)            # error waits for the retry
        pp.collect_sweep(state, stuck[:1], NOW + pp.REVIEW_RETRY_MIN * 60, collected=set(),
                         alive=(set(), set()), collect=collect)
        self.assertEqual(len(calls), pp.COLLECTS_PER_RUN + 1)


class PoCi(unittest.TestCase):
    """HOM-604: a push starts a waiter that reviews on the CI-green event."""
    S = "h" * 40

    def test_decision(self):
        d = pp.po_ci_decision
        self.assertEqual(d(pr(5), self.S, [], set()), "wait")
        self.assertEqual(d(pr(5), self.S, [run(self.S, "", status="in_progress")], set()), "wait")
        self.assertEqual(d(pr(5), self.S, [run(self.S, "success")], set()), "review")
        self.assertEqual(d(pr(5), self.S, [run(self.S, "failure")], set()), "stop:red")
        self.assertEqual(d(pr(5), self.S, [run(self.S, "success")], {5}), "stop:reviewed")
        self.assertEqual(d(pr(5, sha="n" * 40), self.S, [], set()), "stop:newer head")
        self.assertEqual(d(pr(5, who=BOT), self.S, [], set()), "stop:renovate")
        self.assertEqual(d(dict(pr(5), state="MERGED"), self.S, [], set()), "stop:not open")

    def go(self, views, runs, clock=None):
        views, started, slept = list(views), [], []
        t = [NOW]
        def tick(s):
            slept.append(s)
            t[0] += s
        with tempfile.TemporaryDirectory() as d:
            old = pp.STATE_DIR
            pp.STATE_DIR = d
            try:
                out = pp.po_ci(5, sleep=tick, clock=clock or (lambda: t[0]),
                               view=lambda: views.pop(0) if len(views) > 1 else views[0],
                               runs_of=lambda sha: runs.pop(0) if len(runs) > 1 else runs[0],
                               reviewed=lambda: set(),
                               start=lambda p, i: (started.append((p["number"], i)) or (True, "started ab")))
                again = pp.po_ci(5, sleep=tick, clock=lambda: t[0], view=lambda: pr(5),
                                 runs_of=lambda sha: [], reviewed=set, start=None)
            finally:
                pp.STATE_DIR = old
        return out, again, started, slept

    def test_waits_then_reviews_at_once_on_green(self):
        out, again, started, slept = self.go([pr(5)], [[], [run(self.S, "", status="in_progress")],
                                                       [run(self.S, "success")]])
        self.assertEqual(out["wynik"], "review:started ab")
        self.assertEqual(started, [(5, "HOM-5")])
        self.assertEqual(len(slept), 2)  # reviewed on the first green look, no 20 min grace
        self.assertEqual(again["wynik"], "stop:already waiting")  # one waiter per PR+SHA

    def test_newer_push_ends_the_wait(self):
        out, _, started, _ = self.go([pr(5), pr(5, sha="n" * 40)], [[]])
        self.assertEqual(out["wynik"], "stop:newer head")
        self.assertEqual(started, [])

    def test_timeout(self):
        out, _, started, slept = self.go([pr(5)], [[]])
        self.assertEqual(out["wynik"], "stop:timeout")
        self.assertEqual(sum(slept), pp.PO_CI_MAX_MIN * 60)


class RunningReview(unittest.TestCase):
    def test_started_review_counts_for_newer_heads(self):
        with tempfile.TemporaryDirectory() as d:
            old = pp.STATE_DIR
            pp.STATE_DIR = d
            try:
                open(os.path.join(d, "review-started-7"), "w").close()
                self.assertEqual(pp.running_reviews(), {7})
                self.assertEqual(pp.running_reviews(time.time() + pp.REVIEW_RUNNING_H * 3600 + 1), set())
            finally:
                pp.STATE_DIR = old


if __name__ == "__main__":
    unittest.main()
