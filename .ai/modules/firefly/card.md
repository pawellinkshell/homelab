---
type: Module
description: Module firefly - household ledger (Firefly III, Data Importer, bank-sync, dokumenty, paragony, nakladka, cron, Tailscale) in CT 101, context finance of papers-and-money.
code_refs: [.ai/modules/firefly/kod/**]
docs: [.ai/modules/firefly/kod/README.md]
generated: {by: claude-code/homelab, at: 2026-12-30T23:22:01Z}
stale_after: "2027-03-04"
---
# Module: firefly

Tier 2 module of domain [papers-and-money](okf:domains/papers-and-money) (context `finance`): the household ledger fed by the banks, plus our glue that links documents and receipts to transactions. Host: CT 101 `docker` ([compute](okf:infra/compute/docker)). Computed facts: [generated.md](@/generated.md); agent: [AGENT.md](@/agent/AGENT.md); events: [events.yaml](@/agent/events.yaml); deploy: [DEPLOY.md](@/deploy/DEPLOY.md). Sources in brackets.

## Facts
- Stack `firefly` in `/opt/firefly`, 9 containers: `db` (Postgres 18, `./pgdata`), `app` (Firefly III, no own port), `importer` (Data Importer, no LAN port, no login of its own), `bank-sync`, `dokumenty`, `paragony`, `cron` (our Python, `read_only`), `nakladka` (nginx in front of `app`), `tailscale` (node `finanse`). [`.ai/modules/firefly/kod/docker-compose.yml`; `.ai/modules/firefly/kod/manifest.json`]
- Access: LAN `http://192.168.51.12:8100` (only `nakladka` publishes, on the CT 101 address); tailnet `https://finanse.tail5ef6d5.ts.net` (`:443` → `nakladka:8080`, `:8443` → `importer:8080`). [compose `nakladka.ports`; `.ai/modules/firefly/kod/ts-config/serve.json`]
- Timers in local time: `cron` calls the Firefly cron endpoint daily at 03:00; `bank-sync` pulls the banks through the importer daily at 05:30 (Enable Banking); `dokumenty` runs every 30 min (`DOKUMENTY_CO_ILE`, default 1800 s). [`.ai/modules/firefly/kod/cron.py:11`; `.ai/modules/firefly/kod/eb_sync.py:49`; `.ai/modules/firefly/kod/dokumenty.py:98`]
- Glue containers and their detail cards: bank pull, balances, consents, own transfers [finance-bank-sync](../../okf/finance-bank-sync.md); document matching and the `nakladka` column [finance-documents](../../okf/finance-documents.md); loans page `/homelab/loans/`, owner's account only, checked by `paragony` `/loans-auth` [finance-loans](../../okf/finance-loans.md); receipts page `paragony` and currency at the gates [finance-receipts](../../okf/finance-receipts.md). Stack-wide facts (banks, tokens, bills, partner rules): [finance](../../okf/finance.md).
- Published state (HOM-1993): a thread of `dokumenty` (`summary.py`) writes `/opt/pub/firefly/summary.json` every 5 min: bank, consent, loan and Spliit rows without amounts, each checked against `ROWS`; Homepage has no Firefly token. [`.ai/modules/firefly/kod/summary.py`; `module.yaml` `publish`]
- Events: emits `finance.transactions.imported`, `finance.transaction.matched`, `finance.expense.shared`, `finance.receipts.reconciled`; two of them also as ready report sections (`provides`: `dokumenty`, `uzgodnienie`); consumes `bank.transactions.provided`, `mail.document.queued`, `paperless.receipt.read`, `finance.settlement.computed`. Carriers: [events.yaml](@/agent/events.yaml); who is on the other side: the domain `wiring.yaml`. [`.ai/modules/firefly/agent/events.yaml`; compose mounts]
- Secrets: `/opt/firefly/.env` (600, names in `.env.example`), `eb-private.pem` (Enable Banking key, owner 33, mode 440), `sekrety/` (Firefly PAT `dokumenty-dopasowanie`, Paperless token, Spliit group file). Standard: [secrets](okf:platform/standards/secrets). [`.ai/modules/firefly/kod/.env.example`; compose comments]
- Backup: everything on the CT 101 disk (nightly vzdump `all=1`), plus nightly `pg_dump -Fc` of db `firefly` and a tar of the `upload` volume to `pve:/mnt/crucial/zrzuty/firefly`. Standard: [backup](okf:platform/standards/backup). [`module.yaml` `backup.dump`; `.ai/platform/services/nightly-backup/kod/zrzuty-baz` `dump_postgres`]
- Monitoring: Gatus „Firefly III” (`:8100/health`) and „Paragony → Spliit” (`/homelab/paragony/zdrowie`); smoke `firefly` (logowanie, API); Homepage tiles in [generated.md](@/generated.md). [Gatus config of the start panel; `.ai/platform/services/smoke/kod/smoke.py`]
- Updates: Renovate + WUD (`version-X.Y.Z` tags, python `3.13.x-alpine`); deploy by hand (`deploy.mode: manual`, HOM-1985: Firefly III migrates its database on start; `wdroz.py` dumps before a new image, HOM-1990). [compose labels; `.ai/platform/services/smoke/kod/renowacja.py` `RECZNE`; README „Aktualizacje”]
- Scripts outside the stack (not in the manifest, run by hand): `.ai/modules/firefly/kod/finanse/` (bank CSV importers, categories, cash-flow, manual receipt reader; tests `test_*.py`). [`.ai/okf/finance.md` Facts; `.ai/modules/firefly/kod/manifest.json`]

## Procedures
Loaded by path, one unit of work each (not Claude Code skills); the issue in brackets is a task of that kind:
- `eb_sync.py`: [bank-consent](@/skills/bank-consent/SKILL.md) (new bank, renewed consent, statement copies; HOM-154); [bank-balance-mismatch](@/skills/bank-balance-mismatch/SKILL.md) (row „Banki” ❌ or „Salda” ⚠️, own transfers; HOM-1941).
- `dokumenty.py`: [documents-manual-list](@/skills/documents-manual-list/SKILL.md) (HOM-413); `kredyty.py`, `loans_page.py`: [loan-contract](@/skills/loan-contract/SKILL.md) (HOM-565); `paragony.py` + `paragony.js` + `split_engine.py` (split arithmetic and key guard, HOM-1282; deposits, correction and cash-or-bank choice, HOM-1247) + `reconciliation.py` (nightly read-only comparison with Spliit and Firefly, HOM-1233) + `settlements.js` + `statement.py` (money given back, statement for the partner, HOM-2099) + `countdown.js` (time to the next receipt pass, HOM-2102): [receipts-contract-test](@/skills/receipts-contract-test/SKILL.md) (HOM-332).
- `.ai/modules/firefly/kod/finanse/`: importers [statement-import](@/skills/statement-import/SKILL.md) (HOM-151); `kategorie.py` [category-rules](@/skills/category-rules/SKILL.md) (HOM-157); `przeplywy.py` [cash-flow-report](@/skills/cash-flow-report/SKILL.md) (HOM-156); `paragony.py` [receipt-read-manual](@/skills/receipt-read-manual/SKILL.md) (HOM-158).
- No procedure, on purpose: `cron.py` (one call a day, retries alone; check `docker compose logs cron`, test `test_cron.py`); `nakladka/**`, `ts-config/**`, `docker-compose.yml` (config, changed only by a deploy: [DEPLOY.md](@/deploy/DEPLOY.md)); `.ai/modules/firefly/kod/finanse/firefly_api.py` (library of the importers); `test_*.py` (checks, not work).

## Glossary
- bank-sync: our container that runs the Data Importer for every connected bank.
- dokumenty: our container that links mail, attachment and scan documents to transactions.
- paragony: our receipts page; „Do Spliit” sends the partner's part of a receipt.
- nakladka: the nginx overlay in front of Firefly III (LAN, tailnet, column „Dokument”).

## Do
- Change the stack in `.ai/modules/firefly/kod/`, then deploy per [DEPLOY.md](@/deploy/DEPLOY.md); update the narrower `finance-*` card in the same PR.
- A change to a state file other stacks read (`stan/`) or to the Spliit calls is an event change: edit [events.yaml](@/agent/events.yaml) and the domain wiring together.

## Don't
- Never put bank tokens, the Enable Banking key, `.env`, amounts, loan terms (`stan/loans/`), receipt items or a Spliit group id into the repo, Linear or a PR.
- Never store a fixed partner share in Firefly (domain invariant `partner-share-in-spliit`).
- Never give the importer a LAN port; never modify the Firefly image for UI changes (use `nakladka`).
- Never let `dokumenty` change amounts, categories, descriptions or an existing `external_url`.

## Check
- `python3 .ai/platform/services/smoke/kod/smoke.py firefly`; tests `.ai/modules/firefly/kod/test_*.py`, `.ai/modules/firefly/kod/finanse/test_*.py`.
