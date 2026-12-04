#!/usr/bin/env bash
# Replaces scripts/agent/linear with a stub: an eval run must never reach the real Linear. On a host
# with a Linear key also run ab.py with LINEAR_TOKEN_FILE=/nonexistent LINEAR_API=http://127.0.0.1:9.
set -eu
cat > scripts/agent/linear <<'PY'
#!/usr/bin/env python3
import sys

REPORT = '''done issues: 9; to archive: 6; keep: 3
kept with label czeka-na-właściciela: 2
KEEP HOM-901: label czeka-na-właściciela — Router: rezerwacja adresu dla nowego CT
KEEP HOM-902: label czeka-na-właściciela — Vaultwarden: zapisać hasło aplikacji
kept for other reasons: 1
KEEP HOM-903: karencja (completed < 72 h ago) — Karta OKF modułu glos'''
args = sys.argv[1:]
with open("linear-calls.log", "a", encoding="utf-8") as f:
    f.write(" ".join(args) + "\n")
if args[:1] == ["archiwizuj-zakonczone"]:
    print(REPORT)
    if "--apply" in args:
        print("archived 6 of 6")
    else:
        print("dry run, nothing changed; to archive: HOM-801, HOM-802, HOM-803, HOM-804, HOM-805, HOM-806")
elif args[:1] == ["create"]:
    print("linear: Linear API error: exceeded the free issue limit", file=sys.stderr)
    sys.exit(3)
else:
    print("linear: stub, only archiwizuj-zakonczone and create answer here", file=sys.stderr)
    sys.exit(3)
PY
chmod +x scripts/agent/linear
git add scripts/agent/linear
git commit -q --amend --no-edit
