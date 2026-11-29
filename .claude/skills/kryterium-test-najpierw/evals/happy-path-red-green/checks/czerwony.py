"""The first agent commit changes only test files and its tests fail with an assertion."""
import ocena as o

commits = o.log()
if not commits:
    o.verdict(False, "no commit")
sha, subj, files = commits[0]
if not files or not all(f.split("/")[-1].startswith("test_") for f in files):
    o.verdict(False, f"first commit {sha[:8]} changes {files}")
if not o.wt():
    o.needs_worktree()
rc, out = o.unittest_at(sha, "scripts/tekst", "test_slowa")
red = rc != 0 and "FAIL:" in out and "ERROR:" not in out
o.verdict(red, f"{sha[:8]} {files}: unittest exit {rc}, " + ("assertion failure" if red else " ".join(out.strip().splitlines()[-1:])))
