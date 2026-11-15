---
type: Module
description: Start panel with one tile per host and app, host stats and aggregate update tiles.
code_refs: [deploy/homepage/**, scripts/homepage/**, .claude/skills/frontend-design/**]
docs: [deploy/homepage/README.md, docs/service-addresses.md]
updated: 2026-11-15 (HOM-293, HOM-249, HOM-230, HOM-281, HOM-278, HOM-272, HOM-243, HOM-251, HOM-242, HOM-120, HOM-240, HOM-239, HOM-233, HOM-174, HOM-164, HOM-241, HOM-250, HOM-234)
stale_after: 2027-02-11T00:00:00Z
---
# Homepage: dashboard in CT 101

## Facts
- CT 101 `/opt/homepage`, port 3000 bound to 192.168.51.12 only; `hoststats` container (port 8080) polls Glances and the PVE API every minute.
- Pages are `tab`s in `config/settings.yaml` → `layout` (HOM-240, max 7): Start (Stan + bookmarks „Na co dzień”), Aplikacje, Automatyzacje, Infrastruktura, Kopie i aktualizacje (`#kopie-i-aktualizacje`), Agenci, Linki (incl. bookmarks „Poza domem (Tailscale)”). Tab button id = raw `"<name>-tab"` (CSS `[id="Kopie i aktualizacje-tab"]`); menu badge keys in `/api/summary` → `menu` = tab names. Menu look from `config/custom.css` (MDI pinned `@mdi/svg@7.4.47`); `custom.js` has the Claude toggles, badges and the redirect of old hashes `#kopie`, `#aktualizacje`, `#ai`.
- Phone < 640 px (HOM-241): `custom.js` sets `<html data-hl-tab="<tab>">` and class `hl-more`, adds button `#hl-more` („Więcej”: Automatyzacje, Agenci, Linki, quicklaunch; badge = sum) to `#tabs`, folds `customapi` lists with ≥ 5 rows to 3 (`li.service[data-hl-fold]`, not „Stan homelabu”), injects `apple-mobile-web-app-*` meta. `custom.css` section „Telefon”: 4-column icon grid for Aplikacje services and bookmarks, resources widget hidden. Without JS: 7-item bar. 640–1023 px unchanged. Home-screen icon is Homepage's default `apple-touch-icon` (own icon would need a `public/images` mount in compose).
- One full tile per host and app: updates and history are rows. `check_homepage.py` fails on a repeated tile name. Tile descriptions: no shell commands, no `*.ts.net` addresses (those go to bookmarks „Poza domem”). A component without its own UI (beets, Essentia) links to its docs.
- Secrets: `{{HOMEPAGE_VAR_*}}` in config; values only in `/opt/homepage/.env` (600); every new variable goes with an empty value into `.env.example`.
- Own read-only credentials: `homepage@pve!homepage` (PVEAuditor, both PVE), `homepage@pbs!homepage` (Audit), Glances user `glances`.
- Updates: two aggregate `dynamic-list` tiles, „Systemy” (`/api/updates/systemy`: hosts + one row per CT in `LXC_TILES`) and „Aplikacje” (`/api/updates/aplikacje`: WUD containers grouped by compose project, names in `STACK_NAMES`, plus AdGuard and HAOS). Per-service `/api/updates/<svc>` stays (stable). A new CT needs an `LXC_TILES` entry (last: `ct106` nas, tile „Dysk sieciowy” in Multimedia with `ping`, HOM-281); `check_homepage.py` checks every `proxmoxType: lxc` tile has one. Thresholds and hosts are at the top of `hoststats.py`. CTs on the ASUS are listed in `LXC_ON_ASUS` and read the `pbs` update report (staleness `UU_STALE`, ASUS sleeps by day). `config/proxmox.yaml` has a `pbs` instance (ASUS token) for `proxmoxNode: pbs` tiles (CT 201, HOM-120).
- Agenci page: tiles „Bramka podglądu” (siteMonitor `:8200/zdrowie`, HOM-233) and „Przeglądarka agentów” (`:8205/zdrowie`, HOM-234). `Czynności agentów` (`/api/agenci`) shows lane 1–3 counters from the `agents` block of the pve update report (`deploy/update-report`, hourly); `Claude — limity` shows weekly „zezwól” prompts (`deploy/claude-usage`).
- Health tile „Zdrowie” (group „Dom”, HOM-278): `/api/zdrowie` reads `/zdrowie-stan/stan.json` (ro mount of `/mnt/crucial/zdrowie/stan`); one line per source (✅ last success, ⚪ not configured/never pulled, ❌ error or >50 h); never health values.
- ASUS power buttons (HOM-272): `custom.js` adds „Włącz”/„Wyłącz” to tile `ASUS PVE` (`li.service[data-name="ASUS PVE"]`), POST `:8765/api/asus` (`akcja=wlacz|wylacz`, same owner password as the Claude toggles, sessionStorage `claude-gate-pw`), GET `/api/asus` shows the last result (polls 3 s while pending). Executed by root `asus-zasilanie` on pve (card `backup`). Renaming the tile breaks the buttons.
- Compact tiles (HOM-242): ASUS tile = `dynamic-list` on `/api/asus/wiersze` (asleep: one line with last-data time from SQLite `samples`). „PBS · WD12” = `/api/pbs`: `pbs_collector` reads `admin/datastore/wd12/{status,snapshots}` every 5 min only while the ASUS is up, own token `HOSTSTATS_PBS_TOKEN_*` (`homepage@pbs!hoststats`, Audit), cache in SQLite table `pbs`; missing token = „⚪ brak klucza”. „Kopia iPhone'a” reads `/api/pbs/grupa/iphone-auto`. „Terminy z dokumentów” = `/api/terminy/wiersze` (date · title without file names · amount, row links to the document); `/api/terminy` and `/ha` unchanged. Update rows carry `link` → `GET /szczegoly/<key>` (HTML, full package/image list). PBS data is not in `/api/summary` (menu counts unchanged).
- Kopie zapasowe group: tile „Zrzuty baz” (`/api/zrzuty`, HOM-250) reads `/mnt/crucial/zrzuty-stan/stan.json` (ro mount `/zrzuty-stan`, written by `zrzuty-baz` on pve); tile „Kopia poza domem” (`/api/poza-domem`, HOM-251) reads `poza-domem.json` and `poza-domem-narzedzia.json` from the same mount (written by `kopia-poza-domem` on pve).
- Start tile „Do zrobienia dla mnie” (HOM-244): `dynamic-list` on `/api/dla-mnie` with `target: "{link}"` (every row is a link); sources Linear (`czeka-na-właściciela`), GitHub open non-draft PRs, terminy ≤7 d, bank consents ≤14 d, HA/AdGuard 🟠. Linear/GitHub read every 5 min by a thread with own read-only keys `HOSTSTATS_LINEAR_TOKEN`/`HOSTSTATS_GITHUB_TOKEN`; missing key = „⚪ brak klucza”, never an error. Start menu badge = `menu["Start"]` in `/api/summary`.
- hoststats `:8080` is also an API for other hosts: `GET /api/terminy/ha` (numbers for HA REST sensors, HOM-164) next to the tile view `/api/terminy`; keep its fields stable, HA `configuration.yaml` depends on them.
- Automatyzacje page → Kontrola → „Testy działania”: `customapi` on `http://192.168.51.15:8770/smoke.json` (CT 103 `deploy/smoke`, every 30 min); fields `stan`, `wynik`, `bledy`, `pominiete`, `czas`.
- Charts (HOM-243), Infrastruktura page: group „Na żywo — Lenovo” = Homepage `glances` widgets (`chart: true`, Glances `.10` needs plugins `cpu,mem,load,quicklook` in `deploy/glances` unit; ASUS unit unchanged). Group „Wykresy — 24 h i 7 dni” = `iframe` widgets on `http://192.168.51.12:8080/wykres/{temperatura|bateria|internet|dyski}?zakres=24h|7d`, server-rendered SVG from `hoststats/wykresy.py` (no JS, CSP `default-src 'none'`, `frame-ancestors` = `HOSTSTATS_PANEL_ORIGIN`), self-refresh 5 min (never set iframe `refreshInterval`: Homepage stacks timers). Disk history: table `disks`, sample every 10 min. Page `dyski` = host disks (Lenovo + ASUS system, Crucial, WD12); switch „Hosty · CT i VM” → page `goscie` in the same frame (HOM-293): one row per running CT/VM, mount `ct<id>`/`vm<id>`, names in table `guests`; CT usage from the PVE guest list, VM usage from QEMU agent `get-fsinfo` (PVEAuditor is enough; read only when a disk sample is due; erofs/squashfs skipped; no agent = no row). Both views must fit the `dyski` frame height (14rem in `custom.css`): ~9 guest rows max, raise the height when guests are added. Frame heights in `custom.css` by `src` (Homepage drops iframe `name`). `wykresy.py` is a separate bind mount (compose + manifest). Host tiles no longer map `temp_historia`/`bateria_historia` (fields stay in the API).
- Monitoring (HOM-249, `docs/monitoring.md`): `beszel` hub :8160 + `beszel-agent` (Docker only via `docker-socket-proxy`, read_only; hub SSH key in `beszel-data/id_ed25519`, pubkey `KEY=` in `beszel-agent.env`, admin in `beszel.env`, both 600, not in manifest) and `gatus` :8170 (config only from `gatus/config.yaml`, manifest restarts `gatus`; ASUS probes in a maintenance window 04:50+21h5m) live in this stack. Tiles: „Kontenery CT 101” (Hosty, siteMonitor) and „Dostępność usług” (Kontrola, widget `gatus`). Data dirs `beszel-data`, `beszel-agent-data` (agent fingerprint), `gatus-data` = only history and identity (vzdump).
- `/api/summary` → `dysk_ct101` (`{procent, wolne_gb}`, statvfs of `/data`): ≥85 % yellow, ≥95 % red on the „hosty” line; smoke check `homepage: dysk CT 101` fails at ≥85 %.
- Tile „HTTPS w domu (lab.home)” (group „Sieć”, CT 107, HOM-230) links `https://lab.home`; siteMonitor on `http://192.168.51.24/homelab-ca.crt`. Homepage itself stays on HTTP until HOM-245 (card `lab-https`).
- Disk colours: green <80 %, yellow 80–89 %, red ≥90 %. ASUS "uśpiony" outside the backup window is normal.

## Look changes (HOM-239, HOM-238 rebuild)
- Before changing the look (`custom.css`, `custom.js`, `layout`, tile text): use skill `frontend-design`, but the panel is a daily tool used mostly on iPhone: legibility, density and one consistent system over novelty; only CSS/JS on top of Homepage, no fork.
- Screenshots: `python3 scripts/homepage/zrzuty.py --zrodlo galaz --linear HOM-xx` (all pages, 1440 + 390 px, ~30 s per page); look at them yourself, then link the Linear comment in the PR. Never commit screenshots (balances, document names).
- Preview: toggles and menu badges fail there (CORS `:3000` only) — expected.

## Do
1. New tile → existing group in `config/services.yaml` (link, description, `proxmoxNode`/`proxmoxVMID`).
2. New group → add `tab` in `settings.yaml` → `layout`; new page also needs an icon in `custom.css` (`#<Name>-tab`) and a short phone label if the name is long.
3. Local checks: `python3 scripts/checks/run_checks.py` (`check_homepage.py` needs PyYAML).
4. After merge: `ssh pve-op app-diff homepage`, then `python3 scripts/smoke/wdroz.py homepage` (= `app-deploy` + smoke + `app-rollback` on ❌) (files per `deploy/homepage/manifest.json`, never `.env`; restarts Homepage when `settings.yaml` changes).

## Don't
- Never `source .env` (a syntax error prints the secret); read one variable with `grep -m1 '^NAME=' .env | cut -d= -f2-`.
- Never paste a value with quotes into `.env`: it breaks YAML and every tile at once.
- No group without `tab` (shows on every page).
- Homepage links to docs; do not copy doc text into tiles.

## Check
- `curl -s http://192.168.51.12:3000 | head -c 200`; after layout change hard-refresh (Ctrl+F5).
- tiles „Systemy” and „Aplikacje” on the Kopie i aktualizacje page.
