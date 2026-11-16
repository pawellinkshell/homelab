---
type: Policy
description: How the agent changes hosts without root shells.
code_refs: [deploy/pve-op/**, deploy/claude-gate/**, deploy/claude-code/**]
docs: [docs/pve-op.md, docs/claude-gate.md, deploy/claude-gate/README.md, deploy/claude-code/README.md]
updated: 2026-11-16 (HOM-321, HOM-313, HOM-231, HOM-309, HOM-296, HOM-286, HOM-230, HOM-228, HOM-272, HOM-251, HOM-134, HOM-233, HOM-223, HOM-212, HOM-182, HOM-259)
stale_after: 2027-02-11T00:00:00Z
---
# Host access: pve-op first, toggle last

## Facts
- Hosts: Lenovo `pve` (192.168.51.10), ASUS `pbs` + PBS (192.168.51.14, on only ~01:55–04:47 for backup), CT 101 apps (Docker), CT 103 agent (192.168.51.15), CT 104 Cezar, CT 105 `gh-runner` (GitHub Actions runner; pve-op: status, restart the runner unit, apt-upgrade, snapshot), CT 107 `lab` (Caddy + homelab CA, card `lab-https`; pve-op: `deploy lab`, restart `caddy.service`, apt-upgrade, snapshot), CT 108 `bramka` (agent gate, 192.168.51.25, HOM-309; no agent account or ssh; pve-op: `deploy bramka`, status/logs/restart `bramka.service`, apt-upgrade, snapshot).
- `ssh pve-op <op>`: no toggle, mode `enforce`, logged, 40 changing ops per local day (`policy.toml` `[limits]`, resets at midnight; HOM-223). When used up: wait for midnight, never copy files via `ssh docker` instead. `ssh pve-op help` lists ops; `can-i <op> <args>` dry-checks.
<<<<<<< HEAD
- Ops: status, logs, run listed oneshot units (incl. `kopia-poza-domem-narzedzia.service`, HOM-251), restart listed services, snapshots, `apt-upgrade` in CTs, `deploy <component>` (files from `origin/main` per `deploy/<c>/manifest.json`), `diag <target> config|disk|storage|snapshots|docker|sums`, `drift [json]` (HOM-313: all components and stacks vs `origin/main` in ONE read call, no counter, lists the date of the oldest undeployed change), `app-diff`/`app-deploy <stack>` for CT 101 (agent runs `scripts/smoke/wdroz.py <stack>` instead: deploy + smoke + `app-rollback` on failure), `mkdir-app 101 <name>`, stacks incl. `wymiana` (file exchange, HOM-257), `glos` (voice assistant, HOM-259) and `tailnet` (tailnet names, card `tailscale`), `asus-poweroff`, `self-update-diff`/`self-update`.
- `self-update` (HOM-286, lane 2): installs only `/usr/local/sbin/pve-op` + `/etc/pve-op/policy.toml` from `origin/main` (list in code); new version's `test_pve_op.py` runs first in a repo-shaped temp copy with every policy component/stack `deploy/<x>/manifest.json` (HOM-309; fail = nothing installed), copy in `/var/lib/pve-op/backup/pve-op/`, `pve-op help` after the swap, rollback on error; log + tile line „Wersja (self-update)”. Off switch: policy `[self_update] allowed`. claude-gate is never installed by it (owner only).
=======
- Ops: status, logs, run listed oneshot units (incl. `kopia-poza-domem-narzedzia.service`, HOM-251), restart listed services, snapshots, `apt-upgrade` in CTs, `deploy <component>` (files from `origin/main` per `deploy/<c>/manifest.json`), `diag <target> config|disk|storage|snapshots|docker|sums`, `drift [json]` (HOM-313: all components and stacks vs `origin/main` in ONE read call, no counter, lists the date of the oldest undeployed change), `app-diff`/`app-deploy <stack>` for CT 101 (agent runs `scripts/smoke/wdroz.py <stack>` instead: deploy + smoke + `app-rollback` on failure), `mkdir-app 101 <name>`, stacks incl. `wymiana` (file exchange, HOM-257), `glos` (voice assistant, HOM-259) and `tailnet` (tailnet names, card `tailscale`) and `pocket-id` (passkeys/OIDC, HOM-231) and `immich` (HOM-321; needs the owner's one-time `chown` of `/opt/immich`), `asus-poweroff`, `self-update-diff`/`self-update`.
- `self-update` (HOM-286, lane 2): installs only `/usr/local/sbin/pve-op` + `/etc/pve-op/policy.toml` from `origin/main` (list in code); new version's `test_pve_op.py` runs first (fail = nothing installed), copy in `/var/lib/pve-op/backup/pve-op/`, `pve-op help` after the swap, rollback on error; log + tile line „Wersja (self-update)”. Off switch: policy `[self_update] allowed`. claude-gate is never installed by it (owner only).
>>>>>>> origin/main
- Lane 2 `ssh pve|asus <command>` (owner's Homepage toggle Agenci → Claude, expires): claude-gate on the host judges it (hard rules → read list → Jev), logs it, snapshots the guest before the first change. `/etc/claude-gate/lane2-mode` = `shadow` → runs nothing. claude-gate also takes the owner's ASUS buttons (HOM-272): `POST /api/asus` only writes a request file to its state dir; root `asus-zasilanie` (card `backup`) runs it, claude-gate itself never gains power rights. Read list = plainest form only (HOM-182): one line, no `$`, backtick, `\`, `#` (except a trailing `# HOM-xx`), heredoc or mixed quotes, nothing outside quotes but words, `; | && ||` and /dev/null redirects; any other form goes to Jev (+ snapshot).
- Lane 3 `ssh pve-ask|asus-ask <command>`: owner approves in Claude Code. `scp`, `rsync`, ssh options and IP forms always ask (managed settings, `deploy/claude-code`).

## Do
- Prefer pve-op; else lane 2; lane 3 when lane 2 is in shadow or stopped the command (never rephrase to get past it). Add `# HOM-xx` to commands; one combined call: state before, change, verify.
- Plain `ssh pve-op <op>`; options like `ssh -o …` are denied by managed settings.
- Vault (HOM-134): `bw`/`rbw` and Read of `~/.config/homelab/sejf-agent` are denied in CT 103; lane 2 hard rules stop `bw`, `vw-data`, `sejf-agent`, `BW_*` session variables. Use the vault only via `scripts/sejf/sejf-dostep` and `scripts/agent/sekret` (HOM-228, `docs/sejf-agenci.md`).

## Don't
- No workarounds when access is off: no `docker run -v /:/host` in CT 101, no `curl -k` to the PVE API (pin the key).
- Never touch the router, Tailscale admin, or root-owned managed settings (`/etc/claude-code/managed-settings.json`): owner only.

- After an owner merge touching `deploy/pve-op/**`: `ssh pve-op self-update-diff`, then `ssh pve-op self-update`, then `ssh pve-op help | tail -3`. Changes to `deploy/claude-gate/**` still go to the owner (install + restart).

## Check
- `ssh pve-op status <target>`, `ssh pve-op logs <unit>`.
