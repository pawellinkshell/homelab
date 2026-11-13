---
type: Module
description: OCR archive of documents with import folders, ASN barcodes and nightly export.
code_refs: [deploy/paperless/**, docs/dokumenty.md]
docs: [deploy/paperless/README.md, docs/dokumenty.md]
updated: 2026-11-13 (HOM-165, HOM-164, HOM-171)
stale_after: 2027-02-11T00:00:00Z
---
# Documents: Paperless-ngx

## Facts
- CT 101 `/opt/paperless`; LAN :8000, Tailscale sidecar `docs`. Containers: webserver, db (Postgres 18), broker (Redis), tika, gotenberg, konwerter, tailscale. OCR `pol+eng`.
- Files in `/mnt/crucial/dokumenty/`: `media` (originals + archive), `consume` (import; subfolders become tags), `eksport` (nightly export), `do-konwersji` + `oryginaly` (converter for ZIP/pptx/Pages → PDF), `do-druku` (ASN sticker PDFs).
- Barcodes read on all pages: `ASN00042` sets ASN (duplicate = import error), `PATCHT` splits, `TAG:<name>` adds a tag.
- Workflow "PDF: zdejmij hasło" tries owner's password list; passwords are stored in plain text in the DB and in the export (same access level as the documents). Helper: `pdf-haslo` (reads via `read -rs`).
- Types/tags set by `schemat.py` (creates only missing items); inbox tag `skrzynka`; filename format `rok/korespondent/typ – tytuł`.
- Home Assistant (HOM-164): integration `paperless_ngx` with account `ha` (`ha-schemat.py`: 4 view perms, no staff, so `/api/status` 403 and HA diagnostic sensors unavailable by design), token `sekrety/ha/token`. Deadline sensors poll hoststats `GET :8080/api/terminy/ha` (REST in HA `configuration.yaml`, owner-managed; no agent access to HA).
- MCP server (HOM-165): container `mcp` (`pvliesdonk/paperless-mcp` v3.0.0), `http://192.168.51.12:8130/mcp`, read only by three locks: Paperless account `mcp` with view perms only (`mcp-schemat.py` resets them), `PAPERLESS_MCP_TOOLS_ALLOW` (20 read tools), per-client bearer tokens in `sekrety/mcp/tokens.toml` (`ct103`, `ct104`). Stateless. Clients: CT 103 `claude` and CT 104 `dev` via `claude mcp add --scope user`. Jev cannot use MCP (decision model, no tools).
- Mail documents (HOM-171): odsiew drops receipts/bills into `consume/poczta/{paragon,rachunki}` (tags `poczta` + label). Account `dopasowanie` (`dopasowanie-schemat.py`, `view_document` only, workflow gives view on new docs) is used by Firefly's `dokumenty` container; token in `/opt/firefly/sekrety/paperless-dopasowanie`.
- Secrets: `/opt/paperless/.env` (`PAPERLESS_SECRET_KEY`, `PAPERLESS_DBPASS`, `TS_AUTHKEY`), 600.
- Backup: DB/index in vzdump CT 101; `/mnt/crucial/dokumenty` nightly to PBS `host/documents-auto` (daily 14, monthly 12) after a fresh `document_exporter`.

## Do
1. Deploy: `ssh pve-op app-diff paperless`, `app-deploy paperless` (manifest exists; the deploy README still describes manual `ssh docker` copy).
2. Types/tags: `docker compose exec -T webserver python3 manage.py shell < schemat.py`.
3. Keep `data` and `ts-state` at mode 755 (Postgres fails with umask 077).
4. Owner may delete laptop originals only after the first successful nightly documents backup; confirm it in Linear.

## Don't
- Never add write tools to `PAPERLESS_MCP_TOOLS_ALLOW` or `change_*`/`add_*`/`delete_*` perms to `mcp` without an owner decision (write is out of scope of HOM-165).
- Never print or commit the PDF password list or `.env`.
- Do not change originals on disk; Paperless keeps its own PDF/A copy.
- Postgres major version changes only manually (dump + restore).

## Check
- `python3 scripts/smoke/smoke.py paperless` (API, search, MCP health, MCP 401 without token).
- `docker compose ps` in `/opt/paperless`; `ssh pve-op logs pve immich-library-backup.service --since 1d` for the documents step.
