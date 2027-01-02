---
type: host
node: okf:infra/nodes/lenovo
ip: 192.168.51.27
description: Platform stack `gniazdo-110` in CT 110 - owner of the Docker socket there - one read-only socket proxy and the Beszel agent.
domain: platform
code_refs: [.ai/infra/compute/gniazdo-110/kod/docker-compose.yml, .ai/infra/compute/gniazdo-110/kod/manifest.json, .ai/infra/compute/gniazdo-110/module.yaml]
docs: [.ai/infra/compute/gniazdo-110/kod/README.md]
generated: {by: claude-code/homelab, at: 2027-01-02T07:30:11Z}
stale_after: "2027-03-30"
---
# Compute `gniazdo-110`: Docker socket of CT 110

Tier 0 unit of [infra](okf:infra) on node [lenovo](okf:infra/nodes/lenovo): a compose stack of the platform inside CT 110 ([langfuse](okf:infra/compute/langfuse)), not a guest, so it has no `vmid`. It exists so that no module mounts the socket (HOM-2144). Sources in brackets.

## Facts
- Stack `/opt/gniazdo-110`, `ssh pve-op app-deploy gniazdo-110`; container names start with `gniazdo-110-`. [`.ai/infra/compute/gniazdo-110/kod/manifest.json`]
- One proxy and one internal network per client, `POST=0`, never a published proxy port. [`.ai/infra/compute/gniazdo-110/kod/docker-compose.yml`]
- No offers: the only client of the proxy is the agent in the same stack. [`.ai/infra/compute/gniazdo-110/module.yaml`]
- The Beszel agent publishes `192.168.51.27:45876` for the hub in CT 109; it reaches Docker only through `beszel-proxy`. [`.ai/infra/compute/gniazdo-110/kod/docker-compose.yml`]
- Outside the repo: `beszel-agent.env` (600, `KEY=` hub public key) and `beszel-agent-data/` (fingerprint). [`.ai/infra/compute/gniazdo-110/kod/README.md`]
- Homepage: no own tile, the stack has no page. Backup: nightly vzdump of CT 110. Updates: Renovate for the images. [`.ai/infra/compute/gniazdo-110/kod/README.md`]
- State 2026-12-30: not deployed yet. Every host command is run by the agent (`pve-op`, `pve-ask`; HOM-2316); deleting or reverting steps need the owner's explicit „tak” in chat. Order and rollback: README „Pierwsze wdrożenie”, „Wycofanie”.

## Do
1. A new socket client gets its own proxy service, its own internal network and an offer in `module.yaml`; the binding goes to `.ai/domains/wiring.yaml`.

## Don't
- Never add a client to another client's network, publish a proxy port or set `POST` to `1`.
- Never deploy before `beszel-agent.env` has its `KEY`: the agent restarts in a loop and the deploy fails.
- After the first deploy `app-rollback` is not enough: the containers stay, see the README.

## Check
- `ssh pve-op app-diff gniazdo-110`; Beszel shows CT 110 with its containers.
