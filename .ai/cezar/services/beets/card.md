---
type: Module
description: beets music tagger in CT 101 (.ai/modules/beets/kod): import inbox, plugins, essentia analysis, nothing deleted.
service: beets
domain: personal-data
code_refs: [.ai/modules/beets/kod/**, .ai/cezar/services/beets/events.yaml, .ai/cezar/services/beets/invariants.yaml, .ai/cezar/services/beets/agent.yaml]
docs: [.ai/modules/beets/kod/README.md]
generated: {by: claude-code/homelab, at: 2026-12-09T09:14:00Z}
stale_after: "2027-02-18"
---
# beets (service card)

Moved: module [beets](okf:modules/beets) (HOM-867 T6.12) now holds the contract, events, agent and deploy; this folder stays until T7.

Context „Media” (`media`) of domain personal-data. Shared media facts (memory, uploads, Spotify, beets pipeline) stay in card [media](../../../okf/media.md); this card does not copy them. Generated facts: `generated.md`; rules: `invariants.yaml`; events: `events.yaml`; agent: `agent.yaml`.

## Facts
- CT 101 `/opt/beets`; containers `beets` (`homelab/beets:local`) and `essentia` (`homelab/essentia:local`, internal HTTP only); both built locally, run as 1000:1000.
- In pve-op `[apps]` with `manifest.json` (HOM-417): scripts and plugins restart `beets`; `Dockerfile` builds `beets`, `essentia/*` builds `essentia` (`"build"`, `docker compose build --pull` before `up -d`). By hand: `config/deezer-pass.yaml`, `config/discogs.yaml`, `folder-playlists.py`.
- `inbox-loop.sh` checks `/mnt/crucial/media/muzyka-do-importu/{albumy,single}` every hour except quiet hours 01:30–05:00 local (`BEETS_CISZA_OD/DO`, `/etc/localtime` mounted; HOM-542) (`media.track.uploaded` from [filebrowser](../filebrowser/card.md)) and moves tidied files into `muzyka/` (`media.track.imported`, read by [navidrome](../navidrome/card.md)).
- Nothing is deleted: duplicates and unpacked archives go to `/mnt/crucial/cache/muzyka-odlozone` (no backup); safety copies before bulk runs in `cache/muzyka-przed-hom<N>`.
- Images are not watched by WUD (`wud.watch=false`); Renovate PRs (owner merges) update the base images; renowacja leaves the stack manual (`RECZNE`, HOM-492). essentia stays on Python 3.14 (essentia-tensorflow wheel is 3.14-only; Renovate `allowedVersions` `<3.15` since the 3.15 bump broke the build, HOM-492).
- Backup: `/opt/beets` (config, `library.db`) in vzdump CT 101; music in PBS `host/media-library-auto`.

## Do
1. Any change: `ssh pve-op app-diff beets`, then `ssh pve-op app-deploy beets` (restarts or rebuilds what changed).
2. Before a bulk library change copy music and `library.db` to a new `cache/muzyka-przed-hom<N>`.

## Don't
- Never delete music; never download audio from Spotify.

## Check
- `ssh docker 'docker logs --tail 50 beets'`; `ssh docker 'docker exec beets beet stats'`.

## Glossary
- **Inbox**: `muzyka-do-importu/` (`albumy/` for albums, `single/` for loose tracks).
- **odlozone**: `cache/muzyka-odlozone`, where worse copies go instead of being deleted.
- **essentia**: mood and style analysis container; results in `library.db` and tags.
