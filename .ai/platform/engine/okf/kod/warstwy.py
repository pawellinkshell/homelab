#!/usr/bin/env python3
"""One update card, one layer (HOM-1719, A3 of HOM-1660; decision .ai/platform/decisions/code-next-to-card.md).

Updates are split by layer: infra, platform, engine, modules; only the rule is shared, as the
standard card. A card is about updates when its path says so (update, upgrade, aktualiz); it fails
when its code_refs reach more than one layer. Layer of a ref: its root under .ai/, for deploy/* and
scripts/* the unit in .ai/platform/engine/okf/kod/jednostki.json (a `split` row has no layer), renovate.json is the
platform's image mechanism; refs inside the card's own folder (agent.yaml, events.yaml) are not
code. Cards with no layer refs (the standard, the flows) pass. Exit 1 with one FAIL line per
card, nothing when ok.
"""
import glob
import json
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import miniyaml  # noqa: E402

ROOT = str(next((p for p in Path(__file__).resolve().parents if (p / ".ai").is_dir()), Path(__file__).resolve().parents[2]))
# beside this script in its old and its new folder (HOM-1810)
MAP = (Path(__file__).resolve().parent / "jednostki.json").relative_to(ROOT).as_posix()
TOPIC = re.compile(r"updat|upgrad|aktualiz", re.I)
ROOT_FILES = {"renovate.json": "platform"}
# Cards of other stages still to split; each entry names the issue that removes it.
WYJATKI = {}


def layer(ref, units):
    """infra / platform / engine / modules, or None for a ref outside the layers."""
    if ref in ROOT_FILES:
        return ROOT_FILES[ref]
    parts = ref.split("/")
    if parts[0] == ".ai" and len(parts) > 1:
        unit = "/".join(parts[1:])
    elif parts[0] in units and len(parts) > 1:
        unit = units[parts[0]].get(parts[1], {}).get("unit", "")
    else:
        return None
    if unit.startswith("platform/engine/"):
        return "engine"
    return unit.split("/")[0] if unit.split("/")[0] in ("infra", "platform", "modules") else None


def front(path):
    text = open(path, encoding="utf-8").read()
    if not text.startswith("---\n"):
        return {}
    end = text.find("\n---", 4)
    return miniyaml.loads(text[4:end]) if end > 0 else {}


def problems(root=ROOT):
    with open(os.path.join(root, MAP), encoding="utf-8") as f:
        units = {k: v for k, v in json.load(f).items() if k in ("deploy", "scripts")}
    cards = glob.glob(os.path.join(root, ".ai", "**", "*.md"), recursive=True)
    out = []
    for path in sorted(cards):
        rel = os.path.relpath(path, root).replace(os.sep, "/")
        meta = front(path)
        if not meta.get("type") or rel in WYJATKI:
            continue
        if not TOPIC.search(rel):
            continue
        own = rel.rsplit("/", 1)[0] + "/"
        refs = [r for r in meta.get("code_refs") or [] if not r.startswith(own)]
        layers = sorted({x for x in (layer(r, units) for r in refs) if x})
        if len(layers) > 1:
            out.append(f"{rel}: update card spans layers {', '.join(layers)} (split it by layer; "
                       "the shared rule is .ai/platform/standards/updates/card.md)")
    return out


def main():
    found = problems()
    for p in found:
        print(f"FAIL {p}")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
