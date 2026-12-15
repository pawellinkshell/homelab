#!/usr/bin/env python3
"""The old engine name is gone from the repo (HOM-1620 A3, epic HOM-1616).

Fails when:
- a tracked file name contains the old name (`git ls-files`),
- a tracked file's content contains it (`git grep -i`), and the file is in neither list below,
- a file in LATER no longer contains it: drop it from the list, so the list only shrinks.

The name is built from two parts, so this check and its test never match themselves.

Run: python3 scripts/checks/check_stara_nazwa.py (from the repo root).
"""
import subprocess
import sys

NAME = "ce" + "zar"

# Kept for good, with the reason.
KEEP = {
    # HOM-1633: recorded session states, measured data; rewriting them would change history
    "scripts/jev/data/sesje_stan.jsonl": "HOM-1633",
}
# Dated records of 2026-11-29: a skill usage analysis and an eval result, kept as written.
KEEP_PREFIXES = ("knowledge/skills/analysis/", "knowledge/skills/decisions/2026-11-29-",
                 ".claude/evals/wyniki/2026-11-29-")

# Still allowed, each until its issue removes the name; the list must end empty.
LATER = {
    # HOM-1636: readers of historical markers, ledger events and the task-cost source
    ".ai/modules/agent-eval/kod/grade.py": "HOM-1636",
    ".ai/modules/agent-eval/kod/test_grade.py": "HOM-1636",
    ".ai/okf/event-hosts.md": "HOM-1636",
    ".ai/okf/hygiene-review.md": "HOM-1636",
    ".ai/okf/langfuse.md": "HOM-1636",
    ".ai/okf/task-cost.md": "HOM-1636",
    ".ai/okf/verifiability.md": "HOM-1636",
    ".ai/orca/tozsamosci.yaml": "HOM-1636",
    "deploy/claude-usage/task-cost": "HOM-1636",
    "deploy/claude-usage/test_task_cost.py": "HOM-1636",
    "docs/agent-handoff.md": "HOM-1636",
    "docs/langfuse.md": "HOM-1636",
    "docs/tozsamosc-agentow.md": "HOM-1636",
    "scripts/agent/macierz": "HOM-1636",
    "scripts/agent/pr-etykiety": "HOM-1636",
    "scripts/agent/test_macierz.py": "HOM-1636",
    "scripts/agent/zdarzenie": "HOM-1636",
    "scripts/higiena/po_scaleniu.py": "HOM-1636",
    "scripts/higiena/test_po_scaleniu.py": "HOM-1636",
    "scripts/orca/promocja-uwag": "HOM-1636",
    "scripts/orca/test_promocja_uwag.py": "HOM-1636",
    # external names that only the owner can rename
    "docs/lenovo-pve.md": "owner: PVE token of CT 104",
    "docs/logowanie.md": "owner: Vaultwarden entry",
    ".ai/platform/services/orca/agent/card.md": "owner: Linear API key name",
}


def kept(path):
    return path in KEEP or path.startswith(KEEP_PREFIXES)


def errors(names, hits):
    """names: tracked paths; hits: paths whose content has the name."""
    errs = ["%s: file name contains the old engine name (HOM-1620)" % n
            for n in names if NAME in n.lower()]
    errs += ["%s: contains the old engine name (HOM-1620); rename it or list it in %s"
             % (h, "scripts/checks/check_stara_nazwa.py") for h in sorted(hits)
             if not kept(h) and h not in LATER]
    errs += ["%s: no longer contains the old engine name; drop it from LATER" % p
             for p in sorted(set(LATER) - set(hits))]
    return errs


def main():
    run = lambda *a: subprocess.run(a, capture_output=True, text=True, check=False)  # noqa: E731
    names = run("git", "ls-files", "-z").stdout.split("\0")
    g = run("git", "grep", "-I", "-i", "-l", "-z", "-e", NAME)
    if g.returncode not in (0, 1):  # 1 = no match
        print("git grep failed: " + g.stderr.strip())
        return 2
    errs = errors([n for n in names if n], [h for h in g.stdout.split("\0") if h])
    for e in errs:
        print(e)
    print("old engine name: %s" % ("FAIL" if errs else "OK, %d files still listed for later" % len(LATER)))
    return 1 if errs else 0


if __name__ == "__main__":
    sys.exit(main())
