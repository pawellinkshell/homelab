---
name: import-export
description: Gets a vendor export file (Garmin, Withings, Tanita, Apple Health) into the raw health archive and onto the charts safely; run when the owner uploads or asks to load an export, when a file waits in do-importu, or when older history is missing.
---

# Procedure: import a health export

Unit of work: one export file into `/mnt/crucial/zdrowie/surowe/<zrodlo>/eksport/`. Module card: [card.md](@/card.md); host: [CT 101](okf:infra/compute/docker).

## When
- The owner has a new export (`health.export.uploaded`) or history older than the daily pulls is needed. [`.ai/modules/zdrowie/kod/README.md` „Pełna historia: eksporty”]

## Steps
1. Source is one of `garmin`, `withings`, `tanita`, `apple`. How the owner gets each export: `.ai/modules/zdrowie/kod/README.md` „Pełna historia: eksporty”. [`.ai/modules/zdrowie/kod/zbieracz/zbieracz.py` `EXPORT_SOURCES`]
2. The file goes to `/mnt/crucial/zdrowie/do-importu/<zrodlo>/`. The owner either copies it there with scp (commands in the doc) or uploads it to the root of the `media` source of the file web app and asks for the load; then move it from CT 103 over `ssh docker`: copy, compare sha256, only then remove it from `media`. [`.ai/modules/zdrowie/kod/README.md` „Eksport Withings”; `.ai/modules/zdrowie/card.md`]
3. Load: wait for the 06:30 run (files younger than 10 minutes wait for the next one), or in `/opt/zdrowie` run `docker compose run --rm zbieracz importuj` (takes every file at once, so check the copy is complete) and then `docker compose run --rm zbieracz zaladuj`. [`zbieracz.py`]
4. A file with the same content as an archived export is skipped. The inbox is read-only for the collector and the file stays there; the archive copy is the one that counts. [`.ai/modules/zdrowie/kod/zbieracz/archiwum.py` `import_export`; `docker-compose.yml`]
5. Garmin history from the API instead of a file: `docker compose run --rm zbieracz historia-garmin <from YYYY-MM-DD> [to]` (resumable). [`zbieracz.py`]

## Check
- The command output and `docker compose run --rm zbieracz stan`: `importy.<zrodlo>` has no error, `wykresy` has no error.
- Report file counts and times only, never file contents, measurement values or the export's file name (it may identify a person).
