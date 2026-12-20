#!/usr/bin/env python3
"""Verifiability Matrix (HOM-394): change type -> oracles, from .ai/verifiability-matrix.json.

Used by run_checks.py (which oracles to run for the changed files) and pr-review (the review
rows of the changed types become V rows). Stdlib only.

    python3 .ai/platform/engine/checks/kod/matrix.py [--json] [PATH ...]   # types and oracles for these paths
    python3 .ai/platform/engine/checks/kod/matrix.py --validate            # exit 1 when the matrix is malformed
"""
import argparse
import fnmatch
import glob
import json
import os
import re
import sys
from pathlib import Path

# the repo root from the old or the new folder (HOM-1809)
ROOT = str(next((p for p in Path(__file__).resolve().parents if (p / ".ai").is_dir()), Path(__file__).resolve().parents[2]))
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


GENERIC = {"any", "script", "app-stack", "class-c", "removed"}  # no module tests (HOM-1115; app-stack: shared stack-path-tests only)
AGENTS = (".ai/modules/*/agent/agent.yaml", ".ai/platform/engine/*/agent/agent.yaml",  # HOM-1794
          ".ai/infra/compute/*/agent/agent.yaml", ".ai/platform/services/*/agent/agent.yaml")


def _modules():
    """{module: write_paths} from the module and platform-service agent.yaml files (HOM-1115)."""
    okf = [os.path.join(ROOT, d) for d in (".ai/platform/engine/okf/kod", "scripts/okf")]  # HOM-1809
    sys.path[:0] = [d for d in okf if d not in sys.path]
    import miniyaml  # the YAML subset of the cards, as check_okf.py reads them
    out = {}
    for pattern in AGENTS:
        for p in sorted(glob.glob(os.path.join(ROOT, pattern))):
            data = miniyaml.load(p) or {}
            out.setdefault(data.get("service") or p.split(os.sep)[-3], data.get("write_paths") or [])
    return out


def _owns(write_path, path):
    if write_path.endswith("/**"):
        return path.startswith(write_path[:-2])
    return fnmatch.fnmatchcase(path, write_path)


def _tests_oracle(run):
    return {"kind": "behavioral", "stage": "checks", "run": run, "what": "tests of the touched stack or module"}


KOD_ROOTS = ("modules", "platform/engine", "platform/services", "infra/updates", "infra/compute")  # KORZENIE (HOM-1670)
_STACK = re.compile(r"^(?:deploy/([^/]+)|\.ai/(?:%s)/([^/]+)/kod)/." % "|".join(KOD_ROOTS))  # stosy.stos_z_sciezki


def stack_of(path):
    """Stack of a path under deploy/<x>/ or .ai/<root>/<x>/kod/ (HOM-1254, HOM-1670), else None."""
    m = _STACK.match(path)
    return (m.group(1) or m.group(2)) if m else None


def expand(m, changed=()):
    """A copy of the matrix with an oracle per stack and module that has tests (`stos:<x>` runs
    deploy/<x>/**/test_*.py, `modul:<m>` the tests under every `/**` write path of agent.yaml <m>;
    all: true takes them too) and types for the changed paths (HOM-1115): `modul: <m> ← <path>`,
    `stos: <x> ← <path>` (a deploy/<x>/ path no module owns), and `nieprzypisany ← <path>` with
    all: true for a non-doc path that only generic types match. The new types match any path."""
    m = dict(m, oracles=dict(m["oracles"]), types=list(m["types"]), expanded=True)
    modules = _modules()
    # glob, not listdir: a tree without deploy/ has no stacks there (HOM-1783)
    stacks = {os.path.basename(os.path.normpath(p)) for p in glob.glob(os.path.join(ROOT, "deploy", "*", ""))}
    stacks |= {os.path.basename(os.path.dirname(os.path.normpath(p)))
               for r in KOD_ROOTS for p in glob.glob(os.path.join(ROOT, ".ai", r, "*", "kod", ""))}
    oracles = {"stos:" + s: _tests_oracle(["deploy/%s/**/test_*.py" % s]
                                          + [".ai/%s/%s/kod/**/test_*.py" % (r, s) for r in KOD_ROOTS])
               for s in sorted(stacks)}
    oracles.update({"modul:" + n: _tests_oracle([w + "/test_*.py" for w in wp if w.endswith("/**")])
                    for n, wp in modules.items()})
    oracles = {oid: o for oid, o in oracles.items() if o["run"] and resolve(o)}
    m["oracles"].update(oracles)
    hand = types_for(m, changed)
    added = []
    loose = unmapped_tests(m)
    if loose:  # coordinator 12-06: a test no module owns runs on every PR until it is mapped
        m["oracles"]["nieprzypisane-testy"] = _tests_oracle(loose)
        added.append(("nieprzypisane-testy", {"behavioral": ["nieprzypisane-testy"]}))
    for p in changed:
        mods = [n for n, wp in modules.items() if any(_owns(w, p) for w in wp)]
        added += [("modul: %s ← %s" % (n, p), {"behavioral": ["modul:" + n]})
                  for n in mods if "modul:" + n in oracles]
        stack = stack_of(p)
        if stack and not mods and "stos:" + stack in oracles:
            added.append(("stos: %s ← %s" % (stack, p), {"behavioral": ["stos:" + stack]}))
        own = {t["id"] for t in types_for({"types": hand}, [p])}
        is_doc = p.startswith("docs/") or p.endswith(".md")
        if not (is_doc or stack or mods or own - GENERIC):
            added.append(("nieprzypisany ← " + p, {"all": True}))
    m["types"] += [dict(t, id=tid, paths=["*"]) for tid, t in added]
    return m


def unmapped_tests(m):
    """test_*.py files (outside dot folders) that no stage-`checks` oracle of `m` runs (HOM-1115)."""
    covered = {p for o in m["oracles"].values() if o.get("stage") == "checks" for p in resolve(o)}
    return [p for p in resolve({"run": ["**/test_*.py"]}) if p not in covered]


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
            loose = expand(m)["oracles"].get("nieprzypisane-testy", {}).get("run") or ()
            if loose:
                print("INFO unmapped tests, run on every PR until a module owns them: " + ", ".join(loose))
        return 1 if errs else 0
    m = expand(m, a.paths)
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
