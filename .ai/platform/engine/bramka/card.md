---
type: Module
description: Read-only Caddy gate through which agents read Immich, Paperless, the PVE API and HA without holding app credentials; plus the allow-listed HA admin door :8206.
domain: platform
code_refs: [.ai/platform/engine/bramka/kod/**, .ai/platform/engine/zapora-agentow/kod/**, .ai/platform/services/smoke/kod/smoke.py, .ai/platform/services/smoke/kod/zapora.py, .ai/platform/engine/bramka/agent/events.yaml, .ai/platform/engine/bramka/agent/invariants.yaml, .ai/platform/engine/bramka/agent/agent.yaml]
docs: [.ai/platform/engine/bramka/kod/README.md, .ai/modules/pocket-id/kod/README.md]
generated: {by: claude-code/homelab, at: 2027-01-02T01:13:00Z}
stale_after: "2027-02-11"
---
# Agent gate (bramka podglądu)
Infra compute card (tier 0): [infra/compute/bramka](../../../infra/compute/bramka/card.md).

Agent files (`agent.yaml`, `events.yaml`, `invariants.yaml`) sit in `agent/` next to this card, the generated facts in [generated.md](generated.md) (HOM-1794).

## Facts
- CT 108 (facts: compute card): `bramka.service` runs `docker compose` from `/usr/local/lib/bramka` with `/etc/bramka/bramka.env`; changes via `ssh pve-op deploy bramka`. Image `caddy:2.11.9-alpine` pinned by digest, read-only rootfs, user 1000, no caps.
- Merge class C (`.ai/platform/engine/bramka/kod/**` in automerge OWNER_ONLY_PREFIXES and CODEOWNERS; not in pve-op `[apps]`, Renovate automerge or renowacja AUTO): root installs it in a CT the agent cannot enter.
- Ports on `192.168.51.25`: 8200 `/zdrowie` (no token, Homepage + smoke) and `/zdrowie/<app>` (HOM-247: one fixed health path per app, snippet `zdrowie_aplikacji`; GET/HEAD, Authorization/Cookie/X-Forwarded-* dropped, query stripped; names: homepage hoststats immich paperless firefly firefly-api poczta jellyfin navidrome spliit filebrowser homeassistant beszel gatus pocket-id sso pytania wiedza wiedza-strona; `wiedza-strona` returns the whole static OKF page, HOM-453), 8201 Immich, 8202 Paperless, 8203 PVE API (`https://192.168.51.10:8006`, TLS pinned to the PVE root CA inlined as `trust_der`, valid to 2036-10-21), 8204 Home Assistant (`192.168.51.11:80`), 8206 HA admin allow-list (below), 8207 Homepage panel read-only (HOM-554: CT 109 `:3000`, no credential, GET/HEAD, Host rewritten; for the agent browser). 8208–8218 app start pages, same rules (HOM-620, snippet `podglad`; list: `.ai/platform/engine/bramka/kod/README.md`).
- Order per request: source IP .15/.16 else 403 → `Authorization: Bearer <host token>` else 401 (HOM-592: host token only from its IP; internal `BRAMKA_TOKEN` from 127.0.0.1 or a host without its own) → read method (GET/HEAD; Immich also POST `/api/search/{metadata,smart,random,statistics}`; method-override headers and `Upgrade`/WebSocket refused) else 403 → service credential present else 503.
- The gate strips the agent's Authorization and Cookie, adds its own read-only credential, strips Set-Cookie. All 403/401/503 bodies start with „Bramka podglądu:” (smoke tells gate refusals from app errors by it).
- Credentials in CT 108 `/etc/bramka/bramka.env` (root 0600; only the owner writes it, `pct exec 108`, then restart `bramka.service`): `BRAMKA_TOKEN` (internal), `BRAMKA_TOKEN_CT103`/`_CT104` (= `bramka-token` file in CT 103/104; no per-role tokens, roles share an account, HOM-587), `IMMICH_KLUCZ` (owner: `*.read` plus `asset.view`, `asset.download`, else thumbnails/originals 403), `PAPERLESS_TOKEN` (account `bramka`, view_* via Paperless `konto-podgladu.py` profile `bramka`), `PVE_TOKEN` (owner: `bramka@pve!podglad`, PVEAuditor), `HA_ADMIN_TOKEN` (HA admin long-lived token, only for :8206; HOM-354), `HA_TOKEN` (long-lived token of non-admin user `bramka`; HA has no read-only role, any user can call services; set 2026-12-05, HOM-247). Empty value = 503, smoke SKIP.
- 8206 HA admin (HOM-354, owner 2026-11-18): the gate's only write door, source CT 103 only, allow-list `OPERACJE` in `.ai/platform/engine/bramka/kod/ha_admin.py`, CLI `.ai/platform/engine/bramka/kod/ha-admin`; facts: [ha-admin](../../../okf/ha-admin.md).
- 8206 HA webhook (HOM-1240): `POST /api/webhook/<HA_WEBHOOK_PR>` (exact URI; id only in `bramka.env`) → HA, no credential; other `/api/*` 403. User: `pr-powiadomienia`.
- Access log CT 108 `/var/log/bramka/dostep.log` (JSON, 5×10 MiB, Authorization redacted); field `agent` = `ct103`, `ct104`, `przegladarka`, `ct10x-wspolny` or empty.
- PBS (ASUS `.14:8007`) not in the gate (host up only ~01:00–04:47; later: `Audit` token, CA inline).
- Tools via the gate (HOM-247): smoke (all app checks via 8200/8201/8202; direct only DNS and Paperless MCP :8130), `.ai/modules/firefly/kod/finanse/paragony.py` (Paperless via 8202 unless PAPERLESS_TOKEN), `pve-diag` in CT 104 (8203 when `~/.config/homelab/bramka-token` exists, else direct). `.ai/platform/services/smoke/kod/test_smoke.py` fails if a smoke HTTP check leaves the allowed ports.
- Egress firewall for CT 103/104: `.ai/platform/engine/zapora-agentow/kod/` (PVE `103.fw`/`104.fw`, `cluster.fw` enable + policy ACCEPT, `host.fw` enable 0; `103.fw` by `pve-op deploy zapora-agentow`, the rest by the owner from the pve-op mirror; part [zapora-agentow](../zapora-agentow/card.md)). On since 2026-12-05. `zapora.py` probes them; `test_zapora.py` keeps probes and .fw in sync.
- Bypasses no firewall closes: `ssh docker` (stays, owner 2026-12-05) (docker group = root in CT 101: app data, not the gate credentials) and CT 104's Tailscale node (tailnet ACL).
- Web UIs (cookie login) show only their login page.
- 8205 = agent browser MCP, 127.0.0.1 = its proxy :8299 (sources allowed besides .15/.16); see [agent-browser](../../../okf/agent-browser.md).

## Do
1. New service without a gate credential: a `url` offer with `health` in its `module.yaml` (offer name = route name), the `exports` of its domain, a row in the binding `platform/engine/bramka/health` of `.ai/domains/wiring.yaml` (start page: also `…/start-pages`, at the end: ports go by position from 8208), then `module_contracts.py --write` and `.ai/platform/engine/bramka/kod/trasy.py --write`, and the address in the literal list of `test_trasy.py` (class C on purpose); `f"{ZDROWIE}/<name>"` in smoke. Never edit `zdrowie.caddy` or `strony.caddy` by hand, never put a module route in `Caddyfile` itself. New service with one: add a port block in `Caddyfile` (import `wejscie`, `@zapis`, `@brak_danych`, `route { import odmowy … }`), `smoke.e2e.port` and `smoke.gate` in the unit's `module.yaml` (a unit without one: `BRAMKA` in `.ai/platform/services/smoke/kod/smoke.py`), a row in `.ai/platform/engine/bramka/kod/README.md`, port in `.ai/infra/nodes/network/kod/README.md` and `network-ip` card.
2. Validate without a local binary: `tar -C .ai/platform/engine/bramka/kod -cf - Caddyfile zdrowie.caddy strony.caddy | ssh docker 'docker run --rm -i caddy:2.11.9-alpine sh -c "tar -xf - -C /tmp; caddy validate --adapter caddyfile --config /tmp/Caddyfile" # HOM-xx'` (needs env vars set with `-e`).
3. Deploy after the owner merge: `ssh pve-op deploy-diff bramka`, `ssh pve-op deploy bramka`, then `python3 .ai/platform/services/smoke/kod/smoke.py bramka` and `python3 .ai/platform/services/smoke/kod/e2e.py` (no automatic rollback: on ❌ revert PR).

## Don't
- Never point an agent tool or smoke check at an app port directly; use the gate (the firewall will refuse it). New exception = rule in `.ai/platform/engine/zapora-agentow/kod/10x.fw` + `zapora.py` (app doors: from the unit's `module.yaml`) + README row; `103.fw` by `pve-op deploy zapora-agentow` after the owner's class C merge, `104.fw` by the owner (latest: CT 103 → CT 104 `:22` for Langfuse, HOM-1433).
- Never give the gate a write-capable credential while the egress firewall is off; the method filter is the second lock, not the first. Sole exception: `HA_ADMIN_TOKEN`, used only by `ha-admin` behind its allow-list (owner 2026-11-18, HOM-354).
- Never widen `OPERACJE` in `ha_admin.py` (other services or domains, free-form actions/templates, automations, restart, users, add-ons, area renames, deletes) without a new owner decision (light on/off and room lights: HOM-357; area create, device area/name, the single `dashboard-dom`: HOM-265; repo automations: HOM-421); never let :8206 accept CT 104 or the browser proxy.
- Never read `bramka.env` or give the agent an account, ssh or Docker in CT 108; key presence shows only in `utworz-ct.sh` output (set/empty).
- Never add a POST to the allowlist unless the app documents it as read-only (search).
- Never ship `.env`/`.pem` through the manifest; inline public certs.

## Check
- `python3 .ai/platform/services/smoke/kod/smoke.py bramka`: read ✅ per service, write blocked ✅ (403 with the gate mark), `ha-admin odczyt`/`dozwolone` (⏭️ without HA_ADMIN_TOKEN), `poza listą` 400/403 with the mark. The four :8206 checks run from CT 103 only; elsewhere (CT 104) they are ⏭️ because `104.fw` refuses :8206 (HOM-354, HOM-1939).
- `ssh pve-op status 108 bramka.service`, `ssh pve-op logs 108 bramka.service`; `curl -s http://192.168.51.25:8200/zdrowie`.

- Beszel agent (HOM-562): `beszel-agent` `192.168.51.25:45876` (hub key only; `KEY=` in `/usr/local/lib/bramka/beszel-agent.env`, owner-made, outside the repo) + `beszel-proxy` (read-only Docker, internal network `obrazy`). The key file must exist before deploy: without `KEY` the agent crash-loops and the deploy fails.

## Glossary
- **bramka podglądu**: the read-only gate in CT 108; refusals start with „Bramka podglądu:”.
- **OPERACJE**: allow-list of HA websocket commands in `ha_admin.py` (:8206).
- **zdrowie_aplikacji**: Caddy snippet for one fixed upstream health path per app (:8200).
