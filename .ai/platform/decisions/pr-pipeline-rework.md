---
type: Decision
title: PR pipeline rework - D1 to D5
description: Matrix replay advisory and nightly, Codex review blocks class B (owner 2026-12-05), 6 fix rounds (owner-granted extras up to 11) then an owner ask, past 11 one round per fix head (HOM-1203), main-ro moved at once after a merge, docs-only PRs without a model review.
domain: agent-factory
status: stable
governance: constraint
generated: {by: claude-code/homelab, at: 2026-12-20T23:57:45Z}
sources:
  - {id: HOM-854, resource: "https://linear.app/pawel-linkshell-homelab/issue/HOM-854"}
  - {id: HOM-860, resource: "https://linear.app/pawel-linkshell-homelab/issue/HOM-860"}
  - {id: HOM-865, resource: "https://linear.app/pawel-linkshell-homelab/issue/HOM-865"}
  - {id: HOM-866, resource: "https://linear.app/pawel-linkshell-homelab/issue/HOM-866"}
  - {id: HOM-1078, resource: "https://linear.app/pawel-linkshell-homelab/issue/HOM-1078"}
  - {id: HOM-1083, resource: "https://linear.app/pawel-linkshell-homelab/issue/HOM-1083"}
---
# Decision: PR pipeline rework - D1 to D5

Decided 2026-12-03 by the owner (HOM-854, all five „tak”).

## Context
merge-guard work took 2–3 days per change: the Codex second review found a new edge case every round while Claude passed (#841: 7 rounds, #844: 8 rounds and a protection bypass), the round limit of 5 ended in `failure` with no way out but bypassing `main` protection, and every PR, also documentation, waited for a model review.

## Decision
- D1: `macierz-replay` is advisory and runs nightly, outside the blocking path (HOM-859, HOM-863).
- D2 (owner decision 2026-12-05, HOM-1078 and HOM-1083; replaces the advisory D2 of HOM-866 and HOM-883): class B merges only when both reviews of the same head passed, Claude (`pr-review`) and the Codex second review (`recenzja_codex`, `pr-review-b`), in every round. Every FAIL of the second review blocks like a FAIL of the first. merge-guard and `automerge` both require it; right before the merge both read the commit statuses `Orca review` and `Orca review B` of the head again and refuse unless both are `success`. The deterministic checks K1–K3 (`recenzja-b`) still block.
- D3: merge-guard allows 2 fix rounds (`MAX_ROUNDS`; 6 since HOM-1252, owner 2026-12-08, the total with extra rounds at most 11; past 11 each new head with a commit that changes the tree, not empty and not only a merge of main, gets one more round without the owner, HOM-1203), then the `merge-guard` status stays `pending` with an owner ask, never `failure` (HOM-865). The owner adds rounds only in the root-owned file `/etc/homelab/merge-guard-rundy` in CT 103 (fixed path, no environment variable; line `<PR> <N> HOM-xx`, N 1–9 = all extra rounds of the PR, the largest line counts), never with a GitHub label: the agent token acts as the owner on GitHub, so a label cannot tell them apart.
- D4: merge-guard moves `main-ro` right after a merge, not up to 5 min later by the `ct103-zadanie` timer (HOM-861).
- D5: a docs-only PR (`automerge.docs_only`: only class A paths that are OKF cards `.ai/okf/**/*.md`, `README.md` files in `.ai/` (owner 2026-12-20, HOM-1874) or `*.md` outside `.ai/`) needs no model review; deterministic checks still apply (HOM-866).

## Consequences
- The `pr-review` tool keeps its own cap of 5 runs per PR ([review-limit](review-limit.md)); that cap binds manual runs; runs that merge-guard starts follow its budget of 6 fix rounds, 11 with owner-granted extras plus one per fix head past 11 (HOM-1250, HOM-1252, HOM-1203: merge-guard passes its budget as `PR_REVIEW_LIMIT`).
- `main` protection is unchanged: the required `merge-guard` status is the gate ([merge-settings](merge-settings.md)).
- The merge-guard engine part of D5 (no review start for a docs-only head) follows in a class B PR of HOM-860 after HOM-866. The round-1 repro rule of the old D2 no longer gates a merge (HOM-1078); its leftovers are HOM-1088.
- Cards: [merge-guard](../../okf/merge-guard.md), [pr-review](../../okf/pr-review.md).
