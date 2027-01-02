---
type: Module
description: Headless Chromium (Playwright MCP) for agents that sees only the read-only gate; how to look at a service page cheaply.
domain: agent-factory
code_refs: [.ai/platform/engine/bramka/kod/docker-compose.yml, .ai/platform/engine/bramka/kod/Caddyfile, .ai/platform/services/smoke/kod/e2e.py, .ai/platform/engine/orca/kod/homelab-mcp-przegladarka]
docs: [.ai/platform/engine/bramka/kod/README.md]
generated: {by: claude-code/homelab, at: 2026-12-30T23:31:27Z}
stale_after: "2027-02-12"
---
# Agent browser (Playwright MCP behind the gate)

## Facts
- Container `przegladarka` in the gate stack `bramka` (CT 108 `bramka`, 192.168.51.25, HOM-309), image `mcr.microsoft.com/playwright/mcp` pinned by digest (updated by owner-merged Renovate PRs + `ssh pve-op deploy bramka`; WUD in CT 101 does not see CT 108). Headless Chromium, `--isolated` (profile in memory: every MCP session starts clean, nothing to back up), 1.5 GiB RAM, ~300 MiB per session.
- Drive it: MCP over HTTP `http://192.168.51.25:8205/mcp`, same source (CT 103/104) and `Bearer <bramka-token>` rules as the gate ports. MCP server name in CT 103: `przegladarka` (user scope, `headersHelper` reads `~/.config/homelab/bramka-token`).
- What it can open: only `http://192.168.51.25:8200`–`8204` and `8207`–`8218` (the gate; 8208–8218 = app start pages without credential, HOM-620), same URLs as for curl. Internal Docker network `10.205.0.0/29` (gate .2, browser .3), no route, no DNS, bridge without address (`gateway_mode_ipv4: isolated`); every request goes via the gate's unpublished `:8299` proxy, which re-sends plain HTTP for ports 8200–8204 and 8207–8218 to `127.0.0.1` with the internal `BRAMKA_TOKEN` (log `agent` = `przegladarka`, HOM-592) and refuses the rest („przeglądarka agentów sięga tylko bramki”), including the HA admin door :8206 (HOM-354; e2e probe „zmiany HA (:8206)”). HTTPS fails with `ERR_TUNNEL_CONNECTION_FAILED`.
- Static pages it can view whole through the gate: `http://192.168.51.25:8200/zdrowie/wiedza-strona` (the OKF card graph, card [wiedza](wiedza.md), HOM-453); a click on a card only changes `#karta=<id>`, so it works without other URLs.
- Homepage panel (HOM-554): `http://192.168.51.25:8207/` = CT 109 `192.168.51.26:3000`, no credential (no LAN login), GET/HEAD, Host rewritten for `HOMEPAGE_ALLOWED_HOSTS`. Rows `custom.js` fetches by absolute URL (hoststats `:8080` summary/finance, claude-gate `:8765`) stay empty: :8299 refuses them. CT 103/104 firewall (`.ai/platform/engine/zapora-agentow/kod`) needs no change: the browser reaches 8207 inside CT 108.
- Read-only by the gate: a click that sends POST/PUT gets the gate's 403.
- Pages: Paperless, PVE and HA UIs log in with their own form + session cookie, and the gate drops cookies, so the browser sees their login page; read their data via the API (see [agent-gate](../platform/engine/bramka/card.md)). Immich UI ignores `x-api-key`: the SvelteKit app checks its own auth cookie client-side and redirects to `/auth/login` (HOM-310), so the agent sees the Immich login page; read photos via `/api/...`.
- `browser_navigate` writes its snapshot to a file inside the container (`/tmp/wyniki`); call `browser_snapshot` (no `filename`) to get it inline.
- E2E smoke: `.ai/platform/services/smoke/kod/e2e.py` (stack `przegladarka`, smoke.py result format): start page of each gate service shows an expected element (503 „brak danych logowania” = SKIP) and the escape attempts in `ZAKAZANE` are refused (internet, LAN outside the gate, HA admin door, HTTPS, an app's own CT 101 address). A new-port page whose `/` the gate refuses because it redirects past the gate is retried once at `/login` (Firefly III, HOM-1485); a gate refusal ends `navigate()`'s render wait at once. `smoke.py` loads it as stack `przegladarka` (30-min `smoke.json` tile, `.ai/platform/services/smoke/kod` installs `e2e.py`). HOM-561 level A: a page also fails on a console error or a failed/5xx request from its own origin (`page_errors`; other origins = sandbox, 4xx, `ERR_ABORTED`, permissions-policy and message-less `[ERROR] undefined @` lines ignored, HOM-1342, Grafana's OpenFeature provider error and HA's login-flow POST refused by the gate, HOM-620); then the page sends POST/PUT/DELETE to `/zz-e2e-zapis` via `browser_evaluate` and each must get the gate's 403 (`write_probe`, not on :8200 nor wiedza, whose CSP blocks the fetch, HOM-1342; in-browser, so CT 103 needs no extra port); no clicks, no login. `STOSY` maps stack/component → checks, `e2e.py --stos <x>` runs one, `wdroz.py` runs it every attempt after deploy (❌ = rollback, browser down = SKIP); `BEZ_E2E` gives the reason for every other `[apps]` stack and `[deploy]` component (`test_smoke.py` E2eCoverage). Known parked failures go under `oczekiwane` in `.ai/platform/services/smoke/kod/smoke.json` (FAIL shown as SKIP; empty since HOM-310). Client-side apps render after load: `navigate()` re-snapshots up to `RENDER_WAIT` (10 s) while the tree is empty or the expected element is missing; MCP users do the same (wait, then `browser_snapshot`). Orca (CT 104) gets the MCP server from `.ai/platform/engine/orca/kod/homelab-mcp-przegladarka` (run by `homelab-repo-sync`, needs `~dev/.config/homelab/bramka-token`) (HOM-256).

## Do
0. Visual acceptance is the agent's job (owner 2026-11-24, HOM-554): screenshots at 1440 and 390 px (`browser_resize` 1440×900 / 390×844, `browser_take_screenshot` with `fullPage`), attached to the issue (Linear `prepare_file_upload`). Never park a „make a screenshot” ask on the owner; if the page is out of reach, open an issue to bring it behind the gate.
1. Look at a page: `browser_navigate` → `browser_snapshot` (accessibility tree: roles, names, text, refs). Narrow with `target` (a ref or selector) or `depth` when the page is big.
2. Interact by `ref` from the snapshot (`browser_click`, `browser_type`); read again with `browser_snapshot`.
3. Close with `browser_close` when done (frees the context).
4. Without MCP (scripts, Orca): `python3 .ai/platform/services/smoke/kod/e2e.py --pokaz <url>` prints the snapshot.
5. New gate service (or port like 8207): of a stack with `module.yaml`: `smoke.e2e` there (`write_probe: false` when the page's CSP makes the browser refuse every fetch), then `python3 .ai/platform/engine/okf/kod/module_contracts.py --write` (HOM-1027); without an owner: add its start page and expected pattern to `STRONY` in `e2e.py`, map its stack in `STOSY` (and drop it from `BEZ_E2E`); the `:8299` proxy regex `82(0[0-47-9]|1[0-8])`, the compose port list and `e2e.py` test need the new port.

## Don't
- No screenshots by default (layout tickets excepted, see Do 0): a snapshot costs ~1–5k tokens as text, a screenshot ~1.5k tokens per image and tells less. Take `browser_take_screenshot` only when the look itself is the question (layout, colours), at most one per page, and say why.
- Never `browser_snapshot` in a loop or after every small step; one per page state.
- Never enable `--caps` vision/devtools/pdf or publish `:8299`; never add the browser to the default network (it would get LAN and internet).
- Never try to reach a service around the gate from the browser; the refusal is the intended result.

## Check
- `python3 .ai/platform/services/smoke/kod/e2e.py`: pages ✅ or ⏭️, every „zablokowany” ✅.
- `~/.local/bin/claude mcp get przegladarka` → Connected.
