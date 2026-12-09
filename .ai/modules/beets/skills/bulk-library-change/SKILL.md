---
name: bulk-library-change
description: Runs a library-wide beets step by hand safely - plan without --apply, safety copy of music and library.db, then --apply and checks; run before re-running a plugin step on many tracks, after changing thresholds or genre lists, or when tags, compilations or playlists have to be rebuilt.
---

# Procedure: bulk library change

Unit of work: the plugin commands `beet libnorm | enrich | extras | discogsfill | identify | analysis | recordings | spotify` run in the `beets` container. Module card: [card.md](@/card.md); host: [CT 101](okf:infra/compute/docker).

## When
- A plugin changed and old tracks should get its result, or tags, compilations or playlists must be rebuilt. New uploads need nothing: the hourly loop handles them. [`.ai/modules/beets/kod/inbox-loop.sh`]

## Steps
Commands run inside CT 101; they are host commands, not pve-op operations: use the lanes of CLAUDE.md „Host access”. The full list is in `.ai/modules/beets/kod/README.md` „Polecenia”.
1. Plan first, without `--apply`, for example `docker exec beets beet enrich comps` or `docker exec beets beet discogsfill 'artist:<name>'`. Read the plan; try a small query before the whole library. [plugin docstrings; README]
2. Safety copy: copy `/mnt/crucial/media/muzyka` and `/opt/beets/config/library.db` into a new `/mnt/crucial/cache/muzyka-przed-hom<N>` (`<N>` = the issue). Check free space first. This folder has no nightly backup. [README „Kopia i aktualizacje”; [generated.md](@/generated.md)]
3. Apply: the same command with `--apply` (argument order as in the README, for example `docker exec beets beet analysis --apply cutoff`).
4. Each network step marks the tracks it checked, so a second run only does new ones; `identify --again` repeats checked tracks. [plugin docstrings]
5. After changing `find_cutoff()` measure again with `beet analysis --apply cutoff`. [README „Polecenia”]

## Check
- `docker exec beets beet stats` before and after: the track count only drops by files the plan moved aside.
- `docker exec beets beet libnorm report` (changes nothing). [`.ai/modules/beets/kod/libnorm.py`]
- Report the counts and the copy folder in the issue.
