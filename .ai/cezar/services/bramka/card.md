---
type: Module
description: Read-only Caddy gate through which agents read Immich, Paperless, the PVE API (and HA, on hold) without holding app credentials; plus the allow-listed HA admin door :8206.
service: bramka
domain: platform
code_refs: [deploy/bramka/**, deploy/zapora-agentow/**, scripts/smoke/smoke.py, scripts/smoke/zapora.py, scripts/agent/ha-admin, .ai/cezar/services/bramka/events.yaml, .ai/cezar/services/bramka/invariants.yaml, .ai/cezar/services/bramka/agent.yaml]
docs: [docs/bramka-podgladu.md, docs/logowanie.md]
generated: {by: claude-code/homelab, at: 2026-11-24T10:30:00Z}
stale_after: "2027-02-11"
sources:
  - {id: c-ops, resource: "https://github.com/pawellinkshell/homelab/blob/main/deploy/bramka/ha_admin.py#L189-L220", x-homelab-sha: "0e89b3990395"}
---
# Agent gate (bramka podglądu)

Generated facts: `generated.md`; rules: `invariants.yaml`; events: `events.yaml`; agent: `agent.yaml`.

## Facts
- CT 108 `bramka` (192.168.51.25, HOM-309): no agent account, ssh masked. Docker (download.docker.com) + `bramka.service` runs `docker compose` from `/usr/local/lib/bramka` with `/etc/bramka/bramka.env`; installed once by `deploy/bramka/utworz-ct.sh` (owner, lane 3), changes via `ssh pve-op deploy bramka`. Image `caddy:2.11.9-alpine` pinned by digest, read-only rootfs, user 1000, no caps.
- Merge class C (`deploy/bramka/**` in automerge OWNER_ONLY_PREFIXES and CODEOWNERS; not in pve-op `[apps]`, Renovate automerge or renowacja AUTO): root installs it in a CT the agent cannot enter.
- Ports on `192.168.51.25`: 8200 `/zdrowie` (no token, Homepage + smoke) and `/zdrowie/<app>` (HOM-247: one fixed upstream health path per app, snippet `zdrowie_aplikacji`; GET/HEAD only, Authorization/Cookie/X-Forwarded-* dropped, query stripped; names: homepage hoststats immich paperless firefly firefly-api poczta jellyfin navidrome spliit filebrowser homeassistant beszel gatus pocket-id sso pytania wiedza wiedza-strona; `wiedza-strona` returns the whole static OKF page, HOM-453), 8201 Immich, 8202 Paperless, 8203 PVE API (`https://192.168.51.10:8006`, TLS pinned to the PVE root CA inlined as `trust_der`, valid to 2036-10-21), 8204 Home Assistant (`192.168.51.11:80`), 8206 HA admin allow-list (below), 8207 Homepage panel read-only (HOM-554: CT 109 `:3000`, no credential, GET/HEAD, Host rewritten; for the agent browser).
- Order per request: source IP .15/.16 else 403 → `Authorization: Bearer <BRAMKA_TOKEN>` else 401 → read method (GET/HEAD; Immich also POST `/api/search/{metadata,smart,random,statistics}`; method-override headers and `Upgrade`/WebSocket refused) else 403 → service credential present else 503.
- The gate strips the agent's Authorization and Cookie, adds its own read-only credential, strips Set-Cookie. All 403/401/503 bodies start with „Bramka podglądu:” (smoke uses it to tell gate refusals from app errors).
- Credentials in CT 108 `/etc/bramka/bramka.env` (root 0600; written only by the owner via `pct exec 108`, then `systemctl restart bramka.service`): `BRAMKA_TOKEN` (also CT 103 `~/.config/homelab/bramka-token`), `IMMICH_KLUCZ` (owner: `*.read` plus `asset.view`, `asset.download`, else thumbnails/originals 403), `PAPERLESS_TOKEN` (account `bramka`, view_* via `paperless-konto.py`), `PVE_TOKEN` (owner: `bramka@pve!podglad`, PVEAuditor), `HA_ADMIN_TOKEN` (HA admin long-lived token, only for :8206; HOM-354), `HA_TOKEN` (long-lived token of non-admin user `bramka`; HA has no read-only role, any user can call services; ON HOLD, stays empty until HOM-247). Empty value = 503, smoke SKIP.
- Until HOM-309 the gate ran in CT 101, where `ssh docker` could read its `.env`; keys from then are read-only (rotation optional). Now no agent path reaches the credentials; the HA token still waits for HOM-247 (egress firewall).
- 8206 HA admin (HOM-354, owner 2026-11-18): the gate's only write door. Caddy: source CT 103 only (not 104, not 127.0.0.1; :8299 regex `820[0-47]` keeps the browser on 8200–8204 and 8207), agent token, no Upgrade, body ≤64 KB → container `ha-admin` (`deploy/bramka/ha_admin.py`, python alpine, stdlib, read-only, user 1000, no published port) `POST /ha` with one HA websocket command as JSON. Allow-list `OPERACJE`[^c-ops]: `config/{area,device,entity}_registry/list`, `homeassistant/expose_entity/list`, `config/area_registry/update` (area_id+aliases), `config/entity_registry/update` (entity_id + aliases, area_id and/or name), `homeassistant/expose_entity` (assistants exactly `["conversation"]`); HOM-357 added `get_states` (gate returns light.* only: state, last_changed, friendly_name), `config_entries/get` (domain `template` only), `call_service` (domain `light`, `turn_on`/`turn_off`, target exactly `{"entity_id": [light.*]}`, no data) and gate-built room lights `bramka/swiatlo_pomieszczenia` (name „Światło …” + relay/lamp light ids → template light via the REST config flow; the gate writes all templates and actions; HOM-477: with level/set_level, an existing title → options flow update of that entry) / `…/usun` (template entries titled „Światło …” only). HOM-265 added `config/area_registry/create` (name only), `config/device_registry/update` (device_id + area_id and/or name_by_user), `lovelace/dashboards/list`, `lovelace/dashboards/create` (url_path `dashboard-dom`, title „Dom”, icon `mdi:…`, require_admin false) and `lovelace/config` / `lovelace/config/save` (url_path `dashboard-dom` only; config keys title+views, recursive check: card types `^[a-z]+(-[a-z]+)*$` minus iframe/webpage/markdown, no perform_action/service/data/target/url/confirmation keys, actions only more-info/toggle/navigate/none (navigation_path starts with `/`), no Jinja, strings ≤300, depth ≤12; the log stores only sha256 and size of the config). Unknown type or extra field 403, bad value 400, then `HA_ADMIN_TOKEN` empty 503, HA error 422, HA down/token rejected 502. Writes and refusals → `/var/log/bramka/ha-admin.log` (JSON, no tokens; reads not logged). Agent CLI `scripts/agent/ha-admin` (obszary, encje, alias-obszaru, alias-encji, obszar-encji, udostepnij, nazwa-encji, stany, swiatlo, swiatlo-pomieszczenia, swiatla-pomieszczen, usun-swiatlo-pomieszczenia, nowy-obszar, obszar-urzadzenia, nazwa-urzadzenia, panel-dom, raw).
- Access log CT 108 `/var/log/bramka/dostep.log` (JSON, 5×10 MiB); Caddy redacts Authorization.
- PBS (ASUS `.14:8007`) not in the gate: the host runs only ~01:55–04:47; add when needed (`Audit` token, PBS CA inline).
- Agent tools read through the gate (HOM-247): smoke (all app checks via 8200/8201/8202; direct only DNS and Paperless MCP :8130), `scripts/finanse/paragony.py` (Paperless via 8202 unless PAPERLESS_TOKEN), `pve-diag` in CT 104 (8203 when `~/.config/homelab/bramka-token` exists, else direct). `scripts/smoke/test_smoke.py` fails if a smoke HTTP check leaves the allowed ports.
- Egress firewall for CT 103/104: `deploy/zapora-agentow/` (PVE `103.fw`/`104.fw`, `cluster.fw` enable + policy ACCEPT, `host.fw` enable 0; owner installs, steps + test plan in its README). Not applied yet; until then CT 103/104 can reach app ports directly. Allowed LAN doors: DNS, 8200–8205 (8205 = agent browser), 8130, pve:22, ICMP; CT 103 also docker:22, Firefly 8100, Wyoming 10200/10300 (smoke `glos`, HOM-259), asus:22, cezar:80. `scripts/smoke/zapora.py` probes them (run in the CT); `test_zapora.py` keeps the probe lists and the .fw rules in sync.
- Bypasses the firewall cannot close: `ssh docker` (docker group = root in CT 101, reaches app data, no longer the gate credentials) and CT 104's Tailscale node (tailnet ACL).
- Web UIs (cookie login, Immich too: its web app ignores `x-api-key`, HOM-310) show only their login page through the gate; the agent browser (HOM-234) reads them as the accessibility tree.
- 8205 = agent browser MCP, 127.0.0.1 = its proxy :8299 (sources allowed besides .15/.16); see [agent-browser](../../../okf/agent-browser.md).

## Do
1. New service without a gate credential: one `import zdrowie_aplikacji <name> <host:port> <path>` line under :8200 and `f"{ZDROWIE}/<name>"` in smoke. New service with one: add a port block in `Caddyfile` (import `wejscie`, `@zapis`, `@brak_danych`, `route { import odmowy … }`), a `BRAMKA`/`BRAMKA_ZAPIS` entry in `scripts/smoke/smoke.py` (copy to `deploy/smoke/`), a row in `docs/bramka-podgladu.md`, port in `docs/service-addresses.md` and `network-ip` card.
2. Validate without a local binary: `ssh docker 'docker run --rm -i caddy:2.11.9-alpine sh -c "cat > /tmp/C; caddy validate --adapter caddyfile --config /tmp/C" # HOM-xx' < deploy/bramka/Caddyfile` (needs env vars set with `-e`).
3. Deploy after the owner merge: `ssh pve-op deploy-diff bramka`, `ssh pve-op deploy bramka`, then `python3 scripts/smoke/smoke.py bramka` and `python3 scripts/smoke/e2e.py` (no automatic rollback: on ❌ revert PR).

## Don't
- Never point an agent tool or smoke check at an app port directly; use the gate (the firewall will refuse it). New exception = rule in `deploy/zapora-agentow/10x.fw` + `zapora.py` + README row, owner installs (latest: CT 103 → Langfuse `192.168.51.27:3000`, HOM-519).
- Never give the gate a credential that can write (HA_TOKEN on :8204 included) before HOM-247; the method filter is the second lock, not the first. Sole exception: `HA_ADMIN_TOKEN`, used only by `ha-admin` behind its allow-list (owner 2026-11-18, HOM-354).
- Never widen `OPERACJE` in `ha_admin.py` (other services or domains, free-form actions/templates, automations, restart, users, add-ons, area renames, deletes) without a new owner decision (light on/off and room lights: HOM-357; area create, device area/name, the single `dashboard-dom`: HOM-265); never let :8206 accept CT 104 or the browser proxy.
- Never try to read `bramka.env` or give the agent an account, ssh or Docker access in CT 108; key presence is visible only in the `utworz-ct.sh` output (set/empty).
- Never add a POST to the allowlist unless the app documents it as read-only (search).
- Never ship `.env`/`.pem` through the manifest; inline public certs.

## Check
- `python3 scripts/smoke/smoke.py bramka`: read ✅ per service, write blocked ✅ (403 with the gate mark), `ha-admin odczyt` (⏭️ while HA_ADMIN_TOKEN empty) and `ha-admin poza listą` 403.
- `ssh pve-op status 108 bramka.service`, `ssh pve-op logs 108 bramka.service`; `curl -s http://192.168.51.25:8200/zdrowie`.

- Beszel agent (HOM-562): `beszel-agent` `192.168.51.25:45876` (hub key only; `KEY=` in `/usr/local/lib/bramka/beszel-agent.env`, owner-made, outside the repo) + `beszel-proxy` (read-only Docker, internal network `obrazy`). The agent browser sees none of it. The key file must exist before deploy: without `KEY` the agent crash-loops and the deploy fails.

## Glossary
- **bramka podglądu**: the read-only gate in CT 108; refusals start with „Bramka podglądu:”.
- **OPERACJE**: allow-list of HA websocket commands in `ha_admin.py` (:8206).
- **zdrowie_aplikacji**: Caddy snippet for one fixed upstream health path per app (:8200).
