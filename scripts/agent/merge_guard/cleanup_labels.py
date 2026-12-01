#!/usr/bin/env python3
"""One-time removal of the dead GitHub labels `obszar:*` (HOM-816), run by the owner.

    python3 scripts/agent/merge_guard/cleanup_labels.py             # --dry-run (default): list only
    python3 scripts/agent/merge_guard/cleanup_labels.py --apply     # delete them

It is not part of the dispatcher: nothing in merge-guard imports it, and it is the only file here
that writes to GitHub. Deleting a label takes it off every issue and PR and cannot be undone;
scripts/agent/pr-etykiety no longer sets the group, so a second run finds nothing. Linear labels
(the group „Obszar”) are in use and are not touched.

Env: MERGE_GUARD_GH (default ~/.local/bin/gh when it exists, else gh on PATH).
Exit codes: 0 done, 1 a label is still there after --apply, 2 bad usage or no gh, 3 the label list
was not read.
"""
import argparse
import json
import os
import shutil
import subprocess
import sys
import urllib.parse

PREFIX = "obszar:"
ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.realpath(__file__)), "..", "..", ".."))
LABELS = "repos/{owner}/{repo}/labels"  # gh fills the repo in from the checkout (cwd=ROOT)


class GhError(Exception):
    pass


def find_gh(env):
    own = os.path.join(env.get("HOME") or os.path.expanduser("~"), ".local", "bin", "gh")
    return (env.get("MERGE_GUARD_GH") or (own if os.path.exists(own) else None)
            or shutil.which("gh", path=env.get("PATH")))


def call(gh, run, args):
    try:
        r = run([gh, "api", *args], cwd=ROOT, capture_output=True, text=True, encoding="utf-8",
                timeout=60)
    except (OSError, subprocess.SubprocessError) as e:
        raise GhError(str(e)[:300])
    if r.returncode:
        raise GhError("exit %d %s" % (r.returncode, r.stderr.strip()[-300:]))
    return r.stdout


def dead_labels(gh, run):
    """The names of all `obszar:*` labels of the repo, sorted."""
    out = call(gh, run, ["--method", "GET", "--paginate", LABELS + "?per_page=100",
                         "--jq", ".[] | .name | @json"])
    try:
        names = [json.loads(line) for line in out.split("\n") if line.strip()]
    except ValueError as e:
        raise GhError("unreadable label list: %s" % e)
    return sorted(n for n in names if isinstance(n, str) and n.startswith(PREFIX))


def delete(gh, run, name):
    """True: deleted. False: it was already gone (404). Else GhError."""
    try:
        call(gh, run, ["--method", "DELETE", LABELS + "/" + urllib.parse.quote(name, safe="")])
    except GhError as e:
        if "HTTP 404" in str(e):
            return False
        raise
    return True


def main(argv=None, env=None, run=subprocess.run, out=print):
    env = os.environ if env is None else env
    ap = argparse.ArgumentParser(prog="cleanup_labels", description=__doc__.splitlines()[0],
                                 allow_abbrev=False)  # --apply has to be typed in full
    mode = ap.add_mutually_exclusive_group()
    mode.add_argument("--dry-run", action="store_true", help="list only (default)")
    mode.add_argument("--apply", action="store_true", help="delete the labels")
    try:
        args = ap.parse_args(argv)
    except SystemExit as e:
        return e.code
    gh = find_gh(env)
    if not gh:
        out("cleanup_labels: no gh (PATH or MERGE_GUARD_GH)")
        return 2
    try:
        found = dead_labels(gh, run)
    except GhError as e:
        out("cleanup_labels: label list not read: %s" % e)
        return 3
    for name in found:
        out("found %s" % name)
    if not args.apply:
        out("cleanup_labels: dry-run: found %d %s* labels, deleted 0. Run with --apply to delete."
            % (len(found), PREFIX))
        return 0
    deleted, gone, errors = 0, 0, 0
    for name in found:
        try:
            if delete(gh, run, name):
                deleted += 1
                out("deleted %s" % name)
            else:
                gone += 1
                out("already gone %s" % name)
        except GhError as e:
            errors += 1
            out("NOT deleted %s: %s" % (name, e))
    try:
        left = dead_labels(gh, run)  # a 404 can also mean "no permission": read the result back
    except GhError as e:
        out("cleanup_labels: deleted %d, but the result was not read back: %s" % (deleted, e))
        return 3
    out("cleanup_labels: found %d, deleted %d, already gone %d, failed %d, still there %d"
        % (len(found), deleted, gone, errors, len(left)))
    return 1 if left else 0


if __name__ == "__main__":
    sys.dont_write_bytecode = True
    sys.exit(main())
