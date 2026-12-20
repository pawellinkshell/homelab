#!/usr/bin/env python3
"""SessionStart hook (HOM-346): put the directory of the `claude` binary on PATH for Bash commands.

Background sessions started by .ai/platform/engine/handoff/kod/handoff call claude by absolute path, so
~/.local/bin may be missing from the PATH of their Bash tool. SessionStart hooks can append
`export` lines to $CLAUDE_ENV_FILE; the file is sourced before every Bash command.
"""
import os
import shutil
import sys

CANDIDATE = os.path.expanduser("~/.local/bin")


def main():
    env_file = os.environ.get("CLAUDE_ENV_FILE")
    if not env_file or shutil.which("claude"):
        return 0
    if not os.access(os.path.join(CANDIDATE, "claude"), os.X_OK):
        return 0
    try:
        with open(env_file, "a") as f:
            f.write('export PATH="%s:$PATH"\n' % CANDIDATE)
    except OSError:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
