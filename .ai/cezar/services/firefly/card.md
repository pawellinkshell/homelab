---
type: Module
description: Firefly III service card (deploy/firefly): events, rules and agent profile; stack facts stay in OKF card finance.
service: firefly
domain: papers-and-money
code_refs: [.ai/cezar/services/firefly/events.yaml, .ai/cezar/services/firefly/invariants.yaml, .ai/cezar/services/firefly/agent.yaml]
docs: [docs/finanse.md, deploy/firefly/README.md]
generated: {by: claude-code/homelab, at: 2026-12-04T17:53:13Z}
stale_after: "2027-02-18"
---
# Firefly III (service card)

Context „Finanse domowe” (`finance`) of domain papers-and-money. Generated facts: `generated.md`; rules: `invariants.yaml`; events: `events.yaml`; agent: `agent.yaml`.
Moved: module [firefly](okf:modules/firefly) (HOM-867 T4.2a) now holds the contract, events, agent and deploy; this folder stays until T7.

## Facts
- Stack facts (bank-sync, dokumenty, paragony, nakladka, Spliit) live in card [finance](../../../okf/finance.md); this card does not copy them. Narrower parts (HOM-569): [finance-bank-sync](../../../okf/finance-bank-sync.md), [finance-loans](../../../okf/finance-loans.md), [finance-documents](../../../okf/finance-documents.md), [finance-receipts](../../../okf/finance-receipts.md).
- Pivotal event „Transakcje pobrane z banku” = `finance.transactions.imported`: bank-sync at 05:30 writes `/opt/firefly/stan/eb-sync.json` after each pull (Homepage tile). Its consumers read the state file or poll the Firefly API; nothing is pushed.
- Matching (`finance.transaction.matched`): `dokumenty` every 30 min reads the mail queue and the receipt queue, writes `external_url`, the Paperless field `Firefly` and `stan/dokumenty.json`.
- No `manifest.json`: deploy by `ssh docker` (card [finance](../../../okf/finance.md)), so no pve-op deploy event is recorded for this stack.

## Do
1. Read card [finance](../../../okf/finance.md) before a change in `deploy/firefly/`; update facts there, not here.
2. A new carrier between Firefly and another service: add it to `events.yaml` here and to the other service's folder.

## Don't
- Never list an event without `status: proposed` unless code writes its carrier.
- Never put amounts, receipt items or a Spliit group id into an event carrier read outside CT 101.

## Check
- `python3 scripts/okf/service_facts.py`; `python3 scripts/smoke/smoke.py firefly`; tests `deploy/firefly/test_*.py`.

## Glossary
- bank-sync: our container that runs the Data Importer for every connected bank (Enable Banking).
- dokumenty: our container that links mail and scan documents to transactions.
- paragony: our receipt page; „Do Spliit” sends the partner's part of a receipt as a Spliit expense.
