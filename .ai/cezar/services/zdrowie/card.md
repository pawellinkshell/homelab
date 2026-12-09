---
type: Module
description: Health data in CT 101 (.ai/modules/zdrowie/kod): Garmin, Withings, Tanita, Apple exports into an append-only raw archive plus rebuildable charts.
service: zdrowie
domain: personal-data
code_refs: [.ai/modules/zdrowie/kod/**, docs/zdrowie.md, .ai/cezar/services/zdrowie/events.yaml, .ai/cezar/services/zdrowie/invariants.yaml, .ai/cezar/services/zdrowie/agent.yaml]
docs: [docs/zdrowie.md, .ai/modules/zdrowie/kod/README.md]
generated: {by: claude-code/homelab, at: 2026-12-09T14:38:41Z}
stale_after: "2027-02-11"
---
# Zdrowie (service card)

Moved: module [zdrowie](okf:modules/zdrowie) (HOM-867 T6.13) now holds the contract, events, agent and deploy; this folder stays until T7.

Context „Zdrowie” (`health`) of domain personal-data. Generated facts: `generated.md`; rules: `invariants.yaml`; events: `events.yaml`; agent: `agent.yaml`. Moved from `.ai/okf/zdrowie.md` (HOM-385).

## Facts
- Owner rule (2026-11-14): no sync between vendor apps (no Withings/Tanita → Garmin upload). Each source is pulled directly. Two layers: (1) append-only raw archive `/mnt/crucial/zdrowie/surowe` (CT 101 path = host path), (2) charts DB `Zdrowie` in InfluxDB, always rebuilt from the archive (`odbuduj`).
- Stack CT 101 `/opt/zdrowie`, in pve-op `[apps]` and automerge `APP_STACKS` with `manifest.json` since HOM-417 (no Renovate automerge; renowacja `RECZNE` since HOM-492 because of the HOM-480 restart loop; first `wdroz.py zdrowie` 2026-11-23). InfluxDB runs as `1000:1000` (image default uid 1500 cannot write `./influxdb`) and stays on 1.x (Renovate `allowedVersions <2`; garmin-grafana and charts speak the 1.x API, 2.x needs a data migration; Renovate #286 to 2.9 was merged by mistake on 2026-11-14 and reverted in #287 before any deploy). `/mnt/crucial` is 777 inside CT 101, so `claude` creates `/mnt/crucial/zdrowie/**` without lane 3. Grafana `192.168.51.12:8150` (LAN address only, invariant `lan-only-on-ct101`), Tailscale `zdrowie` (tailnet only, never Funnel). Containers: influxdb (auth on; users `zdrowie_admin`, `garmin`, read-only `grafana`), grafana, zbieracz (local build), smartscaleconnect (Tanita → CSV only), garmin-fetch-data (`latest@sha256`, only image with the post-July-2026 Garmin login fix; swap to a tag when upstream releases), tailscale.
- `zbieracz` daily 06:30: inbox `/mnt/crucial/zdrowie/do-importu/<zrodlo>/` (files ≥10 min old, `health.export.uploaded`) → `<zrodlo>/eksport/`, Garmin D-3..D-1 JSON + FIT zips, Withings `getmeas` pages (OAuth2, refresh rotates, `lastupdate=0` first), Tanita CSV snapshot on change, then load `Zdrowie`.
- Charts also read exports: My TANITA CSV in `tanita/eksport/` (columns mapped to SmartScaleConnect names, `-` = missing, segmental fields as Polish slugs; snapshot rows win on equal time) and Apple Health `apple/eksport/*.zip|xml`; inside the zip `export.xml` or `eksport.xml` (Polish iPhone, HOM-299), never `export_cda.xml` (measurement `apple`, BP/HR/weight only, tag `zrodlo` = sourceName): the Withings history fallback while its web login/2FA is blocked (2026-11-14). Owner's My TANITA export (304 rows, 10 exact duplicates) imported 2026-11-14 (`tanita/eksport/`, 294 chart points).
- Withings Health Mate export zip (`withings/eksport/*.zip`, HOM-328): `bp.csv`, `weight.csv`, `height.csv`, `other.csv` (ECG QRS/PR/QT/QTc, AFib/valvular result codes, HRV), `aggregates_*.csv` (daily, local midnight) → measurement `withings`, same `typ` names as the API, tag `zrodlo=eksport`. CSV times are local Europe/Warsaw (verified against Apple copies: offset exactly 1 h/2 h). Dedupe: API (tag `urzadzenie`) wins on equal (typ, ts); later import wins (export files sort by the `import_export` stamp; an unstamped hand copy counts as oldest, all sources); Apple records whose sourceName contains „Withings” are dropped when Withings has the same (typ, ts). Not charted: `raw_tracker_*`, `signal.csv` (ECG waveforms), `activities.csv`. First export (`data_JKO_1794856803.zip`, history 2020-02..2026-05) copied 2026-11-16 by hand without the stamp prefix (sha256 checked); the owner uploads via FileBrowser `media` root, the agent moves it (`ssh docker`, copy + sha256 + `rm` from media), or scp to `do-importu/withings/`.
- Archive rules (`archiwum.py`): write via temp + `os.link`, mode 0444, never overwrite/delete; changed content for a day = `.v<UTCSTAMP>` sibling; readers take the newest version.
- State `/mnt/crucial/zdrowie/stan/stan.json` (times, errors, file counts; never health values; `health.measurements.fetched`) → hoststats `/api/zdrowie` → tile „Pobieranie danych zdrowotnych” (page Zdrowie, group „Dane zdrowotne”, HOM-292). `czeka na konfigurację` = owner step missing, not an error.
- Secrets: `/opt/zdrowie/.env`, `/opt/zdrowie/sekrety/` (Withings client id/secret/refresh, Garmin tokens), `/opt/zdrowie/garminconnect-tokens`, `/opt/zdrowie/tanita-konfig/scaleconnect.yaml`. Own Withings app (`user.metrics`, callback `http://localhost:8766/withings-zdrowie`), separate from HOM-267's inventory app (refresh tokens rotate; sharing one app risks mutual invalidation).
- garmin-fetch-data exits when its Garmin login fails (no DNS/internet) and Docker restarts it with a ~50 s backoff, so an outage shows on `pve` as kernel churn on `br-5bd9710f1535` (`zdrowie_default`; one veth recreated every ~50 s, 7 lines each; HOM-480: 235 restarts during the 2026-11-22 link loss, HOM-475). Expected, heals itself once the network returns; count restarts by the startup banner (`docker logs --since <boot> zdrowie-garmin-fetch-data-1 | grep -c "Please consider"`), because `RestartCount` resets when the CT reboots.
- Backup: PBS `host/zdrowie-auto` (surowe only, KEEP_LONG), offsite restic (`optional` in `module.yaml`: only when non-empty), rest in vzdump CT 101; `stan/` and `do-importu/` are not copied (state is rewritten daily; import copies inbox files to `<zrodlo>/eksport/` and leaves the originals in `do-importu/`).

## Do
1. Change collector code → `python3 .ai/modules/zdrowie/kod/zbieracz/test_zbieracz.py`; after merge `ssh pve-op app-deploy zdrowie` (builds `zbieracz` when its code, `Dockerfile` or `requirements.txt` changed).
2. Charts wrong or schema changed → `docker compose run --rm zbieracz odbuduj`.

## Don't
- Never write health values to Linear, the repo, logs or the state file.
- Never delete or rewrite files in `surowe/`; never add an upload/sync to another vendor without a new owner decision.

## Check
- `docker compose run --rm zbieracz stan`; tile „Pobieranie danych zdrowotnych”; `curl -s http://192.168.51.12:8150/api/health`.

## Glossary
- **surowe**: append-only raw archive, one file per source and day (plus `.v<UTCSTAMP>` versions).
- **odbuduj**: rebuild the `Zdrowie` chart DB from the archive; same result as the daily load.
- **eksport**: vendor export files (Tanita CSV, Apple Health zip, Withings zip) that the charts also read.
- **zrodlo**: source name (`garmin`, `withings`, `tanita`, `apple`) in paths and tags.
