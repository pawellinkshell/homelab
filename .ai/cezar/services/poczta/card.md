---
type: Module
description: Mail archive service card (.ai/modules/poczta/kod): events, rules and agent profile; stack facts stay in OKF card mail.
service: poczta
domain: papers-and-money
code_refs: [.ai/cezar/services/poczta/events.yaml, .ai/cezar/services/poczta/invariants.yaml, .ai/cezar/services/poczta/agent.yaml]
docs: [docs/poczta.md, .ai/modules/poczta/kod/README.md]
generated: {by: claude-code/homelab, at: 2026-12-10T18:20:06Z}
stale_after: "2027-02-18"
---
# Poczta (service card)

Context „Poczta” (`mail`) of domain papers-and-money. Generated facts: `generated.md`; rules: `invariants.yaml`; events: `events.yaml`; agent: `agent.yaml`.
Moved: module [poczta](okf:modules/poczta) (HOM-867 T6.3a) now holds the contract, events, agent and deploy; this folder stays until T7.

## Facts
- Stack facts live in OKF cards; this card does not copy them: archive, mbsync, accounts, webmail in [mail](../../../okf/mail.md); odsiew, Jev, reports, documents for Paperless and Firefly in [mail-odsiew](../../../okf/mail-odsiew.md); city break in [mail-travel](../../../okf/mail-travel.md); source cleanup in [mail-cleanup](../../../okf/mail-cleanup.md).
- Events: mail fetched into the Maildir, labelled by odsiew, PDFs saved to `consume/poczta/*` for Paperless, the document queue for Firefly `dokumenty`, the daily report via the HA webhook. Names `mail.<noun>.<past verb>`.
- Read only by design: the archive never sends, moves or deletes mail (except manual `sprzatanie` to the provider Trash, card [mail-cleanup](../../../okf/mail-cleanup.md)).

## Do
1. Read card [mail](../../../okf/mail.md) and the narrower card that owns the changed file (`code_refs`: [mail-odsiew](../../../okf/mail-odsiew.md), [mail-travel](../../../okf/mail-travel.md), [mail-cleanup](../../../okf/mail-cleanup.md)) before a change in `.ai/modules/poczta/kod/`; update facts there, not here.
2. A new carrier (file, folder, webhook) between odsiew and another service: add it to `events.yaml` here and to the consumer's folder.

## Don't
- Never list an event without `status: proposed` unless code writes its carrier.
- Never put message text or people's addresses into an event carrier read outside the stack (ids and counts only).

## Check
- `python3 scripts/okf/service_facts.py` (generated.md, invariants); `python3 scripts/smoke/smoke.py poczta`.

## Glossary
- odsiew: our triage container (labels, reports, documents); Jev: the label model behind odsiew.
- etykieta: a label odsiew gives a message (do-zrobienia, szum, paragon, okazja, ...).
- kolejka dokumentów: `stan/dokumenty/dokumenty.json`, the mail documents Firefly `dokumenty` matches.
