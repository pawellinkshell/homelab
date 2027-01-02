---
type: Module
description: pve-op service card (.ai/platform/services/pve-op/kod on pve): deploy and host-operation events, rules and agent profile; facts stay in OKF card host-access.
code_refs: [.ai/platform/services/pve-op/agent/events.yaml, .ai/platform/services/pve-op/agent/invariants.yaml, .ai/platform/services/pve-op/agent/agent.yaml]
docs: [.ai/platform/services/pve-op/kod/README.md, .ai/platform/engine/claude-gate/kod/README.md]
generated: {by: claude-code/homelab, at: 2027-01-01T23:09:03Z}
stale_after: "2027-02-18"
---
# pve-op (service card)
Infra compute card (tier 0): [infra/compute/pve-control](../../../../infra/compute/pve-control/card.md).

Contexts „Wdrożenia” (`deployments`) and „Dostęp do hostów” (`host-access`) of domain platform. Host stack on `pve` (no containers, no `manifest.json`: `ssh pve-op self-update` installs it). Rules: `invariants.yaml`; events: `events.yaml`; agent: `agent.yaml`.

## Facts
- Ops, lanes, limits and self-update live in card [host-access](../../../../okf/host-access.md); this card does not copy them.
- Every call is one JSON line in `/var/log/pve-op.jsonl` (decision, op, args, rc, msg; over SSH also `client` = key name or null, and `would_deny` in isolation trial mode, HOM-2011). CT 103 `zdarzenia-hostow` reads it via `ssh pve-op recent 999` and imports executed deploy, app-deploy, app-rollback, deploy-rollback (HOM-581) and self-update as ledger types `DEPLOY_STARTED`, `DEPLOYED`, `DEPLOY_FAILED`, `ROLLED_BACK` (old names; mapping HOM-442). Denied, shadow and nothing-to-do calls are not imported, nor are `one-off` and `one-off-rollback` (HOM-2249). Decision `denied` (rc 2/3/4) means pve-op refused before running anything; once files are installed or a command ran, a failure with any rc (also 3 from `systemctl is-active`) is `executed`, so it becomes `DEPLOY_FAILED`.
- Pivotal event „Zmiana wdrożona” = `deployments.change.deployed` (ledger `DEPLOYED`).
- Smoke after a deploy (stack or component) is run by `.ai/platform/services/smoke/kod/wdroz.py` in CT 103, not by pve-op; wdroz.py writes it to the ledger as `deployments.smoke.finished` (HOM-581).
- `deploy` writes `files.json` next to its backup (HOM-581); `deploy-rollback <component>` (lane 2) undoes only the newest deploy, ≤24 h, files unchanged since, new units disabled first. Deploys before HOM-581 have no record: manual restore.
- `ROOT_FILES` in `pve-op` binds the class C units of merge-guard and the CT 101/109 firewall, and `/etc/pve/firewall/103.fw`, to one component each (HOM-2248): no other manifest can install them or a drop-in of them. A drop-in for many units (`a-.service.d/`, `service.d/`) is refused for every component; `/usr/local/lib/` takes only the directories in `LIB_DIRS` (a new one is a class C change). The list guards the files, it is no sandbox: a deployed program still runs as root.
- Daily counter and Homepage view: `/var/lib/pve-op/state.json`, `/var/lib/pve-op-status/summary.json` (served by claude-gate).

## Do
1. Read card [host-access](../../../../okf/host-access.md) before a change in `.ai/platform/services/pve-op/kod/`; after the owner merge: `self-update-diff`, `self-update`.
2. A new op that changes a host: decide whether `zdarzenia-hostow` should import it and add the event here.

## Don't
- Never list an event without `status: proposed` unless code writes its carrier.
- Never deploy past pve-op (no `ssh docker` copies when the daily limit is used up).

## Check
- `python3 .ai/platform/services/pve-op/kod/test_pve_op.py`; `.ai/platform/engine/ledger/kod/zdarzenie historia <stack>`.

## Glossary
- op: one pve-op operation; read ops are free, changing ops count toward the daily limit.
- komponent / stos: a host component (`deploy <c>`, files per manifest) / an app stack in a CT (`app-deploy <s>`).
- wycofanie: rollback to the copy in `/var/lib/pve-op/backup/` after a failed deploy.
