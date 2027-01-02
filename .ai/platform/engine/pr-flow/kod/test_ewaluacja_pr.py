#!/usr/bin/env python3
"""HOM-788: pr-review runs the pre-merge eval (agent-eval-rfc) before a paid review run."""
import importlib.machinery
import importlib.util
import json
import os
import subprocess
import sys
import unittest
from unittest import mock
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[4]
sys.path.insert(0, str(HERE))
import ewaluacja_pr  # noqa: E402
import test_automerge as ta  # noqa: E402  the registry run fixture of the merge gate (HOM-761)
import test_pr_review as base  # noqa: E402

SHA = base.SHA
PROMPT = [{"filename": ".ai/orca/workflows/x.yaml"}]

GH = r"""#!/usr/bin/env python3
import json, os, sys
d = os.environ["FAKE_DIR"]
a = sys.argv[1:]
j = " ".join(a)
def out(name):
    f = d + "/" + name
    if not os.path.exists(f): sys.exit(1)
    print(open(f).read(), end=""); sys.exit(0)
if a[0] == "api" and "/files?" in j: out("files.json")
if a[:2] == ["pr", "view"] and a[-1] == "state,headRefOid" and os.path.exists(d + "/moved"): out("moved")
if a[0] == "api" and "/contents/.ai/verifiability-matrix.json" in j: out("matrix.json")
if a[0] == "api" and "/contents/.ai/orca/workflows/agent-eval-rfc.yaml" in j: out("workflow.yaml")
if a[0] == "api" and "/compare/main..." in j: out("behind")
if a[0] == "api" and "/compare/" in j: out("compare.json")
os.execv(sys.executable, [sys.executable, d + "/gh-base", *a])
"""

# Records every start; an eval start is slow before and after its run file shows up.
ENGINE = r"""import json, os, sys, time
a = sys.argv[1:]
wf = a[a.index("--workflow") + 1]
d = os.environ["FAKE_DIR"]
open(d + "/starts", "a").write(wf + "\n")
task = a[a.index("--task") + 1]
rid = os.urandom(6).hex()
run = {"id": rid, "workflow": wf, "status": "running", "task": task, "base": "main",
       "workflowSha": os.environ["WF_SHA"], "createdAt": "2026-12-01T00:00:00Z", "title": "t",
       "pr": 87, "steps": []}
time.sleep(0.4)
open(os.path.join(os.environ["ORCA_RUNS_DIR"], rid + ".json"), "w").write(json.dumps(run))
open(d + "/task-" + wf, "w").write(task)
print("run %s  workflow x  worktree /w" % rid)
sys.exit(3)
"""


class GateTest(unittest.TestCase):
    def setUp(self):
        base.PrReviewTest.setUp(self)
        (self.tmp / "repo/.ai/platform/engine/orca/kod/przebieg").write_text(ENGINE)
        # HOM-1450: a local start-eval needs the engine repo's workflow file equal to origin/main
        wf = self.tmp / "repo/.ai/orca/workflows/agent-eval-rfc.yaml"
        wf.parent.mkdir(parents=True)
        wf.write_text("name: agent-eval-rfc\n")
        for cmd in (["init", "-q"], ["add", "-A"], ["commit", "-q", "-m", "main"],
                    ["update-ref", "refs/remotes/origin/main", "HEAD"]):
            subprocess.run(["git", "-C", str(self.tmp / "repo"), "-c", "user.name=t",
                            "-c", "user.email=t@t"] + cmd, check=True, capture_output=True)
        (self.tmp / "gh").rename(self.tmp / "gh-base")
        (self.tmp / "gh").write_text(GH)
        (self.tmp / "gh").chmod(0o755)
        self.write("files.json", [PROMPT])
        (self.tmp / "matrix.json").write_text(ta.MATRIX_TEXT)
        (self.tmp / "workflow.yaml").write_text(ta.WF_TEXT)
        self.main_moved()
        self.env.update({"PR_REVIEW_EWALUACJA": str(ROOT), "WF_SHA": ta.WF_SHA,
                         "PR_REVIEW_EVAL_LOCK": str(self.tmp / "eval.lock"),
                         "AUTOMERGE_EVAL_OVERRIDE": str(self.tmp / "no-override")})

    def write(self, name, data):
        (self.tmp / name).write_text(json.dumps(data))

    def add(self, *runs):
        for r in runs:
            self.write("orca-runs/%s.json" % r["id"], r)

    def cmd(self, *args):
        return [str(base.PR_REVIEW), "87", "--issue-file", str(self.tmp / "issue.md"),
                "--no-wait", *args]

    def review(self, code, *args):
        r = subprocess.run(self.cmd(*args), capture_output=True, text=True, env=self.env)
        self.assertEqual(r.returncode, code, r.stdout + r.stderr)
        return r

    def main_moved(self, *names):
        """The files main changed since the PR branched, one commit each."""
        (self.tmp / "behind").write_text("%d\n" % len(names))
        self.write("compare.json", {"ahead_by": len(names), "files": [
            {"filename": n, "status": "modified"} for n in names]})

    def starts(self):
        p = self.tmp / "starts"
        return p.read_text().split() if p.exists() else []

    def test_a1_no_eval_starts_it_and_exits_11(self):
        """No eval of the head: one agent-eval-rfc starts, no review run, no commit status."""
        r = self.review(11)
        self.assertEqual(self.starts(), ["agent-eval-rfc"])
        self.assertEqual((self.tmp / "task-agent-eval-rfc").read_text(),
                         "PR: #87\nHead: %s\n" % SHA)
        self.assertNotIn("started run", r.stdout)
        self.assertFalse((self.tmp / "statuses").exists())

    def test_a1_two_concurrent_starts_make_one_eval(self):
        procs = [subprocess.Popen(self.cmd(), env=self.env, stdout=subprocess.PIPE,
                                  stderr=subprocess.PIPE) for _ in range(3)]
        for p in procs:
            p.communicate(timeout=120)
        self.assertEqual([p.returncode for p in procs], [11] * 3)
        self.assertEqual(self.starts(), ["agent-eval-rfc"])

    def test_a1_owner_approved_does_not_skip(self):
        self.review(11, "--owner-approved")
        self.assertEqual(self.starts(), ["agent-eval-rfc"])

    def test_a2_running_eval_exits_11_without_a_second_start(self):
        self.add(ta.eval_run(status="running", output=""))
        self.assertIn("aaaaaaaa", self.review(11).stderr)
        self.assertEqual(self.starts(), [])

    def test_a2_running_eval_the_merge_gate_ignores_still_counts(self):
        """A run of another workflow version is no result, but it is no reason for a second one."""
        self.add(ta.eval_run(status="running", output="", workflowSha="other"))
        self.review(11)
        self.assertEqual(self.starts(), [])

    def test_a2_three_runs_without_a_grade_stop(self):
        self.add(*[ta.eval_run(rid="%012x" % (i + 1), status="failed", output="no grade")
                   for i in range(3)])
        self.assertIn("3", self.review(8).stderr)
        self.assertEqual(self.starts(), [])

    def test_a2_one_run_without_a_grade_is_started_again(self):
        self.add(ta.eval_run(status="failed", output="no grade"))
        self.review(11)
        self.assertEqual(self.starts(), ["agent-eval-rfc"])

    def test_a2_two_runs_without_a_grade_start_the_last_one(self):
        self.add(*[ta.eval_run(rid="%012x" % (i + 1), status="failed", output="no grade")
                   for i in range(2)])
        self.review(11)
        self.assertEqual(self.starts(), ["agent-eval-rfc"])

    def test_a2_four_runs_without_a_grade_stop(self):
        self.add(*[ta.eval_run(rid="%012x" % (i + 1), status="failed", output="no grade")
                   for i in range(4)])
        self.assertIn("4", self.review(8).stderr)
        self.assertEqual(self.starts(), [])

    def test_a3_fail_exits_8_without_a_retry(self):
        self.add(ta.eval_run(fail=["literowka"]))
        r = self.review(8)
        self.assertIn("ewaluacja", r.stderr)
        self.assertIn("literowka", r.stderr)
        self.assertEqual(self.starts(), [])

    def test_hom1449_a2_no_override_file_here_says_where_it_is_read(self):
        """HOM-1406 p. 2: in CT 104 the owner's override file does not exist; the refusal says so."""
        self.add(ta.eval_run(fail=["literowka"]))
        self.assertIn("only in CT 103", self.review(8).stderr)
        (self.tmp / "no-override").write_text("")
        self.assertNotIn("only in CT 103", self.review(8).stderr)

    def test_a3_two_fails_exit_8(self):
        self.add(ta.eval_run(fail=["literowka"]), ta.eval_run(rid="b" * 12, fail=["literowka"]))
        self.assertIn("twice", self.review(8).stderr)
        self.assertEqual(self.starts(), [])

    def test_a3_behind_main_exits_8(self):
        self.main_moved("docs/x.md", "CLAUDE.md")
        self.assertIn("behind", self.review(8).stderr)
        self.assertEqual(self.starts(), [])

    def test_hom791_a1_harmless_main_keeps_a_passed_or_running_eval(self):
        """No eval starts on a head without main: its checkout (eval-glowa) would refuse it."""
        self.main_moved("docs/x.md")
        self.assertIn("behind", self.review(8).stderr)
        self.add(ta.eval_run(status="running", output=""))
        self.review(11)
        self.assertEqual(self.starts(), [])
        self.add(ta.eval_run())
        self.review(0)
        self.assertEqual(self.starts(), ["pr-review"])

    def test_a3_head_moved_during_the_check_exits_3(self):
        """The file list is of the current head: when that is not the checked one, the list (here
        without prompts) says nothing about it (review cba0863d B3)."""
        self.write("moved", {"state": "OPEN", "headRefOid": "b" * 40})
        for files in ([{"filename": "docs/x.md"}], PROMPT):
            self.write("files.json", [files])
            self.assertIn("moved", self.review(3).stderr)
        self.assertEqual(self.starts(), [])

    def test_a3_head_moved_while_the_eval_is_read(self):
        """A push after the file list was read, before the answer (review b00e28ee B3)."""
        e = ewaluacja_pr
        for state in (e.PRZESZLA, e.BRAK):
            head = ["a" * 40]

            def ocen(*_):
                head[0] = "b" * 40
                return e.Wynik(state, "x")
            with mock.patch.object(e, "reguly"), mock.patch.object(e, "_gh", return_value=[PROMPT]), \
                    mock.patch.object(e, "_runs", return_value=[]), \
                    mock.patch.object(e, "_ocen", side_effect=ocen), \
                    mock.patch.object(e, "glowica", side_effect=lambda *a: ("OPEN", head[0])):
                w = e.stan(87, "a" * 40, "gh")
            self.assertEqual(w.stan, e.NIECZYTELNE)
            self.assertIn("moved", w.opis)

    def test_a3_unreadable_exits_3(self):
        for name, text in (("matrix.json", "{}"), ("files.json", None), ("behind", "x"),
                           ("workflow.yaml", None)):
            with self.subTest(name):
                p = self.tmp / name
                old = p.read_text()
                p.write_text(text) if text is not None else p.unlink()
                self.review(3)
                self.assertEqual(self.starts(), [])
                p.write_text(old)

    def test_a3_unreadable_tree_exits_3(self):
        self.env["PR_REVIEW_EWALUACJA"] = str(self.tmp)
        self.review(3)
        self.assertEqual(self.starts(), [])

    def task(self):
        return (self.tmp / "task-pr-review").read_text().split("\n\n", 1)[0]

    def test_a4_passed_eval_starts_the_review_with_an_m9_row(self):
        self.add(ta.eval_run())
        self.review(0)
        self.assertEqual(self.starts(), ["pr-review"])
        self.assertRegex(self.task(), r"(?m)^V: model-prompt \| M9: pass run aaaaaaaaaaaa head %s" % SHA)

    def main_fails(self, *cases):
        """A trusted run of main itself (no `Head:`) that fails `cases`."""
        out = "EVAL-RESULT: " + json.dumps({"suite": "rfc", "head": "-", "cases": 6,
                                            "fail": list(cases)}) + "\n"
        return ta.eval_run(rid="c" * 12, output=out, task="rfc\n", status="failed")

    def test_a4_case_failing_on_main_too_passes_and_is_named(self):
        self.write("files.json", [PROMPT + [{"filename": "x/README.md"}]])
        self.add(ta.eval_run(fail=["literowka"]), self.main_fails("literowka"))
        self.review(0)
        self.assertIn("literowka", self.task())

    def test_hom1206_b3_m9_row_names_the_main_run_of_each_excepted_case(self):
        """Review B of #1090 (B3): each case failing on main too comes with the id of the trusted main
        run that failed it, so no excepted case rests on the word of the line alone."""
        self.write("files.json", [PROMPT + [{"filename": "x/README.md"}]])
        self.add(ta.eval_run(fail=["literowka"]), self.main_fails("literowka"))
        self.review(0)
        self.assertIn("literowka (main run %s)" % ("c" * 12), self.task())

    def test_a4_class_c_pr_gets_no_exception_for_main(self):
        self.write("files.json", [[{"filename": "CLAUDE.md"}]])
        self.add(ta.eval_run(fail=["literowka"]), self.main_fails("literowka"))
        self.assertIn("literowka", self.review(8).stderr)
        self.assertEqual(self.starts(), [])

    def test_a4_second_review_is_not_gated(self):
        self.review(0, "--drugi")
        self.assertEqual(self.starts(), ["pr-review-b"])

    def test_a6_pr_without_model_prompt_paths_is_unchanged(self):
        self.write("files.json", [[{"filename": "docs/x.md"}]])
        (self.tmp / "behind").unlink()
        self.review(0)
        self.assertEqual(self.starts(), ["pr-review"])
        self.assertNotIn("M9", self.task())

    def test_renamed_away_path_counts(self):
        self.write("files.json", [[{"filename": "docs/x.md", "previous_filename": "CLAUDE.md"}]])
        self.review(11)

    def test_archived_tree_holds_what_the_gate_loads(self):
        """Without the override the rules come from origin/main, never from the PR."""
        loader = importlib.machinery.SourceFileLoader("ewaluacja_pr_t", str(HERE / "ewaluacja_pr.py"))
        mod = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
        loader.exec_module(mod)
        have = subprocess.run(["git", "-C", str(ROOT), "rev-parse", "-q", "--verify", "origin/main"],
                              capture_output=True)
        if have.returncode:
            self.skipTest("no origin/main")
        old = os.environ.pop("PR_REVIEW_EWALUACJA", None)
        try:
            am = mod.reguly("gh")
        finally:
            if old is not None:
                os.environ["PR_REVIEW_EWALUACJA"] = old
        self.assertTrue(callable(am.eval_gate))
        self.assertNotIn(str(ROOT), am.__file__)

    def test_a3_failed_fetch_is_unreadable(self):
        """Review 111d6e33 B3: without a fresh origin/main the rules may be stale: not readable."""
        e = ewaluacja_pr
        real = e._call

        def call(cmd, **kw):
            if cmd[:2] == ["git", "fetch"]:
                return subprocess.CompletedProcess(cmd, 128, "", "fatal: unable to access")
            return real(cmd, **kw)
        with mock.patch.dict(os.environ), mock.patch.object(e, "_call", call), \
                mock.patch.object(e, "_gh", side_effect=e.Blad("no GitHub in this test")), \
                mock.patch.object(e, "_tarball", side_effect=e.Blad("no tarball in this test")):
            os.environ.pop("PR_REVIEW_EWALUACJA", None)
            with self.assertRaisesRegex(e.Blad, "fetch"):
                e.reguly("gh")
            w = e.stan(87, SHA, "gh")
        self.assertEqual(w.stan, e.NIECZYTELNE)
        self.assertIn("fetch", w.opis)

    def test_b3_failed_fetch_takes_the_rules_of_main_from_github(self):
        """Review c22ce3f9 B3: without git the rules of main come from GitHub's tarball of main,
        never from this checkout."""
        have = subprocess.run(["git", "-C", str(ROOT), "rev-parse", "-q", "--verify", "origin/main"],
                              capture_output=True)
        if have.returncode:
            self.skipTest("no origin/main")
        tgz = self.tmp / "main.tgz"
        dirs = subprocess.run(["git", "-C", str(ROOT), "ls-tree", "-d", "--name-only", "origin/main",
                               *ewaluacja_pr.DIRS], capture_output=True, text=True, check=True)
        subprocess.run(["git", "-C", str(ROOT), "archive", "--format=tar.gz", "--prefix=o-r-1a2b/",
                        "-o", str(tgz), "origin/main", *dirs.stdout.split()], check=True)
        gh = self.tmp / "gh-tar"
        gh.write_text("#!/bin/sh\n[ \"$1 $2\" = \"api repos/{owner}/{repo}/tarball/main\" ] || exit 1\n"
                      "cat %s\n" % tgz)
        gh.chmod(0o755)
        e = ewaluacja_pr
        real = e._call

        def call(cmd, **kw):
            if cmd[:2] == ["git", "fetch"]:
                return subprocess.CompletedProcess(cmd, 128, "", "fatal: unable to access")
            return real(cmd, **kw)
        with mock.patch.dict(os.environ), mock.patch.object(e, "_call", call):
            os.environ.pop("PR_REVIEW_EWALUACJA", None)
            am = e.reguly(str(gh))
        self.assertTrue(callable(am.eval_gate))
        self.assertNotIn(str(ROOT), am.__file__)

    def test_b3_unloadable_rules_refuse_every_pr(self):
        """Review c22ce3f9 B3: only the rules of main may say a PR needs no eval; when they cannot
        be loaded (git and GitHub both failed), every PR stops with exit 3."""
        self.env["PR_REVIEW_EWALUACJA"] = str(self.tmp)
        self.write("files.json", [[{"filename": "docs/x.md"}]])
        self.review(3)
        self.assertEqual(self.starts(), [])

    def test_a6_unloadable_rules_and_unreadable_files(self):
        self.env["PR_REVIEW_EWALUACJA"] = str(self.tmp)
        (self.tmp / "files.json").unlink()
        self.assertIn("no .ai/platform/engine/pr-flow/kod/automerge", self.review(3).stderr)
        self.write("files.json", [[{"filename": "docs/x.md"}]])
        (self.tmp / "matrix.json").write_text("{}")
        self.review(3)
        self.assertEqual(self.starts(), [])

    def test_a6_head_moved_with_unloadable_rules(self):
        self.env["PR_REVIEW_EWALUACJA"] = str(self.tmp)
        self.write("files.json", [[{"filename": "docs/x.md"}]])
        self.write("moved", {"state": "OPEN", "headRefOid": "b" * 40})
        self.review(3)
        self.assertEqual(self.starts(), [])

    def test_a5_expected_head(self):
        """A5 (review 23164258 B5): the caller's SHA is the one that is asked about: another head
        ends with exit 12 before any eval or review starts."""
        self.env["PR_REVIEW_GLOWICA"] = "b" * 40
        self.assertIn("head", self.review(12).stderr)
        self.assertEqual(self.starts(), [])
        self.env["PR_REVIEW_GLOWICA"] = SHA
        self.review(11)
        self.assertEqual(self.starts(), ["agent-eval-rfc"])


if __name__ == "__main__":
    unittest.main()
