#!/usr/bin/env python3
"""Verifiability Matrix (HOM-394): change type -> oracles, from .ai/verifiability-matrix.json.

Used by run_checks.py (which oracles to run for the changed files) and pr-review (the review
rows of the changed types become V rows). Stdlib only.

    python3 scripts/checks/matrix.py [--json] [PATH ...]   # types and oracles for these paths
    python3 scripts/checks/matrix.py --validate            # exit 1 when the matrix is malformed
"""
import argparse
import fnmatch
import glob
import json
import os
import sys

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
MATRIX = os.path.join(ROOT, ".ai", "verifiability-matrix.json")
KINDS = ("static", "behavioral", "cross")
# advisory (HOM-859): information for the review, run by hand or by a timer, never by run_checks.py
STAGES = ("checks", "advisory", "ci", "review", "deploy")
RUN_STAGES = ("checks", "advisory")  # stages whose oracles name the scripts they run


def load(path=MATRIX, text=None):
    """The matrix as a dict; `text` (e.g. from `git show origin/main:...`) wins over the file."""
    if text is None:
        with open(path, encoding="utf-8") as f:
            text = f.read()
    return json.loads(text)


def validate(m):
    """List of problems (empty = valid)."""
    errs = []
    oracles = m.get("oracles") or {}
    for oid, o in oracles.items():
        if o.get("kind") not in KINDS:
            errs.append("oracle %s: kind must be one of %s" % (oid, ", ".join(KINDS)))
        if o.get("stage") not in STAGES:
            errs.append("oracle %s: stage must be one of %s" % (oid, ", ".join(STAGES)))
        if o.get("stage") in RUN_STAGES and not o.get("builtin"):
            if not o.get("run"):
                errs.append("oracle %s: stage %s needs run globs" % (oid, o["stage"]))
            elif not resolve(o):
                errs.append("oracle %s: run globs match no file: %s" % (oid, o["run"]))
    seen = set()
    for t in m.get("types") or []:
        tid = t.get("id", "?")
        if tid in seen:
            errs.append("type %s: duplicate id" % tid)
        seen.add(tid)
        if not t.get("paths") and not t.get("removed"):
            errs.append("type %s: needs paths or removed: true" % tid)
        for kind in KINDS:
            v = t.get(kind)
            if isinstance(v, dict):
                if kind == "cross" or not str(v.get("none", "")).strip():
                    errs.append("type %s: %s must list oracles%s" % (
                        tid, kind, "" if kind == "cross" else " or give {\"none\": reason}"))
                continue
            if not v:
                errs.append("type %s: no %s oracle (list one, or {\"none\": reason})" % (tid, kind))
                continue
            for oid in v:
                if oid not in oracles:
                    errs.append("type %s: unknown oracle %s" % (tid, oid))
                elif oracles[oid]["kind"] != kind:
                    errs.append("type %s: oracle %s is %s, listed as %s" % (
                        tid, oid, oracles[oid]["kind"], kind))
        if t.get("exclude_keep") and not t.get("exclude"):
            errs.append("type %s: exclude_keep without exclude" % tid)
        if t.get("all") not in (None, True, "static"):
            errs.append("type %s: all must be true or \"static\"" % tid)
        if not isinstance(t.get("review", []), list):
            errs.append("type %s: review must be a list of rows" % tid)
    return errs


def _match(path, globs):
    return any(fnmatch.fnmatchcase(path, g) for g in globs or ())


def types_for(m, changed, removed=()):
    """Types whose paths match a changed file (or `removed: true` when a file was removed),
    in matrix order. `exclude` drops a path from the type; `exclude_keep` keeps it anyway
    (HOM-869: class C policies inside an excluded knowledge root)."""
    out = []
    for t in m["types"]:
        hit = any(_match(p, t.get("paths")) and (not _match(p, t.get("exclude"))
                                                  or _match(p, t.get("exclude_keep")))
                  for p in changed)
        if hit or (t.get("removed") and removed):
            out.append(t)
    return out


def resolve(oracle):
    """Repo paths of the scripts an oracle runs (globs expanded, sorted, no duplicates)."""
    out = []
    for g in oracle.get("run") or ():
        for p in sorted(glob.glob(os.path.join(ROOT, g), recursive=True)):
            rel = os.path.relpath(p, ROOT)
            if rel not in out:
                out.append(rel)
    return out


def oracles_for(m, types, stage=None):
    """[(oracle id, oracle, [type ids])] for the given types, in the matrix's oracle order.
    A type with `all: true` pulls in every oracle of stage `checks`, `all: "static"` every static
    one of stage `checks` (HOM-858: a check or matrix change no longer runs every module's tests)."""
    want = {}
    every = {t["id"]: (KINDS if t["all"] is True else (t["all"],)) for t in types if t.get("all")}
    for t in types:
        for kind in KINDS:
            v = t.get(kind)
            for oid in (v if isinstance(v, list) else ()):
                want.setdefault(oid, []).append(t["id"])
    out = []
    for oid, o in m["oracles"].items():
        if o.get("stage") == "checks":  # deploy-docs is a static builtin: all: "static" keeps it
            by = [tid for tid, kinds in every.items() if o.get("kind") in kinds]
            if by:
                want.setdefault(oid, by)
        if oid in want and (stage is None or o.get("stage") == stage):
            out.append((oid, o, want[oid]))
    return out


def review_rows(types):
    """[(type id, row text)] of the given types, without duplicates."""
    out, seen = [], set()
    for t in types:
        for row in t.get("review") or ():
            if row not in seen:
                seen.add(row)
                out.append((t["id"], row))
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n")[0])
    ap.add_argument("paths", nargs="*")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--validate", action="store_true")
    a = ap.parse_args(argv)
    m = load()
    errs = validate(m)
    if a.validate or errs:
        for e in errs:
            print("FAIL " + e)
        if not errs:
            print("OK   %s: %d types, %d oracles" % (os.path.relpath(MATRIX, ROOT),
                                                      len(m["types"]), len(m["oracles"])))
        return 1 if errs else 0
    types = types_for(m, a.paths)
    ors = oracles_for(m, types)
    if a.json:
        print(json.dumps({"types": [t["id"] for t in types],
                          "oracles": [{"id": i, "kind": o["kind"], "stage": o["stage"], "types": ts}
                                      for i, o, ts in ors],
                          "review": [r for _, r in review_rows(types)]}, ensure_ascii=False, indent=2))
        return 0
    print("types: " + ", ".join(t["id"] for t in types))
    for i, o, ts in ors:
        print("  %-10s %-8s %-22s %s" % (o["kind"], o["stage"], i, o.get("what", "")))
    for tid, r in review_rows(types):
        print("  review   [%s] %s" % (tid, r))
    return 0


if __name__ == "__main__":
    sys.exit(main())
