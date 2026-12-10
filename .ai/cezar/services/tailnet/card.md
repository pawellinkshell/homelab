---
type: Module
description: Stack tailnet in CT 101: Tailscale Serve nodes immich, ha, pliki, status, kontenery for apps without their own sidecar.
service: tailnet
domain: foundations
code_refs: [.ai/modules/tailnet/kod/**, .ai/cezar/services/tailnet/events.yaml, .ai/cezar/services/tailnet/invariants.yaml, .ai/cezar/services/tailnet/agent.yaml]
docs: [.ai/modules/tailnet/kod/README.md]
generated: {by: claude-code/homelab, at: 2026-12-10T09:15:00Z}
stale_after: "2027-02-18"
---
# Tailnet (service card)
Module (tier 2, domain foundations): [modules/tailnet](../../../modules/tailnet/card.md).

Context „Sieć i nazwy” (`network`) of domain foundations. Which apps get a name, sidecars and the subnet route stay in card [tailscale](../../../okf/tailscale.md). Generated facts: `generated.md`; rules: `invariants.yaml`; events: `events.yaml`; agent: `agent.yaml`.

## Facts
- CT 101 `/opt/tailnet` (`ssh pve-op app-deploy tailnet`): five `tailscale/tailscale` nodes `immich`, `ha`, `pliki`, `status`, `kontenery`, shared anchor `x-tailscale` (`TS_USERSPACE`, `TS_AUTH_ONCE` = `"true"`, invariants `userspace`, `auth-once`).
- Each node serves `:443` → the app's LAN address (`ts-config/<node>/serve.json`; HA `192.168.51.11:80`); the manifest restarts the node whose `serve.json` changed. No published ports.
- `TS_AUTHKEY` (one reusable key `tag:usluga`, tagged nodes never expire) in `.env`; state `ts-state/<node>` in CT 101 vzdump; neither in the manifest.
- LAN never depends on these nodes; apps are untouched. HA must trust `192.168.51.12` (`trusted_proxies`).

## Do
1. New node: service with `<<: *tailscale`, `ts-config/<name>/serve.json`, manifest entries, Homepage bookmark „Poza domem (Tailscale)”, PR, `wdroz.py tailnet`.

## Don't
- Never create keys or change tags/ACL (owner); never enable Funnel here.

## Check
- `python3 scripts/smoke/smoke.py tailnet`; from the tailnet `https://<node>.tail5ef6d5.ts.net`.

## Glossary
- **Serve**: Tailscale reverse proxy inside the node (`TS_SERVE_CONFIG`).
