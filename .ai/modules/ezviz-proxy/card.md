---
type: Module
description: Module ezviz-proxy - EZVIZ DP2C doorbell live view in CT 101 (pyezvizapi cloud proxy + go2rtc web player with a password), context automation of home.
code_refs: [.ai/modules/ezviz-proxy/kod/**]
docs: [.ai/modules/ezviz-proxy/kod/README.md]
generated: {by: claude-code/homelab, at: 2026-12-25T14:42:52Z}
stale_after: "2027-03-04"
---
# Module: ezviz-proxy

Tier 2 module of domain [home](okf:domains/home) (context `automation`, „Automatyka”): the doorbell picture for the Homepage tile. Host: CT 101 `docker` ([compute](okf:infra/compute/docker)); HA is VM 100 ([compute](okf:infra/compute/homeassistant)). Computed facts: [generated.md](@/generated.md); agent: shared caretaker with [agent.yaml](@/agent/agent.yaml); events: [events.yaml](@/agent/events.yaml); deploy: [DEPLOY.md](@/deploy/DEPLOY.md). Sources in brackets.

## Facts
- The doorbell (CS-DP2C, battery, Wi-Fi) has no RTSP or ONVIF; the picture comes only from the EZVIZ cloud (VTM). [README intro]
- Stack `ezviz-proxy` in `/opt/ezviz-proxy`: `ezviz-proxy` (local image `homelab/ezviz-proxy:local`, `pyezvizapi stream proxy` on `:8558`, no published port, no auth) and `go2rtc` (`alexxit/go2rtc`, pinned tag + digest). Both `read_only`, `no-new-privileges`. [`.ai/modules/ezviz-proxy/kod/docker-compose.yml:3-43`; `entrypoint.sh:11-16`]
- go2rtc publishes only the web player `192.168.51.12:1984` (user `wizjer`, stream `drzwi_web`: H.264 720p, 5 s jitter buffer, played at 0.95x). RTSP `127.0.0.1:8554` is loopback inside the container, no password, read only by `drzwi_web`; Home Assistant has no access (HOM-1422: its Generic camera woke the doorbell every ~20 min). [`.ai/modules/ezviz-proxy/kod/go2rtc.yaml`]
- Player hardening: `api.allow_paths` registers only the page, `/api/ws` and HLS; `exec.allow_paths: [ffmpeg]`; `drzwi_web` is a config-only `exec:` source; WebRTC off. Re-check after every go2rtc bump. [`go2rtc.yaml:3-21`; README „Ograniczenia”]
- On demand only: each client opens a cloud stream and wakes the battery doorbell; go2rtc pulls only while watched. No tile thumbnail. The cloud session ends by itself after ~2–2.5 min. [README „Ograniczenia”, „Test”]
- Secrets: `/opt/ezviz-proxy/.env` (600: serial, channel, decrypt flag, media key, `GO2RTC_WEB_PASSWORD`, required by compose) and `data/ezviz_token.json` (600, the whole EZVIZ account). Standard: [secrets](okf:platform/standards/secrets). [`.ai/modules/ezviz-proxy/kod/.env.example`; compose `go2rtc.environment`; README table]
- `EZVIZ_DECRYPT=1` only when „Image encryption” is on in the app; on a clear stream `--decrypt-video` corrupts HEVC. [`entrypoint.sh:18-26`]
- Access: Homepage tile „Wizjer EZVIZ” (group „Dom”); `https://lab.home:1984` adds Pocket ID (groups `admin`, `rodzina`) in front of the player password; direct LAN `:1984` answers only `.24`, `.25`, `.26` (HOM-1940). [the start panel's services.yaml; `.ai/infra/compute/lab/kod/Caddyfile:150-154`]
- Events: emits `automation.doorbell.streamed`; consumes `integration.pr.merged`. Carriers: [events.yaml](@/agent/events.yaml); other sides: the domain `wiring.yaml`.
- Backup: `/opt/ezviz-proxy` (config, `.env`, token) on the CT 101 disk, nightly vzdump `all=1`; the image rebuilds from the repo. Standard: [backup](okf:platform/standards/backup). [README „Kopia i aktualizacje”]
- Monitoring: Gatus „Wizjer EZVIZ” (`http://192.168.51.12:1984/`, page only, every 2 min); smoke `ezviz-proxy` checks container state only, the owner checks the picture on the tile. [Gatus config of the start panel; `.ai/platform/services/smoke/kod/smoke.py:618`]
- Alerts (offline > 1 h, recovery, battery < 20 %) are HA automations on HA's EZVIZ integration, not part of this stack: [appliances](../../okf/smart-home-appliances.md). Never add a second `pyezvizapi` client on `data/ezviz_token.json`: a re-login rotates `rf_session_id` and the running proxy keeps the old one (HOM-1421). [`.ai/platform/engine/bramka/kod/automatyki/wizjer_siec.json`]
- Updates: Renovate group „Proxy wizjera EZVIZ” (all of `.ai/modules/ezviz-proxy/kod/**`; Python 3.13.x only); a compose-only go2rtc patch/minor/digest PR is automerged (Saturday, release ≥ 3 days) and deployed by renowacja (`AUTO`); a PR that also touches the image files gets no auto deploy; WUD skips the local image (`wud.watch=false`). [`renovate.json:51-77,129-133,146-150`; `.ai/platform/services/smoke/kod/renowacja.py:111-116,836-839`]

## Glossary
- VTM: EZVIZ cloud streaming protocol; the doorbell's only video path.
- go2rtc: stream relay serving the web player.
- `drzwi` / `drzwi_web`: internal source stream (HEVC) / transcoded stream for the browser tile.

## Do
- Image change (`Dockerfile`, `entrypoint.sh`, `requirements.txt`): [image-rebuild](@/skills/image-rebuild/SKILL.md). go2rtc bump: [go2rtc-update-check](@/skills/go2rtc-update-check/SKILL.md). Lost token or new account login: [account-login](@/skills/account-login/SKILL.md).
- Deploy per [DEPLOY.md](@/deploy/DEPLOY.md).

## Don't
- Never publish the stream without a password, nor a port of the proxy itself, nor RTSP outside the container (HOM-1422).
- Never change the doorbell settings in the EZVIZ app; never add a thumbnail or preload that wakes the doorbell.
- Never print values from `.env` or `data/ezviz_token.json` (logs, Linear, PR).

## Check
- `python3 .ai/platform/services/smoke/kod/smoke.py ezviz-proxy`; `ssh docker 'cd /opt/ezviz-proxy && docker compose ps'`; the Homepage tile „Wizjer EZVIZ” (owner, wakes the doorbell).
