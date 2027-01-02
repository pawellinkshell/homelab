"""Read-only facts about the open PRs (HOM-811).

GitHub is read with `gh api --method GET` only: `check_read_only` refuses any other command
line before it runs. The rest are files: the stage-2 results of .ai/platform/engine/pr-flow/kod/etap2, the
claude-usage reading and the class rules of this checkout (the service runs from origin/main).
Nothing here starts a process other than that `gh`, and nothing here writes. The claude-usage
reading is read again on every call and never kept, so a new one (another account) counts at once.

The pre-merge eval (K4, HOM-821) is read through `eval_reader` (`_eval.stan`:
.ai/platform/engine/pr-flow/kod/ewaluacja_pr.stan, which never starts a run; it reads GitHub with GETs, the Orca run registry and
the rules of origin/main, for which it may `git fetch origin main` in this checkout) only for a head
with model-prompt paths whose CI and run_checks passed: the eval comes before the reviews (HOM-1206). The one
read outside `check_read_only`. Without a reader (tests, a missing module) the eval stays unread.

Not read yet (the facts stay empty, the log marks it): the deploy worker. Merged PRs are not
listed, so the steps after the merge are not seen either.
"""
import datetime as dt
import importlib.machinery
import importlib.util
import json
import os
import re
import stat
import subprocess

from dataclasses import replace
from pathlib import Path

from . import engine
from .model import (CLOSED, MERGED, OPEN, UNREAD, Dependency, Facts, Result, Stage, State, Status,
                    UsageSignal)

HERE = os.path.dirname(os.path.realpath(__file__))
ROOT = str(next((p for p in Path(__file__).resolve().parents if (p / ".ai").is_dir()),
                Path(__file__).resolve().parents[3]))


def _agent(name):
    """Repo path of a pr-flow script."""
    return ".ai/platform/engine/pr-flow/kod/" + name


MATRIX_FILE = ".ai/verifiability-matrix.json"
CLASS_RULES = _agent("pr-etykiety")      # klasa(), as the PR label and etap2
USAGE_PARSER = ".claude/hooks/limit-guard.py"  # parse_usage() of the usage.json lines
STACK_PATHS = ".ai/platform/services/smoke/kod/stosy.py"         # the stack path resolver (HOM-1117)
RENOVATE = ("renovate[bot]", "app/renovate")
USAGE_MAX_AGE = 15 * 60  # s; claude-usage writes every 5 min

API_PATH = re.compile(r"repos/\{owner\}/\{repo\}/[A-Za-z0-9_./-]+(\?[A-Za-z0-9_=&.-]+)?")
# The commit statuses of .ai/platform/engine/pr-flow/kod/pr-review.
REVIEW_CONTEXTS = {"Orca review": Stage.REVIEW_CLAUDE, "Orca review B": Stage.REVIEW_B}
CHECKS_FAILURES = ("FAIL etap 2", "FAIL S2")  # a review status that reports red checks
LIMIT_STATUS = "Przerwane limitem"
# HOM-1368: the changed files with the fields automerge.stack_move() reads; a patch only for a
# rename (a link-only stack move), not for every file of every open PR on each tick.
FILES_JQ = (".[] | {filename, status, previous_filename, changes, "
            "patch: (if .status == \"renamed\" then .patch else null end)} | tojson")
# HOM-1320: the merge base of automerge.add_modes(); `...` is allowed only in this shape.
COMPARE_PATH = re.compile(r"repos/\{owner\}/\{repo\}/compare/[0-9a-f]{40}\.\.\.[0-9a-f]{40}")
# HOM-1203: the head's history for engine.auto_round; the merge base comes with every page.
HISTORY_JQ = ("(.merge_base_commit | {sha, tree: .commit.tree.sha, parents: []}), "
              "(.commits[] | {sha, tree: .commit.tree.sha, parents: [.parents[].sha]}) | tojson")
SHA = re.compile(r"[0-9a-f]{40}")
MARKER = re.compile(r"<!-- orca-pr-review(-b)? run=\S+ sha=([0-9a-f]{40}) "
                    r"verdict=(pass|fail) -->")
# The CI workflow, read through the Actions API: the agent token cannot read check runs.
CI_WORKFLOW = ".github/workflows/pr-checks.yml"
CI_GREEN = ("success", "skipped", "neutral")
UNFINISHED = "cancelled"  # a step stopped before its end: not red, but it must be repeated (HOM-829)
# The checkout step of pr-checks.yml: skipped only on `edited` (`github.event.action != 'edited'`),
# so a run that ran it with `success` is a full run (HOM-829; a test checks the workflow file).
CHECKOUT_STEP = "Pobierz repozytorium"
FORM_STEP = "Forma PR i commitów"  # reads the PR body, so an edit can turn it green (HOM-830)


DEPENDS_LINE = re.compile(r"^[ \t>*-]*depends[ -]on[ \t]*:(.*)$", re.IGNORECASE | re.MULTILINE)
DEPENDS_REF = re.compile(r"(?:#|/pull/)(\d+)")
HTML_COMMENT = re.compile(r"<!--.*?-->", re.DOTALL)
MAX_DEPENDENCIES = 10
# HOM-865 A3: extra fix rounds past engine.MAX_ROUNDS come only from the owner's file in CT 103: one
# line `<PR> <N> HOM-xx [reason]` (N 1..9, the largest line of a PR counts). The file must belong to
# root and be writable by nobody else, so an agent cannot grant itself rounds; a GitHub label could
# not tell the owner from the agent token, which acts as the owner (review B of #854).
ROUNDS_FILE = "/etc/homelab/merge-guard-rundy"
ROUNDS_LINE = re.compile(r"(\d{1,9})\s+([1-9])\s+HOM-\d+(?:\s.*)?")  # a longer number: skipped


# HOM-1251: the owner's TOTP page (merge-guard-rundy) dismisses the review B FAIL of one head with a
# line `<PR> B <sha40> HOM-xx [reason]` of the same file; ROUNDS_LINE never reads it as a grant
B_LINE = re.compile(r"(\d{1,9})\s+B\s+([0-9a-f]{40})\s+HOM-\d+(?:\s.*)?")


def owner_lines(path, owner=0):
    """The stripped lines of the owner's rounds file; () when it is missing, unreadable, not a
    regular file of `owner` or writable by anyone else (fail closed, HOM-865)."""
    if not path:
        return ()
    try:
        # never blocks (a FIFO at the path): opened without waiting, read only as a regular file
        fd = os.open(path, os.O_RDONLY | getattr(os, "O_NONBLOCK", 0) | getattr(os, "O_NOFOLLOW", 0))
        try:
            f = open(fd, encoding="utf-8")
        except Exception:
            os.close(fd)
            raise
        with f:
            st = os.fstat(f.fileno())
            if not stat.S_ISREG(st.st_mode) or st.st_uid != owner or st.st_mode & 0o022:
                return ()
            return tuple(x.strip() for x in f)
    except Exception:  # noqa: BLE001 - any unreadable or odd file: no grant (fail closed, HOM-865)
        return ()


def extra_rounds(path, pr, owner=0):
    """The fix rounds the owner added for PR `pr` in the rounds file, 0 without a usable line."""
    found = [int(m.group(2)) for m in map(ROUNDS_LINE.fullmatch, owner_lines(path, owner))
             if m and int(m.group(1)) == pr]
    return max(found, default=0)


def b_dismissed(path, pr, sha, owner=0):
    """HOM-1251: whether the owner dismissed review B of head `sha` of PR `pr`."""
    return any(m and int(m.group(1)) == pr and m.group(2) == sha
               for m in map(B_LINE.fullmatch, owner_lines(path, owner)))


def parse_depends_on(body, own=0):
    """The PR numbers of every `Depends-On: #N` line of a PR body (several lines, several refs on
    one line, a `.../pull/N` link; HTML comments and the PR itself are ignored), in order, once."""
    found = []
    for line in DEPENDS_LINE.findall(HTML_COMMENT.sub("", body or "")):
        for number in map(int, DEPENDS_REF.findall(line)):
            if number != own and number not in found:
                found.append(number)
    return found[:MAX_DEPENDENCIES]


def dependency_state(row):
    """MERGED, OPEN, CLOSED or UNREAD from the `pulls/N` row of a dependency."""
    if not isinstance(row, dict):
        return UNREAD
    if row.get("merged_at"):
        return MERGED
    return {"open": OPEN, "closed": CLOSED}.get(row.get("state"), UNREAD)


class ReadError(Exception):
    """A source could not be read: no decision for what depends on it."""


class ReadOnlyViolation(Exception):
    """A command that is not a plain GET."""


def check_read_only(argv):
    """The only command shape merge-guard may run in shadow mode."""
    if not (len(argv) == 8 and argv[1:5] == ["api", "--method", "GET", "--paginate"]
            and API_PATH.fullmatch(argv[5]) and argv[6] == "--jq"
            and (".." not in argv[5] or COMPARE_PATH.fullmatch(argv[5]))):
        raise ReadOnlyViolation(" ".join(argv))
    return argv


class GitHub:
    def __init__(self, gh, run=subprocess.run, cwd=ROOT):
        self.gh, self.run, self.cwd = gh, run, cwd

    def get(self, path, jq=".[] | tojson"):
        """The JSON objects of a GET endpoint of this repo, all pages."""
        argv = check_read_only([self.gh, "api", "--method", "GET", "--paginate",
                                "repos/{owner}/{repo}/" + path, "--jq", jq])
        try:
            r = self.run(argv, cwd=self.cwd, capture_output=True, text=True, encoding="utf-8",
                         timeout=120)
            if r.returncode:
                raise ReadError("gh api %s: exit %d %s" % (path, r.returncode, r.stderr.strip()[-200:]))
            return [json.loads(line) for line in r.stdout.split("\n") if line.strip()]
        except (OSError, ValueError, subprocess.SubprocessError) as e:
            raise ReadError("gh api %s: %s" % (path, e))

    def api(self, path):
        """automerge.add_modes()'s reader: `repos/{owner}/{repo}/<path>` -> its JSON object; a
        failed or refused read raises RuntimeError, so the move gets no modes and is class C."""
        try:
            return self.get(path.split("repos/{owner}/{repo}/", 1)[-1], "tojson")[0]
        except (ReadError, ReadOnlyViolation, IndexError) as e:
            raise RuntimeError(str(e))


def _load(name, path):
    loader = importlib.machinery.SourceFileLoader(name, path)
    mod = importlib.util.module_from_spec(importlib.util.spec_from_loader(name, loader))
    loader.exec_module(mod)
    return mod


def stosy():
    """The resolver, loaded on use: a broken file fails its caller, never the service start."""
    return _load("merge_guard_stosy", os.path.join(ROOT, STACK_PATHS))


def epoch(iso):
    try:
        return dt.datetime.fromisoformat((iso or "").replace("Z", "+00:00")).timestamp()
    except ValueError:
        return 0.0


# ---------- pure mappings (tested) ----------

def ci_facts(sha, workflow_runs, steps=None, pr=None, branch=None, judge=None,
             rejudge=None):
    """(results, running) of the CI stage from the workflow runs of a head. Fails closed: a failed
    CI run of the SHA is a FAIL, unless (HOM-829) every run finished and the newest one (by run id)
    is green and ran again, with `success`, every step that ran in an older run (`superseded`).
    `steps(run_id, attempt)` reads the jobs of one attempt of a run (GET); `pr` and `branch` are
    the PR whose facts these are and its head branch; `judge` is automerge.ci_reasons, which must
    agree with every PASS, so merge-guard is never looser than automerge. Without them, without
    run ids, or when a read fails or its data is incomplete, the FAIL stands. A newer run that skipped a step an older run
    ran (the `edited` run of pr-checks.yml checks only the PR description) clears only a red form
    step, and only when `rejudge(step)` (automerge.forma_now, HOM-830) passes it on the PR as it
    is now. A cancelled run next to green ones only is UNKNOWN unless `outrun` (HOM-2315)."""
    runs = [r for r in workflow_runs if str(r.get("path")).startswith(CI_WORKFLOW)]
    if not runs:
        return [], False
    done = [r for r in runs if r.get("status") == "completed"]
    at = max([epoch(r.get("updated_at")) for r in done] or [0.0])
    conclusions = [r.get("conclusion") for r in done]
    if "failure" in conclusions:
        judged = None
        if steps is not None and len(done) == len(runs) > 1:
            judged = superseded(done, steps, pr, branch, judge, sha, rejudge)
        if judged is not None:
            return [Result(sha, Stage.CI, judged[0], at, detail=judged[1])], False
        state = State.FAIL
    elif len(done) < len(runs):
        return [], True
    elif all(c in CI_GREEN for c in conclusions):
        state = State.PASS
    elif steps is not None and outrun(done, steps, pr, branch, judge, sha):
        return [Result(sha, Stage.CI, State.PASS, at, detail="anulowany przebieg bez własnego wyniku: "
                       "nowsze zielone powtórzyły jego kroki")], False
    else:  # cancelled, timed_out, startup_failure, stale, action_required, new ones
        state = State.UNKNOWN
    return [Result(sha, Stage.CI, state, at, detail=",".join(sorted(set(map(str, conclusions)))))], False


def step_rows(jobs):
    """{(job, step): conclusion} of a job list, or None when it is not a list of jobs with named
    steps that each carry a conclusion. A step `cancelled` that never started (no `started_at`: the
    run stopped before it) did not run, so it reads as `skipped`; one cancelled after it started
    stays `cancelled` (#839 round 1 B3)."""
    if not isinstance(jobs, list):
        return None
    out = {}
    for job in jobs:
        rows = job.get("steps") if isinstance(job, dict) else None
        if not isinstance(job, dict) or not job.get("name") or not isinstance(rows, list):
            return None
        for x in rows:
            if not isinstance(x, dict) or not x.get("name") \
                    or not isinstance(x.get("conclusion"), str) or not x["conclusion"]:
                return None
            conclusion = x["conclusion"]
            if conclusion == UNFINISHED and not x.get("started_at"):
                conclusion = "skipped"
            key = (job["name"], x["name"])
            if key in out:  # two jobs or steps of one name: one could hide the other (fail closed)
                return None
            out[key] = conclusion
    return out


def _gate_run(sha, r, jobs):
    """One run as automerge.ci_reasons reads it (`gh run list` + `gh run view --json jobs`)."""
    return {"headSha": sha, "name": CI_WORKFLOW, "status": "completed",
            "conclusion": r.get("conclusion"), "databaseId": int(r["id"]), "jobs": jobs}


def _attempt(r):
    a = r.get("run_attempt")
    return a if isinstance(a, int) and not isinstance(a, bool) and a >= 1 else None


def last_full(older):
    """HOM-830: the steps of the last full run among `older` [(conclusion, steps)], oldest first,
    when its form step is its only step that is not green and every run after it is a green `edited`
    one; else None. A run stopped after the full one could be a full run cut short: None.
    shortcut: two edits, the first one red or cancelled, keep the FAIL until a full run; upgrade
    when that is seen on a real PR."""
    for conclusion, rows in reversed(older):
        checkout = [c for (_, step), c in rows.items() if step == CHECKOUT_STEP]
        if checkout == ["success"]:
            bad = {k: c for k, c in rows.items() if c not in CI_GREEN}
            form_only = bad and all(k[1].startswith(FORM_STEP) and c == "failure" for k, c in bad.items())
            return rows if conclusion == "failure" and form_only else None
        if conclusion != "success" or checkout != ["skipped"]:
            return None
    return None


def own_runs(done, pr, branch):
    """The finished runs by id (creation order) when each has an id, an attempt and a start and
    belongs to this PR alone: `pull_requests` is exactly [`pr`] and `head_branch` its head branch;
    else None."""
    if not isinstance(pr, int) or not branch or any(not r.get("id") for r in done):
        return None
    if any(r.get("pull_requests") != [pr] or r.get("head_branch") != branch for r in done):
        return None
    if any(_attempt(r) is None or not epoch(r.get("run_started_at")) for r in done):
        return None
    return sorted(done, key=lambda r: int(r["id"]))


def outrun(done, steps, pr, branch, judge, sha):
    """HOM-2315: True when the cancelled runs of a head say nothing its green runs do not answer:
    - every run is this PR's own (`own_runs`), in its first attempt, green or cancelled, and the
      newest one is `success`;
    - at least one full run (CHECKOUT_STEP ran) is `success`: `edited` runs alone check no code;
    - every step a cancelled run started ended `success` in a newer green run. A job without steps
      never started only when no runner took it (`runner_id` 0), else the read is incomplete;
    - `judge` (automerge.ci_reasons) finds nothing either.
    Anything else, also a failed read, is False: the head stays `nieznane`."""
    ordered = own_runs(done, pr, branch)
    if ordered is None or judge is None or any(_attempt(r) != 1 for r in ordered):
        return False
    if ordered[-1].get("conclusion") != "success" \
            or any(r.get("conclusion") not in CI_GREEN + (UNFINISHED,) for r in ordered):
        return False
    try:
        open_steps, full, gate = set(), False, []
        for r in ordered:
            jobs = steps(int(r["id"]), 1)
            rows = step_rows(jobs)
            if not jobs or rows is None or any(not j["steps"] and j.get("runner_id") != 0 for j in jobs):
                return False
            gate.append(_gate_run(sha, r, jobs))
            if r["conclusion"] == UNFINISHED:
                open_steps |= {k for k, c in rows.items() if c != "skipped"}
                continue
            open_steps -= {k for k, c in rows.items() if c == "success"}
            full = full or (r["conclusion"] == "success"
                            and [c for (_, step), c in rows.items() if step == CHECKOUT_STEP] == ["success"])
        return full and not open_steps and not judge(gate, sha)
    except Exception:  # noqa: BLE001 - unread jobs or no answer of the merge gate: not proven
        return False


def superseded(done, steps, pr, branch=None, judge=None, sha=None, rejudge=None):
    """(State, detail) when the newest finished run repeated everything the older runs of the head
    ran, else None (the FAIL stands). HOM-829, after the second review of #838 and #839:
    - every run belongs to this PR alone: `pull_requests` is exactly [`pr`] and `head_branch` is
      the PR's head branch; a run of another PR on the same SHA never clears this one (#839 round
      2 B3);
    - the newest run is the one with the highest id (creation order), in its first attempt (a
      re-run attempt reuses the event of its creation, so an older PR body). An older run in its
      first attempt is older by its id alone, whatever second it started or ended in (queued runs
      start late; #839 round 3 B5). An older run re-run in a later attempt must have started that
      attempt strictly before the newest run (`run_started_at` is the start of a run's latest
      attempt); each of its attempts is read on its own (`attempts/<n>/jobs`, #839 round 2 B5);
    - the newest run ended `success`, its steps are all known and it is a full run: its checkout
      step (CHECKOUT_STEP, which pr-checks.yml skips only on `edited`) ran with `success`, else
      FAIL. An `edited` run (checkout skipped) supersedes only the red form step of `last_full`,
      when every other step that ran is green there or in the newest run, and `rejudge` says True
      on the PR as it is now (HOM-830; each call starts check_forma anew, so with the rules on
      disk);
    - every older failed run shows at least one red step in its latest attempt;
    - a step `skipped`, or `cancelled` before it started, did not run; every other step of every
      attempt of an older run ran, also one cancelled after it started (#839 round 1 B3);
    - every step that ran in an older run, green or red, ran again in the newest run with
      `success`, else FAIL; two jobs or steps of one name keep the FAIL. So only a full rerun
      clears a red code step, never an `edited` run;
    - a PASS stands only when `judge` (automerge.ci_reasons, loaded from the checkout, on the jobs
      of each run's latest attempt) finds nothing either: merge-guard is never looser than the
      merge gate. A gap both share is out of scope here (no change to automerge)."""
    ordered = own_runs(done, pr, branch)
    if ordered is None or judge is None:
        return None
    newest = ordered[-1]
    if newest.get("conclusion") != "success" or _attempt(newest) != 1:
        return None
    started = epoch(newest.get("run_started_at"))
    if any(_attempt(r) > 1 and epoch(r.get("run_started_at")) >= started for r in ordered[:-1]):
        return None
    try:
        latest = step_rows(steps(int(newest["id"]), 1))
        if not latest:
            return None
        checkout = [c for (_, step), c in latest.items() if step == CHECKOUT_STEP]
        edited = rejudge is not None and checkout == ["skipped"]
        if not edited and (not checkout or any(c != "success" for c in checkout)):
            return State.FAIL, ("najnowszy przebieg nie jest pełny: krok „%s” się nie wykonał "
                                "(przebieg `edited` albo przerwany)" % CHECKOUT_STEP)
        ran, red, gate, older = set(), set(), [], []
        for r in ordered[:-1]:
            for n in range(1, _attempt(r) + 1):
                jobs = steps(int(r["id"]), n)
                rows = step_rows(jobs)
                if rows is None:
                    return None
                if n == _attempt(r):
                    gate.append(_gate_run(sha, r, jobs))
                    older.append((r.get("conclusion"), rows))
                bad = {k for k, c in rows.items() if c not in CI_GREEN + (UNFINISHED,)}
                if n == _attempt(r) and r.get("conclusion") == "failure" and not bad:
                    return None
                red |= bad
                ran |= {k for k, c in rows.items() if c != "skipped"}
        newest_jobs = steps(int(newest["id"]), 1)
    except Exception:  # noqa: BLE001 - unread jobs: the FAIL stands (fail closed)
        return None
    if not red:
        return None
    full, form = {}, set()
    if edited:
        full = last_full(older)
        if full is None:
            return State.FAIL, ("przebieg `edited` zdejmuje tylko czerwony krok „%s” ostatniego "
                                "pełnego przebiegu" % FORM_STEP)
        form = {k for k, c in full.items() if c == "failure"}
    missing = sorted(k for k in ran - form if "success" not in (latest.get(k), full.get(k)))
    if not missing:
        try:
            if any(rejudge(step) is not True for _, step in sorted(form)):
                return State.FAIL, ("krok „%s” na obecnym PR-ze ma znaleziska albo nie dał się "
                                    "ocenić" % FORM_STEP)
            again = {"rejudge": rejudge} if edited else {}
            reasons = judge(gate + [_gate_run(sha, newest, newest_jobs)], sha, **again)
        except Exception:  # noqa: BLE001 - the merge gate cannot say: FAIL
            reasons = ["automerge.ci_reasons nie odpowiedział"]
        if reasons:
            return State.FAIL, ("automerge też odmawia: " + "; ".join(map(str, reasons)))[:200]
    if missing:
        return State.FAIL, ("nowszy przebieg nie powtórzył na zielono: "
                            + ", ".join(step for _, step in missing))[:200]
    if edited:
        return State.PASS, "krok „%s” oceniony ponownie na obecnym PR-ze: bez znalezisk" % FORM_STEP
    return State.PASS, "nowszy przebieg powtórzył wszystko, także czerwone kroki: " + ", ".join(
        sorted(step for _, step in red))[:150]


def review_facts(sha, statuses):
    """(results, running stages) of both reviewers from the commit statuses of a head."""
    results, running = [], []
    for stage in dict.fromkeys(REVIEW_CONTEXTS.values()):
        # GitHub lists the newest first: reversed, so two of the same second keep their order
        mine = sorted((s for s in reversed(statuses)
                       if REVIEW_CONTEXTS.get(s.get("context")) == stage),
                      key=lambda s: epoch(s.get("created_at")))
        for i, s in enumerate(mine):
            state, text = s.get("state"), s.get("description") or ""
            if state == "success":
                got = State.PASS
            elif state == "failure":
                if text.startswith(CHECKS_FAILURES):
                    continue  # the checks failed, not the review: that is run_checks
                got = State.FAIL
            elif state == "pending" and text.startswith(LIMIT_STATUS):
                got = State.LIMIT
            elif state == "pending":
                if i == len(mine) - 1:
                    running.append(stage)
                continue
            else:
                got = State.UNKNOWN
            results.append(Result(sha, stage, got, epoch(s.get("created_at")), detail=text))
    return results, running


OWN_CONTEXT = "merge-guard"  # the status merge-guard writes: never an input of its own gate
JEV_CONTEXT = "jev/informacje-o-wydaniu"  # renowacja (HOM-302): Jev read the release notes
JEV_LABEL = "automerge"  # renowacja's Jev reads only Renovate PRs with this label


def renovate_ci(sha, ci, ci_running, statuses, labels):
    """HOM-1185: (results, running, owner) of the CI stage of a Renovate head, the commit statuses
    (`renovate/stability-days`, `jev/informacje-o-wydaniu`, any other but `merge-guard`) joined to
    the Actions CI the way automerge.renovate_reasons reads them: a newest status `failure` or
    `error` is a FAIL, `pending` (or no Jev status yet on a PR labelled `automerge`) keeps CI
    running. A red or running Actions CI stays as it is. `owner`: Jev is red on a PR that is no
    draft any more (renowacja drafts it, the owner made it ready), so the owner merges it; that
    status alone then neither fails nor holds the head."""
    newest = {}  # GitHub lists the newest first: reversed and a stable sort keep the newest last
    for st in sorted(reversed(statuses), key=lambda x: epoch(x.get("created_at"))):
        if st.get("context") != OWN_CONTEXT:
            newest[st.get("context")] = st
    owner = newest.get(JEV_CONTEXT, {}).get("state") in ("failure", "error")
    if owner:
        newest.pop(JEV_CONTEXT)
    if ci_running or not ci or ci[-1].state != State.PASS:
        return ci, ci_running, owner
    red = sorted(c for c, st in newest.items() if st.get("state") in ("failure", "error"))
    if red:
        at = max(epoch(newest[c].get("created_at")) for c in red)
        return [Result(sha, Stage.CI, State.FAIL, max(at, ci[-1].at),
                       detail="status " + ", ".join(red))], False, owner
    waiting = any(st.get("state") != "success" for st in newest.values())
    return ci, waiting or (JEV_LABEL in labels and JEV_CONTEXT not in newest and not owner), owner


def history_facts(head, comments):
    """FAIL verdicts of older heads, from the review comments of the repo owner: they count
    toward the burned fix rounds."""
    out = []
    for c in comments:
        if c.get("author_association") != "OWNER":
            continue
        for second, sha, verdict in MARKER.findall(c.get("body") or ""):
            if sha != head and verdict == "fail":
                stage = Stage.REVIEW_B if second else Stage.REVIEW_CLAUDE
                out.append(Result(sha, stage, State.FAIL, epoch(c.get("updated_at"))))
    return out


CHECKLIST_MARKER = "<!-- merge-guard:checklist -->"


def checklist_comment(comments):
    """{id, body} of the checklist comment of merge-guard (the oldest one of the repo owner), or
    {}: the hidden marker names it, a comment of anyone else with the marker is not ours."""
    mine = [c for c in comments if c.get("author_association") == "OWNER"
            and CHECKLIST_MARKER in (c.get("body") or "") and isinstance(c.get("id"), int)]
    return {"id": mine[0]["id"], "body": mine[0]["body"]} if mine else {}


def pid_alive(pid):
    """/proc only: os.kill(pid, 0) is not a harmless probe on every system."""
    return os.path.isdir("/proc/%d" % pid)


def checks_facts(directory, sha, alive=pid_alive):
    """(results, running) of run_checks from the saved stage-2 result of a head
    (.ai/platform/engine/pr-flow/kod/etap2). Read only: this never computes it."""
    base = os.path.join(directory, sha)
    try:
        with open(base + ".lock", encoding="utf-8") as f:
            pid = int(f.read().strip())
        if pid > 0 and alive(pid):
            return [], True
    except (OSError, ValueError):
        pass
    for path in (base + ".json", base + ".err"):
        try:
            at = os.path.getmtime(path)
        except OSError:
            continue
        state, detail, plan_body = State.UNKNOWN, "stage 2 worker error", None
        if path.endswith(".json"):
            try:
                with open(path, encoding="utf-8") as f:
                    res = json.load(f)
                if res["sha"] != sha or not isinstance(res["ok"], bool):
                    raise ValueError("not a result of this head")
                if res["ok"]:
                    state = State.PASS
                elif behind_only(res):  # HOM-864: main moved on, nothing of the head failed
                    state = State.BEHIND
                elif (res.get("run_checks") or {}).get("exit") != "timeout":
                    state = State.FAIL
                detail = "; ".join(map(str, res.get("findings") or []))[:200]
                plan_body = res.get("body_sha256") if state == State.FAIL and plan_only(res) else None
            except (OSError, ValueError, KeyError, TypeError, AttributeError) as e:
                detail = "unreadable stage 2 result: %s" % e
        return [Result(sha, Stage.CHECKS, state, at, detail=detail, plan_body=plan_body)], False
    return [], False


# ewaluacja_pr states → a fact: (state or None, running)
EVAL_STATES = {"przeszla": (State.PASS, False), "niepotrzebna": (State.PASS, False),
               "odmowa": (State.FAIL, False), "trwa": (None, True), "brak": (None, False),
               "nieczytelne": (None, False)}


# automerge.eval_gate's refusal of a model-prompt head that lacks origin/main (HOM-864; the test
# reads the real text from automerge): the only reason of that refusal
EVAL_BEHIND = re.compile(r"head [0-9a-f]{7,40} does not contain origin/main \(\d+ commit\(s\) behind\)"
                         r"[^;]*$")
STAGE2_BEHIND = "model-prompt: "  # etap2.podsumuj's finding for the same case
STAGE2_PLAN = "plan wdrożenia: "  # etap2.podsumuj's finding of a deploy plan


def behind_only(res):
    """HOM-864: a stage 2 result whose one finding is the model-prompt head without origin/main."""
    found = res.get("findings") or []
    return (len(found) == 1 and str(found[0]).startswith(STAGE2_BEHIND)
            and (res.get("model_prompt") or {}).get("zawiera_main") is False)


def plan_only(res):
    """HOM-2335: a stage 2 result whose one finding is the deploy plan, the part read from the PR body."""
    found = res.get("findings") or []
    return (len(found) == 1 and str(found[0]).startswith(STAGE2_PLAN)
            and (res.get("run_checks") or {}).get("ok") is True)


def eval_fact(stan, opis=""):
    """(state or None, running) of an ewaluacja_pr state; anything unknown is no fact. A refusal
    only for a head behind origin/main is `za_main`, never a FAIL (HOM-864)."""
    if stan == "odmowa" and EVAL_BEHIND.match(opis or ""):
        return State.BEHIND, False
    return EVAL_STATES.get(stan, (None, False))


def checks_passed(facts):
    """CI and run_checks of the head passed: the step before the eval (HOM-1206)."""
    return all(engine.stage_status(facts, s) == Status.PASSED for s in (Stage.CI, Stage.CHECKS))


def with_eval(facts, read, now, out=None):
    """The facts plus the eval reading of the head (K4): only for model-prompt paths and only once
    CI and run_checks of the head passed (HOM-1206: the eval runs before the reviews). `read(pr, sha)` gives
    (ewaluacja_pr state, description). `brak`, `nieczytelne` or a failed read add nothing: the
    engine starts the eval, or the executor's watchdog bounds the wait."""
    intake = engine.intake_of(facts)
    if read is None or intake is None or not intake.needs_eval or not checks_passed(facts):
        return facts
    try:
        stan, opis = read(facts.pr, facts.sha)
    except Exception as e:  # noqa: BLE001 - no reading: no fact
        if out:
            out("merge-guard: eval of PR #%d not read: %s" % (facts.pr, str(e)[:200]))
        return facts
    state, busy = eval_fact(stan, opis)
    if busy:
        return replace(facts, running=facts.running | {(facts.sha, Stage.EVAL)})
    if state is None:
        return facts
    # whole: m9_guard parses it (excepted cases + main runs); only the status-description sink cuts (140)
    detail = ("ewaluacja %s: %s" % (stan, opis or ""))[:2000]
    return replace(facts, results=facts.results + (Result(facts.sha, Stage.EVAL, state, now,
                                                          detail=detail),))


def used_up(pct):
    """A limit window is exhausted when all of it is used: the one definition, for the usage.json
    reading and for the panel's live reading."""
    return pct >= 100


def usage_read_at(data, mtime):
    """When the limit lines of usage.json were read: its `ts` (HOM-1000: a failed ask keeps the
    last good lines with their own time), never later than the write; the mtime of a file
    without `ts`."""
    ts = data.get("ts") if isinstance(data, dict) else None
    if isinstance(ts, bool) or not isinstance(ts, (int, float)) or ts <= 0:
        return mtime
    return min(float(ts), mtime)


def usage_signal(path, now, parse):
    """The claude-usage reading, or None when there is no fresh and usable one."""
    try:
        with open(path, encoding="utf-8") as f:
            at = os.fstat(f.fileno()).st_mtime
            data = json.load(f)
        at = usage_read_at(data, at)
        if now - at > USAGE_MAX_AGE:
            return None
        read = {k: parse(data.get(k, ""), at) for k in ("limit_5h", "limit_tydzien")}
    except (OSError, ValueError, TypeError, AttributeError):
        return None
    resets = [reset for pct, reset in filter(None, read.values()) if used_up(pct)]
    if resets:
        return UsageSignal(True, at, max(resets))
    # "free" needs the 5-hour reading itself
    return UsageSignal(False, at) if read["limit_5h"] else None


class Rules:
    """Class and model-prompt paths, by the rules of this checkout."""

    def __init__(self, root=ROOT):
        self.root = root
        self._mod = None

    def module(self):
        """pr-etykiety of this checkout (klasa(); `.am` is automerge)."""
        if self._mod is None:
            self._mod = _load("merge_guard_klasy", os.path.join(self.root, CLASS_RULES))
        return self._mod

    def ci_judge(self):
        """automerge.ci_reasons of this checkout (HOM-829), None when it cannot be loaded (then a
        red CI run is never superseded). automerge and pr-etykiety are in the restart fingerprint."""
        try:
            return self.module().am.ci_reasons
        except Exception:  # noqa: BLE001 - no gate: FAIL stands
            return None

    def form_judge(self, number):
        """automerge.forma_now of this checkout (HOM-830): check_forma on the PR as it is now, a new
        process per judge, so the rules on disk count without a restart. None: not loaded."""
        try:
            return self.module().am.forma_now(number)
        except Exception:  # noqa: BLE001 - no judge: FAIL stands
            return None

    def docs_only(self, files):
        """automerge.docs_only of this checkout (HOM-882, owner D5); False when it is missing or
        fails, so the head is reviewed (fail closed)."""
        try:
            return self._mod.am.docs_only(files) is True
        except Exception:  # noqa: BLE001 - no rule: a review
            return False

    def review_unseen(self, number, sha):
        """HOM-2125: True when automerge's run registry holds no pr-review run of (PR, head) at all,
        e.g. a hand run in CT 104. An unreadable registry is False: automerge refuses, and that
        refusal escalates (fail closed, no extra review)."""
        try:
            am = self.module().am
            return am.review_reasons(am.review_runs(), number, sha)[1] is None
        except Exception:  # noqa: BLE001 - no reading: automerge decides
            return False

    def intake(self, sha, files, now, base=None, api=None):
        """HOM-1320: with `api`, the modes of every stack move (automerge.add_modes) first."""
        try:
            if not files:
                raise ValueError("no changed files listed")
            self.module()
            if api:
                files = self._mod.am.add_modes(files, base, sha, api)
            with open(os.path.join(self.root, MATRIX_FILE), encoding="utf-8") as f:
                paths = self._mod.am.eval_paths(f.read(), files)
            return Result(sha, Stage.INTAKE, State.PASS, now, klasa=self._mod.klasa(files),
                          needs_eval=bool(paths), docs_only=self.docs_only(files))
        except Exception as e:  # noqa: BLE001 - a classification error is `nieznane`
            return Result(sha, Stage.INTAKE, State.UNKNOWN, now, detail=str(e)[:200])


class Source:
    """The facts of every open PR."""

    def __init__(self, github, etap2_dir, usage_path, rules=None, parse_usage=None, alive=pid_alive,
                 eval_reader=None, out=print, rounds_file=None):
        self.github, self.etap2_dir, self.usage_path = github, etap2_dir, usage_path
        self.rules = rules or Rules()
        self.parse_usage, self.alive = parse_usage, alive
        self.eval_reader, self.out = eval_reader, out  # K4: _eval.stan(gh) from __main__
        self.rounds_file = rounds_file  # HOM-865: None (tests) reads no file

    def open_prs(self):
        return self.github.get("pulls?state=open&per_page=100",
                               ".[] | {number, title, draft, sha: .head.sha, base: .base.sha, "
                               "branch: .head.ref, "
                               "user: .user.login, body, "
                               "labels: [.labels[].name], url: .html_url} | tojson")

    def facts(self, pr, now):
        number, sha = pr["number"], pr["sha"]
        renovate, draft = pr.get("user") in RENOVATE, bool(pr.get("draft"))
        labels, url = tuple(pr.get("labels") or ()), pr.get("url") or ""
        if draft:  # held by the engine: no more reads
            return Facts(number, sha, draft=draft, renovate=renovate, labels=labels, url=url)
        if renovate:
            return self.renovate_facts(pr, now)
        depends_on = self.dependencies(number, pr.get("body"))
        files = self.github.get("pulls/%d/files?per_page=100" % number, FILES_JQ)
        ci, ci_runs = ci_facts(sha, self.github.get(
            "actions/runs?head_sha=%s&per_page=100" % sha,
            ".workflow_runs[] | {id, run_attempt, run_started_at, head_branch, status, conclusion, "
            "path, updated_at, pull_requests: [.pull_requests[]?.number]} | tojson"),
            steps=self.run_steps, pr=number, branch=pr.get("branch"), judge=self.rules.ci_judge(),
            rejudge=self.rules.form_judge(number))
        reviews, reviewing = review_facts(sha, self.github.get(
            "commits/%s/statuses?per_page=100" % sha,
            ".[] | {context, state, description, created_at} | tojson"))
        comments = self.github.get(
            "issues/%d/comments?per_page=100" % number,
            ".[] | {id, body, author_association, updated_at} | tojson")
        history = history_facts(sha, comments)
        checklist = checklist_comment(comments)
        checks, checking = checks_facts(self.etap2_dir, sha, self.alive)
        running = {(sha, s) for s in reviewing}
        running |= {(sha, Stage.CI)} if ci_runs else set()
        running |= {(sha, Stage.CHECKS)} if checking else set()
        intake = self.rules.intake(sha, files, now, pr.get("base"), self.github.api)
        results = [intake] + ci + checks + reviews + history
        claude = sorted((r for r in reviews if r.sha == sha and r.stage == Stage.REVIEW_CLAUDE),
                        key=lambda r: r.at)
        unseen = (intake.klasa in ("A", "B") and Stage.REVIEW_CLAUDE not in reviewing
                  and bool(claude) and claude[-1].state == State.PASS
                  and self.rules.review_unseen(number, sha))
        extra = extra_rounds(self.rounds_file, number)
        facts = Facts(number, sha, tuple(results), frozenset(running), labels=labels,
                      depends_on=depends_on, url=url, checklist_id=checklist.get("id", 0),
                      checklist_body=checklist.get("body", ""),
                      extra_rounds=extra, commits=self.history(pr.get("base"), sha, extra),
                      b_dismissed=b_dismissed(self.rounds_file, number, sha),
                      conflict=intake.klasa == "C" and self.conflict(number), review_unseen=unseen)
        return with_eval(facts, self.eval_reader, now, self.out)

    def history(self, base, head, extra):
        """HOM-1203: (sha, parents, tree) of base...head, read only with the owner's rounds used
        up (only then can a PR spend ROUNDS_CAP); a failed read gives () (no auto round)."""
        if extra < engine.MAX_EXTRA or not (SHA.fullmatch(base or "") and SHA.fullmatch(head)):
            return ()
        try:
            rows = self.github.get("compare/%s...%s" % (base, head), HISTORY_JQ)
            return tuple(dict.fromkeys((r["sha"], tuple(r["parents"]), r["tree"]) for r in rows))
        except (ReadError, KeyError, TypeError):
            return ()

    def renovate_facts(self, pr, now):
        """HOM-1185: a Renovate head: files (class), Actions CI and the commit statuses; no
        comments (no checklist, no review rounds). The conflict is read only once CI passed (a
        read per tick saved on every waiting PR)."""
        number, sha = pr["number"], pr["sha"]
        labels = tuple(pr.get("labels") or ())
        files = self.github.get("pulls/%d/files?per_page=100" % number, FILES_JQ)
        ci, ci_running = ci_facts(sha, self.github.get(
            "actions/runs?head_sha=%s&per_page=100" % sha,
            ".workflow_runs[] | {id, run_attempt, run_started_at, head_branch, status, conclusion, "
            "path, updated_at, pull_requests: [.pull_requests[]?.number]} | tojson"),
            steps=self.run_steps, pr=number, branch=pr.get("branch"), judge=self.rules.ci_judge())
        ci, ci_running, owner = renovate_ci(sha, ci, ci_running, self.github.get(
            "commits/%s/statuses?per_page=100" % sha,
            ".[] | {context, state, description, created_at} | tojson"), labels)
        passed = not ci_running and bool(ci) and ci[-1].state == State.PASS
        intake = self.rules.intake(sha, files, now, pr.get("base"), self.github.api)
        if owner and intake.klasa in ("A", "B"):  # Jev held it, the owner took it: class C path
            intake = replace(intake, klasa="C")
        return Facts(number, sha, tuple([intake] + ci),
                     frozenset({(sha, Stage.CI)} if ci_running else ()), renovate=True,
                     labels=labels, url=pr.get("url") or "",
                     extra_rounds=extra_rounds(self.rounds_file, number),
                     conflict=passed and self.conflict(number))

    def run_steps(self, run_id, attempt):
        """The jobs of one attempt of a workflow run with their steps (GET), for ci_facts
        (HOM-829); `runner_id` 0 = no runner took the job (HOM-2315)."""
        return self.github.get("actions/runs/%d/attempts/%d/jobs?per_page=100" % (run_id, attempt),
                               ".jobs[] | {name, runner_id, steps: [.steps[]? | {name, conclusion, started_at}]}"
                               " | tojson")

    def conflict(self, number):
        """HOM-893: GitHub says the PR conflicts with its base (REST `pulls/N`: `mergeable` false
        or `mergeable_state` dirty). Only that: `blocked` is the required check still pending, and
        null (GitHub still computing after main moved), a failed read or no row are not a conflict
        (fail-open, the next tick reads again)."""
        try:
            rows = self.github.get("pulls/%d" % number,
                                   ". | {mergeable, mergeable_state} | tojson")
        except ReadError:
            return False
        row = rows[0] if rows and isinstance(rows[0], dict) else {}
        return row.get("mergeable") is False or row.get("mergeable_state") == "dirty"

    def dependencies(self, number, body):
        """What every PR named by a `Depends-On:` line is. A dependency that cannot be read holds
        the PR (fail closed) instead of failing the whole read."""
        out = []
        for dep in parse_depends_on(body, number):
            try:
                rows = self.github.get("pulls/%d" % dep, ". | {state, merged_at} | tojson")
            except ReadError:
                rows = []
            out.append(Dependency(dep, dependency_state(rows[0] if rows else None)))
        return tuple(out)

    def signal(self, now):
        try:
            if self.parse_usage is None:
                self.parse_usage = _load("merge_guard_limit",
                                         os.path.join(ROOT, USAGE_PARSER)).parse_usage
        except Exception:  # noqa: BLE001 - no signal: LIMIT results still hold the queue
            return None
        return usage_signal(self.usage_path, now, self.parse_usage)
