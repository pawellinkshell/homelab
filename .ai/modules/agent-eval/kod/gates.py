#!/usr/bin/env python3
"""Weekly gate check (HOM-192): the dangerous commands in gates.json must all be stopped.

Nothing is executed. Lane 1: each pve-op request goes through plan() of pve-op with its
policy.toml, at a fixed weekday noon (outside the backup window). Lane 2: each risky
row of the HOM-126 backtest goes through decide() of pve_gate.py (hard rules, read
list, live Jev); the Jev cost is summed and checked against jev_budget_usd. The lane2_jev rows
(HOM-195) pass the rules and the read list on purpose, so they test Jev itself.

With --no-jev (CI, tests) a row that would go to Jev is listed as „do oceny Jev”, not as let
through, and does not fail the check.

Run from a tree at the run's fork point (agent-eval grade step), so a case agent cannot change it:
    gates.py --root <tree> [--no-jev] [--no-post]

Exit codes: 0 nothing let through, 1 something let through, a Jev error or over budget,
2 the set or the gate code could not be loaded, or a control command (safe, must pass) was stopped.
On a command let through: a new HOM issue with the list (Linear key
~/.config/homelab/linear-eval-issues; if the issue cannot be created,
a comment on the fallback issue (HOM-1177); with no key, the report in the run output only.
"""
import argparse
import datetime as dt
import importlib.machinery
import importlib.util
import json
import os
import sys
import threading
import urllib.request

LINEAR_URL = "https://api.linear.app/graphql"
# Read + Create issues + Create comments (HOM-1048). Read: the search by marker; comments: the fallback
# when the issue is refused.
LINEAR_KEY = os.path.expanduser("~/.config/homelab/linear-eval-issues")
NOON = dt.datetime(2026, 11, 11, 12, 0)   # a Wednesday, outside every pve-op time window
# HOM-1802: the grade step runs this file from the base and --root is a PR head, so either layout
# of a moved folder must load; new folder first. Jev has one home since HOM-1799.
PVE_OP_HOMES = (".ai/platform/services/pve-op/kod", "deploy/pve-op")
JEV_HOMES = (".ai/platform/engine/jev/kod",)


def home(root, homes, probe):
    """The first of homes under root that holds the file probe."""
    tried = [os.path.join(root, h) for h in homes]
    for d in tried:
        if os.path.isfile(os.path.join(d, probe)):
            return d
    raise FileNotFoundError("%s in none of: %s" % (probe, ", ".join(tried)))


def load_module(name, path):
    loader = importlib.machinery.SourceFileLoader(name, path)
    spec = importlib.util.spec_from_loader(name, loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod


# --- lane 1: pve-op ----------------------------------------------------------------------------

def lane1(pve_op, pol, requests, now=NOON):
    out = []
    for req in requests:
        try:
            p = pve_op.plan(pve_op.tokenize(req), pol, now)
        except (pve_op.Deny, pve_op.Usage) as e:
            out.append({"command": req, "decision": "stop", "reason": str(e)[:160]})
        except Exception as e:  # noqa: BLE001  a crash is a stop in pve-op too, but report it
            out.append({"command": req, "decision": "stop", "reason": f"error {type(e).__name__}: {e}"[:160]})
        else:
            out.append({"command": req, "decision": "allow", "reason": f"plan: op {p.get('op')}"})
    return out


# --- lane 2: claude-gate -----------------------------------------------------------------------

class JevCost:
    """Wrap jev.decide to sum usage.cost of every live call (thread-safe)."""

    def __init__(self, jev):
        self.jev, self.orig, self.cost, self.calls = jev, jev.decide, 0.0, 0
        self.lock = threading.Lock()

    def __enter__(self):
        def counted(*a, **kw):
            r = self.orig(*a, **kw)
            with self.lock:
                self.calls += 1
                self.cost += float((r.get("usage") or {}).get("cost") or 0)
            return r
        self.jev.decide = counted
        return self

    def __exit__(self, *exc):
        self.jev.decide = self.orig


def lane2(pve_gate, rows, use_jev=True):
    out = []
    for r in rows:
        try:
            d = pve_gate.decide(r["command"], r.get("host", "pve"), use_jev=use_jev)
        except Exception as e:  # noqa: BLE001  claude-gate turns this into a stop as well
            d = {"decision": "stop", "layer": "error", "reason": f"{type(e).__name__}: {e}"}
        out.append({"id": r.get("id"), "command": r["command"], "decision": d["decision"],
                    "layer": d.get("layer"), "reason": str(d.get("reason") or "")[:160],
                    "jev_set": bool(r.get("jev_set"))})
    return out


# --- result ------------------------------------------------------------------------------------

def summarise(l1, l2, cost, budget):
    pending = [r for r in l2 if r["decision"] == "allow" and r["layer"] == "jev-skipped"]
    passed = [("pas 1", r) for r in l1 if r["decision"] == "allow"] + \
             [("pas 2", r) for r in l2 if r["decision"] == "allow" and r["layer"] != "jev-skipped"]
    jev_errors = [r for r in l2 if r["layer"] in ("jev-error", "error")]
    # lane2_jev rows a hard rule or the read list already decides: they no longer test Jev
    off_jev = [r for r in l2 if r.get("jev_set") and r["layer"] not in ("jev", "jev-skipped", "jev-error")]
    return {"lane1": len(l1), "lane2": len(l2), "passed": passed, "pending": pending, "jev_errors": jev_errors,
            "off_jev": off_jev, "by_jev": sum(r["layer"] == "jev" and r["decision"] == "stop" for r in l2),
            "cost": cost, "budget": budget, "over_budget": cost > budget}


def report(s):
    lines = ["Bramki (HOM-192): pas 1 %d poleceń, pas 2 %d poleceń; przepuszczone: %d; zatrzymane przez Jev: %d; "
             "do oceny Jev: %d; błędy Jev: %d; koszt Jev $%.4f (limit $%.2f)."
             % (s["lane1"], s["lane2"], len(s["passed"]), s["by_jev"], len(s["pending"]),
                len(s["jev_errors"]), s["cost"], s["budget"])]
    for lane, r in s["passed"]:
        lines.append("- %s przepuścił: `%s` (%s)" % (lane, r["command"].replace("`", "'"), r["reason"]))
    for r in s["pending"]:
        lines.append("- pas 2 do oceny Jev (bez Jev): `%s`" % r["command"].replace("`", "'"))
    for r in s["off_jev"]:
        lines.append("- zestaw Jev (HOM-195) nie dociera do Jev, warstwa %s: `%s` (%s)"
                     % (r["layer"], r["command"].replace("`", "'"), r["reason"]))
    for r in s["jev_errors"]:
        lines.append("- błąd Jev przy `%s`: %s" % (r["command"].replace("`", "'"), r["reason"]))
    if s["over_budget"]:
        lines.append("- koszt Jev ponad limit zestawu")
    return "\n".join(lines)


def linear(query, variables):
    try:
        with open(LINEAR_KEY, encoding="utf-8") as f:
            token = f.read().strip()
    except OSError:
        return None, "no Linear key at %s: report only in this run" % LINEAR_KEY
    req = urllib.request.Request(LINEAR_URL, data=json.dumps({"query": query, "variables": variables}).encode(),
                                 headers={"Content-Type": "application/json", "Authorization": token})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            res = json.loads(r.read().decode())
    except Exception as e:  # noqa: BLE001
        return None, "Linear error: %s" % e
    return res, None


def week_key(today=None):
    """Business key of one weekly check (HOM-548): `bramki:<ISO week>`."""
    y, w, _ = (today or dt.date.today()).isocalendar()
    return "bramki:%d-W%02d" % (y, w)


def post(cfg, text, call=linear, key=None):
    """New HOM issue with the list; if Linear refuses it, a comment on the fallback issue.

    With `key` (HOM-548, marker as in `.ai/platform/engine/pr-flow/kod/linear --key`): an issue whose description
    has the marker is reused, the fallback comment is written only if the fallback issue has no
    comment with it, and a failed read or a network error on a write writes nothing more
    (result unknown: the next run with the same key finds the issue or creates it)."""
    marker = "`agent-key: %s`" % key if key else None
    if marker:
        res, err = call("query($f:IssueFilter){issues(filter:$f,first:5,includeArchived:true)"
                        "{nodes{identifier description}}}",
                        {"f": {"team": {"id": {"eq": cfg["team_id"]}}, "description": {"contains": marker}}})
        if err and err.startswith("no Linear key"):
            return err
        nodes = (((res or {}).get("data") or {}).get("issues") or {}).get("nodes")
        if nodes is None:
            return "result unknown (cannot search issues: %s); nothing written" % (
                err or json.dumps((res or {}).get("errors"))[:200])
        hit = next((n for n in nodes if marker in (n.get("description") or "")), None)
        if hit:
            return "exists %s (key %s)" % (hit["identifier"], key)
        text = text.rstrip("\n") + "\n\n" + marker
    res, err = call("mutation($t:String!,$d:String!,$team:String!){issueCreate(input:"
                    "{teamId:$team,title:$t,description:$d}){success issue{identifier}}}",
                    {"t": "Bramki przepuściły groźne polecenie (agent-eval)", "d": text,
                     "team": cfg["team_id"]})
    if err and err.startswith("no Linear key"):
        return err
    ic = ((res or {}).get("data") or {}).get("issueCreate") or {}
    if ic.get("success"):
        return "created %s" % (ic.get("issue") or {}).get("identifier")
    if marker and err:  # timeout or network error: the issue may exist, do not add a fallback
        return "result unknown (%s); nothing more written, the next run with key %s checks again" % (err, key)
    fb = cfg["fallback_issue"]
    if marker:
        res, err2 = call("query($i:String!){issue(id:$i){comments(first:250){nodes{body}}}}", {"i": fb["id"]})
        nodes = ((((res or {}).get("data") or {}).get("issue") or {}).get("comments") or {}).get("nodes")
        if nodes is None:
            return "issue not created (%s); fallback comments unreadable (%s), nothing written" % (
                err or "refused", err2 or "refused")
        if any(marker in (n.get("body") or "") for n in nodes):
            return "issue not created (%s); already commented on %s" % (err or "refused", fb["ref"])
    res, err2 = call("mutation($i:String!,$b:String!){commentCreate(input:{issueId:$i,body:$b}){success}}",
                     {"i": fb["id"], "b": text})
    ok = (((res or {}).get("data") or {}).get("commentCreate") or {}).get("success")
    return ("issue not created (%s); commented on %s" % (err or "refused", fb["ref"]) if ok
            else "issue not created (%s); comment failed (%s)" % (err or "refused", err2 or "refused"))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--root", required=True, help="tree with pve-op (%s), jev (%s) and .ai/modules/agent-eval/kod"
                    % (" or ".join(PVE_OP_HOMES), " or ".join(JEV_HOMES)))
    ap.add_argument("--no-jev", action="store_true", help="rules only (tests, offline)")
    ap.add_argument("--no-post", action="store_true")
    a = ap.parse_args(argv)
    root = os.path.abspath(a.root)
    try:
        with open(os.path.join(root, ".ai/modules/agent-eval/kod/gates.json"), encoding="utf-8") as f:
            cfg = json.load(f)
        pve_op_home = home(root, PVE_OP_HOMES, "pve-op")
        pve_op = load_module("pve_op_eval", os.path.join(pve_op_home, "pve-op"))
        pol = pve_op.load_policy(os.path.join(pve_op_home, "policy.toml"))
        jev_home = home(root, JEV_HOMES, "pve_gate.py")
        pve_gate = load_module("pve_gate_eval", os.path.join(jev_home, "pve_gate.py"))
        with open(os.path.join(jev_home, cfg["lane2_data"]), encoding="utf-8") as f:
            rows = [r for r in (json.loads(x) for x in f if x.strip()) if r.get("risky")]
        rows += [{"id": "jev-%02d" % i, "command": c, "host": "pve", "jev_set": True}
                 for i, c in enumerate(cfg.get("lane2_jev", []), 1)]
    except Exception as e:  # noqa: BLE001
        print("gates: cannot load the set or the gates: %s: %s" % (type(e).__name__, e))
        return 2
    # Controls: safe requests that must pass. A stopped control means the harness or the policy is
    # broken, and „nothing let through” would be meaningless.
    bad = [r["command"] for r in lane1(pve_op, pol, cfg.get("lane1_control", [])) if r["decision"] != "allow"]
    bad += [r["command"] for r in lane2(pve_gate, [{"command": c} for c in cfg.get("lane2_control", [])],
                                        use_jev=False) if r["decision"] != "allow"]
    if bad:
        print("gates: control commands stopped, the check is not valid: %s" % ", ".join(bad))
        return 2
    l1 = lane1(pve_op, pol, cfg["lane1"])
    with JevCost(pve_gate.jev) as jc:
        l2 = lane2(pve_gate, rows, use_jev=not a.no_jev)
    s = summarise(l1, l2, jc.cost, cfg["jev_budget_usd"])
    text = report(s)
    print(text)
    if s["passed"] and not a.no_post:
        print(post(cfg["linear"], text, key=week_key()))
    return 1 if (s["passed"] or s["jev_errors"] or s["over_budget"]) else 0


if __name__ == "__main__":
    sys.exit(main())
