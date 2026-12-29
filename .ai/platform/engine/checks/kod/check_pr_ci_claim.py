#!/usr/bin/env python3
"""CI claim check for the PR description (HOM-526, Clean Agent rule M5).

A claim like „CI zielone”, "CI green" or "all checks passed" in a PR description is true only
for one commit. After a new push it is false, so every paragraph with such a claim must name
the PR head SHA (7+ hex characters, a prefix of the head). A paragraph that names only an older
commit, or no commit, fails. Text in code blocks, `code spans` and quotes („…”, "…") is not a claim (a
description may quote the rule); a negated claim ("CI not green yet", „CI jeszcze nie przeszło”) is not one
either. Better still: do not copy CI status into the description, point to the checks.

Usage:
    PR_BODY=... HEAD_SHA=... python3 .ai/platform/engine/checks/kod/check_pr_ci_claim.py
    python3 .ai/platform/engine/checks/kod/check_pr_ci_claim.py --body-file body.md --head <sha>
    python3 .ai/platform/engine/checks/kod/check_pr_ci_claim.py --pr 581        # body and head via gh
Exit codes: 0 OK (or no claim), 1 a claim without the head SHA, 2 bad usage.
"""
import argparse
import json
import os
import re
import subprocess
import sys

FENCE = re.compile(r"^\s*(```|~~~).*?^\s*\1[^\n]*$", re.M | re.S)
CODE = re.compile(r"`[^`\n]*`")
QUOTED = re.compile(r"„[^”\n]*”|\"[^\"\n]*\"|“[^”\n]*”")
HEX = re.compile(r"(?<![0-9A-Za-z])[0-9a-f]{7,40}(?![0-9A-Za-z])", re.I)
# Claim patterns, case-insensitive, matched outside code. Gaps up to a few words, one line.
OK_WORD = r"(?:zielon\w*|green|pass(?:ed|es)?|przesz\w*|ok|sukces\w*|success\w*)"
CLAIMS = [
    re.compile(r"\bCI\b[^\n.;]{0,30}?\b" + OK_WORD + r"(?![\w-])", re.I),
    re.compile(r"(?:✅|✔️?)\s*CI\b", re.I),
    re.compile(r"\b(?:all|wszystkie)\s+(?:the\s+)?(?:PR\s+)?(?:checks|sprawdzenia|testy|tests)\b"
               r"[^\n.;]{0,25}?\b" + OK_WORD + r"(?![\w-])", re.I),
    re.compile(r"\b(?:checks|sprawdzenia)\s+(?:PR\s+)?(?:are\s+|są\s+)?(?:green|passed|zielone|przeszły)\b",
               re.I),
]
NEGATION = re.compile(r"\b(?:nie|not|no|never|jeszcze|yet|bez|without|czeka\w*|wait\w*)\b", re.I)


def strip_code(text):
    """Text without fenced blocks, inline code and quotes (a quoted claim is a mention)."""
    return QUOTED.sub(" ", CODE.sub(" ", FENCE.sub(" ", text or "")))


def claims(paragraph):
    """Claim phrases in one paragraph (code removed, negated phrases skipped)."""
    text = strip_code(paragraph)
    out = []
    for rx in CLAIMS:
        for m in rx.finditer(text):
            if not NEGATION.search(m.group(0)):
                out.append(m.group(0).strip())
    return out


def paragraphs(body):
    """Blank-line separated blocks, fenced blocks removed first (a blank line inside a fence
    must not split it into halves the FENCE pattern no longer matches)."""
    text = FENCE.sub(" ", (body or "").replace("\r\n", "\n"))
    return [p for p in re.split(r"\n\s*\n", text) if p.strip()]


def check(body, head):
    """Error messages (Polish, shown in CI) for claims without the head SHA; [] when fine."""
    head = (head or "").strip().lower()
    if not re.fullmatch(r"[0-9a-f]{40}", head):
        raise ValueError("head SHA must be 40 hex characters, got %r" % head)
    errors = []
    for para in paragraphs(body):
        if not claims(para):
            continue
        shas = [s.lower() for s in HEX.findall(para) if not s.isdigit()]
        if any(head.startswith(s) for s in shas):
            continue
        older = ", ".join(sorted({s[:7] for s in shas}))
        why = ("podaje inny commit (%s), nie głowę PR %s" % (older, head[:7]) if shas
               else "nie podaje SHA głowy PR %s" % head[:7])
        errors.append("Opis PR mówi o zielonym CI, ale akapit %s. Po nowym commicie takie "
                      "twierdzenie jest fałszywe: dopisz SHA głowy albo usuń stan CI z opisu "
                      "(wynik pokazują sprawdzenia PR; zasada M5, HOM-526)." % why)  # no text of the body: the log is public (HOM-2029)
    return errors


def from_gh(number):
    gh = os.environ.get("GH_BIN") or "gh"
    out = subprocess.run([gh, "pr", "view", str(number), "--json", "body,headRefOid"],
                         check=True, capture_output=True, text=True).stdout
    pr = json.loads(out)
    return pr.get("body") or "", pr["headRefOid"]


def main(argv=None):
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n")[0])
    ap.add_argument("--body-file", help="PR description file (default: $PR_BODY)")
    ap.add_argument("--head", help="PR head SHA, 40 hex (default: $HEAD_SHA)")
    ap.add_argument("--pr", type=int, help="read body and head of this PR via gh")
    a = ap.parse_args(argv)
    try:
        if a.pr:
            body, head = from_gh(a.pr)
        else:
            body = open(a.body_file, encoding="utf-8").read() if a.body_file else os.environ.get("PR_BODY", "")
            head = a.head or os.environ.get("HEAD_SHA", "")
        errors = check(body, head)
    except (ValueError, OSError, subprocess.CalledProcessError, KeyError, json.JSONDecodeError) as e:
        print("check_pr_ci_claim: %s" % e, file=sys.stderr)
        return 2
    for e in errors:
        print("::error::" + e)
    if not errors:
        print("Twierdzenia o CI w opisie PR: OK (brak albo z SHA głowy %s)." % head.strip()[:7])
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
