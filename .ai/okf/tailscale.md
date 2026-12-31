---
type: Module
description: Tailnet names (*.tail5ef6d5.ts.net) for apps: per-stack sidecars, the shared `tailnet` stack, subnet route for the rest.
domain: foundations
code_refs: [.ai/modules/tailnet/kod/**]
docs: [.ai/modules/tailnet/kod/README.md, .ai/infra/nodes/network/kod/README.md]
generated: {by: claude-code/homelab, at: 2026-12-30T12:00:00Z}
stale_after: "2027-02-13"
---
# Tailscale: app names in the tailnet

## Facts
- Tailnet `tail5ef6d5.ts.net`, MagicDNS on. `pve` is the subnet router for `192.168.51.0/24`; any LAN address works off-site through it (tile field `tailscale: trasa`).
- Own sidecar in the app stack (Serve → compose service name): vault, music, movies, docs, finanse (+:8443 importer), zdrowie, rozliczenia, poczta, wymiana (the only Funnel, `tag:wymiana`). Orca: tailscaled in CT 104.
- Shared stack `.ai/modules/tailnet/kod` (service folder [tailnet](../modules/tailnet/card.md)) in CT 101 `/opt/tailnet` (app-deploy `tailnet`): containers `zdjecia` (public name `immich`), `ha`, `pliki`, `status`, `kontenery`, Serve `:443` → the app's LAN address (`192.168.51.12:<port>`, HA `192.168.51.11:80`). Apps untouched; LAN never depends on these nodes.
- Sidecar pattern: `tailscale/tailscale` image pinned by digest, `TS_USERSPACE=true`, `TS_SERVE_CONFIG=/config/serve.json` (`${TS_CERT_DOMAIN}:443`), `TS_AUTHKEY` from `.env` + `TS_AUTH_ONCE=true`, state in `./ts-state` (CT 101 vzdump).
- `tailnet` nodes log in with one reusable tagged key `tag:usluga` (tagged nodes never expire). Tag owners/ACL and keys: owner only.
- HA behind any proxy needs X-Forwarded-For on + trusted proxies (`192.168.51.24` lab, `192.168.51.12` tailnet); else 400. Since HA 2026.11 this is UI-only (Settings → System → Network → HTTP server → Reverse proxy); `http:` in `configuration.yaml` is ignored (HOM-296, HOM-481).
- No name on purpose (HOM-296 decision): Homepage (HTTPS page cannot embed `http://192.168.51.26:8080` charts), PVE, PBS, router, AdGuard, `lab.home`, go2rtc viewer, Immich Power Tools, Paperless MCP, Samba.
- Owner's iPhone: Tailscale off on home Wi-Fi (On Demand); `*.ts.net` at home needs Tailscale switched on manually.

## Do
1. New name for an app in another stack: add a service to `.ai/modules/tailnet/kod/docker-compose.yml` (image line per service for Renovate) + a `url` offer with `tailnet: <name>` in the app's `module.yaml`, a need in tailnet's `module.yaml` with its file under `render.files`, the binding in `wiring.yaml`, the node in `kod/render.py`, then `module_contracts.py --write` (HOM-2144); for a new stack prefer a sidecar in that stack.
2. Same PR: tile `tailscale: <name>.tail5ef6d5.ts.net` (services.yaml), bookmark in „Poza domem (Tailscale)” (bookmarks.yaml), row in `.ai/infra/nodes/network/kod/README.md` (table + „Dostęp zdalny”).
3. Login needs the owner's key: park a „Dla właściciela” ask; never ask for the key in chat.

## Don't
- Never `tailscale funnel` or `AllowFunnel` without a new owner consent (only `wymiana` has it).
- Never put `TS_AUTHKEY` values in the repo or Linear; never edit ACLs.

## Check
- `docker compose exec <node> tailscale serve status` in `/opt/<stack>` → `(tailnet only)` and the proxy target.
