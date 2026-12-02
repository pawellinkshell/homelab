"""merge-guard (HOM-811): decide the next step of every open PR and log it.

    python3 -m merge_guard              # loop, one tick per --interval (merge-guard.service)
    python3 -m merge_guard --once       # one tick
Run from scripts/agent (or with it on PYTHONPATH). Each tick also rewrites state.json next to
the log; the read-only panel (python3 -m merge_guard.web) shows both.

Live classes (K3 HOM-819, K4 HOM-821): MERGE_GUARD_LIVE_CLASSES (any of A, B, C), read on every
tick from the environment file (MERGE_GUARD_UI_ENV_FILE, default /etc/default/merge-guard), else the
process environment; SHADOW_MODE=all is the fuse (every class in shadow). A live PR is carried out
by executor.py and always reported (check + checklist), also when MERGE_GUARD_GITHUB_REPORT is 0;
so is the `success` check of a Renovate PR while any class is live (K6, HOM-832).
The pre-merge eval of a model-prompt head is read for every PR once its reviews passed (K4).
K5 (HOM-824): MERGE_GUARD_AUTOMERGE=1 in the same file makes merge-guard merge the live classes A
and B itself (scripts/agent/automerge) and follow the class B deploy of homelab-renowacja; 0 or
missing gives the merge back to automerge (sessions). Class C is never merged here.

Environment: SHADOW_MODE (unset or 1 = shadow outside the live classes, all = fuse, 0 = refused),
MERGE_GUARD_LOG (default ~/.local/state/merge-guard/decisions.jsonl), MERGE_GUARD_INTERVAL (s,
default 300), MERGE_GUARD_GH (default: gh on PATH), MERGE_GUARD_ETAP2_DIR (else ETAP2_DIR, else
~/.local/state/homelab/etap2), MERGE_GUARD_USAGE (default /var/lib/claude-usage/usage.json),
MERGE_GUARD_GITHUB_REPORT (K2: 1 = write the check `merge-guard` and one checklist comment per PR to
GitHub, default 0), MERGE_GUARD_CHECK_KIND (status = default, a commit status named merge-guard;
checkrun or auto only for a GitHub App token).

The loop ends (exit 0) when its code or class rules change on disk; systemd starts it again.
Exit codes: 0 done, 2 bad usage, SHADOW_MODE=0 or no gh, 3 a read failed (--once only).
"""
import argparse
import glob
import os
import shutil
import subprocess
import sys
import time

from . import account, engine, executor as executor_mod, github_reporter, shadow, sources, tryb

MIN_INTERVAL = 30
REAL = object()  # main(eval_reader=REAL): the eval through ewaluacja_pr (tests pass their own or None)


def is_live(facts, live):
    """A PR of a live class: its intake passed and named a live class."""
    intake = engine.intake_of(facts)
    return bool(live) and intake is not None and intake.klasa in live and not facts.renovate


def tick(source, effector, now, out=print, interval=None, reporter=None, executor=None,
         live=frozenset(), notes=(), report_all=True, merging=frozenset()):
    """One pass over the open PRs; False when something could not be read.
    `live`: the live classes of this tick (K3); their PRs go to `executor` and to `reporter`
    (report_all=False: only those). `merging` (K5, HOM-824): the live classes A/B merge-guard
    merges itself; the deploy follow-up of merged PRs runs on every tick whatever the switches."""
    if executor is None:
        live = merging = frozenset()
    else:
        merging = frozenset(merging) & live & {"A", "B"}
        executor.merging = merging
        try:  # K5: merged PRs are not listed; never stopped by the Claude limit or the switch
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
    live_prs = set()
    if live:  # K3: the executor's keys and results join the facts of a live PR
        if not errors:
            executor.forget([pr.get("number") for pr in prs])
        for i, f in enumerate(facts):
            if is_live(f, live):
                live_prs.add(f.pr)
                facts[i] = executor.augment(f)
    signal = source.signal(now)
    decisions = engine.decide_queue(facts, now, signal)
    written = effector.tick(decisions, errors, live_prs)
    meta = {pr.get("number"): pr for pr in prs}
    done = []
    for f, d in zip(facts, decisions):
        if f.pr in live_prs:
            try:
                done += executor.execute(f, d, meta.get(f.pr))
            except executor_mod.ExecViolation:
                raise
            except Exception as e:  # noqa: BLE001 - one PR's failure never stops the others
                out("merge-guard: executor PR #%d: %s" % (f.pr, str(e)[:300]))
    written += effector.executed(done)
    titles = {pr.get("number"): pr.get("title") for pr in prs}
    rows = [shadow.pr_row(titles.get(f.pr), f, d, f.pr in live_prs) for f, d in zip(facts, decisions)]
    for row in rows:
        row["k5"] = row["mode"] == "LIVE" and row.get("klasa") in merging
    effector.snapshot(rows + unread, engine.limit_hold(facts, signal, now), interval,
                      reporting=reporter is not None and (report_all or bool(live)),
                      live=live, notes=notes, merging=merging)
    # K6 (HOM-832): while any class is live, Renovate PRs get their `success` too, so a required
    # `merge-guard` check never blocks them (they are never live themselves)
    shown = live_prs | ({f.pr for f in facts if f.renovate} if live else set())
    if reporter is not None and (report_all or shown):  # K2: a failed write never stops the loop
        items = [x for x in zip(facts, decisions, rows) if report_all or x[0].pr in shown]
        sent = reporter.tick(items, [pr.get("number") for pr in prs])
        out("merge-guard: report: %d GitHub writes" % sent)
    out("merge-guard: tick: %d open PRs (%d live), %d new log lines, %d actions, %d not read"
        % (len(prs), len(live_prs), written, len(done), len(errors)))
    return not errors


def live_of(env, env_file):
    """The live classes of this tick (tryb), read again every time: no restart to switch."""
    live, notes = tryb.live_classes(env, env_file)
    return live, tuple(notes)


def fingerprint(root=sources.ROOT):
    """What the process loaded once: a change means restart."""
    paths = glob.glob(os.path.join(sources.HERE, "*.py"))
    paths += [os.path.join(root, p) for p in
              (sources.CLASS_RULES, "scripts/agent/automerge", "scripts/agent/klasy.json",
               sources.USAGE_PARSER)]
    return tuple(sorted((p, os.path.getmtime(p)) for p in paths if os.path.exists(p)))


def main(argv=None, env=None, run=subprocess.run, sleep=time.sleep, eval_reader=REAL):
    env = os.environ if env is None else env
    ap = argparse.ArgumentParser(prog="merge_guard", description=__doc__.splitlines()[0])
    ap.add_argument("--once", action="store_true", help="one tick, then exit")
    ap.add_argument("--interval", help="seconds between ticks")
    args = ap.parse_args(argv)
    home = env.get("HOME") or os.path.expanduser("~")
    log = env.get("MERGE_GUARD_LOG") or os.path.join(home, ".local/state/merge-guard/decisions.jsonl")
    try:
        effector = shadow.make_effector(env, log)
        interval = int(args.interval or env.get("MERGE_GUARD_INTERVAL") or 300)
        if interval < MIN_INTERVAL:
            raise ValueError("the interval is at least %d s" % MIN_INTERVAL)
    except (NotImplementedError, ValueError) as e:
        print("merge-guard: %s; nothing started" % e, file=sys.stderr)
        return 2
    gh = env.get("MERGE_GUARD_GH") or shutil.which("gh", path=env.get("PATH"))
    if not gh:
        print("merge-guard: no gh (PATH or MERGE_GUARD_GH)", file=sys.stderr)
        return 2
    if eval_reader is REAL:  # K4: ewaluacja_pr is imported on the first read
        from . import _eval
        eval_reader = _eval.stan(gh)
    source = sources.Source(
        sources.GitHub(gh, run=run),
        env.get("MERGE_GUARD_ETAP2_DIR") or env.get("ETAP2_DIR")
        or os.path.join(home, ".local/state/homelab/etap2"),
        env.get("MERGE_GUARD_USAGE") or "/var/lib/claude-usage/usage.json",
        eval_reader=eval_reader)
    report_all = github_reporter.enabled(env)
    # built always: a live PR is reported also when the K2 report of every PR is off
    reporter = github_reporter.Reporter(
        github_reporter.Writer(gh, run=run, cwd=sources.ROOT), github_reporter.report_path(log),
        plan=lambda: account.active_plan(env, tryb.env_file_path(env)),
        kind=env.get("MERGE_GUARD_CHECK_KIND") or github_reporter.DEFAULT_KIND)
    executor = executor_mod.Executor(executor_mod.state_path(log), gh=gh,
                                     github=sources.GitHub(gh, run=run), notes=reporter)
    env_file = tryb.env_file_path(env)
    print("merge-guard: %s; log %s" % (
        "reports the check and the checklist comment of every PR to GitHub" if report_all
        else "reports only the PRs of live classes", log), flush=True)
    loaded, shown = fingerprint(), None
    while True:
        live, notes = live_of(env, env_file)
        merging = tryb.merging_classes(env, env_file)  # K5, read on every tick
        if (live, notes, merging) != shown:
            shown = (live, notes, merging)
            print("merge-guard: %s; automerge K5: %s%s" % (
                tryb.describe(live), ", ".join(sorted(merging & live)) or "wyłączony",
                "".join("; " + n for n in notes)), flush=True)
        ok = tick(source, effector, time.time(), interval=interval, reporter=reporter,
                  executor=executor, live=live, notes=notes, report_all=report_all,
                  merging=merging)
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
