"""merge-guard (HOM-811): decide the next step of every open PR and log it.

    python3 -m merge_guard              # loop, one tick per --interval (merge-guard.service)
    python3 -m merge_guard --once       # one tick
Run from scripts/agent (or with it on PYTHONPATH). Each tick also rewrites state.json next to
the log; the read-only panel (python3 -m merge_guard.web) shows both.

Environment: SHADOW_MODE (unset or anything but 0 = shadow; 0 = refused, there is no write mode),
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

from . import account, engine, github_reporter, shadow, sources

MIN_INTERVAL = 30


def tick(source, effector, now, out=print, interval=None, reporter=None):
    """One pass over the open PRs; False when something could not be read."""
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
    signal = source.signal(now)
    decisions = engine.decide_queue(facts, now, signal)
    written = effector.tick(decisions, errors)
    titles = {pr.get("number"): pr.get("title") for pr in prs}
    rows = [shadow.pr_row(titles.get(f.pr), f, d) for f, d in zip(facts, decisions)]
    effector.snapshot(rows + unread, engine.limit_hold(facts, signal, now), interval,
                      reporting=reporter is not None)
    if reporter is not None:  # K2: the one external write, a failed one never stops the loop
        sent = reporter.tick(list(zip(facts, decisions, rows)), [pr.get("number") for pr in prs])
        out("merge-guard: report: %d GitHub writes" % sent)
    out("merge-guard: tick: %d open PRs, %d new log lines, %d not read"
        % (len(prs), written, len(errors)))
    return not errors


def fingerprint(root=sources.ROOT):
    """What the process loaded once: a change means restart."""
    paths = glob.glob(os.path.join(sources.HERE, "*.py"))
    paths += [os.path.join(root, p) for p in
              (sources.CLASS_RULES, "scripts/agent/automerge", "scripts/agent/klasy.json",
               sources.USAGE_PARSER)]
    return tuple(sorted((p, os.path.getmtime(p)) for p in paths if os.path.exists(p)))


def main(argv=None, env=None, run=subprocess.run, sleep=time.sleep):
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
    source = sources.Source(
        sources.GitHub(gh, run=run),
        env.get("MERGE_GUARD_ETAP2_DIR") or env.get("ETAP2_DIR")
        or os.path.join(home, ".local/state/homelab/etap2"),
        env.get("MERGE_GUARD_USAGE") or "/var/lib/claude-usage/usage.json")
    reporter = None
    if github_reporter.enabled(env):
        reporter = github_reporter.Reporter(
            github_reporter.Writer(gh, run=run, cwd=sources.ROOT), github_reporter.report_path(log),
            plan=lambda: account.active_plan(env, env.get("MERGE_GUARD_UI_ENV_FILE") or account.ENV_FILE),
            kind=env.get("MERGE_GUARD_CHECK_KIND") or github_reporter.DEFAULT_KIND)
    print("merge-guard: shadow mode; %s; log %s" % (
        "reports the check and the checklist comment to GitHub" if reporter else "read only", log),
        flush=True)
    loaded = fingerprint()
    while True:
        ok = tick(source, effector, time.time(), interval=interval, reporter=reporter)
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
