---
type: Module
description: CT 104 `cezar` (192.168.51.16): Cezar agent task panel behind Caddy basic auth; workflows homelab-pr, pr-review, host-op.
code_refs: [deploy/orca/**, .ai/platform/services/orca/agent/events.yaml, .ai/platform/services/orca/agent/invariants.yaml, .ai/platform/services/orca/agent/agent.yaml]
docs: [deploy/orca/README.md, docs/lenovo-pve.md]
generated: {by: claude-code/homelab, at: 2026-12-14T09:45:00Z}
stale_after: "2027-02-22"
---
# CT 104 `cezar` (Cezar task panel) (host agent card)
Infra compute card (tier 0): [infra/compute/cezar](../../../../infra/compute/cezar/card.md).

Narrow host agent (HOM-516). Rules: `invariants.yaml`; events: `events.yaml`; agent: `agent.yaml`. Services on this host keep their own folders.

## Facts
- CT limits on `pve` (owner sets them with `pct set`): 6144 MiB RAM, 2048 MiB swap, `cpuunits 50`.
- Host stack: `deploy/orca/manifest.json`, installed with `ssh pve-op deploy orca` (class C files).
- `cezar.service` (hosted mode, `CEZ_REMOTE=1`, effort medium, 127.0.0.1:4321) is stopped (HOM-662) and its unit file left the repo (HOM-1275); Caddy `:80` with basic auth serves only `/orca/*` (registry 127.0.0.1:4322), no Cezar route; pve-op cannot restart `cezar.service` any more; the only password-free path is `/orca/zdrowie` (Orca server and registry health for Homepage and Gatus, 503 when `orcad` is down, no run data, HOM-1106, HOM-1186).
- `homelab-npm-update` restarts no service (HOM-1556); a Claude Code change starts Orca `agent-eval` ([agent-eval](../../../../okf/agent-eval.md), HOM-1036). pve-op `run-unit 104 homelab-npm-update.service` has no pre-check since HOM-1275.
- Timers: `homelab-repo-sync` (pulls `main`; HOM-1556: the first run after the rename disables the timers under the old names and removes their files, a shortcut until HOM-661 F; finishes an interrupted fast-forward with `reset --soft` and fails the unit after 12 skips in a row, a failed `git fetch` counts as one (HOM-1555), smoke `orca` checks the service, HOM-1523), `homelab-npm-update`, `homelab-tmp-clean` (hourly as `dev`, HOM-848, HOM-1356: removes `dev`'s /tmp temp dirs older than a day; removes `~/orca-dev-hom-<n>[-<suffix>]` clones with no file changed for 2 days (directory dates ignored) when unused, with no sibling folder, linked worktree, change or stash and every branch tip in `origin/main`, a closed PR head or, per GitHub compare, an ancestor of a closed PR head from a same-named branch (HOM-1443; dry run `HOMELAB_TMP_DRY_RUN=1`); drops `~/.npm/_cacache` above 1 GB; fails when `/` is above 85 %, /tmp inodes above 80 % or `gh pr list` fails); pve-op can run them and restart `caddy.service`. `homelab-repo-sync` also installs the managed Codex policy in `/etc/codex/` (HOM-660) and, from `origin/main`, the Claude Code settings: base file with the Jev hooks and the shared `managed-settings.d/10-wspolne.json` from `deploy/claude-code` (HOM-718); `53orca-gh` lets unattended-upgrades update `gh` from cli.github.com.
- CT 103 reaches only the Orca run registry at `/orca/api/v1` (`orca-rejestr.service`, 127.0.0.1:4322) with the API-only login file `~/.config/homelab/orca-rejestr` (keys `ORCA_REJESTR_URL`, `_USER`, `_PASS`; HOM-69, HOM-1531); the old engine client left the repo in HOM-1276; `GET /runs/<id>/files/orca-review.md|orca-review-b.md` gives the full kept review report to `pr-review --result` (HOM-807).
- pve-op `deploy orca` enables and restarts `orca-rejestr.service` because the manifest installs its unit file; `status` of it is not in the pve-op policy, so check it with `curl -s 127.0.0.1:4322/api/v1/runs` in CT 104. It enables `orcad.service` (Orca server, HOM-1186) but never restarts it: live reviews and schedules run there.
- Workflow and process detail: cards [cezar](../../../../okf/cezar.md), [cezar-workflows](../../../../okf/cezar-workflows.md).
- Linear (HOM-71): key `cezar-ct104` reads and writes (issues + comments, team Homelab only). Tracker automation „issue created + label `agent`” → `homelab-pr` is made by the owner in the cockpit (write grants only there); the run reports back to its issue (card cezar-workflows). Checked 2026-12-01 (HOM-816): Cezar's `GET /api/v1/automations` lists only `agent-eval`, so this automation does not exist now and the label starts nothing.

## Do
1. After an owner merge of `deploy/orca/**`: `ssh pve-op deploy-diff orca`, `ssh pve-op deploy orca`, then `ssh pve-op status 104 caddy.service` and `curl -s http://192.168.51.16/orca/zdrowie`.

## Don't
- Never change the Caddy auth or add registry logins: owner (`orca-set-password`, `orca-add-agent`).

## Check
- `ssh pve-op status 104 caddy.service`; `curl -s http://192.168.51.16/orca/zdrowie` gives `{"ok": true}`.

## Glossary
- Cezar: agent task panel (open-mercato/cezar).
- workflow: a Cezar process file in `.ai/cezar/workflows/`.
