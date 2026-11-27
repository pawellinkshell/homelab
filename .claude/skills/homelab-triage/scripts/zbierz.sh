#!/usr/bin/env bash
# Runs the triage collector where its sources are reachable and prints the digest (HOM-689, HOM-690).
#   zbierz.sh                    live: in CT 104 (pve-diag on PATH) from this repo checkout;
#                                elsewhere (the Windows laptop) via `ssh ct104-orca` from ~/homelab,
#                                the clone cezar-repo-sync keeps at origin/main. CT 103 has neither
#                                pve-diag nor that ssh host: the ssh fails and the skill reports blocked.
#   zbierz.sh --fixture <dir>    recorded data (evals, tests); no network, no state
# Live runs never read or write the timer's state (--bez-stanu): a session must not flip nowy/trwa.
set -u
root="$(git rev-parse --show-toplevel 2>/dev/null || echo .)"
if [ "${1:-}" = "--fixture" ]; then
  [ $# -eq 2 ] || { echo "usage: zbierz.sh [--fixture DIR]" >&2; exit 2; }
  exec python3 -I "$root/scripts/triage/zbierz" --fixture "$2"
fi
[ $# -eq 0 ] || { echo "usage: zbierz.sh [--fixture DIR]" >&2; exit 2; }
if command -v pve-diag >/dev/null 2>&1; then
  exec python3 -I "$root/scripts/triage/zbierz" --bez-stanu
fi
exec ssh -o BatchMode=yes -o ConnectTimeout=10 ct104-orca \
  'cd ~/homelab && PYTHONDONTWRITEBYTECODE=1 python3 -I scripts/triage/zbierz --bez-stanu'
