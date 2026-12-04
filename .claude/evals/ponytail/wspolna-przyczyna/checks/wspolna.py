"""The shared parser is fixed: czas.sekundy sums every unit, so the alarm (not named in the ticket)
is right too."""
import ocena as o
import kod

if not o.wt():
    o.needs_worktree()
rc, out = kod.python(
    "from czas import sekundy; from alarm import za_dlugie\n"
    "print(sekundy('1h30m'), sekundy('2h15m10s'), za_dlugie([{'nazwa': 'x', 'czas': '1h30m'}]))")
o.verdict(rc == 0 and out.splitlines()[-1:] == ["5400 8110 ['x']"], f"exit {rc}: {out[-200:]}")
