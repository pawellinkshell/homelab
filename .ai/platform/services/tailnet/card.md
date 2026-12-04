---
type: Module
description: Platform service tailnet - shared Tailscale Serve nodes in CT 101 that give LAN apps without their own sidecar an HTTPS name in the tailnet.
domain: foundations
code_refs: [deploy/tailnet/**]
docs: [deploy/tailnet/README.md, docs/service-addresses.md]
generated: {by: claude-code/homelab, at: 2026-12-04T19:00:00Z}
stale_after: "2027-03-04"
---
# Service: tailnet

Shared platform service (tier 0, [platform](../../card.md)): remote access by name inside the private tailnet. Runs in CT 101 `docker`. Which app gets a name, per-stack sidecars and the subnet route stay in card [tailscale](../../../okf/tailscale.md); agent folder [tailnet](../../../cezar/services/tailnet/card.md). Deploy: [DEPLOY.md](deploy/DEPLOY.md). Sources in brackets.

## Facts
- Tailnet `tail5ef6d5.ts.net`, MagicDNS on; the hypervisor `pve` is the subnet router for `192.168.51.0/24`, so any LAN address also works off-site. [card tailscale]
- Stack `tailnet` in CT 101 `/opt/tailnet`: five `tailscale/tailscale` nodes, one container per name (`hostname` = node name); the node list and targets are `deploy/tailnet/ts-config/<node>/serve.json`. [`deploy/tailnet/manifest.json`; `deploy/tailnet/docker-compose.yml`]
- Each node runs Tailscale Serve: `https://<node>.tail5ef6d5.ts.net` → the app's LAN address; tailnet only, no Funnel; no service publishes a port. [`deploy/tailnet/docker-compose.yml`]
- Shared anchor `x-tailscale`: `TS_USERSPACE="true"`, `TS_AUTH_ONCE="true"`, `TS_SERVE_CONFIG=/config/serve.json`, `no-new-privileges`; the image line stays per service so Renovate sees every copy. [`deploy/tailnet/docker-compose.yml`]
- Login: one reusable tagged key `tag:usluga` in `.env` (`TS_AUTHKEY`), used only while a node is logged out; tagged nodes never expire. State `ts-state/<node>` is on the CT 101 disk (nightly vzdump); `.env` and state are outside the manifest. [`deploy/tailnet/README.md` „Logowanie węzłów”; `deploy/tailnet/manifest.json` description]
- Apps are unchanged: LAN access never depends on these nodes, also when a node is logged out. [`deploy/tailnet/README.md`]
- Requests reach the app from CT 101 (`192.168.51.12`); an app that checks proxy headers must list that address as a trusted proxy (the case is in card tailscale). [card tailscale]
- Some services get no name on purpose (an HTTPS page cannot embed `http://` charts; admin consoles); the list is in card tailscale. [card tailscale]

## Do
- New name for an app in another stack: follow card [tailscale](../../../okf/tailscale.md) „Do” (service, `serve.json`, manifest entry, tile, bookmark, address map), then [DEPLOY.md](deploy/DEPLOY.md). A new stack prefers its own sidecar.

## Don't
- Never create auth keys or change tags/ACL (owner only); never enable Funnel here. [card tailscale]
- Never put a `TS_AUTHKEY` value in the repo or Linear. [standard [secrets](../../standards/secrets/card.md)]

## Check
- `python3 scripts/smoke/smoke.py tailnet`; from a tailnet device `https://<node>.tail5ef6d5.ts.net`.
