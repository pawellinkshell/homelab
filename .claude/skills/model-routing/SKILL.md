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

## Step type → model → effort (HOM-575)

Pick the row by what the step does, not by who runs it. Effort is `medium` everywhere today (owner 2026-11-12; since HOM-718 the shared managed file `deploy/claude-code/managed-settings.d/10-wspolne.json` forces it on CT 103, CT 104 and the laptop, so `/effort` and `--effort` do nothing; Cezar 0.18 has no per-step effort), so the column records the target (`CLI default` = `claude -p` in a CT 101 service without an effort setting, not Cezar's `medium`); `low` is not used until the measurement below shows no loss. `pr-review` and class C work stay on Opus (out of HOM-575 scope).

| Step type | Model | Effort | Where it is set (state 2026-11-25) |
| -- | -- | -- | -- |
| CI: run checks, read the failing log | none | – | `run_checks.py`, Cezar `checks`/`ci` |
| CI fix, mechanical: lint, format, OKF fields, PR body, expected text in a test | sonnet | medium | `handoff --model sonnet --domain ci`, prompt names the failing check |
| CI fix that changes logic or a design | opus | medium | `handoff --domain ci` (default opus) |
| Deploy + smoke with written steps | sonnet | medium | `handoff --model sonnet --domain deploy`; Cezar `host-op/verify` `model: sonnet` |
| Deploy without written steps, root plan | opus | medium | `handoff --model opus`; Cezar `host-op/plan` `model: opus` |
| Linear: comments, checkpoint, owner ask, status, PR note | sonnet | medium | `scripts/agent/owner-inbox` `MODEL = "sonnet"`; Cezar `homelab-pr/pr-note` `model: sonnet` |
| OKF lint: `check_okf`, `okf validate` | none | – | command |
| OKF fix of lint findings (fields, links, byte limit) | sonnet | medium | `handoff --model sonnet --domain docs` |
| Mail triage (labels) | Jev | – | `deploy/poczta/jev.py` (OpenRouter), rule tree first |
| Mail review, travel offers | sonnet | CLI default | `odsiew.py` `ODSIEW_PRZEGLAD_MODEL`, `ODSIEW_NOCLEGI_MODEL` |
| Document classification, fields, OCR, receipts | sonnet | CLI default | `paperless/terminy` `TERMINY_CLAUDE_MODEL`, `TERMINY_OCR_MODEL`, `TERMINY_PARAGONY_MODEL`; `scripts/finanse/paragony.py` |
| Voice questions (short answer, no tools) | haiku | CLI default | `pytania/serwer.py` `PYTANIA_MODEL` |
| Fixed-list judgment (hygiene candidates, read-only diagnosis) | sonnet | medium | Cezar `higiena/triage`, `pve-diagnoza/diagnose`, `review` `model: sonnet` |
| Canned echo, dry graph probe, read-only probe subagent | haiku | medium | Cezar `graf-proba/review`; Agent tool `model: haiku` |
| Plan, design, research that chooses | opus | medium | main session, `handoff --model opus` |
| Debugging (red CI with unknown cause, host or service fault) | opus | medium | `handoff --model opus --domain ci` or `ops` |
| Implementation of code | opus | medium | `handoff` default; Cezar `homelab-pr/implement`, `agent-eval/code` `model: opus` |
| Review of code, `deploy/`, `.ai/`, root plans | opus | medium | `pr-review` (script), Cezar `homelab-pr/review`, `host-op/review` `model: opus` |
| Review of a `docs/`-only PR | sonnet | medium | `scripts/agent/pr-review` run model |

Inventory 2026-11-25: every agent step in `.ai/cezar/workflows/*.yaml` already has the model of its row (no change needed); `pr-review/review` takes the run model from the script. A new step picks its row here first.

**Measurement (before/after):** before = from 2026-11-24 to the merge of HOM-575 (at least a week) on the HOM-574 data (`:8770/tasks.json` per issue and session domain, Langfuse `cezar` traces per step `costUsd` and level). After = the 7 days following the merge; the two windows never overlap. Per step type: cost and failure share (Cezar step failed/retried, CI rerun, session handed back to opus). Results go to HOM-616 (measurement after HOM-575).

**Fallback:** a step type where the cheaper model fails more often than before or gives a wrong result goes back to the stronger model; record the decision in the row above (date, HOM-xx, numbers) and in `docs/model-routing.md`. Automatic escalation after a failure is HOM-578 (cascade).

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
