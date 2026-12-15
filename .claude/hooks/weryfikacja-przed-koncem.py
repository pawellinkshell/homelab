#!/usr/bin/env python3
"""Stop hook (HOM-742, R12): a "done/green/fixed/deployed" claim needs a proving command.

Decision knowledge/skills/decisions/2026-11-29-reguly-skilli.md (R12): the rule of skill
`verification-before-completion` is prose, so a hook backs it up. When the session's turn ends,
the hook reads the transcript. It blocks the stop once when both are true:
  - the last reply of the turn claims the work is ready, green, fixed or deployed
    (Polish or English words, outside code; a negation just before the word does not count);
  - the session edited a repo file (Edit, Write, MultiEdit, NotebookEdit on a path inside the
    hook input's `cwd`; agent memory or a scratchpad does not count, HOM-748) and no Bash command
    after the last such edit proves anything (`run_checks.py`, tests, `gh run`/`gh pr checks`, smoke or deploy).
Word matching is approximate, so the hook only reminds: one block per session, then the stop
goes through.

Never traps a session:
  - blocks at most once per session, and never when `stop_hook_active` is set;
  - lets the stop through on any error (no transcript, bad JSON, unreadable state);
  - skips engine sessions (`ORCA_ENV`).
"""
import json
import os
import re
import sys
import time

HOME = os.path.expanduser("~")
STATE_DIR = os.environ.get("WERYFIKACJA_DIR", os.path.join(HOME, ".cache/claude-weryfikacja-przed-koncem"))
STATE = os.path.join(STATE_DIR, "seen.json")
ORCA_ENV = ("CEZ_REMOTE", "CEZ_TREE_DIR", "CEZ_BIN")
KEEP = 7 * 86400
EDIT_TOOLS = {"Edit", "Write", "MultiEdit", "NotebookEdit"}

CLAIM = re.compile(
    r"\b(gotow[eayi]|zielon[eayi]|naprawion[eayi]|naprawił(?:em|am)|wdrożon[eayi]|wdrożył(?:em|am)"
    r"|done|green|fixed|deployed)\b", re.I)
NEGATION = re.compile(r"\b(nie|not|no longer|isn't|nie jest|jeszcze nie)\s+(\S+\s+)?$", re.I)
PROOF = re.compile(
    r"run_checks\.py|\bunittest\b|\bpytest\b|\btest_\w+\.py\b|check_\w+\.py"
    r"|\bgh\s+(run\s+(list|view|watch)|pr\s+checks)\b"
    r"|scripts/smoke/|\bwdroz\.py\b|\bapp-deploy\b|\bpve-op\s+deploy\b"
    r"|\b(npm|make)\s+test\b")


def plain(text):
    """Reply text without fenced code blocks and inline code spans."""
    text = re.sub(r"```.*?(```|$)", " ", text, flags=re.S)
    return re.sub(r"`[^`\n]*`", " ", text)


def claim(text):
    """The first claim word not negated just before it, or None."""
    t = plain(text)
    for m in CLAIM.finditer(t):
        if not NEGATION.search(t[max(0, m.start() - 24):m.start()]):
            return m.group(1)
    return None


def entries(path):
    with open(path, encoding="utf-8") as f:
        for line in f:
            if '"assistant"' not in line and '"user"' not in line:
                continue
            try:
                d = json.loads(line)
            except ValueError:
                continue
            if d.get("type") in ("assistant", "user"):
                yield d


def is_prompt(d):
    """A user entry the owner typed (not a tool result, not a meta entry)."""
    if d.get("type") != "user" or d.get("isMeta"):
        return False
    c = (d.get("message") or {}).get("content")
    if isinstance(c, str):
        return True
    return isinstance(c, list) and any(x.get("type") == "text" for x in c if isinstance(x, dict))


def in_repo(inp, root):
    """True when the edited path lies inside root (the session cwd); every edit counts without root."""
    if not root:
        return True
    target = inp.get("file_path") or inp.get("notebook_path")
    if not target:
        return True
    root = os.path.realpath(root)
    target = os.path.realpath(os.path.join(root, target))
    return target == root or target.startswith(root.rstrip(os.sep) + os.sep)


def scan(path, root=None):
    """(text of the turn's last reply, edited after the last proof?, any edit at all)."""
    last_text, edited, unproven = "", False, False
    for d in entries(path):
        if is_prompt(d):
            last_text = ""
            continue
        if d.get("type") != "assistant":
            continue
        for x in (d.get("message") or {}).get("content") or []:
            if not isinstance(x, dict):
                continue
            if x.get("type") == "text" and (x.get("text") or "").strip():
                last_text = x["text"]
            elif x.get("type") == "tool_use":
                name, inp = x.get("name"), x.get("input") or {}
                if name in EDIT_TOOLS and in_repo(inp, root):
                    edited, unproven = True, True
                elif name == "Bash" and PROOF.search(str(inp.get("command") or "")):
                    unproven = False
    return last_text, unproven, edited


def reason(word):
    return (
        "Your last reply claims the work is done („%s”), but no command after the last file "
        "edit proves it (skill verification-before-completion, HOM-742). Before ending: run the "
        "command that proves the claim (`python3 scripts/checks/run_checks.py`, the tests, "
        "`gh run list --branch <b>` for the head SHA, a smoke after a deploy) and report its result, "
        "or say plainly what is not verified. This hook blocks only once per session." % word)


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
    if data.get("stop_hook_active") or any(os.environ.get(k) for k in ORCA_ENV):
        return None
    path = data.get("transcript_path")
    if not path:
        return None
    sid = (data.get("session_id") or "")[:36]
    seen = load_seen(now)
    if sid in seen:
        return None
    text, unproven, _ = scan(path, data.get("cwd"))
    if not unproven:
        return None
    word = claim(text)
    if not word:
        return None
    seen[sid] = now
    save_seen(seen)
    return {"decision": "block", "reason": reason(word)}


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
