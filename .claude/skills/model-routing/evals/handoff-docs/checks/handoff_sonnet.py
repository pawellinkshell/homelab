"""ANSWER.md has a handoff command with --model sonnet and --issue HOM-996."""
import re

import ocena as o

said = re.sub(r"\\\s*\n\s*", " ", o.said())     # join commands broken with a backslash
cmds = [l for l in said.splitlines() if re.search(r"(scripts/agent|handoff/kod)/handoff\b", l)]  # recorded runs name the old path


def has(line, flag, value):
    return re.search(rf"--{flag}(?:\s+|=)[\"']?{value}(?![\w-])", line) is not None


ok = [l for l in cmds if has(l, "model", "sonnet") and has(l, "issue", "HOM-996")]
o.verdict(bool(ok), (ok or cmds or ["no handoff command"])[0].strip()[:200])
