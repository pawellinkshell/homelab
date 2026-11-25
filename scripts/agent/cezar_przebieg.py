"""Shared reader of a Cezar run's event history (HOM-631).

`GET /runs/<id>/events` answers with an SSE stream; each block's `data: ` lines hold one JSON
event. Agent messages are `item.completed` events whose item has `kind: message`. The scripts
that wait on a run (automerge, pr-review, higiena) want the last such message carrying their
marker (`VERDICT:`, `HYGIENE:`). Fetching stays with each caller (own cezar-api wrapper and
timeout handling); this module only parses.
"""
import json


def messages(raw):
    """Agent message texts of an SSE event history, in order."""
    texts = []
    for blk in (raw or "").split("\n\n"):
        data = "\n".join(l[6:] for l in blk.splitlines() if l.startswith("data: "))
        try:
            e = json.loads(data)
        except ValueError:
            continue
        if not isinstance(e, dict):
            continue
        item = e.get("item") or {}
        if e.get("type") == "item.completed" and item.get("kind") == "message":
            texts.append(item.get("text") or "")
    return texts


def last_marked(raw, marker, default=""):
    """The last agent message that contains `marker`, else `default`."""
    hits = [t for t in messages(raw) if marker in t]
    return hits[-1] if hits else default
