"""merge-guard (HOM-811): decide the next step of every open PR and log it.

    python3 -m merge_guard              # loop, one tick per --interval (merge-guard.service)
    python3 -m merge_guard --once       # one tick
Run from the folder of the package (or with it on PYTHONPATH). Each tick also rewrites state.json next to
the log; the read-only panel (python3 -m merge_guard.web) shows both.

Target mode (HOM-855, K7): classes A, B and C are live, every open PR gets the `merge-guard`
status and one checklist comment, merge-guard merges A and B itself (.ai/platform/engine/pr-flow/kod/automerge) and
follows the class B deploy of homelab-renowacja; class C is merged by the owner. The only switch is
the fuse SHADOW_MODE=all, read on every tick from the environment file (MERGE_GUARD_UI_ENV_FILE,
default /etc/default/merge-guard) or the process environment: every class in shadow, nothing
executed or merged, the status and the checklist still reported. The pre-merge eval of a
model-prompt head is read for every PR once its reviews passed.

Environment: SHADOW_MODE (unset or 1 = target mode, all = fuse, 0 = refused),
MERGE_GUARD_LOG (default ~/.local/state/merge-guard/decisions.jsonl), MERGE_GUARD_INTERVAL (s,
default 60, HOM-861), MERGE_GUARD_GH (default: gh on PATH), MERGE_GUARD_ETAP2_DIR (else
ETAP2_DIR, else ~/.local/state/homelab/etap2), MERGE_GUARD_USAGE (default /var/lib/claude-usage/usage.json),
MERGE_GUARD_CHECK_KIND (status = default, a commit status named merge-guard;
checkrun or auto only for a GitHub App token).

The loop ends (exit 0) when its code or class rules change on disk; systemd starts it again.
Exit codes: 0 done, 2 bad usage, SHADOW_MODE=0 or no gh, 3 a read failed (--once only).
"""
import argparse
import glob
import os
import re
import shutil
import subprocess
import sys
import time
from dataclasses import replace

from . import account, engine, executor as executor_mod, github_reporter, shadow, sources, tryb
from .model import CLOSES

MIN_INTERVAL = 30
DEFAULT_INTERVAL = 60  # s (HOM-861); the unit sets MERGE_GUARD_INTERVAL too
REAL = object()  # main(eval_reader=REAL): the eval through ewaluacja_pr (tests pass their own or None)


def is_live(facts, live):
    """A PR of a live class: its intake passed and named a live class."""
    intake = engine.intake_of(facts)
    return bool(live) and intake is not None and intake.klasa in live


def tick(source, effector, now, out=print, interval=None, reporter=None, executor=None,
         live=frozenset(), notes=()):
    """One pass over the open PRs; False when something could not be read.
    `live`: the live classes of this tick (all, or none under the fuse); their PRs go to
    `executor`, which merges the live A/B ones itself (tryb.MERGING). Every PR goes to
    `reporter`. The deploy follow-up of merged PRs runs on every tick, also under the fuse."""
    if executor is None:
        live = frozenset()
    else:
        executor.merges_left = executor_mod.MERGES_PER_TICK  # HOM-1185: one automerge per tick
        try:  # merged PRs are not listed; never stopped by the Claude limit or the fuse
            effector.executed(executor.follow(now))
        except executor_mod.ExecViolation:
            raise
        except Exception as e:  # noqa: BLE001 - the follow-up never stops the decisions
            out("merge-guard: deploy follow-up: %s" % str(e)[:300])
    try:
        prs = source.open_prs()
    except sources.ReadError as e:
        effector.tick([], [(None, str(e)[:300])])
        out("merge-guard: PR list not read")
        return False
    facts, errors, unread = [], [], []
    for pr in prs:
        try:
            facts.append(source.facts(pr, now))
        except sources.ReadOnlyViolation:
            raise
        except Exception as e:  # noqa: BLE001 - no decision for this PR, the others go on
            errors.append((pr.get("number"), str(e)[:300]))
            unread.append(shadow.unread_row(pr.get("number") or 0, pr.get("title"), pr.get("sha"),
                                            str(e)[:300]))
    # HOM-865: the PRs of the list (also those not read this tick) that share a head SHA
    heads = {}
    for pr in prs:
        if pr.get("sha"):
            heads.setdefault(pr["sha"], []).append(pr.get("number"))
    facts = [replace(f, shared_with=tuple(n for n in heads.get(f.sha, ()) if n != f.pr))
             for f in facts]
    live_prs = set()
    meta = {pr.get("number"): pr for pr in prs}
    if live:  # the executor's keys and results join the facts of a live PR
        if not errors:
            executor.forget([pr.get("number") for pr in prs])
        for i, f in enumerate(facts):
            if is_live(f, live):
                live_prs.add(f.pr)
                # HOM-2222: a PR not in the list keeps its form FAIL
                facts[i] = executor.augment(f, (meta[f.pr].get("body") or "") if f.pr in meta else None)
    if executor is not None:  # HOM-865: rounds spent while live keep counting under the fuse
        for i, f in enumerate(facts):
            if f.pr not in live_prs:
                facts[i] = replace(f, done=f.done | executor.round_keys(f.pr))
    signal = source.signal(now)
    decisions = engine.decide_queue(facts, now, signal)
    written = effector.tick(decisions, errors, live_prs)
    done = []
    for f, d in zip(facts, decisions):
        if f.pr in live_prs:
            try:
                done += executor.execute(f, d, meta.get(f.pr))
            except executor_mod.ExecViolation:
                raise
            except Exception as e:  # noqa: BLE001 - one PR's failure never stops the others
                out("merge-guard: executor PR #%d: %s" % (f.pr, str(e)[:300]))
        elif executor is not None:  # HOM-865: under the fuse only the spent round is recorded
            try:
                executor.record_rounds(f, d)  # the decision itself is in the log already
            except Exception as e:  # noqa: BLE001 - never stops the decisions
                out("merge-guard: rounds PR #%d: %s" % (f.pr, str(e)[:300]))
    written += effector.executed(done)
    titles = {pr.get("number"): pr.get("title") for pr in prs}
    rows = [shadow.pr_row(titles.get(f.pr), f, d, f.pr in live_prs) for f, d in zip(facts, decisions)]
    for r in rows:  # HOM-1020: the issue of `Closes HOM-n`, for the rounds line of the owner ask
        m = CLOSES.search((meta.get(r["pr"]) or {}).get("body") or "")
        r["issue"] = m.group(1) if m else None
    effector.snapshot(rows + unread, engine.limit_hold(facts, signal, now), interval,
                      reporting=reporter is not None, live=live, notes=notes)
    # every PR, Renovate too (its real state, HOM-1185): `main` requires the `merge-guard` status
    if reporter is not None:  # a failed write never stops the loop
        sent = reporter.tick(list(zip(facts, decisions, rows)), [pr.get("number") for pr in prs])
        out("merge-guard: report: %d GitHub writes" % sent)
        merged = merge_now(facts, decisions, live_prs, reporter, executor, out)
        written += effector.executed(merged)
        done += merged
    out("merge-guard: tick: %d open PRs (%d live), %d new log lines, %d actions, %d not read"
        % (len(prs), len(live_prs), written, len(done), len(errors)))
    return not errors


def merge_now(facts, decisions, live_prs, reporter, executor, out=print):
    """HOM-861 A2: a MERGE of a class merge-guard merges runs in its own tick, right after the
    reporter wrote `success` on the head (the K5 order kept: the status first). A status that was
    not written leaves the merge to the next tick (WAIT on `scalenie`), as before."""
    done = []
    for f, d in zip(facts, decisions):
        if f.pr not in live_prs or d.action != engine.Action.MERGE or d.klasa not in tryb.MERGING \
                or not reporter.success_written(f.pr, f.sha):
            continue
        try:
            done += executor.merge_now(f, d)
        except executor_mod.ExecViolation:
            raise
        except Exception as e:  # noqa: BLE001 - one PR's failure never stops the others
            out("merge-guard: merge PR #%d: %s" % (f.pr, str(e)[:300]))
    return done


def live_of(env, env_file):
    """The live classes of this tick (tryb: all, or none under the fuse), read again every time.
    The one read of the fuse per tick (HOM-888): the mode and the merging classes follow from it."""
    live, notes = tryb.live_classes(env, env_file)
    return live, tuple(notes)


def merging_of(live):
    """The classes merge-guard merges this tick: A and B while live, none under the fuse."""
    return frozenset(tryb.MERGING) if live else frozenset()


def fingerprint(root=sources.ROOT):
    """What the process loaded once: a change means restart."""
    paths = glob.glob(os.path.join(sources.HERE, "*.py"))
    paths += [os.path.join(root, p) for p in
              (*(".ai/platform/engine/pr-flow/kod/" + n for n in ("pr-etykiety", "automerge", "klasy.json")),
               ".ai/platform/engine/checks/kod/public_text.py", sources.USAGE_PARSER)]
    return tuple(sorted((p, os.path.getmtime(p)) for p in paths if os.path.exists(p)))


def main(argv=None, env=None, run=subprocess.run, sleep=time.sleep, eval_reader=REAL,
         rounds_file=sources.ROUNDS_FILE):
    env = os.environ if env is None else env
    ap = argparse.ArgumentParser(prog="merge_guard", description=__doc__.splitlines()[0])
    ap.add_argument("--once", action="store_true", help="one tick, then exit")
    ap.add_argument("--interval", help="seconds between ticks")
    args = ap.parse_args(argv)
    home = env.get("HOME") or os.path.expanduser("~")
    log = env.get("MERGE_GUARD_LOG") or os.path.join(home, ".local/state/merge-guard/decisions.jsonl")
    try:
        effector = shadow.make_effector(env, log)
        interval = int(args.interval or env.get("MERGE_GUARD_INTERVAL") or DEFAULT_INTERVAL)
        if interval < MIN_INTERVAL:
            raise ValueError("the interval is at least %d s" % MIN_INTERVAL)
    except (NotImplementedError, ValueError) as e:
        print("merge-guard: %s; nothing started" % e, file=sys.stderr)
        return 2
    gh = env.get("MERGE_GUARD_GH") or shutil.which("gh", path=env.get("PATH"))
    if not gh:
        print("merge-guard: no gh (PATH or MERGE_GUARD_GH)", file=sys.stderr)
        return 2
    if eval_reader is REAL:  # ewaluacja_pr is imported on the first read
        from . import _eval
        eval_reader = _eval.stan(gh)
    source = sources.Source(
        sources.GitHub(gh, run=run),
        env.get("MERGE_GUARD_ETAP2_DIR") or env.get("ETAP2_DIR")
        or os.path.join(home, ".local/state/homelab/etap2"),
        env.get("MERGE_GUARD_USAGE") or "/var/lib/claude-usage/usage.json",
        eval_reader=eval_reader,
        rounds_file=rounds_file)  # HOM-865: the fixed path; only tests pass another
    reporter = github_reporter.Reporter(
        github_reporter.Writer(gh, run=run, cwd=sources.ROOT), github_reporter.report_path(log),
        plan=lambda: account.active_plan(env, tryb.env_file_path(env)),
        kind=env.get("MERGE_GUARD_CHECK_KIND") or github_reporter.DEFAULT_KIND)
    checkout = executor_mod.main_ro(sources.ROOT)  # HOM-861 (D4): None outside CT 103's main-ro
    lock = os.path.join(home, ".cache", "ct103-zadanie.lock")  # the lock of ct103-zadanie
    executor = executor_mod.Executor(
        executor_mod.state_path(log), gh=gh, github=sources.GitHub(gh, run=run), notes=reporter,
        advance=(lambda: executor_mod.advance_checkout(checkout, lock)) if checkout else None)
    env_file = tryb.env_file_path(env)
    print("merge-guard: reports the check and the checklist comment of every PR; log %s" % log,
          flush=True)
    loaded, shown = fingerprint(), None
    while True:
        live, notes = live_of(env, env_file)  # the one read of the fuse this tick
        if (live, notes) != shown:
            shown = (live, notes)
            print("merge-guard: %s; %s; scala: %s%s" % (
                tryb.ACTIVE if live else tryb.SHADOW, tryb.describe(live),
                ", ".join(sorted(merging_of(live))) or "nic", "".join("; " + n for n in notes)),
                flush=True)
        ok = tick(source, effector, time.time(), interval=interval, reporter=reporter,
                  executor=executor, live=live, notes=notes)
        sys.stdout.flush()
        if args.once:
            return 0 if ok else 3
        sleep(interval)
        if fingerprint() != loaded:
            print("merge-guard: code or class rules changed; restarting", flush=True)
            return 0


if __name__ == "__main__":
    sys.dont_write_bytecode = True
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        sys.exit(0)
