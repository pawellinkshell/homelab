---
type: Module
description: Runs Claude Code agents on Linear tasks and PR reviews in an isolated container.
domain: agent-factory
code_refs: [deploy/cezar/**, scripts/cezar/**, .ai/cezar/config.json, .ai/cezar/host-op/**, .ai/cezar/tozsamosci.yaml]
docs: [deploy/cezar/README.md, docs/pr-review.md, docs/tozsamosc-agentow.md]
generated: {by: claude-code/homelab, at: 2026-11-26T22:16:00Z}
stale_after: "2027-02-11"
---
# Cezar: agent task runner in CT 104

Related: [cezar-workflows](cezar-workflows.md) (workflow files, graphs, homelab-pr path, engine 0.20.0 capabilities), [jev-gate](jev-gate.md) (command gate, Jev measurements), [agent-eval](agent-eval.md) (agent and gate grading), [pr-review](pr-review.md). Successor in migration (HOM-654): [orca](orca.md).

## Facts
- CT 104 `cezar`, 192.168.51.16 (`cezar.home`); Caddy :80 with basic auth → Cezar `127.0.0.1:4321`. Hosted mode `CEZ_REMOTE=1`, terminal off. Agent effort `medium` (`CLAUDE_CODE_EFFORT_LEVEL`).
- Runner: Claude only (Ollama removed). Config `.ai/cezar/config.json` (base `main`).
- Service folders `.ai/cezar/services/<service>/` and domains `.ai/cezar/domains/` (HOM-380, pilot `paperless`): knowledge per domain agent, format in `.ai/okf-format.md`. Contract first (HOM-611): a new Cezar service gets its `events.yaml` (emits/consumes, `status: proposed` for events no code writes yet) in the first PR, before any code that emits or consumes them; code PRs then follow that contract. `homelab-pr` node `context` (HOM-381, check between triage and `implement`, both ports → `implement`) runs `scripts/agent/kontekst --cezar`: task of `$CEZ_RUN_ID` → `Obszar` (Linear labels when `scripts/agent/linear` works in CT 104, else the description line) → `<git dir>/cezar-kontekst.md`, read by `implement`; never fails the run. Gap: step `allowedTools` is static per workflow and only pre-approves, so Cezar cannot narrow tools per service (needs a per-service workflow).
- Review step grades against „Kryteria akceptacji” (A rows) and CLAUDE.md rules (R rows); verdict step fails unless `pass`. `pr-review` also grades `E: …` header lines (HOM-611, rows E1..En, always FAIL) from `scripts/agent/kryteria-dowody` and checks a PR's „Delta karty” against the card diff (card [pr-review](pr-review.md)).
- `pr-review` runs after the first are incremental only via the script-written `Previous-Run`/`Previous-Head` task header; the reviewer verifies it (ancestor SHA, the run's PR comment via read-only `gh`) and falls back to a full review (HOM-190, see [pr-review](pr-review.md)). The header may also carry `V: <type> | <row>` lines (Verifiability Matrix, HOM-394) that the reviewer grades as rows V1..Vn.
- Linear start without clicks (HOM-71): owner-made tracker automation (issue created, required label `agent`, `homelab-pr`, Autonomous, 5 min, grants comment + transition; `deploy/cezar/README.md` „Start bez klikania”). Only such runs write to Linear: comment with result, PR, cost, matrix; In Review after green CI. Hand-started runs write nothing.
- Agent in CT 103 uses `cezar-api runs | show <id> | GET /runs/<id>` (login `claude-ct103`, `/api/v1/*` only; password in `~/.config/homelab/cezar-api`).
- Archive (HOM-410): Cezar never archives runs itself. `scripts/cezar/archiwizuj [--godziny 24] [--tak]` (dry run by default) archives done/failed/cancelled runs finished ≥ 24 h ago via `POST /runs/<id>/archive`; timer `ct103-cezar-archiwizuj` in CT 103 daily 04:20 (HOM-418), journal `ct103-zadanie@cezar-archiwizuj`. Archived runs stay in `GET /runs` (`archived: true`), so `pr-review` run counting is unchanged; undo with body `{"archived": false}`. Most `failed` runs are pr-review verdict FAIL, not crashes.
- Identity (HOM-595, audit T10): every run is OS account `dev` with every CT 104 token; target tokens per profile (`recenzent` read-only GitHub for `pr-review` and `pr-review-b`, `diagnoza` only `pve-diag`, `zmiana` + own domain add-ons) live only in `.ai/cezar/tozsamosci.yaml`, plan in `docs/tozsamosc-agentow.md`. Ledger Cezar events carry `konto`/`profil`/`tokeny_rozdzielone`; a new workflow needs a profile there (test `test_profiles_consistent`).
- `cezar-repo-sync` timer (5 min) pulls `main` and restarts Cezar on `.ai/cezar/` change; also installs Jev gate files and `hostop.py`, and (HOM-660) the managed Codex policy `/etc/codex/requirements.toml` + `managed_config.toml` (Jev gate as Codex hook, no full-access sandbox; card [jev-gate](jev-gate.md)). `53cezar-gh`: unattended-upgrades also updates `gh` from cli.github.com (origin `gh`).
- `cezar-repo-sync` also runs `cezar-mcp-przegladarka`: registers MCP `przegladarka` (agent browser, see [agent-browser](agent-browser.md)) in `~dev/.claude.json` when `~dev/.config/homelab/bramka-token` exists (HOM-256).
- Orca terminal limits (HOM-660) replace Cezar `memoryLimitMb` for Orca runs: `/etc/environment` `ORCA_TERMINAL_MEMORY_MAX=1536M`, `ORCA_TERMINAL_MEMORY_SWAP_MAX=256M`, `ORCA_TERMINAL_PROCESS_CEILING=512` → each Orca terminal is a systemd user scope (`MemoryMax`, `MemorySwapMax`, `TasksMax`, `OOMPolicy=continue`; hard cgroup limit, OOM kill = failed step, not a pause). Needs the user D-Bus (`dbus-user-session`, `/run/user/1000/bus`) and the vars in `orcad`'s env (it starts from bare ssh, no rc files); without them `~/.orca/logs/daemon.log` logs `terminal-scopes off: no_user_manager`. Live since 2026-11-26 22:59: daemon.log `terminal-scopes` has `TasksMax=512`, `MemoryMax=1610612736`, `MemorySwapMax=268435456`; a test terminal cgroup showed `memory.max=1610612736`, `memory.swap.max=268435456`, `pids.max=512`. After a change in `/etc/environment`, `orcad` must start from a NEW ssh connection: PAM env is per connection and Orca reuses its open one, so stop orcad, the daemon AND the laptop's old `sshd-session: dev@notty`, then check `/proc/<orcad pid>/environ`. Details `deploy/cezar/README.md` „Limity terminali Orca”.
- `ssh pve-op deploy cezar` installs files per `deploy/cezar/manifest.json` (not `cezar-api`, not Jev gate files).
- CT 104 has no SSH keys to pve/ASUS/CT 101, no Docker; `pve-diag` (PVEAuditor token) is read-only; with `~dev/.config/homelab/bramka-token` present it reads via the agent gate `192.168.51.25:8203` (CT 108, HOM-309) (needed once the HOM-247 egress firewall is on). GitHub token in CT 104 (`~dev/.config/gh/hosts.yml`, fine-grained PAT `ct104-cezar`; Commit statuses **Read and write** since HOM-660, `pr-review` sets the status; verified by a status POST): `github.wait-ci` (0.20.0 `fetchPrHeadChecks`: `gh pr view` → `gh repo view` → GraphQL `object(oid:)…statusCheckRollup{state}`) needs **Actions: Read** and **Commit statuses: Read**. Without them GraphQL returns `FORBIDDEN … Resource not accessible by personal access token`, `gh` exits 1, Cezar reads it as „unavailable” and polls silently to `ci.timeout` (HOM-490, probe run `9b36596b` 2026-11-23; REST check-runs/status also 403). Run notes show only „waiting for CI”, never the error: test the token with a v1 `check` step (`POST /runs`, `worktree: false`, `readOnly: true`) running `gh api …/commits/<sha>/status`. Fixed 2026-11-23: owner added both to `ct104-cezar`; probe graph `e3886790` (check → `github.wait-ci` on PR #544) reached `ci.green` on the first poll. REST `…/check-runs` stays 403: fine-grained PATs have no „Checks” permission, so there is nothing to add; `github.wait-ci` does not use it, and agents read CI with `gh run list`.

## Do
1. Read results yourself: `cezar-api runs | head`, `cezar-api show <id>`; never ask the owner.
2. Task in Linear needs „Kryteria akceptacji”; prompts in `.ai/cezar/` are English.
3. After a Cezar restart verify the workflow list: `cezar-api GET /workflows`.

## Don't
- Never enable `tailscale funnel` for Cezar; port 4321 stays on 127.0.0.1.
- Never give CT 104 broader tokens than minimal; one token per service.

## Check
- `cezar-api runs | head -5` (state, workflow, cost); see also [pr-review](pr-review.md) for review limits.
