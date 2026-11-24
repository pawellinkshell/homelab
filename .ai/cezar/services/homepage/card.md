---
type: Module
description: Start panel with one tile per host and app, host stats and aggregate update tiles.
service: homepage
domain: platform
code_refs: [deploy/homepage/**, scripts/homepage/**, scripts/audyt/**, .claude/skills/frontend-design/**, .ai/cezar/services/homepage/events.yaml, .ai/cezar/services/homepage/invariants.yaml, .ai/cezar/services/homepage/agent.yaml]
docs: [deploy/homepage/README.md, docs/service-addresses.md]
generated: {by: claude-code/homelab, at: 2026-11-24T02:00:00Z}
stale_after: "2027-02-11"
---
# Homepage: dashboard in CT 109

Read model „Obserwacja” (`docs/event-storming.md`): no domain events, so `events.yaml` lists only technical feeds, and `agent.yaml` is a maintenance profile, not a domain agent. Generated facts: `generated.md`; rules: `invariants.yaml`; events: `events.yaml`; agent: `agent.yaml`.

## Facts
- CT 109 `krytyczne` `/opt/homepage` since HOM-367 (`ssh krytyczne`, manifest `"ct": "109"`, `wdroz.py` checks containers there), ports 3000/3001/8080/8160/8170 bound to 192.168.51.26 only; `hoststats` polls Glances and the PVE API every minute. hoststats mounts the whole `hoststats/` dir as `/app:ro` (HOM-482): a new module needs only a `manifest.json` entry, no compose change. Code (HOM-448): `hoststats.py` = HTTP `Handler`, threads start, `LXC_TILES` (read by `check_homepage.py`, passed to `dziedziny/aktualizacje.py` via `ustaw_kontenery`); 6 domain modules in `hoststats/dziedziny/` (no `__init__.py`): `wspolne` (helpers, CT 101 state copy), `hosty`, `kopie` (ASUS, PBS, vzdump, dumps, offsite), `aktualizacje` (+ details pages), `uslugi` (mail, finance, health, Dom, documents), `podsumowanie` (summary, dla-mnie, agents). Prefer extending a module: the stack manifest is at 38 of pve-op `MAX_FILES` 40. Tests load via `hoststats/laduj.py` (fresh modules, env at import) and patch the module that looks the name up. Every container has `mem_limit` (CT 109 = 2 GiB). Old stopped copy in CT 101 `/opt/homepage` only until cutover is verified.
- CT 101 side lives in stack `metryki` (card [monitoring](../../../okf/monitoring.md)): WUD `:8190` (card [updates](../../../okf/updates.md)) (hoststats `WUD_URL`), `docker-socket-proxy`, `beszel-agent` `:45876`, and `metryki-stan` `:8185` serving whitelisted CT 101 state JSON (mail, bank, terms, screenshots, health) only to `.26`; hoststats `stan_collector` mirrors it every 60 s into `/data/stan/<dir>` (env `HOSTSTATS_STAN_URL`, `/api/summary` → `kopia_stanu` age, smoke fails >10 min). New state file for a tile = add it to `PLIKI` in `deploy/metryki/stan.py` and `STAN_KATALOGI`.
- Beszel agent for CT 109 (HOM-562): `beszel-agent` + `beszel-proxy` in this stack, no LAN port; the hub reaches `beszel-agent:45876` over the Docker network; `KEY=` in `/opt/homepage/beszel-agent.env` (outside the repo). The key file must exist before deploy: without `KEY` the agent crash-loops and the deploy fails.
- Gatus (HOM-608): groups = host · guest (CT/VM) by probe address; ASUS PVE/PBS are pushed by hoststats only when awake or in the backup window (token `GATUS_ASUS_TOKEN` in `.env`); HOM-609 adds CT 105 (ICMP), CT 106 (SMB), CT 110 and pushed CT 201 (ICMP from hoststats); gatus and hoststats have `sysctls net.ipv4.ping_group_range: "1000 1000"` for unprivileged ping; HOM-547: „CT 103 pomiar” = age of `zasoby.json`; details card homepage-monitoring.
- Narrower cards, read only the one the task touches: [homepage-hoststats](../../../okf/homepage-hoststats.md) (hoststats tiles and API (`/api/*`)), [homepage-monitoring](../../../okf/homepage-monitoring.md) (charts, Beszel, Gatus and probes), [homepage-layout](../../../okf/homepage-layout.md) (pages, mobile bar, addresses, panel Dom, audit pages and look).
- One full tile per host and app: updates and history are rows. `check_homepage.py` fails on a repeated tile name. Tile descriptions: no shell commands, no addresses. Secrets: `{{HOMEPAGE_VAR_*}}` in config; values only in `/opt/homepage/.env` (600); every new variable goes with an empty value into `.env.example`. Own read-only credentials: `homepage@pve!homepage` (PVEAuditor, both PVE), `homepage@pbs!homepage` (Audit), Glances user `glances`.
- Look changes (HOM-239, HOM-238): before changing the look (`custom.css`, `custom.js`, `layout`, tile text): use skill `frontend-design`, but the panel is a daily tool used mostly on iPhone: legibility, density and one consistent system over novelty; only CSS/JS on top of Homepage, no fork. Screenshots: `python3 scripts/homepage/zrzuty.py --zrodlo galaz --linear HOM-xx` (all pages, 1440 + 390 px, ~30 s per page; `--panel dom` = family panel, HOM-245); look at them yourself, then link the Linear comment in the PR. Never commit screenshots (balances, document names). Preview runs in CT 109 (`ssh krytyczne`, throwaway containers with `--memory`, config/.env/hoststats data from live /opt/homepage there, published on 192.168.51.26:39000+); Gotenberg stays in CT 101 and reaches it over LAN (HOM-369). Needs the HOM-367 cutover. Preview: toggles and menu badges fail there (CORS `:3000` only), expected.

## Do
1. New tile → existing group in `config/services.yaml` (link, description, `proxmoxNode`/`proxmoxVMID`); own login → `· login: <login>` at the end, quoted (`: ` breaks YAML), as in docs/logowanie.md „Gdzie jaki login”, not on panel Dom (HOM-407).
2. New group → add `tab` in `settings.yaml` → `layout`; new page also needs an icon in `custom.css` (`#<Name>-tab`), a short bar label if the name is long, and a place in the bar or in `MORE` (`custom.js`) plus the `li:has(...)` hide list in `custom.css`.
   New app tile → `lan` + `tailscale` (see Facts).
3. Local checks: `python3 scripts/checks/run_checks.py` (`check_homepage.py` needs PyYAML).
4. After merge: `ssh pve-op app-diff homepage`, then `python3 scripts/smoke/wdroz.py homepage` (= `app-deploy` + smoke + `app-rollback` on ❌; checks „dysk/pamięć CT 101” are ⚠️ WARN, host state, never a rollback, HOM-551) (files per `deploy/homepage/manifest.json`, never `.env`; restarts Homepage when `settings.yaml` changes).

## Don't
- Never `source .env` (a syntax error prints the secret); read one variable with `grep -m1 '^NAME=' .env | cut -d= -f2-`.
- Never paste a value with quotes into `.env`: it breaks YAML and every tile at once.
- No group without `tab` (shows on every page); tiles link to docs, never copy doc text into them.

## Check
- `curl -s http://192.168.51.26:3000 | head -c 200`; after layout change hard-refresh (Ctrl+F5); tiles „Systemy” and „Aplikacje” on the Kopie i aktualizacje page.

## Glossary
- **hoststats**: own Python API (:8080) behind the tiles: summary, updates, charts, state mirror.
- **panel Dom**: family panel `homepage-dom` (:3001), app shortcuts only.
- Logos (HOM-536): one shared set served by hoststats `/logo/<id>.svg` (`LOGO` in `hoststats/dziedziny/wspolne.py`), README „Logo banków i firm”; never hotlink logos from external servers or add files under `public/` (manifest is at 40 files). Users: bank tiles (HOM-537) and the bank/account/consent list on tile „Enable Banking — panel” (HOM-538), both from `/api/finanse/banki`, and the per-bank balance list on tile „Firefly III” (HOM-539, `/api/finanse/salda`); details in [homepage-layout](../../../okf/homepage-layout.md).
- Tab „Kredyty i pożyczki” (HOM-540): anchor tile „Zobowiązania w Firefly” (keep the name; `customapi` on hoststats `/api/finanse/kredyty/razem`) and one loan tile per active Firefly liability appended by `custom.js` from `/api/finanse/kredyty`; data from firefly `kredyty.py`; schedule, latest statement and contract facts (HOM-565, curated `LOAN_CONTRACTS` in `hoststats/dziedziny/uslugi.py`). Details in [homepage-layout](../../../okf/homepage-layout.md).
