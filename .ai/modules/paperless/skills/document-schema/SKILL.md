---
name: document-schema
description: Adds document types, tags or the date view to Paperless with schemat.py through manage.py shell, which creates only missing items and never changes existing ones; run when the owner approves a new type or tag, or after a fresh install, and use the UI plus document_retagger for changes to existing matching rules.
---

# Procedure: document types and tags

Unit of work: `.ai/modules/paperless/kod/schemat.py` (Django ORM in `webserver`, no API token). Module card: [card.md](@/card.md); host: [CT 101](okf:infra/compute/docker). Commands run in CT 101 in `/opt/paperless`.

## When
- The owner approved a new document type or tag (the list was approved on 2026-11-09), or Paperless was installed from scratch. [`.ai/modules/paperless/kod/README.md` „Schemat porządku”]

## Steps
1. Edit `TYPES` or `TAGS` in `schemat.py` (PR). Matching: regex on the OCR text (case-insensitive, no `MULTILINE`: `^` is the start of the whole text) where a phrase is typical; `AUTO` where no phrase is reliable; none for state tags the owner sets by hand. When several types match, Paperless takes the first alphabetically. [script header; README]
2. After the deploy (copied without a restart, [DEPLOY.md](@/deploy/DEPLOY.md)): `docker compose exec -T webserver python3 manage.py shell < schemat.py`. Output lines `created …` / `exists …`; the last line lists counts and the inbox tag `skrzynka`. [script]
3. The script compares names case-insensitively and never touches an existing item, also one the owner edited. To change the rule of an existing type or tag, change it in the Paperless UI or API; the table edit alone does nothing. [script header]
4. Apply to existing documents only by adding: `docker compose exec -T webserver document_retagger -T -t --use-first`; after a change of `PAPERLESS_FILENAME_FORMAT` or of names, `document_renamer`. [README „Wdrożenie 2026-11-09”]
5. Test documents: delete through the API or the UI. A delete through the ORM (`manage.py shell`) leaves the file and thumbnail on disk. [README „Test”]

## Check
- `exists`/`created` lines as expected; a test `.txt` with a typical phrase dropped into `consume` gets the type and tags, then delete it.
- The date view „Dokumenty wg daty” is created once for the first admin; the owner may hide it and the script leaves it. [script, HOM-414]
