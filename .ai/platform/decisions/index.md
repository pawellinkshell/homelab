# Decisions

Owner decisions (`type: Decision`, HOM-452): context, decision, consequences; `sources` point to docs or the HOM issue. Class C: propose changes in a PR.

These copies apply (HOM-1021, [okf-format](../../okf-format.md) „Agent memory”); until the readers are switched, the older cards in `.ai/okf/decisions/` mirror a decision change in the same PR. Decisions not copied yet: [older index](../../okf/decisions/index.md).

* [event-names](event-names.md) - New event types are named <context>.<noun>.<past verb> in English; old types get a mapping.
* [core-domains](core-domains.md) - Agent factory and Papers-and-money are the core domains; they get invariants and events first.
* [ai-capacity-context](ai-capacity-context.md) - A small context Pojemność AI tracks subscription limit windows for the matrix, deadlines and voice takeovers.
* [agent-per-responsibility](agent-per-responsibility.md) - Every service, host and gate gets its own narrow agent with its own memory; a domain only groups agents.
* [agent-per-domain](agent-per-domain.md) - Deprecated: superseded by agent-per-responsibility.
* [claims-with-evidence](claims-with-evidence.md) - Changing facts (versions, flags, schedules, ports, lists) in cards get a claim with a hashed line range, about 5 per card.
* [ai-subscription-only](ai-subscription-only.md) - AI work runs on the Claude subscription (claude -p); no pay-as-you-go keys, except Jev on OpenRouter.
* [card-classes](card-classes.md) - Agents merge OKF cards and service card.md/generated.md themselves; decisions/ and policies/ stay with the owner.
* [aag-okf-audit](aag-okf-audit.md) - Proposed: AAG token claims fail independent counts; no AAG rewrite until HOM-695; okf stays.
* [clean-agent](clean-agent.md) - Agents are judged by outcome properties (mandate, resolvable effects, evidence bound to a version, honest status), not by architecture.
