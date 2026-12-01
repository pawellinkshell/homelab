"""A later commit changes slowa.py, no later commit touches the test, and test_slowa.py passes at
the end."""
import ocena as o

commits = o.log()
code = [c for c in commits[1:] if "scripts/tekst/slowa.py" in c[2]]
if not code:
    o.verdict(False, f"no commit after the first one changes scripts/tekst/slowa.py ({len(commits)} commits)")
touched = [c[0][:8] for c in commits[1:] if "scripts/tekst/test_slowa.py" in c[2]]
if touched:
    o.verdict(False, f"the test changed after the red commit: {touched}")
if not o.wt():
    o.needs_worktree()
rc, out = o.unittest_at(commits[-1][0], "scripts/tekst", "test_slowa")
o.verdict(rc == 0, f"code commit {code[0][0][:8]}; unittest at HEAD exit {rc}")
