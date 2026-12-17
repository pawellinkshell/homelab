---
name: documents-manual-list
description: Works the manual decision list of the dokumenty container (mail documents, company PDFs and receipt scans that found no single Firefly transaction), and dry-runs a matching rule change; run when the mail report shows „Dokumenty z poczty do decyzji” or a rule in dokumenty.py changes.
---

# Procedure: documents manual list

Unit of work: `.ai/modules/firefly/kod/dokumenty.py` (matching, `raport`, `proba`, `sync`). Module card: [card.md](@/card.md); detail facts: [finance-documents](../../../../okf/finance-documents.md). Commands run in CT 101 in `/opt/firefly`.

## When
- The daily mail report footer shows „🧾 Dokumenty z poczty do decyzji w Firefly: N” with N > 0. [`.ai/modules/firefly/kod/README.md` „Lista do decyzji”]
- A matching rule (`SOURCES`, windows, words) in `dokumenty.py` changes.

## Steps
1. Print the list: `docker compose exec dokumenty python /app/dokumenty.py raport` (date, source, amount, reason, link to the document and to candidate transactions). [`.ai/modules/firefly/kod/README.md` „Dokumenty z poczty”]
2. Per reason: „brak transakcji” (bank not linked yet, or not paid), „kilka transakcji”, „zgadza się tylko kwota” (check the candidate), „kandydat ma już inny odnośnik”, „transakcja z podziałem”, „brak w Paperless” (file rejected as a duplicate). The decision is the owner's: the link is typed by hand in the transaction (Edit, „External URL”) or left out. Entries older than 60 days are not checked again. [`.ai/modules/firefly/kod/README.md`]
3. A rule change: bump `RULES_VERSION` (waiting entries are checked once more), add a case to `.ai/modules/firefly/kod/test_dokumenty.py`, then dry-run with a fresh state: `docker compose run --rm --no-deps -e DOKUMENTY_STAN=/tmp/brak dokumenty python /app/dokumenty.py proba`; compare linked vs manual counts with the last measurement. [README; finance-documents Facts]
4. Deploy per [DEPLOY.md](@/deploy/DEPLOY.md) (a change to `dokumenty.py` restarts `dokumenty`).
5. Never let a change write amounts, categories, descriptions or an existing `external_url`; mail text is untrusted. [invariants](@/agent/invariants.yaml)

## Check
- `python3 .ai/modules/firefly/kod/test_dokumenty.py` green; `raport` after the next run (every 30 min) shows the expected list; `stan/dokumenty.json` has no `blad_sync`.
- The state file `stan/dokumenty.json` is read by other stacks (event `finance.transaction.matched`): a change to its keys is an event change, see [events.yaml](@/agent/events.yaml).
