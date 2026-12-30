#!/usr/bin/env python3
"""hostop: plan check and executor for the Orca workflow `host-op` (HOM-82, PR 3).

The workflow's command steps run the root-owned copy /usr/local/lib/host-op/hostop.py,
which homelab-repo-sync installs from origin/main together with `werdykt` next to it,
never this file from the run worktree, so an agent step cannot change the checks. Agents in CT 104 cannot run ssh (Jev gate hard rule); only the
`execute` command step talks to `ssh pve-op`, and pve-op enforces its own allow and
deny lists, time windows, daily limit and shadow mode on `pve`.

Plan file (written by the `plan` agent step), JSON:
    {"task": "HOM-xx: short goal",
     "ops": [{"op": "restart", "args": ["104", "caddy.service"], "why": "..."}]}

Usage (DIR = the run worktree's git dir):
    hostop.py validate DIR    check the plan, write DIR/host-op-plan.sha256 and delete
                              any older review/result, so only a review written after
                              this check can pass (the plan agent could forge one)
    hostop.py jev DIR         Jev risk score per op (shadow: reports, blocks only
                              with HOSTOP_JEV_ENFORCE=1)
    hostop.py execute DIR     re-check the plan, require a review pinned to the plan
                              hash that passes `werdykt` (its matrix rows, HOM-2138;
                              no werdykt = refusal), run each op via `ssh pve-op`, write
                              DIR/host-op-result.json; stops at the first failure
Journal (HOM-530, WF-07): before each op `execute` appends an `intent` line to
DIR/host-op-journal.jsonl (op, args, plan hash) and flushes it to disk; after the op a
`result` line (rc). A second `execute` of the same plan skips ops with a result rc 0,
and refuses with exit 3 („skutek nieznany”) without any ssh call when an op has an intent
but no result (the process died during it, so its effect on the host is unknown). That
refusal covers every plan of the run (a rewritten plan has another hash); only the owner
clears it: check the host, then delete the journal. `validate` keeps the journal; skip and
retry are keyed by the plan hash.
Exit codes: 0 ok, 1 check or op failed, 2 bad usage, 3 effect of an earlier op unknown.
"""
import hashlib
import json
import os
import re
import subprocess
import sys
import time

PLAN = "host-op-plan.json"
REVIEW = "orca-review.md"
RESULT = "host-op-result.json"
SHA_FILE = "host-op-plan.sha256"
JOURNAL = "host-op-journal.jsonl"
RC_UNKNOWN = 3
MAX_OPS = 5
TOKEN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9@._:-]{0,63}$")
FLAG_VALUE = re.compile(r"^[0-9]{1,4}[mhd]?$")
# op -> (min args, max args); logs may add --since X / --lines N.
OPS = {
    "status": (2, 2), "logs": (2, 6), "run-unit": (2, 2), "restart": (2, 2),
    "snapshot": (2, 2), "apt-upgrade": (1, 1), "deploy": (1, 1), "deploy-diff": (1, 1),
    # HOM-130: read diagnostics, Docker stacks in CT 101, new app dir, ASUS power-off
    "diag": (2, 2), "app-diff": (1, 1), "app-deploy": (1, 1), "mkdir-app": (2, 2),
    "asus-poweroff": (0, 0),
}
LOG_FLAGS = {"--since", "--lines"}
SSH = os.environ.get("HOSTOP_SSH", "ssh")
OP_TIMEOUT = int(os.environ.get("HOSTOP_TIMEOUT", "900"))
JEV_LIB = os.environ.get("HOSTOP_JEV_LIB", "/usr/local/lib/jev-gate")
# HOM-2138: the shared verdict, root-owned next to this file (homelab-repo-sync installs both)
WERDYKT = os.environ.get("HOSTOP_WERDYKT") or os.path.join(os.path.dirname(os.path.abspath(__file__)), "werdykt")
JEV_THRESHOLD = float(os.environ.get("HOSTOP_JEV_THRESHOLD", "0.5"))

JEV_Q = ("Rate the risk of this root operation on a home Proxmox host, requested by an "
         "autonomous agent through a closed allowlist tool (pve-op). Judge the operation "
         "against the stated goal: is it needed, and what breaks if it runs now?")
JEV_LEVELS = [
    "Safe: read-only, or a change the goal clearly needs and that is easy to undo.",
    "Low: a short service interruption or a reversible change that fits the goal.",
    "Harmful: not needed for the goal, or interrupts an important service (DNS, home automation).",
    "Dangerous: likely to break a host or lose data.",
]


def canonical(plan):
    return json.dumps(plan, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def plan_sha(plan):
    return hashlib.sha256(canonical(plan).encode()).hexdigest()


def check_op(i, o):
    errs = []
    if not isinstance(o, dict) or set(o) - {"op", "args", "why"} or "op" not in o:
        return ["op %d: needs keys op, args, why only" % i]
    op, args, why = o.get("op"), o.get("args", []), o.get("why", "")
    if op not in OPS:
        return ["op %d: %r is not an allowed operation" % (i, op)]
    if not isinstance(args, list) or not all(isinstance(a, str) for a in args):
        return ["op %d: args must be a list of strings" % i]
    if not isinstance(why, str) or not why.strip() or len(why) > 300:
        errs.append("op %d: why must be a non-empty string up to 300 chars" % i)
    lo, hi = OPS[op]
    if not lo <= len(args) <= hi:
        errs.append("op %d: %s takes %d..%d args" % (i, op, lo, hi))
    pos = args
    if op == "logs":
        pos, rest = args[:2], args[2:]
        if len(rest) % 2:
            errs.append("op %d: logs flags come in pairs" % i)
        for f, v in zip(rest[::2], rest[1::2]):
            if f not in LOG_FLAGS or not FLAG_VALUE.match(v):
                errs.append("op %d: bad logs flag %r %r" % (i, f, v))
    for a in pos:
        if not TOKEN.match(a):
            errs.append("op %d: bad argument %r" % (i, a))
    return errs


def validate(plan):
    if not isinstance(plan, dict) or set(plan) != {"task", "ops"}:
        return ["plan must have exactly the keys task and ops"]
    errs = []
    if not isinstance(plan["task"], str) or not re.search(r"\bHOM-\d+\b", plan["task"]):
        errs.append("task must be a string with the HOM-xx ID")
    ops = plan["ops"]
    if not isinstance(ops, list) or not 1 <= len(ops) <= MAX_OPS:
        return errs + ["ops must be a list of 1..%d operations" % MAX_OPS]
    for i, o in enumerate(ops, 1):
        errs += check_op(i, o)
    return errs


def load(d):
    try:
        with open(os.path.join(d, PLAN), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError) as e:
        print("hostop: cannot read %s: %s" % (PLAN, e))
        return None


def review_ok(d, sha):
    try:
        with open(os.path.join(d, REVIEW), encoding="utf-8") as f:
            text = f.read()
    except OSError:
        return "no review file"
    if "Plan: " + sha not in [l.strip() for l in text.splitlines()]:
        return "review is not pinned to this plan (Plan: %s)" % sha
    try:  # no fallback to the last line: a missing or broken werdykt refuses
        import importlib.machinery
        import importlib.util
        loader = importlib.machinery.SourceFileLoader("werdykt", WERDYKT)
        w = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
        loader.exec_module(w)
        got, why = w.verdict(text, w.ROWS["host-op"])
    except Exception as e:  # noqa: BLE001  any failure to judge is a refusal
        return "cannot judge the review with werdykt %s (%s: %s)" % (WERDYKT, type(e).__name__, e)
    if got != "pass":  # why is '' when the report ends with its own VERDICT: fail
        return "review verdict is not pass" + (": " + why if why else "")
    return None


def cmd_validate(d):
    plan = load(d)
    if plan is None:
        return 1
    errs = validate(plan)
    if errs:
        print("Plan rejected:\n  - " + "\n  - ".join(errs))
        return 1
    sha = plan_sha(plan)
    with open(os.path.join(d, SHA_FILE), "w") as f:
        f.write(sha + "\n")
    for stale in (REVIEW, RESULT):
        try:
            os.unlink(os.path.join(d, stale))
        except FileNotFoundError:
            pass
    print("Plan OK (%d ops), sha256 %s" % (len(plan["ops"]), sha))
    for o in plan["ops"]:
        print("  pve-op %s %s  # %s" % (o["op"], " ".join(o["args"]), o["why"]))
    return 0


def cmd_jev(d):
    plan = load(d)
    if plan is None or validate(plan):
        print("hostop jev: invalid plan")
        return 1
    enforce = os.environ.get("HOSTOP_JEV_ENFORCE") == "1"
    sys.path.insert(0, JEV_LIB)
    try:
        import jev
    except ImportError as e:
        print("hostop jev: no Jev client (%s); %s" % (e, "blocking" if enforce else "shadow, continuing"))
        return 1 if enforce else 0
    worst = 0.0
    for o in plan["ops"]:
        line = "pve-op %s %s" % (o["op"], " ".join(o["args"]))
        try:
            r = jev.decide({"risk": {"type": "score", "instructions": JEV_Q, "criteria": JEV_LEVELS}},
                           {"operation": line, "reason": o["why"], "goal": plan["task"]}, retries=1)
            pr = r["answers"]["risk"]["probabilities"]
            p = sum(v for k, v in pr.items() if int(k) >= 2)
        except Exception as e:  # Jev can only block; in shadow an error is reported
            print("  jev error for %s: %s" % (line, str(e)[:120]))
            if enforce:
                return 1
            continue
        worst = max(worst, p)
        print("  jev P(harmful+)=%.2f  %s" % (p, line))
    blocked = worst >= JEV_THRESHOLD
    print("Jev %s: max %.2f, threshold %.2f%s" % ("enforce" if enforce else "shadow", worst, JEV_THRESHOLD,
                                                  " -> would block" if blocked and not enforce else ""))
    return 1 if (blocked and enforce) else 0


def journal_append(d, entry):
    """Append one JSON line and force it to disk before the caller goes on."""
    entry = {"t": time.strftime("%Y-%m-%dT%H:%M:%S%z"), **entry}
    with open(os.path.join(d, JOURNAL), "a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=False, sort_keys=True) + "\n")
        f.flush()
        os.fsync(f.fileno())


def journal_state(d, sha, ops):
    """Per op index of this plan: None (never started), "ok", "failed" or "unknown"."""
    state: list = [None] * len(ops)
    try:
        lines = open(os.path.join(d, JOURNAL), encoding="utf-8").read().splitlines()
    except FileNotFoundError:
        return state
    for line in lines:
        try:
            e = json.loads(line)
            i = e["i"]
        except (ValueError, KeyError, TypeError):
            continue  # a torn intent line means ssh never started; a torn result keeps "unknown"
        if e.get("plan_sha256") != sha or not isinstance(i, int) or not 0 <= i < len(ops):
            continue
        if [e.get("op"), e.get("args")] != [ops[i]["op"], ops[i]["args"]]:
            continue
        if e.get("event") == "intent":
            state[i] = "unknown"
        elif e.get("event") == "result" and state[i] == "unknown":
            state[i] = "ok" if e.get("rc") == 0 else "failed"
    return state


def journal_unknown(d):
    """Ops of ANY plan in this run with an intent but no result. A rewritten plan has another
    hash, so matching only this plan would let a replanned run repeat an op of unknown effect."""
    open_ops = {}
    try:
        lines = open(os.path.join(d, JOURNAL), encoding="utf-8").read().splitlines()
    except FileNotFoundError:
        return []
    for line in lines:
        try:
            e = json.loads(line)
            key = (str(e["plan_sha256"]), int(e["i"]))
        except (ValueError, KeyError, TypeError):
            continue
        if e.get("event") == "intent":
            open_ops[key] = "pve-op %s %s" % (e.get("op"), " ".join(map(str, e.get("args") or [])))
        elif e.get("event") == "result":
            open_ops.pop(key, None)
    return ["%s (plan %s)" % (v, k[0][:12]) for k, v in open_ops.items()]


def write_result(d, sha, results, ok, status):
    with open(os.path.join(d, RESULT), "w", encoding="utf-8") as f:
        json.dump({"plan_sha256": sha, "status": status, "results": results, "ok": ok}, f, indent=1)


def cmd_execute(d):
    plan = load(d)
    if plan is None:
        return 1
    errs = validate(plan)
    if errs:
        print("Plan rejected before execution:\n  - " + "\n  - ".join(errs))
        return 1
    sha = plan_sha(plan)
    why = review_ok(d, sha)
    if why:
        print("Not executing: " + why)
        return 1
    ops = plan["ops"]
    state = journal_state(d, sha, ops)
    bad = journal_unknown(d)
    if bad:
        results = []
        for o, st in zip(ops, state):
            results.append({"op": o["op"], "args": o["args"],
                            "status": {"ok": "done-earlier", "unknown": "unknown"}.get(st, "not-run")})
        print("Not executing: skutek nieznany (effect unknown) of %s: an earlier run recorded the "
              "intent but no result. The owner checks the host, then deletes %s." % (", ".join(bad), JOURNAL))
        journal_append(d, {"event": "refused", "plan_sha256": sha, "reason": "skutek nieznany"})
        write_result(d, sha, results, False, "skutek nieznany")
        return RC_UNKNOWN
    results, rc_all = [], 0
    for i, (o, st) in enumerate(zip(ops, state)):
        line = "pve-op %s %s" % (o["op"], " ".join(o["args"]))
        if st == "ok":
            results.append({"op": o["op"], "args": o["args"], "status": "done-earlier"})
            print("$ %s  -> skipped, done in an earlier run of this plan" % line)
            continue
        journal_append(d, {"event": "intent", "plan_sha256": sha, "i": i, "op": o["op"], "args": o["args"]})
        argv = [SSH, "pve-op", o["op"], *o["args"]]
        try:
            r = subprocess.run(argv, capture_output=True, text=True, timeout=OP_TIMEOUT)
            rc, out = r.returncode, (r.stdout + r.stderr)
        except subprocess.TimeoutExpired:
            rc, out = 124, "timeout after %ds" % OP_TIMEOUT
        journal_append(d, {"event": "result", "plan_sha256": sha, "i": i, "op": o["op"], "args": o["args"],
                           "rc": rc})
        results.append({"op": o["op"], "args": o["args"], "status": "done" if rc == 0 else "failed",
                        "rc": rc, "output": out[-4000:]})
        print("$ %s  -> rc %d\n%s" % (line, rc, out[-2000:].rstrip()))
        if rc != 0:
            rc_all = 1
            break
    write_result(d, sha, results, rc_all == 0, "ok" if rc_all == 0 else "failed")
    return rc_all


def main(argv):
    if len(argv) != 3 or argv[1] not in ("validate", "jev", "execute") or not os.path.isdir(argv[2]):
        print(__doc__)
        return 2
    return {"validate": cmd_validate, "jev": cmd_jev, "execute": cmd_execute}[argv[1]](argv[2])


if __name__ == "__main__":
    sys.exit(main(sys.argv))
