#!/usr/bin/env python3
"""Check the OKF knowledge cards in .ai/okf/ (OKF v0.2, HOM-185).

Errors:
- a card without frontmatter or without a required key (type, description,
  code_refs, docs, updated, stale_after), or over 60 lines,
- a card missing from index.md, or an index link to a missing card,
- a code_refs entry that matches no tracked file,
- a changed file (vs --base) inside a card's code_refs while that card did not
  change, unless a commit in the range carries "OKF-unchanged: <id>" (or "all"),
- a card past stale_after that the change touches (the card or its code_refs).
Warnings: stale_after within 14 days, or past it on cards the change does not touch.

No network, no third-party modules: the frontmatter is the flat subset of YAML
the cards use (key: value, key: [a, b]).
"""
import argparse
import datetime as dt
import fnmatch
import os
import re
import subprocess
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
CARDS_DIR = ".ai/okf"
RESERVED = ("index.md", "log.md")
REQUIRED = ("type", "description", "code_refs", "docs", "updated", "stale_after")
MAX_LINES = 60
WARN_DAYS = 14
WAIVER = re.compile(r"^OKF-unchanged:\s*(.+)$", re.M)


def git(*args):
    return subprocess.run(["git", "-C", ROOT, *args], check=True, capture_output=True, text=True).stdout


def parse_value(raw):
    raw = raw.strip()
    if raw.startswith("[") and raw.endswith("]"):
        return [x.strip() for x in raw[1:-1].split(",") if x.strip()]
    return raw


def parse_card(text):
    """Return (frontmatter dict or None, error or None)."""
    lines = text.split("\n")
    if not lines or lines[0] != "---" or "---" not in lines[1:]:
        return None, "no frontmatter block (--- ... ---)"
    end = lines.index("---", 1)
    fm = {}
    for line in lines[1:end]:
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        if ":" not in line or line.startswith(" "):
            return None, f"unparsed frontmatter line: {line!r}"
        key, val = line.split(":", 1)
        fm[key.strip()] = parse_value(val)
    return fm, None


def parse_instant(value):
    v = value.strip()
    if v.endswith("Z"):
        v = v[:-1] + "+00:00"
    try:
        t = dt.datetime.fromisoformat(v)
    except ValueError:
        return None
    return t if t.tzinfo else t.replace(tzinfo=dt.timezone.utc)


def matches(path, pattern):
    return path == pattern or fnmatch.fnmatchcase(path, pattern)


def load_cards(root=ROOT):
    """Return {id: (frontmatter or None, line count, error or None)}."""
    cards = {}
    d = os.path.join(root, CARDS_DIR)
    for name in sorted(os.listdir(d)):
        if not name.endswith(".md") or name in RESERVED:
            continue
        with open(os.path.join(d, name), encoding="utf-8") as f:
            text = f.read()
        fm, err = parse_card(text)
        cards[name[:-3]] = (fm, len(text.rstrip("\n").split("\n")), err)
    return cards


def index_links(root=ROOT):
    path = os.path.join(root, CARDS_DIR, "index.md")
    if not os.path.exists(path):
        return None
    with open(path, encoding="utf-8") as f:
        return re.findall(r"\]\(([^)/]+)\.md\)", f.read())


def validate(cards, links, tracked):
    errors = []
    if links is None:
        errors.append(f"{CARDS_DIR}/index.md is missing")
        links = []
    for cid, (fm, n, err) in cards.items():
        where = f"{CARDS_DIR}/{cid}.md"
        if err:
            errors.append(f"{where}: {err}")
            continue
        missing = [k for k in REQUIRED if not fm.get(k)]
        if missing:
            errors.append(f"{where}: missing frontmatter keys: {', '.join(missing)}")
        if fm.get("updated") and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", fm["updated"]):
            # HOM-351: a bare date; the issue list made every PR conflict on this line
            errors.append(f"{where}: updated must be a bare date YYYY-MM-DD "
                          f"(issue IDs live in git log): {fm['updated']}")
        if n > MAX_LINES:
            errors.append(f"{where}: {n} lines, limit {MAX_LINES}: split the card")
        if fm.get("stale_after") and not parse_instant(fm["stale_after"]):
            errors.append(f"{where}: stale_after is not an ISO 8601 instant: {fm['stale_after']}")
        refs = fm.get("code_refs") or []
        if not isinstance(refs, list):
            errors.append(f"{where}: code_refs must be a list")
            refs = []
        for ref in refs:
            if not any(matches(p, ref) for p in tracked):
                errors.append(f"{where}: code_refs entry matches no tracked file: {ref}")
        if cid not in links:
            errors.append(f"{where}: not listed in {CARDS_DIR}/index.md")
    for link in links:
        if link not in cards:
            errors.append(f"{CARDS_DIR}/index.md: link to missing card {link}.md")
    return errors


def owners(path, cards):
    return [cid for cid, (fm, _, _) in cards.items()
            if fm and isinstance(fm.get("code_refs"), list)
            and any(matches(path, r) for r in fm["code_refs"])]


def drift(changed, cards, waived):
    """Errors for changed files whose card did not change. Returns (errors, touched card ids)."""
    errors, touched = [], set()
    changed_cards = {p[len(CARDS_DIR) + 1:-3] for p in changed
                     if p.startswith(CARDS_DIR + "/") and p.endswith(".md")} & set(cards)
    touched |= changed_cards
    stale = {}
    for path in changed:
        for cid in owners(path, cards):
            touched.add(cid)
            if cid in changed_cards or cid in waived or "all" in waived:
                continue
            stale.setdefault(cid, []).append(path)
    for cid, paths in sorted(stale.items()):
        errors.append(f"{CARDS_DIR}/{cid}.md not updated, but its code_refs changed: "
                      f"{', '.join(paths[:5])}{' ...' if len(paths) > 5 else ''} "
                      f"(update the card, or add 'OKF-unchanged: {cid}' to a commit message)")
    return errors, touched


def staleness(cards, touched, now):
    errors, warnings = [], []
    for cid, (fm, _, _) in cards.items():
        t = parse_instant(fm.get("stale_after", "")) if fm else None
        if not t:
            continue
        msg = f"{CARDS_DIR}/{cid}.md: stale_after {fm['stale_after']}"
        if now >= t:
            (errors if cid in touched else warnings).append(
                msg + " has passed: check the card against the code, then move stale_after ahead")
        elif t - now <= dt.timedelta(days=WARN_DAYS):
            warnings.append(msg + f" is within {WARN_DAYS} days")
    return errors, warnings


def changed_since(base):
    mb = git("merge-base", base, "HEAD").strip()
    changed = [p for p in git("diff", "--name-only", mb).splitlines() if p]
    changed += [p for p in git("ls-files", "--others", "--exclude-standard").splitlines() if p]
    msgs = git("log", "--format=%B", f"{mb}..HEAD")
    waived = set()
    for m in WAIVER.findall(msgs):
        waived |= {x.strip() for x in m.split(",") if x.strip()}
    return sorted(set(changed)), waived


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--base", default=os.environ.get("CEZ_BASE") or "main")
    args = ap.parse_args()
    cards = load_cards()
    tracked = git("ls-files").splitlines()
    errors = validate(cards, index_links(), tracked)
    changed, waived = changed_since(args.base)
    if os.environ.get("PR_AUTHOR") == "renovate[bot]":
        changed = []
    d_err, touched = drift(changed, cards, waived)
    s_err, warnings = staleness(cards, touched, dt.datetime.now(dt.timezone.utc))
    errors += d_err + s_err
    for w in warnings:
        print("WARN " + w)
    for e in errors:
        print("FAIL " + e)
    if errors:
        return 1
    print(f"OK   {len(cards)} OKF cards valid; {len(touched)} touched by this change")
    return 0


if __name__ == "__main__":
    sys.exit(main())
