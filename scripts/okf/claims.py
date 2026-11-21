#!/usr/bin/env python3
"""claims: OKF card facts backed by a hash of the code that proves them (HOM-455).

A fact in a card body carries a footnote `[^c-<id>]`. The card's `sources` (OKF v0.3
§5.1) has an entry with the same id, a GitHub URL with a line range and the hash of
those lines:

    sources:
      - {id: c-immich-pin, resource: "https://github.com/pawellinkshell/homelab/blob/main/deploy/immich/docker-compose.yml#L12-L14", x-homelab-sha: "a1b2c3d4e5f6"}

Hash = first 12 hex of sha256 over the evidence lines, trailing whitespace stripped,
joined by "\\n". A source is a claim when its id starts with `c-`; it then needs
`x-homelab-sha` (and the reverse). Memory cards keep their other `sources` as they are.

States per claim:
    ok       the lines still hash to x-homelab-sha
    moved    the same hash sits at another range of the same file (`fix` rewrites it)
    stale    the code under the evidence changed: re-check the fact, then `pin`
    missing  the file or the line range is gone

    claims.py check [CARD ...] [--json]   # every claim of the cards (default: all cards)
    claims.py fix [CARD ...]              # rewrite the range of moved claims
    claims.py pin CARD ID                 # store the current hash after checking the fact
    claims.py verify CARD [--by ACTOR]    # all claims ok: add a verified event to the card
                                          # and factory.okf_card.verified to the ledger

CARD is a repo path (.ai/okf/immich.md) or a card id (immich, services/paperless).
Exit codes: 0 ok, 1 a claim is not ok or a card has claim errors, 2 bad usage.
No network, no third-party modules.
"""
import argparse
import datetime as dt
import hashlib
import json
import os
import re
import subprocess
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import miniyaml  # noqa: E402

REPO_URL = "https://github.com/pawellinkshell/homelab"
RESOURCE = re.compile(r"^" + re.escape(REPO_URL) + r"/blob/[^/]+/(?P<path>[^#]+)#L(?P<a>\d+)(?:-L(?P<b>\d+))?$")
FOOTNOTE = re.compile(r"\[\^(c-[A-Za-z0-9_.-]+)\]")
HASH_KEY = "x-homelab-sha"
HASH_LEN = 12
PREFIX = "c-"
STATES = ("ok", "moved", "stale", "missing")
ACTOR = "claude-code/homelab"
EVENT = "factory.okf_card.verified"
ZDARZENIE = os.path.join(ROOT, "scripts", "agent", "zdarzenie")


def digest(lines):
    text = "\n".join(line.rstrip() for line in lines)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:HASH_LEN]


def split(text):
    """(frontmatter lines, index of the closing --- line) or (None, None)."""
    lines = text.split("\n")
    if not lines or lines[0].rstrip("\r") != "---" or "---" not in lines[1:]:
        return None, None
    end = lines.index("---", 1)
    return lines, end


def body_footnotes(body):
    """Footnote ids used in the body, outside code blocks and code spans."""
    found, in_code = [], False
    for line in body.split("\n"):
        if line.lstrip().startswith("```"):
            in_code = not in_code
            continue
        if not in_code:
            found += FOOTNOTE.findall(re.sub(r"`[^`]*`", "", line))
    return found


def card_path(arg, root=ROOT):
    """Repo path of a card argument (a path, or an id like immich or services/paperless)."""
    if arg.endswith(".md"):
        return os.path.relpath(os.path.abspath(arg), root) if os.path.isabs(arg) else arg
    if arg.startswith("services/"):
        return f".ai/cezar/services/{arg[len('services/'):]}/card.md"
    return f".ai/okf/{arg}.md"


def all_cards(root=ROOT):
    out = []
    base = os.path.join(root, ".ai", "okf")
    for sub in ("", "decisions", "policies"):
        d = os.path.join(base, sub)
        for name in sorted(os.listdir(d)) if os.path.isdir(d) else []:
            if name.endswith(".md") and name not in ("index.md", "log.md"):
                out.append(os.path.join(".ai/okf", sub, name) if sub else f".ai/okf/{name}")
    sdir = os.path.join(root, ".ai", "cezar", "services")
    for s in sorted(os.listdir(sdir)) if os.path.isdir(sdir) else []:
        if os.path.exists(os.path.join(sdir, s, "card.md")):
            out.append(f".ai/cezar/services/{s}/card.md")
    return out


def parse(card, root=ROOT):
    """Return (claims, errors). A claim: {id, resource, path, a, b, sha}."""
    with open(os.path.join(root, card), encoding="utf-8") as f:
        text = f.read()
    lines, end = split(text)
    if lines is None:
        return [], []
    try:
        fm = miniyaml.loads("\n".join(lines[1:end])) or {}
    except ValueError:
        return [], []  # check_okf reports the parse error
    sources = fm.get("sources") if isinstance(fm, dict) else None
    claims, errors, sids = [], [], set()
    for i, src in enumerate(sources if isinstance(sources, list) else []):
        if not isinstance(src, dict):
            continue
        sid, sha = str(src.get("id") or ""), src.get(HASH_KEY)
        if not sid.startswith(PREFIX) and sha is None:
            continue
        where = f"{card}: sources[{i}] {sid or '?'}"
        sids.add(sid)
        if not sid.startswith(PREFIX):
            errors.append(f"{where}: a source with {HASH_KEY} is a claim; its id starts with {PREFIX}")
            continue
        if not sha or not re.fullmatch(r"[0-9a-f]{%d}" % HASH_LEN, str(sha)):
            errors.append(f"{where}: a claim needs {HASH_KEY}: \"<{HASH_LEN} hex>\" (claims.py pin)")
            continue
        m = RESOURCE.match(str(src.get("resource") or ""))
        if not m:
            errors.append(f"{where}: resource must be {REPO_URL}/blob/main/<path>#L<a>[-L<b>]: "
                          f"{src.get('resource')}")
            continue
        a, b = int(m.group("a")), int(m.group("b") or m.group("a"))
        if a < 1 or b < a:
            errors.append(f"{where}: bad line range L{a}-L{b}")
            continue
        claims.append({"id": sid, "resource": str(src["resource"]), "path": m.group("path"),
                       "a": a, "b": b, "sha": str(sha)})
    used = body_footnotes("\n".join(lines[end + 1:]))
    for fid in sorted(set(used)):
        if fid not in sids:
            errors.append(f"{card}: footnote [^{fid}] has no sources entry with id {fid} and {HASH_KEY}")
    for c in claims:
        if c["id"] not in used:
            errors.append(f"{card}: claim {c['id']} is not cited in the body (add [^{c['id']}] to the fact)")
    return claims, errors


def state(claim, root=ROOT):
    """(state, new range (a, b) for moved, else None)."""
    path = os.path.join(root, claim["path"])
    if not os.path.isfile(path):
        return "missing", None
    with open(path, encoding="utf-8", errors="replace") as f:
        lines = f.read().split("\n")
    a, b = claim["a"], claim["b"]
    if b > len(lines):
        return "missing", None
    if digest(lines[a - 1:b]) == claim["sha"]:
        return "ok", None
    n = b - a + 1
    for start in range(len(lines) - n + 1):
        if start + 1 != a and digest(lines[start:start + n]) == claim["sha"]:
            return "moved", (start + 1, start + n)
    return "stale", None


def check(cards, root=ROOT):
    """[{card, id, path, range, state, moved_to}], [structural errors]."""
    results, errors = [], []
    for card in cards:
        claims, errs = parse(card, root)
        errors += errs
        for c in claims:
            st, new = state(c, root)
            results.append({"card": card, "id": c["id"], "path": c["path"],
                            "range": f"L{c['a']}-L{c['b']}", "state": st,
                            "moved_to": f"L{new[0]}-L{new[1]}" if new else None})
    return results, errors


def describe(r):
    msg = {"ok": "ok",
           "moved": f"moved to {r['moved_to']} (claims.py fix {r['card']})",
           "stale": f"code changed under the evidence: re-check the fact, then claims.py pin {r['card']} {r['id']}",
           "missing": "evidence file or line range is gone: fix the source or drop the claim"}[r["state"]]
    return f"{r['card']}: claim {r['id']} ({r['path']}#{r['range']}): {msg}"


def okf_findings(cards, changed, renovate=False, root=ROOT):
    """For check_okf (HOM-455): (errors, warnings). Structural claim errors always fail.
    A stale or missing claim fails when the change touches its evidence file or its card
    (never for Renovate); otherwise, and for a moved claim, it warns."""
    results, errors = check(cards, root)
    warnings = []
    touched = set(changed)
    for r in results:
        if r["state"] == "ok":
            continue
        hit = r["path"] in touched or r["card"] in touched
        if r["state"] in ("stale", "missing") and hit and not renovate:
            errors.append(describe(r))
        else:
            warnings.append(describe(r))
    return errors, warnings


def rewrite(card, cid, old, new, root=ROOT):
    """Replace `old` with `new` in the frontmatter entry of claim `cid`."""
    full = os.path.join(root, card)
    with open(full, encoding="utf-8") as f:
        text = f.read()
    lines, end = split(text)
    idre = re.compile(r"\bid:\s*[\"']?" + re.escape(cid) + r"[\"']?(?=[\s,}]|$)")
    start = next((i for i in range(1, end) if idre.search(lines[i])), None)
    if start is None:
        raise ValueError(f"{card}: no sources entry {cid}")
    for i in range(start, end):
        if i > start and re.match(r"\s*-\s", lines[i]):
            break
        if old in lines[i]:
            lines[i] = lines[i].replace(old, new, 1)
            with open(full, "w", encoding="utf-8") as f:
                f.write("\n".join(lines))
            return
    raise ValueError(f"{card}: {old!r} not found in the entry of {cid}")


def cmd_check(args):
    results, errors = check([card_path(c) for c in args.cards] or all_cards(ROOT), ROOT)
    if args.json:
        print(json.dumps({"claims": results, "errors": errors}, ensure_ascii=False, indent=1))
    else:
        for e in errors:
            print("FAIL " + e)
        for r in results:
            print(("OK   " if r["state"] == "ok" else "FAIL ") + describe(r))
        counts = {s: sum(r["state"] == s for r in results) for s in STATES}
        print(f"{len(results)} claims: " + ", ".join(f"{k} {v}" for k, v in counts.items()))
    return 1 if errors or any(r["state"] != "ok" for r in results) else 0


def cmd_fix(args):
    cards = [card_path(c) for c in args.cards] or all_cards(ROOT)
    fixed = 0
    for card in cards:
        for c in parse(card, ROOT)[0]:
            st, new = state(c, ROOT)
            if st != "moved":
                continue
            rng = f"L{new[0]}" + (f"-L{new[1]}" if new[1] != new[0] else "")
            rewrite(card, c["id"], c["resource"], c["resource"].split("#")[0] + "#" + rng, ROOT)
            print(f"{card}: claim {c['id']}: L{c['a']}-L{c['b']} -> {rng}")
            fixed += 1
    print(f"{fixed} moved claims fixed")
    return 0


def cmd_pin(args):
    card = card_path(args.card)
    claim = next((c for c in parse(card, ROOT)[0] if c["id"] == args.id), None)
    if claim is None:
        print(f"claims: {card} has no claim {args.id}", file=sys.stderr)
        return 2
    path = os.path.join(ROOT, claim["path"])
    if not os.path.isfile(path):
        print(f"claims: {claim['path']} does not exist", file=sys.stderr)
        return 1
    with open(path, encoding="utf-8", errors="replace") as f:
        lines = f.read().split("\n")
    if claim["b"] > len(lines):
        print(f"claims: {claim['path']} has {len(lines)} lines, claim needs L{claim['b']}", file=sys.stderr)
        return 1
    sha = digest(lines[claim["a"] - 1:claim["b"]])
    if sha != claim["sha"]:
        rewrite(card, claim["id"], claim["sha"], sha, ROOT)
    print(f"{card}: claim {claim['id']} pinned at {sha}")
    return 0


def add_verified(card, by, at, root=ROOT):
    full = os.path.join(root, card)
    with open(full, encoding="utf-8") as f:
        text = f.read()
    lines, end = split(text)
    event = f"{{by: {by}, at: {at}}}"
    idx = next((i for i in range(1, end) if lines[i].startswith("verified:")), None)
    if idx is None:
        lines.insert(end, f"verified: [{event}]")
    elif lines[idx].rstrip().endswith("]"):
        head = lines[idx].rstrip()[:-1].rstrip()
        lines[idx] = head + (", " if not head.endswith("[") else "") + event + "]"
    else:
        j = idx + 1
        while j < end and re.match(r"\s+-\s", lines[j]):
            j += 1
        lines.insert(j, f"  - {event}")
    with open(full, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))


def head_sha():
    try:
        return subprocess.run(["git", "-C", ROOT, "rev-parse", "--short=12", "HEAD"], check=True,
                              capture_output=True, text=True).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return None


def ledger(card, n):
    """One factory.okf_card.verified event; a ledger error only warns."""
    data = {"card": card, "claims": n, "sha": head_sha()}
    cmd = [sys.executable, ZDARZENIE, "dodaj", EVENT, "--source", "claims",
           "--data", json.dumps(data, ensure_ascii=False)]
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=15)
        err = r.stderr.strip() if r.returncode else ""
    except (OSError, subprocess.SubprocessError) as e:
        err = str(e)
    if err:
        print(f"claims: ledger {EVENT}: {err[:200]}", file=sys.stderr)


def cmd_verify(args):
    card = card_path(args.card)
    results, errors = check([card], ROOT)
    bad = errors + [describe(r) for r in results if r["state"] != "ok"]
    if bad:
        for b in bad:
            print("FAIL " + b)
        print(f"claims: {card} not verified: fix the claims first", file=sys.stderr)
        return 1
    at = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    add_verified(card, args.by, at, ROOT)
    ledger(card, len(results))
    print(f"{card}: verified by {args.by} at {at} ({len(results)} claims ok)")
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("check")
    p.add_argument("cards", nargs="*")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_check)
    p = sub.add_parser("fix")
    p.add_argument("cards", nargs="*")
    p.set_defaults(func=cmd_fix)
    p = sub.add_parser("pin")
    p.add_argument("card")
    p.add_argument("id")
    p.set_defaults(func=cmd_pin)
    p = sub.add_parser("verify")
    p.add_argument("card")
    p.add_argument("--by", default=ACTOR)
    p.set_defaults(func=cmd_verify)
    args = ap.parse_args(argv)
    try:
        return args.func(args)
    except ValueError as e:
        print(f"claims: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
