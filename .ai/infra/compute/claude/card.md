---
type: lxc
vmid: 103
node: okf:infra/nodes/lenovo
ip: 192.168.51.15
description: Compute unit CT 103 `claude` on node lenovo (192.168.51.15) - container of the resident Claude Code agent and its timers.
domain: agent-factory
code_refs: [.ai/platform/engine/claude-code/kod/README.md, .ai/infra/compute/claude/kod/**]
docs: [.ai/infra/nodes/lenovo/kod/README.md, .ai/infra/nodes/network/kod/README.md, .ai/platform/standards/updates/kod/README.md, .ai/infra/README.md, .ai/platform/engine/claude-code/kod/README.md]
generated: {by: claude-code/homelab, at: 2027-01-01T01:25:25Z}
stale_after: "2027-03-04"
---
# Compute `claude`: CT 103

Tier 0 compute unit of [infra](okf:infra) on node [lenovo](okf:infra/nodes/lenovo). Sessions, timers and settings are in the host agent folder [claude-code](../../../platform/engine/claude-code/card.md); this card holds only the container. `.ai/platform/engine/claude-code/kod/**` is class C (owner merges): this card only points at it. Sources in brackets.

## Facts
- LXC 103 `claude` on `pve`: Debian 13, unprivileged, `nesting=1`, `onboot=1`; 4 cores, 8 GB RAM, 2 GB swap, 16 GB on `local-lvm` (state 2026-11-24, HOM-544). [`.ai/infra/nodes/lenovo/kod/README.md` „Agent Claude Code (CT 103)”]
- Address `192.168.51.15/24` static in PVE, gateway `.1`, router reservation for MAC `BC:24:11:57:72:A8` (`claude.home`); DNS `.13` in PVE with `options single-request-reopen`. [`.ai/infra/nodes/lenovo/kod/README.md`; `.ai/infra/nodes/network/kod/README.md` „Mapa adresów”]
- Inbound in the LAN, read only: state files `:8770` and the merge-guard panel `:8090`. [`.ai/infra/README.md` „Usługi na Lenovo”]
- Agent user `claude` without sudo; permission rules in root-owned `/etc/claude-code/managed-settings.json`. Keys to other guests and hosts accept logins only from `192.168.51.15`. [`.ai/infra/nodes/lenovo/kod/README.md` CT 103 tables]
- Load: `zasoby.json` every 5 min (load, PSI, swap) feeds a dashboard tile, a Gatus alert and the cap on parallel agent sessions. [`.ai/infra/nodes/lenovo/kod/README.md` „Zużycie Claude”]
- Updates: unattended-upgrades security; before a host change a `pct snapshot`, kept 7 days. Backup: CT disk in nightly vzdump (`all=1`). [`.ai/platform/standards/updates/kod/README.md`; `.ai/infra/nodes/lenovo/kod/README.md` „Kopie zapasowe”]
- Scheduled jobs of user `claude` (`ct103-zadanie@<job>`, its `ct103-*.timer` files, the failure alarm) are pve-op component `claude`, code in `kod/`. A job is an offer `kind: job` in the `module.yaml` of the unit that owns it (command, schedule, `persistent`, `delay`; HOM-2169). The wiring binds them all into `.ai/domains/_spiecie/claude/katalog.json`; `zadania.py --write` makes the timers and their manifest entries from it, and the installed runner reads the command from the same catalog in main-ro. So a new command is live after the merge, a new or changed schedule after `ssh pve-op deploy claude`. A removed or renamed job leaves its timer enabled on the host: disable and delete it as root. Job `tokeny-claude` (:14/:44) carries the Claude tokens of the CT 101 services from the vault, card [secrets](../../../okf/secrets.md) (HOM-1964); job `linear-token` (Monday 06:20) renews the token of the Linear app, a no-op until the app files exist (HOM-623); job `linear` (every 6 h at :15) archives closed Linear issues, card [linear](../../../platform/engine/linear/card.md) (HOM-2192) (HOM-1781). `node-update` (Node, `okf`, `gh`; pins in its head) runs from a checkout through `ct103-node-update.timer`; it is not in the manifest. [kod/README.md]
- `ct103-zadanie@macierz-stan` has drop-in `ct103-zadanie-macierz-stan.conf` (HOM-626): read-only GitHub token `github-odczyt.env`, `~/.config/gh` hidden; `ct103-zadanie@linear` has the same in `ct103-zadanie-linear.conf` (HOM-2192). `ct103-zadanie@higiena` has `ct103-zadanie-higiena.conf` (HOM-1960): same hiding, token `github-etykiety.env` (PR write for labels, no Contents). Without its token file the unit does not start. The other jobs keep the write token (`owner-inbox`). [kod/README.md]
- `ct103-owner-digest.timer` (08:00 and 18:00 local, `Persistent`) runs `owner-inbox digest` (HOM-2088), card [owner-inbox](../../../okf/owner-inbox.md). [kod/README.md]
- Node.js 22 LTS, `pyright`, claude-hud and `okf` for CT 103 (HOM-374): user-level in `~/.local` via `.ai/infra/compute/claude/kod/node-update` (timer `ct103-node-update` daily 05:25, HOM-418, sha256-checked Node tarball; pyright `latest`; claude-hud pinned `HUD_COMMIT`, bump only by PR, class C; `okf` binary of okf-agent-memory pinned `OKF_VERSION`, sha256 from the release `checksums.txt`, Renovate custom regex manager bumps it, HOM-452; `gh` pinned `GH_VERSION` with release checksums, target `gh`, HOM-757: repo scripts call `~/.local/bin/gh`). `.claude/settings.json` `statusLine` runs `hud.mjs`. CT 103 also has Debian's apt `nodejs` (20, owner install 2026-12-06, security updates by unattended-upgrades) in `/usr/bin` for plain ssh shells; `merge-guard.service` has `~/.local/bin` first on PATH, so etap2 `run_checks` runs the panel tests `PanelBlocks` with Node 22. Without any node they fail, never skip (HOM-1100). [kod/README.md „Node.js, pyright, claude-hud i okf w CT 103”]
- Laptop WSL (HOM-1527): `node-update instaluj-wsl` writes the user units `homelab-node-update.{service,timer}` (daily, `Persistent=true`, no sudo): `git pull --ff-only` of `~/.local/share/homelab/main-ro`, then from that copy `pyright` (with node), `okf`, `gh`; no claude-hud. A change to the unit text needs a re-run of `instaluj-wsl`. [kod/README.md „Narzędzia agenta w WSL na laptopie”]

## Do
1. Resource changes: owner with `pct set` over lane 3, with a plan in Linear.

## Don't
- Never widen a key's `from=` beyond `192.168.51.15`.

## Check
- `ssh pve-op diag 103 config`; the „CT 103 — obciążenie” tile.
