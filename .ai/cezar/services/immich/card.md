---
type: Module
description: Immich photo library in CT 101 (.ai/modules/immich/kod): storage, versions, OIDC, read access for agents, duplicates (HOM-9).
service: immich
domain: personal-data
code_refs: [scripts/immich/**, .ai/modules/immich/kod/**, .ai/cezar/services/immich/events.yaml, .ai/cezar/services/immich/invariants.yaml, .ai/cezar/services/immich/agent.yaml]
docs: [docs/immich-duplikaty.md, .ai/modules/immich/kod/README.md, docs/service-addresses.md, docs/lenovo-pve.md, docs/asus-pve-pbs.md]
generated: {by: claude-code/homelab, at: 2026-12-09T13:02:00Z}
stale_after: "2027-02-11"
sources:
  - {id: c-server, resource: "https://github.com/pawellinkshell/homelab/blob/main/.ai/modules/immich/kod/docker-compose.yml#L16", x-homelab-sha: "f22c0c554e7d"}
  - {id: c-ml, resource: "https://github.com/pawellinkshell/homelab/blob/main/.ai/modules/immich/kod/docker-compose.yml#L46", x-homelab-sha: "f9c7c228eda8"}
  - {id: c-mem-server, resource: "https://github.com/pawellinkshell/homelab/blob/main/.ai/modules/immich/kod/docker-compose.yml#L33", x-homelab-sha: "dd4a336f61d3"}
  - {id: c-mem-ml, resource: "https://github.com/pawellinkshell/homelab/blob/main/.ai/modules/immich/kod/docker-compose.yml#L52", x-homelab-sha: "5a4b9f0be8e3"}
  - {id: c-auto, resource: "https://github.com/pawellinkshell/homelab/blob/main/.ai/modules/immich/module.yaml#L9-L11", x-homelab-sha: "d48ee1f85b83"}
---
# Immich (service card)

Moved: module [immich](okf:modules/immich) (HOM-867 T6.2) now holds the contract, events, agent, deploy and procedures; this folder stays until T7.

Context „Media” (`media`) of domain personal-data. Generated facts: `generated.md`; rules: `invariants.yaml`; events: `events.yaml`; agent: `agent.yaml`. Moved from `.ai/okf/immich.md` (HOM-385).

## Facts
- Memory limits (HOM-358, table + incident in `docs/monitoring.md` „Pamięć CT 101”): `immich_server` 2g[^c-mem-server] (peak 1.26 GB), `immich_machine_learning` 1280m[^c-mem-ml] (peak 0.33 GB; models ~1 GB loaded).
- CT 101 `/opt/immich`, `http://192.168.51.12:2283`; pin v3.4.2 in `.ai/modules/immich/kod/docker-compose.yml`[^c-server][^c-ml] (Renovate #470, 2026-11-21). HOM-321: `.ai/modules/immich/kod/manifest.json` + `immich` in pve-op `[apps]` (class C); `app-deploy immich` works only after the owner's one-time `chown 1000:1000 /opt/immich` (+ compose files); `.env` and `postgres/` stay root. Not in renowacja `AUTO`[^c-auto], on purpose (HOM-420, `RECZNE`): Immich migrates Postgres on start and app-rollback restores only compose files, so after an owner-merged Renovate PR the agent runs `pg_dumpall` then `wdroz.py immich`; drift lists the stack until then.
- OIDC (HOM-321, `.ai/modules/immich/kod/README.md`): Pocket ID login only under `https://lab.home:2283` (callbacks `/auth/login`, `/user-settings`); settings + client secret in the Immich DB (admin UI), not `.env`. `immich_server` trusts the homelab CA via `NODE_EXTRA_CA_CERTS=/homelab-ca/homelab-ca.crt` (`./homelab-ca` dir, agent fills it over `ssh docker`). v3.4.1 code: first OIDC login matches by `sub`, then by email (no `email_verified` check) and links automatically; password login is independent. Keep „Auto register” off so an email mismatch fails instead of creating an empty account.
- Power Tools `:8001`: service folder [immich-power-tools](../immich-power-tools/card.md); agents cannot use it.
- Storage: `/mnt/crucial/immich` (container `/data`, set by `UPLOAD_LOCATION` in `.env`, so `generated.md` cannot see it); originals in `library/admin/<year>/<MM>/<DD>/` (697 GB, 163 987 files incl. `.xmp` on 2026-11-14), `encoded-video` 109 GB, `thumbs` 33 GB. `ssh docker` can read it (du/find only).
- Backup: library to PBS group `host/immich-library-auto` after nightly vzdump (card [backup](../../../okf/backup.md)); the rest of `/opt/immich` in vzdump CT 101.
- Immich rejects identical files (same checksum) on upload: no exact copies exist. `+1`/`+2` in a filename = same name on the same day, almost always a different photo. Real duplicates = near-identical images found by the „Duplicate Detection” job (`GET /api/duplicates`).
- Agent read access: the read-only gate in CT 108 serves Immich on `192.168.51.25:8201` (CT 103 and CT 104 with the agent token, writes answered 403, HOM-247); the duplicate report reads its own read-only key file `~/.config/homelab/immich-duplikaty` (`duplicate.read`, `asset.read`, `album.read`, `server.statistics`, HOM-9).
- iPhone backup off-home (HOM-121, verified 2026-11-15): no Tailscale sidecar. Tailscale On Demand (cellular Always, home Wi-Fi Except On) + `pve` subnet route reaches `http://192.168.51.12:2283`; app has „Automatic URL switching” on (home Wi-Fi: local URL, external list: same LAN URL). App „Opcje kopii zapasowej”: photos over cellular ON, videos over cellular OFF (owner choice), album sync OFF. Uploads stuck off-home = check the cellular toggle first.
- Imports still pending: HOM-6, HOM-7, HOM-113. Duplicate cleanup waits for them.
- Events: uploads stay inside Immich (`media.photo.uploaded` proposed); the duplicate report is `media.duplicates.measured`.

## Do
1. Duplicate report: `python3 scripts/immich/duplikaty.py [--json out.json]` (GET only); tests `python3 -m unittest discover -s scripts/immich`.
2. Update the numbers table in `docs/immich-duplikaty.md` after each measurement.
3. Version bump: `ssh pve-op app-diff immich`, then `app-deploy immich`, then `curl` the version below.

## Don't
- Never delete, trash or resolve duplicates as an agent without the owner's decision in HOM-9; never ask for a key with `*.delete`/`*.update` for a report.
- Never read the Immich database directly (`docker exec … psql`) to get around a missing API key.
- Never turn on OIDC „Auto register”.

## Check
- `curl -s http://192.168.51.12:2283/api/server/version` (no auth).

## Glossary
- **Duplicate group**: near-identical assets from „Duplicate Detection”; only the owner resolves them.
- **`+1` file**: same filename on the same day; a different photo, not a duplicate.
- **Power Tools**: separate web app on :8001 that acts with the user's own browser session.
