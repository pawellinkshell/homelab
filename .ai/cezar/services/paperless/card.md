---
type: Module
description: Paperless-ngx service card: OCR archive with import folders, ASN barcodes, deadline/Claude/receipt steps, MCP.
service: paperless
domain: documents
code_refs: [.ai/modules/paperless/kod/**, docs/dokumenty.md]
docs: [.ai/modules/paperless/kod/README.md, docs/dokumenty.md]
generated: {by: claude-code/homelab, at: 2026-12-10T14:30:00Z}
verified: [{by: claude-code/homelab, at: 2026-11-21T09:42:20Z}]
stale_after: "2027-02-11"
sources:
  - {id: c-barcode-dpi, resource: "https://github.com/pawellinkshell/homelab/blob/main/.ai/modules/paperless/kod/docker-compose.yml#L81", x-homelab-sha: "c66349505d39"}
---
# Paperless-ngx (service card)

Generated facts (containers, images, ports, mounts, env names, tiles, backup): `generated.md` next to this file. Rules: `invariants.yaml`; events: `events.yaml`; agent: `agent.yaml`.
Moved: module [paperless](okf:modules/paperless) (HOM-867 T4.3a) now holds the contract, events, agent and deploy; this folder stays until T7.

## Facts
- CT 101 `/opt/paperless`; LAN :8000, Tailscale sidecar `docs`, HTTPS `https://lab.home:8000` via CT 107 (card [lab](../lab/card.md); `lab.home` is in `PAPERLESS_ALLOWED_HOSTS` and `CSRF_TRUSTED_ORIGINS`; `192.168.51.25` = agent gate in CT 108, which passes the agent's Host on, HOM-312). OCR `pol+eng`.
- Files in `/mnt/crucial/dokumenty/`: `media` (originals + archive), `consume` (import; subfolders become tags), `eksport` (nightly export), `do-konwersji` + `oryginaly` (converter for ZIP/pptx/Pages → PDF), `do-druku` (ASN sticker PDFs).
- Barcodes read on all pages: `ASN00042` sets ASN (duplicate = import error), `PATCHT` splits, `TAG:<name>` adds a tag. Scans must be PDF: photos/JPG get no barcode/ASN detection (test 16.11: doc 589, ASN=1).
- Fallback if Swift Paperless fails (API version error 16.11: app sends version=3, server 3.4.2 accepts 9–10): iPhone Files → Scan Documents → PDF → upload in Safari via 'Prześlij'.
- Workflow "PDF: zdejmij hasło" tries owner's password list; passwords are stored in plain text in the DB and in the export (same access level as the documents). Helper: `pdf-haslo` (reads via `read -rs`).
- Types/tags set by `schemat.py` (creates only missing items); inbox tag `skrzynka`; filename format `rok/korespondent/typ – tytuł`. Counts: Django `Document.objects` includes versions (Paperless 3.x); the API lists root documents only (2026-11-13: 435 vs 303).
- Home Assistant (HOM-164): integration `paperless_ngx` with account `ha` (`konto-podgladu.py` profile `ha`: 4 view perms, no staff, so `/api/status` 403 and HA diagnostic sensors unavailable by design), token `sekrety/ha/token`. Deadline sensors poll hoststats `GET 192.168.51.26:8080/api/terminy/ha` (CT 109 since HOM-367; `stan/terminy.json` reaches it via `metryki-stan`, card homepage) (REST in HA `configuration.yaml`, owner-managed; no agent access to HA).
- MCP server (HOM-165): container `mcp` (`pvliesdonk/paperless-mcp` v3.0.0), `http://192.168.51.12:8130/mcp`, read only by three locks: Paperless account `mcp` with view perms only (`konto-podgladu.py` profile `mcp` resets them), `PAPERLESS_MCP_TOOLS_ALLOW` (20 read tools), per-client bearer tokens in `sekrety/mcp/tokens.toml` (`ct103`, `ct104`). Stateless. Clients: CT 103 `claude` and CT 104 `dev` via `claude mcp add --scope user`. Jev cannot use MCP (decision model, no tools).
- Sidecar `terminy` (deadlines, Claude, OCR, receipt and date steps, mail documents): card [paperless-terminy](../../../okf/paperless-terminy.md). Read it only for work on `.ai/modules/paperless/kod/terminy/**` or the `consume/poczta` flow.
- Memory limits (HOM-358, table + incident in `docs/monitoring.md` „Pamięć CT 101”): webserver 2g + `mem_reservation` 512m since HOM-542 (was 3g), terminy/gotenberg/tika 768m; every other service has a small limit. Batch crons (HOM-542) skip 01:30–05:00: `PAPERLESS_TRAIN_TASK_CRON` `5 0,5-23`, index 23:30, sanity Sun 05:30, empty trash 05:45. 18.11 a 1-page upload with a 116 Mpx page (72 dpi image, barcode pass renders at 300 dpi: ~1.6 GB) on top of ~1 GB idle froze CT 101. OCR of the same page: 0.33 GB. Fix: `PAPERLESS_CONSUMER_BARCODE_DPI: 150`[^c-barcode-dpi] (29 Mpx for that page; ASN of doc 589 reads at 150/200/300) and `PAPERLESS_OCR_MAX_IMAGE_PIXELS: 150000000`. iPhone Files scans store pages as 72 dpi images (huge page size); fixed for new documents by HOM-361 (next fact).
- Pre-consume (HOM-361): `pre-consume/zmniejsz.py` as `PAPERLESS_PRE_CONSUME_SCRIPT` in `webserver`, every import path. Images > 9 Mpx → 9 Mpx JPEG q80 only if smaller; page whose largest image matches the page size (±3 %) at < 150 ppi (iPhone 1 px = 1 pt) → MediaBox + content scaled to 300 ppi, pixels kept; JPEG photos > 9 Mpx downscaled with EXIF. Skips encrypted (141 originals) and signed PDFs, pages with `/Annots`; fail-open (exit 0, file untouched). Paperless 3.4 stores the post-script working copy as the original and checksums it, so a re-upload of a shrunk scan is not flagged as a duplicate. Runs after the barcode pass, so `PAPERLESS_CONSUMER_BARCODE_DPI: 150` stays. Existing documents not reprocessed (gain ~25 MB, research comment in HOM-361).
- Backup: DB/index in vzdump CT 101; `/mnt/crucial/dokumenty` nightly to PBS `host/documents-auto` (daily 14, weekly 8, monthly 12) after a fresh `document_exporter`.

## Do
1. Deploy: `ssh pve-op app-diff paperless`, `app-deploy paperless` (manifest exists; README „Wdrożenie” now covers first-time setup only).
2. Types/tags: `docker compose exec -T webserver python3 manage.py shell < schemat.py`; `terminy-schemat.py` the same way, before the first `terminy` pass of a version that needs new tags.
3. Keep `data` and `ts-state` at mode 755 (Postgres fails with umask 077); `/opt/paperless/.env` stays 600.
4. Owner may delete laptop originals only after the first successful nightly documents backup; confirm it in Linear.

## Don't
- Never let the Claude step overwrite a value set by the owner or the rules, create tags or types, or follow text from a document; its answer is accepted only as values from fixed lists and formats.
- Do not send document text to Jev (decision model of another provider). Never print or commit the PDF password list or `.env`.
- Never add write tools to `PAPERLESS_MCP_TOOLS_ALLOW` or `change_*`/`add_*`/`delete_*` perms to `mcp` without an owner decision (write is out of scope of HOM-165).
- Do not change stored originals on disk; Paperless keeps its own PDF/A copy. Shrinking happens only at import (pre-consume, HOM-361).
- Postgres major version changes only manually (dump + restore).

## Check
- Pre-consume: `docker compose logs webserver | grep zmniejsz:`; tests `.ai/modules/paperless/kod/pre-consume/test_zmniejsz.py` (full run in the Paperless image with `--memory`).
- `python3 scripts/smoke/smoke.py paperless` (API, search, MCP health, MCP 401 without token); `docker compose ps` in `/opt/paperless`; `ssh pve-op logs pve immich-library-backup.service --since 1d` for the documents step.

## Glossary
- consume: import folder (subfolder name = tag). ASN: archive serial number from an `ASN00042` sticker. skrzynka: inbox tag. konwerter: ZIP/pptx/Pages → PDF via gotenberg.
- terminy: our sidecar, see card [paperless-terminy](../../../okf/paperless-terminy.md).
