---
type: Guide
description: Domain card of papers-and-money (Papiery i pieniądze) - contexts mail, documents and finance, the events that tie them, and which module card to read.
domain: papers-and-money
code_refs: []
docs: [.ai/domains/README.md, .ai/modules/firefly/kod/README.md]
generated: {by: claude-code/homelab, at: 2026-12-30T23:03:13Z}
stale_after: "2027-03-04"
---
# Domain: papers-and-money

Tier 1 domain of the modular monolith (format: [okf-format](../../okf-format.md) „Local extensions”), core type: household mail, documents and money. Ready apps hold the data; the glue between them is our own. The event-storming source is `.ai/domains/papers-and-money/domena.yaml` (moved in HOM-1571). Which module produces and consumes which event: [wiring.yaml](wiring.yaml). Sources in brackets.

## Facts
- Contexts (D4: documents stays a sub-context, mail stays here): [`.ai/domains/papers-and-money/domena.yaml` `contexts`]
  - `mail` (Poczta): the local read-only mailbox archive and Jev triage; aggregate Wiadomość; module [poczta](okf:modules/poczta). Mail hands documents to the archive (consume folders) and to finance (document queue), and shows ready report sections of both in its daily report ([wiring.yaml](wiring.yaml) `bindings`; the event loops in `cycles`).
  - `documents` (Dokumenty): scanned and mailed documents with OCR, types and deadlines; aggregate Dokument; module [paperless](okf:modules/paperless). Documents come in from the owner (scans, uploads) and from mail (consume folders); the archive feeds deadlines to the panel and the daily report, receipts to finance, and a nightly export to the backup. Own glossary in `.ai/domains/documents/domena.yaml` (`parent: papers-and-money`). [`.ai/domains/documents/domena.yaml`; [wiring.yaml](wiring.yaml)]
  - `finance` (Finanse domowe): the household ledger fed by banks and the split of shared costs with the partner; aggregate Transakcja.
- Flow between contexts: mail hands documents over through consume folders; documents feed finance with a receipt queue and a document list; finance and documents still depend on each other (a dependency cycle to resolve, described in [wiring.yaml](wiring.yaml) `cycles`). [same file, `relations`]
- Pivotal events: `paperless.document.consumed`, `finance.transactions.imported`. Upstream: the bank and the mailboxes (both behind anti-corruption layers); downstream: data continuity (backups) and observation (read models). [same file]
- Modules (tier 2) now: [spliit](okf:modules/spliit) - shared-cost settlement with the partner (context `finance`); [firefly](okf:modules/firefly) - the household ledger and its glue (bank pull, document matching, receipts page; context `finance`); [paperless](okf:modules/paperless) - the document archive with OCR, deadlines and receipt reading (context `documents`); [poczta](okf:modules/poczta) - the read-only mailbox archive, odsiew triage and webmail (context `mail`).
- Process rules that span modules live in [wiring.yaml](wiring.yaml) `invariants`, e.g. the partner's share is computed only by the settlement module, never by the ledger. [same file, `invariants`]

## Glossary
- wydatek wspólny: a shared cost sent for settlement; the settlement app, not the ledger, computes the partner's share.
- transakcja: a bank movement in the ledger; deduplicated by bank id, pending ones skipped.
- dokument / paragon: a file with OCR text / a shop receipt whose items can become a shared cost.
- korespondent / typ: who sent or issued a document / its document type (umowa, polisa, faktura, Rachunek/paragon, ...).
- termin: a deadline read from a document (date, action, amount).
- More terms: `.ai/domains/papers-and-money/domena.yaml` and `.ai/domains/documents/domena.yaml` (`glossary`).

## Do
- A task in this domain: read this card, then the module card it touches; cross-module effects go through events in [wiring.yaml](wiring.yaml).

## Don't
- Never let a module name another module; name the event (Invariant 1).
- Never put amounts, group ids or document contents into the repo, Linear or a PR.

## Check
- `python3 .ai/platform/engine/checks/kod/check_okf.py` (tier rules and wiring).
