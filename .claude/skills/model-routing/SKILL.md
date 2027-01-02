---
name: model-routing
description: Which agent and which Claude model does which homelab task, and how to set the model (CT 103 sessions, handoff, Orca workflow nodes, pr-review). Use before starting a session, a handoff, an Orca run or a probe, and when editing .ai/orca/workflows/.
---

# Model routing (HOM-95)

Goal: the cheapest model that gives the same result. Where a cheaper model would lower quality, use Opus.
Owner decision 2026-11-08. This skill is the single source of the tables (R16): `.ai/platform/standards/model-routing/README.md` is a short Polish summary that links here, so change a row only here.

## Table

| Task | Agent | Model | Why |
| -- | -- | -- | -- |
| Chat with the owner, planning, code, deploys on hosts | CT 103 main session | opus | judgment, root access |
| Handoff session: code, `deploy/`, `.ai/`, `scripts/`, `CLAUDE.md` | CT 103 `.ai/platform/engine/handoff/kod/handoff` | opus (pinned by default) | implementation quality |
| Handoff session: only `README.md` / Linear text | CT 103 `handoff --model sonnet` | sonnet | prose, no code risk |
| Handoff `--domain research` without design decisions: gather facts, measure, compare, answer a closed question | CT 103 `handoff --model sonnet --domain research` | sonnet | read-only like the agent-eval cases backup and snapshot (PASS on Sonnet 11-08, 11-15); HOM-343: research on Opus cost 2.88 USD/session vs 0.45 on Sonnet |
| Handoff `--domain deploy` with a ready plan: merged PR, deploy and verify steps written in the issue or checkpoint | CT 103 `handoff --model sonnet --domain deploy` | sonnet | follows written steps (HOM-343) |
| Research that chooses a design (architecture, trade-offs, a plan others implement) or a deploy without written steps, or one that changes the plan | CT 103 `handoff --model opus` | opus | judgment |
| Probe: state of a unit, a run, a file | no agent: `ssh pve-op status/logs`, `.ai/platform/engine/orca/kod/rejestr.py runs\|get`, `pve-diag` | none | 0 tokens |
| Probe that needs an agent (read-only, one question) | Agent tool subagent with `model: haiku` | haiku | reads, no decisions |
| `homelab-pr` implement, review | Orca | opus | code + review of code |
| `pr-review`: documentation-only PR (`automerge.docs_only`) | Orca, check `scope` of `pr-review` picks the node | sonnet | docs-only review |
| `pr-review`: anything else | Orca | opus | `deploy/`, `.ai/`, `.ai/platform/engine/checks/kod/`, `CLAUDE.md` |
| `pve-diagnoza` diagnose, review | Orca, node `model: sonnet` | sonnet | read-only answer from `pve-diag` |
| `host-op` plan, review | Orca | opus | root safety (HOM-82 review found a real hole on Opus) |
| `host-op` verify and report | Orca, node `model: sonnet` | sonnet | read-only check |
| `agent-eval` cases backup, snapshot | Orca, node `model: sonnet` | sonnet | mirror `pve-diagnoza` |
| `agent-eval` case code | Orca | opus | mirror `homelab-pr` |
| `agent-eval-rfc` Clean Agent cases (HOM-527) | Orca, node `model: sonnet` | sonnet | rule following on simulated tools, not coding |
| `proba` (dry graph probe, HOM-656) | Orca, node `model: haiku` | haiku | echoes a canned verdict, no judgment |
| Command steps (`checks`, `verdict`, `execute`, `grade`, triage) | Orca | none | deterministic |
| Command gate, triage | Jev (OpenRouter) | Jev | fractions of a cent |

Never save tokens by skipping an Orca review, CI, or a check before a root change.

## Step type → model → effort (HOM-575)

Pick the row by what the step does, not by who runs it. Effort is `medium` everywhere today (owner 2026-11-12; since HOM-718 the shared managed file `.ai/platform/engine/claude-code/kod/managed-settings.d/10-wspolne.json` forces it on CT 103, CT 104 and the laptop, so `/effort` and `--effort` do nothing; Orca nodes have no effort setting), so the column records the target (`CLI default` = `claude -p` in a CT 101 service without an effort setting); `low` is not used until the measurement below shows no loss. `pr-review` and class C work stay on Opus (out of HOM-575 scope).

| Step type | Model | Effort | Where it is set (state 2026-11-25) |
| -- | -- | -- | -- |
| CI: run checks, read the failing log | none | – | `run_checks.py`, Orca `checks`/`ci` |
| CI fix, mechanical: lint, format, OKF fields, PR body, expected text in a test | sonnet | medium | `handoff --model sonnet --domain ci`, prompt names the failing check |
| CI fix that changes logic or a design | opus | medium | `handoff --domain ci` (default opus) |
| Deploy + smoke with written steps | sonnet | medium | `handoff --model sonnet --domain deploy`; Orca `host-op/verify` `model: sonnet` |
| Deploy without written steps, root plan | opus | medium | `handoff --model opus`; Orca `host-op/plan` `model: opus` |
| Linear: comments, checkpoint, owner ask, status, PR note | sonnet | medium | `.ai/platform/engine/pr-flow/kod/owner-inbox` `MODEL = "sonnet"`; Orca `homelab-pr/pr-text` `model: sonnet` |
| OKF lint: `check_okf`, `okf validate` | none | – | command |
| OKF fix of lint findings (fields, links, byte limit) | sonnet | medium | `handoff --model sonnet --domain docs` |
| Mail triage (labels) | Jev | – | `.ai/platform/engine/jev/kod/jev.py` (OpenRouter), rule tree first |
| Mail review, travel offers | sonnet | CLI default | `odsiew.py` `ODSIEW_PRZEGLAD_MODEL`, `ODSIEW_NOCLEGI_MODEL` |
| Document classification, fields, OCR, receipts | sonnet | CLI default | `paperless/terminy` `TERMINY_CLAUDE_MODEL`, `TERMINY_OCR_MODEL`, `TERMINY_PARAGONY_MODEL`; `.ai/modules/firefly/kod/finanse/paragony.py` |
| Voice questions (short answer, no tools) | haiku | CLI default | `pytania/serwer.py` `PYTANIA_MODEL` |
| Fixed-list judgment (hygiene candidates, read-only diagnosis) | sonnet | medium | Orca `higiena/triage`, `pve-diagnoza/diagnose`, `review` `model: sonnet` |
| Canned echo, dry graph probe, read-only probe subagent | haiku | medium | Orca `proba/review`; Agent tool `model: haiku` |
| Plan, design, research that chooses | opus | medium | main session, `handoff --model opus` |
| Debugging (red CI with unknown cause, host or service fault) | opus | medium | `handoff --model opus --domain ci` or `ops` |
| Implementation of code | opus | medium | `handoff` default; Orca `homelab-pr/implement`, `agent-eval/code` `model: opus` |
| Review of code, `deploy/`, `.ai/`, root plans | opus | medium | `pr-review` (script), Orca `homelab-pr/review`, `host-op/review` `model: opus` |
| Review of a documentation-only PR | sonnet | medium | `.ai/platform/engine/pr-flow/kod/pr-review` run model |

A new agent step picks its row here first.

**Fallback:** after a model change, run the agent regression tests (`.ai/platform/engine/agent-eval/kod/README.md`) and compare result and cost with the previous run; a step type that gets worse goes back to the stronger model and its row records the date, HOM-xx and the numbers. A stronger model counts as new information: a step that failed a check may be repeated on it once per step, with the failure output in its prompt, never to replace a review FAIL on the same SHA (Clean Agent M7, HOM-1909).

## Output

The model (`opus`, `sonnet`, `haiku` or none), the row it comes from, and where it is set: the CLI or `handoff` flag, or the node's `model:` key. Example: `sonnet` (row „Handoff session: only `README.md` / Linear text”), `.ai/platform/engine/handoff/kod/handoff --model sonnet --domain docs`.

## How to set the model

**Never rely on a default model (HOM-178).** The CLI default moved to Fable 5.2 on 2026-11-10 (2.5x the Opus price). Every agent entry point names its model: handoff passes `--model opus` unless told otherwise, and every agent node of an Orca workflow has `model:` (`.ai/platform/engine/orca/kod/silnik.py` refuses a workflow with an agent node without it). In `pr-review` the check `scope` picks the review node: Sonnet for docs-only PRs, Opus otherwise. A new agent node without `model:` is a review FAIL.

- **CT 103 session:** `claude --model <opus|sonnet|haiku>`; handoff: `.ai/platform/engine/handoff/kod/handoff --model sonnet --issue HOM-xx --domain docs "<prompt>"` (no flag = `--model opus`, `--domain impl`).
- **Orca workflow node:** `model: sonnet` on the agent node (beside `runner:` and `prompt:`) of the file under `.ai/orca/workflows/`; there is no run-level model.
- Valid ids: the aliases `opus`, `sonnet`, `haiku`.
- After a workflow change under `.ai/orca/workflows/`: `python3 .ai/platform/engine/orca/kod/przebieg validate .ai/orca/workflows/*.yaml`.

In the handoff prompt for Sonnet name the closed question or the plan's location (PR, checkpoint comment). If a Sonnet session hits a design decision or a failed deploy step that the plan does not cover, it checkpoints and hands off with `--model opus` instead of improvising (HOM-343).

## Control

- After switching a step, run `agent-eval` (.ai/platform/engine/agent-eval/kod/README.md). Compare verdicts and cost with the previous run. Before the merge, `agent-eval-rfc` must pass for the PR head (Clean Agent M9, matrix type `model-prompt`): `python3 .ai/platform/engine/orca/kod/rejestr.py start-eval --pr N --head SHA`.
- If a step gets worse (FAIL that was PASS, wrong numbers, missed criteria), move it back to Opus and note it in HOM-95 and in this table.
- Weekly: usage per agent (HOM-94 tile) before and after.
