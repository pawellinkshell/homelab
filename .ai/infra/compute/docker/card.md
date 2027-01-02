---
type: lxc
vmid: 101
node: okf:infra/nodes/lenovo
ip: 192.168.51.12
description: Compute unit CT 101 `docker` on node lenovo (192.168.51.12) - the shared Docker container that hosts most app stacks.
domain: platform
code_refs: [.ai/infra/compute/docker/kod/**, .ai/infra/compute/docker/agent/agent.yaml, .ai/infra/compute/docker/agent/events.yaml, .ai/infra/compute/docker/agent/invariants.yaml]
docs: [.ai/infra/nodes/lenovo/kod/README.md, .ai/infra/nodes/network/kod/README.md, .ai/platform/standards/updates/kod/README.md, .ai/platform/services/pve-op/kod/README.md]
generated: {by: claude-code/homelab, at: 2027-01-02T11:35:15Z}
stale_after: "2027-03-04"
---
# Compute `docker`: CT 101

Tier 0 compute unit of [infra](okf:infra) on node [lenovo](okf:infra/nodes/lenovo). Stacks on it name their host with `"ct": "101"` in their manifest; `service_facts.py` writes their Runtime section from this card. It is also the knowledge card of the narrow host agent `docker` (HOM-516; `agent.yaml`, `events.yaml` and `invariants.yaml` sit in `agent/` next to this card, the generated facts in [generated.md](generated.md), HOM-1794). This card names no stack; the agent owns cross-stack matters, each stack keeps its own folder. Sources in brackets.

## Facts
- The agent also has write scope for the `kod/` of the `gniazdo-101`, `gniazdo-109`, `gniazdo-110` stacks, which have no agent of their own (owner consent 2027-01-01, HOM-2202). [HOM-2235]
- LXC 101 `docker` on `pve`: Docker with stacks in `/opt/<stack>`; system disk `local-lvm:vm-101-disk-0` 60 GB (grown from 40 GB on 2026-11-11, HOM-128). Cores and RAM are not recorded in the repo. [`.ai/infra/nodes/lenovo/kod/README.md` „Maszyny i aplikacje”]
- Address `192.168.51.12` from a router DHCP reservation (MAC `BC:24:11:D0:93:04`; `net0` has `ip=dhcp` in PVE, unlike the static guests). The router name differs from the hostname (see the map). [`.ai/infra/nodes/lenovo/kod/README.md`; `.ai/infra/nodes/network/kod/README.md` „Mapa adresów”]
- Bind mount `mp0: /mnt/crucial` from the host, so PVE refuses snapshots („snapshot feature is not available”, 2026-11-07); a change is protected by copies of compose files, the previous image kept locally and the nightly backup. [`.ai/platform/standards/updates/kod/README.md` „Zasady wspólne”]
- Change window: pve-op changes CT 101 only 23:00–06:00, except snapshot, `app-deploy` of one stack and `mkdir-app`. [`.ai/platform/services/pve-op/kod/README.md` targets]
- Stacks in `/opt/<stack>`: immich, filebrowser, navidrome, jellyfin, beets, wymiana, zdrowie, paperless, firefly, spliit, poczta, metryki, tailnet, glos, pytania, ezviz-proxy, wiedza. Data on `/mnt/crucial` bind mounts. [`.ai/infra/nodes/lenovo/kod/README.md`]
- Agent access: `ssh docker` (key `claude@ct103-docker-ct101`, group `docker`) and the closed list `ssh docker-op` (`ct101-op`, forced command, no shell), both only from `192.168.51.15`. `ssh docker-op`: key `claude@ct103-ct101-op` with forced `/usr/local/sbin/ct101-op --ssh` (component `docker`, `pve-op deploy docker`, night only), closed list `czytaj`, `ps`, `inspect`, `logs`, `sonda`, `df`, `obrazy`, `usun-obraz`, `cache-prune`, `zrzut <stack>`, `potwierdz <stack> <commit>` (the last two run the installed `pre_deploy_dump.py` for a stack in `dumps` of that `moduly.json`, only `wdroz.py` calls them; the file is a byte copy of the smoke one, HOM-2156; `sonda <stack>` runs `/opt/<stack>/<stack>_probe.py`, shipped by the stack's app-deploy, in `<stack>-webserver-1`, HOM-2005; a stack with `host_ops.probe` kind `dovecot` gets `doveadm mailbox list` in its container instead, no probe file; the module files `czytaj` prints and those probes come from `host_ops` through the generated `kod/moduly.json`, installed root-owned as `/usr/local/lib/ct101-op/moduly.json`, HOM-2123), runs as `claude` without sudo, log `journalctl -t ct101-op`. Timers switch with their own `*_SSH_HOST=docker-op` in a `docker-op.conf` drop-in of their unit (never the `ct103-zadanie@` template); switched (HOM-636): `zdarzenia-hostow` (component `claude`), the job `slady` (the variable is in its script `cykl`), `claude-usage` (component `tokens`), `homelab-sprzatanie` (component `smoke`, HOM-1929), `homelab-renowacja` `wdroz.py` (component `smoke`, HOM-1927); the weekly takeovers read sets `PRZEJECIA_SSH_HOST` in `.ai/modules/glos/kod/ct103-weekly` instead of a drop-in (HOM-2006); sessions and `zrzuty.py`, `paperless-konto.py`, `sekret --host docker` stay on `docker`. [`.ai/infra/nodes/lenovo/kod/README.md` CT 103 access table; `.ai/infra/compute/docker/kod/README.md`]
- Backup: CT disk in nightly vzdump (02:00, `all=1`); `/mnt/crucial` data goes to PBS by the separate post-vzdump script. Updates: unattended-upgrades security; images through Renovate, WUD (stack `metryki`) and `app-deploy`. [`.ai/infra/nodes/lenovo/kod/README.md` „Kopie zapasowe”; `.ai/platform/standards/updates/kod/README.md` table]

- Firewall (HOM-1940): `porty-sso.service` in CT 101 lets LAN `:8120`, `:1984`, `:8175`, `:8001` (HOM-2040) answer only `.24`, `.25`, `.26` (chain `PORTY-SSO` in `DOCKER-USER`, ingress `eth0`); `Wants=docker.service`, so a dockerd restart keeps the rule (HOM-2070); installed by component `docker` (`pve-op deploy docker`, night only; file and manifest class C, never by renowacja, HOM-2248). [`.ai/infra/compute/docker/kod/ct/porty-sso.service`; README „Porty za jednym logowaniem”]

## Do
1. Stack changes through `ssh pve-op app-deploy <stack>` (files from origin/main, owner uid 1000), each in its stack folder; a new `/opt/<name>` via `ssh pve-op mkdir-app 101 <name>`; container changes: owner over lane 3, at night.

## Don't
- Never ask for a snapshot of CT 101 as a rollback plan; it has none.
- Never add an operation that takes a free path, shell text or `docker exec` argument to `ct101-op`; the timer key must not reach a shell.
- Never copy files into `/opt` over ssh instead of app-deploy, even when the pve-op limit is used up.
- No `docker run -v /:/host` or other root workarounds.

## Check
- `ssh docker-op df`; `ssh pve-op diag 101 docker` (names, images, state); `ssh pve-op diag 101 disk`; `ssh pve-op drift`.

## Glossary
- stos: a Docker Compose stack in `/opt/<stack>`.
- app-deploy: pve-op op that installs a stack from origin/main.
