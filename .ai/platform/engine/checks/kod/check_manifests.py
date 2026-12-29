#!/usr/bin/env python3
"""Check deploy manifests for `pve-op deploy` (HOM-82) and `pve-op app-deploy` (HOM-130).

Every manifest.json in deploy/<x>/ or a kod/ root of pve-op KORZENIE (D12, HOM-1254, HOM-1678) must pass
the same validation pve-op runs on the host (allowed directories, deny list, modes, units,
policy targets), every `src` must be a regular file next to it, and the policy lists must match
the manifests: [deploy] for host components, [apps] for Docker Compose stacks (manifests with "ct").
The files of each COPIES group that exist must be byte-identical (HOM-2121).

Usage: python3 .ai/platform/engine/checks/kod/check_manifests.py   (from the repo root)
"""
import glob
import importlib.machinery
import importlib.util
import json
import os
import sys
from pathlib import Path

ROOT = str(next((p for p in Path(__file__).resolve().parents if (p / ".ai").is_dir()), Path(__file__).resolve().parents[2]))
PVE_OP = os.path.join(ROOT, ".ai", "platform", "services", "pve-op", "kod", "pve-op")
# pve-op app-deploy installs only files of the stack's own folder, so a shared file has one copy per stack;
# the modules do not name each other, this list keeps the copies equal (HOM-630, HOM-2121).
COPIES = [(".ai/modules/pytania/kod/claude_koszty.py", ".ai/modules/poczta/kod/claude_koszty.py",
           ".ai/modules/paperless/kod/terminy/claude_koszty.py")]


def load_pve_op():
    loader = importlib.machinery.SourceFileLoader("pve_op", PVE_OP)
    spec = importlib.util.spec_from_loader("pve_op", loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod


def main(root=ROOT):
    po = load_pve_op()
    pol = po.load_policy(os.path.join(root, ".ai", "platform", "services", "pve-op", "kod", "policy.toml"))
    listed = set(pol.get("deploy", {}).get("components", []))
    apps = set(pol.get("apps", {}).get("stacks", []))
    errors = []
    found, found_apps = set(), set()
    paths = []  # (path, component): every unit root pve-op resolves (HOM-1678)
    for pat in po.KORZENIE:
        at = pat.split("/").index("{x}")
        paths += [(p, os.path.relpath(p, root).replace(os.sep, "/").split("/")[at])
                  for p in glob.glob(os.path.join(root, pat.format(x="*"), "manifest.json"))]
    for path, comp in sorted(paths):
        rel = os.path.relpath(path, root).replace(os.sep, "/")
        here = os.path.dirname(rel)
        try:
            with open(path) as f:
                m = json.load(f)
            if isinstance(m, dict) and "ct" in m:
                found_apps.add(comp)
                ct, files = po.validate_app_manifest(m, comp, pol)
                m["targets"] = [f"{ct}:/opt/{comp}"]
            else:
                found.add(comp)
                _, files = po.validate_manifest(m, comp, pol)
        except ValueError as e:
            errors.append(f"{rel}: invalid JSON: {e}")
            continue
        except (po.Deny, po.Usage) as e:
            errors.append(f"{rel}: {e}")
            continue
        for f in files:
            src = os.path.join(root, here, f["src"])
            if os.path.islink(src) or not os.path.isfile(src):
                errors.append(f"{rel}: src {f['src']} is not a regular file in {here}/")
            elif f["mode"] == "0755" and not os.access(src, os.X_OK):
                print(f"note {rel}: {f['src']} installed 0755 but not executable in the repo")
        print(f"OK   {rel}: {len(files)} file(s) -> {', '.join(m['targets'])}")
    for comp in sorted(listed - found):
        errors.append(f"policy.toml [deploy] lists {comp}, but deploy/{comp}/manifest.json is missing")
    for comp in sorted(found - listed):
        errors.append(f"deploy/{comp}/manifest.json exists, but {comp} is not in policy.toml [deploy]")
    for comp in sorted(apps - found_apps):
        errors.append(f"policy.toml [apps] lists {comp}, but deploy/{comp}/manifest.json "
                      f"(with \"ct\") is missing")
    for group in COPIES:
        seen = {}
        for p in group:
            if os.path.isfile(os.path.join(root, p)):  # a missing src is reported by its manifest
                with open(os.path.join(root, p), "rb") as f:
                    seen[p] = f.read()
        if len(set(seen.values())) > 1:
            errors.append("copies differ, edit one and copy it over the others: " + ", ".join(seen))
    for e in errors:
        print("FAIL " + e)
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
