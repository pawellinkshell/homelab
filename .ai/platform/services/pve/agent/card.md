---
type: Module
description: Lenovo ThinkPad L480 `pve` (192.168.51.10): Proxmox VE host of VM 100 and CT 101–110; agent for host-level changes.
code_refs: [.ai/platform/services/pve/agent/events.yaml, .ai/platform/services/pve/agent/invariants.yaml, .ai/platform/services/pve/agent/agent.yaml]
docs: [.ai/infra/nodes/lenovo/kod/README.md, .ai/platform/services/pve-op/kod/README.md]
generated: {by: claude-code/homelab, at: 2026-12-29T16:36:57Z}
stale_after: "2027-02-22"
---
# Lenovo `pve` (Proxmox VE host) (host agent card)
Infra node card (tier 0): [infra/nodes/lenovo](../../../../infra/nodes/lenovo/card.md).

Narrow host agent (HOM-516). Rules: `invariants.yaml`; events: `events.yaml`; agent: `agent.yaml`. Services on this host keep their own folders.

## Facts
- Lenovo ThinkPad L480, i7-8550U, 32 GB RAM, SSD 512 GB; Crucial X9 Pro 2 TB USB at `/mnt/crucial` (app data), HDD 750 GB at `/mnt/szybki` (CT 106).
- Network: USB 2.5 GbE adapter `enx6c1ff7d340ad` on `vmbr0`, in the router's 10G port; a silent hang is repaired by [straznik-lacza](../../straznik-lacza/agent/card.md). Since 2026-11-24 the built-in `nic1` (e1000e, 1 G) is cabled to the router too; HOM-478 target: `bond0` active-backup (primary USB, ARP monitor to the router) under `vmbr0`, applied by the owner (`.ai/infra/nodes/lenovo/kod/README.md` „Łącze zapasowe”).
- Guests: VM 100 `homeassistant`, CT 101 `docker`, 102 `adguard`, 103 `claude`, 104 `orca`, 105 `gh-runner`, 106 `nas`, 107 `lab`, 108 `bramka`, 109 `krytyczne`, 110 `langfuse`.
- Host stacks on pve: nightly-backup, nvme-lenovo, straznik-lacza, unattended-upgrades, update-report, glances, vzdump-check, pve-op, claude-gate (each has its own folder).
- Tailscale on the host: subnet router for 192.168.51.0/24 (`--ssh`, `--accept-dns=false`); route approval is owner-only.
- GUI login `root@pam` with TOTP; agents never use it.

## Do
1. Read-only first: `ssh pve-op diag pve config|disk|storage|snapshots`, `ssh pve-op drift`.
2. A change to a host stack goes to that stack's folder; this agent owns only what no stack owns (guest list, disks, network notes in `.ai/infra/nodes/lenovo/kod/README.md`).

## Don't
- Never change `vmbr0`, fstab, storage or guest config directly: owner over lane 3, with a snapshot and a plan in Linear.
- Never reboot the host or stop a guest without an owner decision.

## Check
- `ssh pve-op diag pve disk`, `ssh pve-op drift`, `ssh pve-op recent 20`.

## Glossary
- pve: the Lenovo Proxmox node name.
- gość: a VM or CT on pve.
- /mnt/crucial: USB data disk with app data, copied nightly to PBS.
