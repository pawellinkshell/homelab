#!/usr/bin/env python3
"""Deploy an app stack, smoke-test it, roll it back on failure (HOM-174).

    python3 scripts/smoke/wdroz.py <stack>      # e.g. homepage, paperless

Steps: `ssh pve-op app-deploy <stack>`; when files were installed, the stack's smoke checks
(scripts/smoke/smoke.py) run up to ATTEMPTS times, WAIT s apart, because containers need a
moment after `up -d`. A failed check, or app-deploy reporting "files installed, then ..."
(compose up failed or a container is not running), runs `ssh pve-op app-rollback <stack>`
and smoke again, and the exit code is 1. Exit 0: deployed (or nothing to do) and smoke has
no ❌. Stacks without smoke checks only get a warning. The agent runs this instead of a bare
app-deploy (CLAUDE.md: class B → deploy and verify).
"""
import subprocess
import sys
import time

import smoke

ATTEMPTS = 3
WAIT = 30
SSH_TIMEOUT = 1200  # app-deploy: fetch + compose up (600 s) + state check (60 s), with margin
NO_SMOKE = {"ezviz-proxy": "brak testu smoke (proxy bez własnej strony); sprawdź dzwonek w HA"}


def pve_op(op, stack):
    """Run one lane-1 op; echo its output; return (rc, stdout + stderr). rc 124 = no answer."""
    print(f"$ ssh pve-op {op} {stack}", flush=True)
    try:
        r = subprocess.run(["ssh", "pve-op", op, stack], capture_output=True, text=True,
                           timeout=SSH_TIMEOUT)
    except subprocess.TimeoutExpired:
        print(f"wdroz: {op} {stack} bez odpowiedzi po {SSH_TIMEOUT} s; stan nieznany: "
              f"sprawdź `ssh pve-op recent 5` i `ssh pve-op app-diff {stack}`", file=sys.stderr)
        return 124, ""
    out = (r.stdout or "") + (r.stderr or "")
    print(out.rstrip(), flush=True)
    return r.returncode, out


def check(stack, attempts=ATTEMPTS, wait=WAIT):
    """Smoke the stack until it has no FAIL; return the last results."""
    for i in range(attempts):
        if i:
            time.sleep(wait)
        results = smoke.run([stack])
        if not any(r["result"] == "FAIL" for r in results):
            break
    print(smoke.report(results), flush=True)
    return results


def failed(results):
    return any(r["result"] == "FAIL" for r in results)


def rollback(stack, why):
    print(f"wdroz: {why} → wycofuję", file=sys.stderr, flush=True)
    rc, _ = pve_op("app-rollback", stack)
    if rc != 0:
        print(f"wdroz: app-rollback nie zadziałał (kod {rc}): popraw ręcznie, "
              f"kopie poprzednich plików podaje app-deploy", file=sys.stderr)
        return 1
    if stack in smoke.STACKS and failed(check(stack)):
        print("wdroz: po wycofaniu smoke nadal ma ❌: problem nie leży w tym wdrożeniu",
              file=sys.stderr)
    return 1


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) != 1 or argv[0].startswith("-"):
        print(__doc__.strip().splitlines()[2].strip(), file=sys.stderr)
        return 2
    stack = argv[0]
    rc, out = pve_op("app-deploy", stack)
    if rc != 0:
        if "files installed, then" in out:
            return rollback(stack, "app-deploy zainstalował pliki, ale stos nie działa")
        return rc
    if "shadow: nothing installed" in out:
        print("wdroz: pve-op w trybie shadow: nic nie wdrożono, smoke pominięty")
        return 0
    installed = "nothing to do" not in out
    if stack not in smoke.STACKS:
        print(f"wdroz: {stack}: {NO_SMOKE.get(stack, 'brak testu smoke')}", file=sys.stderr)
        return 0
    results = check(stack)
    if not failed(results):
        return 0
    if installed:
        return rollback(stack, "smoke ma ❌ po wdrożeniu")
    print("wdroz: nic nie wdrożono, a smoke ma ❌: stos był zepsuty już wcześniej",
          file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
