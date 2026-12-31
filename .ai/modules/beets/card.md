---
type: Module
description: Module beets - the music tagger in CT 101, context media of personal-data; hourly import from an inbox into the music library, essentia sound analysis, music moved aside instead of deleted, deployed by hand after a merge.
code_refs: [.ai/modules/beets/kod/**]
docs: [.ai/modules/beets/kod/README.md, .ai/infra/nodes/lenovo/kod/README.md, .ai/platform/standards/updates/kod/README.md, .ai/infra/compute/docker/kod/README.md]
generated: {by: claude-code/homelab, at: 2026-12-30T22:57:47Z}
stale_after: "2027-03-04"
---
# Module: beets

Tier 2 module of domain [personal-data](okf:domains/personal-data) (context `media`): tags, covers, lyrics and sorting of the music library; no web page. Host: CT 101 `docker` ([compute](okf:infra/compute/docker)). Computed facts: [generated.md](@/generated.md); agent: shared caretaker with [agent.yaml](@/agent/agent.yaml); events: [events.yaml](@/agent/events.yaml); deploy: [DEPLOY.md](@/deploy/DEPLOY.md); procedures: [bulk-library-change](@/skills/bulk-library-change/SKILL.md), [inbox-not-imported](@/skills/inbox-not-imported/SKILL.md), [discogs-token](@/skills/discogs-token/SKILL.md). Sources in brackets.

## Facts
- Stack `beets` in `/opt/beets`: `beets` (`homelab/beets:local`, linuxserver beets plus font, bsdtar, aubio, keyfinder-cli; runs as `1000:1000`, limit 512m) and `essentia` (`homelab/essentia:local`, Python with essentia-tensorflow and shazamio, 2 CPU, 2g). Both are built locally; no published port, `beets` calls `http://essentia:8000`. [`.ai/modules/beets/kod/docker-compose.yml`; `.ai/modules/beets/kod/Dockerfile`; `.ai/modules/beets/kod/essentia/Dockerfile`]
- Folders: library `/mnt/crucial/media/muzyka` (`/music`, read-only in `essentia`; owned by this module and offered read-only as `biblioteka` in `module.yaml`), inbox `muzyka-do-importu` (`/inbox`), ringtones `/mnt/crucial/media/dzwonki`, set-aside files `/mnt/crucial/cache/muzyka-odlozone` (`/odlozone`). Config and database in `/opt/beets/config` (`config.yaml`, `library.db`, `import.log`). [compose `volumes`; `.ai/modules/beets/kod/config/config.yaml`]
- Loop: `inbox-loop.sh` runs hourly, quiet 01:30–05:00 local time (`BEETS_CISZA_OD`/`BEETS_CISZA_DO`). When the inbox holds audio or an archive, it waits until no inbox file changed for 2 minutes, cleans tags, unpacks RAR/ZIP/7z, imports `albumy/` as albums and `single/` as singles, then runs the library plugins on the whole library; `beet spotify` runs on every pass while `/inbox/spotify/` exists. Input event `media.track.uploaded`, output `media.track.imported`. [`.ai/modules/beets/kod/inbox-loop.sh`; [events.yaml](@/agent/events.yaml)]
- Matching: MusicBrainz and AcoustID, only confident matches (`strong_rec_thresh: 0.10`); otherwise the file enters the library with the cleaned tags (`quiet_fallback: asis`). Duplicates are kept at import (`duplicate_action: keep`). [`.ai/modules/beets/kod/config/config.yaml`]
- Plugins in the repo: `libnorm` (artist spelling, covers), `enrich` (ringtones and worse copies aside, year, genre, compilations, playlists), `extras` (iTunes, lyrics, covers, BPM, key), `discogsfill`, `identify` (tracks without artist; catalogues and Shazam), `analysis` (mood and style from `essentia`), `recordings` (Spotify recordings tagged `ENCODER=Resona`), `spotifylib` (`beet spotify`: playlists and a missing list from the owner's Spotify export ZIP in `/inbox/spotify/`, no audio download). Run by hand, the plugin commands are dry runs without `--apply`. [plugin docstrings; `inbox-loop.sh`]
- Moved, not deleted: singles under 45 s go to `dzwonki/`, worse copies to `odlozone/`, unpacked archives to `odlozone/archiwa/`, broken ones to `odlozone/archiwa-uszkodzone/` (their partial output is removed). Nothing is overwritten: a taken name of an archive set aside or an unpack folder gets `-1`, `-2`, ... (HOM-1042). An archive unpacks into its own hidden `.rozpakowywanie*` folder next to the target; a leftover after an interrupted run stays there for manual cleanup (HOM-1050). [`.ai/modules/beets/kod/enrich.py`; `inbox-loop.sh`]
- Secret: Discogs token in `/opt/beets/config/discogs.yaml`, never in the repo; the stack has no `.env`. Standard: [secrets](okf:platform/standards/secrets). [`.ai/modules/beets/kod/discogsfill.py`; [generated.md](@/generated.md)]
- Backup: `/opt/beets` (config, `library.db`, token) in vzdump of CT 101; `/mnt/crucial/media` (library, inbox, ringtones) in PBS `host/media-library-auto` (daily 7, weekly 4), not among the offsite restic sources; `/mnt/crucial/cache` (set-aside files, safety copies) has no nightly copy. Standard: [backup](okf:platform/standards/backup). [`.ai/platform/services/nightly-backup/kod/immich-pbs-backup`; `.ai/platform/services/nightly-backup/kod/moduly.json` `offsite`; `.ai/platform/services/nightly-backup/kod/kopia-poza-domem` `RUNNER_SOURCES`; [generated.md](@/generated.md)]
- Monitoring: smoke `beets` checks the containers only; the `beets` healthcheck turns unhealthy when a plugin fails to load, which beets itself only skips (HOM-1850); no browser test (loop without a web page). No Homepage tile. [`.ai/platform/services/smoke/kod/smoke.py`; `.ai/platform/services/smoke/kod/e2e.py`; `.ai/modules/beets/kod/docker-compose.yml` `healthcheck`; [generated.md](@/generated.md)]
- Updates: manual. Renovate opens PRs for the two Dockerfiles and the essentia requirements, merge-guard merges, the agent deploys by hand (the import rewrites tags and `library.db` with no pre-deploy backup); renowacja leaves the stack alone (`RECZNE`). The essentia base stays below Python 3.15. WUD skips both local images. [`renovate.json`; `.ai/platform/services/smoke/kod/renowacja.py` `RECZNE`; `.ai/platform/standards/updates/kod/README.md`; compose `labels`]

## Glossary
- Inbox: `muzyka-do-importu/` (`albumy/` one folder per album, `single/` loose tracks).
- `odlozone`: where set-aside files go.
- `essentia`: the sound analysis and Shazam container.

## Do
- Change the stack in `.ai/modules/beets/kod/`, then deploy per [DEPLOY.md](@/deploy/DEPLOY.md).
- Before a bulk library change make a safety copy ([bulk-library-change](@/skills/bulk-library-change/SKILL.md)).

## Don't
- Never delete music; never download audio from Spotify.
- Never put music straight into `muzyka/`: it skips tidying.

## Check
- `python3 .ai/platform/services/smoke/kod/smoke.py beets`; the end of the import loop log ([DEPLOY.md](@/deploy/DEPLOY.md)).
