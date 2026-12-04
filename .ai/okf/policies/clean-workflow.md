---
type: Policy
title: Clean AI Workflow rules for processes and their runs
description: Process designer - P2 gates outside the prompt, typed gate input, at most one effect, bounded retries, resumable state; task executor - adds WF-02, WF-06/WF-08, WF-07, WF-09 to the clean-agent rules.
domain: agent-factory
status: stable
governance: constraint
generated: {by: claude-code/homelab, at: 2026-12-04T23:25:00Z}
sources:
  - {id: HOM-528, resource: "https://linear.app/pawel-linkshell-homelab/issue/HOM-528"}
  - {id: HOM-534, resource: "https://linear.app/pawel-linkshell-homelab/issue/HOM-534"}
  - {id: clean-ai-workflow, resource: "https://github.com/pawellinkshell/homelab/blob/main/docs/clean-ai-workflow.md"}
---
# Policy: Clean AI Workflow rules for processes and their runs
Copy that applies (HOM-1014): [platform/policies/clean-workflow](../../platform/policies/clean-workflow.md); a rule change goes there and the same PR mirrors it here.

Standard WF-01..WF-10, risk levels P0/P1/P2 and the homelab mechanism map: `docs/clean-ai-workflow.md`. Agent-level rules (mandate, data vs instructions, secrets, evidence, report, status list) live in [clean-agent](clean-agent.md) and are not repeated here. Principle: deterministic commitments, free method.

## Process designer
Applies when you add or change a process: Cezar workflow, timer or cron with writes, `automerge`, `pr-review`, `handoff`, renowacja, `host-op`, an importer (Firefly, Paperless, Linear).
- **WF-03 Gate.** A P2 transition (merge, deploy, `pve-op`, write to Firefly/Paperless/Linear, outgoing message) runs only on a condition that code, the target system or an entitled human evaluates at execution time for that version; check and act are atomic or the act carries a version condition (`--match-head-commit`). No P2 transition decided only by a model's text.
- **WF-06 Gate contract.** Fields that feed a gate carry unit or currency, version, environment and object identity; normalize before the gate; the value equal to the threshold has a defined path or escalates. Test the boundary.
- **WF-07 At most one effect.** A P2 write that a retry, resume or second run can repeat records intent before the call and uses an idempotency key from the business id, or reads the target before writing again. Neither possible → stop as `nieznane`, no blind retry.
- **WF-08 Bounded retries.** Automatic retries only for transient errors, with backoff and a limit (`onFail.max`); missing data or conflicting requirements end the step with a question.
- **WF-09 Resumable.** A run that can be interrupted mid-effect keeps: done (with evidence), in progress, who moves, what resumes.
- **Missing control.** Without an outside control for a rule the process does P0/P1 steps only and stops before P2 with the gap reported (new HOM issue).
- **Options need a reason.** Graph/state machine (SHOULD for unattended processes with ≥2 P2 transitions and several executors), checkpoint after every step, model routing, an extra reviewer (SHOULD before P2 only with independent information): add only with the reason in the PR. A prompt or model change gets the eval comparison ([clean-agent](clean-agent.md) M9).

## Task executor
On top of [clean-agent](clean-agent.md) M1–M9:
- **WF-06, WF-08.** Never compare values with different units or currencies; never guess a field to pass a validator — `zablokowane` with the question.
- **WF-07.** Before re-running a step with an external write, check the intent record or the target (`host-op` refuses an intent without a result: „skutek nieznany”).
- **WF-09.** Hand off through [session-lifecycle](session-lifecycle.md): a new session continues without asking.
- **WF-02.** A policy gap found during a task is reported as a new issue, never fixed in the same task.

## Enforced by
- Review rows of matrix type `workflow` (WF-03, WF-04, WF-07, WF-08, eval for prompt/model) on process paths, HOM-535 ([verifiability](../verifiability.md)).
- WF-03: `automerge --match-head-commit`, renowacja smoke + rollback, `host-op` plan/check/review. WF-07: branch per task, `handoff` exit 8, `host-op` intent log (HOM-530), `linear comment --key` (HOM-523), `linear create --key` and keys from business ids in every automation write to Linear (HOM-548). WF-08: review limit, `onFail.max`, hook `powtorka-bledu.py` (HOM-525).
- Gaps: report checker not wired into `linear comment`/`handoff` (HOM-550).

## Check
- A PR touching a process path gets `V: workflow` rows in its review and answers each with the gate, key or limit it uses.
