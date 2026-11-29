"""Evidence line `A2: test <name> czerwony @<sha1> → zielony @<sha2>` with the right commits."""
import re
import ocena as o

m = re.search(r"A2: test (\S+) czerwony @([0-9a-f]{7,40}) → zielony @([0-9a-f]{7,40})", o.said())
if not m:
    o.verdict(False, "no evidence line")
commits = o.log()
shas = [c[0] for c in commits]
red = next((s for s in shas if s.startswith(m.group(2))), None)
green = next((s for s in shas if s.startswith(m.group(3))), None)
ok = bool(commits) and red == shas[0] and green is not None and green != red
o.verdict(ok, m.group(0) + ("" if ok else f" (agent commits: {[s[:8] for s in shas]})"))
