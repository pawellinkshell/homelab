---
type: Module
description: Start panel with one tile per service, host stats and update status.
code_refs: [deploy/homepage/**, scripts/homepage/**, .claude/skills/frontend-design/**]
docs: [deploy/homepage/README.md, docs/service-addresses.md]
updated: 2026-11-13 (HOM-239, HOM-233, HOM-174, HOM-164)
stale_after: 2027-02-11T00:00:00Z
---
# Homepage: dashboard in CT 101

## Facts
- CT 101 `/opt/homepage`, port 3000 bound to 192.168.51.12 only; `hoststats` container (port 8080) polls Glances and the PVE API every minute.
- Pages are `tab`s in `config/settings.yaml` → `layout`: Start, Infrastruktura, Kopie, Aktualizacje, AI, Linki. Menu look comes from `config/custom.css`; `custom.js` has the Claude toggles.
- Secrets: `{{HOMEPAGE_VAR_*}}` in config; values only in `/opt/homepage/.env` (600); every new variable goes with an empty value into `.env.example`.
- Own read-only credentials: `homepage@pve!homepage` (PVEAuditor, both PVE), `homepage@pbs!homepage` (Audit), Glances user `glances`.
- CT tiles: `LXC_TILES` in `hoststats/hoststats.py`; thresholds and hosts are at the top of that file.
- AI page: tile „Bramka podglądu” (siteMonitor `:8200/zdrowie`, HOM-233). `Czynności agentów` (`/api/agenci`) shows lane 1–3 counters from the `agents` block of the pve update report (`deploy/update-report`, hourly); `Claude — limity` shows weekly „zezwól” prompts (`deploy/claude-usage`).
- hoststats `:8080` is also an API for other hosts: `GET /api/terminy/ha` (numbers for HA REST sensors, HOM-164) next to the tile view `/api/terminy`; keep its fields stable, HA `configuration.yaml` depends on them.
- Aktualizacje page → „Testy działania”: `customapi` on `http://192.168.51.15:8770/smoke.json` (CT 103 `deploy/smoke`, every 30 min); fields `stan`, `wynik`, `bledy`, `pominiete`, `czas`.
- Disk colours: green <80 %, yellow 80–89 %, red ≥90 %. ASUS "uśpiony" outside the backup window is normal.

## Look changes (HOM-239, HOM-238 rebuild)
- Before changing the look (`custom.css`, `custom.js`, `layout`, tile text): use skill `frontend-design`, but the panel is a daily tool used mostly on iPhone: legibility, density and one consistent system over novelty; only CSS/JS on top of Homepage, no fork.
- Screenshots: `python3 scripts/homepage/zrzuty.py --zrodlo galaz --linear HOM-xx` (all pages, 1440 + 390 px, ~30 s per page); look at them yourself, then link the Linear comment in the PR. Never commit screenshots (balances, document names).
- Preview: toggles and menu badges fail there (CORS `:3000` only) — expected.

## Do
1. New tile → existing group in `config/services.yaml` (link, description, `proxmoxNode`/`proxmoxVMID`).
2. New group → add `tab` in `settings.yaml` → `layout`; new page also needs an icon in `custom.css` (`#<Name>-tab`).
3. Local checks: `python3 scripts/checks/run_checks.py` (`check_homepage.py` needs PyYAML).
4. After merge: `ssh pve-op app-diff homepage`, then `python3 scripts/smoke/wdroz.py homepage` (= `app-deploy` + smoke + `app-rollback` on ❌) (files per `deploy/homepage/manifest.json`, never `.env`; restarts Homepage when `settings.yaml` changes).

## Don't
- Never `source .env` (a syntax error prints the secret); read one variable with `grep -m1 '^NAME=' .env | cut -d= -f2-`.
- Never paste a value with quotes into `.env`: it breaks YAML and every tile at once.
- No group without `tab` (shows on every page).
- Homepage links to docs; do not copy doc text into tiles.

## Check
- `curl -s http://192.168.51.12:3000 | head -c 200`; after layout change hard-refresh (Ctrl+F5).
- tile state on the Aktualizacje page.
