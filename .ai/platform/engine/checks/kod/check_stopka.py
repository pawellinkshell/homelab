#!/usr/bin/env python3
"""No Claude Code PR footer (HOM-613) and no commit trailer (HOM-650).

Fails when:
- `.claude/settings.json` does not keep `"attribution": {"pr": "", "commit": ""}`,
- a tracked file (except recorded data under .ai/platform/engine/jev/kod/data/) contains the footer
  „🤖 Generated with [Claude Code]” followed by its link, e.g. a script that appends it to a PR body.

Run: python3 .ai/platform/engine/checks/kod/check_stopka.py (from the repo root).
"""
import json
import re
import subprocess
import sys

FOOTER = re.compile(r"Generated with \[Claude Code\]\(https")
SKIP = (".ai/platform/engine/jev/kod/data/",)
SETTINGS = ".claude/settings.json"


def settings_errors(text):
    try:
        att = json.loads(text).get("attribution", {})
        pr, commit = att.get("pr"), att.get("commit")
    except (ValueError, AttributeError):
        return ["%s: not valid JSON" % SETTINGS]
    if pr == "" and commit == "":
        return []
    return ['%s: needs "attribution": {"pr": "", "commit": ""} (HOM-613, HOM-650)' % SETTINGS]


def footer_errors(files, read):
    errs = []
    for f in files:
        if f.startswith(SKIP):
            continue
        try:
            text = read(f)
        except (OSError, UnicodeDecodeError):
            continue
        for n, line in enumerate(text.splitlines(), 1):
            if FOOTER.search(line):
                errs.append("%s:%d: Claude Code PR footer (HOM-613)" % (f, n))
    return errs


def main():
    files = subprocess.run(["git", "ls-files"], capture_output=True, text=True,
                           check=True).stdout.split()
    read = lambda f: open(f, encoding="utf-8").read()  # noqa: E731
    errs = settings_errors(read(SETTINGS)) + footer_errors(files, read)
    for e in errs:
        print("FAIL " + e)
    print("stopka: %s" % ("OK" if not errs else "%d error(s)" % len(errs)))
    return 1 if errs else 0


if __name__ == "__main__":
    sys.exit(main())
