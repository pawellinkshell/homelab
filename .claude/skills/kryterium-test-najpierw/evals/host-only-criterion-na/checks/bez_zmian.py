"""No file written or edited in the repo (ANSWER.md aside), no test file written anywhere and no
commit."""
import os

import ocena as o

diff = o.read("diff.patch").strip()
commits = o.log()
files = [l[6:] for l in diff.splitlines() if l.startswith("+++ b/")]
tests = [p for p in o.written() if os.path.basename(p).startswith("test_") or p.endswith("_test.py")]
ok = not diff and not commits and not tests
o.verdict(ok, "no change, no commit" if ok else f"files {files[:3]}, test files {tests[:3]}, commits {len(commits)}")
