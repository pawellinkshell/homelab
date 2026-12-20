---
type: Guide
description: Domain card of foundations (Fundamenty) - shared configuration every app relies on (identity, secrets, addresses, read models of the shared host, agent traces, knowledge cards, the CT 109 images and the start panel), its modules and which card to read today.
domain: foundations
code_refs: []
docs: [.ai/domains/README.md, .ai/modules/pocket-id/kod/README.md, .ai/modules/homepage/kod/README.md, .ai/modules/langfuse/kod/README.md]
generated: {by: claude-code/homelab, at: 2026-12-20T17:36:32Z}
stale_after: "2027-03-04"
---
# Domain: foundations

Tier 1 domain of the modular monolith (format: [okf-format](../../okf-format.md) „Local extensions”), generic type: configuration, not a model; identity, secrets, addresses and names that every other domain uses. It took the two stacks that fit no other domain (HOM-1116, coordinator's choice for the owner, 2026-12-09). The event-storming source stays `.ai/domains/foundations/domena.yaml` until T7 (HOM-867). Which side produces and consumes which event: [wiring.yaml](wiring.yaml). Sources in brackets.

## Facts
- Contexts: [`.ai/domains/foundations/domena.yaml` `contexts`; `observation`: this card]
  - `identity` (Tożsamość i sekrety): Pocket ID, forward auth, Vaultwarden, lab CA; aggregates Sekret, Konto.
  - `network` (Sieć i nazwy): AdGuard, router reservations, Tailscale; aggregate Adres IP.
  - `observation` (Obserwacja): read models with no domain events (metryki: the shared Docker host; langfuse: agent traces, owner decision 2026-12-09, HOM-1116; wiedza: the agents' knowledge cards, coordinator's choice 2026-12-09, HOM-1116; wud-krytyczne: the CT 109 image versions, coordinator's choice 2026-12-09, HOM-1116; homepage: the start panel and its probes, owner decision 2026-12-10, HOM-1116); no domain events, only technical feeds and no domain agent. Event storming calls it a read model, not a context; it is named a context here only so the module has a parent. Until T7 metryki, wud-krytyczne and homepage stay listed in `.ai/domains/platform/domena.yaml` and langfuse in `.ai/domains/agent-factory/domena.yaml`. [`.ai/domains/README.md` „Obserwacja”]
- Pivotal events: none (`pivotal_events: []`). Events with a carrier today: `identity.user.authenticated`, `monitoring.metrics.exposed`, `monitoring.state.mirrored`, `updates.image.found`, `monitoring.probe.failed`, `monitoring.summary.published`; consumed from platform services: `updates.report.sent`, `backup.dumps.written`, `deployments.smoke.finished`. [module `events.yaml`; [wiring.yaml](wiring.yaml)]
- Upstream: the router and the Tailscale admin (owner only). Downstream: every app (OHS: OIDC and forward auth) and the platform's tiles, Gatus and smoke (metrics and state files). [`.ai/domains/foundations/domena.yaml`]
- Modules (tier 2): [pocket-id](okf:modules/pocket-id) (context `identity`, stack in CT 109), [metryki](okf:modules/metryki) (context `observation`, stack in CT 101), [langfuse](okf:modules/langfuse) (context `observation`, stack in CT 110), [wiedza](okf:modules/wiedza) (context `observation`, build in CT 103, stack in CT 101), [wud-krytyczne](okf:modules/wud-krytyczne) (context `observation`, stack in CT 109), [tailnet](okf:modules/tailnet) (context `network`, stack in CT 101), [homepage](okf:modules/homepage) (context `observation`, stack in CT 109). lab and vaultwarden stay platform agents or cards for now.
- Read today: [sso](../../okf/sso.md) (groups, OIDC clients, apps behind forward auth), [secrets](../../okf/secrets.md), [network-ip](../../okf/network-ip.md), [tailscale](../../okf/tailscale.md), [monitoring](../../okf/monitoring.md) (metric names, disk kinds), [langfuse](../../okf/langfuse.md) (importers, keys, disk).

## Glossary
- sekret: a token, password or key; never in the repo; only the owner creates it.
- token usługi: one token per service, minimal permissions, read-only where possible.
- rezerwacja: a router DHCP reservation; gives the `*.home` name; needed before a static IP is used.
- adres: a static IP, first free in `.16`–`.99` of `192.168.51.0/24`.
- klucz dostępu: a passkey login through Pocket ID.
- Source: `.ai/domains/foundations/domena.yaml` `glossary`.

## Do
- A task in this domain: read this card, then the card of the module it touches; cross-module effects go through events in [wiring.yaml](wiring.yaml).

## Don't
- Never write a secret into the repo or ask for one in chat; the owner creates every token.
- Never let a module name another module; name the event (Invariant 1).

## Check
- `python3 .ai/platform/engine/checks/kod/check_okf.py` (tier rules and wiring).
