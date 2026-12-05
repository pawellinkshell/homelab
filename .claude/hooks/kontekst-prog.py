#!/usr/bin/env python3
"""PostToolUse hook (HOM-1008): say when the session context passes ~150k tokens.

CLAUDE.md asks for a handoff above ~150k; without a signal outside the prompt laptop sessions
ran to 1.6M. The hook reads the last main-thread usage from the transcript (cache-guard's reader)
and warns the agent (additionalContext) and the owner (systemMessage) once at 150k and again
every further 50k. PostToolUse, not UserPromptSubmit: agents make dozens of calls between prompts.
"""
import importlib.util
import json
import os
import sys
import time

FIRST = 150_000
STEP = 50_000

_spec = importlib.util.spec_from_file_location(
    "cache_guard", os.path.join(os.path.dirname(os.path.abspath(__file__)), "cache-guard.py"))
cg = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(cg)


def main():
    if any(os.environ.get(k) for k in cg.CEZAR_ENV):
        return 0
    try:
        data = json.load(sys.stdin)
        _, ctx = cg.last_usage(data["transcript_path"])
    except (OSError, ValueError, KeyError):
        return 0  # never fail a tool call on our own error
    if ctx < FIRST:
        return 0
    level = (ctx - FIRST) // STEP
    os.makedirs(cg.STATE_DIR, exist_ok=True)  # shared dir: cache-guard prunes old markers
    marker = os.path.join(cg.STATE_DIR, "prog-%s" % data.get("session_id", "x"))
    try:
        with open(marker) as f:
            if int(f.read() or -1) >= level:
                return 0
    except (OSError, ValueError):
        pass
    with open(marker, "w") as f:
        f.write(str(level))
    cg.prune(time.time())
    print(json.dumps({
        "hookSpecificOutput": {
            "hookEventName": data.get("hook_event_name", "PostToolUse"),
            "additionalContext": (
                "Context is %dk tokens, past the ~150k handoff threshold (CLAUDE.md, HOM-1008). "
                "Finish the current step, checkpoint (Linear comment, memory, push), then hand off "
                "(scripts/agent/handoff) or tell the owner to continue in a new session. "
                "Do not start new work here." % (ctx // 1000)),
        },
        "systemMessage": "Kontekst sesji: %d tys. tokenów (próg ~150 tys.). Pora na handoff albo nową sesję "
                         "(HOM-1008)." % (ctx // 1000),
    }))
    return 0


if __name__ == "__main__":
    sys.exit(main())
