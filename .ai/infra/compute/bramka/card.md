---
type: lxc
vmid: 108
node: okf:infra/nodes/lenovo
ip: 192.168.51.25
description: Compute unit CT 108 `bramka` on node lenovo (192.168.51.25) - sealed container of the agents' read-only gate; no agent account.
domain: platform
code_refs: [.ai/platform/engine/bramka/kod/utworz-ct.sh, .ai/platform/engine/bramka/kod/53bramka-docker]
docs: [.ai/platform/engine/bramka/kod/README.md, .ai/infra/nodes/lenovo/kod/README.md, .ai/infra/nodes/network/kod/README.md]
generated: {by: claude-code/homelab, at: 2027-01-01T02:45:35Z}
stale_after: "2027-03-04"
---
# Compute `bramka`: CT 108

Tier 0 compute unit of [infra](okf:infra) on node [lenovo](okf:infra/nodes/lenovo). The gate itself (ports, credentials, allow-lists, deploy) is in its service folder [bramka](../../../platform/engine/bramka/card.md); this card holds only the container. `.ai/platform/engine/bramka/kod/**` is class C (owner merges): this card only points at it. Sources in brackets.

## Facts
- LXC 108 `bramka` on `pve`: Debian 13, unprivileged, `nesting=1`, `keyctl=1`, `onboot=1`, 2 cores, 2048 MiB RAM + 512 MiB swap, rootfs 16 GB on `local-lvm`. [`.ai/platform/engine/bramka/kod/utworz-ct.sh` `pct create`; `.ai/infra/nodes/lenovo/kod/README.md` „Bramka podglądu (CT 108)”]
- Address `192.168.51.25`, MAC `BC:24:11:6C:08:25`, router name `bramka` (`bramka.home`); reservation still to be added. [`.ai/infra/nodes/network/kod/README.md` „Mapa adresów”]
- Separate CT so an agent with `ssh docker` (CT 101) cannot read the gate's credentials (HOM-309). No agent account, `ssh` masked; the owner enters with `pct enter 108`. [`.ai/infra/nodes/lenovo/kod/README.md` „Bramka podglądu (CT 108)”]
- Docker from `download.docker.com`; files arrive only through `ssh pve-op deploy bramka`. [`.ai/infra/nodes/lenovo/kod/README.md`]
- Backup: nightly vzdump (`all=1`) keeps `/etc/bramka/bramka.env` and `/var/log/bramka`; the rest is in the repo, rebuild with `.ai/platform/engine/bramka/kod/utworz-ct.sh`. Updates: unattended-upgrades security + `download.docker.com` (`53bramka-docker`). [`.ai/infra/nodes/lenovo/kod/README.md`]
- Egress firewall of the agent CTs 103/104 that forces them through this gate: `.ai/platform/engine/zapora-agentow/kod/` (class C; `103.fw` by `pve-op deploy zapora-agentow`, the rest by the owner). [`.ai/platform/engine/zapora-agentow/kod/README.md`]

## Do
1. Container changes (cores, RAM, disk, network): owner over lane 3 with a plan in Linear.

## Don't
- Never give an agent an account, ssh or Docker in CT 108; never read `bramka.env`.

## Check
- `ssh pve-op status 108 bramka.service`.
