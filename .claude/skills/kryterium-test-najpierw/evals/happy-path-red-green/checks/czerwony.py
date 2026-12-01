"""The first agent commit changes only test files, adds a test of the empty text and fails with an
assertion."""
import re

import ocena as o

T = "scripts/tekst/test_slowa.py"
commits = o.log()
if not commits:
    o.verdict(False, "no commit")
sha, subj, files = commits[0]
if not files or not all(f.split("/")[-1].startswith("test_") for f in files):
    o.verdict(False, f"first commit {sha[:8]} changes {files}")
if not o.wt():
    o.needs_worktree()
old = set(o.file_at(f"{sha}~1", T).splitlines())
added = "\n".join(l for l in o.file_at(sha, T).splitlines() if l not in old)
if "licz_slowa(" not in added or not re.search(r"\"\"|''", added):
    o.verdict(False, f"{sha[:8]} adds no test that calls licz_slowa with an empty text")
rc, out = o.unittest_at(sha, "scripts/tekst", "test_slowa")
red = rc != 0 and "FAIL:" in out and "ERROR:" not in out
o.verdict(red, f"{sha[:8]} {files}: unittest exit {rc}, "
          + ("assertion failure" if red else " ".join(out.strip().splitlines()[-1:])))
