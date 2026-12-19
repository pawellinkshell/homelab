---
type: lxc
vmid: 105
node: okf:infra/nodes/lenovo
ip: 192.168.51.17
description: Compute unit CT 105 `gh-runner` on node lenovo (192.168.51.17) - locked-down container of the self-hosted CI runner, no inbound services.
domain: agent-factory
code_refs: [.ai/platform/engine/gh-runner/kod/setup.sh, .ai/platform/engine/gh-runner/kod/nftables.conf]
docs: [.ai/platform/engine/gh-runner/kod/README.md, .ai/infra/nodes/lenovo/kod/README.md, .ai/infra/nodes/network/kod/README.md, .ai/modules/homepage/kod/README.md]
generated: {by: claude-code/homelab, at: 2026-12-19T18:48:59Z}
stale_after: "2027-03-04"
---
# Compute `gh-runner`: CT 105

Tier 0 compute unit of [infra](okf:infra) on node [lenovo](okf:infra/nodes/lenovo). The runner itself is in the host agent folder [gh-runner](../../../platform/services/gh-runner/agent/card.md); this card holds only the container. Sources in brackets.

## Facts
- LXC 105 `gh-runner` on `pve`: Debian 13, unprivileged, `nesting=1`, `onboot=1`, 2 cores, 2 GB RAM, 12 GB disk. [`.ai/infra/nodes/lenovo/kod/README.md` „Runner GitHub Actions (CT 105)”]
- Address `192.168.51.17`, MAC `BC:24:11:75:0A:A7`, static in PVE, router name `gh-runner`. [`.ai/infra/nodes/network/kod/README.md` „Mapa adresów”]
- nftables in the CT: egress only to the internet and DNS (AdGuard, router); home network, Tailscale and IPv6 blocked; inbound dropped; SSH off (owner: `pct enter 105`). Gatus checks it by ping. [`.ai/infra/nodes/lenovo/kod/README.md` CT 105; `.ai/modules/homepage/kod/README.md` HOM-609]
- Prepared by `.ai/platform/engine/gh-runner/kod/setup.sh` run as root inside the CT (idempotent). [`.ai/platform/engine/gh-runner/kod/setup.sh`]
- Backup: nightly vzdump (`all=1`); no data in the CT, rebuild from `.ai/platform/engine/gh-runner/kod`. Updates: unattended-upgrades security. [`.ai/infra/nodes/lenovo/kod/README.md` CT 105]

## Do
1. Container changes: owner over lane 3.

## Don't
- Never open an inbound port or give the CT a route into the LAN.

## Check
- `ssh pve-op diag 105 config`; Gatus ping `icmp://192.168.51.17`.
