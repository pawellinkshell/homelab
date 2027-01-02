---
name: mail-pdfs
description: Runs or tunes the mail PDF export of odsiew.py (command zalaczniki) that drops document-like PDF attachments, also from unencrypted zips, into consume/poczta/zalaczniki - dry run, daily archive backfill, zip-only pass, sender and file-name rules; run when the owner wants archive PDFs imported, a document PDF was missed or noise came through, or the export must be paused.
---

# Procedure: mail PDF attachments

Unit of work: `zalaczniki` in `.ai/modules/poczta/kod/odsiew.py` (constants `ZAL_*`, table `zalaczniki`; event `mail.attachment.saved`, carrier in [events.yaml](@/agent/events.yaml)). Module card: [card.md](@/card.md); detail facts: [mail-odsiew](../../../../okf/mail-odsiew.md); host: [CT 101](okf:infra/compute/docker). Commands run as `docker exec poczta-odsiew python /app/odsiew.py …`.

## When
- The owner wants older archive PDFs imported, or a document PDF from mail is missing, or noise PDFs arrive.
- The document side reports too many imports at once and the export must pause.

## Steps
1. Counts per sender domain: `zalaczniki`. Dry run over the archive (writes nothing): `zalaczniki 2025-01-01`; save at once: `zalaczniki <DATE> --zapisz`. [`odsiew.py` docstring]
2. Backfill in daily batches, oldest first: `zalaczniki 2010-01-01 --dziennie 30` (meta `zalaczniki_historia`; the loop drops about N a day until a short batch without failed mails sets `koniec`; `--dziennie 0` stops). Keep N at the documents side's daily limit (30 a day today). [`.ai/modules/poczta/kod/README.md` „Dokumenty PDF z poczty”; mail-odsiew]
3. Before a backfill the list `/opt/poczta/stan/zalaczniki-w-archiwum.txt` (one checksum per line, SHA-256 or MD5) must hold the checksums already in the documents archive; it is produced on the documents side (owner or that module's agent, see the domain `wiring.yaml`), never by this module. A matching PDF gets a row with `plik='w-archiwum'`, not a file. [`odsiew.py` `ZAL_ZNANE_PLIK`, `W_ARCHIWUM`; mail-odsiew]
4. Zip pass: `zalaczniki 2010-01-01 --zip` (dry run), add `--zapisz` to save; only unencrypted zips, members judged by their own name, PDFs with `/Encrypt` skipped, limits `ZIP_MAX_PLIKOW`, `ZIP_MAX_RAZEM`, `DOK_MAX`. [mail-odsiew; HOM-557]
5. Rules: every PDF from a person (`DOMENY_PRYWATNE`) or a sender in `ZAL_NADAWCY`, else the file name must pass `ZAL_TAK` and not `ZAL_NIE`; own mail, szum and `DOKUMENTY` sources are skipped. A new sender or pattern is a code change with a test case in class `Attachments`; the person rule is an owner decision (2026-11-20). [`odsiew.py` `ZAL_*`, `zalacznik_pasuje`]
6. Pause: `ODSIEW_ZALACZNIKI=0` in `/opt/poczta/.env` (owner, never read `.env`), then `docker compose up -d odsiew`. [`.ai/modules/poczta/kod/README.md`]

## Check
- `python3 .ai/modules/poczta/kod/test_odsiew.py` (class `Attachments`) after a code change; deploy per [DEPLOY.md](@/deploy/DEPLOY.md).
- `zalaczniki` counts grow by about N a day during a backfill; report counts per sender domain only, never file names of people's mail.
