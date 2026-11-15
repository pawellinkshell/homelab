---
type: Module
description: Read-only Caddy gate through which agents read Immich, Paperless, the PVE API (and HA, on hold) without holding app credentials.
code_refs: [deploy/bramka/**, deploy/zapora-agentow/**, scripts/smoke/smoke.py, scripts/smoke/zapora.py]
docs: [docs/bramka-podgladu.md, docs/logowanie.md]
updated: 2026-11-15 (HOM-259, HOM-249, HOM-234, HOM-247, HOM-233)
stale_after: 2027-02-11T00:00:00Z
---
# Agent gate (bramka podglądu)

## Facts
- CT 101 `/opt/bramka`, stack `bramka` (app-deploy), image `caddy:2.11.9-alpine` pinned by digest, read-only rootfs, user 1000, no caps.
- Merge class B (app stack, `scripts/agent/automerge` APP_STACKS); the read-only app credentials are the first lock, so a gate change cannot grant writes by itself.
- Ports on `192.168.51.12`: 8200 `/zdrowie` (no token, Homepage + smoke) and `/zdrowie/<app>` (HOM-247: one fixed upstream health path per app, snippet `zdrowie_aplikacji`; GET/HEAD only, Authorization/Cookie/X-Forwarded-* dropped, query stripped; names: homepage hoststats immich paperless firefly firefly-api poczta jellyfin navidrome spliit filebrowser homeassistant beszel gatus), 8201 Immich, 8202 Paperless, 8203 PVE API (`https://192.168.51.10:8006`, TLS pinned to the PVE root CA inlined as `trust_der`, valid to 2036-10-21), 8204 Home Assistant (`192.168.51.11:80`).
- Order per request: source IP .15/.16 else 403 → `Authorization: Bearer <BRAMKA_TOKEN>` else 401 → read method (GET/HEAD; Immich also POST `/api/search/{metadata,smart,random,statistics}`; method-override headers and `Upgrade`/WebSocket refused) else 403 → service credential present else 503.
- The gate strips the agent's Authorization and Cookie, adds its own read-only credential, strips Set-Cookie. All 403/401/503 bodies start with „Bramka podglądu:” (smoke uses it to tell gate refusals from app errors).
- Credentials in `/opt/bramka/.env` (600): `BRAMKA_TOKEN` (also CT 103 `~/.config/homelab/bramka-token`), `IMMICH_KLUCZ` (owner: `*.read` plus `asset.view`, `asset.download`, else thumbnails/originals 403), `PAPERLESS_TOKEN` (account `bramka`, view_* via `paperless-konto.py`), `PVE_TOKEN` (owner: `bramka@pve!podglad`, PVEAuditor), `HA_TOKEN` (long-lived token of non-admin user `bramka`; HA has no read-only role, any user can call services; ON HOLD, stays empty until HOM-247). Empty value = 503, smoke SKIP.
- An agent with `ssh docker` (docker group in CT 101) CAN read `/opt/bramka/.env` and `docker inspect` the env: the gate keeps credentials out of agent tools, not out of a determined agent. So the gate gets only credentials that cannot write by themselves. Isolation (root-owned `.env`, no docker group, egress rules): HOM-247.
- Access log `/opt/bramka/logi/dostep.log` (JSON, 5×10 MiB); Caddy redacts Authorization.
- PBS (ASUS `.14:8007`) not in the gate: the host runs only ~01:55–04:47; add when needed (`Audit` token, PBS CA inline).
- Agent tools read through the gate (HOM-247): smoke (all app checks via 8200/8201/8202; direct only DNS and Paperless MCP :8130), `scripts/finanse/paragony.py` (Paperless via 8202 unless PAPERLESS_TOKEN), `pve-diag` in CT 104 (8203 when `~/.config/homelab/bramka-token` exists, else direct). `scripts/smoke/test_smoke.py` fails if a smoke HTTP check leaves the allowed ports.
- Egress firewall for CT 103/104: `deploy/zapora-agentow/` (PVE `103.fw`/`104.fw`, `cluster.fw` enable + policy ACCEPT, `host.fw` enable 0; owner installs, steps + test plan in its README). Not applied yet; until then CT 103/104 can reach app ports directly. Allowed LAN doors: DNS, 8200–8205 (8205 = agent browser), 8130, pve:22, ICMP; CT 103 also docker:22, Firefly 8100, Wyoming 10200/10300 (smoke `glos`, HOM-259), asus:22, cezar:80. `scripts/smoke/zapora.py` probes them (run in the CT); `test_zapora.py` keeps the probe lists and the .fw rules in sync.
- Bypasses the firewall cannot close: `ssh docker` (docker group = root in CT 101) and CT 104's Tailscale node (tailnet ACL). Credential isolation plan (A: gate in its own CT via pve-op deploy, recommended; B: agent out of the docker group): `docs/bramka-podgladu.md` „Plan: dane logowania bramki poza agentem”.
- Web UIs (cookie login, Immich too: its web app ignores `x-api-key`, HOM-310) show only their login page through the gate; the agent browser (HOM-234) reads them as the accessibility tree.
- 8205 = agent browser MCP, 127.0.0.1 = its proxy :8299 (sources allowed besides .15/.16); see agent-browser.

## Do
1. New service without a gate credential: one `import zdrowie_aplikacji <name> <host:port> <path>` line under :8200 and `f"{ZDROWIE}/<name>"` in smoke. New service with one: add a port block in `Caddyfile` (import `wejscie`, `@zapis`, `@brak_danych`, `route { import odmowy … }`), a `BRAMKA`/`BRAMKA_ZAPIS` entry in `scripts/smoke/smoke.py` (copy to `deploy/smoke/`), a row in `docs/bramka-podgladu.md`, port in `docs/service-addresses.md` and `network-ip` card.
2. Validate without a local binary: `ssh docker 'docker run --rm -i caddy:2.11.9-alpine sh -c "cat > /tmp/C; caddy validate --adapter caddyfile --config /tmp/C" # HOM-xx' < deploy/bramka/Caddyfile` (needs env vars set with `-e`).
3. Deploy: `python3 scripts/smoke/wdroz.py bramka` (app-deploy + smoke, rollback on FAIL).

## Don't
- Never point an agent tool or smoke check at an app port directly; use the gate (the firewall will refuse it). New exception = rule in `deploy/zapora-agentow/10x.fw` + `zapora.py` + README row, owner installs.
- Never give the gate a credential that can write (HA token included) before HOM-247; the method filter is the second lock, not the first.
- Never read `/opt/bramka/.env` or `docker inspect` the gate's env; check values with `grep -c '^NAME=.'`.
- Never add a POST to the allowlist unless the app documents it as read-only (search).
- Never mount a `.pem`/`.env` through the manifest (app-deploy refuses secret-like names); inline public certs.

## Check
- `python3 scripts/smoke/smoke.py bramka`: read ✅ per service, write blocked ✅ (403 with the gate mark).
- `ssh docker "grep -c '\"status\":403' /opt/bramka/logi/dostep.log"`.
