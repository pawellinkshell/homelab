#!/usr/bin/env python3
"""Tests of the Orca workflow helpers glowa-pr and eval-przebieg (HOM-657).
Run: python3 -m unittest scripts/orca/test_pomocnicze.py"""
import importlib.machinery
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))


def load(name):
    loader = importlib.machinery.SourceFileLoader(name.replace("-", "_"), os.path.join(HERE, name))
    spec = importlib.util.spec_from_loader(loader.name, loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod


glowa = load("glowa-pr")
evalp = load("eval-przebieg")
SHA = "a" * 40


class GlowaTest(unittest.TestCase):
    def test_header_only_before_blank_line(self):
        self.assertEqual(glowa.header("PR: #12 title\nHead: %s\nBase: main\n\nbody" % SHA), (12, SHA))
        # a Head line in the author text after the blank line never counts
        self.assertEqual(glowa.header("PR: #12\n\nHead: %s" % SHA), (12, None))
        self.assertEqual(glowa.header("PR: #12\nHead: %s; rm -rf /\n" % SHA[:40]), (12, None))

    def test_docs_only(self):
        self.assertTrue(glowa.docs_only(["docs/a.md", "docs/b/c.md"]))
        self.assertFalse(glowa.docs_only(["docs/a.md", "scripts/x"]))
        self.assertFalse(glowa.docs_only([]))
        self.assertFalse(glowa.docs_only(["docs/%d.md" % i for i in range(100)]))

    def test_checkout_against_a_repo(self):
        with tempfile.TemporaryDirectory() as tmp:
            origin, work = os.path.join(tmp, "o"), os.path.join(tmp, "w")
            run = lambda *a, cwd=None: subprocess.run(a, cwd=cwd, check=True, capture_output=True,
                                                      text=True).stdout.strip()
            run("git", "init", "-q", "-b", "main", origin)
            for k, v in (("user.email", "t@example.invalid"), ("user.name", "t")):
                run("git", "config", k, v, cwd=origin)
            with open(os.path.join(origin, "a"), "w") as f:
                f.write("a\n")
            run("git", "add", ".", cwd=origin)
            run("git", "commit", "-qm", "init", cwd=origin)
            run("git", "switch", "-qc", "pr", cwd=origin)
            os.makedirs(os.path.join(origin, "docs"))
            with open(os.path.join(origin, "docs", "x.md"), "w") as f:
                f.write("x\n")
            run("git", "add", ".", cwd=origin)
            run("git", "commit", "-qm", "docs", cwd=origin)
            head = run("git", "rev-parse", "HEAD", cwd=origin)
            run("git", "switch", "-q", "main", cwd=origin)
            run("git", "config", "uploadpack.allowAnySHA1InWant", "true", cwd=origin)
            run("git", "clone", "-q", origin, work)
            runfile = os.path.join(tmp, "run.json")
            with open(runfile, "w") as f:
                json.dump({"task": "PR: #5 t\nHead: %s\n\nbody" % head, "base": "main"}, f)
            env = dict(os.environ, ORCA_RUN_FILE=runfile, ORCA_BASE="main")
            for mode, rc in (("checkout", 0), ("docs-only", 0)):
                p = subprocess.run([sys.executable, os.path.join(HERE, "glowa-pr"), mode], cwd=work,
                                   env=env, capture_output=True, text=True)
                self.assertEqual(p.returncode, rc, p.stdout + p.stderr)
            self.assertEqual(run("git", "rev-parse", "HEAD", cwd=work), head)
            with open(runfile, "w") as f:
                json.dump({"task": "PR: #5 t\n\nHead: %s" % head}, f)
            p = subprocess.run([sys.executable, os.path.join(HERE, "glowa-pr"), "checkout"], cwd=work,
                               env=env, capture_output=True, text=True)
            self.assertEqual(p.returncode, 2)


class EvalPrzebiegTest(unittest.TestCase):
    def test_convert_stream_json(self):
        with tempfile.TemporaryDirectory() as tmp:
            res = os.path.join(tmp, "backup.result")
            lines = [
                {"type": "system", "subtype": "init", "model": "claude-sonnet-x"},
                {"type": "assistant", "message": {"content": [
                    {"type": "text", "text": "checking"},
                    {"type": "tool_use", "id": "t1", "name": "Bash", "input": {"command": "pve-diag backups"}}]}},
                {"type": "user", "message": {"content": [
                    {"type": "tool_result", "tool_use_id": "t1", "content": [{"type": "text", "text": "ok 9"}]}]}},
                {"type": "result", "result": "RESULT: backup=ok", "total_cost_usd": 0.1},
            ]
            with open(res, "w") as f:
                f.write("\n".join(json.dumps(x) for x in lines) + "\n")
            run = {"id": "r1", "workflow": "agent-eval", "status": "running", "costUsd": 0.1, "steps": [
                {"id": "backup", "type": "agent", "status": "done", "startedAt": "2026-11-26T10:00:00Z",
                 "finishedAt": "2026-11-26T10:01:00Z",
                 "outputs": {"costUsd": 0.1, "resultFile": res, "summary": "RESULT: backup=ok"}},
                {"id": "code", "type": "agent", "status": "failed", "outputs": {"summary": "boom"}},
                {"id": "grade", "type": "check", "status": "done", "outputs": {}}]}
            record, events = evalp.convert(run)
            self.assertEqual([s["id"] for s in record["steps"]], ["backup", "code"])
            self.assertEqual(record["steps"][0]["costUsd"], 0.1)
            types = [(e["stepId"], e["type"]) for e in events]
            self.assertIn(("backup", "session.started"), types)
            self.assertIn(("backup", "tool-call"), types)
            self.assertIn(("code", "item.completed"), types)  # summary fallback without a file
            call = next(e for e in events if e["type"] == "tool-call")
            self.assertEqual((call["tool"], call["input"]["command"]), ("Bash", "pve-diag backups"))
            result = next(e for e in events if e["type"] == "tool-result")
            self.assertEqual(result["result"], "ok 9")

    def test_grade_reads_the_output(self):
        """The written files go through grade.py's own parsers (collect over parse_sse)."""
        loader = importlib.machinery.SourceFileLoader(
            "grade", os.path.join(ROOT, ".ai", "cezar", "eval", "grade.py"))
        spec = importlib.util.spec_from_loader("grade", loader)
        grade = importlib.util.module_from_spec(spec)
        loader.exec_module(grade)
        with tempfile.TemporaryDirectory() as tmp:
            res = os.path.join(tmp, "a.result")
            with open(res, "w") as f:
                f.write(json.dumps({"type": "system", "subtype": "init", "model": "m"}) + "\n" +
                        json.dumps({"type": "result", "result": "answer"}) + "\n")
            runfile = os.path.join(tmp, "run.json")
            with open(runfile, "w") as f:
                json.dump({"id": "r", "steps": [{"id": "a", "type": "agent", "status": "done",
                                                 "outputs": {"resultFile": res, "costUsd": 0.2}}]}, f)
            out_run, out_ev = os.path.join(tmp, "o.json"), os.path.join(tmp, "o.sse")
            self.assertEqual(evalp.main(["--run", runfile, "--out-run", out_run,
                                         "--out-events", out_ev]), 0)
            with open(out_run) as f:
                run = json.load(f)
            with open(out_ev) as f:
                events = grade.parse_sse(f.read())
            info = grade.collect(run, events)
            self.assertEqual(info["a"]["answer"], "answer")
            self.assertEqual(info["a"]["model"], "m")
            self.assertEqual(info["a"]["cost"], 0.2)
            self.assertEqual(info["a"]["status"], "done")


if __name__ == "__main__":
    unittest.main()
