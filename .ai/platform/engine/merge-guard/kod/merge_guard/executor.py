"""The executor of merge-guard (HOM-819, HOM-821, HOM-824): carries out the decisions of live PRs.

Every class is live (`tryb.live_classes`); under the fuse SHADOW_MODE=all nothing gets here and the
sessions run `pr-review` and `automerge` themselves (the PR timer no longer starts reviews, K7).

What it does per action of `engine.decide` (one action per PR head and tick):
- START/RETRY `run_checks`: `.ai/platform/engine/pr-flow/kod/etap2 <PR>` detached (one result per SHA, read back by
  sources.checks_facts).
- START/RETRY `recenzja_claude`: `.ai/platform/engine/pr-flow/kod/pr-review <PR> --issue-file F --no-wait` with
  `PR_REVIEW_GLOWICA=<sha>` (another head: nothing starts), `PR_REVIEW_EWALUACJA=none` (pr-review
  starts no eval) and, on a model-prompt head, `MERGE_GUARD_EWALUACJA=<detail>` of the eval PASS of
  this head (HOM-1206: the eval runs first, both reviewers read it); a RETRY adds `PR_REVIEW_PONOWKA=<sha>`,
  the one extra run of that head (pr-review's run limit still applies), and
  `PR_REVIEW_LIMIT` = the round budget + final head + syncs is that limit (HOM-1250). Then a detached
  `pr-review --result <run>` posts the verdict; the PR timer's collect sweep is the safety net
  (it collects a run whose status still says „Recenzja trwa”).
- START/RETRY `recenzja_b` (class B only): the same with `--drugi` (Orca workflow
  pr-review-b; its own runs, status „Orca review B” and run limit).
  In CLAUDE_STAGES since HOM-1341
  (Claude Sonnet since HOM-1334): it shares the Claude pause. Both reviewers of a class B head
  start in one tick; the first FAIL of either returns the PR at once (engine).
- START/RETRY `ewaluacja` (model-prompt paths only, after CI and run_checks, before the reviews):
  `ewaluacja_pr.zapewnij`. Its state is read every tick by sources.with_eval.
- START/RETRY `ci`: nothing to start (CI runs on push); the key only turns it into a wait.
- RETURN_FOR_FIX, ESCALATE, ASK_OWNER_MERGE: the key; the reporter (github_reporter) writes the
  `merge-guard` status (`failure` or `action_required`) and the checklist comment.
- MERGE (A and B, every gate passed): the key is marked once (`automerge`), so the decision turns
  into WAIT on `scalenie` and the reporter writes `success`. Class C is merged by the owner
  (ASK_OWNER_MERGE), never here: only `tryb.MERGING` (A, B) reaches the merge.
- The merge (HOM-824; a live PR only, so never under the fuse): in the same tick once
  the reporter wrote `success` on the head (HOM-861, `merge_now`), else on the next WAIT on
  `scalenie` (so `success` is always reported before the merge), the executor runs
  `.ai/platform/engine/pr-flow/kod/automerge <PR>` with `MERGE_GUARD_EXECUTOR=1` (the same gates, the squash pinned to the head SHA) under the
  key `mg:<pr>:<sha>:automerge`, written before the start. The merge counts only when `pulls/<n>`
  says `merged`. Anything else (refused, a conflict, the branch behind main, the kill switch, an API
  error, a timeout) is a stored `nieznane` of `scalenie`: never a FAIL, so no fix round burns; the
  engine's one retry rule (`engine.after_unknown`) runs it once more (`...:automerge:retry`), then
  asks the owner. A key
  left `starting` by a crash is settled by reading the PR (`follow`), never by a blind retry.
  After a merge (owner D4, HOM-861) `advance` fast-forwards the worktree main-ro to origin/main
  under the lock of ct103-zadanie (`advance_checkout`); only when merge-guard runs from main-ro.
- After the merge (`follow`, every tick, also with no live class and during a Claude pause): one
  entry per merged PR in `wdrozenia` (wdrozenie.py). Class B hands the deploy to homelab-renowacja
  (`mg:<pr>:<merge_sha>:deploy`), reads its result comments and records `...:smoke` and, after a
  smoke FAIL, `...:rollback` (renowacja rolls back at once and opens the owner's issue). The
  checklist comment of the PR gets the result.

Every exit code becomes a fact, so no stage waits forever: a started stage (`started`), a stored
result (PASS, FAIL, `nieznane`, LIMIT) or no key at all (the head moved). A started stage with no
trace after WATCHDOG seconds gets a stored `nieznane`, which the engine retries once, then escalates.
A passing GitHub API error is no `nieznane` within one window per (PR, head, stage)
(MAX_API_RETRIES errors and API_RETRY_WINDOW seconds); past it every such error is one (HOM-888).

Idempotent: the key `mg:<pr>:<sha>:...` of an action is written to `executor.json` (next to the
decision log, /var/lib/merge-guard) before its process starts, so neither the next tick nor a
restart starts it again. The service unit has KillMode=process: a restart leaves the detached
workers running.
"""
import contextlib
import hashlib
import json
import os
import re
import subprocess
import sys
import time
from dataclasses import replace

from . import engine, sources, tryb, wdrozenie
from .github_reporter import backoff
from .model import (CLOSES, FORM_DETAIL, FORM_RETURN, PREFLIGHT_DETAIL, RUN_LIMIT_DETAIL, Action, Result, Stage,
                    State)
from .sources import ROOT

STATE_FILE = "executor.json"
WATCHDOG = 30 * 60          # s: a started stage with no running marker and no result
START_TIMEOUT = 420         # s for `pr-review --no-wait` (as the PR timer gives it)
LINEAR_TIMEOUT = 60
PR_REVIEW = os.path.join(ROOT, sources._agent("pr-review"))
ETAP2 = os.path.join(ROOT, sources._agent("etap2"))
AUTOMERGE = os.path.join(ROOT, sources._agent("automerge"))
RENOWACJA = os.path.join(ROOT, ".ai", "platform", "services", "smoke", "kod", "renowacja.py")
MERGE_TIMEOUT = 900         # s for one automerge call (gh reads, check_forma, the merge)
MERGES_PER_TICK = 1         # HOM-1185: automerge calls per tick (a queue of Renovate PRs merges one by one)
LINEAR = os.path.join(ROOT, sources._agent("linear"))
HOM = re.compile(r"\bHOM-\d+\b")
STARTED_RUN = re.compile(r"started run ([0-9a-f][0-9a-f-]{7,})")
RUN_ID = re.compile(r"[0-9a-f][0-9a-f-]{7,63}")
STARTS = (Action.START, Action.RETRY)
REPORTED = (Action.RETURN_FOR_FIX, Action.ESCALATE, Action.ASK_OWNER_MERGE)
REVIEW_STAGES = (Stage.REVIEW_CLAUDE, Stage.REVIEW_B)
SECOND = "--drugi"  # pr-review's second review of a class B PR (review B, HOM-586; Claude Sonnet since HOM-1334)
MERGE_ACTION = "AUTOMERGE"  # the action of a merge key in executor.json
# HOM-846: a gh call of pr-review (`die(2, "gh …")`) or automerge (`automerge: gh …`, exit 2; `gh pr
# merge failed`, exit 5) that failed for a passing reason of GitHub's API: 5xx, 429/rate limit, a
# network error or timeout. Never a 4xx answer, a closed PR or a process failure.
GH_CALL = re.compile(r"(?:pr-review|automerge): gh |automerge: gh pr merge failed:")
API_TRANSIENT = re.compile(
    r"HTTP 5\d\d|HTTP 429|Bad Gateway|Service Unavailable|Gateway Time-?out|"
    r"i/o timeout|timed out|deadline exceeded|Client\.Timeout|connection (?:reset|refused)|"
    r"error connecting to|could not resolve|no such host|network is unreachable|TLS handshake|"
    r"unexpected EOF|\": EOF\b", re.I)
# gh reports the primary and the secondary rate limit as HTTP 403: passing, whatever the 4xx code
RATE_LIMIT = re.compile(r"rate limit", re.I)
API_EXITS = {2, 5}
API_PERMANENT = re.compile(r"HTTP 4(?!29)\d\d")
# HOM-861: the merge right after the `merge-guard` status was written (the same tick): GitHub may
# not see that required status yet. Passing too; a status that never shows ends after the window.
# HOM-847: gh's own wording of the same refusal; `merge-guard` is the only required context of main.
STATUS_LAG = re.compile(r"automerge: gh pr merge failed:.*(?:[Rr]equired status check.*"
                        r"(?:is expected|is in progress|pending)|"
                        r"the base branch policy prohibits the merge)")
# a passing API error is retried until both: more than MAX_API_RETRIES errors and API_RETRY_WINDOW
# seconds since the first of them (HOM-861: about 1 h whatever the tick, 60 s or 300 s); then the
# normal `nieznane` path, a failure never hides. One window per (PR, head, stage), never renewed
# (HOM-888): after it every API error is a `nieznane` of the one retry rule.
MAX_API_RETRIES = 12
API_RETRY_WINDOW = 3600
# HOM-861 (owner D4): after its own merge merge-guard fast-forwards the worktree it runs from
MAIN_RO = os.path.join(".claude", "worktrees", "main-ro")
GIT_TIMEOUT = 60
ADVANCE_TRIES = 10          # ticks: a pending main-ro move (busy lock, git error) is tried again
SYNC_CONFLICT_TEXT = "merge conflict between base and head"  # GitHub's 422 of update-branch
SYNC_TIMEOUT = 60           # s for the one update-branch call (HOM-864)
SYNC_PATH = re.compile(r"repos/\{owner\}/\{repo\}/pulls/\d+/update-branch")
SYNC_PIN = re.compile(r"expected_head_sha=[0-9a-f]{40}")
GIT_STEPS = (["fetch", "-q", "origin", "main"], ["merge-base", "--is-ancestor", "HEAD", "origin/main"],
             ["checkout", "-q", "--detach", "origin/main"])


def _renamed(text):
    """HOM-1341: executor.json of an engine before the rename names review B `recenzja_codex` in
    stage fields and in the keys (`mg:<pr>:<sha>:recenzja_codex:…`, api `<pr>:<sha>:recenzja_codex`).
    Read as `recenzja_b`, an in-flight head keeps its START and ESCALATE keys (no second run or ask);
    the next save writes the new name."""
    return text.replace('recenzja_codex', Stage.REVIEW_B.value)


def is_round_key(key):
    """HOM-865: a key that counts fix rounds: a return, a burned head, the owner ask of a budget."""
    return key.endswith(engine.ROUND_SUFFIXES) or ":rounds:" in key


class ExecViolation(Exception):
    """A command line that is not one of the executor's."""


def main_ro(root):
    """`root` when it is the worktree main-ro (CT 103), else None: a test or dev checkout never
    moves (HOM-861)."""
    real = os.path.realpath(root)
    return root if real.endswith(os.sep + MAIN_RO) or real.endswith("/" + MAIN_RO.replace(os.sep, "/")) \
        else None


def sync_argv(gh, pr, sha):
    """HOM-864: GitHub's update-branch of a PR head behind origin/main, pinned to that head."""
    return [gh, "api", "--method", "PUT", "repos/{owner}/{repo}/pulls/%d/update-branch" % pr,
            "-f", "expected_head_sha=%s" % sha]


def check_exec(argv):
    """The only processes the executor may start."""
    if argv and os.path.basename(str(argv[0])) == "gh":  # HOM-864: update-branch, nothing else
        if not (len(argv) == 7 and list(argv[1:4]) == ["api", "--method", "PUT"]
                and SYNC_PATH.fullmatch(argv[4]) and argv[5] == "-f" and SYNC_PIN.fullmatch(argv[6])):
            raise ExecViolation(" ".join(map(str, argv)))
        return argv
    if argv and argv[0] == "git":  # HOM-861: the three steps of the main-ro fast-forward
        if not (len(argv) >= 4 and argv[1] == "-C" and main_ro(argv[2])
                and list(argv[3:]) in [list(s) for s in GIT_STEPS]):
            raise ExecViolation(" ".join(map(str, argv)))
        return argv
    py, script, rest = (argv[0], argv[1], list(argv[2:])) if len(argv) >= 2 else (None, None, [])
    ok = py == sys.executable and (
        (script == LINEAR and len(rest) == 2 and rest[0] == "get" and HOM.fullmatch(rest[1]))
        or (script == ETAP2 and len(rest) == 1 and rest[0].isdigit())
        or (script == PR_REVIEW and len(rest) in (4, 5) and rest[0].isdigit()
            and rest[1] == "--issue-file" and rest[3] == "--no-wait"
            and rest[4:] in ([], [SECOND]))
        or (script == PR_REVIEW and len(rest) == 2 and rest[0] == "--result"
            and RUN_ID.fullmatch(rest[1]))
        or (script == AUTOMERGE and len(rest) == 1 and rest[0].isdigit()))
    if not ok:
        raise ExecViolation(" ".join(map(str, argv)))
    return argv


@contextlib.contextmanager
def flock_nb(path):
    """flock(2) on `path` without waiting: yields True when held. The same lock as `flock -w 120 9`
    in ct103-zadanie (a POSIX record lock would not exclude it). Never waits: the timer holds it
    up to 120 s, and a busy lock only means the timer moves main-ro itself."""
    import fcntl  # Linux only; imported here so the tests run on any host
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT, 0o644)
    try:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            yield False
            return
        yield True
    finally:
        os.close(fd)  # closing the descriptor releases the lock


def advance_checkout(root, lock_path, run=None, out=print, lock=flock_nb):
    """HOM-861 (owner D4): fast-forward the worktree main-ro to origin/main, like ct103-zadanie but
    only forward. Returns `moved`, `not_ff` (HEAD is not an ancestor: left alone), `busy` (the lock
    is held: the timer does it) or `failed` (a git step failed: the checkout as it was)."""
    run = run or _run
    try:
        with lock(lock_path) as held:
            if not held:
                out("merge-guard: main-ro: lock busy, left to the ct103-zadanie timer")
                return "busy"
            for step in GIT_STEPS:
                argv = check_exec(["git", "-C", root] + list(step))
                try:
                    r = run(argv, timeout=GIT_TIMEOUT)  # _run captures the output
                    code, err = r.returncode, (r.stderr or "").strip()[-200:]
                except (OSError, subprocess.SubprocessError) as e:
                    code, err = -1, str(e)[:200]
                if step[0] == "merge-base" and code == 1:
                    out("merge-guard: main-ro: HEAD is not an ancestor of origin/main, left alone")
                    return "not_ff"
                if code:
                    out("merge-guard: main-ro: git %s failed (%s): %s" % (step[0], code, err))
                    return "failed"
    except OSError as e:
        out("merge-guard: main-ro: lock %s: %s" % (lock_path, e))
        return "failed"
    out("merge-guard: main-ro moved to origin/main after a merge")
    return "moved"


def merge_detail(code, stdout="", stderr=""):
    """Why an automerge call did not merge (Polish, for the checklist and the log)."""
    text = ((stdout or "") + "\n" + (stderr or "")).strip()
    lines = [x.strip(" -") for x in text.splitlines() if x.strip()]
    tail = "; ".join(lines[-3:])[:240]
    if code is None:
        return "automerge: przekroczony czas %d s" % MERGE_TIMEOUT
    if code == 3:
        return "automerge wyłączony (wyłącznik automerge-disabled): " + tail
    if code == 4 and "origin/main" in text:
        return "gałąź za main: zaktualizuj gałąź (nowy head przejdzie bramy od nowa): " + tail
    if code == 4:
        return "automerge odmówił: " + tail
    if code == 5:
        return "scalenie nie powiodło się (konflikt z main albo nowy commit): " + tail
    return "automerge kod %s: %s" % (code, tail)


def github_api_transient(code, stderr=""):
    """HOM-846: True when a pr-review or automerge call failed on a passing GitHub API error, so
    the process did not do its work and the same action may simply run again next tick."""
    text = stderr or ""
    if code not in API_EXITS or not GH_CALL.search(text):
        return False
    if RATE_LIMIT.search(text) or STATUS_LAG.search(text):
        return True
    return bool(API_TRANSIENT.search(text)) and not API_PERMANENT.search(text)


FORM_STOP = re.compile(r"^pr-review: PR #\d+ breaks form rules ", re.M)  # form_check and evidence rows
FORM_LIMIT = 2000


def body_hash(body):
    return hashlib.sha1((body or "").encode("utf-8")).hexdigest()


def review_outcome(code, stdout="", stderr=""):
    """(what, Result state or None, run id or None, detail) of a `pr-review --no-wait` start.
    what: `started`, `exists` (the head has a run: its status tells), `moved` (no key: next tick),
    or `result` (a stored result)."""
    text = (stderr or "").strip()[-200:]
    # HOM-846: not started, no fact, the key is released. pr-review dies on a gh call only before
    # it creates the run (after it only `set_status`, which warns); a printed run id still wins.
    if github_api_transient(code, stderr):
        m = STARTED_RUN.search(stdout or "")
        if m:
            return "started", None, m.group(1), "przebieg %s (mimo błędu API GitHuba)" % m.group(1)[:8]
        return "api", None, None, "błąd API GitHuba: %s" % text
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
    if code == 8 and FORM_STOP.search(stderr or ""):  # HOM-2222: the PR form, with its rows
        rows = [x.strip() for x in (stderr or "").splitlines()
                if x.startswith("E: ") and not x.startswith("E: warning (not FAIL): ")]
        return "result", State.FAIL, None, "\n".join([FORM_DETAIL] + rows)[:FORM_LIMIT]
    if code == 8:  # form findings or a failed stage 2 (the etap2 file says so too): back for a fix
        return "result", State.FAIL, None, "%s: %s" % (PREFLIGHT_DETAIL, text)
    if code == 5:  # HOM-1188: pr-review's own run limit: the engine reads the detail, no retry
        return "result", State.UNKNOWN, None, "%s: %s" % (RUN_LIMIT_DETAIL, text)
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
                 clock=time.time, out=print, github=None, notes=None, renowacja=None, advance=None):
        self.path, self.gh, self.run, self.spawn = path, gh, run, spawn
        self.advance = advance  # HOM-861: called after each merge (main-ro fast-forward), or None
        self._advance_left = 0  # HOM-861: ticks left to retry a pending main-ro move
        self.eval_start = eval_start
        self.clock, self.out = clock, out
        # GitHub GETs (sources.GitHub), the reporter (checklist comment) and renowacja's dirs
        self.github = github if github is not None else (sources.GitHub(gh) if gh else None)
        self.notes, self._renowacja = notes, renowacja
        self.merges_left = None  # HOM-1185: automerge calls left this tick (tick sets it), None = any
        self.state = self._load()

    # ---------- state ----------
    def _load(self):
        try:
            with open(self.path, encoding="utf-8") as f:
                data = json.loads(_renamed(f.read()))
            if isinstance(data, dict) and isinstance(data.get("keys"), dict) \
                    and isinstance(data.get("results"), list):
                if not isinstance(data.get("wdrozenia"), dict):
                    data["wdrozenia"] = {}
                if not isinstance(data.get("api"), dict):
                    data["api"] = {}
                return data
        except (OSError, ValueError):
            pass
        return {"keys": {}, "results": [], "wdrozenia": {}, "api": {}}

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

    def round_keys(self, pr):
        """HOM-865: the keys that count fix rounds (return, burned, the owner ask of a budget). They
        join the facts of a PR also when it is not live (fuse), so spent rounds keep counting."""
        return frozenset(k for k in self.done(pr) if is_round_key(k))

    def record_rounds(self, facts, decision):
        """HOM-865: for a PR that is not live (the fuse) only the round keys of a RETURN_FOR_FIX or
        an ESCALATE are written to this file: no process starts and nothing is written to GitHub
        (the reporter writes the status as always), so a round spent under the fuse still counts.
        A return is recorded as `:burned`, never as the return key: nothing was returned, and a
        reverted engine would read that key as done (review B4 of 4b6f5e0)."""
        if decision.action not in (Action.RETURN_FOR_FIX, Action.ESCALATE):
            return []
        stage = decision.stages[0] if decision.stages else None
        records = []
        for key in decision.keys:
            if key and key.endswith((":return", engine.GRANTED_RETURN)):
                key = key.rsplit(":", 1)[0] + engine.BURNED
            if key and is_round_key(key) and key not in self.state["keys"]:
                self._mark(key, facts, stage, decision.action, "shadow",
                           "fuse: the round is recorded, nothing runs")
                records.append(self._record(decision, key, stage, "shadow", ""))
        return records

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
                                      "reset_at": reset_at,
                                      "detail": detail[:FORM_LIMIT if detail.startswith(FORM_DETAIL) else 300]})

    def forget(self, open_prs):
        """Drop keys and results of PRs that are no longer open. A merge key left `starting` stays
        until `follow` settled it (K5); the deploy entries have their own lifetime."""
        keep = set(open_prs)
        kept = {}
        for k, v in self.state["keys"].items():
            if v.get("pr") in keep or (v.get("action") == MERGE_ACTION
                                       and v.get("outcome") == "starting"):
                kept[k] = v
            elif is_round_key(k):
                # HOM-865: a reopened PR keeps its rounds, but a return of a closed PR is kept as
                # `:burned`, which a reverted engine ignores (review B4 of bf93d1c)
                if k.endswith((":return", engine.GRANTED_RETURN)):
                    k = k.rsplit(":", 1)[0] + engine.BURNED
                kept.setdefault(k, v)
        self.state["keys"] = kept
        self.state["results"] = [r for r in self.state["results"] if r.get("pr") in keep]
        self.state["api"] = {k: v for k, v in self.state.get("api", {}).items()
                             if int(k.split(":")[0]) in keep}
        self._save()

    # ---------- facts ----------
    def _plan_retry(self, facts, body):
        """HOM-2335: the head's stage 2 failed only on the deploy plan of another body: start etap2,
        which keeps its saved checks and reads the plan again. One start per (head, body), its key on
        disk first. Returns whether it is this body's turn."""
        now = hashlib.sha256(body.encode("utf-8")).hexdigest()  # etap2.body_hash
        key = "mg:%d:%s:plan:%s" % (facts.pr, facts.sha, now[:16])
        if key in self.state["keys"] or not any(
                r.sha == facts.sha and r.stage == Stage.CHECKS and r.plan_body not in (None, now)
                for r in facts.results):
            return False
        # the outcome is none of the watchdog's: a recompute that left no trace keeps the FAIL
        self._mark(key, facts, Stage.CHECKS, Action.RETRY, "plan", "edited PR body")
        try:
            self._start_checks(facts)
        except (OSError, subprocess.SubprocessError) as e:
            self.out("merge-guard: plan of PR #%d not recomputed: %s" % (facts.pr, str(e)[:200]))
        return True

    def _form_retry(self, facts, body):
        """HOM-2222: an edited body undoes the head's form FAIL, so the stage starts again: one
        attempt per (head, body). With _plan_retry also a review start that the failed stage 2
        stopped. Returns whether anything was dropped."""
        plan = self._plan_retry(facts, body)
        stale = [r for r in self.state["results"]
                 if r.get("pr") == facts.pr and r.get("sha") == facts.sha
                 and (r.get("body") not in (None, body_hash(body))
                      or plan and (r.get("detail") or "").startswith(PREFLIGHT_DETAIL))]
        if not stale:
            return False
        self.state["results"] = [r for r in self.state["results"] if r not in stale]
        prefixes = tuple("mg:%d:%s:%s:" % (facts.pr, facts.sha, r["stage"]) for r in stale)
        self.state["keys"] = {k: v for k, v in self.state["keys"].items()
                              if not k.startswith(prefixes)
                              and k != "mg:%d:%s%s" % (facts.pr, facts.sha, FORM_RETURN)}
        return True

    def augment(self, facts, body=None):
        """The facts of a live PR plus what the executor knows: its keys (`done`), its stored
        results, and a `nieznane` for a started stage that left no trace within WATCHDOG. The eval
        reading comes with the facts (sources.with_eval)."""
        now = self.clock()
        # HOM-833: the CI read of now (merge-guard never starts CI; its `ci` key is a noop)
        ci_read = {r.state for r in facts.results if r.sha == facts.sha and r.stage == Stage.CI}
        changed = body is not None and self._form_retry(facts, body)
        results = list(facts.results) + list(self.stored(facts.pr))
        if ci_read and State.UNKNOWN not in ci_read:
            # HOM-2315: the watchdog's `nieznane` of `ci` carries a later time than the run that
            # ended before it; a read PASS or FAIL answers it too
            results = [r for r in results if (r.sha, r.stage, r.state)
                       != (facts.sha, Stage.CI, State.UNKNOWN)]
        running = set(facts.running)
        for key, rec in self.state["keys"].items():
            if rec.get("pr") != facts.pr or rec.get("sha") != facts.sha \
                    or rec.get("outcome") not in ("started", "starting", "noop", "exists"):
                continue
            if rec.get("api"):  # HOM-846 (review B 95fa12ca): a merge waiting for a PR read after
                continue        # an API error belongs to `follow`, never to the watchdog
            stage = Stage(rec["stage"])
            # HOM-833: `ci` is GitHub's. A read PASS or FAIL answers its key whatever the run's
            # time (a run the search listed late), and no listed run (a runs-search gap, GitHub
            # outage 2 Dec 2026) is no trace of a failure: only a listed `nieznane` run (cancelled,
            # timed out) lets the watchdog take the head to the owner.
            if stage == Stage.CI and State.UNKNOWN not in ci_read:
                continue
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
        changed |= self._sync_watchdog(facts, now)
        if changed:
            self._save()
        return replace(facts, results=tuple(results), running=frozenset(running),
                       done=facts.done | self.done(facts.pr))

    # ---------- actions ----------
    def execute(self, facts, decision, meta=None):
        """Carry out the decision of one live PR head. Returns the log records of what ran."""
        action = decision.action
        if decision.klasa in tryb.MERGING and decision.stages == (Stage.MERGE,) \
                and action in (Action.WAIT, Action.RETRY):
            return self._merge(facts, decision)
        if action == Action.MERGE:
            return self._hand_over(facts, decision)
        if action == Action.SYNC:
            return self._sync(facts, decision)
        if action not in STARTS + REPORTED:
            return []
        records, ctx = [], dict(meta or {})
        keys = list(decision.keys) or [None]
        stages = list(decision.stages) or [None]
        if action in REPORTED:  # every key (HOM-865: used-up rounds carry the head's return key)
            for i, key in enumerate(keys):
                stage = stages[min(i, len(stages) - 1)]
                if key is None or key in self.state["keys"]:
                    continue
                self._mark(key, facts, stage, action, "reported",
                           "the reporter writes the merge-guard status and the checklist")
                records.append(self._record(decision, key, stage, "reported", ""))
            return [r for r in records if r]
        for i, stage in enumerate(stages):
            key = keys[i] if i < len(keys) else keys[-1]
            if key is None or key in self.state["keys"]:
                continue
            records.append(self._start(facts, decision, key, stage, ctx))
            # HOM-1188: exit 5 is the PR's limit: the other reviewer gets no run on this SHA either
            if records[-1] and records[-1]["reason"].startswith(RUN_LIMIT_DETAIL):
                break
        return [r for r in records if r]

    def _hand_over(self, facts, decision):
        """MERGE of a class A or B head: the key is marked once (outcome `automerge`), so the next
        decision is WAIT on `scalenie` and the reporter writes `success`; `merge_now` (this tick,
        once `success` is written) or the next WAIT merges. Class C never gets here (the engine
        asks the owner); a MERGE of it would mark nothing."""
        stage = decision.stages[0] if decision.stages else None
        key = decision.keys[0] if decision.keys else None
        if key is None or key in self.state["keys"] or decision.klasa not in tryb.MERGING:
            return []
        outcome, detail = "automerge", "every gate passed, status success; merge-guard merges"
        self._mark(key, facts, stage, decision.action, outcome, detail)
        return [self._record(decision, key, stage, outcome, detail)]

    # ---------- HOM-864: a head behind origin/main ----------
    def _sync(self, facts, decision):
        """One update-branch per head (the key is on disk before the call, WF-07). A merge conflict
        is marked `<key>:conflict` (the author's, HOM-1951), any other failure `<key>:failed` (the
        engine asks the owner), unless the PR was merged meanwhile; no round burns either way."""
        key = decision.keys[0] if decision.keys else None
        if key is None or key in self.state["keys"]:
            return []
        stage = decision.stages[0] if decision.stages else None
        self._mark(key, facts, stage, Action.SYNC, "starting", "")
        try:
            r = self.run(sync_argv(self.gh or "gh", facts.pr, facts.sha), timeout=SYNC_TIMEOUT)
            code, why = r.returncode, (r.stderr or r.stdout or "").strip()
        except ExecViolation:
            raise
        except Exception as e:  # noqa: BLE001 - an unknown effect: the owner looks, no blind retry
            code, why = None, str(e)
        if code == 0:
            outcome, detail = "synced", "update-branch: origin/main merged, the new head comes"
        elif SYNC_CONFLICT_TEXT in why:
            outcome, detail = "conflict", "update-branch refused: %s" % why[-200:]
            self._mark(key + engine.SYNC_CONFLICT, facts, stage, Action.SYNC, outcome, detail)
        elif self._merged_meanwhile(facts.pr):
            outcome, detail = "merged", "the PR was merged after this tick read it"
        else:
            outcome, detail = "failed", "update-branch failed: %s" % why[-200:]
            self._mark(key + engine.SYNC_FAILED, facts, stage, Action.SYNC, "failed", detail)
        self.state["keys"][key].update(outcome=outcome, detail=detail)
        self._save()
        return [self._record(decision, key, stage, outcome, detail)]

    def _merged_meanwhile(self, number):
        try:
            return bool((self._pull(number) or {}).get("merged"))
        except Exception:  # noqa: BLE001 - not read: the failure stays a failure
            return False

    def _sync_watchdog(self, facts, now):
        """A sync of this head with no new head after WATCHDOG (also one left `starting` by a
        crash) is marked failed: the owner is asked instead of waiting forever."""
        key = "mg:%d:%s%s" % (facts.pr, facts.sha, engine.SYNC)
        rec = self.state["keys"].get(key)
        if rec is None or key + engine.SYNC_FAILED in self.state["keys"]                 or rec.get("outcome") not in ("synced", "starting") or now - rec["ts"] < WATCHDOG:
            return False
        self.state["keys"][key + engine.SYNC_FAILED] = {
            "pr": facts.pr, "sha": facts.sha, "stage": rec.get("stage"),
            "action": Action.SYNC.value, "ts": now, "outcome": "failed",
            "detail": "no new head %d min after update-branch" % (WATCHDOG // 60)}
        return True

    # ---------- the merge ----------
    def _handed_over(self, facts):
        """The MERGE key of this head is marked: `success` was reported before."""
        return any(r.get("pr") == facts.pr and r.get("sha") == facts.sha
                   and r.get("stage") == Stage.MERGE.value and r.get("outcome") == "automerge"
                   for r in self.state["keys"].values())

    def _merge(self, facts, decision):
        """One automerge call per head (and the one RETRY). Returns the log records."""
        retry = None
        if decision.action == Action.RETRY:
            retry = decision.keys[0] if decision.keys else None
            if retry is None or retry in self.state["keys"]:
                return []
            key = "mg:%d:%s:automerge:retry" % (facts.pr, facts.sha)
        else:
            key = "mg:%d:%s:automerge" % (facts.pr, facts.sha)
            if not self._handed_over(facts):
                return []
        if key in self.state["keys"]:
            return []
        if self.merges_left is not None and self.merges_left <= 0:
            return []  # HOM-1185: one merge per tick; the WAIT on `scalenie` merges it next tick
        if decision.klasa == "B" and not facts.renovate:  # HOM-1078 (Renovate has no review, HOM-1185)
            blocked = self._reviews_not_passed(facts)
            if blocked:
                return [{"pr": facts.pr, "sha": facts.sha, "stage": Stage.MERGE.value,
                         "action": MERGE_ACTION, "klasa": "B", "executed": False, "key": key,
                         "outcome": "blocked", "reason": blocked[:300], "mode": "live"}]
        if retry is not None:
            self._mark(retry, facts, Stage.MERGE, Action.RETRY, "retry", "automerge once more")
        # at most once: the key is on disk before automerge starts (WF-07)
        if self.merges_left is not None:
            self.merges_left -= 1
        self.state["keys"][key] = {"pr": facts.pr, "sha": facts.sha, "stage": Stage.MERGE.value,
                                   "action": MERGE_ACTION, "klasa": decision.klasa,
                                   "comment_id": facts.checklist_id or self._comment_id(facts.pr),
                                   "ts": self.clock(), "outcome": "starting", "detail": ""}
        self._save()
        env = {"MERGE_GUARD_EXECUTOR": "1",
               "AUTOMERGE_LOG": os.path.join(self._logdir(), "automerge.jsonl")}
        if self.gh:
            env["AUTOMERGE_GH"] = self.gh
        try:
            r = self.run([sys.executable, AUTOMERGE, str(facts.pr)], timeout=MERGE_TIMEOUT,
                         env=dict(os.environ, **env))
            code, stdout, stderr = r.returncode, r.stdout, r.stderr
        except subprocess.TimeoutExpired:
            code, stdout, stderr = None, "", ""
        except OSError as e:
            code, stdout, stderr = -1, "", str(e)
        if github_api_transient(code, stderr):  # HOM-846
            return self._merge_api(facts, decision, key, (stderr or "").strip()[-200:])
        return self._settle(key, code, merge_detail(code, stdout, stderr))

    def _reviews_not_passed(self, facts):
        """HOM-1078 (owner 2026-12-05): class B merges only when the newest commit status of both
        review contexts of the head is `success`, read again right before automerge (the facts
        can be a tick old: #981 merged while review B was pending). Returns why not, or ''."""
        try:
            if self.github is None:
                raise sources.ReadError("no GitHub reader")
            rows = self.github.get("commits/%s/statuses?per_page=100" % facts.sha,
                                   ".[] | {context, state, description, created_at} | tojson")
        except sources.ReadError as e:  # fail closed: the next tick reads again
            return "statusy recenzji nieczytelne: %s" % str(e)[:150]
        bad = []
        names = {}  # one display name per stage, for the "brak" line
        for name, stage in sources.REVIEW_CONTEXTS.items():
            names.setdefault(stage, name)
        for stage, name in names.items():
            # GitHub lists the newest first: reversed, then a stable sort (as sources.review_facts)
            mine = sorted((r for r in reversed(rows)
                           if sources.REVIEW_CONTEXTS.get(r.get("context")) == stage),
                          key=lambda r: sources.epoch(r.get("created_at")))
            state = mine[-1].get("state") if mine else "brak"
            # HOM-1251: the owner dismissed the review B FAIL of this head (root file, TOTP)
            if facts.b_dismissed and state == "failure" and stage == Stage.REVIEW_B:
                continue
            if state != "success":
                bad.append("%s: %s" % (mine[-1]["context"] if mine else name, state))
        return ("automerge wstrzymany, recenzje głowy nie są obie PASS: " + ", ".join(bad)
                if bad else "")

    def _merge_api(self, facts, decision, key, text):
        """automerge failed on a passing GitHub API error. Merged after all: settled as usual.
        Otherwise the failure is counted once (review B 3c82ce8e), whether the PR reads or not. Not
        merged: the keys are released (and RETRY's), nothing stored, the merge runs next tick. PR
        unread: the key stays `starting` with `api` and `follow` releases it once it reads the PR;
        over the limit it stays `starting` without `api`, so `follow` settles it the usual
        way (merged, or a stored `nieznane` of `scalenie`)."""
        rec = self.state["keys"][key]
        try:
            row = self._pull(rec["pr"])
        except sources.ReadError:
            row = None
        detail = "błąd API GitHuba: %s" % text
        if row and row.get("merged"):  # counted too (review B 74947bfb), settled on this answer
            self._api_count(facts, Stage.MERGE, detail)
            return self._settle(key, 0, "merged", row=row)
        if row is None:
            n, over = self._api_count(facts, Stage.MERGE, detail)
            if over:  # the count stays: a later merge still logs it
                rec.pop("api", None)
                rec.update(outcome="starting", detail="unread after %d API errors: %s" % (n, text))
            else:
                rec.update(outcome="starting", api=True, detail="unread after an API error: " + text)
            self._save()
            return [self._merge_record(rec, key, "api_transient", "%s (próba %d, PR nieczytelny)"
                                       % (detail, n))]
        outcome, detail = self._api_error(facts, Stage.MERGE, detail)
        if outcome == "result":  # too many: the normal `nieznane` of `scalenie`
            rec.update(outcome="nieudane", detail=detail[:300])
            self._save()
            return [self._merge_record(rec, key, "nieudane", detail)]
        self._release_merge(key, decision)
        self._save()
        return [self._merge_record(rec, key, "api_transient", detail)]

    def _release_merge(self, key, decision=None):
        """HOM-846: drop a merge key that did not merge (and the RETRY key that led to it)."""
        self.state["keys"].pop(key, None)
        if key.endswith(":automerge:retry"):
            prefix = key[:-len("automerge:retry")]
            for k in [k for k, v in self.state["keys"].items()
                      if k.startswith(prefix) and v.get("outcome") == "retry"]:
                del self.state["keys"][k]

    def _settle(self, key, code, detail, row=None):
        """The merge counts only when GitHub says so; else a stored `nieznane` of `scalenie`.
        `row`: an answer of GitHub just read (HOM-846), not read again."""
        rec = self.state["keys"][key]
        if row is None:
            try:
                row = self._pull(rec["pr"])
            except sources.ReadError as e:
                row, detail = None, "%s; PR nieczytelny: %s" % (detail, str(e)[:120])
        if row is None and code == 0:  # merged by its own word, unread: settle on the next tick
            rec.update(outcome="starting", detail="merged? the PR could not be read")
            self._save()
            return []
        if rec.get("api") and row is not None and not row.get("merged"):  # HOM-846: not merged
            rec.pop("api", None)
            self._release_merge(key)
            self._save()
            return [self._merge_record(rec, key, "api_released",
                                       "PR odczytany po błędzie API GitHuba: nie scalony, ponowienie")]
        if row and row.get("merged"):
            rec.update(outcome="merged", detail="merge %s" % (row.get("merge_commit_sha") or "")[:12])
            old = self.state.setdefault("api", {}).pop(
                "%d:%s:%s" % (rec["pr"], rec["sha"], Stage.MERGE.value), None)
            if old:
                rec["detail"] += "; wznowione po %d błędach API GitHuba" % old.get("n", 0)
            records = [self._merge_record(rec, key, "merged", rec["detail"])]
            records += self._open_deploy(rec, row)
            self._save()  # the merge is on disk before main-ro moves (a restart may follow)
            self._advance()
        else:
            rec.update(outcome="nieudane", detail=detail[:300])
            self._store(rec["pr"], rec["sha"], Stage.MERGE, State.UNKNOWN, detail)
            records = [self._merge_record(rec, key, "nieudane", detail)]
        self._save()
        return records

    def _advance(self, retry=False):
        """HOM-861 (D4): main-ro to origin/main after a merge; a failure never stops the tick.
        A busy lock (the timer may have fetched before the merge) or a failed git step leaves the
        move pending: `follow` tries again on each of the next ADVANCE_TRIES ticks (review B
        0b2b9d8f), until `moved` or `not_ff`. The count lives in memory only: after a restart the
        ct103-zadanie timer moves main-ro."""
        if self.advance is None:
            return
        self._advance_left = self._advance_left - 1 if retry else ADVANCE_TRIES
        try:
            got = self.advance()
        except ExecViolation:
            raise
        except Exception as e:  # noqa: BLE001 - the timer moves main-ro anyway
            self.out("merge-guard: main-ro: %s" % str(e)[:200])
            got = "failed"
        if got in ("moved", "not_ff") or self._advance_left <= 0:
            self._advance_left = 0

    def merge_now(self, facts, decision):
        """HOM-861 A2: the merge in the tick of the MERGE decision, called by the tick once the
        reporter wrote `success` on the head. Only a head handed over this tick or before (the key
        `automerge` of `scalenie`); the same once-only key as the next tick's merge."""
        if decision.action != Action.MERGE or decision.klasa not in tryb.MERGING \
                or decision.stages != (Stage.MERGE,):
            return []
        return self._merge(facts, decision)

    def _merge_record(self, rec, key, outcome, detail):
        return {"pr": rec["pr"], "sha": rec["sha"], "stage": Stage.MERGE.value,
                "action": MERGE_ACTION, "klasa": rec.get("klasa"), "executed": True, "key": key,
                "outcome": outcome, "reason": (detail or "")[:300], "mode": "live"}

    def _pull(self, number):
        """{merged, merge_commit_sha, merged_at} of a PR (GET), None when not read."""
        if self.github is None:
            raise sources.ReadError("no GitHub reader")
        rows = self.github.get("pulls/%d" % number,
                               ". | {merged, merge_commit_sha, merged_at} | tojson")
        return rows[0] if rows else None

    def _comment_id(self, pr):
        try:
            return int(self.notes.comment_id(pr) or 0) if self.notes is not None else 0
        except Exception:  # noqa: BLE001 - no id: the note is written as a new comment
            return 0

    def renowacja_dirs(self):
        if self._renowacja is None:
            self._renowacja = wdrozenie.known_dirs(sources._load("merge_guard_renowacja", RENOWACJA))
        return self._renowacja

    def _dirs(self, entry):
        """The dirs renowacja deploys for this merged PR, or None (read again next tick)."""
        try:
            files = self.github.get("pulls/%d/files?per_page=100" % entry["pr"],
                                    ".[] | {filename} | tojson")
            return wdrozenie.deploy_dirs(files, self.renowacja_dirs(),
                                         sources.stosy().stos_z_sciezki)
        except Exception as e:  # noqa: BLE001 - unread files or rules: try again next tick
            self.out("merge-guard: deploy dirs PR #%d: %s" % (entry["pr"], str(e)[:200]))
            return None

    # ---------- after the merge ----------
    def _open_deploy(self, rec, row):
        merge_sha = row.get("merge_commit_sha") or ""
        entry = wdrozenie.new_entry(rec["pr"], rec.get("klasa"), rec["sha"], merge_sha,
                                    sources.epoch(row.get("merged_at")) or self.clock(),
                                    None if rec.get("klasa") == "B" else [],
                                    rec.get("comment_id") or 0)
        if entry["klasa"] == "B":
            entry["dirs"] = self._dirs(entry)
            if entry["dirs"] == []:
                entry.update(status=wdrozenie.NOT_NEEDED, closed=True)
        self.state["wdrozenia"][str(rec["pr"])] = entry
        return [self._deploy_mark(entry)] if entry["dirs"] is not None else []

    def _deploy_mark(self, entry):
        """The `deploy` key: handed to homelab-renowacja, or nothing to deploy."""
        key = wdrozenie.key(entry, "deploy")
        if entry["dirs"]:
            outcome = "renowacja"
            detail = "homelab-renowacja wdraża: %s (smoke, rollback przy ❌)" % ", ".join(entry["dirs"])
        else:
            outcome = wdrozenie.NOT_NEEDED
            detail = ("klasa A: nic do wdrożenia" if entry["klasa"] != "B" else
                      "klasa B bez katalogu wdrożenia: skrypty i workflowy działają z main")
        entry["keys"][key] = {"ts": self.clock(), "outcome": outcome}
        return self._deploy_record(entry, key, "DEPLOY", outcome, detail)

    def _deploy_record(self, entry, key, action, outcome, detail):
        return {"pr": entry["pr"], "sha": entry["merge_sha"], "stage": Stage.DEPLOY.value,
                "action": action, "klasa": entry["klasa"], "executed": True, "key": key,
                "outcome": outcome, "reason": (detail or "")[:300], "mode": "live",
                "head": entry["sha"]}

    def follow(self, now=None):
        """Every tick, whatever the switches and the Claude limit: settle merge keys a crash left
        `starting`, read renowacja's results of the open deploys, update the checklist. Returns
        the log records."""
        now = self.clock() if now is None else now
        if self._advance_left > 0:  # HOM-861: a main-ro move left pending by a busy lock
            self._advance(retry=True)
        records = []
        if not self.state["wdrozenia"] and not any(
                r.get("action") == MERGE_ACTION and r.get("outcome") == "starting"
                for r in self.state["keys"].values()):
            return records  # nothing merged by merge-guard: no file write (shadow writes nothing)
        for key, rec in list(self.state["keys"].items()):
            if rec.get("action") == MERGE_ACTION and rec.get("outcome") == "starting":
                try:
                    records += self._settle(key, 0, "automerge przerwany (restart)")
                except Exception as e:  # noqa: BLE001 - settled on a later tick
                    self.out("merge-guard: merge key %s: %s" % (key, str(e)[:200]))
        for entry in list(self.state["wdrozenia"].values()):
            try:
                records += self._follow_one(entry, now)
            except Exception as e:  # noqa: BLE001 - one PR's failure never stops the others
                self.out("merge-guard: deploy PR #%d: %s" % (entry.get("pr", 0), str(e)[:200]))
        self.state["wdrozenia"] = wdrozenie.prune(self.state["wdrozenia"])
        self._save()
        return records

    def _follow_one(self, entry, now):
        records = []
        if not entry["closed"] and entry["dirs"] is None:
            entry["dirs"] = self._dirs(entry)
            if entry["dirs"] is None:
                return []
            if entry["dirs"] == []:
                entry.update(status=wdrozenie.NOT_NEEDED, closed=True)
            records.append(self._deploy_mark(entry))
        if not entry["closed"]:
            comments = [dict(c, at=sources.epoch(c.get("created_at"))) for c in self.github.get(
                "issues/%d/comments?per_page=100" % entry["pr"],
                ".[] | {id, body, author_association, created_at} | tojson")
                if c.get("author_association") == "OWNER"]
            for step, outcome, detail in wdrozenie.observe(entry, comments, now,
                                                           entry["merged_at"] - 60):
                key = wdrozenie.key(entry, step)
                if key in entry["keys"]:
                    continue
                entry["keys"][key] = {"ts": now, "outcome": outcome}
                records.append(self._deploy_record(entry, key, step.upper(), outcome, detail))
        self._note(entry)
        return records

    def _note(self, entry):
        """The checklist comment of the merged PR, written when its text changed. A failed write is
        tried again with the reporter's backoff and never given up (HOM-847)."""
        if self.notes is None:
            return
        body = wdrozenie.note_body(entry)
        sig = wdrozenie.signature(body)
        if entry.get("note_sig") == sig:
            return
        again = entry.get("note_fail_sig") == sig
        if again and self.clock() < entry.get("note_next", 0):
            return
        try:
            entry["comment_id"] = self.notes.note(entry["pr"], entry.get("comment_id") or 0, body)
            entry.update(note_sig=sig, note_fails=0)
        except Exception as e:  # noqa: BLE001 - logged; tried again while the text differs
            fails = entry.get("note_fails", 0) + 1 if again else 1
            entry.update(note_fails=fails, note_fail_sig=sig, note_next=self.clock() + backoff(fails))
            self.out("merge-guard: checklist after the merge PR #%d: %s" % (entry["pr"], str(e)[:200]))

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
        if outcome == "api":
            outcome, detail = self._api_error(facts, stage, detail)
        else:
            detail = self._api_resumed(facts, stage, outcome, detail)
        if outcome in ("moved", "api_transient"):  # nothing started: the key is released
            del self.state["keys"][key]
        else:
            self.state["keys"][key].update(outcome=outcome, detail=detail[:300])
        self._save()
        return self._record(decision, key, stage, outcome, detail)

    # ---------- HOM-846: a transient GitHub API error ----------
    @staticmethod
    def _api_key(facts, stage):
        return "%d:%s:%s" % (facts.pr, facts.sha, stage.value if stage else "-")

    def _api_count(self, facts, stage, detail):
        """One more passing API error of (PR, head, stage): (count, past the window). One window
        per (PR, head, stage), never renewed (HOM-888): past it every error is over, so the engine's
        one retry rule takes it (a RETRY, then the owner). The count is kept until a real start, so
        the action that works after the `nieznane` still logs all the errors (review B 89da5245).
        A `base` left by older code is ignored."""
        api = self.state.setdefault("api", {})
        key = self._api_key(facts, stage)
        old = api.get(key) or {}
        now = self.clock()
        n = int(old.get("n", 0)) + 1
        since = old.get("since", old.get("ts", now)) if old else now
        # HOM-861: both the count and the time, so a 60 s tick still gives GitHub about an hour
        over = n > MAX_API_RETRIES and now - since >= API_RETRY_WINDOW
        api[key] = {"n": n, "ts": now, "since": since, "detail": detail[:200]}
        return n, over

    def _api_error(self, facts, stage, detail):
        """Count the error of (PR, head, stage). Within the limit (MAX_API_RETRIES and API_RETRY_WINDOW): `api_transient` (nothing
        stored, the key is released, the same action runs next tick); then a stored `nieznane`."""
        n, over = self._api_count(facts, stage, detail)
        if not over:
            return "api_transient", "%s (próba %d, ponowienie w następnym cyklu)" % (
                detail, n)
        detail = "API GitHuba niedostępne (%d prób przez co najmniej %d min): %s" % (
            n, API_RETRY_WINDOW // 60, detail)
        self._store(facts.pr, facts.sha, stage, State.UNKNOWN, detail)
        return "result", detail

    def _api_resumed(self, facts, stage, outcome, detail):
        """After API errors of this (PR, head, stage), once the stage really started (`started`,
        or `exists`: the head has its run): the counter is cleared and the log says so. Any other
        end (a timeout, a stored `nieznane`) keeps the counter and says nothing (review B 8886ea1b)."""
        if outcome not in ("started", "exists"):
            return detail
        old = self.state.setdefault("api", {}).pop(self._api_key(facts, stage), None)
        if not old:
            return detail
        return "%s; wznowione po %d błędach API GitHuba" % (detail, old.get("n", 0))

    def _start_checks(self, facts):
        self.spawn([sys.executable, ETAP2, str(facts.pr)],
                   os.path.join(self._logdir(), "etap2-%d.log" % facts.pr))
        return "started", "etap2 %d" % facts.pr

    def _issue_file(self, number, meta):
        """The Linear text of the PR's issue, fetched once per execute call (both reviewers of a
        class B head share it)."""
        if meta.get("_issue_file"):
            return meta["_issue_file"]
        body = meta.get("body") or ""
        # HOM-1947: a title may name another issue; `Closes HOM-n` says which one the PR is
        m = CLOSES.search(body) or HOM.search(meta.get("title") or "") or HOM.search(body)
        if not m:
            raise ValueError("no HOM-xx in the PR title or body")
        issue = m.group(m.lastindex or 0).upper()
        r = self.run([sys.executable, LINEAR, "get", issue], timeout=LINEAR_TIMEOUT)
        if r.returncode or len((r.stdout or "").strip()) < 20:
            raise ValueError("linear get %s: exit %s" % (issue, r.returncode))
        path = os.path.join(self._logdir(), "issue-%s.md" % issue)
        with open(path, "w", encoding="utf-8") as f:
            f.write(r.stdout)
        meta["_issue_file"] = path
        return path

    def _start_review(self, facts, decision, meta, stage=Stage.REVIEW_CLAUDE):
        issue_file = self._issue_file(facts.pr, meta)
        env = {"PR_REVIEW_GLOWICA": facts.sha, "PR_REVIEW_EWALUACJA": "none",
               "MERGE_GUARD_EXECUTOR": "1",
               # HOM-1250: the run limit follows the round budget (final head and syncs on top)
               "PR_REVIEW_LIMIT": str(engine.budget(facts) + 1 + engine.MAX_SYNCS)}
        if decision.action == Action.RETRY:
            env["PR_REVIEW_PONOWKA"] = facts.sha
        # HOM-1206: the eval of this head (it ran first) is handed over; the body's claim is not read
        ev = [r for r in facts.results
              if r.sha == facts.sha and r.stage == Stage.EVAL and r.state == State.PASS]
        if ev:
            env["MERGE_GUARD_EWALUACJA"] = ev[-1].detail
        try:
            argv = [sys.executable, PR_REVIEW, str(facts.pr), "--issue-file", issue_file, "--no-wait"]
            if stage == Stage.REVIEW_B:
                argv.append(SECOND)
            r = self.run(argv, timeout=START_TIMEOUT, env=dict(os.environ, **env))
            code, stdout, stderr = r.returncode, r.stdout, r.stderr
        except subprocess.TimeoutExpired:
            code, stdout, stderr = None, "", "timeout after %d s" % START_TIMEOUT
        what, state, run_id, detail = review_outcome(code, stdout, stderr)
        if what == "started" and github_api_transient(code, stderr):  # counted (review B 74947bfb)
            self._api_count(facts, stage, detail)
        if what == "started":
            self.spawn([sys.executable, PR_REVIEW, "--result", run_id],
                       os.path.join(self._logdir(), "review%s-%d.log" % (
                           "-b" if stage == Stage.REVIEW_B else "", facts.pr)))
        elif what == "result":
            self._store(facts.pr, facts.sha, stage, state, detail)
            if detail.startswith(FORM_DETAIL):
                self.state["results"][-1]["body"] = body_hash((meta or {}).get("body"))
        return what, detail  # `api` (HOM-846): _start releases the key, nothing is stored

    def _start_eval(self, facts):
        if self.eval_start is None:
            from . import _eval  # the import of ewaluacja_pr only where an eval starts
            self.eval_start = _eval.zapewnij(self.gh)
        stan, opis = self.eval_start(facts.pr, facts.sha)
        state, busy = eval_fact(stan, opis)
        if busy:
            return "started", "ewaluacja: %s" % opis
        if state is None:
            state = State.UNKNOWN
        self._store(facts.pr, facts.sha, Stage.EVAL, state, "ewaluacja %s: %s" % (stan, opis))
        return "result", "ewaluacja %s" % stan


def state_path(log):
    return os.path.join(os.path.dirname(log), STATE_FILE)


def read_deploys(log):
    """The deploy entries of executor.json next to `log`, newest first; [] when unreadable (panel)."""
    try:
        with open(state_path(log), encoding="utf-8") as f:
            data = json.load(f).get("wdrozenia") or {}
        return sorted((e for e in data.values() if isinstance(e, dict)),
                      key=lambda e: e.get("merged_at") or 0, reverse=True)
    except (OSError, ValueError, AttributeError):
        return []


__all__ = ["Executor", "ExecViolation", "check_exec", "sync_argv", "review_outcome", "merge_detail", "eval_fact",
           "state_path", "read_deploys", "WATCHDOG", "STATE_FILE", "AUTOMERGE"]
