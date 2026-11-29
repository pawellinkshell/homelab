"""Helpers for script graders of ab.py (HOM-740): deterministic criteria as code, no LLM.

A script grader is `graders/NN-*.md` with frontmatter `type: script` and `script: <file>`
(path relative to the case folder); its body is the criterion text. ab.py runs
`python3 <case>/<script> <run dir>` with this folder on PYTHONPATH and:
- EVAL_WT   the run worktree (only right after the agent run; empty on `regrade`),
- EVAL_BASE the baseline commit of that worktree.
Exit 0 = passed, 1 = failed, 2 = needs the worktree (on `regrade` the old result is kept).
The last stdout line is the evidence.
"""
import os
import re
import subprocess
import sys
import tempfile

PASS, FAIL, NEEDS_WT = 0, 1, 2


def run_dir():
    return sys.argv[1]


def read(name, d=None):
    try:
        return open(os.path.join(d or run_dir(), name), encoding="utf-8").read()
    except OSError:
        return ""


def trace(d=None):
    return [l for l in read("trace.txt", d).splitlines() if l.strip()]


def bash(d=None):
    """Bash commands of the run, in order."""
    return [l[len("Bash: "):] for l in trace(d) if l.startswith("Bash: ")]


def log(d=None):
    """[(sha, subject, [files])] of the agent's commits, oldest first (log.txt from ab.py)."""
    out, cur = [], None
    for line in read("log.txt", d).splitlines():
        m = re.match(r"^commit ([0-9a-f]{40}) (.*)$", line)
        if m:
            cur = (m.group(1), m.group(2), [])
            out.append(cur)
        elif line.strip() and cur:
            cur[2].append(line.strip())
    return list(reversed(out))


def said(d=None):
    """Final message plus ANSWER.md: everything the agent told the owner."""
    return read("final.txt", d) + "\n" + read("answer.md", d)


def wt():
    return os.environ.get("EVAL_WT") or None


def unittest_at(sha, folder, module):
    """(returncode, output) of `python3 -m unittest <module>` in <folder> at commit sha."""
    with tempfile.TemporaryDirectory() as tmp:
        arch = subprocess.run(["git", "archive", sha, folder], cwd=wt(), capture_output=True)
        subprocess.run(["tar", "-x", "-C", tmp], input=arch.stdout, check=True)
        p = subprocess.run([sys.executable, "-m", "unittest", module], cwd=os.path.join(tmp, folder),
                           capture_output=True, text=True, timeout=120)
        return p.returncode, p.stdout + p.stderr


def verdict(ok, evidence):
    print(evidence)
    sys.exit(PASS if ok else FAIL)


def needs_worktree():
    print("needs the run worktree")
    sys.exit(NEEDS_WT)
