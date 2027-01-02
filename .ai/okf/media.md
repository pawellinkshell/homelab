---
type: Module
description: Media stack in CT 101 on `/mnt/crucial/media`.
domain: personal-data
code_refs: [.ai/modules/jellyfin/kod/**, .ai/modules/navidrome/kod/**, .ai/modules/beets/kod/**, .ai/modules/filebrowser/kod/**, .ai/modules/wymiana/kod/**, .ai/modules/ezviz-proxy/kod/**]
docs: [.ai/modules/jellyfin/kod/README.md, .ai/modules/navidrome/kod/README.md, .ai/modules/beets/kod/README.md]
generated: {by: claude-code/homelab, at: 2027-01-02T04:49:42Z}
stale_after: "2027-02-11"
---
# Media: Jellyfin (films), Navidrome (music), beets (tagging)
Domain (tier 1, HOM-867): [personal-data](okf:domains/personal-data).

## Facts
- Memory limits (HOM-358, table + incident in `.ai/infra/compute/docker/kod/README.md` „Pamięć CT 101”): Jellyfin 1280m (peak 0.3 GB, QSV transcoding); essentia 2g (HOM-542).
- Jellyfin `/opt/jellyfin`, :8096, Tailscale `movies`; films `/mnt/crucial/media/filmy` read-only; Intel QSV transcoding via `/dev/dri/renderD128`; cache `/mnt/crucial/cache/jellyfin` (no backup, rebuildable).
- Navidrome `/opt/navidrome`, :4533, Tailscale `music`; music `/mnt/crucial/media/muzyka` read-only; rescans hourly (`ND_SCANSCHEDULE=1h`), purges missing files. Last.fm integration exists (see Navidrome README).
- beets `/opt/beets`: image `homelab/beets:local` (built locally), config `config/config.yaml` from the repo, db `config/library.db`; runs as 1000:1000.
- Import inbox `/mnt/crucial/media/muzyka-do-importu/{albumy,single}`; ringtones `/mnt/crucial/media/dzwonki`; demoted duplicates and unpacked archives `/mnt/crucial/cache/muzyka-odlozone` (nothing is deleted).
- Spotify recordings (Resona, `ENCODER=Resona x.y`) anywhere in the inbox: plugin `recordings.py` keeps one copy per ISRC (Resona often records a track twice as "X (2).flac" with different track numbers; extra copies to `odlozone/duplikaty-nagran`), stages them to `nagrania/<albumartist>/<album>/`, the loop imports them as-is (`-A --set data_source=Spotify`), then `merge` joins same-name Spotify albums (beets' `duplicate_action: merge` never runs for `-A`), `tidy` rewrites "X - Remix" titles (original in `spotify_title`) and moves worse copies to `odlozone` after repointing `.m3u8` lines. Other loose audio goes to `single/`; source folders emptied by `stage` are removed (inbox, `albumy`, `single`, `nagrania` stay).
- Spotify library (HOM-184): export ZIP in `/inbox/spotify/` (skipped by `unpack`), plugin `spotifylib.py` (`beet spotify`, hourly in the loop, also without new audio) writes `Playlists/Spotify - <name>.m3u8` (+ `Spotify - Polubione`), `muzyka/Spotify - brakujące.md` (missing grouped by album, shop links) and `config/spotify.json`; files rewritten only when content changes. No audio download.
- Container `essentia` (`homelab/essentia:local`) does mood/style analysis; internal HTTP only; results live in `library.db` and file tags.
- Uploads go through FileBrowser Quantum (:8090). Beets moves inbox files into `muzyka/` within about an hour.
- FileBrowser OIDC (HOM-231): prepared in the repo, not deployed (HOM-319). Once deployed, Pocket ID login only via `https://lab.home:8090` (`trustProxyHeaders` builds the callback); client ID/secret in `/opt/filebrowser/.env` (env vars `FILEBROWSER_OIDC_CLIENT_*`), CA via `SSL_CERT_DIR` + `/opt/filebrowser/homelab-ca.crt`; password `admin` stays as fallback; no PKCE sent; Pocket ID group `filebrowser_admin` = admin.
- Backup: `/opt/*` in vzdump CT 101; media library nightly to PBS `host/media-library-auto` (daily 7, weekly 4; HOM-26); safety copies before big beets runs in `/mnt/crucial/cache/muzyka-przed-hom<N>`.

## Do
1. Music: upload albums as a folder to `albumy/`, loose tracks/packs to `single/`; archives are unpacked by beets.
2. Beets script change (`inbox-loop.sh`, `libnorm.py`, `enrich.py`, `recordings.py`, …): deploy with `ssh pve-op app-deploy beets` (`.ai/modules/beets/kod/manifest.json` restarts `beets` for changed scripts).
3. Jellyfin/Navidrome/beets/FileBrowser: `ssh pve-op app-diff <stack>` then `python3 .ai/platform/services/smoke/kod/wdroz.py <stack>` (a bare `app-deploy` skips the database dump of Jellyfin and Navidrome, HOM-2156; manifests; beets and FileBrowser since HOM-417; beets images rebuild via `"build"`; FileBrowser `data/config.yaml` stays by hand).
4. Before a bulk library change copy music and `library.db` to a new `cache/muzyka-przed-hom<N>`.

## Don't
- Never write music straight into `muzyka/` (skips tidying).
- Single-only steps must skip `data_source:Spotify` / album items (they do via `album_id`/`data_source`); keep it so in new steps.
- beets' playlist plugin drops `.m3u8` lines of removed items: repoint playlists before `move_out`.
- Do not mount the library read-write into Navidrome/Jellyfin.
- Images built locally are not watched by WUD (`wud.watch=false`); Renovate covers the base image. This applies to both beets images (`beets`, `essentia`): updates = Renovate PRs (merge-guard merges) + the agent's manual `wdroz.py beets` (rebuilds the changed image; renowacja only comments on an agent merge; a Renovate update of beets gets a Linear issue `czeka-na-właściciela` with a „Dla właściciela” ask and a PR comment). essentia base image held to Python 3.14 (wheel only for 3.14, HOM-492).
- Service folders (HOM-385): [jellyfin](../modules/jellyfin/card.md), [navidrome](../modules/navidrome/card.md), [beets](../modules/beets/card.md), [filebrowser](../modules/filebrowser/card.md), [wymiana](../modules/wymiana/card.md) (Funnel file exchange, HOM-257) and [ezviz-proxy](../modules/ezviz-proxy/card.md) (doorbell, domain home); per-service facts, rules and events live there, shared media facts stay here.
- Moved (HOM-867 T6.9): Jellyfin's contract, events, agent and deploy are in module [jellyfin](okf:modules/jellyfin).
- Moved (HOM-867 T6.11): Navidrome's contract, events, agent and deploy are in module [navidrome](okf:modules/navidrome).
- Moved (HOM-867 T6.12): beets' contract, events, agent and deploy are in module [beets](okf:modules/beets).
- Moved (HOM-867 T6.14): FileBrowser's contract, events, agent and deploy are in module [filebrowser](okf:modules/filebrowser).
- Moved (HOM-867 T6.15): the file exchange's contract, events, agent and deploy are in module [wymiana](okf:modules/wymiana).

## Check
- `docker logs --tail 50 beets`; `docker exec beets beet stats`.
- `curl -s -o /dev/null -w '%{http_code}' http://192.168.51.12:4533/ping` (Navidrome; smoke checks the same `/ping` through the bramka gate, `.ai/platform/engine/bramka/kod/Caddyfile`).
