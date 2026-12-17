---
name: source-cleanup
description: Runs the manual source mailbox cleanup sprzatanie.py (compose service sprzatanie, profile reczne) that moves mail of owner-approved bulk domains to the provider Trash over IMAP - plan, dry run, move in small batches, verify; run when the owner asks to clean a mailbox at the provider, or approves new domains in Linear.
---

# Procedure: source mailbox cleanup

Unit of work: `.ai/modules/poczta/kod/sprzatanie.py` (the only code that writes to a provider mailbox; lists `ZATWIERDZONE_A`, `ZATWIERDZONE_B`). Module card: [card.md](@/card.md); detail facts: [mail-cleanup](../../../../okf/mail-cleanup.md); host: [CT 101](okf:infra/compute/docker). Commands run in CT 101 in `/opt/poczta`.

## When
- The owner asks to clean source mailboxes, or approved new domains in Linear (HOM-173, HOM-287). [`.ai/modules/poczta/kod/README.md` „Sprzątanie skrzynek źródłowych”]

## Steps
1. Once: `mkdir -p /opt/poczta/stan/sprzatanie` as uid 1000. [`.ai/modules/poczta/kod/README.md` „Uruchomienie”]
2. Plan (counts per list, account and sender domain, no addresses or subjects): `docker compose run --rm sprzatanie plan`. [`sprzatanie.py` docstring]
3. Dry run (connects, matches, moves nothing): `docker compose run --rm sprzatanie przenies <konto> --domena <D> --limit 20`; then the same with `--tak`. Start with one domain on one account, verify, then the rest account by account. [`.ai/modules/poczta/kod/README.md`]
4. Verify after the next mbsync pass (5 min) and after the nightly backup: `timeout 900 docker compose run --rm sprzatanie sprawdz <konto>` (exit 1 = a message missing in the archive or Trash, or still in its source folder). [`.ai/modules/poczta/kod/README.md`]
5. New domains: only with a new owner approval in Linear, then a PR changing `ZATWIERDZONE_A` (tree still says szum) or `ZATWIERDZONE_B` (outside the tree, bulk, unread); an exact domain, not its subdomains; mail after `SPRZATANIE_DO` (2026-11-15) stays. Never add a delete or Trash-emptying path. [`sprzatanie.py:15-30`; [invariants.yaml](@/agent/invariants.yaml)]
6. The script is not restarted by a deploy (no service runs it); it reads the copies mounted from `/opt/poczta` at `run` time, so deploy per [DEPLOY.md](@/deploy/DEPLOY.md) before running a changed version. [`.ai/modules/poczta/kod/manifest.json`; compose `sprzatanie`]

## Check
- `python3 .ai/modules/poczta/kod/test_sprzatanie.py`.
- `sprawdz` exits 0; `stan/sprzatanie/dziennik.jsonl` lists the moves (Message-ID and domains only, stays in CT 101). Report counts per domain, never addresses or subjects.
