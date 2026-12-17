---
type: Module
description: Updates outside apt and image Renovate: restic/rclone, Node tools in CT 103, CT 201 iphone-kopia, Mermaid, pinned pip.
domain: platform
code_refs: [scripts/agent/node-update, .ai/platform/services/nightly-backup/kod/kopia-poza-domem-narzedzia.*, .ai/infra/compute/iphone-kopia/kod/ct/setup.sh, .ai/infra/compute/iphone-kopia/kod/ct/requirements-narzedzia.txt, .ai/modules/homepage/kod/audyt-budowa/mermaid.json, .ai/modules/homepage/kod/audyt-budowa/mermaid.py, .ai/modules/homeassistant/kod/requirements.txt]
docs: [docs/aktualizacje.md, .ai/modules/homeassistant/kod/README.md]
generated: {by: claude-code/homelab, at: 2026-12-17T16:00:00Z}
stale_after: "2027-02-11"
sources:
  - {id: c-pip, resource: "https://github.com/pawellinkshell/homelab/blob/main/renovate.json#L41", x-homelab-sha: "de473669d742"}
  - {id: c-pip-disable, resource: "https://github.com/pawellinkshell/homelab/blob/main/renovate.json#L138", x-homelab-sha: "ba06758aa150"}
---
# Updates of tools outside apt and image Renovate

Part of [updates](updates.md) (who updates what, rules for Renovate PRs).

## Facts
- restic and rclone on pve (offsite copy, HOM-251): `kopia-poza-domem-narzedzia.timer` Sat 10:30 runs their signed self-update; first install from `PINS` in `.ai/platform/services/nightly-backup/kod/kopia-poza-domem` (sha256). Versions on tile „Kopia poza domem”.
- Node.js 22 LTS, `pyright`, claude-hud and `okf` for CT 103 (HOM-374): user-level in `~/.local` via `scripts/agent/node-update` (timer `ct103-node-update` daily 05:25, HOM-418, sha256-checked Node tarball; pyright `latest`; claude-hud pinned `HUD_COMMIT`, bump only by PR, class C; `okf` binary of okf-agent-memory pinned `OKF_VERSION`, sha256 from the release `checksums.txt`, Renovate custom regex manager bumps it, HOM-452; `gh` pinned `GH_VERSION` with release checksums, target `gh`, HOM-757: repo scripts call `~/.local/bin/gh`). `.claude/settings.json` `statusLine` runs `hud.mjs`. Details in `docs/aktualizacje.md`. CT 103 also has Debian's apt `nodejs` (20, owner install 2026-12-06, security updates by unattended-upgrades) in `/usr/bin` for plain ssh shells; `merge-guard.service` has `~/.local/bin` first on PATH, so etap2 `run_checks` runs the panel tests `PanelBlocks` with Node 22. Without any node they fail, never skip (HOM-1100).
- Laptop WSL (HOM-1527): `scripts/agent/node-update instaluj-wsl` writes the user units `homelab-node-update.{service,timer}` (daily, `Persistent=true`, no sudo): `git pull --ff-only` of `~/.local/share/homelab/langfuse-ro`, then from that copy `pyright` (with node), `okf`, `gh`; no claude-hud. A change to the unit text needs a re-run of `instaluj-wsl`.
- `update-report` lists LXC on both hosts (ASUS: CT 201). CT 201 `iphone-kopia` gets `unattended-upgrade` from the nightly `iphone-kopia-noc` (its own 05:15/05:30 timers never fire, ASUS is off); netmuxd pinned in `.ai/infra/compute/iphone-kopia/kod/ct/setup.sh` (Renovate regex manager, rerun setup.sh after merge), pip tools in `requirements-narzedzia.txt` (HOM-120; Renovate PRs, see `renovate.json`).
- Mermaid for the audit pages (HOM-422): `custom.regex` manager on `"wersja"` in `.ai/modules/homepage/kod/audyt-budowa/mermaid.json` (datasource npm, depName mermaid), no automerge. The Renovate PR stays red until someone runs `python3 .ai/modules/homepage/kod/audyt-budowa/mermaid.py` on its branch (new `.ai/modules/homepage/kod/audyt/lib/mermaid-N.js` parts) and adds the new gitleaks fingerprint of `mermaid-5.js`-like hits to `.gitleaksignore`; then `ssh pve-op app-deploy homepage`.
- CT 103 smart-home inventory (HOM-267): `roombapy` and `garminconnect` pinned in `.ai/modules/homeassistant/kod/requirements.txt` (Renovate `pip_requirements`, owner merges); after merge the agent reinstalls the venv `~/.local/share/smart-home-inwentarz/venv` (`.ai/modules/homeassistant/kod/README.md`, „Zależności”). `.ai/infra/compute/iphone-kopia/kod/ct/requirements-narzedzia.txt` is in the `pip_requirements` file patterns[^c-pip] and `!.ai/infra/compute/iphone-kopia/kod/**` exempts it from the disable rule[^c-pip-disable], so it gets Renovate PRs (owner merges; rerun `setup.sh` after merge).
