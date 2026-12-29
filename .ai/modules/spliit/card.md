---
type: Module
description: Module spliit - shared-cost settlement with the partner (Spliit, Postgres, nginx overlay, Tailscale sidecar) in CT 101, context finance of papers-and-money.
code_refs: [.ai/modules/spliit/kod/**]
docs: [.ai/modules/spliit/kod/README.md, .ai/infra/nodes/network/kod/README.md]
generated: {by: claude-code/homelab, at: 2026-12-29T22:42:17Z}
stale_after: "2027-03-04"
---
# Module: spliit

Tier 2 module of domain [papers-and-money](okf:domains/papers-and-money) (context `finance`): who paid for what and who owes whom; the source of truth for the partner's share. Host: CT 101 `docker` ([compute](okf:infra/compute/docker)). Computed facts: [generated.md](@/generated.md); agent: shared caretaker with [agent.yaml](@/agent/agent.yaml); events: [events.yaml](@/agent/events.yaml); deploy: [DEPLOY.md](@/deploy/DEPLOY.md). Sources in brackets.

## Facts
- Stack `spliit` in `/opt/spliit`: `db` (Postgres 18, data `./pgdata`), `app` (Spliit, user `1000:1000`, no published port), `nakladka` (nginx in front of `app`), `tailscale` (node `rozliczenia`). [`.ai/modules/spliit/kod/docker-compose.yml`; `.ai/modules/spliit/kod/manifest.json`]
- Access: LAN `http://192.168.51.12:8120` (only `nakladka` publishes, on the CT 101 address); tailnet `https://rozliczenia.tail5ef6d5.ts.net` (Serve `:443` → `nakladka:8080`, tailnet only, never Funnel); the partner gets only this node (Share). [compose `nakladka.ports`; `.ai/modules/spliit/kod/ts-config/serve.json`; `.ai/infra/nodes/network/kod/README.md`]
- No accounts in Spliit: whoever knows a group address (random 21-char id) opens the group, so a group id is a secret. Under `lab.home` the app sits behind forward auth ([sso](okf:platform/standards/sso)); LAN `:8120` answers only `.24`, `.25`, `.26` (`porty-sso.service`, HOM-1940), so LAN `curl` checks below run from those or through the gate. [`.ai/modules/spliit/kod/README.md` „Dostęp bez logowania”; `.ai/okf/sso.md`]
- App settings: `BASE_URL` = the tailnet name (links to groups), `DEFAULT_CURRENCY_CODE: PLN`, `TZ: Europe/Warsaw`; Spliit migrates its database on start (`prisma migrate deploy`), so a new image is deployed by hand with `wdroz.py`, which dumps first (HOM-1990). [compose `app.environment`; README „Aktualizacje”]
- Expense documents on (`ENABLE_EXPENSE_DOCUMENTS`) without S3: `S3_*` are placeholders, `nakladka` refuses `/api/s3-upload` (403), so a photo is never added from the form. [compose `app.environment`; README „Zdjęcia paragonów”]
- `next/image` cache `/usr/app/.next/cache` is a 64 MB `tmpfs` of user 1000 (the image's `.next` is root-owned), empty after a restart (HOM-2127). [compose `app.tmpfs`]
- Receipt photos arrive with event `finance.expense.shared` as files `/opt/spliit/paragony/<random 16–64 chars>.jpg`; `nakladka` serves `/paragony/<name>` and answers `/_next/image?url=<that URL>` itself, because the prebuilt image's optimizer refuses private hosts. [`.ai/modules/spliit/kod/nakladka/nginx.conf`; README „Zdjęcia paragonów”]
- Balances per group are read out as event `finance.settlement.computed` (who reads it: `wiring.yaml` of [the domain](okf:domains/papers-and-money)). [`.ai/domains/papers-and-money/wiring.yaml`]
- Secrets: `/opt/spliit/.env` (600) with `SPLIIT_DBPASS` (letters and digits only, it is part of a URL) and `TS_AUTHKEY`; names in `.env.example`. Standard: [secrets](okf:platform/standards/secrets). [`.ai/modules/spliit/kod/.env.example`]
- Backup: everything sits on the CT 101 disk (nightly vzdump `all=1`); plus a nightly `pg_dump -Fc` to `pve:/mnt/crucial/zrzuty/spliit` for the offsite copy; before a new image a dump in CT 101 (`~/pre-deploy-dumps/spliit`). Standard: [backup](okf:platform/standards/backup). [README „Kopia zapasowa”; `.ai/okf/backup.md` `zrzuty-baz`]
- Monitoring: Gatus „Rozliczenia (Spliit)” on `/api/health`; smoke `spliit` = health through the agent gate; Homepage tiles in [generated.md](@/generated.md). [Gatus config of the start panel; `.ai/platform/services/smoke/kod/smoke.py` `spliit`]
- Updates: Renovate (automerge minor/patch, majors by the owner) and WUD (plain `X.Y.Z` tags); renowacja does not deploy it (`RECZNE`, HOM-1990). [compose labels; `.ai/okf/updates-deploy.md`; `.ai/platform/services/smoke/kod/renowacja.py` `AUTO`]

## Glossary
- grupa: a Spliit group (owner + partner); its id is the access key.
- wydatek: an expense in a group; split mode decides each person's share.
- nakladka: the nginx overlay in front of the app (LAN, tailnet, receipt photos).
- rozliczenia: the tailnet node name of this stack.

## Do
- Change the stack in `.ai/modules/spliit/kod/`, then deploy per [DEPLOY.md](@/deploy/DEPLOY.md).
- A change to how expenses arrive or balances are read is an event change: edit [events.yaml](@/agent/events.yaml) and the domain wiring together.

## Don't
- Never write a group id, amounts or expense items into the repo, Linear or a PR.
- Never store a fixed partner share outside Spliit (domain invariant `partner-share-in-spliit`).
- Never publish a port other than `nakladka`'s, enable Funnel or add S3 upload without an owner decision.

## Check
- `python3 .ai/platform/services/smoke/kod/smoke.py spliit`; `curl -s http://192.168.51.25:8200/zdrowie/spliit` → `{"status":"healthy",…}`.
