---
type: Module
description: Platform service homepage - the start panel that renders one tile per host and app, its hoststats API, the family panel, Gatus and the Beszel hub, stack homepage in CT 109.
domain: foundations
code_refs: [deploy/homepage/**]
docs: [deploy/homepage/README.md, docs/service-addresses.md]
generated: {by: claude-code/homelab, at: 2026-12-04T20:00:00Z}
stale_after: "2027-03-04"
---
# Service: homepage

Shared platform service (tier 0, [platform](../../card.md)): a renderer of tiles. Modules bring their tile and, if they want, a state file; this card describes only the renderer and its contract, never what a tile shows. Runs on [krytyczne](okf:infra/compute/krytyczne) (CT 109). Tile rules, hoststats endpoints, layout and probes stay in the agent folder [homepage](../../../cezar/services/homepage/card.md) and cards [homepage-hoststats](../../../okf/homepage-hoststats.md), [homepage-layout](../../../okf/homepage-layout.md), [homepage-monitoring](../../../okf/homepage-monitoring.md). Deploy: [DEPLOY.md](deploy/DEPLOY.md). Sources in brackets.

## Facts
- Stack `homepage` in CT 109 `/opt/homepage`, seven containers, every published port on `192.168.51.26`: `homepage` `:3000` (the panel), `homepage-dom` `:3001` (family panel, app shortcuts only), `hoststats` `:8080` (own Python API behind the tiles), `beszel` `:8160` (Beszel hub) with `beszel-proxy` and `beszel-agent` (no LAN port), `gatus` `:8170` (uptime probes). [`deploy/homepage/docker-compose.yml`; `deploy/homepage/manifest.json` description]
- Every container has a `mem_limit` (CT 109 has 2 GiB); images pinned by digest. [`deploy/homepage/docker-compose.yml`]
- People reach the panels through Caddy at `https://lab.home:3000` and `:3001`. [`deploy/homepage/docker-compose.yml` `HOMEPAGE_ALLOWED_HOSTS` and comment; `deploy/lab/Caddyfile`]
- Homepage reloads `config/*.yaml` and `custom.css` by itself; `settings.yaml` and `custom.js` restart it (a changed layout can be served stale). [`deploy/homepage/manifest.json`]
- hoststats polls the Proxmox API and Glances, receives the hosts' update reports, and mirrors the whitelisted CT 101 state files from the metrics stack; tiles read it with `customapi` or `dynamic-list` widgets. [agent folder homepage; [metryki](../metryki/card.md); [updates](../updates/card.md)]
- Own read-only credentials: `homepage@pve!homepage` (`PVEAuditor`, both PVE), `homepage@pbs!homepage` (`Audit`), Glances user `glances`. [`deploy/homepage/README.md` „Zasady”]
- The stack manifest holds 40 files, the pve-op limit `MAX_FILES`: a new hoststats module or page file needs room first. [`deploy/homepage/manifest.json`; agent folder homepage]

## Do (contract for a module or app)
- Every new guest and app gets a tile in `config/services.yaml`: link, description, `proxmoxNode`/`proxmoxVMID`; a CT also an `LXC_TILES` entry in `hoststats.py` and a row in tile „Systemy”. [CLAUDE.md; `deploy/homepage/README.md` „Układ panelu”]
- A new group needs a `tab` in `settings.yaml`, or it shows on every page. [agent folder homepage]
- Secrets only as `{{HOMEPAGE_VAR_*}}`; values in `/opt/homepage/.env`; every new variable goes empty into `.env.example`. [CLAUDE.md]
- Local check: `python3 scripts/checks/run_checks.py` (`check_homepage.py`: repeated tile names, tailnet bookmarks).

## Don't
- Never put a shell command or an address in a tile description; never `source .env`. [agent folder homepage]
- Never describe here what a module tile shows: that belongs to the module card.

## Check
- `curl -s http://192.168.51.26:3000 | head -c 200`; `python3 scripts/smoke/smoke.py homepage`.
