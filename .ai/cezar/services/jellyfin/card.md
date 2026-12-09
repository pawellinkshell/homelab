---
type: Module
description: Jellyfin film server in CT 101 (.ai/modules/jellyfin/kod): library, transcoding, Tailscale `movies`, deploy.
service: jellyfin
domain: personal-data
code_refs: [.ai/modules/jellyfin/kod/**, .ai/cezar/services/jellyfin/events.yaml, .ai/cezar/services/jellyfin/invariants.yaml, .ai/cezar/services/jellyfin/agent.yaml]
docs: [.ai/modules/jellyfin/kod/README.md, docs/service-addresses.md]
generated: {by: claude-code/homelab, at: 2026-12-09T17:06:17Z}
stale_after: "2027-02-18"
sources:
  - {id: c-image, resource: "https://github.com/pawellinkshell/homelab/blob/main/.ai/modules/jellyfin/kod/docker-compose.yml#L23", x-homelab-sha: "706f1971fbc9"}
  - {id: c-port, resource: "https://github.com/pawellinkshell/homelab/blob/main/.ai/modules/jellyfin/kod/docker-compose.yml#L29", x-homelab-sha: "ba36c37fc9fb"}
---
# Jellyfin (service card)

Moved: module [jellyfin](okf:modules/jellyfin) (HOM-867 T6.9) now holds the contract, events, agent and deploy; this folder stays until T7.

Context „Media” (`media`) of domain personal-data. Shared media facts (memory, uploads, Spotify, beets pipeline) stay in card [media](../../../okf/media.md); this card does not copy them. Generated facts: `generated.md`; rules: `invariants.yaml`; events: `events.yaml`; agent: `agent.yaml`.

## Facts
- CT 101 `/opt/jellyfin`, `http://192.168.51.12:8096`[^c-port] (LAN address only, invariant `lan-only-on-ct101`); off home through the Tailscale sidecar `movies`.
- Films `/mnt/crucial/media/filmy` mounted read-only; uploads come from [filebrowser](../filebrowser/card.md) (`media.film.uploaded`), then a library scan.
- Image pin `jellyfin/jellyfin:12.4`[^c-image] (Renovate bumps it; host must match).
- Intel QSV transcoding via `/dev/dri/renderD128`; cache `/mnt/crucial/cache/jellyfin` (rebuildable, no backup by design).
- Manifest + pve-op `[apps]`; Renovate merges non-major image bumps and renowacja deploys them (HOM-213).
- Backup: `/opt/jellyfin` (config, ts-state) in vzdump CT 101; films in PBS `host/media-library-auto`.

## Do
1. Change: edit `.ai/modules/jellyfin/kod/`, PR, then `ssh pve-op app-diff jellyfin` and `app-deploy jellyfin`, then smoke.

## Don't
- Never mount the film library read-write; never back up the transcoding cache.

## Check
- `python3 scripts/smoke/smoke.py jellyfin`.

## Glossary
- **QSV**: Intel Quick Sync hardware transcoding through the CT's render device.
- **`movies`**: Tailscale node name of the Jellyfin sidecar.
