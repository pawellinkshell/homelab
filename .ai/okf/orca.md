---
type: Module
description: Orca workflow engine for the agent factory - graph files, run registry, Orca hooks and local fallback; successor of Cezar.
domain: agent-factory
code_refs: [scripts/orca/**, .ai/orca/workflows/**]
docs: [https://github.com/pawellinkshell/homelab/blob/main/scripts/orca/README.md]
generated: {by: claude-code/homelab, at: 2026-11-26T17:20:00Z}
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
- Agent step: prompt and result files in `<git dir>/orca/<run>-<node>.*`. Claude runs `claude -p --model M --output-format json --dangerously-skip-permissions` (cost and tokens from its JSON); Codex runs `codex exec --sandbox workspace-write --output-last-message`. With Orca present the step runs in an Orca terminal (`orca terminal create`, watched live); else as a subprocess.
- Orca use, each with a local fallback (`ORCA_ENGINE_LOCAL=1` forces it): worktree per run (`orca worktree create --repo name:homelab`, else `git worktree add` under `.ai/orca/worktrees/`), orchestration run per start, owner gate as an Orca decision gate plus Linear label `czeka-na-właściciela` (else `przebieg decyzja <id> approve|reject`).
- Run record `.ai/orca/runs/<id>.json` (git-ignored): Cezar's field names `status` (running|waiting|done|failed|cancelled), `workflow`, `costUsd`, `tokensUsed`, `steps`, `graphState.taken|outputs|loops`, `archived`, plus `end`, `error`, `gate`, `worktree`, `issue`, `pr`.
- Probe 2026-11-26 in CT 104 (`~/orca-dev/homelab`, local fallback, Haiku): `proba` pass run `7d85680338b3` 0.0044 USD, fail run `646b3122b73c` (one repeat, `retry.exhausted->failed`) 0.0031 USD.

## Do
1. Validate before a PR: `python3 scripts/orca/przebieg validate .ai/orca/workflows/*.yaml`; tests `python3 -m unittest scripts/orca/test_silnik.py`.
2. Start: `scripts/orca/przebieg start --workflow <name> (--issue HOM-x | --pr N | --task "...")`, `--detach` for background, `--here` for the current checkout.
3. Read results yourself: `scripts/orca/przebiegi runs | show <id> | get <id> --field graphState.taken`.

## Don't
- Never judge a run by a step being `done` (an `if` step is done on both ports): use `status`, `end` and `graphState.taken`.
- Never leave an agent node without an explicit model (skill model-routing); validation refuses it.

## Check
- `python3 scripts/orca/przebieg start --workflow proba --task "Dry-Verdict: pass" --here` ends `done (end ok)`.
