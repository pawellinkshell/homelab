---
type: Module
description: Module tailnet - shared Tailscale Serve nodes in CT 101 that give LAN apps without their own sidecar an HTTPS name in the tailnet; context network of foundations, stack tailnet.
code_refs: [.ai/modules/tailnet/kod/**]
docs: [.ai/modules/tailnet/kod/README.md, .ai/infra/nodes/network/kod/README.md]
generated: {by: claude-code/homelab, at: 2026-12-30T12:00:00Z}
stale_after: "2027-03-10"
---
# Module: tailnet

Tier 2 module of domain [foundations](okf:domains/foundations) (context `network`, „Sieć i nazwy”, coordinator's choice 2026-12-09, HOM-1116): remote access by name inside the private tailnet, no domain events and a maintenance agent, not a domain agent. Runs in CT 101 `docker`. Which app gets a name, per-stack sidecars and the subnet route stay in card [tailscale](../../okf/tailscale.md). Computed facts: [generated.md](@/generated.md); agent: shared caretaker with [agent.yaml](@/agent/agent.yaml); rules: [invariants.yaml](@/agent/invariants.yaml); events: [events.yaml](@/agent/events.yaml); runner contract: [module.yaml](@/module.yaml); deploy: [DEPLOY.md](@/deploy/DEPLOY.md). Sources in brackets.

## Facts
- Tailnet `tail5ef6d5.ts.net`, MagicDNS on; the hypervisor `pve` is the subnet router for `192.168.51.0/24`, so any LAN address also works off-site. [card tailscale]
- Stack `tailnet` in CT 101 `/opt/tailnet`: five `tailscale/tailscale` nodes, one container per name; the public name is the service's `hostname`, only `zdjecia` gets it from the photo app's offer (`TS_HOSTNAME` in the generated `nazwa.conf`, public name `immich`). Targets are `needs` in `module.yaml`; `kod/render.py` draws `ts-config/<node>/serve.json` into `.ai/domains/_spiecie/tailnet/`, never by hand (HOM-2144). [`.ai/modules/tailnet/module.yaml`; `.ai/modules/tailnet/kod/render.py`; `.ai/modules/tailnet/kod/docker-compose.yml`]
- Nodes `zdjecia`, `ha`, `pliki`, `status`, `kontenery`; each serves `:443` → the app's LAN address (HA `192.168.51.11:80`), and a node reloads a changed `serve.json` without a restart (the image watches the file); `TS_USERSPACE` and `TS_AUTH_ONCE` are checked as invariants `userspace` and `auth-once`. [`.ai/domains/_spiecie/tailnet/ts-config/`; [invariants.yaml](@/agent/invariants.yaml)]
- Each node runs Tailscale Serve: `https://<name>.tail5ef6d5.ts.net` → the app's LAN address; tailnet only, no Funnel; no service publishes a port. [`.ai/modules/tailnet/kod/docker-compose.yml`]
- Shared anchor `x-tailscale`: `TS_USERSPACE="true"`, `TS_AUTH_ONCE="true"`, `TS_SERVE_CONFIG=/config/serve.json`, `no-new-privileges`; the image line stays per service so Renovate sees every copy. [`.ai/modules/tailnet/kod/docker-compose.yml`]
- Login: one reusable tagged key `tag:usluga` in `.env` (`TS_AUTHKEY`), used only while a node is logged out; tagged nodes never expire. State `ts-state/<node>` is on the CT 101 disk (nightly vzdump); `.env` and state are outside the manifest. [`.ai/modules/tailnet/kod/README.md` „Logowanie węzłów”; `.ai/modules/tailnet/kod/manifest.json` description]
- Apps are unchanged: LAN access never depends on these nodes, also when a node is logged out. [`.ai/modules/tailnet/kod/README.md`]
- Requests reach the app from CT 101 (`192.168.51.12`); an app that checks proxy headers must list that address as a trusted proxy (the case is in card tailscale). [card tailscale]
- Some services get no name on purpose (an HTTPS page cannot embed `http://` charts; admin consoles); the list is in card tailscale. [card tailscale]

## Do
- New name for an app in another stack: follow card [tailscale](../../okf/tailscale.md) „Do” (offer, need and binding, node in `render.py`, service, tile, bookmark, address map), then [DEPLOY.md](@/deploy/DEPLOY.md). A new stack prefers its own sidecar.

## Don't
- Never create auth keys or change tags/ACL (owner only); never enable Funnel here. [card tailscale]
- Never put a `TS_AUTHKEY` value in the repo or Linear. [standard [secrets](../../platform/standards/secrets/card.md)]

## Check
- `python3 .ai/platform/services/smoke/kod/smoke.py tailnet`; from a tailnet device `https://<name>.tail5ef6d5.ts.net`.
