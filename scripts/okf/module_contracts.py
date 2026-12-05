#!/usr/bin/env python3
"""Reader and validator of module.yaml, the runner contract of a module or platform service
(HOM-1023). Format: .ai/okf-format.md, „module.yaml: runner contract (T5)”.

It also generates the runners' data files from the contracts (HOM-1027: smoke runner,
HOM-1031: nightly backup).
service_facts.py runs check() on every change; run alone:
  python3 scripts/okf/module_contracts.py          exit 1 when a module.yaml breaks the format
                                                   or a generated file differs
  python3 scripts/okf/module_contracts.py --write  regenerate the generated files

Stdlib only (miniyaml.py).
"""
import argparse
import ast
import json
import os
import re
import sys
import tomllib

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import miniyaml  # noqa: E402

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
OWNER_DIRS = (".ai/modules", ".ai/platform/services")
DEPLOY_REF = re.compile(r"^deploy/([^/*]+)/\*\*$")
POLICY = "deploy/pve-op/policy.toml"
SMOKE_PY = "scripts/smoke/smoke.py"
# The smoke runner's data, committed twice like every file of scripts/smoke (test_smoke_copy.py).
SMOKE_DATA = ("scripts/smoke/moduly.json", "deploy/smoke/moduly.json")
# The nightly backup runner's data (HOM-1031) and the script that defines its named steps:
# `before: a-b` is the bash function before_a_b.
BACKUP_DATA = "deploy/nightly-backup/moduly.json"
BACKUP_SH = "deploy/nightly-backup/immich-pbs-backup"
BEFORE_DEF = re.compile(r"^before_(\w+)\(\)", re.M)
MODES = ("auto", "after-owner-merge", "manual")


def _re(pattern):
    rx = re.compile(pattern)
    return lambda v: isinstance(v, str) and bool(rx.fullmatch(v)) and ".." not in v.split("/")


ANY = lambda v: True  # noqa: E731  (checked by its own call)
TEXT = lambda v: isinstance(v, str) and bool(v.strip())  # noqa: E731
INT = lambda v: type(v) is int and v >= 0  # noqa: E731
PORT = lambda v: type(v) is int and 0 < v < 65536  # noqa: E731
TRUE = lambda v: v is True  # noqa: E731
NAME = _re(r"[A-Za-z0-9_][A-Za-z0-9._@-]*")            # one word, safe in a shell, no option
FOLDER = _re(r"(?!\.(/|$))[A-Za-z0-9_.][A-Za-z0-9._-]*(/[A-Za-z0-9_][A-Za-z0-9._-]*)*")
ABS = _re(r"(/[A-Za-z0-9_][A-Za-z0-9._-]*)+")
URL_PATH = _re(r"/[A-Za-z0-9._/-]*")
CHECKS = {  # kind: (required keys, optional keys) besides name and kind
    "gate": ({"path": FOLDER}, {"body": TEXT, "status": INT}),
    "http": ({"port": PORT, "path": URL_PATH}, {"body": TEXT, "status": INT}),
    "containers": ({}, {}),
    "wyoming": ({"port": PORT, "want": TEXT}, {}),
    "units": ({"unit": NAME}, {"oneshot": TRUE}),
    "custom": ({"fn": NAME}, {}),
}


def _read(root, rel):
    try:
        with open(os.path.join(root, rel), encoding="utf-8") as f:
            return f.read().replace("\r\n", "\n")
    except FileNotFoundError:
        return None


def _keys(errors, where, value, required, optional=None):
    """value is a mapping with the required keys, nothing unknown and every value valid."""
    if not isinstance(value, dict) or not value:
        errors.append(f"{where}: must be a non-empty mapping")
        return {}
    known = {**required, **(optional or {})}
    errors += [f"{where}: missing key {k!r}" for k in required if k not in value]
    for k, v in value.items():
        if k not in known:
            errors.append(f"{where}: unknown key {k!r}")
        elif not known[k](v):
            errors.append(f"{where}.{k}: bad value {v!r}")
    return value


def _list(errors, where, value):
    if value is None:
        return []
    if not isinstance(value, list) or not value:
        errors.append(f"{where}: must be a non-empty list")
        return []
    return value


def _smoke(errors, where, smoke, manifest, functions):
    smoke = _keys(errors, where, smoke, {}, {"checks": ANY, "known": ANY, "e2e": ANY})
    names = []
    for i, check in enumerate(_list(errors, f"{where}.checks", smoke.get("checks"))):
        at = f"{where}.checks[{i}]"
        kind = check.get("kind") if isinstance(check, dict) else None
        if kind not in CHECKS:
            errors.append(f"{at}: unknown kind {kind!r}")
            continue
        required, optional = CHECKS[kind]
        _keys(errors, at, check, {"name": TEXT, "kind": ANY, **required}, optional)
        if check.get("name") in names:
            errors.append(f"{at}: name {check.get('name')!r} twice")
        names.append(check.get("name"))
        if kind == "units" and len(manifest.get("targets") or []) != 1:
            errors.append(f"{at}: kind units needs a manifest with exactly one target")
        if kind == "custom" and check.get("fn") not in functions:
            errors.append(f"{at}: {SMOKE_PY} defines no check {check.get('fn')!r}")
    if "known" in smoke:
        known = smoke["known"]
        if not isinstance(known, dict) or not all(TEXT(v) for v in known.values()):
            errors.append(f"{where}.known: must map names to strings")
    if "e2e" in smoke:
        page = smoke["e2e"]
        if isinstance(page, dict) and "none" in page:
            _keys(errors, f"{where}.e2e", page, {"none": TEXT})
        else:
            _keys(errors, f"{where}.e2e", page, {"port": PORT, "expect": TEXT}, {"name": NAME})
            try:
                re.compile(str((page or {}).get("expect", "")))
            except (re.error, AttributeError):
                errors.append(f"{where}.e2e.expect: not a regex")


def _backup(errors, where, backup, services, steps, seen):
    backup = _keys(errors, where, backup, {}, {"pbs": ANY, "offsite": ANY, "dump": ANY})

    def once(at, group, key, value):
        first = seen.setdefault((group, key, str(value)), at)
        if first != at:
            errors.append(f"{at}: {group} {key} {value!r} already in {first}")

    for i, e in enumerate(_list(errors, f"{where}.pbs", backup.get("pbs"))):
        at = f"{where}.pbs[{i}]"
        e = _keys(errors, at, e, {"folder": FOLDER, "id": NAME, "archive": _re(r"[A-Za-z0-9_][\w.-]*\.pxar"),
                                  "keep": lambda v: v in ("long", "media"), "order": INT},
                  {"required": TRUE, "before": lambda v: v in steps})
        for key in ("folder", "id"):
            if key in e:
                once(at, "pbs", key, e[key])
    for i, e in enumerate(_list(errors, f"{where}.offsite", backup.get("offsite"))):
        at = f"{where}.offsite[{i}]"
        e = _keys(errors, at, e, {"folder": FOLDER},
                  {"optional": TRUE, "exclude": lambda v: isinstance(v, list) and v and all(map(FOLDER, v))})
        if "folder" in e:
            once(at, "offsite", "folder", e["folder"])
    if "dump" in backup:
        at = f"{where}.dump"
        dump = _keys(errors, at, backup["dump"],
                     {"kind": lambda v: v == "postgres", "db": NAME, "order": INT}, {"files": ANY})
        if "files" in dump:
            _keys(errors, f"{at}.files", dump["files"],
                  {"service": lambda v: v in services, "path": ABS})


def _owner(errors, root, owner, text, policy, functions, steps, seen):
    """(stack, data) of one owner folder; None when it cannot carry module.yaml."""
    where = f"{owner}/module.yaml"
    card = re.match(r"^---\n(.*?)\n---\n", _read(root, f"{owner}/card.md") or "", re.S)
    try:
        refs = (miniyaml.loads(card.group(1)) or {}).get("code_refs") or [] if card else None
        data = miniyaml.loads(text)
    except Exception as e:  # noqa: BLE001 - any unreadable input is a finding
        errors.append(f"{where}: cannot read it or the card ({e})")
        return None
    if refs is None:
        errors.append(f"{where}: no card.md with frontmatter next to it")
        return None
    refs = refs if isinstance(refs, list) else [refs]
    stacks = sorted({m.group(1) for m in (DEPLOY_REF.match(str(r)) for r in refs) if m})
    if len(stacks) > 1:
        errors.append(f"{where}: card has several deploy folders ({', '.join(stacks)}): no module.yaml")
        return None
    stack = stacks[0] if stacks else owner.rsplit("/", 1)[-1]
    manifest = {}
    if stacks:
        try:
            manifest = json.loads(_read(root, f"deploy/{stack}/manifest.json") or "")
        except ValueError:
            errors.append(f"{where}: deploy/{stack}/manifest.json missing or not JSON")
            return None
    top = _keys(errors, where, data, {}, {k: ANY for k in ("smoke", "deploy", "backup", "hoststats")}
                if stacks else {"smoke": ANY})
    compose = _read(root, f"deploy/{stack}/docker-compose.yml") if stacks else None
    services = (miniyaml.loads(compose or "") or {}).get("services") or {}
    if "smoke" in top:
        _smoke(errors, f"{where}: smoke", top["smoke"], manifest, functions)
    deployable = bool(stacks) and stack in policy
    if deployable and "smoke" not in top:
        errors.append(f"{where}: smoke is required: {stack} is in {POLICY}")
    if deployable != ("deploy" in top):
        errors.append(f"{where}: deploy is " + (f"required: {stack} is in {POLICY}" if deployable
                                                else f"forbidden: {stack} is not in {POLICY}"))
    if "deploy" in top:
        manual = isinstance(top["deploy"], dict) and top["deploy"].get("mode") == "manual"
        _keys(errors, f"{where}: deploy", top["deploy"],
              {"mode": lambda v: v in MODES, **({"why": TEXT} if manual else {})})
    if "backup" in top:
        _backup(errors, f"{where}: backup", top["backup"], services, steps, seen)
    hoststats = {}
    if "hoststats" in top:
        at = f"{where}: hoststats"
        hoststats = _keys(errors, at, top["hoststats"], {}, {
            "name": TEXT, "dump_name": TEXT, "update_tile": TRUE,
            "pinned": lambda v: isinstance(v, dict) and v and all(k in services and TEXT(x) for k, x in v.items())})
        if "pinned" in hoststats and "update_tile" not in hoststats:
            errors.append(f"{at}: pinned needs update_tile")
    backup = top.get("backup")
    if isinstance(backup, dict) and "dump" in backup and "dump_name" not in hoststats:
        errors.append(f"{where}: backup.dump needs hoststats.dump_name")
    return stack, top


def load(root=ROOT):
    """({owner folder: (stack, data)}, errors) over every module.yaml of the repo."""
    owners, errors, seen = {}, [], {}
    found = []
    for parent in OWNER_DIRS:
        d = os.path.join(root, parent)
        for name in sorted(os.listdir(d)) if os.path.isdir(d) else []:
            text = _read(root, f"{parent}/{name}/module.yaml")
            if text is not None:
                found.append((f"{parent}/{name}", text))
    if not found:
        return owners, errors
    try:
        toml = tomllib.loads(_read(root, POLICY))
        policy = set(toml["apps"]["stacks"]) | set(toml["deploy"]["components"])
        # a check is a smoke.py function that takes no argument
        functions = {n.name for n in ast.parse(_read(root, SMOKE_PY)).body
                     if isinstance(n, ast.FunctionDef) and not n.args.args}
        steps = {n.replace("_", "-") for n in BEFORE_DEF.findall(_read(root, BACKUP_SH) or "")}
    except (TypeError, KeyError, ValueError, SyntaxError) as e:
        return owners, [f"module.yaml: cannot read {POLICY} or {SMOKE_PY} ({type(e).__name__}: {e})"]
    for owner, text in found:
        try:
            entry = _owner(errors, root, owner, text, policy, functions, steps, seen)
        except TypeError as e:  # a list or mapping where one word belongs
            errors.append(f"{owner}/module.yaml: a value has the wrong shape ({e})")
            continue
        if entry:
            owners[owner] = entry
    return owners, errors + _without_file(root, policy, dict(found))


def _without_file(root, policy, have):
    """A stack of policy.toml whose owner may carry module.yaml and has none: the runners would
    silently lose it."""
    errors = []
    for parent in OWNER_DIRS:
        d = os.path.join(root, parent)
        for name in sorted(os.listdir(d)) if os.path.isdir(d) else []:
            card = re.match(r"^---\n(.*?)\n---\n", _read(root, f"{parent}/{name}/card.md") or "", re.S)
            if f"{parent}/{name}" in have or not card:
                continue
            try:
                refs = (miniyaml.loads(card.group(1)) or {}).get("code_refs") or []
            except Exception:  # noqa: BLE001, S112 - check_okf reports a broken card
                continue
            stacks = {m.group(1) for m in (DEPLOY_REF.match(str(r)) for r in refs) if m}
            if len(stacks) == 1 and (stack := stacks.pop()) in policy \
                    and _read(root, f"deploy/{stack}/manifest.json") is not None:
                errors.append(f"{parent}/{name}: no module.yaml, but {stack} is in {POLICY}")
    return errors


def smoke_data(root, owners):
    """(text of the smoke runner's data file, errors): {stack: checks, known, e2e, deploy}, with
    what the runner cannot read at run time resolved (unit host, CT, apps stack or component)."""
    components = set(tomllib.loads(_read(root, POLICY))["deploy"]["components"]) if owners else set()
    data, errors = {}, []
    for owner, (stack, top) in sorted(owners.items(), key=lambda o: o[1][0]):
        if stack in data:
            errors.append(f"{owner}/module.yaml: a second owner of stack {stack}")
        manifest = json.loads(_read(root, f"deploy/{stack}/manifest.json") or "{}")
        smoke, entry = top.get("smoke", {}), {}
        checks = [dict(c) for c in smoke.get("checks", [])]
        for c in checks:
            if c["kind"] == "units":
                c["target"] = manifest["targets"][0]
            # shortcut: the runner reaches app ports and containers in CT 101 only, until a
            # module in another CT needs such a check
            elif c["kind"] in ("http", "wyoming", "containers") and manifest.get("ct") != "101":
                errors.append(f"{owner}/module.yaml: kind {c['kind']} works only for a stack in CT 101")
        entry["checks"] = checks
        if "known" in smoke:
            entry["known"] = smoke["known"]
        page = smoke.get("e2e")
        if page and "port" in page:
            # without a stack the page runs only on the timer, never after a deploy
            entry["e2e"] = {"name": stack, **page, "after_deploy": bool(manifest)}
        elif page:
            entry["e2e"] = page
        if "deploy" in top:
            entry["deploy"] = {**top["deploy"], "component": stack in components}
        data[stack] = entry
    names = [e["e2e"]["name"] for e in data.values() if "name" in e.get("e2e", {})]
    errors += [f"module.yaml: e2e page {n!r} twice" for n in sorted(set(names)) if names.count(n) > 1]
    return json.dumps(data, ensure_ascii=False, indent=1) + "\n", errors


def backup_data(root, owners):
    """(text of the nightly backup runner's data file, errors): {pbs, offsite, dump}, each in the
    runner's order; every entry names its stack. Offsite folders follow the order of their PBS copy."""
    pbs, offsite, dump, errors = [], [], [], []
    for owner, (stack, top) in sorted(owners.items(), key=lambda o: o[1][0]):
        backup = top.get("backup", {})
        pbs += [{"stack": stack, **e} for e in backup.get("pbs", [])]
        offsite += [{"stack": stack, **e} for e in backup.get("offsite", [])]
        if "dump" in backup:
            manifest = json.loads(_read(root, f"deploy/{stack}/manifest.json") or "{}")
            # shortcut: the runner dumps databases of CT 101 only, until a module elsewhere needs it
            if manifest.get("ct") != "101":
                errors.append(f"{owner}/module.yaml: backup.dump works only for a stack in CT 101")
            dump.append({"name": stack, **backup["dump"]})
    pbs.sort(key=lambda e: e["order"])
    rank = {e["folder"]: e["order"] for e in pbs}
    offsite.sort(key=lambda e: (rank.get(e["folder"], float("inf")), e["folder"]))
    dump.sort(key=lambda e: e["order"])
    data = {"pbs": pbs, "offsite": offsite, "dump": dump}
    return json.dumps(data, ensure_ascii=False, indent=1) + "\n", errors


def check(root=ROOT, write=False):
    """Errors of every module.yaml and of the files generated from them; write=True regenerates
    the files instead of comparing (only from valid contracts)."""
    owners, errors = load(root)
    if errors:
        return errors
    smoke, errors = smoke_data(root, owners)
    backup, more = backup_data(root, owners)
    if errors or more:
        return errors + more
    for rel, text in [(r, smoke) for r in SMOKE_DATA] + [(BACKUP_DATA, backup)]:
        if write:
            with open(os.path.join(root, rel), "w", encoding="utf-8", newline="\n") as f:
                f.write(text)
        elif _read(root, rel) != (text if owners else None):
            errors.append(f"{rel} differs from module.yaml "
                          "(run: python3 scripts/okf/module_contracts.py --write)")
    return errors


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--write", action="store_true", help="regenerate the runners' data files")
    args = ap.parse_args(argv)
    errors = check(ROOT, write=args.write)
    for e in errors:
        print("FAIL " + e)
    if not errors:
        print(f"OK   {len(load(ROOT)[0])} module.yaml file(s), generated files "
              + ("written" if args.write else "match"))
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
