#!/usr/bin/env python3
"""PR watch (HOM-197): after any merge to main, sessions check whether their PR still merges.

Hook mode (PostToolUse and UserPromptSubmit, JSON on stdin; never blocks, no network):
  1. records a heartbeat: this session works on branch B (from the hook's `cwd`);
  2. at most every SCAN_EVERY seconds starts `pr-watch.py scan` detached;
  3. if the session's branch has an open PR and the scan saw a new merge to main (or the PR's
     state changed since this session was last told), adds one note to the session context:
     what was merged, and whether the PR is still clean or now conflicts (with what to do).

Scan mode (`pr-watch.py scan`, background, file lock): reads origin/main; when it moved, a PR
was merged (seq += 1) and the checkout that has main checked out (whichever worktree the scan runs
from) is fast-forwarded when it is clean (merged hooks and cards reach new sessions). Lists open PRs
with their `mergeable` state (GitHub computes it lazily, so UNKNOWN is polled again on the next
scan). A CONFLICTING PR whose branch has no session
heartbeat in the last LIVE_MIN minutes is handed off (`scripts/agent/handoff --model sonnet`)
once per state of main; a refused handoff is retried after RETRY_MIN. Renovate PRs are skipped.

Review on the CI-green event (HOM-604): after a Bash `git push`, `gh pr create` or `gh pr ready`
on a branch other than main, the hook starts `pr-powiadomienia po-ci <branch>` detached; it waits
for the CI of the pushed head and starts the Cezar review the moment it is green.

Red CI (HOM-397): `pr-powiadomienia` writes CI_NOTES {branch: {pr, sha, run, log}} for a red PR
whose branch has a live session; the hook adds that note (trimmed failed log) once per head SHA.
"""
try:
    import fcntl
except ImportError:  # HOM-672: Windows laptop; scans, handoffs and pr-powiadomienia are Linux-host work
    fcntl = None
import json
import os
import re
import subprocess
import sys
import time

HOME = os.path.expanduser("~")
STATE_DIR = os.environ.get("PR_WATCH_DIR", os.path.join(HOME, ".cache/claude-pr-watch"))
STATE = os.path.join(STATE_DIR, "state.json")
CI_NOTES = os.path.join(STATE_DIR, "ci-notes.json")
REPO = os.environ.get("PR_WATCH_REPO") or os.path.abspath(
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "../.."))
GH = os.environ.get("PR_WATCH_GH", os.path.join(HOME, ".local/bin/gh"))
HANDOFF = os.environ.get("PR_WATCH_HANDOFF", os.path.join(REPO, "scripts/agent/handoff"))
CEZAR_ENV = ("CEZ_REMOTE", "CEZ_TREE_DIR", "CEZ_BIN")

PR_POW = os.environ.get("PR_WATCH_PR_POW", "/usr/local/bin/pr-powiadomienia")
PUSH_CMD = re.compile(r"\bgit\b[^;&|\n]*\bpush\b|\bgh\s+pr\s+(create|ready)\b|\bpr-utworz\b(?![^;&|\n]*--dry-run)")
PUSH_REF = re.compile(r"\bpush\s+(?:-\S+\s+)*[\w.-]+\s+(?:\S*:)?(?:refs/heads/)?([\w./-]+)")
SCAN_EVERY = 90      # s between scans (any session may start one)
FULL_EVERY = 600     # s: list PRs at least this often even when main did not move
LIVE_MIN = 30        # a heartbeat younger than this means a session watches the branch
RETRY_MIN = 15       # minutes before a refused handoff is tried again
HB_KEEP = 7 * 86400  # s of heartbeats/seen marks kept
SKIP_AUTHORS = ("app/renovate", "renovate[bot]", "renovate")


def read_json(path, default):
    try:
        with open(path) as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def write_json(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = "%s.%d.tmp" % (path, os.getpid())
    with open(tmp, "w") as f:
        json.dump(data, f)
    os.replace(tmp, path)


def run(cmd, cwd=None, timeout=30):
    return subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=timeout)


# --- Notes for a session (pure) ---

def note_for(pr, last_merge):
    """The context note for a session whose branch has PR `pr`; None while GitHub has no answer."""
    merged = ("PR %s was merged into main" % last_merge) if last_merge else "main moved"
    n = pr["number"]
    if pr["mergeable"] == "CONFLICTING":
        return ("PR watch (HOM-197): %s. Your PR #%d now CONFLICTS with main. Resolve it now (owner "
                "rule): `git fetch origin && git merge origin/main` in this worktree, keep both "
                "sides, `python3 scripts/checks/run_checks.py --all`, push, wait for CI, add a short "
                "Linear note. A merge-only fix needs no new pr-review run." % (merged, n))
    if pr["mergeable"] == "MERGEABLE":
        return "PR watch (HOM-197): %s. Your PR #%d still merges cleanly; nothing to do." % (merged, n)
    return None


def pending_note(state, seen, branch):
    """(note, mark) for this session's branch. The caller stores `mark` when it is not None.

    Told once per merge (seq) while the state is known; within one seq only a new CONFLICTING
    state is told. A session's first look is silent unless the PR conflicts."""
    pr = (state.get("prs") or {}).get(branch)
    if not pr or pr["mergeable"] not in ("MERGEABLE", "CONFLICTING"):
        return None, None  # no PR, or GitHub has no answer yet: look again later
    seq = state.get("seq", 0)
    mark = "%s:%s:%s" % (seq, pr["number"], pr["mergeable"])
    last = seen.get(branch)
    if last == mark:
        return None, None
    conflict = pr["mergeable"] == "CONFLICTING"
    new_merge = last is not None and not last.startswith("%s:%s:" % (seq, pr["number"]))
    if conflict or new_merge:
        return note_for(pr, state.get("last_merge")), mark
    return None, mark


def ci_note(notes, seen, branch):
    """(note, mark) for red CI on this branch's PR (HOM-397), once per head SHA."""
    n = (notes or {}).get(branch)
    if not n or not n.get("sha") or seen.get(branch + "#ci") == n["sha"]:
        return None, None
    return ("PR watch (HOM-397): CI is red on your PR #%s (head %s, run %s). Fix it now in this "
            "worktree: find the cause, fix, `python3 scripts/checks/run_checks.py --all`, push, wait "
            "for CI (`gh run list --branch %s`). Failed log (trimmed):\n```\n%s\n```"
            % (n.get("pr"), n["sha"][:7], n.get("run"), branch, n.get("log") or "(no log)")), n["sha"]


# --- Hook ---

def branch_of(cwd):
    try:
        r = run(["git", "-C", cwd, "branch", "--show-current"], timeout=5)
        return r.stdout.strip() or None
    except (OSError, subprocess.TimeoutExpired):
        return None


def maybe_start_scan(now):
    marker = os.path.join(STATE_DIR, "scan-started")
    try:
        if now - os.path.getmtime(marker) < SCAN_EVERY:
            return
    except OSError:
        pass
    os.makedirs(STATE_DIR, exist_ok=True)
    with open(marker, "w"):
        pass
    subprocess.Popen([sys.executable, os.path.abspath(__file__), "scan"], stdin=subprocess.DEVNULL,
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)


def maybe_start_po_ci(data, branch):
    """HOM-604: a push to a PR branch → wait for its CI and review on green. True when started."""
    cmd = (data.get("tool_input") or {}).get("command") or ""
    if data.get("tool_name") != "Bash" or not PUSH_CMD.search(cmd):
        return False
    m = PUSH_REF.search(cmd)  # `git push -u origin X` names the branch even from another cwd
    if m and m.group(1) != "HEAD":
        branch = m.group(1)
    if not branch or branch == "main":
        return False
    if not os.path.exists(PR_POW):
        return False
    subprocess.Popen([sys.executable, PR_POW, "po-ci", branch], stdin=subprocess.DEVNULL,
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    return True


def hook(data, now):
    sid = data.get("session_id") or "x"
    branch = branch_of(data.get("cwd") or os.getcwd())
    try:
        maybe_start_po_ci(data, branch)
    except OSError:
        pass
    if branch and branch != "main":
        hb_path = os.path.join(STATE_DIR, "heartbeats.json")
        hb = read_json(hb_path, {})
        if now - hb.get(branch, {}).get("ts", 0) > 60:  # one write a minute is enough
            hb[branch] = {"ts": now, "session": sid[:8]}
            write_json(hb_path, {b: v for b, v in hb.items() if now - v.get("ts", 0) < HB_KEEP})
    if os.environ.get("PR_WATCH_NO_SCAN") != "1":
        maybe_start_scan(now)
    if not branch:
        return None
    seen_path = os.path.join(STATE_DIR, "seen", sid + ".json")
    seen = read_json(seen_path, {})
    if branch == "main":
        return behind_note(read_json(STATE, {}), seen, seen_path, data)
    note, mark = pending_note(read_json(STATE, {}), seen, branch)
    if mark:
        seen[branch] = mark
    cnote, cmark = ci_note(read_json(CI_NOTES, {}), seen, branch)
    if cmark:
        seen[branch + "#ci"] = cmark
    if mark or cmark:
        write_json(seen_path, seen)
    note = "\n\n".join(x for x in (note, cnote) if x)
    if not note:
        return None
    event = data.get("hook_event_name") or "PostToolUse"
    return {"hookSpecificOutput": {"hookEventName": event, "additionalContext": note}}


BEHIND = ("dirty", "not fast-forward", "fetch failed", "error")


def behind_note(state, seen, seen_path, data):
    """HOM-720: the scan could not bring the main checkout up to date; say so once per main."""
    if state.get("synced") not in BEHIND or seen.get("main#behind") == state.get("main"):
        return None
    seen["main#behind"] = state.get("main")
    write_json(seen_path, seen)
    note = ("Checkout %s on main is behind origin/main (sync: %s), so its scripts, hooks and rules are "
            "old. If `git status` shows changes you did not make, the main ref was moved without its "
            "files: report it in HOM-720, do not commit them."
            % (main_checkout() or REPO, state["synced"]))
    event = data.get("hook_event_name") or "PostToolUse"
    return {"hookSpecificOutput": {"hookEventName": event, "additionalContext": note}}


# --- Scan ---

def gh_json(args):
    r = run([GH] + args, cwd=REPO)
    if r.returncode:
        raise RuntimeError(r.stderr.strip()[:200])
    return json.loads(r.stdout or "null")


def scan(now):
    os.makedirs(STATE_DIR, exist_ok=True)
    lock = open(os.path.join(STATE_DIR, "scan.lock"), "w")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        return 0  # another scan is running
    state = read_json(STATE, {})
    r = run(["git", "ls-remote", "origin", "refs/heads/main"], cwd=REPO)
    main = (r.stdout.split() or [None])[0]
    if not main:
        return 1
    moved = state.get("main") not in (None, main)
    unknown = any(p.get("mergeable") == "UNKNOWN" for p in (state.get("prs") or {}).values())
    if not (moved or unknown or state.get("main") is None or now - state.get("listed", 0) >= FULL_EVERY):
        if orphans(state, read_json(os.path.join(STATE_DIR, "heartbeats.json"), {}), now):
            handoff_orphans(state, now)  # retry a refused handoff without waiting for main
            write_json(STATE, state)
        return 0
    if moved:
        state["seq"] = state.get("seq", 0) + 1
        state["synced"] = sync_checkout()
        try:
            last = gh_json(["pr", "list", "--state", "merged", "--limit", "1", "--json", "number,title"])
            state["last_merge"] = "#%d (%s)" % (last[0]["number"], last[0]["title"][:80]) if last else None
        except (RuntimeError, ValueError, KeyError, IndexError):
            state["last_merge"] = None
    prs = gh_json(["pr", "list", "--state", "open", "--limit", "50", "--json",
                   "number,title,headRefName,mergeable,author"])
    state["prs"] = {p["headRefName"]: {"number": p["number"], "title": p["title"][:100],
                                       "mergeable": p.get("mergeable") or "UNKNOWN",
                                       "author": (p.get("author") or {}).get("login", "")}
                    for p in prs}
    state.update(main=main, listed=now)
    handoff_orphans(state, now)
    write_json(STATE, state)
    log({"ts": int(now), "main": main[:7], "seq": state.get("seq", 0), "moved": moved,
         "conflicting": [p["number"] for p in state["prs"].values() if p["mergeable"] == "CONFLICTING"]})
    return 0


def main_checkout():
    """The worktree of this repository that has `main` checked out, or None."""
    path = None
    for line in run(["git", "worktree", "list", "--porcelain"], cwd=REPO).stdout.splitlines():
        if line.startswith("worktree "):
            path = line[len("worktree "):]
        elif line == "branch refs/heads/main":
            return path
    return None


def sync_checkout():
    """Fast-forward the checkout that sits clean on main, so merged hooks, settings and OKF cards
    reach sessions started there. The scan usually runs from another worktree (handoff sessions
    start in `main-ro`, HOM-647). Never touches a dirty tree, except one that only looks dirty
    because the `main` ref moved without its files (HOM-720)."""
    try:
        path = main_checkout()
        if not path:
            return "not on main"
        repaired = False
        if run(["git", "status", "--porcelain", "--untracked-files=no"], cwd=path).stdout.strip():
            if not repair_moved_ref(path):
                return "dirty"
            repaired = True
        if run(["git", "fetch", "-q", "origin", "main"], cwd=path, timeout=60).returncode:
            return "fetch failed"
        r = run(["git", "merge", "-q", "--ff-only", "origin/main"], cwd=path)
        if r.returncode:
            return "not fast-forward"
        return "repaired" if repaired else "ok"
    except (OSError, subprocess.TimeoutExpired):
        return "error"


def repair_moved_ref(path):
    """HOM-720: `git update-ref refs/heads/main X` from a worktree moves the branch checked out here
    and leaves the index and files at an older main. When the files equal the index and the index
    equals the tree of an earlier `main` from its reflog, nothing local is at stake: a two-tree
    read-tree from that commit to HEAD updates the files, as the owner did by hand on 28.11."""
    if run(["git", "diff", "--quiet"], cwd=path).returncode:
        return False  # unstaged edits: a person may be working here
    tree = run(["git", "write-tree"], cwd=path).stdout.strip()
    log = run(["git", "log", "-g", "-n", "200", "--format=%H %T", "refs/heads/main", "--"], cwd=path)
    old = next((c for c, t in (l.split() for l in log.stdout.splitlines() if " " in l) if t == tree), None)
    if not tree or not old:
        return False
    return run(["git", "read-tree", "-m", "-u", old, "HEAD"], cwd=path).returncode == 0


def orphans(state, heartbeats, now):
    """CONFLICTING PRs with no live session on their branch, not handed off for this main yet."""
    out = []
    tried = state.get("handoffs") or {}
    for branch, p in (state.get("prs") or {}).items():
        if p["mergeable"] != "CONFLICTING" or p["author"] in SKIP_AUTHORS:
            continue
        if now - heartbeats.get(branch, {}).get("ts", 0) < LIVE_MIN * 60:
            continue  # its session gets the note from the hook
        t = tried.get(str(p["number"])) or {}
        if t.get("main") == state["main"] and (t.get("ok") or now - t.get("ts", 0) < RETRY_MIN * 60):
            continue
        out.append((branch, p))
    return out


def handoff_orphans(state, now):
    heartbeats = read_json(os.path.join(STATE_DIR, "heartbeats.json"), {})
    tried = state.setdefault("handoffs", {})
    for branch, p in orphans(state, heartbeats, now):
        m = re.search(r"HOM-\d+", p["title"])
        if not m:
            continue
        prompt = ("Resolve the merge conflict in PR #%d (branch %s, %s): work in its worktree under "
                  ".claude/worktrees/ (or add one for the branch), `git merge origin/main`, keep both "
                  "sides, run `python3 scripts/checks/run_checks.py --all`, push, wait for CI green, "
                  "add a short Linear note. No new pr-review for a merge-only fix. Nothing else; then "
                  "stop." % (p["number"], branch, m.group(0)))
        try:
            r = run([HANDOFF, "--model", "sonnet", "--issue", m.group(0), "--domain", "conflict", prompt], cwd=REPO, timeout=120)
            ok = r.returncode == 0
        except (OSError, subprocess.TimeoutExpired):
            ok = False
        tried[str(p["number"])] = {"main": state["main"], "ts": now, "ok": ok}


def log(entry):
    path = os.path.join(HOME, ".local/state/claude-pr-watch/log.jsonl")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "a") as f:
        f.write(json.dumps(entry) + "\n")


def main(argv):
    now = time.time()
    if fcntl is None or any(os.environ.get(k) for k in CEZAR_ENV):
        return 0
    if argv[1:2] == ["scan"]:
        try:
            return scan(now)
        except Exception:  # noqa: BLE001 — a background scan has nobody to report to
            return 1
    try:
        out = hook(json.load(sys.stdin), now)
    except Exception:  # noqa: BLE001 — never fail the user's tool call on our own error
        return 0
    if out:
        print(json.dumps(out))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
