---
type: Module
description: Module homepage - the start panel that renders one tile per host and app, its hoststats API, the family panel, Gatus and the Beszel hub, context observation of foundations; stack homepage in CT 109, deployed automatically.
code_refs: [.ai/modules/homepage/kod/**]
docs: [.ai/modules/homepage/kod/README.md, .ai/infra/nodes/network/kod/README.md]
generated: {by: claude-code/homelab, at: 2026-12-31T13:25:00Z}
stale_after: "2027-03-10"
---
# Module: homepage

Tier 2 module of domain [foundations](okf:domains/foundations) (context `observation`, owner decision 2026-12-10, HOM-1116): a renderer of tiles and a read model of the whole homelab, no domain events. Host: CT 109 `krytyczne` ([compute](okf:infra/compute/krytyczne)). Modules bring their tile and, if they want, a state file; this card describes the renderer and its contract, never what a tile shows. Narrower cards, read only the one the task touches: [homepage-hoststats](../../okf/homepage-hoststats.md) (hoststats tiles and `/api/*`), [homepage-monitoring](../../okf/homepage-monitoring.md) (charts, Beszel, Gatus, probes), [homepage-layout](../../okf/homepage-layout.md) (pages, mobile bar, addresses, panel Dom, look). Computed facts: [generated.md](@/generated.md); agent: shared caretaker with [agent.yaml](@/agent/agent.yaml); events: [events.yaml](@/agent/events.yaml); runner contract: [module.yaml](@/module.yaml); deploy: [DEPLOY.md](@/deploy/DEPLOY.md); procedures: [new-tile](@/skills/new-tile/SKILL.md), [look-change](@/skills/look-change/SKILL.md). Sources in brackets.

## Facts
- Stack `homepage` in CT 109 `/opt/homepage` (since HOM-367), five containers, every published port on `192.168.51.26` (invariant `ports-on-host-ip`): `homepage` `:3000` (the panel), `homepage-dom` `:3001` (family panel, app shortcuts only), `hoststats` `:8080` (own Python API behind the tiles), `beszel` `:8160` (Beszel hub), `gatus` `:8170` (uptime probes). [`.ai/modules/homepage/kod/docker-compose.yml`; `.ai/modules/homepage/kod/manifest.json` description]
- Every container has a `mem_limit` (CT 109 has 2 GiB, invariant `mem-limit-everywhere`); images pinned by digest. [`.ai/modules/homepage/kod/docker-compose.yml`]
- People reach the panels through Caddy at `https://lab.home:3000` and `:3001`. LAN `192.168.51.26:3000` answers only Caddy (`.24`) and the gate (`.25`); others get a TCP reset from `panel-3000.service` in CT 109 (HOM-621, [krytyczne](okf:infra/compute/krytyczne)); `:3001` answers only `.24`, `.25`, `.12` (`panel-3001.service`, HOM-1940); Gatus probes `http://homepage:3000` inside the stack. [`.ai/modules/homepage/kod/docker-compose.yml` `HOMEPAGE_ALLOWED_HOSTS`; `.ai/infra/compute/lab/kod/Caddyfile`]
- Homepage reloads `config/*.yaml` and `custom.css` by itself; `settings.yaml` and `custom.js` restart it (a changed layout can be served stale). [`.ai/modules/homepage/kod/manifest.json`]
- hoststats code (HOM-448): `hoststats.py` = HTTP `Handler`, threads, `LXC_TILES` (read by `check_homepage.py`); six modules in `hoststats/dziedziny/` (no `__init__.py`): `wspolne`, `hosty`, `kopie`, `aktualizacje`, `uslugi`, `podsumowanie`. The whole `hoststats/` dir is mounted `/app:ro` (HOM-482): a new module needs only a `manifest.json` entry. Tests load via `hoststats/laduj.py` and patch the module that looks the name up. [`.ai/modules/homepage/kod/hoststats/`]
- hoststats polls the Proxmox API and Glances every minute, receives the hosts' update reports (`updates.report.sent`), and copies the whitelisted CT 101 state files every 60 s into `/data/stan/<dir>` (`monitoring.state.mirrored`, env `HOSTSTATS_STAN_URL`; `/api/summary` → `kopia_stanu` age, smoke fails over 10 min). A new state file for a tile also needs `STAN_KATALOGI` here and the producer's whitelist, one PR; a module's own state needs neither (it publishes a summary). No Firefly token, amount or balance here (HOM-1993). [`.ai/modules/homepage/kod/hoststats/dziedziny/wspolne.py`; [wiring.yaml](../../domains/foundations/wiring.yaml)]
- The hub reaches the Beszel agent of CT 109 through the need `agent-beszela` (kind `network`, HOM-2144): the wiring adds an external Docker network, which must exist before a deploy, or compose fails. The other way round, this stack creates and offers the network `sejf-zdrowie` (offer `sondy`, HOM-2176), over which Homepage and Gatus probe a stack without a LAN port. This stack mounts no Docker socket. [`module.yaml`; `.ai/domains/_spiecie/homepage/docker-compose.override.yml`]
- Gatus (HOM-608): groups host · guest by probe address; ASUS PVE/PBS pushed by hoststats only when awake (token `GATUS_ASUS_TOKEN`); only probe „Router” alerts the owner through the HA webhook (`monitoring.probe.failed`). Details: card homepage-monitoring. [`.ai/modules/homepage/kod/gatus/config.yaml`]
- Own read-only credentials: `homepage@pve!homepage` (`PVEAuditor`, both PVE), `homepage@pbs!homepage` (`Audit`), Glances user `glances`. [`.ai/modules/homepage/kod/README.md` „Zasady”]
- The stack manifest holds 23 files; the pve-op limit `MAX_FILES` is 40. [`.ai/modules/homepage/kod/manifest.json`]
- Logos (HOM-536): one shared set served by hoststats `/logo/<id>.svg` (`LOGO` in `wspolne.py`); never hotlink external logos or add files under `public/`. [`.ai/modules/homepage/kod/README.md` „Logo banków i firm”]
- The audit pages behind the tiles of tab „Audyt” are the platform service [audit](okf:platform/services/audit) since HOM-2007; this module only links to them. [`.ai/modules/homepage/kod/config/services.yaml`]

## Do (contract for a module or app)
- Every new guest and app gets a tile in `config/services.yaml`: link, description, `proxmoxNode`/`proxmoxVMID`; a CT also an `LXC_TILES` entry in `hoststats.py` and a row in tile „Systemy”. [CLAUDE.md; `.ai/modules/homepage/kod/README.md` „Układ panelu”]
- A new group needs a `tab` in `settings.yaml`, or it shows on every page. [`.ai/modules/homepage/kod/config/settings.yaml`]
- Secrets only as `{{HOMEPAGE_VAR_*}}`; values in `/opt/homepage/.env` (600); every new variable goes empty into `.env.example`. [CLAUDE.md]
- Local check: `python3 .ai/platform/engine/checks/kod/run_checks.py` (`check_homepage.py`: repeated tile names, tailnet bookmarks; needs PyYAML).

## Don't
- Never put a shell command or an address in a tile description; never `source .env`; never paste a quoted value into `.env` (it breaks YAML and every tile).
- Never describe here what a module tile shows: that belongs to the module card.

## Check
- From a LAN client `curl -s -m 5 http://192.168.51.26:3000` fails (reset, HOM-621); `python3 .ai/platform/services/smoke/kod/smoke.py homepage`.
