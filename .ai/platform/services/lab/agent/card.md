---
type: Module
description: HTTPS for LAN services through Caddy with the homelab CA in CT 107 (lab.home).
code_refs: [.ai/infra/compute/lab/kod/**, .ai/platform/services/lab/agent/events.yaml, .ai/platform/services/lab/agent/invariants.yaml, .ai/platform/services/lab/agent/agent.yaml]
docs: [.ai/infra/compute/lab/kod/README.md, .ai/infra/nodes/network/kod/README.md, .ai/modules/pocket-id/kod/README.md]
generated: {by: claude-code/homelab, at: 2026-12-25T12:04:19Z}
stale_after: "2027-02-13"
---
# lab.home: Caddy reverse proxy + own CA
Infra compute card (tier 0): [infra/compute/lab](../../../../infra/compute/lab/card.md).

Generated facts: `generated.md`; rules: `invariants.yaml`; events: `events.yaml`; agent: `agent.yaml`.

## Facts
- CT 107 `lab`, `192.168.51.24`, MAC `BC:24:11:6C:07:24`, router name `lab` → `lab.home` (works in AdGuard and router). Debian 13, Caddy from `dl.cloudsmith.io` (apt), no Docker.
- Owner decision 2026-11-15: no public domain, no public certificates; own CA installed on devices.
- Naming: `https://lab.home:<old port>` → same backend port (Immich 2283, Paperless 8000, Power Tools 8001 (`import sso admin`, HOM-2040), FileBrowser 8090, Jellyfin 8096, Navidrome 4533, Firefly 8100, webmail 8110, Spliit 8120, Grafana 8150, go2rtc 1984, HA 8123 → `.11:80`; Pocket ID 1411, new port, HOM-231, backend `192.168.51.26` CT 109 since HOM-370; family panel „Dom” 3001, HOM-245; Wiedza 8175, `import sso admin`, HOM-453; admin Homepage 3000 `import sso admin` + hoststats 8080 (no login) + claude-gate 8765 → `.10:8765`, HOM-337). `https://lab.home` = static list page; `http://lab.home/homelab-ca.crt` = public root cert; other HTTP → redirect.
- CA: root made by `ct/setup.sh` with openssl (EC P-256, 10 y, `nameConstraints` DNS `home` + IP `192.168.51.0/24`), `/etc/caddy/ca/root.{crt,key}` (key 0640 root:caddy); Caddy `pki` uses it, intermediate 7 d, leaf 12 h, auto-renewed. Never regenerate an existing root: every device would need the new one.
- Old `http://` addresses, `*.home` aliases (card [network-ip](../../../../okf/network-ip.md)) and Tailscale sidecars stay; app tiles switch only after the owner tested both iPhones.
- Admin Homepage `https://lab.home:3000` (card [homepage](okf:modules/homepage), HOM-337): `import sso admin`; `/audyt/*` = static files `/etc/caddy/audit` of component [audit](okf:platform/services/audit) (HOM-2007, old page names redirect until 2027-01-22); its JS calls hoststats via `lab.home:8080` (CORS + `frame-ancestors` from hoststats `HOSTSTATS_PANEL_ORIGIN`, comma list) and claude-gate via `lab.home:8765` (only panel paths; Caddy answers CORS/OPTIONS itself and drops `Origin` upstream because claude-gate allows only http:// origins; `/api/check` not proxied). LAN `192.168.51.26:3000` answers only Caddy (`.24`) and bramka (`.25`) since HOM-621 (`panel-3000.service`, card [krytyczne](okf:infra/compute/krytyczne)); Tailscale users go through `lab.home:3000`. Family panel `https://lab.home:3001` (HOM-245) has no browser API calls; its backend is `192.168.51.26:3001` (CT 109, HOM-367).
- App-side allow lists: Paperless `PAPERLESS_ALLOWED_HOSTS`/`CSRF_TRUSTED_ORIGINS` include `lab.home`; Firefly `TRUSTED_PROXIES "**"`; HA: Caddy strips `X-Forwarded-For` on `:8123` (`header_up -X-Forwarded-For`, HOM-230) because the running HA still answered 400 on the header; HA sees `192.168.51.24` as the client; the `tailnet` node `ha` needs `192.168.51.12` there too (reverse-proxy setting is UI-only since HA 2026.11) (card [tailscale](../../../../okf/tailscale.md)).
- Backup: CT in nightly vzdump (`all=1`); owner keeps a root key copy in Vaultwarden. Updates: unattended-upgrades security + `53lab-caddy` (`site=dl.cloudsmith.io`).
- Passkeys (HOM-231): Pocket ID `APP_URL=https://lab.home:1411`, RP ID = `lab.home` (no port). WebAuthn needs a trusted cert (root installed + enabled in iOS Certificate Trust Settings) and a domain RP ID (never an IP): `https://192.168.51.24:1411` or `http://` cannot use passkeys. Research 2026-11-15: spec allows a non-public name, no source confirms or rules out iOS; the owner's iPhone test decides. Fallback: Pocket ID login code; else domain decision returns to the owner.
- Forward auth (HOM-232, groups HOM-245; Pocket ID side: card [sso](../../../../okf/sso.md)): snippet `(sso)` takes one argument, Pocket ID groups comma-separated without spaces (`import sso admin` | `import sso admin,rodzina`) → `uri /oauth2/auth?allowed_groups=<groups>`; 403 = logged in, wrong group (Polish text). `forward_auth 192.168.51.26:4180` (oauth2-proxy, pocket-id stack, compose profile `sso`, off until `COMPOSE_PROFILES=sso` in `.env`); 401 → Caddy `rewrite * /oauth2/start` + `reverse_proxy` to oauth2-proxy with the return address in header `X-Auth-Request-Redirect` (`{scheme}://{hostport}{http.request.orig_uri}`); never a raw `?rd=` (Caddy cannot URL-encode, everything after `&` was lost; HOM-317, tested). Cookie `_lab_sso` for host `lab.home` covers every port. `lab.home:4180` = callback + test page. HOM-317 imports `sso admin,rodzina` on 8120, 1984, 3001; `/ping` probed by Gatus, tile and smoke (`/zdrowie/sso` in bramka). Plan, machine-API exceptions and port closing: `.ai/modules/pocket-id/kod/README.md` „Jedno logowanie”.

## Do
- First install: `utworz-ct.sh` via lane 3 `git archive … | ssh pve-ask` (README „Instalacja”).
- Config change: edit `Caddyfile` (+ README table, `strona/index.html`), PR, then `ssh pve-op deploy-diff lab`, `ssh pve-op deploy lab`.
- Protect a service with SSO: `import sso <groups>` before `reverse_proxy` (never without the argument: `{args[0]}` would be empty); machine callers first via `@maszyna remote_ip` + `handle`. Close the LAN port only after a week.
- New service needing it: add the block with the service's own port; add `lab.home` to the app's host/CSRF allow list if it has one.

## Don't
- No AdGuard-only names (`*.lab.home` etc.): one router name, ports per service.
- Never serve `/etc/caddy/ca` over HTTP; never copy `root.key` out of the CT except the owner's vault note.
- No `tls_insecure_skip_verify` upstreams; PVE/PBS stay on their own HTTPS for now.

## Check
- `curl --cacert <(curl -s http://lab.home/homelab-ca.crt) -sI https://lab.home:2283 | head -1`
- `ssh pve-op status 107 caddy.service`

## Glossary
- **lab.home**: the one router name of CT 107; services differ by port.
- **homelab CA**: own root CA in CT 107 (`/etc/caddy/ca`), installed on the owner's devices.
- **sso**: Caddy snippet `import sso <groups>` = forward auth to oauth2-proxy.
