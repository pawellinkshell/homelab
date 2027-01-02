---
type: lxc
vmid: 109
node: okf:infra/nodes/lenovo
ip: 192.168.51.26
description: Compute unit CT 109 `krytyczne` on node lenovo (192.168.51.26) - Docker host that must survive a CT 101 failure.
domain: platform
code_refs: [.ai/infra/compute/krytyczne/kod/utworz-ct.sh, .ai/infra/compute/krytyczne/kod/ct/panel-3000.service, .ai/infra/compute/krytyczne/kod/53krytyczne-docker]
docs: [.ai/infra/compute/krytyczne/kod/README.md, .ai/infra/nodes/network/kod/README.md, .ai/infra/nodes/lenovo/kod/README.md]
generated: {by: claude-code/homelab, at: 2027-01-01T02:45:35Z}
stale_after: "2027-03-04"
---
# Compute `krytyczne`: CT 109

Tier 0 compute unit of [infra](okf:infra) on node [lenovo](okf:infra/nodes/lenovo). Which stacks run here is not listed on this card: a stack names its host with `"ct": "109"` in its `deploy/<x>/manifest.json`, and `service_facts.py` writes the Runtime section of its `generated.md` from this card. Host agent folder: [krytyczne](../../../platform/services/krytyczne/agent/card.md). Sources in brackets.

## Facts
- LXC 109 `krytyczne` on `pve`: Debian 13, unprivileged, `nesting=1`, `keyctl=1`, `onboot=1`, 2 cores, 2048 MiB RAM + 512 MiB swap, rootfs 16 GB on `local-lvm`. [`.ai/infra/compute/krytyczne/kod/utworz-ct.sh` `pct create`]
- Address `192.168.51.26`, MAC `BC:24:11:6C:09:26`, router reservation `krytyczne` (`krytyczne.home`, 2026-11-18). [`.ai/infra/nodes/network/kod/README.md` „Mapa adresów”]
- Role: services that must keep working when CT 101 fails, kept apart from the shared Docker CT. [`.ai/infra/nodes/lenovo/kod/README.md` „Maszyny i aplikacje”]
- Docker Engine from docker.com, container logs 10 MB × 3, `live-restore`; agent account `claude` (group `docker`) only from `192.168.51.15` (`ssh krytyczne` in CT 103). [`.ai/infra/compute/krytyczne/kod/README.md`]
- Created once by `.ai/infra/compute/krytyczne/kod/utworz-ct.sh` (owner, lane 3); its `ct/setup.sh` is reused by CT 110. [`.ai/infra/compute/krytyczne/kod/README.md`]
- Firewall (HOM-621): `panel-3000.service` (oneshot after `docker.service`; `Wants=`, not `Requires=`, so a dockerd restart does not lift the rule, HOM-1935) puts chain `PANEL-3000` into `DOCKER-USER`: original destination `192.168.51.26:3000` only from `.24` (Caddy) and `.25` (gate), else TCP reset; matched with conntrack `--ctorigdst/--ctorigdstport` because container port 3000 also serves `:3001` and `:8190`. First installed by `utworz-ct.sh`; both units change through component `krytyczne` (`pve-op deploy krytyczne`, night only; units and manifest class C, never by renowacja, HOM-2248); rollback `deploy-rollback krytyczne`. [`.ai/infra/compute/krytyczne/kod/ct/panel-3000.service`] Same shape for `:3001` (HOM-1940): `panel-3001.service`, sources `.24`, `.25`, `.12`, ingress `eth0` only, also `Wants=` (HOM-2070; `test_porty_sso.py` fails on `Requires=`, `BindsTo=` or `PartOf=docker.service` in any firewall unit).
- Backup: whole CT in nightly vzdump (`all=1`). Updates: unattended-upgrades security + Docker origin (`53krytyczne-docker`). [`.ai/infra/compute/krytyczne/kod/README.md`]

## Do
1. A new stack here: manifest `"ct": "109"`, `ssh pve-op mkdir-app 109 <stack>`, `mem_limit` on every container (2 GiB in total).

## Don't
- Never rerun `utworz-ct.sh` on the existing CT; never move data-heavy CT 101 stacks here.

## Check
- `ssh pve-op status 109`.
