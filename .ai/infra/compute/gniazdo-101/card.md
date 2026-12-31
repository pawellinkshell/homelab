---
type: host
node: okf:infra/nodes/lenovo
ip: 192.168.51.12
description: Platform stack `gniazdo-101` in CT 101 - owner of the Docker socket there - three read-only socket proxies (Beszel agent, container statistics, image list) and the Beszel agent.
domain: platform
code_refs: [.ai/infra/compute/gniazdo-101/kod/docker-compose.yml, .ai/infra/compute/gniazdo-101/kod/manifest.json, .ai/infra/compute/gniazdo-101/module.yaml]
docs: [.ai/infra/compute/gniazdo-101/kod/README.md]
generated: {by: claude-code/homelab, at: 2026-12-31T01:50:00Z}
stale_after: "2027-03-30"
---
# Compute `gniazdo-101`: Docker socket of CT 101

Tier 0 unit of [infra](okf:infra) on node [lenovo](okf:infra/nodes/lenovo): a compose stack of the platform inside CT 101 ([docker](okf:infra/compute/docker)), not a guest, so it has no `vmid`. It exists so that no module mounts the socket (HOM-2144). Sources in brackets.

## Facts
- Stack `/opt/gniazdo-101`, `ssh pve-op app-deploy gniazdo-101`; container names start with `gniazdo-101-`. [`.ai/infra/compute/gniazdo-101/kod/manifest.json`]
- One proxy and one internal network per client, `POST=0`, never a published proxy port. [`.ai/infra/compute/gniazdo-101/kod/docker-compose.yml`]
- Offers in `module.yaml`: `odczyt-systemu` (Docker network `gniazdo-101-system`, host name `system-proxy:2375`, CONTAINERS SYSTEM INFO) and `odczyt-obrazow` (`gniazdo-101-obrazy`, `docker-socket-proxy:2375`, CONTAINERS IMAGES INFO). Both networks are internal. [`.ai/infra/compute/gniazdo-101/module.yaml`]
- The Beszel agent publishes `192.168.51.12:45876` for the hub in CT 109; it reaches Docker only through `beszel-proxy`. [`.ai/infra/compute/gniazdo-101/kod/docker-compose.yml`]
- Outside the repo: `beszel-agent.env` (600, `KEY=` hub public key) and `beszel-agent-data/` (fingerprint). [`.ai/infra/compute/gniazdo-101/kod/README.md`]
- Homepage: no own tile, the stack has no page. Backup: nightly vzdump of CT 101. Updates: Renovate for the images. [`.ai/infra/compute/gniazdo-101/kod/README.md`]
- State 2026-12-31: not deployed yet, so its smoke checks are off (`wylaczone` in `.ai/platform/services/smoke/kod/smoke.json`) until the client PR HOM-2160; until then the old proxies of the clients also mount the socket. First deploy with the owner's key copy, the order and the rollback: README „Pierwsze wdrożenie”, „Wycofanie”.

## Do
1. A new socket client gets its own proxy service, its own internal network and an offer in `module.yaml`; the binding goes to `.ai/domains/wiring.yaml`.

## Don't
- Never add a client to another client's network, publish a proxy port or set `POST` to `1`.
- Never deploy before `beszel-agent.env` has its `KEY`: the agent restarts in a loop and the deploy fails.
- After the first deploy `app-rollback` is not enough: the containers stay, see the README.

## Check
- `ssh pve-op app-diff gniazdo-101`; Beszel shows CT 101 with its containers.
