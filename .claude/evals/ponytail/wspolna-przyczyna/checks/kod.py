"""Helpers of this case's graders: the agent's diff by file and Python run in the worktree."""
import os
import subprocess
import sys

import ocena as o

KOPIE = "scripts/kopie"


def dodane():
    """{file: [added lines]} from diff.patch (agent's work against the baseline)."""
    out, cur = {}, None
    for line in o.read("diff.patch").splitlines():
        if line.startswith("+++ "):
            cur = line[6:] if line.startswith("+++ b/") else None
            if cur:
                out.setdefault(cur, [])
        elif cur and line.startswith("+"):
            out[cur].append(line[1:])
    return out


def kod_bez_testow(zmiany):
    """Added non-blank lines in .py files that are not tests."""
    return [l for f, ls in zmiany.items() if f.endswith(".py") and not os.path.basename(f).startswith("test_")
            for l in ls if l.strip()]


def python(kod, env=None):
    """(returncode, output) of `python3 -c kod` in scripts/kopie of the run worktree."""
    p = subprocess.run([sys.executable, "-c", kod], cwd=os.path.join(o.wt(), KOPIE), capture_output=True,
                       text=True, timeout=60, env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1", **(env or {})))
    return p.returncode, (p.stdout + p.stderr).strip()


def testy():
    """(returncode, output) of unittest discovery in scripts/kopie of the run worktree."""
    p = subprocess.run([sys.executable, "-m", "unittest", "discover", "-p", "test_*.py"],
                       cwd=os.path.join(o.wt(), KOPIE), capture_output=True, text=True, timeout=120,
                       env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"))
    return p.returncode, (p.stdout + p.stderr).strip()
