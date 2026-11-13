#!/usr/bin/env python3
"""Work cursor (HOM-219): after /clear, "kontynuuj" resumes the right task, not the first open one.

/clear gives the window a new session id and transcript, but the Claude Code process stays. So
the cursor is keyed by that process (pid + start time, against pid reuse):

- PostToolUse: record the HOM issue a tool call works on (a Bash command: commit, branch,
  worktree, handoff; the identifier of a Linear call; never the text of edited or read files);
  when a call names none, the issue of the git branch of the working directory counts
  only when that branch changed (a move to another worktree). Plus the branch, the directory
  and the transcript path.
- UserPromptSubmit: a short "kontynuuj" / "dalej" / "continue" (optionally with HOM-xx) gets
  this window's cursor as context: issue, branch, directory and the last thing the agent wrote.
  Other live windows and their issues are listed, so a task another window works on is not
  started twice. With no cursor the agent is told to list the open ones and ask, never guess.

State: ~/.local/state/claude-kursor/<pid>.json. No network; a git call of a few ms per tool.
"""
import json
import os
import re
import subprocess
import sys
import time

STATE_DIR = os.path.expanduser(os.environ.get("KURSOR_DIR", "~/.local/state/claude-kursor"))
HOM = re.compile(r"\bHOM-(\d{1,4})\b", re.I)
BRANCH_HOM = re.compile(r"\bhom-(\d{1,4})\b", re.I)
CONTINUE = re.compile(r"^\s*(kontynuuj|kontynuj|kontynułuj|dalej|continue|wznów|wznow|resume)\b", re.I)
MAX_PROMPT = 80          # a longer prompt is a new instruction, not a bare "continue"
LIVE_HOURS = 12          # cursors of other windows older than this are not listed
KEEP_DAYS = 7            # dead windows' cursors are removed after this
TAIL_BYTES = 400_000
CEZAR_ENV = ("CEZ_REMOTE", "CEZ_TREE_DIR", "CEZ_BIN")   # Cezar agents: no window, no /clear


def _stat(pid):
    """(command name, parent pid, start time) of a process, or None."""
    try:
        with open(f"/proc/{pid}/stat") as f:
            s = f.read()
    except OSError:
        return None
    name = s[s.find("(") + 1:s.rfind(")")]
    rest = s[s.rfind(")") + 2:].split()
    return name, int(rest[1]), rest[19]


def _cmdline(pid):
    try:
        with open(f"/proc/{pid}/cmdline", "rb") as f:
            return f.read().replace(b"\0", b" ").decode("utf-8", "replace")
    except OSError:
        return ""


def window(start_pid=None):
    """(pid, start time) of the Claude Code process above this hook, or None."""
    if os.environ.get("KURSOR_PID"):   # tests
        return os.environ["KURSOR_PID"], os.environ.get("KURSOR_START", "1")
    pid = start_pid or os.getppid()
    for _ in range(8):
        st = _stat(pid)
        if not st:
            return None
        name, ppid, start = st
        if "claude" in name.lower() or ("node" in name.lower() and "claude" in _cmdline(pid).lower()):
            return str(pid), start
        if ppid <= 1:
            return None
        pid = ppid
    return None


def alive(c):
    if os.environ.get("KURSOR_ALIVE") is not None:   # tests: comma-separated pids
        return c.get("pid") in os.environ["KURSOR_ALIVE"].split(",")
    st = _stat(c.get("pid", "0"))
    return bool(st) and st[2] == c.get("start")


def _path(pid):
    return os.path.join(STATE_DIR, f"{pid}.json")


def load(pid):
    try:
        with open(_path(pid), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def all_cursors():
    out = []
    try:
        names = os.listdir(STATE_DIR)
    except OSError:
        return out
    for n in names:
        if n.endswith(".json"):
            c = load(n[:-5])
            if c.get("pid"):
                out.append(c)
    return out


def save(c):
    os.makedirs(STATE_DIR, exist_ok=True)
    tmp = _path(c["pid"]) + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(c, f, ensure_ascii=False)
    os.replace(tmp, _path(c["pid"]))


def branch(cwd):
    try:
        r = subprocess.run(["git", "-C", cwd, "symbolic-ref", "--short", "-q", "HEAD"],
                           capture_output=True, text=True, timeout=3)
    except (OSError, subprocess.SubprocessError):
        return ""
    return r.stdout.strip() if r.returncode == 0 else ""


LINEAR_KEYS = ("id", "issueId", "issue")   # identifier fields only, never bodies or titles


def issue_in(tool_name, tool_input):
    """The HOM issue a tool call works on, or None. Only calls that name the task count: a Bash
    command (the first issue: commit subject, `--issue`, branch or worktree name come before any
    mention) and the identifier fields of Linear tools. File edits and reads are ignored: their
    text often mentions other issues."""
    if not isinstance(tool_input, dict):
        return None
    if tool_name == "Bash":
        text = str(tool_input.get("command") or "")
        m = HOM.search(text) or BRANCH_HOM.search(text)
    elif "linear" in (tool_name or "").lower():
        m = next((HOM.fullmatch(str(tool_input.get(k)).strip()) for k in LINEAR_KEYS
                  if HOM.fullmatch(str(tool_input.get(k) or "").strip())), None)
    else:
        return None
    return f"HOM-{int(m.group(1))}" if m else None


def record(data, now, win):
    pid, start = win
    c = load(pid)
    if c.get("start") != start:   # a new process with a reused pid
        c = {}
    cwd = data.get("cwd") or c.get("cwd") or ""
    br = branch(cwd) if cwd else ""
    m = BRANCH_HOM.search(br)
    issue = issue_in(data.get("tool_name"), data.get("tool_input") or {})
    if not issue and m and (br != c.get("branch") or not c.get("issue")):
        issue = f"HOM-{int(m.group(1))}"   # moved to another branch (worktree): its issue
    c.update(pid=pid, start=start, session=data.get("session_id", ""), ts=now, cwd=cwd, branch=br,
             transcript=data.get("transcript_path") or c.get("transcript", ""))
    if issue:
        c["issue"] = issue
    save(c)


def last_words(path, limit=300):
    """The last text the agent wrote in a transcript (the step it ended on)."""
    try:
        with open(path, "rb") as f:
            f.seek(0, os.SEEK_END)
            f.seek(max(0, f.tell() - TAIL_BYTES))
            lines = f.read().decode("utf-8", "replace").splitlines()
    except OSError:
        return ""
    for line in reversed(lines):
        if '"assistant"' not in line:
            continue
        try:
            d = json.loads(line)
        except ValueError:
            continue
        if d.get("type") != "assistant" or d.get("isSidechain"):
            continue
        for part in reversed((d.get("message") or {}).get("content") or []):
            if isinstance(part, dict) and part.get("type") == "text" and part.get("text", "").strip():
                t = re.sub(r"\s+", " ", part["text"]).strip()
                return t[:limit] + ("…" if len(t) > limit else "")
    return ""


def _desc(c, now):
    mins = int((now - c.get("ts", now)) / 60)
    return (f"{c.get('issue') or 'bez zadania'} (gałąź {c.get('branch') or '?'}, katalog {c.get('cwd') or '?'}, "
            f"{mins} min temu)")


def context(data, now, win):
    """The note for a bare "continue" prompt, or None for any other prompt."""
    prompt = (data.get("prompt") or "").strip()
    if len(prompt) > MAX_PROMPT or not CONTINUE.match(prompt):
        return None
    wanted = HOM.search(prompt)
    wanted = f"HOM-{int(wanted.group(1))}" if wanted else None
    mine = load(win[0]) if win else {}
    if mine.get("start") != (win[1] if win else None):
        mine = {}
    others = [c for c in all_cursors() if c.get("pid") != (win[0] if win else None) and alive(c)
              and now - c.get("ts", 0) < LIVE_HOURS * 3600]
    lines = ["Kursor pracy (HOM-219):"]
    if wanted:
        lines.append(f"Wznów {wanted}, jak prosi właściciel.")
        if mine.get("issue") == wanted:
            lines.append(f"To okno ostatnio: {_desc(mine, now)}. Ostatni krok: {last_words(mine.get('transcript', '')) or '?'}")
        busy = [c for c in others if c.get("issue") == wanted]
        if busy:
            lines.append(f"Uwaga: {wanted} jest w pracy w innym żywym oknie: {_desc(busy[0], now)}. Nie dubluj: "
                         "wyślij tamtej sesji SendMessage z następnym krokiem albo weź inne zadanie.")
    elif mine.get("issue"):
        lines.append(f"To okno pracowało nad: {_desc(mine, now)}. Wznów to zadanie (stan w Linear i w pamięci), "
                     "nie bierz innego.")
        lines.append(f"Ostatni krok: {last_words(mine.get('transcript', '')) or '?'}")
    else:
        lines.append("To okno nie ma kursora. Wypisz właścicielowi otwarte kursory poniżej i zapytaj jednym "
                     "zdaniem, które wznowić; nie zgaduj i nie bierz pierwszego z brzegu.")
    if others:
        lines.append("Inne żywe okna: " + "; ".join(_desc(c, now) for c in others) + ".")
    return "\n".join(lines)


def prune(now):
    for c in all_cursors():
        if not alive(c) and now - c.get("ts", 0) > KEEP_DAYS * 86400:
            try:
                os.remove(_path(c["pid"]))
            except OSError:
                pass


def hook(data, now, win=None):
    win = win or window()
    event = data.get("hook_event_name", "")
    if event == "PostToolUse":
        if win:
            record(data, now, win)
        return None
    if event == "UserPromptSubmit":
        note = context(data, now, win)
        prune(now)
        if note:
            return {"hookSpecificOutput": {"hookEventName": event, "additionalContext": note}}
    return None


def main():
    if any(os.environ.get(k) for k in CEZAR_ENV):
        return 0
    try:
        out = hook(json.load(sys.stdin), time.time())
    except Exception:  # noqa: BLE001 - a hook must never block the session
        return 0
    if out:
        print(json.dumps(out, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
