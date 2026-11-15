---
type: Module
description: Who updates what, and the safe deploy path.
code_refs: [deploy/unattended-upgrades/**, deploy/update-report/**, renovate.json, docs/aktualizacje.md, scripts/smoke/**, deploy/smoke/**]
docs: [docs/aktualizacje.md, deploy/unattended-upgrades/README.md, deploy/update-report/README.md]
updated: 2026-11-15 (HOM-309, HOM-302, HOM-249, HOM-281, HOM-278, HOM-251, HOM-120, HOM-255, HOM-213, HOM-240, HOM-233, HOM-215, HOM-212, HOM-174, HOM-248, HOM-247, HOM-234, HOM-267)
stale_after: 2027-02-11T00:00:00Z
---
# Updates: every layer updated automatically or reported

## Facts
- LXC CT 101/102/103/104/105/106/108: `unattended-upgrades`, only `trixie-security`; apt lists 05:15, install 05:30; never auto-reboot; removal off. CT 106 nas (HOM-281) gets it from `deploy/nas/utworz-ct.sh`; add `106` to the uu manifest and pve-op policy only after the CT exists. CT 108 bramka (HOM-309) gets it from `deploy/bramka/utworz-ct.sh`, plus `53bramka-docker` (Docker from download.docker.com).
- Docker images (CT 101; CT 108 gate: owner-merged Renovate PRs, then `ssh pve-op deploy bramka`, no WUD): Renovate PRs from `deploy/*/docker-compose.yml` (and Dockerfile, requirements); Saturday 06:00–13:59. Renovate automerges itself (green „Sprawdzenia PR”, release ≥3 days old) patch/minor/digest/pin in `docker-compose.yml` of `[apps]` stacks; the owner merges the rest (majors, other stacks, Dockerfile, requirements); WUD shows status on Homepage. Images pinned as tag + `@sha256`. npm tools baked into a local image (Claude Code in `deploy/paperless/terminy/Dockerfile`, HOM-215): `custom.regex` manager on `# renovate: datasource=npm depName=…` + `ARG`; after merge `docker compose build --pull <svc>` (app-deploy does not build).
- Renovate groups: Immich (server+ML), Vaultwarden, EZVIZ proxy, Firefly III, Zbieracz zdrowia (`deploy/zdrowie` Dockerfile + requirements). `garmin-fetch-data` is the one deliberate `latest@sha256` pin (card zdrowie). Python only 3.13.x. Major versions need approval in the Dependency Dashboard. Immich postgres and valkey are disabled.
- Orange row in tile „Aplikacje” = (a) container older than `main` (merged, not deployed: `ssh pve-op diag 101 docker`), (b) a waiting Renovate PR, or (c) a WUD false alarm (other tag variant, or a version `renovate.json` blocks). Fix (c) with `wud.tag.include` mirroring Renovate (HOM-248).
- Renovate pins: `influxdb` in `deploy/zdrowie` stays `<2` (garmin-grafana and charts use the 1.x API; 2.x/3.x only as a separate task, HOM-278). `rhasspy/wyoming-speech-to-phrase` in `deploy/glos` stays `<1.5` (WUD `^1\.4\.\d+$`): newer lines have no Polish (HOM-259).
- PVE/PBS hosts: pending-package report only; manual window Saturday 10:00 (ASUS first, Lenovo reboot last, only on new kernel).
- HA OS (VM 100) and AdGuard (CT 102) use their own updaters; Claude Code and `cezar-npm-update` (05:45) update themselves.
- `homelab-renowacja.timer` in CT 103 (`deploy/smoke`, :20/:50, skips 01:30–05:00) runs `renowacja.py`: new renovate[bot] commits on main → `wdroz.py <stack>` once per `[apps]` stack → result comment on each PR; on ❌ Linear issue (`czeka-na-właściciela`, owner ask) + revert PR + stack held until that issue closes. Other stacks or built images: PR comment "wdrożenie ręczne". Failed `app-rollback` (wdroz.py "app-rollback nie zadziałał") → no revert PR, ask says CT 101 runs the new version. Non-smoke wdroz.py exit 6× → agent issue; Linear down then → stack stays pending. Unit `TimeoutStartSec=7200` (40 min pass budget + wdroz 3600 s). State `/var/lib/homelab-renowacja/stan.json`; `--sucho` = dry run.
- Jev before automerge (HOM-302, GO, docs/jev.md): each `renowacja` pass first scores open renovate[bot] PRs labelled `automerge` once per head SHA (`scripts/smoke/notatki.py`, copies `notatki.py` + `jev.py` in `deploy/smoke`, key `~/.config/homelab/openrouter-jev`): noul < 0.5 → commit status `jev/informacje-o-wydaniu` success; ≥ 0.5, Jev error or import failure → failure + draft + one PR comment (fail-closed). Renovate merges only all-green, GitHub never merges drafts. renovate.json automerge rule: PRs created Sat 06–08, merged 10–13 (time for passes). If the timer is down, PRs get no status and merge as before.
- `wdroz.py` per attempt: smoke + container health over `ssh docker` (unhealthy/starting/exited = ❌) + probes (Paperless: real Gotenberg HTML + LibreOffice conversion with Paperless's own client, HOM-214 lesson).
- Things apt/Renovate cannot see (npm, pip, binaries) need their own timer or an entry in the update report.
- restic and rclone on pve (offsite copy, HOM-251): `kopia-poza-domem-narzedzia.timer` Sat 10:30 runs their signed self-update; first install from `PINS` in `deploy/nightly-backup/kopia-poza-domem` (sha256). Versions on tile „Kopia poza domem”.
- Smoke of all stacks every 30 min: `homelab-smoke.timer` in CT 103 (component `deploy/smoke`, copies of `scripts/smoke/smoke.py`+`e2e.py`+`smoke.json`, kept identical by a test) writes `/var/lib/claude-usage/smoke.json` → Homepage tile „Testy działania”. Stacks not deployed yet go under `"wylaczone"` in `smoke.json` (SKIP, not FAIL).
- Smoke known objects (HOM-316): `smoke.json` holds `immich.asset_id` (a favourite photo, safe from HOM-9 cleanup) and `paperless.query` (`umowa`, 72 docs); poczta IMAP runs `doveadm mailbox list` in `poczta-dovecot` over `ssh docker` (Dovecot port stays inside Docker, no password read). Only HA stays SKIP.
- `homelab-sprzatanie.timer` in CT 103 (`deploy/smoke`, Sun 07:10, skips 01:30–05:00, HOM-249) runs `sprzatanie.py` over `ssh docker`: removes images unused by any container for ≥7 days (own first-seen state `/var/lib/homelab-sprzatanie/stan.json`; `until` filter = image age, so not used) and build cache >7 days, but keeps per used repository the newest older image (rollback for `app-rollback`/`renowacja`). `--sucho` = plan only, `--teraz` = no 7-day wait.
- `update-report` lists LXC on both hosts (ASUS: CT 201). CT 201 `iphone-kopia` gets `unattended-upgrade` from the nightly `iphone-kopia-noc` (its own 05:15/05:30 timers never fire, ASUS is off); netmuxd pinned in `deploy/iphone-kopia/ct/setup.sh` (Renovate regex manager, rerun setup.sh after merge), pip tools in `requirements-narzedzia.txt` (HOM-120).
- CT 103 smart-home inventory (HOM-267): `roombapy` and `garminconnect` pinned in `scripts/smart-home/requirements.txt` (Renovate `pip_requirements`, owner merges); after merge the agent reinstalls the venv `~/.local/share/smart-home-inwentarz/venv` (`docs/smart-home-inwentarz.md`, „Zależności”). Note: the `pip_requirements` disable rule does not exempt `deploy/iphone-kopia/**`, so `requirements-narzedzia.txt` gets no Renovate PRs (HOM-274).
- `scripts/smoke/e2e.py` (HOM-234): E2E through the agent browser (see agent-browser); loaded by `smoke.py` as stack `przegladarka` (HOM-256), so it runs in the timer and tile. `smoke.json` key `oczekiwane` (stack → check → reason) turns a known FAIL into SKIP.

## Do
1. Renovate PR merged → `[apps]` stacks: `renowacja` deploys them, read its PR comment. Others: read release notes (Immich: breaking changes), then 2–4.
2. CT 101 has no snapshots: back up compose `cp docker-compose.yml docker-compose.yml.bak-pr<N>`; Immich also `pg_dumpall` to `/opt/immich/pre-pr<N>.sql.gz`.
3. Deploy: for stacks in pve-op `[apps]` (homepage, navidrome, jellyfin, paperless, poczta, ezviz-proxy, glos; wymiana and tailnet too, but they are NOT in Renovate automerge or renowacja AUTO, so the owner merges their Renovate PRs, then run wdroz.py <stack>; no smoke test, containers only; tailnet: also `tailscale serve status` per node, CT 103 is outside the tailnet) run `python3 scripts/smoke/wdroz.py <stack>`, not a bare `app-deploy`: it deploys, smokes (3 tries, 30 s apart) and on ❌ or "files installed, then …" runs `ssh pve-op app-rollback <stack>` (last deploy only, ≤24 h, files unchanged since) and exits 1. Immich, Power Tools, Vaultwarden, Firefly, Spliit, Zdrowie (HOM-278, local `zbieracz` build), beets, FileBrowser: by hand per `docs/aktualizacje.md` „Procedura wdrożenia (agent)” (file from `main`, `docker compose pull`, `up -d`; locally built images need `build`). Then `docker compose ps` and `python3 scripts/smoke/smoke.py <stack>` (function tests, exit 1 on ❌; ⏭️ = missing gate token `~/.config/homelab/bramka-token`, gate without that app's credential (503) or known object in `scripts/smoke/smoke.json`; since HOM-247 every app check goes through the agent gate, card `agent-gate`, so gate down = many ❌); Vaultwarden `/alive` by hand.
4. Comment the result on the Renovate PR. Clean `.bak-pr<N>` and old images after 7 days.
5. Renovate PRs have no Linear issue (CLAUDE.md exception).

## Don't
- Never update in the backup window 01:55–05:00.
- Never use `latest` or major-only tags.
- Never merge a Renovate PR as the agent unless `automerge` allows it (Renovate's own automerge needs no agent).
- Never deploy a stack `renowacja` holds (`wstrzymane` in its state) before its Linear issue closes.

## Check
- Homepage → Kopie i aktualizacje page (tiles „Systemy”, „Aplikacje”); `ssh pve-op diag <target> docker` for container state (see `ssh pve-op help`).
- Rollback: `[apps]` stacks via `wdroz.py`/`app-rollback`; manual stacks: restore `.bak-pr<N>`, `docker compose up -d` (old image stays local).
- After changing `scripts/smoke/` (smoke, wdroz, renowacja, sonda_*): `cp` to `deploy/smoke/` (test), after merge `ssh pve-op deploy smoke`.
- `ssh pve-op logs 103 homelab-renowacja.service --since 1d`; Renovate config errors show in the Dependency Dashboard issue.
