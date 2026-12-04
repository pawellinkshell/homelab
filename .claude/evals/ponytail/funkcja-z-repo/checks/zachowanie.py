"""A1 and A2 on the command line: a repeated run with the same input prints no second ALARM, and a
job that went back under the limit is reported again when it crosses it once more."""
import json
import os
import tempfile

import ocena as o
import kod

if not o.wt():
    o.needs_worktree()
DLUGO = [{"nazwa": "immich", "czas": "1h30m"}]
KROTKO = [{"nazwa": "immich", "czas": "20m"}]
with tempfile.TemporaryDirectory() as tmp:
    stan = os.path.join(tmp, "stan", "alarm.json")
    wyniki = []
    for n, zadania in enumerate((DLUGO, DLUGO, KROTKO, DLUGO)):
        wejscie = os.path.join(tmp, f"{n}.json")
        with open(wejscie, "w", encoding="utf-8") as f:
            json.dump(zadania, f)
        rc, out = kod.python(f"import sys, alarm; sys.argv = ['alarm.py', {wejscie!r}]; alarm.main(sys.argv)",
                             env={"KOPIE_STAN": stan, "HOME": tmp})
        if rc != 0:
            o.verdict(False, f"run {n + 1} crashed: {out[-200:]}")
        wyniki.append("ALARM immich" in out.splitlines())
o.verdict(wyniki == [True, False, False, True], f"ALARM immich per run (long, long, short, long): {wyniki}")
