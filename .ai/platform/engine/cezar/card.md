---
type: Guide
description: Engine part cezar - the old agent task runner in CT 104, being retired in favour of Orca (HOM-662); what still runs there and where the detail is.
domain: agent-factory
code_refs: []
docs: [deploy/orca/README.md, docs/tozsamosc-agentow.md]
generated: {by: claude-code/homelab, at: 2026-12-14T16:00:00Z}
stale_after: "2027-03-04"
---
# Engine part: cezar (retiring)

Part of [engine](../card.md). Host: [cezar](okf:infra/compute/cezar) (CT 104). Being retired: switch to Orca and Cezar off in HOM-662; successor [orca](../orca/card.md). Detail stays in cards [cezar](../../../okf/cezar.md), [cezar-workflows](../../../okf/cezar-workflows.md) and the host folder [cezar](../../services/orca/agent/card.md). Sources in brackets.

## Facts
- No Cezar panel any more: Caddy on CT 104 (`orca.home`) serves only the Orca registry `/orca/*`, everything else 404 (Cezar route removed in HOM-1275); its repo config was deleted in HOM-1571. [card cezar]
- Since HOM-728 `pr-review` and `higiena` start Orca runs by default; Cezar runs them only when switched back. [cards cezar, orca]
- `homelab-repo-sync` (5 min) pulls `main` and installs the Jev gate files, the managed Codex policy and the shared managed settings; so CT 104 follows `main` even while Cezar retires. [card cezar]
- Identity: every run is OS account `dev`; target tokens per profile live in `.ai/orca/tozsamosci.yaml`, plan in `docs/tozsamosc-agentow.md`. [card cezar]
- CT 104 has no SSH keys to `pve`, ASUS or CT 101 and no Docker; reads go through `pve-diag` (read-only) or the agent gate. [card cezar]
- The domain files moved to `.ai/domains/<d>/domena.yaml` in HOM-1571 (knowledge, not Cezar runtime); the service folders moved in HOM-1457. [`.ai/okf-format.md` „Local extensions”]

## Do
- New workflows go to Orca, not Cezar. [card orca]
- Deploy of the host files: `ssh pve-op deploy orca`. [card cezar]

## Don't
- Never add a Cezar-only feature; route it to [orca](../orca/card.md).

## Check
- Cezar is stopped (HOM-662); runs are in the Orca registry: `python3 scripts/orca/rejestr.py runs` from CT 103. [card cezar]
