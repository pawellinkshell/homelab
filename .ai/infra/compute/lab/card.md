---
type: lxc
vmid: 107
node: okf:infra/nodes/lenovo
ip: 192.168.51.24
description: Compute unit CT 107 `lab` on node lenovo (192.168.51.24) - small container for the HTTPS reverse proxy with the homelab CA, no Docker.
domain: foundations
code_refs: [.ai/infra/compute/lab/kod/utworz-ct.sh, .ai/infra/compute/lab/kod/53lab-caddy]
docs: [.ai/infra/compute/lab/kod/README.md, .ai/infra/nodes/lenovo/kod/README.md, .ai/infra/nodes/network/kod/README.md]
generated: {by: claude-code/homelab, at: 2026-12-19T18:48:59Z}
stale_after: "2027-03-04"
---
# Compute `lab`: CT 107

Tier 0 compute unit of [infra](okf:infra) on node [lenovo](okf:infra/nodes/lenovo). Caddy, the CA, ports and SSO live in the service folder [lab](../../../platform/services/lab/agent/card.md); this card holds only the container. Sources in brackets.

## Facts
- LXC 107 `lab` on `pve`: Debian 13 (template `debian-13-standard_13.6-1`), unprivileged, `onboot=1`, 1 core, 512 MiB RAM + 256 MiB swap, rootfs 4 GB on `local-lvm`; no nesting (no Docker). [`.ai/infra/compute/lab/kod/utworz-ct.sh` `pct create`]
- Address `192.168.51.24`, MAC `BC:24:11:6C:07:24` (fixed so the reservation can exist first), router name `lab` (`lab.home`, reservation set). [`.ai/infra/nodes/network/kod/README.md` „Mapa adresów”; `.ai/infra/compute/lab/kod/utworz-ct.sh`]
- Created by `.ai/infra/compute/lab/kod/utworz-ct.sh` (owner, lane 3 via `git archive … | ssh pve-ask`); rerunnable, the CA survives a rerun. [`.ai/infra/compute/lab/kod/README.md`]
- Backup: whole CT in nightly vzdump (`all=1`); the owner keeps a copy of the CA root key in the owner's password vault. Updates: unattended-upgrades security + `53lab-caddy` (`dl.cloudsmith.io`). [`.ai/infra/compute/lab/kod/README.md`]

## Do
1. Container changes: owner over lane 3; config changes go through the service folder's deploy (`ssh pve-op deploy lab`).

## Don't
- Never recreate the CT without restoring `/etc/caddy/ca`: a new root CA means reinstalling it on every device.

## Check
- `ssh pve-op status 107 caddy.service`.
