---
type: Decision
title: Changing facts in cards carry code evidence
description: A card fact that changes (version, flag, schedule, port, list) gets a claim with a hashed line range; at most about 5 per card.
domain: agent-factory
status: stable
generated: {by: claude-code/homelab, at: 2026-12-05T10:16:00Z}
sources:
  - {id: HOM-473, resource: "https://linear.app/pawel-linkshell-homelab/issue/HOM-473"}
  - {id: HOM-457, resource: "https://linear.app/pawel-linkshell-homelab/issue/HOM-457"}
  - {id: okf-format, resource: /okf-format.md}
---
# Decision: Changing facts in cards carry code evidence
Copy that applies (HOM-1021): [platform/decisions/claims-with-evidence](../../platform/decisions/claims-with-evidence.md); a decision change goes there and the same PR mirrors it here.

Decided 2026-11-22 by the owner, after the HOM-457 pilot.

## Context
In the pilot `claims.py check` reported 2 drifts and both were real (Renovate bumped Immich, the card did not follow). No false alarms.

## Decision
Expand claims with evidence (HOM-455 format) to more cards. A fact gets a claim only when it changes: version pins, flags, schedules, ports, lists. At most about 5 per card. Start with stacks whose versions Renovate bumps (`deploy/*/docker-compose.yml`), especially stacks outside renowacja `AUTO`, and with gaps found by the HOM-415 audit that a check can catch.

## Consequences
- Rule for authors: [okf-format](../../okf-format.md) „Claims with code evidence”.
- Out of scope: automatic Linear tasks for stale claims; host state (cron, firewall), which no file range proves.
- Drift warns on Renovate PRs and fails a PR that touches the card or its evidence file (`check_okf.py`).
