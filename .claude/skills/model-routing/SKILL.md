---
name: model-routing
description: Which agent and which Claude model does which homelab task, and how to set the model (CT 103 sessions, handoff, Cezar workflow steps, pr-review). Use before starting a session, a handoff, a Cezar run or a probe, and when editing .ai/cezar/workflows/.
---

# Model routing (HOM-95)

Goal: the cheapest model that gives the same result. Where a cheaper model would lower quality, use Opus.
Owner decision 2026-11-08. Owner-facing copy (Polish): `docs/model-routing.md`; keep both in sync.

## Table

| Task | Agent | Model | Why |
| -- | -- | -- | -- |
| Chat with the owner, planning, code, deploys on hosts | CT 103 main session | opus | judgment, root access |
| Handoff session: code, `deploy/`, `.ai/`, `scripts/`, `CLAUDE.md` | CT 103 `scripts/agent/handoff` | opus (pinned by default) | implementation quality |
| Handoff session: only `docs/` / Linear text | CT 103 `handoff --model sonnet` | sonnet | prose, no code risk |
| Handoff `--domain research` without design decisions: gather facts, measure, compare, answer a closed question | CT 103 `handoff --model sonnet --domain research` | sonnet | read-only like the agent-eval cases backup and snapshot (PASS on Sonnet 11-08, 11-15); HOM-343: research on Opus cost 2.88 USD/session vs 0.45 on Sonnet |
| Handoff `--domain deploy` with a ready plan: merged PR, deploy and verify steps written in the issue or checkpoint | CT 103 `handoff --model sonnet --domain deploy` | sonnet | follows written steps (HOM-343) |
| Research that chooses a design (architecture, trade-offs, a plan others implement) or a deploy without written steps, or one that changes the plan | CT 103 `handoff --model opus` | opus | judgment |
| Probe: state of a unit, a run, a file | no agent: `ssh pve-op status/logs`, `cezar-api runs/show`, `pve-diag` | none | 0 tokens |
| Probe that needs an agent (read-only, one question) | Agent tool subagent with `model: haiku` | haiku | reads, no decisions |
| `homelab-pr` implement, review | Cezar | opus | code + review of code |
| `pr-review`: PR only under `docs/` | Cezar, `scripts/agent/pr-review` sets run model | sonnet | docs-only review |
| `pr-review`: anything else | Cezar | opus | `deploy/`, `.ai/`, `scripts/agent/`, `scripts/checks/`, `CLAUDE.md` |
| `pve-diagnoza` diagnose, review | Cezar, step `model: sonnet` | sonnet | read-only answer from `pve-diag` |
| `host-op` plan, review | Cezar | opus | root safety (HOM-82 review found a real hole on Opus) |
| `host-op` verify and report | Cezar, step `model: sonnet` | sonnet | read-only check |
| `agent-eval` cases backup, snapshot | Cezar, step `model: sonnet` | sonnet | mirror `pve-diagnoza` |
| `agent-eval` case code | Cezar | opus | mirror `homelab-pr` |
| `agent-eval-rfc` Clean Agent cases (HOM-527) | Cezar, step `model: sonnet` | sonnet | rule following on simulated tools, not coding |
| `graf-proba` (dry graph probe, HOM-388) | Cezar, node `model: haiku` | haiku | echoes a canned verdict, no judgment |
| Command steps (`checks`, `verdict`, `execute`, `grade`, triage) | Cezar | none | deterministic |
| Command gate, triage | Jev (OpenRouter) | Jev | fractions of a cent |

Never save tokens by skipping a Cezar review, CI, or a check before a root change.

## How to set the model

**Never rely on a default model (HOM-178).** Cezar config has `defaultModels: {}` and the CLI default moved to Fable 5.2 on 2026-11-10 (2.5x the Opus price). Every agent entry point names its model: handoff passes `--model opus` unless told otherwise, `pr-review` always sends the run model, and every agent step in `.ai/cezar/workflows/*.yaml` has `model:`, except `pr-review/review`, which takes the run model from `scripts/agent/pr-review` (start that workflow only through the script). A new agent step without `model:` is a review FAIL.

- **CT 103 session:** `claude --model <opus|sonnet|haiku>`; handoff: `scripts/agent/handoff --model sonnet --issue HOM-xx --domain docs "<prompt>"` (no flag = `--model opus`, `--domain impl`).
- **Cezar workflow step:** `model: sonnet` under the step `id`/`name` in `.ai/cezar/workflows/*.yaml`. A step model wins over the run model (Cezar 0.18 `run.js`: `step.model ?? input.model`), unless `modelsLocked` is set in Cezar config.
- **Cezar run:** `"model": "sonnet"` in the `POST /runs` body; applies to steps without their own `model`. `scripts/agent/pr-review` always sends it: `sonnet` for docs-only PRs, `opus` otherwise.
- Valid ids: `cezar-api GET "/models?runner=claude"` (aliases `opus`, `sonnet`, `haiku`).
- After a workflow change reaches CT 104 (`cezar-repo-sync`), check `cezar-api GET /workflows`: no `issues`, steps in order.

In the handoff prompt for Sonnet name the closed question or the plan's location (PR, checkpoint comment). If a Sonnet session hits a design decision or a failed deploy step that the plan does not cover, it checkpoints and hands off with `--model opus` instead of improvising (HOM-343).

## Control

- After switching a step, run `agent-eval` (docs/agent-eval.md). Compare verdicts and cost with the previous run. After the merge also run `agent-eval-rfc` (Clean Agent M9, matrix type `model-prompt`).
- If a step gets worse (FAIL that was PASS, wrong numbers, missed criteria), move it back to Opus and note it in HOM-95 and in this table.
- Weekly: usage per agent (HOM-94 tile) before and after.
