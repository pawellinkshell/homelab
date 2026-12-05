# Policies

Durable agent rules (`type: Policy`, HOM-452) from owner feedback; local agent memory keeps only current task state and points here. Class C: propose changes in a PR.

These copies apply (HOM-1013, [okf-format](../../okf-format.md) „Agent memory”); until the readers are switched, the older cards in `.ai/okf/policies/` mirror a rule change in the same PR.

* [owner-asks](owner-asks.md) - How to report to and ask the owner: Polish, full commands, full links, never ask for a go-ahead.
* [session-lifecycle](session-lifecycle.md) - One unit per session; claim, checkpoint, hand off, archive yourself; never touch another live session's work.
* [pr-loop](pr-loop.md) - After every push: wait for CI, fix it yourself, review the head, keep the branch conflict-free, never force-push.
* [host-safety](host-safety.md) - pve-op without ssh options, deploy only when prerequisites exist, memory limits on test containers.
* [new-service](new-service.md) - A new CT/VM, app or service ships with a Homepage tile, a backup and automatic updates in the same PR.
* [linear-tracking](linear-tracking.md) - Every task, including follow-ups, is a HOM issue with project, labels and status, updated as work goes.
* [clean-agent](clean-agent.md) - Mandate, data vs instructions, no secret values out, read before retrying a write, claims carry SHA, three-part report, retry only with new information.
* [clean-workflow](clean-workflow.md) - Process designer: P2 gates outside the prompt, typed gate input, at most one effect, bounded retries, resumable runs; executor additions to clean-agent.
