---
type: Workflow
description: What runs without a session around the owner: nadzorca pace brake and owner answers; links to inbox, pr-watch, PR timer, metrics, hygiene cards.
domain: agent-factory
code_refs: [.ai/platform/engine/pr-flow/kod/nadzorca]
docs: [.ai/platform/standards/handoff/README.md]
generated: {by: claude-code/homelab, at: 2027-01-01T01:08:03Z}
stale_after: "2027-02-21"
---
# Owner loop: supervisor and owner answers

Part of [agent-workflow](agent-workflow.md) (the path of every change). Owner ask shape: [owner-asks](../platform/policies/owner-asks.md). Narrower cards: [owner-inbox](owner-inbox.md) (the owner's to-do session), [pr-watch](pr-watch.md) (session hook), [pr-timer](pr-timer.md) (CT 103 PR timer: conflicts, red CI, drafts, notices), [factory-metrics](factory-metrics.md) (weekly metrics), [hygiene-review](hygiene-review.md) (hygiene scan), [triage](triage.md) (failure triage).

## Facts
- Pace brake (HOM-544): the nadzorca tick passes CT 103 resources (`pojemnosc.zasoby()`) to `tempo()`; high PSI CPU/memory or low available memory lowers the slots (thresholds: card [ai-capacity](ai-capacity.md)), logged as `ai-capacity.pace.decided` with okno `zasoby`.
- Paths before a start (HOM-393): right before each `handoff-par` the tick runs `affected-paths HOM-xx --json --log` (`NADZORCA_AFFECTED`; `--dry-run` without `--log`); class and paths go into the candidate (`class`, `affected_paths`) and the tick record `classes`; an error is only a note, the start goes on (the matrix already passed it).
- Hung sessions (HOM-396, HOM-2232): a `stalled` session of an issue is stopped and restarted from the last good state (card [ai-capacity](ai-capacity.md)). Exception: a `ci` or `conflict` session whose issue has an open PR labelled `hold` is only stopped, no new one and no restart counted (`SESSION_STOPPED`, why `stalled, PR hold`). Labels unreadable (`gh` error) → a note, the session stays for the next tick.
- Owner answers (HOM-441): each `nadzorca` tick (also when nothing else changes) reads open issues with label `czeka-na-właściciela` into state.json `czeka` {issue: since = latest „Dla właściciela” comment, else first tick seen}; an issue gone from that list whose label was removed (`how=label`) or that was closed (`how=closed`) → one `factory.owner_ask.answered` (data how, since, waited_min); still labelled → keep waiting; Linear error → state unchanged. Owner comments are not a signal: agents and owner share one Linear user. `nadzorca stan` ends with the 30-day median/longest wait and the asks waiting now (`nadzorca czekanie`). First type in the `<context>.<noun>.<past verb>` convention; `zdarzenie` constant `ANSWERED`.
