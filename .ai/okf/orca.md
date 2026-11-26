---
type: Module
description: Orca workflow engine for the agent factory - graph files, run registry, Orca hooks and local fallback; successor of Cezar.
domain: agent-factory
code_refs: [scripts/orca/**, .ai/orca/workflows/**]
docs: [https://github.com/pawellinkshell/homelab/blob/main/scripts/orca/README.md]
generated: {by: claude-code/homelab, at: 2026-11-26T19:30:00Z}
stale_after: "2027-02-24"
---
# Orca: workflow engine (migration from Cezar, HOM-654)

Related: [cezar](cezar.md) and [cezar-workflows](cezar-workflows.md) (still live until HOM-662), [agent-workflow](agent-workflow.md).

## Facts
- Orca has no declarative workflow engine (its orchestration is driven by an agent), so `scripts/orca/silnik.py` walks `.ai/orca/workflows/*.yaml` itself: Cezar's `version: 2` shape (`nodes`, `edges` `from: <node>.<port>`). Gates, checks and retry limits stay outside the prompt (policy clean-workflow).
- Node types and ports: `agent` done|failed (`runner: claude|codex`, `model` required; claude model in haiku|sonnet|opus), `check` pass|fail (`command`, bash, exit code), `if` true|false (`condition.kind: output` with `ref: <node>.summary`, `op: contains|equals`; or `paths-changed` with one `glob`), `loop` repeat|exhausted (`max`; counter never resets in a run), `gate` approve|reject|timeout (`message`, `timeoutMs`, default 3 days), `git.sync-base` done|conflict|failed, `git.push` done|failed, `github.pr` created|failed (`title`, `body` or `bodyFile` in the git dir, `draft`), `github.wait-ci` green|red|timeout|failed, `end` (`status: success|failed`), `start`. An unwired port ends the run `failed` (`error: unwired port x.y`).
- Placeholders `{{task}}`, `{{issue}}`, `{{pr}}`, `{{run_id}}`, `{{base}}`, `{{title}}` are filled only in agent prompts, gate messages and the `github.pr` title/body; check commands are never templated (task text never reaches bash). Check and agent steps get env `ORCA_RUN_ID`, `ORCA_RUN_FILE`, `ORCA_BASE`, `ORCA_WORKFLOW`, `ORCA_ISSUE`, `ORCA_PR`, and `CEZ_BASE`/`CEZ_RUN_ID` for scripts not yet moved (HOM-659).
- One engine per run: `walk()` holds `flock` on `<run>.json.lock` (a second `resume` fails). `przebieg cancel` writes `status: cancelled` to the run file; the engine re-reads it before each node, after each node and on every gate/CI poll, stops there and never overwrites the cancel.
- `github.wait-ci` answers green/red only when the PR's `headRefOid` equals the worktree's `git rev-parse HEAD`; checks of an older head count as pending (WF-04).
- Agent step: prompt and result files in `<git dir>/orca/<run>-<node>.*`. Claude runs `claude -p --model M --output-format json --dangerously-skip-permissions` (cost and tokens from its JSON); Codex runs `codex exec --sandbox workspace-write --output-last-message`. With Orca present the step runs in an Orca terminal (`orca terminal create`, watched live). The terminal's shell stays open after the command, so the engine waits for `<stem>.exit` (polled every 2 s; no file by `timeoutMs` = exit 124 and the terminal is closed), never for the terminal's exit. Only the run's own env (`ORCA_RUN_*`, `CEZ_*`) is exported into it, never `ORCA_TERMINAL_HANDLE`.
- Orca use, each with a local fallback (`ORCA_ENGINE_LOCAL=1` forces it): worktree per run (`orca worktree create --repo name:homelab`, else `git worktree add` under `.ai/orca/worktrees/`), orchestration run, owner gate as an Orca decision gate plus Linear label `czeka-na-właściciela`, or `przebieg decyzja <id> approve|reject`. Orchestration commands need the calling Orca terminal (`--from $ORCA_TERMINAL_HANDLE`), so `przebieg start --detach` drives the run from an Orca terminal (`przebieg resume` there); outside one, runs and gates fall back. The engine reads a decision with `orchestration gate-list --full` (only `--full` carries `resolution`). Orca has no UI for a person to resolve a gate: an agent does it (`orchestration gate-resolve --id <gate> --resolution approve|reject --from <handle>`), and only on the owner's explicit decision (same rule as `przebieg decyzja`).
- All run-file writes happen inside `walk()` under the lock: it re-reads the run from disk first (a cancel or decision written earlier wins), then records `engineTerminal` and opens the Orca run (`attach_orca`), checks for a cancel, and only then saves. `przebieg resume` and `detach` never write the run themselves. A cancel while an agent step runs closes that agent's terminal. The step's exit code is written to `<stem>.exit.tmp` and renamed, so a poll never reads it half-written. `ORCA_TERMINAL_HANDLE` is removed from every step's env, in terminals and in the subprocess fallback.
- Server (HOM-655): Orca SSH-managed server in CT 104 (`~/.orca-remote`, CLI `~/.orca/cli/bin/orca`, laptop host `ct104-orca`, environment `ct104-orca`), repo `homelab` = clean clone `/home/dev/orca/homelab`, worktrees `/home/dev/orca/workspaces/homelab/<name>` on branches `pawellinkshell/<name>`.
- Run record `.ai/orca/runs/<id>.json` (git-ignored): Cezar's field names `status` (running|waiting|done|failed|cancelled), `workflow`, `costUsd`, `tokensUsed`, `steps`, `graphState.taken|outputs|loops`, `archived`, plus `end`, `error`, `gate`, `worktree`, `issue`, `pr`.
- Probes 2026-11-26 in CT 104, Haiku: local fallback `proba` pass `7d85680338b3` 0.0044 USD, fail `646b3122b73c` (one repeat, `retry.exhausted->failed`); through the Orca server with `--detach`: `proba` `af1a5c739ba4` done, agent step 4 s, Orca run `run_6103b67e398b`; `proba-bramka` `0fad9c3f1ab7` gate resolved in Orca → `owner.approve->ok`.

## Do
1. Validate before a PR: `python3 scripts/orca/przebieg validate .ai/orca/workflows/*.yaml`; tests `python3 -m unittest scripts/orca/test_silnik.py`.
2. Start: `scripts/orca/przebieg start --workflow <name> (--issue HOM-x | --pr N | --task "...")`, `--detach` for background, `--here` for the current checkout.
3. Read results yourself: `scripts/orca/przebiegi runs | show <id> | get <id> --field graphState.taken`.

## Don't
- Never judge a run by a step being `done` (an `if` step is done on both ports): use `status`, `end` and `graphState.taken`.
- Never leave an agent node without an explicit model (skill model-routing); validation refuses it.

## Check
- `python3 scripts/orca/przebieg start --workflow proba --task "Dry-Verdict: pass" --here` ends `done (end ok)`.
