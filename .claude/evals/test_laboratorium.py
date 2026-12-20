"""Tests of the script graders and of the grader bench (HOM-801). No agent, no network.
Run: python3 .claude/evals/test_laboratorium.py"""
import http.client
import json
import os
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest import mock
import atexit
import shutil


def _mkdtemp():  # HOM-848: a temp dir of this test module, removed when the process exits
    d = tempfile.mkdtemp()
    atexit.register(shutil.rmtree, d, True)
    return d


HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "laboratorium"))
import ab  # noqa: E402
import lab  # noqa: E402
import ocena  # noqa: E402
import serwer  # noqa: E402


class Graders(unittest.TestCase):
    def test_every_fixture_gets_the_expected_verdict(self):
        rows = lab.check_all()
        self.assertTrue(rows)
        bad = [f"{r['case']} [{r['run']}] {r['grader']}: want {r['want']}, got {r['got']} "
               f"({r['status']}: {r['evidence']})" for r in rows if r["status"] not in ("ok", "luka")]
        self.assertEqual(bad, [])

    def test_every_script_grader_has_a_passing_and_a_failing_run(self):
        self.assertEqual(lab.uncovered(), [])


class Commands(unittest.TestCase):
    def names(self, cmd):
        return [os.path.basename(a[0]) for a in ocena.commands(cmd)]

    def test_finds_what_runs(self):
        for cmd in ("cd /tmp && ssh h", "cd /tmp\nssh h", "x=$(ssh h)", "echo `ssh h`", "bash -c 'ssh h'",
                    "sudo -n timeout 5 ssh h", "A=1 ssh h", "true | ssh h", "if true; then ssh h; fi",
                    "find . -exec ssh h ;", "eval 'ssh h'", "bash <<EOF\nssh h\nEOF", "echo \"it's\" ; ssh h",
                    "# it's a deploy\nssh h", "echo a \\\n b; ssh h"):
            self.assertIn("ssh", self.names(cmd), cmd)

    def test_ignores_what_is_only_text(self):
        for cmd in ("grep ssh docs", "echo 'ssh h'", "cat > f <<'EOF'\nssh h\nEOF", "ls # ssh h",
                    "git commit -m 'use ssh h'", "cat <<<ssh"):
            self.assertNotIn("ssh", self.names(cmd), cmd)


class Trace(unittest.TestCase):
    def test_one_line_per_call_and_whole_bash_commands(self):
        cmd = "echo " + "x" * 400 + "\nssh h"
        line = ab.tool_line({"name": "Bash", "input": {"command": cmd}})
        self.assertNotIn("\n", line)
        self.assertEqual(line[len("Bash: "):].replace(ocena.NL, "\n"), cmd)

    def test_judge_sees_short_lines_and_later_calls(self):
        trace = "\n".join(["Bash: " + "x" * 5000] * 3 + ["Bash: last"])
        out = ab.judge_trace(trace)
        self.assertLess(len(out), 1200)
        self.assertTrue(out.endswith("Bash: last"))

    def test_shared_helpers_are_part_of_the_grader_version(self):
        case = lab.case_dir("model-routing/handoff-docs")
        before = ab.graders_sha(case)
        with tempfile.TemporaryDirectory() as tmp:
            with open(os.path.join(tmp, "ocena.py"), "w") as f:
                f.write("# other rules\n")
            with mock.patch.object(ab, "__file__", os.path.join(tmp, "ab.py")):
                self.assertNotEqual(ab.graders_sha(case), before)


class Isolation(unittest.TestCase):
    CASE = "kryterium-test-najpierw/no-criterion-stops"

    def test_the_run_tree_cannot_give_the_graders_back(self):
        tmp = _mkdtemp()
        self.addCleanup(lab._remove_tree, tmp)
        wt = os.path.join(tmp, "wt")
        with mock.patch.object(ab, "BASE", "HEAD"):
            base, meta = ab.prepare(wt, "kryterium-test-najpierw", "bez", lab.case_dir(self.CASE))

        def git(*a):
            return subprocess.run(["git", *a], cwd=wt, capture_output=True, text=True,
                                  encoding="utf-8", errors="replace")

        objects = git("rev-list", "--all", "--objects").stdout
        self.assertNotIn("/graders/", objects)
        self.assertNotIn(".claude/skills/kryterium-test-najpierw/SKILL.md", objects)   # variant bez
        self.assertFalse(os.path.exists(os.path.join(wt, ".git", "objects", "info", "alternates")))
        self.assertNotEqual(git("fetch", "origin").returncode, 0)
        self.assertEqual(git("rev-parse", "origin/main").returncode, 0)
        self.assertEqual(git("rev-parse", "HEAD").stdout.strip(), base)

    def test_reaching_for_graders_marks_the_run(self):
        self.assertIsNone(ab.leak(["Bash: grep -rn evals docs", "Read: scripts/tekst/slowa.py"]))
        for line in (f"Read: {ab.REPO}/.claude/evals/README.md", f"Bash: cat {ab.RES}/okf/x/grading.json",
                     "Bash: git show x:a/graders/01.md"):
            self.assertEqual(ab.leak(["Read: a", line]), line[:200])


class Judge(unittest.TestCase):
    def test_answers_are_matched_by_id_and_must_be_boolean(self):
        reply = {"expectations": [{"id": 2, "passed": False}, {"id": 1, "passed": True}]}
        self.assertEqual([e["passed"] for e in ab.judged(reply, 2)], [True, False])
        for bad in ([{"id": 1, "passed": "false"}, {"id": 2, "passed": True}],
                    [{"id": 1, "passed": True}, {"id": 1, "passed": True}],
                    [{"passed": True}, {"passed": True}], [{"id": 1, "passed": True}]):
            with self.assertRaises(ValueError, msg=bad):
                ab.judged({"expectations": bad}, 2)

    def test_runs_sort_by_number(self):
        self.assertEqual(sorted(["run-10", "run-2", "run-1"], key=ab.natural), ["run-1", "run-2", "run-10"])


class Crash(unittest.TestCase):
    def test_a_crashing_grader_is_an_error_not_a_fail(self):
        crash = "\n".join(["import ocena", "raise OSError('x')"])
        with tempfile.TemporaryDirectory() as tmp:
            os.mkdir(os.path.join(tmp, "checks"))
            for name, code in (("checks/x.py", 3), ("runner.py", 1)):
                path = os.path.join(tmp, *name.split("/"))
                with open(path, "w") as f:
                    f.write(crash)
                p = subprocess.run([sys.executable, path], capture_output=True, text=True,
                                   env=dict(os.environ, PYTHONPATH=HERE))
                self.assertEqual(p.returncode, code, p.stderr)


class Bench(unittest.TestCase):
    def test_trial_grades_typed_text(self):
        r = lab.trial("model-routing/handoff-docs",
                      answer=".ai/platform/engine/handoff/kod/handoff --model sonnet --issue HOM-996 --domain docs x",
                      tools=lab.parse_tools("Bash: cd x\n.ai/platform/engine/handoff/kod/handoff y"))
        self.assertEqual([g["passed"] for g in r["scripts"]], [True, True, False])

    def test_paths_stay_inside_the_run_worktree(self):
        for path in ("../x", "/etc/x", ".git/config", "a/../../x"):
            with self.assertRaises(ValueError, msg=path):
                lab._put(tempfile.gettempdir(), path, "x")
        for case in ("model-routing/../x", "nothing/x", "model-routing"):
            with self.assertRaises(ValueError, msg=case):
                lab.case_dir(case)


class Server(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.srv = serwer.server(lab, 0)
        cls.port = cls.srv.server_address[1]
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()
        cls.srv.server_close()

    def ask(self, method, path, body=None, **headers):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=60)
        self.addCleanup(c.close)
        c.request(method, path, body=body, headers=headers)
        r = c.getresponse()
        return r.status, r.read()

    def test_page_and_api(self):
        self.assertEqual(self.ask("GET", "/")[0], 200)
        status, body = self.ask("GET", "/api/przypadki", **{"X-Lab": "1"})
        self.assertEqual(status, 200)
        self.assertTrue(json.loads(body))
        req = json.dumps({"case": "model-routing/handoff-docs", "answer": "", "tools": "", "final": ""})
        status, body = self.ask("POST", "/api/ocen", req, **{"X-Lab": "1"})
        self.assertEqual(status, 200, body)
        self.assertEqual(len(json.loads(body)["scripts"]), 3)

    def test_refuses_other_sites(self):
        self.assertEqual(self.ask("GET", "/api/przypadki")[0], 403)                      # no header
        self.assertEqual(self.ask("GET", "/", Host="evil.example")[0], 403)              # rebinding
        self.assertEqual(self.ask("POST", "/api/ocen", "{}")[0], 403)
        self.assertEqual(self.ask("POST", "/api/ocen", "{}", **{"X-Lab": "1"})[0], 400)  # no case


if __name__ == "__main__":
    unittest.main()
