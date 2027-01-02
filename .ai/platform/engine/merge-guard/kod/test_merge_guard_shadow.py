#!/usr/bin/env python3
"""Tests of merge-guard's sources, shadow mode and unit file (HOM-811). No network, no gh.

python3 .ai/platform/engine/merge-guard/kod/test_merge_guard_shadow.py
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
from merge_guard import engine, github_reporter, shadow, sources  # noqa: E402
from merge_guard.model import Action, Decision, Facts, Result, Stage, State  # noqa: E402

HEAD, OLD = "a" * 40, "b" * 40
# etap2.podsumuj's text for a model-prompt head without origin/main (HOM-864)
BEHIND_FINDING = "model-prompt: głowa nie zawiera origin/main (.claude/hooks/x.py)"
UNIT = os.path.join(sources.ROOT, ".ai/platform/engine/merge-guard/kod", "merge-guard.service")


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
                    "MERGE_GUARD_USAGE": self.usage, "SHADOW_MODE": "all",
                    # never the host's /etc/default/merge-guard (HOM-823); the fuse comes from the
                    # process environment here: nothing is executed, only read and reported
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
            code = cli.main(["--once"], rounds_file=os.path.join(self.dir, "no-rounds"), env=self.env if env is None else env, run=gh,
                            eval_reader=read_eval)
        return code, out.getvalue() + err.getvalue()


class ShadowWritesNothing(Sandbox):
    """A6: reads only; the decision log and the panel's snapshot are the files written."""

    PRS = {
        1: (HEAD, ".ai/platform/engine/okf/kod/a.py", [check("success")], []),
        2: (OLD, "deploy/homepage/x.yaml", [check("failure")], []),
        3: ("c" * 40, "CLAUDE.md", [check("success")],
            [status("Orca review", "success"), status("Orca review B", "success")]),
    }

    def setup_prs(self):
        self.write("etap2/%s.json" % ("c" * 40), {"sha": "c" * 40, "ok": True})
        return FakeGh(github(self.PRS))

    def reads(self, gh):
        """The GET calls; the rest are the reporter's own writes (status, checklist comment)."""
        out = []
        for argv in gh.calls:
            if argv[2:4] == ["--method", "GET"]:
                out.append(argv)
            else:  # K7: reported also under the fuse; only the reporter's allowed writes
                github_reporter.check_write(argv)
        return out

    def assert_read_only(self, gh):
        self.assertTrue(gh.calls)
        for argv in self.reads(gh):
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
        # HOM-865: PR #2 spends a round (RETURN_FOR_FIX): the fuse records only its round key in
        # executor.json; nothing runs and nothing else is written
        self.assertEqual(set(after) - set(before), {os.path.join("state", "decisions.jsonl"),
                                                    os.path.join("state", "state.json"),
                                                    os.path.join("state", "report.json"),
                                                    os.path.join("state", "executor.json")})
        with open(os.path.join(self.dir, "state", "executor.json"), encoding="utf-8") as f:
            keys = json.load(f)["keys"]
        self.assertEqual({(k, v["outcome"]) for k, v in keys.items()},
                         {("mg:2:%s:burned" % OLD, "shadow")})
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

    def test_k7_no_variable_means_the_target_mode(self):
        env = dict(self.env)
        del env["SHADOW_MODE"]
        gh = self.setup_prs()
        code, out = self.run_once(gh, env)
        self.assertEqual(code, 0, out)
        self.assertIn("ACTIVE", out)
        self.assertEqual({r["mode"] for r in self.lines() if r.get("pr")}, {"live"})

    def test_only_an_explicit_zero_leaves_shadow(self):
        for value in (None, "", "1", "true", "yes", "false", "off"):
            env = {} if value is None else {"SHADOW_MODE": value}
            self.assertTrue(shadow.shadow_mode(env), value)
        self.assertFalse(shadow.shadow_mode({"SHADOW_MODE": "0"}))

    def test_live_mode_is_refused_before_any_call(self):
        gh = self.setup_prs()
        code, out = self.run_once(gh, dict(self.env, SHADOW_MODE="0"))
        self.assertEqual((code, gh.calls, self.lines()), (2, [], []))
        self.assertIn("SHADOW_MODE=0 is refused", out)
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

    def test_a_draft_is_not_read_further(self):
        gh = FakeGh({"pulls": [{"number": 5, "sha": OLD, "draft": True, "user": "renovate[bot]"}]})
        self.assertEqual(self.run_once(gh)[0], 0)
        self.assertEqual(len(self.reads(gh)), 1)
        self.assertEqual([r["action"] for r in self.lines()], ["HOLD_GATE"])

    def renovate(self, statuses, ci="success", labels=()):
        data = github({4: (HEAD, "deploy/homepage/compose.yaml", [check(ci)], statuses)})
        data["pulls"][0].update(user="renovate[bot]", labels=list(labels))
        data["pulls/4"] = [{"mergeable": True, "mergeable_state": "clean"}]
        gh = FakeGh(data)
        self.assertEqual(self.run_once(gh)[0], 0)
        return gh, self.lines()[-1]

    def test_renovate_reads_files_ci_and_statuses_not_comments(self):
        """HOM-1185: a Renovate PR is read (files, Actions CI, statuses, the conflict once CI
        passed), never its comments, and merges after CI with no review."""
        gh, line = self.renovate([status("renovate/stability-days", "success")])
        paths = [a[5].split("repos/{owner}/{repo}/", 1)[1].split("?")[0] for a in self.reads(gh)]
        self.assertEqual(paths, ["pulls", "pulls/4/files", "actions/runs",
                                 "commits/%s/statuses" % HEAD, "pulls/4"])
        self.assertEqual((line["action"], line["stage"]), ("MERGE", "scalenie"))

    def test_renovate_waits_for_stability_days_and_jev(self):
        for statuses, labels in (([status("renovate/stability-days", "pending")], ()),
                                 ([status("renovate/stability-days", "success")], ("automerge",)),
                                 ([status("merge-guard", "pending")], ("automerge",))):
            _, line = self.renovate(statuses, labels=labels)
            self.assertEqual((line["action"], line["stage"]), ("WAIT", "ci"), statuses)

    def test_renovate_red_status_returns_and_newest_counts(self):
        _, line = self.renovate([status("renovate/stability-days", "failure", at=200)])
        self.assertEqual((line["action"], line["stage"]), ("RETURN_FOR_FIX", "ci"))
        _, line = self.renovate([status("renovate/stability-days", "success", at=300),
                                 status("renovate/stability-days", "pending", at=100)])
        self.assertEqual(line["action"], "MERGE")

    def test_renovate_held_by_jev_and_made_ready_goes_to_the_owner(self):
        """HOM-1185 review C1: renowacja drafts a PR Jev marks red; once the owner made it ready
        again it is the owner's merge (`success` „czeka na scalenie przez właściciela”), never
        merge-guard's, so the required status does not block the owner."""
        for jev in ("failure", "error"):
            _, line = self.renovate([status("jev/informacje-o-wydaniu", jev),
                                     status("renovate/stability-days", "success")],
                                    labels=("automerge",))
            self.assertEqual((line["action"], line["klasa"]), ("ASK_OWNER_MERGE", "C"), jev)
        _, line = self.renovate([status("jev/informacje-o-wydaniu", "failure"),
                                 status("renovate/stability-days", "pending")])
        self.assertEqual((line["action"], line["stage"]), ("WAIT", "ci"))  # the rest still waits
        _, line = self.renovate([status("jev/informacje-o-wydaniu", "failure")], ci="failure")
        self.assertEqual((line["action"], line["stage"]), ("RETURN_FOR_FIX", "ci"))

    def test_renovate_class_c_goes_to_the_owner(self):
        data = github({4: (HEAD, ".ai/platform/engine/merge-guard/kod/x", [check("success")], [])})
        data["pulls"][0]["user"] = "renovate[bot]"
        self.assertEqual(self.run_once(FakeGh(data))[0], 0)
        self.assertEqual(self.lines()[-1]["action"], "ASK_OWNER_MERGE")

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
            self.decision(Action.HOLD_LIMIT, (Stage.REVIEW_B,), pr=2, until=900.0)])
        self.assertEqual([r["prs"] for r in self.lines()], [[1], [2]])

    def limited_queue(self, now):
        """PR 1 stopped on the limit in the Claude review, PR 2 failed CI."""
        self.write("etap2/%s.json" % HEAD, {"sha": HEAD, "ok": True})
        return FakeGh(github({
            1: (HEAD, ".ai/platform/engine/okf/kod/a.py", [check("success")],
                [status("Orca review", "pending", now - 60, "Przerwane limitem; po resecie")]),
            2: (OLD, ".ai/okf/b.md", [check("failure")], [])}))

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
                                    Result(HEAD, Stage.REVIEW_B, State.UNKNOWN, 2)))
            return shadow.pr_row("t", facts, self.decision())

        for klasa, status_, unknown in (("A", "nie_dotyczy", {}), ("C", "nie_dotyczy", {}),
                                        ("B", "nieznane_1", {"recenzja_b": 1})):
            got = row(klasa)
            self.assertEqual((got["statuses"]["recenzja_b"], got["unknown"]), (status_, unknown),
                             klasa)

    def test_hom1078_codex_fail_shows_as_fail_in_every_round(self):
        # HOM-1078 (replaces HOM-883 D2 for class B): no advisory FAIL, Codex needed in round 2+
        base = (Result(HEAD, Stage.INTAKE, State.PASS, 1, klasa="B", needs_eval=False),
                Result(HEAD, Stage.REVIEW_B, State.FAIL, 2))
        row = shadow.pr_row("t", Facts(1, HEAD, base), self.decision())
        self.assertEqual(row["statuses"]["recenzja_b"], "FAIL")
        later = Facts(1, HEAD, base, done=frozenset({"mg:1:%s:return" % OLD}))
        row = shadow.pr_row("t", later, self.decision())
        self.assertEqual(row["statuses"]["recenzja_b"], "FAIL")

    def test_no_review_is_needed_for_documentation_only(self):
        # HOM-882 (owner D5): the panel and the checklist show both reviews as not needed
        facts = Facts(1, HEAD, (Result(HEAD, Stage.INTAKE, State.PASS, 1, klasa="A",
                                       needs_eval=False, docs_only=True),))
        got = shadow.pr_row("t", facts, self.decision())["statuses"]
        self.assertEqual((got["recenzja_claude"], got["recenzja_b"]),
                         ("nie_dotyczy", "nie_dotyczy"))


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
            status("Orca review", "success", 300), status("Orca review", "pending", 200, "Recenzja trwa"),
            status("Orca review", "failure", 100, "FAIL (przebieg x)"),
            status("Orca review B", "pending", 100, "Recenzja trwa (przebieg y)"),
            status("Sprawdzenia", "failure")])
        self.assertEqual(self.states(results), [State.FAIL, State.PASS])
        self.assertEqual(running, [Stage.REVIEW_B])

    def test_newest_status_of_each_review_stage_wins(self):
        """HOM-1618 A2, HOM-1620: per stage the newest status counts, whatever the input order."""
        results, running = sources.review_facts(HEAD, [
            status("Orca review B", "success", 300),
            status("Orca review B", "failure", 100, "FAIL (przebieg y)"),
            status("Orca review", "pending", 200, "Recenzja trwa")])
        self.assertEqual(self.states(results), [State.FAIL, State.PASS])
        self.assertEqual(running, [Stage.REVIEW_CLAUDE])

    def test_two_statuses_of_one_second_keep_githubs_order(self):
        results, running = sources.review_facts(HEAD, [  # newest first, as GitHub lists them
            status("Orca review", "success", 100),
            status("Orca review", "pending", 100, "Recenzja trwa")])
        self.assertEqual((self.states(results), running), ([State.PASS], []))

    def test_review_status_kinds(self):
        for state, text, want in (
                ("failure", "FAIL etap 2: run_checks", []), ("failure", "FAIL S2 (przebieg x)", []),
                ("error", "", [State.UNKNOWN]),
                ("pending", "Przerwane limitem; uruchom recenzję ponownie po resecie", [State.LIMIT])):
            results, running = sources.review_facts(HEAD, [status("Orca review B", state, 1, text)])
            self.assertEqual((self.states(results), running), (want, []), text)

    def test_history_counts_only_the_owners_failed_older_heads(self):
        def comment(sha, verdict, who="OWNER", second=""):
            return {"author_association": who, "updated_at": iso(5), "body":
                    "<!-- orca-pr-review%s run=r1 sha=%s verdict=%s -->" % (second, sha, verdict)}
        got = sources.history_facts(HEAD, [
            comment(OLD, "fail"), comment("c" * 40, "fail", second="-b"), comment("d" * 40, "pass"),
            comment("e" * 40, "fail", who="NONE"), comment(HEAD, "fail")])
        self.assertEqual([(r.sha, r.stage) for r in got],
                         [(OLD, Stage.REVIEW_CLAUDE), ("c" * 40, Stage.REVIEW_B)])

    def test_hom1078_a_codex_fail_is_never_reviewed(self):
        """HOM-1078 A1: no eval starts on a head with a Codex FAIL: the PR goes back for a fix
        (HOM-1206: the eval comes first, a review FAIL already on the head still wins)."""
        facts = Facts(1, HEAD, (Result(HEAD, Stage.INTAKE, State.PASS, 1, klasa="B",
                                       needs_eval=True),
                                Result(HEAD, Stage.CI, State.PASS, 1),
                                Result(HEAD, Stage.CHECKS, State.PASS, 1),
                                Result(HEAD, Stage.REVIEW_CLAUDE, State.PASS, 2),
                                Result(HEAD, Stage.REVIEW_B, State.FAIL, 3)))
        d = engine.decide(facts, 10)
        self.assertEqual((d.action, d.stages), (Action.RETURN_FOR_FIX, (Stage.REVIEW_B,)))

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
                            # HOM-864 A6: only the model-prompt head lacking origin/main failed
                            ({"sha": HEAD, "ok": False, "findings": [BEHIND_FINDING],
                              "run_checks": {"ok": True}, "model_prompt": {"zawiera_main": False}},
                             State.BEHIND),
                            ({"sha": HEAD, "ok": False, "findings": [BEHIND_FINDING, "run_checks: x"],
                              "run_checks": {"ok": False, "exit": 1},
                              "model_prompt": {"zawiera_main": False}}, State.FAIL),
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

    def test_hom1000_a3_a_fresh_free_reading_ends_the_old_pause(self):
        """HOM-1000 A3, data of 2026-12-04: PR #918's review stopped on LIMIT at 20:45:49Z with
        reset 01:45:49Z; the queue stayed held although the account was free (43 % at 22:10Z),
        because usage.json had no reading. With the timer's reading back, the next tick is free;
        a reading the timer kept from before the LIMIT result (its `ts`) must not end it."""
        utc = dt.timezone.utc
        stopped = dt.datetime(2026, 12, 4, 20, 45, 49, tzinfo=utc).timestamp()
        reset = dt.datetime(2026, 12, 5, 1, 45, 49, tzinfo=utc).timestamp()
        written = dt.datetime(2026, 12, 4, 22, 10, 0, tzinfo=utc).timestamp()
        now = written + 60
        pr918 = Facts(918, HEAD, (Result(HEAD, Stage.REVIEW_CLAUDE, State.LIMIT, stopped,
                                         reset_at=reset),))
        source = sources.Source(None, self.etap2, self.usage)

        def hold(data):
            self.write("usage.json", data)
            os.utime(self.usage, (written, written))
            return engine.limit_hold([pr918], source.signal(now), now)

        lines = {"limit_5h": "43% · odnowienie 03:10", "limit_tydzien": "44% · odnowienie czw 10.12 15:00"}
        self.assertEqual(hold({"limit_5h": "brak danych", "limit_tydzien": "brak danych", "ts": 0}).until,
                         reset)  # 2026-12-04: no reading, the pause holds to the old reset
        self.assertIsNone(hold(dict(lines, ts=int(written))))
        kept = hold(dict(lines, ts=int(stopped) - 300))  # read before the LIMIT, kept on a 429
        self.assertEqual(kept.until, reset)

    def test_class_and_eval_by_the_repo_rules(self):
        rules = sources.Rules()
        for name, klasa, needs_eval in (
                (".ai/okf/a.md", "A", False), ("deploy/homepage/x.yaml", "B", False),
                (".ai/platform/engine/merge-guard/kod/merge-guard.service", "C", False),
                (".ai/orca/workflows/pr-review.yaml", "B", True), ("CLAUDE.md", "C", True)):
            r = rules.intake(HEAD, [{"filename": name, "status": "modified"}], 1)
            self.assertEqual((r.state, r.klasa, r.needs_eval), (State.PASS, klasa, needs_eval), name)

    def test_docs_only_by_the_automerge_rule(self):
        # HOM-882 A3: the same automerge.docs_only as the merge; anything else is reviewed
        rules = sources.Rules()
        for files, docs_only in (([{"filename": ".ai/okf/a.md", "status": "modified"}], True),
                                 # HOM-1874: a class A README.md in .ai/, not one of another class
                                 ([{"filename": ".ai/platform/standards/handoff/README.md"}], True),
                                 ([{"filename": ".ai/platform/engine/pr-flow/kod/README.md"}], False),
                                 ([{"filename": ".ai/okf/x.md", "status": "added"}], True),
                                 ([{"filename": ".ai/okf/a.md"}, {"filename": "scripts/x.py"}], False),
                                 ([{"filename": "CLAUDE.md"}], False)):
            r = rules.intake(HEAD, files, 1)
            self.assertEqual((r.state, r.docs_only), (State.PASS, docs_only), files)

    def test_a_broken_docs_only_rule_means_a_review(self):
        rules = sources.Rules()
        rules.module()

        def boom(files):
            raise ValueError("x")

        with mock.patch.object(rules.module().am, "docs_only", boom, create=True):
            r = rules.intake(HEAD, [{"filename": ".ai/okf/a.md"}], 1)
        self.assertEqual((r.state, r.klasa, r.docs_only), (State.PASS, "A", False))

    def test_classification_error_is_unknown(self):
        self.assertEqual(sources.Rules().intake(HEAD, [], 1).state, State.UNKNOWN)
        broken = sources.Rules(root=self.dir)
        r = broken.intake(HEAD, [{"filename": ".ai/okf/a.md"}], 1)
        self.assertEqual(r.state, State.UNKNOWN)


def run(run_id, conclusion, at=100, attempt=1, started=None, pr=7, branch="hom-7-x"):
    """A finished CI run of PR `pr` on the head: id, attempt, start of its latest attempt
    (`started`, default `at`) and end (`at`) (HOM-829)."""
    return {"id": run_id, "run_attempt": attempt, "status": "completed", "conclusion": conclusion,
            "path": sources.CI_WORKFLOW, "updated_at": iso(at),
            "run_started_at": iso(at if started is None else started), "pull_requests": [pr],
            "head_branch": branch}


def job(checkout="success", **steps):
    """The jobs of one run: one job `checks` with the checkout step (a full run unless
    `checkout` says otherwise, None = no such step) and steps {name: conclusion}."""
    rows = [] if checkout is None else [{"name": sources.CHECKOUT_STEP, "conclusion": checkout}]
    return [{"name": "checks", "steps": rows + [{"name": n.replace("_", " "), "conclusion": c}
                                                for n, c in steps.items()]}]


class CiStepByStep(Sandbox):
    """HOM-829: the newest run of a head supersedes the red steps of older runs when it ran each of
    them again with `success`; anything it cannot tell keeps the FAIL."""

    # The steps of the real CI runs of PR #836 at 5567a98 (job 'Sprawdzenia PR'): a red form step (the body
    # said `Klasa: B`), then the green full run after the PR was reopened (runs 46801418630 and
    # 46802652590, read with GET actions/runs/<id>/jobs on 2026-12-02).
    REAL_RED = [('Set up job', 'success'), ('Opis PR (Closes HOM-xx, bez WIP)', 'success'), ('Pobierz repozytorium', 'success'), ('Zmienione pliki', 'success'), ('Zainstaluj gitleaks (z weryfikacją sumy kontrolnej)', 'success'), ('Skan sekretów (gitleaks) w commitach PR', 'success'), ('Forma PR i commitów (check_forma, HOM-645)', 'failure'), ('Mapa adresów IP (192.168.51.x)', 'success'), ('Skonfiguruj Python (venv)', 'success'), ('Konfiguracja Homepage (YAML i zmienne HOMEPAGE_VAR_*)', 'success'), ('Konfiguracja Homepage (docker compose config)', 'success'), ('Dokumentacja (mkdocs build --strict)', 'skipped'), ('Post Pobierz repozytorium', 'success'), ('Complete job', 'success')]
    REAL_GREEN = [('Set up job', 'success'), ('Opis PR (Closes HOM-xx, bez WIP)', 'success'), ('Pobierz repozytorium', 'success'), ('Zmienione pliki', 'success'), ('Zainstaluj gitleaks (z weryfikacją sumy kontrolnej)', 'success'), ('Skan sekretów (gitleaks) w commitach PR', 'success'), ('Forma PR i commitów (check_forma, HOM-645)', 'success'), ('Mapa adresów IP (192.168.51.x)', 'success'), ('Skonfiguruj Python (venv)', 'success'), ('Konfiguracja Homepage (YAML i zmienne HOMEPAGE_VAR_*)', 'success'), ('Konfiguracja Homepage (docker compose config)', 'success'), ('Dokumentacja (mkdocs build --strict)', 'skipped'), ('Post Pobierz repozytorium', 'success'), ('Complete job', 'success')]
    # The real shape of a pr-checks run cancelled while it ran (46665255704, read on 2026-12-02):
    # the step that ran is `cancelled` (with started_at), every later step is `skipped`, never
    # `cancelled`.
    REAL_CANCELLED_AT = "Skonfiguruj Python (venv)"

    def stopped_at(self, step):
        rows, seen = [], False
        for n, c in self.REAL_GREEN:
            if n == step:
                rows.append((n, "cancelled!"))
                seen = True
            elif seen and n not in ("Post Pobierz repozytorium", "Complete job"):
                rows.append((n, "skipped"))
            else:
                rows.append((n, c))
        return rows

    # pr-checks.yml on `edited`: checkout and every step after it are skipped
    EDITED_RUNS = ("Set up job", "Opis PR (Closes HOM-xx, bez WIP)", "Complete job")

    def real(self, steps):
        """Steps (name, conclusion); `cancelled!` = cancelled after it started (has `started_at`),
        plain `cancelled` = never started, as the jobs API shows a stopped run."""
        def row(n, c):
            if c == "cancelled!":
                return {"name": n, "conclusion": "cancelled", "started_at": "2026-12-02T10:00:00Z"}
            return {"name": n, "conclusion": c, "started_at": None if c in ("skipped", "cancelled")
                    else "2026-12-02T10:00:00Z"}
        return [{"name": 'Sprawdzenia PR', "steps": [row(n, c) for n, c in steps]}]

    def edited(self):
        return [(n, c if n in self.EDITED_RUNS else "skipped") for n, c in self.REAL_GREEN]

    def ci(self, runs, jobs, pr=7):
        """jobs: {run id: jobs of every attempt} or {(run id, attempt): jobs of that attempt}."""
        def steps(run_id, attempt):
            for key in ((run_id, attempt), run_id):
                if key in jobs:
                    return jobs[key]
            raise sources.ReadError("HTTP 502")
        results, running = sources.ci_facts(HEAD, runs, steps=steps, pr=pr, branch="hom-7-x",
                                            judge=sources.Rules().ci_judge())
        self.assertFalse(running)
        return results[0].state, results[0].detail

    def state(self, runs, jobs, pr=7):
        return self.ci(runs, jobs, pr)[0]

    def test_a1_replay_of_the_836_incident(self):
        runs = [run(46801418630, "failure", 100), run(46802652590, "success", 200)]
        jobs = {46801418630: self.real(self.REAL_RED), 46802652590: self.real(self.REAL_GREEN)}
        state, detail = self.ci(runs, jobs)
        self.assertEqual(state, State.PASS)
        self.assertIn("Forma PR i commitów", detail)

    def test_a1_newer_full_run_supersedes_a_red_step(self):
        runs = [run(1, "failure", 100), run(2, "success", 200)]
        jobs = {1: job(Forma_PR="failure", Testy="success"), 2: job(Forma_PR="success", Testy="success")}
        self.assertEqual(self.state(runs, jobs), State.PASS)
        # the run order comes from the run ids, not from the list order
        self.assertEqual(self.state(runs[::-1], jobs), State.PASS)

    def test_a2_an_edited_run_never_clears_a_red_step(self):
        runs = [run(46801418630, "failure", 100), run(46802652590, "success", 200)]
        jobs = {46801418630: self.real(self.REAL_RED), 46802652590: self.real(self.edited())}
        state, detail = self.ci(runs, jobs)
        self.assertEqual(state, State.FAIL)
        self.assertIn(sources.CHECKOUT_STEP, detail)
        code_red = [(n, "failure" if n.startswith("Skan sekret") else c) for n, c in self.REAL_RED]
        jobs[46801418630] = self.real(code_red)
        self.assertEqual(self.state(runs, jobs), State.FAIL)

    def test_b5_a_cancelled_edited_run_between_does_not_block(self):
        """Second review round 4: red full run, an `edited` run cancelled by concurrency (with its
        steps, or before it started), then a green full run: PASS."""
        green = self.real(self.REAL_GREEN)
        # the real shape: the running step (`Opis PR`) cancelled, every later step skipped
        for cancelled in (self.real([(n, "cancelled!" if n.startswith("Opis PR") else c)
                                     for n, c in self.edited()]),
                          [], [{"name": 'Sprawdzenia PR', "steps": []}]):
            runs = [run(1, "failure", 100), run(2, "cancelled", 150), run(3, "success", 200)]
            jobs = {1: self.real(self.REAL_RED), 2: cancelled, 3: green}
            self.assertEqual(self.state(runs, jobs), State.PASS, cancelled)

    def test_b3_a_run_that_stopped_counts_with_the_steps_it_ran(self):
        """Round 3: a full run that timed out before the code steps, then a green `edited` run:
        never PASS (the edited run is the newest and repeats nothing)."""
        stopped = self.real([(n, "cancelled" if n.startswith("Skan sekret") else c)
                             for n, c in self.REAL_GREEN])
        for how in ("timed_out", "cancelled", "startup_failure", "action_required", "stale"):
            runs = [run(1, "failure", 100), run(2, how, 150), run(3, "success", 200)]
            jobs = {1: self.real(self.REAL_RED), 2: stopped, 3: self.real(self.edited())}
            self.assertEqual(self.state(runs, jobs), State.FAIL, how)
        # a red step of a stopped run must be repeated green by the newest run too
        runs = [run(1, "failure", 100), run(2, "timed_out", 150), run(3, "success", 200)]
        partial = [(n, "skipped" if n.startswith("Skan sekret") else c) for n, c in self.REAL_GREEN]
        red_scan = self.real([(n, "failure" if n.startswith("Skan sekret") else c)
                              for n, c in self.REAL_GREEN])
        jobs = {1: self.real(self.REAL_RED), 2: red_scan, 3: self.real(partial)}
        self.assertEqual(self.state(runs, jobs), State.FAIL)
        # the newest run must repeat every step an older run ran: one it skipped keeps the FAIL,
        # also when the stopped run's own steps are only cancelled ...
        jobs[2] = stopped
        self.assertEqual(self.state(runs, jobs), State.FAIL)
        # ... and a full green rerun clears it (cancelled steps are no result)
        jobs[3] = self.real(self.REAL_GREEN)
        self.assertEqual(self.state(runs, jobs), State.PASS)

    def test_a_stale_description_step_is_never_reused(self):
        """Advisor review: an older full run red only on `Opis PR` (its form step green against the
        old body), then an `edited` run with `Opis PR` green: the form step never ran against the new
        body, so FAIL (the edited case is HOM-830)."""
        opis_red = [(n, "failure" if n.startswith("Opis PR") else c) for n, c in self.REAL_GREEN]
        runs = [run(1, "failure", 100), run(2, "success", 200)]
        jobs = {1: self.real(opis_red), 2: self.real(self.edited())}
        state, detail = self.ci(runs, jobs)
        self.assertEqual(state, State.FAIL)
        self.assertIn(sources.CHECKOUT_STEP, detail)
        jobs[2] = self.real(self.REAL_GREEN)               # a full rerun: PASS
        self.assertEqual(self.state(runs, jobs), State.PASS)

    def test_the_newest_run_must_be_a_first_attempt_started_last(self):
        """A re-run attempt reuses the event of its creation (an older PR body): the newest run must
        be in its first attempt and must have started after every attempt of the older runs."""
        jobs = {1: self.real(self.REAL_RED), 2: self.real(self.REAL_GREEN)}
        for attempt in (2, 3, None, "x", 0, True):
            runs = [run(1, "failure", 100), run(2, "success", 200)]
            runs[1]["run_attempt"] = attempt
            self.assertEqual(self.state(runs, jobs), State.FAIL, attempt)
        for attempt in (None, "x", 0):
            runs = [run(1, "failure", 100), run(2, "success", 200)]
            runs[0]["run_attempt"] = attempt
            self.assertEqual(self.state(runs, jobs), State.FAIL, attempt)
        # an older run re-run after the newest one started: its attempt is newer, FAIL
        late = [run(1, "failure", 300, attempt=2, started=250), run(2, "success", 200)]
        self.assertEqual(self.state(late, {(1, 1): jobs[1], (1, 2): jobs[1], 2: jobs[2]}), State.FAIL)
        # no or unreadable start time: FAIL
        for bad in (None, "", "x"):
            runs = [run(1, "failure", 100), run(2, "success", 200)]
            runs[0]["run_started_at"] = bad
            self.assertEqual(self.state(runs, jobs), State.FAIL, bad)
        self.assertEqual(self.state([run(1, "failure", 100), run(2, "success", 200)], jobs), State.PASS)

    def test_r2_b5_older_attempts_are_read_one_by_one(self):
        """#839 round 2 B5: an older run in attempt 2 (form red in both attempts), then a full green
        run started later: PASS, and every attempt's steps count (a step red only in attempt 1)."""
        runs = [run(1, "failure", 150, attempt=2, started=120), run(2, "success", 200)]
        jobs = {(1, 1): self.real(self.REAL_RED), (1, 2): self.real(self.REAL_RED),
                2: self.real(self.REAL_GREEN)}
        self.assertEqual(self.state(runs, jobs), State.PASS)
        # attempt 1 ran a step the full rerun skipped: it must be repeated, FAIL
        extra = self.REAL_RED + [("Testy jednostkowe", "failure")]
        jobs[(1, 1)] = self.real(extra)
        self.assertEqual(self.state(runs, jobs), State.FAIL)
        # an attempt that cannot be read: FAIL
        del jobs[(1, 1)]
        jobs[(1, 2)] = self.real(self.REAL_RED)
        self.assertEqual(self.state(runs, {(1, 2): jobs[(1, 2)], 2: jobs[2]}), State.FAIL)

    def test_r2_b3_a_run_of_another_pr_never_clears_this_one(self):
        """#839 round 2 B3: another PR on the same SHA: its green run must not clear this PR."""
        jobs = {1: self.real(self.REAL_RED), 2: self.real(self.REAL_GREEN)}
        self.assertEqual(self.state([run(1, "failure", 100), run(2, "success", 200, pr=8)], jobs), State.FAIL)
        self.assertEqual(self.state([run(1, "failure", 100), run(2, "success", 200)], jobs, pr=8), State.FAIL)
        for bad in ([], None, [8], [7, 8], [8, 7], 7):
            runs = [run(1, "failure", 100), run(2, "success", 200)]
            runs[1]["pull_requests"] = bad
            self.assertEqual(self.state(runs, jobs), State.FAIL, bad)
        for branch in ("other", None, ""):
            runs = [run(1, "failure", 100), run(2, "success", 200, branch=branch)]
            self.assertEqual(self.state(runs, jobs), State.FAIL, branch)
        self.assertEqual(self.state([run(1, "failure", 100), run(2, "success", 200)], jobs), State.PASS)

    def test_b5_an_older_run_finishing_later_does_not_block(self):
        """#839 round 1 B5: an older `edited` run (red form step) ends after the newer full green
        run (separate concurrency groups): order is by start, not by end, so PASS."""
        edited_red = [(n, "failure" if n.startswith("Forma PR") else c) for n, c in self.REAL_RED]
        runs = [run(1, "failure", 300, started=100), run(2, "success", 200, started=150)]
        self.assertEqual(self.state(runs, {1: self.real(edited_red), 2: self.real(self.REAL_GREEN)}),
                         State.PASS)
        self.assertEqual(self.state(runs, {1: self.real(self.REAL_RED), 2: self.real(self.edited())}),
                         State.FAIL)

    def round_restored(self, ci):
        """The CI result fed to the engine of a PR that was returned for that red run: no round
        is burned and the next step runs (A3)."""
        intake = Result(HEAD, Stage.INTAKE, State.PASS, 10, klasa="B", needs_eval=False)
        returned = frozenset({"mg:7:%s:return" % HEAD})
        d = engine.decide(Facts(7, HEAD, (intake,) + tuple(ci), done=returned), 500)
        self.assertEqual((d.action, d.stages, d.rounds), (Action.START, (Stage.CHECKS,), 0))

    def gated(self, runs, jobs):
        def steps(run_id, attempt):
            for key in ((run_id, attempt), run_id):
                if key in jobs:
                    return jobs[key]
            raise sources.ReadError("HTTP 502")
        return sources.ci_facts(HEAD, runs, steps=steps, pr=7, branch="hom-7-x",
                                judge=sources.Rules().ci_judge())[0]

    def test_rounds_are_restored_after_b5_cases(self):
        """#839 r1 B5 and r2 B5 asked for it: the PASS of both cases gives the round back."""
        edited_red = [(n, "failure" if n.startswith("Forma PR") else c) for n, c in self.REAL_RED]
        late_end = [run(1, "failure", 300, started=100), run(2, "success", 200, started=150)]
        self.round_restored(self.gated(late_end, {1: self.real(edited_red), 2: self.real(self.REAL_GREEN)}))
        attempts = [run(1, "failure", 150, attempt=2, started=120), run(2, "success", 200)]
        self.round_restored(self.gated(attempts, {(1, 1): self.real(self.REAL_RED),
                                                  (1, 2): self.real(self.REAL_RED),
                                                  2: self.real(self.REAL_GREEN)}))

    def test_r3_b5_first_attempts_are_ordered_by_creation(self):
        """#839 round 3 B5: an older red `edited` run (first attempt) that started in the same second
        as the newer full green run, or later (it was queued): the id decides, so PASS and the round
        comes back. Only a re-run attempt of an older run is checked by its start."""
        edited_red = [(n, "failure" if n.startswith("Opis PR") else c) for n, c in self.edited()]
        jobs = {1: self.real(edited_red), 2: self.real(self.REAL_GREEN)}
        for older_start in (150, 160, 400):            # equal start, later start
            runs = [run(1, "failure", 450, started=older_start), run(2, "success", 300, started=160)]
            self.assertEqual(self.state(runs, jobs), State.PASS, older_start)
            self.round_restored(self.gated(runs, jobs))
        # the same older run re-run (attempt 2) in the same second or later: FAIL
        for older_start in (160, 400):
            runs = [run(1, "failure", 450, attempt=2, started=older_start),
                    run(2, "success", 300, started=160)]
            self.assertEqual(self.state(runs, {(1, 1): jobs[1], (1, 2): jobs[1], 2: jobs[2]}),
                             State.FAIL, older_start)
        runs = [run(1, "failure", 450, attempt=2, started=150), run(2, "success", 300, started=160)]
        self.assertEqual(self.state(runs, {(1, 1): jobs[1], (1, 2): jobs[1], 2: jobs[2]}), State.PASS)

    def test_every_pass_needs_automerge_too(self):
        """merge-guard is never looser than the merge gate: its own rule and automerge.ci_reasons
        must both pass; a judge that refuses, raises or is missing keeps the FAIL."""
        runs = [run(1, "failure", 100), run(2, "success", 200)]
        jobs = {1: self.real(self.REAL_RED), 2: self.real(self.REAL_GREEN)}

        def steps(i, n):
            return jobs[i]
        for judge in (lambda runs, sha: ["CI x: step y is failure"], None,
                      lambda runs, sha: 1 / 0):
            results, _ = sources.ci_facts(HEAD, runs, steps=steps, pr=7, branch="hom-7-x", judge=judge)
            self.assertEqual(results[0].state, State.FAIL)
        seen = []
        results, _ = sources.ci_facts(HEAD, runs, steps=steps, pr=7, branch="hom-7-x",
                                      judge=lambda r, sha: seen.append((r, sha)) or [])
        self.assertEqual(results[0].state, State.PASS)
        [(gate_runs, sha)] = seen
        self.assertEqual((sha, [r["databaseId"] for r in gate_runs]), (HEAD, [1, 2]))
        self.assertEqual(gate_runs[0]["jobs"], jobs[1])          # the raw jobs, latest attempt

    def test_replay_of_a_real_cancelled_run(self):
        """The real shape of a cancelled run (46665255704) between a red and a green full run."""
        stopped = self.real(self.stopped_at(self.REAL_CANCELLED_AT))
        runs = [run(1, "failure", 100), run(2, "cancelled", 150), run(3, "success", 200)]
        self.assertEqual(self.state(runs, {1: self.real(self.REAL_RED), 2: stopped,
                                           3: self.real(self.REAL_GREEN)}), State.PASS)
        self.assertEqual(self.state(runs, {1: self.real(self.REAL_RED), 2: stopped,
                                           3: self.real(self.edited())}), State.FAIL)

    # ---------- HOM-2315: a cancelled run next to green ones ----------
    # The four runs of PR #1810 at a18697f (read on 2027-01-02): a green full run, a green `edited`
    # one, one cancelled by `concurrency` before a runner took it (no steps, runner_id 0), a green
    # `edited` one.
    NOT_STARTED = [{"name": "Sprawdzenia PR", "runner_id": 0, "steps": []}]

    def around(self, cancelled, newest=None):
        """(runs, jobs) of that head, with the jobs of its cancelled run and of its newest run."""
        runs = [run(1, "success", 100), run(2, "success", 150), run(3, "cancelled", 200),
                run(4, "success", 250)]
        return runs, {1: self.real(self.REAL_GREEN), 2: self.real(self.edited()), 3: cancelled,
                      4: newest or self.real(self.edited())}

    def test_hom2315_a1_a_run_cancelled_before_it_started_does_not_block(self):
        runs, jobs = self.around(self.NOT_STARTED)
        self.assertEqual(self.state(runs, jobs), State.PASS)
        self.assertEqual(self.state(runs[::-1], jobs), State.PASS)

    def test_hom2315_a2_steps_of_a_cancelled_run_must_be_repeated(self):
        stopped = self.real(self.stopped_at(self.REAL_CANCELLED_AT))
        self.assertEqual(self.state(*self.around(stopped)), State.UNKNOWN)
        self.assertEqual(self.state(*self.around(stopped, self.real(self.REAL_GREEN))), State.PASS)
        # also a step that ended red before the run was cancelled
        red = self.real([(n, "failure" if n.startswith("Skan sekret") else c)
                         for n, c in self.stopped_at(self.REAL_CANCELLED_AT)])
        self.assertEqual(self.state(*self.around(red)), State.UNKNOWN)
        # an `edited` run stopped in `Opis PR`, which the newest run repeated
        form = self.real([(n, "cancelled!" if n.startswith("Opis PR") else c)
                          for n, c in self.edited()])
        self.assertEqual(self.state(*self.around(form)), State.PASS)

    def test_hom2315_a2_a_cancelled_run_needs_a_newer_green_and_a_full_green_run(self):
        runs, jobs = self.around(self.NOT_STARTED)
        self.assertEqual(self.state(runs[:3], jobs), State.UNKNOWN)   # the cancelled one is newest
        self.assertEqual(self.state(runs[2:3], jobs), State.UNKNOWN)  # and alone
        self.assertEqual(self.state(runs[1:], jobs), State.UNKNOWN)   # only `edited` runs are green

    def test_hom2315_an_uncertain_read_stays_unknown(self):
        for unsure in ([], None, [{"name": "Sprawdzenia PR", "steps": []}],
                       [{"name": "Sprawdzenia PR", "runner_id": None, "steps": []}],
                       [{"name": "Sprawdzenia PR", "runner_id": 21, "steps": []}]):
            self.assertEqual(self.state(*self.around(unsure)), State.UNKNOWN, unsure)
        runs, jobs = self.around(self.NOT_STARTED)
        for missing in jobs:                                          # HTTP 502 on one run
            self.assertEqual(self.state(runs, {k: v for k, v in jobs.items() if k != missing}),
                             State.UNKNOWN, missing)
        for i, change in ((0, {"pull_requests": [8]}), (2, {"pull_requests": [7, 8]}),
                          (0, {"head_branch": "x"}), (2, {"run_attempt": 2}), (3, {"run_attempt": 2}),
                          (1, {"id": None}), (2, {"conclusion": "timed_out"})):
            changed = [dict(r, **change) if n == i else r for n, r in enumerate(runs)]
            self.assertEqual(self.state(changed, jobs), State.UNKNOWN, change)
        for judge in (None, lambda r, sha: ["CI x is cancelled"], lambda r, sha: 1 / 0):
            results, _ = sources.ci_facts(HEAD, runs, steps=lambda i, n: jobs[i], pr=7,
                                          branch="hom-7-x", judge=judge)
            self.assertEqual(results[0].state, State.UNKNOWN)
        running = runs + [dict(run(5, None, 300), status="in_progress")]
        self.assertEqual(sources.ci_facts(HEAD, running, steps=lambda i, n: jobs[i], pr=7,
                                          branch="hom-7-x", judge=lambda r, sha: []), ([], True))

    def test_two_steps_or_jobs_of_one_name_keep_the_fail(self):
        doubled = self.real(self.REAL_GREEN + [("Forma PR i commitów (check_forma, HOM-645)", "failure")])
        runs = [run(1, "failure", 100), run(2, "success", 200)]
        self.assertEqual(self.state(runs, {1: self.real(self.REAL_RED), 2: doubled}), State.FAIL)
        two_jobs = self.real(self.REAL_GREEN) + self.real(self.REAL_GREEN)
        self.assertEqual(self.state(runs, {1: self.real(self.REAL_RED), 2: two_jobs}), State.FAIL)

    def test_b3_a_cancelled_step_must_be_repeated(self):
        """#839 round 1 B3: a step cancelled after it started is not green: the newest run must
        repeat it with `success` like every other step that ran (automerge does not accept it)."""
        docs = "Dokumentacja (mkdocs build --strict)"
        older = [(n, "cancelled!" if n == docs else c) for n, c in self.REAL_RED]
        runs = [run(1, "failure", 100), run(2, "success", 200)]
        jobs = {1: self.real(older), 2: self.real(self.REAL_GREEN)}       # docs skipped in the rerun
        state, detail = self.ci(runs, jobs)
        self.assertEqual(state, State.FAIL)
        self.assertIn("Dokumentacja", detail)
        jobs[2] = self.real([(n, "success" if n == docs else c) for n, c in self.REAL_GREEN])
        self.assertEqual(self.state(runs, jobs), State.PASS)
        # cancelled without started_at (never seen in real runs: GitHub marks unstarted steps
        # `skipped`): merge-guard alone would let the rerun skip it, automerge.ci_reasons refuses,
        # and every PASS needs both, so FAIL
        jobs = {1: self.real([(n, "cancelled" if n == docs else c) for n, c in self.REAL_RED]),
                2: self.real(self.REAL_GREEN)}
        state, detail = self.ci(runs, jobs)
        self.assertEqual(state, State.FAIL)
        self.assertIn("automerge też odmawia", detail)
        rows = sources.step_rows([{"name": "j", "steps": [
            {"name": "a", "conclusion": "cancelled", "started_at": None},
            {"name": "b", "conclusion": "cancelled", "started_at": "2026-12-02T10:00:00Z"}]}])
        self.assertEqual(rows, {("j", "a"): "skipped", ("j", "b"): "cancelled"})

    def test_the_newest_run_must_be_green_and_known(self):
        jobs = {1: job(Forma_PR="failure"), 2: job(Forma_PR="success")}
        for how in ("failure", "cancelled", "timed_out", "skipped", "neutral"):
            self.assertEqual(self.state([run(1, "failure", 100), run(2, how, 200)], jobs), State.FAIL, how)
        for broken in ([], [{"name": "checks"}], [{"name": "checks", "steps": [{"name": "x"}]}],
                       [{"name": "checks", "steps": [{"conclusion": "success"}]}],
                       [{"steps": [{"name": "x", "conclusion": "success"}]}], ["checks"],
                       [{"name": "checks", "steps": [{"name": "Forma PR", "conclusion": None}]}]):
            self.assertEqual(self.state([run(1, "failure", 100), run(2, "success", 200)],
                                        {1: jobs[1], 2: broken}), State.FAIL, broken)

    def test_older_red_data_must_be_known(self):
        runs = [run(1, "failure", 100), run(2, "success", 200)]
        green = job(Forma_PR="success", Testy="success")
        for broken in ([], job(Forma_PR="success", Testy="success"), job(Testy="skipped"),
                       [{"name": "checks", "steps": [{"name": "Testy", "conclusion": ""}]}], "x"):
            self.assertEqual(self.state(runs, {1: broken, 2: green}), State.FAIL, broken)
        self.assertEqual(self.state(runs, {2: green}), State.FAIL)               # jobs not read

    def test_fails_closed(self):
        runs = [run(1, "failure", 100), run(2, "success", 200)]
        jobs = {1: job(Forma_PR="failure"), 2: job(Forma_PR="success")}
        self.assertEqual(self.state([dict(r, id=None) for r in runs], jobs), State.FAIL)  # no ids
        self.assertEqual(self.state(runs[:1], jobs), State.FAIL)                         # one run
        results, _ = sources.ci_facts(HEAD, runs)                                         # no reader
        self.assertEqual(results[0].state, State.FAIL)
        results, _ = sources.ci_facts(HEAD, runs, steps=lambda i, n: jobs[i])             # no PR
        self.assertEqual(results[0].state, State.FAIL)
        results, running = sources.ci_facts(HEAD, runs + [dict(run(3, None), status="in_progress")],
                                            steps=lambda i, n: jobs[i], pr=7)
        self.assertEqual((results[0].state, running), (State.FAIL, False))   # one still runs

    def test_the_source_reads_the_jobs_with_gets_only(self):
        data = github({7: (HEAD, ".ai/okf/a.md", [run(11, "failure", 100), run(12, "success", 200)], [])})
        data["actions/runs/11/attempts/1/jobs"] = job(Forma_PR="failure", Testy="success")
        data["actions/runs/12/attempts/1/jobs"] = job(Forma_PR="success", Testy="success")
        gh = FakeGh(data)
        source = sources.Source(sources.GitHub("/fake/gh", run=gh), self.etap2, self.usage)
        facts = source.facts({"number": 7, "sha": HEAD, "branch": "hom-7-x", "user": "someone"}, 1000)
        [ci] = [r for r in facts.results if r.stage == Stage.CI]
        self.assertEqual(ci.state, State.PASS)
        for argv in gh.calls:
            sources.check_read_only(argv)
        paths = " ".join(a[5] for a in gh.calls)
        self.assertIn("actions/runs/12/attempts/1/jobs?per_page=100", paths)
        self.assertNotIn("/commits?", paths)   # nothing but CI is read for this

    def test_r5_an_edited_run_never_supersedes_without_a_full_run(self):
        """Second review round 5: a full run cancelled before any step, then a red and a green
        `edited` run: the code steps never ran, so FAIL (the newest run has no checkout)."""
        opis_red = [(n, "failure" if n.startswith("Opis PR") else c) for n, c in self.edited()]
        for first in ([], [{"name": "Sprawdzenia PR", "steps": []}],
                      self.real([(n, "cancelled") for n, _ in self.REAL_GREEN])):
            runs = [run(1, "cancelled", 100), run(2, "failure", 150), run(3, "success", 200)]
            jobs = {1: first, 2: self.real(opis_red), 3: self.real(self.edited())}
            state, detail = self.ci(runs, jobs)
            self.assertEqual(state, State.FAIL, first)
            self.assertIn(sources.CHECKOUT_STEP, detail)

    def test_the_newest_run_must_have_run_the_checkout(self):
        runs = [run(1, "failure", 100), run(2, "success", 200)]
        for how in ("skipped", "cancelled", "failure", None):
            newest = job(checkout=how, Forma_PR="success")
            state, detail = self.ci(runs, {1: job(Forma_PR="failure"), 2: newest})
            self.assertEqual(state, State.FAIL, how)
            self.assertIn(sources.CHECKOUT_STEP, detail)
        two_jobs = job(Forma_PR="success") + [{"name": "other", "steps": [
            {"name": sources.CHECKOUT_STEP, "conclusion": "skipped"}]}]
        self.assertEqual(self.state(runs, {1: job(Forma_PR="failure"), 2: two_jobs}), State.FAIL)

    def test_the_checkout_step_matches_pr_checks_yml(self):
        """The rule rests on pr-checks.yml: one job without a job-level `if:`, and the checkout
        step, named CHECKOUT_STEP, skipped only on `edited`. A change there fails here first."""
        with open(os.path.join(sources.ROOT, sources.CI_WORKFLOW), encoding="utf-8") as f:
            text = f.read()
        jobs_part = text.split("\njobs:\n", 1)[1]
        job_names = [l for l in jobs_part.splitlines() if l.startswith("  ") and not l.startswith("   ")
                     and l.strip().endswith(":")]
        self.assertEqual(len(job_names), 1, job_names)
        self.assertNotIn("\n    if:", jobs_part)                      # no job-level condition
        names = [l.split("- name:", 1)[1].strip() for l in jobs_part.splitlines() if "- name:" in l]
        self.assertEqual(names.count(sources.CHECKOUT_STEP), 1)
        block = jobs_part.split("- name: %s\n" % sources.CHECKOUT_STEP, 1)[1].split("- name:", 1)[0]
        self.assertIn("github.event.action != 'edited'", block)
        self.assertIn("actions/checkout@", block)

    def test_edge_case_matrix(self):
        """Every edge case of the five review rounds of #838, the advisor's and the new ones, on the
        real shape of pr-checks.yml runs (job „Sprawdzenia PR”, 14 steps)."""
        def mark(rows, prefix, how):
            return [(n, how if n.startswith(prefix) else c) for n, c in rows]
        full_green = self.REAL_GREEN
        full_red_form = self.REAL_RED
        full_red_code = mark(self.REAL_GREEN, "Skan sekret", "failure")
        full_red_opis = mark(self.REAL_GREEN, "Opis PR", "failure")
        full_red_extra = self.REAL_RED + [("Testy jednostkowe", "failure")]
        edited_green = self.edited()
        edited_red = mark(self.edited(), "Opis PR", "failure")
        after_checkout = [n for n, _ in self.REAL_GREEN[3:-1]]
        # timed out while the first step after checkout ran: that one started, the rest never did
        stopped = self.stopped_at(self.REAL_CANCELLED_AT)   # the real shape (46665255704)
        never_started = []
        F, P = State.FAIL, State.PASS
        cases = [  # (name, [(conclusion, steps or None = jobs unreadable)], expected)
            ("836: red form, full green rerun", [("failure", full_red_form), ("success", full_green)], P),
            ("r2 B5: red form, green edited (HOM-830)", [("failure", full_red_form), ("success", edited_green)], F),
            ("A2: red code, green edited", [("failure", full_red_code), ("success", edited_green)], F),
            ("r4 B5: cancelled edited between", [("failure", full_red_form), ("cancelled", mark(edited_green, "Pobierz", "cancelled")), ("success", full_green)], P),
            ("cancelled before start between", [("failure", full_red_form), ("cancelled", never_started), ("success", full_green)], P),
            ("r3 B3: timed out full, green edited", [("failure", full_red_form), ("timed_out", stopped), ("success", edited_green)], F),
            ("r3: timed out full, full green rerun", [("failure", full_red_form), ("timed_out", stopped), ("success", full_green)], P),
            ("r5: never started, red and green edited", [("cancelled", never_started), ("failure", edited_red), ("success", edited_green)], F),
            ("advisor: stale description step", [("failure", full_red_opis), ("success", edited_green)], F),
            ("body edited after the green rerun (HOM-830)", [("failure", full_red_form), ("success", full_green), ("success", edited_green)], F),
            ("red edited, full green after", [("success", full_green), ("failure", edited_red), ("success", full_green)], P),
            ("red step missing in the rerun", [("failure", full_red_extra), ("success", full_green)], F),
            ("failed run without a red step", [("failure", full_green), ("success", full_green)], F),
            ("r1 B3: rerun without steps", [("failure", full_red_form), ("success", [])], F),
            ("r2 B3: step without a conclusion", [("failure", full_red_form), ("success", full_green[:-1] + [("Complete job", None)])], F),
            ("r1: red run jobs unreadable", [("failure", None), ("success", full_green)], F),
            ("newest run red", [("failure", full_red_form), ("failure", full_red_form)], F),
            ("newest run cancelled", [("failure", full_red_form), ("cancelled", stopped)], F),
            ("#839 B3: started cancelled step not repeated", [("failure", mark(full_red_form, "Dokumentacja", "cancelled!")), ("success", full_green)], F),
            ("#839 B5: older edited finishes after the full rerun", [("failure", mark(edited_green, "Opis PR", "failure")), ("success", full_green)], P),
            ("newest is a re-run attempt", [("failure", full_red_form), ("success", full_green)], "attempt"),
            ("#839 r2 B3: green run of another PR", [("failure", full_red_form), ("success", full_green)], "other-pr"),
        ]
        for name, seq, want in cases:
            runs = [run(i + 1, how, 100 + 10 * i) for i, (how, _) in enumerate(seq)]
            if want == "attempt":   # the full rerun is a second attempt of its run: FAIL
                runs[-1]["run_attempt"], want = 2, F
            if want == "other-pr":  # the full rerun belongs to another PR on the same SHA: FAIL
                runs[-1]["pull_requests"], want = [8], F
            jobs = {i + 1: self.real(steps) if steps else steps
                    for i, (_, steps) in enumerate(seq) if steps is not None}
            jobs = {k: (v if v is not None else []) for k, v in jobs.items()}
            if any(steps == [] for _, steps in seq):
                jobs.update({i + 1: [] for i, (_, steps) in enumerate(seq) if steps == []})
            self.assertEqual(self.state(runs, jobs), want, name)

    def test_a3_a_superseded_red_run_burns_no_round(self):
        intake = Result(HEAD, Stage.INTAKE, State.PASS, 10, klasa="C", needs_eval=False)
        returned = frozenset({"mg:7:%s:return" % HEAD})
        red = Facts(7, HEAD, (intake, Result(HEAD, Stage.CI, State.FAIL, 20)), done=returned)
        self.assertEqual((engine.decide(red, 30).action, engine.decide(red, 30).rounds),
                         (Action.WAIT_PUSH, 1))
        runs = [run(46801418630, "failure", 20), run(46802652590, "success", 40)]
        real = {46801418630: self.real(self.REAL_RED), 46802652590: self.real(self.REAL_GREEN)}
        ci, _ = sources.ci_facts(HEAD, runs, steps=lambda i, n: real[i], pr=7, branch="hom-7-x",
                                 judge=sources.Rules().ci_judge())
        d = engine.decide(Facts(7, HEAD, (intake,) + tuple(ci), done=returned), 50)
        self.assertEqual((d.action, d.stages, d.rounds), (Action.START, (Stage.CHECKS,), 0))

    # HOM-830: a red form step of a full run, then a green `edited` run: PASS only when the form step
    # judged again on the PR as it is now has no findings; everything else keeps the FAIL.

    def ci_form(self, seq, form=True, jobs=None):
        """seq: [(conclusion, steps)], oldest first; form: what check_forma says now."""
        runs = [run(i + 1, how, 100 + 10 * i) for i, (how, _) in enumerate(seq)]
        data = {i + 1: self.real(rows) for i, (_, rows) in enumerate(seq)} if jobs is None else jobs
        self.judged = []

        def rejudge(step):
            self.judged.append(step)
            if isinstance(form, Exception):
                raise form
            return form

        def steps(run_id, attempt):
            if run_id not in data:
                raise sources.ReadError("HTTP 502")
            return data[run_id]
        return sources.ci_facts(HEAD, runs, steps=steps, pr=7, branch="hom-7-x",
                                judge=sources.Rules().ci_judge(), rejudge=rejudge)[0]

    def test_a1_an_edited_run_clears_the_form_step_judged_now(self):
        seq = [("failure", self.REAL_RED), ("success", self.edited())]
        got = self.ci_form(seq)
        self.assertEqual(got[0].state, State.PASS, got[0].detail)
        self.assertEqual(set(self.judged), {"Forma PR i commitów (check_forma, HOM-645)"})
        self.round_restored(got)
        # a second edit, and an older red full run: the last full run counts
        self.assertEqual(self.ci_form([seq[0]] + seq + [seq[1]])[0].state, State.PASS)

    def test_a1_findings_or_no_answer_keep_the_fail(self):
        seq = [("failure", self.REAL_RED), ("success", self.edited())]
        for form in (False, None, 1, "ok", OSError("no python")):
            self.assertEqual(self.ci_form(seq, form)[0].state, State.FAIL, form)

    def test_a2_the_form_rules_are_read_at_every_judgement(self):
        script = os.path.join(self.dir, "check_forma.py")

        def rules_say(code):
            with open(script, "w", encoding="utf-8") as f:
                f.write("import sys\nsys.exit(%d if sys.argv[1:] == ['pr', '--pr', '7'] else 2)\n" % code)
        rules_say(1)
        with mock.patch.dict(os.environ, {"AUTOMERGE_CHECK_FORMA": script}):
            rules = sources.Rules()
            self.assertIs(rules.form_judge(7)("Forma PR"), False)
            rules_say(0)                      # the rules on disk changed, the process did not restart
            self.assertIs(rules.form_judge(7)("Forma PR"), True)
            rules_say(2)
            self.assertIs(rules.form_judge(7)("Forma PR"), False)

    def test_a3_a_red_code_step_never_goes_away_through_an_edit(self):
        edited = ("success", self.edited())
        for name in ("Skan sekret", "Mapa adres", "Opis PR"):
            both = [(n, "failure" if n.startswith(name) else c) for n, c in self.REAL_RED]
            only = [(n, "failure" if n.startswith(name) else c) for n, c in self.REAL_GREEN]
            for red in (both, only):
                self.assertEqual(self.ci_form([("failure", red), edited])[0].state, State.FAIL, name)
                self.assertEqual(self.judged, [], name)        # refused before the form is judged
        # a code step red in an older full run that the last full run skipped
        docs = "Dokumentacja (mkdocs build --strict)"
        older = [(n, "failure" if n == docs else c) for n, c in self.REAL_GREEN]
        self.assertEqual(self.ci_form([("failure", older), ("failure", self.REAL_RED), edited])[0].state,
                         State.FAIL)
        # cancelled in the last full run: not green
        stopped = [(n, "cancelled!" if n.startswith("Mapa adres") else c) for n, c in self.REAL_RED]
        self.assertEqual(self.ci_form([("failure", stopped), edited])[0].state, State.FAIL)

    def test_a3_a_stopped_run_after_the_full_one_keeps_the_fail(self):
        full, edited = ("failure", self.REAL_RED), ("success", self.edited())
        cut = [(n, "cancelled!" if n.startswith("Opis PR") else c) for n, c in self.edited()]
        for between in (("cancelled", cut), ("cancelled", self.stopped_at(self.REAL_CANCELLED_AT)),
                        ("timed_out", cut), ("startup_failure", []), ("failure", cut)):
            self.assertEqual(self.ci_form([full, between, edited])[0].state, State.FAIL, between[0])
        self.assertEqual(self.ci_form([full, ("cancelled", cut)])[0].state, State.FAIL)
        # no full run at all
        red = [(n, "failure" if n.startswith("Opis PR") else c) for n, c in self.edited()]
        self.assertEqual(self.ci_form([("failure", red), edited])[0].state, State.FAIL)

    def test_a1_the_source_judges_the_form_of_its_own_pr(self):
        data = github({7: (HEAD, ".ai/okf/a.md", [run(11, "failure", 100), run(12, "success", 200)], [])})
        data["actions/runs/11/attempts/1/jobs"] = self.real(self.REAL_RED)
        data["actions/runs/12/attempts/1/jobs"] = self.real(self.edited())
        source = sources.Source(sources.GitHub("/fake/gh", run=FakeGh(data)), self.etap2, self.usage)
        for answer, want in ((True, State.PASS), (False, State.FAIL)):
            with mock.patch.object(sources.Rules, "form_judge", return_value=lambda step: answer) as form:
                facts = source.facts({"number": 7, "sha": HEAD, "branch": "hom-7-x", "user": "x"}, 1000)
            form.assert_called_with(7)
            self.assertEqual([r.state for r in facts.results if r.stage == Stage.CI], [want])

    def test_a3_unread_jobs_keep_the_fail(self):
        seq = [("failure", self.REAL_RED), ("success", self.edited())]
        red, edited = self.real(self.REAL_RED), self.real(self.edited())
        for jobs in ({1: red}, {2: edited}, {1: "x", 2: edited}, {1: red, 2: []}):
            self.assertEqual(self.ci_form(seq, jobs=jobs)[0].state, State.FAIL)
        # the merge gate refuses: FAIL
        runs = [run(1, "failure", 100), run(2, "success", 200)]
        for judge in (lambda *a: ["CI x"], lambda *a: 1 / 0):
            got, _ = sources.ci_facts(HEAD, runs, steps=lambda i, n: {1: red, 2: edited}[i], pr=7,
                                      branch="hom-7-x", judge=judge, rejudge=lambda step: True)
            self.assertEqual(got[0].state, State.FAIL)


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
