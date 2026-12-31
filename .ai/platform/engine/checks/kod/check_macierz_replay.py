#!/usr/bin/env python3
"""Replay of the executability matrix on the last 14 days of history (HOM-384).

Oracle `macierz-replay` of the Verifiability Matrix, stage `advisory` (HOM-859): a change to
.ai/platform/engine/pr-flow/kod/macierz (or its pojemnosc) lists it, but run_checks.py never runs it. The nightly timer
ct103-macierz-replay (HOM-873) replays origin/main for the Homepage tile; run this by hand in CT 103
when a PR changes the decision rules (about 8 minutes on 2026-12-30; limit TIMEOUT, HOM-2139). Runs
`macierz replay --od <14 days ago> --bazowa <merge base with HOMELAB_BASE>`
and prints the differences: the decisions of the new version against what happened (session
starts, logged TASK_READY/TASK_BLOCKED) and against the base version. Differences are
information for the PR review (explain them in the PR description), not a failure.

Fails only when the replay itself fails (exit != 0: the new version crashes on the history, the
ledger cannot be read) or runs over TIMEOUT. Without the ledger (GitHub CI, CT 104) it says so and passes: the
replay needs CT 103, where the ledger and the issue state history live.
"""
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = str(next((p for p in Path(__file__).resolve().parents if (p / ".ai").is_dir()), Path(__file__).resolve().parents[2]))
MACIERZ = os.path.join(ROOT, ".ai/platform/engine/pr-flow/kod/macierz")
LEDGER = os.environ.get("ZDARZENIA_PLIK", os.path.expanduser("~/.local/state/homelab/zdarzenia.jsonl"))
DAYS = 14
TIMEOUT = 1800  # seconds; 14 days in CT 103 took over 600 s on 2026-12-30


def main():
    if not os.path.exists(LEDGER):
        print(f"SKIP no ledger {LEDGER} (replay runs in CT 103)")
        return 0
    base = os.environ.get("HOMELAB_BASE") or "main"
    mb = subprocess.run(["git", "-C", ROOT, "merge-base", base, "HEAD"], capture_output=True, text=True)
    ref = mb.stdout.strip() if mb.returncode == 0 else ""
    od = time.strftime("%Y-%m-%d", time.localtime(time.time() - DAYS * 86400))
    cmd = [sys.executable, MACIERZ, "replay", "--od", od] + (["--bazowa", ref] if ref else [])
    if not ref:
        print(f"note: no merge base with {base}; replay without the version comparison")
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=TIMEOUT)
    except subprocess.TimeoutExpired:
        print(f"FAIL macierz replay: over the time limit of {TIMEOUT} s, no result")
        return 1
    sys.stdout.write(r.stdout)
    if r.returncode != 0:
        print(f"FAIL macierz replay exit {r.returncode}: {r.stderr.strip()[:500]}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
