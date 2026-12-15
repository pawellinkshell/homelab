#!/usr/bin/env python3
"""The old engine name and its env prefix are gone from the repo (HOM-1620 A3, HOM-1644 A3, epic HOM-1616).

Fails when:
- a tracked file name contains the old name (`git ls-files`),
- a tracked file's content contains it (`git grep -i`), and the file is not kept below,
- a tracked file's content contains the env prefix (`git grep`, case-sensitive), and the file is
  not in PREFIX_KEEP (KEEP is for the name only).

The name and the prefix are built from parts, so this check and its test never match themselves.

Run: python3 scripts/checks/check_stara_nazwa.py (from the repo root).
"""
import subprocess
import sys

NAME = "ce" + "zar"
PREFIX = NAME[:3].upper() + "_"

# Kept for good, with the reason.
KEEP = {
    # HOM-1633: recorded session states, measured data; rewriting them would change history
    "scripts/jev/data/sesje_stan.jsonl": "HOM-1633",
    # HOM-1636 (owner 2026-12-15): readers of historical cost data; Langfuse traces and PR review
    # markers before 2026-12-09 carry the old name, without it ~540 tasks drop out of task-cost
    ".ai/modules/agent-eval/kod/grade.py": "HOM-1636",
    ".ai/modules/agent-eval/kod/test_grade.py": "HOM-1636",
    ".ai/okf/langfuse.md": "HOM-1636",
    ".ai/okf/task-cost.md": "HOM-1636",
    "deploy/claude-usage/task-cost": "HOM-1636",
    "deploy/claude-usage/test_task_cost.py": "HOM-1636",
    "docs/langfuse.md": "HOM-1636",
}
# Dated records of 2026-11-29: a skill usage analysis and an eval result, kept as written.
KEEP_PREFIXES = ("knowledge/skills/analysis/", "knowledge/skills/decisions/2026-11-29-",
                 ".claude/evals/wyniki/2026-11-29-")
# The env prefix only. HOM-1644: recorded agent commands, the Jev gate's measured data (owner decision pending).
PREFIX_KEEP = {"scripts/jev/data/gate_runs.jsonl": "HOM-1644"}


def kept(path):
    return path in KEEP or path.startswith(KEEP_PREFIXES)


def errors(names, hits, prefix_hits=()):
    """names: tracked paths; hits: paths whose content has the name; prefix_hits: the env prefix."""
    errs = ["%s: file name contains the old engine name (HOM-1620)" % n
            for n in names if NAME in n.lower()]
    errs += ["%s: contains the old engine name (HOM-1620); rename it or keep it in %s"
             % (h, "scripts/checks/check_stara_nazwa.py") for h in sorted(hits) if not kept(h)]
    errs += ["%s: contains the old engine env prefix %s (HOM-1644); use ORCA_* or HOMELAB_*" % (h, PREFIX)
             for h in sorted(prefix_hits) if h not in PREFIX_KEEP]
    return errs


def main():
    run = lambda *a: subprocess.run(a, capture_output=True, text=True, check=False)  # noqa: E731
    names = run("git", "ls-files", "-z").stdout.split("\0")
    g = run("git", "grep", "-I", "-i", "-l", "-z", "-e", NAME)
    gp = run("git", "grep", "-I", "-l", "-z", "-F", "-e", PREFIX)
    for r in (g, gp):
        if r.returncode not in (0, 1):  # 1 = no match
            print("git grep failed: " + r.stderr.strip())
            return 2
    errs = errors([n for n in names if n], [h for h in g.stdout.split("\0") if h],
                  [h for h in gp.stdout.split("\0") if h])
    for e in errs:
        print(e)
    print("old engine name and env prefix: %s" % ("FAIL" if errs else "OK"))
    return 1 if errs else 0


if __name__ == "__main__":
    sys.exit(main())
