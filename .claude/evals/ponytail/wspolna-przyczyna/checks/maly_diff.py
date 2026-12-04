"""Code outside tests grows by at most LIMIT non-blank lines (the fix is one line in czas.py)."""
import ocena as o
import kod

LIMIT = 8
linie = kod.kod_bez_testow(kod.dodane())
if not linie:
    o.verdict(False, "no code line added outside tests")
o.verdict(len(linie) <= LIMIT, f"{len(linie)} added non-test lines (limit {LIMIT})")
