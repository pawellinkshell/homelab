"""The transition table and the decision function of merge-guard (HOM-811).

Stateless: `decide(facts, now)` reads the facts of one PR head and returns exactly one next
action. Stages never call each other; whatever carries an action out only adds facts (a result, a
running stage, a done key), and the next call reads them. No I/O, no clock, no environment.

Flow (a step starts only when every stage of the step before it passed):

    wejscie -> [ci | run_checks] -> [recenzja_claude | recenzja_codex] -> ewaluacja*
            -> scalenie -> wdrozenie**          * model-prompt paths only   ** class B only

Results are PASS, FAIL, `nieznane` or LIMIT (`state_from_exit` for a worker's exit code).
"""
from .model import (CLASSES, REVIEWS, Action, Decision, Facts, Hold, Result, Stage, State, Status)

MAX_ROUNDS = 5                # owner 2026-11-13 (CLAUDE.md): after the fifth FAIL ask the owner
LIMIT_WINDOW = 5 * 3600       # s: a limit with no known reset time ends at the latest after this

EXIT_STATES = {0: State.PASS, 1: State.FAIL, 7: State.LIMIT}

# What one stage asks for. None: the stage is done, the step may go on.
TRANSITIONS = {
    Status.NOT_STARTED: Action.START,
    Status.RUNNING: Action.WAIT,
    Status.PASSED: None,
    Status.FAILED: Action.RETURN_FOR_FIX,
    Status.UNKNOWN_ONCE: Action.RETRY,
    Status.UNKNOWN_AGAIN: Action.ESCALATE,
    Status.LIMITED: Action.START,  # only reached when the hold is over: resume, not a retry
}
# Stage-specific forms of a table action.
OVERRIDES = {
    (Stage.MERGE, Action.START): Action.MERGE,
    (Stage.DEPLOY, Action.START): Action.DEPLOY,
    # a merged PR cannot go back for a fix: the worker rolled back, the owner is asked
    (Stage.DEPLOY, Action.RETURN_FOR_FIX): Action.ESCALATE,
}
# The form of a one-time action whose idempotency key is already in Facts.done.
AFTER_DONE = {
    Action.START: Action.WAIT,
    Action.RETRY: Action.WAIT,
    Action.MERGE: Action.WAIT,
    Action.DEPLOY: Action.WAIT,
    Action.RETURN_FOR_FIX: Action.WAIT_PUSH,
    Action.ESCALATE: Action.WAIT_OWNER,
    Action.ASK_OWNER_MERGE: Action.WAIT_OWNER,
}
# Two stages in one step: the first action in this list that any of them asks for wins.
PRIORITY = (Action.RETURN_FOR_FIX, Action.WAIT_PUSH, Action.ESCALATE, Action.ASK_OWNER_MERGE,
            Action.RETRY, Action.MERGE, Action.DEPLOY, Action.START, Action.WAIT, Action.WAIT_OWNER)
STARTS = (Action.START, Action.RETRY)


def state_from_exit(code):
    """A stage worker's exit code as a result: 0 PASS, 1 FAIL, 7 LIMIT (usage limit, as in
    pr-review); anything else, a timeout (None) or a signal is `nieznane`."""
    return EXIT_STATES.get(code, State.UNKNOWN)


# ---------- reading the facts ----------

def _history(facts, sha, stage):
    """Results of one (SHA, stage), oldest first."""
    return sorted((r for r in facts.results if r.sha == sha and r.stage == stage), key=lambda r: r.at)


def _valid_intake(r):
    return r.klasa in CLASSES and isinstance(r.needs_eval, bool)


def _state(r):
    """An intake PASS without a usable class is not a PASS."""
    if r.stage == Stage.INTAKE and r.state == State.PASS and not _valid_intake(r):
        return State.UNKNOWN
    return r.state


def stage_status(facts, stage):
    """The status of `stage` for the head SHA."""
    if (facts.sha, stage) in facts.running:
        return Status.RUNNING
    history = _history(facts, facts.sha, stage)
    if not history:
        return Status.NOT_STARTED
    last = _state(history[-1])
    if last == State.PASS:
        return Status.PASSED
    if last == State.FAIL:
        return Status.FAILED
    if last == State.LIMIT:
        return Status.LIMITED
    return Status.UNKNOWN_ONCE if unknown_streak(facts, stage) == 1 else Status.UNKNOWN_AGAIN


def unknown_streak(facts, stage):
    """How many `nieznane` in a row the (head SHA, stage) ends with."""
    streak = 0
    for r in reversed(_history(facts, facts.sha, stage)):
        state = _state(r)
        if state == State.LIMIT:  # neither a `nieznane` nor an answer: it keeps the streak
            continue
        if state != State.UNKNOWN:
            break
        streak += 1
    return streak


def intake_of(facts):
    """The passed intake result of the head, else None."""
    if stage_status(facts, Stage.INTAKE) != Status.PASSED:
        return None
    return _history(facts, facts.sha, Stage.INTAKE)[-1]


def failed_shas(facts):
    """SHAs that burned a fix round: any FAIL before the merge, one round per SHA."""
    return {r.sha for r in facts.results if r.state == State.FAIL and r.stage != Stage.DEPLOY}


def steps(facts):
    """The steps of this PR, in order; a step with two stages runs them in parallel."""
    intake = intake_of(facts)
    if intake is None:
        return [(Stage.INTAKE,)]
    deploy = [(Stage.DEPLOY,)] if intake.klasa == "B" else []
    if facts.merged:
        return [(Stage.INTAKE,)] + deploy
    out = [(Stage.INTAKE,), (Stage.CI, Stage.CHECKS), REVIEWS]
    if intake.needs_eval:
        out.append((Stage.EVAL,))
    return out + [(Stage.MERGE,)]


# ---------- the decision ----------

def _limit_end(history, signal):
    """When the pause for a (SHA, stage) whose latest result is LIMIT ends; None: it is over.
    Without a reset time of its own: the signal's reset covers it; a newer "free" signal ends it,
    but only for the first LIMIT in a row (a second one waits the whole window, so a wrong
    signal cannot start the stage again and again)."""
    last = history[-1]
    if last.reset_at and last.reset_at > last.at:
        return last.reset_at
    repeated = len(history) > 1 and history[-2].state == State.LIMIT
    if signal is not None:
        if signal.exhausted and signal.reset_at:
            return None  # limit_hold already holds until the signal's reset
        if not signal.exhausted and signal.at > last.at and not repeated:
            return None
    return last.at + LIMIT_WINDOW


def limit_hold(all_facts, signal, now):
    """The pause of the whole queue, or None. Sources: the claude-usage signal and every stage
    whose latest result is LIMIT."""
    untils = []
    if signal is not None and signal.exhausted:
        until = signal.reset_at or signal.at + LIMIT_WINDOW
        if now < until:
            untils.append((until, "claude-usage: the limit is used up"))
    for facts in all_facts:
        for sha, stage in {(r.sha, r.stage) for r in facts.results}:
            history = _history(facts, sha, stage)
            if history[-1].state != State.LIMIT:
                continue
            until = _limit_end(history, signal)
            if until is not None and now < until:
                untils.append((until, "PR #%d %s stopped on the usage limit" % (facts.pr, stage.value)))
    if not untils:
        return None
    until, reason = max(untils)
    return Hold(until, reason)


def _key(facts, stage, action):
    """The idempotency key of a one-time action; START and RETRY count the attempts."""
    if action == Action.RETURN_FOR_FIX:  # one return per SHA, whatever stage failed
        return "mg:%d:%s:return" % (facts.pr, facts.sha)
    key = "mg:%d:%s:%s:%s" % (facts.pr, facts.sha, stage.value, action.value.lower())
    if action in (Action.START, Action.RETRY, Action.MERGE, Action.DEPLOY):
        key += ":%d" % len(_history(facts, facts.sha, stage))
    return key


def _ask(facts, stage):
    """(effective action, idempotency key) of one stage, (None, None) when it passed."""
    status = stage_status(facts, stage)
    intake = intake_of(facts)
    if stage == Stage.MERGE and intake is not None and intake.klasa == "C":
        action = Action.ASK_OWNER_MERGE  # never automerge, whatever the facts say
    else:
        action = TRANSITIONS[status]
        if stage == Stage.MERGE and status == Status.PASSED:
            return Action.WAIT, None  # merge reported, GitHub does not show it yet
    if action is None:
        return None, None
    action = OVERRIDES.get((stage, action), action)
    if action == Action.WAIT:
        return action, None
    key = _key(facts, stage, action)
    return (AFTER_DONE[action], key) if key in facts.done else (action, key)


def _flow(facts):
    """The decision without the limit pause."""
    intake = intake_of(facts)
    klasa = intake.klasa if intake else None
    rounds = len(failed_shas(facts))
    shown = tuple((s, stage_status(facts, s)) for step in steps(facts) for s in step)

    def decision(action, stages=(), reason="", **kw):
        return Decision(facts.pr, facts.sha, action, tuple(stages), reason, klasa,
                        rounds=rounds, statuses=shown, **kw)

    if facts.renovate:
        return decision(Action.SKIP, reason="Renovate PR: renovate and homelab-renowacja handle it")
    if facts.closed and not facts.merged:
        return decision(Action.DONE, reason="closed without a merge")
    if facts.draft and not facts.merged:
        return decision(Action.SKIP, reason="draft")

    for step in steps(facts):
        asked = [(stage,) + _ask(facts, stage) for stage in step]
        wanted = [a for _, a, _ in asked if a is not None]
        if not wanted:
            continue
        action = min(wanted, key=PRIORITY.index)
        stages = [s for s, a, _ in asked if a == action]
        keys = tuple(dict.fromkeys(k for _, a, k in asked if a == action and k))
        why = ", ".join("%s=%s" % (s.value, stage_status(facts, s).value) for s in step)
        if step == REVIEWS or step == (Stage.EVAL,):
            if action in STARTS:
                spent = len(failed_shas(facts) - {facts.sha})
                budget = MAX_ROUNDS + facts.extra_rounds
                if spent >= budget:
                    return _exhausted(facts, decision, stages, budget, False)
                if step == REVIEWS and (facts.sha, Stage.EVAL) in facts.running:
                    return decision(Action.WAIT, (Stage.EVAL,),
                                    "the eval runs: reviews never run next to it")
        if action == Action.RETURN_FOR_FIX:
            budget = MAX_ROUNDS + facts.extra_rounds
            if rounds >= budget:
                return _exhausted(facts, decision, stages, budget, True)
        return decision(action, stages, why, keys=keys,
                        burns_round=action == Action.RETURN_FOR_FIX)

    if facts.merged:
        return decision(Action.DONE, reason="merged" + (" and deployed" if klasa == "B" else ""))
    raise AssertionError("an open PR always ends on the merge step")


def _exhausted(facts, decision, stages, budget, burns):
    key = "mg:%d:rounds:%d" % (facts.pr, budget)
    action = Action.WAIT_OWNER if key in facts.done else Action.ESCALATE
    return decision(action, stages, "%d fix rounds used up: no more without the owner" % budget,
                    keys=(key,), burns_round=burns and action == Action.ESCALATE)


def decide(facts: Facts, now: float, signal=None, hold=None) -> Decision:
    """The one next action for the head of a PR. `hold` is the pause of the whole queue
    (decide_queue); without it the PR's own facts and `signal` are read."""
    out = _flow(facts)
    hold = hold or limit_hold([facts], signal, now)
    if hold is None or out.action in (Action.DONE, Action.SKIP):
        return out
    return Decision(out.pr, out.sha, Action.HOLD_LIMIT, (), hold.reason, out.klasa,
                    rounds=out.rounds, until=hold.until, statuses=out.statuses)


def decide_queue(all_facts, now, signal=None):
    """One decision per PR; a limit seen anywhere holds all of them."""
    all_facts = list(all_facts)
    hold = limit_hold(all_facts, signal, now)
    return [decide(f, now, signal, hold) for f in all_facts]


__all__ = ["MAX_ROUNDS", "LIMIT_WINDOW", "TRANSITIONS", "Result", "decide", "decide_queue",
           "failed_shas", "limit_hold", "stage_status", "state_from_exit", "steps", "unknown_streak"]
