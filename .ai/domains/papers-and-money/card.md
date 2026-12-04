---
type: Guide
description: Domain card of papers-and-money (Papiery i pieniądze) - contexts mail, documents and finance, the events that tie them, and which module card to read.
domain: papers-and-money
code_refs: []
docs: [docs/event-storming.md, docs/finanse.md]
generated: {by: claude-code/homelab, at: 2026-12-04T17:53:13Z}
stale_after: "2027-03-04"
---
# Domain: papers-and-money

Tier 1 domain of the modular monolith (format: [okf-format](../../okf-format.md) „Local extensions”), core type: household mail, documents and money. Ready apps hold the data; the glue between them is our own. The event-storming source stays `.ai/cezar/domains/papers-and-money.yaml` until T7 (HOM-867). Which module produces and consumes which event: [wiring.yaml](wiring.yaml). Sources in brackets.

## Facts
- Contexts (D4: documents stays a sub-context, mail stays here): [`.ai/cezar/domains/papers-and-money.yaml` `contexts`]
  - `mail` (Poczta): the local read-only mailbox archive and Jev triage; aggregate Wiadomość.
  - `documents` (Dokumenty): scanned and mailed documents with OCR, types and deadlines; aggregate Dokument; own glossary in `.ai/cezar/domains/documents.yaml` (`parent: papers-and-money`).
  - `finance` (Finanse domowe): the household ledger fed by banks and the split of shared costs with the partner; aggregate Transakcja.
- Flow between contexts: mail hands documents over through consume folders; documents feed finance with a receipt queue and a document list; finance and documents still depend on each other (a dependency cycle to resolve). [same file, `relations`]
- Pivotal events: `paperless.document.consumed`, `finance.transactions.imported`. Upstream: the bank and the mailboxes (both behind anti-corruption layers); downstream: data continuity (backups) and observation (read models). [same file]
- Modules (tier 2) now: [spliit](okf:modules/spliit) - shared-cost settlement with the partner (context `finance`); [firefly](okf:modules/firefly) - the household ledger and its glue (bank pull, document matching, receipts page; context `finance`). The other services of the domain still live as Cezar service folders until their module task (T4.3).
- Process rules that span modules live in [wiring.yaml](wiring.yaml) `invariants`, e.g. the partner's share is computed only by the settlement module, never by the ledger. [same file, `invariants`]

## Glossary
- wydatek wspólny: a shared cost sent for settlement; the settlement app, not the ledger, computes the partner's share.
- transakcja: a bank movement in the ledger; deduplicated by bank id, pending ones skipped.
- dokument / paragon: a file with OCR text / a shop receipt whose items can become a shared cost.
- More terms: `.ai/cezar/domains/papers-and-money.yaml` and `documents.yaml` (`glossary`).

## Do
- A task in this domain: read this card, then the module card it touches; cross-module effects go through events in [wiring.yaml](wiring.yaml).

## Don't
- Never let a module name another module; name the event (Invariant 1).
- Never put amounts, group ids or document contents into the repo, Linear or a PR.

## Check
- `python3 scripts/checks/check_okf.py` (tier rules and wiring).
