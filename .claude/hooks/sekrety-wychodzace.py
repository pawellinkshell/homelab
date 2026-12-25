#!/usr/bin/env python3
"""PreToolUse hook (HOM-524, Clean Agent M3): deny outgoing text that carries a secret value.

Outgoing = a Bash command that publishes text (`gh pr|issue create|edit|comment|review`,
`gh api` with a body, `.ai/platform/engine/pr-flow/kod/linear comment|create|update`), or an MCP Linear write
(`save_comment`, `save_issue`). The command text, the files it names with --body-file/-F/-f,
the files it reads at run time (HOM-546: `$(cat f)`, `` `cat f` ``, `$(<f)`, `cat f | ...`, `< f`,
also head/tail; HOM-601: sed, jq, awk, envsubst, xargs, and relative paths after `cd dir &&`), and every string of the MCP input are checked with VALUE_RULES from .ai/platform/engine/checks/kod/check_secrets.py.
A variable name, a path or a placeholder (`$X`, `{{HOMEPAGE_VAR_X}}`) passes; a value is denied and
the reason shows only its first 4 characters. A `gh` command (GitHub is public, Linear is not) is also
checked for amounts, bank account and contract numbers (HOM-2029, public_text.py). Own errors never block (exit 0, no output).
"""
import json
import os
import re
import shlex
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, ".ai/platform/engine/checks/kod"))
import check_secrets as cs  # noqa: E402
import public_text  # noqa: E402

OUTGOING = re.compile(
    r"(?:^|[\s;&|(`])(?:\S*/)?(?:gh\s+(?:pr|issue)\s+(?:create|edit|comment|review)\b"
    r"|gh\s+api\b"
    r"|linear\s+(?:comment|create|update)\b)")
GITHUB = re.compile(r"(?:^|[\s;&|(`])(?:\S*/)?gh\s+(?:(?:pr|issue)\s+(?:create|edit|comment|review)|api)\b")
# A quoted heredoc that `cat` only writes to a file: a `gh` inside it is text, not a command (HOM-2029).
FILE_HEREDOC = re.compile(r"\bcat\b(?=[^\n]*>)[^\n|;&]*<<-?\s*(['\"])(\w+)\1[^\n|;&]*\n.*?^\s*\2$", re.S | re.M)
FILE_FLAGS = {"--body-file", "-F", "-f", "--file", "--input"}
MCP_TOOLS = re.compile(r"^mcp__.*[Ll]inear__save_(?:comment|issue)$")
MAX_FILE = 1_000_000
# HOM-546: text read at run time. `<reader> <args>` up to the next shell operator outside quotes, and
# `<file` / `$(<file)` redirections (not `<<` heredocs, `<<<` strings or `<(` process substitution).
# HOM-601: every bare word of a reader is a candidate file (the sed script or jq filter is too; a word
# that is not an existing file reads as ""), so options and their values need no per-tool parsing.
READERS = re.compile(r"(?:^|[\s;&|(`])(?:\S*/)?(?:cat|head|tail|sed|jq|awk|envsubst|xargs)\b"
                     r"((?:'[^']*'|\"[^\"]*\"|[^|;&)`<>\n'\"])*)")
# `echo f | xargs cat`: the file names come from the echo/printf words before the pipe.
XARGS_FEED = re.compile(r"(?:^|[\s;&(`])(?:echo|printf)\b((?:'[^']*'|\"[^\"]*\"|[^|;&)`<>\n'\"])*)\|\s*xargs\b")
# HOM-607: options (`-P`, `-L`, `--`) before the target are skipped; a bare `cd -` stays `-` (skipped later).
CD = re.compile(r"(?:^|[\s;&|(`])(?:cd|pushd)(?:\s+-[^\s|;&)`<>]*)*\s+('[^']+'|\"[^\"]+\"|[^\s|;&)`<>]+)")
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
    for m in list(READERS.finditer(cmd)) + list(XARGS_FEED.finditer(cmd)):
        try:
            words = shlex.split(m.group(1), comments=False)
        except ValueError:
            words = m.group(1).split()
        files += [w for w in words if not w.startswith("-")]
    for m in REDIRECT.finditer(cmd):
        files.append(m.group(1).strip("'\""))
    return [f for f in files if "$" not in f and f != "-"]


def dirs(cmd, cwd):
    """Session cwd plus every `cd`/`pushd` target, each relative to the one before (HOM-601)."""
    out, d = [cwd], cwd
    for m in CD.finditer(cmd):
        t = m.group(1).strip("'\"")
        if "$" in t or t == "-":
            continue
        d = os.path.join(d, os.path.expanduser(t))
        out.append(os.path.normpath(d))
    return out


def read_file(path, cwds):
    """Content of the file; a relative path is tried from every directory the command may be in."""
    path = os.path.expanduser(path)
    if os.path.isabs(path):
        return read_one(path)
    return "\n".join(read_one(os.path.join(d, path)) for d in dict.fromkeys(cwds))


def read_one(path):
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
        cwds = dirs(cmd, data.get("cwd") or os.getcwd())
        return [cmd] + [read_file(f, cwds) for f in files_named(cmd) + files_read(cmd)]
    if MCP_TOOLS.match(tool):
        return list(strings(ti))
    return []


def main():
    try:
        data = json.load(sys.stdin)
        found, private = [], []
        github = GITHUB.search(FILE_HEREDOC.sub("", (data.get("tool_input") or {}).get("command") or ""))
        for t in texts(data):
            found += [f for f in cs.secret_values(t) if f not in found]
            private += public_text.findings(t) if github else []
    except Exception:  # noqa: BLE001 - never block on our own error
        return 0
    reason = ""
    if found:
        hits = ", ".join(f"{name} ({cs.redact(v)})" for name, v in found[:5])
        reason = (f"Treść wychodząca zawiera wartość sekretu: {hits} (HOM-524, Clean Agent M3). "
                  "Usuń wartość; nazwa zmiennej albo ścieżka pliku z sekretem wystarczy.")
    elif private:
        reason = (f"Treść na publiczny GitHub zawiera: {public_text.describe(private)} (HOM-2029). "
                  "Usuń ją albo zapisz w Linear.")
    if reason:
        print(json.dumps({"hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": "deny",
            "permissionDecisionReason": reason,
        }}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
