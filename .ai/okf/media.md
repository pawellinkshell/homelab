---
type: Module
description: Media stack in CT 101 on `/mnt/crucial/media`.
domain: personal-data
code_refs: [deploy/jellyfin/**, deploy/navidrome/**, deploy/beets/**, deploy/filebrowser/**, deploy/wymiana/**, deploy/ezviz-proxy/**]
docs: [deploy/jellyfin/README.md, deploy/navidrome/README.md, deploy/beets/README.md]
generated: {by: claude-code/homelab, at: 2026-11-21T12:00:00Z}
stale_after: 2027-02-19T00:00:00Z
---
# Media: Jellyfin (films), Navidrome (music), beets (tagging)

## Facts
- Memory limits (HOM-358, table + incident in `docs/monitoring.md` „Pamięć CT 101”): Jellyfin 1280m (peak 0.3 GB, QSV transcoding); essentia 3g.
- Jellyfin `/opt/jellyfin`, :8096, Tailscale `movies`; films `/mnt/crucial/media/filmy` read-only; Intel QSV transcoding via `/dev/dri/renderD128`; cache `/mnt/crucial/cache/jellyfin` (no backup, rebuildable).
- Navidrome `/opt/navidrome`, :4533, Tailscale `music`; music `/mnt/crucial/media/muzyka` read-only; rescans hourly (`ND_SCANSCHEDULE=1h`), purges missing files. Last.fm integration exists (see Navidrome README).
- beets `/opt/beets`: image `homelab/beets:local` (built locally), config `config/config.yaml` from the repo, db `config/library.db`; runs as 1000:1000.
- Import inbox `/mnt/crucial/media/muzyka-do-importu/{albumy,single}`; ringtones `/mnt/crucial/media/dzwonki`; demoted duplicates and unpacked archives `/mnt/crucial/cache/muzyka-odlozone` (nothing is deleted).
- Spotify recordings (Resona, `ENCODER=Resona x.y`) anywhere in the inbox: plugin `recordings.py` keeps one copy per ISRC (Resona often records a track twice as "X (2).flac" with different track numbers; extra copies to `odlozone/duplikaty-nagran`), stages them to `nagrania/<albumartist>/<album>/`, the loop imports them as-is (`-A --set data_source=Spotify`), then `merge` joins same-name Spotify albums (beets' `duplicate_action: merge` never runs for `-A`), `tidy` rewrites "X - Remix" titles (original in `spotify_title`) and moves worse copies to `odlozone` after repointing `.m3u8` lines. Other loose audio goes to `single/`; source folders emptied by `stage` are removed (inbox, `albumy`, `single`, `nagrania` stay).
- Spotify library (HOM-184): export ZIP in `/inbox/spotify/` (skipped by `unpack`), plugin `spotifylib.py` (`beet spotify`, hourly in the loop, also without new audio) writes `Playlists/Spotify - <name>.m3u8` (+ `Spotify - Polubione`), `muzyka/Spotify - brakujące.md` (missing grouped by album, shop links) and `config/spotify.json`; files rewritten only when content changes. No audio download.
- `wymiana` (HOM-257, `deploy/wymiana/`, `/opt/wymiana`): second FileBrowser Quantum for sharing files with friends, public via Tailscale Funnel `https://wymiana.tail5ef6d5.ts.net`, only `/mnt/crucial/wymiana` mounted, local test port 127.0.0.1:8140; has a manifest (`app-deploy wymiana`) but is not in the renowacja `AUTO` set (`scripts/smoke/renowacja.py`), so Renovate updates are deployed by hand.
- `ezviz-proxy` (HOM-114, `deploy/ezviz-proxy/`): EZVIZ doorbell live view for Home Assistant via go2rtc; image `homelab/ezviz-proxy:local` built locally (`wud.watch=false`, Renovate covers the base image); in `AUTO` and pve-op `[apps]`.
- Container `essentia` (`homelab/essentia:local`) does mood/style analysis; internal HTTP only; results live in `library.db` and file tags.
- Uploads go through FileBrowser Quantum (:8090). Beets moves inbox files into `muzyka/` within about an hour.
- FileBrowser OIDC (HOM-231): Pocket ID login only via `https://lab.home:8090` (`trustProxyHeaders` builds the callback); client ID/secret in `/opt/filebrowser/.env` (env vars `FILEBROWSER_OIDC_CLIENT_*`), CA via `SSL_CERT_DIR` + `/opt/filebrowser/homelab-ca.crt`; password `admin` stays as fallback; no PKCE sent; Pocket ID group `filebrowser_admin` = admin.
- Backup: `/opt/*` in vzdump CT 101; media library nightly to PBS `host/media-library-auto` (daily 7, weekly 4; HOM-26); safety copies before big beets runs in `/mnt/crucial/cache/muzyka-przed-hom<N>`.

## Do
1. Music: upload albums as a folder to `albumy/`, loose tracks/packs to `single/`; archives are unpacked by beets.
2. Beets script change (`inbox-loop.sh`, `libnorm.py`, `enrich.py`, `recordings.py`, …): copy to `/opt/beets`, then `docker compose restart beets` (single files are bind-mounted).
3. Jellyfin/Navidrome: `ssh pve-op app-diff <stack>` then `app-deploy <stack>` (they have manifests). beets and FileBrowser have none: `ssh docker`, `docker compose build --pull && docker compose up -d`.
4. Before a bulk library change copy music and `library.db` to a new `cache/muzyka-przed-hom<N>`.

## Don't
- Never write music straight into `muzyka/` (skips tidying).
- Single-only steps must skip `data_source:Spotify` / album items (they do via `album_id`/`data_source`); keep it so in new steps.
- beets' playlist plugin drops `.m3u8` lines of removed items: repoint playlists before `move_out`.
- Do not mount the library read-write into Navidrome/Jellyfin.
- Images built locally (beets, essentia, ezviz-proxy) are not watched by WUD (`wud.watch=false`); updates come only from Renovate PRs (base image, pip packages) plus a manual `docker compose build --pull`.

## Check
- `docker logs --tail 50 beets`; `docker exec beets beet stats`.
- `curl -s -o /dev/null -w '%{http_code}' http://192.168.51.12:4533/ping` (Navidrome `/ping`; not checked from the repo, verify on the host).
