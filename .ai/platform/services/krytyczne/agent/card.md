---
type: Module
description: CT 109 krytyczne: Docker host for the panel, login, vault and WUD, independent of CT 101 (HOM-359).
code_refs: [.ai/infra/compute/krytyczne/kod/**, .ai/platform/services/krytyczne/agent/events.yaml, .ai/platform/services/krytyczne/agent/invariants.yaml, .ai/platform/services/krytyczne/agent/agent.yaml]
docs: [.ai/infra/compute/krytyczne/kod/README.md]
generated: {by: claude-code/homelab, at: 2027-01-01T02:54:18Z}
stale_after: "2027-02-18"
---
# CT 109 krytyczne (service card)
Infra compute card (tier 0): [infra/compute/krytyczne](../../../../infra/compute/krytyczne/card.md).

Host, not an app: created once by `utworz-ct.sh`. Generated facts: `generated.md`; rules: `invariants.yaml`; events: `events.yaml`; agent: `agent.yaml`.

## Facts
- CT 109 `krytyczne`, Debian 13 unprivileged (`nesting=1`, `keyctl=1`, `onboot=1`), 2 cores, 2 GiB + 512 MiB swap, 16 GB `local-lvm`; `192.168.51.26`, `krytyczne.home` (router reservation).
- Docker Engine from docker.com, container logs 10 MB × 3, `live-restore`; agent account `claude` (group `docker`) only from `192.168.51.15`, key `claude@ct103-docker-ct109` (`ct/claude.pub`, also pushed to CT 110 by `langfuse/kod/utworz-ct.sh`; HOM-1911): `ssh krytyczne` in CT 103.
- Runs [homepage](okf:modules/homepage), [pocket-id](okf:modules/pocket-id), [wud-krytyczne](okf:modules/wud-krytyczne) (pve-op `app-deploy`, manifests `"ct": "109"`) and [vaultwarden](../../vaultwarden/agent/card.md) (by hand).
- Backup: nightly vzdump (`all=1`). Updates: unattended-upgrades security + Docker origin (`53krytyczne-docker`), images via Renovate, versions via WUD CT 109.
- Panel: tile „Usługi krytyczne (CT 109)” (group „Hosty”), row „CT 109” in „Systemy” (`LXC_TILES` `ct109`).
- Guest setup is `utworz-ct.sh`; its two firewall units are the pve-op component `krytyczne` (night only, HOM-2248); smoke stack `krytyczne` checks `docker.service`; rollback: README „Wycofanie”.

## Do
1. First install only: `utworz-ct.sh` via lane 3 (owner approves), README „Instalacja”.
2. New stack here: manifest `"ct": "109"`, `ssh pve-op mkdir-app 109 <stack>`, `mem_limit` on every container (2 GiB total).

## Don't
- Never rerun `utworz-ct.sh` on the existing CT; never move CT 101 data-heavy apps here.

## Check
- `ssh pve-op status 109`; `ssh krytyczne 'docker ps --format "{{.Names}} {{.Status}}"'`.

## Glossary
- **krytyczne**: services that must survive a CT 101 failure (panel, toggles, vault, login).
