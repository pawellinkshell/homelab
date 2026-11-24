#!/usr/bin/env python3
"""PreToolUse hook (HOM-524, Clean Agent M3): deny outgoing text that carries a secret value.

Outgoing = a Bash command that publishes text (`gh pr|issue create|edit|comment|review`,
`gh api` with a body, `scripts/agent/linear comment|create|update`), or an MCP Linear write
(`save_comment`, `save_issue`). The command text, the files it names with --body-file/-F/-f,
the files it reads at run time (HOM-546: `$(cat f)`, `` `cat f` ``, `$(<f)`, `cat f | ...`, `< f`,
also head/tail), and every string of the MCP input are checked with VALUE_RULES from scripts/checks/check_secrets.py.
A variable name, a path or a placeholder (`$X`, `{{HOMEPAGE_VAR_X}}`) passes; a value is denied and
the reason shows only its first 4 characters. Own errors never block (exit 0, no output).
"""
import json
import os
import re
import shlex
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "scripts", "checks"))
import check_secrets as cs  # noqa: E402

OUTGOING = re.compile(
    r"(?:^|[\s;&|(`])(?:\S*/)?(?:gh\s+(?:pr|issue)\s+(?:create|edit|comment|review)\b"
    r"|gh\s+api\b"
    r"|(?:\S*/)?scripts/agent/linear\s+(?:comment|create|update)\b"
    r"|linear\s+(?:comment|create|update)\b)")
FILE_FLAGS = {"--body-file", "-F", "-f", "--file", "--input"}
MCP_TOOLS = re.compile(r"^mcp__.*[Ll]inear__save_(?:comment|issue)$")
MAX_FILE = 1_000_000
# HOM-546: text read at run time. `cat|head|tail <args>` up to the next shell operator, and `<file`
# / `$(<file)` redirections (not `<<` heredocs, `<<<` strings or `<(` process substitution).
READERS = re.compile(r"(?:^|[\s;&|(`])(?:\S*/)?(?:cat|head|tail)\b([^|;&)`<>\n]*)")
REDIRECT = re.compile(r"(?<![<\d])<(?![<(&])\s*('[^']+'|\"[^\"]+\"|[^\s|;&)`<>]+)")


def files_named(cmd):
    try:
        words = shlex.split(cmd, comments=False)
    except ValueError:
        words = cmd.split()
    out = []
    for i, w in enumerate(words):
        flag, eq, val = w.partition("=")
        if eq and flag in FILE_FLAGS:
            out.append(val)
        elif w in FILE_FLAGS and i + 1 < len(words):
            out.append(words[i + 1])
    files = []
    for v in out:  # gh api -f key=value is in the command text; -F key=@file names a file
        if v.startswith("@"):
            files.append(v[1:])
        elif "=@" in v:
            files.append(v.split("=@", 1)[1])
        elif v != "-" and "=" not in v:
            files.append(v)
    return files


def files_read(cmd):
    """Files whose content the command reads while it runs (HOM-546)."""
    files = []
    for m in READERS.finditer(cmd):
        try:
            words = shlex.split(m.group(1), comments=False)
        except ValueError:
            words = m.group(1).split()
        skip = False
        for w in words:
            if skip:  # value of -n/-c in head/tail
                skip = False
            elif w in ("-n", "-c"):
                skip = True
            elif not w.startswith("-"):
                files.append(w)
    for m in REDIRECT.finditer(cmd):
        files.append(m.group(1).strip("'\""))
    return [f for f in files if "$" not in f and f != "-"]


def read_file(path, cwd):
    path = os.path.expanduser(path)
    if not os.path.isabs(path):
        path = os.path.join(cwd, path)
    try:
        if os.path.isfile(path) and os.path.getsize(path) <= MAX_FILE:
            with open(path, encoding="utf-8", errors="replace") as fh:
                return fh.read()
    except OSError:
        pass
    return ""


def strings(obj):
    if isinstance(obj, str):
        yield obj
    elif isinstance(obj, dict):
        for v in obj.values():
            yield from strings(v)
    elif isinstance(obj, list):
        for v in obj:
            yield from strings(v)


def texts(data):
    """Outgoing text of the tool call, or [] when the call publishes nothing."""
    tool = data.get("tool_name") or ""
    ti = data.get("tool_input") or {}
    if tool == "Bash":
        cmd = ti.get("command") or ""
        if not OUTGOING.search(cmd):
            return []
        cwd = data.get("cwd") or os.getcwd()
        return [cmd] + [read_file(f, cwd) for f in files_named(cmd) + files_read(cmd)]
    if MCP_TOOLS.match(tool):
        return list(strings(ti))
    return []


def main():
    try:
        data = json.load(sys.stdin)
        found = []
        for t in texts(data):
            found += [f for f in cs.secret_values(t) if f not in found]
    except Exception:  # noqa: BLE001 - never block on our own error
        return 0
    if found:
        hits = ", ".join(f"{name} ({cs.redact(v)})" for name, v in found[:5])
        print(json.dumps({"hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "deny",
            "permissionDecisionReason": (
                f"Treść wychodząca zawiera wartość sekretu: {hits} (HOM-524, Clean Agent M3). "
                "Usuń wartość; nazwa zmiennej albo ścieżka pliku z sekretem wystarczy."),
        }}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
