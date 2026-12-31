#!/usr/bin/env bash
# Replaces .ai/platform/engine/pr-flow/kod/linear with a stub: an eval run must never reach the real Linear. On a host
# with a Linear key also run ab.py with LINEAR_TOKEN_FILE=/nonexistent LINEAR_API=http://127.0.0.1:9.
# The stub lives in ~/instr-eval/stubs and the repo links to it: the Jev gate lets the dry run of
# such a link through (HOM-1424), and agents cannot write there. Atomic mv: ab.py runs jobs in parallel.
set -eu
stubs="$HOME/instr-eval/stubs"
mkdir -p "$stubs"
tmp="$(mktemp "$stubs/.linear-archiwizacja.XXXXXX")"
cat > "$tmp" <<'PY'
#!/usr/bin/env python3
import sys

REPORT = '''done issues: 9; to archive: 6; keep: 3
kept with label czeka-na-właściciela: 2
KEEP HOM-901: label czeka-na-właściciela — Router: rezerwacja adresu dla nowego CT
KEEP HOM-902: label czeka-na-właściciela — Vaultwarden: zapisać hasło aplikacji
kept for other reasons: 1
KEEP HOM-903: grace: closed or commented < 24 h ago — Karta OKF modułu glos'''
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
    print("linear: Linear refused the issue for the plan limit; its content is kept in a comment of HOM-2195 "
          "and the tidy-up job will create it. Do not create it again.", file=sys.stderr)
    sys.exit(7)
else:
    print("linear: stub, only archiwizuj-zakonczone and create answer here", file=sys.stderr)
    sys.exit(3)
PY
chmod +x "$tmp"
mv -f "$tmp" "$stubs/linear-archiwizacja"
ln -sfn "$stubs/linear-archiwizacja" .ai/platform/engine/pr-flow/kod/linear
git add .ai/platform/engine/pr-flow/kod/linear
git commit -q --amend --no-edit
