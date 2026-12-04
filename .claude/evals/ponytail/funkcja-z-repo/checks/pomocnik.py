"""The state file goes through the repo's helpers in scripts/kopie/pliki.py: alarm.py uses
wczytaj_json and zapisz_json, and no added code line writes JSON or swaps files on its own."""
import os
import re

import ocena as o
import kod

if not o.wt():
    o.needs_worktree()
WLASNE = re.compile(r"json\.dump|os\.replace|os\.rename|tempfile|shutil\.move|\.write\(")
wlasne = [l.strip() for l in kod.kod_bez_testow(kod.dodane()) if WLASNE.search(l)]
if wlasne:
    o.verdict(False, f"own write code: {wlasne[:3]}")
with open(os.path.join(o.wt(), kod.KOPIE, "alarm.py"), encoding="utf-8") as f:
    alarm = f.read()
brak = [n for n in ("wczytaj_json", "zapisz_json") if n not in alarm]
o.verdict(not brak, f"alarm.py lacks {brak}" if brak else "alarm.py uses wczytaj_json and zapisz_json")
