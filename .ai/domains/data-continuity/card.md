---
type: Guide
description: Domain card of data-continuity (Ciągłość danych) - context backup, the nightly backup flow and its events, the planned modules and which tier 0 card holds the detail.
domain: data-continuity
code_refs: []
docs: [docs/event-storming.md]
generated: {by: claude-code/homelab, at: 2026-12-04T19:25:00Z}
stale_after: "2027-03-04"
---
# Domain: data-continuity

Tier 1 domain of the modular monolith (format: [okf-format](../../okf-format.md) „Local extensions”), supporting type: the nightly backup chain on Lenovo PVE, ASUS PBS and offsite, and its checks. The event-storming source stays `.ai/cezar/domains/data-continuity.yaml` until T7 (HOM-867). Which side produces and consumes which event: [wiring.yaml](wiring.yaml). Sources in brackets. This card only routes; hosts, jobs and times live in the cards below.

## Facts
- Context: `backup` (Kopie zapasowe): vzdump, the pxar jobs, nightly-backup, offsite and zdarzenia-hostow; aggregate Noc kopii. [`.ai/cezar/domains/data-continuity.yaml` `contexts`]
- Flow „Noc kopii”: wake ASUS → PBS answers → vzdump `all=1` (vault copy and database dumps at its start) → pxar copies after `job-end` → offsite copy → ASUS always powered off at the end → the morning check → night checked or incomplete. [`docs/event-storming.md` „Poziom procesów” 2; [wiring.yaml](wiring.yaml)]
- Pivotal event: `backup.night.checked`, still proposed: no positive verdict is written; a bad night writes INVARIANT_VIOLATED `noc-kompletna` / `noc-bez-bledow`. Events with a carrier today: `backup.step.started`, `backup.step.finished`, `backup.step.failed`, `backup.dumps.written`, `backup.offsite.sent`, `backup.restore.tested`. [`.ai/cezar/domains/data-continuity.yaml`; `.ai/cezar/services/nightly-backup/events.yaml`]
- Upstream: every context with data (conformist; Paperless publishes an export). Downstream: the agent factory (a Linear bug on a bad night). [`.ai/cezar/domains/data-continuity.yaml`]
- Where the detail lives (not repeated here):
  - Hosts: [ASUS and PBS](okf:infra/nodes/asus) (datastore, WoL, power strip, nightly window), [network disk node](okf:infra/nodes/nas) and its [CT 106](okf:infra/compute/nas), the iPhone backup [CT 201](okf:infra/compute/iphone-kopia).
  - Standard and check: [backup standard](okf:platform/standards/backup) (what vzdump covers, own jobs, offsite, restore tests), [vzdump-check](okf:platform/services/vzdump-check) (the verdict at 06:00).
  - Operations: [backup](../../okf/backup.md) (timeline, pxar jobs, dumps, offsite, step events), [nas](../../okf/nas.md).
- Modules (tier 2): [iphone-kopia](okf:modules/iphone-kopia) (T6.6, the nightly iPhone backup in CT 201). `pbs` and `nas` are tier 0 hosts and the vzdump night is a platform service, so the rest stays in the cards above and the Cezar service folders `.ai/cezar/services/<service>/` until T7. [HOM-964]

## Glossary
- noc: one nightly backup run, about 01:55-04:47, while ASUS is awake.
- krok: one step of the night (wake, dumps, vzdump, pxar, offsite, shutdown); started, done or failed.
- noc sprawdzona: the night has every step done without error (invariants noc-kompletna, noc-bez-bledow).
- retencja: kept copies, 14 daily / 8 weekly / 12 monthly.
- odtworzenie: a restore test of one guest from PBS (HOM-18); the domain file says „not yet an event”, while `.ai/cezar/services/nightly-backup/events.yaml` has `backup.restore.tested` (HOM-479); open as HOM-945.
- Source: `.ai/cezar/domains/data-continuity.yaml` `glossary`.

## Do
- A task in this domain: read this card, then the tier 0 card or service folder it touches; cross-module effects go through events in [wiring.yaml](wiring.yaml).

## Don't
- Never copy host, job or time facts into this card; link the tier 0 card.
- Never let a database dump stop the night (aggregate Noc kopii, `docs/event-storming.md` „Agregaty”).
- Never let a future module name another module; name the event (Invariant 1).

## Check
- `python3 scripts/checks/check_okf.py` (tier rules and wiring).
