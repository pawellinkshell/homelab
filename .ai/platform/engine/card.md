---
type: Guide
description: Root of the agent engine in the platform tier - which part runs, gates or merges agent work, and which older card holds the detail; domain agent-factory keeps its name (D5).
domain: agent-factory
code_refs: []
docs: [.ai/platform/standards/handoff/README.md, .ai/platform/engine/claude-gate/kod/README.md, .ai/platform/engine/jev/kod/README.md, .ai/platform/standards/secrets/README.md]
generated: {by: claude-code/homelab, at: 2026-12-31T11:49:20Z}
stale_after: "2027-03-04"
---
# Engine (agent factory)

Part of [platform](../card.md) (tier 0), id `okf:platform/engine`. A pointer and synthesis card: the domain `agent-factory` keeps its name and its 50+ cards in `.ai/okf/` (D5, HOM-867); this folder only routes. Each part card condenses one area and links the older cards, which keep commands and detail. Sources in brackets.

## Facts
- The engine turns a Linear issue into a merged, deployed change: issue → session → PR → CI → review → merge → deploy → handoff. [card [agent-workflow](../../okf/agent-workflow.md); `.ai/domains/agent-factory/domena.yaml` header]
- Parts (from the services of `.ai/domains/agent-factory/domena.yaml`, `claude-gate` of `.ai/domains/platform/domena.yaml` and the `domain: agent-factory` cards):
  - [claude-code](claude-code/card.md): CT 103, the resident agent host; sessions, handoff, managed settings.
  - [handoff](handoff/card.md): scripts that start the next session, give it context and clean up after it.
  - [orca](orca/card.md): the workflow engine of agent runs in CT 104.
  - [agent-eval](agent-eval/card.md): regression suites of the agents and gates, and the runner of module evals.
  - [jev](jev/card.md): the command gate of every unattended agent step and the Jev measurements.
  - [claude-gate](claude-gate/card.md): lane 2 toggle and judge on `pve` and ASUS.
  - [bramka](bramka/card.md): CT 108, the read-only gate through which agents read the apps, and the HA admin door.
  - [zapora-agentow](zapora-agentow/card.md): egress firewall of CT 103 and CT 104 that forces them through the gate.
  - [gh-runner](gh-runner/card.md): CT 105, the self-hosted CI runner.
  - [pr-flow](pr-flow/card.md): merge-guard and the PR path: checks, review, merge classes, timers, ledger.
  - [merge-guard](merge-guard/card.md): systemd units of the PR dispatcher and its panel (CT 103).
  - [merge-guard-rundy](merge-guard-rundy/card.md): root service on :8091 that adds review rounds (TOTP).
  - [tokens](tokens/card.md): usage and limits: limit guards, supervisor, budget, cost per task.
  - [checks](checks/card.md): the repo checks before and in a PR, and the commit-msg hook.
  - [raport](raport/card.md): checker of the final report (Clean Agent M6).
  - [ledger](ledger/card.md): scripts of the factory event ledger.
  - [okf](okf/card.md): scripts that generate and check the cards, service facts and `module.yaml` contracts.
  - [langfuse](langfuse/card.md): scripts that send agent work to Langfuse and read it back.
  - [linear](linear/card.md): the work tracker Linear: client, limit, automatic archiving (`ct103-zadanie linear`), skills.
  - [triaz](triaz/card.md): read-only Linear triage (workflow `linear-triaz`).
  - [codex](codex/card.md): laptop rules of Codex: managed requirements and the SSH guard.
  - [higiena](higiena/card.md): repo hygiene scan and post-merge audit (`ct103-zadanie higiena`).
  - [triage](triage/card.md): failure-signal digest and triage harness (workflow `triage`).
- Platform standards the engine follows, not repeated here: [handoff](../standards/handoff/card.md), [model-routing](../standards/model-routing/card.md), [token-economy](../standards/token-economy/card.md), [verifiability](../standards/verifiability/card.md), [host-access](../standards/host-access/card.md), [secrets](../standards/secrets/card.md).
- Hosts are infra cards: [claude](okf:infra/compute/claude) (CT 103), [orca](okf:infra/compute/orca) (CT 104), [gh-runner](okf:infra/compute/gh-runner) (CT 105), [langfuse](okf:infra/compute/langfuse) (CT 110).
- `agent-factory` cards with no part of their own, and where they route:
  - [event-ledger](../../okf/event-ledger.md), [event-names](../../okf/event-names.md), [event-hosts](../../okf/event-hosts.md) → part ledger; owner side [owner-loop](../../okf/owner-loop.md), [owner-inbox](../../okf/owner-inbox.md), [hygiene-review](../../okf/hygiene-review.md), [factory-metrics](../../okf/factory-metrics.md) → part pr-flow.
  - [agent-hooks](../../okf/agent-hooks.md), [agent-memory](../../okf/agent-memory.md), [agent-browser](../../okf/agent-browser.md) → part claude-code; [langfuse](../../okf/langfuse.md) → part langfuse.
  - [wiedza](okf:modules/wiedza) is a module of domain foundations; [handoff](../../okf/handoff.md), [verifiability](../../okf/verifiability.md), [token-economy](../../okf/token-economy.md) back the standards above.
  - owner [policies](../policies/index.md) and [decisions](../decisions/index.md) are platform cards (class C); `.ai/okf/policies/` and `.ai/okf/decisions/` keep only pointers (HOM-1029).

## Do
- Read this card, then one part card, then the older card it names for the step at hand.
- A change of an engine part's behaviour updates the older card first; touch the part card only when its routing facts change.

## Don't
- Never name a business module or a domain card here (tier rule, Invariant 1).
- Never copy the older card's bullets into a part card; link them.

## Check
- `python3 .ai/platform/engine/checks/kod/check_okf.py` lists `platform/engine` and `platform/engine/<part>`.
