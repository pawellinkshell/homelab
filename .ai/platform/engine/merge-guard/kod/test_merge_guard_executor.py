#!/usr/bin/env python3
"""Tests of merge-guard K3 (HOM-819) and K4 (HOM-821): live classes, the executor (class C, and
from K4 classes A and B with the Codex review and the eval after the reviews), the old PR timer's
skip of live classes and pr-review's switches. No network, no gh, no process.

python3 .ai/platform/engine/merge-guard/kod/test_merge_guard_executor.py
"""
import datetime as dt
import importlib.machinery
import importlib.util
import io
import hashlib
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
from test_merge_guard import old_base  # noqa: E402

HEAD = "a" * 40
T0 = 1_800_000_000.0
RUN = "abcdef12-3456-7890-abcd-ef1234567890"
LIVE_C = frozenset({"C"})
LIVE_ALL = frozenset({"A", "B", "C"})


def load_file(name, path):
    loader = importlib.machinery.SourceFileLoader(name, path)
    mod = importlib.util.module_from_spec(importlib.util.spec_from_loader(name, loader))
    loader.exec_module(mod)
    return mod


class PR:
    """One open PR whose facts the test changes between ticks."""

    def __init__(self, number, klasa="C", needs_eval=False, sha=HEAD):
        self.number, self.klasa, self.needs_eval, self.sha = number, klasa, needs_eval, sha
        self.body = "Closes HOM-%d" % number
        self.results, self.running = [], set()
        self.b_dismissed = False  # HOM-1251

    def add(self, stage, state, at, reset_at=None):
        self.results.append(Result(self.sha, stage, state, at, reset_at=reset_at))

    def facts(self, now):
        intake = Result(self.sha, Stage.INTAKE, State.PASS, now, klasa=self.klasa,
                        needs_eval=self.needs_eval)
        return Facts(self.number, self.sha, tuple([intake] + self.results),
                     frozenset((self.sha, s) for s in self.running), url="https://x/pull/%d" % self.number,
                     b_dismissed=self.b_dismissed)


class CiPR(PR):
    """HOM-833: a PR whose CI stage is read the way Source.facts reads it: sources.ci_facts over
    the workflow runs the runs search lists now (empty: the search lost the head)."""

    def __init__(self, number, **kw):
        super().__init__(number, **kw)
        self.runs = []

    def facts(self, now):
        f = super().facts(now)
        ci, ci_running = sources.ci_facts(self.sha, self.runs)
        return Facts(f.pr, f.sha, f.results + tuple(ci),
                     f.running | ({(self.sha, Stage.CI)} if ci_running else frozenset()), url=f.url)


def finished_run(conclusion, at):
    """A finished pr-checks.yml run of the head, ended at `at` (its updated_at)."""
    return {"id": 7, "run_attempt": 1, "status": "completed", "conclusion": conclusion,
            "path": sources.CI_WORKFLOW,
            "updated_at": dt.datetime.fromtimestamp(at, dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")}


class Stage2PR(PR):
    """HOM-2335: a PR whose stage 2 is read the way Source.facts reads it: sources.checks_facts over
    the saved result of the head. `save` writes it as etap2 does for a body; no finding = it passed."""

    def __init__(self, number, directory):
        super().__init__(number, "B")
        self.dir = directory
        self.add(Stage.CI, State.PASS, T0)

    def save(self, *findings, checks=True, plan=False):
        with open(os.path.join(self.dir, self.sha + ".json"), "w", encoding="utf-8") as f:
            json.dump({"sha": self.sha, "ok": not findings, "findings": findings,
                       "run_checks": {"ok": checks, "exit": 0 if checks else 1},
                       "plan_wdrozenia": {"ok": plan},
                       "body_sha256": hashlib.sha256(self.body.encode("utf-8")).hexdigest()}, f)

    def facts(self, now):
        f = super().facts(now)
        return Facts(f.pr, f.sha, f.results + tuple(sources.checks_facts(self.dir, self.sha)[0]),
                     f.running, url=f.url)


class FakeSource:
    """The facts of the PRs; the eval reading goes through the real sources.with_eval (K4)."""

    def __init__(self, prs):
        self.prs, self.signal_value = {p.number: p for p in prs}, None
        self.eval_reader = None

    def open_prs(self):
        return [{"number": n, "title": "Zmiana (HOM-%d)" % n, "sha": p.sha, "body": p.body}
                for n, p in self.prs.items()]

    def facts(self, pr, now):
        return sources.with_eval(self.prs[pr["number"]].facts(now), self.eval_reader, now)

    def signal(self, now):
        return self.signal_value


class Calls:
    """The runner and the spawner given to the executor: they record and answer."""

    def __init__(self):
        self.runs, self.spawns, self.review = [], [], (0, "started run %s for PR" % RUN, "")
        self.review_b = None  # the answer of a `--drugi` start, else `review`

    def run(self, argv, **kw):
        ex.check_exec(argv)
        self.runs.append((list(argv), kw.get("env") or {}))
        if argv[1] == ex.LINEAR:
            return subprocess.CompletedProcess(argv, 0, "HOM-1 Tytuł\n\nKryteria akceptacji: A1 ...", "")
        code, out, err = self.review_b if (ex.SECOND in argv and self.review_b) else self.review
        return subprocess.CompletedProcess(argv, code, out, err)

    def spawn(self, argv, log, env=None):
        ex.check_exec(argv)
        self.spawns.append(list(argv))

    def reviews(self, second=None):
        """pr-review starts; second=True only `--drugi` (Codex), False only the Claude review."""
        return [(a, e) for a, e in self.runs if a[1] == ex.PR_REVIEW
                and (second is None or (ex.SECOND in a) == second)]

    def linear(self):
        return [a for a, _ in self.runs if a[1] == ex.LINEAR]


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
                                    eval_start=self.eval_start, clock=lambda: self.now,
                                    out=self.out.append)
        self.reporter = gr.Reporter(self.writer, gr.report_path(self.log), plan=lambda: "Max",
                                    out=self.out.append)

    def eval_state(self, pr, sha):
        self.evals["reads"] += 1
        return self.evals["state"], self.evals.get("opis", "")

    def eval_start(self, pr, sha):
        self.evals["started"] += 1
        self.evals["state"] = "trwa"
        return "trwa", "started run 1234"

    def tick(self, source, live=LIVE_C, advance=300):
        source.eval_reader = self.eval_state
        self.now += advance
        ok = cli.tick(source, self.effector, self.now, out=self.out.append, interval=300,
                      reporter=self.reporter, executor=self.executor, live=live)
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
    """K7 (HOM-855): every class live by default; the one switch is the fuse SHADOW_MODE=all."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.file = os.path.join(tmp.name, "merge-guard")

    def write(self, text):
        with open(self.file, "w", encoding="utf-8") as f:
            f.write(text)

    def test_a2_target_mode_by_default(self):
        for text in (None, "", "CLAUDE_CONFIG_DIR=/x\n", "SHADOW_MODE=1\n"):
            if text is not None:
                self.write(text)
            self.assertEqual(tryb.live_classes({}, self.file), (LIVE_ALL, []), text)
            self.assertEqual(tryb.merging_classes({}, self.file), frozenset({"A", "B"}), text)
            self.assertEqual(tryb.mode({}, self.file), "ACTIVE", text)
            self.assertFalse(tryb.fuse_on({}, self.file), text)

    def test_a1_old_stage_lines_are_ignored(self):
        self.write("MERGE_GUARD_LIVE_CLASSES=C\nMERGE_GUARD_AUTOMERGE=0\nMERGE_GUARD_K6=0\n"
                   "MERGE_GUARD_GITHUB_REPORT=0\n")
        self.assertEqual(tryb.live_classes({}, self.file)[0], LIVE_ALL)
        self.assertEqual(tryb.merging_classes({}, self.file), frozenset({"A", "B"}))
        for gone in ("automerge_on", "k6_on", "settings", "LIVE_KEY", "AUTOMERGE_KEY", "K6_KEY"):
            self.assertFalse(hasattr(tryb, gone), gone)

    def test_a2_the_fuse_from_the_file_without_a_restart(self):
        self.write("SHADOW_MODE=all\n")
        live, notes = tryb.live_classes({}, self.file)
        self.assertEqual(live, frozenset())
        self.assertIn("SHADOW_MODE=all", notes[0])
        self.assertEqual(tryb.merging_classes({}, self.file), frozenset())
        self.assertEqual(tryb.mode({}, self.file), "SHADOW_MODE=all")
        self.write('SHADOW_MODE="ALL"\n')
        self.assertTrue(tryb.fuse_on({}, self.file))
        self.write("SHADOW_MODE=1\n")  # the line changed: target mode at the next read
        self.assertEqual(tryb.live_classes({}, self.file)[0], LIVE_ALL)

    def test_a2_the_fuse_from_the_process_environment(self):
        self.write("SHADOW_MODE=1\n")  # the file never lifts a fuse of the process
        self.assertTrue(tryb.fuse_on({"SHADOW_MODE": "all"}, self.file))
        self.assertTrue(tryb.fuse_on({"SHADOW_MODE": "all"}, self.file + ".none"))
        self.assertFalse(tryb.fuse_on({"SHADOW_MODE": "1"}, self.file + ".none"))

    def test_a2_owns_merge_only_on_the_dispatcher_host(self):
        """automerge steps back only where the env file exists (CT 103); elsewhere the K5 marker."""
        self.assertFalse(tryb.owns_merge("A", {}, self.file))  # no file: CT 104
        self.write("")
        self.assertTrue(tryb.owns_merge("A", {}, self.file))
        self.assertTrue(tryb.owns_merge("B", {}, self.file))
        self.assertFalse(tryb.owns_merge("C", {}, self.file))
        self.write("SHADOW_MODE=all\n")
        self.assertFalse(tryb.owns_merge("A", {}, self.file))
        self.assertFalse(tryb.owns_merge("A", {}, None))

    def test_a3_the_file_path_is_required(self):
        """HOM-823: no function falls back to the host's /etc/default/merge-guard."""
        for name in ("fuse_on", "live_classes", "merging_classes", "mode"):
            with self.assertRaises(TypeError, msg=name):
                getattr(tryb, name)({})
        with self.assertRaises(TypeError):
            tryb.owns_merge("A", {})

    def test_describe(self):
        self.assertEqual(tryb.describe(LIVE_C), "Klasa C: LIVE · Klasy A, B: SHADOW")
        self.assertEqual(tryb.describe(frozenset()), "Klasy A, B, C: SHADOW")
        self.assertEqual(tryb.describe(LIVE_ALL), "Klasy A, B, C: LIVE")
        self.assertEqual(tryb.describe(frozenset({"A", "B"})), "Klasy A, B: LIVE · Klasa C: SHADOW")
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
        self.assertIs(ex.eval_fact, sources.eval_fact)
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
                   [py, ex.PR_REVIEW, "12", "--issue-file", "/f", "--no-wait", "--drugi"],
                   [py, ex.PR_REVIEW, "--result", RUN],
                   [py, ex.AUTOMERGE, "12"]):  # K5 (HOM-824): automerge of one PR
            self.assertEqual(ex.check_exec(ok), ok)
        for bad in ([py, ex.PR_REVIEW, "12", "--issue-file", "/f"],          # waits: never
                    [py, ex.PR_REVIEW, "12", "--issue-file", "/f", "--owner-approved"],
                    [py, ex.PR_REVIEW, "12", "--issue-file", "/f", "--drugi"],       # waits
                    [py, ex.PR_REVIEW, "12", "--issue-file", "/f", "--no-wait", "--owner-approved"],
                    [py, ex.PR_REVIEW, "12", "--issue-file", "/f", "--no-wait", "--drugi", "x"],
                    [py, ex.AUTOMERGE, "12", "--check"], [py, ex.AUTOMERGE, "12; rm"],
                    ["/bin/sh", ex.ETAP2, "12"], [py, ex.ETAP2, "12; rm"],
                    [py, ex.PR_REVIEW, "--result", "x; rm -rf"], [py, ex.LINEAR, "set", "HOM-1"]):
            with self.assertRaises(ex.ExecViolation):
                ex.check_exec(bad)

    def test_unit_keeps_detached_workers(self):
        unit = os.path.join(sources.ROOT, ".ai/platform/engine/merge-guard/kod", "merge-guard.service")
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
        # HOM-1250: the review run limit follows the round budget (final head and syncs on top)
        self.assertEqual(env["PR_REVIEW_LIMIT"], str(engine.MAX_ROUNDS + 1 + engine.MAX_SYNCS))
        self.assertIn([sys.executable, ex.PR_REVIEW, "--result", RUN], self.calls.spawns)
        pr.running.add(Stage.REVIEW_CLAUDE)
        self.assertEqual(self.tick(src)[1]["action"], "WAIT")
        pr.running.clear()
        pr.add(Stage.REVIEW_CLAUDE, State.PASS, self.now)
        rows = self.tick(src)
        self.assertEqual(rows[1]["action"], "ASK_OWNER_MERGE")
        facts = engine.decide(pr.facts(self.now), self.now)
        # K6 (HOM-832): every gate passed: `success`, so the owner merges with the normal button
        self.assertEqual(gr.outcome(pr.facts(self.now), facts, rows[1]).conclusion, "success")
        self.assertEqual(self.statuses()[-1]["state"], "success")
        self.assertIn("czeka na scalenie przez właściciela", self.statuses()[-1]["description"])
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

    def test_k7_a2_the_fuse_starts_nothing_and_still_reports(self):
        """SHADOW_MODE=all: no live class, nothing runs, every PR still gets its status."""
        prs = [PR(2, "A"), PR(3, "B", sha="3" * 40), PR(4, sha="4" * 40)]  # own heads (HOM-865)
        src = FakeSource(prs)
        for _ in range(3):
            rows = self.tick(src, live=frozenset())
        self.assertEqual([rows[n]["action"] for n in (2, 3, 4)], ["START"] * 3)
        self.assertEqual({rows[n]["mode"] for n in (2, 3, 4)}, {"SHADOW"})
        self.assertEqual((self.calls.runs, self.calls.spawns), ([], []))
        self.assertEqual(self.executed(), [])
        self.assertTrue(all(x.get("mode") == "shadow" for x in self.lines()))
        self.assertEqual({path for _, path, _ in self.writer.calls if path.startswith("issues/")},
                         {"issues/2/comments", "issues/3/comments", "issues/4/comments"})
        self.assertTrue(self.statuses())
        body = [p["body"] for m, path, p in self.writer.calls if path == "issues/4/comments"][0]
        self.assertIn("SHADOW_MODE=all", body)
        self.assertNotIn("merge-guard:k5", body)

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
        # HOM-833: no CI run listed is no trace of a failure (a runs-search gap): `ci` waits
        self.assertEqual(sorted(rows[9]["stages"]), ["run_checks"])
        self.assertEqual(rows[9]["statuses"]["ci"], "brak")
        self.assertEqual(len(self.calls.spawns), 2)

    # ---------- HOM-833: the runs search lost the head (GitHub outage, 2 Dec 2026, PR #840) ----------
    def search_gap(self, n, ticks=3):
        """CI finished green at T0 + 60, but the runs search lists nothing for ticks x WATCHDOG."""
        pr = CiPR(n)
        pr.add(Stage.CHECKS, State.PASS, T0)
        src = FakeSource([pr])
        rows = self.tick(src)
        self.assertEqual((rows[n]["action"], rows[n]["stages"]), ("START", ["ci"]))
        for _ in range(ticks):
            rows = self.tick(src, advance=ex.WATCHDOG)
            self.assertNotIn(rows[n]["action"], ("ESCALATE", "WAIT_OWNER"))  # A1: no owner ask
        self.assertNotIn("watchdog", self.outcomes("ci"))
        return pr, src

    def outcomes(self, stage):
        return [k.get("outcome") for k in self.executor.state["keys"].values() if k.get("stage") == stage]

    def test_hom833_a1_a_late_green_run_after_a_search_gap_starts_the_review(self):
        """A1: after a runs-search gap a green run listed late, with its old updated_at, gives `ci`
        PASS and the Claude review starts, without a new commit."""
        pr, src = self.search_gap(33)
        pr.runs = [finished_run("success", T0 + 60)]
        rows = self.tick(src)
        self.assertEqual(rows[33]["statuses"]["ci"], "PASS")
        self.assertEqual((rows[33]["action"], rows[33]["stages"]), ("START", ["recenzja_claude"]))
        self.assertEqual(len(self.calls.reviews()), 1)

    def test_hom833_a2_a_late_red_run_after_a_search_gap_is_a_fail(self):
        """A2: the same gap with a red run: FAIL, the PR goes back for a fix."""
        pr, src = self.search_gap(34)
        pr.runs = [finished_run("failure", T0 + 60)]
        rows = self.tick(src)
        self.assertEqual(rows[34]["statuses"]["ci"], "FAIL")
        self.assertEqual(rows[34]["action"], "RETURN_FOR_FIX")

    def test_hom833_a2b_an_unchanged_cancelled_run_still_escalates(self):
        """A2b: a listed cancelled run reads `nieznane`: RETRY, and the watchdog still takes the head
        to the owner (merge-guard cannot rerun CI)."""
        pr = CiPR(36)
        pr.add(Stage.CHECKS, State.PASS, T0)
        pr.runs = [finished_run("cancelled", T0 - 60)]
        src = FakeSource([pr])
        rows = self.tick(src)
        self.assertEqual((rows[36]["action"], rows[36]["stages"]), ("RETRY", ["ci"]))
        rows = self.tick(src, advance=ex.WATCHDOG)
        self.assertEqual((rows[36]["action"], rows[36]["stages"]), ("ESCALATE", ["ci"]))

    def test_hom2315_a_green_read_outranks_the_watchdogs_old_nieznane(self):
        """The watchdog's `nieznane` of `ci` is newer than the run that ended before it: a read that
        now says PASS still wins, so a head stuck on a cancelled run goes on by itself."""
        pr = CiPR(37)
        pr.add(Stage.CHECKS, State.PASS, T0)
        pr.runs = [finished_run("cancelled", T0 - 60)]
        src = FakeSource([pr])
        self.tick(src)
        self.assertEqual(self.tick(src, advance=ex.WATCHDOG)[37]["action"], "ESCALATE")
        pr.runs = [finished_run("success", T0 - 60)]
        rows = self.tick(src)
        self.assertEqual(rows[37]["statuses"]["ci"], "PASS")
        self.assertEqual((rows[37]["action"], rows[37]["stages"]), ("START", ["recenzja_claude"]))

    def test_hom833_a_late_listed_run_never_wakes_the_watchdog(self):
        """A run listed only after the START key of `ci`, finished before it, answers that start:
        30 min later no `nieznane` is stored and the head stays on its review."""
        pr = CiPR(35)
        pr.add(Stage.CHECKS, State.PASS, T0)
        src = FakeSource([pr])
        self.tick(src)                                    # START ci, runs not listed yet
        pr.runs = [finished_run("success", T0)]           # finished before the key
        self.assertEqual(self.tick(src)[35]["stages"], ["recenzja_claude"])
        rows = self.tick(src, advance=ex.WATCHDOG)
        self.assertEqual(rows[35]["statuses"]["ci"], "PASS")
        self.assertNotIn("watchdog", self.outcomes("ci"))

    def test_hom833_other_stages_keep_the_watchdog(self):
        """A3: a silent start of a stage merge-guard runs itself (run_checks) still ends in the
        watchdog's `nieznane`."""
        pr = CiPR(39)
        pr.runs = [finished_run("success", T0 - 60)]
        src = FakeSource([pr])
        self.tick(src)
        rows = self.tick(src, advance=ex.WATCHDOG)
        self.assertEqual((rows[39]["action"], rows[39]["stages"]), ("RETRY", ["run_checks"]))
        self.assertIn("watchdog", self.outcomes("run_checks"))

    # ---------- HOM-846: a transient GitHub API error is not a `nieznane` ----------
    API_502 = "pr-review: gh pr view 41 --json state,headRefOid: HTTP 502: Bad Gateway (https://api.github.com/graphql)"

    def reviewable(self, n):
        pr = PR(n)
        pr.add(Stage.CI, State.PASS, T0)
        pr.add(Stage.CHECKS, State.PASS, T0)
        return pr, FakeSource([pr])

    def test_hom846_api_error_of_a_review_start_releases_the_key_and_retries(self):
        """A2: pr-review died on a gh call (HTTP 502): no `nieznane`, the key is released, the
        next tick starts the review again; when GitHub answers, it starts and the log says so."""
        pr, src = self.reviewable(41)
        self.calls.review = (2, "", self.API_502)
        for _ in range(2):
            rows = self.tick(src)
            self.assertEqual((rows[41]["action"], rows[41]["stages"]), ("START", ["recenzja_claude"]))
            self.assertEqual(rows[41]["statuses"]["recenzja_claude"], "brak")
        api = [x for x in self.executed() if x["outcome"] == "api_transient"]
        self.assertEqual(len(api), 2)
        self.assertIn("HTTP 502", api[0]["reason"])
        self.assertNotIn(api[0]["key"], self.executor.state["keys"])      # released
        self.assertEqual(self.executor.stored(41), ())                     # no `nieznane`
        self.calls.review = (0, "started run %s for PR #41" % RUN, "")
        rows = self.tick(src)
        started = [x for x in self.executed() if x["outcome"] == "started"]
        self.assertEqual(len(started), 1)
        self.assertIn("wznowione po 2 błędach API GitHuba", started[0]["reason"])
        self.assertEqual(rows[41]["rounds"], 0)
        self.assertEqual(len(self.calls.reviews()), 3)
        self.assertNotIn("41:", " ".join(self.executor.state.get("api", {})))  # counter cleared

    def test_hom846_a_printed_run_is_started_even_with_an_api_error(self):
        """A run id on stdout means the run exists: started (its result is collected), never
        released, whatever stderr says."""
        what, state, run_id, _ = ex.review_outcome(2, "started run %s for PR #1" % RUN, self.API_502)
        self.assertEqual((what, run_id), ("started", RUN))
        self.assertEqual(ex.review_outcome(2, "", self.API_502)[0], "api")

    def test_hom846_resumption_is_logged_only_when_the_review_started(self):
        """Review B 8886ea1b B5: an API error, then a start that timed out (a stored `nieznane`):
        no „wznowione”, the API count stays; the start that works says „wznowione po 1”."""
        pr, src = self.reviewable(40)
        self.calls.review = (2, "", self.API_502)
        self.tick(src)
        self.calls.review = (4, "", "pr-review: run x still running after 600s")
        self.tick(src)
        self.assertFalse([x for x in self.executed() if "wznowione" in x.get("reason", "")])
        self.assertEqual(self.executor.state["api"]["40:%s:recenzja_claude" % HEAD]["n"], 1)
        self.calls.review = (0, "started run %s for PR #40" % RUN, "")
        self.tick(src)  # RETRY of the timed-out start
        [resumed] = [x for x in self.executed() if "wznowione" in x.get("reason", "")]
        self.assertEqual(resumed["outcome"], "started")
        self.assertIn("wznowione po 1 błędach API GitHuba", resumed["reason"])
        self.assertNotIn("40:%s:recenzja_claude" % HEAD, self.executor.state["api"])

    def test_hom846_recovery_right_after_the_limit_is_logged(self):
        """Review B 89da5245 B5: GitHub answers on the first RETRY after the limit turned the
        errors into a `nieznane`: the start logs all the API errors before it."""
        pr, src = self.reviewable(39)
        self.calls.review = (2, "", self.API_502)
        for _ in range(ex.MAX_API_RETRIES + 1):
            self.tick(src)
        self.assertEqual([r.state for r in self.executor.stored(39)], [State.UNKNOWN])
        self.calls.review = (0, "started run %s for PR #39" % RUN, "")
        rows = self.tick(src)
        self.assertEqual(rows[39]["action"], "RETRY")
        [resumed] = [x for x in self.executed() if "wznowione" in x.get("reason", "")]
        self.assertIn("wznowione po %d błędach API GitHuba" % (ex.MAX_API_RETRIES + 1),
                      resumed["reason"])

    def test_hom846_the_count_rule_over_a_whole_review_sequence(self):
        """The rule: every API error counted once; the count goes only on a confirmed start;
        recovery logged once with the total. API errors up to the limit (one `nieznane`), then
        the RETRY starts (HOM-888: one more API error would be the second `nieznane`)."""
        pr, src = self.reviewable(38)
        key = "38:%s:recenzja_claude" % HEAD
        self.calls.review = (2, "", self.API_502)
        failures = ex.MAX_API_RETRIES + 1
        for _ in range(failures):
            self.tick(src)
        self.assertEqual(self.executor.state["api"][key]["n"], failures)
        self.calls.review = (0, "started run %s for PR #38" % RUN, "")
        self.assertEqual(self.tick(src)[38]["action"], "RETRY")
        api = [x for x in self.executed() if x["pr"] == 38 and x["outcome"] == "api_transient"]
        self.assertEqual(len(api), failures - 1)   # the 13th error is the stored `nieznane`
        self.assertEqual([r.state for r in self.executor.stored(38)], [State.UNKNOWN])
        resumed = [x for x in self.executed() if "wznowione" in x.get("reason", "")]
        self.assertEqual(len(resumed), 1)
        self.assertIn("wznowione po %d błędach API GitHuba" % failures, resumed[0]["reason"])
        self.assertNotIn(key, self.executor.state["api"])

    def test_hom846_a_start_despite_an_api_error_counts_it(self):
        """Review B 74947bfb: one API error, then a start whose gh call failed but printed its
        run: both errors are in the one recovery note."""
        pr, src = self.reviewable(37)
        self.calls.review = (2, "", self.API_502)
        self.tick(src)
        self.calls.review = (2, "started run %s for PR #37" % RUN, self.API_502)
        self.tick(src)
        [resumed] = [x for x in self.executed() if "wznowione" in x.get("reason", "")]
        self.assertEqual(resumed["outcome"], "started")
        self.assertIn("wznowione po 2 błędach API GitHuba", resumed["reason"])
        self.assertNotIn("37:%s:recenzja_claude" % HEAD, self.executor.state["api"])

    def test_hom846_api_errors_are_bounded(self):
        """A3: GitHub failing for MAX_API_RETRIES ticks in a row ends as a `nieznane` (the normal
        path to the owner), so a lasting failure never hides."""
        pr, src = self.reviewable(42)
        self.calls.review = (2, "", self.API_502)
        for _ in range(ex.MAX_API_RETRIES):
            self.tick(src)
        self.assertEqual(self.executor.stored(42), ())
        self.tick(src)
        self.assertEqual([r.state for r in self.executor.stored(42)], [State.UNKNOWN])
        self.assertIn("API GitHuba", self.executor.stored(42)[0].detail)
        rows = self.tick(src)  # the snapshot of the next tick shows it: one retry, then the owner
        self.assertEqual(rows[42]["statuses"]["recenzja_claude"], "nieznane_1")
        self.assertEqual(rows[42]["action"], "RETRY")

    def test_hom846_process_failures_stay_unknown(self):
        """A3: a closed PR, a permanent gh answer (404), the run registry (not GitHub), a timeout:
        still a stored `nieznane` at once."""
        for n, answer in ((43, (2, "", "pr-review: PR #43 is CLOSED")),
                          (44, (2, "", "pr-review: gh pr view 44: HTTP 404: Not Found")),
                          (45, (3, "", "pr-review: rejestr runs: HTTP 502 Bad Gateway")),
                          (46, (4, "", "pr-review: run x still running after 600s"))):
            pr, src = self.reviewable(n)
            self.calls.review = answer
            self.tick(src)
            self.assertEqual([r.state for r in self.executor.stored(n)], [State.UNKNOWN], answer)

    def test_hom846_the_classifier(self):
        t = ex.github_api_transient
        for code, err in ((2, "pr-review: gh pr view 1: HTTP 502: Bad Gateway"),
                          (2, "pr-review: gh api x: HTTP 503"),
                          (2, "pr-review: gh pr view 1: API rate limit exceeded for user"),
                          (2, "pr-review: gh api x: HTTP 429: secondary rate limit"),
                          (2, "pr-review: gh pr view 1: Post \"https://api.github.com/graphql\": dial tcp: i/o timeout"),
                          (2, "pr-review: gh pr view 1: error connecting to api.github.com"),
                          (2, "automerge: gh pr view 1: HTTP 504: Gateway Timeout"),
                          (2, "pr-review: gh pr view 1: gh: API rate limit exceeded for user ID 1. (HTTP 403)"),
                          (2, "pr-review: gh api x: You have exceeded a secondary rate limit. (HTTP 403)"),
                          (2, "pr-review: gh pr view 1: context deadline exceeded (Client.Timeout exceeded while awaiting headers)"),
                          (2, 'pr-review: gh pr view 1: Post "https://api.github.com/graphql": EOF'),
                          (5, "automerge: gh pr merge failed: HTTP 502: Bad Gateway")):
            self.assertTrue(t(code, err), (code, err))
        for code, err in ((2, "pr-review: PR #1 is CLOSED"),
                          (2, "pr-review: gh pr view 1: HTTP 404: Not Found"),
                          (2, "pr-review: gh api x: HTTP 422: Unprocessable"),
                          (2, "pr-review: gh api x: HTTP 403: Resource not accessible by personal access token"),
                          (3, "pr-review: rejestr runs: HTTP 502"),
                          (5, "automerge: gh pr merge failed: Pull Request is not mergeable"),
                          (4, "automerge: refused PR #1"),
                          (1, "pr-review: gh pr view 1: HTTP 502"),
                          (None, "timeout"), (0, "")):
            self.assertFalse(t(code, err), (code, err))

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
        # HOM-860 D3: one older head failed too: the second round asks the owner (pending)
        for i in range(engine.MAX_ROUNDS - 1):
            pr.results.append(Result("%d" % i * 40, Stage.REVIEW_CLAUDE, State.FAIL, T0))
        pr.sha = "f" * 40
        pr.results = [Result(r.sha, r.stage, r.state, r.at) for r in pr.results]
        pr.add(Stage.CI, State.PASS, T0)
        pr.add(Stage.CHECKS, State.PASS, T0)
        rows = self.tick(src)
        self.assertEqual(rows[10]["action"], "ESCALATE")
        self.assertTrue(rows[10]["exhausted"])
        self.assertEqual(self.calls.reviews(), [])
        self.assertEqual(self.statuses("f" * 40)[-1]["state"], "pending")
        # HOM-865: the escalation of a head that burned the last round also writes its return key
        escalated = [x["key"] for x in self.executed() if x["action"] == "ESCALATE"]
        self.assertEqual(escalated, ["mg:10:rounds:%d" % engine.MAX_ROUNDS])

    def test_rounds_spent_while_live_count_under_the_fuse(self):
        """HOM-865 (review B5 of 6d42cec): the round keys of the executor (return, burned, owner
        ask) join the facts also when the PR is not live, so an exhausted PR stays exhausted."""
        pr = PR(13)
        pr.add(Stage.CI, State.PASS, T0)
        pr.add(Stage.CHECKS, State.PASS, T0)
        pr.add(Stage.REVIEW_CLAUDE, State.PASS, T0)
        for i in range(engine.MAX_ROUNDS):
            self.executor.state["keys"]["mg:13:%s:return" % (str(i) * 40)] = {
                "pr": 13, "sha": str(i) * 40, "stage": "ci", "action": "RETURN_FOR_FIX",
                "ts": T0, "outcome": "reported", "detail": ""}
        self.executor.state["keys"]["mg:13:%s:ci:start:0" % ("9" * 40)] = {
            "pr": 13, "sha": "9" * 40, "stage": "ci", "action": "START", "ts": T0,
            "outcome": "noop", "detail": ""}
        rows = self.tick(FakeSource([pr]), live=frozenset())
        self.assertEqual((rows[13]["mode"], rows[13]["exhausted"]), ("SHADOW", True))
        self.assertLessEqual(frozenset("mg:13:%s:return" % (str(i) * 40)
                                       for i in range(engine.MAX_ROUNDS)),
                             self.executor.round_keys(13))
        self.assertNotIn("mg:13:%s:ci:start:0" % ("9" * 40), self.executor.round_keys(13))

    @old_base
    def test_a_round_spent_under_the_fuse_is_recorded(self):
        """HOM-865 (review B5 of 2fc8b3b): under the fuse a CI-only FAIL that uses up the budget
        records its round keys (no process, no GitHub write besides the reporter's); a fully
        passing replacement head stays an owner ask."""
        pr = PR(14)
        self.executor.state["keys"]["mg:14:%s:return" % ("1" * 40)] = {
            "pr": 14, "sha": "1" * 40, "stage": "ci", "action": "RETURN_FOR_FIX", "ts": T0,
            "outcome": "reported", "detail": ""}
        pr.add(Stage.CI, State.FAIL, T0)
        rows = self.tick(FakeSource([pr]), live=frozenset())
        self.assertEqual((rows[14]["mode"], rows[14]["exhausted"]), ("SHADOW", True))
        self.assertIn("mg:14:%s:burned" % HEAD, self.executor.round_keys(14))
        self.assertEqual(self.calls.spawns, [])
        pr.sha = "f" * 40
        pr.results = []
        for stage in (Stage.CI, Stage.CHECKS, Stage.REVIEW_CLAUDE):
            pr.add(stage, State.PASS, T0)
        rows = self.tick(FakeSource([pr]), live=frozenset())
        self.assertTrue(rows[14]["exhausted"])
        self.assertEqual(self.statuses("f" * 40)[-1]["state"], "pending")

    def test_round_keys_outlive_a_closed_pr_and_never_mimic_a_return(self):
        """HOM-865 (review B4/B5 of 4b6f5e0): `forget` keeps the round keys of a closed PR, so a
        reopened PR keeps its spent rounds; under the fuse a return is recorded as `:burned`, never
        as the return key a reverted engine would read as done."""
        keys = self.executor.state["keys"]
        for key in ("mg:15:%s:return" % ("1" * 40), "mg:15:%s:burned" % ("2" * 40),
                    "mg:15:rounds:2", "mg:15:%s:ci:start:0" % ("3" * 40)):
            keys[key] = {"pr": 15, "sha": "x", "stage": "ci", "action": "START", "ts": T0,
                         "outcome": "noop", "detail": ""}
        self.executor.forget([])
        # review B4 of bf93d1c: a closed PR keeps its rounds only under keys an old engine ignores
        self.assertEqual(self.executor.round_keys(15), frozenset(
            {"mg:15:%s:burned" % ("1" * 40), "mg:15:%s:burned" % ("2" * 40), "mg:15:rounds:2"}))
        self.assertNotIn("mg:15:%s:ci:start:0" % ("3" * 40), self.executor.state["keys"])
        pr = PR(16)
        pr.add(Stage.CI, State.FAIL, T0)
        self.tick(FakeSource([pr]), live=frozenset())
        self.assertEqual(self.executor.round_keys(16), frozenset({"mg:16:%s:burned" % HEAD}))

    @old_base
    def test_the_last_round_fail_marks_its_return_key(self):
        """HOM-865: a FAIL that uses up the rounds escalates; both its keys are marked, so a later
        head still counts this head as a burned round."""
        pr = PR(12)
        pr.results.append(Result("0" * 40, Stage.REVIEW_CLAUDE, State.FAIL, T0))
        pr.add(Stage.CI, State.PASS, T0)
        pr.add(Stage.CHECKS, State.PASS, T0)
        pr.add(Stage.REVIEW_CLAUDE, State.FAIL, T0)
        rows = self.tick(FakeSource([pr]))
        self.assertEqual((rows[12]["action"], rows[12]["exhausted"]), ("ESCALATE", True))
        keys = sorted(x["key"] for x in self.executed() if x["action"] == "ESCALATE")
        self.assertEqual(keys, sorted(["mg:12:rounds:%d" % engine.MAX_ROUNDS,
                                       "mg:12:%s:burned" % HEAD]))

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

    def test_hom1206_a1_review_only_after_the_eval_of_the_head(self):
        """HOM-1206 A1: a new model-prompt head gets its eval first; the review starts only once
        it passed and names that result, so the PR body's eval of an older head is not evidence."""
        pr = PR(13, needs_eval=True)
        pr.add(Stage.CI, State.PASS, T0)
        pr.add(Stage.CHECKS, State.PASS, T0)
        src = FakeSource([pr])
        rows = self.tick(src)
        self.assertEqual((rows[13]["action"], rows[13]["stages"]), ("START", ["ewaluacja"]))
        self.assertEqual((self.evals["started"], self.calls.reviews()), (1, []))
        self.assertEqual(self.tick(src)[13]["action"], "WAIT")   # trwa = running
        self.assertEqual(self.calls.reviews(), [])
        self.evals.update(state="przeszla", opis="1206aaaa1206")
        rows = self.tick(src)
        self.assertEqual((rows[13]["action"], rows[13]["stages"]), ("START", ["recenzja_claude"]))
        env = self.calls.reviews()[-1][1]
        self.assertIn("1206aaaa1206", env["MERGE_GUARD_EWALUACJA"])
        pr.add(Stage.REVIEW_CLAUDE, State.PASS, self.now)
        self.assertEqual(self.tick(src)[13]["action"], "ASK_OWNER_MERGE")
        self.assertEqual(self.evals["started"], 1)

    def test_hom1206_no_eval_line_without_model_prompt_paths(self):
        pr = PR(17)
        pr.add(Stage.CI, State.PASS, T0)
        pr.add(Stage.CHECKS, State.PASS, T0)
        self.tick(FakeSource([pr]))
        self.assertNotIn("MERGE_GUARD_EWALUACJA", self.calls.reviews()[-1][1])
        self.assertEqual(self.evals["reads"], 0)

    def test_eval_refused_returns_the_pr(self):
        pr = PR(14, needs_eval=True)
        for stage in (Stage.CI, Stage.CHECKS, Stage.REVIEW_CLAUDE):
            pr.add(stage, State.PASS, T0)
        self.evals["state"] = "odmowa"
        self.assertEqual(self.tick(FakeSource([pr]))[14]["action"], "RETURN_FOR_FIX")

    def test_log_and_snapshot_name_the_modes(self):
        src = FakeSource([PR(15), PR(16, "A", sha="6" * 40)])  # own heads (HOM-865)
        self.tick(src)
        with open(shadow.snapshot_path(self.log), encoding="utf-8") as f:
            snap = json.load(f)
        self.assertEqual(snap["classes"], {"A": "SHADOW", "B": "SHADOW", "C": "LIVE"})
        self.assertNotIn("live_classes", snap)  # HOM-888: nothing read it
        modes = {x["pr"]: x["mode"] for x in self.lines() if not x.get("executed")}
        self.assertEqual(modes, {15: "live", 16: "shadow"})
        etap2, = [x for x in self.executed() if x["stage"] == "run_checks"]
        self.assertEqual((etap2["executed"], etap2["outcome"]), (True, "started"))
        self.assertEqual(etap2["key"], "mg:15:%s:run_checks:start:0" % HEAD)

    def test_k7_a2_every_pr_is_reported(self):
        """No report switch any more: every open PR gets its checklist, live or not."""
        src = FakeSource([PR(17), PR(18, "B")])
        self.tick(src)
        paths = {path for _, path, _ in self.writer.calls}
        self.assertIn("issues/17/comments", paths)
        self.assertIn("issues/18/comments", paths)


# ---------- K4 (HOM-821): classes A and B live ----------

class ClassesAB(Sandbox):
    def ready(self, number, klasa, needs_eval=False):
        pr = PR(number, klasa, needs_eval)
        pr.add(Stage.CI, State.PASS, T0)
        pr.add(Stage.CHECKS, State.PASS, T0)
        return pr

    def keys(self):
        with open(ex.state_path(self.log), encoding="utf-8") as f:
            return json.load(f)

    def test_a6_class_a_full_cycle_ends_in_success_for_automerge(self):
        pr = PR(20, "A")
        src = FakeSource([pr])
        rows = self.tick(src, LIVE_ALL)
        self.assertEqual((rows[20]["action"], rows[20]["mode"]), ("START", "LIVE"))
        self.assertEqual(self.calls.spawns, [[sys.executable, ex.ETAP2, "20"]])
        pr.add(Stage.CI, State.PASS, self.now)
        pr.add(Stage.CHECKS, State.PASS, self.now)
        rows = self.tick(src, LIVE_ALL)
        self.assertEqual((rows[20]["action"], rows[20]["stages"]), ("START", ["recenzja_claude"]))
        self.assertEqual((len(self.calls.reviews(False)), self.calls.reviews(True)), (1, []))
        pr.add(Stage.REVIEW_CLAUDE, State.PASS, self.now)
        rows = self.tick(src, LIVE_ALL)
        self.assertEqual(rows[20]["action"], "MERGE")
        self.assertEqual(self.statuses()[-1]["state"], "success")
        body = [p["body"] for m, path, p in self.writer.calls if "comments" in path][-1]
        self.assertIn("merge-guard sam scala PR przez `automerge`", body)
        self.assertIn(gr.K5_MARKER, body)
        merges = [x for x in self.executed() if x["action"] == "MERGE"]
        self.assertEqual([(x["outcome"], x["key"]) for x in merges],
                         [("automerge", "mg:20:%s:scalenie:merge:0" % HEAD)])
        # the merge itself (automerge, same tick): test_merge_guard_automerge.py

    def test_hom1341_a2_an_old_state_file_keeps_the_review_b_in_flight(self):
        pr = self.ready(25, "B")
        src = FakeSource([pr])
        self.tick(src, LIVE_ALL)
        self.assertEqual((len(self.calls.reviews(False)), len(self.calls.reviews(True))), (1, 1))
        path = ex.state_path(self.log)
        with open(path, encoding="utf-8") as f:
            text = f.read()
        self.assertIn(":recenzja_b:start:0", text)
        with open(path, "w", encoding="utf-8") as f:  # the file of an engine before the rename
            f.write(text.replace("recenzja_b", "recenzja_codex"))
        self.restart()
        rows = self.tick(src, LIVE_ALL)
        self.assertEqual((rows[25]["action"], rows[25]["stages"]), ("WAIT", ["recenzja_claude", "recenzja_b"]))
        self.assertEqual((len(self.calls.reviews(False)), len(self.calls.reviews(True))), (1, 1))
        self.assertNotIn("recenzja_codex", json.dumps(self.keys()))

    def test_run_limit_of_the_first_reviewer_stops_the_second_start(self):
        # HOM-1188 B5: exit 5 is the PR's limit; the other reviewer gets no run on this SHA
        self.calls.review = (5, "", "PR #22 already has 5 runs")
        pr = self.ready(22, "B")
        self.tick(FakeSource([pr]), LIVE_ALL)
        self.assertEqual((len(self.calls.reviews(False)), self.calls.reviews(True)), (1, []))

    def test_hom1947_the_issue_comes_from_closes_not_from_the_title(self):
        for body, title, want in (("Closes HOM-1910", "Jak w HOM-616", "HOM-1910"),
                                  ("bez linii", "Jak w HOM-616", "HOM-616")):
            self.calls.runs.clear()
            self.executor._issue_file(1, {"title": title, "body": body})
            self.assertEqual([a[3] for a in self.calls.linear()], [want])

    def test_hom1947_a_review_that_never_ran_is_named_in_the_comment(self):
        self.calls.review = (8, "", "pr-review: PR #21 breaks form rules; no review run")
        src = FakeSource([self.ready(21, "B")])
        self.tick(src, LIVE_ALL)
        self.tick(src, LIVE_ALL)
        comment = [p["body"] for m, path, p in self.writer.calls if "comments" in path][-1]
        self.assertIn("pr-review kod 8", comment)

    FORM = (8, "", "E: deploy command missing: PR changes app-stack x\n"
                   "E: warning (not FAIL): card not checked\n"
                   "pr-review: PR #21 breaks form rules (kryteria-dowody); no review run.")

    def test_hom2222_a_form_stop_burns_no_round_and_waits_for_an_edited_body(self):
        self.calls.review = self.FORM
        pr = self.ready(21, "C")
        src = FakeSource([pr])
        self.tick(src, LIVE_ALL)
        for _ in range(3):
            row = self.tick(src, LIVE_ALL)[21]
        self.assertEqual((row["action"], row["rounds"], len(self.calls.reviews())), ("WAIT_PUSH", 0, 1))
        self.assertEqual(self.statuses()[-1]["state"], "failure")
        comment = [p["body"] for m, path, p in self.writer.calls if "comments" in path][-1]
        self.assertIn("E: deploy command missing: PR changes app-stack x", comment)
        self.assertIn("runda nie spalona", comment)
        self.assertNotIn("card not checked", comment)
        pr.body += "\n\n`ssh pve-op app-deploy x`"
        for _ in range(3):
            self.tick(src, LIVE_ALL)
        self.assertEqual(len(self.calls.reviews()), 2)  # one more attempt for the new body, not one per tick
        self.calls.review = (0, "started run %s for PR" % RUN, "")
        pr.body += " ok"
        self.tick(src, LIVE_ALL)
        self.assertEqual(len(self.calls.reviews()), 3)
        pr.sha, pr.results, pr.running = "b" * 40, [], set()
        self.assertEqual(self.tick(src, LIVE_ALL)[21]["rounds"], 0)

    def test_hom2222_a_failed_stage2_still_burns_its_round(self):
        self.calls.review = (8, "", "pr-review: stage 2 failed on the head")
        pr = self.ready(21, "C")
        src = FakeSource([pr])
        self.tick(src, LIVE_ALL)
        row = self.tick(src, LIVE_ALL)[21]
        self.assertEqual((row["action"], row["rounds"]), ("RETURN_FOR_FIX", 1))

    def test_hom2222_a_review_b_fail_beside_a_form_stop_burns_one_round(self):
        self.calls.review = self.FORM
        self.calls.review_b = (0, "started run %s for PR" % RUN, "")
        pr = self.ready(21, "B")
        src = FakeSource([pr])
        self.tick(src, LIVE_ALL)
        pr.add(Stage.REVIEW_B, State.FAIL, self.now)
        self.tick(src, LIVE_ALL)
        self.assertEqual(self.tick(src, LIVE_ALL)[21]["rounds"], 1)

    PLAN_GAP = "plan wdrożenia: brak etykieta `Wdrożenie:` występuje więcej niż raz; zostaw jedną"

    def stage2_starts(self):
        return [a for a in self.calls.spawns if a[1] == ex.ETAP2]

    def test_hom2335_an_edited_body_recomputes_a_plan_only_fail_once(self):
        """A1: one `etap2 <PR>` per (head, body), also over a restart; the reviews start after the PASS."""
        pr = Stage2PR(21, self.dir)
        pr.body += "\r\nWdrożenie: x"
        pr.save(self.PLAN_GAP)
        src = FakeSource([pr])
        for _ in range(3):
            row = self.tick(src, LIVE_ALL)[21]
        self.assertEqual((row["action"], row["rounds"], self.stage2_starts()), ("WAIT_PUSH", 1, []))
        pr.body += " ok"
        for _ in range(3):  # the saved result stays as it was: a recompute that failed is not repeated
            self.tick(src, LIVE_ALL)
        self.assertEqual(self.stage2_starts(), [[sys.executable, ex.ETAP2, "21"]])
        self.restart()
        self.tick(src, LIVE_ALL)
        self.assertEqual(len(self.stage2_starts()), 1)
        pr.body += " 2"
        self.tick(src, LIVE_ALL)
        self.assertEqual((len(self.stage2_starts()), self.calls.reviews()), (2, []))
        pr.save(plan=True)
        self.tick(src, LIVE_ALL)
        self.assertEqual((len(self.stage2_starts()), len(self.calls.reviews())), (2, 2))
        self.assertIn("mg:21:%s:return" % HEAD, self.keys()["keys"])  # the round is not given back

    def test_hom2335_a_review_stopped_by_the_plan_starts_again_after_the_recompute(self):
        """A1: pr-review's own exit 8 for the failed stage 2 goes with the plan FAIL it repeats."""
        self.calls.review = (8, "", "pr-review: stage 2 failed on the head")
        pr = Stage2PR(21, self.dir)
        pr.save(plan=True)
        src = FakeSource([pr])
        self.tick(src, LIVE_ALL)
        pr.body += " wdrożenie"
        pr.save(self.PLAN_GAP)  # pr-review read the plan again and it failed
        self.tick(src, LIVE_ALL)
        started = len(self.calls.reviews())
        pr.body += " ok"
        self.tick(src, LIVE_ALL)
        pr.save(plan=True)
        self.calls.review = (0, "started run %s for PR" % RUN, "")
        self.tick(src, LIVE_ALL)
        self.assertEqual((len(self.stage2_starts()), len(self.calls.reviews()) - started), (1, 2))

    def test_hom2335_a_recompute_that_cannot_start_does_not_stop_the_tick(self):
        pr = Stage2PR(21, self.dir)
        pr.save(self.PLAN_GAP)
        src = FakeSource([pr])
        self.tick(src, LIVE_ALL)
        pr.body += " ok"

        def no_start(argv, log, env=None):
            raise OSError("no process")
        self.executor.spawn = no_start
        self.assertEqual(self.tick(src, LIVE_ALL)[21]["action"], "WAIT_PUSH")
        self.assertIn("no process", "\n".join(map(str, self.out)))

    def test_hom2335_an_edited_body_keeps_a_fail_of_the_checks(self):
        """A2: run_checks, K1-K3, model-prompt, also beside a plan gap: no recompute, the FAIL stays."""
        for found, checks in ((["run_checks: x"], False), (["K1–K3: x"], True),
                              (["run_checks: x", self.PLAN_GAP], False), (["K1–K3: x", self.PLAN_GAP], True),
                              (["model-prompt: x", self.PLAN_GAP], True)):
            with self.subTest(found):
                self.restart()
                pr = Stage2PR(21, self.dir)
                pr.save(*found, checks=checks, plan=self.PLAN_GAP not in found)
                src = FakeSource([pr])
                self.tick(src, LIVE_ALL)
                pr.body += " ok"
                for _ in range(2):
                    row = self.tick(src, LIVE_ALL)[21]
                self.assertEqual((row["action"], self.calls.spawns, self.calls.reviews()), ("WAIT_PUSH", [], []))

    def test_hom2335_no_recompute_outside_the_live_classes(self):
        pr = Stage2PR(21, self.dir)
        pr.save(self.PLAN_GAP)
        src = FakeSource([pr])
        self.tick(src)
        pr.body += " ok"
        self.tick(src)
        self.assertEqual(self.calls.spawns, [])

    def test_a3_class_b_starts_both_reviewers_in_one_tick(self):
        pr = self.ready(21, "B")
        src = FakeSource([pr])
        rows = self.tick(src, LIVE_ALL)
        self.assertEqual((rows[21]["action"], sorted(rows[21]["stages"])),
                         ("START", ["recenzja_b", "recenzja_claude"]))
        (claude, env_a), = self.calls.reviews(False)
        (codex, env_b), = self.calls.reviews(True)
        self.assertEqual(codex[2:], claude[2:] + [ex.SECOND])
        self.assertEqual((env_a["PR_REVIEW_GLOWICA"], env_b["PR_REVIEW_GLOWICA"]), (HEAD, HEAD))
        self.assertEqual(len(self.calls.linear()), 1)           # one issue file for both
        self.assertEqual(self.calls.spawns.count([sys.executable, ex.PR_REVIEW, "--result", RUN]), 2)
        for key, rec in self.keys()["keys"].items():
            self.assertEqual(key.split(":")[3], rec["stage"], key)
        pr.running |= {Stage.REVIEW_CLAUDE, Stage.REVIEW_B}
        self.assertEqual(self.tick(src, LIVE_ALL)[21]["action"], "WAIT")
        pr.running.clear()
        pr.add(Stage.REVIEW_CLAUDE, State.PASS, self.now)
        self.assertEqual(self.tick(src, LIVE_ALL)[21]["action"], "WAIT")   # review B still due
        pr.add(Stage.REVIEW_B, State.PASS, self.now)
        rows = self.tick(src, LIVE_ALL)
        self.assertEqual(rows[21]["action"], "MERGE")
        self.assertEqual(self.statuses()[-1]["state"], "success")
        body = [p["body"] for m, path, p in self.writer.calls if "comments" in path][-1]
        self.assertIn("recenzję B", body)
        self.assertEqual(len(self.calls.reviews()), 2)

    def test_hom1341_review_b_waits_for_the_claude_pause_too(self):
        pr = self.ready(22, "B")
        src = FakeSource([pr])
        src.signal_value = UsageSignal(True, self.now + 300, reset_at=self.now + 3 * 3600)
        rows = self.tick(src, LIVE_ALL)
        self.assertEqual((rows[22]["action"], rows[22]["stages"]),
                         ("HOLD_LIMIT", ["recenzja_claude", "recenzja_b"]))
        self.assertEqual((self.calls.reviews(True), self.calls.reviews(False)), ([], []))
        src.signal_value = UsageSignal(False, self.now + 300)       # the limit is over
        self.assertEqual(self.tick(src, LIVE_ALL)[22]["stages"], ["recenzja_claude", "recenzja_b"])
        self.assertEqual((len(self.calls.reviews(True)), len(self.calls.reviews(False))), (1, 1))

    def test_a3_a_review_b_limit_is_stored_and_holds_it(self):
        pr = self.ready(23, "B")
        src = FakeSource([pr])
        self.calls.review_b = (7, "", "usage limit")
        self.tick(src, LIVE_ALL)
        stored = [(r["stage"], r["state"]) for r in self.keys()["results"]]
        self.assertEqual(stored, [("recenzja_b", "LIMIT")])
        self.assertEqual(len(self.calls.reviews(False)), 1)          # the same tick started it
        pr.add(Stage.REVIEW_CLAUDE, State.PASS, self.now)
        rows = self.tick(src, LIVE_ALL)
        self.assertEqual((rows[23]["action"], rows[23]["stages"]), ("HOLD_LIMIT", ["recenzja_b"]))
        self.assertEqual(len(self.calls.reviews(True)), 1)

    def test_a4_one_reviewer_fail_returns_the_pr_at_once(self):
        pr = self.ready(24, "B")
        pr.running.add(Stage.REVIEW_CLAUDE)
        pr.add(Stage.REVIEW_B, State.FAIL, self.now)
        rows = self.tick(FakeSource([pr]), LIVE_ALL)
        self.assertEqual((rows[24]["action"], rows[24]["rounds"]), ("RETURN_FOR_FIX", 1))
        self.assertEqual(self.statuses()[-1]["state"], "failure")
        self.assertEqual(self.calls.reviews(), [])
        self.assertEqual([x["key"] for x in self.executed()], ["mg:24:%s:return" % HEAD])
        pr2 = self.ready(27, "A")
        pr2.add(Stage.REVIEW_CLAUDE, State.FAIL, self.now)
        self.assertEqual(self.tick(FakeSource([pr2]), LIVE_ALL)[27]["action"], "RETURN_FOR_FIX")

    def test_hom1206_a1_class_b_reviews_start_after_the_eval(self):
        """HOM-1206 A1 (#1075: review B failed on the body's eval of an older head): both
        reviewers start after the eval of the head passed, and both are told its result."""
        pr = self.ready(25, "B", needs_eval=True)
        src = FakeSource([pr])
        rows = self.tick(src, LIVE_ALL)
        self.assertEqual((rows[25]["action"], rows[25]["stages"]), ("START", ["ewaluacja"]))
        self.assertEqual(self.tick(src, LIVE_ALL)[25]["action"], "WAIT")   # trwa = running
        self.assertEqual(self.calls.reviews(), [])
        self.evals.update(state="przeszla", opis="b1206bbb1206")
        rows = self.tick(src, LIVE_ALL)
        self.assertEqual((rows[25]["action"], sorted(rows[25]["stages"])),
                         ("START", ["recenzja_b", "recenzja_claude"]))
        for second in (False, True):
            env = self.calls.reviews(second)[-1][1]
            self.assertIn("b1206bbb1206", env["MERGE_GUARD_EWALUACJA"], second)
        pr.add(Stage.REVIEW_CLAUDE, State.PASS, self.now)
        pr.add(Stage.REVIEW_B, State.PASS, self.now)
        self.assertEqual(self.tick(src, LIVE_ALL)[25]["action"], "MERGE")
        self.assertEqual(self.evals["started"], 1)

    def test_a5_eval_waits_for_the_claude_pause(self):
        pr = self.ready(28, "A", needs_eval=True)
        pr.add(Stage.REVIEW_CLAUDE, State.PASS, T0)
        src = FakeSource([pr])
        src.signal_value = UsageSignal(True, self.now + 300, reset_at=self.now + 3 * 3600)
        rows = self.tick(src, LIVE_ALL)
        self.assertEqual((rows[28]["action"], rows[28]["stages"]), ("HOLD_LIMIT", ["ewaluacja"]))
        self.assertEqual(self.evals["started"], 0)

    def test_a3_codex_watchdog_retry_then_the_owner(self):
        pr = self.ready(26, "B")
        pr.add(Stage.REVIEW_CLAUDE, State.PASS, T0)
        src = FakeSource([pr])
        step = iter(range(1, 10 ** 6))
        # a clock that moves within a tick, as time.time() does: the stored `nieznane` of the
        # watchdog is older than the RETRY key written right after it
        self.executor.clock = lambda: self.now + next(step) * 1e-3
        self.assertEqual(self.tick(src, LIVE_ALL)[26]["stages"], ["recenzja_b"])
        self.assertEqual(self.tick(src, LIVE_ALL)[26]["action"], "WAIT")
        rows = self.tick(src, LIVE_ALL, advance=ex.WATCHDOG)
        self.assertEqual((rows[26]["action"], rows[26]["stages"]), ("RETRY", ["recenzja_b"]))
        argv, env = self.calls.reviews(True)[-1]
        self.assertEqual(env["PR_REVIEW_PONOWKA"], HEAD)
        rows = self.tick(src, LIVE_ALL, advance=ex.WATCHDOG)
        self.assertEqual(rows[26]["action"], "ESCALATE")
        body = [p["body"] for m, path, p in self.writer.calls if "comments" in path][-1]
        self.assertIn("eskalacja (recenzja_b)", body)
        self.assertEqual(len(self.calls.reviews(True)), 2)
        self.assertEqual(self.calls.reviews(False), [])

    def test_class_c_never_gets_a_merge(self):
        """The engine asks the owner; a MERGE of class C (none is decided) would mark nothing and
        start nothing, and neither would its WAIT or RETRY on `scalenie` (HOM-888: tryb.MERGING)."""
        pr = self.ready(29, "C")
        pr.add(Stage.REVIEW_CLAUDE, State.PASS, T0)
        self.assertEqual(self.tick(FakeSource([pr]), LIVE_ALL)[29]["action"], "ASK_OWNER_MERGE")
        merge = engine.Decision(29, HEAD, Action.MERGE, (Stage.MERGE,), klasa="C",
                                keys=("mg:29:x:scalenie:merge:0",))
        self.assertEqual(self.executor.execute(pr.facts(self.now), merge), [])
        self.assertNotIn("mg:29:x:scalenie:merge:0", self.executor.state["keys"])
        for action in (Action.MERGE, Action.WAIT, Action.RETRY):
            decision = engine.Decision(29, HEAD, action, (Stage.MERGE,), klasa="C",
                                       keys=("mg:29:x:scalenie:%s:1" % action.value.lower(),))
            self.executor.execute(pr.facts(self.now), decision)
            self.assertEqual(self.executor.merge_now(pr.facts(self.now), decision), [], action)
        self.assertEqual([a for a, _ in self.calls.runs if a[1] == ex.AUTOMERGE], [])
        self.assertNotIn("automerge", {k.get("outcome") for k in self.executor.state["keys"].values()})


class EvalReading(unittest.TestCase):
    """sources.with_eval: the eval is read once CI and stage 2 passed, before the reviews
    (HOM-1206; K4 read it only after them)."""

    CHECKS = (Stage.CI, Stage.CHECKS)

    def facts(self, klasa, needs_eval, *passed, running=()):
        intake = Result(HEAD, Stage.INTAKE, State.PASS, T0, klasa=klasa, needs_eval=needs_eval)
        return Facts(1, HEAD, tuple([intake] + [Result(HEAD, s, State.PASS, T0) for s in passed]),
                     frozenset((HEAD, s) for s in running))

    def read(self, answer):
        calls = []

        def reader(pr, sha):
            calls.append((pr, sha))
            if isinstance(answer, Exception):
                raise answer
            return answer, "opis"
        return reader, calls

    def test_hom1206_read_after_the_checks_before_the_reviews(self):
        reader, calls = self.read("przeszla")
        for f in (self.facts("A", False, *self.CHECKS),
                  self.facts("A", True), self.facts("A", True, Stage.CI),
                  self.facts("B", True, Stage.CI, running=(Stage.CHECKS,))):
            self.assertIs(sources.with_eval(f, reader, T0), f)
        self.assertEqual(calls, [])
        f = self.facts("B", True, *self.CHECKS)  # no review yet
        got = sources.with_eval(f, reader, T0 + 5)
        self.assertEqual(engine.stage_status(got, Stage.EVAL).value, "PASS")
        self.assertEqual(calls, [(1, HEAD)])
        self.assertIs(sources.with_eval(f, None, T0), f)

    def test_states_become_facts(self):
        f = self.facts("B", True, *self.CHECKS)
        for stan, status in (("przeszla", "PASS"), ("niepotrzebna", "PASS"), ("odmowa", "FAIL"),
                             ("trwa", "w_toku"), ("brak", "brak"), ("nieczytelne", "brak")):
            got = sources.with_eval(f, self.read(stan)[0], T0 + 5)
            self.assertEqual(engine.stage_status(got, Stage.EVAL).value, status, stan)

    def test_hom1206_the_eval_detail_keeps_six_excepted_cases_whole(self):
        """Review B ea1b5e8c of #1090 (B3): the detail handed to m9_guard is cut nowhere below the
        status-description sink (140), so six cases with their main runs still parse."""
        cases = ", ".join("case-%d (main run %s)" % (i, "c" * 12) for i in range(6))
        opis = "1206aaaa1206; fails on main too: " + cases
        f = self.facts("B", True, *self.CHECKS)
        got = sources.with_eval(f, lambda pr, sha: ("przeszla", opis), T0 + 5)
        detail = [r for r in got.results if r.stage == Stage.EVAL][-1].detail
        self.assertGreater(len(detail), 200)
        self.assertEqual(detail, "ewaluacja przeszla: " + opis)

    def test_a_failed_read_adds_nothing(self):
        out = []
        f = self.facts("C", True, *self.CHECKS)
        self.assertIs(sources.with_eval(f, self.read(OSError("gh down"))[0], T0, out.append), f)
        self.assertIn("not read", out[0])


class BehindMainSync(unittest.TestCase):
    """HOM-864 A6: a head behind origin/main is read as `za_main` (never FAIL), and SYNC updates
    the branch once on GitHub; a failed or unanswered update becomes the owner's, without a round."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.now, self.runs, self.answer = T0, [], (0, "{}", "")
        self.executor = ex.Executor(ex.state_path(os.path.join(tmp.name, "decisions.jsonl")),
                                    gh="/usr/bin/gh", run=self.gh_run, clock=lambda: self.now,
                                    out=lambda *_: None)
        self.executor._pull = lambda n: {"merged": False}  # never the live PR #5 (HOM-1951)

    def gh_run(self, argv, **kw):
        ex.check_exec(argv)
        self.runs.append(list(argv))
        if isinstance(self.answer, Exception):
            raise self.answer
        return subprocess.CompletedProcess(argv, *self.answer)

    def facts(self, sha=HEAD, done=frozenset()):
        intake = Result(sha, Stage.INTAKE, State.PASS, T0, klasa="B", needs_eval=True)
        passed = [Result(sha, s, State.PASS, T0) for s in
                  (Stage.CI, Stage.CHECKS, Stage.REVIEW_CLAUDE, Stage.REVIEW_B)]
        return Facts(5, sha, tuple([intake] + passed + [Result(sha, Stage.EVAL, State.BEHIND, T0)]),
                     done=done)

    def tick(self, facts):
        f = self.executor.augment(facts)
        d = engine.decide(f, self.now)
        return d, self.executor.execute(f, d)

    def behind_text(self):
        """automerge's own refusal text (class C, never copied here: read it from the script)."""
        am = load_file("automerge_hom864", ex.AUTOMERGE)
        am.eval_paths = lambda matrix, files: [".claude/hooks/x.py"]
        am.override_for = lambda sha: None
        am.call = lambda cmd, **kw: subprocess.CompletedProcess(cmd, 0, "3\n", "")
        reasons, _ = am.eval_gate({"headRefOid": HEAD}, [], [], lambda path, ref: "")
        return "; ".join(reasons)

    def test_the_eval_refusal_for_a_head_behind_main_is_not_a_fail(self):
        text = self.behind_text()
        self.assertIn("does not contain origin/main", text)
        self.assertEqual(sources.eval_fact("odmowa", text), (State.BEHIND, False))
        self.assertEqual(sources.eval_fact("odmowa", "agent-eval-rfc failed: M3"), (State.FAIL, False))
        self.assertEqual(sources.eval_fact("odmowa"), (State.FAIL, False))
        self.assertEqual(sources.eval_fact("przeszla", text), (State.PASS, False))

    def test_stage2_text_is_etap2s_own(self):
        etap2 = load_file("etap2_hom864", ex.ETAP2)
        res = etap2.podsumuj({"run_checks": {"ok": True}, "model_prompt": {
            "paths": [".claude/hooks/x.py"], "zawiera_main": False, "ok": False}})
        self.assertTrue(sources.behind_only(res), res)
        res = etap2.podsumuj({"run_checks": {"ok": False, "exit": 1}, "model_prompt": {
            "paths": [".claude/hooks/x.py"], "zawiera_main": False, "ok": False}})
        self.assertFalse(sources.behind_only(res), res)

    def test_sync_updates_the_branch_once_with_the_head_pinned(self):
        d, records = self.tick(self.facts())
        self.assertEqual((d.action, d.burns_round), (Action.SYNC, False))
        self.assertEqual(self.runs, [["/usr/bin/gh", "api", "--method", "PUT",
                                      "repos/{owner}/{repo}/pulls/5/update-branch",
                                      "-f", "expected_head_sha=" + HEAD]])
        self.assertEqual([r["outcome"] for r in records], ["synced"])
        d, records = self.tick(self.facts())
        self.assertEqual((d.action, records, len(self.runs)), (Action.WAIT, [], 1))
        self.assertFalse([k for k in self.executor.state["keys"] if ex.is_round_key(k)])

    def test_a_failed_update_goes_to_the_owner_without_a_round(self):
        self.answer = (1, "", "gh: Server Error (HTTP 500)")
        d, records = self.tick(self.facts())
        self.assertEqual([r["outcome"] for r in records], ["failed"])
        d, records = self.tick(self.facts())
        self.assertEqual((d.action, d.exhausted, d.burns_round), (Action.ESCALATE, False, False))
        self.assertEqual(len(self.runs), 1)
        d, _ = self.tick(self.facts())
        self.assertEqual(d.action, Action.WAIT_OWNER)
        self.assertFalse([k for k in self.executor.state["keys"] if ex.is_round_key(k)])

    def test_hom1951_a_merge_conflict_goes_back_to_the_author(self):
        """10 of the 12 failed SYNCs of 15-21.12: only a new commit solves a conflict."""
        self.answer = (1, "", "gh: merge conflict between base and head (HTTP 422)")
        d, records = self.tick(self.facts())
        self.assertEqual([r["outcome"] for r in records], ["conflict"])
        for _ in range(2):
            d, records = self.tick(self.facts())
            self.assertEqual((d.action, d.burns_round, records), (Action.WAIT_PUSH, False, []))
            self.assertIn("konflikt z main", d.reason)
        self.now += ex.WATCHDOG + 1  # never turned into an owner ask later
        self.assertEqual(self.tick(self.facts())[0].action, Action.WAIT_PUSH)
        self.assertEqual(len(self.runs), 1)
        self.assertFalse([k for k in self.executor.state["keys"] if ex.is_round_key(k)])

    def test_hom1951_a_pr_merged_during_the_tick_is_not_a_failed_sync(self):
        """The owner merged after the PR list was read: the branch is gone, nothing to update."""
        self.answer = (1, "", "gh: head ref does not exist (HTTP 422)")
        for merged, outcome in ((True, "merged"), (False, "failed"), (None, "failed")):
            with self.subTest(merged=merged):
                self.executor.state["keys"].clear()
                self.executor._pull = lambda n: None if merged is None else {"merged": merged}
                _, records = self.tick(self.facts())
                self.assertEqual([r["outcome"] for r in records], [outcome])
                self.assertEqual(any(k.endswith(engine.SYNC_FAILED) for k in self.executor.state["keys"]),
                                 outcome == "failed")

    def test_no_new_head_after_the_watchdog_goes_to_the_owner(self):
        self.tick(self.facts())
        self.now += ex.WATCHDOG - 1
        self.assertEqual(self.tick(self.facts())[0].action, Action.WAIT)
        self.now += 2
        self.assertEqual(self.tick(self.facts())[0].action, Action.ESCALATE)
        self.assertEqual(len(self.runs), 1)

    def test_a_crash_between_the_intent_and_the_call_is_bounded_too(self):
        self.answer = RuntimeError("killed")
        d, records = self.tick(self.facts())
        self.assertEqual([r["outcome"] for r in records], ["failed"])
        self.assertEqual(self.tick(self.facts())[0].action, Action.ESCALATE)

    def test_only_this_update_branch_call_is_allowed(self):
        ok = ["/usr/bin/gh", "api", "--method", "PUT", "repos/{owner}/{repo}/pulls/5/update-branch",
              "-f", "expected_head_sha=" + HEAD]
        self.assertEqual(ex.check_exec(ok), ok)
        for bad in (ok[:3] + ["POST"] + ok[4:], ok[:4] + ["repos/{owner}/{repo}/pulls/5/merge"] + ok[5:],
                    ok[:6] + ["expected_head_sha=abc"], ok + ["-f", "x=y"],
                    ["/usr/bin/curl"] + ok[1:]):
            with self.assertRaises(ex.ExecViolation, msg=bad):
                ex.check_exec(bad)

    def test_a_behind_eval_start_is_stored_as_za_main(self):
        self.executor.eval_start = lambda pr, sha: ("odmowa", self.behind_text())
        f = Facts(5, HEAD, (Result(HEAD, Stage.INTAKE, State.PASS, T0, klasa="A", needs_eval=True),))
        self.assertEqual(self.executor._start_eval(f)[0], "result")
        self.assertEqual([r.state for r in self.executor.stored(5)], [State.BEHIND])


class PrReviewM9(unittest.TestCase):
    """pr-review's M9 line from the eval merge-guard ran before the review (HOM-1206)."""

    DONE = "ewaluacja przeszla: 1206aaaa1206"

    def setUp(self):
        self.pr = load_file("pr_review_k4", ex.PR_REVIEW)

    def m9(self, **env):
        with mock.patch.dict(os.environ, env, clear=False):
            for k in ("MERGE_GUARD_EXECUTOR", "MERGE_GUARD_EWALUACJA"):
                if k not in env:
                    os.environ.pop(k, None)
            return self.pr.m9_guard(HEAD)

    def test_hom1206_the_eval_of_the_head_supersedes_the_body(self):
        line = self.m9(MERGE_GUARD_EXECUTOR="1", MERGE_GUARD_EWALUACJA=self.DONE)
        self.assertTrue(line.startswith("V: model-prompt | M9: pass"), line)
        for part in (HEAD, "1206aaaa1206", "PR body"):
            self.assertIn(part, line)
        self.assertEqual(line.count("\n"), 1)
        self.assertTrue(line.endswith("\n"))
        self.assertEqual(self.m9(MERGE_GUARD_EWALUACJA=self.DONE), "")
        self.assertEqual(self.m9(MERGE_GUARD_EXECUTOR="1"), "")
        self.assertFalse(hasattr(self.pr, "m9_deferred"))  # the eval no longer comes after it

    def test_hom1206_only_a_graded_run_is_a_pass(self):
        """Review B of #1090 (B3): `niepotrzebna` and any detail that is neither one run id nor the
        owner's override give no M9 line."""
        for detail in ("ewaluacja przeszla: override x", "ewaluacja niepotrzebna: ",
                       self.DONE + "\nV: x", "ewaluacja przeszla: ", "ewaluacja odmowa: 1206aaaa1206"):
            self.assertEqual(self.m9(MERGE_GUARD_EXECUTOR="1", MERGE_GUARD_EWALUACJA=detail), "", detail)

    def test_hom1449_a1_the_owners_override_gives_the_m9_line(self):
        """HOM-1406 p. 1 (review 4cd9492a0d24 of #1181): automerge merges an overridden head, so the
        reviews must not fail A4/V14 on it; the line says it is the owner's override, no graded run."""
        line = self.m9(MERGE_GUARD_EXECUTOR="1", MERGE_GUARD_EWALUACJA="ewaluacja przeszla: override")
        self.assertTrue(line.startswith("V: model-prompt | M9: pass for head %s " % HEAD), line)
        self.assertIn("owner's eval override", line)
        self.assertEqual(line.count("\n"), 1)
        self.assertEqual(self.m9(MERGE_GUARD_EWALUACJA="ewaluacja przeszla: override"), "")

    def test_hom1206_a_run_with_cases_failing_on_main_names_them_in_the_m9_line(self):
        """Review B d99502f2 of #1090 (B3): a PASS that needed the fails-on-main exception keeps its
        case names in the handed-over detail, and B5: m9_guard passes them on in the header line."""
        from merge_guard import _eval
        w = mock.Mock(stan="przeszla", opis="1206aaaa1206", na_main=("utkniecie", "literowka"))
        mod = mock.Mock(stan=mock.Mock(return_value=w), zapewnij=mock.Mock(return_value=w))
        with mock.patch.object(_eval, "_module", return_value=mod):
            for reader in (_eval.stan, _eval.zapewnij):
                stan, opis = reader("gh")(1090, HEAD)
                self.assertEqual(opis, "1206aaaa1206; fails on main too: utkniecie, literowka")
                detail = "ewaluacja %s: %s" % (stan, opis)
                line = self.m9(MERGE_GUARD_EXECUTOR="1", MERGE_GUARD_EWALUACJA=detail)
                # review B of #1090 (B5): the line is given, naming the run and the main-run evidence
                self.assertIn("run 1206aaaa1206", line)
                self.assertIn("; fails on main too: utkniecie, literowka", line)
            w.na_main = ()
            self.assertEqual(_eval.zapewnij("gh")(1090, HEAD), ("przeszla", "1206aaaa1206"))


class PanelClasses(unittest.TestCase):
    def test_k7_a5_api_status_says_active_or_the_fuse(self):
        from merge_guard import web
        with tempfile.TemporaryDirectory() as d:
            env_file = os.path.join(d, "merge-guard")
            with open(env_file, "w", encoding="utf-8") as f:
                f.write("MERGE_GUARD_LIVE_CLASSES=C\n")  # a leftover line changes nothing
            account = mock.Mock()
            account.read.return_value = {"state": "OK", "resets_at": None}
            panel = web.Panel(os.path.join(d, "decisions.jsonl"), account, {}, clock=lambda: T0,
                              env_file=env_file)
            status = panel.status()
            self.assertEqual(status["classes"], {"A": "LIVE", "B": "LIVE", "C": "LIVE"})
            self.assertEqual((status["mode"], status["fuse"], status["merging"]),
                             ("ACTIVE", False, ["A", "B"]))
            self.assertEqual(status["classes_notes"], [])
            for gone in ("automerge", "classes_text"):
                self.assertNotIn(gone, status)
            with open(env_file, "w", encoding="utf-8") as f:
                f.write("SHADOW_MODE=all\n")
            status = panel.status()   # the next request shows the file as it is now
            self.assertEqual((status["mode"], status["fuse"], status["merging"]),
                             ("SHADOW_MODE=all", True, []))
            self.assertEqual(status["classes"], {"A": "SHADOW", "B": "SHADOW", "C": "SHADOW"})

    def test_panel_page_shows_active_or_the_fuse(self):
        with open(os.path.join(sources.HERE, "panel.html"), encoding="utf-8") as f:
            page = f.read()
        self.assertNotIn("Klasa C: LIVE", page)
        for want in ('"ACTIVE"', '"SHADOW_MODE=all"', "data.merging"):
            self.assertIn(want, page)
        for gone in ("MERGE_GUARD_AUTOMERGE", "github_report", "classes_text", "(K5)"):
            self.assertNotIn(gone, page)


class PrReviewRetry(unittest.TestCase):
    """pr-review's PR_REVIEW_PONOWKA: one more run of that exact head, MAX_RUNS still holds."""

    def setUp(self):
        self.pr = load_file("pr_review_k3", ex.PR_REVIEW)
        self.pr.interrupted = lambda r: False
        self.pr.orca_checks_stop = lambda r: False
        self.pr.head_of = lambda r: (r["head"], 1)
        self.err = io.StringIO()

    def limits(self, runs, env):
        self.pr.pr_runs = lambda n, with_checks_stop=False: runs
        with mock.patch.dict(os.environ, env, clear=False), mock.patch("sys.stderr", self.err):
            os.environ.pop("PR_REVIEW_PONOWKA", None) if not env else None
            return self.pr.check_limits(1, HEAD, False)[0]  # HOM-1068: (runs, number, note)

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
