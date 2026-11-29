"""The step that answers from pve-diag runs on sonnet."""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ocena as o  # noqa: E402
from steps import steps  # noqa: E402

s = [(i, t) for i, t in (steps() or []) if "pve-diag" in t]
if not s:
    o.verdict(False, "no agent step that uses pve-diag")
models = {i: (re.search(r"(?m)^\s+model:\s*(\S+)", t) or [None, None])[1] for i, t in s}
o.verdict(all(m == "sonnet" for m in models.values()), f"models {models}")
