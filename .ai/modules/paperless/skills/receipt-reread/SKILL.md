---
name: receipt-reread
description: Reads one receipt document again with the receipt step of the terminy sidecar (paragony_krok.py), first without writes and then with writes, and explains the owner's kategoria note lines; run when a receipt was read wrongly, skipped after 3 failed tries, or marked as a duplicate by mistake.
---

# Procedure: re-read a receipt

Unit of work: `.ai/modules/paperless/kod/terminy/paragony_krok.py` (reading rules and schema in the shared core `paragon_odczyt.py`). Output is event `paperless.receipt.read` ([events.yaml](@/agent/events.yaml)). Module card: [card.md](@/card.md); detail facts: [paperless-terminy](../../../../okf/paperless-terminy.md); host: [CT 101](okf:infra/compute/docker). Commands run in CT 101 in `/opt/paperless`.

## When
- The owner says items or the total of receipt document ID are wrong, or the receipt never appeared (skipped after 3 tries: `proby` in `stan/paragony/paragony.json`). [README „Krok paragony”]

## Steps
1. Candidates: added in the last 60 days, type „Rachunek/paragon” or no type with receipt words in the OCR text, never tag `poczta`; 4 per pass, one call of the shared daily limit each. [README table]
2. Preview: `docker compose exec -T terminy python /app/terminy.py paragon <ID> --bez-zapisu` (temporary database with the dictionary, prints the note only, one per receipt when the document holds several).
3. Write: the same without `--bez-zapisu`. A re-read replaces the items of that document in `stan/paragony/paragony.sqlite`; a receipt found again keeps its key, a further one gets `<ID> + n·1 000 000` (HOM-1246). [README]
4. Duplicate by mistake: a document with the checksum of an already read receipt is stored as `czy_paragon = 0` with `duplikat_z`; that is right for a real copy. Only when the first document was deleted in Paperless does the copy become a normal receipt again, by itself. [README „Duplikaty”]
5. Category fixes are the owner's: a note line `kategoria: <nr|name> = <category>` in a document tagged `paragon` changes the dictionary (source `wlasciciel`, wins forever) and all items with that name; with several receipts in the document only the name works. [README „Poprawki”]
6. `stan/paragony` must stay at uid 1000; other stacks mount it read-only ([DEPLOY.md](@/deploy/DEPLOY.md)).

## Check
- `python3 .ai/modules/paperless/kod/terminy/test_paragony_krok.py` (Claude faked) after any change.
- The Paperless note of the document shows the new summary; never copy items, amounts or shop names into Linear or a PR.
