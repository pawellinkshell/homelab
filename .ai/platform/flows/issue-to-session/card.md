---
type: Guide
description: Flow from a Linear HOM issue through executability matrix, supervisor pacing and handoff into an agent session that opens a PR or parks an owner ask.
domain: agent-factory
code_refs: []
docs: [.ai/domains/README.md, .ai/platform/standards/handoff/README.md]
generated: {by: gemini/homelab, at: 2026-12-20T23:57:45Z}
stale_after: "2027-03-06"
---
# Flow: issue → session → PR

Crosses `agent-factory` planning, capacity, execution and the target bounded context (`okf:domains/*`, `okf:modules/*`). Part of [flows](okf:platform/flows). Operational commands stay in [agent-workflow](../../../okf/agent-workflow.md) and [owner-loop](../../../okf/owner-loop.md).

## Facts
- 1. **Issue & scope:** an issue enters team HOM with „Kryteria akceptacji” and `Obszar/<x>` (`.ai/orca/obszary.yaml`) — [clean-agent](okf:platform/policies/clean-agent), [linear-tracking](okf:platform/policies/linear-tracking).
- 2. **Executability & paths:** `macierz` marks `ready` (`TASK_READY`) when unblocked and within budget; `affected-paths` resolves target paths and merge class — [verifiability](okf:platform/standards/verifiability).
- 3. **Capacity & pacing:** `nadzorca` checks CT 103 resource pressure and `claude-usage` subscription windows (`usage.json`) before starting — [tokens](okf:platform/engine/tokens), [token-economy](okf:platform/standards/token-economy).
- 4. **Handoff & model pin:** `.ai/platform/engine/handoff/kod/handoff` injects bounded-context files, invariants and `--model` into a fresh session — [handoff](okf:platform/standards/handoff), [model-routing](okf:platform/standards/model-routing).
- 5. **Execution & gates:** session runs on CT 103 (`claude-code`) or CT 104 (`orca`) under hooks / `jev` and host lanes — [claude-code](okf:platform/engine/claude-code), [orca](okf:platform/engine/orca), [jev](okf:platform/engine/jev), [host-access](okf:platform/standards/host-access), [claude](okf:infra/compute/claude), [orca](okf:infra/compute/orca).
- 6. **Outcome:** runs local checks (`run_checks.py`), opens a PR (`Closes HOM-xx`) into [pr-to-deploy](okf:platform/flows/pr-to-deploy), parks a `czeka-na-właściciela` ask — [owner-asks](okf:platform/policies/owner-asks), or hands off the next unit — [session-lifecycle](okf:platform/policies/session-lifecycle).

## Do
- Follow [clean-agent](okf:platform/policies/clean-agent): resolve open questions before coding and keep edits inside the issue's bounded context.

## Don't
- Never start a duplicate session (`handoff` exit 8) or hand off while CI is red — [handoff](okf:platform/standards/handoff).

## Check
- `.ai/platform/engine/pr-flow/kod/macierz` and `.ai/platform/engine/handoff/kod/handoff --tree HOM-xx` (details in [handoff card](../../../okf/handoff.md)).
