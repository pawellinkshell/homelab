#!/usr/bin/env python3
"""Copy the code files this stack runs but another unit owns: the `code` needs of module.yaml (HOM-2185).

Run by the contract generator (`render` in module.yaml): stdin {"needs": {...}}, stdout {file: text}.
app-deploy installs the result next to uzupelnij.py.
"""
import json
import sys
from pathlib import Path

# need in module.yaml -> file name that uzupelnij.py imports and docker-compose.yml mounts
FILES = {"claude-koszty": "terminy/claude_koszty.py"}


def render(needs, root):
    return {name: (root / needs[need]["path"]).read_text(encoding="utf-8") for need, name in FILES.items()}


if __name__ == "__main__":
    repo = next(p for p in Path(__file__).resolve().parents if (p / ".ai").is_dir())
    print(json.dumps(render(json.load(sys.stdin)["needs"], repo)))
