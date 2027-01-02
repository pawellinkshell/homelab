---
type: Module
description: Module navidrome - the music server in CT 101 on :4533, context media of personal-data; read-only music library with an hourly rescan, Tailscale `music`, optional Last.fm, deployed automatically.
code_refs: [.ai/modules/navidrome/kod/**]
docs: [.ai/modules/navidrome/kod/README.md, .ai/infra/nodes/network/kod/README.md, .ai/infra/nodes/lenovo/kod/README.md, .ai/platform/standards/sso/card.md, .ai/platform/services/vaultwarden/kod/README.md, .ai/platform/standards/updates/kod/README.md, .ai/infra/compute/docker/kod/README.md]
generated: {by: claude-code/homelab, at: 2026-12-31T15:50:17Z}
stale_after: "2027-03-04"
---
# Module: navidrome

Tier 2 module of domain [personal-data](okf:domains/personal-data) (context `media`): the music server for the browser and Subsonic apps on the iPhone. Host: CT 101 `docker` ([compute](okf:infra/compute/docker)). Computed facts: [generated.md](@/generated.md); agent: shared caretaker with [agent.yaml](@/agent/agent.yaml); events: [events.yaml](@/agent/events.yaml); deploy: [DEPLOY.md](@/deploy/DEPLOY.md); procedures: [library-rescan](@/skills/library-rescan/SKILL.md), [lastfm-key](@/skills/lastfm-key/SKILL.md), [music-node-login](@/skills/music-node-login/SKILL.md). Sources in brackets.

## Facts
- Stack `navidrome` in `/opt/navidrome`: `navidrome` (image `deluan/navidrome:0.65.0` with digest, runs as `1000:1000`) and the sidecar `tailscale` (node `music`). Memory limits: Navidrome 512m, sidecar 128m. [`.ai/modules/navidrome/kod/docker-compose.yml`]
- Access: `http://192.168.51.12:4533` (published on the CT 101 address only, own network, so the LAN works with the Tailscale node logged out); `https://lab.home:4533` through Caddy in CT 107; off home `https://music.tail5ef6d5.ts.net` (Serve `:443` → `http://navidrome:4533`) from the sidecar of this stack, not from the shared `tailnet` stack. [compose `ports`; `.ai/modules/navidrome/kod/ts-config/serve.json`; `.ai/infra/compute/lab/kod/Caddyfile`; `.ai/infra/nodes/network/kod/README.md`]
- Music: need `muzyka` (a read-only folder at `/music`) in `module.yaml`; the domain binds it to the library `/mnt/crucial/media/muzyka`, and the mount comes from the generated `docker-compose.override.yml`, not from `kod/`. The library is written by the music import (event `media.track.imported`). Navidrome watches the folder and also rescans every hour; entries of files that are gone are purged after each scan (the import moves files). [`.ai/modules/navidrome/module.yaml` `needs`; `.ai/domains/personal-data/wiring.yaml` `bindings`; `.ai/domains/_spiecie/navidrome/`; compose; `.ai/modules/navidrome/kod/README.md`; [events.yaml](@/agent/events.yaml)]
- Tags: an album is the MusicBrainz id, or album artist + name, without the release date (`ND_PID_ALBUM`); `navidrome.toml` adds the `STYLE` tag to the genres. [compose; `.ai/modules/navidrome/kod/navidrome.toml`]
- Last.fm (scrobbling, biographies, similar artists) needs the owner's API key pair; interface language `pl`, usage statistics off. [compose; README „Last.fm (HOM-119)”]
- Login: Navidrome's own accounts (`admin`, vault entry `Navidrome — admin`); Subsonic clients sign in with their own password. [pocket-id kod/README.md, „Gdzie jaki login”]
- Agent reads: no API key through the read-only gate; the gate serves the health path `:8200/zdrowie/navidrome` and the start page on `192.168.51.25:8208`. [`.ai/platform/engine/bramka/kod/Caddyfile`; `.ai/platform/services/smoke/kod/e2e.py`]
- Secrets: `/opt/navidrome/.env` holds `TS_AUTHKEY`, `ND_LASTFM_APIKEY`, `ND_LASTFM_SECRET`. Standard: [secrets](okf:platform/standards/secrets). [`.ai/modules/navidrome/kod/.env.example`; `.ai/platform/services/vaultwarden/kod/README.md`]
- Backup: `/opt/navidrome` (`data`: database, covers; `ts-state`) in vzdump of CT 101; music in PBS `host/media-library-auto` (daily 7, weekly 4); `/mnt/crucial/media` is not among the sources of the offsite restic copy. Standard: [backup](okf:platform/standards/backup). [README „Kopia i aktualizacje”; `.ai/platform/services/nightly-backup/kod/immich-pbs-backup`; `.ai/platform/services/nightly-backup/kod/moduly.json` `offsite`; `.ai/platform/services/nightly-backup/kod/kopia-poza-domem` `RUNNER_SOURCES`]
- Monitoring: Gatus „Navidrome” on `http://192.168.51.12:4533`; Homepage tile „Navidrome” in group „Zdjęcia, filmy i muzyka”; smoke `navidrome` checks the health path (`/ping` behind the gate). [Gatus config of the start panel; the start panel's services.yaml; `.ai/platform/services/smoke/kod/smoke.py`; `.ai/platform/engine/bramka/kod/Caddyfile`]
- Updates: Renovate merges non-major image bumps and renowacja deploys them (`AUTO`) after a database dump, without a rollback on ❌ (HOM-2156, [DEPLOY.md](@/deploy/DEPLOY.md)); majors stay with the owner. [`.ai/platform/services/smoke/kod/renowacja.py` `AUTO`; `.ai/platform/standards/updates/kod/README.md`]

## Glossary
- Scan: Navidrome's re-read of the library.
- `music`: Tailscale node name of the Navidrome sidecar.

## Do
- Change the stack in `.ai/modules/navidrome/kod/`, then deploy per [DEPLOY.md](@/deploy/DEPLOY.md).

## Don't
- Never mount the music library read-write; never write music straight into `muzyka/`.
- Never publish `:4533` on all addresses (invariant `lan-only-on-ct101`).

## Check
- `python3 .ai/platform/services/smoke/kod/smoke.py navidrome`.
