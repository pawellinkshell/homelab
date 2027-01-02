---
type: Module
description: CT 104 `orca` (192.168.51.16): workflow engine of unattended agent runs, run registry and Orca server behind Caddy basic auth; workflows homelab-pr, pr-review, host-op.
domain: agent-factory
code_refs: [.ai/platform/engine/orca/kod/**, .ai/platform/engine/orca/agent/events.yaml, .ai/platform/engine/orca/agent/invariants.yaml, .ai/platform/engine/orca/agent/agent.yaml]
docs: [.ai/platform/engine/orca/kod/README.md, .ai/infra/nodes/lenovo/kod/README.md]
generated: {by: claude-code/homelab, at: 2027-01-02T06:11:38Z}
stale_after: "2027-03-04"
---
# CT 104 `orca` (workflow engine and host, engine part orca)
Part of [engine](../card.md). Infra compute card (tier 0): [infra/compute/orca](../../../infra/compute/orca/card.md). Node types, ports, run file, locks, ported workflows: card [orca](../../../okf/orca.md). Rules: `agent/invariants.yaml`; events: `agent/events.yaml`; agent: `agent/agent.yaml`.

## Facts
- Orca has no declarative workflow engine, so `kod/silnik.py` walks `.ai/orca/workflows/*.yaml` itself in a `version: 2` graph shape; gates, checks and retry limits stay outside the prompt (policy clean-workflow). Every agent node names its runner (`claude` or `codex`) and model; check nodes are bash exit codes, never templated with task text. [card orca]
- Run records: `~/.local/state/homelab/orca-runs/<id>.json`, one registry per host; CT 103 reads them through `orca-rejestr` behind Caddy `/orca/*`. [card orca-ct104]
- Server: the Orca SSH-managed server in CT 104, repo `homelab` = clean clone `/home/dev/orca/homelab`, worktrees under `/home/dev/orca/workspaces/homelab/`. Default engine since HOM-728: `.ai/platform/engine/pr-flow/kod/pr-review` and `.ai/platform/engine/higiena/kod/higiena` start Orca runs; `ORCA_ENGINE_LOCAL=1` forces the local fallback (plain git worktree, decision by `przebieg decyzja`). [card orca]
- Every agent step passes the [jev](../jev/card.md) gate of CT 104's managed settings. [card [jev-gate](../../../okf/jev-gate.md)]
- Code sits in `kod/` since HOM-1796: the engine scripts (formerly `scripts/orca`) and the CT 104 host files (formerly `deploy/orca`). [`kod/README.md`]
- CT limits on `pve` (owner sets them with `pct set`): 6144 MiB RAM, 2048 MiB swap, `cpuunits 50`.
- Host stack: `.ai/platform/engine/orca/kod/manifest.json`, installed with `ssh pve-op deploy orca` (class C files).
- Caddy `:80` with basic auth serves only `/orca/*` (registry 127.0.0.1:4322); the only password-free path is `/orca/zdrowie` (Orca server and registry health for Homepage and Gatus, 503 when `orcad` is down, no run data, HOM-1106, HOM-1186).
- `homelab-npm-update` restarts no service (HOM-1556); a Claude Code change starts Orca `agent-eval` ([agent-eval](../../../okf/agent-eval.md), HOM-1036). pve-op `run-unit 104 homelab-npm-update.service` has no pre-check since HOM-1275.
- Timers: `homelab-repo-sync` (pulls `main`; finishes an interrupted fast-forward with `reset --soft` and fails the unit after 12 skips in a row, a failed `git fetch` counts as one (HOM-1555), smoke `orca` checks the service, HOM-1523; it also fails when the installed Jev gate does not refuse a forced push by a hard rule, HOM-2017), `homelab-npm-update`, `homelab-tmp-clean` (hourly as `dev`, HOM-848, HOM-1356: removes `dev`'s /tmp temp dirs older than a day; removes `~/orca-dev-hom-<n>[-<suffix>]` clones with no file changed for 2 days (directory dates ignored) when unused, with no sibling folder, linked worktree, change or stash and every branch tip in `origin/main`, a closed PR head or, per GitHub compare, an ancestor of a closed PR head from a same-named branch (HOM-1443; dry run `HOMELAB_TMP_DRY_RUN=1`); drops `~/.npm/_cacache` above 1 GB; fails when `/` is above 85 %, /tmp inodes above 80 % or `gh pr list` fails); pve-op can run them and restart `caddy.service`. `homelab-repo-sync` also installs the managed Codex policy in `/etc/codex/` (HOM-660) and, from `origin/main`, the Claude Code settings: base file with the Jev hooks and the shared `managed-settings.d/10-wspolne.json` from `.ai/platform/engine/claude-code/kod` (HOM-718), plus `/etc/gitconfig` with the commit-msg hook for homelab clones (HOM-790, card orca-ct104); `53orca-gh` lets unattended-upgrades update `gh` from cli.github.com.
- CT 103 reaches only the Orca run registry at `/orca/api/v1` (`orca-rejestr.service`, 127.0.0.1:4322) with the API-only login file `~/.config/homelab/orca-rejestr` (keys `ORCA_REJESTR_URL`, `_USER`, `_PASS`; HOM-69, HOM-1531); the old engine client left the repo in HOM-1276; `GET /runs/<id>/files/orca-review.md|orca-review-b.md` gives the full kept review report to `pr-review --result` (HOM-807).
- pve-op `deploy orca` enables and restarts `orca-rejestr.service` because the manifest installs its unit file; `status` of it is not in the pve-op policy, so check it with `curl -s 127.0.0.1:4322/api/v1/runs` in CT 104. It enables `orcad.service` (Orca server, HOM-1186) but never restarts it: live reviews and schedules run there.
- Workflow and process detail: cards [orca](../../../okf/orca.md), [orca-ct104](../../../okf/orca-ct104.md).
- Linear (HOM-71): key `orca_dev_ct_104` (HOM-1631) reads and writes (issues + comments, team Homelab only). The label `agent` is read by `.ai/platform/engine/orca/kod/wyzwalacz` (card orca).

## Do
1. After an owner merge of `.ai/platform/engine/orca/kod/**`: `ssh pve-op deploy-diff orca`, `ssh pve-op deploy orca`, then `ssh pve-op status 104 caddy.service` and `curl -s http://192.168.51.16/orca/zdrowie`.
- A new or changed workflow follows policy [clean-workflow](../../policies/clean-workflow.md): one effect, bounded retries, gates outside the prompt.
- Engine flags in `kod/silnik.py` are class C (owner only). [`CLAUDE.md` „Changes to the repo”]

## Don't
- Never start a second engine on a run (`walk()` holds the run lock); cancel with `przebieg cancel`. [card orca]
- Never change the Caddy auth or add registry logins: owner (`orca-set-password`, `orca-add-agent`).

## Check
- `ssh pve-op status 104 caddy.service`; `curl -s http://192.168.51.16/orca/zdrowie` gives `{"ok": true}`.

## Glossary
- workflow: an Orca process file in `.ai/orca/workflows/`.
