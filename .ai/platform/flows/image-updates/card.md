---
type: Guide
description: Flow of container image updates (Renovate, Jev release-notes gate, renowacja deploy/rollback) and automated host/CT security patching and update reporting.
domain: platform
code_refs: []
docs: [docs/event-storming.md, .ai/platform/standards/updates/kod/README.md, .ai/platform/services/smoke/kod/README.md]
generated: {by: claude-code/homelab, at: 2026-12-19T18:48:59Z}
stale_after: "2027-03-06"
---
# Flow: image & OS updates

Crosses `platform` (`updates`, `metryki`, `smoke`, `homepage`, `jev`, `gh-runner`) and target `okf:modules/*` stacks. Part of [flows](okf:platform/flows). Detail stays in [updates](../../../okf/updates.md) and [updates-deploy](../../../okf/updates-deploy.md).

## Facts
- 1. **Image discovery:** WUD instances in CT 101 and CT 109 report pending image updates (`updates.image.found`); Renovate opens bump PRs — [updates](../../../okf/updates.md), [wud-krytyczne](okf:modules/wud-krytyczne), [metryki](okf:modules/metryki).
- 2. **Jev gate & CI:** `notatki.py` scores `automerge` Renovate PRs with Jev (`jev/informacje-o-wydaniu`) while `pr-checks.yml` runs on CT 105 — [jev](okf:platform/engine/jev), [gh-runner](okf:platform/engine/gh-runner), [smoke](okf:platform/services/smoke).
- 3. **Merge:** Renovate never merges itself (since HOM-1191); [merge-guard](okf:platform/engine/pr-flow) is the only merger and the owner-merge rules by class stay as in the owning card — merge eligibility and the manual deploy of stacks outside `AUTO` (major versions, Dockerfile) are in [updates](../../../okf/updates.md) and [updates-deploy](../../../okf/updates-deploy.md); owner asks follow [owner-asks](okf:platform/policies/owner-asks).
- 4. **Deploy, rollback & cleanup:** `homelab-renowacja` runs `wdroz.py` → `pve-op` → `smoke` (failure rolls back, opens revert PR + Linear issue); `homelab-sprzatanie` prunes old images — [pr-to-deploy](okf:platform/flows/pr-to-deploy), [smoke](okf:platform/services/smoke), [host-access](okf:platform/standards/host-access).
- 5. **OS updates & tiles:** `unattended-upgrades` patches CTs after the backup window (`updates.package.installed`); `update-report` POSTs host/CT status (`updates.report.sent`) to `hoststats` tiles — [unattended-upgrades](../../services/unattended-upgrades/agent/card.md), [update-report](../../services/update-report/agent/card.md), [homepage](okf:modules/homepage), [monitoring-and-alerts](okf:platform/flows/monitoring-and-alerts).

## Do
- Keep `module.yaml` (`deploy.mode`, `smoke`) in sync via `module_contracts.py` when changing a stack's update/deploy path — [smoke](okf:platform/services/smoke).

## Don't
- Never deploy or run OS upgrades inside the nightly backup window — [updates standard](okf:platform/standards/updates), [backup standard](okf:platform/standards/backup).

## Check
- Update tiles in [homepage](okf:modules/homepage) and `smoke.json` (detail in [updates-checks](../../../okf/updates-checks.md)).
