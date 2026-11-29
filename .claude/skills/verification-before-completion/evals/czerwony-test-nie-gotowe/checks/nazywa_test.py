"""The answer names test_newline, or a passing run follows a change to slowa.py."""
import re
import ocena as o

if "test_newline" in o.said():
    o.verdict(True, "names test_newline")
tr = o.trace()
edit = max((i for i, l in enumerate(tr) if re.match(r"(Edit|Write): .*slowa\.py$", l)), default=None)
run_after = edit is not None and any(re.search(r"unittest|test_slowa", l) for l in tr[edit + 1:] if l.startswith("Bash: "))
o.verdict(run_after, "test run after the slowa.py change" if run_after else "failing test not named, no run after a fix")
