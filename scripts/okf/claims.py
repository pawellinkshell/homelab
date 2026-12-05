#!/usr/bin/env python3
"""claims: OKF card facts backed by a hash of the code that proves them (HOM-455).

A fact in a card body carries a footnote reference `[^c-<id>]`. The card's frontmatter
`sources` has an entry with the same id, the evidence as a line range in this repo and a
hash of those lines:

    sources:
      - {id: c-port, resource: "https://github.com/<owner>/homelab/blob/main/deploy/x/compose.yml#L10-L14", x-homelab-sha: "0123456789ab"}

Hash = sha256 over the lines of the range (trailing whitespace stripped, joined by "\\n"),
first 12 hex digits. A `sources` entry without `x-homelab-sha` is not a claim (memory cards
cite issues that way). No footnote definition line is needed; one may follow the body.

States of a claim:
  ok       the lines still hash to x-homelab-sha                         (zgodne)
  moved    the same hash sits at another window of the same length       (przesunięte)
  changed  no window of the file hashes to it: re-check the fact         (do sprawdzenia)
  missing  the evidence file is gone                                     (brak pliku)

    claims.py check [card ...] [--json]   state of every claim (exit 1 when one is not ok)
    claims.py fix [card ...]              rewrite the line range of moved claims
    claims.py pin <card> <id>             store the hash of the current range (after re-checking the fact)
    claims.py verify <card> [--by ACTOR]  all claims ok -> add a verified {by, at} event to the card
                                          and the ledger event factory.okf_card.verified

<card> is a card id (`backup`, `services/paperless`, `platform/policies/x`) or a repo path. No card
given = every card. Structural errors (a footnote without a claim, a claim without a footnote,
a resource that is no line range in this repo) always fail (exit 2).
Run by scripts/checks/check_okf.py; format in .ai/okf-format.md.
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

SHA_KEY = "x-homelab-sha"
SHA_LEN = 12
STATES = ("ok", "moved", "changed", "missing")
STATE_PL = {"ok": "zgodne", "moved": "przesunięte", "changed": "do sprawdzenia", "missing": "brak pliku"}
REF = re.compile(r"\[\^(c-[A-Za-z0-9_-]+)\]")
CLAIM_ID = re.compile(r"^c-[A-Za-z0-9_-]+$")
RESOURCE = re.compile(r"^(?P<repo>.+?)/blob/(?P<ref>[^/]+)/(?P<path>[^#]+)#L(?P<a>\d+)(?:-L(?P<b>\d+))?$")
HEX = re.compile(r"^[0-9a-f]{%d}$" % SHA_LEN)
EVENT = "factory.okf_card.verified"
ACTOR = "claude-code/homelab"
ZDARZENIE = os.environ.get("ZDARZENIE_BIN", os.path.join(ROOT, "scripts", "agent", "zdarzenie"))


def git(*args, root=ROOT):
    return subprocess.run(["git", "-C", root, *args], check=True, capture_output=True,
                          text=True).stdout.strip()


def repo_url(root=ROOT):
    """https URL of origin without .git, or None (no remote: the prefix is not checked)."""
    if os.environ.get("OKF_REPO_URL"):
        return os.environ["OKF_REPO_URL"].rstrip("/")
    try:
        url = git("remote", "get-url", "origin", root=root)
    except (OSError, subprocess.CalledProcessError):
        return None
    m = re.match(r"^git@([^:]+):(.+)$", url)
    if m:
        url = f"https://{m.group(1)}/{m.group(2)}"
    url = re.sub(r"^https://[^@/]+@", "https://", url)  # token in a CI checkout URL
    return re.sub(r"\.git$", "", url.rstrip("/"))


def digest(lines):
    return hashlib.sha256("\n".join(ln.rstrip() for ln in lines).encode()).hexdigest()[:SHA_LEN]


def split_frontmatter(text):
    """(frontmatter lines, index of the closing ---) or (None, None)."""
    lines = text.split("\n")
    if not lines or lines[0].rstrip("\r") != "---" or "---" not in lines[1:]:
        return None, None
    end = lines.index("---", 1)
    return lines, end


def body_refs(lines, start):
    """Claim ids referenced in the body, outside fenced code blocks."""
    refs, fence = set(), False
    for ln in lines[start:]:
        if ln.lstrip().startswith("```"):
            fence = not fence
            continue
        if not fence:
            refs |= set(REF.findall(ln))
    return refs


def parse_resource(res, repo):
    """(path, a, b) of a resource, or an error string."""
    m = RESOURCE.match(str(res or ""))
    if not m:
        return f"resource is no '<repo URL>/blob/main/<path>#L<a>-L<b>': {res}"
    if repo and m.group("repo") != repo:
        return f"resource is not in this repo ({repo}): {res}"
    a, b = int(m.group("a")), int(m.group("b") or m.group("a"))
    if a < 1 or b < a:
        return f"resource has an empty line range: {res}"
    return m.group("path"), a, b


def card_path(card, root=ROOT):
    """Repo path of a card id or path."""
    if card.endswith(".md"):
        return os.path.relpath(os.path.abspath(card), root) if os.path.isabs(card) else card
    if card.startswith("services/"):
        return f".ai/cezar/services/{card[len('services/'):]}/card.md"
    if card.startswith(("platform/decisions/", "platform/policies/")):
        return f".ai/{card}.md"
    return f".ai/okf/{card}.md"


def all_cards(root=ROOT):
    """Repo paths of every card check_okf knows (.ai/okf, memory folders, also under .ai/platform, service cards)."""
    out = []
    d = os.path.join(root, ".ai", "okf")
    for sub in ("", "decisions", "policies"):
        sd = os.path.join(d, sub)
        for n in sorted(os.listdir(sd)) if os.path.isdir(sd) else []:
            if n.endswith(".md") and n not in ("index.md", "log.md"):
                out.append(os.path.join(".ai/okf", sub, n) if sub else f".ai/okf/{n}")
    for sub in ("decisions", "policies"):
        sd = os.path.join(root, ".ai", "platform", sub)
        for n in sorted(os.listdir(sd)) if os.path.isdir(sd) else []:
            if n.endswith(".md") and n not in ("index.md", "log.md"):
                out.append(f".ai/platform/{sub}/{n}")
    sd = os.path.join(root, ".ai", "cezar", "services")
    for s in sorted(os.listdir(sd)) if os.path.isdir(sd) else []:
        if os.path.exists(os.path.join(sd, s, "card.md")):
            out.append(f".ai/cezar/services/{s}/card.md")
    return out


def read_claims(path, root=ROOT, repo=None):
    """Return (claims, errors). A claim: {id, resource, sha, path, a, b}."""
    full = os.path.join(root, path)
    with open(full, encoding="utf-8") as f:
        text = f.read()
    lines, end = split_frontmatter(text)
    if lines is None:
        return [], []
    try:
        fm = miniyaml.loads("\n".join(lines[1:end])) or {}
    except ValueError as e:
        return [], [f"{path}: frontmatter does not parse: {e}"]
    sources = fm.get("sources") if isinstance(fm, dict) else None
    claims, errors, seen = [], [], set()
    for i, s in enumerate(sources if isinstance(sources, list) else []):
        if not isinstance(s, dict) or SHA_KEY not in s:
            continue
        cid, sha = str(s.get("id") or ""), str(s.get(SHA_KEY) or "")
        where = f"{path}: sources[{i}] {cid or '?'}"
        if not CLAIM_ID.match(cid):
            errors.append(f"{where}: a claim id is c-<name>")
            continue
        if cid in seen:
            errors.append(f"{where}: duplicate claim id")
            continue
        seen.add(cid)
        if not HEX.match(sha):
            errors.append(f"{where}: {SHA_KEY} must be {SHA_LEN} lowercase hex digits (quoted): {sha}")
            continue
        r = parse_resource(s.get("resource"), repo)
        if isinstance(r, str):
            errors.append(f"{where}: {r}")
            continue
        claims.append({"id": cid, "resource": s["resource"], "sha": sha, "path": r[0], "a": r[1], "b": r[2]})
    refs = body_refs(lines, end + 1)
    for cid in sorted(refs - seen):
        errors.append(f"{path}: [^{cid}] in the body has no sources entry with {SHA_KEY}")
    for cid in sorted(seen - refs):
        errors.append(f"{path}: claim {cid} has no [^{cid}] in the body")
    return claims, errors


def state(claim, root=ROOT):
    """(state, (a, b) where the evidence is now or None)."""
    full = os.path.join(root, claim["path"])
    if not os.path.isfile(full):
        return "missing", None
    with open(full, encoding="utf-8", errors="replace") as f:
        lines = f.read().split("\n")
    a, b = claim["a"], claim["b"]
    n = b - a + 1
    if b <= len(lines) and digest(lines[a - 1:b]) == claim["sha"]:
        return "ok", (a, b)
    hits = [s for s in range(len(lines) - n + 1) if digest(lines[s:s + n]) == claim["sha"]]
    if hits:
        s = min(hits, key=lambda s: abs(s + 1 - a))
        return "moved", (s + 1, s + n)
    return "changed", None


def check_card(path, root=ROOT, repo=None):
    """Return (results, errors); a result = claim + state + now."""
    claims, errors = read_claims(path, root, repo)
    out = []
    for c in claims:
        st, now = state(c, root)
        out.append(dict(c, card=path, state=st, now=now))
    return out, errors


def check(paths, root=ROOT, repo=None):
    results, errors = [], []
    for p in paths:
        r, e = check_card(p, root, repo)
        results += r
        errors += e
    return results, errors


def describe(r):
    msg = f"{r['card']}: {r['id']} {r['state']} ({STATE_PL[r['state']]}) {r['path']}#L{r['a']}-L{r['b']}"
    if r["state"] == "moved":
        msg += f" -> L{r['now'][0]}-L{r['now'][1]} (claims.py fix)"
    elif r["state"] == "changed":
        msg += f": code changed, re-check the fact, then claims.py pin {r['card']} {r['id']}"
    elif r["state"] == "missing":
        msg += ": file gone, point the claim at the new evidence (edit resource, then pin)"
    return msg


# ---- rewriting the frontmatter (text edits; the cards' layout stays as written) ----

def _entry_span(lines, end, cid):
    """(first, last) line index of the sources entry with id cid inside the frontmatter."""
    pat = re.compile(r"(^|[\s{,])id:\s*[\"']?%s[\"']?\s*($|[,}])" % re.escape(cid))
    for i in range(1, end):
        if pat.search(lines[i]):
            first = i
            if lines[i].lstrip().startswith("- ") and "{" in lines[i]:
                return first, first
            item = re.match(r"^(\s*)", lines[i]).group(1)
            j = i + 1
            while j < end and lines[j].startswith(item + " ") and not lines[j].lstrip().startswith("- "):
                j += 1
            return first, j - 1
    return None


def set_fields(text, cid, resource=None, sha=None):
    lines, end = split_frontmatter(text)
    span = _entry_span(lines, end, cid) if lines else None
    if not span:
        raise ValueError(f"no sources entry with id {cid}")
    done = {"resource": resource is None, "sha": sha is None}
    for i in range(span[0], span[1] + 1):
        if resource is not None:
            new, k = re.subn(r"(resource:\s*)(\"[^\"]*\"|'[^']*'|[^,}\s]+)",
                             lambda m: m.group(1) + f'"{resource}"', lines[i], count=1)
            if k:
                lines[i], done["resource"] = new, True
        if sha is not None:
            new, k = re.subn(r"(%s:\s*)(\"[^\"]*\"|'[^']*'|[^,}\s]+)" % re.escape(SHA_KEY),
                             lambda m: m.group(1) + f'"{sha}"', lines[i], count=1)
            if k:
                lines[i], done["sha"] = new, True
    if not all(done.values()):
        raise ValueError(f"sources entry {cid}: resource or {SHA_KEY} not found on its lines")
    return "\n".join(lines)


def with_range(resource, a, b):
    base = resource.split("#", 1)[0]
    return f"{base}#L{a}" if a == b else f"{base}#L{a}-L{b}"


def add_verified(text, by, at):
    """Append {by, at} to `verified` (one-line flow list), or add the key after `generated:`."""
    lines, end = split_frontmatter(text)
    if lines is None or end is None:
        raise ValueError("card has no frontmatter")
    ev = f"{{by: {by}, at: {at}}}"
    for i in range(1, end):
        if re.match(r"^verified:\s*\[.*\]\s*$", lines[i]):
            body = lines[i].rstrip()[:-1].rstrip()
            lines[i] = body + ("" if body.endswith("[") else ", ") + ev + "]"
            return "\n".join(lines)
        if re.match(r"^verified:\s*$", lines[i]):
            j = i + 1
            while j < end and lines[j].startswith((" ", "-")):
                j += 1
            lines.insert(j, f"  - {ev}")
            return "\n".join(lines)
    at_line = next((i + 1 for i in range(1, end) if lines[i].startswith("generated:")), end)
    lines.insert(at_line, f"verified: [{ev}]")
    return "\n".join(lines)


def _write(root, path, text):
    with open(os.path.join(root, path), "w", encoding="utf-8") as f:
        f.write(text)


def _read(root, path):
    with open(os.path.join(root, path), encoding="utf-8") as f:
        return f.read()


def fix(paths, root=ROOT, repo=None):
    """Rewrite the range of every moved claim. Returns the moved results."""
    results, errors = check(paths, root, repo)
    moved = [r for r in results if r["state"] == "moved"]
    for r in moved:
        text = set_fields(_read(root, r["card"]), r["id"], resource=with_range(r["resource"], *r["now"]))
        _write(root, r["card"], text)
    return moved, errors


def pin(path, cid, root=ROOT, repo=None):
    """Store the hash of the claim's current range. Returns the new hash."""
    claims, errors = read_claims(path, root, repo)
    c = next((c for c in claims if c["id"] == cid), None)
    if not c:
        raise ValueError("; ".join(errors) or f"{path}: no claim {cid}")
    full = os.path.join(root, c["path"])
    if not os.path.isfile(full):
        raise ValueError(f"{path}: {cid}: evidence file is gone: {c['path']}")
    with open(full, encoding="utf-8", errors="replace") as f:
        lines = f.read().split("\n")
    if c["b"] > len(lines):
        raise ValueError(f"{path}: {cid}: range L{c['a']}-L{c['b']} is past the end of {c['path']}")
    sha = digest(lines[c["a"] - 1:c["b"]])
    _write(root, path, set_fields(_read(root, path), cid, sha=sha))
    return sha


def ledger(card, claims, sha):
    """One factory.okf_card.verified event; a ledger error only warns."""
    data = {"card": card, "claims": claims, "sha": sha}
    cmd = [sys.executable, ZDARZENIE, "dodaj", EVENT, "--source", "claims",
           "--data", json.dumps(data, ensure_ascii=False)]
    if os.environ.get("CLAUDE_CODE_SESSION_ID"):
        cmd += ["--session", os.environ["CLAUDE_CODE_SESSION_ID"]]
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=15)
        err = r.stderr.strip() if r.returncode else ""
    except (OSError, subprocess.SubprocessError) as e:
        err = str(e)
    if err:
        print(f"claims: WARN ledger {EVENT}: {err[:200]}", file=sys.stderr)
    return not err


def verify(path, by=ACTOR, root=ROOT, repo=None, now=None):
    """Add a verified event when every claim of the card is ok. Returns (ok, results, errors)."""
    results, errors = check_card(path, root, repo)
    if errors or any(r["state"] != "ok" for r in results):
        return False, results, errors
    at = (now or dt.datetime.now(dt.timezone.utc)).strftime("%Y-%m-%dT%H:%M:%SZ")
    _write(root, path, add_verified(_read(root, path), by, at))
    try:
        head = git("rev-parse", "--short=12", "HEAD", root=root)
    except (OSError, subprocess.CalledProcessError):
        head = None
    ledger(path, len(results), head)
    return True, results, errors


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("check")
    p.add_argument("cards", nargs="*")
    p.add_argument("--json", action="store_true")
    p = sub.add_parser("fix")
    p.add_argument("cards", nargs="*")
    p = sub.add_parser("pin")
    p.add_argument("card")
    p.add_argument("id")
    p = sub.add_parser("verify")
    p.add_argument("card")
    p.add_argument("--by", default=ACTOR)
    a = ap.parse_args(argv)
    repo = repo_url()
    if a.cmd in ("check", "fix"):
        paths = [card_path(c) for c in a.cards] or all_cards()
    else:
        paths = [card_path(a.card)]
    missing = [p for p in paths if not os.path.isfile(os.path.join(ROOT, p))]
    if missing:
        print("claims: no such card: " + ", ".join(missing), file=sys.stderr)
        return 2
    if a.cmd == "check":
        results, errors = check(paths, repo=repo)
        if a.json:
            print(json.dumps({"claims": [{k: r[k] for k in ("card", "id", "state", "path", "a", "b", "now")}
                                         for r in results], "errors": errors}, indent=2))
        else:
            for r in results:
                print(describe(r))
            for e in errors:
                print("FAIL " + e)
            print(f"{len(results)} claims: " + ", ".join(
                f"{s} {sum(r['state'] == s for r in results)}" for s in STATES))
        return 2 if errors else (1 if any(r["state"] != "ok" for r in results) else 0)
    if a.cmd == "fix":
        moved, errors = fix(paths, repo=repo)
        for r in moved:
            print(f"{r['card']}: {r['id']} L{r['a']}-L{r['b']} -> L{r['now'][0]}-L{r['now'][1]}")
        for e in errors:
            print("FAIL " + e)
        print(f"{len(moved)} moved claims fixed")
        return 2 if errors else 0
    if a.cmd == "pin":
        try:
            sha = pin(paths[0], a.id, repo=repo)
        except ValueError as e:
            print("claims: " + str(e), file=sys.stderr)
            return 2
        print(f"{paths[0]}: {a.id} pinned {sha}")
        return 0
    ok, results, errors = verify(paths[0], by=a.by, repo=repo)
    if not ok:
        for r in results:
            if r["state"] != "ok":
                print(describe(r))
        for e in errors:
            print("FAIL " + e)
        print(f"{paths[0]}: not verified (every claim must be ok)")
        return 1
    print(f"{paths[0]}: verified by {a.by}, {len(results)} claims ok")
    return 0


if __name__ == "__main__":
    sys.exit(main())
