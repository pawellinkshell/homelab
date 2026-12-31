---
type: Guide
description: Root card of tier 0 `.ai/infra/` - topology, network, power and the LXC-vs-VM rule; routes to the node cards (nodes/) and the compute cards (compute/).
domain: platform
code_refs: []
docs: [.ai/infra/README.md, .ai/infra/nodes/lenovo/kod/README.md, .ai/infra/nodes/network/kod/README.md, .ai/infra/nodes/asus/kod/README.md]
generated: {by: claude-code/homelab, at: 2026-12-30T23:12:00Z}
stale_after: "2027-03-04"
---
# infra: hosts, network and compute units (tier 0)

Root card (id `infra`, epic HOM-867). Tier 0 holds no apps: a module names its host only through `"ct"` in `deploy/<x>/manifest.json` → `compute/<id>` with that `vmid`, and `.ai/platform/engine/okf/kod/service_facts.py` writes the „Runtime” section of the module's `generated.md`. Card format and the compute contract: `.ai/okf-format.md` „Local extensions”. Sources in brackets.

## Topology
- Two physical Proxmox nodes on one LAN behind one router: [lenovo](okf:infra/nodes/lenovo) (`pve`, `192.168.51.10`, always on, all running guests) and [asus](okf:infra/nodes/asus) (`pbs`, `192.168.51.14`, PVE + PBS, on only for the nightly backup ~01:00–04:47). [`.ai/infra/README.md`; `.ai/infra/nodes/lenovo/kod/README.md`]
- Network, DNS and remote access: node [network](okf:infra/nodes/network) (router `192.168.51.1`, LAN `192.168.51.0/24`, AdGuard `.13` + router fallback, Tailscale subnet router on `pve`). Address map: card [network-ip](../okf/network-ip.md).
- Network disk: node [nas](okf:infra/nodes/nas) (HDD on `pve` + CT 106).
- Control plane (PVE, PBS, root lanes pve-op and claude-gate): [pve-control](okf:infra/compute/pve-control) (`type: host`, no `vmid`).
- Docker socket stacks of the platform, one per Docker CT, inside the CT and not guests: [gniazdo-101](okf:infra/compute/gniazdo-101), [gniazdo-109](okf:infra/compute/gniazdo-109), [gniazdo-110](okf:infra/compute/gniazdo-110) (HOM-2144).

## Compute units (guests)
| Card | Unit | IP |
|---|---|---|
| [homeassistant](okf:infra/compute/homeassistant) | VM 100 | `192.168.51.11` |
| [docker](okf:infra/compute/docker) | LXC 101 | `192.168.51.12` |
| [adguard](okf:infra/compute/adguard) | LXC 102 | `192.168.51.13` |
| [claude](okf:infra/compute/claude) | LXC 103 | `192.168.51.15` |
| [orca](okf:infra/compute/orca) | LXC 104 | `192.168.51.16` |
| [gh-runner](okf:infra/compute/gh-runner) | LXC 105 | `192.168.51.17` |
| [nas](okf:infra/compute/nas) | LXC 106 (facts on node [nas](okf:infra/nodes/nas)) | `192.168.51.23` |
| [lab](okf:infra/compute/lab) | LXC 107 | `192.168.51.24` |
| [bramka](okf:infra/compute/bramka) | LXC 108 | `192.168.51.25` |
| [krytyczne](okf:infra/compute/krytyczne) | LXC 109 | `192.168.51.26` |
| [langfuse](okf:infra/compute/langfuse) | LXC 110 | `192.168.51.27` |
| [iphone-kopia](okf:infra/compute/iphone-kopia) | LXC 201 on `pbs` | `192.168.51.18` |

Every guest of `.ai/infra/nodes/lenovo/kod/README.md` „Maszyny i aplikacje” and `.ai/infra/nodes/network/kod/README.md` „Mapa adresów” has a card (HOM-908). [`.ai/infra/nodes/lenovo/kod/README.md`; `.ai/infra/nodes/network/kod/README.md`]

## Power
- Lenovo always on its charger, battery limited to 60 %; it powers the ASUS on by WoL at 01:00 and off after the jobs. ASUS charger and WD 12 TB disk sit on a smart-plug strip that must be on before any wake. Details: nodes [lenovo](okf:infra/nodes/lenovo), [asus](okf:infra/nodes/asus).

## LXC vs VM
- Practice today: every guest is an unprivileged Debian 13 LXC except CT 201 (privileged for USB, [iphone-kopia](okf:infra/compute/iphone-kopia)) (`nesting=1` + `keyctl=1` only where Docker runs); the one VM is VM 100, Home Assistant OS, an appliance OS with its own updater. [`.ai/infra/nodes/lenovo/kod/README.md` „Maszyny i aplikacje” and the CT tables; `.ai/platform/standards/updates/kod/README.md` table; `.ai/modules/iphone-kopia/kod/README.md` „Kontener”]
- A separate CT is the isolation unit: a service whose credentials or failure must not be shared gets its own CT instead of a stack in CT 101 (CT 104 agents, CT 108 gate, CT 109 critical services, CT 106 disk). [`.ai/infra/nodes/lenovo/kod/README.md` „Orca (CT 104)”, „Bramka podglądu (CT 108)”; `.ai/infra/compute/nas/kod/README.md` „Protokół i architektura”]
- New guest: free address per card [network-ip](../okf/network-ip.md), fixed MAC in `utworz-ct.sh`, created by the owner over lane 3; same PR adds the Homepage tile, backup and updates (`CLAUDE.md` „Changes to the repo”).

## Don't
- Never put app facts (stacks, ports, credentials) on a node or compute card; they belong to the module or service folder.
- Never change guest config, host network or storage from an agent session (card [host-access](../okf/host-access.md)).
