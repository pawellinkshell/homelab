#!/usr/bin/env python3
"""PostToolUseFailure (Bash) hook (HOM-525, Clean Agent M7): notice the same error with no new input.

On a failed Bash call (input field `error` = "Exit code N\\n<stderr>\\n<stdout>") it computes
  signature = sha256(normalized command + normalized last lines of the output)
  tree      = sha256(HEAD + `git diff HEAD` + untracked files) of the session cwd
and counts the signature per session in STATE_DIR/<session_id>.json. A changed tree restarts the
count at 1 (a file edit is new input). The third identical failure on an unchanged tree adds a
warning to the context: write a new hypothesis or stop with status `zablokowane`.

A transient error (network, DNS, TLS, timeout, rate limit, HTTP 5xx) gets one free retry
(M7: one retry after a wait), so it warns on the fourth occurrence instead of the third.
Only a warning: never blocks, exit 0 always, own errors are silent.
"""
import hashlib
import json
import os
import re
import subprocess
import sys
import time

STATE_DIR = os.path.expanduser(os.environ.get("POWTORKA_DIR", "~/.cache/claude-powtorka"))
THRESHOLD = 3
TAIL_LINES = 15
KEEP_DAYS = 7
MAX_ENTRIES = 200
MAX_UNTRACKED = 200
MAX_FILE = 1_000_000
MAX_UNTRACKED_BYTES = 20_000_000  # keep the hook well inside its 15 s timeout

EXIT = re.compile(r"^Exit code (\d+)\s*\n?")
TRANSIENT = re.compile(
    r"could not resolve host|temporary failure in name resolution|name or service not known"
    r"|connection (?:reset|refused|timed out|closed)|network is unreachable|no route to host"
    r"|operation timed out|connect(?:ion)? timeout|read timed out|\bssl(?:error|_error|: | error)"
    r"|tls handshake|eof occurred|broken pipe|remote end closed"
    r"|rate.?limit|too many requests|(?:http|status|error)[ /:]*(?:429|50[234])\b"
    r"|bad gateway|service unavailable|gateway time-?out"
    r"|secondary rate|try again later|temporarily unavailable", re.I)
# Volatile parts of an output line: they differ between two runs of the same failure.
VOLATILE = [
    (re.compile(r"\d{4}-\d\d-\d\d[T ]\d\d:\d\d(?::\d\d(?:[.,]\d+)?)?(?:Z|[+-]\d\d:?\d\d)?"), "<ts>"),
    (re.compile(r"\b\d\d:\d\d:\d\d(?:[.,]\d+)?\b"), "<ts>"),
    (re.compile(r"/tmp/[^\s'\"]+"), "/tmp/<p>"),
    (re.compile(r"\b[0-9a-f]{7,64}\b"), "<hex>"),
    (re.compile(r"\b0x[0-9a-fA-F]+\b"), "<hex>"),
    (re.compile(r"\b\d+(?:\.\d+)?\s*(?:ms|s|sec|seconds?)\b"), "<dur>"),
    (re.compile(r"\bpid[ =:]?\d+\b", re.I), "pid <n>"),
    (re.compile(r"[ \t]+"), " "),
]


def norm(text):
    for rx, sub in VOLATILE:
        text = rx.sub(sub, text)
    return text.strip()


def failure(data):
    """(command, exit code, output) of a failed Bash call, or None."""
    if data.get("tool_name") != "Bash" or data.get("is_interrupt"):
        return None
    cmd = (data.get("tool_input") or {}).get("command") or ""
    err = data.get("error")
    if isinstance(err, str):
        m = EXIT.match(err)
        if not m or m.group(1) == "0":
            return None
        return cmd, int(m.group(1)), err[m.end():]
    resp = data.get("tool_response")  # PostToolUse shape, if a client ever reports a code there
    if isinstance(resp, dict):
        code = resp.get("exit_code", resp.get("returncode"))
        if isinstance(code, int) and code != 0:
            return cmd, code, "%s\n%s" % (resp.get("stderr") or "", resp.get("stdout") or "")
    return None


def signature(cmd, code, out):
    lines = [norm(x) for x in out.splitlines() if x.strip()][-TAIL_LINES:]
    body = "%s\n%d\n%s" % (norm(cmd), code, "\n".join(lines))
    return hashlib.sha256(body.encode()).hexdigest()[:16], bool(TRANSIENT.search(out))


def git(cwd, *args):
    r = subprocess.run(["git", "-C", cwd, *args], capture_output=True, timeout=8)
    return r.stdout if r.returncode == 0 else b""


def tree_state(cwd):
    """Hash of the work tree: HEAD, tracked changes and untracked files. '' outside git."""
    if not cwd or not git(cwd, "rev-parse", "--is-inside-work-tree").strip():
        return ""
    h = hashlib.sha256()
    h.update(git(cwd, "rev-parse", "HEAD"))
    h.update(git(cwd, "diff", "HEAD", "--binary"))
    top = git(cwd, "rev-parse", "--show-toplevel").decode().strip() or cwd
    names = git(cwd, "ls-files", "--others", "--exclude-standard", "-z", "--full-name").split(b"\0")
    budget = MAX_UNTRACKED_BYTES
    for name in [n for n in names if n][:MAX_UNTRACKED]:
        h.update(name)
        path = os.path.join(top, name.decode(errors="replace"))
        try:
            st = os.stat(path)
            if st.st_size <= min(MAX_FILE, budget):
                budget -= st.st_size
                with open(path, "rb") as fh:
                    h.update(fh.read())
            else:
                h.update(b"%d:%d" % (st.st_size, st.st_mtime_ns))
        except OSError:
            pass
    return h.hexdigest()[:16]


def load(path):
    try:
        with open(path) as fh:
            d = json.load(fh)
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def save(path, state):
    if len(state) > MAX_ENTRIES:
        state = dict(sorted(state.items(), key=lambda kv: kv[1].get("ts", 0))[-MAX_ENTRIES:])
    os.makedirs(STATE_DIR, exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w") as fh:
        json.dump(state, fh)
    os.replace(tmp, path)


def prune(now):
    try:
        for n in os.listdir(STATE_DIR):
            p = os.path.join(STATE_DIR, n)
            if now - os.path.getmtime(p) > KEEP_DAYS * 86400:
                os.remove(p)
    except OSError:
        pass


def record(data, now=None):
    """Count the failure; return the warning text, or None."""
    f = failure(data)
    if f is None:
        return None
    now = now or time.time()
    cmd, code, out = f
    sig, transient = signature(cmd, code, out)
    tree = tree_state(data.get("cwd") or os.getcwd())
    sid = re.sub(r"[^A-Za-z0-9_.-]", "_", str(data.get("session_id") or "brak"))[:80]
    path = os.path.join(STATE_DIR, sid + ".json")
    state = load(path)
    e = state.get(sig)
    if not e or e.get("tree") != tree:
        e = {"count": 0, "tree": tree, "first": now}
    e["count"] += 1
    e["ts"] = now
    state[sig] = e
    save(path, state)
    if e["count"] == 1:
        prune(now)
    limit = THRESHOLD + (1 if transient else 0)
    if e["count"] < limit:
        return None
    kind = "transient error (its one free retry already used)" if transient else "error"
    return ("HOM-525 / Clean Agent M7: this command failed with the same %s %d times "
            "(exit %d, signature %s) and the work tree has not changed since the first one. "
            "Do not run it again as is. Either write one sentence of a new hypothesis and the "
            "cheapest check that would refute it, change an input, or stop with status "
            "`zablokowane: <by what>` and list the refuted hypotheses." % (kind, e["count"], code, sig))


def main():
    try:
        data = json.load(sys.stdin)
        note = record(data)
    except Exception:  # noqa: BLE001 - a warning hook never breaks the session
        return 0
    if note:
        event = data.get("hook_event_name") or "PostToolUseFailure"
        print(json.dumps({"hookSpecificOutput": {"hookEventName": event, "additionalContext": note}}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
