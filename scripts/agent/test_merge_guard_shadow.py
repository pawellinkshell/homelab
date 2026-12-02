#!/usr/bin/env python3
"""Tests of merge-guard's sources, shadow mode and unit file (HOM-811). No network, no gh.

python3 scripts/agent/test_merge_guard_shadow.py
"""
import contextlib
import datetime as dt
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
from merge_guard import __main__ as cli  # noqa: E402
from merge_guard import engine, shadow, sources  # noqa: E402
from merge_guard.model import Action, Decision, Facts, Result, Stage, State  # noqa: E402

HEAD, OLD = "a" * 40, "b" * 40
UNIT = os.path.join(sources.ROOT, "deploy", "merge-guard", "merge-guard.service")


def iso(epoch):
    return dt.datetime.fromtimestamp(epoch, dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def status(context, state, at=100, description=""):
    return {"context": context, "state": state, "description": description, "created_at": iso(at)}


def check(conclusion, state="completed", path=sources.CI_WORKFLOW):
    return {"status": state, "conclusion": conclusion, "path": path, "updated_at": iso(100)}


class FakeGh:
    """The runner given to sources.GitHub: records every command line, answers from `data`."""

    def __init__(self, data, broken=()):
        self.data, self.broken, self.calls = data, broken, []

    def __call__(self, argv, **kw):
        self.calls.append(list(argv))
        path = argv[5].split("repos/{owner}/{repo}/", 1)[1]
        # the runs of a head differ only in the query: keep `?head_sha=`
        path = path.split("&" if path.startswith("actions/runs?") else "?")[0]
        if path in self.broken:
            return subprocess.CompletedProcess(argv, 1, "", "HTTP 502")
        out = "".join(json.dumps(row) + "\n" for row in self.data.get(path, []))
        return subprocess.CompletedProcess(argv, 0, out, "")


def github(prs, **per_pr):
    """FakeGh data of PRs {number: (sha, file, check runs, statuses)}."""
    data = {"pulls": [{"number": n, "sha": p[0], "draft": False, "user": "someone"}
                      for n, p in prs.items()]}
    for n, (sha, name, runs, statuses) in prs.items():
        data["pulls/%d/files" % n] = [{"filename": name, "status": "modified"}]
        data["actions/runs?head_sha=%s" % sha] = runs
        data["commits/%s/statuses" % sha] = statuses
    return data


def tree(directory):
    out = {}
    for base, _, names in os.walk(directory):
        for name in names:
            path = os.path.join(base, name)
            with open(path, "rb") as f:
                out[os.path.relpath(path, directory)] = (os.path.getmtime(path), f.read())
    return out


class Sandbox(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = tmp.name
        self.etap2 = os.path.join(self.dir, "etap2")
        os.makedirs(self.etap2)
        self.usage = os.path.join(self.dir, "usage.json")
        self.log = os.path.join(self.dir, "state", "decisions.jsonl")
        self.env = {"HOME": self.dir, "PATH": "", "MERGE_GUARD_GH": "/fake/gh",
                    "MERGE_GUARD_LOG": self.log, "MERGE_GUARD_ETAP2_DIR": self.etap2,
                    "MERGE_GUARD_USAGE": self.usage, "SHADOW_MODE": "1",
                    # K3: never the host's /etc/default/merge-guard (CT 103 may run class C live)
                    "MERGE_GUARD_UI_ENV_FILE": os.path.join(self.dir, "no-env-file")}

    def write(self, name, content):
        path = os.path.join(self.dir, name)
        with open(path, "w", encoding="utf-8") as f:
            f.write(content if isinstance(content, str) else json.dumps(content))
        return path

    def lines(self):
        if not os.path.exists(self.log):
            return []
        with open(self.log, encoding="utf-8") as f:
            return [json.loads(line) for line in f]

    def run_once(self, gh, env=None):
        """`main --once` with every other way out of the process closed. The eval reading (K4,
        ewaluacja_pr in production) is a recorder that answers `brak`."""
        def forbidden(*a, **kw):
            raise AssertionError("an outside call: %r" % (a,))
        self.eval_reads = []

        def read_eval(pr, sha):
            self.eval_reads.append((pr, sha))
            return "brak", "no agent-eval-rfc result"
        out, err = io.StringIO(), io.StringIO()
        with mock.patch("subprocess.Popen", forbidden), mock.patch("os.system", forbidden), \
                mock.patch("urllib.request.urlopen", forbidden), \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = cli.main(["--once"], env=self.env if env is None else env, run=gh,
                            eval_reader=read_eval)
        return code, out.getvalue() + err.getvalue()


class ShadowWritesNothing(Sandbox):
    """A6: reads only; the decision log and the panel's snapshot are the files written."""

    PRS = {
        1: (HEAD, "docs/a.md", [check("success")], []),
        2: (OLD, "deploy/homepage/x.yaml", [check("failure")], []),
        3: ("c" * 40, "CLAUDE.md", [check("success")],
            [status("Cezar review", "success"), status("Cezar review B", "success")]),
    }

    def setup_prs(self):
        self.write("etap2/%s.json" % ("c" * 40), {"sha": "c" * 40, "ok": True})
        return FakeGh(github(self.PRS))

    def assert_read_only(self, gh):
        self.assertTrue(gh.calls)
        for argv in gh.calls:
            sources.check_read_only(argv)
            self.assertEqual(argv[:5], ["/fake/gh", "api", "--method", "GET", "--paginate"])
            self.assertFalse({"-X", "-f", "-F", "--field", "--raw-field", "--input"} & set(argv))

    def test_a_tick_only_reads_and_appends_to_the_log(self):
        gh = self.setup_prs()
        before = tree(self.dir)
        code, out = self.run_once(gh)
        self.assertEqual(code, 0, out)
        self.assert_read_only(gh)
        after = tree(self.dir)
        self.assertEqual(set(after) - set(before), {os.path.join("state", "decisions.jsonl"),
                                                    os.path.join("state", "state.json")})
        self.assertEqual({k: after[k] for k in before}, before)
        got = {(r["pr"], r["stage"]): (r["action"], r["klasa"]) for r in self.lines()}
        self.assertEqual(got[(1, "run_checks")], ("START", "A"))
        self.assertEqual(got[(2, "ci")], ("RETURN_FOR_FIX", "B"))
        # CLAUDE.md is a model-prompt path: after the reviewers comes the eval, not the merge
        self.assertEqual(got[(3, "ewaluacja")], ("START", "C"))
        # K4 (HOM-821): the eval is read (only for that head, after its review passed), no note
        self.assertEqual([pr for pr, _ in self.eval_reads], [3])
        self.assertEqual([r.get("note") for r in self.lines() if r["stage"] == "ewaluacja"], [None])
        self.assertIn("shadow PR #1", out)

    def test_no_variable_means_shadow(self):
        env = dict(self.env)
        del env["SHADOW_MODE"]
        gh = self.setup_prs()
        self.assertEqual(self.run_once(gh, env)[0], 0)
        self.assert_read_only(gh)
        self.assertEqual({r["mode"] for r in self.lines()}, {"shadow"})

    def test_only_an_explicit_zero_leaves_shadow(self):
        for value in (None, "", "1", "true", "yes", "false", "off"):
            env = {} if value is None else {"SHADOW_MODE": value}
            self.assertTrue(shadow.shadow_mode(env), value)
        self.assertFalse(shadow.shadow_mode({"SHADOW_MODE": "0"}))

    def test_live_mode_is_refused_before_any_call(self):
        gh = self.setup_prs()
        code, out = self.run_once(gh, dict(self.env, SHADOW_MODE="0"))
        self.assertEqual((code, gh.calls, self.lines()), (2, [], []))
        self.assertIn("no mode makes every class live", out)  # K3: only MERGE_GUARD_LIVE_CLASSES
        with self.assertRaises(NotImplementedError):
            shadow.make_effector({"SHADOW_MODE": "0"}, self.log)

    def test_every_write_command_is_refused(self):
        good = ["gh", "api", "--method", "GET", "--paginate", "repos/{owner}/{repo}/pulls",
                "--jq", "."]
        self.assertEqual(sources.check_read_only(good), good)
        path = "repos/{owner}/{repo}/issues/1/comments"
        bad = [["gh", "pr", "merge", "1"], ["gh", "pr", "comment", "1", "-b", "x"],
               ["gh", "api", "-X", "POST", path], ["gh", "api", path, "-f", "body=x"],
               ["gh", "api", "--method", "POST", "--paginate", path, "--jq", "."],
               ["gh", "api", "--method", "GET", "--paginate", "graphql", "--jq", "."],
               ["gh", "api", "--method", "GET", "--paginate", "repos/{owner}/{repo}/../x", "--jq", "."],
               good + ["-f", "a=b"], good[:6] + ["--input", "f"]]
        for argv in bad:
            with self.assertRaises(sources.ReadOnlyViolation, msg=argv):
                sources.check_read_only(argv)

    def test_a_broken_read_gives_no_decision_for_that_pr(self):
        data = github(self.PRS)
        gh = FakeGh(data, broken=("commits/%s/statuses" % HEAD,))
        code, _ = self.run_once(gh)
        self.assertEqual(code, 3)
        mine = [r for r in self.lines() if r["pr"] == 1]
        self.assertEqual([r["action"] for r in mine], ["NO_DECISION"])
        self.assertIn(2, [r["pr"] for r in self.lines()])

    def test_unreadable_pr_list(self):
        code, _ = self.run_once(FakeGh({}, broken=("pulls",)))
        self.assertEqual(code, 3)
        self.assertEqual([(r["pr"], r["action"]) for r in self.lines()], [(None, "NO_DECISION")])

    def test_renovate_and_draft_are_not_read_further(self):
        gh = FakeGh({"pulls": [{"number": 4, "sha": HEAD, "draft": False, "user": "renovate[bot]"},
                               {"number": 5, "sha": OLD, "draft": True, "user": "someone"}]})
        self.assertEqual(self.run_once(gh)[0], 0)
        self.assertEqual(len(gh.calls), 1)
        self.assertEqual([r["action"] for r in self.lines()], ["SKIP", "HOLD_GATE"])

    def test_bad_interval_and_no_gh(self):
        gh = FakeGh({})
        self.assertEqual(self.run_once(gh, dict(self.env, MERGE_GUARD_INTERVAL="5"))[0], 2)
        env = dict(self.env)
        del env["MERGE_GUARD_GH"]
        self.assertEqual(self.run_once(gh, env)[0], 2)
        self.assertEqual(gh.calls, [])


class Log(Sandbox):
    def decision(self, action=Action.START, stages=(Stage.CI, Stage.CHECKS), pr=1, sha=HEAD, **kw):
        return Decision(pr, sha, action, stages, "why", "A", **kw)

    def effector(self):
        return shadow.ShadowEffector(self.log, out=lambda line: None, clock=lambda: 0)

    def test_one_line_per_pr_sha_stage(self):
        self.effector().tick([self.decision()])
        self.assertEqual([(r["pr"], r["sha"], r["stage"], r["action"]) for r in self.lines()],
                         [(1, HEAD, "ci", "START"), (1, HEAD, "run_checks", "START")])
        self.assertEqual(self.lines()[0]["ts"], "1970-01-01T00:00:00Z")

    def test_only_changes_are_logged(self):
        e = self.effector()
        self.assertEqual(e.tick([self.decision()]), 2)
        self.assertEqual(e.tick([self.decision()]), 0)
        self.assertEqual(e.tick([self.decision(sha=OLD)]), 2)
        self.assertEqual(e.tick([], [(2, "x")]), 1)
        self.assertEqual(e.tick([], [(2, "x")]), 0)

    def test_one_line_per_limit_window(self):
        e = self.effector()
        held = [self.decision(Action.HOLD_LIMIT, (), pr=n, until=600.0) for n in (1, 2)]
        for _ in range(3):
            e.tick(held)
        self.assertEqual([(r["action"], r["prs"]) for r in self.lines()], [("HOLD_LIMIT", [1, 2])])
        self.assertEqual(e.tick([self.decision()]), 2)  # after the pause the PR shows again
        e.tick([self.decision(Action.HOLD_LIMIT, (), until=9000.0)])
        self.assertEqual([r["action"] for r in self.lines()].count("HOLD_LIMIT"), 2)

    def test_a_pr_joining_a_pause_is_logged(self):
        e = self.effector()

        def held(*prs):
            return [self.decision(Action.HOLD_LIMIT, (), pr=n, until=600.0) for n in prs]

        for prs in ((1,), (1, 2), (2,), (1, 2)):  # leaving and coming back is no news
            e.tick(held(*prs))
        e.tick([], [(None, "PR list not read")])   # nor is a tick that read nothing
        e.tick(held(1, 2))
        self.assertEqual([r["prs"] for r in self.lines() if r["action"] == "HOLD_LIMIT"],
                         [[1], [1, 2]])

    def test_two_pauses_are_two_lines(self):
        self.effector().tick([
            self.decision(Action.HOLD_LIMIT, (Stage.REVIEW_CLAUDE,), pr=1, until=600.0),
            self.decision(Action.HOLD_LIMIT, (Stage.REVIEW_CODEX,), pr=2, until=900.0)])
        self.assertEqual([r["prs"] for r in self.lines()], [[1], [2]])

    def limited_queue(self, now):
        """PR 1 stopped on the limit in the Claude review, PR 2 failed CI."""
        self.write("etap2/%s.json" % HEAD, {"sha": HEAD, "ok": True})
        return FakeGh(github({
            1: (HEAD, "docs/a.md", [check("success")],
                [status("Cezar review", "pending", now - 60, "Przerwane limitem; po resecie")]),
            2: (OLD, "docs/b.md", [check("failure")], [])}))

    def test_limit_status_holds_only_the_claude_review(self):
        now = dt.datetime.now(dt.timezone.utc).timestamp()
        self.assertEqual(self.run_once(self.limited_queue(now))[0], 0)
        got = [(r["pr"], r["stage"], r["action"], r.get("prs")) for r in self.lines()]
        self.assertEqual(got, [(None, None, "HOLD_LIMIT", [1]),
                               (2, "ci", "RETURN_FOR_FIX", None)])

    def test_another_account_lifts_the_pause_without_a_restart(self):
        """HOM-816 A2: one Source and one effector, usage.json rewritten between two ticks."""
        now = dt.datetime.now(dt.timezone.utc).timestamp()
        source = sources.Source(sources.GitHub("/fake/gh", run=self.limited_queue(now)),
                                self.etap2, self.usage)
        effector = shadow.ShadowEffector(self.log, out=lambda line: None)

        def tick(pct):
            self.write("usage.json", {"limit_5h": "%d%% · odnowienie 23:59" % pct,
                                      "limit_tydzien": "%d%% · odnowienie pt 31.12 23:59" % pct})
            cli.tick(source, effector, dt.datetime.now(dt.timezone.utc).timestamp(),
                     out=lambda line: None)
            with open(shadow.snapshot_path(self.log), encoding="utf-8") as f:
                data = json.load(f)
            first = data["prs"][0]
            return first["action"], first["stages"], data["hold"] is not None

        self.assertEqual(tick(100), ("HOLD_LIMIT", ["recenzja_claude"], True))   # Pro, used up
        self.assertEqual(tick(7), ("START", ["recenzja_claude"], False))         # Max
        self.assertEqual(tick(100), ("HOLD_LIMIT", ["recenzja_claude"], True))

    def test_codex_is_not_needed_outside_class_b(self):
        def row(klasa):
            facts = Facts(1, HEAD, (Result(HEAD, Stage.INTAKE, State.PASS, 1, klasa=klasa,
                                           needs_eval=False),
                                    Result(HEAD, Stage.REVIEW_CODEX, State.UNKNOWN, 2)))
            return shadow.pr_row("t", facts, self.decision())

        for klasa, status_, unknown in (("A", "nie_dotyczy", {}), ("C", "nie_dotyczy", {}),
                                        ("B", "nieznane_1", {"recenzja_codex": 1})):
            got = row(klasa)
            self.assertEqual((got["statuses"]["recenzja_codex"], got["unknown"]), (status_, unknown),
                             klasa)


class Mappings(Sandbox):
    def states(self, results):
        return [r.state for r in results]

    def test_ci(self):
        self.assertEqual(sources.ci_facts(HEAD, []), ([], False))
        other = check("failure", path=".github/workflows/pr-etykiety.yml")
        self.assertEqual(sources.ci_facts(HEAD, [other]), ([], False))
        self.assertEqual(sources.ci_facts(HEAD, [check(None, "in_progress")]), ([], True))
        for runs, state in (([check("success"), check("skipped"), check("neutral")], State.PASS),
                            ([check("failure"), check(None, "queued")], State.FAIL),
                            ([check("success"), check("failure")], State.FAIL),
                            ([check("cancelled")], State.UNKNOWN),
                            ([check("timed_out"), check("success")], State.UNKNOWN)):
            results, running = sources.ci_facts(HEAD, runs)
            self.assertEqual((self.states(results), running), ([state], False), runs)

    def test_reviews(self):
        results, running = sources.review_facts(HEAD, [
            status("Cezar review", "success", 300), status("Cezar review", "pending", 200, "Recenzja trwa"),
            status("Cezar review", "failure", 100, "FAIL (przebieg x)"),
            status("Cezar review B", "pending", 100, "Recenzja trwa (przebieg y)"),
            status("Sprawdzenia", "failure")])
        self.assertEqual(self.states(results), [State.FAIL, State.PASS])
        self.assertEqual(running, [Stage.REVIEW_CODEX])

    def test_two_statuses_of_one_second_keep_githubs_order(self):
        results, running = sources.review_facts(HEAD, [  # newest first, as GitHub lists them
            status("Cezar review", "success", 100),
            status("Cezar review", "pending", 100, "Recenzja trwa")])
        self.assertEqual((self.states(results), running), ([State.PASS], []))

    def test_review_status_kinds(self):
        for state, text, want in (
                ("failure", "FAIL etap 2: run_checks", []), ("failure", "FAIL S2 (przebieg x)", []),
                ("error", "", [State.UNKNOWN]),
                ("pending", "Przerwane limitem; Cezar wznowi przebieg x", [State.LIMIT])):
            results, running = sources.review_facts(HEAD, [status("Cezar review B", state, 1, text)])
            self.assertEqual((self.states(results), running), (want, []), text)

    def test_history_counts_only_the_owners_failed_older_heads(self):
        def comment(sha, verdict, who="OWNER", second=""):
            return {"author_association": who, "updated_at": iso(5), "body":
                    "<!-- orca-pr-review%s run=r1 sha=%s verdict=%s -->" % (second, sha, verdict)}
        got = sources.history_facts(HEAD, [
            comment(OLD, "fail"), comment("c" * 40, "fail", second="-b"), comment("d" * 40, "pass"),
            comment("e" * 40, "fail", who="NONE"), comment(HEAD, "fail")])
        self.assertEqual([(r.sha, r.stage) for r in got],
                         [(OLD, Stage.REVIEW_CLAUDE), ("c" * 40, Stage.REVIEW_CODEX)])

    def test_checks_from_stage_two(self):
        def read(alive=lambda pid: False):
            results, running = sources.checks_facts(self.etap2, HEAD, alive)
            return self.states(results), running
        self.assertEqual(read(), ([], False))
        self.write("etap2/%s.err" % HEAD, "boom")
        self.assertEqual(read(), ([State.UNKNOWN], False))
        for body, state in (({"sha": HEAD, "ok": True}, State.PASS),
                            ({"sha": HEAD, "ok": False, "run_checks": {"exit": 1}}, State.FAIL),
                            ({"sha": HEAD, "ok": False, "run_checks": {"exit": "timeout"}}, State.UNKNOWN),
                            ({"sha": OLD, "ok": True}, State.UNKNOWN),
                            ({"sha": HEAD}, State.UNKNOWN), ("{broken", State.UNKNOWN)):
            self.write("etap2/%s.json" % HEAD, body)
            self.assertEqual(read(), ([state], False), body)
        self.write("etap2/%s.lock" % HEAD, "123")
        self.assertEqual(read(lambda pid: pid == 123), ([], True))

    def usage_reading(self, data, age=0):
        self.write("usage.json", data)
        now = os.path.getmtime(self.usage) + age
        source = sources.Source(None, self.etap2, self.usage)
        return source.signal(now), now

    def test_usage_signal(self):
        signal, now = self.usage_reading({"limit_5h": "100% · odnowienie 23:59",
                                          "limit_tydzien": "40% · odnowienie pt 14.11 06:59"})
        self.assertTrue(signal.exhausted)
        self.assertGreater(signal.reset_at, now - 60)
        signal, _ = self.usage_reading({"limit_5h": "12% · odnowienie 23:59"})
        self.assertEqual((signal.exhausted, signal.reset_at), (False, None))
        self.assertIsNone(self.usage_reading({"limit_5h": "brak danych"})[0])
        self.assertIsNone(self.usage_reading({"limit_5h": "100% · odnowienie 23:59"}, age=3600)[0])

    def test_class_and_eval_by_the_repo_rules(self):
        rules = sources.Rules()
        for name, klasa, needs_eval in (
                ("docs/a.md", "A", False), ("deploy/homepage/x.yaml", "B", False),
                ("deploy/merge-guard/merge-guard.service", "C", False),
                (".ai/orca/workflows/pr-review.yaml", "B", True), ("CLAUDE.md", "C", True)):
            r = rules.intake(HEAD, [{"filename": name, "status": "modified"}], 1)
            self.assertEqual((r.state, r.klasa, r.needs_eval), (State.PASS, klasa, needs_eval), name)

    def test_classification_error_is_unknown(self):
        self.assertEqual(sources.Rules().intake(HEAD, [], 1).state, State.UNKNOWN)
        broken = sources.Rules(root=self.dir)
        r = broken.intake(HEAD, [{"filename": "docs/a.md"}], 1)
        self.assertEqual(r.state, State.UNKNOWN)


def run(run_id, conclusion, at=100):
    """A finished CI run of the head with its id (HOM-829)."""
    return {"id": run_id, "status": "completed", "conclusion": conclusion,
            "path": sources.CI_WORKFLOW, "updated_at": iso(at)}


def job(**steps):
    """The jobs of one run: one job `checks` with steps {name: conclusion}."""
    return [{"name": "checks", "steps": [{"name": n.replace("_", " "), "conclusion": c}
                                         for n, c in steps.items()]}]


class CiStepByStep(Sandbox):
    """HOM-829: a newer green run of the same SHA supersedes a red one, step by step, like automerge."""

    def judge(self):
        judge = sources.Rules().ci_judge()
        self.assertIsNotNone(judge)
        return judge

    def facts(self, runs, jobs):
        def steps(run_id):
            if run_id not in jobs:
                raise sources.ReadError("HTTP 502")
            return jobs[run_id]
        return sources.ci_facts(HEAD, runs, steps=steps, judge=self.judge())

    def state(self, runs, jobs):
        results, running = self.facts(runs, jobs)
        self.assertFalse(running)
        return results[0].state, results[0].detail

    def test_a1_newer_green_run_supersedes_a_red_form_step(self):
        runs = [run(1, "failure", 100), run(2, "success", 200)]
        jobs = {1: job(Forma_PR="failure", Testy="success"), 2: job(Forma_PR="success", Testy="success")}
        state, detail = self.state(runs, jobs)
        self.assertEqual(state, State.PASS)
        self.assertIn("krok po kroku", detail)

    def test_a2_an_edited_run_never_hides_a_red_code_step(self):
        runs = [run(1, "failure", 100), run(2, "success", 200)]
        jobs = {1: job(Forma_PR="success", Testy="failure"), 2: job(Forma_PR="success", Testy="skipped")}
        state, detail = self.state(runs, jobs)
        self.assertEqual(state, State.FAIL)
        self.assertIn("Testy", detail)

    def test_a2_incomplete_jobs_of_the_red_run_keep_the_fail(self):
        """Second review B3/B5: a green `edited` run never turns CI green when the older failed
        run's jobs are empty, lack steps, are malformed or show no red step."""
        runs = [run(1, "failure", 100), run(2, "success", 200)]
        edited = job(Forma_PR="success", Testy="skipped")
        for broken in ([], [{"name": "checks"}], [{"name": "checks", "steps": []}],
                       [{"name": "checks", "steps": [{"conclusion": "failure"}]}],
                       ["checks"], job(Forma_PR="success", Testy="success"),
                       job(Forma_PR="success", Testy="skipped")):
            self.assertEqual(self.state(runs, {1: broken, 2: edited})[0], State.FAIL, broken)
        # the green run's own jobs incomplete: FAIL too
        self.assertEqual(self.state(runs, {1: job(Forma_PR="failure"), 2: []})[0], State.FAIL)

    FORM = "Forma PR i commitów (check_forma, HOM-645)"

    def edited_flow(self):
        """The real `edited` workflow: a full run red on the form step, then an `edited` run that
        checks only the description (`Opis PR`) and skips the form and code steps."""
        runs = [run(1, "failure", 100), run(2, "success", 200)]
        full = [{"name": "checks", "steps": [{"name": self.FORM, "conclusion": "failure"},
                                             {"name": "Testy", "conclusion": "success"}]}]
        edited = [{"name": "checks", "steps": [{"name": self.FORM, "conclusion": "skipped"},
                                               {"name": "Opis PR", "conclusion": "success"},
                                               {"name": "Testy", "conclusion": "skipped"}]}]
        return runs, {1: full, 2: edited}

    def rejudged(self, runs, jobs, rejudge):
        results, running = sources.ci_facts(HEAD, runs, steps=lambda i: jobs[i],
                                            judge=self.judge(), rejudge=rejudge)
        self.assertFalse(running)
        return results[0].state

    def test_b5_edited_run_and_the_form_judged_on_the_pr_now(self):
        runs, jobs = self.edited_flow()
        asked = []
        self.assertEqual(self.rejudged(runs, jobs, lambda step: asked.append(step) or True), State.PASS)
        self.assertEqual(asked, [self.FORM])
        self.assertEqual(self.rejudged(runs, jobs, lambda step: False), State.FAIL)
        self.assertEqual(self.rejudged(runs, jobs, None), State.FAIL)

        def broken(step):
            raise RuntimeError("gh: HTTP 502")
        self.assertEqual(self.rejudged(runs, jobs, broken), State.FAIL)
        # a red code step is never rejudged: the PR text cannot clear it
        jobs[1][0]["steps"][1]["conclusion"] = "failure"
        self.assertEqual(self.rejudged(runs, jobs, lambda step: True), State.FAIL)

    def test_b5_a3_edited_flow_burns_no_round(self):
        runs, jobs = self.edited_flow()
        intake = Result(HEAD, Stage.INTAKE, State.PASS, 10, klasa="C", needs_eval=False)
        returned = frozenset({"mg:7:%s:return" % HEAD})
        ci, _ = sources.ci_facts(HEAD, runs, steps=lambda i: jobs[i], judge=self.judge(),
                                 rejudge=lambda step: True)
        d = engine.decide(Facts(7, HEAD, (intake,) + tuple(ci), done=returned), 300)
        self.assertEqual((d.action, d.stages, d.rounds), (Action.START, (Stage.CHECKS,), 0))

    def test_b3_a_run_that_ended_otherwise_supersedes_nothing(self):
        """Second review round 3: a full run that timed out (or was cancelled, ...) before the code
        steps, then a green `edited` run: the old red result stands, never PASS."""
        runs, jobs = self.edited_flow()
        stopped = [{"name": "checks", "steps": [{"name": self.FORM, "conclusion": "success"},
                                                {"name": "Testy", "conclusion": "cancelled"}]}]
        for how in ("timed_out", "cancelled", "startup_failure", "action_required", "stale"):
            three = [runs[0], run(3, how, 150), runs[1]]
            state = self.rejudged(three, {**jobs, 3: stopped}, lambda step: True)
            self.assertEqual(state, State.FAIL, how)
        # the same with steps skipped instead of cancelled
        skipped = [{"name": "checks", "steps": [{"name": self.FORM, "conclusion": "success"},
                                                {"name": "Testy", "conclusion": "skipped"}]}]
        three = [runs[0], run(3, "timed_out", 150), runs[1]]
        self.assertEqual(self.rejudged(three, {**jobs, 3: skipped}, lambda step: True), State.FAIL)

    def test_b3_a_step_without_a_conclusion_keeps_the_fail(self):
        runs = [run(1, "failure", 100), run(2, "success", 200)]
        for bad in (None, "", 3):
            jobs = {1: [{"name": "checks", "steps": [{"name": "Testy", "conclusion": "failure"}]}],
                    2: [{"name": "checks", "steps": [{"name": "Testy", "conclusion": "success"},
                                                     {"name": "Lint", "conclusion": bad}]}]}
            self.assertEqual(self.state(runs, jobs)[0], State.FAIL, bad)

    def form_source(self, commits):
        data = {"pulls/7/commits": commits}
        source = sources.Source(sources.GitHub("/fake/gh", run=FakeGh(data)), self.etap2, self.usage)
        return source

    def test_b5_form_now_uses_check_formas_functions_on_the_pr(self):
        commits = [{"sha": "c" * 40, "message": "fix(x): y (HOM-1)\n\nbody", "date": "2026-12-02T10:00:00Z",
                    "parents": 1},
                   {"sha": "d" * 40, "message": "Merge origin/main", "date": "", "parents": 2}]
        source = self.form_source(commits)
        seen = {}

        class Forma:
            findings = []

            def rules(self):
                return {"r": 1}

            def pr_findings(self, title, body, files, issue, r):
                seen.update(title=title, body=body, files=files, issue=issue)
                return list(self.findings)

            def commits_findings(self, commits, r):
                seen["commits"] = commits
                return []
        forma = Forma()
        source.rules._forma = forma
        pr = {"number": 7, "title": "T (HOM-1)", "body": "Closes HOM-1"}
        files = [{"filename": "docs/a.md", "status": "modified", "previous_filename": None}]
        self.assertTrue(source.form_now(pr, files)("Forma PR i commitów"))
        self.assertEqual((seen["title"], seen["body"], seen["issue"]), ("T (HOM-1)", "Closes HOM-1", None))
        self.assertEqual(seen["files"], [{"filename": "docs/a.md", "status": "modified"}])
        self.assertEqual(seen["commits"], [("c" * 40, "fix(x): y (HOM-1)", "body", "2026-12-02T10:00:00Z")])
        forma.findings = ["E: PR body says `Klasa: B`, the changed files are class C"]
        self.assertFalse(source.form_now(pr, files)("Forma PR i commitów"))
        # the real check_forma of this checkout: a body without `Closes HOM-xx` is not fixed
        real = self.form_source(commits[:1])
        self.assertFalse(real.form_now({"number": 7, "title": "T", "body": "nic"}, files)("x"))
        broken = sources.Source(sources.GitHub("/fake/gh", run=FakeGh({}, broken=("pulls/7/commits",))),
                                self.etap2, self.usage)
        self.assertFalse(broken.form_now(pr, files)("x"))

    # The steps of the real CI runs of PR #836 at 5567a98 (job 'Sprawdzenia PR'): a red form step (the body
    # said `Klasa: B`), then the green full run after the PR was reopened (runs 46801418630 and
    # 46802652590, read with GET actions/runs/<id>/jobs on 2026-12-02).
    REAL_RED = [('Set up job', 'success'), ('Opis PR (Closes HOM-xx, bez WIP)', 'success'), ('Pobierz repozytorium', 'success'), ('Zmienione pliki', 'success'), ('Zainstaluj gitleaks (z weryfikacją sumy kontrolnej)', 'success'), ('Skan sekretów (gitleaks) w commitach PR', 'success'), ('Forma PR i commitów (check_forma, HOM-645)', 'failure'), ('Mapa adresów IP (192.168.51.x)', 'success'), ('Skonfiguruj Python (venv)', 'success'), ('Konfiguracja Homepage (YAML i zmienne HOMEPAGE_VAR_*)', 'success'), ('Konfiguracja Homepage (docker compose config)', 'success'), ('Dokumentacja (mkdocs build --strict)', 'skipped'), ('Post Pobierz repozytorium', 'success'), ('Complete job', 'success')]
    REAL_GREEN = [('Set up job', 'success'), ('Opis PR (Closes HOM-xx, bez WIP)', 'success'), ('Pobierz repozytorium', 'success'), ('Zmienione pliki', 'success'), ('Zainstaluj gitleaks (z weryfikacją sumy kontrolnej)', 'success'), ('Skan sekretów (gitleaks) w commitach PR', 'success'), ('Forma PR i commitów (check_forma, HOM-645)', 'success'), ('Mapa adresów IP (192.168.51.x)', 'success'), ('Skonfiguruj Python (venv)', 'success'), ('Konfiguracja Homepage (YAML i zmienne HOMEPAGE_VAR_*)', 'success'), ('Konfiguracja Homepage (docker compose config)', 'success'), ('Dokumentacja (mkdocs build --strict)', 'skipped'), ('Post Pobierz repozytorium', 'success'), ('Complete job', 'success')]
    REAL_EDITED_RUNS = ("Set up job", "Opis PR (Closes HOM-xx, bez WIP)", "Complete job")

    def real_jobs(self, steps):
        return [{"name": 'Sprawdzenia PR', "steps": [{"name": n, "conclusion": c} for n, c in steps]}]

    def test_replay_of_the_836_incident(self):
        runs = [run(46801418630, "failure", 100), run(46802652590, "success", 200)]
        jobs = {46801418630: self.real_jobs(self.REAL_RED), 46802652590: self.real_jobs(self.REAL_GREEN)}
        self.assertEqual(self.rejudged(runs, jobs, None), State.PASS)   # full green run: no rejudge
        # the same red run followed by an `edited` run (pr-checks.yml skips checkout and every step
        # after it on `edited`): only the form step is judged again on the PR now
        edited = [(n, c if n in self.REAL_EDITED_RUNS else "skipped") for n, c in self.REAL_GREEN]
        jobs[46802652590] = self.real_jobs(edited)
        self.assertEqual(self.rejudged(runs, jobs, lambda step: True), State.PASS)
        self.assertEqual(self.rejudged(runs, jobs, lambda step: False), State.FAIL)
        self.assertEqual(self.rejudged(runs, jobs, None), State.FAIL)
        # a red code step of the full run (gitleaks) is never cleared by an `edited` run
        code_red = [(n, "failure" if n.startswith("Skan sekret") else c) for n, c in self.REAL_RED]
        jobs[46801418630] = self.real_jobs(code_red)
        self.assertEqual(self.rejudged(runs, jobs, lambda step: True), State.FAIL)

    def test_fails_closed(self):
        runs = [run(1, "failure", 100), run(2, "success", 200)]
        green = {1: job(Forma_PR="failure"), 2: job(Forma_PR="success")}
        self.assertEqual(self.state(runs, {2: green[2]})[0], State.FAIL)       # jobs not read
        no_ids = [dict(r, id=None) for r in runs]
        self.assertEqual(self.state(no_ids, green)[0], State.FAIL)            # no run ids
        self.assertEqual(self.state(runs[:1], green)[0], State.FAIL)          # one run only
        results, _ = sources.ci_facts(HEAD, runs)                              # no reader: as before
        self.assertEqual(results[0].state, State.FAIL)
        results, running = self.facts(runs + [dict(run(3, None), status="in_progress")], green)
        self.assertEqual((results[0].state, running), (State.FAIL, False))   # one still runs
        self.assertEqual(self.state([run(1, "failure", 100), run(2, "failure", 200)],
                                    {1: job(Forma_PR="failure"), 2: job(Forma_PR="failure")})[0],
                         State.FAIL)

    def test_the_source_reads_the_jobs_with_gets_only(self):
        data = github({7: (HEAD, "docs/a.md", [run(11, "failure", 100), run(12, "success", 200)], [])})
        data["actions/runs/11/jobs"] = job(Forma_PR="failure", Testy="success")
        data["actions/runs/12/jobs"] = job(Forma_PR="success", Testy="success")
        gh = FakeGh(data)
        source = sources.Source(sources.GitHub("/fake/gh", run=gh), self.etap2, self.usage)
        facts = source.facts({"number": 7, "sha": HEAD, "user": "someone"}, 1000)
        [ci] = [r for r in facts.results if r.stage == Stage.CI]
        self.assertEqual(ci.state, State.PASS)
        for argv in gh.calls:
            sources.check_read_only(argv)
        self.assertIn("actions/runs/12/jobs?per_page=100", " ".join(map(str, sum(gh.calls, []))))

    def test_a3_a_superseded_red_run_burns_no_round(self):
        intake = Result(HEAD, Stage.INTAKE, State.PASS, 10, klasa="A", needs_eval=False)
        returned = frozenset({"mg:7:%s:return" % HEAD})
        red = Facts(7, HEAD, (intake, Result(HEAD, Stage.CI, State.FAIL, 20)), done=returned)
        self.assertEqual(engine.decide(red, 30).action, Action.WAIT_PUSH)
        self.assertEqual(engine.decide(red, 30).rounds, 1)
        runs = [run(1, "failure", 20), run(2, "success", 40)]
        ci, _ = self.facts(runs, {1: job(Forma_PR="failure"), 2: job(Forma_PR="success")})
        green = Facts(7, HEAD, (intake,) + tuple(ci), done=returned)
        d = engine.decide(green, 50)
        self.assertEqual((d.action, d.stages, d.rounds), (Action.START, (Stage.CHECKS,), 0))


class Unit(unittest.TestCase):
    """A7: the unit starts the module in shadow mode."""

    def test_unit_file(self):
        with open(UNIT, encoding="utf-8") as f:
            lines = f.read().splitlines()
        for want in ("Environment=SHADOW_MODE=1", "ExecStart=/usr/bin/python3 -m merge_guard",
                     "User=claude", "NoNewPrivileges=yes", "Restart=always",
                     "RestartPreventExitStatus=2", "StateDirectory=merge-guard",
                     "Environment=MERGE_GUARD_LOG=/var/lib/merge-guard/decisions.jsonl",
                     "EnvironmentFile=-/etc/default/merge-guard"):
            self.assertIn(want, lines)
        self.assertEqual([x for x in lines if "SHADOW_MODE=0" in x and not x.startswith("#")], [])


if __name__ == "__main__":
    unittest.main()
