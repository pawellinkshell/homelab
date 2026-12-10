---
type: Module
description: FileBrowser Quantum in CT 101 (.ai/modules/filebrowser/kod): uploads of films, music and documents; Pocket ID login.
service: filebrowser
domain: personal-data
code_refs: [.ai/modules/filebrowser/kod/**, .ai/cezar/services/filebrowser/events.yaml, .ai/cezar/services/filebrowser/invariants.yaml, .ai/cezar/services/filebrowser/agent.yaml]
docs: [docs/service-addresses.md]
generated: {by: claude-code/homelab, at: 2026-12-10T09:15:00Z}
stale_after: "2027-02-18"
sources:
  - {id: c-image, resource: "https://github.com/pawellinkshell/homelab/blob/main/.ai/modules/filebrowser/kod/docker-compose.yml#L7", x-homelab-sha: "8654d109a857"}
  - {id: c-port, resource: "https://github.com/pawellinkshell/homelab/blob/main/.ai/modules/filebrowser/kod/docker-compose.yml#L19", x-homelab-sha: "33436c4ca97e"}
---
# FileBrowser Quantum (service card)

Moved: module [filebrowser](okf:modules/filebrowser) (HOM-867 T6.14) now holds the contract, events, agent and deploy; this folder stays until T7.

Context „Media” (`media`) of domain personal-data. Shared media facts (memory, uploads, Spotify, beets pipeline) stay in card [media](../../../okf/media.md); this card does not copy them. Generated facts: `generated.md`; rules: `invariants.yaml`; events: `events.yaml`; agent: `agent.yaml`.

## Facts
- CT 101 `/opt/filebrowser`, `http://192.168.51.12:8090`[^c-port] (published on the CT 101 address only, invariant `lan-only-on-ct101`); HTTPS through `https://lab.home:8090`; off home `https://pliki.tail5ef6d5.ts.net`, a node of the shared tailnet stack (`.ai/modules/tailnet/kod`; tailnet only, no Funnel).
- Image pin `gtstef/filebrowser:2.1.0-stable`[^c-image].
- Mounts: `/mnt/crucial/media` (`/srv`), `dokumenty/consume` (`/do-importu`), `dokumenty/do-konwersji`, `dokumenty/do-druku`; cache `/mnt/crucial/cache/filebrowser` (no backup).
- It is the upload door for three events: `media.film.uploaded` ([jellyfin](../jellyfin/card.md)), `media.track.uploaded` ([beets](../beets/card.md)) and `scan.uploaded` ([paperless](../paperless/card.md)).
- OIDC (HOM-231): Pocket ID login only via `https://lab.home:8090`; client in `/opt/filebrowser/.env`, CA via `SSL_CERT_DIR`; password `admin` stays as fallback; group `filebrowser_admin` = admin.
- In pve-op `[apps]` with `manifest.json` (HOM-417, compose only): `ssh pve-op app-deploy filebrowser`. `data/config.yaml` stays by hand (pve-op never writes app data dirs, like `wymiana`); `homelab-ca.crt` must exist in `/opt/filebrowser` before `up`. Renovate PRs only stable tags: it merges non-major image bumps itself and renowacja deploys them with smoke and rollback; majors stay with the owner.
- Backup: `/opt/filebrowser` in vzdump CT 101; media and documents by the nightly-backup PBS jobs (`generated.md`).

## Do
1. Change: PR (class B, merged by `automerge`), then `ssh pve-op app-deploy filebrowser` and `python3 scripts/smoke/smoke.py filebrowser`; `data/config.yaml` is copied by hand.

## Don't
- Never mount more than the media and document folders; never drop the password login.
- Never expose this instance through Funnel (that is [wymiana](../wymiana/card.md)).

## Check
- `curl -s -o /dev/null -w '%{http_code}' http://192.168.51.12:8090/` (200).

## Glossary
- **Source**: a mounted root shown in the UI (`media`, `do-importu`, `do-konwersji`, `do-druku`).
