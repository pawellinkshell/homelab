---
type: Module
description: Household ledger fed by banks, plus partner settlements.
domain: papers-and-money
code_refs: [.ai/modules/firefly/kod/.env.example, .ai/modules/firefly/kod/README.md, .ai/modules/firefly/kod/cron.py, .ai/modules/firefly/kod/test_cron.py, .ai/modules/firefly/kod/docker-compose.yml, .ai/modules/firefly/kod/manifest.json, .ai/modules/firefly/kod/ts-config/**, .ai/modules/firefly/kod/finanse/**]
docs: [.ai/modules/firefly/kod/README.md, .ai/modules/spliit/kod/README.md]
generated: {by: claude-code/homelab, at: 2026-12-23T18:59:35Z}
stale_after: "2027-02-11"
---
# Finance: Firefly III, Data Importer, Spliit

Service folder (events, rules, agent profile): [firefly](../modules/firefly/card.md).
Procedures (module firefly): [statement-import](../modules/firefly/skills/statement-import/SKILL.md), [category-rules](../modules/firefly/skills/category-rules/SKILL.md), [cash-flow-report](../modules/firefly/skills/cash-flow-report/SKILL.md), [receipt-read-manual](../modules/firefly/skills/receipt-read-manual/SKILL.md).
Narrower cards (HOM-569): [finance-bank-sync](finance-bank-sync.md) (balances, consents, own transfers, run lock), [finance-loans](finance-loans.md) (kredyty), [finance-documents](finance-documents.md) (dokumenty matching, nakladka), [finance-receipts](finance-receipts.md) (Spliit, paragony, currency at gates).
Spliit itself (stack, access, events, deploy) is module [spliit](okf:modules/spliit) in domain [papers-and-money](okf:domains/papers-and-money) (HOM-867); this card keeps the Firefly side.
The Firefly stack is module [firefly](okf:modules/firefly) (contract, events, agent, deploy; HOM-933); this card and the `finance-*` cards keep the detail facts.

## Facts
- Firefly III in CT 101 `/opt/firefly`: LAN :8100, Tailscale `finanse` (:443 Firefly, :8443 Data Importer; importer has no LAN port). Containers: app, importer, db (Postgres 18), cron (`.ai/modules/firefly/kod/cron.py` calls the Firefly cron endpoint once a day at 03:00 local time, HOM-124), bank-sync, dokumenty, nakladka, tailscale. LAN :8100 and Tailscale :443 go through `nakladka` (nginx → app:8080). Currency PLN.
- Daily bank pull at 05:30 via Enable Banking (last 7 days, dedupe by bank id; pending transactions skipped). Homepage shows no bank tile: only the published rows (HOM-1993). Each run also writes key `konta` (HOM-538, `account_summary`): per bank the Firefly accounts of its `config.accounts` map, Firefly name + last 4 digits of IBAN/number only (one `GET /accounts/<id>` each; digit runs of 8+ in a name become „…1234”; on error the old list stays). Connected: ING, Revolut, PayPal, VeloBank, Erste (2026-11-23, pull from 11-12), PKO account 715 + credit card 721 (pull from 11-16). Alior: CSV statements until connected. Set the importer start date to the day after the last statement, else duplicates (Erste: 79 removed, CSV side kept).
- PayPal foreign-currency entries get PLN at the NBP mid rate and tag `kurs-szacowany`.
- Published state (HOM-1993): `summary.py` (thread of `dokumenty`, every 5 min) writes `/opt/pub/firefly/summary.json` → metryki → tile „Stan modułów”, title „Finanse”. No amount, account, loan name, person or error text; every row must match `ROWS`, else only `error` is published. Bank names only at a failed download, a consent or a balance mismatch (owner decision). Balances: only in Firefly.
- Tokens: `data-importer` (`/opt/firefly/.env`, `FIREFLY_IMPORTER_TOKEN`); Homepage has none (HOM-1993).
- Scripts in `.ai/modules/firefly/kod/finanse/`: `kategorie.py` (categories/tags), `przeplywy.py` (monthly cash-flow), `paragony.py` (manual receipt reader via `claude -p`, core shared with the automatic step `.ai/modules/paperless/kod/terminy/paragon_odczyt.py`; Paperless via the agent gate `192.168.51.25:8202` with `bramka-token`, PAPERLESS_TOKEN switches to direct, HOM-247), importers per bank (CSV importers share `firefly_api.call`, retry on 5xx, HOM-632). Tests `test_*.py` there.
- Partner rules: tag `wspólne z partnerką` (set by owner), category „Rozliczenia z partnerką”; local rules file `~/.config/homelab/finanse.json` (not in repo).
- Bills (HOM-147): `date` = first payment of the standing order (day 5 for Alior „previous working day” bills 12/13, since Firefly has no holiday shift), notes line 1 „Od … do …”/„Od …, bezterminowo”, end_date only on instalments (Firefly keeps listing pay dates past it; set bill inactive after last instalment). Own transfers Erste→Alior 6000 and Alior→PKO 3850 are recurrences 1–2, `active=false` on purpose (bank import brings them; active would duplicate). Bill rules 1–15, 89–92 checked vs full history 2026-11-15.
- Backup: all in CT 101 vzdump. Nightly `pg_dump -Fc` of Firefly (+ `upload` volume tar) and Spliit to `pve:/mnt/crucial/zrzuty/{firefly,spliit}` for the offsite copy (HOM-250, card [backup](backup.md)); restore steps `.ai/platform/services/nightly-backup/kod/README.md` („Odtworzenie baz”). Renaming db user/name or compose path breaks `zrzuty-baz` (list from `backup.dump` in the `module.yaml` files).

## Do
1. Run `python3 .ai/modules/firefly/kod/finanse/test_finanse.py` (and the other `test_*.py`, `.ai/modules/firefly/kod/test_*.py`) after script changes.
2. Deploy: `ssh pve-op app-diff firefly|spliit`, then `python3 .ai/platform/services/smoke/kod/wdroz.py firefly|spliit` (a bare `app-deploy` skips the dump before a migrating image, HOM-1990; `manifest.json`, `[apps]` since HOM-417; restarts only containers of changed files). `.env`, `eb-private.pem`, `sekrety/`, `importer/`, `stan/` stay by hand.
3. New bank: connect via Enable Banking in the importer; owner renews consent.

## Don't
- Never put bank tokens, Enable Banking keys or `.env` in the repo.
- Never expose the importer on LAN.
- Do not import Curve (closed, no export).
- Never let `dokumenty.py` change amounts, categories, descriptions or an existing `external_url`; mail is untrusted (forged From). Allowed writes: empty `external_url`, tag `paperless`; in Paperless only empty field `Firefly` and tag `firefly`.
- Never modify the Firefly image for UI changes; use the `nakladka` overlay.
- Never write a Spliit group id or receipt amounts/items into the repo, Linear or a PR; the group id is a bearer secret.

## Check
- Homepage tile „Stan modułów”, part „Finanse” (published state); `docker compose ps` in `/opt/firefly`.
