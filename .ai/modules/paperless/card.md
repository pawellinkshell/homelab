---
type: Module
description: Module paperless - document archive (Paperless-ngx with OCR, import folders, ASN barcodes, converter, terminy sidecar, read-only MCP, Tailscale) in CT 101, context documents of papers-and-money.
parent: papers-and-money
code_refs: [.ai/modules/paperless/kod/**]
docs: [.ai/modules/paperless/kod/README.md]
generated: {by: claude-code/homelab, at: 2026-12-23T16:30:00Z}
stale_after: "2027-03-04"
---
# Module: paperless

Tier 2 module of domain [papers-and-money](okf:domains/papers-and-money) (context `documents`, „Dokumenty”): the household document archive with OCR, plus our sidecar that reads deadlines and receipts. Host: CT 101 `docker` ([compute](okf:infra/compute/docker)). Computed facts: [generated.md](@/generated.md); agent: [AGENT.md](@/agent/AGENT.md); events: [events.yaml](@/agent/events.yaml); deploy: [DEPLOY.md](@/deploy/DEPLOY.md). Sources in brackets.

## Facts
- Stack `paperless` in `/opt/paperless`, 9 containers: `broker` (Redis), `db` (Postgres 18, `./pgdata`), `webserver` (Paperless-ngx 3.4), `gotenberg`, `tika`, `konwerter`, `terminy` (our Python, local image), `mcp`, `tailscale` (node `docs`). [`.ai/modules/paperless/kod/docker-compose.yml`; `.ai/modules/paperless/kod/manifest.json`]
- Access: LAN `http://192.168.51.12:8000` (`webserver`), MCP `http://192.168.51.12:8130/mcp`; tailnet `https://docs.tail5ef6d5.ts.net` (`:443` → `webserver:8000`); HTTPS `https://lab.home:8000` through Caddy in CT 107 ([lab](okf:infra/compute/lab); `lab.home` in `PAPERLESS_ALLOWED_HOSTS`, the URL in `PAPERLESS_CSRF_TRUSTED_ORIGINS`); `192.168.51.25` (agent gate) is an allowed host too. [compose `ports`, `PAPERLESS_ALLOWED_HOSTS`, `PAPERLESS_CSRF_TRUSTED_ORIGINS`; `.ai/modules/paperless/kod/ts-config/serve.json`; `.ai/infra/compute/lab/kod/Caddyfile:88-91`]
- Files in `/mnt/crucial/dokumenty/`: `media` (originals + archive), `consume` (import; subfolders become tags), `eksport` (nightly export), `do-konwersji` + `oryginaly` (`konwerter`: ZIP, pptx, Pages → PDF through `gotenberg`), `do-druku` (ASN sticker PDFs). OCR `pol+eng`; file names `year/correspondent/type – title`. [compose `webserver.volumes`, `konwerter.volumes`, `PAPERLESS_FILENAME_FORMAT`]
- Barcodes on all pages: `ASN00042` sets the ASN, `PATCHT` splits, `TAG:<name>` adds a tag; barcode pass at 150 dpi and OCR guard 150 Mpx (HOM-358); every import passes `pre-consume/zmniejsz.py` first (HOM-361, fail-open). [compose `PAPERLESS_CONSUMER_*`, `PAPERLESS_PRE_CONSUME_SCRIPT`]
- Memory and batch jobs: `webserver` 2g (reservation 512m), `terminy`/`gotenberg`/`tika` 768m, the rest small; Paperless batch crons skip 01:30–05:00 (train `5 0,5-23`, index 23:30, sanity Sun 05:30, empty trash 05:45, HOM-542). [compose `mem_limit`, `PAPERLESS_*_TASK_CRON`]
- Sidecar `terminy`: deadline rules, Claude step (`TERMINY_CLAUDE` on, 30 calls/day + 40 for the backlog), OCR step (`TERMINY_OCR_AI` off), receipt step (`TERMINY_PARAGONY` on), dates from file names. Detail card: [paperless-terminy](../../okf/paperless-terminy.md); read it only for `.ai/modules/paperless/kod/terminy/**` or the `consume/poczta` flow. [compose `terminy.environment`]
- MCP (HOM-165): `pvliesdonk/paperless-mcp`, read only by three locks: account `mcp` with view perms (`konto-podgladu.py`), `PAPERLESS_MCP_TOOLS_ALLOW` (read tools only), one bearer token per client in `sekrety/mcp/tokens.toml`. Stateless. [compose `mcp`]
- Accounts and schema: `schemat.py` (types, tags, inbox tag `skrzynka`), `terminy-schemat.py`, `dopasowanie-schemat.py` (field `Firefly`, tag `firefly`), `konto-podgladu.py` (account profiles `ha`, `mcp`, `bramka` view only, `dopasowanie` also `change_document`; resets perms on every run). All run as `manage.py shell` in `webserver` and create only missing items. Counts: Django `Document.objects` includes versions (Paperless 3.x); the API lists root documents only (2026-11-13: 435 vs 303). [`.ai/modules/paperless/kod/konto-podgladu.py:18-32`; README „Schemat porządku”]
- Events: emits `paperless.document.consumed`, `paperless.deadline.updated`, `paperless.receipt.read`, `paperless.export.done`; consumes `mail.attachment.saved`, `scan.uploaded`, `finance.transaction.matched`. Carriers: [events.yaml](@/agent/events.yaml); the other side and the documents–finance cycle: the domain `wiring.yaml`. [compose mounts; `.ai/modules/paperless/agent/events.yaml`]
- Published summary (HOM-1994): after every pass `terminy` replaces `/opt/pub/paperless/summary.json` (temp file and rename; its only mount under `/opt/pub`): archive size, overdue and 30-day counts, the nearest date, write state, names of failed steps, receipt counters. No title, sender, amount, action, id or error text goes in. A failed pass keeps the old `generated_at` and adds `error`, so readers show no numbers. Readers: tile „Stan modułów”, hoststats `term_state` (summary line, „Do zrobienia dla mnie”, `/api/terminy/ha`), which needs the row labels as they are. `stan/` stays private except for the mounts in [DEPLOY.md](@/deploy/DEPLOY.md). [`.ai/modules/paperless/kod/terminy/terminy.py` `summary`; `module.yaml` `publish`, `tile`]
- Secrets: `/opt/paperless/.env` (600, names in `.env.example`), `sekrety/` (tokens of accounts `terminy`, `ha`, `mcp`, MCP client tokens, Claude subscription token). PDF passwords sit in plain text in the DB and the export. Standard: [secrets](okf:platform/standards/secrets). [`.ai/modules/paperless/kod/manifest.json` description; README „PDF-y z hasłem”]
- Backup: DB, index and `stan/` on the CT 101 disk (nightly vzdump `all=1`); `/mnt/crucial/dokumenty` nightly to PBS `host/documents-auto` (keep 14 daily, 8 weekly, 12 monthly) right after a fresh `document_exporter`, and in the offsite copy. No `pg_dump`. Standard: [backup](okf:platform/standards/backup). [`module.yaml` `backup`; `.ai/platform/services/nightly-backup/kod/immich-pbs-backup` `before_paperless_export`]
- Monitoring: Gatus „Paperless-ngx” (`:8000`) and „Paperless dla Claude (MCP)” (`:8130/health`); smoke `paperless` (API, wyszukiwanie, MCP, MCP bez tokenu); Homepage tiles in [generated.md](@/generated.md). [Gatus config of the start panel; `.ai/modules/paperless/module.yaml:3-6`]
- Updates: Renovate + WUD for the images; `terminy` is a local image WUD skips (`wud.watch: "false"`), Renovate bumps its Dockerfile (base image, Claude Code); deploy by hand (`deploy.mode: manual`, HOM-1985: migrates its database on start); Postgres majors only by dump + restore. [compose labels; `renovate.json`; `.ai/platform/services/smoke/kod/renowacja.py` `RECZNE`]

## Procedures
Loaded by path, one unit of work each (not Claude Code skills):
- `asn/`: [asn-labels](@/skills/asn-labels/SKILL.md); `konwerter/`: [converter-errors](@/skills/converter-errors/SKILL.md); `pdf-haslo`: [pdf-password](@/skills/pdf-password/SKILL.md); `pre-consume/`: [scan-shrink](@/skills/scan-shrink/SKILL.md).
- `schemat.py`: [document-schema](@/skills/document-schema/SKILL.md); `konto-podgladu.py`: [service-account](@/skills/service-account/SKILL.md); `dopasowanie-schemat.py`: [match-link-setup](@/skills/match-link-setup/SKILL.md).
- `terminy/`: rules `terminy.py` + `terminy-schemat.py` [deadline-rules](@/skills/deadline-rules/SKILL.md); `uzupelnij.py` [claude-step](@/skills/claude-step/SKILL.md); `ocr_ai.py` [ocr-ai-enable](@/skills/ocr-ai-enable/SKILL.md); `paragony_krok.py` [receipt-reread](@/skills/receipt-reread/SKILL.md).
- No procedure, on purpose: `terminy/daty.py` (runs by itself every pass, never touches a date not equal to the import day; test `test_daty.py`); `terminy/claude_koszty.py`, `terminy/paragon_odczyt.py` (libraries of the steps above); `terminy/Dockerfile`, `ts-config/**`, `docker-compose.yml`, `manifest.json` (config, changed only by a deploy: [DEPLOY.md](@/deploy/DEPLOY.md)); `test_*.py` (checks, not work).

## Glossary
- consume: import folder (subfolder name = tag). ASN: archive serial number from an `ASN00042` sticker. skrzynka: inbox tag.
- konwerter: our container that turns ZIP, pptx and Pages files into PDF through `gotenberg`.
- terminy: our sidecar (deadlines, Claude, OCR, receipts), state in `/opt/paperless/stan`.

## Do
- Change the stack in `.ai/modules/paperless/kod/`, then deploy per [DEPLOY.md](@/deploy/DEPLOY.md); update [paperless-terminy](../../okf/paperless-terminy.md) in the same PR when `terminy` changes.
- A change to `stan/` files other stacks read, or to the `consume/poczta` folders, is an event change: edit [events.yaml](@/agent/events.yaml) and the domain wiring together.

## Don't
- Never let the Claude step overwrite a value set by the owner or the rules, create tags or types, or follow text from a document.
- Never send document text to Jev or any non-Claude model; never print or commit the PDF password list, `.env` or `sekrety/`.
- Never add write tools to `PAPERLESS_MCP_TOOLS_ALLOW` or `change_*`/`add_*`/`delete_*` perms to account `mcp` without an owner decision.
- Never change stored originals on disk; shrinking happens only at import.

## Check
- `python3 .ai/platform/services/smoke/kod/smoke.py paperless`; tests `.ai/modules/paperless/kod/pre-consume/test_zmniejsz.py`, `.ai/modules/paperless/kod/terminy/test_*.py`.
