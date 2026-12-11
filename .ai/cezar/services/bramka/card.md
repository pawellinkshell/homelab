---
type: Module
description: Read-only Caddy gate through which agents read Immich, Paperless, the PVE API and HA without holding app credentials; plus the allow-listed HA admin door :8206.
service: bramka
domain: platform
code_refs: [deploy/bramka/**, deploy/zapora-agentow/**, scripts/smoke/smoke.py, scripts/smoke/zapora.py, scripts/agent/ha-admin, .ai/cezar/services/bramka/events.yaml, .ai/cezar/services/bramka/invariants.yaml, .ai/cezar/services/bramka/agent.yaml]
docs: [docs/bramka-podgladu.md, docs/logowanie.md]
generated: {by: claude-code/homelab, at: 2026-12-11T14:00:00Z}
stale_after: "2027-02-11"
sources:
  - {id: c-ops, resource: "https://github.com/pawellinkshell/homelab/blob/main/deploy/bramka/ha_admin.py#L256-L298", x-homelab-sha: "14a12005c2a9"}
---
# Agent gate (bramka podglądu)
Infra compute card (tier 0): [infra/compute/bramka](../../../infra/compute/bramka/card.md).

Generated facts: `generated.md`; rules: `invariants.yaml`; events: `events.yaml`; agent: `agent.yaml`.

## Facts
- CT 108 (facts: compute card): `bramka.service` runs `docker compose` from `/usr/local/lib/bramka` with `/etc/bramka/bramka.env`; changes via `ssh pve-op deploy bramka`. Image `caddy:2.11.9-alpine` pinned by digest, read-only rootfs, user 1000, no caps.
- Merge class C (`deploy/bramka/**` in automerge OWNER_ONLY_PREFIXES and CODEOWNERS; not in pve-op `[apps]`, Renovate automerge or renowacja AUTO): root installs it in a CT the agent cannot enter.
- Ports on `192.168.51.25`: 8200 `/zdrowie` (no token, Homepage + smoke) and `/zdrowie/<app>` (HOM-247: one fixed health path per app, snippet `zdrowie_aplikacji`; GET/HEAD, Authorization/Cookie/X-Forwarded-* dropped, query stripped; names: homepage hoststats immich paperless firefly firefly-api poczta jellyfin navidrome spliit filebrowser homeassistant beszel gatus pocket-id sso pytania wiedza wiedza-strona; `wiedza-strona` returns the whole static OKF page, HOM-453), 8201 Immich, 8202 Paperless, 8203 PVE API (`https://192.168.51.10:8006`, TLS pinned to the PVE root CA inlined as `trust_der`, valid to 2036-10-21), 8204 Home Assistant (`192.168.51.11:80`), 8206 HA admin allow-list (below), 8207 Homepage panel read-only (HOM-554: CT 109 `:3000`, no credential, GET/HEAD, Host rewritten; for the agent browser). 8208–8218 app start pages, same rules (HOM-620, snippet `podglad`; list: `docs/bramka-podgladu.md`).
- Order per request: source IP .15/.16 else 403 → `Authorization: Bearer <host token>` else 401 (HOM-592: host token only from its IP; internal `BRAMKA_TOKEN` from 127.0.0.1 or a host without its own) → read method (GET/HEAD; Immich also POST `/api/search/{metadata,smart,random,statistics}`; method-override headers and `Upgrade`/WebSocket refused) else 403 → service credential present else 503.
- The gate strips the agent's Authorization and Cookie, adds its own read-only credential, strips Set-Cookie. All 403/401/503 bodies start with „Bramka podglądu:” (smoke tells gate refusals from app errors by it).
- Credentials in CT 108 `/etc/bramka/bramka.env` (root 0600; only the owner writes it, `pct exec 108`, then restart `bramka.service`): `BRAMKA_TOKEN` (internal), `BRAMKA_TOKEN_CT103`/`_CT104` (= `bramka-token` file in CT 103/104; no per-role tokens, roles share an account, HOM-587), `IMMICH_KLUCZ` (owner: `*.read` plus `asset.view`, `asset.download`, else thumbnails/originals 403), `PAPERLESS_TOKEN` (account `bramka`, view_* via Paperless `konto-podgladu.py` profile `bramka`), `PVE_TOKEN` (owner: `bramka@pve!podglad`, PVEAuditor), `HA_ADMIN_TOKEN` (HA admin long-lived token, only for :8206; HOM-354), `HA_TOKEN` (long-lived token of non-admin user `bramka`; HA has no read-only role, any user can call services; set 2026-12-05, HOM-247). Empty value = 503, smoke SKIP.
- 8206 HA admin (HOM-354, owner 2026-11-18): the gate's only write door. Caddy: source CT 103 only (not 104, not 127.0.0.1; :8299 regex `82(0[0-47-9]|1[0-8])` keeps the browser on 8200–8204 and 8207–8218), agent token, no Upgrade, body ≤64 KB → container `ha-admin` (`deploy/bramka/ha_admin.py`, alpine stdlib, read-only, user 1000, no port) `POST /ha` with one HA websocket command as JSON. Allow-list `OPERACJE`[^c-ops]: `config/{area,device,entity}_registry/list`, `homeassistant/expose_entity/list`, `config/area_registry/update` (area_id+aliases), `config/entity_registry/update` (entity_id + aliases, area_id and/or name), `homeassistant/expose_entity` (assistants `["conversation"]` only); HOM-357/477/651/652: `get_states` (light.* + colour attrs, Hue smart scenes, „Barwa …” sensors, adaptive switches; HOM-1471 exact ids, read-only: strip plug `switch.aqara_power_plug_h2_eu_2` state + last_changed, automations `automation.asus_wlacz_listwe_przed_wybudzeniem_hom_602` / `…_asus_a_hom_20` state + last_triggered), `config_entries/get` (domain `template`), `call_service` (light or `switch.swiatlo_adaptacyjne_*`, turn_on/off; light.turn_on `service_data`: kelvin 2000–6535, brightness_pct) and gate-built template helpers `bramka/swiatlo_pomieszczenia` (room light „Światło …”), `bramka/barwa_pomieszczenia` (sensor „Barwa …”), `bramka/swiatlo_adaptacyjne` (switch); gate writes all templates, existing title → options flow; `…/usun` „Światło …”/„Barwa …” only; [smart-home-lights](../../../okf/smart-home-lights.md). HOM-265 added `config/area_registry/create` (name only), `config/device_registry/update` (device_id + area_id and/or name_by_user), `lovelace/dashboards/list`, `lovelace/dashboards/create` (`dashboard-dom`, „Dom”, `mdi:…`, require_admin false) and `lovelace/config` / `lovelace/config/save` (url_path `dashboard-dom` only; config keys title+views, recursive check: card types `^[a-z]+(-[a-z]+)*$` minus iframe/webpage/markdown, no perform_action/service/data/target/url/confirmation keys, actions only more-info/toggle/navigate/none (navigation_path starts with `/`), no Jinja, strings ≤300, depth ≤12; log: sha256 and size of the config). HOM-20: the same op also writes `hom020_asus_listwa_wylacz` (optional `webhook_wylacz_id`, default `ASUS_LISTWA_WYLACZ_WEBHOOK`; webhook → plug OFF, HA time condition refuses 01:40–05:00; on and off ids must differ). HOM-602: `bramka/listwa_asus` (optional webhook_id `^[A-Za-z0-9_-]{32,64}$`, default `ASUS_LISTWA_WEBHOOK` = wake script id → REST POST `…/automation/config/hom602_asus_listwa`, gate-built: local-only POST webhook + 01:45 → `switch.turn_on` `switch.aqara_power_plug_h2_eu_2`; log: 12-char sha256 of the id). HOM-421 `bramka/automatyka` (`nazwa`) → `automatyki/<nazwa>.json` (card smart-home-appliances). Unknown type/extra field 403, bad value 400, empty `HA_ADMIN_TOKEN` 503, HA error 422, HA down/bad token 502. Writes and refusals → `/var/log/bramka/ha-admin.log` (JSON, no tokens; reads not logged). CLI `scripts/agent/ha-admin --help`.
- 8206 HA webhook (HOM-1240): `POST /api/webhook/<HA_WEBHOOK_PR>` (exact URI; id only in `bramka.env`) → HA, no credential; other `/api/*` 403. User: `pr-powiadomienia`.
- Access log CT 108 `/var/log/bramka/dostep.log` (JSON, 5×10 MiB, Authorization redacted); field `agent` = `ct103`, `ct104`, `przegladarka`, `ct10x-wspolny` or empty.
- PBS (ASUS `.14:8007`) not in the gate (host up only ~01:55–04:47; later: `Audit` token, CA inline).
- Tools via the gate (HOM-247): smoke (all app checks via 8200/8201/8202; direct only DNS and Paperless MCP :8130), `scripts/finanse/paragony.py` (Paperless via 8202 unless PAPERLESS_TOKEN), `pve-diag` in CT 104 (8203 when `~/.config/homelab/bramka-token` exists, else direct). `scripts/smoke/test_smoke.py` fails if a smoke HTTP check leaves the allowed ports.
- Egress firewall for CT 103/104: `deploy/zapora-agentow/` (PVE `103.fw`/`104.fw`, `cluster.fw` enable + policy ACCEPT, `host.fw` enable 0; owner installs from the pve-op mirror; steps, tests: README). On since 2026-12-05. `zapora.py` probes them; `test_zapora.py` keeps probes and .fw in sync.
- Bypasses no firewall closes: `ssh docker` (stays, owner 2026-12-05) (docker group = root in CT 101: app data, not the gate credentials) and CT 104's Tailscale node (tailnet ACL).
- Web UIs (cookie login) show only their login page.
- 8205 = agent browser MCP, 127.0.0.1 = its proxy :8299 (sources allowed besides .15/.16); see [agent-browser](../../../okf/agent-browser.md).

## Do
1. New service without a gate credential: one `import zdrowie_aplikacji <name> <host:port> <path>` line under :8200 and `f"{ZDROWIE}/<name>"` in smoke. New service with one: add a port block in `Caddyfile` (import `wejscie`, `@zapis`, `@brak_danych`, `route { import odmowy … }`), a `BRAMKA`/`BRAMKA_ZAPIS` entry in `scripts/smoke/smoke.py` (copy to `deploy/smoke/`), a row in `docs/bramka-podgladu.md`, port in `docs/service-addresses.md` and `network-ip` card.
2. Validate without a local binary: `ssh docker 'docker run --rm -i caddy:2.11.9-alpine sh -c "cat > /tmp/C; caddy validate --adapter caddyfile --config /tmp/C" # HOM-xx' < deploy/bramka/Caddyfile` (needs env vars set with `-e`).
3. Deploy after the owner merge: `ssh pve-op deploy-diff bramka`, `ssh pve-op deploy bramka`, then `python3 scripts/smoke/smoke.py bramka` and `python3 scripts/smoke/e2e.py` (no automatic rollback: on ❌ revert PR).

## Don't
- Never point an agent tool or smoke check at an app port directly; use the gate (the firewall will refuse it). New exception = rule in `deploy/zapora-agentow/10x.fw` + `zapora.py` + README row, owner installs (latest: CT 103 → CT 104 `:22` for Langfuse, HOM-1433).
- Never give the gate a write-capable credential while the egress firewall is off; the method filter is the second lock, not the first. Sole exception: `HA_ADMIN_TOKEN`, used only by `ha-admin` behind its allow-list (owner 2026-11-18, HOM-354).
- Never widen `OPERACJE` in `ha_admin.py` (other services or domains, free-form actions/templates, automations, restart, users, add-ons, area renames, deletes) without a new owner decision (light on/off and room lights: HOM-357; area create, device area/name, the single `dashboard-dom`: HOM-265; repo automations: HOM-421); never let :8206 accept CT 104 or the browser proxy.
- Never read `bramka.env` or give the agent an account, ssh or Docker in CT 108; key presence shows only in `utworz-ct.sh` output (set/empty).
- Never add a POST to the allowlist unless the app documents it as read-only (search).
- Never ship `.env`/`.pem` through the manifest; inline public certs.

## Check
- `python3 scripts/smoke/smoke.py bramka`: read ✅ per service, write blocked ✅ (403 with the gate mark), `ha-admin odczyt`/`dozwolone` (⏭️ without HA_ADMIN_TOKEN), `poza listą` 400/403 with the mark.
- `ssh pve-op status 108 bramka.service`, `ssh pve-op logs 108 bramka.service`; `curl -s http://192.168.51.25:8200/zdrowie`.

- Beszel agent (HOM-562): `beszel-agent` `192.168.51.25:45876` (hub key only; `KEY=` in `/usr/local/lib/bramka/beszel-agent.env`, owner-made, outside the repo) + `beszel-proxy` (read-only Docker, internal network `obrazy`). The key file must exist before deploy: without `KEY` the agent crash-loops and the deploy fails.

## Glossary
- **bramka podglądu**: the read-only gate in CT 108; refusals start with „Bramka podglądu:”.
- **OPERACJE**: allow-list of HA websocket commands in `ha_admin.py` (:8206).
- **zdrowie_aplikacji**: Caddy snippet for one fixed upstream health path per app (:8200).
