---
type: host
node: okf:infra/nodes/lenovo
ip: 192.168.51.26
description: Platform stack `gniazdo-109` in CT 109 - owner of the Docker socket there - two read-only socket proxies (Beszel agent, image list) and the Beszel agent.
domain: platform
code_refs: [.ai/infra/compute/gniazdo-109/kod/docker-compose.yml, .ai/infra/compute/gniazdo-109/kod/manifest.json, .ai/infra/compute/gniazdo-109/module.yaml]
docs: [.ai/infra/compute/gniazdo-109/kod/README.md]
generated: {by: claude-code/homelab, at: 2026-12-31T01:50:00Z}
stale_after: "2027-03-30"
---
# Compute `gniazdo-109`: Docker socket of CT 109

Tier 0 unit of [infra](okf:infra) on node [lenovo](okf:infra/nodes/lenovo): a compose stack of the platform inside CT 109 ([krytyczne](okf:infra/compute/krytyczne)), not a guest, so it has no `vmid`. It exists so that no module mounts the socket (HOM-2144). Sources in brackets.

## Facts
- Stack `/opt/gniazdo-109`, `ssh pve-op app-deploy gniazdo-109`; container names start with `gniazdo-109-`. [`.ai/infra/compute/gniazdo-109/kod/manifest.json`]
- One proxy and one internal network per client, `POST=0`, never a published proxy port. [`.ai/infra/compute/gniazdo-109/kod/docker-compose.yml`]
- Offers in `module.yaml`: `odczyt-obrazow` (Docker network `gniazdo-109-obrazy`, host name `docker-socket-proxy:2375`, CONTAINERS IMAGES INFO) and `agent-beszela` (`gniazdo-109-agent`, only the agent `beszel-agent:45876`, no proxy in it). Both networks are internal. [`.ai/infra/compute/gniazdo-109/module.yaml`]
- The Beszel agent has no LAN port: the hub runs in the same CT; it reaches Docker only through `beszel-proxy`. [`.ai/infra/compute/gniazdo-109/kod/docker-compose.yml`]
- Outside the repo: `beszel-agent.env` (600, `KEY=` hub public key) and `beszel-agent-data/` (fingerprint). [`.ai/infra/compute/gniazdo-109/kod/README.md`]
- Homepage: no own tile, the stack has no page. Backup: nightly vzdump of CT 109. Updates: Renovate for the images. [`.ai/infra/compute/gniazdo-109/kod/README.md`]
- State 2026-12-31: not deployed yet, so its smoke checks are off (`wylaczone` in `.ai/platform/services/smoke/kod/smoke.json`) until the client PR HOM-2175; until then the old proxies of the clients also mount the socket. First deploy with the owner's key copy, the order and the rollback: README „Pierwsze wdrożenie”, „Wycofanie”.

## Do
1. A new socket client gets its own proxy service, its own internal network and an offer in `module.yaml`; the binding goes to `.ai/domains/wiring.yaml`.

## Don't
- Never add a client to another client's network, publish a proxy port or set `POST` to `1`.
- Never deploy before `beszel-agent.env` has its `KEY`: the agent restarts in a loop and the deploy fails.
- After the first deploy `app-rollback` is not enough: the containers stay, see the README.

## Check
- `ssh pve-op app-diff gniazdo-109`; Beszel shows CT 109 with its containers.
