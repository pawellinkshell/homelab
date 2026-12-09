---
type: Module
description: EZVIZ doorbell proxy in CT 101 (.ai/modules/ezviz-proxy/kod): cloud stream to password RTSP and web player via go2rtc.
service: ezviz-proxy
domain: home
code_refs: [.ai/modules/ezviz-proxy/kod/**, .ai/cezar/services/ezviz-proxy/events.yaml, .ai/cezar/services/ezviz-proxy/invariants.yaml, .ai/cezar/services/ezviz-proxy/agent.yaml]
docs: [.ai/modules/ezviz-proxy/kod/README.md]
generated: {by: claude-code/homelab, at: 2026-12-09T10:23:00Z}
stale_after: "2027-02-18"
---
# EZVIZ doorbell proxy (service card)

Moved: module [ezviz-proxy](okf:modules/ezviz-proxy) (HOM-867 T6.7) now holds the contract, events, agent, deploy and procedures; this folder stays until T7.

Context „Automatyka” (`automation`) of domain home (HOM-114). Smart-home facts (HA side, hubs, pipelines) stay in card [smart-home](../../../okf/smart-home.md); this card does not copy them. Generated facts: `generated.md`; rules: `invariants.yaml`; events: `events.yaml`; agent: `agent.yaml`.

## Facts
- CT 101 `/opt/ezviz-proxy`; `ezviz-proxy` (pyezvizapi, local build, no published port) pulls the doorbell stream from the EZVIZ cloud; `go2rtc` serves it.
- go2rtc publishes RTSP `192.168.51.12:8554/drzwi` (Home Assistant Generic camera) and the web player `:1984` (Homepage tile „Wizjer EZVIZ”), both with a password, LAN address only (invariant `lan-only-on-ct101`).
- On demand only: each connection wakes the battery doorbell; HA „Preload stream” off, no auto-refreshing picture cards, no thumbnail on the tile.
- go2rtc `api.allow_paths` exposes only the page, `/api/ws` and HLS; `exec.allow_paths: [ffmpeg]`. Re-check after a go2rtc bump.
- Secrets: `/opt/ezviz-proxy/.env`, `data/ezviz_token.json` (whole EZVIZ account).
- Manifest + pve-op `[apps]`; Renovate group „Proxy wizjera EZVIZ”; no smoke test for the stream itself: check in HA.

## Do
1. Change: PR, `ssh pve-op app-diff ezviz-proxy`, `app-deploy ezviz-proxy` (rebuilds the image after a change to `Dockerfile`, `entrypoint.sh` or `requirements.txt`).

## Don't
- Never publish the stream without a password or a port of the proxy itself.
- Never change the doorbell settings in the EZVIZ app.

## Check
- `ssh docker 'cd /opt/ezviz-proxy && docker compose ps'` (no smoke test); the camera view in HA.

## Glossary
- **VTM**: EZVIZ cloud streaming protocol; the doorbell has no RTSP of its own.
- **go2rtc**: stream relay that serves RTSP and the web player.
