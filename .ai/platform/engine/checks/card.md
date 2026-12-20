---
type: Guide
description: Engine part checks - the repo checks `run_checks.py` runs per the verifiability matrix (CI, review, hooks, agents before a PR) and the commit-msg hook; which check covers what is in card verifiability.
domain: agent-factory
code_refs: [.ai/platform/engine/checks/kod/**]
docs: [docs/pr-review.md]
generated: {by: claude-code/homelab, at: 2026-12-20T17:36:32Z}
stale_after: "2027-03-20"
---
# Engine part: checks (repo checks)

Part of [engine](../card.md). Detail stays in card [verifiability](../../../okf/verifiability.md); this card only routes. Sources in brackets.

## Facts
- `kod/run_checks.py` runs the oracles `.ai/verifiability-matrix.json` gives the changed files; `--all` runs every one. [`kod/run_checks.py`; `kod/matrix.py`]
- Form rules of commits and PR bodies are data in `kod/forma.json`, read by `kod/check_forma.py` and the `commit-msg` hook. [`kod/check_forma.py`; `kod/hooks/commit-msg`]
- Nothing is installed: callers run the files from a checkout. The hook is off until the owner sets `core.hooksPath` in a clone. [kod/README.md]
- `scripts/checks/` holds only stubs that run the files here: `check_forma.py`, `check_ip_map.py`, `check_homepage.py`, `check_pr_ci_claim.py` for `.github/workflows/` (HOM-1824); HOM-1821 deletes them. [kod/README.md]

## Do
- A new check gets its oracle in the matrix and a `test_*.py` next to it.

## Don't
- Never point `core.hooksPath` at a folder a worktree of the clone lacks: git skips a missing hook without a word.

## Check
- `python3 .ai/platform/engine/checks/kod/run_checks.py`; stubs and hook: `python3 .ai/platform/engine/checks/kod/test_stare_sciezki.py`.
