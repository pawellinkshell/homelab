#!/usr/bin/env python3
"""Commit language check (HOM-342): every non-merge commit of the PR has an English message and HOM-xx.

CLAUDE.md: commit messages are agent-facing, so English; the issue is named in subject or body.
Polish is detected by diacritics and a list of common Polish words. Quoted labels in „…” are
allowed (Polish labels are quoted as they are), as are `code spans` and URLs.

Usage: python3 .ai/platform/engine/checks/kod/check_commits.py [--range BASE..HEAD]
Default range: origin/main..HEAD (main when there is no origin). PR_AUTHOR=renovate[bot] -> skipped.
"""
import argparse
import os
import re
import subprocess
import sys

DIACRITICS = re.compile("[ąćęłńóśźżĄĆĘŁŃÓŚŹŻ]")
# Common Polish words that are not English words; lowercase, whole-word match.
POLISH_WORDS = frozenset("""
dodaj dodano dodane dodany dodana usuń usunięto usunięte naprawa naprawiono napraw poprawka poprawki
poprawiono zmiana zmiany zmieniono wdrożenie wdrożono aktualizacja aktualizacje dokumentacja konfiguracja
kafelek kafelki strona strony usługa usługi błąd błędy plik pliki oraz który która które żeby kiedy tylko
wszystkie wszystkich się nie jest czy ale przez dla jako tego tych jeszcze teraz zamiast sprawdzenie
sprawdzanie testy dopisano opis karta karty właściciel właściciela odnośnik paragony paragon
duplikat duplikaty bez przed oraz może będzie zostaje zostały został
""".split())
HOM = re.compile(r"\bHOM-\d+\b")
QUOTED = re.compile(r"„[^”\n]*”")
CODE = re.compile(r"`[^`\n]*`")
URL = re.compile(r"https?://\S+")
TRAILER = re.compile(r"^(Co-Authored-By|Claude-Session|Signed-off-by):", re.I)
WORD = re.compile(r"[^\W\d_]+", re.U)


def strip_allowed(text):
    """Drop quoted Polish labels, code spans, URLs and trailer lines."""
    text = "\n".join(l for l in text.splitlines() if not TRAILER.match(l))
    for rx in (QUOTED, CODE, URL):
        text = rx.sub(" ", text)
    return text


def polish_hits(text):
    text = strip_allowed(text)
    hits = sorted(set(DIACRITICS.findall(text)))
    hits += sorted({w for w in (m.lower() for m in WORD.findall(text)) if w in POLISH_WORDS})
    return hits


def check_message(subject, body):
    """Return a list of problems for one commit message."""
    problems = []
    hits = polish_hits(subject)
    if hits:
        problems.append("subject is not English (Polish: " + ", ".join(hits[:5]) + ")")
    if not HOM.search(subject) and not HOM.search(body):
        problems.append("no HOM-xx in subject or body")
    body_hits = polish_hits(body)
    if body_hits:
        problems.append("body is not English (Polish: " + ", ".join(body_hits[:5]) + ")")
    return problems


def commits(rng):
    out = subprocess.run(["git", "log", "--no-merges", "--format=%h%x1f%s%x1f%b%x1e", rng],
                         check=True, capture_output=True, text=True).stdout
    for rec in out.split("\x1e"):
        if rec.strip():
            sha, subject, body = (rec.strip("\n").split("\x1f") + ["", ""])[:3]
            yield sha.strip(), subject, body


def default_range():
    base = os.environ.get("HOMELAB_BASE") or "origin/main"
    ok = subprocess.run(["git", "rev-parse", "--verify", "-q", base], capture_output=True).returncode == 0
    return f"{base if ok else 'main'}..HEAD"


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--range", default=None)
    args = ap.parse_args()
    if os.environ.get("PR_AUTHOR") == "renovate[bot]":
        print("OK   Renovate PR: commit language not checked.")
        return 0
    rng = args.range or default_range()
    bad, n = 0, 0
    for sha, subject, body in commits(rng):
        n += 1
        for p in check_message(subject, body):
            bad += 1
            print(f"FAIL {sha} {subject[:70]!r}: {p}")
    if bad:
        print("Commit messages must be English with HOM-xx (CLAUDE.md, Language). Reword without force push: "
              "see OKF card agent-workflow.")
        return 1
    print(f"OK   {n} commit(s) in {rng}: English, HOM-xx present.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
