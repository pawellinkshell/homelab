---
type: lxc
vmid: 110
node: okf:infra/nodes/lenovo
ip: 192.168.51.27
description: Compute unit CT 110 `langfuse` on node lenovo (192.168.51.27) - Docker container for LLM agent traces, LAN only.
domain: foundations
code_refs: [.ai/infra/compute/langfuse/kod/utworz-ct.sh]
docs: [.ai/modules/langfuse/kod/README.md, .ai/infra/nodes/network/kod/README.md]
generated: {by: claude-code/homelab, at: 2026-12-19T18:48:59Z}
stale_after: "2027-03-04"
---
# Compute `langfuse`: CT 110

Tier 0 compute unit of [infra](okf:infra) on node [lenovo](okf:infra/nodes/lenovo). The stack on it names its host with `"ct": "110"` in its manifest; `service_facts.py` writes its Runtime section from this card. App facts: card [langfuse](../../../okf/langfuse.md). Sources in brackets.

## Facts
- LXC 110 `langfuse` on `pve`: Debian 13, unprivileged, `nesting=1`, `keyctl=1`, `onboot=1`, 2 cores, 4096 MiB RAM + 1024 MiB swap, rootfs 32 GB on `local-lvm`. [`.ai/infra/compute/langfuse/kod/utworz-ct.sh` `pct create`]
- Address `192.168.51.27`, MAC `BC:24:11:6C:10:27`, router reservation `langfuse` since 2026-11-24 (HOM-552). [`.ai/infra/nodes/network/kod/README.md` „Mapa adresów”]
- Created by `.ai/infra/compute/langfuse/kod/utworz-ct.sh` (one `ssh pve-ask` call with `git archive`, or root on pve); it reuses `.ai/infra/compute/krytyczne/kod/ct/setup.sh`. Stacks reach it via `ssh pve-op app-deploy` (pve-op `APP_CTS` has `110`). [card [langfuse](../../../okf/langfuse.md)]
- LAN only: no export outside the house. [card [langfuse](../../../okf/langfuse.md) „Invariants”]
- Backup: CT disk in nightly vzdump. Updates: unattended-upgrades (CT 110 in its manifest). [card [langfuse](../../../okf/langfuse.md)]

## Do
1. Container changes: owner over lane 3; stack changes through `ssh pve-op app-deploy`.

## Don't
- Never publish a port beyond the LAN (no Funnel, no port forward).

## Check
- `ssh pve-op status 110`.
