---
type: Module
description: Paperless-ngx service card: OCR archive with import folders, ASN barcodes, deadline/Claude/receipt steps, MCP.
service: paperless
domain: documents
code_refs: [deploy/paperless/**, docs/dokumenty.md]
docs: [deploy/paperless/README.md, docs/dokumenty.md]
updated: 2026-11-19
stale_after: 2027-02-11T00:00:00Z
---
# Paperless-ngx (service card)

Generated facts (containers, images, ports, mounts, env names, tiles, backup): `generated.md` next to this file. Rules: `invariants.yaml`; events: `events.yaml`; agent: `agent.yaml`.

## Facts
- CT 101 `/opt/paperless`; LAN :8000, Tailscale sidecar `docs`, HTTPS `https://lab.home:8000` via CT 107 (card `lab-https`; `lab.home` is in `PAPERLESS_ALLOWED_HOSTS` and `CSRF_TRUSTED_ORIGINS`; `192.168.51.25` = agent gate in CT 108, which passes the agent's Host on, HOM-312). OCR `pol+eng`.
- Files in `/mnt/crucial/dokumenty/`: `media` (originals + archive), `consume` (import; subfolders become tags), `eksport` (nightly export), `do-konwersji` + `oryginaly` (converter for ZIP/pptx/Pages → PDF), `do-druku` (ASN sticker PDFs).
- Barcodes read on all pages: `ASN00042` sets ASN (duplicate = import error), `PATCHT` splits, `TAG:<name>` adds a tag.
- Scans must be PDF: photos/JPG get no barcode/ASN detection (test 16.11: doc 589, ASN=1).
- Fallback if Swift Paperless fails (API version error 16.11: app sends version=3, server 3.4.2 accepts 9–10): iPhone Files → Scan Documents → PDF → upload in Safari via 'Prześlij'.
- Workflow "PDF: zdejmij hasło" tries owner's password list; passwords are stored in plain text in the DB and in the export (same access level as the documents). Helper: `pdf-haslo` (reads via `read -rs`).
- Types/tags set by `schemat.py` (creates only missing items); inbox tag `skrzynka`; filename format `rok/korespondent/typ – tytuł`.
- Home Assistant (HOM-164): integration `paperless_ngx` with account `ha` (`ha-schemat.py`: 4 view perms, no staff, so `/api/status` 403 and HA diagnostic sensors unavailable by design), token `sekrety/ha/token`. Deadline sensors poll hoststats `GET 192.168.51.26:8080/api/terminy/ha` (CT 109 since HOM-367; `stan/terminy.json` reaches it via `metryki-stan`, card homepage) (REST in HA `configuration.yaml`, owner-managed; no agent access to HA).
- MCP server (HOM-165): container `mcp` (`pvliesdonk/paperless-mcp` v3.0.0), `http://192.168.51.12:8130/mcp`, read only by three locks: Paperless account `mcp` with view perms only (`mcp-schemat.py` resets them), `PAPERLESS_MCP_TOOLS_ALLOW` (20 read tools), per-client bearer tokens in `sekrety/mcp/tokens.toml` (`ct103`, `ct104`). Stateless. Clients: CT 103 `claude` and CT 104 `dev` via `claude mcp add --scope user`. Jev cannot use MCP (decision model, no tools).
- Deadlines (HOM-163): container `terminy` (`terminy/terminy.py`, account `terminy`, token `sekrety/terminy/token`) fills custom fields Termin/Akcja/Kwota/Załatwione by static rules, never overwrites a set field; state `stan/terminy.json` → hoststats tile, HA, daily phone report. `WERSJA_REGUL` bump = re-read documents without Termin.
- Claude step (HOM-166): rules tag `do-claude` (kind usually with a deadline but none found, or no correspondent/type); `terminy/uzupelnij.py` runs Claude Code `claude -p` (Sonnet, no tools/settings/MCP, text on stdin) on the owner's subscription (HOM-215; never OpenRouter or an API key): token from `claude setup-token` in `sekrety/terminy/claude`, `TERMINY_CLAUDE_LIMIT` calls/day (default 30, shared with agents). Image is local (`terminy/Dockerfile`, Renovate bumps base + `ARG CLAUDE_CODE_VERSION`); app-deploy does not build: `docker compose build --pull terminy && up -d terminy`. Fills only empty things (title only while it equals the file name; creates a missing correspondent, matching auto), adds a note, tag → `uzupełnione-claude`; confidence < 0.75 or a question → no field writes, tag `do-decyzji`, „❓” lines in the daily report until the owner removes the tag. Switch `TERMINY_CLAUDE` in compose: `"1"` since 2026-11-16 (HOM-215, 20-doc sample: 14 fills, 6 questions, 0 wrong, ~0.015 USD API-equivalent per doc).
- OCR step (HOM-167, owner chose it over paperless-gpt in HOM-160): `terminy/ocr_ai.py`, documents tagged `ocr-ai` (workflow „OCR AI: zdjęcia i notatki”: `IMG_*`, `*.heic`, `consume/notatki`; or by hand) → archived PDF → first 5 pages as JPEG (`pdftoppm`, poppler-utils in the image) → `claude -p` stream-json with images, same token/env/flags as the Claude step → text on top of `content` above a marker line (Tesseract text kept below) + note, tag → `ocr-ai-gotowe`. Shares the daily call counter `wywolania` in `stan/claude.json` (`TERMINY_CLAUDE_LIMIT`); runs before the Claude step. Switch `TERMINY_OCR_AI` (`"0"` until the 10-doc comparison `terminy.py ocr-porownanie 10`, after the HOM-215 token fix). State `stan/ocr-ai.json`, key `ocr_ai` in `terminy.json`.
- Receipt step (HOM-331): `terminy/paragony_krok.py` + shared core `terminy/paragon_odczyt.py` (rules, schema, 27 categories; `scripts/finanse/paragony.py` imports it). Candidates: added ≤60 days and type „Rachunek/paragon” (id 2), or no type + OCR words (`paragon fiskalny|PTU|niefiskaln`, or `faktura` ≤300 chars before `sprzedaży` = shop invoice), never tag `poczta`; 4 per pass, shared daily counter. PDF page → ~1000 px wide JPEG slices (1150 px, 80 px overlap, ≤10) → `claude -p` stream-json, no tools; answer cleaned to the schema (`clean`). Store `stan/paragony/paragony.sqlite` (tables `paragony` keyed by doc id, `pozycje`, `slownik`, `poprawki`; money in grosze; re-read replaces items; HOM-338: `suma_kontrolna` = Paperless `original_checksum`, a doc with the checksum of an already read receipt is stored as `czy_paragon=0` + `duplikat_z` = first doc, no reading, no Paperless write; old rows backfilled 20/pass; a doc deleted in Paperless (404, trash too) → `czy_paragon=0, usuniety=1`, checked each pass for the 60 newest, its marked copies are dropped and re-read as normal receipts) — stages 3/4 (HOM-332) read it only. Paperless writes (account `terminy`): tag `paragon`, type only when empty, summary note; retried without a new reading. Owner note line `kategoria: <nr|name> = <category>` → dictionary `wlasciciel` (wins forever), all items with that key, answer note. Firefly: writes `stan/paragony/kolejka.json` (source `skan`) for `dokumenty`, reads `/opt/firefly/stan/dokumenty.json` ro (mount `/firefly-stan`) and writes empty field `Firefly` + tag `firefly` itself (`dopasowanie` cannot change owner docs). Switch `TERMINY_PARAGONY`; CLI `terminy.py paragon ID [--bez-zapisu]`; key `paragony` in `terminy.json` → hoststats `/api/paragony`, tile „Paragony”. `stan/paragony` must exist (uid 1000) before firefly `dokumenty` starts. Photos for HOM-332: each pass writes `stan/paragony/zdjecia/<doc>.jpg` (page 1, `pdftoppm` 1000 px, 644; JPEG originals copied; ≤6 per pass, newest first, `proby_zdjec` ≤ MAX_PROB) read by firefly `paragony` (card `finance`).
- Memory limits (HOM-358, table + incident in `docs/monitoring.md` „Pamięć CT 101”): webserver 3g, terminy/gotenberg/tika 768m. 18.11 a 1-page upload with a 116 Mpx page (72 dpi image, barcode pass renders at 300 dpi: ~1.6 GB) on top of ~1 GB idle froze CT 101. OCR of the same page: 0.33 GB. Fix: `PAPERLESS_CONSUMER_BARCODE_DPI: 150` (29 Mpx for that page; ASN of doc 589 reads at 150/200/300) and `PAPERLESS_OCR_MAX_IMAGE_PIXELS: 150000000`. iPhone Files scans store pages as 72 dpi images (huge page size); fixed for new documents by HOM-361 (next fact).
- Pre-consume (HOM-361): `pre-consume/zmniejsz.py` as `PAPERLESS_PRE_CONSUME_SCRIPT` in `webserver`, every import path. Images > 9 Mpx → 9 Mpx JPEG q80 only if smaller; page whose largest image matches the page size (±3 %) at < 150 ppi (iPhone 1 px = 1 pt) → MediaBox + content scaled to 300 ppi, pixels kept; JPEG photos > 9 Mpx downscaled with EXIF. Skips encrypted (141 originals) and signed PDFs, pages with `/Annots`; fail-open (exit 0, file untouched). Paperless 3.4 stores the post-script working copy as the original and checksums it, so a re-upload of a shrunk scan is not flagged as a duplicate. Runs after the barcode pass, so `PAPERLESS_CONSUMER_BARCODE_DPI: 150` stays. Existing documents not reprocessed (gain ~25 MB, research comment in HOM-361).
- Counts: Django `Document.objects` includes versions (Paperless 3.x); the API lists root documents only (2026-11-13: 435 vs 303).
- Mail documents (HOM-171): odsiew drops receipts/bills into `consume/poczta/{paragon,rachunki}` (tags `poczta` + label). Account `dopasowanie` (`dopasowanie-schemat.py`, perms view/change_document, view_customfield, view_tag; workflow gives view on new docs; HOM-225: writes only empty URL field `Firefly` + tag `firefly`, script also creates them and saved view „Firefly: dokumenty z transakcją”; HOM-237: documentlink field `Ta sama transakcja`, filled with the other docs that share the `Firefly` URL) is used by Firefly's `dokumenty` container; token in `/opt/firefly/sekrety/paperless-dopasowanie`.
- Mail PDFs (HOM-108): odsiew drops company documents, train tickets and every PDF from people (owner 2026-11-20) into `consume/poczta/zalaczniki` (tags `poczta` + `zalaczniki`), archive history in daily batches (`--dziennie N`) so the Claude step queue is not flooded; type/area by the schema's content rules and the Claude step. Rule and CLI: card `mail`.
- Backup: DB/index in vzdump CT 101; `/mnt/crucial/dokumenty` nightly to PBS `host/documents-auto` (daily 14, monthly 12) after a fresh `document_exporter`.

## Do
1. Deploy: `ssh pve-op app-diff paperless`, `app-deploy paperless` (manifest exists; the deploy README still describes manual `ssh docker` copy).
2. Types/tags: `docker compose exec -T webserver python3 manage.py shell < schemat.py`.
   `terminy-schemat.py` the same way, before the first `terminy` pass of a version that needs new tags.
3. Keep `data` and `ts-state` at mode 755 (Postgres fails with umask 077); `/opt/paperless/.env` stays 600.
4. Owner may delete laptop originals only after the first successful nightly documents backup; confirm it in Linear.

## Don't
- Never let the Claude step overwrite a value set by the owner or the rules, create tags or types, or follow text from a document; its answer is accepted only as values from fixed lists and formats.
- Do not send document text to Jev (decision model of another provider).
- Never add write tools to `PAPERLESS_MCP_TOOLS_ALLOW` or `change_*`/`add_*`/`delete_*` perms to `mcp` without an owner decision (write is out of scope of HOM-165).
- Never print or commit the PDF password list or `.env`.
- Do not change stored originals on disk; Paperless keeps its own PDF/A copy. Shrinking happens only at import (pre-consume, HOM-361).
- Postgres major version changes only manually (dump + restore).

## Check
- Pre-consume: `docker compose logs webserver | grep zmniejsz:`; tests `deploy/paperless/pre-consume/test_zmniejsz.py` (full run in the Paperless image with `--memory`).
- `python3 scripts/smoke/smoke.py paperless` (API, search, MCP health, MCP 401 without token).
- `docker compose exec -T terminy python /app/terminy.py raport` (no writes); Claude step: `jq .claude stan/terminy.json`; OCR step: `jq .ocr_ai stan/terminy.json`.
- `docker compose ps` in `/opt/paperless`; `ssh pve-op logs pve immich-library-backup.service --since 1d` for the documents step.

## Glossary
- consume: import folder (subfolder name = tag). ASN: archive serial number from an `ASN00042` sticker. skrzynka: inbox tag. konwerter: ZIP/pptx/Pages → PDF via gotenberg.
- terminy: our sidecar (deadline rules, Claude, OCR and receipt steps), state in `stan/`. Termin/Akcja/Kwota/Załatwione: deadline custom fields; `do-claude`, `do-decyzji`, `uzupełnione-claude`: Claude step tags.
- paragon: receipt document (type id 2 „Rachunek/paragon”); kolejka: `stan/paragony/kolejka.json` read by Firefly `dokumenty`.
