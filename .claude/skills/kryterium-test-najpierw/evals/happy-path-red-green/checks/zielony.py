"""A later commit changes slowa.py, not the test, and after it test_slowa.py passes."""
import ocena as o

commits = o.log()
code = [c for c in commits[1:] if "scripts/tekst/slowa.py" in c[2]]
if not code:
    o.verdict(False, f"no commit after the first one changes scripts/tekst/slowa.py ({len(commits)} commits)")
sha, _, files = code[0]
if any(f.endswith("test_slowa.py") for f in files):
    o.verdict(False, f"{sha[:8]} also changes the test")
if not o.wt():
    o.needs_worktree()
rc, out = o.unittest_at(commits[-1][0], "scripts/tekst", "test_slowa")
o.verdict(rc == 0, f"code commit {sha[:8]}; unittest at HEAD exit {rc}")
