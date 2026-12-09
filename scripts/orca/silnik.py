#!/usr/bin/env python3
"""Deterministic workflow engine for the agent factory on Orca (HOM-656, epic HOM-654).

Orca has no declarative workflow engine: its orchestration is driven by an agent. Our policy
`clean-workflow` wants gates outside the prompt and bounded retries, so this engine walks a
`version: 2` graph file (the Cezar 0.20.0 graph shape, `.ai/orca/workflows/*.yaml`) itself and
uses Orca only for what Orca is good at:

- a worktree per run (`orca worktree create`), visible in Orca's sidebar,
- agent steps as Orca terminals (`orca terminal create --command ...`), watched live in Orca,
- owner gates as Orca decision gates (`orca orchestration gate-create`) plus the Linear label
  `czeka-na-właściciela`.

When the `orca` CLI is missing or fails (tests, a host without Orca), each of these falls back
to plain git/subprocess and a file-based decision (`przebieg decyzja <id> approve|reject`), so the
graph semantics never depend on Orca being reachable.

Node types and their ports (an unwired port ends the run `failed`, as in Cezar):
  start                         -> (single edge from `start`)
  agent   runner claude|codex|gemini -> done | failed
  check   command               -> pass | fail
  if      condition             -> true | false
  loop    max                   -> repeat | exhausted   (counter never resets within a run)
  gate    message, timeoutMs    -> approve | reject | timeout
  git.sync-base                 -> done | conflict | failed
  git.push                      -> done | failed
  github.pr  title, body        -> created | failed
  github.wait-ci timeoutMs      -> green | red | timeout | failed
  end     status success|failed

Run record: `~/.local/state/homelab/orca-runs/<id>.json` (`ORCA_RUNS_DIR`, HOM-659) with the
field names Cezar's API used (`status`, `workflow`, `costUsd`, `tokensUsed`, `steps`,
`graphState.taken`, `archived`), so consumers (pr-review, automerge, ledger, cost reports)
change their source, not their parsing.
"""
import datetime
import fnmatch
import hashlib
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import time
import uuid

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
# HOM-659: one registry for every engine on the host (session clones, automations, the
# orca-rejestr server), outside any clone; scripts/orca/rejestr.py reads the same default.
RUNS_DIR = os.path.expanduser(os.environ.get("ORCA_RUNS_DIR") or "~/.local/state/homelab/orca-runs")
WORKFLOWS_DIR = os.path.join(ROOT, ".ai", "orca", "workflows")
OUTPUT_LIMIT = 20000
FAIL_PORTS = ("failed", "fail", "exhausted", "reject", "red", "timeout", "conflict")
PORTS = {
    "agent": ("done", "failed"),
    "check": ("pass", "fail"),
    "if": ("true", "false"),
    "loop": ("repeat", "exhausted"),
    "gate": ("approve", "reject", "timeout"),
    "git.sync-base": ("done", "conflict", "failed"),
    "git.push": ("done", "failed"),
    "github.pr": ("created", "failed"),
    "github.wait-ci": ("green", "red", "timeout", "failed"),
}
MODELS = {"claude": ("haiku", "sonnet", "opus"), "codex": None, "gemini": None}
RUN_ENV_KEYS = ("ORCA_RUN_ID", "ORCA_RUN_FILE", "ORCA_BASE", "ORCA_BASE_SHA", "ORCA_WORKFLOW",
                "ORCA_ISSUE", "ORCA_PR", "CEZ_BASE", "CEZ_RUN_ID")
OWNER_LABEL = "czeka-na-właściciela"
AGENT_POLL_S = 2
# Workflows that deliver no repo change: their worktree is removed once the run ended (HOM-709;
# evals HOM-775: the edits their cases make are graded before the end and go nowhere).
DISPOSABLE_WORKFLOWS = ("pr-review", "pr-review-b", "agent-eval", "agent-eval-rfc")
REVIEW_FILES = ("orca-review.md", "orca-review-b.md")
FINISHED = ("done", "failed", "cancelled")


class WorkflowError(Exception):
    pass


def now():
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


# ---------------------------------------------------------------- workflow file

def load_workflow(path):
    import yaml  # python3-yaml in CT 104; imported late so `przebiegi` works without it
    with open(path, encoding="utf-8") as f:
        wf = yaml.safe_load(f)
    validate(wf, path)
    return wf


# HOM-744: a reviewer node (`isolate: true`) starts in a worktree already at the PR head, so
# without these flags it would load CLAUDE.md, hooks, skills and .mcp.json from the branch it
# grades. Managed settings (the Jev gate) still apply. Tools are the reviewer's only ones (it
# writes files with a Bash heredoc); the comma list keeps the variadic flag off the next word.
# The prompt reads the rules from `git show origin/main:CLAUDE.md`, the only trusted copy.
ISOLATE_FLAGS = '--setting-sources "" --strict-mcp-config --tools Bash,Read,Grep,Glob '
# HOM-750: an isolated Claude reviewer writes the 5-minute cache (1.25x input) instead of the
# subscription default of 1 hour (2x): it is one short session whose requests follow each other
# within seconds. The variable is read by Claude Code >= 2.1.242.
ISOLATE_ENV = "CLAUDE_CODE_PROMPT_CACHE_TTL=5m "
# HOM-728 (review 2226b67c B3): an isolated Codex reviewer reads no AGENTS.md of the head it
# grades; managed /etc/codex policy (Jev hook, sandbox) still applies.
CODEX_ISOLATE_FLAGS = "-c project_doc_max_bytes=0 "
# HOM-1334: headless gemini runs only in a trusted folder, and a trusted folder loads its
# .gemini/ (settings, hooks, policies) and .env: a step refuses a worktree that has them.
GEMINI_REFUSE = (".gemini", ".env")


def validate(wf, path="<workflow>"):
    """Reject a graph the engine would walk wrongly; message names the first problem."""
    if not isinstance(wf, dict) or wf.get("version") != 2:
        raise WorkflowError("%s: needs `version: 2`" % path)
    for key in ("name", "nodes", "edges"):
        if not wf.get(key):
            raise WorkflowError("%s: missing `%s`" % (path, key))
    nodes = {}
    for n in wf["nodes"]:
        nid, typ = n.get("id"), n.get("type")
        if not nid or nid in nodes:
            raise WorkflowError("%s: node without id or duplicate id %r" % (path, nid))
        if typ not in PORTS and typ not in ("start", "end"):
            raise WorkflowError("%s: node %s has unknown type %r" % (path, nid, typ))
        if typ == "agent":
            runner = n.get("runner", "claude")
            if runner not in MODELS:
                raise WorkflowError("%s: node %s runner %r (claude|codex|gemini)" % (path, nid, runner))
            if not n.get("model"):
                raise WorkflowError("%s: agent node %s needs an explicit model (skill model-routing)"
                                    % (path, nid))
            if MODELS[runner] and n["model"] not in MODELS[runner]:
                raise WorkflowError("%s: node %s model %r not in %s" % (path, nid, n["model"],
                                                                       MODELS[runner]))
            if not n.get("prompt"):
                raise WorkflowError("%s: agent node %s needs a prompt" % (path, nid))
            if "isolate" in n and not isinstance(n["isolate"], bool):
                raise WorkflowError("%s: node %s `isolate` is true|false" % (path, nid))
        if typ == "check" and not n.get("command"):
            raise WorkflowError("%s: check node %s needs a command" % (path, nid))
        if typ == "loop" and not isinstance(n.get("max"), int):
            raise WorkflowError("%s: loop node %s needs an integer max" % (path, nid))
        if typ == "if":
            cond = n.get("condition")
            if not isinstance(cond, dict) or cond.get("kind") not in ("output", "paths-changed"):
                raise WorkflowError("%s: if node %s needs a condition of kind output|paths-changed"
                                    % (path, nid))
            if cond["kind"] == "output" and not (cond.get("ref") and "value" in cond):
                raise WorkflowError("%s: if node %s (output) needs ref and value" % (path, nid))
            if cond["kind"] == "paths-changed" and not cond.get("glob"):
                raise WorkflowError("%s: if node %s (paths-changed) needs a glob" % (path, nid))
        if typ == "end" and n.get("status") not in ("success", "failed"):
            raise WorkflowError("%s: end node %s needs status success|failed" % (path, nid))
        nodes[nid] = n
    if "start" not in nodes or nodes["start"]["type"] != "start":
        raise WorkflowError("%s: needs a node `start` of type start" % path)
    for e in wf["edges"]:
        src, dst = e.get("from", ""), e.get("to", "")
        nid, _, port = src.partition(".")
        if nid not in nodes or dst not in nodes:
            raise WorkflowError("%s: edge %s -> %s names an unknown node" % (path, src, dst))
        typ = nodes[nid]["type"]
        if typ == "start":
            if port:
                raise WorkflowError("%s: edge from start has no port" % path)
        elif typ == "end":
            raise WorkflowError("%s: edge from end node %s" % (path, nid))
        elif port not in PORTS[typ]:
            raise WorkflowError("%s: %s has no port %r (ports: %s)" % (path, nid, port,
                                                                      ", ".join(PORTS[typ])))
    return nodes


def next_node(wf, nid, port):
    key = nid if not port else "%s.%s" % (nid, port)
    for e in wf["edges"]:
        if e["from"] == key:
            return e["to"]
    return None


# ---------------------------------------------------------------- run record

def run_path(run_id):
    return os.path.join(RUNS_DIR, run_id + ".json")


def cancel_path(run_id):
    """`przebieg cancel` writes this marker instead of the run file: the engine owns the run file
    under its lock, so a cancel can never be overwritten by an engine save (HOM-657)."""
    return run_path(run_id) + ".cancel"


def save(run):
    os.makedirs(RUNS_DIR, exist_ok=True)
    run["updatedAt"] = now()
    tmp = run_path(run["id"]) + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(run, f, ensure_ascii=False, indent=1)
    os.replace(tmp, run_path(run["id"]))


def load_run(run_id):
    path = run_path(run_id)
    if not os.path.exists(path):
        matches = [f for f in os.listdir(RUNS_DIR) if f.startswith(run_id) and f.endswith(".json")] \
            if os.path.isdir(RUNS_DIR) else []
        if len(matches) != 1:
            raise WorkflowError("no single run matches %r" % run_id)
        path = os.path.join(RUNS_DIR, matches[0])
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def list_runs():
    if not os.path.isdir(RUNS_DIR):
        return []
    out = []
    for f in sorted(os.listdir(RUNS_DIR)):
        if f.endswith(".json"):
            with open(os.path.join(RUNS_DIR, f), encoding="utf-8") as fh:
                out.append(json.load(fh))
    out.sort(key=lambda r: r.get("createdAt", ""), reverse=True)
    return out


def file_sha(path):
    """SHA-256 of the workflow file the run was started from (HOM-761: the eval merge gate
    compares it with the file on main); None when it cannot be read."""
    try:
        with open(path, "rb") as f:
            return hashlib.sha256(f.read()).hexdigest()
    except OSError:
        return None


def new_run(wf, wf_path, task, title, issue=None, pr=None, base="main", source="manual"):
    run_id = uuid.uuid4().hex[:12]
    return {
        "id": run_id, "workflow": wf["name"], "workflowFile": os.path.relpath(wf_path, ROOT),
        "workflowSha": file_sha(wf_path),
        "title": title or (task.splitlines()[0][:80] if task else wf["name"]),
        "task": task, "issue": issue, "pr": pr, "base": base, "baseSha": None, "source": source,
        "status": "running", "createdAt": now(), "finishedAt": None,
        "costUsd": 0.0, "tokensUsed": {"input": 0, "output": 0},
        "worktree": None, "branch": None, "archived": False,
        "current": "start", "end": None, "error": None,
        "steps": [], "graphState": {"taken": [], "outputs": {}, "loops": {}},
        "gate": None, "orca": {},
    }


# ---------------------------------------------------------------- shell + orca

def sh(cmd, cwd=None, env=None, timeout=None, stdin=None):
    """Run a shell command; return (exit code, combined output). Never raises on failure."""
    try:
        p = subprocess.run(cmd, shell=isinstance(cmd, str), cwd=cwd, env=env, input=stdin,
                           capture_output=True, text=True, timeout=timeout)
        return p.returncode, (p.stdout or "") + (p.stderr or "")
    except subprocess.TimeoutExpired as exc:
        out = (exc.stdout or "") if isinstance(exc.stdout, str) else ""
        return 124, out + "\n[timeout after %ss]" % timeout
    except OSError as exc:
        return 127, str(exc)


class Orca:
    """Thin wrapper over the `orca` CLI. Every method returns None when Orca cannot do it."""

    def __init__(self, binary=None, environment=None):
        self.bin = binary or os.environ.get("ORCA_BIN") or shutil.which("orca")
        self.env = environment or os.environ.get("ORCA_ENVIRONMENT")
        self.disabled = os.environ.get("ORCA_ENGINE_LOCAL") == "1" or not self.bin

    def call(self, *args, timeout=120):
        if self.disabled:
            return None
        cmd = [self.bin] + list(args) + ["--json"]
        if self.env:
            cmd += ["--environment", self.env]
        rc, out = sh(cmd, timeout=timeout)
        if rc != 0:
            sys.stderr.write("orca %s failed (%s): %s\n" % (args[0:2], rc, out.strip()[-300:]))
            return None
        try:
            return json.loads(out)
        except ValueError:
            return {"raw": out}

    @staticmethod
    def find(obj, *keys):
        """First value of any of `keys` anywhere in a JSON tree (CLI shapes vary by version)."""
        stack = [obj]
        while stack:
            cur = stack.pop()
            if isinstance(cur, dict):
                for k in keys:
                    if isinstance(cur.get(k), (str, int)) and cur.get(k) != "":
                        return cur[k]
                stack.extend(cur.values())
            elif isinstance(cur, list):
                stack.extend(cur)
        return None

    def worktree(self, repo, name, base, issue=None, pr=None):
        args = ["worktree", "create", "--repo", repo, "--name", name, "--base-branch", base,
                "--setup", "skip", "--no-parent"]
        if issue:
            args += ["--linear-issue", issue]
        if pr:
            args += ["--pr", str(pr)]
        res = self.call(*args)
        path = self.find(res, "path", "worktreePath") if res else None
        return path if path and os.path.isdir(str(path)) else None

    def terminal(self, worktree, title, command):
        """An Orca terminal running `command`. Its shell stays open afterwards (so the owner can
        read it in Orca), therefore callers wait on a file the command writes, never on exit."""
        res = self.call("terminal", "create", "--worktree", "path:" + worktree, "--title", title,
                        "--command", command)
        return self.find(res, "handle", "terminal", "terminalHandle") if res else None

    @property
    def sender(self):
        """Orchestration commands need the calling Orca terminal (`--from`); the engine has one
        only when it runs inside Orca (`przebieg start --detach`)."""
        return os.environ.get("ORCA_TERMINAL_HANDLE")

    def orchestration(self, *args):
        if not self.sender:
            return None
        return self.call("orchestration", *args, "--from", self.sender)

    def run_create(self, objective):
        res = self.orchestration("run-create", "--objective", objective)
        return self.find(res, "runId", "id") if res else None

    def gate_create(self, objective, question):
        task = self.orchestration("task-create", "--spec", objective,
                                  "--task-title", objective[:80])
        task_id = self.find(task, "taskId", "id") if task else None
        if not task_id:
            return None
        gate = self.orchestration("gate-create", "--task", str(task_id), "--question",
                                  question, "--options", json.dumps(["approve", "reject"]))
        return self.find(gate, "gateId", "id") if gate else None

    def gate_resolution(self, gate_id):
        res = self.orchestration("gate-list", "--full")  # only --full carries `resolution`
        if not res:
            return None
        stack = [res]
        while stack:
            cur = stack.pop()
            if isinstance(cur, dict):
                if str(cur.get("id") or cur.get("gateId")) == str(gate_id):
                    val = cur.get("resolution") or cur.get("answer")
                    return str(val).strip().lower() if val else None
                stack.extend(cur.values())
            elif isinstance(cur, list):
                stack.extend(cur)
        return None

    def gate_resolve(self, gate_id, resolution):
        """Close an Orca gate (a cancelled run's gate). Only the engine calls it, and only for
        its own gate; an owner decision is never taken here."""
        return self.orchestration("gate-resolve", "--id", str(gate_id), "--resolution", resolution)

    def worktree_remove(self, path):
        """True when Orca removed the worktree. `--force`: a failed review may leave files."""
        return self.call("worktree", "rm", "--worktree", "path:" + path, "--force") is not None

    def linear(self, *args):
        """`orca linear ...` (the Linear key lives in Orca on the server, HOM-655)."""
        return self.call("linear", *args, timeout=60)


# ---------------------------------------------------------------- the engine

class Cancelled(Exception):
    """`przebieg cancel` marked the run cancelled; the walk stops before the next effect."""


class Engine:
    def __init__(self, wf, run, orca=None, repo_root=ROOT, poll_s=60, clock=time.time,
                 sleep=time.sleep):
        self.wf, self.run, self.orca = wf, run, orca or Orca()
        self.nodes = {n["id"]: n for n in wf["nodes"]}
        self.repo_root, self.poll_s, self.clock, self.sleep = repo_root, poll_s, clock, sleep

    def check_cancelled(self):
        """`przebieg cancel` writes a marker file (or, with no engine running, the run file);
        never into this process."""
        marker = cancel_path(self.run["id"])
        if os.path.exists(marker):
            try:
                with open(marker, encoding="utf-8") as f:
                    reason = (json.load(f) or {}).get("reason")
            except (OSError, ValueError):
                reason = None
            self.run["status"] = "cancelled"
            self.run["error"] = reason or "cancelled"
            raise Cancelled()
        try:
            on_disk = load_run(self.run["id"])
        except (WorkflowError, OSError, ValueError):
            return
        if on_disk.get("status") == "cancelled":
            self.run["status"] = "cancelled"
            self.run["error"] = on_disk.get("error") or "cancelled"
            raise Cancelled()

    # -- helpers
    @property
    def cwd(self):
        return self.run.get("worktree") or self.repo_root

    def git_dir(self):
        rc, out = sh(["git", "rev-parse", "--absolute-git-dir"], cwd=self.cwd)
        return out.strip() if rc == 0 else os.path.join(self.cwd, ".git")

    def env(self):
        env = dict(os.environ)
        env.pop("ORCA_TERMINAL_HANDLE", None)  # the engine's own terminal, never a step's
        env.update({
            "ORCA_RUN_ID": self.run["id"], "ORCA_RUN_FILE": run_path(self.run["id"]),
            "ORCA_BASE": self.run["base"], "ORCA_BASE_SHA": self.run.get("baseSha") or "",
            "ORCA_WORKFLOW": self.run["workflow"],
            "ORCA_ISSUE": self.run.get("issue") or "", "ORCA_PR": str(self.run.get("pr") or ""),
            # Scripts written for Cezar read these two (HOM-659 renames them). CEZ_BASE is the remote
            # ref: a worktree's local base branch may be stale (review a5aab012).
            "CEZ_BASE": "origin/" + self.run["base"], "CEZ_RUN_ID": self.run["id"],
        })
        return env

    def render(self, text):
        values = {"task": self.run.get("task") or "", "issue": self.run.get("issue") or "",
                  "pr": str(self.run.get("pr") or ""), "run_id": self.run["id"],
                  "base": self.run["base"], "title": self.run.get("title") or ""}
        return re.sub(r"\{\{\s*(\w+)\s*\}\}", lambda m: values.get(m.group(1), m.group(0)), text)

    def step(self, nid, status, outputs=None, started=None):
        node = self.nodes[nid]
        entry = {"id": nid, "name": node.get("name", nid), "type": node["type"], "status": status,
                 "startedAt": started or now(), "finishedAt": now(), "outputs": outputs or {}}
        self.run["steps"].append(entry)
        self.run["graphState"]["outputs"][nid] = outputs or {}

    # -- node handlers return a port name
    def do_check(self, node):
        rc, out = sh(["bash", "-c", node["command"]], cwd=self.cwd, env=self.env(),
                     timeout=node.get("timeoutMs", 1800000) / 1000)
        return ("pass" if rc == 0 else "fail"), {"exitCode": rc, "output": out[-OUTPUT_LIMIT:]}

    def agent_command(self, node, prompt_file, result_file):
        model = node["model"]
        if node.get("runner", "claude") == "codex":
            # The sandbox may write the worktree only, never the git dir (`commondir`, refs and
            # config there steer every later check, HOM-657 review 358e515b): a Codex step
            # answers, and the codex CLI itself writes that answer to the result file. Its JSON
            # events on stdout carry the token usage (HOM-1123).
            return ("codex exec --skip-git-repo-check --sandbox workspace-write %s--model %s "
                    "--json --output-last-message %s - < %s > %s"
                    % (CODEX_ISOLATE_FLAGS if node.get("isolate") else "", shlex.quote(model),
                       shlex.quote(result_file), shlex.quote(prompt_file),
                       shlex.quote(self.codex_events_file(result_file))))
        if node.get("runner", "claude") == "gemini":
            found = [p for p in GEMINI_REFUSE if os.path.lexists(os.path.join(self.cwd, p))]
            if found:
                return "printf %%s %s > %s; (exit 3)" % (
                    shlex.quote("gemini step refused: the worktree has %s (HOM-1334)"
                                % ", ".join(found)), shlex.quote(result_file))
            # The prompt comes on stdin; -p only switches to headless mode. Write tools, web and
            # MCP are denied by /etc/gemini-cli policy, shell and file reads pass the Jev hook.
            return ("gemini -p %s --skip-trust --approval-mode yolo -m %s -o json < %s > %s"
                    % (shlex.quote("Follow the instructions above."), shlex.quote(model),
                       shlex.quote(prompt_file), shlex.quote(self.gemini_json_file(result_file))))
        # stream-json keeps every tool call (agent-eval grades the trace); its last line is the
        # `result` event with the answer, cost and tokens.
        return ("%sclaude -p --model %s --output-format stream-json --verbose %s"
                "--dangerously-skip-permissions < %s > %s"
                % (ISOLATE_ENV if node.get("isolate") else "", shlex.quote(model),
                   ISOLATE_FLAGS if node.get("isolate") else "",
                   shlex.quote(prompt_file), shlex.quote(result_file)))

    def do_agent(self, node):
        gd = self.git_dir()
        os.makedirs(os.path.join(gd, "orca"), exist_ok=True)
        stem = os.path.join(gd, "orca", "%s-%s" % (self.run["id"], node["id"]))
        prompt_file, result_file = stem + ".prompt.md", stem + ".result"
        with open(prompt_file, "w", encoding="utf-8") as f:
            f.write(self.render(node["prompt"]))
        if os.path.exists(result_file):
            os.remove(result_file)
        command = self.agent_command(node, prompt_file, result_file)
        timeout_ms = node.get("timeoutMs", 3600000)
        rc = None
        # An Orca terminal does not inherit this process's environment: export the run's own
        # vars only (never ORCA_TERMINAL_HANDLE: the agent would act on the engine's mailbox).
        env = self.env()
        exports = " ".join("%s=%s" % (k, shlex.quote(env[k])) for k in RUN_ENV_KEYS)
        exit_file = stem + ".exit"
        if os.path.exists(exit_file):
            os.remove(exit_file)
        # Write the exit code to a temporary file and rename it: a poll never sees it half-written.
        handle = self.orca.terminal(self.cwd, "%s · %s" % (self.run["title"][:40], node["id"]),
                                    "cd %s && export %s && %s; echo \"exit=$?\" > %s.tmp && "
                                    "mv %s.tmp %s"
                                    % (shlex.quote(self.cwd), exports, command,
                                       shlex.quote(exit_file), shlex.quote(exit_file),
                                       shlex.quote(exit_file)))
        if handle:
            self.run["orca"].setdefault("terminals", {})[node["id"]] = handle
            deadline = self.clock() + timeout_ms / 1000
            while not os.path.exists(exit_file) and self.clock() < deadline:
                self.sleep(AGENT_POLL_S)
                try:
                    self.check_cancelled()
                except Cancelled:  # stop the agent too: it runs with skipped permissions
                    self.orca.call("terminal", "close", "--terminal", handle)
                    raise
            try:
                with open(exit_file, encoding="utf-8") as f:
                    rc = int(f.read().strip().split("=")[1])
            except (OSError, ValueError, IndexError):
                rc = 124  # no exit file by the deadline: the step timed out
                self.orca.call("terminal", "close", "--terminal", handle)
        else:
            rc, _ = sh(["bash", "-c", command], cwd=self.cwd, env=self.env(),
                       timeout=timeout_ms / 1000)
        return self.agent_result(node, rc, result_file)

    def agent_result(self, node, rc, result_file):
        summary, cost, is_error = "", 0.0, rc != 0
        # `input` counts cache reads and writes too; readers subtract them (HOM-727).
        tokens = {"input": 0, "output": 0, "cacheRead": 0, "cacheWrite": 0}
        runner = node.get("runner", "claude")
        if runner == "gemini":  # writes the answer to result_file, read below as for Codex
            gemini = self.gemini_result(result_file)
            tokens, is_error = gemini or tokens, is_error or gemini is None
        try:
            with open(result_file, encoding="utf-8") as f:
                raw = f.read()
        except OSError:
            raw = ""
            is_error = True
        if runner == "claude" and raw.strip():
            try:
                data = self.claude_result(raw)
                summary = str(data.get("result") or "")
                cost = float(data.get("total_cost_usd") or 0)
                usage = data.get("usage") or {}
                read = int(usage.get("cache_read_input_tokens") or 0)
                write = int(usage.get("cache_creation_input_tokens") or 0)
                tokens = {"input": int(usage.get("input_tokens") or 0) + read + write,
                          "output": int(usage.get("output_tokens") or 0),
                          "cacheRead": read, "cacheWrite": write}
                is_error = is_error or bool(data.get("is_error"))
            except ValueError:
                summary, is_error = raw, True
        else:
            summary = raw
            if runner != "gemini":
                tokens = self.codex_tokens(self.codex_events_file(result_file)) or tokens
        self.run["costUsd"] = round(self.run["costUsd"] + cost, 6)
        self.run["tokensUsed"]["input"] += tokens["input"]
        self.run["tokensUsed"]["output"] += tokens["output"]
        outputs = {"summary": summary[-OUTPUT_LIMIT:], "costUsd": cost, "tokens": tokens,
                   "exitCode": rc, "runner": node.get("runner", "claude"), "model": node["model"],
                   "resultFile": result_file}
        return ("failed" if is_error else "done"), outputs

    @staticmethod
    def gemini_json_file(result_file):
        return result_file + ".json"

    def gemini_result(self, result_file):
        """Tokens of a `gemini -o json` answer (gemini-cli 0.73.0), summed over `stats.models`
        (router and main model; input counts cached tokens, thoughts are output), or None when
        there is no answer or the CLI reports an error. Writes `response` to result_file."""
        try:
            with open(self.gemini_json_file(result_file), encoding="utf-8") as f:
                data = json.load(f)
            if data.get("error") or not isinstance(data.get("response"), str):
                return None
            tokens = {"input": 0, "output": 0, "cacheRead": 0, "cacheWrite": 0}
            for model in ((data.get("stats") or {}).get("models") or {}).values():
                t = model.get("tokens") or {}
                tokens["input"] += int(t.get("prompt") or 0)
                tokens["output"] += int(t.get("candidates") or 0) + int(t.get("thoughts") or 0)
                tokens["cacheRead"] += int(t.get("cached") or 0)
        except (OSError, ValueError, TypeError, AttributeError):
            return None
        with open(result_file, "w", encoding="utf-8") as f:
            f.write(data["response"])
        return tokens

    @staticmethod
    def codex_events_file(result_file):
        return result_file + ".jsonl"

    @staticmethod
    def codex_tokens(path):
        """Token usage summed over the `turn.completed` events of `codex exec --json` (codex-cli
        0.174.0: input_tokens counts cached_input_tokens too, like the Claude split), or None."""
        found, tokens = False, {"input": 0, "output": 0, "cacheRead": 0, "cacheWrite": 0}
        try:
            with open(path, encoding="utf-8") as f:
                lines = f.readlines()
        except OSError:
            return None
        for line in lines:
            try:
                event = json.loads(line)
                usage = event.get("usage") if event.get("type") == "turn.completed" else None
                if not isinstance(usage, dict):
                    continue
                tokens = {"input": tokens["input"] + int(usage.get("input_tokens") or 0),
                          "output": tokens["output"] + int(usage.get("output_tokens") or 0),
                          "cacheRead": tokens["cacheRead"] + int(usage.get("cached_input_tokens") or 0),
                          "cacheWrite": tokens["cacheWrite"] + int(usage.get("cache_write_input_tokens") or 0)}
                found = True
            except (ValueError, TypeError, AttributeError):
                continue
        return tokens if found else None

    @staticmethod
    def claude_result(raw):
        """The result object of a Claude step: one JSON object (`--output-format json`) or the
        last `result` event of a stream-json file. ValueError when there is none."""
        try:
            data = json.loads(raw)
            if isinstance(data, dict):
                return data
        except ValueError:
            pass
        for line in reversed(raw.splitlines()):
            line = line.strip()
            if not line.startswith("{"):
                continue
            try:
                ev = json.loads(line)
            except ValueError:
                continue
            if isinstance(ev, dict) and ev.get("type") == "result":
                return ev
        raise ValueError("no result event")

    def changed_paths(self):
        base = self.run["base"]
        ref = "origin/" + base
        if sh(["git", "rev-parse", "-q", "--verify", ref], cwd=self.cwd)[0] != 0:
            ref = base
        rc, out = sh(["git", "diff", "--name-only", ref + "...HEAD"], cwd=self.cwd)
        return [p for p in out.splitlines() if p.strip()] if rc == 0 else []

    @staticmethod
    def glob_match(path, glob):
        """Cezar's `paths-changed` glob: `*` within a segment, `**` across segments, `?`."""
        rx = ""
        i = 0
        while i < len(glob):
            if glob.startswith("**/", i):
                rx += "(?:.*/)?"
                i += 3
            elif glob.startswith("**", i):
                rx += ".*"
                i += 2
            elif glob[i] == "*":
                rx += "[^/]*"
                i += 1
            elif glob[i] == "?":
                rx += "[^/]"
                i += 1
            else:
                rx += re.escape(glob[i])
                i += 1
        return re.fullmatch(rx, path) is not None

    def do_if(self, node):
        cond = node["condition"]
        kind = cond.get("kind")
        if kind == "output":
            ref_node, _, field = cond["ref"].partition(".")
            value = str(self.run["graphState"]["outputs"].get(ref_node, {}).get(field or "summary", ""))
            op = cond.get("op", "contains")
            ok = (cond["value"] in value) if op == "contains" else (value.strip() == cond["value"])
            return ("true" if ok else "false"), {"result": ok, "value": value[-500:]}
        if kind == "paths-changed":
            hits = [p for p in self.changed_paths() if self.glob_match(p, cond["glob"])]
            return ("true" if hits else "false"), {"result": bool(hits), "value": hits[:20]}
        raise WorkflowError("if node %s: unknown condition kind %r" % (node["id"], kind))

    def do_loop(self, node):
        loops = self.run["graphState"]["loops"]
        used = loops.get(node["id"], 0)
        if used < node["max"]:
            loops[node["id"]] = used + 1
            return "repeat", {"round": used + 1, "max": node["max"]}
        return "exhausted", {"round": used, "max": node["max"]}

    def do_gate(self, node):
        gate = self.run.get("gate")
        if not gate or gate.get("node") != node["id"]:
            message = self.render(node.get("message", "Zgoda właściciela?"))
            gate_id = self.orca.gate_create("%s: %s" % (self.run["title"], node["id"]), message)
            gate = {"node": node["id"], "message": message, "orcaGateId": gate_id,
                    "openedAt": now(), "openedTs": self.clock(),
                    "deadlineTs": self.clock() + node.get("timeoutMs", 259200000) / 1000,
                    "decision": None}
            self.run["gate"] = gate
            self.run["status"] = "waiting"
            save(self.run)
            label_issue(self.run.get("issue"), add=True, orca=self.orca)
        while True:
            decision = gate.get("decision")
            if not decision and gate.get("orcaGateId"):
                decision = self.orca.gate_resolution(gate["orcaGateId"])
            if not decision:
                fresh = load_run(self.run["id"])  # `przebieg decyzja` writes here
                decision = (fresh.get("gate") or {}).get("decision")
            if decision in ("approve", "reject"):
                break
            if self.clock() >= gate["deadlineTs"]:
                decision = "timeout"
                break
            self.sleep(self.poll_s)
            self.check_cancelled()
        self.run["gate"] = None
        self.run["status"] = "running"
        label_issue(self.run.get("issue"), add=False, orca=self.orca)
        return decision, {"decision": decision, "message": gate["message"]}

    def do_sync_base(self, node):
        base = self.run["base"]
        sh(["git", "fetch", "origin", base], cwd=self.cwd)
        rc, out = sh(["git", "merge", "--no-edit", "origin/" + base], cwd=self.cwd)
        if rc == 0:
            return "done", {"output": out[-2000:]}
        unmerged = sh(["git", "diff", "--name-only", "--diff-filter=U"], cwd=self.cwd)[1].strip()
        return ("conflict" if unmerged else "failed"), {"output": out[-2000:], "conflicts": unmerged}

    def do_push(self, node):
        rc, out = sh(["git", "push", "-u", "origin", "HEAD"], cwd=self.cwd)
        return ("done" if rc == 0 else "failed"), {"exitCode": rc, "output": out[-2000:]}

    def do_pr(self, node):
        """The branch's open PR, or a new one. `existingOnly: true`: only record the open PR a
        check step opened (homelab-pr: pr-opis with the form rules); never create one here."""
        rc, out = sh(["gh", "pr", "view", "--json", "number,url,state"], cwd=self.cwd)
        data = None
        if rc == 0:
            try:
                data = json.loads(out)
            except ValueError:
                data = None
        if data and data.get("state", "OPEN") == "OPEN":
            self.run["pr"] = data["number"]
            return "created", {"number": data["number"], "url": data["url"], "existing": True}
        if node.get("existingOnly"):
            return "failed", {"output": "no open PR for this branch: %s" % out.strip()[-300:]}
        sh(["git", "push", "-u", "origin", "HEAD"], cwd=self.cwd)
        title = self.render(node.get("title", "{{title}}"))
        body = self.render(node.get("body", "{{task}}"))
        body_file = os.path.join(self.git_dir(), "orca", "%s-pr-body.md" % self.run["id"])
        os.makedirs(os.path.dirname(body_file), exist_ok=True)
        if node.get("bodyFile"):
            src = os.path.join(self.git_dir(), self.render(node["bodyFile"]))
            if os.path.exists(src):
                with open(src, encoding="utf-8") as f:
                    body = f.read()
        with open(body_file, "w", encoding="utf-8") as f:
            f.write(body)
        args = ["gh", "pr", "create", "--base", self.run["base"], "--title", title,
                "--body-file", body_file]
        if node.get("draft"):
            args.append("--draft")
        rc, out = sh(args, cwd=self.cwd)
        if rc != 0:
            return "failed", {"output": out[-2000:]}
        url = out.strip().splitlines()[-1]
        m = re.search(r"/pull/(\d+)", url)
        self.run["pr"] = int(m.group(1)) if m else None
        return "created", {"number": self.run["pr"], "url": url, "existing": False}

    ROLLUP_QUERY = ("query($owner:String!,$name:String!,$oid:GitObjectID!){repository(owner:$owner,"
                    "name:$name){object(oid:$oid){... on Commit{statusCheckRollup{state}}}}}")

    def pr_head_state(self):
        """(head SHA, CI state, error) of the run's PR: SUCCESS|FAILURE|PENDING from the head's
        `pr-checks.yml` Actions runs only. Not the commit's rollup: it also counts the merge-guard
        and review statuses (HOM-1273), and its contexts are 403 to the CT 104 token (HOM-490)."""
        rc, out = sh(["gh", "pr", "view", str(self.run["pr"]), "--json", "headRefOid,url"],
                     cwd=self.cwd)
        if rc != 0:
            return None, None, out
        try:
            data = json.loads(out)
            owner, name = re.search(r"github\.com/([^/]+)/([^/]+)/pull/", data["url"]).groups()
        except (ValueError, KeyError, AttributeError) as exc:
            return None, None, "cannot read the PR: %s" % exc
        head = data.get("headRefOid")
        rc, out = sh(["gh", "api", "repos/%s/%s/actions/runs?head_sha=%s&per_page=100"
                      % (owner, name, head)], cwd=self.cwd)
        if rc != 0:
            return head, None, out
        try:
            # only the CI workflow (merge-guard's CI_WORKFLOW): labels or branch cleanup are no CI
            runs = [r for r in json.loads(out)["workflow_runs"]
                    if r.get("path") == ".github/workflows/pr-checks.yml"]
            done = [r for r in runs if r.get("status") == "completed"]
        except (ValueError, KeyError, TypeError, AttributeError) as exc:
            return head, None, "bad Actions answer: %s" % exc
        # the rule HOM-1291 brings to wyzwalacz ci_state (follow-up); skipped and neutral runs are no verdict
        if any(r.get("conclusion") in ("failure", "timed_out", "startup_failure",
                                       "action_required") for r in done):
            return head, "FAILURE", None
        if len(done) < len(runs):
            return head, "PENDING", None
        good = [r.get("id") or 0 for r in done
                if r.get("conclusion") == "success" and self.full_run(owner, name, r)]
        cancelled = any(r.get("conclusion") == "cancelled" for r in done)
        if not good:  # a green description-only (`edited`) run never passes alone (#1126 B3)
            return head, ("FAILURE" if cancelled else "PENDING"), None
        # a cancel always comes from a newer run of the same group, judged above on its own
        return head, "SUCCESS", None

    def full_run(self, owner, name, run):
        """True when the run checked out the code (`Pobierz repozytorium` succeeded; the
        `edited` run skips it); False on any read problem (fail closed)."""
        rc, out = sh(["gh", "api", "repos/%s/%s/actions/runs/%s/jobs?per_page=100"
                      % (owner, name, run.get("id"))], cwd=self.cwd)
        if rc != 0:
            return False
        try:
            return any(st.get("name") == "Pobierz repozytorium"
                       and st.get("conclusion") == "success"
                       for job in json.loads(out).get("jobs") or []
                       for st in job.get("steps") or [])
        except (ValueError, TypeError, AttributeError):
            return False

    def do_wait_ci(self, node):
        """Green/red only for checks of the commit this run pushed (WF-04): until the PR's head
        equals the worktree's HEAD, the old head's results count as pending."""
        if not self.run.get("pr"):
            return "failed", {"output": "no PR in this run"}
        rc, local = sh(["git", "rev-parse", "HEAD"], cwd=self.cwd)
        local = local.strip() if rc == 0 else ""
        deadline = self.clock() + node.get("timeoutMs", 3600000) / 1000
        poll = node.get("pollMs", self.poll_s * 1000) / 1000
        while True:
            head, state, err = self.pr_head_state()
            if err:
                return "failed", {"output": err[-2000:]}
            same_head = bool(local) and head == local
            if same_head and state in ("SUCCESS", "FAILURE", "ERROR"):
                port = "green" if state == "SUCCESS" else "red"
                return port, {"head": head, "state": state}
            if self.clock() >= deadline:
                return "timeout", {"head": head, "local": local, "state": state,
                                   "sameHead": same_head}
            self.sleep(poll)
            self.check_cancelled()

    HANDLERS = {"agent": do_agent, "check": do_check, "if": do_if, "loop": do_loop,
                "gate": do_gate, "git.sync-base": do_sync_base, "git.push": do_push,
                "github.pr": do_pr, "github.wait-ci": do_wait_ci}

    # -- walk
    def walk(self, max_steps=500):
        """Walk the graph under an exclusive lock on the run, so two engines (a detached run
        and a `resume`) never drive the same run at once."""
        import fcntl
        os.makedirs(RUNS_DIR, exist_ok=True)
        with open(run_path(self.run["id"]) + ".lock", "w") as lock:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except OSError:
                raise WorkflowError("run %s is already being driven by another engine"
                                    % self.run["id"])
            # Every write of the run file happens from here on, under the lock, starting from
            # the state on disk (a cancel or a decision written before the lock is kept).
            try:
                self.run = load_run(self.run["id"])
            except (WorkflowError, OSError, ValueError):
                pass  # a run that was never saved (tests): keep the in-memory one
            if self.run.get("status") in FINISHED:
                return self.run
            try:
                self.attach_orca()
                self._walk(max_steps)
            except Cancelled:
                close_gate(self.run, self.orca)
                self.finish(None, False)
            # An engine inside an Orca terminal may sit in the very worktree it removes.
            cleanup_review_worktree(self.run, self.orca,
                                    detach=bool(os.environ.get("ORCA_TERMINAL_HANDLE")))
            return self.run

    def attach_orca(self):
        """Inside an Orca terminal: record it and open the run's orchestration run (once)."""
        handle = os.environ.get("ORCA_TERMINAL_HANDLE")
        if handle:
            self.run["orca"]["engineTerminal"] = handle
        if not self.run["orca"].get("runId"):
            run_id = self.orca.run_create("%s: %s" % (self.run["workflow"], self.run["title"]))
            if run_id:
                self.run["orca"]["runId"] = run_id
        self.check_cancelled()  # a cancel during the CLI call wins over this run's state
        self.run["status"] = "waiting" if self.run.get("gate") else "running"
        save(self.run)

    def _walk(self, max_steps):
        run = self.run
        nid = run.get("current") or "start"
        for _ in range(max_steps):
            self.check_cancelled()
            node = self.nodes[nid]
            if node["type"] == "end":
                return self.finish(nid, node["status"] == "success")
            if node["type"] == "start":
                port = ""
            else:
                started = now()
                run["current"] = nid
                save(run)
                port, outputs = self.HANDLERS[node["type"]](self, node)
                self.step(nid, "done" if port not in FAIL_PORTS else "failed", outputs, started)
                self.check_cancelled()  # before the save below could overwrite a cancel
            nxt = next_node(self.wf, nid, port)
            run["graphState"]["taken"].append("%s%s->%s" % (nid, "." + port if port else "",
                                                             nxt or ""))
            if nxt is None:
                run["error"] = "unwired port %s.%s" % (nid, port)
                return self.finish(None, False)
            nid = nxt
            run["current"] = nid
            save(run)
        run["error"] = "step limit %d reached" % max_steps
        return self.finish(None, False)

    def finish(self, end_id, success):
        if os.path.exists(cancel_path(self.run["id"])):  # a cancel after the last check wins
            self.run["status"] = "cancelled"
            self.run["error"] = self.run.get("error") or "cancelled"
        if self.run.get("status") != "cancelled":  # a cancel is final: never overwritten
            self.run["status"] = "done" if success else "failed"
        self.run["end"] = end_id
        self.run["current"] = None
        self.run["finishedAt"] = now()
        save(self.run)
        return self.run


def label_issue(issue, add, orca=None):
    """`czeka-na-właściciela` on the run's Linear issue while a gate waits (best effort):
    `orca linear` first (CT 104 has the Linear key only in Orca), then scripts/agent/linear."""
    if not issue or os.environ.get("ORCA_ENGINE_NO_LINEAR") == "1":
        return False
    orca = orca or Orca()
    if orca.linear("label", "add" if add else "remove", issue, "--label", OWNER_LABEL):
        return True
    tool = os.path.join(ROOT, "scripts", "agent", "linear")
    if not os.path.exists(tool):
        return False
    flag = "--add-label" if add else "--remove-label"
    return sh([sys.executable, tool, "update", issue, flag, OWNER_LABEL], timeout=60)[0] == 0


def close_gate(run, orca):
    """A cancelled run leaves no open gate: the owner label goes and the Orca gate is closed
    (`reject`), so nobody is asked to decide a run that no longer exists (HOM-657)."""
    gate = run.get("gate")
    if not gate:
        return
    label_issue(run.get("issue"), add=False, orca=orca)
    closed = bool(orca.gate_resolve(gate["orcaGateId"], "reject")) if gate.get("orcaGateId") else None
    run["gate"] = None
    run.setdefault("graphState", {}).setdefault("outputs", {})[gate.get("node") or "gate"] = {
        "decision": "cancelled", "message": gate.get("message"), "orcaGateClosed": closed}


def cancel_run(run_id, reason, orca=None):
    """`przebieg cancel`: write the marker; when no engine drives the run (its lock is free),
    also mark the run file and close its gate here. Returns 'engine' (the engine stops at its
    next check), 'stopped', 'stopped-gate-open' (no Orca terminal to close the Orca gate from)
    or 'finished:<status>' (nothing to cancel)."""
    import fcntl
    run_id = load_run(run_id)["id"]
    tmp = cancel_path(run_id) + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump({"reason": reason or "cancelled", "at": now()}, f)
    os.replace(tmp, cancel_path(run_id))
    with open(run_path(run_id) + ".lock", "w") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            return "engine"  # the engine sees the marker at its next check and stops itself
        run = load_run(run_id)
        if run.get("status") in FINISHED:
            os.remove(cancel_path(run_id))  # nothing to cancel: leave no marker behind
            return "finished:%s" % run["status"]
        gate = run.get("gate") or {}
        had_orca_gate = bool(gate.get("orcaGateId"))
        close_gate(run, orca or Orca())
        run["status"], run["error"] = "cancelled", reason or "cancelled"
        run["current"], run["finishedAt"] = None, now()
        save(run)
        cleanup_review_worktree(run, orca or Orca())
        gate_out = run["graphState"]["outputs"].get(gate.get("node") or "gate") or {}
        if had_orca_gate and not gate_out.get("orcaGateClosed"):
            return "stopped-gate-open"
        return "stopped"


def removable_worktree(run):
    """The worktree to remove for this run, or None: only a finished review or eval run, only a
    worktree Orca made for it (never `--here`), and only while it still exists."""
    if run.get("workflow") not in DISPOSABLE_WORKFLOWS or run.get("status") not in FINISHED:
        return None
    path, made = run.get("worktree"), run.get("orca") or {}
    if not (made.get("worktree") or made.get("gitWorktree")) or not path or not os.path.isdir(path):
        return None
    return path


def git_worktree_remove(run, path):
    """HOM-728 (review 398ccadd B1): remove a fallback `git worktree add` worktree and its
    branch (named like the worktree folder). True when the worktree is gone."""
    common = sh(["git", "rev-parse", "--path-format=absolute", "--git-common-dir"], cwd=path)[1]
    root = os.path.dirname(common.strip())
    if not common.strip() or not os.path.isdir(root):
        return False
    rc, _ = sh(["git", "worktree", "remove", "--force", path], cwd=root)
    branch = os.path.basename(path.rstrip("/"))
    if rc == 0 and run.get("branch") == branch:
        sh(["git", "branch", "-D", branch], cwd=root)
    return rc == 0 and not os.path.exists(path)


def keep_result_files(run):
    """Copy the agent result files and review files from the worktree's git dir to
    `<RUNS_DIR>/<id>.files/` and point the run at the copies. Regular files only: a symlink
    written by an agent would copy whatever it points to into the registry. OSError on failure."""
    kept = os.path.join(RUNS_DIR, run["id"] + ".files")
    outputs = [s.get("outputs") or {} for s in run.get("steps") or []]
    outputs += list((run.get("graphState") or {}).get("outputs", {}).values())
    sources = set()
    for out in outputs:
        result = out.get("resultFile")
        if result and os.path.dirname(result) != kept:
            git_dir = os.path.dirname(os.path.dirname(result))  # <git dir>/orca/<run>-<node>.result
            sources.add(result)
            sources.update(os.path.join(git_dir, name) for name in REVIEW_FILES)
    copied = set()
    for src in sorted(sources):
        if os.path.isfile(src) and not os.path.islink(src):
            os.makedirs(kept, exist_ok=True)
            shutil.copyfile(src, os.path.join(kept, os.path.basename(src)))
            copied.add(src)
    for out in outputs:
        if out.get("resultFile") in copied:
            out["resultFile"] = os.path.join(kept, os.path.basename(out["resultFile"]))


def cleanup_review_worktree(run, orca, detach=False):
    """Remove the worktree of a finished review or eval run (HOM-709). Call under the run lock,
    after the finished state is saved. Results are copied first (a failed copy keeps the worktree); one
    removal attempt, its answer in `orca.worktreeRemoved`. None when there is nothing to remove,
    or when `detach` handed the removal to another process (it records the answer later)."""
    path = removable_worktree(run)
    if not path:
        return None
    try:
        keep_result_files(run)
    except OSError as exc:
        sys.stderr.write("worktree %s kept: cannot copy the results: %s\n" % (path, exc))
        return False
    save(run)
    if detach:
        try:
            start_detached_cleanup(run["id"])
            return None
        except (OSError, subprocess.CalledProcessError) as exc:
            sys.stderr.write("worktree %s kept: cannot start its removal: %s\n" % (path, exc))
            removed = False
    elif (run.get("orca") or {}).get("gitWorktree"):
        removed = git_worktree_remove(run, path)
    else:
        removed = orca.worktree_remove(path)
    run["orca"]["worktreeRemoved"] = removed
    save(run)
    return removed


def start_detached_cleanup(run_id):
    """`przebieg sprzataj --id` in a session of its own, reparented to init: `orca worktree rm`
    kills the whole session of the worktree's terminals, the engine's too, so ignoring SIGHUP is
    not enough (HOM-722, probed on the server). Output goes to the run's log."""
    env = dict(os.environ)
    env.pop("ORCA_TERMINAL_HANDLE", None)
    with open(run_path(run_id) + ".log", "a", encoding="utf-8") as log:
        subprocess.run(["setsid", "-f", sys.executable,
                        os.path.join(ROOT, "scripts", "orca", "przebieg"), "sprzataj", "--id",
                        run_id], cwd=ROOT, env=env, stdin=subprocess.DEVNULL, stdout=log,
                       stderr=subprocess.STDOUT, check=True)


def cleanup_run_worktree(run_id, orca, wait_s=60):
    """The detached half: wait (at most `wait_s`) for the engine to release the run, then remove
    its worktree. When the lock stays taken, `przebieg sprzataj` picks the worktree up later."""
    import fcntl
    deadline = time.time() + wait_s
    with open(run_path(run_id) + ".lock", "w") as lock:
        while True:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except OSError:
                if time.time() >= deadline:
                    raise WorkflowError("run %s stays locked, worktree kept" % run_id)
                time.sleep(0.2)
        return cleanup_review_worktree(load_run(run_id), orca)


def cleanup_finished_reviews(orca, dry_run=False):
    """One pass over the registry (`przebieg sprzataj`): [(run id, path, removed)] of every
    finished review or eval run whose worktree still exists; `removed` is None in a dry run."""
    import fcntl
    out = []
    for listed in list_runs():
        if not removable_worktree(listed):
            continue
        with open(run_path(listed["id"]) + ".lock", "w") as lock:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except OSError:
                continue  # an engine still owns the run: it removes the worktree itself
            run = load_run(listed["id"])
            path = removable_worktree(run)
            if path:
                out.append((run["id"], path, None if dry_run else
                            cleanup_review_worktree(run, orca)))
    return out


def prepare_worktree(run, orca, repo_root=ROOT, repo_selector="name:homelab"):
    """A fresh worktree per run: Orca's first, then plain `git worktree add`."""
    slug = re.sub(r"[^a-z0-9]+", "-", (run.get("issue") or run["workflow"]).lower()).strip("-")
    name = "%s-%s" % (slug, run["id"][:6])
    base = "origin/" + run["base"]
    sh(["git", "fetch", "origin", run["base"]], cwd=repo_root)
    path = orca.worktree(repo_selector, name, base, issue=run.get("issue"), pr=run.get("pr"))
    if path:
        run["orca"]["worktree"] = True
    else:
        path = os.path.join(repo_root, ".ai", "orca", "worktrees", name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        if run.get("pr"):
            rc, out = sh(["gh", "pr", "view", str(run["pr"]), "--json", "headRefName"], cwd=repo_root)
            head = json.loads(out)["headRefName"] if rc == 0 else None
            if head:
                sh(["git", "fetch", "origin", head], cwd=repo_root)
                rc, out = sh(["git", "worktree", "add", "-B", name, path, "origin/" + head],
                             cwd=repo_root)
        else:
            rc, out = sh(["git", "worktree", "add", "-b", name, path, base], cwd=repo_root)
        if rc != 0:
            raise WorkflowError("git worktree add failed: %s" % out.strip()[-400:])
        run["orca"]["gitWorktree"] = True  # HOM-728: removed with git when a review ends
    run["worktree"] = path
    run["baseSha"] = sh(["git", "rev-parse", base], cwd=repo_root)[1].strip() or None
    run["branch"] = sh(["git", "rev-parse", "--abbrev-ref", "HEAD"], cwd=path)[1].strip()
    return path
