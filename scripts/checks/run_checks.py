#!/usr/bin/env python3
"""Run the repo checks that the changed files call for (HOM-70).

Used by the Cezar workflow `homelab-pr` and by PR checks in CI.

Changed files = diff of the merge base with --base, plus uncommitted and untracked files.

Rules:
- no changes at all -> error (with --require-changes: the task was not done),
- IP address map: always (an address can appear in any file),
- Homepage config: deploy/homepage/** or scripts/checks/** changed,
- relative links: a Markdown file changed, or a file was deleted or renamed,
- deploy manifests (pve-op deploy): deploy/** or scripts/checks/** changed,
- pve-op unit tests: deploy/pve-op/** or scripts/checks/** changed,
- claude-gate lane tests: deploy/claude-gate/** or scripts/checks/** changed,
- hoststats unit tests (deploy/homepage/hoststats/test_*.py): deploy/homepage/hoststats/** or scripts/checks/** changed,
- agent script tests (scripts/agent/test_*.py): scripts/agent/** or scripts/checks/** changed,
- Homepage screenshot script tests (scripts/homepage/test_*.py): scripts/homepage/** or scripts/checks/** changed,
- host-op checker tests: .ai/cezar/host-op/** or scripts/checks/** changed,
- Jev tests (scripts/jev/test_*.py): scripts/jev/** or scripts/checks/** changed,
- mail stack tests (deploy/poczta/test_*.py): deploy/poczta/**, scripts/jev/jev.py (copied there),
  deploy/homepage/hoststats/hoststats.py (tile line used by a test) or scripts/checks/** changed,
- finance importer tests (scripts/finanse/test_*.py): scripts/finanse/** or scripts/checks/** changed,
- smart home inventory tests (scripts/smart-home/test_*.py): scripts/smart-home/** or scripts/checks/** changed,
- Firefly stack tests (deploy/firefly/test_*.py): deploy/firefly/** or scripts/checks/** changed,
- Paperless stack tests (deploy/paperless/**/test_*.py): deploy/paperless/** or scripts/checks/** changed,
- claude-usage tests (deploy/claude-usage/test_*.py): deploy/claude-usage/** or scripts/checks/** changed,
- voice questions stack tests (deploy/pytania/test_*.py): deploy/pytania/** or scripts/checks/** changed,
- voice dictionary tests (deploy/glos/test_slownik.py, hassil; HOM-375): deploy/glos/**, scripts/checks/** changed,
- container metrics stack tests (deploy/metryki/test_*.py): deploy/metryki/** or scripts/checks/** changed,
- agent gate tests (deploy/bramka/test_*.py, HA admin allow-list): deploy/bramka/** or scripts/checks/** changed,
- agent eval grader tests: .ai/cezar/eval/**, .ai/cezar/workflows/agent-eval.yaml or scripts/checks/** changed,
- hook tests: cache guard, limit guard, PR watch (.claude/hooks/test_*.py): .claude/hooks/** or scripts/checks/** changed,
- OKF cards (check_okf.py: format, index, code_refs drift, stale_after): any change,
- OKF check tests (scripts/checks/test_check_okf.py): .ai/okf/** or scripts/checks/** changed,
- service folders (scripts/okf/service_facts.py, HOM-380: generated.md equals the facts computed
  from deploy/<service>/, Homepage and backup scripts; invariants.yaml rules hold): always,
- service folder tests (scripts/okf/test_*.py): .ai/cezar/services/**, .ai/cezar/domains/**,
  scripts/okf/** or scripts/checks/** changed,
- secrets registry (check_secrets.py: every secret path in the repo has a row in docs/sekrety.md): any change,
- commit language (check_commits.py, HOM-342: English subject/body, HOM-xx in every non-merge commit of base..HEAD): always,
- commit check tests (scripts/checks/test_check_commits.py): scripts/checks/** changed,
- secrets check tests (scripts/checks/test_check_secrets.py): scripts/checks/** changed,
- Homepage check tests (scripts/checks/test_check_homepage.py): deploy/homepage/** or scripts/checks/** changed,
- deploy/ changed without documentation (docs/** or any *.md) -> error.
  Skipped for Renovate PRs (PR_AUTHOR=renovate[bot]): image updates have no docs.

Usage: python3 scripts/checks/run_checks.py [--base main] [--require-changes] [--all]
Run from the repo root. Exit code 0 = all selected checks passed.
"""
import argparse
import os
import subprocess
import sys

CHECKS_DIR = os.path.dirname(os.path.abspath(__file__))
PVE_OP_TESTS = os.path.join(CHECKS_DIR, "..", "..", "deploy", "pve-op", "test_pve_op.py")
CLAUDE_GATE_TESTS = os.path.join(CHECKS_DIR, "..", "..", "deploy", "claude-gate", "test_claude_gate.py")
HOST_OP_TESTS = os.path.join(CHECKS_DIR, "..", "..", ".ai", "cezar", "host-op", "test_hostop.py")
HOOKS_DIR = os.path.join(CHECKS_DIR, "..", "..", ".claude", "hooks")
HOOK_TESTS = tuple(sorted(os.path.join(HOOKS_DIR, f) for f in
                          (os.listdir(HOOKS_DIR) if os.path.isdir(HOOKS_DIR) else ())
                          if f.startswith("test_") and f.endswith(".py")))  # HOM-198: every hook test
EVAL_TESTS = os.path.join(CHECKS_DIR, "..", "..", ".ai", "cezar", "eval", "test_grade.py")
GATES_TESTS = os.path.join(CHECKS_DIR, "..", "..", ".ai", "cezar", "eval", "test_gates.py")
HOSTSTATS_DIR = os.path.join(CHECKS_DIR, "..", "..", "deploy", "homepage", "hoststats")
HOSTSTATS_TESTS = tuple(sorted(os.path.join(HOSTSTATS_DIR, f) for f in os.listdir(HOSTSTATS_DIR)
                               if f.startswith("test_") and f.endswith(".py")))
AGENT_DIR = os.path.join(CHECKS_DIR, "..", "agent")
AGENT_TESTS = tuple(sorted(os.path.join(AGENT_DIR, f) for f in os.listdir(AGENT_DIR)
                           if f.startswith("test_") and f.endswith(".py")))
HOMEPAGE_SCRIPTS_DIR = os.path.join(CHECKS_DIR, "..", "homepage")
HOMEPAGE_SCRIPTS_TESTS = tuple(sorted(os.path.join(HOMEPAGE_SCRIPTS_DIR, f) for f in os.listdir(HOMEPAGE_SCRIPTS_DIR)
                                      if f.startswith("test_") and f.endswith(".py")))
JEV_DIR = os.path.join(CHECKS_DIR, "..", "jev")
JEV_TESTS = tuple(sorted(os.path.join(JEV_DIR, f) for f in os.listdir(JEV_DIR)
                         if f.startswith("test_") and f.endswith(".py")))
POCZTA_DIR = os.path.join(CHECKS_DIR, "..", "..", "deploy", "poczta")
POCZTA_TESTS = tuple(sorted(os.path.join(POCZTA_DIR, f) for f in os.listdir(POCZTA_DIR)
                            if f.startswith("test_") and f.endswith(".py")))
FINANSE_DIR = os.path.join(CHECKS_DIR, "..", "finanse")
FINANSE_TESTS = tuple(sorted(os.path.join(FINANSE_DIR, f) for f in os.listdir(FINANSE_DIR)
                             if f.startswith("test_") and f.endswith(".py")))
SMART_HOME_DIR = os.path.join(CHECKS_DIR, "..", "smart-home")
SMART_HOME_TESTS = tuple(sorted(os.path.join(SMART_HOME_DIR, f) for f in os.listdir(SMART_HOME_DIR)
                                if f.startswith("test_") and f.endswith(".py")))
FIREFLY_DIR = os.path.join(CHECKS_DIR, "..", "..", "deploy", "firefly")
FIREFLY_TESTS = tuple(sorted(os.path.join(FIREFLY_DIR, f) for f in os.listdir(FIREFLY_DIR)
                             if f.startswith("test_") and f.endswith(".py")))
PAPERLESS_DIR = os.path.join(CHECKS_DIR, "..", "..", "deploy", "paperless")
PAPERLESS_TESTS = tuple(sorted(os.path.join(root, f) for root, _, files in os.walk(PAPERLESS_DIR)
                               for f in files if f.startswith("test_") and f.endswith(".py")))
CLAUDE_USAGE_DIR = os.path.join(CHECKS_DIR, "..", "..", "deploy", "claude-usage")
CLAUDE_USAGE_TESTS = tuple(sorted(os.path.join(CLAUDE_USAGE_DIR, f) for f in os.listdir(CLAUDE_USAGE_DIR)
                                  if f.startswith("test_") and f.endswith(".py")))
PYTANIA_DIR = os.path.join(CHECKS_DIR, "..", "..", "deploy", "pytania")
PYTANIA_TESTS = tuple(sorted(os.path.join(PYTANIA_DIR, f) for f in os.listdir(PYTANIA_DIR)
                             if f.startswith("test_") and f.endswith(".py")))
GLOS_TESTS = (os.path.join(CHECKS_DIR, "..", "..", "deploy", "glos", "test_slownik.py"),)
METRYKI_DIR = os.path.join(CHECKS_DIR, "..", "..", "deploy", "metryki")
METRYKI_TESTS = tuple(sorted(os.path.join(METRYKI_DIR, f) for f in os.listdir(METRYKI_DIR)
                             if f.startswith("test_") and f.endswith(".py")))
BRAMKA_DIR = os.path.join(CHECKS_DIR, "..", "..", "deploy", "bramka")
BRAMKA_TESTS = tuple(sorted(os.path.join(BRAMKA_DIR, f) for f in os.listdir(BRAMKA_DIR)
                            if f.startswith("test_") and f.endswith(".py")))
# HOM-208: scripts/smoke/ and its deploy/smoke/ copy (test_smoke_copy.py keeps them equal).
SMOKE_DIRS = (os.path.join(CHECKS_DIR, "..", "smoke"), os.path.join(CHECKS_DIR, "..", "..", "deploy", "smoke"))
SMOKE_TESTS = tuple(sorted(os.path.join(d, f) for d in SMOKE_DIRS for f in os.listdir(d)
                           if f.startswith("test_") and f.endswith(".py")))
OKF_TESTS = os.path.join(CHECKS_DIR, "test_check_okf.py")
OKF_SCRIPTS_DIR = os.path.join(CHECKS_DIR, "..", "okf")
SERVICE_FACTS = os.path.join(OKF_SCRIPTS_DIR, "service_facts.py")
OKF_SCRIPTS_TESTS = tuple(sorted(os.path.join(OKF_SCRIPTS_DIR, f) for f in os.listdir(OKF_SCRIPTS_DIR)
                                 if f.startswith("test_") and f.endswith(".py")))
SECRETS_TESTS = os.path.join(CHECKS_DIR, "test_check_secrets.py")
HOMEPAGE_CHECK_TESTS = os.path.join(CHECKS_DIR, "test_check_homepage.py")
COMMITS_TESTS = os.path.join(CHECKS_DIR, "test_check_commits.py")
ALL_CHECKS = (("check_ip_map.py", "check_homepage.py", "check_links.py", "check_manifests.py", "check_okf.py", OKF_TESTS,
               SERVICE_FACTS) + OKF_SCRIPTS_TESTS + (
               "check_secrets.py", SECRETS_TESTS, HOMEPAGE_CHECK_TESTS, "check_commits.py", COMMITS_TESTS,
               PVE_OP_TESTS, CLAUDE_GATE_TESTS) + HOSTSTATS_TESTS + AGENT_TESTS + HOMEPAGE_SCRIPTS_TESTS + (HOST_OP_TESTS, EVAL_TESTS, GATES_TESTS) + JEV_TESTS
              + FINANSE_TESTS + SMART_HOME_TESTS + FIREFLY_TESTS + POCZTA_TESTS + PAPERLESS_TESTS + HOOK_TESTS
              + CLAUDE_USAGE_TESTS + PYTANIA_TESTS + GLOS_TESTS + METRYKI_TESTS + BRAMKA_TESTS + SMOKE_TESTS)


def git(*args):
    return subprocess.run(["git", *args], check=True, capture_output=True, text=True).stdout


def changed_files(base):
    """Return (all changed paths, deleted or renamed-away paths)."""
    merge_base = git("merge-base", base, "HEAD").strip()
    changed, removed = set(), set()
    # --no-renames: a rename shows up as D old + A new, so the old path counts as removed.
    lines = git("diff", "--name-status", "--no-renames", merge_base).splitlines()
    lines += ["A\t" + p for p in git("ls-files", "--others", "--exclude-standard").splitlines()]
    for line in lines:
        status, _, path = line.partition("\t")
        if not path:
            continue
        changed.add(path)
        if status.startswith("D"):
            removed.add(path)
    return sorted(changed), removed


def is_doc(path):
    return path.startswith("docs/") or path.endswith(".md")


def select(changed, removed):
    """Return [(check script, reason)] for the given changes."""
    checks_changed = any(p.startswith("scripts/checks/") for p in changed)
    selected = [("check_ip_map.py", "always"), ("check_okf.py", "always: code_refs drift needs every change"),
                ("check_secrets.py", "always: a secret path can appear in any file"),
                (SERVICE_FACTS, "always: service facts come from deploy/, Homepage and backup scripts")]
    selected.append(("check_commits.py", "always: commit messages are English with HOM-xx (HOM-342)"))
    if checks_changed:
        selected.append((SECRETS_TESTS, "scripts/checks/ changed"))
        selected.append((COMMITS_TESTS, "scripts/checks/ changed"))
    if checks_changed or any(p.startswith("deploy/homepage/") for p in changed):
        selected.append(("check_homepage.py", "deploy/homepage/ or scripts/checks/ changed"))
        selected.append((HOMEPAGE_CHECK_TESTS, "deploy/homepage/ or scripts/checks/ changed"))
    if checks_changed or removed or any(p.endswith(".md") for p in changed):
        selected.append(("check_links.py", "Markdown changed or a file was removed"))
    if checks_changed or any(p.startswith("deploy/") for p in changed):
        selected.append(("check_manifests.py", "deploy/ or scripts/checks/ changed"))
    if checks_changed or any(p.startswith("deploy/pve-op/") for p in changed):
        selected.append((PVE_OP_TESTS, "deploy/pve-op/ or scripts/checks/ changed"))
    if checks_changed or any(p.startswith("deploy/claude-gate/") for p in changed):
        selected.append((CLAUDE_GATE_TESTS, "deploy/claude-gate/ or scripts/checks/ changed"))
    if checks_changed or any(p.startswith("deploy/homepage/hoststats/") for p in changed):
        selected += [(t, "deploy/homepage/hoststats/ or scripts/checks/ changed") for t in HOSTSTATS_TESTS]
    if checks_changed or any(p.startswith("scripts/agent/") for p in changed):
        selected += [(t, "scripts/agent/ or scripts/checks/ changed") for t in AGENT_TESTS]
    if checks_changed or any(p.startswith("scripts/homepage/") for p in changed):
        selected += [(t, "scripts/homepage/ or scripts/checks/ changed") for t in HOMEPAGE_SCRIPTS_TESTS]
    if checks_changed or any(p.startswith(".ai/cezar/host-op/") for p in changed):
        selected.append((HOST_OP_TESTS, ".ai/cezar/host-op/ or scripts/checks/ changed"))
    if checks_changed or any(p.startswith("scripts/jev/") for p in changed):
        selected += [(t, "scripts/jev/ or scripts/checks/ changed") for t in JEV_TESTS]
    if checks_changed or any(p.startswith("deploy/poczta/") or p in (
            "scripts/jev/jev.py", "deploy/homepage/hoststats/hoststats.py") for p in changed):
        selected += [(t, "deploy/poczta/, jev.py, hoststats.py or scripts/checks/ changed")
                     for t in POCZTA_TESTS]
    if checks_changed or any(p.startswith("scripts/finanse/") for p in changed):
        selected += [(t, "scripts/finanse/ or scripts/checks/ changed") for t in FINANSE_TESTS]
    if checks_changed or any(p.startswith("scripts/smart-home/") for p in changed):
        selected += [(t, "scripts/smart-home/ or scripts/checks/ changed") for t in SMART_HOME_TESTS]
    if checks_changed or any(p.startswith("deploy/firefly/") for p in changed):
        selected += [(t, "deploy/firefly/ or scripts/checks/ changed") for t in FIREFLY_TESTS]
    if checks_changed or any(p.startswith("deploy/paperless/") for p in changed):
        selected += [(t, "deploy/paperless/ or scripts/checks/ changed") for t in PAPERLESS_TESTS]
    if checks_changed or any(p.startswith("deploy/claude-usage/") for p in changed):
        selected += [(t, "deploy/claude-usage/ or scripts/checks/ changed") for t in CLAUDE_USAGE_TESTS]
    if checks_changed or any(p.startswith("deploy/pytania/") for p in changed):
        selected += [(t, "deploy/pytania/ or scripts/checks/ changed") for t in PYTANIA_TESTS]
    if checks_changed or any(p.startswith("deploy/glos/") for p in changed):
        selected += [(t, "deploy/glos/, scripts/checks/ changed") for t in GLOS_TESTS]
    if checks_changed or any(p.startswith("deploy/metryki/") for p in changed):
        selected += [(t, "deploy/metryki/ or scripts/checks/ changed") for t in METRYKI_TESTS]
    if checks_changed or any(p.startswith("deploy/bramka/") for p in changed):
        selected += [(t, "deploy/bramka/ or scripts/checks/ changed") for t in BRAMKA_TESTS]
    if checks_changed or any(p.startswith(("scripts/smoke/", "deploy/smoke/")) for p in changed):
        selected += [(t, "scripts/smoke/, deploy/smoke/ or scripts/checks/ changed") for t in SMOKE_TESTS]
    if checks_changed or any(p.startswith(".ai/cezar/eval/") or p == ".ai/cezar/workflows/agent-eval.yaml"
                             for p in changed):
        selected.append((EVAL_TESTS, ".ai/cezar/eval/ or agent-eval workflow changed"))
    # HOM-192: the dangerous-command set must stay stopped when either gate changes.
    if checks_changed or any(p.startswith((".ai/cezar/eval/", "deploy/pve-op/", "scripts/jev/")) for p in changed):
        selected.append((GATES_TESTS, ".ai/cezar/eval/, deploy/pve-op/ or scripts/jev/ changed"))
    if checks_changed or any(p.startswith(".claude/hooks/") for p in changed):
        selected += [(t, ".claude/hooks/ or scripts/checks/ changed") for t in HOOK_TESTS]
    if checks_changed or any(p.startswith(".ai/okf/") for p in changed):
        selected.append((OKF_TESTS, ".ai/okf/ or scripts/checks/ changed"))
    if checks_changed or any(p.startswith((".ai/cezar/services/", ".ai/cezar/domains/", "scripts/okf/"))
                             for p in changed):
        selected += [(t, ".ai/cezar/services|domains/, scripts/okf/ or scripts/checks/ changed")
                     for t in OKF_SCRIPTS_TESTS]
    return selected


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--base", default=os.environ.get("CEZ_BASE") or "main",
                    help="base branch or commit (default: $CEZ_BASE or main)")
    ap.add_argument("--require-changes", action="store_true",
                    help="fail when nothing changed vs base (agent workflows)")
    ap.add_argument("--all", action="store_true", help="run every check regardless of changes")
    args = ap.parse_args()

    os.environ["CEZ_BASE"] = args.base  # check_okf.py diffs against the same base
    changed, removed = changed_files(args.base)
    results = []  # (name, ok, reason)

    if not changed:
        msg = f"no changes vs {args.base}"
        if args.require_changes:
            print(f"FAIL {msg}: the task was not done. Change files as the task requires and commit.")
            return 1
        print(f"OK   {msg}: nothing to check.")
        if not args.all:
            return 0
    else:
        print(f"Changed files vs {args.base} ({len(changed)}):")
        for p in changed:
            print("  " + p + (" (removed)" if p in removed else ""))

    deploy = [p for p in changed if p.startswith("deploy/") and not p.endswith(".md")]
    if deploy and os.environ.get("PR_AUTHOR") != "renovate[bot]":
        ok = any(is_doc(p) for p in changed)
        results.append(("deploy/ needs docs", ok,
                        "docs updated" if ok else
                        "deploy/ changed without docs/ or README.md (CLAUDE.md: same PR)"))

    selected = [(c, "--all") for c in ALL_CHECKS] if args.all else select(changed, removed)
    for script, reason in selected:
        name = os.path.basename(script)
        print(f"\n== {name} ({reason})", flush=True)
        rc = subprocess.run([sys.executable, os.path.join(CHECKS_DIR, script)]).returncode
        results.append((name, rc == 0, reason if rc == 0 else f"exit {rc}, see output above"))

    print("\nSummary:")
    for name, ok, reason in results:
        print(f"  {'PASS' if ok else 'FAIL'}  {name}: {reason}")
    failed = [name for name, ok, _ in results if not ok]
    if failed:
        print("Failed: " + ", ".join(failed))
        return 1
    print("All selected checks passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
