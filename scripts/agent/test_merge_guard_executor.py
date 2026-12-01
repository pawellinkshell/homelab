#!/usr/bin/env python3
"""Tests of merge-guard K3 (HOM-819): live classes, the executor of class C, the old PR timer's
skip of class C and pr-review's one retry switch. No network, no gh, no process.

python3 scripts/agent/test_merge_guard_executor.py
"""
import importlib.machinery
import importlib.util
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.realpath(__file__))
sys.path.insert(0, HERE)
from merge_guard import __main__ as cli  # noqa: E402
from merge_guard import engine, executor as ex, github_reporter as gr, shadow, sources, tryb  # noqa: E402
from merge_guard.model import Action, Facts, Result, Stage, State, UsageSignal  # noqa: E402

HEAD = "a" * 40
T0 = 1_800_000_000.0
RUN = "abcdef12-3456-7890-abcd-ef1234567890"
LIVE_C = frozenset({"C"})


def load_file(name, path):
    loader = importlib.machinery.SourceFileLoader(name, path)
    mod = importlib.util.module_from_spec(importlib.util.spec_from_loader(name, loader))
    loader.exec_module(mod)
    return mod


class PR:
    """One open PR whose facts the test changes between ticks."""

    def __init__(self, number, klasa="C", needs_eval=False, sha=HEAD):
        self.number, self.klasa, self.needs_eval, self.sha = number, klasa, needs_eval, sha
        self.results, self.running = [], set()

    def add(self, stage, state, at, reset_at=None):
        self.results.append(Result(self.sha, stage, state, at, reset_at=reset_at))

    def facts(self, now):
        intake = Result(self.sha, Stage.INTAKE, State.PASS, now, klasa=self.klasa,
                        needs_eval=self.needs_eval)
        return Facts(self.number, self.sha, tuple([intake] + self.results),
                     frozenset((self.sha, s) for s in self.running), url="https://x/pull/%d" % self.number)


class FakeSource:
    def __init__(self, prs):
        self.prs, self.signal_value = {p.number: p for p in prs}, None

    def open_prs(self):
        return [{"number": n, "title": "Zmiana (HOM-%d)" % n, "sha": p.sha, "body": "Closes HOM-%d" % n}
                for n, p in self.prs.items()]

    def facts(self, pr, now):
        return self.prs[pr["number"]].facts(now)

    def signal(self, now):
        return self.signal_value


class Calls:
    """The runner and the spawner given to the executor: they record and answer."""

    def __init__(self):
        self.runs, self.spawns, self.review = [], [], (0, "started run %s for PR" % RUN, "")

    def run(self, argv, **kw):
        ex.check_exec(argv)
        self.runs.append((list(argv), kw.get("env") or {}))
        if argv[1] == ex.LINEAR:
            return subprocess.CompletedProcess(argv, 0, "HOM-1 Tytuł\n\nKryteria akceptacji: A1 ...", "")
        code, out, err = self.review
        return subprocess.CompletedProcess(argv, code, out, err)

    def spawn(self, argv, log, env=None):
        ex.check_exec(argv)
        self.spawns.append(list(argv))

    def reviews(self):
        return [(a, e) for a, e in self.runs if a[1] == ex.PR_REVIEW]


class FakeWriter:
    def __init__(self):
        self.calls = []

    def call(self, method, path, payload):
        self.calls.append((method, path, payload))
        return {"id": 7}


class Sandbox(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = tmp.name
        self.log = os.path.join(self.dir, "decisions.jsonl")
        self.now = T0
        self.calls = Calls()
        self.evals = {"state": "brak", "started": 0, "reads": 0}
        self.writer = FakeWriter()
        self.out = []
        self.restart()

    def restart(self):
        """A new process: new objects, the same files."""
        self.effector = shadow.ShadowEffector(self.log, out=self.out.append, clock=lambda: self.now)
        self.executor = ex.Executor(ex.state_path(self.log), run=self.calls.run, spawn=self.calls.spawn,
                                    eval_state=self.eval_state, eval_start=self.eval_start,
                                    clock=lambda: self.now, out=self.out.append)
        self.reporter = gr.Reporter(self.writer, gr.report_path(self.log), plan=lambda: "Max",
                                    out=self.out.append)

    def eval_state(self, pr, sha):
        self.evals["reads"] += 1
        return self.evals["state"], ""

    def eval_start(self, pr, sha):
        self.evals["started"] += 1
        self.evals["state"] = "trwa"
        return "trwa", "started run 1234"

    def tick(self, source, live=LIVE_C, report_all=False, advance=300):
        self.now += advance
        ok = cli.tick(source, self.effector, self.now, out=self.out.append, interval=300,
                      reporter=self.reporter, executor=self.executor, live=live,
                      report_all=report_all)
        self.assertTrue(ok)
        with open(shadow.snapshot_path(self.log), encoding="utf-8") as f:
            return {r["pr"]: r for r in json.load(f)["prs"]}

    def lines(self):
        with open(self.log, encoding="utf-8") as f:
            return [json.loads(x) for x in f]

    def executed(self):
        return [x for x in self.lines() if x.get("executed")]

    def statuses(self, pr_sha=HEAD):
        return [p for m, path, p in self.writer.calls if path == "statuses/%s" % pr_sha]


# ---------- the switch ----------

class LiveClasses(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.file = os.path.join(tmp.name, "merge-guard")

    def write(self, text):
        with open(self.file, "w", encoding="utf-8") as f:
            f.write(text)

    def test_empty_or_missing_is_shadow(self):
        self.assertEqual(tryb.live_classes({}, self.file)[0], frozenset())
        self.write("CLAUDE_CONFIG_DIR=/x\n")
        self.assertEqual(tryb.live_classes({}, self.file)[0], frozenset())

    def test_c_from_the_file(self):
        self.write("# K3\nMERGE_GUARD_LIVE_CLASSES=c\n")
        self.assertEqual(tryb.live_classes({}, self.file)[0], LIVE_C)
        self.write('MERGE_GUARD_LIVE_CLASSES="C"\n')
        self.assertEqual(tryb.live_classes({}, self.file)[0], LIVE_C)

    def test_a_and_b_are_not_live_in_k3(self):
        self.write("MERGE_GUARD_LIVE_CLASSES=A,B,C,X\n")
        live, notes = tryb.live_classes({}, self.file)
        self.assertEqual(live, LIVE_C)
        self.assertEqual(len(notes), 3)

    def test_the_fuse(self):
        self.write("MERGE_GUARD_LIVE_CLASSES=C\nSHADOW_MODE=all\n")
        self.assertEqual(tryb.live_classes({}, self.file)[0], frozenset())
        self.write("MERGE_GUARD_LIVE_CLASSES=C\n")
        self.assertEqual(tryb.live_classes({"SHADOW_MODE": "all"}, self.file)[0], frozenset())
        self.assertEqual(tryb.live_classes({"SHADOW_MODE": "1"}, self.file)[0], LIVE_C)

    def test_a8_removing_c_from_the_file_wins_over_the_process_env(self):
        """The process started with C (EnvironmentFile); the file no longer has it: shadow."""
        self.write("MERGE_GUARD_LIVE_CLASSES=C\n")
        env = {"MERGE_GUARD_LIVE_CLASSES": "C"}
        self.assertEqual(tryb.live_classes(env, self.file)[0], LIVE_C)
        self.write("CLAUDE_CONFIG_DIR=/x\n")
        self.assertEqual(tryb.live_classes(env, self.file)[0], frozenset())
        # no file at all: the process environment
        self.assertEqual(tryb.live_classes(env, self.file + ".none")[0], LIVE_C)

    def test_describe(self):
        self.assertEqual(tryb.describe(LIVE_C), "Klasa C: LIVE · Klasy A, B: SHADOW")
        self.assertEqual(tryb.describe(frozenset()), "Klasy A, B, C: SHADOW")
        self.assertEqual(tryb.class_modes(LIVE_C), {"A": "SHADOW", "B": "SHADOW", "C": "LIVE"})

    def test_shadow_mode_zero_still_refused(self):
        with self.assertRaises(NotImplementedError):
            shadow.make_effector({"SHADOW_MODE": "0"}, "/tmp/x")


# ---------- pure mappings ----------

class Mappings(unittest.TestCase):
    def test_review_exit_codes(self):
        want = {0: ("started", None), 6: ("exists", None), 12: ("moved", None),
                7: ("result", State.LIMIT), 8: ("result", State.FAIL), 5: ("result", State.UNKNOWN),
                3: ("result", State.UNKNOWN), None: ("result", State.UNKNOWN),
                11: ("result", State.UNKNOWN)}
        for code, (what, state) in want.items():
            got = ex.review_outcome(code, "started run %s for PR #1" % RUN if code == 0 else "", "x")
            self.assertEqual(got[:2], (what, state), code)
        self.assertEqual(ex.review_outcome(0, "started run %s" % RUN)[2], RUN)
        self.assertEqual(ex.review_outcome(0, "no id")[:2], ("result", State.UNKNOWN))

    def test_eval_states(self):
        self.assertEqual(ex.eval_fact("przeszla"), (State.PASS, False))
        self.assertEqual(ex.eval_fact("niepotrzebna"), (State.PASS, False))
        self.assertEqual(ex.eval_fact("odmowa"), (State.FAIL, False))
        self.assertEqual(ex.eval_fact("trwa"), (None, True))
        self.assertEqual(ex.eval_fact("brak"), (None, False))
        self.assertEqual(ex.eval_fact("nieczytelne"), (None, False))

    def test_check_exec(self):
        py = sys.executable
        for ok in ([py, ex.ETAP2, "12"], [py, ex.LINEAR, "get", "HOM-1"],
                   [py, ex.PR_REVIEW, "12", "--issue-file", "/f", "--no-wait"],
                   [py, ex.PR_REVIEW, "--result", RUN]):
            self.assertEqual(ex.check_exec(ok), ok)
        for bad in ([py, ex.PR_REVIEW, "12", "--issue-file", "/f"],          # waits: never
                    [py, ex.PR_REVIEW, "12", "--issue-file", "/f", "--owner-approved"],
                    [py, os.path.join(ex.AGENT, "automerge"), "12"],
                    ["/bin/sh", ex.ETAP2, "12"], [py, ex.ETAP2, "12; rm"],
                    [py, ex.PR_REVIEW, "--result", "x; rm -rf"], [py, ex.LINEAR, "set", "HOM-1"]):
            with self.assertRaises(ex.ExecViolation):
                ex.check_exec(bad)

    def test_unit_keeps_detached_workers(self):
        unit = os.path.join(sources.ROOT, "deploy", "merge-guard", "merge-guard.service")
        with open(unit, encoding="utf-8") as f:
            text = f.read()
        self.assertIn("KillMode=process", text)
        self.assertIn("EnvironmentFile=-/etc/default/merge-guard", text)


# ---------- the flow of class C ----------

class ClassC(Sandbox):
    def test_a1_from_intake_to_owner_merge(self):
        pr = PR(1)
        src = FakeSource([pr])
        rows = self.tick(src)                               # ci + run_checks start
        self.assertEqual(rows[1]["action"], "START")
        self.assertEqual(rows[1]["mode"], "LIVE")
        self.assertEqual(self.calls.spawns, [[sys.executable, ex.ETAP2, "1"]])
        pr.add(Stage.CI, State.PASS, self.now)
        pr.add(Stage.CHECKS, State.PASS, self.now)
        rows = self.tick(src)                               # the review starts
        self.assertEqual((rows[1]["action"], rows[1]["stages"]), ("START", ["recenzja_claude"]))
        (argv, env), = self.calls.reviews()
        self.assertEqual(argv[2:3] + argv[3:], ["1", "--issue-file", argv[4], "--no-wait"])
        self.assertEqual((env["PR_REVIEW_GLOWICA"], env["PR_REVIEW_EWALUACJA"]), (HEAD, "none"))
        self.assertNotIn("PR_REVIEW_PONOWKA", env)
        self.assertIn([sys.executable, ex.PR_REVIEW, "--result", RUN], self.calls.spawns)
        pr.running.add(Stage.REVIEW_CLAUDE)
        self.assertEqual(self.tick(src)[1]["action"], "WAIT")
        pr.running.clear()
        pr.add(Stage.REVIEW_CLAUDE, State.PASS, self.now)
        rows = self.tick(src)
        self.assertEqual(rows[1]["action"], "ASK_OWNER_MERGE")
        facts = engine.decide(pr.facts(self.now), self.now)
        self.assertEqual(gr.outcome(pr.facts(self.now), facts, rows[1]).conclusion, "action_required")
        self.assertEqual(self.statuses()[-1]["state"], "pending")   # action_required as a status
        self.assertIn("Czeka na właściciela", self.statuses()[-1]["description"])
        body = [p["body"] for m, path, p in self.writer.calls if "comments" in path][-1]
        self.assertIn("Dla właściciela:** wszystkie bramy zaliczone", body)
        self.assertIn("tryb **LIVE**", body)
        self.assertEqual(self.tick(src)[1]["action"], "WAIT_OWNER")
        actions = [(x["action"], x["stage"], x["outcome"]) for x in self.executed()]
        self.assertIn(("ASK_OWNER_MERGE", "scalenie", "reported"), actions)
        self.assertFalse([x for x in self.executed() if x["action"] in ("MERGE", "DEPLOY")])
        for x in self.executed():
            self.assertTrue(x["key"].startswith("mg:1:"), x)
            self.assertEqual(x["mode"], "live")
        self.assertEqual(len(self.calls.reviews()), 1)

    def test_a2_classes_a_and_b_get_no_write(self):
        prs = [PR(2, "A"), PR(3, "B")]
        src = FakeSource(prs)
        for _ in range(3):
            rows = self.tick(src)
        self.assertEqual([rows[2]["action"], rows[3]["action"]], ["START", "START"])
        self.assertEqual((rows[2]["mode"], rows[3]["mode"]), ("SHADOW", "SHADOW"))
        self.assertEqual((self.calls.runs, self.calls.spawns, self.writer.calls), ([], [], []))
        self.assertEqual(self.executed(), [])
        self.assertTrue(all(x.get("mode") == "shadow" for x in self.lines()))

    def test_a2_class_c_without_the_switch_is_shadow(self):
        src = FakeSource([PR(4)])
        rows = self.tick(src, live=frozenset())
        self.assertEqual(rows[4]["mode"], "SHADOW")
        self.assertEqual((self.calls.runs, self.calls.spawns, self.writer.calls), ([], [], []))

    def test_a3_ticks_and_a_restart_repeat_nothing(self):
        pr = PR(5)
        pr.add(Stage.CI, State.PASS, T0)
        pr.add(Stage.CHECKS, State.PASS, T0)
        src = FakeSource([pr])
        self.tick(src)
        self.tick(src)
        self.restart()
        self.tick(src)
        self.restart()
        self.tick(src, advance=60)
        self.assertEqual(len(self.calls.reviews()), 1)
        self.assertEqual(len(self.calls.spawns), 1)
        self.assertEqual(len(self.executed()), 1)
        with open(ex.state_path(self.log), encoding="utf-8") as f:
            keys = json.load(f)["keys"]
        self.assertEqual(list(keys), ["mg:5:%s:recenzja_claude:start:0" % HEAD])

    def test_a3_the_key_is_on_disk_before_the_process_starts(self):
        pr = PR(6)
        pr.add(Stage.CI, State.PASS, T0)
        pr.add(Stage.CHECKS, State.PASS, T0)
        seen = []

        def run(argv, **kw):
            if argv[1] == ex.PR_REVIEW:
                with open(ex.state_path(self.log), encoding="utf-8") as f:
                    seen.append(json.load(f)["keys"])
            return self.calls.run(argv, **kw)
        self.executor.run = run
        self.tick(FakeSource([pr]))
        self.assertEqual(list(seen[0].values())[0]["outcome"], "starting")

    def test_a4_one_retry_then_the_owner(self):
        pr = PR(7)
        pr.add(Stage.CI, State.PASS, T0)
        pr.add(Stage.CHECKS, State.PASS, T0)
        src = FakeSource([pr])
        self.tick(src)
        pr.add(Stage.REVIEW_CLAUDE, State.UNKNOWN, self.now + 1)
        rows = self.tick(src)
        self.assertEqual(rows[7]["action"], "RETRY")
        self.assertEqual(self.calls.reviews()[-1][1]["PR_REVIEW_PONOWKA"], HEAD)
        self.tick(src)                                   # the retry runs: nothing new
        self.assertEqual(len(self.calls.reviews()), 2)
        pr.add(Stage.REVIEW_CLAUDE, State.UNKNOWN, self.now + 1)
        rows = self.tick(src)
        self.assertEqual(rows[7]["action"], "ESCALATE")
        self.assertEqual(self.statuses()[-1]["state"], "pending")
        body = [p["body"] for m, path, p in self.writer.calls if "comments" in path][-1]
        self.assertIn("Dla właściciela:** eskalacja (recenzja_claude)", body)
        self.assertEqual(self.tick(src)[7]["action"], "WAIT_OWNER")
        self.assertEqual(len(self.calls.reviews()), 2)

    def test_a4_a_failed_start_is_a_nieznane_and_retried_once(self):
        pr = PR(8)
        pr.add(Stage.CI, State.PASS, T0)
        pr.add(Stage.CHECKS, State.PASS, T0)
        src = FakeSource([pr])
        self.calls.review = (3, "", "Orca: registry down")
        self.tick(src)
        self.assertEqual(self.tick(src)[8]["action"], "RETRY")
        self.assertEqual(self.tick(src)[8]["action"], "ESCALATE")
        self.assertEqual(len(self.calls.reviews()), 2)

    def test_a4_watchdog_ends_a_silent_start(self):
        pr = PR(9)
        src = FakeSource([pr])
        self.tick(src)                                   # etap2 spawned, ci: nothing to start
        self.assertEqual(self.tick(src)[9]["action"], "WAIT")
        rows = self.tick(src, advance=ex.WATCHDOG)
        self.assertEqual(rows[9]["action"], "RETRY")
        self.assertEqual(sorted(rows[9]["stages"]), ["ci", "run_checks"])
        self.assertEqual(len(self.calls.spawns), 2)

    def test_a4_watchdog_after_exit_6_with_an_older_limit(self):
        """An old LIMIT on the head must not answer a start that got exit 6."""
        pr = PR(19)
        pr.add(Stage.CI, State.PASS, T0)
        pr.add(Stage.CHECKS, State.PASS, T0)
        pr.add(Stage.REVIEW_CLAUDE, State.LIMIT, T0)
        src = FakeSource([pr])
        src.signal_value = UsageSignal(False, T0 + 1)
        self.calls.review = (6, "", "already reviewed (run 93076e67)")
        self.assertEqual(self.tick(src)[19]["action"], "START")
        self.assertEqual(self.tick(src)[19]["action"], "WAIT")
        rows = self.tick(src, advance=ex.WATCHDOG)
        self.assertEqual(rows[19]["action"], "RETRY")

    def test_a5_return_for_fix_once_and_the_round_limit(self):
        pr = PR(10)
        pr.add(Stage.CI, State.PASS, T0)
        pr.add(Stage.CHECKS, State.PASS, T0)
        pr.add(Stage.REVIEW_CLAUDE, State.FAIL, T0)
        src = FakeSource([pr])
        rows = self.tick(src)
        self.assertEqual((rows[10]["action"], rows[10]["rounds"]), ("RETURN_FOR_FIX", 1))
        self.assertEqual(self.statuses()[-1]["state"], "failure")
        self.assertEqual(self.tick(src)[10]["action"], "WAIT_PUSH")
        returns = [x for x in self.executed() if x["action"] == "RETURN_FOR_FIX"]
        self.assertEqual([x["key"] for x in returns], ["mg:10:%s:return" % HEAD])
        # four older heads failed too: the fifth round asks the owner
        for i in range(4):
            pr.results.append(Result("%d" % i * 40, Stage.REVIEW_CLAUDE, State.FAIL, T0))
        pr.sha = "f" * 40
        pr.results = [Result(r.sha, r.stage, r.state, r.at) for r in pr.results]
        pr.add(Stage.CI, State.PASS, T0)
        pr.add(Stage.CHECKS, State.PASS, T0)
        rows = self.tick(src)
        self.assertEqual(rows[10]["action"], "ESCALATE")
        self.assertTrue(rows[10]["exhausted"])
        self.assertEqual(self.calls.reviews(), [])
        self.assertEqual(self.statuses("f" * 40)[-1]["state"], "failure")

    def test_a6_limit_pause_and_resume_after_an_account_switch(self):
        pr = PR(11)
        pr.add(Stage.CI, State.PASS, T0)
        pr.add(Stage.CHECKS, State.PASS, T0)
        src = FakeSource([pr])
        src.signal_value = UsageSignal(True, self.now + 300, reset_at=self.now + 3 * 3600)
        rows = self.tick(src)
        self.assertEqual(rows[11]["action"], "HOLD_LIMIT")
        self.assertEqual(self.calls.reviews(), [])
        # the owner logs in to Max: a new free reading, no restart
        src.signal_value = UsageSignal(False, self.now + 300)
        rows = self.tick(src)
        self.assertEqual(rows[11]["action"], "START")
        self.assertEqual(len(self.calls.reviews()), 1)

    def test_a6_review_stopped_by_the_limit_resumes_on_a_free_reading(self):
        pr = PR(12)
        pr.add(Stage.CI, State.PASS, T0)
        pr.add(Stage.CHECKS, State.PASS, T0)
        src = FakeSource([pr])
        self.calls.review = (7, "", "hit your 5-hour limit")
        src.signal_value = UsageSignal(False, T0)          # old reading: older than the LIMIT
        self.tick(src)
        self.assertEqual(self.tick(src)[12]["action"], "HOLD_LIMIT")
        self.calls.review = (0, "started run %s" % RUN, "")
        src.signal_value = UsageSignal(False, self.now + 300)  # Pro → Max: free and newer
        self.assertEqual(self.tick(src)[12]["action"], "START")
        self.assertEqual(len(self.calls.reviews()), 2)

    def test_eval_only_after_the_review_passed(self):
        pr = PR(13, needs_eval=True)
        pr.add(Stage.CI, State.PASS, T0)
        pr.add(Stage.CHECKS, State.PASS, T0)
        src = FakeSource([pr])
        self.tick(src)
        pr.running.add(Stage.REVIEW_CLAUDE)
        self.tick(src)
        self.assertEqual((self.evals["reads"], self.evals["started"]), (0, 0))
        pr.running.clear()
        pr.add(Stage.REVIEW_CLAUDE, State.PASS, self.now)
        rows = self.tick(src)
        self.assertEqual((rows[13]["action"], rows[13]["stages"]), ("START", ["ewaluacja"]))
        self.assertEqual(self.evals["started"], 1)
        self.assertEqual(self.tick(src)[13]["action"], "WAIT")   # trwa = running
        self.evals["state"] = "przeszla"
        self.assertEqual(self.tick(src)[13]["action"], "ASK_OWNER_MERGE")
        self.assertEqual(self.evals["started"], 1)

    def test_eval_refused_returns_the_pr(self):
        pr = PR(14, needs_eval=True)
        for stage in (Stage.CI, Stage.CHECKS, Stage.REVIEW_CLAUDE):
            pr.add(stage, State.PASS, T0)
        self.evals["state"] = "odmowa"
        self.assertEqual(self.tick(FakeSource([pr]))[14]["action"], "RETURN_FOR_FIX")

    def test_log_and_snapshot_name_the_modes(self):
        src = FakeSource([PR(15), PR(16, "A")])
        self.tick(src)
        with open(shadow.snapshot_path(self.log), encoding="utf-8") as f:
            snap = json.load(f)
        self.assertEqual(snap["classes"], {"A": "SHADOW", "B": "SHADOW", "C": "LIVE"})
        self.assertEqual(snap["live_classes"], ["C"])
        modes = {x["pr"]: x["mode"] for x in self.lines() if not x.get("executed")}
        self.assertEqual(modes, {15: "live", 16: "shadow"})
        etap2, = [x for x in self.executed() if x["stage"] == "run_checks"]
        self.assertEqual((etap2["executed"], etap2["outcome"]), (True, "started"))
        self.assertEqual(etap2["key"], "mg:15:%s:run_checks:start:0" % HEAD)

    def test_report_all_off_reports_only_live_prs(self):
        src = FakeSource([PR(17), PR(18, "B")])
        self.tick(src)
        paths = {path for _, path, _ in self.writer.calls}
        self.assertIn("issues/17/comments", paths)
        self.assertNotIn("issues/18/comments", paths)


class PanelClasses(unittest.TestCase):
    def test_api_status_names_the_classes(self):
        from merge_guard import web
        with tempfile.TemporaryDirectory() as d:
            env_file = os.path.join(d, "merge-guard")
            with open(env_file, "w", encoding="utf-8") as f:
                f.write("MERGE_GUARD_LIVE_CLASSES=C\n")
            account = mock.Mock()
            account.read.return_value = {"state": "OK", "resets_at": None}
            panel = web.Panel(os.path.join(d, "decisions.jsonl"), account, {}, clock=lambda: T0,
                              env_file=env_file)
            status = panel.status()
            self.assertEqual(status["classes"], {"A": "SHADOW", "B": "SHADOW", "C": "LIVE"})
            self.assertEqual(status["classes_text"], "Klasa C: LIVE · Klasy A, B: SHADOW")
            self.assertEqual(status["mode"], "LIVE")
            with open(env_file, "w", encoding="utf-8") as f:
                f.write("\n")
            self.assertEqual(panel.status()["mode"], "SHADOW_MODE")


# ---------- the old path ----------

class OldTimerSkipsClassC(unittest.TestCase):
    """A7: pr-powiadomienia starts no review of a class C PR while C is live."""

    def setUp(self):
        self.pp = load_file("pr_pow_k3", os.path.join(sources.ROOT, "deploy", "claude-usage",
                                                      "pr-powiadomienia"))
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.file = os.path.join(tmp.name, "merge-guard")
        self.pp.MERGE_GUARD_ENV = self.file
        self.pp.MERGE_GUARD_TRYB = os.path.join(sources.HERE, "tryb.py")
        # HOM-823: start_review reads the process env (the fuse): none of the host's leaks in
        patcher = mock.patch.dict(os.environ)
        patcher.start()
        self.addCleanup(patcher.stop)
        for key in ("SHADOW_MODE", "MERGE_GUARD_LIVE_CLASSES"):
            os.environ.pop(key, None)

    def write(self, text):
        with open(self.file, "w", encoding="utf-8") as f:
            f.write(text)

    def test_owns_only_class_c_while_live(self):
        self.write("MERGE_GUARD_LIVE_CLASSES=C\n")
        self.assertTrue(self.pp.merge_guard_owns(1, env={}, klasa_of=lambda n: "C"))
        self.assertFalse(self.pp.merge_guard_owns(1, env={}, klasa_of=lambda n: "A"))
        self.assertFalse(self.pp.merge_guard_owns(1, env={}, klasa_of=lambda n: "B"))

        def broken(n):
            raise RuntimeError("gh: HTTP 502")
        self.assertFalse(self.pp.merge_guard_owns(1, env={}, klasa_of=broken))
        self.write("MERGE_GUARD_LIVE_CLASSES=C\nSHADOW_MODE=all\n")
        self.assertFalse(self.pp.merge_guard_owns(1, env={}, klasa_of=lambda n: "C"))
        self.write("\n")
        self.assertFalse(self.pp.merge_guard_owns(1, env={}, klasa_of=lambda n: "C"))

    def test_start_review_starts_nothing_for_class_c(self):
        self.write("MERGE_GUARD_LIVE_CLASSES=C\n")

        def forbidden(*a, **kw):
            raise AssertionError("a process: %r" % (a,))
        with mock.patch.object(self.pp, "pr_klasa", lambda n: "C"), \
                mock.patch.object(self.pp.subprocess, "run", forbidden), \
                mock.patch.object(self.pp.subprocess, "Popen", forbidden):
            self.assertEqual(self.pp.start_review({"number": 1}, "HOM-1"),
                             (False, "merge-guard K3 (klasa C)"))

    def test_a_class_c_draft_is_still_made_ready(self):
        """HOM-564: no draft waits; merge-guard holds drafts, so the timer readies it."""
        self.write("MERGE_GUARD_LIVE_CLASSES=C\n")
        calls = []

        def run(argv, **kw):
            calls.append(argv[1:])
            return subprocess.CompletedProcess(argv, 0, "", "")
        with mock.patch.object(self.pp, "pr_klasa", lambda n: "C"), \
                mock.patch.object(self.pp.subprocess, "run", run):
            self.assertEqual(self.pp.start_review({"number": 1, "isDraft": True}, "HOM-1"),
                             (False, "merge-guard K3 (klasa C)"))
        self.assertEqual(calls, [["pr", "ready", "1"]])

    def test_a8_rollback_gives_the_waiting_head_the_old_review(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.pp.STATE_DIR = tmp.name
        self.write("MERGE_GUARD_LIVE_CLASSES=C\n")
        sha, now = "h" * 40, 1_800_000_000
        prs = [{"number": 1, "title": "Zmiana (HOM-1)", "headRefOid": sha, "author": {"login": "x"},
                "isDraft": False}]
        runs = [{"headSha": sha, "status": "completed", "conclusion": "success",
                 "createdAt": "2026-11-17T10:00:00Z"}]
        state = {}
        later = now + self.pp.REVIEW_AFTER_MIN * 60
        self.pp.review_plan(state, prs, runs, set(), now)            # first green sight
        with mock.patch.object(self.pp, "pr_klasa", lambda n: "C"):
            did = self.pp.review_sweep(state, prs, runs, later, reviewed=set())
        self.assertEqual(did, {"1": "merge-guard K3 (klasa C)"})
        rec = state["review"]["1"]
        self.assertFalse(rec["done"])
        self.assertFalse(rec.get("eval"))
        self.write("\n")                                              # rollback: no C
        started = []
        did = self.pp.review_sweep(state, prs, runs, later + self.pp.REVIEW_RETRY_MIN * 60 + 1,
                                   reviewed=set(),
                                   start=lambda p, i: started.append(p["number"]) or (True, "started x"))
        self.assertEqual((started, did), ([1], {"1": "started x"}))

    def test_class_a_goes_the_old_way(self):
        self.write("MERGE_GUARD_LIVE_CLASSES=C\n")
        with mock.patch.object(self.pp, "pr_klasa", lambda n: "A"):
            self.assertEqual(self.pp.start_review({"number": 1}, None), (True, "no HOM-xx"))


class PrReviewRetry(unittest.TestCase):
    """pr-review's PR_REVIEW_PONOWKA: one more run of that exact head, MAX_RUNS still holds."""

    def setUp(self):
        self.pr = load_file("pr_review_k3", os.path.join(HERE, "pr-review"))
        self.pr.interrupted = lambda r: False
        self.pr.orca_checks_stop = lambda r: False
        self.pr.head_of = lambda r: (r["head"], 1)
        self.err = io.StringIO()

    def limits(self, runs, env):
        self.pr.pr_runs = lambda n, with_checks_stop=False: runs
        with mock.patch.dict(os.environ, env, clear=False), mock.patch("sys.stderr", self.err):
            os.environ.pop("PR_REVIEW_PONOWKA", None) if not env else None
            return self.pr.check_limits(1, HEAD, False)

    def test_reviewed_head_refused_without_the_switch(self):
        with self.assertRaises(SystemExit) as e:
            self.limits([{"id": "r1", "head": HEAD}], {})
        self.assertEqual(e.exception.code, 6)
        with self.assertRaises(SystemExit) as e:
            self.limits([{"id": "r1", "head": HEAD}], {"PR_REVIEW_PONOWKA": "b" * 40})
        self.assertEqual(e.exception.code, 6)

    def test_the_switch_allows_that_head(self):
        """One earlier run that ended without a verdict (engine error)."""
        run = {"id": "r1", "head": HEAD, "status": "failed", "_silnik": "orca"}
        self.assertEqual(len(self.limits([run], {"PR_REVIEW_PONOWKA": HEAD})), 1)

    def test_the_switch_never_replaces_a_verdict(self):
        """A FAIL (or PASS) of that head, a running run or a second run keep exit 6."""
        env = {"PR_REVIEW_PONOWKA": HEAD}
        fail = {"id": "r1", "head": HEAD, "status": "failed", "_silnik": "orca",
                "graphState": {"taken": ["checkout.ok", "verdict.fail"]}}
        done = {"id": "r1", "head": HEAD, "status": "done", "_silnik": "orca",
                "steps": [{"id": "verdict", "status": "done"}]}
        running = {"id": "r1", "head": HEAD, "status": "running", "_silnik": "orca"}
        error = {"id": "r1", "head": HEAD, "status": "failed", "_silnik": "orca"}
        for runs in ([fail], [done], [running], [error, dict(error, id="r2")]):
            with self.assertRaises(SystemExit) as e:
                self.limits(runs, env)
            self.assertEqual(e.exception.code, 6, runs)

    def test_the_switch_never_passes_max_runs(self):
        runs = [{"id": "r%d" % i, "head": "%d" % i * 40} for i in range(4)] + [{"id": "r9", "head": HEAD}]
        with self.assertRaises(SystemExit) as e:
            self.limits(runs, {"PR_REVIEW_PONOWKA": HEAD})
        self.assertEqual(e.exception.code, 5)


if __name__ == "__main__":
    unittest.main()
