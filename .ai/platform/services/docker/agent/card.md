---
type: Module
description: CT 101 `docker` (192.168.51.12): Docker host of most app stacks in /opt/<stack>; agent for the CT, not for a single stack.
code_refs: [.ai/infra/compute/docker/kod/**, .ai/platform/services/docker/agent/events.yaml, .ai/platform/services/docker/agent/invariants.yaml, .ai/platform/services/docker/agent/agent.yaml]
docs: [docs/lenovo-pve.md]
generated: {by: claude-code/homelab, at: 2026-12-17T12:00:00Z}
stale_after: "2027-02-22"
---
# CT 101 `docker` (app host) (host agent card)
Infra compute card (tier 0): [infra/compute/docker](../../../../infra/compute/docker/card.md).

Narrow host agent (HOM-516). Rules: `invariants.yaml`; events: `events.yaml`; agent: `agent.yaml`. Services on this host keep their own folders.

## Facts
- Unprivileged CT with Docker; address from a router reservation (MAC `BC:24:11:D0:93:04`, `net0 ip=dhcp`).
- Stacks in `/opt/<stack>`, each with its own folder: immich, immich-power-tools, filebrowser, navidrome, jellyfin, beets, wymiana, zdrowie, paperless, firefly, spliit, poczta, metryki, tailnet, glos, pytania, ezviz-proxy, wiedza.
- Deploys only via `ssh pve-op app-deploy <stack>` (files from origin/main, owner uid 1000); `ssh docker` = account `claude` in group docker, for reads.
- Data on `/mnt/crucial` bind mounts, copied nightly by nightly-backup; the CT system in vzdump.
- Image updates: Renovate + WUD (stack `metryki`); OS: unattended-upgrades.
- `ssh docker-op` (HOM-625): key `claude@ct103-ct101-op` with forced `/usr/local/sbin/ct101-op --ssh` (component `docker` in `.ai/infra/compute/docker/kod`, `pve-op deploy docker`, night only): closed list `czytaj`, `ps`, `inspect`, `logs`, `sonda`, `df`, `obrazy`, `usun-obraz`, `cache-prune`; runs as `claude`, no sudo; log `journalctl -t ct101-op`. Timers switch with their own `*_SSH_HOST=docker-op`; sessions and `zrzuty.py`, `paperless-konto.py`, `sekret --host docker` stay on `docker`.

## Do
1. A change to one stack goes to its folder; this agent owns cross-stack matters (memory, disk, Docker daemon, new `/opt/<name>` via `ssh pve-op mkdir-app 101 <name>`).

## Don't
- Never add an operation that takes a free path, shell text or `docker exec` argument to `ct101-op`; the timer key must not reach a shell.
- Never copy files into `/opt` over ssh instead of app-deploy, even when the pve-op limit is used up.
- No `docker run -v /:/host` or other root workarounds.

## Check
- `ssh pve-op diag 101 docker`, `ssh pve-op diag 101 disk`, `ssh pve-op drift`.

## Glossary
- stos: a Docker Compose stack in `/opt/<stack>`.
- app-deploy: pve-op op that installs a stack from origin/main.
