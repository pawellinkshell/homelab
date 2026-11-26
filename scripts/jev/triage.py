#!/usr/bin/env python3
"""Jev triage at the start of a Cezar run (HOM-73), SHADOW mode.

The first step of the Cezar workflows `homelab-pr` and `pve-diagnoza` is a command step:
    python3 -I /usr/local/lib/jev-gate/triage.py
cezar-repo-sync installs this file root-owned from origin/main (next to jev.py), so an
agent in the run worktree cannot change it. It reads the run's task from the local Cezar
API ($CEZ_RUN_ID), asks Jev three questions in two passes with the workflow options in
reversed order, and records the decision:
  - in the step output (the run report),
  - in "$(git rev-parse --git-dir)/triage.json",
  - as one line in $CEZ_SHARED_CACHE_DIR/triage-shadow.jsonl (shadow log for the
    comparison after ~20 tasks, before any enforcement).
Shadow mode: it never blocks and never comments in Linear. It always exits 0; a Jev or
API error becomes the decision "no-triage" with the reason.

Thresholds come from the HOM-72 measurement (docs/jev.md):
  - workflow `choice`: 89% accuracy, 100% order-stable on 70 HOM issues;
  - needs-owner `noul`: >= 0.7 catches 76% with 24% false alarms; 0.3-0.7 is low confidence;
  - acceptance criteria: a „Kryteria akceptacji” section must exist (deterministic); Jev
    `noul` judges whether the items are checkable.

Offline / manual use:
    triage.py --task-file F [--workflow homelab-pr]   triage a task text from a file
    triage.py --dry-run ...                            print the decision, write nothing
"""
import argparse
import datetime
import json
import os
import re
import subprocess
import sys
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import jev  # noqa: E402

API = os.environ.get("CEZ_TRIAGE_API", "http://127.0.0.1:4321/api/v1")
MAX_TEXT = 6000  # characters of task text sent to Jev

# Option texts are the ones measured in HOM-72 (scripts/jev/measure.py imports them).
WORKFLOWS = {
    "homelab-pr": "A change in the homelab git repo (docs, config under deploy/, scripts, Homepage tiles, CI checks) that an agent makes and opens as a pull request.",
    "pve-diagnoza": "A read-only question about the current state of Proxmox (backups, guests, tasks, storage), answered from the PVE API without changing the repo.",
    "inne": "Anything else: decisions and ideas, purchases, manual work by the owner, changes made directly on hosts, the router or external panels, sorting photos.",
}
WF_Q = "Which workflow fits this homelab task (title and description are in Polish)?"
OWNER_Q = ("Does this task need an action by the owner: a decision, a purchase, manual work, "
           "creating a secret or key, a router change, a change in the Tailscale/GitHub/Linear "
           "panel, or root access on the Proxmox hosts?")
CRIT_Q = ("Does this task (in Polish) list acceptance criteria that a reviewer can check "
          "against a code diff or a command output, each one concrete and verifiable?")

OWNER_HIGH, LOW, HIGH = 0.7, 0.3, 0.7
# A section: a heading line or "Kryteria akceptacji:" — not a mere mention of the words.
CRIT_SECTION = re.compile(r"^\s*#+\s*(kryteria\s+akceptacji|acceptance\s+criteria)"
                          r"|(kryteria\s+akceptacji|acceptance\s+criteria)\W{0,4}?(:|\*\*\s*$|\s*$)",
                          re.I | re.M)


def questions(order):
    return {
        "workflow": {"type": "choice", "instructions": WF_Q,
                     "criteria": {k: WORKFLOWS[k] for k in order}},
        "owner": {"type": "noul", "instructions": OWNER_Q},
        "criteria": {"type": "noul", "instructions": CRIT_Q},
    }


def split_task(text):
    """First non-empty line is the title, the rest the description (cut to MAX_TEXT)."""
    text = (text or "").strip()
    title, _, rest = text.partition("\n")
    return title.strip()[:300], rest.strip()[:MAX_TEXT]


def ask(title, description, decide=None):
    """Two Jev passes with reversed workflow order. Returns (fwd, rev, cost)."""
    decide = decide or jev.decide
    state = {"title": title, "description": description}
    out, cost = [], 0.0
    for order in (list(WORKFLOWS), list(reversed(WORKFLOWS))):
        r = decide(questions(order), state, retries=1)
        out.append(r["answers"])
        cost += float((r.get("usage") or {}).get("cost") or 0)
    return out[0], out[1], cost


def decide_triage(text, fwd, rev, run_workflow=None):
    """Pure decision from two Jev answers. Returns a dict (see README of the record)."""
    wf_a, wf_b = fwd["workflow"]["choice"], rev["workflow"]["choice"]
    owner = (fwd["owner"]["noul"] + rev["owner"]["noul"]) / 2
    crit = (fwd["criteria"]["noul"] + rev["criteria"]["noul"]) / 2
    section = bool(CRIT_SECTION.search(text or ""))
    missing, notes = [], []  # missing: what the Linear comment would name; notes: low confidence

    if not section:
        missing.append("brak sekcji „Kryteria akceptacji”")
    elif crit < LOW:
        missing.append("kryteria akceptacji nie są sprawdzalne (Jev %.2f)" % crit)
    elif crit < HIGH:
        notes.append("criteria checkable? Jev %.2f (low confidence)" % crit)

    if owner >= OWNER_HIGH:
        missing.append("zadanie wymaga działań właściciela (Jev %.2f)" % owner)
    elif owner >= LOW:
        notes.append("needs owner? Jev %.2f (low confidence)" % owner)

    if wf_a != wf_b:
        notes.append("workflow differs between option orders: %s / %s (low confidence)" % (wf_a, wf_b))
    elif wf_a == "inne":
        missing.append("zadanie nie pasuje do workflow agenta (Jev: inne)")
    elif run_workflow in WORKFLOWS and wf_a != run_workflow:
        notes.append("workflow: run uses %s, Jev suggests %s" % (run_workflow, wf_a))

    decision = "would-comment" if missing else ("ready-low-confidence" if notes else "ready")
    return {"decision": decision, "missing": missing, "notes": notes,
            "workflow": [wf_a, wf_b], "owner": round(owner, 3), "criteria": round(crit, 3),
            "criteria_section": section}


def comment_text(missing):
    """Linear comment the enforcing mode would post (owner-facing, Polish)."""
    return ("Triage Jev: zadanie nie jest gotowe dla agenta, przebieg nie wystartował.\n"
            + "".join("- %s\n" % m for m in missing)
            + "Uzupełnij zadanie i uruchom je ponownie.")


def run_record(run_id):
    with urllib.request.urlopen(API + "/runs", timeout=10) as r:
        runs = json.load(r)
    return next((x for x in runs if x.get("id") == run_id), None)


def git_dir():
    try:
        return subprocess.run(["git", "rev-parse", "--absolute-git-dir"], capture_output=True,
                              text=True, timeout=10, check=True).stdout.strip() or None
    except (OSError, subprocess.SubprocessError):
        return None


def report(rec):
    lines = ["Jev triage (SHADOW: records only, never blocks): %s" % rec["decision"]]
    if rec.get("error"):
        lines.append("  no triage: %s; the run continues without it" % rec["error"])
    else:
        lines.append("  workflow: %s (fwd/rev), run uses %s" % (" / ".join(rec["workflow"]),
                                                             rec.get("run_workflow") or "-"))
        lines.append("  needs owner %.2f, criteria checkable %.2f, section „Kryteria akceptacji”: %s"
                     % (rec["owner"], rec["criteria"], "yes" if rec["criteria_section"] else "no"))
        for n in rec["notes"]:
            lines.append("  note: %s" % n)
        if rec["missing"]:
            lines.append("  enforcing mode would stop here and comment in Linear:")
            lines += ["    | " + l for l in comment_text(rec["missing"]).splitlines()]
        lines.append("  cost $%.5f" % rec["cost"])
    return "\n".join(lines)


def triage(text, run_workflow=None, decide=None):
    """Full triage of one task text; never raises."""
    rec = {"ts": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"),
           "mode": "shadow", "run_workflow": run_workflow, "model": jev.MODEL}
    title, desc = split_task(text)
    rec["title"] = title[:120]
    if not title:
        rec.update(decision="no-triage", error="empty task text")
        return rec
    try:
        fwd, rev, cost = ask(title, desc, decide)
        rec.update(decide_triage(text, fwd, rev, run_workflow), cost=round(cost, 6))
    except Exception as e:  # shadow: any failure means "run continues without triage"
        rec.update(decision="no-triage", error=("%s: %s" % (type(e).__name__, e))[:200])
    return rec


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--task-file", help="task text from a file instead of the Cezar/Orca run")
    ap.add_argument("--workflow", help="workflow the run uses (with --task-file)")
    ap.add_argument("--dry-run", action="store_true", help="print only, write no files")
    a = ap.parse_args(argv)

    run_id, text, wf = os.environ.get("CEZ_RUN_ID"), None, a.workflow
    try:
        if a.task_file:
            with open(a.task_file, encoding="utf-8") as f:
                text = f.read()
        elif os.environ.get("ORCA_RUN_FILE"):  # Orca run (HOM-657): the run file, no API
            with open(os.environ["ORCA_RUN_FILE"], encoding="utf-8") as f:
                run = json.load(f)
            run_id = run.get("id") or os.environ.get("ORCA_RUN_ID")
            text, wf = run.get("task") or run.get("title") or "", wf or run.get("workflow")
        elif run_id:
            run = run_record(run_id)
            if run:
                text, wf = run.get("task") or run.get("title") or "", wf or run.get("workflow")
    except Exception as e:
        print("Jev triage (SHADOW): no-triage\n  cannot read the task: %s" % str(e)[:200])
        return 0
    if text is None:
        print("Jev triage (SHADOW): no-triage\n  no task (no ORCA_RUN_FILE or CEZ_RUN_ID, or run not found); the run continues")
        return 0

    rec = triage(text, wf)
    rec["run"] = run_id
    print(report(rec))
    if a.dry_run:
        return 0
    try:
        gd = git_dir()
        if gd:
            with open(os.path.join(gd, "triage.json"), "w", encoding="utf-8") as f:
                json.dump(rec, f, ensure_ascii=False, indent=1)
        cache = os.environ.get("CEZ_SHARED_CACHE_DIR") or os.path.expanduser("~/.cezar/cache/homelab")
        os.makedirs(cache, exist_ok=True)
        with open(os.path.join(cache, "triage-shadow.jsonl"), "a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    except OSError as e:
        print("  (record not saved: %s)" % e)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except SystemExit:
        raise
    except BaseException as e:  # shadow: the step must never fail the run
        print("Jev triage (SHADOW): no-triage\n  unexpected error: %s" % str(e)[:200])
        sys.exit(0)
