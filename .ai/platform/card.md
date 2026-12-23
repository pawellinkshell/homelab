---
type: Guide
description: Root card of the platform tier - cross-cutting software standards every module and agent follows, and where each one lives.
domain: platform
code_refs: []
docs: [.ai/platform/services/vaultwarden/kod/README.md, .ai/modules/pocket-id/kod/README.md, .ai/platform/services/nightly-backup/kod/README.md, .ai/platform/services/pve-op/kod/README.md, .ai/platform/engine/claude-gate/kod/README.md, .ai/platform/standards/model-routing/README.md, .ai/platform/standards/handoff/README.md]
generated: {by: claude-code/homelab, at: 2026-12-20T23:57:45Z}
stale_after: "2027-03-04"
---
# Platform (tier 0)

Root of `.ai/platform/` (id `okf:platform`), one of the two tier-0 roots of the modular monolith (format: [okf-format](../okf-format.md) „Local extensions”). Hosts and network are the other root, `.ai/infra/`. A lower tier never depends on a higher one: domains and modules may name these cards, these cards never name a module (exception: the flow cards in `flows/`, see okf-format „Local extensions”).

## Facts
- `standards/<s>/card.md` (id `okf:platform/standards/<s>`): one rule set that binds every module and agent. Each standard is condensed from the older card in `.ai/okf/`, which keeps the operational detail and points here.
- Standards now:
  - [secrets](standards/secrets/card.md): registry, vault, one token per service, what agents may do with a secret.
  - [sso](standards/sso/card.md): one passkey identity provider, forward auth, access by group, local emergency account.
  - [backup](standards/backup/card.md): nightly vzdump, own jobs for data outside it, offsite copy, restore tests.
  - [host-access](standards/host-access/card.md): three lanes, pve-op first, no workarounds.
  - [verifiability](standards/verifiability/card.md): oracles per change type in the matrix, bounded context.
  - [token-economy](standards/token-economy/card.md): short sessions, effort medium, cache-aware breaks.
  - [model-routing](standards/model-routing/card.md): cheapest model that keeps quality, always pinned.
  - [handoff](standards/handoff/card.md): checkpoint, fresh session, short English prompt.
  - [updates](standards/updates/card.md): every layer updated automatically or reported, risk model per layer.
- `services/<x>/card.md` (id `okf:platform/services/<x>`): one shared platform service, its code in `deploy/<x>/` (`code_refs`), deploy knowledge in `services/<x>/deploy/DEPLOY.md`. Identity and access now:
  - [pocket-id](okf:modules/pocket-id): passkey identity provider and forward auth; a module of domain foundations since HOM-1351.
  - [tailnet](okf:modules/tailnet): shared Tailscale Serve nodes for remote names; a module of domain foundations since HOM-1116.
  - [vaultwarden](services/vaultwarden/card.md): the only password vault, `deploy: manual`.
- Observability and deploy checks now:
  - [smoke](services/smoke/card.md): smoke checks every 30 min, deploy after merge with rollback, drift and image cleanup.
  - [metryki](okf:modules/metryki): CT 101 container metrics, state files for tiles, image-version watcher; a module of domain foundations since HOM-1351.
  - [vzdump-check](services/vzdump-check/card.md): read-only verdict on the nightly backup.
  - [audit](services/audit/card.md): generated audit pages of the homelab at `lab.home:3000/audyt/`.
  - [glances](services/glances/card.md): host sensors API for Homepage.
- Operations and views now:
  - [wiedza](okf:modules/wiedza): the page that shows every knowledge card; a module of domain foundations since HOM-1116.
  - [homepage](okf:modules/homepage): the start panel that renders tiles, its API and probes; a module of domain foundations since HOM-1412.
- [engine](engine/card.md) (id `okf:platform/engine`): the agent engine of domain `agent-factory` - one routing card per part (claude-code, orca, jev, claude-gate, gh-runner, pr-flow, tokens), detail in the older `.ai/okf/` cards.
- [flows](flows/card.md) (id `okf:platform/flows`): cross-module and cross-tier operational flows derived from `wiring.yaml`, `.ai/domains/README.md` and service events.
- Owner policies (durable agent rules): [policies/index.md](policies/index.md) (ids `okf:platform/policies/<x>`, T3b); the older cards in `.ai/okf/policies/` are pointers (HOM-1029).
- Owner decisions: [decisions/index.md](decisions/index.md) (ids `okf:platform/decisions/<x>`, T3b); the older cards in `.ai/okf/decisions/` are pointers (HOM-1029).

## Do
- A task touching a cross-cutting concern: read the standard first, then the older card it links for commands and host detail.
- A change of a standard's rule updates the standard and, when the detail changes too, the older card in the same PR.

## Don't
- Never describe hardware, hosts or guests here: that is `.ai/infra/`.
- Never name a business module in a platform card (Invariant 1, tier rule).

## Check
- `python3 .ai/platform/engine/checks/kod/check_okf.py` lists these cards with ids `platform` and `platform/standards/<s>`.
