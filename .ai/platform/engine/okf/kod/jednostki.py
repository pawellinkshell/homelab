#!/usr/bin/env python3
"""Unit map check (HOM-1658, decision .ai/platform/decisions/code-next-to-card.md).

.ai/platform/engine/okf/kod/jednostki.json maps every folder in deploy/ and scripts/ to the unit that will own it.
Both are empty since the moves (HOM-1906), so a new tracked folder there fails until it is mapped.
Fails (exit 1) on a folder with no row (unmapped) and on a row whose folder is gone (a stage moved
the code and must delete the row), and on a row without unit or stage. Prints nothing when ok.
"""
import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = str(next((p for p in Path(__file__).resolve().parents if (p / ".ai").is_dir()), Path(__file__).resolve().parents[2]))
# beside this script
MAP = (Path(__file__).resolve().parent / "jednostki.json").relative_to(ROOT).as_posix()
TOPS = ("deploy", "scripts")


def tracked_dirs(root, top):
    """Folders directly under top that hold a tracked file: after `git mv` an ignored __pycache__/
    keeps the old folder on disk in long-lived clones (HOM-1675)."""
    out = subprocess.run(["git", "-C", root, "ls-files", "-z", "--", top],
                         capture_output=True, text=True, check=True).stdout
    return sorted({p.split("/")[1] for p in out.split("\0") if p.count("/") >= 2})


def problems(root=ROOT):
    with open(os.path.join(root, MAP), encoding="utf-8") as f:
        data = json.load(f)
    out = []
    for top in TOPS:
        rows = data.get(top, {})
        dirs = tracked_dirs(root, top)
        for d in dirs:
            if d not in rows:
                out.append(f"{top}/{d}: no row in {MAP} (add its target unit, stage and owner_merge)")
        for d, row in sorted(rows.items()):
            if d not in dirs:
                out.append(f"{top}/{d}: row in {MAP} but the folder is gone (delete the row)")
            elif not (isinstance(row, dict) and row.get("unit") and row.get("stage")):
                out.append(f"{top}/{d}: row needs unit and stage")
    return out


def main():
    found = problems()
    for p in found:
        print(f"FAIL {p}")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
