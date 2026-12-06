---
type: Guide
description: Flow of observability read models, Homepage tiles, Gatus/Home Assistant alerts and automated failure triage across infra, platform and business domains.
domain: platform
code_refs: []
docs: [docs/event-storming.md, docs/agent-handoff.md]
generated: {by: gemini/homelab, at: 2026-12-06T13:18:00Z}
stale_after: "2027-03-06"
---
# Flow: monitoring & alerts (Obserwacja)

Crosses `infra`, `platform` (`glances`, `metryki`, `updates`, `smoke`, `tokens`, `homepage`, `orca`), `papers-and-money`, `personal-data`, `data-continuity`, `home` and `agent-factory`. Part of [flows](okf:platform/flows).

## Facts
- 1. **Exporters & host state:** `glances` (host sensors), `metryki` (CT 101 `/metrics`, `/zdrowie/*`, `:8185` state mirror, WUD), `updates` (`update-report`, `wud-krytyczne`), `smoke` (`smoke.json`, `drift.json`) and `tokens` (`usage.json`) expose read-only state — [glances](okf:platform/services/glances), [metryki](okf:platform/services/metryki), [updates](okf:platform/services/updates), [smoke](okf:platform/services/smoke), [tokens](okf:platform/engine/tokens).
- 2. **Domain read state:** `papers-and-money` (`eb-sync.json`, `spliit.json`, `terminy.json`), `personal-data` (`zdrowie` state) and `data-continuity` (`stan.json`, `poza-domem.json`, `iphone-kopia`) feed tile mirrors — [papers-and-money](okf:domains/papers-and-money), [personal-data](okf:domains/personal-data), [data-continuity](okf:domains/data-continuity).
- 3. **Aggregation & probes:** `homepage` (`hoststats`, `beszel`, `gatus`) on CT 109 renders panels and runs uptime probes — [homepage](okf:platform/services/homepage), [krytyczne](okf:infra/compute/krytyczne).
- 4. **Home Assistant bridge:** `hoststats` serves `monitoring.summary.published` (`/api/terminy/ha`) and Gatus sends `monitoring.probe.failed` webhooks to `homeassistant` — [homeassistant](okf:modules/homeassistant), [home](okf:domains/home).
- 5. **Failure triage:** `scripts/triage/zbierz` collects Gatus, PVE, `pve-op`, `orca`, CI, `metryki` and `glances` signals for Orca `triage` (Linear issue after owner gate) — [orca](okf:platform/engine/orca), [owner-asks](okf:platform/policies/owner-asks), [triage](../../../okf/triage.md).

## Do
- Expose module state for tiles as whitelisted read-only JSON files through [metryki](okf:platform/services/metryki) and [homepage](okf:platform/services/homepage).

## Don't
- Never put secrets or shell commands into tile state files or Homepage configs — [secrets](okf:platform/standards/secrets), [homepage](okf:platform/services/homepage).

## Check
- `python3 scripts/checks/check_okf.py`, `python3 scripts/checks/check_homepage.py`, and `smoke.json` in [smoke](okf:platform/services/smoke).
