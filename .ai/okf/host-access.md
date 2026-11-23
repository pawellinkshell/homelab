---
type: Policy
description: How the agent changes hosts without root shells.
domain: platform
code_refs: [deploy/pve-op/**, deploy/claude-gate/**, deploy/claude-code/**]
docs: [docs/pve-op.md, docs/claude-gate.md, deploy/claude-gate/README.md, deploy/claude-code/README.md]
generated: {by: claude-code/homelab, at: 2026-11-23T06:00:00Z}
stale_after: 2027-02-11T00:00:00Z
---
# Host access: pve-op first, toggle last

Service folder (events, rules, agent profile): [pve-op](../cezar/services/pve-op/card.md).

## Facts
- Hosts: Lenovo `pve` (192.168.51.10), ASUS `pbs` + PBS (192.168.51.14, on only ~01:55–04:47 for backup), CT 101 apps (Docker), CT 109 `krytyczne` (192.168.51.26, created by `deploy/krytyczne/utworz-ct.sh`, HOM-359: Docker; panel (HOM-367), Pocket ID and vault (HOM-370); night-only deploys like CT 101; agent `ssh krytyczne` = account `claude` in group docker, like `ssh docker`), CT 103 agent (192.168.51.15), CT 104 Cezar, CT 105 `gh-runner` (GitHub Actions runner; pve-op: status, restart the runner unit, apt-upgrade, snapshot), CT 107 `lab` (Caddy + homelab CA, card [lab-https](../cezar/services/lab/card.md); pve-op: `deploy lab`, restart `caddy.service`, apt-upgrade, snapshot), CT 108 `bramka` (agent gate, 192.168.51.25, HOM-309; no agent account or ssh; pve-op: `deploy bramka`, status/logs/restart `bramka.service`, apt-upgrade, snapshot).
- `ssh pve-op <op>`: no toggle, mode `enforce`, logged, 40 changing ops per local day (`policy.toml` `[limits]`, resets at midnight; HOM-223). When used up: wait for midnight, never copy files via `ssh docker` instead. `ssh pve-op help` lists ops; `can-i <op> <args>` dry-checks.
- Ops: status, logs, run listed oneshot units (incl. `kopia-poza-domem-narzedzia.service`, HOM-251), restart listed services, snapshots, `apt-upgrade` in CTs, `deploy <component>` (files from `origin/main` per `deploy/<c>/manifest.json`) (e.g. `straznik-lacza`, the pve link guard, HOM-475), `diag <target> config|disk|storage|snapshots|docker|sums`, `drift [json]` (HOM-313: all components and stacks vs `origin/main` in ONE read call, no counter, lists the date of the oldest undeployed change), `app-diff`/`app-deploy <stack>` in the CT its manifest names (`"ct"`: `101` or `109`, HOM-359; agent runs `scripts/smoke/wdroz.py <stack>` instead: deploy + smoke + `app-rollback` on failure), `mkdir-app 101|109 <name>`, stacks incl. `wymiana` (file exchange, HOM-257), `glos` (voice assistant, HOM-259) and `tailnet` (tailnet names, card [tailscale](tailscale.md)) and `pocket-id` (passkeys/OIDC, HOM-231) and `immich` (HOM-321; needs the owner's one-time `chown` of `/opt/immich`) and `metryki` (per-container metrics, card monitoring) and (HOM-417) `firefly`, `spliit`, `zdrowie`, `beets`, `filebrowser`, `immich-power-tools` (needs the owner's one-time `chown` like `immich`); a manifest file entry with `"build": [svc]` makes app-deploy run `docker compose build --pull svc` before `up -d` when that file changes (local images `terminy`, `zbieracz`, `beets`, `essentia`); `vaultwarden` stays a manual owner deploy, `asus-poweroff`, `self-update-diff`/`self-update`.
- `self-update` (HOM-286, lane 2): installs only `/usr/local/sbin/pve-op` + `/etc/pve-op/policy.toml` from `origin/main` (list in code); new version's `test_pve_op.py` runs first in a repo-shaped temp copy with every policy component/stack `deploy/<x>/manifest.json` (HOM-309; fail = nothing installed), copy in `/var/lib/pve-op/backup/pve-op/`, `pve-op help` after the swap, rollback on error; log + tile line „Wersja (self-update)”. Off switch: policy `[self_update] allowed`. claude-gate is never installed by it (owner only).
- Lane 2 `ssh pve|asus <command>` (owner's Homepage toggle Agenci → Claude, expires): claude-gate on the host judges it (hard rules → read list → Jev), logs it, snapshots the guest before the first change. `/etc/claude-gate/lane2-mode` = `shadow` → runs nothing. claude-gate also takes the owner's ASUS buttons (HOM-272): `POST /api/asus` only writes a request file to its state dir; root `asus-zasilanie` (card [backup](backup.md)) runs it, claude-gate itself never gains power rights. Read list = plainest form only (HOM-182): one line, no `$`, backtick, `\`, `#` (except a trailing `# HOM-xx`), heredoc or mixed quotes, nothing outside quotes but words, `; | && ||` and /dev/null redirects; any other form goes to Jev (+ snapshot).
- Lane 3 `ssh pve-ask|asus-ask <command>`: owner approves in Claude Code. `scp`, `rsync`, ssh options and IP forms always ask (managed settings, `deploy/claude-code`).

## Do
- Prefer pve-op; else lane 2; lane 3 when lane 2 is in shadow or stopped the command (never rephrase to get past it). Add `# HOM-xx` to commands; one combined call: state before, change, verify.
- Plain `ssh pve-op <op>`; options like `ssh -o …` are denied by managed settings.
- Vault (HOM-134): `bw`/`rbw` and Read of `~/.config/homelab/sejf-agent` are denied in CT 103; lane 2 hard rules stop `bw`, `vw-data`, `sejf-agent`, `BW_*` session variables; (HOM-476, vault in CT 109) any `/opt/vaultwarden` path except `docker-compose.yml*` (also as a `docker run -v/--mount` source; the bare directory only after `cd`, followed only by `docker compose` without `exec|run|cp`, or `--project-directory`), `docker exec|run|cp|attach|export` on the vault containers or on a container named by `$…`/`$(…)`. (HOM-491) Also the directory named from `/opt` (`tar -C /opt vaultwarden`, `cd /opt && … vaultwarden`, `opt/vaultwarden`) and compose `exec|run|cp` on any service of a command that names `vaultwarden` (`-f`, `-p`, `COMPOSE_FILE`); `docker compose -f /opt/vaultwarden/docker-compose.yml ps|pull|up -d|logs` stays open. Use the vault only via `scripts/sejf/sejf-dostep` and `scripts/agent/sekret` (HOM-228, `docs/sejf-agenci.md`).

## Don't
- No workarounds when access is off: no `docker run -v /:/host` in CT 101, no `curl -k` to the PVE API (pin the key).
- Never touch the router, Tailscale admin, or root-owned managed settings (`/etc/claude-code/managed-settings.json`): owner only.

- After an owner merge touching `deploy/pve-op/**`: `ssh pve-op self-update-diff`, then `ssh pve-op self-update`, then `ssh pve-op help | tail -3`. Changes to `deploy/claude-gate/**` still go to the owner (install + restart); `pve-op drift` compares the claude-gate files on pve since HOM-420 (row `claude-gate`, kind `owner`; the ASUS copy of `claude-gate-check` is not checked), so a skipped install shows up within a day (HOM-412: Homepage tile broke after HOM-362). Right after such a merge, post the owner ask with the install commands, then verify from CT 103 (e.g. `curl -D- -H 'Origin: <panel>' http://192.168.51.10:8765/api/state`).

## Check
- `ssh pve-op status <target>`, `ssh pve-op logs <unit>`.
