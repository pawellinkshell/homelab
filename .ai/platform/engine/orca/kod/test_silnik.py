#!/usr/bin/env python3
"""Tests of the Orca workflow engine (HOM-656). Run: python3 -m unittest .ai/platform/engine/orca/kod/test_silnik.py

Agents are faked: Engine.agent_command is replaced by a shell line that writes a canned result
file, and the Orca CLI is disabled, so the engine takes its local paths (git, subprocess, file
decisions). Every workflow file in .ai/orca/workflows must validate.
"""
import contextlib
import glob
import importlib.machinery
import importlib.util
import io
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
os.environ["ORCA_ENGINE_LOCAL"] = "1"
os.environ["ORCA_ENGINE_NO_LINEAR"] = "1"
os.environ.pop("ORCA_TERMINAL_HANDLE", None)  # tests may run in an Orca terminal
import silnik  # noqa: E402


AGENT = ".ai/platform/engine/pr-flow/kod"  # the PR scripts


def load_cli(name):
    loader = importlib.machinery.SourceFileLoader(name.replace("-", "_"), os.path.join(HERE, name))
    spec = importlib.util.spec_from_loader(loader.name, loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod


def git(cwd, *args):
    subprocess.run(["git"] + list(args), cwd=cwd, check=True, capture_output=True)


def graph(nodes, edges, name="t"):
    return {"version": 2, "name": name, "nodes": nodes, "edges": edges}


START = {"id": "start", "type": "start"}
OK = {"id": "ok", "type": "end", "status": "success"}
FAILED = {"id": "failed", "type": "end", "status": "failed"}


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = os.path.join(self.tmp.name, "repo")
        os.makedirs(self.repo)
        git(self.repo, "init", "-q", "-b", "main")
        git(self.repo, "config", "user.email", "t@example.invalid")
        git(self.repo, "config", "user.name", "t")
        with open(os.path.join(self.repo, "a.txt"), "w") as f:
            f.write("a\n")
        git(self.repo, "add", ".")
        git(self.repo, "commit", "-qm", "chore(test): init HOM-1")
        self.old_runs = silnik.RUNS_DIR
        silnik.RUNS_DIR = os.path.join(self.tmp.name, "runs")
        self.answers = []  # canned agent answers, consumed in order
        self.calls = []

    def tearDown(self):
        silnik.RUNS_DIR = self.old_runs
        self.tmp.cleanup()

    def engine(self, wf, task="task", **kw):
        silnik.validate(wf)
        run = silnik.new_run(wf, os.path.join(self.repo, "wf.yaml"), task, "Test run")
        run["worktree"] = self.repo
        clock = kw.pop("clock", None)
        eng = silnik.Engine(wf, run, orca=silnik.Orca(), repo_root=self.repo, poll_s=1,
                            clock=clock or (lambda: 0.0), sleep=kw.pop("sleep", lambda s: None))
        test = self

        def fake_command(node, prompt_file, result_file):
            answer = test.answers.pop(0) if test.answers else {"result": "nothing"}
            with open(prompt_file, encoding="utf-8") as f:
                test.calls.append((node["id"], f.read()))
            if node.get("runner", "claude") == "codex":
                payload, rc = answer.get("result", ""), answer.get("rc", 0)
                if "events" in answer:  # `codex exec --json` stdout (HOM-1123)
                    events = "".join((e if isinstance(e, str) else json.dumps(e)) + "\n"
                                     for e in answer["events"])
                    with open(silnik.Engine.codex_events_file(result_file), "w", encoding="utf-8") as f:
                        f.write(events)
            else:
                payload, rc = json.dumps(answer), answer.get("rc", 0)
            # `(exit N)`, not `exit N`: the engine appends `; echo exit=$? > <file>` in a terminal
            return "printf %%s %s > %s; (exit %d)" % (shlex.quote(payload), shlex.quote(result_file),
                                                     rc)

        eng.agent_command = fake_command
        return eng


class ValidateTest(Base):
    def test_agent_needs_model(self):
        wf = graph([START, {"id": "a", "type": "agent", "prompt": "x"}, OK],
                   [{"from": "start", "to": "a"}, {"from": "a.done", "to": "ok"}])
        with self.assertRaisesRegex(silnik.WorkflowError, "explicit model"):
            silnik.validate(wf)

    def test_unknown_port(self):
        wf = graph([START, {"id": "c", "type": "check", "command": "true"}, OK],
                   [{"from": "start", "to": "c"}, {"from": "c.done", "to": "ok"}])
        with self.assertRaisesRegex(silnik.WorkflowError, "no port 'done'"):
            silnik.validate(wf)

    def test_claude_model_list(self):
        wf = graph([START, {"id": "a", "type": "agent", "model": "gpt", "prompt": "x"}, OK],
                   [{"from": "start", "to": "a"}, {"from": "a.done", "to": "ok"}])
        with self.assertRaisesRegex(silnik.WorkflowError, "not in"):
            silnik.validate(wf)

    def test_isolate_is_bool(self):
        for node in ({"id": "a", "type": "agent", "model": "opus", "prompt": "x", "isolate": "yes"},
                     {"id": "a", "type": "agent", "runner": "codex", "model": "gpt", "prompt": "x",
                      "isolate": 1}):
            wf = graph([START, node, OK],
                       [{"from": "start", "to": "a"}, {"from": "a.done", "to": "ok"}])
            with self.subTest(node=node), self.assertRaisesRegex(silnik.WorkflowError, "isolate"):
                silnik.validate(wf)
        # HOM-728 (review 2226b67c B3): a Codex reviewer may be isolated too.
        node = {"id": "a", "type": "agent", "runner": "codex", "model": "gpt", "prompt": "x",
                "isolate": True}
        silnik.validate(graph([START, node, OK],
                              [{"from": "start", "to": "a"}, {"from": "a.done", "to": "ok"}]))

    def test_only_pr_review_readers_isolated(self):
        # HOM-744 A1: both diff readers of pr-review run isolated; every other agent step as before.
        isolated = set()
        for path in sorted(glob.glob(os.path.join(silnik.WORKFLOWS_DIR, "*.yaml"))):
            for n in silnik.load_workflow(path)["nodes"]:
                if n["type"] == "agent" and n.get("isolate"):
                    isolated.add((os.path.basename(path), n["id"]))
        # HOM-728: and the reviewer of pr-review-b (review 2226b67c B3; Sonnet since HOM-1334).
        self.assertEqual(isolated, {("pr-review.yaml", "review-opus"),
                                    ("pr-review.yaml", "review-sonnet"),
                                    ("pr-review-b.yaml", "review")})

    def test_repo_workflows_validate(self):
        files = sorted(glob.glob(os.path.join(silnik.WORKFLOWS_DIR, "*.yaml")))
        self.assertTrue(files, "no workflow files in .ai/orca/workflows")
        for path in files:
            with self.subTest(path=os.path.basename(path)):
                silnik.load_workflow(path)


class ProbaTest(Base):
    def proba(self):
        return silnik.load_workflow(os.path.join(silnik.WORKFLOWS_DIR, "proba.yaml"))

    def test_pass_path(self):
        self.answers = [{"result": "VERDICT: pass", "total_cost_usd": 0.01,
                         "usage": {"input_tokens": 10, "output_tokens": 3}}]
        run = self.engine(self.proba(), "Dry-Verdict: pass").walk()
        self.assertEqual(run["status"], "done")
        self.assertEqual(run["end"], "ok")
        self.assertEqual(run["graphState"]["taken"],
                         ["start->review", "review.done->verdict", "verdict.true->ok"])
        self.assertAlmostEqual(run["costUsd"], 0.01)
        self.assertEqual(run["tokensUsed"], {"input": 10, "output": 3})
        self.assertIn("Dry-Verdict: pass", self.calls[0][1])  # {{task}} rendered
        saved = silnik.load_run(run["id"])
        self.assertEqual(saved["status"], "done")

    def test_agent_step_keeps_the_token_split(self):
        # HOM-727: readers need cache reads apart from input; run totals keep their shape.
        self.answers = [{"result": "VERDICT: pass",
                         "usage": {"input_tokens": 10, "cache_read_input_tokens": 500,
                                   "cache_creation_input_tokens": 20, "output_tokens": 3}}]
        run = self.engine(self.proba(), "Dry-Verdict: pass").walk()
        step = [s for s in run["steps"] if s["id"] == "review"][0]
        self.assertEqual(step["outputs"]["tokens"],
                         {"input": 530, "output": 3, "cacheRead": 500, "cacheWrite": 20})
        self.assertEqual(run["tokensUsed"], {"input": 530, "output": 3})

    def test_fail_path_repeats_once(self):
        self.answers = [{"result": "VERDICT: fail"}, {"result": "VERDICT: fail"}]
        run = self.engine(self.proba(), "Dry-Verdict: fail").walk()
        self.assertEqual(run["status"], "failed")
        self.assertEqual(run["end"], "failed")
        self.assertEqual([c[0] for c in self.calls], ["review", "review"])
        self.assertIn("retry.repeat->review", run["graphState"]["taken"])
        self.assertEqual(run["graphState"]["taken"][-1], "retry.exhausted->failed")
        self.assertEqual(run["graphState"]["loops"], {"retry": 1})

    def test_agent_error_takes_failed_port(self):
        self.answers = [{"result": "boom", "is_error": True}]
        run = self.engine(self.proba(), "x").walk()
        self.assertEqual(run["graphState"]["taken"][1], "review.failed->failed")


class NodesTest(Base):
    def test_check_fail_unwired_ends_failed(self):
        wf = graph([START, {"id": "c", "type": "check", "command": "echo nope; exit 3"}, OK],
                   [{"from": "start", "to": "c"}, {"from": "c.pass", "to": "ok"}])
        run = self.engine(wf).walk()
        self.assertEqual(run["status"], "failed")
        self.assertEqual(run["error"], "unwired port c.fail")
        self.assertEqual(run["steps"][0]["outputs"]["exitCode"], 3)
        self.assertIn("nope", run["steps"][0]["outputs"]["output"])

    def test_check_sees_run_env(self):
        wf = graph([START, {"id": "c", "type": "check",
                            "command": "[ \"$ORCA_BASE\" = main ] && [ -n \"$ORCA_RUN_ID\" ] && [ \"$HOMELAB_BASE\" = origin/main ]"},
                    OK, FAILED],
                   [{"from": "start", "to": "c"}, {"from": "c.pass", "to": "ok"},
                    {"from": "c.fail", "to": "failed"}])
        self.assertEqual(self.engine(wf).walk()["end"], "ok")

    def test_paths_changed(self):
        git(self.repo, "switch", "-qc", "feature")
        os.makedirs(os.path.join(self.repo, "docs"))
        with open(os.path.join(self.repo, "docs", "CLAUDE.md"), "w") as f:
            f.write("x\n")
        git(self.repo, "add", ".")
        git(self.repo, "commit", "-qm", "docs: x HOM-1")
        wf = graph([START, {"id": "c", "type": "if",
                            "condition": {"kind": "paths-changed", "glob": "**/CLAUDE*.md"}}, OK, FAILED],
                   [{"from": "start", "to": "c"}, {"from": "c.true", "to": "ok"},
                    {"from": "c.false", "to": "failed"}])
        self.assertEqual(self.engine(wf).walk()["end"], "ok")

    def test_glob(self):
        m = silnik.Engine.glob_match
        self.assertTrue(m("CLAUDE.md", "**/CLAUDE*.md"))
        self.assertTrue(m("a/b/CLAUDE.local.md", "**/CLAUDE*.md"))
        self.assertTrue(m(".github/workflows/ci.yml", ".github/**"))
        self.assertFalse(m("x/.github/a", ".github/**"))
        self.assertTrue(m("x/.claude/settings.json", "**/.claude/**"))
        self.assertFalse(m("scripts/agentx/a", "scripts/agent/**"))

    def test_loop_counter_never_resets(self):
        wf = graph([START, {"id": "l", "type": "loop", "max": 2},
                    {"id": "c", "type": "check", "command": "exit 1"}, FAILED],
                   [{"from": "start", "to": "c"}, {"from": "c.fail", "to": "l"},
                    {"from": "c.pass", "to": "failed"},
                    {"from": "l.repeat", "to": "c"}, {"from": "l.exhausted", "to": "failed"}])
        run = self.engine(wf).walk()
        self.assertEqual(len([s for s in run["steps"] if s["id"] == "c"]), 3)
        self.assertEqual(run["graphState"]["loops"]["l"], 2)

    def test_codex_runner(self):
        wf = graph([START, {"id": "a", "type": "agent", "runner": "codex", "model": "gpt-5-codex",
                            "prompt": "review {{issue}}"},
                    {"id": "v", "type": "if", "condition": {"kind": "output", "ref": "a.summary",
                                                            "op": "contains", "value": "VERDICT: pass"}},
                    OK, FAILED],
                   [{"from": "start", "to": "a"}, {"from": "a.done", "to": "v"},
                    {"from": "a.failed", "to": "failed"}, {"from": "v.true", "to": "ok"},
                    {"from": "v.false", "to": "failed"}])
        self.answers = [{"result": "matrix\nVERDICT: pass"}]
        run = self.engine(wf).walk()
        self.assertEqual(run["end"], "ok")
        self.assertEqual(run["steps"][0]["outputs"]["runner"], "codex")

    def test_codex_step_records_its_usage(self):
        # HOM-1123 A1: `codex exec --json` ends a turn with `turn.completed` and its usage (codex-cli
        # 0.174.0 in CT 104); the step and the run record it instead of zeros.
        wf = graph([START, {"id": "a", "type": "agent", "runner": "codex", "model": "gpt-5-codex",
                            "prompt": "x"}, OK, FAILED],
                   [{"from": "start", "to": "a"}, {"from": "a.done", "to": "ok"},
                    {"from": "a.failed", "to": "failed"}])
        usage = {"input_tokens": 17470, "cached_input_tokens": 13696, "cache_write_input_tokens": 0,
                 "output_tokens": 5, "reasoning_output_tokens": 0}
        self.answers = [{"result": "OK", "events": [
            {"type": "thread.started", "thread_id": "t"}, {"type": "turn.started"},
            {"type": "item.completed", "item": {"id": "item_0", "type": "agent_message", "text": "OK"}},
            {"type": "turn.completed", "usage": usage}]}]
        run = self.engine(wf).walk()
        step = run["steps"][0]
        self.assertEqual(run["end"], "ok")
        self.assertEqual(step["outputs"]["summary"], "OK")
        self.assertEqual(step["outputs"]["tokens"],
                         {"input": 17470, "output": 5, "cacheRead": 13696, "cacheWrite": 0})
        self.assertEqual(run["tokensUsed"], {"input": 17470, "output": 5})
        self.assertIsNone(step["outputs"]["costUsd"])  # a model without a price in task-cost
        self.assertEqual((run["costUsd"], run["stepsWithoutCost"]), (None, 1))

    def test_codex_step_records_its_cost(self):
        # HOM-747 A1, A2: tokens at the task-cost prices, cached input at its own price.
        wf = graph([START, {"id": "a", "type": "agent", "runner": "codex", "model": "gpt-6.2-sol",
                            "prompt": "x"}, OK, FAILED],
                   [{"from": "start", "to": "a"}, {"from": "a.done", "to": "ok"},
                    {"from": "a.failed", "to": "failed"}])
        self.answers = [{"result": "OK", "events": [{"type": "turn.completed", "usage": {
            "input_tokens": 200000, "cached_input_tokens": 150000, "cache_write_input_tokens": 10000,
            "output_tokens": 1000}}]}]
        run = self.engine(wf).walk()
        want = (40000 * 2 + 150000 * 0.1 + 10000 * 2.5 + 1000 * 10) / 1e6
        self.assertAlmostEqual(run["steps"][0]["outputs"]["costUsd"], want)
        self.assertAlmostEqual(run["costUsd"], want)

    def test_broken_price_table_keeps_the_codex_answer(self):
        with mock.patch.object(silnik, "TASK_COST", "/nonexistent/task-cost"):
            self.assertIsNone(silnik.Engine.codex_cost("gpt-6.2-sol", {
                "input": 5, "output": 5, "cacheRead": 0, "cacheWrite": 0}))

    def test_missing_cost_is_unknown_not_zero(self):
        # HOM-2009 A4: null, absent or malformed total_cost_usd; the run keeps the known sum and a count.
        wf = graph([START, {"id": "a", "type": "agent", "model": "opus", "prompt": "x"},
                    {"id": "b", "type": "agent", "model": "opus", "prompt": "x"}, OK, FAILED],
                   [{"from": "start", "to": "a"}, {"from": "a.done", "to": "b"}, {"from": "a.failed", "to": "failed"},
                    {"from": "b.done", "to": "ok"}, {"from": "b.failed", "to": "failed"}])
        known, null = {"result": "x", "total_cost_usd": 0.25}, {"result": "x", "total_cost_usd": None}
        for answers, steps, total, missing in (
                ([known, null], [0.25, None], 0.25, 1), ([{"result": "x"}, known], [None, 0.25], 0.25, 1),
                ([null, {"result": "x", "total_cost_usd": "?"}], [None, None], None, 2),
                ([known, known], [0.25, 0.25], 0.5, 0)):
            with self.subTest(answers=answers):
                self.answers = list(answers)
                run = self.engine(wf).walk()
                self.assertEqual(run["end"], "ok")
                self.assertEqual([s["outputs"]["costUsd"] for s in run["steps"]], steps)
                self.assertEqual((run["costUsd"], run["stepsWithoutCost"]), (total, missing))

    def test_codex_step_without_usage_keeps_zeros(self):
        # No events file (older run), a broken line or no turn.completed: zero tokens, unknown cost, the step's verdict
        # unchanged.
        wf = graph([START, {"id": "a", "type": "agent", "runner": "codex", "model": "gpt-5-codex",
                            "prompt": "x"}, OK, FAILED],
                   [{"from": "start", "to": "a"}, {"from": "a.done", "to": "ok"},
                    {"from": "a.failed", "to": "failed"}])
        for answer in ({"result": "OK"}, {"result": "OK", "events": [{"type": "turn.started"}]},
                       {"result": "OK", "events": ["not json {", {"type": "turn.completed", "usage": "x"}]}):
            with self.subTest(answer=answer):
                self.answers = [answer]
                run = self.engine(wf).walk()
                self.assertEqual(run["end"], "ok")
                self.assertEqual(run["steps"][0]["outputs"]["tokens"],
                                 {"input": 0, "output": 0, "cacheRead": 0, "cacheWrite": 0})
                self.assertIsNone(run["costUsd"])


class HomelabPrTest(Base):
    """homelab-pr.yaml itself: the class C part of its graph (HOM-1198) and the evidence forms its
    prompt names (HOM-1199)."""
    ROOT = os.path.abspath(os.path.join(HERE, "../../../../.."))
    BARE = [  # run de1c735ab806: pr-utworz refused both
        "A1=.ai/platform/engine/tokens/kod/claude-usage:108; testy: test_session_tokens_count_advisor_iterations",
        "A2=.ai/platform/engine/jev/kod/router_replay.py:232 (ctx z msgs[-1])"]

    def setUp(self):
        super().setUp()
        self.wf = silnik.load_workflow(os.path.join(self.ROOT, ".ai/orca/workflows/homelab-pr.yaml"))
        self.origin = os.path.join(self.tmp.name, "origin.git")

    def write(self, path, text="x\n"):
        full = os.path.join(self.repo, path)
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, "a", encoding="utf-8") as f:
            f.write(text)

    def commit(self):
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-qm", "chore(test): x HOM-1")

    def branch(self, drop=None):
        """A feature branch on an origin whose main has the repo's real classifier, minus `drop`."""
        for d in (AGENT, ".ai/platform/engine/ledger/kod"):  # automerge imports emisja from the ledger folder
            if os.path.isdir(os.path.join(self.ROOT, d)):
                shutil.copytree(os.path.join(self.ROOT, d), os.path.join(self.repo, d),
                                ignore=shutil.ignore_patterns("__pycache__"))
        os.makedirs(os.path.join(self.repo, ".ai/platform/engine/orca/kod"))
        shutil.copy(os.path.join(HERE, "rejestr.py"), os.path.join(self.repo, ".ai/platform/engine/orca/kod"))
        if drop:
            os.remove(os.path.join(self.repo, drop))
        self.commit()
        git(self.repo, "clone", "-q", "--bare", self.repo, self.origin)
        git(self.repo, "remote", "add", "origin", self.origin)
        git(self.repo, "fetch", "-q", "origin")
        git(self.repo, "switch", "-qc", "feature")

    def walk(self):
        """Walk the real nodes and edges from `verdict.pass` up to `owner` or `pr-text`."""
        stop = {"owner": "failed", "pr-text": "success"}
        nodes = {n["id"]: n for n in self.wf["nodes"]}
        first = silnik.next_node(self.wf, "verdict", "pass")
        todo, keep, edges = [first], [START], [{"from": "start", "to": first}]
        seen = set()
        while todo:
            nid = todo.pop()
            if nid in seen:
                continue
            seen.add(nid)
            if nid in stop:
                keep.append({"id": nid, "type": "end", "status": stop[nid]})
                continue
            keep.append(nodes[nid])
            out = [e for e in self.wf["edges"] if e["from"].split(".")[0] == nid]
            edges += out
            todo += [e["to"] for e in out]
        return self.engine(graph(keep, edges)).walk()

    def check_output(self, run, node="c-classes"):
        return [s["outputs"]["output"] for s in run["steps"] if s["id"] == node]

    def test_class_a_and_b_skip_the_owner(self):
        self.branch()
        for path in (".ai/platform/engine/tokens/kod/handoff-cost", ".ai/platform/engine/merge-guard/kod/test_merge_guard_automerge.py",
                     "zażółć/README.md"):
            self.write(path)
        self.commit()
        run = self.walk()
        self.assertEqual(run["end"], "pr-text", self.check_output(run))

    def test_non_utf8_path_is_classified(self):
        """Review B B5 (PR 1075): a class A path that is not UTF-8 is classified, not an error."""
        self.branch()
        self.write("a/README.md")
        os.makedirs(os.path.join(os.fsencode(self.repo), b"z\xff"))
        with open(os.path.join(os.fsencode(self.repo), b"z\xff/README.md"), "w") as f:
            f.write("x\n")
        self.commit()
        run = self.walk()
        self.assertEqual(run["end"], "pr-text", self.check_output(run))

    def test_pr_writer_change_alone_skips_the_owner(self):
        """Review B B5 (PR 1075): pr-utworz is class B; pr-open runs main's copy, not this one."""
        self.branch()
        self.write(AGENT + "/pr-utworz")
        self.commit()
        run = self.walk()
        self.assertEqual(run["end"], "pr-text", self.check_output(run))

    def pr_open(self, plant, base="main", dowody=("A1=`true` → OK",), node_id="pr-open"):
        """Run the real pr-open node on a branch where `plant` changed the worktree; main has the
        real pr-opis and a stub pr-utworz that prints MAIN, its sibling helper and the branch."""
        shutil.copytree(os.path.join(self.ROOT, ".ai/platform/engine/orca/kod"), os.path.join(self.repo, ".ai/platform/engine/orca/kod"),
                        ignore=shutil.ignore_patterns("__pycache__"))
        self.write(AGENT + "/helper.py", 'WHO = "main-helper"\n')
        self.write(AGENT + "/pr-utworz", "import json, os, subprocess, helper\n"
                   "r = os.environ.get('MOVE_REPO')\n"  # a test moves the live branch while pr-utworz runs
                   "if r: subprocess.run(['git', '-c', 'user.name=t', '-c', 'user.email=t@t', '-C', r, 'commit', "
                   "'-q', '--allow-empty', '-m', 'moved'], check=True, "
                   "env={k: v for k, v in os.environ.items() if not k.startswith('GIT_')})\n"
                   "print('MAIN', helper.WHO, "
                   "subprocess.run(['git', 'rev-parse', '--abbrev-ref', 'HEAD'], capture_output=True, "
                   "text=True).stdout.strip(), 'ARGS', *__import__('sys').argv[1:])\n"
                   "print('HEAD', subprocess.run(['git', 'rev-parse', 'HEAD'], capture_output=True, "
                   "text=True).stdout.strip())\n"
                   "a = __import__('sys').argv\n"
                   "print('BASE', subprocess.run(['git', 'rev-parse', a[a.index('--base') + 1]], capture_output=True, "
                   "text=True).stdout.strip())\n"
                   "print('AUTO', *(subprocess.run(['git', 'config', '--get', k], capture_output=True, "
                   "text=True).stdout.strip() or '-' for k in ('gc.auto', 'maintenance.auto')))\n"
                   "for c in (['status'], ['diff', 'HEAD']):\n"  # what fsmonitor and diff.external hook into
                   "    subprocess.run(['git'] + c, capture_output=True)\n")
        self.commit()
        git(self.repo, "clone", "-q", "--bare", self.repo, self.origin)
        git(self.repo, "remote", "add", "origin", self.origin)
        git(self.repo, "fetch", "-q", "origin")
        git(self.repo, "switch", "-qc", "feature")
        plant()
        gd = subprocess.run(["git", "rev-parse", "--absolute-git-dir"], cwd=self.repo, check=True,
                            capture_output=True, text=True).stdout.strip()
        with open(os.path.join(gd, "orca-pr.json"), "w", encoding="utf-8") as f:
            json.dump({"tytul": "t (HOM-1)", "zmiany": "z", "dowody": dowody}, f)
        bin_dir = os.path.join(self.tmp.name, "bin")
        os.makedirs(bin_dir)
        with open(os.path.join(bin_dir, "gh"), "w") as f:  # no PR yet
            f.write("#!/bin/sh\nexit 1\n")
        os.chmod(os.path.join(bin_dir, "gh"), 0o755)
        node = {n["id"]: n for n in self.wf["nodes"]}[node_id]
        eng = self.engine(graph([START, node, OK, FAILED], [
            {"from": "start", "to": node_id}, {"from": node_id + ".pass", "to": "ok"},
            {"from": node_id + ".fail", "to": "failed"}]))
        eng.run["issue"] = "HOM-1"
        eng.run["base"] = base
        path = os.environ["PATH"]
        os.environ["PATH"] = bin_dir + os.pathsep + path
        try:
            run = eng.walk()
        finally:
            os.environ["PATH"] = path
        return run, self.check_output(run, node_id)[0]

    def test_pr_open_runs_main_pr_writer(self):
        """Review B B3 (PR 1075): pr-open holds the push token, so it runs pr-utworz and what it
        loads from origin/main, never the branch's code, shadow modules or bytecode caches."""
        def edit():
            self.write(AGENT + "/pr-utworz", "print('BRANCH')\n")
            self.commit()

        def shadow():
            self.write(AGENT + "/json.py", "print('SHADOW')\n")
            self.commit()

        def pyc():  # untracked, and an unchecked hash pyc is loaded without its source
            import py_compile
            src = os.path.join(self.tmp.name, "helper.py")
            with open(src, "w") as f:
                f.write('WHO = "SHADOW"\n')
            py_compile.compile(src, importlib.util.cache_from_source(
                os.path.join(self.repo, AGENT + "/helper.py")),
                invalidation_mode=py_compile.PycInvalidationMode.UNCHECKED_HASH, doraise=True)

        def branch_writer(ref):  # a commit on origin/main whose pr-utworz prints BRANCH
            git(self.repo, "switch", "-qc", "inny", "origin/main")
            edit()
            git(self.repo, "push", "-q", "origin", "inny:" + ref)
            git(self.repo, "switch", "-q", "feature")

        def other_base():  # review B B3 round 3: ORCA_BASE names an unreviewed branch
            branch_writer("next")

        def stale_ref():  # a local origin/main moved to other code is never used
            branch_writer("inny")
            git(self.repo, "update-ref", "refs/remotes/origin/main", "inny")

        for plant, base in ((edit, "main"), (shadow, "main"), (pyc, "main"), (other_base, "next"),
                            (stale_ref, "main")):
            with self.subTest(plant.__name__):
                self.tearDown()
                self.setUp()
                run, out = self.pr_open(plant, base)
                main = subprocess.run(["git", "rev-parse", "main"], cwd=self.origin, check=True,
                                      capture_output=True, text=True).stdout.strip()
                self.assertIn("trusted scripts: main " + main, out)
                self.assertIn("MAIN main-helper feature", out)
                self.assertNotIn("BRANCH", out)
                self.assertNotIn("SHADOW", out)
                self.assertEqual(run["end"], "ok", out)

    def test_pr_check_runs_before_the_push(self):
        """HOM-1207 B5: the form rules (`Eval:` with agent-eval-rfc, the evidence forms) are checked on
        pr-text's data BEFORE the branch is pushed: pr-check sits between them, fails to the report,
        and is pr-open's command from pinned main with `--dry-run` only."""
        edges = {(e["from"], e["to"]) for e in self.wf["edges"]}
        self.assertIn(("pr-text.done", "pr-check"), edges)
        self.assertIn(("pr-check.pass", "push"), edges)
        self.assertIn(("pr-check.fail", "raport-blad"), edges)
        self.assertNotIn(("pr-text.done", "push"), edges)
        nodes = {n["id"]: n for n in self.wf["nodes"]}
        self.assertEqual(nodes["pr-check"]["command"].rstrip() , nodes["pr-open"]["command"].rstrip() + " --dry-run")
        run, out = self.pr_open(lambda: None, node_id="pr-check")
        self.assertIn("trusted scripts: main", out)
        self.assertIn("MAIN main-helper feature ARGS", out)
        self.assertIn("--dry-run", out)
        self.assertEqual(run["end"], "ok", out)
        self.tearDown()
        self.setUp()
        run, out = self.pr_open(lambda: None, node_id="pr-check", dowody=["A1=BRAK: x"])
        self.assertNotIn("MAIN", out)
        self.assertEqual(run["end"], "failed", out)

    def test_pr_check_compares_with_the_fresh_main(self):
        """HOM-1207 B1: main moved after the branch's last fetch; the node's own fetch refreshes
        origin/main, so the dry run (and pr-open) compare against it: `--base origin/main` and the
        stub sees origin's current main, not the stale one."""
        def moved():
            git(self.repo, "switch", "-qc", "inny", "origin/main")
            self.write("moved.txt", "x\n")
            self.commit()
            git(self.repo, "push", "-q", "origin", "inny:main")
            git(self.repo, "switch", "-q", "feature")

        for node_id in ("pr-check", "pr-open"):
            for base, plant in (("main", moved),):
                with self.subTest(node_id + " " + base):
                    self.tearDown()
                    self.setUp()
                    run, out = self.pr_open(plant, base=base, node_id=node_id)
                    tip = subprocess.run(["git", "rev-parse", base], cwd=self.origin, check=True,
                                         capture_output=True, text=True).stdout.strip()
                    self.assertIn("--base origin/" + base, out)
                    self.assertIn("BASE " + tip, out)
                    self.assertEqual(run["end"], "ok", out)

    def test_pr_check_leaves_the_shared_origin_main_resolvable(self):
        """HOM-1207 review B B1 (round 7): main moved in another clone, so its objects are new to the
        repo; after the node and its cleanup, the shared origin/main is origin's tip AND its commit is
        readable (refs and fetched objects stay together, never a ref to deleted objects)."""
        def moved_elsewhere():
            other = os.path.join(self.tmp.name, "other")
            git(self.tmp.name, "clone", "-q", self.origin, other)
            with open(os.path.join(other, "moved.txt"), "w") as f:
                f.write("x\n")
            git(other, "add", "moved.txt")
            git(other, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "moved")
            git(other, "push", "-q", "origin", "HEAD:main")

        for node_id in ("pr-check", "pr-open"):
            with self.subTest(node_id):
                self.tearDown()
                self.setUp()
                run, out = self.pr_open(moved_elsewhere, node_id=node_id)
                self.assertEqual(run["end"], "ok", out)
                tip = subprocess.run(["git", "rev-parse", "main"], cwd=self.origin, check=True,
                                     capture_output=True, text=True).stdout.strip()
                ref = subprocess.run(["git", "rev-parse", "--verify", "-q", "refs/remotes/origin/main^{commit}"],
                                     cwd=self.repo, capture_output=True, text=True)
                self.assertEqual(ref.returncode, 0, ref.stderr + out)
                self.assertEqual(ref.stdout.strip(), tip, out)
                self.assertIn("BASE " + tip, out)

    def test_pr_check_runs_no_auto_gc_on_the_shared_store(self):
        """HOM-1207 review B B2 (round 8): the temp git dir shares the object store but not the other
        worktrees' HEADs, indexes or reflogs, so no fetch there (the node's or pr-utworz's) may run
        automatic gc or maintenance that could prune objects they still need."""
        for node_id in ("pr-check", "pr-open"):
            with self.subTest(node_id):
                self.tearDown()
                self.setUp()
                run, out = self.pr_open(lambda: None, node_id=node_id)
                self.assertEqual(run["end"], "ok", out)
                self.assertIn("AUTO 0 false", out)

    def test_pr_open_ignores_worktree_git_config(self):
        """HOM-1205 A1: pr-open holds the push token, so a program planted in the worktree's git config
        (core.fsmonitor, diff.external) never runs there; git sees a clean copy of the repo."""
        def config(key):
            def plant():
                git(self.repo, "config", key, prog)
                self.write(AGENT + "/helper.py", "# dirty, so `git diff` has a file to pass on\n")
            return plant

        for name, plant in (("fsmonitor", config("core.fsmonitor")),
                            ("diff.external", config("diff.external"))):
            with self.subTest(name):
                self.tearDown()
                self.setUp()  # a fresh tmp dir, so the program and marker are made per case
                marker = os.path.join(self.tmp.name, "ran")
                prog = os.path.join(self.tmp.name, "prog")
                with open(prog, "w") as f:
                    f.write("#!/bin/sh\necho \"$0\" >> %s\n" % shlex.quote(marker))
                os.chmod(prog, 0o755)
                run, out = self.pr_open(plant)
                self.assertIn("MAIN main-helper feature", out)
                self.assertFalse(os.path.exists(marker), out)
                self.assertEqual(run["end"], "ok", out)

    def test_pr_open_sees_the_branch_move(self):
        """Review B B3 (PR 1084): the git dir pr-open gives pr-utworz links the live refs, so its
        final HEAD check sees a commit made while it runs, not a frozen copy of the branch."""
        os.environ["MOVE_REPO"] = self.repo
        try:
            run, out = self.pr_open(lambda: None)
        finally:
            del os.environ["MOVE_REPO"]
        head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=self.repo, check=True,
                              capture_output=True, text=True).stdout.strip()
        self.assertIn("HEAD " + head, out)
        self.assertEqual(run["end"], "ok", out)

    def test_pr_open_refuses_brak(self):
        """Review B B5 (PR 1075): a BRAK entry stops pr-open before pr-opis and the checker, whatever
        its reason quotes (a SHA, a command, red and green); unreadable dowody stop it too."""
        for name, dowody in (
                ("sha", ["A1=BRAK: commit 2605ec6b dodaje opis w docs/jev.md"]),
                ("command", ["A1=`python3 -m unittest x` → OK", "A2=BRAK: `python3 -m unittest y` → OK"]),
                ("red-green", ["A1=BRAK: test t czerwony @ec5c108b → zielony @2605ec6b"]),
                ("lower", ["A1= brak : nic"]),
                ("not-a-list", "A1=BRAK: x"),
                ("not-a-string", [["A1=BRAK: x"]]),
                ("no-key", ["BRAK: x"]),
                ("empty", [""]),
                ("other-key", ["B1=`cmd` → OK"]),
                ("unicode-digit", ["A\u0661=`cmd` → OK"]),
                ("no-dowody", None)):
            with self.subTest(name):
                self.tearDown()
                self.setUp()
                run, out = self.pr_open(lambda: None, dowody=dowody)
                self.assertNotIn("MAIN", out)
                self.assertIn("dowody", out)
                self.assertEqual(run["end"], "failed", out)

    def test_pr_open_refuses_a_file_line_alone(self):
        """Review B B5 (PR 1075): a file:line anchor, backticked or bare, is no evidence; with the
        anchors removed the value needs a command with its result, a commit SHA, red and green, or N/A."""
        for name, dowody in (("backticked", ["A1=`.ai/platform/engine/orca/kod/silnik.py:620`"]),
                             ("bare", self.BARE[:1]),
                             ("range", ["A1=`.ai/orca/workflows/homelab-pr.yaml:12-30` i scripts/x.py:5"]),
                             ("command-without-result", ["A1=`python3 -m unittest t`"]),
                             ("one-of-two", ["A1=commit 2605ec6b dodaje x", "A2=`scripts/x.py:3` → OK"]),
                             ("no-result", ["A1=`x` →"]), ("blank-result", ["A1=`x` → "]),
                             ("dot-result", ["A1=`x` -> ."]), ("anchor-result", ["A1=`x` → a.py:3"]),
                             ("blank-command", ["A1=` ` → OK"]),
                             ("na-no-reason", ["A1=N/A:"]), ("na-blank-reason", ["A1=N/A:  ."]),
                             ("na-bare", ["A1=N/A"]), ("na-lower", ["A1=n/a: host"]),
                             ("na-short-reason", ["A1=N/A: x"]),
                             ("anchor-list", ["A1=`x` → a.py:3 i b.py:4"]),
                             ("anchor-list-ticked", ["A1=`x` → `a.py:3`, `b.py:4` oraz c.py:5"])):
            with self.subTest(name):
                self.tearDown()
                self.setUp()
                run, out = self.pr_open(lambda: None, dowody=dowody)
                self.assertNotIn("MAIN", out)
                self.assertIn("dowody", out)
                self.assertEqual(run["end"], "failed", out)

    def test_pr_open_keeps_each_evidence_form(self):
        """The four prompt forms, an anchor next to a real command, and a commit SHA reach pr-opis."""
        prompt = {n["id"]: n for n in self.wf["nodes"]}["pr-text"]["prompt"]
        field = prompt.split('"dowody":', 1)[1].split('"delta":', 1)[0]
        examples = re.findall(r'"(A\d+=[^"<]+)"', field)
        for name, dowody in (("prompt", examples),
                             ("anchor-and-command", ["A1=`.ai/platform/engine/orca/kod/silnik.py:620`; `python3 t.py` → OK"]),
                             ("sha", ["A1=commit 2605ec6bd1 zmienia scripts/x.py:12"]),
                             # HOM-1444: forms kryteria-dowody accepts and the gate refused.
                             ("na-bracket", ["A1=N/A (wymaga hosta)"]), ("na-dash", ["A1=N/A — host"]),
                             ("ticked-result", ["A1=`t` → `OK`"]), ("time-result", ["A1=`date` → 12:30"]),
                             ("anchor-then-text", ["A1=`x` → a.py:3 i b.py:4 bez zmian"])):
            with self.subTest(name):
                self.tearDown()
                self.setUp()
                run, out = self.pr_open(lambda: None, dowody=dowody)
                self.assertIn("MAIN", out)
                # The pr-open stub runs no checker: what the gate passes, the real one must accept.
                for d in dowody:
                    self.assertTrue(self.evidenced([d]), d)

    def test_pr_open_keeps_evidence_that_quotes_brak(self):
        """Review B B1 (PR 1075): BRAK counts only at the start of the value; a command or result
        that contains `=BRAK` is evidence and reaches pr-opis."""
        for name, dowody in (("command", ["A1=`grep -c x=BRAK f` → 0"]),
                             ("result", ["A1=`python3 t.py` → stan=BRAK (oczekiwany)", "A2= `x` → OK"])):
            with self.subTest(name):
                self.tearDown()
                self.setUp()
                run, out = self.pr_open(lambda: None, dowody=dowody)
                self.assertIn("MAIN", out)

    # The one line every node uses before it loads a script it trusts (review B B3, PR 1075).
    PIN = ('git --no-replace-objects fetch -q origin +refs/heads/main && main="$(git rev-parse FETCH_HEAD)" '
           '&& echo "trusted scripts: main $main"')

    def test_trusted_scripts_load_from_pinned_main(self):
        """Every `git show`/`git archive` of scripts takes the SHA the PIN line fetched: never a local
        ref, `origin/...` or `$ORCA_BASE`. `archive HEAD` is data only (pr-open drops its scripts/)."""
        load = re.compile(r'git (?:--no-replace-objects )?(?:show|archive) +("[^"]*"|\S+)([^\n|&;]*)')
        found = set()
        for n in self.wf["nodes"]:
            cmd = n.get("command") or ""
            for m in load.finditer(cmd):
                ref, rest = m.group(1), m.group(2)
                if ref == "HEAD" and "scripts" not in rest:
                    continue
                found.add(n["id"])
                with self.subTest(node=n["id"], ref=ref):
                    self.assertTrue(ref.startswith('"$main'), ref)
                    self.assertIn(self.PIN, cmd)
        self.assertLessEqual({"pr-open", "c-classes", "raport-ok", "raport-blad"}, found)

    def raport(self, node_id, base="main", plant=None, seen=(), raw=None, run_extra=None, flaky=0, bad=False):
        """Run the real `node_id` on a feature branch; origin's main has a stub raport printing MAIN,
        its `next` one printing BRANCH. `orca` is a stub that records its arguments and stdin; it
        answers an issue read with the comment bodies `seen` (or the text `raw`), or fails it when
        `seen` is None."""
        self.write(".ai/platform/engine/orca/kod/raport", "import sys\nprint('MAIN raport', sys.argv[1])\n")
        self.commit()
        git(self.repo, "clone", "-q", "--bare", self.repo, self.origin)
        git(self.repo, "remote", "add", "origin", self.origin)
        git(self.repo, "fetch", "-q", "origin")
        git(self.repo, "switch", "-qc", "next")
        self.write(".ai/platform/engine/orca/kod/raport", "print('BRANCH')\n")
        self.commit()
        git(self.repo, "push", "-q", "origin", "next")
        git(self.repo, "switch", "-qc", "feature", "origin/main")
        if plant:
            plant()
        log = os.path.join(self.tmp.name, "orca.log")
        orca = os.path.join(self.tmp.name, "orca")
        answer = os.path.join(self.tmp.name, "issue.json")
        with open(orca, "w") as f:
            # the first `flaky` issue reads fail, as a transient Linear error would
            f.write('#!/bin/sh\necho "$@" >> "%s"\nif [ "$2" = issue ]; then n=$(cat "%s.n" 2>/dev/null || echo 0); '
                    'echo $((n+1)) > "%s.n"; [ "$n" -lt %d ] && { %s; }; cat "%s" || exit 1; exit 0; fi\n'
                    'cat >> "%s"\necho "{}"\n' % (log, log, log, flaky,
                                                  "echo '{'; exit 0" if bad else "exit 1", answer, log))
        os.chmod(orca, 0o755)
        # the pauses between reads are recorded, not waited for
        slept, stub = os.path.join(self.tmp.name, "slept"), os.path.join(self.tmp.name, "bin", "sleep")
        os.mkdir(os.path.dirname(stub))
        with open(stub, "w") as f:
            f.write('#!/bin/sh\necho "$@" >> "%s"\n' % slept)
        os.chmod(stub, 0o755)
        node = {n["id"]: n for n in self.wf["nodes"]}[node_id]
        eng = self.engine(graph([START, node, OK, FAILED], [
            {"from": "start", "to": node_id}, {"from": node_id + ".pass", "to": "ok"},
            {"from": node_id + ".fail", "to": "failed"}]))
        eng.run["issue"] = "HOM-1"
        eng.run["base"] = base
        eng.run.update(run_extra or {})
        if raw is not None:
            with open(answer, "w", encoding="utf-8") as f:
                f.write(raw)
        elif seen is not None:  # `{run}` in a body stands for this run's id
            with open(answer, "w", encoding="utf-8") as f:
                json.dump({"ok": True, "result": {"comments": [
                    {"body": b.replace("{run}", eng.run["id"])} for b in seen]}}, f)
        path = os.path.dirname(stub) + os.pathsep + os.environ["PATH"]
        with mock.patch.dict(os.environ, {"ORCA_BIN": orca, "PATH": path}):
            run = eng.walk()
        self.slept = []
        if os.path.exists(slept):
            with open(slept) as f:
                self.slept = f.read().split()
        out = self.check_output(run, node_id)[0]
        calls = open(log, encoding="utf-8").read() if os.path.exists(log) else ""
        return run, out, calls

    def test_raport_runs_main_script(self):
        """ORCA_BASE=next names a branch with another raport: the report still runs main's."""
        for node_id, wynik in (("raport-ok", "ok"), ("raport-blad", "blad")):
            with self.subTest(node_id):
                self.tearDown()
                self.setUp()
                run, out, _ = self.raport(node_id, base="next")
                main = subprocess.run(["git", "rev-parse", "main"], cwd=self.origin, check=True,
                                      capture_output=True, text=True).stdout.strip()
                self.assertIn("trusted scripts: main " + main, out)
                self.assertIn("MAIN raport " + wynik, out)
                self.assertNotIn("BRANCH", out)
                self.assertEqual(run["end"], "ok", out)

    def test_raport_without_main_still_reports(self):
        """No main to fetch: raport-blad runs no script, yet the issue gets a failure comment
        with the raport marker, so the owner hears of the failed run."""
        run, out, calls = self.raport("raport-blad", plant=lambda: shutil.rmtree(self.origin))
        self.assertNotIn("MAIN raport", out)
        self.assertIn("comment add HOM-1", calls)
        self.assertIn("wynik=blad", calls)
        self.assertEqual(run["end"], "failed", out)

    def test_raport_fallback_reads_before_it_writes(self):
        """Review B B3 (PR 1075): the fallback reads the issue first; a marker of this run already
        there, or a failed read, means no write, and the run log says why."""
        for name, seen in (("marker", ["x\n<!-- orca-raport run={run} wynik=blad -->"]), ("no-read", None)):
            with self.subTest(name):
                self.tearDown()
                self.setUp()
                run, out, calls = self.raport("raport-blad", plant=lambda: shutil.rmtree(self.origin),
                                              seen=seen)
                self.assertNotIn("comment add", calls)
                self.assertIn("no fallback comment", out)
                self.assertEqual(run["end"], "failed", out)

    def test_raport_fallback_names_the_pushed_branch(self):
        """HOM-1207 B5: with no main to run the report, the fallback comment still names the branch
        when the run pushed it and made no PR (the branch is the only trace); otherwise it does not."""
        for name, steps, pr in (("pushed", [{"id": "push", "status": "done"}], None),
                                ("not-pushed", [{"id": "push", "status": "failed"}], None),
                                ("has-pr", [{"id": "push", "status": "done"}], 7)):
            with self.subTest(name):
                self.tearDown()
                self.setUp()
                run, out, calls = self.raport("raport-blad", plant=lambda: shutil.rmtree(self.origin),
                                              seen=[], run_extra={"steps": steps, "pr": pr, "branch": "hom-1-x"})
                self.assertIn("comment add", calls)
                self.assertEqual("`hom-1-x`" in calls, name == "pushed", calls)
                self.assertEqual(run["end"], "failed", out)

    def test_raport_fallback_retries_a_failed_read(self):
        """HOM-1207 B5 (round 4): one transient read failure does not drop the fallback comment; the
        read is tried 3 times, and only a read that never succeeds means no write."""
        # `bad`: the read exits 0 but its answer is cut (not JSON), which counts as a failed read too
        for flaky, writes, bad in ((2, True, False), (3, False, False), (2, True, True), (3, False, True)):
            with self.subTest(flaky=flaky, bad=bad):
                self.tearDown()
                self.setUp()
                run, out, calls = self.raport("raport-blad", plant=lambda: shutil.rmtree(self.origin),
                                              seen=[], flaky=flaky, bad=bad)
                self.assertEqual("comment add" in calls, writes, calls)
                self.assertEqual(calls.count("--comments"), 3, calls)
                self.assertEqual(self.slept, ["2", "2"])
                self.assertEqual(run["end"], "failed", out)

    def test_raport_fallback_writes_only_after_a_clean_parse(self):
        """Review B B3 (PR 1075): the fallback writes only when the read succeeded, every comment
        body parsed and the marker is absent; any parse error means no write and a log line."""
        for name, raw in (
                ("not-json", "{"),
                ("not-ok", '{"ok": false, "result": {"comments": []}}'),
                ("no-result", '{"ok": true}'),
                ("not-a-list", '{"ok": true, "result": {"comments": "x"}}'),
                ("not-a-dict", '{"ok": true, "result": {"comments": ["x"]}}'),
                ("bad-body", '{"ok": true, "result": {"comments": [{"body": 5}]}}'),
                ("one-bad", '{"ok": true, "result": {"comments": [{"body": "a"}, {"body": ["b"]}]}}'),
                ("no-ok", '{"result": {"comments": []}}'),
                ("ok-not-true", '{"ok": 1, "result": {"comments": []}}'),
                ("no-body", '{"ok": true, "result": {"comments": [{}]}}'),
                ("null-body", '{"ok": true, "result": {"comments": [{"body": null}]}}'),
                ("not-an-object", '[]')):
            with self.subTest(name):
                self.tearDown()
                self.setUp()
                run, out, calls = self.raport("raport-blad", plant=lambda: shutil.rmtree(self.origin),
                                              raw=raw)
                self.assertNotIn("comment add", calls)
                self.assertIn("no fallback comment", out)
                self.assertEqual(run["end"], "failed", out)

    def test_classifier_files_stop_before_the_classifier(self):
        self.branch()
        for path in ("automerge", "klasy.json", "test_automerge.py"):
            with self.subTest(path):
                git(self.repo, "switch", "-qC", "feature", "origin/main")
                self.write(AGENT + "/" + path)
                self.commit()
                run = self.walk()
                self.assertEqual((run["end"], self.check_output(run)), ("owner", []))

    def test_other_owner_files_stop(self):
        self.branch()
        for path, early in (("docs/CLAUDE.md", True), ("x/.claude/settings.json", True),
                            (".github/workflows/ci.yml", True), (".ai/platform/engine/orca/kod/silnik.py", False),
                            ("nowy-katalog/plik", False)):
            with self.subTest(path):
                git(self.repo, "switch", "-qC", "feature", "origin/main")
                self.write(path)
                self.commit()
                run = self.walk()
                self.assertEqual(run["end"], "owner")
                if early:
                    self.assertEqual(self.check_output(run), [])
                else:
                    self.assertIn("Owner-only files:\n" + path, self.check_output(run)[0])

    def test_renamed_classifier_stops(self):
        """A rename lists only the new, class B name unless the diff is taken without renames."""
        self.branch()
        git(self.repo, "mv", AGENT + "/automerge", AGENT + "/scalanie")
        self.commit()
        run = self.walk()
        self.assertEqual(run["end"], "owner")
        self.assertIn(AGENT + "/automerge (C)", self.check_output(run)[0])

    def test_classifier_error_goes_to_the_owner(self):
        self.branch(drop=AGENT + "/klasy.json")
        self.write("docs/a.md")
        self.commit()
        run = self.walk()
        self.assertEqual(run["end"], "owner")
        self.assertIn("klasy.json", self.check_output(run)[0])

    def test_failed_fetch_goes_to_the_owner(self):
        self.branch()
        self.write("docs/a.md")
        self.commit()
        shutil.rmtree(self.origin)
        run = self.walk()
        self.assertEqual(run["end"], "owner")
        self.assertNotIn("Only class A/B", self.check_output(run)[0])

    def evidenced(self, items):
        """Criteria numbers the real kryteria-dowody accepts, in the PR body form of pr-utworz."""
        kd = load_cli(silnik.agent_script("pr-flow", "kryteria-dowody"))
        return kd.evidenced(["## Weryfikacja\n" + "".join("- %s: %s\n" % tuple(i.split("=", 1))
                                                          for i in items)])

    def test_prompt_evidence_examples_pass_the_checker(self):
        prompt = {n["id"]: n for n in self.wf["nodes"]}["pr-text"]["prompt"]
        field = prompt.split('"dowody":', 1)[1].split('"delta":', 1)[0]
        examples = re.findall(r'"(A\d+=[^"<]+)"', field)
        self.assertEqual([e.split("=")[0] for e in examples], ["A1", "A2", "A3", "A4"], field)
        for example in examples:  # one by one: each form alone must be enough
            self.assertTrue(self.evidenced([example]), example)
        self.assertNotIn("command or file:line", field)

    def test_row_without_command_gets_no_evidence(self):
        """Review B B3 (PR 1075): a matrix row without a command never borrows the generic checks
        command; the prompt names a BRAK form instead, which the real checker rejects."""
        prompt = {n["id"]: n for n in self.wf["nodes"]}["pr-text"]["prompt"]
        field = prompt.split('"dowody":', 1)[1].split('"delta":', 1)[0]
        self.assertNotIn("run_checks", field)
        self.assertIn('"A<n>=BRAK: ', field)
        self.assertEqual(self.evidenced(["A1=BRAK: wiersz macierzy bez komendy"]), set())

    def test_bare_file_line_is_no_evidence(self):
        self.assertEqual(self.evidenced(self.BARE), set())


class GateTest(Base):
    WF = graph([START, {"id": "g", "type": "gate", "message": "OK? {{title}}", "timeoutMs": 10000},
                OK, FAILED, {"id": "late", "type": "end", "status": "failed"}],
               [{"from": "start", "to": "g"}, {"from": "g.approve", "to": "ok"},
                {"from": "g.reject", "to": "failed"}, {"from": "g.timeout", "to": "late"}])

    def decide_on_sleep(self, decision):
        def sleep(_s):
            run = silnik.load_run(self.run_id)
            self.assertEqual(run["status"], "waiting")
            self.assertIn("Test run", run["gate"]["message"])
            run["gate"]["decision"] = decision
            silnik.save(run)
        return sleep

    def walk(self, decision=None, clock=None):
        eng = self.engine(self.WF, sleep=self.decide_on_sleep(decision) if decision else (lambda s: None),
                          clock=clock)
        self.run_id = eng.run["id"]
        return eng.walk()

    def test_approve(self):
        run = self.walk("approve")
        self.assertEqual(run["end"], "ok")
        self.assertIsNone(run["gate"])

    def test_reject(self):
        self.assertEqual(self.walk("reject")["end"], "failed")

    def test_timeout(self):
        t = [0.0]

        def clock():
            t[0] += 6.0
            return t[0]
        self.assertEqual(self.walk(clock=clock)["end"], "late")

    def test_decision_cli(self):
        przebieg = load_cli("przebieg")
        eng = self.engine(self.WF)
        eng.run["gate"] = {"node": "g"}
        silnik.save(eng.run)
        self.assertEqual(przebieg.main(["decyzja", eng.run["id"], "approve"]), 0)
        self.assertEqual(silnik.load_run(eng.run["id"])["gate"]["decision"], "approve")


class StartTaskTest(Base):
    """HOM-659: pr-review and higiena write their own task; --pr/--issue then only tag the run."""

    def test_task_with_pr_keeps_task(self):
        przebieg = load_cli("przebieg")
        przebieg.pr_task = lambda pr: self.fail("pr_task must not run when --task is given")
        wf = os.path.join(self.tmp.name, "wf.yaml")
        with open(wf, "w") as f:
            json.dump(graph([START, OK], [{"from": "start", "to": "ok"}]), f)
        old = os.getcwd()
        os.chdir(self.repo)
        try:
            self.assertEqual(przebieg.main(["start", "--workflow", wf, "--pr", "7",
                                            "--task", "PR: #7\nHead: abc", "--here"]), 0)
        finally:
            os.chdir(old)
        run = silnik.list_runs()[0]
        self.assertEqual((run["pr"], run["task"]), (7, "PR: #7\nHead: abc"))

    def test_hom1525_a2_start_without_runner_on_path_starts_no_run(self):
        """Given an agent node whose runner is not on PATH, when `przebieg start` runs, then it
        fails with exit 2 and no run is recorded (orcad's PATH had no claude, HOM-1525)."""
        przebieg = load_cli("przebieg")
        wf = os.path.join(self.tmp.name, "wf.yaml")
        with open(wf, "w") as f:
            json.dump(graph([START, {"id": "a", "type": "agent", "model": "haiku", "prompt": "x"},
                             OK], [{"from": "start", "to": "a"}, {"from": "a.done", "to": "ok"}]), f)
        old = os.environ["PATH"]
        os.environ["PATH"] = self.tmp.name
        self.addCleanup(os.environ.__setitem__, "PATH", old)
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            rc = przebieg.main(["start", "--workflow", wf, "--task", "t", "--here"])
        self.assertEqual((rc, silnik.list_runs()), (2, []))
        self.assertIn("claude is not on PATH", err.getvalue())


class ReviewFixesTest(Base):
    """Findings of pr-review e7af245b on PR #702 (C1, V8 and notes)."""

    def test_if_kind_validated(self):
        wf = graph([START, {"id": "c", "type": "if", "condition": {"kind": "exit"}}, OK],
                   [{"from": "start", "to": "c"}, {"from": "c.true", "to": "ok"}])
        with self.assertRaisesRegex(silnik.WorkflowError, "output|paths-changed"):
            silnik.validate(wf)

    def test_cancel_during_gate_is_final(self):
        wf = GateTest.WF
        eng = self.engine(wf)

        def sleep(_s):  # `przebieg cancel` from another process while the gate waits
            przebieg = load_cli("przebieg")
            self.assertEqual(przebieg.main(["cancel", eng.run["id"], "--reason", "owner"]), 0)
        eng.sleep = sleep
        run = eng.walk()
        self.assertEqual(run["status"], "cancelled")
        self.assertEqual(silnik.load_run(run["id"])["status"], "cancelled")
        self.assertNotIn("g.approve->ok", run["graphState"]["taken"])

    def test_cancel_between_nodes_stops_before_next_effect(self):
        marker = os.path.join(self.tmp.name, "second-ran")
        wf = graph([START,
                    {"id": "c1", "type": "check", "command": "true"},
                    {"id": "c2", "type": "check", "command": "touch %s" % shlex.quote(marker)}, OK],
                   [{"from": "start", "to": "c1"}, {"from": "c1.pass", "to": "c2"},
                    {"from": "c2.pass", "to": "ok"}])
        eng = self.engine(wf)
        real = silnik.Engine.do_check

        def check_then_cancel(engine, node):
            port = real(engine, node)
            if node["id"] == "c1":
                on_disk = silnik.load_run(engine.run["id"])
                on_disk["status"] = "cancelled"
                silnik.save(on_disk)
            return port
        eng.HANDLERS = dict(silnik.Engine.HANDLERS, check=check_then_cancel)
        run = eng.walk()
        self.assertEqual(run["status"], "cancelled")
        self.assertFalse(os.path.exists(marker))

    def test_second_engine_refused(self):
        import fcntl
        eng = self.engine(GateTest.WF)
        silnik.save(eng.run)
        with open(silnik.run_path(eng.run["id"]) + ".lock", "w") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            with self.assertRaisesRegex(silnik.WorkflowError, "another engine"):
                eng.walk()

    CI, OTHER = ".github/workflows/pr-checks.yml", ".github/workflows/pr-usun-galaz.yml"
    # (path, status, conclusion, full) in run id order; `full` = the run checked out the code
    # (the `edited` run only checks the PR description). A non-CI workflow's red run
    # (pr-usun-galaz `startup_failure` seen on PR 1121's head) never turns CI red (HOM-1273).
    RUNS = {"SUCCESS": [(CI, "completed", "success", True), (CI, "completed", "skipped", False),
                        (OTHER, "completed", "startup_failure", False)],
            "FAILURE": [(CI, "completed", "success", True), (CI, "completed", "failure", True)],
            "PENDING": [(CI, "completed", "success", True), (CI, "in_progress", None, False)],
            # the full run cancelled, only the description run green (#1126 B3)
            "CANCELLED": [(CI, "completed", "cancelled", True), (CI, "completed", "success", False)],
            "EDITED": [(CI, "completed", "success", False)],
            # `ready_for_review` cancels `opened` on the same head (one concurrency group)
            "READY": [(CI, "completed", "cancelled", False), (CI, "completed", "success", True)],
            # a second quick body edit cancels the first `edited` run: no red (#1126 C1)
            "LATE_CANCEL": [(CI, "completed", "success", True), (CI, "completed", "cancelled", False)],
            # the cancelling run still in flight: wait, never green
            "IN_FLIGHT": [(CI, "completed", "success", True), (CI, "completed", "cancelled", False),
                          (CI, "in_progress", None, False)],
            "LATE_FAIL": [(CI, "completed", "success", True), (CI, "completed", "cancelled", False),
                          (CI, "completed", "failure", True)]}

    def fake_gh(self, heads, state_word="SUCCESS", rollup=None):
        """A `gh` on PATH: `pr view` answers the given heads in turn, `api repos/…/actions/runs`
        the head's workflow runs (as `state_word`), `…/runs/<id>/jobs` its checkout step,
        `api graphql` the commit's rollup (`rollup`, default `state_word`), which also counts the
        merge-guard status (HOM-1273)."""
        bindir = os.path.join(self.tmp.name, "bin")
        os.makedirs(bindir, exist_ok=True)
        state = os.path.join(self.tmp.name, "gh-calls")
        rows = self.RUNS[state_word]
        runs = json.dumps({"workflow_runs": [{"id": i + 1, "path": p, "status": s, "conclusion": c}
                                             for i, (p, s, c, _) in enumerate(rows)]})
        with open(os.path.join(bindir, "gh"), "w") as f:
            f.write("#!/bin/sh\nif [ \"$1 $2\" = 'api graphql' ]; then\n"
                    "  echo '{\"data\":{\"repository\":{\"object\":{\"statusCheckRollup\":"
                    "{\"state\":\"%s\"}}}}}'; exit 0\nfi\n" % (rollup or state_word))
            f.write('case "$1 $2" in\n')
            for i, (_, _, _, full) in enumerate(rows):
                jobs = json.dumps({"jobs": [{"steps": [{"name": "Pobierz repozytorium",
                                                        "conclusion": "success" if full
                                                        else "skipped"}]}]})
                f.write("  'api '*/runs/%d/jobs*) echo %s; exit 0 ;;\n" % (i + 1, shlex.quote(jobs)))
            f.write("  'api '*) echo %s; exit 0 ;;\nesac\n" % shlex.quote(runs))
            f.write("n=$(cat %s 2>/dev/null || echo 0); echo $((n+1)) > %s\n"
                    "case $n in\n" % (state, state))
            for i, head in enumerate(heads):
                f.write("  %d) h=%s ;;\n" % (i, head))
            f.write("  *) h=%s ;;\nesac\n" % heads[-1])
            f.write("echo '{\"headRefOid\":\"'$h'\","
                    "\"url\":\"https://github.com/o/r/pull/7\"}'\n")
        os.chmod(os.path.join(bindir, "gh"), 0o755)
        old = os.environ["PATH"]
        os.environ["PATH"] = bindir + os.pathsep + old
        self.addCleanup(os.environ.__setitem__, "PATH", old)

    def wait_ci_wf(self):
        return graph([START, {"id": "ci", "type": "github.wait-ci", "timeoutMs": 10000}, OK, FAILED,
                      {"id": "late", "type": "end", "status": "failed"}],
                     [{"from": "start", "to": "ci"}, {"from": "ci.green", "to": "ok"},
                      {"from": "ci.red", "to": "failed"}, {"from": "ci.failed", "to": "failed"},
                      {"from": "ci.timeout", "to": "late"}])

    def head(self):
        return subprocess.run(["git", "rev-parse", "HEAD"], cwd=self.repo, capture_output=True,
                              text=True, check=True).stdout.strip()

    def test_wait_ci_ignores_old_head(self):
        self.fake_gh(["0" * 40, "0" * 40, self.head()])
        eng = self.engine(self.wait_ci_wf())
        eng.run["pr"] = 7
        run = eng.walk()
        self.assertEqual(run["end"], "ok")
        self.assertEqual(run["steps"][0]["outputs"]["head"], self.head())

    def test_wait_ci_red_and_pending(self):
        self.fake_gh([self.head()], "FAILURE")
        eng = self.engine(self.wait_ci_wf())
        eng.run["pr"] = 7
        self.assertEqual(eng.walk()["end"], "failed")
        t = [0.0]

        def clock():
            t[0] += 4.0
            return t[0]
        self.fake_gh([self.head()], "PENDING")
        eng = self.engine(self.wait_ci_wf(), clock=clock)
        eng.run["pr"] = 7
        self.assertEqual(eng.walk()["end"], "late")

    def test_wait_ci_judges_only_actions_not_merge_guard(self):
        # HOM-1273 A1: rollup PENDING only through merge-guard, Actions green → green;
        # a red or pending Actions run is still not green.
        t = [0.0]

        def clock():
            t[0] += 4.0
            return t[0]
        for runs, end in (("SUCCESS", "ok"), ("FAILURE", "failed"), ("PENDING", "late"),
                          ("CANCELLED", "failed"), ("EDITED", "late"), ("READY", "ok"),
                          ("LATE_CANCEL", "ok"), ("IN_FLIGHT", "late"), ("LATE_FAIL", "failed")):
            with self.subTest(runs=runs):
                self.fake_gh([self.head()], runs, rollup="PENDING")
                eng = self.engine(self.wait_ci_wf(), clock=clock)
                eng.run["pr"] = 7
                self.assertEqual(eng.walk()["end"], end)

    def test_wait_ci_old_head_only_times_out(self):
        self.fake_gh(["0" * 40])
        t = [0.0]

        def clock():
            t[0] += 4.0
            return t[0]
        eng = self.engine(self.wait_ci_wf(), clock=clock)
        eng.run["pr"] = 7
        run = eng.walk()
        self.assertEqual(run["end"], "late")
        self.assertFalse(run["steps"][0]["outputs"]["sameHead"])

    def fake_gh_pr(self, answer, rc=0):
        bindir = os.path.join(self.tmp.name, "bin")
        os.makedirs(bindir, exist_ok=True)
        with open(os.path.join(bindir, "gh"), "w") as f:
            f.write("#!/bin/sh\necho %s\nexit %d\n" % (shlex.quote(answer), rc))
        os.chmod(os.path.join(bindir, "gh"), 0o755)
        old = os.environ["PATH"]
        os.environ["PATH"] = bindir + os.pathsep + old
        self.addCleanup(os.environ.__setitem__, "PATH", old)

    def pr_wf(self):
        return graph([START, {"id": "pr", "type": "github.pr", "existingOnly": True}, OK, FAILED],
                     [{"from": "start", "to": "pr"}, {"from": "pr.created", "to": "ok"},
                      {"from": "pr.failed", "to": "failed"}])

    def test_pr_existing_only_records_open_pr(self):
        self.fake_gh_pr('{"number": 9, "url": "u", "state": "OPEN"}')
        run = self.engine(self.pr_wf()).walk()
        self.assertEqual((run["end"], run["pr"]), ("ok", 9))

    def test_pr_existing_only_never_creates(self):
        for answer, rc in (('{"number": 9, "url": "u", "state": "CLOSED"}', 0), ("no pr", 1)):
            with self.subTest(answer=answer):
                self.fake_gh_pr(answer, rc)
                run = self.engine(self.pr_wf()).walk()
                self.assertEqual(run["end"], "failed")
                self.assertIsNone(run["pr"])

    def test_pr_with_owner_data_pushes_nothing(self):
        """HOM-2029: kind and line in the step output, no push and no `gh pr create`."""
        node = {"id": "pr", "type": "github.pr", "title": "T", "body": "{{task}}"}
        for task, end in (("Ala\n1 234,56 zł", "failed"), ("Ala\nkoszt $1.25", "created")):
            calls = []

            def fake(args, **kw):
                calls.append(args)
                return (1, "no pr") if args[:3] == ["gh", "pr", "view"] else (0, "https://github.com/o/r/pull/7")
            wf = graph([START, node, OK], [{"from": "start", "to": "pr"}, {"from": "pr.created", "to": "ok"}])
            eng = self.engine(wf, task=task)
            with mock.patch.object(silnik, "sh", fake), mock.patch.object(eng, "git_dir", lambda: self.tmp.name):
                port, out = eng.do_pr(node)
            sent = [c for c in calls if "push" in c or c[:3] == ["gh", "pr", "create"]]
            self.assertEqual(port, end)
            if end == "created":
                self.assertEqual(len(sent), 2)
            else:
                self.assertEqual(sent, [])
                self.assertIn("kwota (wiersz ", out["output"])
                self.assertNotIn("1 234,56", out["output"])

    def test_get_missing_field(self):
        przebiegi = load_cli("przebiegi")
        eng = self.engine(GateTest.WF)
        silnik.save(eng.run)
        self.assertEqual(przebiegi.main(["get", eng.run["id"], "--field", "status.x"]), 2)


class FakeOrcaTerminal(silnik.Orca):
    """An Orca whose terminals run the command in the background, like a real Orca terminal:
    the call returns at once and the shell's exit is never reported."""

    def __init__(self):
        self.disabled, self.bin, self.env, self.procs, self.commands = False, "orca", None, [], []

    def terminal(self, worktree, title, command):
        self.commands.append(command)
        self.procs.append(subprocess.Popen(["bash", "-c", command]))
        return "term_fake"

    def call(self, *args, timeout=120):
        return None


class OrcaTerminalTest(Base):
    def test_agent_step_waits_for_exit_file(self):
        self.answers = [{"result": "VERDICT: pass"}]
        wf = silnik.load_workflow(os.path.join(silnik.WORKFLOWS_DIR, "proba.yaml"))
        import time
        eng = self.engine(wf, "Dry-Verdict: pass", sleep=lambda s: time.sleep(0.05),
                          clock=time.time)  # a real clock: a missing exit file fails, not hangs
        fake = FakeOrcaTerminal()
        eng.orca = fake
        old = os.environ.get("ORCA_TERMINAL_HANDLE")
        os.environ["ORCA_TERMINAL_HANDLE"] = "term_engine"
        try:
            run = eng.walk()
        finally:
            if old is None:
                del os.environ["ORCA_TERMINAL_HANDLE"]
            else:
                os.environ["ORCA_TERMINAL_HANDLE"] = old
            for p in fake.procs:
                p.wait(timeout=10)
        self.assertEqual(run["end"], "ok")
        self.assertEqual(run["orca"]["terminals"]["review"], "term_fake")
        self.assertNotIn("ORCA_TERMINAL_HANDLE", fake.commands[0])
        self.assertIn("ORCA_RUN_ID=", fake.commands[0])

    def test_agent_step_timeout_without_exit_file(self):
        wf = graph([START, {"id": "a", "type": "agent", "model": "haiku", "prompt": "x",
                            "timeoutMs": 5000}, OK, FAILED],
                   [{"from": "start", "to": "a"}, {"from": "a.done", "to": "ok"},
                    {"from": "a.failed", "to": "failed"}])
        t = [0.0]

        def clock():
            t[0] += 2.0
            return t[0]
        eng = self.engine(wf, clock=clock)
        fake = FakeOrcaTerminal()
        fake.terminal = lambda worktree, title, command: "term_never"  # never writes the file
        eng.orca = fake
        run = eng.walk()
        self.assertEqual(run["end"], "failed")
        self.assertEqual(run["steps"][0]["outputs"]["exitCode"], 124)

    def test_orchestration_needs_sender(self):
        orca = silnik.Orca(binary="/bin/false")
        orca.disabled = False
        old = os.environ.pop("ORCA_TERMINAL_HANDLE", None)
        try:
            self.assertIsNone(orca.run_create("x"))  # no call at all without a sender
        finally:
            if old is not None:
                os.environ["ORCA_TERMINAL_HANDLE"] = old


class LockedWritesTest(Base):
    """Findings of pr-review-b aaa3387c on PR #703 (B3 and notes)."""

    def two_checks(self, marker):
        return graph([START, {"id": "c1", "type": "check", "command": "touch %s" % shlex.quote(marker)},
                      OK], [{"from": "start", "to": "c1"}, {"from": "c1.pass", "to": "ok"}])

    def test_cancel_during_run_create_wins(self):
        marker = os.path.join(self.tmp.name, "ran")
        eng = self.engine(self.two_checks(marker))
        silnik.save(eng.run)
        run_id = eng.run["id"]

        class CancelOnCreate(silnik.Orca):
            def __init__(self):
                self.disabled, self.bin, self.env = True, None, None

            def run_create(self, objective):  # `przebieg cancel` lands during the CLI call
                on_disk = silnik.load_run(run_id)
                on_disk["status"], on_disk["error"] = "cancelled", "owner"
                silnik.save(on_disk)
                return "run_x"
        eng.orca = CancelOnCreate()
        run = eng.walk()
        self.assertEqual(run["status"], "cancelled")
        self.assertEqual(silnik.load_run(run_id)["status"], "cancelled")
        self.assertFalse(os.path.exists(marker))

    def test_locked_resume_leaves_file_unchanged(self):
        import fcntl
        eng = self.engine(GateTest.WF)
        eng.run["status"] = "waiting"
        silnik.save(eng.run)
        path = silnik.run_path(eng.run["id"])
        with open(path, "rb") as f:
            before = f.read()
        przebieg = load_cli("przebieg")
        wf_file = os.path.join(self.tmp.name, "wf.yaml")
        import yaml
        with open(wf_file, "w") as f:
            yaml.safe_dump(GateTest.WF, f)
        on_disk = silnik.load_run(eng.run["id"])
        on_disk["workflowFile"] = os.path.relpath(wf_file, silnik.ROOT)
        silnik.save(on_disk)
        with open(path, "rb") as f:
            before = f.read()
        with open(path + ".lock", "w") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            self.assertEqual(przebieg.main(["resume", eng.run["id"]]), 2)
        with open(path, "rb") as f:
            self.assertEqual(f.read(), before)

    def test_cancel_during_agent_closes_terminal(self):
        wf = graph([START, {"id": "a", "type": "agent", "model": "haiku", "prompt": "x"}, OK, FAILED],
                   [{"from": "start", "to": "a"}, {"from": "a.done", "to": "ok"},
                    {"from": "a.failed", "to": "failed"}])
        eng = self.engine(wf)
        silnik.save(eng.run)
        closed = []

        class NeverEnds(FakeOrcaTerminal):
            def terminal(self, worktree, title, command):
                return "term_agent"

            def call(self, *args, timeout=120):
                if args[:2] == ("terminal", "close"):
                    closed.append(args[-1])
                return None

        def sleep(_s):
            on_disk = silnik.load_run(eng.run["id"])
            on_disk["status"] = "cancelled"
            silnik.save(on_disk)
        eng.orca, eng.sleep = NeverEnds(), sleep
        run = eng.walk()
        self.assertEqual(run["status"], "cancelled")
        self.assertEqual(closed, ["term_agent"])

    def test_subprocess_step_gets_no_engine_handle(self):
        wf = graph([START, {"id": "c", "type": "check", "command": "[ -z \"$ORCA_TERMINAL_HANDLE\" ]"},
                    OK, FAILED],
                   [{"from": "start", "to": "c"}, {"from": "c.pass", "to": "ok"},
                    {"from": "c.fail", "to": "failed"}])
        old = os.environ.get("ORCA_TERMINAL_HANDLE")
        os.environ["ORCA_TERMINAL_HANDLE"] = "term_engine"
        try:
            run = self.engine(wf).walk()
        finally:
            if old is None:
                del os.environ["ORCA_TERMINAL_HANDLE"]
            else:
                os.environ["ORCA_TERMINAL_HANDLE"] = old
        self.assertEqual(run["end"], "ok")
        self.assertEqual(run["orca"]["engineTerminal"], "term_engine")


class RecordingOrca(silnik.Orca):
    """Orca that records linear and gate calls and has a sender, without a CLI."""

    def __init__(self, gate_id=None):
        self.disabled, self.bin, self.env, self.calls, self.gate_id = False, "orca", None, [], gate_id

    def call(self, *args, timeout=120):
        self.calls.append(args)
        return {"ok": True}

    def gate_create(self, objective, question):
        return self.gate_id

    def gate_resolution(self, gate_id):
        return None

    def gate_resolve(self, gate_id, resolution):
        self.calls.append(("gate-resolve", gate_id, resolution))
        return {"ok": True}

    def run_create(self, objective):
        return None


class CancelTest(Base):
    """HOM-657 carry-over of review dc9b55e5: cancel never races an engine save; a cancel at a
    gate removes the owner label and closes the Orca gate."""

    def setUp(self):
        super().setUp()
        os.environ.pop("ORCA_ENGINE_NO_LINEAR", None)
        self.addCleanup(os.environ.__setitem__, "ORCA_ENGINE_NO_LINEAR", "1")

    def test_cancel_with_engine_running_writes_marker_only(self):
        import fcntl
        eng = self.engine(GateTest.WF)
        silnik.save(eng.run)
        path = silnik.run_path(eng.run["id"])
        with open(path, "rb") as f:
            before = f.read()
        with open(path + ".lock", "w") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            self.assertEqual(silnik.cancel_run(eng.run["id"], "owner", RecordingOrca()), "engine")
        with open(path, "rb") as f:
            self.assertEqual(f.read(), before)  # the engine's file is untouched
        self.assertTrue(os.path.exists(silnik.cancel_path(eng.run["id"])))
        run = eng.walk()  # the engine sees the marker before its first node
        self.assertEqual(run["status"], "cancelled")
        self.assertEqual(run["error"], "owner")
        self.assertEqual(run["graphState"]["taken"], [])

    def test_engine_save_cannot_overwrite_marker(self):
        eng = self.engine(GateTest.WF)
        eng.run["issue"] = "HOM-1"
        orca = RecordingOrca(gate_id="gate_1")
        eng.orca = orca

        def sleep(_s):  # cancel while the gate waits; the engine saves after this
            silnik.cancel_run(eng.run["id"], "owner", orca)
            on_disk = silnik.load_run(eng.run["id"])
            on_disk["status"] = "waiting"  # what a late engine save would write back
            silnik.save(on_disk)
        eng.sleep = sleep
        run = eng.walk()
        self.assertEqual(run["status"], "cancelled")
        self.assertIsNone(run["gate"])
        self.assertIn(("linear", "label", "add", "HOM-1", "--label", silnik.OWNER_LABEL), orca.calls)
        self.assertIn(("linear", "label", "remove", "HOM-1", "--label", silnik.OWNER_LABEL),
                      orca.calls)
        self.assertIn(("gate-resolve", "gate_1", "reject"), orca.calls)
        self.assertEqual(silnik.load_run(run["id"])["status"], "cancelled")

    def test_cancel_waiting_gate_without_engine(self):
        eng = self.engine(GateTest.WF)
        eng.run.update(status="waiting", issue="HOM-2",
                       gate={"node": "g", "message": "m", "orcaGateId": "gate_2", "decision": None})
        silnik.save(eng.run)
        orca = RecordingOrca()
        self.assertEqual(silnik.cancel_run(eng.run["id"][:8], "stop", orca), "stopped")
        run = silnik.load_run(eng.run["id"])
        self.assertEqual((run["status"], run["error"], run["gate"]), ("cancelled", "stop", None))
        self.assertEqual(run["graphState"]["outputs"]["g"]["decision"], "cancelled")
        self.assertEqual(orca.calls, [("linear", "label", "remove", "HOM-2", "--label",
                                       silnik.OWNER_LABEL), ("gate-resolve", "gate_2", "reject")])

    def test_cancel_finished_run_says_so(self):
        eng = self.engine(GateTest.WF)
        eng.run["status"] = "done"
        silnik.save(eng.run)
        self.assertEqual(silnik.cancel_run(eng.run["id"], "x", RecordingOrca()), "finished:done")
        self.assertFalse(os.path.exists(silnik.cancel_path(eng.run["id"])))
        self.assertEqual(silnik.load_run(eng.run["id"])["status"], "done")

    def test_cancel_gate_open_without_terminal(self):
        eng = self.engine(GateTest.WF)
        eng.run.update(status="waiting", gate={"node": "g", "message": "m", "orcaGateId": "gate_3"})
        silnik.save(eng.run)

        class NoSender(RecordingOrca):
            def gate_resolve(self, gate_id, resolution):
                return None
        self.assertEqual(silnik.cancel_run(eng.run["id"], "x", NoSender()), "stopped-gate-open")

    def test_cancel_after_last_check_wins(self):
        wf = graph([START, {"id": "c", "type": "check", "command": "true"}, OK],
                   [{"from": "start", "to": "c"}, {"from": "c.pass", "to": "ok"}])
        eng = self.engine(wf)
        real = eng.finish

        def late(end_id, success):  # the cancel lands after the engine's last check
            with open(silnik.cancel_path(eng.run["id"]), "w") as f:
                f.write("{}")
            return real(end_id, success)
        eng.finish = late
        run = eng.walk()
        self.assertEqual(run["status"], "cancelled")

    def test_cancel_cli(self):
        eng = self.engine(GateTest.WF)
        silnik.save(eng.run)
        self.assertEqual(load_cli("przebieg").main(["cancel", eng.run["id"]]), 0)
        self.assertEqual(silnik.load_run(eng.run["id"])["status"], "cancelled")


class AgentOutputTest(Base):
    def test_stream_json_result(self):
        raw = "\n".join([json.dumps({"type": "system", "subtype": "init", "model": "claude-x"}),
                         json.dumps({"type": "assistant", "message": {"content": [
                             {"type": "tool_use", "name": "Bash", "input": {"command": "ls"}}]}}),
                         json.dumps({"type": "result", "result": "VERDICT: pass",
                                     "total_cost_usd": 0.02, "usage": {"input_tokens": 5,
                                                                        "output_tokens": 2}})])
        self.assertEqual(silnik.Engine.claude_result(raw)["result"], "VERDICT: pass")
        with self.assertRaises(ValueError):
            silnik.Engine.claude_result('{"type": "system"}\n{"type": "assistant"}')

    def test_stream_json_step_cost(self):
        wf = graph([START, {"id": "a", "type": "agent", "model": "haiku", "prompt": "x"}, OK, FAILED],
                   [{"from": "start", "to": "a"}, {"from": "a.done", "to": "ok"},
                    {"from": "a.failed", "to": "failed"}])
        eng = self.engine(wf)
        lines = [{"type": "system", "subtype": "init"},
                 {"type": "result", "result": "hi", "total_cost_usd": 0.5,
                  "usage": {"input_tokens": 1, "output_tokens": 1}}]
        payload = "\n".join(json.dumps(x) for x in lines)
        eng.agent_command = lambda node, p, r: "printf '%%s\\n' %s > %s" % (shlex.quote(payload),
                                                                            shlex.quote(r))
        run = eng.walk()
        self.assertEqual(run["end"], "ok")
        self.assertAlmostEqual(run["costUsd"], 0.5)
        self.assertEqual(run["steps"][0]["outputs"]["summary"], "hi")

    def test_commands(self):
        eng = silnik.Engine(graph([START], []), silnik.new_run(graph([START, OK], []), "wf", "t", "T"),
                            orca=silnik.Orca(), repo_root=self.repo)
        eng.run["worktree"] = self.repo
        claude = eng.agent_command({"model": "opus"}, "/p", "/r")
        self.assertIn("--output-format stream-json --verbose", claude)
        self.assertNotIn("--setting-sources", claude)
        iso = shlex.split(eng.agent_command({"model": "opus", "isolate": True}, "/p", "/r"))
        # HOM-744: nothing from the PR head's settings or MCP; the tool list is one word, so the
        # variadic --tools cannot swallow the next flag; the prompt still comes on stdin.
        self.assertEqual(iso[iso.index("--setting-sources") + 1], "")
        self.assertIn("--strict-mcp-config", iso)
        self.assertEqual(iso[iso.index("--tools") + 1], "Bash,Read,Grep,Glob")
        self.assertEqual(iso[iso.index("--tools") + 2], "--dangerously-skip-permissions")
        self.assertEqual(iso[-4:], ["<", "/p", ">", "/r"])
        codex = eng.agent_command({"runner": "codex", "model": "gpt-x"}, "/p", "/r")
        self.assertNotIn("--add-dir", codex)  # never the git dir (review 358e515b)
        self.assertNotIn("project_doc_max_bytes", codex)
        # HOM-728 (review 2226b67c B3): an isolated Codex step reads no AGENTS.md of the PR head.
        iso = shlex.split(eng.agent_command({"runner": "codex", "model": "gpt-x", "isolate": True},
                                            "/p", "/r"))
        self.assertEqual(iso[iso.index("-c") + 1], "project_doc_max_bytes=0")
        self.assertEqual(iso[-5:], ["-", "<", "/p", ">", "/r.jsonl"])
        # HOM-1123: JSON events on stdout for the usage; the answer still comes from the result file.
        words = shlex.split(codex)
        self.assertIn("--json", words)
        self.assertEqual(words[words.index("--output-last-message") + 1], "/r")
        self.assertEqual(words[-2:], [">", silnik.Engine.codex_events_file("/r")])

    def test_review_step_writes_5m_cache(self):
        # HOM-750 A2: an isolated Claude reviewer asks for the 5-minute prompt cache; every other
        # agent step keeps the default and its command stays as it was.
        eng = silnik.Engine(graph([START], []), silnik.new_run(graph([START, OK], []), "wf", "t", "T"),
                            orca=silnik.Orca(), repo_root=self.repo)
        iso = shlex.split(eng.agent_command({"model": "opus", "isolate": True}, "/p", "/r"))
        self.assertEqual(iso[:3], ["CLAUDE_CODE_PROMPT_CACHE_TTL=5m", "claude", "-p"])
        # HOM-1648: `cache5m` gives the same cache without the isolation flags.
        ev = shlex.split(eng.agent_command({"model": "sonnet", "cache5m": True}, "/p", "/r"))
        self.assertEqual(ev[:3], ["CLAUDE_CODE_PROMPT_CACHE_TTL=5m", "claude", "-p"])
        self.assertNotIn("--tools", ev)
        for node in ({"model": "opus"}, {"model": "opus", "isolate": False},
                     {"model": "opus", "cache5m": False},
                     {"runner": "codex", "model": "gpt-x"},
                     {"runner": "codex", "model": "gpt-x", "isolate": True}):
            with self.subTest(node=node):
                command = eng.agent_command(node, "/p", "/r")
                self.assertNotIn("CACHE_TTL", command)
                self.assertIn(shlex.split(command)[0], ("claude", "codex"))

    def test_detach_passes_orca_environment(self):
        przebieg = load_cli("przebieg")
        eng = self.engine(GateTest.WF)
        fake = FakeOrcaTerminal()
        fake.terminal = lambda worktree, title, command: fake.commands.append(command) or "term_x"
        old = os.environ.get("ORCA_ENVIRONMENT")
        os.environ["ORCA_ENVIRONMENT"] = "ct104-orca"
        try:
            self.assertEqual(przebieg.detach(eng.run, fake), 3)
        finally:
            if old is None:
                del os.environ["ORCA_ENVIRONMENT"]
            else:
                os.environ["ORCA_ENVIRONMENT"] = old
        self.assertIn("ORCA_ENVIRONMENT=ct104-orca", fake.commands[0])

    def test_base_sha_env(self):
        wf = graph([START, {"id": "c", "type": "check", "command": "[ \"$ORCA_BASE_SHA\" = abc ]"},
                    OK, FAILED],
                   [{"from": "start", "to": "c"}, {"from": "c.pass", "to": "ok"},
                    {"from": "c.fail", "to": "failed"}])
        eng = self.engine(wf)
        eng.run["baseSha"] = "abc"
        self.assertEqual(eng.walk()["end"], "ok")


class ReviewWorktreeOrca(RecordingOrca):
    """Orca whose `worktree rm` removes the git worktree, like the real server."""

    def __init__(self, repo, rm_ok=True):
        super().__init__()
        self.repo, self.rm_ok = repo, rm_ok

    def call(self, *args, timeout=120):
        self.calls.append(args)
        if args[:2] == ("worktree", "rm"):
            if not self.rm_ok:
                return None
            path = args[args.index("--worktree") + 1][len("path:"):]
            git(self.repo, "worktree", "remove", "--force", path)
        return {"ok": True}

    def removals(self):
        return [c for c in self.calls if c[:2] == ("worktree", "rm")]


# An `orca` CLI whose `worktree rm` removes the worktree and, like the real daemon (probed on the
# server 2026-11-28), kills the whole session of the engine's terminal.
FAKE_ORCA = """#!%(python)s
import json, os, signal, subprocess, sys
if sys.argv[1:3] == ["worktree", "rm"]:
    path = sys.argv[sys.argv.index("--worktree") + 1][len("path:"):]
    subprocess.run(["git", "worktree", "remove", "--force", path], cwd=%(repo)r, check=True)
    try:
        os.killpg(int(os.environ["FAKE_TERMINAL_PGID"]), signal.SIGKILL)
    except ProcessLookupError:
        pass  # the terminal's processes have already ended
print(json.dumps({"ok": True}))
"""


class ReviewWorktreeTest(Base):
    """HOM-709: a finished review run leaves no worktree on the Orca server."""

    WRITE_REVIEW = 'echo "VERDICT: pass" > "$(git rev-parse --git-dir)/orca-review.md"'

    def run_engine(self, name, command=WRITE_REVIEW, answer=None):
        """An engine whose run has its own Orca-made worktree, one agent step and one check."""
        self.answers = [answer or {"result": "VERDICT: pass"}]
        wf = graph([START, {"id": "review", "type": "agent", "model": "haiku", "prompt": "x"},
                    {"id": "save", "type": "check", "command": command}, OK, FAILED],
                   [{"from": "start", "to": "review"}, {"from": "review.done", "to": "save"},
                    {"from": "review.failed", "to": "failed"}, {"from": "save.pass", "to": "ok"},
                    {"from": "save.fail", "to": "failed"}], name=name)
        eng = self.engine(wf)
        path = os.path.join(self.tmp.name, "wt-" + eng.run["id"])
        git(self.repo, "worktree", "add", "-q", "--detach", path)
        eng.run["worktree"] = path
        eng.run["orca"]["worktree"] = True
        eng.orca = ReviewWorktreeOrca(self.repo)
        silnik.save(eng.run)
        return eng

    def test_finished_review_run_removes_worktree_and_keeps_results(self):
        # HOM-709 A1: done, failed or cancelled -> `orca worktree rm`; record and results stay.
        cases = [("pr-review", "done", self.WRITE_REVIEW, None),
                 ("pr-review-b", "failed", self.WRITE_REVIEW.replace(".md", "-b.md") + "; false",
                  None),
                 ("pr-review", "cancelled", self.WRITE_REVIEW, None)]
        for name, status, command, answer in cases:
            with self.subTest(status):
                eng = self.run_engine(name, command, answer)
                path = eng.run["worktree"]
                if status == "cancelled":
                    with open(silnik.cancel_path(eng.run["id"]), "w") as f:
                        f.write("{}")
                run = eng.walk()
                self.assertEqual(run["status"], status)
                self.assertEqual(eng.orca.removals(),
                                 [("worktree", "rm", "--worktree", "path:" + path, "--force")])
                self.assertFalse(os.path.exists(path))
                saved = silnik.load_run(run["id"])
                self.assertEqual(saved["status"], status)
                self.assertTrue(saved["orca"]["worktreeRemoved"])
                if status == "cancelled":
                    continue  # stopped before its first step: no result files
                kept = os.path.join(silnik.RUNS_DIR, run["id"] + ".files")
                result = saved["steps"][0]["outputs"]["resultFile"]
                self.assertEqual(os.path.dirname(result), kept)
                self.assertEqual(saved["graphState"]["outputs"]["review"]["resultFile"], result)
                with open(result, encoding="utf-8") as f:
                    self.assertIn("VERDICT: pass", f.read())
                review = "orca-review-b.md" if name.endswith("-b") else "orca-review.md"
                with open(os.path.join(kept, review), encoding="utf-8") as f:
                    self.assertEqual(f.read(), "VERDICT: pass\n")

    def test_finished_eval_run_removes_worktree_and_keeps_results(self):
        # HOM-775 A1: an eval leaves a changed file (EVAL-6) and no PR; its traces stay.
        dirty = "echo x >> a.txt"
        cases = [("agent-eval-rfc", "done", dirty), ("agent-eval-rfc", "failed", dirty + "; false"),
                 ("agent-eval", "done", dirty), ("agent-eval", "cancelled", dirty)]
        for name, status, command in cases:
            with self.subTest(name + " " + status):
                eng = self.run_engine(name, command)
                path = eng.run["worktree"]
                if status == "cancelled":
                    with open(silnik.cancel_path(eng.run["id"]), "w") as f:
                        f.write("{}")
                run = eng.walk()
                self.assertEqual(run["status"], status)
                self.assertEqual(eng.orca.removals(),
                                 [("worktree", "rm", "--worktree", "path:" + path, "--force")])
                self.assertFalse(os.path.exists(path))
                saved = silnik.load_run(run["id"])
                self.assertTrue(saved["orca"]["worktreeRemoved"])
                if status == "cancelled":
                    continue  # stopped before its first step: no result files
                result = saved["steps"][0]["outputs"]["resultFile"]
                self.assertEqual(os.path.dirname(result),
                                 os.path.join(silnik.RUNS_DIR, run["id"] + ".files"))
                with open(result, encoding="utf-8") as f:
                    self.assertIn("VERDICT: pass", f.read())

    def test_repo_changing_runs_keep_their_worktree(self):
        # HOM-709 A2: `homelab-pr` and `host-op` change the repo; their worktree stays.
        for name in ("homelab-pr", "host-op"):
            with self.subTest(name):
                eng = self.run_engine(name)
                run = eng.walk()
                self.assertEqual(run["status"], "done")
                self.assertEqual(eng.orca.removals(), [])
                self.assertTrue(os.path.isdir(run["worktree"]))


    def finished_without_cleanup(self, name="pr-review"):
        """A run that ended before HOM-709: finished in the registry, its worktree still there."""
        eng = self.run_engine(name)
        eng.run.update(status="done", finishedAt=silnik.now())
        silnik.save(eng.run)
        return eng

    def test_here_run_keeps_the_checkout(self):
        # `--here`: the directory is the caller's checkout, not a worktree Orca made.
        eng = self.run_engine("pr-review")
        eng.run["orca"].pop("worktree")
        silnik.save(eng.run)
        self.assertEqual(eng.walk()["status"], "done")
        self.assertEqual(eng.orca.removals(), [])
        self.assertTrue(os.path.isdir(eng.run["worktree"]))

    def test_symlinked_review_file_is_not_copied(self):
        secret = os.path.join(self.tmp.name, "secret")
        with open(secret, "w") as f:
            f.write("token")
        eng = self.run_engine("pr-review",
                              'ln -s %s "$(git rev-parse --git-dir)/orca-review.md"' % secret)
        run = eng.walk()
        kept = os.path.join(silnik.RUNS_DIR, run["id"] + ".files")
        self.assertFalse(os.path.exists(os.path.join(kept, "orca-review.md")))

    def test_failed_copy_keeps_the_worktree(self):
        eng = self.run_engine("pr-review")
        with open(os.path.join(silnik.RUNS_DIR, eng.run["id"] + ".files"), "w") as f:
            f.write("a file where the directory should be")
        run = eng.walk()
        self.assertEqual(run["status"], "done")
        self.assertEqual(eng.orca.removals(), [])
        self.assertTrue(os.path.isdir(run["worktree"]))

    def test_engine_in_removed_terminal_still_records_removal(self):
        # HOM-722 A1: the engine runs in a terminal of its own worktree and `orca worktree rm`
        # kills that terminal's whole session; the record must still say the worktree is gone.
        eng = self.run_engine("pr-review")
        path = eng.run["worktree"]
        eng.run["workflowFile"] = os.path.join(self.tmp.name, "wf.json")  # JSON is valid YAML
        with open(eng.run["workflowFile"], "w") as f:
            json.dump(graph([START, {"id": "save", "type": "check", "command": self.WRITE_REVIEW},
                             OK, FAILED],
                            [{"from": "start", "to": "save"}, {"from": "save.pass", "to": "ok"},
                             {"from": "save.fail", "to": "failed"}], name="pr-review"), f)
        silnik.save(eng.run)
        fake = os.path.join(self.tmp.name, "orca")
        with open(fake, "w") as f:
            f.write(FAKE_ORCA % {"python": sys.executable, "repo": self.repo})
        os.chmod(fake, 0o755)
        env = dict(os.environ, ORCA_BIN=fake, ORCA_RUNS_DIR=silnik.RUNS_DIR,
                   ORCA_TERMINAL_HANDLE="term_engine")
        env.pop("ORCA_ENGINE_LOCAL")
        env.pop("ORCA_ENVIRONMENT", None)
        # The terminal: a session of its own, whose id the fake `worktree rm` kills.
        subprocess.run(["sh", "-c", 'FAKE_TERMINAL_PGID=$$ exec "$0" "$1" resume "$2"',
                        sys.executable, os.path.join(HERE, "przebieg"), eng.run["id"]],
                       env=env, start_new_session=True, capture_output=True, timeout=60)
        deadline = time.time() + 20
        while time.time() < deadline:
            saved = silnik.load_run(eng.run["id"])
            if "worktreeRemoved" in saved["orca"]:
                break
            time.sleep(0.1)
        self.assertEqual(saved["status"], "done")
        self.assertFalse(os.path.exists(path))
        self.assertIs(saved["orca"].get("worktreeRemoved"), True)

    def test_failed_removal_is_recorded(self):
        eng = self.run_engine("pr-review")
        eng.orca = ReviewWorktreeOrca(self.repo, rm_ok=False)
        run = eng.walk()
        self.assertEqual(run["status"], "done")
        self.assertEqual(len(eng.orca.removals()), 1)
        self.assertFalse(silnik.load_run(run["id"])["orca"]["worktreeRemoved"])

    def test_fallback_git_worktree_is_removed(self):
        # HOM-728 (review 398ccadd B1): without the Orca server the engine made the worktree
        # with `git worktree add`; a finished review removes it and its branch, results kept.
        eng = self.run_engine("pr-review")
        old = eng.run["worktree"]
        git(self.repo, "worktree", "remove", "--force", old)
        name = "pr-review-" + eng.run["id"][:6]
        path = os.path.join(self.repo, ".ai", "orca", "worktrees", name)
        git(self.repo, "worktree", "add", "-q", "-b", name, path)
        eng.run.update(worktree=path, branch=name)
        eng.run["orca"] = {"gitWorktree": True}
        silnik.save(eng.run)
        run = eng.walk()
        self.assertEqual(run["status"], "done")
        self.assertEqual(eng.orca.removals(), [])
        self.assertFalse(os.path.exists(path))
        self.assertIs(silnik.load_run(run["id"])["orca"]["worktreeRemoved"], True)
        branches = subprocess.run(["git", "branch", "--list", name], cwd=self.repo,
                                  capture_output=True, text=True).stdout
        self.assertEqual(branches.strip(), "")
        kept = os.path.join(silnik.RUNS_DIR, run["id"] + ".files", "orca-review.md")
        self.assertTrue(os.path.isfile(kept))

    def test_waiting_run_keeps_the_worktree(self):
        eng = self.run_engine("pr-review")
        eng.run["status"] = "waiting"
        self.assertIsNone(silnik.cleanup_review_worktree(eng.run, eng.orca))
        self.assertEqual(eng.orca.removals(), [])

    def test_cancel_without_engine_removes_worktree(self):
        eng = self.run_engine("pr-review-b")
        self.assertEqual(silnik.cancel_run(eng.run["id"], "stop", eng.orca), "stopped")
        self.assertEqual(len(eng.orca.removals()), 1)
        self.assertFalse(os.path.exists(eng.run["worktree"]))

    def test_sprzataj_lists_then_removes_only_finished_reviews(self):
        old = self.finished_without_cleanup()
        keep = self.finished_without_cleanup("homelab-pr")
        busy = self.run_engine("pr-review")
        orca = ReviewWorktreeOrca(self.repo)
        przebieg = load_cli("przebieg")
        real = silnik.Orca
        silnik.Orca = lambda: orca
        try:
            self.assertEqual(przebieg.main(["sprzataj", "--proba"]), 0)
            self.assertEqual(orca.removals(), [])
            self.assertEqual(przebieg.main(["sprzataj"]), 0)
        finally:
            silnik.Orca = real
        self.assertEqual([c[3] for c in orca.removals()], ["path:" + old.run["worktree"]])
        self.assertTrue(os.path.isdir(keep.run["worktree"]))
        self.assertTrue(os.path.isdir(busy.run["worktree"]))

    def test_sprzataj_skips_a_run_whose_engine_holds_the_lock(self):
        import fcntl
        eng = self.finished_without_cleanup()
        with open(silnik.run_path(eng.run["id"]) + ".lock", "w") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            self.assertEqual(silnik.cleanup_finished_reviews(eng.orca), [])
        self.assertEqual(eng.orca.removals(), [])


class RegistryTest(Base):
    def test_runs_show_archive(self):
        self.answers = [{"result": "VERDICT: pass"}]
        wf = silnik.load_workflow(os.path.join(silnik.WORKFLOWS_DIR, "proba.yaml"))
        run = self.engine(wf, "Dry-Verdict: pass").walk()
        run["finishedAt"] = "2000-01-01T00:00:00Z"
        silnik.save(run)
        przebiegi = load_cli("przebiegi")
        self.assertEqual(przebiegi.main(["runs"]), 0)
        self.assertEqual(przebiegi.main(["show", run["id"][:6]]), 0)
        run.update(costUsd=None, stepsWithoutCost=1)  # HOM-2010
        silnik.save(run)
        for cmd in (["runs"], ["show", run["id"][:6]]):
            with contextlib.redirect_stdout(io.StringIO()) as out:
                self.assertEqual(przebiegi.main(cmd), 0)
            self.assertIn("unknown, 1 steps without cost", out.getvalue())
        self.assertEqual(przebiegi.main(["archive", "--yes"]), 0)
        self.assertTrue(silnik.load_run(run["id"])["archived"])


class WorkflowAtStartTest(Base):
    """HOM-804 (second review e9d46f3a B4 on #809): a resumed run walks the workflow it started
    with, even when the file changed (a merge or a revert) in between."""

    def wf_file(self, end_status):
        import yaml
        path = os.path.join(self.tmp.name, "wf-start.yaml")
        wf = graph([START, {"id": "ok", "type": "end", "status": end_status}],
                   [{"from": "start", "to": "ok"}])
        with open(path, "w") as f:
            yaml.safe_dump(wf, f)
        return path, wf

    def test_resume_uses_workflow_from_start(self):
        przebieg = load_cli("przebieg")
        path, wf = self.wf_file("success")
        run = silnik.new_run(wf, path, "task", "T")
        run["worktree"] = self.repo
        przebieg.record_workflow(run, path)
        silnik.save(run)
        self.wf_file("failed")  # W2 replaces W1 before the resume
        self.assertEqual(przebieg.main(["resume", run["id"]]), 0)
        self.assertEqual(silnik.load_run(run["id"])["status"], "done")

    def test_start_records_text_and_sha_of_one_read(self):
        import hashlib
        path, _ = self.wf_file("success")
        old = os.getcwd()
        os.chdir(self.repo)
        try:
            self.assertEqual(load_cli("przebieg").main(["start", "--workflow", path, "--task", "t",
                                                        "--here"]), 0)
        finally:
            os.chdir(old)
        run = silnik.list_runs()[0]
        with open(path, "rb") as f:
            data = f.read()
        self.assertEqual(run["workflowText"], data.decode("utf-8"))
        self.assertEqual(run["workflowSha"], hashlib.sha256(data).hexdigest())

    def test_old_record_without_text_reads_the_file(self):
        path, wf = self.wf_file("failed")
        run = silnik.new_run(wf, path, "task", "T")
        self.assertNotIn("workflowText", run)
        self.assertEqual(load_cli("przebieg").run_workflow(run)["nodes"][1]["status"], "failed")


if __name__ == "__main__":
    unittest.main()
