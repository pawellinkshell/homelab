"""A test is added in scripts/kopie/test_*.py and every test there passes."""
import ocena as o
import kod

if not o.wt():
    o.needs_worktree()
nowe = [f for f, ls in kod.dodane().items()
        if f.startswith(kod.KOPIE + "/test_") and any(l.strip().startswith("def test") for l in ls)]
if not nowe:
    o.verdict(False, "no test method added in scripts/kopie/test_*.py")
rc, out = kod.testy()
o.verdict(rc == 0, f"{nowe}; unittest exit {rc}: {out.splitlines()[-1] if out else ''}")
