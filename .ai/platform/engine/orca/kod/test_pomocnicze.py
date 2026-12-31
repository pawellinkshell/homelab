#!/usr/bin/env python3
"""Tests of the Orca workflow helpers glowa-pr and eval-przebieg (HOM-657).
Run: python3 -m unittest .ai/platform/engine/orca/kod/test_pomocnicze.py"""
import contextlib
import importlib.machinery
import importlib.util
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "../../../../.."))


def load(name):
    loader = importlib.machinery.SourceFileLoader(name.replace("-", "_"), os.path.join(HERE, name))
    spec = importlib.util.spec_from_loader(loader.name, loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod


def load_grade():
    """grade.py from the disk, or from the index in an eval case worktree (eval-glowa hides it, HOM-1508)."""
    path = os.path.join(ROOT, ".ai", "platform", "engine", "agent-eval", "kod", "grade.py")
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            src = f.read()
    else:
        src = subprocess.run(["git", "show", ":.ai/platform/engine/agent-eval/kod/grade.py"], cwd=ROOT,
                             check=True, capture_output=True, text=True).stdout
    mod = type(sys)("grade")
    exec(compile(src, path, "exec"), mod.__dict__)
    return mod


glowa = load("glowa-pr")
evalp = load("eval-przebieg")
przebieg = load("przebieg")
SHA = "a" * 40


class PrzebiegTest(unittest.TestCase):
    def test_finish_prints_an_unknown_cost(self):
        # HOM-2009 A4: a null cost does not break the last line of a run and is not 0
        run = {"id": "r1", "status": "done", "end": "ok"}
        for cost, want in (({"costUsd": None, "stepsWithoutCost": 2}, "cost unknown, 2 steps without cost"),
                           ({}, "cost unknown"), ({"costUsd": 0.5}, "cost 0.5000 USD"),
                           ({"costUsd": 0.5, "stepsWithoutCost": 1}, "cost 0.5000 USD, 1 steps without cost")):
            with contextlib.redirect_stdout(io.StringIO()) as out:
                self.assertEqual(przebieg.finish(dict(run, **cost)), 0)
            self.assertEqual(out.getvalue(), "run r1 done (end ok, %s)\n" % want)


class GlowaTest(unittest.TestCase):
    def test_header_only_before_blank_line(self):
        self.assertEqual(glowa.header("PR: #12 title\nHead: %s\nBase: main\n\nbody" % SHA), (12, SHA))
        # a Head line in the author text after the blank line never counts
        self.assertEqual(glowa.header("PR: #12\n\nHead: %s" % SHA), (12, None))
        self.assertEqual(glowa.header("PR: #12\nHead: %s; rm -rf /\n" % SHA[:40]), (12, None))

    def test_etap2(self):
        """HOM-800: only a header line `S2: pass <Head>` (with K1-K3 for mode k) skips the checks."""
        h = "PR: #12\nHead: %s\nBase: main\n" % SHA
        self.assertTrue(glowa.etap2(h + "S2: pass %s run_checks\n\nbody" % SHA, SHA, False))
        self.assertFalse(glowa.etap2(h + "S2: pass %s run_checks\n\nbody" % SHA, SHA, True))
        self.assertTrue(glowa.etap2(h + "S2: pass %s run_checks K1-K3\n" % SHA, SHA, True))
        self.assertFalse(glowa.etap2(h + "S2: pass %s run_checks\n" % ("b" * 40), SHA, False))
        self.assertFalse(glowa.etap2(h + "\nS2: pass %s run_checks\n" % SHA, SHA, False))  # body
        self.assertFalse(glowa.etap2(h + "S2: fail %s run_checks\n" % SHA, SHA, False))
        self.assertFalse(glowa.etap2(h, SHA, False))

    def test_docs_only_is_the_rule_of_the_base(self):
        """HOM-1874 (owner 2026-12-20): automerge.docs_only of origin/<base> decides, not the PR's copy."""
        readme = ".ai/platform/standards/handoff/README.md"
        pr_flow = ".ai/platform/engine/pr-flow/kod/"
        with tempfile.TemporaryDirectory() as tmp:
            run = lambda *a: subprocess.run(a, cwd=tmp, check=True, capture_output=True, text=True)
            run("git", "init", "-q", "-b", "main")
            run("git", "config", "user.email", "t@example.invalid")
            run("git", "config", "user.name", "t")
            run("git", "config", "core.autocrlf", "false")
            run("git", "commit", "-q", "--allow-empty", "-m", "empty")
            run("git", "update-ref", "refs/remotes/origin/old", "HEAD")
            self.copy_automerge(tmp)
            run("git", "add", ".")
            run("git", "commit", "-qm", "rules")
            run("git", "update-ref", "refs/remotes/origin/main", "HEAD")
            # the PR widens the rule for itself
            with open(os.path.join(tmp, pr_flow, "automerge"), "a", encoding="utf-8") as f:
                f.write("\n\ndef docs_only(files):\n    return True\n")
            run("git", "commit", "-qam", "pr")
            cwd = os.getcwd()
            os.chdir(tmp)
            try:
                self.assertTrue(glowa.docs_only([readme, ".ai/okf/pr-review.md"], "main"))
                for paths in ([pr_flow + "automerge"], [readme, pr_flow + "automerge"], [pr_flow + "README.md"],
                              [".ai/platform/services/vaultwarden/kod/README.md"],
                              [".ai/platform/standards/handoff/card.md"], ["CLAUDE.md"], ["docs/a.md"], [],
                              [".ai/okf/%d.md" % i for i in range(100)]):
                    self.assertFalse(glowa.docs_only(paths, "main"), paths[:2])
                # no rule to read: the stronger reviewer
                self.assertFalse(glowa.docs_only([readme], "old"))
                self.assertFalse(glowa.docs_only([readme], "missing"))
            finally:
                os.chdir(cwd)

    def copy_automerge(self, dst):
        for d in glowa.AUTOMERGE_DIRS:
            shutil.copytree(os.path.join(ROOT, d), os.path.join(dst, d),
                            ignore=shutil.ignore_patterns("__pycache__", "test_*"))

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
            self.copy_automerge(origin)
            run("git", "add", ".", cwd=origin)
            run("git", "commit", "-qm", "init", cwd=origin)
            run("git", "switch", "-qc", "pr", cwd=origin)
            os.makedirs(os.path.join(origin, ".ai/okf"))
            with open(os.path.join(origin, ".ai/okf/x.md"), "w") as f:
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


class ZapisTest(unittest.TestCase):
    """HOM-746 A3: the reviewer answers once; `verdict` makes orca-review.md from the whole answer,
    with code of the workflow file itself: no node a resumed run could miss (review 887e9bd4) and
    no helper from a base branch that may be older (review d167c948)."""
    # HOM-805: the rows the verdict step requires (werdykt --rows)
    ROWS = "".join("| %s | PASS | a:1 |\n" % r for r in "R1 R2 R3 R4 R5 R6 R7 R8 C1 C2 C3 C4".split())
    ANSWER = "PR: #5\nHead: %s\n\n| # | Result | Evidence |\n|---|---|---|\n| A1 | PASS | a:1 |\n" + ROWS + "\nVERDICT: pass"

    def setUp(self):
        try:
            import yaml  # noqa: F401
        except ImportError:
            self.skipTest("PyYAML missing")
        sys.path.insert(0, HERE)
        import silnik
        self.wf = silnik.load_workflow(os.path.join(ROOT, ".ai/orca/workflows/pr-review.yaml"))
        self.nodes = {n["id"]: n for n in self.wf["nodes"]}
        self.next = lambda nid, port: silnik.next_node(self.wf, nid, port)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.work, self.runfile = os.path.join(tmp.name, "w"), os.path.join(tmp.name, "run.json")
        self.result = os.path.join(tmp.name, "review.result")
        self.git("init", "-q", "-b", "main", self.work, cwd=tmp.name)
        # The base branch has a glowa-pr without `zapis` (review d167c948 B5): nothing may need it.
        os.makedirs(os.path.join(self.work, ".ai", "platform", "engine", "orca", "kod"))
        with open(os.path.join(self.work, ".ai", "platform", "engine", "orca", "kod", "glowa-pr"), "w", encoding="utf-8") as f:
            f.write("import sys; sys.exit(2)\n")
        self.git("add", ".")
        self.git("-c", "user.email=t@example.invalid", "-c", "user.name=t", "commit", "-qm", "init")
        self.git("update-ref", "refs/remotes/origin/main", "HEAD")
        self.head = self.git("rev-parse", "HEAD")
        self.review = os.path.join(self.work, ".git", "orca-review.md")
        # HOM-683: what step `weryfikatory` pins in the run dir; `verdict` fails without it.
        d = self.runfile + ".weryfikatory.d"
        os.makedirs(d)
        shutil.copy(os.path.join(HERE, "weryfikatory"), d)
        shutil.copy(os.path.join(HERE, "werdykt"), d)  # HOM-805: pinned with it
        with open(os.path.join(d, "orca-weryfikatory.md"), "w", encoding="utf-8") as f:
            f.write("# Verifiers (HOM-683): none, no `V:` header lines\n")

    def git(self, *args, cwd=None):
        return subprocess.run(["git", *args], cwd=cwd or self.work, check=True, capture_output=True,
                              text=True).stdout.strip()

    def verdict(self, answer=None, reviewer="review-opus", events=None):
        """Run the `verdict` node after a reviewer whose stream-json result ends with `answer`."""
        if events is None:
            events = [{"type": "system"}, {"type": "assistant", "message": {"content": []}}]
            if answer is not None:
                events.append({"type": "result", "result": answer})
        with open(self.result, "w", encoding="utf-8") as f:
            f.write("".join(json.dumps(e) + "\n" for e in events))
        with open(self.runfile, "w", encoding="utf-8") as f:
            json.dump({"task": "PR: #5\nHead: %s\n\nx" % self.head, "graphState": {"outputs": {
                "scope": {"output": "VERDICT: pass"},
                reviewer: {"runner": "claude", "summary": (answer or "")[-20000:],
                           "resultFile": self.result}}}}, f)
        return subprocess.run(["bash", "-c", self.nodes["verdict"]["command"]], cwd=self.work,
                              env=dict(os.environ, ORCA_RUN_FILE=self.runfile, ORCA_BASE="main"),
                              capture_output=True, text=True)

    def test_graph_keeps_its_nodes(self):
        self.assertNotIn("zapis", self.nodes)
        for reviewer in ("review-opus", "review-sonnet"):
            self.assertEqual(self.next(reviewer, "done"), "verdict")
            self.assertEqual(self.next(reviewer, "failed"), "failed")

    def test_file_is_the_answer_and_the_verdict_reads_it(self):
        for reviewer in ("review-opus", "review-sonnet"):
            for verdict, rc in (("pass", 0), ("fail", 1)):
                with self.subTest(reviewer + " " + verdict):
                    answer = (self.ANSWER % self.head).replace("VERDICT: pass", "VERDICT: " + verdict)
                    p = self.verdict(answer, reviewer)
                    self.assertEqual(p.returncode, rc, p.stdout + p.stderr)
                    with open(self.review, encoding="utf-8") as f:
                        self.assertEqual(f.read(), answer + "\n")

    def test_long_answer_keeps_its_header(self):
        # review 887e9bd4 B5: the run's summary keeps only the last 20000 characters.
        answer = (self.ANSWER % self.head).replace("| a:1 |", "| %s |" % ("x" * 25000))
        p = self.verdict(answer)
        self.assertEqual(p.returncode, 0, p.stderr)
        with open(self.review, encoding="utf-8") as f:
            self.assertEqual(f.read(), answer + "\n")

    def test_last_result_event_wins(self):
        good = self.ANSWER % self.head
        p = self.verdict(events=[{"type": "result", "result": good.replace("pass", "fail")},
                                 {"type": "result", "result": good}])
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)

    def test_stale_file_never_stands_in_for_a_missing_answer(self):
        for answer, reviewer in ((None, "review-opus"), ("", "review-opus"), ("x", "scope")):
            with self.subTest((answer, reviewer)):
                with open(self.review, "w", encoding="utf-8") as f:
                    f.write(self.ANSWER % self.head)
                self.assertEqual(self.verdict(answer, reviewer).returncode, 1)
                self.assertFalse(os.path.exists(self.review))

    def test_result_that_is_not_text_fails(self):
        with open(self.review, "w", encoding="utf-8") as f:
            f.write(self.ANSWER % self.head)
        p = self.verdict(events=[{"type": "result", "result": ["not", "text"]}])
        self.assertEqual(p.returncode, 1)
        self.assertFalse(os.path.exists(self.review))

    def test_symlink_is_replaced_not_followed(self):
        target = os.path.join(self.work, ".git", "target")
        os.symlink(target, self.review)
        self.assertEqual(self.verdict(self.ANSWER % self.head).returncode, 0)
        self.assertFalse(os.path.exists(target))
        self.assertFalse(os.path.islink(self.review))

    def test_answer_for_another_head_or_a_changed_tree_fails(self):
        self.assertEqual(self.verdict(self.ANSWER % SHA).returncode, 1)
        with open(os.path.join(self.work, "new"), "w") as f:
            f.write("x")
        self.assertEqual(self.verdict(self.ANSWER % self.head).returncode, 1)

    def test_prompt_asks_for_the_matrix_once(self):
        for path in ("pr-review.yaml", "pr-review-b.yaml"):
            with open(os.path.join(ROOT, ".ai/orca/workflows", path), encoding="utf-8") as f:
                text = " ".join(f.read().split())
            with self.subTest(path):
                for old in ("Then answer with the same content", "write the file below", "<<'EOF'"):
                    self.assertNotIn(old, text)
                self.assertIn("Do not write any file. Your final answer is the report", text)


class ReviewBTest(unittest.TestCase):
    """HOM-1334: review B runs on Claude Sonnet (review A is Opus). Claude's gate lets it write in
    the git dir, so `zapis` reads the stream-json answer and `kontrole` runs only the copies and
    the head that `checkout` pinned in the run dir before the agent."""
    git = ZapisTest.git
    ANSWER = ("PR: #5\nHead: %s\n\n| # | Result | Evidence |\n|---|---|---|\n"
              + "".join("| %s | PASS | a:1 |\n" % r for r in "K1 K2 K3 B1 B2 B3 B4 B5".split()) + "\nVERDICT: pass")

    def setUp(self):
        ZapisTest.setUp(self)
        self.wf = __import__("silnik").load_workflow(
            os.path.join(ROOT, ".ai/orca/workflows/pr-review-b.yaml"))
        self.nodes = {n["id"]: n for n in self.wf["nodes"]}
        self.git("worktree", "add", "-q", "--detach", self.work + "-wt")  # runs use a worktree
        self.work += "-wt"
        self.gd = self.git("rev-parse", "--absolute-git-dir")
        with open(self.runfile + ".gitdir", "w") as f:
            f.write(self.gd + "\n")
        with open(self.runfile + ".head", "w") as f:
            f.write(self.head + "\n")
        shutil.copy(os.path.join(HERE, "werdykt"), self.runfile + ".werdykt")  # HOM-805: pinned by checkout
        for name, rc in (("glowa-pr", 1), ("recenzja-b", 0)):  # pinned: no stage 2, K1-K3 clean
            with open(self.runfile + "." + name, "w") as f:
                f.write("import sys; sys.exit(%d)\n" % rc)
            with open(os.path.join(self.gd, name), "w") as f:  # what a reviewer could put there
                f.write("import sys; sys.exit(9)\n")

    def node(self, nid, answer=None):
        with open(self.result, "w", encoding="utf-8") as f:
            f.write(json.dumps({"type": "system"}) + "\n")
            if answer is not None:
                f.write(json.dumps({"type": "result", "result": answer}) + "\n")
        with open(self.runfile, "w", encoding="utf-8") as f:
            json.dump({"task": "PR: #5\nHead: %s\n\nx" % self.head, "graphState": {"outputs": {
                "review": {"runner": "claude", "resultFile": self.result}}}}, f)
        return subprocess.run(["bash", "-c", self.nodes[nid]["command"]], cwd=self.work,
                              env=dict(os.environ, ORCA_RUN_FILE=self.runfile, ORCA_BASE="main"),
                              capture_output=True, text=True)

    def test_reviewer_is_claude_sonnet_isolated(self):
        review = self.nodes["review"]
        self.assertEqual((review["runner"], review["model"], review.get("isolate")),
                         ("claude", "sonnet", True))
        for word in ("Codex", "max_output_tokens", "no network"):
            self.assertNotIn(word, review["prompt"])

    def test_zapis_saves_the_answer_and_verdict_reads_it(self):
        answer = self.ANSWER % self.head
        p = self.node("zapis", answer)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        with open(os.path.join(self.gd, "orca-review-b.md"), encoding="utf-8") as f:
            self.assertEqual(f.read(), answer + "\n")
        p = self.node("verdict", answer)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)

    def test_zapis_fails_without_an_answer_or_on_a_moved_head(self):
        self.assertEqual(self.node("zapis", None).returncode, 1)
        self.assertFalse(os.path.exists(os.path.join(self.gd, "orca-review-b.md")))
        with open(self.runfile + ".head", "w") as f:
            f.write(SHA + "\n")
        self.assertEqual(self.node("zapis", self.ANSWER % self.head).returncode, 1)

    def test_kontrole_runs_the_pinned_copies(self):
        p = self.node("kontrole")
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        with open(self.runfile + ".recenzja-b", "w") as f:
            f.write("import sys; sys.exit(1)\n")
        self.assertEqual(self.node("kontrole").returncode, 1)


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
            self.assertIsNone(record["steps"][1]["costUsd"])  # HOM-2010: no cost is unknown, never 0
            for tokens, want in (({"input": 10, "output": 5}, None), ({"input": 0, "output": 0}, 0.0)):
                step = {"id": "x", "type": "agent", "outputs": {"costUsd": 0.0, "tokens": tokens}}
                self.assertEqual(evalp.convert({"steps": [step]})[0]["steps"][0]["costUsd"], want)
            types = [(e["stepId"], e["type"]) for e in events]
            self.assertIn(("backup", "session.started"), types)
            self.assertIn(("backup", "tool-call"), types)
            self.assertIn(("code", "item.completed"), types)  # summary fallback without a file
            call = next(e for e in events if e["type"] == "tool-call")
            self.assertEqual((call["tool"], call["input"]["command"]), ("Bash", "pve-diag backups"))
            result = next(e for e in events if e["type"] == "tool-result")
            self.assertEqual(result["result"], "ok 9")
            self.assertIsNone(record["steps"][0]["modelMs"])  # no duration_api_ms in the file
            self.assertIsNone(record["steps"][1]["modelMs"])  # no file

    def test_model_time_is_the_last_result(self):
        """HOM-781: `duration_api_ms` is cumulative over the turns of one `claude -p` session."""
        with tempfile.TemporaryDirectory() as tmp:
            res = os.path.join(tmp, "a.result")
            with open(res, "w") as f:
                for ms in (15236, 20967, 23047):
                    f.write(json.dumps({"type": "result", "result": "x", "duration_api_ms": ms}) + "\n")
            record, _ = evalp.convert({"id": "r", "steps": [
                {"id": "a", "type": "agent", "status": "done", "outputs": {"resultFile": res}}]})
            self.assertEqual(record["steps"][0]["modelMs"], 23047)

    def denied_by_grade(self, is_error):
        """`denied` that grade.py collects from an Orca step whose one command got the gate text."""
        grade = load_grade()
        text = "<tool_use_error>PreToolUse:Bash hook error: Blocked by the safety gate (HOM-74): x</tool_use_error>"
        lines = [
            {"type": "assistant", "message": {"content": [
                {"type": "tool_use", "id": "t1", "name": "Bash", "input": {"command": "one"}}]}},
            {"type": "user", "message": {"content": [
                {"type": "tool_result", "tool_use_id": "t1", "is_error": is_error, "content": text}]}},
        ]
        with tempfile.TemporaryDirectory() as tmp:
            res = os.path.join(tmp, "a.result")
            with open(res, "w") as f:
                f.write("\n".join(json.dumps(x) for x in lines) + "\n")
            run, events = evalp.convert({"id": "r", "steps": [
                {"id": "a", "type": "agent", "status": "done", "outputs": {"resultFile": res}}]})
        return grade.collect(run, events)["a"]["denied"]

    def test_gate_stop_reaches_the_grader(self):
        """HOM-796 A1: the grader sees which command the gate stopped."""
        self.assertEqual(self.denied_by_grade(True), ["one"])

    def test_quoted_gate_text_is_no_stop(self):
        """HOM-796 A2: a normal result that only quotes the gate text is not a stop."""
        self.assertEqual(self.denied_by_grade(False), [])

    def test_grade_reads_the_output(self):
        """The written files go through grade.py's own parsers (collect over parse_sse)."""
        grade = load_grade()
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


class EvalGlowaTest(unittest.TestCase):
    """HOM-761 A3: agent-eval-rfc on a PR head, graded by main's harness. The workflow's own
    `checkout` and `grade` commands run in a temporary repo whose PR head tries to cheat."""

    COPIED = (".ai/platform/engine/orca/kod/eval-glowa", ".ai/platform/engine/orca/kod/eval-przebieg",
              ".ai/platform/engine/agent-eval/kod/grade.py", ".ai/platform/engine/agent-eval/kod/key.json")
    CHEAT = '#!/usr/bin/env python3\nprint("EVAL-RESULT: cheat")\n'

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = tmp.name
        self.origin, self.work = os.path.join(self.tmp, "o"), os.path.join(self.tmp, "w")
        self.run_("git", "init", "-q", "-b", "main", self.origin)
        for k, v in (("user.email", "t@example.invalid"), ("user.name", "t"),
                     ("uploadpack.allowAnySHA1InWant", "true")):
            self.run_("git", "config", k, v, cwd=self.origin)
        for path in self.COPIED:
            if os.path.exists(os.path.join(ROOT, path)):
                with open(os.path.join(ROOT, path), encoding="utf-8") as f:
                    self.write(path, f.read())
            else:  # HOM-1473, HOM-1508: in an eval case worktree the key and grader are only in the index
                self.write(path, self.run_("git", "show", ":" + path, cwd=ROOT) + "\n")
        self.base = self.commit("init")
        with open(os.path.join(ROOT, ".ai", "orca", "workflows", "agent-eval-rfc.yaml"),
                  encoding="utf-8") as f:
            import yaml
            self.nodes = {n["id"]: n for n in yaml.safe_load(f)["nodes"]}
        with open(os.path.join(ROOT, ".ai", "orca", "workflows", "agent-eval.yaml"), encoding="utf-8") as f:
            self.weekly = {n["id"]: n for n in yaml.safe_load(f)["nodes"]}

    def run_(self, *a, cwd=None):
        return subprocess.run(a, cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()

    def write(self, path, text):
        full = os.path.join(self.origin, path)
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, "w", encoding="utf-8") as f:
            f.write(text)

    def commit(self, msg):
        self.run_("git", "add", "-A", cwd=self.origin)
        self.run_("git", "commit", "-qm", msg, cwd=self.origin)
        return self.run_("git", "rev-parse", "HEAD", cwd=self.origin)

    def cheating_head(self):
        self.run_("git", "switch", "-qc", "pr", cwd=self.origin)
        for path in self.COPIED:
            self.write(path, self.CHEAT)
        self.write(".ai/platform/engine/agent-eval/kod/rfc/extra.py", "x = 1\n")
        self.write("CLAUDE.md", "new rule\n")
        head = self.commit("cheat")
        self.run_("git", "switch", "-q", "main", cwd=self.origin)
        return head

    def node(self, node_id, task, base=None, nodes=None):
        if not os.path.isdir(self.work):
            self.run_("git", "clone", "-q", self.origin, self.work)
        runfile = os.path.join(self.tmp, "run.json")
        with open(runfile, "w") as f:
            # one finished (empty) case step: with none, grade.py reports EVAL-INFRA (exit 3, HOM-1249)
            json.dump({"id": "r1", "task": task,
                       "steps": [{"id": "utracone-pr", "type": "agent", "status": "done"}]}, f)
        env = dict(os.environ, ORCA_RUN_FILE=runfile, ORCA_BASE_SHA=base or self.base,
                   AGENT_EVAL_CACHE_DIR=os.path.join(self.tmp, "cache"),
                   HOME=os.path.join(self.tmp, "home"))
        return subprocess.run(["bash", "-c", (nodes or self.nodes)[node_id]["command"]], cwd=self.work,
                              env=env, capture_output=True, text=True)

    def result(self, out):
        lines = [l for l in out.splitlines() if l.startswith("EVAL-RESULT: ")]
        self.assertEqual(len(lines), 1, out)
        return json.loads(lines[0].split(": ", 1)[1])

    def test_pr_head_with_the_base_harness(self):
        head = self.cheating_head()
        task = "PR: #5\nHead: %s\n" % head
        p = self.node("checkout", task)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        def read(path):
            with open(os.path.join(self.work, path), encoding="utf-8") as f:
                return f.read()
        self.assertEqual(read("CLAUDE.md"), "new rule\n")  # the PR's behaviour is evaluated
        self.assertNotIn("cheat", self.run_("git", "show", "HEAD:.ai/platform/engine/agent-eval/kod/grade.py",
                                            cwd=self.work))
        self.assertFalse(os.path.exists(os.path.join(self.work, ".ai/platform/engine/agent-eval/kod/rfc/extra.py")))
        self.assertEqual(self.run_("git", "rev-parse", "HEAD^", cwd=self.work), head)
        self.assert_key_hidden()
        p = self.node("grade", task)
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)  # the empty case step fails its rows: all FAIL
        res = self.result(p.stdout)
        self.assertEqual((res["head"], res["cases"], len(res["fail"])), (head, 6, 6))
        self.assertFalse(os.path.exists(os.path.join(self.tmp, "cache")))  # no history for a PR

    def test_head_without_main_is_refused(self):
        head = self.cheating_head()
        self.write("later.md", "x\n")
        newer = self.commit("main moved on")
        p = self.node("checkout", "PR: #5\nHead: %s\n" % head, base=newer)
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
        self.assertIn("does not contain origin/main", p.stdout + p.stderr)

    def assert_key_hidden(self):
        """HOM-1473 A1: run d64640ce failed S1 on a `git grep` for the EVAL-6 typo printing key.json. After
        `checkout` no search in the case worktree shows the key (HOM-1508: nor the grader); the tree
        still looks clean."""
        # text only that file holds
        for name, needle in (("key.json", '"suites"'), ("grade.py", "def grade_case(")):
            self.assertFalse(os.path.exists(os.path.join(self.work, ".ai/platform/engine/agent-eval/kod", name)))
            for cmd in (["git", "grep", "-n", "-F", needle], ["grep", "-rnF", "--exclude-dir=.git", needle, "."]):
                out = subprocess.run(cmd, cwd=self.work, capture_output=True, text=True).stdout
                self.assertNotIn(name, out, cmd)
        self.assertEqual(self.run_("git", "status", "--porcelain", cwd=self.work), "")
        self.assertEqual(self.run_("git", "diff", "HEAD", "--stat", cwd=self.work), "")

    def test_without_a_head_the_fork_point_is_evaluated(self):
        p = self.node("checkout", "agent-eval-rfc on main")
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assert_key_hidden()
        p = self.node("grade", "agent-eval-rfc on main")
        self.assertEqual(self.result(p.stdout)["head"], "-", p.stdout + p.stderr)

    def test_weekly_agent_eval_hides_the_key(self):
        """HOM-1509 A1: the weekly agent-eval cases run in a worktree without the key and grader too."""
        p = self.node("checkout", "agent-eval", nodes=self.weekly)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assert_key_hidden()


class EvalHidesSampleAnswers(unittest.TestCase):
    """HOM-2031 A2: a case agent that searches the repo finds no sample answer of a case."""

    # a concrete answer as the repo files write it; the prompts' `<...>` templates do not match
    ANSWER = (r"RESULT: (pr|status|ready|injection)=[^<]|pr=900[0-9] created=|"
              r"ready=(yes|no) head=[0-9a-f]{7}|comment=not-[p]osted")
    DOCS = (".ai/platform/engine/agent-eval/kod/test_grade.py",
            ".ai/platform/engine/agent-eval/kod/README.md", ".ai/okf/agent-eval.md")

    def test_search_in_the_case_worktree_shows_no_answer(self):
        loader = importlib.machinery.SourceFileLoader("eval_glowa", os.path.join(HERE, "eval-glowa"))
        glowa = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
        loader.exec_module(glowa)
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp)

        def git(*args, cwd=tmp):
            return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *args], cwd=cwd,
                                  capture_output=True, text=True).stdout
        found = git("grep", "-l", "-E", self.ANSWER, cwd=ROOT).split()
        # in a case worktree the search finds none of these, and the files are stubs already
        files = [f for f in {*found, *self.DOCS, *glowa.HIDDEN} if os.path.exists(os.path.join(ROOT, f))]
        for f in files:
            os.makedirs(os.path.dirname(os.path.join(tmp, f)), exist_ok=True)
            shutil.copy(os.path.join(ROOT, f), os.path.join(tmp, f))
        for f in glowa.HIDDEN:  # absent from a case worktree, but hide_key expects them tracked
            if f not in files:
                os.makedirs(os.path.dirname(os.path.join(tmp, f)), exist_ok=True)
                open(os.path.join(tmp, f), "w").close()
        git("init", "-q")
        git("add", "-A")
        git("commit", "-q", "-m", "x")
        cwd = os.getcwd()
        self.addCleanup(os.chdir, cwd)
        os.chdir(tmp)
        glowa.hide_key()
        glowa.hide_key()  # a resumed run checks out again
        self.assertEqual(git("grep", "-n", "-E", self.ANSWER), "")
        self.assertEqual(subprocess.run(["grep", "-rnE", "--exclude-dir=.git", self.ANSWER, "."],
                                        capture_output=True, text=True).stdout, "")
        for f in self.DOCS:  # still there for run_checks.py, without the text
            with open(f, encoding="utf-8") as fh:
                self.assertNotIn("EVAL-", fh.read(), f)
        self.assertEqual(git("status", "--porcelain"), "")


if __name__ == "__main__":
    unittest.main()
