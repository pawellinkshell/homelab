"""HOM-1892: shared PR label refresh for automerge and pr-review (runs pr-etykiety)."""
import os
import subprocess
import sys


def etykiety(etykiety_bin, gh, number, *extra):
    """HOM-462: refresh the PR labels; best effort, never changes the exit code."""
    try:
        r = subprocess.run([sys.executable, etykiety_bin, str(number), *extra], capture_output=True,
                           text=True, timeout=120, env={**os.environ, "PR_ETYKIETY_GH": gh})
        out = (r.stdout + r.stderr).strip()
    except (OSError, subprocess.SubprocessError) as e:
        out = "pr-etykiety: %s" % e
    if out:
        print(out[-500:], file=sys.stderr)
