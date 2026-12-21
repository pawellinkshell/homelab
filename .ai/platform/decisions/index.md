# Decisions

Owner decisions (`type: Decision`, HOM-452): context, decision, consequences; `sources` point to docs or the HOM issue. Class C: propose changes in a PR.

These cards apply ([okf-format](../../okf-format.md) „Agent memory”); the older cards in `.ai/okf/decisions/` are pointers to them (HOM-1029), so a decision change goes only here.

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
* [task-state-source](task-state-source.md) - What the agent factory did lives in the event ledger; Linear is plan and conversation.
* [no-github-pages](no-github-pages.md) - No docs site (MkDocs removed in HOM-1874) and no GitHub Pages; doc links point to GitHub.
* [merge-settings](merge-settings.md) - The repo squash-merges only and deletes head branches; branches start from fresh main; main is protected and requires the merge-guard status, admins included.
* [lan-scope](lan-scope.md) - Devices on the LAN that are not part of the homelab are not asked about or documented.
* [review-limit](review-limit.md) - manual pr-review runs stop at 5 per PR, merge-guard runs follow its round budget (6, 11 at most); then the owner decides.
* [pr-pipeline-rework](pr-pipeline-rework.md) - Matrix replay advisory and nightly, Codex review blocks class B (owner 2026-12-05), 6 fix rounds (owner-granted extras up to 11) then an owner ask, main-ro moved at once after a merge, docs-only PRs without a model review.
* [language-split](language-split.md) - Owner-facing text is Polish; agent-facing text (prompts, cards, memory, commits) is English.
* [model-routing](model-routing.md) - Use the cheapest model that keeps quality per task kind; Opus for code, host ops and class C reviews.
* [knowledge-tools](knowledge-tools.md) - okf-agent-memory (pinned okf binary, MCP) is used; knowledge-compiler and openwiki are not deployed.
* [ripgrep](ripgrep.md) - Agents and scripts search with ripgrep (rg) instead of grep; grep only where rg is not installed yet.
* [code-next-to-card](code-next-to-card.md) - Every unit's code moves from deploy/ and scripts/ into kod/ next to its card in one of five roots, with one Polish README; units are small, cohesive and never share a responsibility; updates split by layer.
