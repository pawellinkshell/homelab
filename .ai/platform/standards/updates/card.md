---
type: Policy
description: Platform standard for updates - every layer is updated automatically or reported, the risk model per layer, and the rules every layer's update path keeps.
domain: foundations
code_refs: [.ai/platform/standards/updates/kod/README.md, .ai/infra/compute/claude/kod/node-update]
docs: [.ai/platform/standards/updates/kod/README.md]
generated: {by: claude-code/homelab, at: 2026-12-20T11:28:02Z}
stale_after: "2027-03-17"
---
# Standard: updates

Platform standard (tier 0, [platform](../../card.md)). Updates are split by layer (decision [code-next-to-card](../../decisions/code-next-to-card.md)): each layer's card holds how it updates, this card holds only the shared rule. No other card describes updates of more than one layer (`.ai/platform/engine/okf/kod/warstwy.py`, its test runs in the checks). Sources in brackets.

## Facts
- Rule: every layer is updated automatically or reported on Homepage (tiles „Systemy” and „Aplikacje” on the Kopie i aktualizacje page); the owner learns about an update from Homepage. [`.ai/platform/standards/updates/kod/README.md` „Model według ryzyka”]
- Risk model, one row per layer [`.ai/platform/standards/updates/kod/README.md` „Model według ryzyka”]:
  - Debian security patches in the containers: automatic at night, security origin only — [unattended-upgrades](../../services/unattended-upgrades/agent/card.md).
  - Docker images: Renovate PR, merge-guard merges after green gates, renowacja deploys with smoke and rollback — [updates](../../../okf/updates.md) (image mechanism), each module's own images in its card.
  - PVE and PBS hosts: pending-package report only; manual window Saturday 10:00 — [update-report](../../services/update-report/agent/card.md).
  - Appliances (HA OS VM 100, AdGuard Home CT 102): their own updaters, by hand, versions shown on Homepage — [update-report](../../services/update-report/agent/card.md) reads the versions.
  - Agent tools (Claude Code, `homelab-npm-update` 05:45, Node tools, pinned pip and binaries): self-update or their own timer, each in its unit card — restic/rclone [nightly-backup](../../services/nightly-backup/agent/card.md), CT 201 [compute iphone-kopia](../../../infra/compute/iphone-kopia/card.md), Mermaid [homepage](../../../modules/homepage/card.md), smart-home inventory pip [homeassistant](../../../modules/homeassistant/card.md); Node tools below.
- Node.js 22 LTS, `pyright`, claude-hud and `okf` for CT 103 (HOM-374): user-level in `~/.local` via `.ai/infra/compute/claude/kod/node-update` (timer `ct103-node-update` daily 05:25, HOM-418, sha256-checked Node tarball; pyright `latest`; claude-hud pinned `HUD_COMMIT`, bump only by PR, class C; `okf` binary of okf-agent-memory pinned `OKF_VERSION`, sha256 from the release `checksums.txt`, Renovate custom regex manager bumps it, HOM-452; `gh` pinned `GH_VERSION` with release checksums, target `gh`, HOM-757: repo scripts call `~/.local/bin/gh`). `.claude/settings.json` `statusLine` runs `hud.mjs`. Details in `.ai/platform/standards/updates/kod/README.md`. CT 103 also has Debian's apt `nodejs` (20, owner install 2026-12-06, security updates by unattended-upgrades) in `/usr/bin` for plain ssh shells; `merge-guard.service` has `~/.local/bin` first on PATH, so etap2 `run_checks` runs the panel tests `PanelBlocks` with Node 22. Without any node they fail, never skip (HOM-1100). Moves to the node-update unit card with `.ai/infra/compute/claude/kod/node-update` (lane 1661).
- Laptop WSL (HOM-1527): `.ai/infra/compute/claude/kod/node-update instaluj-wsl` writes the user units `homelab-node-update.{service,timer}` (daily, `Persistent=true`, no sudo): `git pull --ff-only` of `~/.local/share/homelab/langfuse-ro`, then from that copy `pyright` (with node), `okf`, `gh`; no claude-hud. A change to the unit text needs a re-run of `instaluj-wsl`.
- Anything apt and Renovate cannot see (npm, pip, binaries) gets its own timer or an entry in the update report. [`.ai/platform/standards/updates/kod/README.md`]
- Before a change: a snapshot where the guest allows it (CT 101 cannot: bind mount; compose `.bak` copy, the old image stays local, `pg_dump` before Immich); after it: HTTP and healthcheck, the tiles, rollback when broken. [`.ai/platform/standards/updates/kod/README.md` „Zasady wspólne”]
- A new PVE guest, app or service gets automatic updates for every layer (OS, images, the rest) in the same PR. [`CLAUDE.md` „Changes to the repo”]

## Do
1. New layer or tool: put its update path in its own unit's card and add it to the update report or a tile. [`.ai/platform/standards/updates/kod/README.md`]
2. New container: add it to the unattended-upgrades targets in the same PR. [card unattended-upgrades]

## Don't
- Never update in the backup window 01:55–05:00. [`.ai/platform/standards/updates/kod/README.md` „Zasady wspólne”]
- Never pin `latest` or major-only tags: tag + `@sha256`. [`.ai/platform/standards/updates/kod/README.md` „Zasady wspólne”]
- Never describe two layers' updates in one card; link this standard instead. [decision code-next-to-card]

## Check
- Tiles „Systemy” and „Aplikacje” have no stale row; `python3 .ai/platform/engine/okf/kod/test_warstwy.py`.
