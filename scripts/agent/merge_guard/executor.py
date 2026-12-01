"""The executor of merge-guard (HOM-819 K3, HOM-821 K4): carries out the decisions of the live classes.

Only PRs whose class is live (`tryb.live_classes`, K4: any of A, B, C) get here; every other PR stays
in shadow mode and the old system (`pr-review`, `etap2` through the PR timer) handles it.

What it does per action of `engine.decide` (one action per PR head and tick):
- START/RETRY `run_checks`: `scripts/agent/etap2 <PR>` detached (one result per SHA, read back by
  sources.checks_facts).
- START/RETRY `recenzja_claude`: `scripts/agent/pr-review <PR> --issue-file F --no-wait` with
  `PR_REVIEW_GLOWICA=<sha>` (another head: nothing starts) and `PR_REVIEW_EWALUACJA=none` (the eval
  comes after the review here, never before or next to it); a RETRY adds `PR_REVIEW_PONOWKA=<sha>`,
  the one extra run of that head (pr-review's run limit still applies). Then a detached
  `pr-review --result <run>` posts the verdict; the PR timer's collect sweep is the safety net.
- START/RETRY `recenzja_codex` (class B only, K4): the same with `--drugi` (Orca workflow
  pr-review-b, Codex; its own runs, status „Cezar review B” and run limit). Not a Claude stage:
  a Claude pause does not hold it, a Codex LIMIT pauses only it. Both reviewers of a class B head
  start in one tick; the first FAIL of either returns the PR at once (engine).
- START/RETRY `ewaluacja` (model-prompt paths only, after every required review passed):
  `ewaluacja_pr.zapewnij`. Its state is read every tick by sources.with_eval.
- START/RETRY `ci`: nothing to start (CI runs on push); the key only turns it into a wait.
- RETURN_FOR_FIX, ESCALATE, ASK_OWNER_MERGE: the key; the reporter (github_reporter) writes the
  `merge-guard` status (`failure` or `action_required`) and the checklist comment.
- MERGE (A and B, every gate passed): not run (K5). The key is marked once (`automerge`), so the
  decision turns into WAIT on `scalenie`, the reporter writes `success` and the existing automerge
  merges. DEPLOY: never. Class C is merged by the owner (ASK_OWNER_MERGE), never here.

Every exit code becomes a fact, so no stage waits forever: a started stage (`started`), a stored
result (PASS, FAIL, `nieznane`, LIMIT) or no key at all (the head moved). A started stage with no
trace after WATCHDOG seconds gets a stored `nieznane`, which the engine retries once, then escalates.

Idempotent: the key `mg:<pr>:<sha>:...` of an action is written to `executor.json` (next to the
decision log, /var/lib/merge-guard) before its process starts, so neither the next tick nor a
restart starts it again. The service unit has KillMode=process: a restart leaves the detached
workers running.
"""
import json
import os
import re
import subprocess
import sys
import time
from dataclasses import replace

from . import sources
from .model import Action, Result, Stage, State
from .sources import ROOT

STATE_FILE = "executor.json"
WATCHDOG = 30 * 60          # s: a started stage with no running marker and no result
START_TIMEOUT = 420         # s for `pr-review --no-wait` (as the PR timer gives it)
LINEAR_TIMEOUT = 60
AGENT = os.path.join(ROOT, "scripts", "agent")
PR_REVIEW = os.path.join(AGENT, "pr-review")
ETAP2 = os.path.join(AGENT, "etap2")
LINEAR = os.path.join(AGENT, "linear")
HOM = re.compile(r"\bHOM-\d+\b")
STARTED_RUN = re.compile(r"started run ([0-9a-f][0-9a-f-]{7,})")
RUN_ID = re.compile(r"[0-9a-f][0-9a-f-]{7,63}")
STARTS = (Action.START, Action.RETRY)
REPORTED = (Action.RETURN_FOR_FIX, Action.ESCALATE, Action.ASK_OWNER_MERGE)
REVIEW_STAGES = (Stage.REVIEW_CLAUDE, Stage.REVIEW_CODEX)
SECOND = "--drugi"  # pr-review's second review of a class B PR (Codex, HOM-586)


class ExecViolation(Exception):
    """A command line that is not one of the executor's."""


def check_exec(argv):
    """The only processes the executor may start."""
    py, script, rest = (argv[0], argv[1], list(argv[2:])) if len(argv) >= 2 else (None, None, [])
    ok = py == sys.executable and (
        (script == LINEAR and len(rest) == 2 and rest[0] == "get" and HOM.fullmatch(rest[1]))
        or (script == ETAP2 and len(rest) == 1 and rest[0].isdigit())
        or (script == PR_REVIEW and len(rest) in (4, 5) and rest[0].isdigit()
            and rest[1] == "--issue-file" and rest[3] == "--no-wait"
            and rest[4:] in ([], [SECOND]))
        or (script == PR_REVIEW and len(rest) == 2 and rest[0] == "--result"
            and RUN_ID.fullmatch(rest[1])))
    if not ok:
        raise ExecViolation(" ".join(map(str, argv)))
    return argv


def review_outcome(code, stdout="", stderr=""):
    """(what, Result state or None, run id or None, detail) of a `pr-review --no-wait` start.
    what: `started`, `exists` (the head has a run: its status tells), `moved` (no key: next tick),
    or `result` (a stored result)."""
    text = (stderr or "").strip()[-200:]
    if code == 0:
        m = STARTED_RUN.search(stdout or "")
        if m:
            return "started", None, m.group(1), "przebieg %s" % m.group(1)[:8]
        return "result", State.UNKNOWN, None, "pr-review: no run id in the answer"
    if code == 6:
        return "exists", None, None, "the head already has a run: %s" % text
    if code == 12:
        return "moved", None, None, "the head moved"
    if code == 7:
        return "result", State.LIMIT, None, "usage limit: %s" % text
    if code == 8:  # form findings or a failed stage 2 (the etap2 file says so too): back for a fix
        return "result", State.FAIL, None, "pr-review exit 8: %s" % text
    if code == 5:  # pr-review's own run limit: `nieznane`, the second one escalates
        return "result", State.UNKNOWN, None, "pr-review run limit (exit 5): %s" % text
    return "result", State.UNKNOWN, None, "pr-review exit %s: %s" % (code, text)


eval_fact = sources.eval_fact


def _run(argv, **kw):
    return subprocess.run(check_exec(argv), cwd=ROOT, capture_output=True, text=True,
                          encoding="utf-8", **kw)


def _spawn(argv, log, env=None):
    """A detached process (its own session): a restart of merge-guard does not end it."""
    check_exec(argv)
    os.makedirs(os.path.dirname(log) or ".", exist_ok=True)
    with open(log, "a", encoding="utf-8") as out:
        subprocess.Popen(argv, cwd=ROOT, stdout=out, stderr=subprocess.STDOUT,
                         stdin=subprocess.DEVNULL, start_new_session=True,
                         env=dict(os.environ, **(env or {})))


class Executor:
    """Carries out the decisions of live PRs; keeps keys and its own results in one file."""

    def __init__(self, path, gh=None, run=_run, spawn=_spawn, eval_start=None,
                 clock=time.time, out=print):
        self.path, self.gh, self.run, self.spawn = path, gh, run, spawn
        self.eval_start = eval_start
        self.clock, self.out = clock, out
        self.state = self._load()

    # ---------- state ----------
    def _load(self):
        try:
            with open(self.path, encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict) and isinstance(data.get("keys"), dict) \
                    and isinstance(data.get("results"), list):
                return data
        except (OSError, ValueError):
            pass
        return {"keys": {}, "results": []}

    def _save(self):
        directory = os.path.dirname(self.path) or "."
        os.makedirs(directory, exist_ok=True)
        with open(self.path + ".tmp", "w", encoding="utf-8") as f:
            json.dump(self.state, f, sort_keys=True)
            f.flush()
            os.fsync(f.fileno())
        os.replace(self.path + ".tmp", self.path)

    def _logdir(self):
        return os.path.dirname(self.path) or "."

    def done(self, pr):
        return frozenset(k for k, v in self.state["keys"].items() if v.get("pr") == pr)

    def stored(self, pr):
        out = []
        for r in self.state["results"]:
            if r.get("pr") != pr:
                continue
            try:
                out.append(Result(r["sha"], Stage(r["stage"]), State(r["state"]), float(r["at"]),
                                  reset_at=r.get("reset_at"), detail=r.get("detail") or ""))
            except (KeyError, ValueError, TypeError):
                continue
        return tuple(out)

    def _store(self, pr, sha, stage, state, detail, reset_at=None):
        self.state["results"].append({"pr": pr, "sha": sha, "stage": stage.value,
                                      "state": state.value, "at": self.clock(),
                                      "reset_at": reset_at, "detail": detail[:300]})

    def forget(self, open_prs):
        """Drop keys and results of PRs that are no longer open."""
        keep = set(open_prs)
        self.state["keys"] = {k: v for k, v in self.state["keys"].items() if v.get("pr") in keep}
        self.state["results"] = [r for r in self.state["results"] if r.get("pr") in keep]
        self._save()

    # ---------- facts ----------
    def augment(self, facts):
        """The facts of a live PR plus what the executor knows: its keys (`done`), its stored
        results, and a `nieznane` for a started stage that left no trace within WATCHDOG. The eval
        reading comes with the facts (sources.with_eval)."""
        now = self.clock()
        results = list(facts.results) + list(self.stored(facts.pr))
        running = set(facts.running)
        changed = False
        for key, rec in self.state["keys"].items():
            if rec.get("pr") != facts.pr or rec.get("sha") != facts.sha \
                    or rec.get("outcome") not in ("started", "starting", "noop", "exists"):
                continue
            stage = Stage(rec["stage"])
            # only a newer fact answers a start (also exit 6: an older LIMIT must not silence it)
            if (facts.sha, stage) in running or any(
                    r.sha == facts.sha and r.stage == stage and r.at >= rec["ts"] for r in results):
                continue
            if now - rec["ts"] < WATCHDOG:
                continue
            rec["outcome"] = "watchdog"
            self._store(facts.pr, facts.sha, stage, State.UNKNOWN,
                        "no trace of the started stage after %d min" % (WATCHDOG // 60))
            results.append(self.stored(facts.pr)[-1])
            changed = True
        if changed:
            self._save()
        return replace(facts, results=tuple(results), running=frozenset(running),
                       done=facts.done | self.done(facts.pr))

    # ---------- actions ----------
    def execute(self, facts, decision, meta=None):
        """Carry out the decision of one live PR head. Returns the log records of what ran."""
        action = decision.action
        if action in (Action.MERGE, Action.DEPLOY):
            return self._hand_over(facts, decision)
        if action not in STARTS + REPORTED:
            return []
        records, ctx = [], dict(meta or {})
        keys = list(decision.keys) or [None]
        stages = list(decision.stages) or [None]
        for i, stage in enumerate(stages):
            key = keys[i] if i < len(keys) else keys[-1]
            if key is None or key in self.state["keys"]:
                continue
            if action in REPORTED:
                self._mark(key, facts, stage, action, "reported",
                           "the reporter writes the merge-guard status and the checklist")
                records.append(self._record(decision, key, stage, "reported", ""))
                continue
            records.append(self._start(facts, decision, key, stage, ctx))
        return [r for r in records if r]

    def _hand_over(self, facts, decision):
        """MERGE of a class A or B head (K4): merge-guard does not merge (K5). The key is marked
        once, so the next decision is WAIT on `scalenie` (status `success`) and the log says it
        once; the existing automerge merges. DEPLOY and anything of class C: refused, once."""
        stage = decision.stages[0] if decision.stages else None
        key = decision.keys[0] if decision.keys else None
        if key is None or key in self.state["keys"]:
            return []
        if decision.action == Action.MERGE and decision.klasa in ("A", "B"):
            outcome, detail = "automerge", ("K4: every gate passed, status success; the existing "
                                            "automerge merges (merge-guard merges from K5)")
        else:
            outcome, detail = "refused", "K4 never merges class C or deploys"
        self._mark(key, facts, stage, decision.action, outcome, detail)
        return [self._record(decision, key, stage, outcome, detail)]

    def _mark(self, key, facts, stage, action, outcome, detail):
        self.state["keys"][key] = {"pr": facts.pr, "sha": facts.sha,
                                   "stage": stage.value if stage else None,
                                   "action": action.value, "ts": self.clock(),
                                   "outcome": outcome, "detail": detail[:300]}
        self._save()

    def _record(self, decision, key, stage, outcome, detail):
        return {"pr": decision.pr, "sha": decision.sha, "stage": stage.value if stage else None,
                "action": decision.action.value, "klasa": decision.klasa, "executed": True,
                "key": key, "outcome": outcome, "reason": detail[:300], "mode": "live"}

    def _start(self, facts, decision, key, stage, meta):
        # at most once: the key is on disk before anything starts
        self._mark(key, facts, stage, decision.action, "starting", "")
        try:
            if stage == Stage.CHECKS:
                outcome, detail = self._start_checks(facts)
            elif stage in REVIEW_STAGES:
                outcome, detail = self._start_review(facts, decision, meta, stage)
            elif stage == Stage.EVAL:
                outcome, detail = self._start_eval(facts)
            else:  # CI runs on push, the intake is read on every tick: nothing to start
                outcome, detail = "noop", "nothing to start: %s comes by itself" % (
                    stage.value if stage else "-")
        except ExecViolation:
            raise
        except Exception as e:  # noqa: BLE001 - a failed start is a `nieznane`, never a crash
            outcome, detail = "result", "start failed: %s" % str(e)[:200]
            self._store(facts.pr, facts.sha, stage, State.UNKNOWN, detail)
        if outcome == "moved":
            del self.state["keys"][key]
        else:
            self.state["keys"][key].update(outcome=outcome, detail=detail[:300])
        self._save()
        return self._record(decision, key, stage, outcome, detail)

    def _start_checks(self, facts):
        self.spawn([sys.executable, ETAP2, str(facts.pr)],
                   os.path.join(self._logdir(), "etap2-%d.log" % facts.pr))
        return "started", "etap2 %d" % facts.pr

    def _issue_file(self, number, meta):
        """The Linear text of the PR's issue, fetched once per execute call (both reviewers of a
        class B head share it)."""
        if meta.get("_issue_file"):
            return meta["_issue_file"]
        m = HOM.search(meta.get("title") or "") or HOM.search(meta.get("body") or "")
        if not m:
            raise ValueError("no HOM-xx in the PR title or body")
        r = self.run([sys.executable, LINEAR, "get", m.group(0)], timeout=LINEAR_TIMEOUT)
        if r.returncode or len((r.stdout or "").strip()) < 20:
            raise ValueError("linear get %s: exit %s" % (m.group(0), r.returncode))
        path = os.path.join(self._logdir(), "issue-%s.md" % m.group(0))
        with open(path, "w", encoding="utf-8") as f:
            f.write(r.stdout)
        meta["_issue_file"] = path
        return path

    def _start_review(self, facts, decision, meta, stage=Stage.REVIEW_CLAUDE):
        issue_file = self._issue_file(facts.pr, meta)
        env = {"PR_REVIEW_GLOWICA": facts.sha, "PR_REVIEW_EWALUACJA": "none",
               "MERGE_GUARD_EXECUTOR": "1"}
        if decision.action == Action.RETRY:
            env["PR_REVIEW_PONOWKA"] = facts.sha
        try:
            argv = [sys.executable, PR_REVIEW, str(facts.pr), "--issue-file", issue_file, "--no-wait"]
            if stage == Stage.REVIEW_CODEX:
                argv.append(SECOND)
            r = self.run(argv, timeout=START_TIMEOUT, env=dict(os.environ, **env))
            code, stdout, stderr = r.returncode, r.stdout, r.stderr
        except subprocess.TimeoutExpired:
            code, stdout, stderr = None, "", "timeout after %d s" % START_TIMEOUT
        what, state, run_id, detail = review_outcome(code, stdout, stderr)
        if what == "started":
            self.spawn([sys.executable, PR_REVIEW, "--result", run_id],
                       os.path.join(self._logdir(), "review%s-%d.log" % (
                           "-b" if stage == Stage.REVIEW_CODEX else "", facts.pr)))
        elif what == "result":
            self._store(facts.pr, facts.sha, stage, state, detail)
        return what, detail

    def _start_eval(self, facts):
        if self.eval_start is None:
            from . import _eval  # the import of ewaluacja_pr only where an eval starts
            self.eval_start = _eval.zapewnij(self.gh)
        stan, opis = self.eval_start(facts.pr, facts.sha)
        state, busy = eval_fact(stan)
        if busy:
            return "started", "ewaluacja: %s" % opis
        if state is None:
            state = State.UNKNOWN
        self._store(facts.pr, facts.sha, Stage.EVAL, state, "ewaluacja %s: %s" % (stan, opis))
        return "result", "ewaluacja %s" % stan


def state_path(log):
    return os.path.join(os.path.dirname(log), STATE_FILE)


__all__ = ["Executor", "ExecViolation", "check_exec", "review_outcome", "eval_fact", "state_path",
           "WATCHDOG", "STATE_FILE"]
