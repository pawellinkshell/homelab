#!/usr/bin/env python3
"""UserPromptSubmit hook (HOM-179): stop the first prompt after a long break in a big session.

The prompt cache lives 1 hour. After a longer break the next request writes the whole context to
the cache again (up to ~6 USD of limit for a 400k session). The hook blocks that first prompt once
and tells the owner the options; sending the prompt again goes through.
"""
import json
import os
import sys
import time
from datetime import datetime

IDLE_MIN = 55          # cache TTL is 60 min; leave a margin
MIN_CONTEXT = 100_000  # small sessions are cheap to re-cache
TAIL_BYTES = 2_000_000
STATE_DIR = os.path.expanduser("~/.cache/claude-cache-guard")
MARKER_DAYS = 7
# Cezar (CT 104) agents have no person to resend a blocked prompt; cezar.service sets CEZ_REMOTE.
CEZAR_ENV = ("CEZ_REMOTE", "CEZ_TREE_DIR", "CEZ_BIN")


def last_usage(path):
    """Return (timestamp, context tokens) of the last assistant message in the transcript."""
    with open(path, "rb") as f:
        f.seek(0, os.SEEK_END)
        f.seek(max(0, f.tell() - TAIL_BYTES))
        lines = f.read().decode("utf-8", "replace").splitlines()
    for line in reversed(lines):
        if '"usage"' not in line:
            continue
        try:
            d = json.loads(line)
        except ValueError:
            continue
        u = (d.get("message") or {}).get("usage") if d.get("type") == "assistant" else None
        if not u or d.get("isSidechain"):
            continue
        # On advisor turns the top level adds up every "message" iteration (about 2x): take the last one.
        u = next((i for i in reversed(u.get("iterations") or []) if i.get("type") == "message"), u)
        ctx = (u.get("input_tokens", 0) + u.get("cache_creation_input_tokens", 0)
               + u.get("cache_read_input_tokens", 0))
        ts = datetime.fromisoformat(d["timestamp"].replace("Z", "+00:00")).timestamp()
        return ts, ctx
    return None, 0


def prune(now):
    """Delete markers older than MARKER_DAYS."""
    for name in os.listdir(STATE_DIR):
        path = os.path.join(STATE_DIR, name)
        try:
            if now - os.path.getmtime(path) > MARKER_DAYS * 86400:
                os.remove(path)
        except OSError:
            pass


def main():
    if any(os.environ.get(k) for k in CEZAR_ENV):
        return 0
    try:
        data = json.load(sys.stdin)
        ts, ctx = last_usage(data["transcript_path"])
    except (OSError, ValueError, KeyError):
        return 0  # never block on our own error
    if ts is None:
        return 0
    idle = (time.time() - ts) / 60
    if idle < IDLE_MIN or ctx < MIN_CONTEXT:
        return 0
    os.makedirs(STATE_DIR, exist_ok=True)
    prune(time.time())
    marker = os.path.join(STATE_DIR, "%s-%d" % (data.get("session_id", "x"), int(ts)))
    if os.path.exists(marker):
        return 0  # already warned for this break: the owner chose to continue
    open(marker, "w").close()
    print(json.dumps({
        "decision": "block",
        "reason": (
            "Strażnik cache (HOM-179): przerwa %d min, kontekst %d tys. tokenów. Cache już wygasł, "
            "więc ta wiadomość zapisze cały kontekst od nowa (to drogo). Taniej: nowa sesja (stan jest "
            "w Linear i kartach .ai/okf) albo najpierw /compact. Aby mimo to kontynuować tutaj, "
            "wyślij wiadomość jeszcze raz." % (idle, ctx // 1000)),
    }))
    return 0


if __name__ == "__main__":
    sys.exit(main())
