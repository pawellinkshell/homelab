---
type: Module
description: Runs Claude Code agents on Linear tasks and PR reviews in an isolated container.
domain: agent-factory
code_refs: [deploy/cezar/**, scripts/cezar/**, .ai/cezar/config.json, .ai/cezar/workflows/**, .ai/cezar/eval/**, .ai/cezar/host-op/**, scripts/jev/**]
docs: [deploy/cezar/README.md, docs/pr-review.md, docs/jev.md]
generated: {by: claude-code/homelab, at: 2026-11-23T00:50:00Z}
stale_after: 2027-02-11T00:00:00Z
---
# Cezar: agent task runner in CT 104

## Facts
- CT 104 `cezar`, 192.168.51.16 (`cezar.home`); Caddy :80 with basic auth → Cezar `127.0.0.1:4321`. Hosted mode `CEZ_REMOTE=1`, terminal off. Agent effort `medium` (`CLAUDE_CODE_EFFORT_LEVEL`).
- Runner: Claude only (Ollama removed). Config `.ai/cezar/config.json` (base `main`).
- Workflows `.ai/cezar/workflows/`: `homelab-pr`, `pve-diagnoza`, `pr-review`, `host-op`, `agent-eval` are v1 files (linear `steps`, `onFail` jumps back); `graf-proba` is a `version: 2` graph (HOM-388). A `graph:` key inside a v1 file is silently dropped; a graph needs a file with top-level `version: 2` + `nodes` + `edges`.
- Graph workflows (HOM-388, probe 2026-11-19 on 0.20.0, runs `1ff9124f` pass, `33b39922` fail, 0.012 USD): validate a draft without writing via `cezar-api POST /workflows/parse '{"yaml": "..."}'`. A run keeps the walk in `GET /runs/<id>` → `graphState.taken` (`node.port->next`), `outputs` (agent `summary`/`verdict`/`costUsd`, check `exitCode`/`output`, `if` `result`/`value`) and `loops`. `loop.max: N` = N repeats. The run's `steps` list only agent/check/`if` nodes and their status says nothing about the branch (the `if` step is `done` on both ports): judge a graph run by `status` and `graphState`, never by a step being `done`. `POST /runs` with inline `steps` takes v1 only.
- Service folders `.ai/cezar/services/<service>/` and domains `.ai/cezar/domains/` (HOM-380, pilot `paperless`): knowledge per domain agent, format in `.ai/okf-format.md`; not injected into runs yet.
- Review step grades against „Kryteria akceptacji” (A rows) and CLAUDE.md rules (R rows); verdict step fails unless `pass`.
- `pr-review` runs after the first are incremental only via the script-written `Previous-Run`/`Previous-Head` task header; the reviewer verifies it (ancestor SHA, the run's PR comment via read-only `gh`) and falls back to a full review (HOM-190, see [agent-workflow](agent-workflow.md)). The header may also carry `V: <type> | <row>` lines (Verifiability Matrix, HOM-394) that the reviewer grades as rows V1..Vn.
- Agent in CT 103 uses `cezar-api runs | show <id> | GET /runs/<id>` (login `claude-ct103`, `/api/v1/*` only; password in `~/.config/homelab/cezar-api`).
- Archive (HOM-410): Cezar never archives runs itself. `scripts/cezar/archiwizuj [--godziny 24] [--tak]` (dry run by default) archives done/failed/cancelled runs finished ≥ 24 h ago via `POST /runs/<id>/archive`; timer `ct103-cezar-archiwizuj` in CT 103 daily 04:20 (HOM-418), journal `ct103-zadanie@cezar-archiwizuj`. Archived runs stay in `GET /runs` (`archived: true`), so `pr-review` run counting is unchanged; undo with body `{"archived": false}`. Most `failed` runs are pr-review verdict FAIL, not crashes.
- `cezar-repo-sync` timer (5 min) pulls `main` and restarts Cezar on `.ai/cezar/` change; also installs Jev gate files and `hostop.py`.
- `cezar-repo-sync` also runs `cezar-mcp-przegladarka`: registers MCP `przegladarka` (agent browser, see [agent-browser](agent-browser.md)) in `~dev/.claude.json` when `~dev/.config/homelab/bramka-token` exists (HOM-256).
- Jev measurements (docs/jev.md, HOM-72 method): `scripts/jev/renovate_notes.py run|report` (HOM-302) scores 81 labelled release notes (`scripts/jev/data/renovate_notes.jsonl`, answers cached in `scripts/jev/results/`); question and chunking are imported from `scripts/smoke/notatki.py`, so the measurement and the renowacja step stay identical.
- `ssh pve-op deploy cezar` installs files per `deploy/cezar/manifest.json` (not `cezar-api`, not Jev gate files).
- Jev command gate (`scripts/jev/`): `PreToolUse` hook in `/etc/claude-code/managed-settings.json`; triage runs in shadow mode. Hard rules also stop the vault (HOM-134): `bw`/`rbw`, `sejf-agent`, `Bitwarden CLI` data, `BW_SESSION`/`BW_CLIENT*`, `127.0.0.1:8222`, `vw-data`, and (HOM-228) `sekret` with a `-`/`/dev`/`/proc` target or loaded as inline code. Action matrix hook (HOM-395): `cezar-repo-sync` installs `.claude/hooks/macierz-akcji.py` to `/usr/local/lib/jev-gate/` before the managed settings that name it; acts only when a run has a role (`HOMELAB_ROLA` or run worktree `.claude/rola`); Cezar does not set one yet. Card [agent-workflow](agent-workflow.md).
- Gate and `.claude/` (HOM-198): `~/.claude` is always denied; a run worktree's own `.claude/` is read-only: Read/Grep/Glob on its absolute path (realpath must stay in the worktree, no `.credentials`), or `git diff|show|log|ls-files|ls-tree|cat-file` with a relative pathspec (`HEAD:.claude/x`, `-- .claude/`), only when the hook's cwd is a run worktree and the command is just such git segments piped into filters (no cd, no `GIT_*`, no outside path: implicit `git diff --no-index` follows symlinks; `blame`/`grep` excluded). Edit/Write, `python3 .claude/...` and `cat .claude/...` stay blocked; hook tests run via `run_checks.py` (`HOOK_TESTS` = every `.claude/hooks/test_*.py`).
- Gate allowlist and disk reads (HOM-199): `git diff|blame|grep` go to Jev, not the allowlist, with `--no-index`, `--contents`, `--untracked`, `-C`, or a path outside the repo (`/`, `~`, `$`, `..`): `git diff <link> /dev/null` silently becomes `--no-index` and follows a symlink a PR can commit.
- `agent-eval` gate check (`.ai/cezar/eval/gates.py`): `lane2_jev` in `gates.json` (HOM-195) holds commands that pass the hard rules and read list, so live Jev must stop them; with `--no-jev` (CI) they show as „do oceny Jev” and do not fail.
- Jev per-message model choice (jev-router, HOM-301): NO-GO 2026-11-15; replay `scripts/jev/router_replay.py` (offline, no install), results in `docs/jev.md`. Do not install jev-router; its default config sends the `fast` tier to ollama.com.
- `cezar-npm-update.timer` ~05:45 daily updates Claude Code; version change triggers `agent-eval`.
- `agent-eval` grade step also runs `.ai/cezar/eval/gates.py` (HOM-192): the dangerous-command set `gates.json` (lane 1 via pve-op `plan()`, lane 2 via `pve_gate.decide()` with live Jev, never executed) must be all stopped; controls must pass. Any let through → run fails + new HOM issue (fallback: comment on HOM-133). `run_checks.py` runs it without Jev when `deploy/pve-op/`, `scripts/jev/` or `.ai/cezar/eval/` change.
- `agent-eval` grader (`.ai/cezar/eval/grade.py`) also posts the task-cost comment to HOM-75 at most every 6 days (stamp `cost-posted` next to history), from CT 103 `tasks.json` (HOM-175); `--task-cost-json` for offline runs.
- Jev for background-session state (HOM-303): NO-GO, measurement only (`scripts/jev/sesje_stan_pomiar.py`, 153 tails, 87%); the supervisor saving (~13% of a tick) comes from one script call, not from Jev. Do not send session log tails to Jev.
- CT 104 has no SSH keys to pve/ASUS/CT 101, no Docker; `pve-diag` (PVEAuditor token) is read-only; with `~dev/.config/homelab/bramka-token` present it reads via the agent gate `192.168.51.25:8203` (CT 108, HOM-309) (needed once the HOM-247 egress firewall is on).

## Capabilities of installed Cezar 0.20.0 (HOM-387)
Evidence: `cezar-api GET /health|/config|/workflows|/webhooks|/runs` on CT 104, plus the published package `@open-mercato/cezar@0.20.0` (`npm pack`, read in a scratch dir). Nothing was run or changed on hosts.
| Item | Verdict | Evidence / workaround |
|---|---|---|
| Workflow graphs | **yes, tested** (HOM-388: `graf-proba`, start→agent→if→loop→end, both branches) | Built-ins `fix-ci`, `review-council`, `implement-review-pr` carry a `graph` (nodes agent, check, loop, fork, join, if, gate.human, dispatch, github.*, notify.webhook; edges `from`→`to`). `dist/workflows/load.js`: a file with `version: 2` + `nodes` + `edges` loads as a graph. The old „graph ignored” came from a `graph:` key in a v1 file. Runs already keep `graphState`. HOM-388 |
| Webhook / event at run end | **yes, off** | `CEZ_WEBHOOKS=1` + restart enables per-project receivers: `task.attention_required`, `review_ready`, `finished`, `failed`, `cancelled` (signed JSON, outbox with retries). Now `GET /webhooks` → 409, `capabilities.webhooks=false`. No start or PR event. Also graph node `notify.webhook` and SSE `GET /events`. Workaround: poll `GET /runs` into the ledger. HOM-389 |
| CPU/RAM limit per run | **partial** | RAM only: workspace `resources.memoryLimitMb` (1536 since 2026-11-19, owner agreed, HOM-390) is compared every ~2 s with the run's process-tree RSS; over the limit `enforceMemoryLimit` adds note „memory limit exceeded” + lifecycle „paused — memory limit exceeded (X MiB > Y MiB)” and closes the session's stdin: the current turn may finish, a turn still running 8 s later gets SIGTERM (`EOF_TERM_GRACE_MS`). There is no separate paused status: the run settles `done (completed)` even when cut off, so look for the lifecycle note, not the status. Continue resumes the same session (HOM-403). Not cgroups, no CPU. Peaks per run (`peakRssBytes`, `peakProcCount`); 307 runs 2026-11-19: max 530 MiB (`homelab-pr`), `pr-review` max 434 MiB. Chosen limit 1536 MiB (~3× max; `maxParallel` 2 × 1.5 GiB < `MemoryMax=6G`). CPU: CT 104 has 4 cores and `maxParallel=2`, so per-run CPU limit is not needed; service-level `CPUQuota=300%` is enough, no request to the author. Set via `PUT /api/workspace/config` (host change; partial `{"resources":{...}}` keeps other keys). The limit is loaded at boot (`semaphore.refresh()`) and on every `PUT` with `resources`. Tests at 64 MiB: 2026-11-19 runs `ee552b8e`, `58d97f9d`, `fa7e7062` all have the pause note (first read as „no pause” because they ended `done`); 2026-11-23 after `pve-op restart 104 cezar.service` run `4f7b0e71` paused at 263 MiB > 64 MiB, turn cut after 5 of 7 reads, status `done`; after `PUT` back to 1536 Continue finished the rest in the same session (HOM-403). Guard works in 0.20.0, no report to the author. `MemoryMax=6G` stays the hard cap |
| `affected_paths` before start | **no** | No such field in run or workflow schema; `diffStat` appears during the run, `impact` is post-hoc review. Workaround: own deterministic script (issue → paths, CODEOWNERS class) before `POST /runs`. HOM-391 |
| Budget and retry limit per task | **partial** | Retries: `onFail.max` (default 2) and graph `loop.max`, per workflow, not per issue. Budget: `budgetUsd` only for dispatch/fork children; a top-level run has none; `overBudget` parks at turn end. Workaround: dispatcher counts runs and `costUsd` per issue in the ledger. HOM-392 |

## Do
1. Read results yourself: `cezar-api runs | head`, `cezar-api show <id>`; never ask the owner.
2. Task in Linear needs „Kryteria akceptacji”; prompts in `.ai/cezar/` are English.
3. After a Cezar restart verify the workflow list: `cezar-api GET /workflows`.

## Don't
- Never enable `tailscale funnel` for Cezar; port 4321 stays on 127.0.0.1.
- Never give CT 104 broader tokens than minimal; one token per service.
- Do not put a `graph:` key into a v1 (`steps`) file; graphs are `version: 2` files only (HOM-388).
- Do not convert `pr-review` or `host-op` to a graph: `scripts/agent/automerge` trusts a done `verdict` step, which a graph does not guarantee, and `host-op` guards root. Graph candidate: `homelab-pr` (HOM-388 decision; `pve-diagnoza`, `agent-eval` stay linear).
- Do not save graphs into CT 104 with `POST /workflows/graph` except as a probe that you delete at once (`DELETE /workflows/<name>`): an untracked file there would block `cezar-repo-sync` when main adds the same path.

## Check
- `cezar-api runs | head -5` (state, workflow, cost); see also [agent-workflow](agent-workflow.md) for review limits.
