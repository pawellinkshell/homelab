---
type: Guide
description: Domain card of personal-data (Dane osobiste) - contexts health and media, the upload and import flows, the planned modules and which card to read today.
domain: personal-data
code_refs: []
docs: [docs/event-storming.md]
generated: {by: claude-code/homelab, at: 2026-12-04T22:20:00Z}
stale_after: "2027-03-04"
---
# Domain: personal-data

Tier 1 domain of the modular monolith (format: [okf-format](../../okf-format.md) „Local extensions”), generic type: mostly ready-made apps; we keep the raw data and rebuildable views. The event-storming source stays `.ai/cezar/domains/personal-data.yaml` until T7 (HOM-867). Which side produces and consumes which event: [wiring.yaml](wiring.yaml). Sources in brackets.

## Facts
- Contexts: [`.ai/cezar/domains/personal-data.yaml` `contexts`]
  - `health` (Zdrowie): the Garmin, Withings and Tanita archive (stack zdrowie); aggregate Surowy pomiar.
  - `media` (Zdjęcia i media): Immich, Jellyfin and the media stack (navidrome, beets, filebrowser, wymiana); aggregates Zdjęcie, Utwór.
- All stacks of the domain run in CT 101 ([compute](okf:infra/compute/docker)). [`deploy/<service>/manifest.json` `ct`]
- Flows: an upload through FileBrowser lands in a folder that the consuming app scans (films → Jellyfin; music → beets tags and moves it → Navidrome); a health export dropped by the owner is fetched by zdrowie into the raw archive at 06:30. [`.ai/cezar/services/{filebrowser,beets,jellyfin,navidrome,zdrowie}/events.yaml`; [wiring.yaml](wiring.yaml)]
- Pivotal events: none in the domain file (`pivotal_events: []`). Events with a carrier today: `media.film.uploaded`, `media.track.uploaded`, `media.track.imported`, `media.duplicates.measured`, `health.measurements.fetched`; proposed: `media.photo.uploaded`. [same files, `.ai/cezar/services/immich/events.yaml`]
- Upstream: vendor apps (ACL; no sync between vendors). Downstream: data continuity (conformist: the backups follow the data layout). [`.ai/cezar/domains/personal-data.yaml`]
- Modules (tier 2): [immich](okf:modules/immich) (context `media`, T6.2), [immich-power-tools](okf:modules/immich-power-tools) (context `media`, T6.5), [jellyfin](okf:modules/jellyfin) (context `media`, T6.9), [navidrome](okf:modules/navidrome) (context `media`, T6.11), [beets](okf:modules/beets) (context `media`, T6.12), [zdrowie](okf:modules/zdrowie) (context `health`, T6.13), [filebrowser](okf:modules/filebrowser) (context `media`, T6.14). Planned from the domain's `services:` list: `wymiana` (T6.x); until then their knowledge sits in the Cezar service folders `.ai/cezar/services/<service>/`.
- Read today: the module cards for Immich, Immich Power Tools, Jellyfin, Navidrome, beets, zdrowie and FileBrowser; [media](../../okf/media.md) (shared media facts: memory, uploads, beets pipeline); the service folder card of any other stack the task touches.

## Glossary
- surowy pomiar: a vendor measurement kept append-only; charts are rebuilt from it.
- grupa duplikatów: Immich photos judged the same; the owner resolves, agents only measure.
- utwór: a music file in the media library, tagged before import.
- Source: `.ai/cezar/domains/personal-data.yaml` `glossary`.

## Do
- A task in this domain: read this card, then the card of the stack it touches; cross-module effects go through events in [wiring.yaml](wiring.yaml).

## Don't
- Never resolve Immich duplicates as an agent; only measure them (glossary, grupa duplikatów).
- Never rewrite or delete raw health measurements; rebuild charts from them.
- Never let a future module name another module; name the event (Invariant 1).

## Check
- `python3 scripts/checks/check_okf.py` (tier rules and wiring).
