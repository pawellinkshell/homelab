---
type: Module
description: update-report on pve (and by hand on ASUS): pending host/CT packages, kernels, AdGuard/HAOS versions, agent lane counters for hoststats.
code_refs: [.ai/infra/updates/update-report/kod/**, .ai/platform/services/update-report/agent/events.yaml, .ai/platform/services/update-report/agent/invariants.yaml, .ai/platform/services/update-report/agent/agent.yaml]
docs: [.ai/infra/updates/update-report/kod/README.md]
generated: {by: claude-code/homelab, at: 2027-01-01T10:22:27Z}
stale_after: "2027-02-18"
---
# update-report (service card)
Platform service (tier 0); the update rule is standard [updates](../../../standards/updates/card.md).

Context „Aktualizacje” (`updates`) of domain platform. Generated facts: `generated.md`; rules: `invariants.yaml`; events: `events.yaml`; agent: `agent.yaml`.

## Facts
- `/usr/local/sbin/update-report` on `pve`, `update-report.timer` 3 min after boot (`OnBootSec=3min`), then hourly (`OnUnitActiveSec=1h`); ASUS `pbs` copy installed by hand (host awake only at night): refresh it in the first night window after a merge that changes the script or its units, and when the „Systemy” ASUS row shows „raport nie dotarł mimo włączonego ASUS-a” (ASUS awake >2 h without a report, counted from the wake or the report, HOM-1184; steps in the README „Kopia na ASUS-ie”).
- Never installs anything: refreshes apt lists older than 12 h, then reads `apt list --upgradable`, `dpkg-query`, running vs newest kernel, CT packages and the last `unattended-upgrades` run via `pct exec`, AdGuard (`pct exec 102`) and the OS of every running VM (`qm list`, `qm agent <vmid>`; report key `vm.<vmid>`, no module names, HOM-2239; hoststats knows that 100 is HAOS and still reads the old key `homeassistant`).
- It reports, the owner updates: PVE and PBS hosts in a manual window Saturday 10:00 (ASUS first, Lenovo reboot last, only on a new kernel); HA OS (VM 100) and AdGuard (CT 102) use their own updaters. Renowacja deploys the component after a merge (set `KOMPONENTY` in `.ai/platform/services/smoke/kod/renowacja.py`).
- Agent block: 7-day counters of lanes 1–3 from `/var/log/pve-op.jsonl` and `/var/lib/claude-gate/decisions.jsonl` (no command text) → tile „Czynności agentów”.
- POSTs JSON to hoststats `http://192.168.51.26:8080/api/report/<hostname>` ([homepage](okf:modules/homepage)); `pve` accepted only from `.10`, `pbs` only from `.14`.

## Do
1. Change: edit, `python3 .ai/infra/updates/update-report/kod/test_update_report.py`, PR, `ssh pve-op deploy update-report`; ASUS copy by the owner in a window.

## Don't
- Never make it install, upgrade or reboot; never read `/var/lib/pve-manager/pkgupdates` (stale on ASUS).

## Check
- Tile „Systemy” (Kopie i aktualizacje) shows a fresh `pve` row; `ssh pve-op logs update-report.service`; `python3 .ai/platform/services/smoke/kod/smoke.py update-report`.

## Glossary
- **raport**: one JSON report per host for the update tiles.
