#!/usr/bin/env python3
"""PreToolUse (Bash) hook (HOM-346): deny `claude ps` / `claude -p ps`.

`claude ps` is not a command: the CLI starts a new session with the prompt "ps" (audit HOM-339:
~69 sessions, ~8 USD a week). Denies it and points to .ai/platform/engine/handoff/kod/sesje-stan / `claude agents`.
"""
import json
import re
import sys

# `claude` (optionally a path ending in /claude) at the start of a command, followed by only
# flags, then the word `ps` (optionally quoted) as a whole word.
SEG = re.compile(
    r"(?:^|[;&|(`]\s*|\$\(\s*)(?:\S*/)?claude((?:\s+-[^\s]+)*)\s+(?:--\s+)?(['\"]?)ps\2(?=\s|$|[;&|)`])",
    re.M)
MSG = ("`claude ps` nie istnieje: CLI uruchamia nową sesję z promptem „ps” (HOM-346, audyt HOM-339). "
       "Stan sesji w tle: `.ai/platform/engine/handoff/kod/sesje-stan` albo `claude agents`.")


HEREDOC = re.compile(r"<<-?\s*(['\"]?)(\w+)\1[^\n]*\n(.*?)^\s*\2\s*$", re.S | re.M)
QUOTED = re.compile(r"'[^']*'|\"(?:[^\"\\\\]|\\\\.)*\"", re.S)
SUBST = re.compile(r"\$\(([^()]*)\)|`([^`]*)`")


def substitutions(text):
    """Bash still runs $(...) and backtick spans inside double quotes and unquoted heredocs."""
    return "".join("\n" + (m.group(1) or m.group(2) or "") + "\n" for m in SUBST.finditer(text))


def _heredoc(m):
    quoted = m.group(1) != ""
    return "" if quoted else substitutions(m.group(3))


def _quoted(m):
    text = m.group(0)
    if text[0] == "'":
        return "ps" if text[1:-1] == "ps" else "Q"
    return "ps" if text[1:-1] == "ps" else "Q" + substitutions(text)


def strip_text(cmd):
    """Drop what bash does not execute (single-quoted strings, quoted heredoc bodies, plain text in
    double quotes and unquoted heredocs), keep command substitutions; a quoted bare "ps" stays."""
    cmd = HEREDOC.sub(_heredoc, cmd)
    return QUOTED.sub(_quoted, cmd)


def is_claude_ps(cmd):
    return bool(SEG.search(strip_text(cmd)))


def main():
    try:
        data = json.load(sys.stdin)
        cmd = (data.get("tool_input") or {}).get("command") or ""
    except (ValueError, AttributeError):
        return 0  # never block on our own error
    if data.get("tool_name", "Bash") == "Bash" and is_claude_ps(cmd):
        print(json.dumps({"hookSpecificOutput": {
            "hookEventName": "PreToolUse", "permissionDecision": "deny",
            "permissionDecisionReason": MSG}}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
