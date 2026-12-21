---
type: Guide
description: Root of cross-module and cross-tier flows in the platform tier - routes end-to-end homelab processes to the owning module, domain, platform and infra cards without copying facts.
domain: platform
code_refs: []
docs: [.ai/domains/README.md, .ai/platform/standards/handoff/README.md]
generated: {by: gemini/homelab, at: 2026-12-20T23:57:45Z}
stale_after: "2027-03-06"
---
# Flows (cross-module and cross-tier)

Part of [platform](okf:platform) (tier 0), id `okf:platform/flows`. Each flow card chains steps across domains and tiers (`okf:platform`, `okf:domains`, `okf:modules`, `okf:infra`) and points to the owning cards without duplicating hosts, ports, schedules or limits. Derived from domain `wiring.yaml` (`flow_candidates`), `.ai/domains/README.md` („Poziom procesów”), and platform service events.

## Facts
- [issue-to-session](@/issue-to-session/card.md): Linear HOM issue → `macierz`/`nadzorca` → `handoff` → agent session (CT 103 / CT 104) → PR or owner ask.
- [pr-to-deploy](@/pr-to-deploy/card.md): PR → CI (`gh-runner`) & `run_checks.py` → `merge-guard` (`pr-review`, `agent-eval-rfc`) → merge → `renowacja`/`wdroz.py` → `pve-op` → `smoke` / rollback.
- [image-updates](@/image-updates/card.md): Renovate / WUD / OS updates → Jev release-notes gate → CI → merge → `wdroz.py` / `smoke` → update tiles.
- [nightly-backup](@/nightly-backup/card.md): ASUS WoL + strip → `vaultwarden`/`zrzuty-baz` + `vzdump` + `pxar` + `iphone-kopia` → ASUS off → separate offsite timer → `vzdump-check` + ledger/Linear.
- [paper-to-money](@/paper-to-money/card.md): `poczta` + scans (`filebrowser`) → `paperless` (OCR, deadlines, receipts) → `firefly` ↔ `spliit` → tiles, HA, backup export.
- [voice-to-dictionary](@/voice-to-dictionary/card.md): `homeassistant` Assist → `pytania` Claude takeover → Monday `glos` dictionary PR → `pr-to-deploy` → `app-deploy glos`.
- [monitoring-and-alerts](@/monitoring-and-alerts/card.md): `glances`, `metryki`, `updates`, `smoke`, module states → `homepage` (`hoststats`, `gatus`, `beszel`) → `homeassistant` alerts & `triage`.

## Do
- Read the matching flow card first when work crosses modules or tiers, then follow each step's linked card for operational detail.
- Update a flow card only when step routing, triggers or cross-domain edges change; keep host, port and limit changes in the owning card.

## Don't
- Never copy facts owned by module, platform or infra cards into flow cards.
- Never move intra-domain event wiring here: that stays in the parent domain's `wiring.yaml`.

## Check
- `python3 .ai/platform/engine/checks/kod/check_okf.py` lists `platform/flows` and `platform/flows/<flow>`.
