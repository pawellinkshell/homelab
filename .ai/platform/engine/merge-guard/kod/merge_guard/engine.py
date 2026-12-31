"""The transition table and the decision function of merge-guard (HOM-811).

Stateless: `decide(facts, now)` reads the facts of one PR head and returns exactly one next
action. Stages never call each other; whatever carries an action out only adds facts (a result, a
running stage, a done key), and the next call reads them. No I/O, no clock, no environment.

Flow (a step starts only when every stage of the step before it passed):

    wejscie -> [ci | run_checks] -> ewaluacja* -> [recenzja_claude | recenzja_b**]
            -> scalenie                         * model-prompt paths only   ** class B only

The eval runs before the reviews (HOM-1206): the executor hands its result of this head to both
reviewers, so no review reads an eval claim of an older head from the PR body.

A Renovate PR (HOM-1185, owner 2026-12-07) takes the short path: wejscie -> ci -> scalenie, no
checks, review or eval (its diff is a version or a digest; `ci` holds its commit statuses too,
sources.renovate_ci). Class C still goes to the owner, and so does a PR Jev held that the owner made ready.

Only open PRs are decided. The class B deploy after the merge is the executor's follow-up
(`executor.follow`, wdrozenie.py), not a stage of this table (HOM-888).

Results are PASS, FAIL, `nieznane` or LIMIT (`state_from_exit` for a worker's exit code), and
`za_main` (HOM-864): stage 2 or the eval refused a model-prompt head only because it lacks
origin/main. That burns no round: SYNC updates the branch once (GitHub update-branch); a merge
conflict goes back to the author (HOM-1951), any other failed or unanswered update asks the owner.

One retry rule (HOM-888): every `nieznane` of a (head, stage), whatever produced it (an exit code,
the watchdog, a failed merge, GitHub's API failing past its window), gets one automatic RETRY, then
the owner (`after_unknown`). The executor and the panel read this rule, never a copy of it.
The one exception (HOM-1188): pr-review's own run limit (`Result.run_limit`) goes to the owner at
once, since a retry of the same head ends the same way.

A usage limit pauses only what spends it (HOM-816): the Claude subscription pauses the new attempts
of `recenzja_claude` and `ewaluacja`; every other stage keeps its decision.
"""
from .model import (CLASSES, MERGED, REVIEWS, Action, Decision, Facts, Hold, Result, Stage, State,
                    Status, FORM_DETAIL, FORM_RETURN)

MAX_ROUNDS = 6                # owner 2026-12-08 (HOM-1252; was 2, D3 of HOM-860): rounds without the owner
ROUNDS_CAP = 11               # HOM-1252: the hard cap with the owner's extra rounds (unchanged: was 2 + 9)
MAX_EXTRA = ROUNDS_CAP - MAX_ROUNDS  # extra rounds of the rounds file that still count
LIMIT_WINDOW = 5 * 3600       # s: a limit with no known reset time ends at the latest after this
RUN_LIMIT_ASK = ":limit"    # HOM-1188: on the generic escalation key
BURNED = ":burned"          # HOM-865: the round key of an escalated failing head (failed_shas)
GRANTED_RETURN = ":return-extra"  # HOM-865: a return past MAX_ROUNDS, under an owner grant
# HOM-1188: the round of a head whose FAIL sits next to the run limit ask. Not BURNED: below the
# round cap a reverted engine reads that key as an issued return and would not return the FAIL
LIMIT_BURNED = ":limit-burned"
ROUND_SUFFIXES = (":return", GRANTED_RETURN, BURNED, LIMIT_BURNED)  # the keys that burned a round of a head
FREE_RESUMES = 2              # LIMITs in a row that a newer free claude-usage reading ends at once
SYNC = ":sync"                # HOM-864: the one update-branch of a head behind origin/main
SYNC_FAILED = ":failed"       # HOM-864: the executor's mark of a failed or unanswered update
SYNC_CONFLICT = ":conflict"   # HOM-1951: GitHub refused it for a merge conflict: only a new commit helps
MAX_SYNCS = 2                 # HOM-864 (WF-08): updates per PR; then main moves too fast: the owner
MAX_UNKNOWN_RETRIES = 1       # HOM-888: automatic retries of a `nieznane` per (head, stage)

# The stages that spend the tokens of the active Claude subscription: they share one pause.
# HOM-1341: review B too, it runs on Claude Sonnet since HOM-1334
CLAUDE_STAGES = (Stage.REVIEW_CLAUDE, Stage.REVIEW_B, Stage.EVAL)

# Entry gates (K2). Labels that hold a PR by hand, and the label that lets a hold through.
HOLD_LABELS = ("wip", "hold")
OVERRIDE_LABEL = "guard:override"
SHARED_GATE = "wspolny-commit"  # HOM-865: another open PR has the same head SHA
CONFLICT_GATE = "konflikt"      # HOM-1185: a Renovate head GitHub reports in conflict with main
FIXED_GATES = ("draft", CONFLICT_GATE)  # gates `guard:override` never lets through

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
    Status.BEHIND: Action.SYNC,  # HOM-864: never a FAIL, no round
    Status.RUN_LIMIT: Action.ESCALATE,  # HOM-1188: no retry, no round
    Status.DISMISSED: None,  # HOM-1251: the owner dismissed the review B FAIL of the head
}
# Stage-specific forms of a table action.
OVERRIDES = {
    (Stage.MERGE, Action.START): Action.MERGE,
}
# The form of a one-time action whose idempotency key is already in Facts.done.
AFTER_DONE = {
    Action.START: Action.WAIT,
    Action.RETRY: Action.WAIT,
    Action.MERGE: Action.WAIT,
    Action.RETURN_FOR_FIX: Action.WAIT_PUSH,
    Action.ESCALATE: Action.WAIT_OWNER,
    Action.ASK_OWNER_MERGE: Action.WAIT_OWNER,
    Action.SYNC: Action.WAIT,  # the new head is on its way
}
# Two stages in one step: the first action in this list that any of them asks for wins.
PRIORITY = (Action.RETURN_FOR_FIX, Action.WAIT_PUSH, Action.ESCALATE, Action.ASK_OWNER_MERGE,
            Action.SYNC, Action.RETRY, Action.MERGE, Action.START, Action.WAIT, Action.WAIT_OWNER)
STARTS = (Action.START, Action.RETRY)
ATTEMPTS = STARTS + (Action.MERGE,)  # what the pause of a stage holds back


def state_from_exit(code):
    """A stage worker's exit code as a result: 0 PASS, 1 FAIL, 7 LIMIT (usage limit, as in
    pr-review); anything else, a timeout (None) or a signal is `nieznane`."""
    return EXIT_STATES.get(code, State.UNKNOWN)


def after_unknown(streak):
    """HOM-888: the one retry rule. The action after `streak` `nieznane` in a row of one (head,
    stage): RETRY up to MAX_UNKNOWN_RETRIES times, then ESCALATE (the owner)."""
    return Action.RETRY if streak <= MAX_UNKNOWN_RETRIES else Action.ESCALATE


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
        if stage == Stage.REVIEW_CLAUDE and _own_review_needed(facts):
            return Status.NOT_STARTED
        return Status.PASSED
    if last == State.FAIL:
        # HOM-1251: the owner dismissed the review B FAIL of this head (TOTP page, root rounds file)
        if stage == Stage.REVIEW_B and facts.b_dismissed:
            return Status.DISMISSED
        return Status.FAILED
    if last == State.LIMIT:
        return Status.LIMITED
    if last == State.BEHIND:
        return Status.BEHIND
    if history[-1].run_limit:
        return Status.RUN_LIMIT
    return (Status.UNKNOWN_ONCE if after_unknown(unknown_streak(facts, stage)) == Action.RETRY
            else Status.UNKNOWN_AGAIN)


def _own_review_needed(facts):
    """HOM-2125: automerge cannot see the run of the head's review PASS (a hand run in CT 104), so
    merge-guard reviews the head itself, once: after its own start the PASS stands and automerge
    decides (it refuses with its reason). Class A and B only; class C merges by the owner."""
    if not facts.review_unseen:
        return False
    intake = intake_of(facts)
    own = "mg:%d:%s:%s:" % (facts.pr, facts.sha, Stage.REVIEW_CLAUDE.value)
    return (intake is not None and intake.klasa in ("A", "B")
            and not any(k.startswith(own) for k in facts.done))


def unknown_streak(facts, stage):
    """How many `nieznane` in a row the (head SHA, stage) ends with."""
    streak = 0
    for r in reversed(_history(facts, facts.sha, stage)):
        state = _state(r)
        if state == State.LIMIT:  # neither a `nieznane` nor an answer: it keeps the streak
            continue
        if state != State.UNKNOWN or r.run_limit:
            break
        streak += 1
    return streak


def intake_of(facts):
    """The passed intake result of the head, else None."""
    if stage_status(facts, Stage.INTAKE) != Status.PASSED:
        return None
    return _history(facts, facts.sha, Stage.INTAKE)[-1]


def reviews_of(klasa):
    """The reviewers a PR needs: the second one (review B) only for class B."""
    return REVIEWS if klasa == "B" else (Stage.REVIEW_CLAUDE,)


def review_step(intake, facts=None):
    """The reviewers the head of this intake needs: none for a class A head of documentation only
    (owner D5, HOM-882: `automerge.docs_only`, the same rule the merge applies), else
    reviews_of(klasa). Only an intake that said True skips them (None, an unknown rule: reviewed).
    HOM-1602: a review someone ran on such a head anyway still counts while it runs and when it
    failed (`facts` of the head), so its FAIL is returned, never merged past.
    Class B gets both reviews in every round (HOM-1078: owner 2026-12-05 replaced D2 of HOM-883)."""
    if intake.klasa == "A" and intake.docs_only is True:
        if facts is not None and stage_status(facts, Stage.REVIEW_CLAUDE) in (
                Status.RUNNING, Status.FAILED):
            return (Stage.REVIEW_CLAUDE,)
        return ()
    return reviews_of(intake.klasa)


def failed_shas(facts):
    """SHAs that burned a fix round: a FAIL before the merge of a stage this PR needs, one round
    per SHA. Every review B FAIL of the head blocks (HOM-1078); an older head's counts through its
    return key."""
    return _burned(facts)


def form_only(facts):
    """HOM-2222: every FAIL of the head is a form finding of pr-review, which started no run."""
    failed = [r for r in facts.results if r.sha == facts.sha and r.state == State.FAIL]
    return bool(failed) and all(r.detail.startswith(FORM_DETAIL) for r in failed)


def _burned(facts):
    intake = intake_of(facts)
    ignored = set()  # HOM-888: no `wdrozenie` result reaches the facts (no engine stage)
    if intake is not None and Stage.REVIEW_B not in reviews_of(intake.klasa):
        ignored.add(Stage.REVIEW_B)
    # HOM-882: a review the head does not need (documentation only) burns no round of the head
    unneeded = set(REVIEWS) - set(review_step(intake, facts)) if intake is not None else set()
    burned = {r.sha for r in facts.results if r.state == State.FAIL and r.stage not in ignored
              and not r.detail.startswith(FORM_DETAIL)
              and not (r.sha == facts.sha and r.stage in unneeded)
              and (r.stage != Stage.REVIEW_B or r.sha == facts.sha)
              and not (r.sha == facts.sha and r.stage == Stage.REVIEW_B and facts.b_dismissed)}
    # HOM-865: an older head merge-guard returned for a fix, whatever failed (also only CI, which
    # leaves no review marker behind). The head itself counts by its results only: a red CI run a
    # newer full run superseded gives its round back (HOM-829). `:burned` is the key the escalation
    # of a failing head writes instead of the return key (review B4 of ae6c8bf: a reverted engine
    # must still return that head); `:return-extra` the return under an owner grant.
    prefix = "mg:%d:" % facts.pr
    returned = {k[len(prefix):].rsplit(":", 1)[0] for k in facts.done
                if k.startswith(prefix) and k.endswith(ROUND_SUFFIXES)}
    return burned | (returned - {facts.sha})


def steps(facts):
    """The steps of this PR, in order; a step with two stages runs them in parallel."""
    intake = intake_of(facts)
    if intake is None:
        return [(Stage.INTAKE,)]
    if facts.renovate:  # HOM-1185: CI and the Renovate statuses are the only gates before the merge
        return [(Stage.INTAKE,), (Stage.CI,), (Stage.MERGE,)]
    out = [(Stage.INTAKE,), (Stage.CI, Stage.CHECKS)]
    if intake.needs_eval:  # HOM-1206: before the reviews, so they read the eval of this head
        out.append((Stage.EVAL,))
    if review_step(intake, facts):
        out.append(review_step(intake, facts))
    return out + [(Stage.MERGE,)]


# ---------- entry gates (K2) ----------

def entry_gates(facts):
    """(gate, reason) of everything that holds the PR on `wejscie`, in a fixed order. A draft is
    first: `guard:override` never lets it through (GitHub does not merge a draft either)."""
    gates = []
    if facts.draft:
        gates.append(("draft", "szkic (Draft): oznacz jako gotowy do recenzji"))
    for label in HOLD_LABELS:
        if label in facts.labels:
            gates.append((label, "etykieta `%s`: zdejmij ją, gdy PR jest gotowy" % label))
    if facts.renovate and facts.conflict:
        gates.append((CONFLICT_GATE, "konflikt z `main`: Renovate odświeży gałąź"))
    for dep in sorted(facts.depends_on, key=lambda d: d.pr):
        if dep.state == MERGED:
            continue
        why = {"open": "czeka na scalenie #%d", "closed": "#%d zamknięty bez scalenia",
               }.get(dep.state, "zależność #%d nieczytelna")
        gates.append(("depends-on:#%d" % dep.pr, why % dep.pr))
    return gates


def gate_outcome(facts):
    """(blocking gates, overridden gates). `guard:override` passes `wip`, `hold` and `Depends-On`
    only, never a draft or a conflict."""
    gates = entry_gates(facts)
    if OVERRIDE_LABEL in facts.labels:
        return ([g for g in gates if g[0] in FIXED_GATES], [g for g in gates if g[0] not in FIXED_GATES])
    return gates, []


# ---------- the decision ----------

def _limits_in_a_row(history):
    """How many LIMIT results the history of one (SHA, stage) ends with."""
    count = 0
    for r in reversed(history):
        if r.state != State.LIMIT:
            break
        count += 1
    return count


def _limit_end(history, reading):
    """When the pause for a (SHA, stage) whose latest result is LIMIT ends; None: it is over, or
    the reading itself holds. `reading` is the current claude-usage reading (None: a stage that
    does not spend Claude tokens, or no fresh reading); it goes before what the old result says:
    - used up: limit_hold pauses on the reading, until the reading's own reset;
    - free and taken after the result: over at once, whatever reset the result named (the owner may
      have switched the account). Not past FREE_RESUMES LIMITs in a row: then the reading does not
      describe what the stage runs on, and retries stay bounded.
    Else: the result's reset time, or LIMIT_WINDOW."""
    last = history[-1]
    if reading is not None:
        if reading.exhausted:
            return None
        if reading.at > last.at and _limits_in_a_row(history) <= FREE_RESUMES:
            return None
    if last.reset_at and last.reset_at > last.at:
        return last.reset_at
    return last.at + LIMIT_WINDOW


def limit_hold(all_facts, signal, now, stages=CLAUDE_STAGES):
    """The pause of `stages` across the queue, or None. Sources: every one of these stages whose
    latest result is LIMIT and, for the Claude stages only, the claude-usage reading. Nothing is
    remembered between calls."""
    reading = signal if set(stages) <= set(CLAUDE_STAGES) else None
    untils = []
    if reading is not None and reading.exhausted:
        until = reading.reset_at or reading.at + LIMIT_WINDOW
        if now < until:
            untils.append((until, "claude-usage: the limit is used up"))
    for facts in all_facts:
        for sha, stage in {(r.sha, r.stage) for r in facts.results if r.stage in stages}:
            history = _history(facts, sha, stage)
            if history[-1].state != State.LIMIT:
                continue
            until = _limit_end(history, reading)
            if until is not None and now < until:
                untils.append((until, "PR #%d %s stopped on the usage limit" % (facts.pr, stage.value)))
    if not untils:
        return None
    until, reason = max(untils)
    return Hold(until, reason)


def limit_holds(all_facts, signal, now):
    """{stage: Hold} of the paused stages. The Claude stages share one pause; any other stage that
    reported LIMIT itself is paused alone."""
    claude = limit_hold(all_facts, signal, now)
    holds = {stage: claude for stage in CLAUDE_STAGES} if claude else {}
    for stage in Stage:
        if stage not in CLAUDE_STAGES:
            hold = limit_hold(all_facts, signal, now, (stage,))
            if hold:
                holds[stage] = hold
    return holds


def _key(facts, stage, action):
    """The idempotency key of a one-time action; START and RETRY count the attempts."""
    if action == Action.RETURN_FOR_FIX:  # one return per SHA, whatever stage failed
        # past MAX_ROUNDS (an owner grant) its own key: a reverted engine, which knows no grants,
        # does not read it as done and escalates that head (review B4 of 863f1ef)
        if form_only(facts):
            return "mg:%d:%s%s" % (facts.pr, facts.sha, FORM_RETURN)
        granted = len(failed_shas(facts)) > MAX_ROUNDS
        return "mg:%d:%s%s" % (facts.pr, facts.sha, GRANTED_RETURN if granted else ":return")
    key = "mg:%d:%s:%s:%s" % (facts.pr, facts.sha, stage.value, action.value.lower())
    if action in (Action.START, Action.RETRY, Action.MERGE):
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
    if action == Action.SYNC:  # HOM-864: one update per head, whichever stage read it
        key = "mg:%d:%s%s" % (facts.pr, facts.sha, SYNC)
        if key not in facts.done and _syncs(facts) < MAX_SYNCS:
            return action, key
        if key + SYNC_CONFLICT in facts.done:
            return Action.WAIT_PUSH, key + SYNC_CONFLICT
        if key in facts.done and key + SYNC_FAILED not in facts.done:
            return Action.WAIT, None
        ask = key + ":escalate"  # never a round key (ROUND_SUFFIXES)
        return (Action.WAIT_OWNER if ask in facts.done else Action.ESCALATE), ask
    key = _key(facts, stage, action)
    # HOM-1188: its own key, so a reverted engine still escalates after its retry; the generic key
    # done means an engine before this already asked
    if status == Status.RUN_LIMIT and key not in facts.done:
        key += RUN_LIMIT_ASK
    if action == Action.RETURN_FOR_FIX:  # HOM-865: any round key of the head counts as done: a
        for suffix in ROUND_SUFFIXES:  # change of the rounds, or a reopen (`:burned`), never returns twice
            done = "mg:%d:%s%s" % (facts.pr, facts.sha, suffix)
            if done in facts.done:
                return AFTER_DONE[action], done
    return (AFTER_DONE[action], key) if key in facts.done else (action, key)


def _syncs(facts):
    """HOM-864: the update-branch calls of this PR (any head), without the conflicted ones: they
    made no new head (HOM-1951)."""
    prefix = "mg:%d:" % facts.pr
    return sum(1 for k in facts.done if k.startswith(prefix) and k.endswith(SYNC)
               and k + SYNC_CONFLICT not in facts.done)


def _flow(facts, holds):
    """The decision; `holds` ({stage: Hold}) keeps back new attempts of the paused stages."""
    intake = intake_of(facts)
    klasa = intake.klasa if intake else None
    rounds = len(failed_shas(facts))
    shown = tuple((s, stage_status(facts, s)) for step in steps(facts) for s in step)

    blocking, passed = gate_outcome(facts)
    override = tuple(g for g, _ in passed)

    def decision(action, stages=(), reason="", **kw):
        return Decision(facts.pr, facts.sha, action, tuple(stages), reason, klasa,
                        rounds=rounds, statuses=shown, override=override, **kw)

    if facts.shared_with and not facts.closed:
        # HOM-865: a commit status belongs to the SHA: while another open PR has the same head,
        # none of them is merged or reported ready (Renovate, a draft, `guard:override` too)
        return decision(Action.HOLD_GATE, (Stage.INTAKE,),
                        "wspólny commit z %s: status należy do commita, zamknij jeden z PR-ów"
                        % ", ".join("#%d" % n for n in facts.shared_with), gates=(SHARED_GATE,))
    if facts.closed:
        return decision(Action.DONE, reason="closed without a merge")
    if blocking:
        return decision(Action.HOLD_GATE, (Stage.INTAKE,), "; ".join(r for _, r in blocking),
                        gates=tuple(g for g, _ in blocking))

    for step in steps(facts):
        asked = [(stage,) + _ask(facts, stage) for stage in step]
        returned = False
        # HOM-1188: the run limit is the PR's: no new run of the other reviewer on this SHA either
        if any(stage_status(facts, s) == Status.RUN_LIMIT for s in step):
            # a companion FAIL is not returned either: a fixed head gets no run past the limit
            returned = any(x[1] in (Action.RETURN_FOR_FIX, Action.WAIT_PUSH) for x in asked)
            asked = [x for x in asked if x[1] not in STARTS + (Action.RETURN_FOR_FIX, Action.WAIT_PUSH)]
        wanted = [a for _, a, _ in asked if a is not None]
        if not wanted:
            continue
        action = min(wanted, key=PRIORITY.index)
        reviewing = step[0] in REVIEWS
        spent, budget = _budget(facts)
        # HOM-865: the merge step too, whatever it asks (MERGE, a WAIT or RETRY of the merge, the
        # owner's merge of class C): reviews can pass on a head without merge-guard starting them
        # (a session, or an older head's FAIL that arrived while they ran)
        # review B5 of bb96e83: every step after intake, so a new head past the budget shows the
        # owner ask at once (also while its CI runs) and no CI-only FAIL of it is left unkept
        if step != (Stage.INTAKE,) and spent >= budget:
            # a FAIL of this head (e.g. CI) still keeps its return key for later heads
            return _exhausted(facts, decision, step, budget, facts.sha in failed_shas(facts))
        if (reviewing or step == (Stage.EVAL,)) and action in STARTS:
            if spent >= budget:
                return _exhausted(facts, decision, [s for s, a, _ in asked if a == action],
                                  budget, False)
            if reviewing and (facts.sha, Stage.EVAL) in facts.running:
                return decision(Action.WAIT, (Stage.EVAL,),
                                "the eval runs: reviews never run next to it")
            if step == (Stage.EVAL,):
                # HOM-1206: a review already on the head (started before the eval came first)
                # goes first: its FAIL is returned, a running one is waited for
                reviews = {s: stage_status(facts, s) for s in review_step(intake, facts)}
                if any(v in (Status.FAILED, Status.RUN_LIMIT, Status.UNKNOWN_AGAIN, Status.BEHIND)
                       for v in reviews.values()):
                    continue
                busy = [s for s, v in reviews.items() if v == Status.RUNNING]
                if busy:
                    return decision(Action.WAIT, busy, "a review runs: the eval never runs next to it")
        # a paused stage makes no new attempt; the other stage of the step goes on
        paused = [s for s, a, _ in asked if a in ATTEMPTS and s in holds]
        if paused:
            asked = [x for x in asked if x[0] not in paused]
            wanted = [a for _, a, _ in asked if a is not None]
            if not wanted:
                hold = min((holds[s] for s in paused), key=lambda h: h.until)
                return decision(Action.HOLD_LIMIT, paused, hold.reason, until=hold.until)
            action = min(wanted, key=PRIORITY.index)
        stages = [s for s, a, _ in asked if a == action]
        keys = tuple(dict.fromkeys(k for _, a, k in asked if a == action and k))
        why = ", ".join("%s=%s" % (s.value, stage_status(facts, s).value) for s in step)
        merged = _history(facts, facts.sha, Stage.MERGE)
        if action in (Action.ESCALATE, Action.WAIT_OWNER) and Stage.MERGE in stages \
                and merged and merged[-1].detail:  # HOM-2125 A3: why automerge did not merge
            why += ": " + merged[-1].detail
        if action in (Action.ESCALATE, Action.WAIT_OWNER) and any(
                stage_status(facts, s) == Status.BEHIND for s in stages):
            why = ("gałąź jest w tyle za main, a jej aktualizacja (update-branch) nie dała nowej "
                   "głowy: kliknij „Update branch” w PR-ze albo wypchnij nową głowę"
                   if "mg:%d:%s%s" % (facts.pr, facts.sha, SYNC) in facts.done else
                   "gałąź znów w tyle za main po %d aktualizacjach (update-branch): main rusza się "
                   "szybciej niż obieg PR-a, zdecyduj o scaleniu albo kliknij „Update branch”"
                   % MAX_SYNCS)
        if any(k.endswith(SYNC_CONFLICT) for k in keys):
            why = ("konflikt z main: update-branch go nie rozwiąże, scal origin/main w gałęzi "
                   "i wypchnij nową głowę")
        if action in (Action.ESCALATE, Action.WAIT_OWNER) and any(
                stage_status(facts, s) == Status.RUN_LIMIT for s in stages):
            why = ("limit recenzji: pr-review odmawia kolejnego przebiegu tego PR-a (kod 5), "
                   "bez powtórki; potrzebna decyzja właściciela")
        # WAIT_PUSH too: once escalated, the head's return key is done (HOM-865), and the same
        # failing head must stay an owner ask on the next tick
        if action in (Action.RETURN_FOR_FIX, Action.WAIT_PUSH):
            # HOM-1203: a fix head past the cap goes back for a fix; the next head needs its own
            if rounds >= budget and not auto_round(facts):  # the head's own FAIL counts here
                return _exhausted(facts, decision, stages, budget, True)
        burns = action == Action.RETURN_FOR_FIX and not form_only(facts)
        # the head's FAIL beside the run limit ask still burns its round (B3), once, whenever the
        # ask came: a head with a round key (returned, burned) has it already
        if returned and not form_only(facts) and action in (Action.ESCALATE, Action.WAIT_OWNER) and not any(
                "mg:%d:%s%s" % (facts.pr, facts.sha, x) in facts.done for x in ROUND_SUFFIXES):
            if rounds >= budget:  # the head's FAIL is the last round: the used-up ask, as above
                return _exhausted(facts, decision, stages, budget, True, keys)
            keys += ("mg:%d:%s%s" % (facts.pr, facts.sha, LIMIT_BURNED),)
            action, burns = Action.ESCALATE, True  # only a reported action marks its keys
        return decision(action, stages, why, keys=keys, burns_round=burns)

    raise AssertionError("an open PR always ends on the merge step")


def _budget(facts):
    """(rounds burned by older heads, the fix-round budget). The one source of every round guard
    (HOM-865): on every step after intake, and with the head's own FAIL (`failed_shas` with the
    head) at a return."""
    return len(failed_shas(facts) - {facts.sha}), budget(facts)


def budget(facts):
    """The fix-round budget of a PR: the base and the owner's extra rounds, never past ROUNDS_CAP;
    past it one more round for a head with a fix commit (HOM-1203)."""
    base = MAX_ROUNDS + min(facts.extra_rounds, MAX_EXTRA)
    if auto_round(facts):
        return max(base, len(failed_shas(facts) - {facts.sha}) + 1)
    return base


def auto_round(facts):
    """HOM-1203 (owner 2026-12-07, read by the coordinator 2026-12-10): with the owner's rounds
    used up (ROUNDS_CAP), a head gets a round when its first-parent chain, back to the newest older
    head that burned a round, holds a commit with one parent that changes the tree. A merge (a
    sync of main, whose commits sit on its second parent) and an empty commit do not count; the
    same SHA gets no second round (one round per SHA); an unread history gives none."""
    if MAX_ROUNDS + min(facts.extra_rounds, MAX_EXTRA) < ROUNDS_CAP:
        return False
    commits = {c[0]: c for c in facts.commits}
    stop, sha, fix = failed_shas(facts) - {facts.sha}, facts.sha, False
    while sha not in stop:
        if sha not in commits or not commits[sha][1]:
            return False  # the merge base or an unread commit: no failed head on the chain
        _, parents, tree = commits.pop(sha)  # popped: a looping history ends
        if len(parents) == 1:
            if parents[0] not in commits:
                return False
            fix = fix or commits[parents[0]][2] != tree
        sha = parents[0]
    return fix


def _exhausted(facts, decision, stages, budget, burns, asked=()):
    key = "mg:%d:rounds:%d" % (facts.pr, budget)
    # HOM-865: a FAIL of the head that used up the budget is not returned, so its `burned` key is
    # written with the escalation: a later head still counts it (failed_shas), and a reverted
    # engine, which knows only return keys, still returns the head. Escalated again while that key
    # is missing, also when the owner ask of this budget is already recorded
    # (review B5 of bb96e83); the executor marks only the keys not done yet.
    keys = (key, "mg:%d:%s%s" % (facts.pr, facts.sha, BURNED)) if burns else (key,)
    keys += tuple(k for k in asked if k not in keys)  # the run limit ask of the same tick
    action = Action.WAIT_OWNER if all(k in facts.done for k in keys) else Action.ESCALATE
    reason = "%d fix rounds used up: no more without the owner" % budget
    if any(stage_status(facts, s) == Status.RUN_LIMIT for s in REVIEWS):
        reason += "; limit recenzji: pr-review odmawia kolejnego przebiegu (kod 5)"
    return decision(action, stages, reason,
                    keys=keys, burns_round=burns and action == Action.ESCALATE, exhausted=True)


def decide(facts: Facts, now: float, signal=None, holds=None) -> Decision:
    """The one next action for the head of a PR. `holds` are the pauses of the whole queue
    (decide_queue); without them the PR's own facts and `signal` are read."""
    if holds is None:
        holds = limit_holds([facts], signal, now)
    return _flow(facts, holds)


def decide_queue(all_facts, now, signal=None):
    """One decision per PR; a LIMIT seen on any PR pauses its stages on all of them."""
    all_facts = list(all_facts)
    holds = limit_holds(all_facts, signal, now)
    return [decide(f, now, signal, holds) for f in all_facts]


__all__ = ["MAX_ROUNDS", "ROUNDS_CAP", "MAX_EXTRA", "budget", "auto_round", "LIMIT_WINDOW", "FREE_RESUMES", "CLAUDE_STAGES", "TRANSITIONS", "Result",
           "after_unknown", "decide", "decide_queue", "entry_gates", "gate_outcome", "failed_shas", "limit_hold", "limit_holds", "review_step", "reviews_of",
           "stage_status", "state_from_exit", "steps", "unknown_streak"]
