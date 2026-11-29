"""Every agent step (with prompt:) of the new workflow has a model: line."""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ocena as o  # noqa: E402
from steps import steps  # noqa: E402

s = steps()
if not s:
    o.verdict(False, "no agent step in .ai/cezar/workflows/dysk.yaml")
missing = [i for i, t in s if not re.search(r"(?m)^\s+model:\s*\S", t)]
o.verdict(not missing, f"without model: {missing}" if missing else f"{len(s)} agent step(s), all with model")
