"""Facts, states and actions of merge-guard (HOM-811). Data only, no I/O."""
import re
from dataclasses import dataclass
from enum import Enum
from typing import Optional


class State(str, Enum):
    """The results of a stage (the four states, plus `za_main` of HOM-864). "Not started" and
    "running" are not results."""
    PASS = "PASS"        # the stage passed for this SHA
    FAIL = "FAIL"        # a real error or a rejected review: burns one fix round
    UNKNOWN = "nieznane"  # technical error, timeout, unreadable log: one retry, then the owner
    LIMIT = "LIMIT"      # a usage limit is used up: pause the stages that spend it
    BEHIND = "za_main"   # HOM-864: only the head's lack of origin/main failed (model-prompt): no round


# HOM-1188: the detail of a `nieznane` that is pr-review's own run limit (exit 5). Stored as
# `nieznane`, not as a new State: a reverted engine would drop that and wait on the head for ever.
RUN_LIMIT_DETAIL = "pr-review run limit (exit 5)"
PREFLIGHT_DETAIL = "pr-review exit 8"  # form findings or stage 2: no review run (HOM-1947)
# HOM-2222: the PR form alone (title, body, commit messages). No round: the head waits for an edited
# body or a new commit. Its return key is not in ROUND_SUFFIXES on purpose.
FORM_DETAIL = PREFLIGHT_DETAIL + " (form)"
FORM_RETURN = ":return-form"
CLOSES = re.compile(r"\bCloses\s+(HOM-\d+)\b", re.I)  # the issue of the PR body (HOM-1020)


class Stage(str, Enum):
    INTAKE = "wejscie"
    CI = "ci"
    CHECKS = "run_checks"
    REVIEW_CLAUDE = "recenzja_claude"
    REVIEW_B = "recenzja_b"
    EVAL = "ewaluacja"
    MERGE = "scalenie"    # automerge: only the merge on GitHub
    DEPLOY = "wdrozenie"  # the follow-up of homelab-renowacja after the merge (class B, executor)


REVIEWS = (Stage.REVIEW_CLAUDE, Stage.REVIEW_B)  # the second one: class B only
CLASSES = ("A", "B", "C")


class Status(str, Enum):
    """What the facts say about one stage of one SHA."""
    NOT_STARTED = "brak"
    RUNNING = "w_toku"
    PASSED = "PASS"
    FAILED = "FAIL"
    UNKNOWN_ONCE = "nieznane_1"
    UNKNOWN_AGAIN = "nieznane_2"
    LIMITED = "LIMIT"
    BEHIND = "za_main"  # HOM-864: stage 2 or the eval refused only because main moved on
    RUN_LIMIT = "limit_recenzji"  # HOM-1188: pr-review refuses another run: the owner, no retry
    DISMISSED = "odrzucona"  # HOM-1251: the owner dismissed the review B FAIL of the head (TOTP): passed


class Action(str, Enum):
    START = "START"                      # start the stages (two at once = in parallel)
    RETRY = "RETRY"                      # the one automatic retry after `nieznane`
    WAIT = "WAIT"                        # something runs or its result is on the way
    RETURN_FOR_FIX = "RETURN_FOR_FIX"    # burn a round, give the PR back for a fix
    WAIT_PUSH = "WAIT_PUSH"              # returned: only a new SHA moves the PR on
    ESCALATE = "ESCALATE"                # ask the owner in Linear, once
    ASK_OWNER_MERGE = "ASK_OWNER_MERGE"  # class C: the owner merges, ask once
    WAIT_OWNER = "WAIT_OWNER"            # asked: wait for the owner
    MERGE = "MERGE"                      # automerge (class A and B)
    DEPLOY = "DEPLOY"                    # log records of the deploy follow-up (executor, wdrozenie.py)
    HOLD_LIMIT = "HOLD_LIMIT"            # the stages wait for a usage limit, nothing else to do
    DONE = "DONE"
    SKIP = "SKIP"                        # not for merge-guard (unused since HOM-1185: Renovate is merged)
    HOLD_GATE = "HOLD_GATE"              # an entry gate holds the PR on `wejscie` (K2)
    SYNC = "SYNC"                        # HOM-864: merge origin/main into the branch, once per head


@dataclass(frozen=True)
class Result:
    """One finished attempt of a stage on one SHA."""
    sha: str
    stage: Stage
    state: State
    at: float = 0.0                      # epoch seconds
    reset_at: Optional[float] = None     # LIMIT only: when the limit resets, if known
    klasa: Optional[str] = None          # INTAKE only: A, B or C
    needs_eval: Optional[bool] = None    # INTAKE only: the PR changes model-prompt paths
    docs_only: Optional[bool] = None     # INTAKE only: automerge.docs_only, no model review (D5)
    detail: str = ""
    plan_body: Optional[str] = None      # CHECKS only: the SHA-256 of the PR body whose deploy plan is the one failure

    @property
    def run_limit(self):
        return self.state == State.UNKNOWN and self.detail.startswith(RUN_LIMIT_DETAIL)


MERGED, OPEN, CLOSED, UNREAD = "merged", "open", "closed", "unread"


@dataclass(frozen=True)
class Dependency:
    """One `Depends-On: #N` of a PR body and what the PR it names is."""
    pr: int
    state: str = UNREAD                  # MERGED, OPEN, CLOSED (without a merge) or UNREAD


@dataclass(frozen=True)
class Facts:
    """Everything known about one PR. Only the facts of `sha` (the head) decide the stages;
    older SHAs count only toward the burned fix rounds."""
    pr: int
    sha: str
    results: tuple = ()                  # Result, any SHA
    running: frozenset = frozenset()     # {(sha, Stage)}
    done: frozenset = frozenset()        # idempotency keys of actions already carried out
    closed: bool = False
    draft: bool = False
    renovate: bool = False
    labels: tuple = ()                   # label names of the PR (K2: wip, hold, guard:override)
    depends_on: tuple = ()               # Dependency of every `Depends-On: #N` of the PR body
    url: str = ""                        # html_url of the PR (details link of the check)
    checklist_id: int = 0                # the existing merge-guard checklist comment, 0 = none
    checklist_body: str = ""             # its body: an equal new body is not written again
    extra_rounds: int = 0                # rounds the owner allowed beyond the limit
    shared_with: tuple = ()              # other open PRs with the same head SHA (HOM-865)
    b_dismissed: bool = False            # HOM-1251: the owner's rounds file dismisses review B
                                         # review of this head (sources.b_dismissed)
    conflict: bool = False               # class C and Renovate: GitHub says the head conflicts with main
                                         # (HOM-893, HOM-1185)
    review_unseen: bool = False          # HOM-2125: the head's review PASS has no run in automerge's
                                         # registry (a hand run in CT 104; sources.Rules.review_unseen)
    commits: tuple = ()                  # HOM-1203: (sha, parents, tree) of the head's history
                                         # from the merge base (no parents); read only past the
                                         # owner's rounds (sources.Source.history)


@dataclass(frozen=True)
class UsageSignal:
    """The account-wide reading of claude-usage."""
    exhausted: bool
    at: float                            # when it was read
    reset_at: Optional[float] = None


@dataclass(frozen=True)
class Hold:
    until: float
    reason: str


@dataclass(frozen=True)
class Decision:
    """The one next action for a PR head."""
    pr: int
    sha: str
    action: Action
    stages: tuple = ()                   # the stages the action is about
    reason: str = ""
    klasa: Optional[str] = None
    keys: tuple = ()                     # idempotency keys: the executor adds them to Facts.done
    burns_round: bool = False
    rounds: int = 0                      # fix rounds burned so far, this one included
    until: Optional[float] = None        # HOLD_LIMIT only
    statuses: tuple = ()                 # ((Stage, Status), ...) of the head
    gates: tuple = ()                    # entry gates that hold the PR: "draft", "wip", "hold",
                                         # "depends-on:#N"
    override: tuple = ()                 # gates a `guard:override` label let through (audit trail)
    exhausted: bool = False              # the fix rounds are used up (a failure, not an owner ask)
