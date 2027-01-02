#!/usr/bin/env python3
"""Minimal Jev client (OpenRouter Decisions API), standard library only.

Usage as a library:
    from jev import decide
    r = decide({"wf": {"type": "choice", "instructions": "...", "criteria": {...}}},
               state={"title": "...", "description": "..."})
    r["answers"]["wf"]["choice"]

CLI (smoke test):
    jev.py noul "Is this command destructive?" '{"command": "rm -rf /"}'

The key is read from $JEV_KEY_FILE (default ~/.config/homelab/openrouter-jev).
It is never logged or printed. Prompt text goes to OpenRouter/TypeSafe (US):
send only issue title/description or a single command, after redact().
"""
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request

ENDPOINT = "https://openrouter.ai/api/alpha/decisions"
# Pinned build. The alias `typesafe/jev-1.14` moves with new builds.
MODEL = os.environ.get("JEV_MODEL", "typesafe/jev-1.14-20261014")
TIMEOUT = float(os.environ.get("JEV_TIMEOUT", "20"))
KEY_FILE = os.path.expanduser(
    os.environ.get("JEV_KEY_FILE", "~/.config/homelab/openrouter-jev"))

_SECRET_PATTERNS = [
    re.compile(r"(?i)\b(sk-or-v1-|sk-ant-|ghp_|github_pat_|lin_api_|glpat-)[A-Za-z0-9_\-]{8,}"),
    re.compile(r"(?i)(PVEAPIToken=)\S+"),
    re.compile(r"(?i)\b(password|passwd|token|secret|api[_-]?key)\s*[=:]\s*\S+"),
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----[\s\S]*?-----END [A-Z ]*PRIVATE KEY-----"),
]


class JevError(RuntimeError):
    pass


def redact(text):
    """Strip things that look like secrets before text leaves the host."""
    if not isinstance(text, str):
        return text
    for p in _SECRET_PATTERNS:
        text = p.sub(lambda m: (m.group(1) if m.groups() and m.group(1) else "") + "[REDACTED]", text)
    return text


def _redact_state(state):
    if isinstance(state, str):
        return redact(state)
    if isinstance(state, dict):
        return {k: _redact_state(v) for k, v in state.items()}
    if isinstance(state, list):
        return [_redact_state(v) for v in state]
    return state


def _key():
    with open(KEY_FILE, encoding="utf-8") as f:
        k = f.read().strip()
    if not k:
        raise JevError(f"empty key file {KEY_FILE}")
    return k


def decide(questions, state, model=MODEL, timeout=TIMEOUT, retries=2):
    """POST one Decisions request; return the parsed JSON response.

    Raises JevError on HTTP/network failure after `retries` retries
    (callers that gate actions must treat that as 'block').
    """
    body = json.dumps({"model": model, "questions": questions,
                       "state": _redact_state(state)}).encode()
    req = urllib.request.Request(ENDPOINT, data=body, method="POST", headers={
        "Authorization": "Bearer " + _key(),
        "Content-Type": "application/json",
        "X-Title": "homelab-jev",
    })
    last = None
    for attempt in range(retries + 1):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            detail = e.read()[:300].decode("utf-8", "replace")
            last = JevError(f"HTTP {e.code}: {detail}")
            if e.code < 500 and e.code != 429:
                break
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            last = JevError(f"network: {e}")
        time.sleep(1.5 * (attempt + 1))
    raise last


def main(argv):
    if len(argv) != 4 or argv[1] not in ("noul", "choice", "score"):
        print(__doc__, file=sys.stderr)
        return 2
    kind, instructions, state = argv[1], argv[2], argv[3]
    try:
        state = json.loads(state)
    except ValueError:
        pass
    q = {"type": kind, "instructions": instructions}
    r = decide({"q": q}, state)
    print(json.dumps({"model": r.get("model"), "answer": r["answers"]["q"],
                      "usage": r.get("usage")}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
