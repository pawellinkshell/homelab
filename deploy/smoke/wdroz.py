#!/usr/bin/env python3
"""Deploy an app stack, smoke-test it, roll it back on failure (HOM-174).

    python3 scripts/smoke/wdroz.py <stack>      # e.g. homepage, paperless

Steps: `ssh pve-op app-deploy <stack>`; when files were installed, the stack's smoke checks
(scripts/smoke/smoke.py) run up to ATTEMPTS times, WAIT s apart, because containers need a
moment after `up -d`. A failed check, or app-deploy reporting "files installed, then ..."
(compose up failed or a container is not running), runs `ssh pve-op app-rollback <stack>`
and smoke again, and the exit code is 1. Exit 0: deployed (or nothing to do) and smoke has
no ❌. Exit 1 = smoke ❌ (rolled back, or the stack was broken before). Any other app-deploy
failure (denied, busy, fetch failed, files restored by pve-op) is not a smoke result: its pve-op
code passes through, and a pve-op code of 1 becomes DEPLOY_FAILED (5). Stacks without smoke
checks only get a warning. The agent runs this instead of a bare
app-deploy (CLAUDE.md: class B → deploy and verify).

Each smoke attempt also checks the stack's containers over SSH to the stack's CT (HOM-213;
manifest "ct": 101 → `ssh docker`, 109 → `ssh krytyczne`, HOM-367): a container
"(unhealthy)" or still "(health: starting)" is ❌ (while only "starting" fails, up to
STARTING_EXTRA more attempts follow: slow healthchecks and migrations), and stacks in PROBES run a probe script inside
a container (Paperless: a real Gotenberg conversion with Paperless's own client, the lesson of
HOM-214, where Gotenberg 9 ran fine but Paperless could not talk to it). Without SSH access
these checks are ⏭️.
"""
import json
import os
import shlex
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # python3 -I skips it (HOM-304)
import smoke  # noqa: E402

ATTEMPTS = 3
STARTING_EXTRA = 6  # more attempts, WAIT s apart, while the only ❌ is "health: starting"
DEPLOY_FAILED = 5
WAIT = 30
SSH_TIMEOUT = 1200  # app-deploy: fetch + compose up (600 s) + state check (60 s), with margin
HERE = os.path.dirname(os.path.abspath(__file__))
DOCKER_TIMEOUT = 180
# stack: (container, probe file next to this script, check label)
PROBES = {"paperless": ("paperless-webserver-1", "sonda_paperless_gotenberg.py",
                        "konwersja Gotenberg")}
NO_SMOKE = {"ezviz-proxy": "brak testu smoke (proxy bez własnej strony); sprawdź dzwonek w HA",
            "wymiana": "brak testu smoke (HOM-257); sprawdź `docker compose ps` i https://wymiana.tail5ef6d5.ts.net/health",
            "tailnet": "brak testu smoke (HOM-296); sprawdź `docker compose ps` i adresy *.tail5ef6d5.ts.net z deploy/tailnet/README.md",
            "metryki": "brak testu smoke (HOM-360; zbieracz bez strony, stan widzi magazyn w CT 109); "
                       "sprawdź healthcheck kontenera `metryki` i http://192.168.51.12:8180/zdrowie",
            "wud-krytyczne": "brak testu smoke (HOM-368; API za tokenem, stos w CT 109); "
                             "sprawdź `docker compose ps` w CT 109 i wiersz „WUD (CT 109)” w kafelku „Aplikacje”",
            # HOM-417: stacks without a gate health path yet (HOM-492)
            "zdrowie": "brak testu smoke (HOM-492; bez ścieżki w bramce); sprawdź `docker compose ps` "
                       "i Grafanę http://192.168.51.12:8150/api/health",
            "beets": "brak testu smoke (bez strony WWW, tylko pętla importu); sprawdź `docker compose ps` "
                     "i `docker logs --tail 20 beets`",
            "immich-power-tools": "brak testu smoke (HOM-492; bez ścieżki w bramce); sprawdź "
                                  "`docker compose ps` i http://192.168.51.12:8001/"}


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


SSH_HOSTS = {"101": "docker", "109": "krytyczne"}  # manifest "ct" → ssh alias (HOM-367)


def ssh_host(stack):
    """ssh alias of the CT that runs <stack>: deploy/<stack>/manifest.json "ct", default 101.

    The manifest comes from this checkout (scripts/smoke) or, for the installed copy in
    /usr/local/lib/homelab-smoke (homelab-renowacja), from the checkout in ~/homelab."""
    for root in (os.path.join(HERE, "..", ".."), os.path.expanduser("~/homelab")):
        try:
            with open(os.path.join(root, "deploy", stack, "manifest.json"), encoding="utf-8") as f:
                return SSH_HOSTS.get(str(json.load(f).get("ct", "101")), "docker")
        except (OSError, ValueError):
            continue
    return "docker"


def docker(args, stdin=None, host="docker"):
    """(rc, output) of a command run over `ssh <host>` (docker = CT 101); rc 255 = no SSH access."""
    try:
        r = subprocess.run(["ssh", host, shlex.join(args)], input=stdin, capture_output=True,
                           text=True, timeout=DOCKER_TIMEOUT)
    except subprocess.TimeoutExpired:
        return 124, f"brak odpowiedzi po {DOCKER_TIMEOUT} s"
    except OSError as e:
        return 255, str(e)
    return r.returncode, ((r.stdout or "") + (r.stderr or "")).strip()


def result(stack, label, ok, detail):
    return {"stack": stack, "check": label, "result": ok, "detail": detail}


def health(stack):
    """Container health of the compose project <stack> (/opt/<stack>)."""
    host = ssh_host(stack)
    rc, out = docker(["docker", "ps", "-a", "--filter",
                      f"label=com.docker.compose.project={stack}",
                      "--format", "{{.Names}}\t{{.Status}}"], host=host)
    if rc == 255:
        return result(stack, "kontenery", "SKIP", f"brak `ssh {host}`: {out[:100]}")
    if rc != 0:
        return result(stack, "kontenery", "FAIL", f"docker ps (kod {rc}): {out[:150]}")
    rows = [x.split("\t", 1) for x in out.splitlines() if "\t" in x]
    bad = [f"{n} {st}" for n, st in rows
           if "unhealthy" in st or "health: starting" in st or not st.startswith("Up")]
    if bad:
        return result(stack, "kontenery", "FAIL", "; ".join(bad)[:200])
    if not rows:
        return result(stack, "kontenery", "SKIP", "brak kontenerów projektu")
    return result(stack, "kontenery", "PASS", f"{len(rows)} działa, żaden nie jest unhealthy")


def probe(stack):
    container, name, label = PROBES[stack]
    with open(os.path.join(HERE, name), encoding="utf-8") as f:
        code = f.read()
    host = ssh_host(stack)
    rc, out = docker(["docker", "exec", "-i", container, "python3", "-"], stdin=code, host=host)
    if rc == 255:
        return result(stack, label, "SKIP", f"brak `ssh {host}`: {out[:100]}")
    return result(stack, label, "PASS" if rc == 0 else "FAIL", (out or f"kod {rc}")[-200:])


def run_checks(stack):
    results = smoke.run([stack]) if stack in smoke.STACKS else []
    results.append(health(stack))
    if stack in PROBES:
        results.append(probe(stack))
    return results


def check(stack, attempts=ATTEMPTS, wait=WAIT):
    """Smoke the stack until it has no FAIL; return the last results."""
    i = 0
    while True:
        if i:
            time.sleep(wait)
        results = run_checks(stack)
        i += 1
        if not failed(results):
            break
        if i >= attempts + (STARTING_EXTRA if only_starting(results) else 0):
            break
    print(smoke.report(results), flush=True)
    return results


def failed(results):
    return any(r["result"] == "FAIL" for r in results)


def only_starting(results):
    bad = [r for r in results if r["result"] == "FAIL"]
    return bool(bad) and all(r["check"] == "kontenery" and "health: starting" in r["detail"]
                             and "unhealthy" not in r["detail"] for r in bad)


def rollback(stack, why):
    print(f"wdroz: {why} → wycofuję", file=sys.stderr, flush=True)
    rc, _ = pve_op("app-rollback", stack)
    if rc != 0:
        print(f"wdroz: app-rollback nie zadziałał (kod {rc}): popraw ręcznie, "
              f"kopie poprzednich plików podaje app-deploy", file=sys.stderr)
        return 1
    if failed(check(stack)):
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
        return DEPLOY_FAILED if rc == 1 else rc
    if "shadow: nothing installed" in out:
        print("wdroz: pve-op w trybie shadow: nic nie wdrożono, smoke pominięty")
        return 0
    installed = "nothing to do" not in out
    if stack not in smoke.STACKS:
        print(f"wdroz: {stack}: {NO_SMOKE.get(stack, 'brak testu smoke')}; "
              f"sprawdzam tylko kontenery", file=sys.stderr)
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
