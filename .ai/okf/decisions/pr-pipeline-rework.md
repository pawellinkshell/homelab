---
type: Decision
title: PR pipeline rework - D1 to D5
description: Matrix replay advisory and nightly, Codex review advisory, 2 fix rounds then an owner ask, main-ro moved at once after a merge, docs-only PRs without a model review.
domain: agent-factory
status: stable
governance: constraint
generated: {by: claude-code/homelab, at: 2026-12-05T11:09:00Z}
sources:
  - {id: HOM-854, resource: "https://linear.app/pawel-linkshell-homelab/issue/HOM-854"}
  - {id: HOM-860, resource: "https://linear.app/pawel-linkshell-homelab/issue/HOM-860"}
  - {id: HOM-865, resource: "https://linear.app/pawel-linkshell-homelab/issue/HOM-865"}
  - {id: HOM-866, resource: "https://linear.app/pawel-linkshell-homelab/issue/HOM-866"}
---
# Decision: PR pipeline rework - D1 to D5
Copy that applies (HOM-1025): [platform/decisions/pr-pipeline-rework](../../platform/decisions/pr-pipeline-rework.md); a decision change goes there and the same PR mirrors it here.

Decided 2026-12-03 by the owner (HOM-854, all five „tak”).

## Context
merge-guard work took 2–3 days per change: the Codex second review found a new edge case every round while Claude passed (#841: 7 rounds, #844: 8 rounds and a protection bypass), the round limit of 5 ended in `failure` with no way out but bypassing `main` protection, and every PR, also documentation, waited for a model review.

## Decision
- D1: `macierz-replay` is advisory and runs nightly, outside the blocking path (HOM-859, HOM-863).
- D2: in class B only Claude blocks. The Codex second review (`recenzja_codex`, `pr-review-b`) is advisory: its FAIL blocks only in round 1 and only with a concrete test or repro; other findings stay in its PR comment. The deterministic checks K1–K3 (`recenzja-b`) still block. `automerge` needs only K1–K3 of the second review (HOM-866).
- D3: merge-guard allows 2 fix rounds (`MAX_ROUNDS`), then the `merge-guard` status stays `pending` with an owner ask, never `failure` (HOM-865). The owner adds rounds only in the root-owned file `/etc/homelab/merge-guard-rundy` in CT 103 (fixed path, no environment variable; line `<PR> <N> HOM-xx`, N 1–9 = all extra rounds of the PR, the largest line counts), never with a GitHub label: the agent token acts as the owner on GitHub, so a label cannot tell them apart.
- D4: merge-guard moves `main-ro` right after a merge, not up to 5 min later by the `ct103-zadanie` timer (HOM-861).
- D5: a docs-only PR (`automerge.docs_only`: class A paths under `docs/`, OKF cards `.ai/okf/**/*.md`, `*.md` outside `.ai/`) needs no model review; deterministic checks still apply (HOM-866).

## Consequences
- The `pr-review` tool keeps its own cap of 5 runs per PR ([review-limit](review-limit.md)); merge-guard's budget of 2 fix rounds is stricter and is what an agent meets first.
- `main` protection is unchanged: the required `merge-guard` status is the gate ([merge-settings](merge-settings.md)).
- The merge-guard engine part of D2 and D5 (round-1 repro rule, no review start for a docs-only head) follows in a class B PR of HOM-860 after HOM-866.
- Cards: [merge-guard](../merge-guard.md), [pr-review](../pr-review.md).
