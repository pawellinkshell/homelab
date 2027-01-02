---
name: finance-documents
description: Adds or repairs a known receipt or bill source in odsiew.py (tuple DOKUMENTY) whose PDFs or .eml files go to consume/poczta/paragon|rachunki with a row in the queue stan/dokumenty/dokumenty.json, raises DOK_WERSJA and rescans the archive; run when a sender's receipts or bills should be linked to ledger transactions, or a known source stops producing documents.
---

# Procedure: receipt and bill sources

Unit of work: `DOKUMENTY`, `DOK_WERSJA` and the command `dokumenty` in `.ai/modules/poczta/kod/odsiew.py` (events `mail.attachment.saved`, `mail.document.queued`; carriers in [events.yaml](@/agent/events.yaml)). Module card: [card.md](@/card.md); detail facts: [mail-odsiew](../../../../okf/mail-odsiew.md); host: [CT 101](okf:infra/compute/docker). Commands run as `docker exec poczta-odsiew python /app/odsiew.py …`.

## When
- A new sender of receipts or bills should be matched to transactions (sources today: bolt, uber, enea, przelewy24, tpay, zec, ikano, curve). [`odsiew.py` `DOKUMENTY`]
- `dokumenty` shows a source with no new rows although mail arrives.

## Steps
1. Counts per source: `dokumenty`. [`odsiew.py` docstring]
2. New source: one tuple `(source, label folder paragon|rachunki, sender address regex, subject regex or None)` in `DOKUMENTY`; a source with two mails per payment (gateways) or an „Updated” receipt needs its own key so it yields one document (see przelewy24, tpay, curve). Add a test case in class `Documents`. [`odsiew.py` `DOKUMENTY`; mail-odsiew]
3. Raise `DOK_WERSJA` in the same change: the next loop pass scans the archive since 2025-01-01 again (meta `dokumenty_skan`); known ids are skipped. By hand: `dokumenty --skanuj`. [`odsiew.py` `DOK_WERSJA`]
4. Keep the carrier contract: files land as `.part` then rename in `/dokumenty` (= `consume/poczta`), the queue holds file, source, date, amount, kind, due and an optional match hint `klucz`, never mail text. A change of queue fields is an event change: edit [events.yaml](@/agent/events.yaml) and the domain `wiring.yaml` in the same PR. This container has no token of the document archive or the ledger. [`odsiew.py` `zapisz_dokument`, `KOLEJKA_DIR`; [card.md](@/card.md) Do]
5. PR, then deploy per [DEPLOY.md](@/deploy/DEPLOY.md) (restarts `odsiew`).

## Check
- `python3 .ai/modules/poczta/kod/test_odsiew.py` (class `Documents`).
- After the next pass `dokumenty` lists the new source with a count; the queue file has its rows (check counts, never print amounts or file names into Linear).
