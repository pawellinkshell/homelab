---
type: Guide
description: Flow of a Pull Request from CI and local checks through merge-guard review, eval, merge and post-merge deploy with smoke verification and rollback.
domain: agent-factory
code_refs: []
docs: [.ai/domains/README.md, .ai/platform/standards/handoff/README.md, .ai/platform/engine/merge-guard/kod/README.md, .ai/platform/services/smoke/kod/README.md]
generated: {by: gemini/homelab, at: 2026-12-20T23:57:45Z}
stale_after: "2027-03-06"
---
# Flow: PR → CI → merge-guard → deploy → smoke

Crosses `agent-factory`, `platform` (`gh-runner`, `smoke`, `pve-op`) and every deployed stack (`integration.pr.merged` in domain `wiring.yaml`). Part of [flows](okf:platform/flows). Detail stays in [merge-guard](../../../okf/merge-guard.md) and [updates-deploy](../../../okf/updates-deploy.md).

## Facts
- 1. **Checks:** PR (`Closes HOM-xx`) runs `run_checks.py` and GitHub `pr-checks.yml` on CT 105 — [gh-runner](okf:platform/engine/gh-runner), [verifiability](okf:platform/standards/verifiability), [gh-runner node](okf:infra/compute/gh-runner).
- 2. **Review & eval:** `merge-guard` checks entry gates, then starts `pr-review` (Claude; plus Codex via `orca` for class B) and `agent-eval-rfc` for `model-prompt` paths under subscription pause rules — [pr-flow](okf:platform/engine/pr-flow), [orca](okf:platform/engine/orca), [tokens](okf:platform/engine/tokens), [pr-loop](okf:platform/policies/pr-loop).
- 3. **Merge (`PR_MERGED`):** `automerge` merges class A/B; class C waits for the owner — [pr-flow](okf:platform/engine/pr-flow), [clean-workflow](okf:platform/policies/clean-workflow).
- 4. **Deploy (`integration.pr.merged`):** `homelab-renowacja` (`wdroz.py`, or manual agent `wdroz.py` for `manual` stacks) calls `pve-op` `app-deploy` / `deploy` from `origin/main` — [smoke](okf:platform/services/smoke), [host-access](okf:platform/standards/host-access), [claude](okf:infra/compute/claude).
- 5. **Smoke & rollback:** `smoke.py` and browser `e2e.py` verify the target; failure triggers `pve-op` rollback + owner ask, success updates `drift` and PR label `wdrożone` — [smoke](okf:platform/services/smoke), [homepage](okf:modules/homepage), [owner-asks](okf:platform/policies/owner-asks).

## Do
- Own the PR through CI and review, and verify class B deploy + smoke status before closing — [pr-loop](okf:platform/policies/pr-loop).

## Don't
- Never merge outside `automerge` or re-run review on the same SHA — [pr-flow](okf:platform/engine/pr-flow).

## Check
- `gh pr view <N> --json state,statusCheckRollup`, `merge-guard` panel, and `smoke.json` (detail in [merge-guard](../../../okf/merge-guard.md)).
