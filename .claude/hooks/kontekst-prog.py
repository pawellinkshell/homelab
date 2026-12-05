#!/usr/bin/env python3
"""PostToolUse hook (HOM-1008): say when the session context passes ~150k tokens.

CLAUDE.md asks for a handoff above ~150k; without a signal outside the prompt laptop sessions
ran to 1.6M. The hook reads the last main-thread usage from the transcript (cache-guard's reader)
and warns the agent (additionalContext) and the owner (systemMessage) once at 150k and again
every further 50k, and again after a compaction lowered the context. PostToolUse, not UserPromptSubmit: agents make dozens of calls between prompts.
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
    marker = os.path.join(cg.STATE_DIR, "prog-%s" % data.get("session_id", "x"))
    level = (ctx - FIRST) // STEP  # negative below the threshold
    try:
        with open(marker) as f:
            seen = int(f.read() or -1)
    except (OSError, ValueError):
        seen = -1
    if ctx < FIRST:
        if seen >= 0:
            try:
                os.remove(marker)  # compacted: warn again at the next crossing
            except OSError:
                pass  # a parallel tool call removed it first
        return 0
    if seen == level:  # a lower level means a compaction, so it warns too
        return 0
    os.makedirs(cg.STATE_DIR, exist_ok=True)  # shared dir: cache-guard prunes old markers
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
