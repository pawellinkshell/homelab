#!/usr/bin/env python3
"""The old engine name and its env prefix are gone from the repo (HOM-1620, HOM-1644, HOM-1664 A3; epic HOM-1616).

Fails when:
- a tracked file name contains the old name (`git ls-files`),
- a tracked file's content contains it (`git grep -i`),
- a tracked file's content contains the env prefix (`git grep`, case-sensitive).
No exceptions: historical data was rewritten to Orca names too (HOM-1664).

The name and the prefix are built from parts, so this check and its test never match themselves.

Run: python3 .ai/platform/engine/checks/kod/check_stara_nazwa.py (from the repo root).
"""
import subprocess
import sys

NAME = "ce" + "zar"
PREFIX = NAME[:3].upper() + "_"


def errors(names, hits, prefix_hits=()):
    """names: tracked paths; hits: paths whose content has the name; prefix_hits: the env prefix."""
    errs = ["%s: file name contains the old engine name (HOM-1620)" % n
            for n in names if NAME in n.lower()]
    errs += ["%s: contains the old engine name (HOM-1620); use the Orca name" % h for h in sorted(hits)]
    errs += ["%s: contains the old engine env prefix %s (HOM-1644); use ORCA_* or HOMELAB_*" % (h, PREFIX)
             for h in sorted(prefix_hits)]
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
