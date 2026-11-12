# CLAUDE.md — working rules for the `homelab` repo

The repo holds the homelab documentation (MkDocs, `docs/`) and the configuration deployed to hosts (`deploy/`). Plans and tasks live in Linear, team **HOM**.

These rules apply to agents (e.g. Claude Code in CT 103, agents in Cezar, CT 104) and are the basis for PR review.

## Language (HOM-76)

English costs fewer tokens than Polish (measured: the same text is about 39% more tokens in Polish). Pick the language by who reads the text:

- **Agent-facing → English:** this file, Cezar workflow prompts (`.ai/cezar/`), reviewer matrices, eval keys, agent memory, tool output meant for agents, commit messages. Reason in English.
- **Owner-facing → Polish:** documentation (`docs/`, `README.md` files), PR titles and descriptions, Linear issues and comments, every question or answer addressed to the owner in chat.
- When a Polish section title or label is referenced (e.g. „Faza 4”), quote it as is.

## Changes to the repo

- Every change reaches `main` only through a PR. The PR description contains `Closes HOM-xx`. If no issue exists yet, create it first.
  Exception: Renovate PRs (`renovate[bot]`, image updates) have no Linear issue. Deployment procedure: [`docs/aktualizacje.md`](docs/aktualizacje.md), section „Faza 4”.
- Do not open a PR with unfinished work. A work branch may exist, but open the PR only for a finished change or as a Draft.
- A configuration change in `deploy/` requires a documentation update in the same PR: address catalog, host description and Proxmox notes.
- **Every new PVE guest (VM/CT) and every new app or service gets three things in the same PR.** Without them the deployment is not finished:
  1. **Homepage tile** (`deploy/homepage/config/services.yaml`): link, description, PVE status (`proxmoxNode`/`proxmoxVMID`); for a CT also „System CT xxx” in the Aktualizacje section (entry in `LXC_TILES` in `hoststats.py`). Put the tile in an existing group; a new group needs a `tab` in `settings.yaml` → `layout` (pages: [`deploy/homepage/README.md`](deploy/homepage/README.md), „Układ panelu”).
  2. **Backup**: confirm the data is in the nightly `vzdump` or in a separate job. Bind mounts and disks outside `vzdump` need their own copy. After the first night, check that the copy exists.
  3. **Automatic updates** for every layer: OS (`deploy/unattended-upgrades`), Docker images (Renovate + WUD), and whatever apt and Renovate cannot see (npm, pip, binaries) via its own timer or an entry in the update report.
- Prepare changes to `.github/workflows/` as a diff for the owner to commit. The agent token has no Workflows permission.
- PR checks (`.github/workflows/pr-checks.yml`) inform but do not block merging. Run them locally before a PR:
  - `python3 scripts/checks/run_checks.py` picks the checks by changed files (IP map, Homepage, links; `deploy/` without docs fails). `--all` runs every check. `check_homepage.py` needs PyYAML; without it, outside CI, it prints SKIP (CI runs it).
- **Own the CI result (HOM-84).** After opening a PR and after every push to it, wait for the GitHub runs (`gh run list --branch <branch>`, `gh run watch <id>`; `gh pr checks` has no permission) and read the failure log (`gh run view <id> --log-failed`). Fix failures yourself, push, and repeat until every run is green. Report the PR to the owner only when it is green, or with a clear note of what only the owner can fix (e.g. `.github/workflows/`). The owner must never have to point out a failing PR.
- **Cezar review and auto-merge (HOM-86, [`docs/pr-review.md`](docs/pr-review.md)).** When CI is green, save the Linear issue text (title + description) to a scratch file and run `scripts/agent/pr-review <PR> --issue-file <file>`. It reviews the head SHA in Cezar and comments on the PR; post the verdict to Linear too. FAIL: fix, push, wait for CI, review again; after 2 failed rounds ask the owner. PASS: run `scripts/agent/automerge <PR>`. It merges class A (`docs/**`, `README.md`, `mkdocs.yml`, `scripts/**` outside class C) and class B (HOM-132: `deploy/<stack>/**` for the Docker Compose stacks in CT 101 listed in the script: Homepage config, app code, scripts and configs); then comment on the issue in Linear, and after class B deploy the stack (`ssh pve-op app-deploy <stack>`) and verify it. Class B never covers the files that define what runs: compose files (and any stack YAML/JSON that could be one), `Dockerfile`, `*.env.example`, `ts-config/`; those, a removed or renamed file and an `.env` file go to the owner. Class C is owner only and listed in `.github/CODEOWNERS`: `CLAUDE.md` and `.claude/**` in any directory, `.ai/**`, `.github/**`, `scripts/agent/**`, `scripts/checks/**`, `scripts/jev/**`, `deploy/pve-op/**`, `deploy/claude-gate/**`, `deploy/claude-code/**`, `deploy/cezar/**` and the components `pve-op deploy` installs as root. When it refuses, report the PR to the owner as ready to merge, with the review result. Never merge any other way, never edit the class lists outside an owner-merged PR, and never start a new review just to replace a FAIL without changing the code.
- Agent tasks have a „Kryteria akceptacji” section (and „Poza zakresem” when useful). Cezar's reviewer step grades the change against it; template in [`deploy/cezar/README.md`](deploy/cezar/README.md).

## Secrets

- Never write secrets to the repo: tokens, passwords, private keys or `.env` contents.
- Token names and paths to secret files may be in the repo. Values may not.
- Homepage config references secrets via `{{HOMEPAGE_VAR_*}}`. Values live only in `/opt/homepage/.env` in CT 101. Add every new variable with an empty value to `deploy/homepage/.env.example`.
- When the owner creates a token, give them commands to run themselves, e.g. `read -rs` and a write to a file. Never ask them to paste a secret into chat.
- Tokens get minimal permissions, read-only where possible (e.g. `PVEAuditor`, PBS `Audit`). Every service gets its own token.

## IP addresses

Network `192.168.51.0/24`. The rule and the address map are in [`docs/service-addresses.md`](docs/service-addresses.md) (section „Adresacja sieci”).

- **Before assigning a static IP, check that it is free.** Check the address map and the router reservation list. Also check that nothing on the network answers on that address (ARP).
- **Take the address from `.16`–`.99`**, the first free one on the map. Never use `.2`–`.9` or the DHCP pool `.100`–`.254`.
- **Ask the owner for a router reservation** for the NIC's MAC. The agent has no router access.
- Add the new address to the map in the same PR that uses it. The „Mapa adresów IP” check rejects addresses missing from the map.
- DHCP hands out AdGuard (`192.168.51.13`) as DNS and the router (`192.168.51.1`) as fallback; home internet must work without the Lenovo. Both servers must answer `*.home` the same way: create a new name as the host name in the router reservation, never as an AdGuard-only alias.

Why it matters: in [HOM-30](https://linear.app/pawel-linkshell-homelab/issue/HOM-30) CT 103 got AdGuard's address and took down DNS for the whole network.

## Agent access and permissions

- The agent has a `claude` account with `sudo` on `pve` and the ASUS (`ssh pve`, `ssh asus`), but **access is off by default**. The owner turns it on with a Homepage toggle (AI → Claude, expires on its own); see [`deploy/claude-gate`](deploy/claude-gate/README.md). When access is off, ask the owner to enable it instead of looking for a workaround.
- **Use `ssh pve-op <op>` first** ([`docs/pve-op.md`](docs/pve-op.md), HOM-82): status, logs, starting listed oneshot units, restarting listed services, snapshots and `apt-upgrade` in CTs, on `pve`, with no toggle and no approval. `ssh pve-op help` lists what is allowed. The mode is `enforce` since 2026-11-11 (HOM-90): changes run for real, logged and limited per day; `deploy <component>` installs merged files from `origin/main`. HOM-130 adds: `diag <target> config|disk|storage|snapshots|docker|sums` instead of read-only `ssh pve`; `app-diff`/`app-deploy <stack>` instead of `scp` to `/opt/<stack>` in CT 101 (files from `origin/main` per `deploy/<stack>/manifest.json`, never `.env` or data dirs, allowed by day); `mkdir-app 101 <name>`; `asus-poweroff` (only when PBS is idle); `can-i <op> <args>` to check a call without running it. Ask for the toggle only for what pve-op cannot do (tier 3). Cezar runs pve-op work end to end with the workflow `host-op` (plan → check → review → execute → verify).
- **Lanes for root on `pve`/ASUS (HOM-131, [`docs/claude-gate.md`](docs/claude-gate.md)).** Lane 1: `ssh pve-op <op>`. Lane 2: `ssh pve <command>` / `ssh asus <command>` (toggle on): claude-gate judges the command on the host (hard rules → read list → Jev), logs it, and snapshots the guest before the first change; no click. Lane 3: `ssh pve-ask <command>` / `ssh asus-ask <command>`: the owner approves it in Claude Code. While `/etc/claude-gate/lane2-mode` is `shadow`, lane 2 runs nothing: use lane 3. When lane 2 stops a command, never rephrase it to get past the gate; send it through lane 3 if it is needed. Add the issue to the command as a comment (`# HOM-xx`) so the log has it. `scp`, `rsync`, ssh options and IP forms always ask. The rules live in `/etc/claude-code/managed-settings.json` in CT 103 (root-owned, source [`deploy/claude-code`](deploy/claude-code/README.md)); the owner changes them, never the agent. Combine lane-3 steps into one `ssh` call so the owner approves a step, not each line. Check the state before a change and verify the result after.
- The owner changes the router and the Tailscale admin panel; the agent has no access to them.
- Membership in the `docker` group in CT 101 is not a way around permissions, e.g. `docker run -v /:/host`. Root-owned files are changed by the owner.
- PVE API connections pin the certificate's public key. Never use plain `curl -k`.

## Context handoff (HOM-85)

The owner does not run `/clear`; the agent hands off to a fresh session itself ([`docs/agent-handoff.md`](docs/agent-handoff.md)).

- **When:** a unit of work is finished (PR green, or merged and deployed and verified), and the next step is known and needs nothing from the owner.
- **Before:** checkpoint first. Linear comment on the issue (done, left, branch), memory updated, WIP pushed.
- **How:** `scripts/agent/handoff --issue HOM-xx "<English prompt: issue, next step, branch>"`. Then end the turn with one short owner message (Polish) that has the new session link. Do nothing more in the old session.
- **Never idle waiting for the owner (HOM-91).** When a unit waits on the owner (merge, toggle, router, secret, decision, `.github/workflows/`), record the ask on the issue in Linear, then continue with the next unblocked HOM issue in this session or hand it off. End the turn only when nothing actionable is left, and then list the owner items once. Never end with "what do you want me to do?".
- **Do not hand off** to retry a failing step, while CI on your own PR is red, or when the script refuses (exit 3 kill switch, 4 daily limit, 6 another handoff session still working or blocked, 7 the 5-hour limit ≥ 85%). On 6 or 7, record the next step in Linear and continue in this session or end the turn; do not retry in a loop.
- **Clean up sessions (HOM-91).** A background session stops at a permission prompt nobody sees. In handoff prompts, ask for worktrees only under `.claude/worktrees/` (`git -C /home/claude/homelab worktree add .claude/worktrees/<name> -b <branch> origin/main`): other paths need approval. After a handoff, and whenever `claude agents --json` shows a background session whose work is done or superseded (`blocked`, `idle`, or exited), stop it yourself with `claude stop <id>`. Use `claude rm <id>` only when its own worktree is under `.claude/worktrees/`, clean, and pushed. Never stop the session the owner is talking to or one that is `working`.
- One handoff per finished unit. Never hand off to retry the same failing step.

## Token economy (HOM-95)

Limits and extra credits run out; use as few tokens as the result allows. Where saving would lower quality, do not save.

- **Short sessions.** Hand off after each unit and when the context passes about 150k tokens. One topic per session.
- **One background session at a time.** Hand off the next task only after the previous one is done.
- **Less in the context.** Trim command output (`tail`, `head`, `grep`). Read file ranges, not whole files. Ask Linear for `fields`; do not re-read long issue descriptions.
- **Probes without an agent.** Check state with `ssh pve-op status/logs`, `cezar-api runs/show`, `pve-diag`, not with a Cezar `quick-task` run.
- **Short answers.** Concise reports, especially in Polish (+39% tokens). Effort matched to the step.
- **Model per task:** the [`model-routing`](.claude/skills/model-routing/SKILL.md) skill (table, how to set the model, control with `agent-eval`). Opus stays for code, root plans and reviews of `deploy/`, `.ai/`, `scripts/`, `CLAUDE.md`. Never skip a review or CI to save tokens.

## Context that is easy to forget

- The ASUS (`192.168.51.14`, PVE `pbs` + PBS) is powered on via WoL only for the nightly backup, roughly 01:55 to 04:47. Outside that window its services do not answer, and that is normal.
- The nightly `vzdump` job has `all=1`, so new PVE guests are backed up automatically. The Crucial bind mount data (`/mnt/crucial`) is not in `vzdump`; a separate script copies it.
- GitHub Pages is not used. Documentation links point to GitHub.
- Devices outside the homelab (DHCP pool) are not documented.
