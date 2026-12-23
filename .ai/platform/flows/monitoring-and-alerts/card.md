---
type: Guide
description: Flow of observability read models, Homepage tiles, Gatus/Home Assistant alerts and automated failure triage across infra, platform and business domains.
domain: platform
code_refs: []
docs: [.ai/domains/README.md, .ai/platform/standards/handoff/README.md]
generated: {by: gemini/homelab, at: 2026-12-23T16:22:35Z}
stale_after: "2027-03-06"
---
# Flow: monitoring & alerts (Obserwacja)

Crosses `infra`, `platform` (`glances`, `metryki`, `updates`, `smoke`, `tokens`, `homepage`, `orca`), `papers-and-money`, `personal-data`, `data-continuity`, `home` and `agent-factory`. Part of [flows](okf:platform/flows).

## Facts
- 1. **Exporters & host state:** `glances` (host sensors), `metryki` (CT 101 `/metrics`, `/zdrowie/*`, `:8185` state mirror, WUD), `update-report`, `wud-krytyczne`, `smoke` (`smoke.json`, `drift.json`) and `tokens` (`usage.json`) expose read-only state — [glances](okf:platform/services/glances), [metryki](okf:modules/metryki), [update-report](../../services/update-report/agent/card.md), [wud-krytyczne](okf:modules/wud-krytyczne), [smoke](okf:platform/services/smoke), [tokens](okf:platform/engine/tokens).
- 2. **Domain read state:** `papers-and-money` (`eb-sync.json`, `spliit.json`, the published paperless `summary.json`), `personal-data` (`zdrowie` state), `home` (the published pytania `summary.json`) and `data-continuity` (`stan.json`, `poza-domem.json`, `iphone-kopia`) feed tile mirrors — [papers-and-money](okf:domains/papers-and-money), [personal-data](okf:domains/personal-data), [home](okf:domains/home), [data-continuity](okf:domains/data-continuity).
- 3. **Aggregation & probes:** `homepage` (`hoststats`, `beszel`, `gatus`) on CT 109 renders panels and runs uptime probes — [homepage](okf:modules/homepage), [krytyczne](okf:infra/compute/krytyczne).
- 4. **Home Assistant bridge:** `hoststats` serves `monitoring.summary.published` (`/api/terminy/ha`) and Gatus sends `monitoring.probe.failed` webhooks to `homeassistant` — [homeassistant](okf:modules/homeassistant), [home](okf:domains/home).
- 5. **Failure triage:** `.ai/platform/engine/triage/kod/zbierz` collects Gatus, PVE, `pve-op`, `orca`, CI, `metryki` and `glances` signals for Orca `triage` (Linear issue after owner gate) — [orca](okf:platform/engine/orca), [owner-asks](okf:platform/policies/owner-asks), [triage](../../../okf/triage.md).

## Do
- Expose module state for tiles as whitelisted read-only JSON files through [metryki](okf:modules/metryki) and [homepage](okf:modules/homepage).

## Don't
- Never put secrets or shell commands into tile state files or Homepage configs — [secrets](okf:platform/standards/secrets), [homepage](okf:modules/homepage).

## Check
- `python3 .ai/platform/engine/checks/kod/check_okf.py`, `python3 .ai/platform/engine/checks/kod/check_homepage.py`, and `smoke.json` in [smoke](okf:platform/services/smoke).
