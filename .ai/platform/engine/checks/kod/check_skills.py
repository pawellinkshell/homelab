#!/usr/bin/env python3
"""Skill linter (HOM-740 A2, decision knowledge/skills/decisions/2026-11-29-reguly-skilli.md).

Errors only, no warnings. For every `.claude/skills/<folder>/SKILL.md` and every module skill
`.ai/modules/<module>/skills/<folder>/SKILL.md` (HOM-1989, named `<module>/<folder>`), the same for an
engine unit `.ai/platform/engine/<unit>/skills/` (HOM-2192):
- frontmatter: the file starts with a `---` block,
- name: `name` equals the folder name,
- description: present and at most 1024 characters,
- length: SKILL.md has at most 500 lines,
- link: relative Markdown links and backticked paths starting `references/`, `scripts/`,
  `assets/` or `../` in SKILL.md and in its reference files resolve next to the file or, for a
  repo path such as `.ai/platform/engine/pr-flow/kod/pr-etykiety`, from the repo root; an `@/` path
  resolves from the module folder (.ai/platform/engine/okf/kod/refs.py); placeholders (`<…>`, `*`) are
  skipped,
- source: a third-party skill is pinned to a commit. A verbatim copy (`SOURCE.md` in the folder)
  names a URL with a 40-hex commit and ships a LICENSE file; an adaptation („Adapted from …”, or a
  link to `../NOTICE-*.md`) has that NOTICE file, and it names the skill and a 40-hex commit,
- returns (R14): the description says what the skill returns („returns”/„zwraca”, one short phrase;
  since HOM-1989 the text below it does not count). A verbatim copy is exempt: its text is not ours
  to change.

Known errors are listed in `skills_znane.json` (`"<skill>:<rule>": "<why/when>"`). An error not in
that list fails, and so does a list entry that no longer occurs (remove it with the fix). The list
only shrinks: a new skill never goes on it.

Run: python3 .ai/platform/engine/checks/kod/check_skills.py (from anywhere).
"""
import glob
import json
import os
import re
import sys
from pathlib import Path

ROOT = str(next((p for p in Path(__file__).resolve().parents if (p / ".ai").is_dir()), Path(__file__).resolve().parents[2]))
sys.path.insert(0, os.path.join(ROOT, ".ai/platform/engine/okf/kod"))
import refs as ref_mod  # noqa: E402

SKILLS = os.path.join(ROOT, ".claude", "skills")
KNOWN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "skills_znane.json")

MAX_DESC = 1024
MAX_LINES = 500
SHA = re.compile(r"\b[0-9a-f]{40}\b")
LINK = re.compile(r"\[[^\]]*\]\(\s*<?([^)\s>]*)>?[^)]*\)")
TICK = re.compile(r"`((?:references|scripts|assets|@)/[^`\s]+|\.\./[^`\s]+)`")
SCHEME = re.compile(r"^[A-Za-z][A-Za-z0-9+.-]*:")
FENCE = re.compile(r"^\s*(```|~~~)")
RETURNS_WORD = re.compile(r"\breturns?\b|\bzwraca\b", re.I)
NOTICE = re.compile(r"\.\./(NOTICE-[\w.-]+\.md)")


def _scalar(v):
    v = v.strip()
    if v.startswith("'") and v.endswith("'") and len(v) >= 2:
        return v[1:-1].replace("''", "'")
    if v.startswith('"') and v.endswith('"') and len(v) >= 2:
        try:
            return json.loads(v)
        except ValueError:
            return v[1:-1]
    return v


def frontmatter(text):
    """Top-level keys of the leading `---` block (plain, quoted, folded or literal values)."""
    lines = text.split("\n")
    if not lines or lines[0].strip() != "---":
        return None
    try:
        end = next(i for i in range(1, len(lines)) if lines[i].strip() == "---")
    except StopIteration:
        return None
    out, key, block, parts = {}, None, None, []

    def flush():
        if key is None:
            return
        if block:
            out[key] = ("\n" if block == "|" else " ").join(p.strip() for p in parts).strip()
        else:
            out[key] = _scalar(" ".join(p.strip() for p in parts))

    for line in lines[1:end]:
        m = re.match(r"^([A-Za-z_][\w-]*):(.*)$", line)
        if m and not line[:1].isspace():
            flush()
            key, rest = m.group(1), m.group(2).strip()
            block = rest[0] if rest[:1] in ("|", ">") else None
            parts = [] if block else [rest]
        elif key is not None and line.strip():
            parts.append(line)
    flush()
    return out


def _md_targets(text):
    """Relative link targets and skill-local backticked paths, outside fenced code."""
    out, fenced = [], False
    for line in text.split("\n"):
        if FENCE.match(line):
            fenced = not fenced
            continue
        if fenced:
            continue
        for t in LINK.findall(re.sub(r"`[^`]*`", "", line)):
            t = t.split("#", 1)[0]
            if t and not SCHEME.match(t):
                out.append(t)
        out += TICK.findall(line)
    return out


def _links(skill_dir, rel, text, repo):
    """A target resolves next to the file, or (a backticked repo path) from the repo root, or
    (`@/…`) from the unit folder."""
    errs = []
    base = os.path.dirname(os.path.join(skill_dir, rel))
    md = os.path.relpath(os.path.join(skill_dir, rel), repo).replace(os.sep, "/")
    for t in _md_targets(text):
        if "<" in t or "*" in t:      # placeholder such as `scripts/<area>/test_<module>.py`
            continue
        if t.startswith(ref_mod.ANCHOR):
            path, err = ref_mod.resolve_anchor(md, t, repo)
            if err or not os.path.exists(os.path.join(repo, path)):
                errs.append(("link", "%s: %s" % (rel, err or "`%s` does not exist (%s)" % (t, path))))
            continue
        bases = (base,) if t.startswith("../") else (base, repo)
        if not any(os.path.exists(os.path.normpath(os.path.join(b, t))) for b in bases):
            errs.append(("link", "%s: `%s` does not exist" % (rel, t)))
    return errs


def lint_skill(skills_dir, name, repo=ROOT):
    d = os.path.join(skills_dir, name)
    text = open(os.path.join(d, "SKILL.md"), encoding="utf-8").read()
    errs = []
    fm = frontmatter(text)
    if fm is None:
        return [("frontmatter", "SKILL.md does not start with a --- frontmatter block")]
    if fm.get("name") != name:
        errs.append(("name", "name %r is not the folder name %r" % (fm.get("name"), name)))
    desc = fm.get("description") or ""
    if not desc:
        errs.append(("description", "no description"))
    elif len(desc) > MAX_DESC:
        errs.append(("description", "description has %d characters, limit %d" % (len(desc), MAX_DESC)))
    n = text.count("\n") + (0 if text.endswith("\n") else 1)
    if n > MAX_LINES:
        errs.append(("length", "SKILL.md has %d lines, limit %d" % (n, MAX_LINES)))
    link_errs = _links(d, "SKILL.md", text, repo)
    for root, _, files in os.walk(os.path.join(d, "references")):
        for f in sorted(files):
            if f.endswith(".md"):
                p = os.path.join(root, f)
                link_errs += _links(d, os.path.relpath(p, d), open(p, encoding="utf-8").read(), repo)
    errs += link_errs
    vendored = os.path.exists(os.path.join(d, "SOURCE.md"))
    if vendored:
        src = open(os.path.join(d, "SOURCE.md"), encoding="utf-8").read()
        lic = [f for f in os.listdir(d) if f.upper().startswith(("LICENSE", "LICENCE"))]
        if not (SHA.search(src) and "https://" in src):
            errs.append(("source", "SOURCE.md needs the source URL with a 40-hex commit"))
        elif not lic:
            errs.append(("source", "verbatim copy without a LICENSE file"))
    notices = NOTICE.findall(text)
    if not vendored and (notices or re.search(r"\badapted from\b", text, re.I)):
        if not notices:
            errs.append(("source", "adapted skill without a link to ../NOTICE-*.md"))
        for nf in notices:
            p = os.path.join(skills_dir, nf)
            if not os.path.exists(p):
                errs.append(("source", "%s does not exist" % nf))
                continue
            body = open(p, encoding="utf-8").read()
            if not SHA.search(body) or not re.search(r"`%s`|\b%s\b" % (re.escape(name), re.escape(name)), body):
                errs.append(("source", "%s must name `%s` and a 40-hex commit" % (nf, name)))
    if desc and not vendored and not RETURNS_WORD.search(desc):
        errs.append(("returns", "the description does not say what the skill returns (R14)"))
    return errs


def lint(skills_dir=SKILLS, repo=ROOT, prefix=""):
    """[(skill, rule, message)] for every folder with a SKILL.md."""
    out = []
    for name in sorted(os.listdir(skills_dir)):
        if os.path.exists(os.path.join(skills_dir, name, "SKILL.md")):
            out += [(prefix + name, code, msg) for code, msg in lint_skill(skills_dir, name, repo)]
    return out


def lint_repo(repo=ROOT):
    """The errors of .claude/skills and of the skills/ of every module (HOM-1989) and engine unit (HOM-2192)."""
    out = lint(os.path.join(repo, ".claude", "skills"), repo)
    for where in (("modules",), ("platform", "engine")):
        for d in sorted(glob.glob(os.path.join(repo, ".ai", *where, "*", "skills"))):
            out += lint(d, repo, os.path.basename(os.path.dirname(d)) + "/")
    return out


def known(path=KNOWN):
    return json.load(open(path, encoding="utf-8")) if os.path.exists(path) else {}


def compare(errs, known_map):
    """(errors not in the known list, known entries that no longer occur)."""
    keys = {"%s:%s" % (s, c) for s, c, _ in errs}
    new = [e for e in errs if "%s:%s" % e[:2] not in known_map]
    stale = sorted(k for k in known_map if k not in keys and not k.startswith("_"))
    return new, stale


def main():
    errs = lint_repo()
    km = known()
    new, stale = compare(errs, km)
    for s, c, msg in errs:
        tag = "known" if "%s:%s" % (s, c) in km else "FAIL "
        print("%s %s [%s]: %s" % (tag, s, c, msg))
    for k in stale:
        print("FAIL  %s is in skills_znane.json but no longer occurs: remove the entry" % k)
    bad = len(new) + len(stale)
    print("skills: %s (%d known)" % ("OK" if not bad else "%d error(s)" % bad, len(errs) - len(new)))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
