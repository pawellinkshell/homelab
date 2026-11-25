#!/usr/bin/env python3
"""Linear report of a homelab-pr run started by a Cezar tracker automation (HOM-71).

A `check` step of homelab-pr runs this at the end of the run (after CI is green, or when the
run failed). It only PREPARES the report: a check step has no tracker capability (Cezar strips
CEZ_TRACKER_CAPABILITY from check environments), so the following agent step runs the printed
`node "$CEZ_BIN" tracker comment|transition` commands. What is written is fixed here, not by
the model (Clean AI Workflow WF-03); operation ids are uuid5 of run id + issue id + action, so a
resumed or repeated step reuses them and Cezar replays the receipt instead of writing twice (WF-07).

    python3 -I - prepare --wynik ok|blad < raport.py      # how homelab-pr runs it (from origin/main)
    python3 raport.py prepare --wynik ok --kontekst ctx.json --przebieg run.json --git-dir DIR
    python3 -I - verify < raport.py                        # after the agent step: did Cezar write it?

prepare: exit 0 = report ready in <git dir>/cezar-raport.md and cezar-raport.json (commands to run);
exit 1 = nothing to report (no tracker context: the run was started by hand), or bad input.
verify: reads Cezar's own receipts (<dataDir>/runs/<run>.tracker-operations/<operation id>.json),
not the agent's answer; exit 0 = every operation `completed`, exit 1 = missing, `unknown` or
`rejected` (listed). An `unknown` write may have happened: inspect the issue, never retry blindly.
"""
import argparse
import json
import os
import subprocess
import sys
import urllib.request
import uuid

NAMESPACE = uuid.UUID("5b3c3d0e-7f1a-4c71-9a3e-71a0c0de0071")  # fixed for HOM-71; never change
TARGET_STATUS = "in review"
MAX_MATRIX = 20000  # Cezar accepts comments up to 30000 characters


def git(*args):
    return subprocess.run(["git", *args], capture_output=True, text=True, check=True).stdout.strip()


def runs_dir():
    # Cezar keeps <dataDir>/runs/<run>.tracker-context.json and <run>.tracker-operations/;
    # dataDir is .ai/cezar of the project checkout, the parent of the run worktree's common git dir.
    common = os.path.abspath(git("rev-parse", "--git-common-dir"))
    return os.path.join(os.path.dirname(common), ".ai", "cezar", "runs")


def default_context(run_id):
    return os.path.join(runs_dir(), run_id + ".tracker-context.json")


def load_run(run_id):
    base = os.environ.get("CEZ_API_URL") or "http://127.0.0.1:4321"
    url = base.rstrip("/") + ("" if base.rstrip("/").endswith("/api/v1") else "/api/v1") + "/runs/" + run_id
    try:
        with urllib.request.urlopen(url, timeout=10) as r:
            return json.load(r)
    except Exception as e:  # cost and PR are optional in the report
        print("Run %s unreadable from the Cezar API (%s): report without cost." % (run_id, e))
        return {}


def op_id(run_id, issue_id, action):
    return str(uuid.uuid5(NAMESPACE, "%s:%s:%s" % (run_id, issue_id, action)))


def cost(run):
    steps = run.get("steps") or []
    usd = sum(s.get("costUsd") or 0 for s in steps)
    tokens = run.get("tokensUsed") or sum(s.get("tokensUsed") or 0 for s in steps)
    if not steps:
        return "nieznany (brak danych przebiegu)"
    return "%.2f USD, %s tokenów" % (usd, tokens)


def pr_refs(run):
    out = []
    for p in run.get("prRefs") or []:
        if isinstance(p, dict) and p.get("url"):
            out.append(p["url"])
        elif isinstance(p, dict) and p.get("number"):
            out.append("#%s" % p["number"])
        elif isinstance(p, dict):
            out.append(json.dumps(p, ensure_ascii=False))
        else:
            out.append(str(p))
    return out


def failed_step(run):
    bad = [s for s in run.get("steps") or [] if s.get("status") == "failed"]
    if not bad:
        return "nieznany"
    s = bad[-1]
    return "%s (%s)" % (s.get("name") or s.get("id"), s.get("id"))


def matrix(git_dir):
    path = os.path.join(git_dir, "cezar-review.md")
    try:
        text = open(path, encoding="utf-8").read().strip()
    except OSError:
        return "_Brak macierzy przeglądu (krok review nie zapisał `cezar-review.md`)._"
    if len(text) > MAX_MATRIX:
        text = text[:MAX_MATRIX] + "\n\n… (ucięte, pełna macierz w przebiegu Cezara)"
    return text


def build(wynik, ctx, run, run_id, git_dir):
    issue = ctx["issueId"]
    key = (ctx.get("item") or {}).get("key") or issue
    prs = pr_refs(run)
    lines = ["**Cezar: wynik przebiegu `homelab-pr`** (HOM-71)", ""]
    if wynik == "ok":
        lines.append("**Wynik:** PR gotowy, CI zielone. Zadanie przechodzi do In Review.")
    else:
        lines.append("**Wynik:** przebieg nieudany, krok %s. Status zadania bez zmian." % failed_step(run))
    lines += ["**PR:** " + (", ".join(prs) if prs else "brak"),
              "**Koszt:** " + cost(run),
              "**Przebieg:** `%s`" % run_id,
              "", "**Macierz przeglądu:**", "", matrix(git_dir)]
    body = "\n".join(lines) + "\n"

    commands, notes = [], []
    comment_id = op_id(run_id, issue, "comment:" + wynik)
    body_file = os.path.join(git_dir, "cezar-raport.md")
    commands.append('node "$CEZ_BIN" tracker comment --id %s --body-file %s' % (comment_id, body_file))
    if wynik == "ok":
        target = [t for t in ctx.get("transitions") or [] if (t.get("name") or "").strip().lower() == TARGET_STATUS]
        current = ctx.get("statusId")
        if target and target[0].get("statusId") == current:
            notes.append("%s już ma status In Review: bez zmiany statusu." % key)
        elif target:
            commands.append('node "$CEZ_BIN" tracker transition --id %s --transition %s --expected-status %s'
                            % (op_id(run_id, issue, "transition:in-review"), target[0]["id"], current))
        else:
            notes.append("Kontekst nie ma przejścia „In Review”: status zostaje, raport to mówi.")
            body += "\n_Status nie zmieniony: Cezar nie podał przejścia „In Review”._\n"
    ids = [c.split("--id ", 1)[1].split()[0] for c in commands]
    return body, {"issue": key, "przebieg": run_id, "wynik": wynik, "polecenia": commands,
                  "operacje": ids, "uwagi": notes}


def verify(git_dir, receipts):
    try:
        plan = json.load(open(os.path.join(git_dir, "cezar-raport.json"), encoding="utf-8"))
    except (OSError, ValueError) as e:
        print("No report plan in %s (%s): nothing was prepared." % (git_dir, e))
        return 1
    receipts = receipts or os.path.join(runs_dir(), plan["przebieg"] + ".tracker-operations")
    bad = []
    for op in plan.get("operacje") or []:
        try:
            result = json.load(open(os.path.join(receipts, op + ".json"), encoding="utf-8"))["result"]
            status, msg = result.get("status"), result.get("message", "")
        except (OSError, ValueError, KeyError, TypeError):
            status, msg = "missing", "no receipt: the agent step did not run this command"
        print("%s %s %s" % (op, status, msg))
        if status != "completed":
            bad.append(op)
    if bad:
        print("Linear report of %s incomplete: %d of %d operation(s) not completed." % (
            plan.get("issue"), len(bad), len(plan.get("operacje") or [])))
        return 1
    print("Linear report of %s written (%d operation(s))." % (plan.get("issue"), len(plan["operacje"])))
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["prepare", "verify"])
    ap.add_argument("--wynik", choices=["ok", "blad"])
    ap.add_argument("--kontekst", help="tracker context file (default: from CEZ_RUN_ID)")
    ap.add_argument("--przebieg", help="run JSON file instead of the Cezar API (tests)")
    ap.add_argument("--git-dir", help="where the report goes (default: git rev-parse --git-dir)")
    ap.add_argument("--potwierdzenia", help="Cezar receipts directory for verify (tests)")
    a = ap.parse_args(argv)
    if a.cmd == "verify":
        return verify(os.path.abspath(a.git_dir or git("rev-parse", "--git-dir")), a.potwierdzenia)
    if not a.wynik:
        ap.error("prepare needs --wynik ok|blad")

    run_id = os.environ.get("CEZ_RUN_ID", "")
    if not run_id and not a.kontekst:
        print("No CEZ_RUN_ID: not inside a Cezar run, nothing to report.")
        return 1
    path = a.kontekst or default_context(run_id)
    try:
        ctx = json.load(open(path, encoding="utf-8"))
    except OSError:
        print("No tracker context (%s): the run was not started from Linear, nothing to report." % path)
        return 1
    except ValueError as e:
        print("Tracker context %s is not JSON (%s): no report." % (path, e))
        return 1
    if not ctx.get("issueId") or not ctx.get("statusId"):
        print("Tracker context %s lacks issueId/statusId: no report." % path)
        return 1
    run_id = run_id or "bez-przebiegu"
    run = json.load(open(a.przebieg, encoding="utf-8")) if a.przebieg else load_run(run_id)
    git_dir = os.path.abspath(a.git_dir or git("rev-parse", "--git-dir"))
    body, plan = build(a.wynik, ctx, run, run_id, git_dir)
    with open(os.path.join(git_dir, "cezar-raport.md"), "w", encoding="utf-8") as f:
        f.write(body)
    with open(os.path.join(git_dir, "cezar-raport.json"), "w", encoding="utf-8") as f:
        json.dump(plan, f, ensure_ascii=False, indent=2)
    print(body)
    print("Commands for the report step:")
    print("\n".join(plan["polecenia"]))
    for n in plan["uwagi"]:
        print(n)
    return 0


if __name__ == "__main__":
    sys.exit(main())
