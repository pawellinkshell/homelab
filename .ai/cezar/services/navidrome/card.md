---
type: Module
description: Navidrome music server in CT 101 (deploy/navidrome): read-only library, hourly scan, Tailscale `music`.
service: navidrome
domain: personal-data
code_refs: [deploy/navidrome/**, .ai/cezar/services/navidrome/events.yaml, .ai/cezar/services/navidrome/invariants.yaml, .ai/cezar/services/navidrome/agent.yaml]
docs: [deploy/navidrome/README.md, docs/service-addresses.md]
generated: {by: claude-code/homelab, at: 2026-11-23T00:00:00Z}
stale_after: 2027-02-18T00:00:00Z
---
# Navidrome (service card)

Context „Media” (`media`) of domain personal-data. Shared media facts (memory, uploads, Spotify, beets pipeline) stay in card [media](../../../okf/media.md); this card does not copy them. Generated facts: `generated.md`; rules: `invariants.yaml`; events: `events.yaml`; agent: `agent.yaml`.

## Facts
- CT 101 `/opt/navidrome`, `http://192.168.51.12:4533` (LAN address only, invariant `lan-only-on-ct101`); off home through the Tailscale sidecar `music`.
- Music `/mnt/crucial/media/muzyka` mounted read-only; [beets](../beets/card.md) writes it (`media.track.imported`).
- Rescans hourly (`ND_SCANSCHEDULE=1h`, invariant `hourly-scan`) and purges missing files; Last.fm integration (README).
- Manifest + pve-op `[apps]`; Renovate merges non-major image bumps and renowacja deploys them (HOM-213).
- Backup: `/opt/navidrome` in vzdump CT 101; music in PBS `host/media-library-auto`.

## Do
1. Change: edit `deploy/navidrome/`, PR, then `ssh pve-op app-diff navidrome` and `app-deploy navidrome`, then smoke.

## Don't
- Never mount the music library read-write; never write music straight into `muzyka/`.

## Check
- `python3 scripts/smoke/smoke.py navidrome`.

## Glossary
- **Scan**: Navidrome's library re-read; new files appear only after it.
- **`music`**: Tailscale node name of the Navidrome sidecar.
