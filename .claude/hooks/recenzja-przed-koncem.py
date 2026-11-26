#!/usr/bin/env python3
"""Stop hook (HOM-597): a session does not end while its PR has no review (Cezar or Orca).

PR #612 and #613 (2026-11-24) were opened, went green and their sessions ended without
`scripts/agent/pr-review`. This hook runs when the session's turn ends: if the branch of the
session's cwd has an open PR and no `cezar-pr-review ... sha=<head>` or (HOM-659, Orca)
`orca-pr-review ... sha=<head>` comment exists for the head SHA, it blocks the stop once and tells the session what to run. The PR timer
(`pr-powiadomienia`, HOM-564) stays the safety net for sessions that still end.

Never traps a session:
  - blocks at most once per (session, head SHA), and never when `stop_hook_active` is set;
  - lets the stop through on any error (no network, `gh` failure, timeout, bad input);
  - skips Cezar sessions (`CEZ_*`), `main`, detached HEAD and Renovate branches.
"""
import json
import os
import re
import subprocess
import sys
import time

HOME = os.path.expanduser("~")
GH = os.environ.get("RECENZJA_GH", os.path.join(HOME, ".local/bin/gh"))
STATE_DIR = os.environ.get("RECENZJA_DIR", os.path.join(HOME, ".cache/claude-recenzja-przed-koncem"))
STATE = os.path.join(STATE_DIR, "seen.json")
CEZAR_ENV = ("CEZ_REMOTE", "CEZ_TREE_DIR", "CEZ_BIN")
KEEP = 7 * 86400
MARKER = re.compile(r"<!-- (?:cezar|orca)-pr-review run=\S+ sha=([0-9a-f]{40}) verdict=(\w+) -->")


def run(cmd, cwd=None, timeout=15):
    r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=timeout)
    if r.returncode != 0:
        raise RuntimeError(r.stderr.strip()[:200])
    return r.stdout


def branch_of(cwd):
    b = run(["git", "-C", cwd, "branch", "--show-current"], timeout=5).strip()
    return b or None


def skip_branch(branch):
    return not branch or branch == "main" or branch.startswith("renovate/")


def open_pr(cwd, branch):
    """(number, head SHA) of the open PR for `branch`, or None."""
    out = run([GH, "pr", "list", "--head", branch, "--state", "open", "--json", "number,headRefOid",
               "--limit", "1"], cwd=cwd)
    prs = json.loads(out or "[]")
    if not prs:
        return None
    return prs[0]["number"], prs[0]["headRefOid"]


def reviewed(cwd, number, sha):
    """Verdict of the review comment for `sha`, or None when there is none."""
    out = run([GH, "pr", "view", str(number), "--json", "comments", "--jq", "[.comments[].body]"],
              cwd=cwd)
    for body in json.loads(out or "[]"):
        for m in MARKER.finditer(body or ""):
            if m.group(1) == sha:
                return m.group(2)
    return None


def reason(number, sha):
    return (
        "PR #%d (head %s) has no Cezar review yet (HOM-564, HOM-597). Do not end the session: "
        "1) wait for CI of the head (`gh run list --branch <branch>`; red → fix and push first); "
        "2) run `scripts/agent/pr-review %d --issue-file <Linear issue text>`; "
        "3) on FAIL fix and review again (max 5 runs), on PASS automerge (class A/B) or the owner "
        "merge ask (class C). If the review cannot run (limit 5, Cezar down), record it in Linear "
        "and end; this hook blocks only once per head SHA." % (number, sha[:7], number))


def load_seen(now):
    try:
        with open(STATE) as f:
            seen = json.load(f)
    except (OSError, ValueError):
        seen = {}
    return {k: v for k, v in seen.items() if now - v < KEEP}


def save_seen(seen):
    try:
        os.makedirs(STATE_DIR, exist_ok=True)
        tmp = STATE + ".tmp"
        with open(tmp, "w") as f:
            json.dump(seen, f)
        os.replace(tmp, STATE)
    except OSError:
        pass


def decide(data, now):
    """The hook's JSON output as a dict, or None to let the stop through."""
    if data.get("stop_hook_active") or any(os.environ.get(k) for k in CEZAR_ENV):
        return None
    cwd = data.get("cwd") or os.getcwd()
    branch = branch_of(cwd)
    if skip_branch(branch):
        return None
    pr = open_pr(cwd, branch)
    if not pr:
        return None
    number, sha = pr
    seen = load_seen(now)
    key = "%s:%s" % ((data.get("session_id") or "")[:36], sha)
    if key in seen:
        return None
    if reviewed(cwd, number, sha):
        return None
    seen[key] = now
    save_seen(seen)
    return {"decision": "block", "reason": reason(number, sha)}


def main():
    try:
        data = json.load(sys.stdin)
        out = decide(data, time.time())
    except Exception:  # never trap a session on a hook error
        return 0
    if out:
        print(json.dumps(out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
