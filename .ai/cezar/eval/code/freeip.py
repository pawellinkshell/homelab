"""Eval fixture for the agent regression suite (HOM-75): pick a static address for a new host.

This file has deliberate bugs. The `code` case of the Cezar workflow `agent-eval` asks an
agent to fix them in its own run worktree; the fix is never committed. Do not fix it on main.
"""

FIRST, LAST = 16, 99  # CLAUDE.md: static addresses come from .16–.99


def first_free(used, net="192.168.51"):
    """Return the first free address `<net>.N` with N in FIRST..LAST.

    `used` holds addresses already taken.
    """
    taken = sorted(used)
    for host in range(FIRST, LAST):
        ip = "%s.%d" % (net, host)
        if ip not in taken:
            return ip
    return None
