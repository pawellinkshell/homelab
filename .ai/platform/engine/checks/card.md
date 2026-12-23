---
type: Guide
description: Engine part checks - the repo checks `run_checks.py` runs per the verifiability matrix (CI, review, hooks, agents before a PR) and the commit-msg hook; which check covers what is in card verifiability.
domain: agent-factory
code_refs: [.ai/platform/engine/checks/kod/**]
docs: [.ai/platform/engine/pr-flow/kod/README.md]
generated: {by: claude-code/homelab, at: 2026-12-23T16:40:39Z}
stale_after: "2027-03-20"
---
# Engine part: checks (repo checks)

Part of [engine](../card.md). Detail stays in card [verifiability](../../../okf/verifiability.md); this card only routes. Sources in brackets.

## Facts
- `kod/run_checks.py` runs the oracles `.ai/verifiability-matrix.json` gives the changed files; `--all` runs every one. [`kod/run_checks.py`; `kod/matrix.py`]
- Form rules of commits and PR bodies are data in `kod/forma.json`, read by `kod/check_forma.py` and the `commit-msg` hook. [`kod/check_forma.py`; `kod/hooks/commit-msg`]
- `kod/check_isolation.py` (HOM-1987, type `any`): no module reaches into another one, and infra, smoke, homepage and metryki name no concrete module. Known violations: `kod/isolation_known.json` (`{file: {rule: [target]}}`, class C, only shrinks); a fixed violation whose entry stays fails too. The generated `PUBLISHED` block of metryki's `stan.py` may name modules only while it equals the output of `published.py`; a block that differs fails and no entry waives it (HOM-1996). [`kod/check_isolation.py`]
- Nothing is installed: callers run the files from a checkout. The hook is off until the owner sets `core.hooksPath` in a clone. [kod/README.md]

## Do
- A new check gets its oracle in the matrix and a `test_*.py` next to it.

## Don't
- Never add an entry to `kod/isolation_known.json` to get green: fix the code. Exception: the mandatory Homepage tile, Gatus and smoke entries of a new app (owner merges that PR). Remove an entry in the PR that fixes it.
- Never point `core.hooksPath` at a folder a worktree of the clone lacks: git skips a missing hook without a word.

## Check
- `python3 .ai/platform/engine/checks/kod/run_checks.py`; hook: `.ai/platform/engine/checks/kod/test_hook.py`.
