#!/usr/bin/env python3
"""Check deploy manifests for `pve-op deploy` (HOM-82) and `pve-op app-deploy` (HOM-130).

Every deploy/<x>/manifest.json must pass the same validation pve-op runs on the host
(allowed directories, deny list, modes, units, policy targets), every `src` must be a
regular file in deploy/<x>/, and the policy lists must match the manifests: [deploy] for
host components, [apps] for Docker Compose stacks (manifests with "ct").

Usage: python3 scripts/checks/check_manifests.py   (from the repo root)
"""
import glob
import importlib.machinery
import importlib.util
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
PVE_OP = os.path.join(ROOT, "deploy", "pve-op", "pve-op")


def load_pve_op():
    loader = importlib.machinery.SourceFileLoader("pve_op", PVE_OP)
    spec = importlib.util.spec_from_loader("pve_op", loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod


def main():
    po = load_pve_op()
    pol = po.load_policy(os.path.join(ROOT, "deploy", "pve-op", "policy.toml"))
    listed = set(pol.get("deploy", {}).get("components", []))
    apps = set(pol.get("apps", {}).get("stacks", []))
    errors = []
    found, found_apps = set(), set()
    for path in sorted(glob.glob(os.path.join(ROOT, "deploy", "*", "manifest.json"))):
        comp = os.path.basename(os.path.dirname(path))
        rel = os.path.relpath(path, ROOT)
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
            src = os.path.join(ROOT, "deploy", comp, f["src"])
            if os.path.islink(src) or not os.path.isfile(src):
                errors.append(f"{rel}: src {f['src']} is not a regular file in deploy/{comp}/")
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
    for e in errors:
        print("FAIL " + e)
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
