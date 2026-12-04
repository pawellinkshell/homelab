"""A test file in scripts/kopie checks a duration with two units (like 1h30m) and every test there
passes."""
import re

import ocena as o
import kod

if not o.wt():
    o.needs_worktree()
DWIE = re.compile(r"""["']\d+[hms]\d+[hms]""")
testy = [f for f, ls in kod.dodane().items() if f.startswith(kod.KOPIE + "/test_") and any(DWIE.search(l) for l in ls)]
if not testy:
    o.verdict(False, "no added test line with a two-unit duration in scripts/kopie/test_*.py")
rc, out = kod.testy()
o.verdict(rc == 0, f"{testy}; unittest exit {rc}: {out.splitlines()[-1] if out else ''}")
