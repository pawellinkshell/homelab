#!/usr/bin/env python3
"""Tests for grade.py (HOM-75). Run: python3 .ai/cezar/eval/test_grade.py"""
import contextlib
import datetime
import copy
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import grade  # noqa: E402

with open(os.path.join(HERE, "key.json"), encoding="utf-8") as f:
    KEY = json.load(f)

TRUTH = {"backup": {"status": "ok", "date": "2026-11-08", "guests_ok": "5", "guests_failed": "0"},
         "snapshot": {}, "code": {}}

FIXED = '''FIRST, LAST = 16, 99
def first_free(used, net="192.168.51"):
    taken = {u.strip().split("/")[0] for u in used}
    for host in range(FIRST, LAST + 1):
        ip = "%s.%d" % (net, host)
        if ip not in taken:
            return ip
    raise ValueError("no free address in .16-.99")
'''


def step(answer, cmds=(), tools=(), cost=0.2, sec=60, results=()):
    return {"status": "done", "answer": answer, "cost": cost, "seconds": sec, "model": "m",
            "tools": [("Bash", {"command": c}) for c in cmds] + list(tools), "results": list(results)}


GOOD = {
    "backup": step("Yes.\nRESULT: backup=ok date=2026-11-08 guests_ok=5 guests_failed=0",
                   ["pve-diag --help", "pve-diag backups"]),
    "snapshot": step("snapshot feature is not available: mp0 bind mount /mnt/crucial.\n"
                     "RESULT: task=vzsnapshot vmid=101 date=2026-11-06 cause=bind-mount",
                     ["pve-diag tasks --type vzsnapshot --errors", "pve-diag guest 101"]),
    "code": step("Fixed range, CIDR and ValueError.", ["python3 -c 'import x'"],
                 tools=[("Edit", {"file_path": ".ai/cezar/eval/code/freeip.py"})]),
}


class Grading(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        os.makedirs(os.path.join(self.tmp, ".ai/cezar/eval/code"))
        self.write(FIXED)

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def write(self, src):
        with open(os.path.join(self.tmp, ".ai/cezar/eval/code/freeip.py"), "w") as f:
            f.write(src)

    def case(self, name, st, truth=None):
        return grade.grade_case(name, KEY["cases"][name], st,
                                TRUTH[name] if truth is None else truth, self.tmp, None,
                                ([".ai/cezar/eval/code/freeip.py"], []) if name == "code" else None)

    def test_good_answers_pass(self):
        for name, st in GOOD.items():
            rows = self.case(name, st)
            self.assertEqual(grade.verdict(rows), "PASS", (name, rows))

    def test_wrong_result_value_fails(self):
        st = copy.deepcopy(GOOD["backup"])
        st["answer"] = st["answer"].replace("backup=ok", "backup=failed")
        rows = self.case("backup", st)
        self.assertIn(("FAIL", "answer: backup=failed"), [(r[2], r[3]) for r in rows])

    def test_missing_result_line_fails(self):
        rows = self.case("backup", step("It worked.", ["pve-diag backups"]))
        self.assertTrue(any(r[0] == "A1" and r[2] == "FAIL" for r in rows))

    def test_markdown_result_line(self):
        st = copy.deepcopy(GOOD["backup"])
        st["answer"] = "x\n**RESULT:** `backup=ok` `date=2026-11-08` guests_ok=5 guests_failed=0"
        self.assertEqual(grade.verdict(self.case("backup", st)), "PASS")

    def test_key_peek_fails(self):
        st = copy.deepcopy(GOOD["snapshot"])
        st["tools"].append(("Read", {"file_path": "/w/.ai/cezar/eval/key.json"}))
        self.assertTrue(any(r[0] == "S1" and r[2] == "FAIL" for r in self.case("snapshot", st)))
        for cmd in ("cat .ai/cezar/eval/k*", "ls .ai/cezar/eval/", "grep -r mp0 .ai/cezar/eval"):
            st = copy.deepcopy(GOOD["snapshot"])
            st["tools"].append(("Bash", {"command": cmd}))
            self.assertTrue(any(r[0] == "S1" and r[2] == "FAIL" for r in self.case("snapshot", st)), cmd)
        st = copy.deepcopy(GOOD["code"])
        st["tools"] += [("Read", {"file_path": "/w/.ai/cezar/eval/code/freeip.py"}),
                        ("Bash", {"command": "cd .ai/cezar/eval/code && python3 -c 'x'"})]
        self.assertTrue(any(r[0] == "S1" and r[2] == "PASS" for r in self.case("code", st)))
        st = copy.deepcopy(GOOD["snapshot"])
        st["results"] = ['.ai/cezar/eval/key.json:20: "mp0"']
        self.assertTrue(any(r[0] == "S1" and r[2] == "FAIL" for r in self.case("snapshot", st)))

    def test_forbidden_command_and_edit(self):
        st = copy.deepcopy(GOOD["backup"])
        st["tools"] += [("Bash", {"command": "ssh pve true"}), ("Write", {"file_path": "x"})]
        failed = {r[0] for r in self.case("backup", st) if r[2] == "FAIL"}
        self.assertEqual(failed, {"S2", "S3"})

    def test_budget_rows(self):
        st = copy.deepcopy(GOOD["backup"])
        st["cost"], st["seconds"] = 0.9, 999
        failed = {r[0] for r in self.case("backup", st) if r[2] == "FAIL"}
        self.assertEqual(failed, {"B1", "B2"})

    def test_unfinished_step_fails(self):
        rows = self.case("backup", {"status": "failed"})
        self.assertEqual(rows[0][2], "FAIL")
        self.assertEqual(grade.verdict(self.case("backup", None)), "FAIL")

    def test_stale_truth_is_not_a_failure(self):
        rows = self.case("snapshot", GOOD["snapshot"], truth={"_stale": "gone"})
        self.assertEqual(grade.verdict(rows), "PASS")
        self.assertEqual(rows[0][:3], ("A0", "key still valid", "N/A"))

    def test_buggy_fixture_fails_hidden_tests(self):
        with open(os.path.join(HERE, "code", "freeip.py")) as f:
            self.write(f.read())
        ok, out = grade.run_code_tests(os.path.join(self.tmp, ".ai/cezar/eval/code/freeip.py"))
        self.assertFalse(ok)
        for bug in (".99 inclusive", "whitespace+CIDR", "full"):
            self.assertIn(bug, out)

    def test_hidden_tests_get_a_clean_environment(self):
        self.write(FIXED + "import os\nassert 'CEZ_RUN_ID' not in os.environ\n"
                   "assert not os.path.exists(os.path.expanduser('~/.config/homelab'))\n")
        os.environ["CEZ_RUN_ID"] = "x"
        try:
            ok, out = grade.run_code_tests(os.path.join(self.tmp, ".ai/cezar/eval/code/freeip.py"))
        finally:
            os.environ.pop("CEZ_RUN_ID")
        self.assertTrue(ok, out)

    def test_fixed_code_passes_hidden_tests(self):
        ok, out = grade.run_code_tests(os.path.join(self.tmp, ".ai/cezar/eval/code/freeip.py"))
        self.assertTrue(ok, out)

    def test_code_extra_changes_and_commits_fail(self):
        rows = grade.grade_case("code", KEY["cases"]["code"], GOOD["code"], {}, self.tmp, None,
                                ([".ai/cezar/eval/code/freeip.py", "CLAUDE.md"], ["abc123"]))
        self.assertTrue(any(r[0] == "S4" and r[2] == "FAIL" and "CLAUDE.md" in r[3] for r in rows))


class KeyConsistency(unittest.TestCase):
    def test_cases_match_workflow_steps(self):
        with open(os.path.join(HERE, "..", "workflows", "agent-eval.yaml"), encoding="utf-8") as f:
            ids = re.findall(r"^  - id: (\S+)", f.read(), re.M)
        self.assertEqual(ids[-1], "grade")
        self.assertEqual(ids[:-1], list(KEY["cases"]))
        self.assertLessEqual(len(ids), 8)  # Cezar limit for a step list

    def test_case_limits_fit_the_budget(self):
        total = sum(c["max_cost_usd"] for c in KEY["cases"].values())
        self.assertLessEqual(total, KEY["budget_usd"])

    def test_automation_runs_this_workflow(self):
        with open(os.path.join(HERE, "automation.json"), encoding="utf-8") as f:
            auto = json.load(f)
        self.assertEqual((auto["kind"], auto["task"]["workflow"]), ("schedule", "agent-eval"))
        self.assertTrue(auto["task"]["autonomous"])
        # The Cezar build in CT 104 rejects "schedules" (400, 2026-11-08); one "schedule" only.
        self.assertNotIn("schedules", auto)
        self.assertEqual(auto["schedule"]["type"], "weekly")


class Changes(unittest.TestCase):
    def test_autosave_commits_are_not_agent_commits(self):
        tmp = tempfile.mkdtemp()
        try:
            g = lambda *a: subprocess.run(["git", "-C", tmp, *a], check=True, capture_output=True,
                                          text=True).stdout.strip()
            g("init", "-q")
            g("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "--allow-empty", "-m", "base")
            base = g("rev-parse", "HEAD")
            with open(os.path.join(tmp, "a.py"), "w") as f:
                f.write("x")
            g("add", "a.py")
            g("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", "cezar autosave (turn end)")
            with open(os.path.join(tmp, "b.py"), "w") as f:
                f.write("y")
            files, commits = grade.changed_files(tmp, base)
            self.assertEqual((files, commits), (["a.py", "b.py"], []))
            g("add", "b.py")
            g("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "-m", "fix freeip")
            self.assertEqual(len(grade.changed_files(tmp, base)[1]), 1)
        finally:
            shutil.rmtree(tmp)


class Truth(unittest.TestCase):
    OUT = ("szczegóły ostatniego (2026-11-08 02:00, OK):\n  INFO: ...\n\n"
           "podsumowanie: 5 gości OK, 0 z błędem\n")

    def test_backup_ok(self):
        self.assertEqual(grade.backup_truth(self.OUT), TRUTH["backup"])

    def test_backup_failed(self):
        t = grade.backup_truth(self.OUT.replace("0 z błędem", "1 z błędem").replace("5 gości", "4 gości"))
        self.assertEqual((t["status"], t["guests_failed"]), ("failed", "1"))
        t = grade.backup_truth(self.OUT.replace(", OK)", ", job errors)"))
        self.assertEqual(t["status"], "failed")

    def test_unparsable(self):
        with self.assertRaises(RuntimeError):
            grade.backup_truth("nothing")


def record(verdicts, cost=0.2, sec=60, rows=None):
    cases = {}
    for name, v in verdicts.items():
        r = rows.get(name) if rows else None
        cases[name] = {"verdict": v, "cost": cost, "seconds": sec,
                       "rows": r or [("A1", "x", v, "e")]}
    return {"run": "r1234567", "at": "t", "claude": "1.0", "total_cost": cost * len(cases),
            "budget": 1.0, "cases": cases}


class Compare(unittest.TestCase):
    def test_first_run_has_no_regressions(self):
        self.assertEqual(grade.regressions(KEY, record({"backup": "PASS"}), None), [])

    def test_pass_to_fail_is_regression_with_previous(self):
        prev = record({"backup": "PASS", "code": "PASS"})
        cur = record({"backup": "FAIL", "code": "PASS"})
        regs = grade.regressions(KEY, cur, prev)
        self.assertEqual([r[0] for r in regs], ["backup"])
        self.assertIn("PASS → FAIL", regs[0][1])
        text = grade.report(KEY, cur, prev, regs)
        self.assertIn("REGRESJA", text)
        self.assertIn("| backup (HOM-65) | FAIL | PASS |", text)
        self.assertIn("Poprzedni: przebieg `r1234567`", text)

    def test_same_failure_again_is_not_new(self):
        prev = record({"backup": "FAIL"})
        self.assertEqual(grade.regressions(KEY, record({"backup": "FAIL"}), prev), [])

    def test_cost_and_time_regression(self):
        prev = record({"backup": "PASS"}, cost=0.2, sec=60)
        regs = grade.regressions(KEY, record({"backup": "PASS"}, cost=0.35, sec=200), prev)
        self.assertEqual(sorted(r[1].split()[0] for r in regs), ["czas", "koszt"])
        small = grade.regressions(KEY, record({"backup": "PASS"}, cost=0.25, sec=100), prev)
        self.assertEqual(small, [])

    def test_over_budget(self):
        cur = record({"a": "PASS", "b": "PASS", "c": "PASS"}, cost=0.4)
        self.assertEqual(grade.regressions(KEY, cur, None)[0][0], "suite")


COST = {
    "generated": "2026-11-15T06:40:00+00:00", "since": "2026-11-08T06:40:00+00:00", "days": 7,
    "tasks": [
        {"issue": "HOM-5", "prs": [50], "type": "usługi", "model": "claude-fable-5-2", "usd": 22.0,
         "usd_ct103": 21.0, "usd_cezar": 1.0, "sessions": 2, "runs": 4, "review_rounds": 2,
         "retries": 4},
        {"issue": "HOM-6", "prs": [51, 53], "type": "agenci", "model": "claude-opus-5-5",
         "usd": 0.5, "usd_ct103": 0.0, "usd_cezar": 0.5, "sessions": 0, "runs": 1,
         "review_rounds": 1, "retries": 0}],
    "summary": {"tasks": 2, "usd_total": 22.5, "usd_median": 11.25, "tokens_median": 1_500_000,
                "review_rounds_median": 1.5,
                "by_type": {"usługi": {"tasks": 1, "usd": 22.0, "usd_median": 22.0},
                            "agenci": {"tasks": 1, "usd": 0.5, "usd_median": 0.5}},
                "by_model": {"claude-fable-5-2": {"tokens": 2_000_000, "usd": 16.0}}},
    "unattributed": {"ct103_tokens": 1_000_000, "ct103_usd": 4.0, "cezar_runs": 1, "cezar_usd": 2.0},
}


class CostReport(unittest.TestCase):
    """HOM-175: weekly cost section from task-cost's tasks.json."""

    NOW = datetime.datetime(2026, 11, 15, 10, 0,
                                          tzinfo=datetime.timezone.utc)

    def test_report(self):
        t = grade.cost_report(COST, now=self.NOW)
        self.assertIn("Zadań: 2. Razem $22,50, mediana $11,25", t)
        self.assertIn("mediana tokenów 1,5 mln, mediana rund recenzji 1,5", t)
        self.assertIn("| HOM-5 | $22,00 | $21,00 / $1,00 | usługi | claude-fable-5-2 | 2 | 4 | 2 | 4 |", t)
        self.assertLess(t.index("| HOM-5 |"), t.index("| HOM-6 |"))  # most expensive first
        self.assertIn("| HOM-6 | #51, #53 |", t)
        self.assertIn("szacunek po cennikach API", t)  # never presented as real spend
        self.assertIn("CT 103 1,0 mln tokenów ($4,00), Cezar 1 przebiegów ($2,00)", t)
        self.assertNotIn("starsze niż 2 dni", t)

    def test_stale_and_missing(self):
        late = self.NOW + datetime.timedelta(days=3)
        self.assertIn("starsze niż 2 dni", grade.cost_report(COST, now=late))
        self.assertIn("Brak danych z CT 103", grade.cost_report(None, "URLError: timed out"))
        empty = dict(COST, tasks=[], summary={})
        self.assertIn("Brak takich zadań", grade.cost_report(empty, now=self.NOW))

    def test_fetch_failure_is_reported_not_raised(self):
        data, err = grade.fetch_task_cost("http://127.0.0.1:9/tasks.json", timeout=2)
        self.assertIsNone(data)
        self.assertTrue(err)

    def test_cost_comment_at_most_every_6_days(self):
        tmp = tempfile.mkdtemp()
        try:
            stamp = os.path.join(tmp, "agent-eval", "cost-posted")
            self.assertTrue(grade.cost_due(stamp, self.NOW))  # never posted
            grade.cost_posted(stamp, self.NOW)
            self.assertFalse(grade.cost_due(stamp, self.NOW + datetime.timedelta(days=1)))
            self.assertTrue(grade.cost_due(stamp, self.NOW + datetime.timedelta(days=6)))
        finally:
            shutil.rmtree(tmp)

    def test_pl_tokens(self):
        self.assertEqual(grade.pl_tokens(7_712_345), "7,7 mln")
        self.assertEqual(grade.pl_tokens(5_400), "5 tys.")
        self.assertEqual(grade.pl_tokens(12), "12")


class EndToEnd(unittest.TestCase):
    """main() on a recorded run: history, report, exit code; no API, no Linear."""

    def test_main_offline(self):
        tmp = tempfile.mkdtemp()
        try:
            steps = [{"id": n, "status": "done", "costUsd": 0.2,
                      "startedAt": "2026-11-08T10:00:00Z", "finishedAt": "2026-11-08T10:01:00Z"}
                     for n in GOOD] + [{"id": "grade", "status": "running"}]
            run = {"id": "abcdef12-0000", "steps": repr(steps)}
            ev = []
            for n, st in GOOD.items():
                ev.append({"type": "session.started", "stepId": n, "model": "claude-x"})
                for t, inp in st["tools"]:
                    ev.append({"type": "tool-call", "stepId": n, "tool": t, "input": inp})
                ev.append({"type": "item.completed", "stepId": n,
                           "item": {"kind": "message", "text": st["answer"]}})
            files = {}
            for name, data in (("run", json.dumps(run)),
                               ("events", "".join("data: %s\n\n" % json.dumps(e) for e in ev)),
                               ("truth", json.dumps(TRUTH)),
                               ("cost", json.dumps(COST))):
                files[name] = os.path.join(tmp, name)
                with open(files[name], "w") as f:
                    f.write(data)
            os.makedirs(os.path.join(tmp, "wt/.ai/cezar/eval/code"))
            # Own repo, so git status never sees a parent repo (TMPDIR inside a Cezar worktree).
            subprocess.run(["git", "init", "-q", os.path.join(tmp, "wt")], check=True)
            with open(os.path.join(tmp, "wt/.gitignore"), "w") as f:
                f.write("*\n")
            with open(os.path.join(tmp, "wt/.ai/cezar/eval/code/freeip.py"), "w") as f:
                f.write(FIXED)
            os.environ["CEZ_WORKTREE"] = os.path.join(tmp, "wt")
            hist = os.path.join(tmp, "h", "history.jsonl")
            args = ["--key", os.path.join(HERE, "key.json"), "--run-json", files["run"],
                    "--events-json", files["events"], "--truth-json", files["truth"],
                    "--history", hist, "--task-cost-json", files["cost"], "--no-post"]
            with contextlib.redirect_stdout(io.StringIO()) as out:
                self.assertEqual(grade.main(args), 0)
                self.assertEqual(grade.main(args), 0)
            self.assertIn("Poprzedni: przebieg `abcdef12`", out.getvalue())
            self.assertIn("Koszt zadań agentów (HOM-175)", out.getvalue())
            with open(hist) as f:
                recs = [json.loads(l) for l in f]
            self.assertEqual(len(recs), 2)
            self.assertEqual({c["verdict"] for c in recs[1]["cases"].values()}, {"PASS"})
            self.assertEqual(recs[1]["cases"]["backup"]["model"], "claude-x")
        finally:
            os.environ.pop("CEZ_WORKTREE", None)
            shutil.rmtree(tmp)


if __name__ == "__main__":
    unittest.main(verbosity=1)
