---
type: Module
description: Security-only unattended-upgrades config for CT 101-110: lists 05:15, install 05:30, no reboot, no removal.
code_refs: [.ai/infra/updates/unattended-upgrades/kod/**, .ai/platform/services/unattended-upgrades/agent/events.yaml, .ai/platform/services/unattended-upgrades/agent/invariants.yaml, .ai/platform/services/unattended-upgrades/agent/agent.yaml]
docs: [.ai/infra/updates/unattended-upgrades/kod/README.md, .ai/platform/standards/updates/kod/README.md]
generated: {by: claude-code/homelab, at: 2026-12-19T18:48:59Z}
stale_after: "2027-02-18"
---
# unattended-upgrades (service card)
Platform service (tier 0); the update rule is standard [updates](../../../standards/updates/card.md).

Context „Aktualizacje” (`updates`) of domain platform. Generated facts: `generated.md`; rules: `invariants.yaml`; events: `events.yaml`; agent: `agent.yaml`.

## Facts
- Host stack: `ssh pve-op deploy unattended-upgrades` pushes 4 files into CTs 101–105 and 107–110 (CT 110 langfuse since HOM-519; CT 106 left out until it exists, the deploy fails on a missing CT, HOM-560) (`generated.md`; HOM-420, night-only for CT 101/102/109); `install.sh` (on pve) installs the package in a new CT.
- `52homelab-unattended-upgrades` clears the origins of `50unattended-upgrades` (`#clear`) and keeps only `${distro_codename}-security`; `Automatic-Reboot "false"`, removal options off.
- Timer drop-ins: lists 05:15 (+10 min), install 05:30 (+15 min), `Persistent=false` (never catches up into the backup window).
- Other CTs get it from their own setup: CT 106 nas, CT 107 lab (`53lab-caddy`), CT 108 bramka, CT 109 Docker origin (`53krytyczne-docker`), CT 201 from `iphone-kopia-noc`.
- Every existing CT is in the manifest, so `pve-op drift` sees a config gap (HOM-420); pve-op allows at most `MAX_TARGETS` 10 targets. Renowacja deploys the component after a merge (set `KOMPONENTY` in `.ai/platform/services/smoke/kod/renowacja.py`).
- Result visible in tile „Systemy” via [update-report](../../update-report/agent/card.md) („🔄 restart kontenera zalecany” on `/run/reboot-required`).

## Do
1. Deploy only at night 23:00–06:00 outside 01:55–05:00 (targets include CT 101 and 102).
2. New CT: add its id to the manifest `targets` and to pve-op policy, run `install.sh`.

## Don't
- Never add non-security origins here; never enable reboot or removal.

## Check
- `ssh pve-op deploy-diff unattended-upgrades` is empty; `python3 .ai/platform/services/smoke/kod/smoke.py unattended-upgrades`; tile „Systemy” shows the last run per CT.

## Glossary
- **security origin**: Debian `<codename>-security` archive, the only one upgraded unattended.
