---
name: bank-consent
description: Saves a new bank or a renewed Enable Banking consent after the owner's import in the Data Importer, and clears the statement copies that import brings; run when the „Stan modułów” tile shows a consent to renew, a new bank was linked, or a consent did not save itself.
---

# Procedure: new bank or renewed consent

Unit of work: the consent part of `bank-sync` (`.ai/modules/firefly/kod/eb_sync.py` `adopt_new`, `drop_copies`, `adopt`). Module card: [card.md](@/card.md); host and access: [CT 101](okf:infra/compute/docker). Commands run in CT 101 in `/opt/firefly`.

## When
- The row „Zgody banków” of the Homepage tile „Stan modułów”, part „Finanse”, shows ⚠️ (14 days before `zgoda_do`) or ❌ (consent expired); a consent lasts 89 days. [`.ai/modules/firefly/kod/README.md` „Gdzie widać stan”]
- The owner linked a new bank, or the morning run after a renewal did not log „zgoda <bank>: …” as saved. [`.ai/modules/firefly/kod/README.md` „Dzienne pobieranie z banków”]

## Steps
1. Owner step (park it as a „Dla właściciela” ask in Linear): over Tailscale open `https://finanse.tail5ef6d5.ts.net:8443`, choose Enable Banking and the bank, give consent, map the bank accounts to Firefly accounts, finish the import. The bank redirects to the HTTPS callback, so this works only over the tailnet. [`.ai/modules/firefly/kod/README.md` „Odnowienie zgody albo nowy bank (Ty)”]
2. Preview what the next run will save: `docker compose exec bank-sync python /app/eb_sync.py --zgody --proba`. An importer job whose sessions are in no bank file is saved; one that maps an account of an existing bank file is a renewal (keeps `od`, name, currency; `zgoda_do` = job day + 89); a job spanning two banks saves nothing. [`eb_sync.py` docstring; [finance-bank-sync](../../../../okf/finance-bank-sync.md)]
3. Let the 05:30 run save it, or run `--zgody` now. Only if the automatic save does not fit, save by hand: `docker compose exec bank-sync python /app/eb_sync.py --adopt <bank> "<name in the importer>" <first day> [currency]`. Set `currency` only for a one-account bank that may return a foreign currency (PayPal). [`.ai/modules/firefly/kod/README.md`]
4. The manual import reaches 90 days back, so payments before `od` arrive again beside the statement history. List the copies: `--duplikaty --proba`; take a `pg_dump` of the Firefly database, then `--duplikaty` deletes them. „NIEPEWNE” lines in the log stay unchanged; the owner decides. [`.ai/modules/firefly/kod/README.md`]
5. Homepage needs no change for a new bank: the published summary counts it after its first run (HOM-1993). [`.ai/modules/firefly/kod/README.md` „Gdzie widać stan”]

## Check
- `docker compose logs bank-sync` shows „zgoda <bank>: …”; `stan/eb-sync.json` key `zgody` lists the bank as „nowy” or „odnowiony”; the row „Zgody banków” of the tile „Stan modułów” uses the new consent date after the run.
- Exit code 3 with „inny bieg eb_sync trwa” = another run holds `stan/eb-sync.lock`; wait and run again. [README; HOM-549]
- Never print or copy the bank files in `importer/eb/base/` (sessions, account map) or `eb-private.pem`.
