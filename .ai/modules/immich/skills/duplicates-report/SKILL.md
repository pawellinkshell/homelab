---
name: duplicates-report
description: Measures Immich duplicate groups read-only with .ai/modules/immich/kod/duplikaty.py (keep-best rule, reclaimable bytes, breakdown by format and year) and updates the numbers in the module README (.ai/modules/immich/kod/README.md); run after an import, after a new „Duplicate Detection” run, or when the owner asks how many duplicates there are. Never resolves anything.
---

# Procedure: duplicate report

Unit of work: `.ai/modules/immich/kod/duplikaty.py` and its tests `.ai/modules/immich/kod/test_duplikaty.py`; result in the section „Duplikaty” of `.ai/modules/immich/kod/README.md`. Module card: [card.md](@/card.md). Emits event `media.duplicates.measured` ([events.yaml](@/agent/events.yaml)).

## When
- After an import (HOM-6, HOM-7, HOM-113) and the owner's new „Duplicate Detection” run (Administration → Jobs, „All”, queue empty). [`.ai/modules/immich/kod/README.md` „Duplikaty”, „Bezpieczna procedura” steps 1–3]
- The owner asks for current numbers, or the keep-best rule changes.

## Steps
1. Run it in CT 103, where the key lives: on the laptop the script stops with exit 69 (`zdalnie.tylko_ct103`). It calls only `GET /api/duplicates` and `GET /api/server/statistics` with the read-only key in `~/.config/homelab/immich-duplikaty` (`--klucz` to override; `--url` defaults to `http://192.168.51.12:2283`). [script header and `main`]
2. `python3 .ai/modules/immich/kod/duplikaty.py --json /tmp/duplikaty.json`; a missing `server.statistics` scope only drops the library line. To re-analyse a saved response without the API: `--z-pliku duplicates.json`. [script `main`]
3. Keep-best rule per group: favourite, then rating, resolution, format closer to the original (DNG/RAW > HEIC/HEIF > MOV > JPG/MP4 > PNG), metadata (GPS, date, camera), larger file; tie: older upload. [`klucz_najlepszego`, `wybierz`]
4. Copy the numbers into the table „Wynik pomiaru” of `.ai/modules/immich/kod/README.md` with the date; never paste file names or asset ids. Groups with a favourite on the trash side need the owner's manual review.
5. Never resolve, trash or delete a group, and never ask for a key with `*.delete`/`*.update` scopes: the owner resolves in Immich („Narzędzia → Przejrzyj duplikaty”, decision 2026-11-14; invariant `duplicates-owner-only`, [invariants.yaml](@/agent/invariants.yaml)).

## Check
- `python3 -m unittest discover -s .ai/modules/immich/kod` (rule and counting tests, no API).
- A rule change: update the „Reguła «zostaw najlepszy»” section of the README in the same PR.
