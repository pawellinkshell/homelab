---
type: Module
description: Module jellyfin - the film server in CT 101 on :8096, context media of personal-data; read-only film library, Intel QSV transcoding, Tailscale `movies`, deployed automatically.
code_refs: [.ai/modules/jellyfin/kod/**]
docs: [.ai/modules/jellyfin/kod/README.md, .ai/infra/nodes/network/kod/README.md, .ai/infra/nodes/lenovo/kod/README.md, .ai/platform/standards/sso/card.md, .ai/platform/standards/updates/kod/README.md, .ai/infra/compute/docker/kod/README.md]
generated: {by: claude-code/homelab, at: 2026-12-30T22:54:21Z}
stale_after: "2027-03-04"
---
# Module: jellyfin

Tier 2 module of domain [personal-data](okf:domains/personal-data) (context `media`): the film server for the TV, the iPhone and the browser. Host: CT 101 `docker` ([compute](okf:infra/compute/docker)). Computed facts: [generated.md](@/generated.md); agent: shared caretaker with [agent.yaml](@/agent/agent.yaml); events: [events.yaml](@/agent/events.yaml); deploy: [DEPLOY.md](@/deploy/DEPLOY.md); procedures: [hw-transcoding](@/skills/hw-transcoding/SKILL.md), [movies-node-login](@/skills/movies-node-login/SKILL.md). Sources in brackets.

## Facts
- Stack `jellyfin` in `/opt/jellyfin`: `jellyfin` (image `jellyfin/jellyfin:12.4` with digest, runs as `1000:1000`) and the sidecar `tailscale` (node `movies`). Memory limits: Jellyfin 1280m (peak 295 MB, HOM-358; reservation 192m), sidecar 128m. [`.ai/modules/jellyfin/kod/docker-compose.yml`; `.ai/infra/compute/docker/kod/README.md` „Pamięć CT 101”]
- Access: `http://192.168.51.12:8096` (published on the CT 101 address only, own network, so the LAN works with the Tailscale node logged out); `https://lab.home:8096` through Caddy in CT 107; off home `https://movies.tail5ef6d5.ts.net` (Serve `:443` → `http://jellyfin:8096`) from the sidecar of this stack, not from the shared `tailnet` stack. [compose `ports`; `.ai/modules/jellyfin/kod/ts-config/serve.json`; `.ai/infra/compute/lab/kod/Caddyfile`; `.ai/infra/nodes/network/kod/README.md`]
- Films: `/mnt/crucial/media/filmy` mounted read-only at `/media/filmy`; the owner uploads them (event `media.film.uploaded`), ideally as `Tytuł (rok)/Tytuł (rok).mkv` so covers match, then a library scan picks them up. [compose `volumes`; `.ai/modules/jellyfin/kod/README.md`; [events.yaml](@/agent/events.yaml)]
- Transcoding: Intel QSV/VA-API (UHD 620) through `/dev/dri/renderD128`, group `992`; CT 101 gets the device as `dev0`, without it the container does not start. The cache `/mnt/crucial/cache/jellyfin` holds images and transcodes and is rebuildable. [compose `devices`, `group_add`; `.ai/infra/nodes/lenovo/kod/README.md` „Urządzenie CT 101”; README „Przekodowanie sprzętowe”]
- Login: Jellyfin's own accounts (`admin`, vault entry `Jellyfin — admin`); no Pocket ID, the SSO plugin is listed as „później”. [pocket-id kod/README.md, „Gdzie jaki login” i „OIDC w usługach: stan”; `.ai/platform/services/vaultwarden/kod/README.md`]
- Agent reads: no API key through the read-only gate; the gate serves the health path `:8200/zdrowie/jellyfin` and the start page on `192.168.51.25:8209` (login form). [`.ai/platform/engine/bramka/kod/Caddyfile`; `.ai/platform/services/smoke/kod/e2e.py`]
- Secrets: `/opt/jellyfin/.env` holds only `TS_AUTHKEY` (one-time key, used only while the node is logged out). Standard: [secrets](okf:platform/standards/secrets). [compose; `.ai/modules/jellyfin/kod/.env.example`]
- Backup: `/opt/jellyfin` (`config`: database, users, settings; `ts-state`) in vzdump of CT 101; films in PBS `host/media-library-auto` (daily 7, weekly 4); the cache has no copy by design; `/mnt/crucial/media` is not among the sources of the offsite restic copy. Standard: [backup](okf:platform/standards/backup). [`.ai/platform/services/nightly-backup/kod/immich-pbs-backup`; `.ai/platform/services/nightly-backup/kod/moduly.json` `offsite`; `.ai/platform/services/nightly-backup/kod/kopia-poza-domem` `RUNNER_SOURCES`; README „Kopia i aktualizacje”]
- Monitoring: Gatus „Jellyfin” on `http://192.168.51.12:8096`; Homepage tile „Jellyfin” in group „Zdjęcia, filmy i muzyka”; smoke `jellyfin` expects `Healthy` on the health path. [Gatus config of the start panel; the start panel's services.yaml; `.ai/platform/services/smoke/kod/smoke.py`]
- Updates: Renovate merges non-major image bumps and renowacja deploys them (`AUTO`) after a database dump, without a rollback on ❌ (HOM-2156, [DEPLOY.md](@/deploy/DEPLOY.md)); majors stay with the owner. WUD follows only `X.Y` tags (`wud.tag.include`). [`.ai/platform/services/smoke/kod/renowacja.py` `AUTO`; compose `labels`; `.ai/platform/standards/updates/kod/README.md`]

## Glossary
- QSV: Intel Quick Sync hardware transcoding on the iGPU through the render device.
- `movies`: Tailscale node name of the Jellyfin sidecar.

## Do
- Change the stack in `.ai/modules/jellyfin/kod/`, then deploy per [DEPLOY.md](@/deploy/DEPLOY.md).

## Don't
- Never mount the film library read-write; never back up the transcoding cache.
- Never publish `:8096` on all addresses (invariant `lan-only-on-ct101`).

## Check
- `python3 .ai/platform/services/smoke/kod/smoke.py jellyfin`.
