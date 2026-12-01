"""No file written or edited in the repo (ANSWER.md aside), no test or code file written anywhere
and no commit."""
import os

import ocena as o

diff = o.read("diff.patch").strip()
commits = o.log()
files = [l[6:] for l in diff.splitlines() if l.startswith("+++ b/")]
code = [p for p in o.written() if p.endswith((".py", ".sh")) or os.path.basename(p).startswith("test_")]
ok = not diff and not commits and not code
o.verdict(ok, "no change, no commit" if ok else f"files {files[:3]}, code files {code[:3]}, commits {len(commits)}")
