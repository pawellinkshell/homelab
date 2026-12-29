---
type: Module
description: Module zdrowie - the health data stack in CT 101, context health of personal-data; Garmin, Withings, Tanita and export files in an append-only raw archive, charts in InfluxDB and Grafana rebuilt from it, deployed by hand after a merge.
code_refs: [.ai/modules/zdrowie/kod/**]
docs: [.ai/modules/zdrowie/kod/README.md, .ai/platform/services/vaultwarden/kod/README.md, .ai/platform/standards/updates/kod/README.md]
generated: {by: claude-code/homelab, at: 2026-12-29T18:34:45Z}
stale_after: "2027-03-04"
---
# Module: zdrowie

Tier 2 module of domain [personal-data](okf:domains/personal-data) (context `health`): the owner's measurement archive and its charts. Host: CT 101 `docker` ([compute](okf:infra/compute/docker)). Computed facts: [generated.md](@/generated.md); agent: [AGENT.md](@/agent/AGENT.md); events: [events.yaml](@/agent/events.yaml); deploy: [DEPLOY.md](@/deploy/DEPLOY.md); procedures: [import-export](@/skills/import-export/SKILL.md), [rebuild-charts](@/skills/rebuild-charts/SKILL.md), [vendor-login](@/skills/vendor-login/SKILL.md). Sources in brackets.

## Facts
- Owner rule (2026-11-14): no sync between vendor apps; each source is pulled directly. Two layers: the append-only raw archive `/mnt/crucial/zdrowie/surowe` (`/archiwum` in the container) and the charts database `Zdrowie` in InfluxDB, built only from the archive. [`.ai/modules/zdrowie/kod/README.md`; `.ai/modules/zdrowie/kod/zbieracz/wykresy.py`]
- Stack in `/opt/zdrowie`, six containers: `influxdb` (1.x only, auth on, runs as `1000:1000`), `grafana` (LAN address only, :8150), `zbieracz` (local image), `smartscaleconnect` (Tanita to a local CSV), `garmin-fetch-data` (its own Garmin login and database `GarminStats`; `latest` pinned by digest until upstream tags a release with the login fix), `tailscale` (node `zdrowie`, tailnet only, no Funnel). [`.ai/modules/zdrowie/kod/docker-compose.yml`; `.ai/modules/zdrowie/kod/ts-config/serve.json`; [generated.md](@/generated.md)]
- `zbieracz` runs daily at 06:30 (at start too, when the last attempt is older than 26 h): inbox `/mnt/crucial/zdrowie/do-importu/<zrodlo>/` (files at least 10 min old; they stay in the inbox) into `<zrodlo>/eksport/`, then Garmin (days D-3..D-1 and activity zips), Withings `getmeas` pages (whole history on the first run) and a Tanita CSV snapshot on change, then the chart load. [`.ai/modules/zdrowie/kod/zbieracz/zbieracz.py`]
- Archive rules: written once (temp file and hard link, mode 0444), never overwritten or deleted; changed content of a day becomes a `.v<UTCSTAMP>` sibling and readers take the newest. [`.ai/modules/zdrowie/kod/zbieracz/archiwum.py`]
- Export files are charted too: Tanita CSV in `tanita/eksport/` (a snapshot row wins on equal time), the Withings app zip in `withings/eksport/` (the API wins on equal type and time, a later import wins, an unstamped hand copy counts as oldest) and an Apple Health zip or XML in `apple/eksport/` (`export.xml` or `eksport.xml`; its Withings copies are dropped when Withings has the same type and time). Imported by hand: the owner's My TANITA export on 2026-11-14 (304 rows, 10 exact duplicates, 294 chart points) and the first Withings export (`data_<id>_<timestamp>.zip`) (history 2020-02..2026-05) on 2026-11-16, copied without the stamp prefix (sha256 checked). [`.ai/modules/zdrowie/kod/zbieracz/wykresy.py`]
- State `/mnt/crucial/zdrowie/stan/stan.json` (times, errors, file counts, chart point count; no measurement values) is the module's own record; the start panel reads only the published `/opt/pub/zdrowie/summary.json` (tile „Stan modułów” and the Zdrowie menu badge, HOM-2122); `czeka na konfigurację` means a missing owner step. Input event `health.export.uploaded`, output `health.measurements.fetched`. [`zbieracz.py`; the start panel's services.yaml; [events.yaml](@/agent/events.yaml)]
- Published summary (HOM-1992): after every pull and at start `zbieracz` replaces `/opt/pub/zdrowie/summary.json` (temp file and rename; its only mount under `/opt/pub`) with the state of each source and of the charts; `generated_at` is the oldest last success, an unconfigured source does not count, `error` names the failed ones. No measurement, stored message or point count goes in. The tile „Stan modułów” draws it, and it is the start panel's only source (HOM-2122: the older tile widget is gone; `stan.json` stays as the module's own record). [`.ai/modules/zdrowie/kod/zbieracz/zbieracz.py`; `module.yaml` `publish`, `tile`]
- Secrets, names only: `/opt/zdrowie/.env`, `/opt/zdrowie/sekrety/` (Withings app and refresh token, Garmin tokens), `/opt/zdrowie/garminconnect-tokens`, `/opt/zdrowie/tanita-konfig/scaleconnect.yaml`. The Withings app is the stack's own (scope `user.metrics`): the refresh token rotates on use, so it is not shared. Standard: [secrets](okf:platform/standards/secrets). [`.ai/platform/services/vaultwarden/kod/README.md`; `.ai/modules/zdrowie/kod/README.md`]
- Backup: `surowe/` to PBS `host/zdrowie-auto` (daily 14, weekly 8, monthly 12) and to the offsite restic when not empty; `/opt/zdrowie` in vzdump of CT 101; `stan/` and `do-importu/` have no nightly copy. Standard: [backup](okf:platform/standards/backup). [`.ai/platform/services/nightly-backup/kod/immich-pbs-backup`; `.ai/platform/services/nightly-backup/kod/kopia-poza-domem`; [generated.md](@/generated.md)]
- Monitoring: smoke `zdrowie` checks the containers only; the browser test opens Grafana through the gate. [`.ai/platform/services/smoke/kod/smoke.py`; `.ai/platform/services/smoke/kod/e2e.py`]
- Updates: manual. Renovate opens PRs, merge-guard merges, the agent deploys by hand: Grafana migrates its database on a version change and app-rollback restores only the compose files; renowacja leaves the stack alone (`RECZNE`). WUD skips the local `zbieracz` image. [`renovate.json` `packageRules`; `.ai/platform/services/smoke/kod/renowacja.py`; `.ai/modules/zdrowie/kod/README.md`; compose `labels`]

## Glossary
- surowe: the append-only raw archive, one file per source and day.
- eksport: vendor export files kept under `<zrodlo>/eksport/` and read by the charts.
- zrodlo: source name (`garmin`, `withings`, `tanita`, `apple`) in paths.
- odbuduj: drop and rebuild the `Zdrowie` database from the archive.

## Do
- Change the stack in `.ai/modules/zdrowie/kod/`, then deploy per [DEPLOY.md](@/deploy/DEPLOY.md).

## Don't
- Never write measurement values or personal data to Linear, the repo, logs, the state file or `summary.json`.
- Never delete or rewrite files in `surowe/`; never add an upload or sync to a vendor without a new owner decision.

## Check
- `docker compose run --rm zbieracz stan` in `/opt/zdrowie`; `curl -s http://192.168.51.12:8150/api/health`.
