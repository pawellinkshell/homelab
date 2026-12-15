#!/usr/bin/env python3
"""Unit map check (HOM-1658, decision .ai/platform/decisions/code-next-to-card.md).

scripts/okf/jednostki.json maps every folder in deploy/ and scripts/ to the unit that will own it.
Fails (exit 1) on a folder with no row (unmapped) and on a row whose folder is gone (a stage moved
the code and must delete the row), and on a row without unit or stage. Prints nothing when ok.
"""
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
MAP = "scripts/okf/jednostki.json"
TOPS = ("deploy", "scripts")


def problems(root=ROOT):
    with open(os.path.join(root, MAP), encoding="utf-8") as f:
        data = json.load(f)
    out = []
    for top in TOPS:
        rows = data.get(top, {})
        base = os.path.join(root, top)
        dirs = sorted(d for d in os.listdir(base)
                      if os.path.isdir(os.path.join(base, d)) and not d.startswith((".", "__"))) \
            if os.path.isdir(base) else []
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
