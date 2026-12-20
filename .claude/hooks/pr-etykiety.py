#!/usr/bin/env python3
"""PostToolUse (Bash) hook (HOM-462): after `gh pr create`, label the new PR.

Finds the PR URL in the command output and starts `.ai/platform/engine/pr-flow/kod/pr-etykiety <n>` detached (never
blocks, never fails the tool call), then tells the session it did. pr-review and automerge refresh
the labels later (review verdict, merge, deploy).
"""
import json
import os
import re
import subprocess
import sys

REPO = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "../.."))
_BIN = [os.path.join(REPO, d, "pr-etykiety")  # HOM-1809: new folder first, then the old one
        for d in (".ai/platform/engine/pr-flow/kod", "scripts/agent")]
BIN = os.environ.get("PR_ETYKIETY_BIN", next((p for p in _BIN if os.path.exists(p)), _BIN[-1]))
CREATE = re.compile(r"(?:^|[;&|(\s])gh\s+pr\s+create\b|(?:^|[;&|(\s/])pr-utworz\b(?![^;&|\n]*--(?:dry-run|edytuj))")
URL = re.compile(r"https://github\.com/[^/\s]+/[^/\s]+/pull/(\d+)")


def pr_number(data):
    if data.get("tool_name", "Bash") != "Bash":
        return None
    cmd = (data.get("tool_input") or {}).get("command") or ""
    if not CREATE.search(cmd):
        return None
    resp = data.get("tool_response") or {}
    text = resp if isinstance(resp, str) else "%s\n%s" % (resp.get("stdout") or "", resp.get("stderr") or "")
    m = URL.search(text)
    return int(m.group(1)) if m else None


def main():
    try:
        data = json.load(sys.stdin)
    except ValueError:
        return 0
    n = pr_number(data)
    if n is None:
        return 0
    try:
        subprocess.Popen([sys.executable, BIN, str(n)], stdin=subprocess.DEVNULL,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        note = ("PR #%d: etykiety (klasa, obszar, rodzaj, czeka) nadaje `.ai/platform/engine/pr-flow/kod/pr-etykiety %d` "
                "w tle (HOM-462); pr-review i automerge odświeżą je później." % (n, n))
    except OSError as e:
        note = "PR #%d: nie uruchomiono pr-etykiety (%s); uruchom ręcznie." % (n, e)
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "PostToolUse", "additionalContext": note}}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
