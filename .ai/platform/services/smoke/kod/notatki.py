#!/usr/bin/env python3
"""notatki.py: Jev reads the release notes of a Renovate PR before automerge (HOM-302).

Used by renowacja.py (status `jev/informacje-o-wydaniu` on the PR head commit) and by the
measurement .ai/platform/engine/jev/kod/renovate_notes.py (same question, same chunks, same threshold).
Renovate automerges only when every status on the commit is green, so a `failure` status
keeps the PR for the owner.

    python3 .ai/platform/services/smoke/kod/notatki.py <PR number>   # score one PR, prints JSON (needs gh, Jev key)

Measured on 81 hand-labelled release notes (.ai/platform/engine/jev/kod/README.md, „Renovate: informacje o wydaniu”):
threshold 0.5 missed 1 of 22 notes that need manual work and held 5 of 59 that do not.
"""
import json
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
# Deployed: jev.py is copied next to this file (.ai/platform/services/smoke/kod). In the repo: .ai/platform/engine/jev/kod.
for _p in (HERE, os.path.join(HERE, "..", "..", "..", "engine", "jev", "kod")):
    if os.path.exists(os.path.join(_p, "jev.py")):
        sys.path.insert(0, _p)
        break
import jev  # noqa: E402

PYTANIE = ("Do these release notes require the person upgrading to do something by hand: "
           "a manual migration, a configuration change, or an adaptation to a changed data "
           "or API format?")
PROG = 0.5
CHUNK = 6000          # characters per request; one PR = one request per chunk, score = max
MAX_CHUNKS = 12       # 72k characters; longer notes: the rest is not read → hold (fail-closed)
KONTEKST = "jev/informacje-o-wydaniu"
JevError = jev.JevError


def split_pr_body(body):
    """Renovate PR body → (update table, release notes); notes '' when Renovate found none."""
    body = body or ""
    start = body.find("This PR contains")
    conf = body.find("### Configuration")
    head = body[start if start >= 0 else 0:conf if conf >= 0 else len(body)]
    i = head.find("### Release Notes")
    if i < 0:
        return head.strip().rstrip("-").strip(), ""
    return head[:i].strip().rstrip("-").strip(), head[i:].strip().rstrip("-").strip()


def chunks(notes, size=CHUNK):
    """Split release notes on headings (## to ####) into pieces of at most `size` characters."""
    if not notes:
        return ["(no release notes)"]
    parts, cur = [], ""
    for block in re.split(r"(?m)^(?=#{2,4} )", notes):
        while len(block) > size:          # one huge section: cut on line breaks
            cut = block.rfind("\n", 0, size)
            cut = cut if cut > size // 2 else size
            if cur:
                parts.append(cur)
                cur = ""
            parts.append(block[:cut])
            block = block[cut:]
        if len(cur) + len(block) > size and cur:
            parts.append(cur)
            cur = ""
        cur += block
    if cur.strip():
        parts.append(cur)
    return parts


def state(header, text):
    return {"update": header[:2000], "release_notes": text}


def ocena(body, decide=None):
    """Score a Renovate PR body: (max noul over chunks, first line of the worst chunk).

    Raises JevError (or OSError: key file) when Jev cannot answer; notes longer than
    MAX_CHUNKS chunks score 1.0 (not fully read = hold)."""
    decide = decide or jev.decide
    header, notes = split_pr_body(body)
    parts = chunks(notes)
    if len(parts) > MAX_CHUNKS:
        return 1.0, f"informacje o wydaniu za długie ({len(parts)} części po {CHUNK} znaków)"
    best, where = -1.0, ""
    for c in parts:
        r = decide({"manual": {"type": "noul", "instructions": PYTANIE}}, state(header, c),
                   timeout=60)
        s = float(r["answers"]["manual"]["noul"])
        if s > best:
            best = s
            where = next((l.strip() for l in c.splitlines() if l.strip()), "")[:120]
    return best, where


def main(argv):
    if len(argv) != 2 or not argv[1].isdigit():
        print(__doc__, file=sys.stderr)
        return 2
    gh = os.environ.get("GH", os.path.expanduser("~/.local/bin/gh"))
    body = json.loads(subprocess.run([gh, "pr", "view", argv[1], "--json", "body"], check=True,
                                     capture_output=True, text=True).stdout)["body"]
    score, where = ocena(body)
    print(json.dumps({"pr": int(argv[1]), "noul": score, "zatrzymaj": score >= PROG,
                      "gdzie": where}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
