#!/usr/bin/env python3
"""PreToolUse (Bash, PowerShell) hook (HOM-1125, owner decision HOM-1046 A1): deny a command aimed at
CT 104 that names `.codex`.

The Jev gate in CT 104 (.ai/platform/engine/jev/kod/gate.py, rule `.codex`, HOM-660) keeps the Codex login away from
agents there, but a laptop session reaches it through `ssh ct104-orca` as the same user `dev`. This
hook gives laptop sessions in a homelab clone the same text rule. It is a filter of the command text,
as strong as the gate (`~/.co*` gets past both), not a permission boundary: the owner chose that.
Own errors never block (exit 0, no output).
"""
import json
import re
import sys

CT104 = re.compile(r"ct104|orca\.home|orca\.tail5ef6d5|192\.168\.51\.16(?!\d)", re.I)
CODEX = re.compile(r"(^|[^\w.])\.codex(/|\b)")  # same pattern as .ai/platform/engine/jev/kod/gate.py
MSG = ("Polecenie do CT 104 wspomina `.codex`: tam jest login Codexa właściciela. Sesje z laptopa "
       "go nie czytają (decyzja właściciela HOM-1046, hook HOM-1125).")


def main():
    try:
        event = json.load(sys.stdin)
        cmd = (event.get("tool_input") or {}).get("command") or ""
        if event.get("tool_name") not in ("Bash", "PowerShell") or not isinstance(cmd, str):
            return
    except (ValueError, AttributeError):
        return
    if CT104.search(cmd) and CODEX.search(cmd):
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse",
                                                 "permissionDecision": "deny",
                                                 "permissionDecisionReason": MSG}}, ensure_ascii=False))


if __name__ == "__main__":
    main()
