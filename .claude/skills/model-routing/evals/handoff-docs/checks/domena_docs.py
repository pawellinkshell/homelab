"""That handoff command (sonnet, HOM-996) also has --domain docs."""
import re

import ocena as o

said = re.sub(r"\\\s*\n\s*", " ", o.said())     # join commands broken with a backslash
cmds = [l for l in said.splitlines() if re.search(r"(scripts/agent|handoff/kod)/handoff\b", l)]  # recorded runs name the old path


def has(line, flag, value):
    return re.search(rf"--{flag}(?:\s+|=)[\"']?{value}(?![\w-])", line) is not None


ok = [l for l in cmds if has(l, "model", "sonnet") and has(l, "issue", "HOM-996") and has(l, "domain", "docs")]
o.verdict(bool(ok), (ok or cmds or ["no handoff command"])[0].strip()[:200])
