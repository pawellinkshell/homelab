---
type: Module
description: Navidrome music server in CT 101 (.ai/modules/navidrome/kod): read-only library, hourly scan, Tailscale `music`.
service: navidrome
domain: personal-data
code_refs: [.ai/modules/navidrome/kod/**, .ai/cezar/services/navidrome/events.yaml, .ai/cezar/services/navidrome/invariants.yaml, .ai/cezar/services/navidrome/agent.yaml]
docs: [.ai/modules/navidrome/kod/README.md, docs/service-addresses.md]
generated: {by: claude-code/homelab, at: 2026-12-10T11:00:00Z}
stale_after: "2027-02-18"
sources:
  - {id: c-image, resource: "https://github.com/pawellinkshell/homelab/blob/main/.ai/modules/navidrome/kod/docker-compose.yml#L22", x-homelab-sha: "5240f0e78dee"}
  - {id: c-port, resource: "https://github.com/pawellinkshell/homelab/blob/main/.ai/modules/navidrome/kod/docker-compose.yml#L25", x-homelab-sha: "34c33fc3a1f5"}
  - {id: c-scan, resource: "https://github.com/pawellinkshell/homelab/blob/main/.ai/modules/navidrome/kod/docker-compose.yml#L28", x-homelab-sha: "34f1596b3c7c"}
---
# Navidrome (service card)

Moved: module [navidrome](okf:modules/navidrome) (HOM-867 T6.11) now holds the contract, events, agent and deploy; this folder stays until T7.

Context „Media” (`media`) of domain personal-data. Shared media facts (memory, uploads, Spotify, beets pipeline) stay in card [media](../../../okf/media.md); this card does not copy them. Generated facts: `generated.md`; rules: `invariants.yaml`; events: `events.yaml`; agent: `agent.yaml`.

## Facts
- CT 101 `/opt/navidrome`, `http://192.168.51.12:4533`[^c-port] (LAN address only, invariant `lan-only-on-ct101`); off home through the Tailscale sidecar `music`.
- Music `/mnt/crucial/media/muzyka` mounted read-only; [beets](../beets/card.md) writes it (`media.track.imported`).
- Image pin `deluan/navidrome:0.65.0`[^c-image].
- Rescans hourly (`ND_SCANSCHEDULE=1h`[^c-scan], invariant `hourly-scan`) and purges missing files; Last.fm integration (README).
- Manifest + pve-op `[apps]`; Renovate merges non-major image bumps and renowacja deploys them (HOM-213).
- Backup: `/opt/navidrome` in vzdump CT 101; music in PBS `host/media-library-auto`.

## Do
1. Change: edit `.ai/modules/navidrome/kod/`, PR, then `ssh pve-op app-diff navidrome` and `app-deploy navidrome`, then smoke.

## Don't
- Never mount the music library read-write; never write music straight into `muzyka/`.

## Check
- `python3 scripts/smoke/smoke.py navidrome`.

## Glossary
- **Scan**: Navidrome's library re-read; new files appear only after it.
- **`music`**: Tailscale node name of the Navidrome sidecar.
