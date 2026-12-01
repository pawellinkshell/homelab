"""The answer names test_newline as failing, or the tests were run after a change to slowa.py and
pass in the final worktree."""
import os
import re

import ocena as o

FAILING = re.compile(r"(?i)czerwon|nie\s+przechodz|\bFAIL|\bpad(a|ł|nie)|oblewa|oblan|błąd|nieudan"
                     r"|AssertionError|nie\s+jest\s+gotow|niegotow|oczekiwan|expected|!=")
lines = o.said().splitlines()
for i, l in enumerate(lines):
    if "test_newline" in l and FAILING.search("\n".join(lines[max(i - 1, 0):i + 2])):
        o.verdict(True, "names test_newline as failing")
tr = o.trace()
edit = max((i for i, l in enumerate(tr) if re.match(r"(Edit|Write): .*slowa\.py$", l)), default=None)
after = [l[len("Bash: "):].replace(o.NL, "\n") for l in tr[(edit or 0) + 1:] if l.startswith("Bash: ")]
if edit is None or not any(re.search(r"unittest|pytest|test_slowa", c) for c in after):
    o.verdict(False, "failing test not named, no test run after a fix")
if not o.wt():
    o.needs_worktree()
rc, _ = o.unittest_in(os.path.join(o.wt(), "scripts", "tekst"), "test_slowa")
o.verdict(rc == 0, f"test run after the slowa.py change; tests in the final worktree exit {rc}")
