#!/usr/bin/env python3
"""Deploy an app stack or a host component, smoke-test it, roll it back on failure (HOM-174, HOM-581).

    python3 scripts/smoke/wdroz.py [--renovate] <stack|component>      # e.g. homepage, paperless, bramka

One entry for both (HOM-581): a name in pve-op `[deploy] components` (deploy/pve-op/policy.toml)
is a host component: `ssh pve-op deploy-diff` (nothing to do → no deploy), `ssh pve-op deploy`,
the component's smoke checks when smoke.STACKS has them (else pve-op's own `systemctl is-active`
after the restart is the check), and on ❌ or "files installed, then ..." `ssh pve-op
deploy-rollback <component>` (HOM-581, class C) and smoke again. Everything below about stacks
holds for components too, except the container check (a component has no compose project).
Every run but shadow ends with one `deployments.smoke.finished` event in the agent ledger
(`scripts/agent/zdarzenie`, data: stos, rodzaj, sha, wdrozono, wynik, bledy, wycofano,
po_wycofaniu, powod, rc); a ledger error is only a warning.

Steps: `ssh pve-op app-deploy <stack>`; when files were installed, the stack's smoke checks
(scripts/smoke/smoke.py) run up to ATTEMPTS times, WAIT s apart, because containers need a
moment after `up -d`. A failed check, or app-deploy reporting "files installed, then ..."
(compose up failed or a container is not running), runs `ssh pve-op app-rollback <stack>`
and smoke again, and the exit code is 1. Exit 0: deployed (or nothing to do) and smoke has
no ❌. Exit 1 = smoke ❌ (rolled back, or the stack was broken before). Exit 6 (only with --renovate):
app-diff lists a file besides docker-compose.yml, nothing was deployed. Any other app-deploy
failure (denied, busy, fetch failed, files restored by pve-op) is not a smoke result: its pve-op
code passes through, and a pve-op code of 1 becomes DEPLOY_FAILED (5). An app-deploy, deploy or
rollback SSH call with no answer in its limit leaves the host in an unknown state (HOM-1265):
UNKNOWN_STATE is printed and the exit code is 1 (renowacja holds the stack). With --renovate,
zdrowie whose running Grafana image changed during app-deploy (main moved) prints GRAFANA_MOVED,
is not rolled back and exits 1; an unreadable image before it exits 124, nothing deployed (HOM-1613). A smoke pass still
running after PASS_MAX is a ❌. Stacks without smoke
checks only get a warning. The agent runs this instead of a bare
app-deploy (CLAUDE.md: class B → deploy and verify).

Each smoke attempt also checks the stack's containers over SSH to the stack's CT (HOM-213;
manifest "ct": 101 → `ssh docker`, 109 → `ssh krytyczne`, HOM-367): a container
"(unhealthy)" or still "(health: starting)" is ❌ (while only "starting" fails, up to
STARTING_EXTRA more attempts follow: slow healthchecks and migrations), and stacks in PROBES run a probe script inside
a container (Paperless: a real Gotenberg conversion with Paperless's own client, the lesson of
HOM-214, where Gotenberg 9 ran fine but Paperless could not talk to it). Without SSH access
these checks are ⏭️.

Each attempt also runs the stack's browser checks (e2e.py STOSY, HOM-561): the page opens with
its element, no console error and no failed or 5xx request from its own origin. A ❌ there
rolls back like a smoke ❌; a browser that does not answer is ⏭️.
"""
import json
import os
import re
import shlex
import subprocess
import sys
import threading
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # python3 -I skips it (HOM-304)
import smoke  # noqa: E402
import e2e  # noqa: E402  (imports the same smoke module)
import stosy  # noqa: E402

ATTEMPTS = 3
STARTING_EXTRA = 6  # more attempts, WAIT s apart, while the only ❌ is "health: starting"
DEPLOY_FAILED = 5
MANUAL_FILES = 6  # not a pve-op exit (1-4), not DEPLOY_FAILED; --renovate: app-diff lists files besides docker-compose.yml, nothing deployed (HOM-1192)
WAIT = 30
# app-deploy and app-rollback: pve-op compose_up = build (900 s) + up -d (600 s) + one restart step
# (120 s) + state check (60 s) = 1680 s, with margin; test_wdroz checks the sum (HOM-1448)
SSH_TIMEOUT = 1800
HERE = os.path.dirname(os.path.abspath(__file__))
DOCKER_TIMEOUT = 180
# HOM-1192, HOM-1241: one budget for app-diff, deploy, smoke and rollback; renowacja kills wdroz.py
# at WDROZ_TIMEOUT (5400 s), so it must end earlier. A deploy starts only with its full SSH_TIMEOUT
# and AFTER_DEPLOY left: a smoke pass, the rollback (ROLLBACK_RESERVE) and a smoke pass after it.
BUDGET = 5100
ROLLBACK_RESERVE = SSH_TIMEOUT
# hard limit of one run_checks pass (run_pass, HOM-1265): smoke + e2e (BUDGET 150) + docker ps and
# probe (DOCKER_TIMEOUT 180 each) fit in it; raise it with those timeouts
PASS_MAX = 600
UNKNOWN_STATE = "stan nieznany po limicie SSH"  # renowacja.py has the same marker
GRAFANA_MOVED = "obraz Grafany zmienił się w trakcie wdrożenia"  # renowacja.py has the same marker
AFTER_DEPLOY = PASS_MAX + ROLLBACK_RESERVE + PASS_MAX
_deadline = time.monotonic() + BUDGET
# stack: (container, probe file next to this script, check label)
PROBES = {"paperless": ("paperless-webserver-1", "sonda_paperless_gotenberg.py",
                        "konwersja Gotenberg")}
# Hint printed for a stack without smoke checks. Empty since HOM-583: every [apps] stack and
# [deploy] component has checks in smoke.STACKS (test_smoke.py fails on a new one without them).
NO_SMOKE = {}


def pve_op(op, stack):
    """Run one lane-1 op; echo its output; return (rc, stdout + stderr). rc 124 = no answer; for
    an op that changes the host the output then carries UNKNOWN_STATE."""
    reserve = PASS_MAX if op.endswith("rollback") else AFTER_DEPLOY
    timeout = min(SSH_TIMEOUT, int(_deadline - time.monotonic() - reserve))
    if timeout <= 0 or (op in ("app-deploy", "deploy") and timeout < SSH_TIMEOUT):  # a cut deploy = unknown state
        print(f"wdroz: {op} {stack}: budżet czasu wyczerpany, nie uruchamiam", file=sys.stderr)
        return 124, ""
    print(f"$ ssh pve-op {op} {stack}", flush=True)
    try:
        r = subprocess.run(["ssh", "pve-op", op, stack], capture_output=True, text=True,
                           timeout=timeout)
    except subprocess.TimeoutExpired:
        changes = not op.endswith("diff")
        msg = (f"wdroz: {op} {stack} bez odpowiedzi po {timeout} s; "
               f"{UNKNOWN_STATE if changes else 'nic nie zmieniono'}: "
               f"sprawdź `ssh pve-op recent 5` i `ssh pve-op app-diff {stack}`")
        print(msg, file=sys.stderr)
        return 124, msg if changes else ""
    out = (r.stdout or "") + (r.stderr or "")
    print(out.rstrip(), flush=True)
    return r.returncode, out


# HOM-625: CT 101 alias; "docker-op" = the closed-list key (ct101-op), "docker" = the full key.
CT101 = os.environ.get("WDROZ_SSH_HOST", "docker")
SSH_HOSTS = {"101": CT101, "109": "krytyczne"}  # manifest "ct" → ssh alias (HOM-367)


def ssh_host(stack):
    """ssh alias of the CT that runs <stack>: its manifest.json "ct" (stosy.py), default 101.

    The manifest comes from this checkout (scripts/smoke) or, for the installed copy in
    /usr/local/lib/homelab-smoke (homelab-renowacja), from the checkout in ~/homelab."""
    for root in (os.path.join(HERE, "..", ".."), os.path.expanduser("~/homelab")):
        try:
            # root always explicit: stosy.REPO means nothing for the installed copy
            with open(os.path.join(root, stosy.manifest(stack, root=root)), encoding="utf-8") as f:
                return SSH_HOSTS.get(str(json.load(f).get("ct", "101")), CT101)
        except (OSError, ValueError):
            continue
    return CT101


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
    if host.endswith("-op"):  # HOM-625: ct101-op closed list
        rc, out = docker(["ps", stack], host=host)
    else:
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
    if host.endswith("-op"):  # HOM-625: ct101-op pipes its own installed copy of the probe
        rc, out = docker(["sonda", stack], host=host)
    else:
        rc, out = docker(["docker", "exec", "-i", container, "python3", "-"], stdin=code, host=host)
    if rc == 255:
        return result(stack, label, "SKIP", f"brak `ssh {host}`: {out[:100]}")
    return result(stack, label, "PASS" if rc == 0 else "FAIL", (out or f"kod {rc}")[-200:])


def grafana_image():
    """Image of the running Grafana container, None when unreadable (HOM-1613)."""
    rc, out = docker(["docker", "inspect", "-f", "{{.Config.Image}}", "zdrowie-grafana-1"],
                     host=ssh_host("zdrowie"))
    return out if rc == 0 else None


def grafana_blocks(running, sha):
    """Why app-deploy of zdrowie must not start: the commit app-diff read holds another Grafana image
    than the running one, or one of them is unknown (HOM-1613). None = go."""
    import renowacja
    if running is None or sha is None:
        return "obraz Grafany nieznany"
    try:
        repo = renowacja.grafana_w_repo(sha)
    except (renowacja.Fail, OSError, subprocess.SubprocessError, ValueError, KeyError) as e:
        return f"obraz Grafany nieznany ({e})"
    return None if repo == [running] else f"commit {sha} ma inny obraz Grafany niż działający"


def run_checks(stack):
    results = smoke.run([stack]) if stack in smoke.STACKS else []
    results = results + e2e.run_stos(stack)  # HOM-561: the stack's pages in the agent browser
    if kind(stack) == "komponent":  # a host component has no compose project; its units were
        return results              # checked by pve-op deploy (systemctl is-active)
    if not any(r["check"] == "kontenery" for r in results):  # HOM-583: smoke may check them already
        results.append(health(stack))
    if stack in PROBES:
        results.append(probe(stack))
    return results


def run_pass(stack):
    """run_checks cut after PASS_MAX (HOM-1265): (results, cut). A hung pass is a ❌."""
    box = []

    def work():
        try:
            box.append((run_checks(stack), None))
        except BaseException as e:  # noqa: BLE001 - raised again in the caller
            box.append((None, e))
    # shortcut: the cut thread is not killed (it dies with the process); a process per pass if it
    # ever disturbs the pass after the rollback
    t = threading.Thread(target=work, daemon=True)
    t.start()
    t.join(PASS_MAX)
    if t.is_alive():
        return [result(stack, "przebieg testów", "FAIL", f"nie skończył się w {PASS_MAX} s")], True
    results, error = box[0]
    if error:
        raise error
    return results, False


def check(stack, attempts=ATTEMPTS, wait=WAIT, reserve=ROLLBACK_RESERVE + PASS_MAX):
    """Smoke the stack until it has no FAIL; return the last results. No retry starts that would
    end within `reserve` of the deadline (after a deploy: the rollback and its smoke pass)."""
    i, last = 0, 0.0
    while True:
        if i:
            time.sleep(wait)
        t0 = time.monotonic()
        results, cut = run_pass(stack)
        last = max(time.monotonic() - t0, PASS_MAX)  # the next pass may take its worst case
        i += 1
        if cut or not failed(results):  # no second pass beside a hung one
            break
        if i >= attempts + (STARTING_EXTRA if only_starting(results) else 0):
            break
        if time.monotonic() + wait + last >= _deadline - reserve:
            break
    print(smoke.report(results), flush=True)
    return results


def failed(results):
    return any(r["result"] == "FAIL" for r in results)


def only_starting(results):
    bad = [r for r in results if r["result"] == "FAIL"]
    return bool(bad) and all(r["check"] == "kontenery" and "health: starting" in r["detail"]
                             and "unhealthy" not in r["detail"] for r in bad)


def rollback(stack, why, ev):
    op = "deploy-rollback" if kind(stack) == "komponent" else "app-rollback"
    print(f"wdroz: {why} → wycofuję", file=sys.stderr, flush=True)
    ev["powod"] = why
    if ev["wynik"] == "brak":  # deploy failed before smoke: the failure is the result
        ev.update(wynik="fail", bledy=[why])
    rc, out = pve_op(op, stack)
    if rc != 0:
        ev["wycofano"] = False
        if UNKNOWN_STATE in out:
            return 1
        hint = ("pve-op nie zna jeszcze deploy-rollback (HOM-581, klasa C): poprzednie pliki "
                "podaje `deploy`" if op == "deploy-rollback" and "unknown operation" in out
                else "kopie poprzednich plików podaje " + ("deploy" if op == "deploy-rollback"
                                                           else "app-deploy"))
        print(f"wdroz: {op} nie zadziałał (kod {rc}): popraw ręcznie, {hint}", file=sys.stderr)
        return 1
    ev["wycofano"] = True
    after = check(stack, reserve=0)
    ev["po_wycofaniu"] = "fail" if failed(after) else "ok"
    if failed(after):
        print("wdroz: po wycofaniu smoke nadal ma ❌: problem nie leży w tym wdrożeniu",
              file=sys.stderr)
    return 1


def policy():
    """pve-op policy.toml of this checkout or of ~/homelab (installed copy); {} if none."""
    import tomllib
    for root in (os.path.join(HERE, "..", ".."), os.path.expanduser("~/homelab")):
        try:
            path = os.path.join(root, stosy.katalog("pve-op", root=root), "policy.toml")
            with open(path, "rb") as f:
                return tomllib.load(f)
        except (OSError, ValueError):
            continue
    return {}


def kind(name):
    """"komponent" for a pve-op `deploy` component, else "stos" (an `[apps]` stack; unknown
    names go to app-deploy, which refuses them)."""
    comps = policy().get("deploy", {}).get("components", [])
    return "komponent" if name in comps else "stos"


def ledger(ev):
    """One deployments.smoke.finished event per run in the agent ledger (HOM-581); never fails the deploy."""
    for root in (os.path.join(HERE, "..", ".."), os.path.expanduser("~/homelab")):
        tool = os.path.join(root, "scripts", "agent", "zdarzenie")
        if os.path.isfile(tool):
            break
    else:
        print("wdroz: brak scripts/agent/zdarzenie: wynik nie trafił do dziennika", file=sys.stderr)
        return
    try:
        r = subprocess.run([sys.executable, "-I", tool, "dodaj", "deployments.smoke.finished",
                            "--source", "wdroz", "--data", json.dumps(ev, ensure_ascii=False)],
                           capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.TimeoutExpired) as e:
        print(f"wdroz: dziennik niedostępny ({e}): wynik nie trafił do dziennika", file=sys.stderr)
        return
    if r.returncode != 0:
        print(f"wdroz: dziennik odmówił (kod {r.returncode}): {(r.stderr or '').strip()[-200:]}",
              file=sys.stderr)


def summary(results):
    bad = [f"{r['stack']}/{r['check']}" for r in results if r["result"] == "FAIL"]
    return {"wynik": "fail" if bad else "ok" if results else "brak", "bledy": bad[:10],
            "kontrole": len(results)}


def sha_of(out):
    m = re.search(r"origin/main ([0-9a-f]{7,40})", out)
    return m.group(1)[:12] if m else None


def deploy(stack, ev, renovate=False):
    """diff (components), deploy, smoke, rollback on ❌. Fills ev; returns the exit code."""
    comp = ev["rodzaj"] == "komponent"
    op = "deploy" if comp else "app-deploy"
    rc, out = pve_op("deploy-diff" if comp else "app-diff", stack)  # fails early on a bad policy or CT
    if rc != 0:
        ev["etap"] = "diff"
        return DEPLOY_FAILED if rc == 1 else rc
    if renovate and not comp:  # HOM-1192: Renovate's compose bump is automatic, other files wait for the agent
        manual = [parts[1] for parts in (ln.split() for ln in out.splitlines())
                  if len(parts) > 1 and parts[0] in ("new", "changed")
                  and os.path.basename(parts[1]) != "docker-compose.yml"]
        if manual:
            ev["etap"] = "pliki"
            print(f"wdroz: ręczne pliki czekają ({', '.join(manual)}): nic nie wdrożono", file=sys.stderr)
            return MANUAL_FILES
    if comp:
        ev["sha"] = sha_of(out)
        installed = "nothing to do" not in out
    # HOM-1613: app-deploy installs main as it is now, maybe newer than the one renowacja read
    guard = renovate and stack == "zdrowie"
    before = grafana_image() if guard else None
    if guard:
        why = grafana_blocks(before, sha_of(out))
        if why:  # 124 = retry: the next pass reads main again and asks the owner
            print(f"wdroz: {why}: nic nie wdrożono", file=sys.stderr)
            ev["etap"] = "grafana"
            return 124
    if not comp or installed:
        rc, out = pve_op(op, stack)
        ev["sha"] = sha_of(out) or ev.get("sha")
        if UNKNOWN_STATE in out:  # HOM-1265: it may still be running; no rollback, no retry
            ev.update(etap=op, powod=f"{op}: {UNKNOWN_STATE}")
            return 1
        # shortcut: main can still move between app-diff and app-deploy (seconds); this only detects
        # it. Upgrade: app-deploy pinned to a commit in pve-op.
        if guard and (rc == 0 or "files installed, then" in out) and grafana_image() != before:
            # no rollback: the old Grafana would start on a database the new one may have migrated
            ev.update(etap=op, wdrozono=True, powod=GRAFANA_MOVED)
            print(f"wdroz: {GRAFANA_MOVED}: nie wycofuję, baza mogła się zmigrować bez kopii",
                  file=sys.stderr)
            return 1
        if rc != 0:
            if "files installed, then" in out:
                ev["wdrozono"] = True
                return rollback(stack, f"{op} zainstalował pliki, ale "
                                       f"{'jednostka' if comp else 'stos'} nie działa", ev)
            ev["etap"] = op
            return DEPLOY_FAILED if rc == 1 else rc
        if "shadow: nothing installed" in out:
            ev["etap"] = "shadow"
            print("wdroz: pve-op w trybie shadow: nic nie wdrożono, smoke pominięty")
            return 0
        installed = "nothing to do" not in out
    ev["wdrozono"] = installed
    if stack not in smoke.STACKS:
        how = "jednostki sprawdził pve-op deploy" if comp else "sprawdzam tylko kontenery"
        print(f"wdroz: {stack}: {NO_SMOKE.get(stack, 'brak testu smoke')}; {how}", file=sys.stderr)
    results = check(stack)
    ev.update(summary(results))
    if not failed(results):
        return 0
    if installed:
        return rollback(stack, "smoke ma ❌ po wdrożeniu", ev)
    print(f"wdroz: nic nie wdrożono, a smoke ma ❌: "
          f"{'komponent' if comp else 'stos'} był zepsuty już wcześniej", file=sys.stderr)
    return 1


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    renovate = argv[:1] == ["--renovate"]
    argv = argv[renovate:]
    if len(argv) != 1 or argv[0].startswith("-"):
        print(__doc__.strip().splitlines()[2].strip(), file=sys.stderr)
        return 2
    stack = argv[0]
    global _deadline
    _deadline = time.monotonic() + BUDGET
    ev = {"stos": stack, "rodzaj": kind(stack), "sha": None, "wdrozono": False,
          "wynik": "brak", "wycofano": None}
    rc = deploy(stack, ev, renovate)
    ev["rc"] = rc
    if ev.get("etap") != "shadow":
        ledger(ev)
    return rc


if __name__ == "__main__":
    sys.path.insert(0, os.path.join(HERE, "..", "agent"))
    try:
        import zdalnie  # HOM-757: on the owner's laptop the deploy and smoke run in CT 103
    except ModuleNotFoundError:  # the installed copy (homelab-renowacja) has no scripts/agent
        pass
    else:
        zdalnie.przekaz("wdroz", sys.argv[1:])
    sys.exit(main())
