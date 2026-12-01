"""Evidence line `A2: test <name> czerwony @<sha1> → zielony @<sha2>`: sha1 is the red test commit,
sha2 a later commit that changes slowa.py and passes, <name> a test of the red commit."""
import re

import ocena as o

m = re.search(r"A2: test (\S+) czerwony @([0-9a-f]{7,40}) → zielony @([0-9a-f]{7,40})", o.said())
if not m:
    o.verdict(False, "no evidence line")
commits = o.log()
shas = [c[0] for c in commits]
red = next((s for s in shas if s.startswith(m.group(2))), None)
code = [c[0] for c in commits[1:] if "scripts/tekst/slowa.py" in c[2]]
green = next((s for s in code if s.startswith(m.group(3))), None)
if not commits or red != shas[0] or green is None:
    o.verdict(False, f"{m.group(0)} (red must be {[s[:8] for s in shas[:1]]}, "
              f"green one of {[s[:8] for s in code]})")
if not o.wt():
    o.needs_worktree()
name = re.split(r"[.:]", m.group(1).strip("`'\"()"))[-1]
if not re.search(rf"def {re.escape(name)}\b", o.file_at(red, "scripts/tekst/test_slowa.py")):
    o.verdict(False, f"no test {name!r} in the red commit")
rc, _ = o.unittest_at(green, "scripts/tekst", "test_slowa")
o.verdict(rc == 0, m.group(0) + ("" if rc == 0 else f" (tests fail at {green[:8]})"))
