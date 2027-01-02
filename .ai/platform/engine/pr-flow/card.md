---
type: Guide
description: Engine part pr-flow - the path of a PR from CI to merge and deploy (merge-guard, pr-review, automerge classes, PR timer) and the event ledger behind it; routed to the older cards.
domain: agent-factory
code_refs: [.ai/platform/engine/pr-flow/kod/**]
docs: [.ai/platform/standards/handoff/README.md]
generated: {by: claude-code/homelab, at: 2027-01-02T10:03:41Z}
stale_after: "2027-03-04"
---
# Engine part: pr-flow (merge-guard and the PR path)

Part of [engine](../card.md). Runs in [claude](okf:infra/compute/claude) (CT 103). Path and limits: card [agent-workflow](../../../okf/agent-workflow.md); dispatcher: cards [merge-guard](../../../okf/merge-guard.md), [merge-guard-executor](../../../okf/merge-guard-executor.md), [merge-guard-panel](../../../okf/merge-guard-panel.md). Sources in brackets.

## Facts
- Path: issue with „Kryteria akceptacji” → PR (`Closes HOM-xx`) → CI → review → merge → deploy of class B → handoff. [card agent-workflow]
- merge-guard (`merge-guard.service` in CT 103) runs every open PR: one next action per head, A and B merged through `automerge`, class B deploy followed, class C left to the owner. The only switch is the fuse `SHADOW_MODE=all`. [card merge-guard]
- Every open PR gets the commit status `merge-guard` and one checklist comment. [card merge-guard]
- Review: `.ai/platform/engine/pr-flow/kod/pr-review` starts the review run (Orca by default), but gives exit 6 before stage 2 while merge-guard works on the head (HOM-2278); grades A rows and rules, at most 5 runs per PR, never twice on one SHA; later runs of either review are incremental to that review's own previous run (review B since HOM-734). [cards [pr-review](../../../okf/pr-review.md), orca; `CLAUDE.md` „Changes to the repo”]
- merge-guard budget: `MAX_ROUNDS` 6 burned rounds per PR (HOM-1252), then it escalates to the owner; extra rounds up to 11 in total. [card merge-guard]
- Merge classes A/B/C come from the changed paths in `.ai/platform/engine/pr-flow/kod/klasy.json` (`.github/CODEOWNERS` generated from it); merge only through `.ai/platform/engine/pr-flow/kod/automerge` or the owner. [card agent-workflow; `CLAUDE.md` „Changes to the repo”]
- A review B FAIL ends its run `failed`; the owner's dismissal (root file, one line per PR and head) passes it in `automerge` only when the verdict is the sole reason (HOM-2024). [card [pr-review](../../../okf/pr-review.md)]
- Jev measurement data, exactly `.ai/platform/engine/jev/kod/data/<name>.jsonl`, needs no deploy plan (`etap2`) and no agent `write_paths` (K3 of `recenzja-b`); K1 and K2 still judge it, and any other path in the PR is judged as before (HOM-2052). [card [pr-review](../../../okf/pr-review.md)]
- A unit whose `deploy-exception.yaml` ends `policy.none` with „nothing is installed on a host” needs no deploy plan and holds no label `do-wdrożenia`. `etap2` and `pr-utworz` read the record from `origin/main`, `pr-etykiety` from its own checkout; all three use `nothing_installed()` of `etap2`, and a missing or unreadable record exempts nothing (HOM-2276). [card [pr-review](../../../okf/pr-review.md)]
- PR timer `pr-powiadomienia` (CT 103): conflict auto-merge, red CI loop, draft → ready, owner merges; starts no review. Session hook: card [pr-watch](../../../okf/pr-watch.md). [card [pr-timer](../../../okf/pr-timer.md)]
- Ledger: `.ai/platform/engine/ledger/kod/zdarzenie` appends JSONL events in CT 103 and never rewrites them; it is the source of truth for what the factory did. [cards [event-ledger](../../../okf/event-ledger.md), [event-names](../../../okf/event-names.md), [event-hosts](../../../okf/event-hosts.md)]
- Owner side without a session (supervisor brake, hung sessions and the `hold` exception, owner inbox, triage, hygiene scan, weekly metrics): card [owner-loop](../../../okf/owner-loop.md) and the cards it links.
- pve-op component `pr-flow` (`kod/`): `nadzorca` and `pr-powiadomienia` with their timers; `ssh pve-op deploy pr-flow` (HOM-1781). [kod/README.md]
- `macierz gather` time (HOM-1880, `cProfile` on CT 103): ~13 min came from `affected-paths` `matches()` scanning every tracked file ~6000 times per issue; `macierz` now passes one file list to `compute(files=…)` and `matches()` caches per list (~9 s for 165 issues). [`.ai/platform/engine/pr-flow/kod/affected-paths` `matches`; `.ai/platform/engine/pr-flow/kod/test_affected_paths.py` `MatchesCache`]
- `macierz` rule `running` also covers sessions outside CT 103 (HOM-2131): a comment line `agent-key: <x>-start-<n>` (also `-zajete-`, `-zajete2-`) with the issue's number claims it for 12 h (`SLAD_H`), `<x>-koniec-<n>` frees it; the newest trace decides, read from all `agent-key` comments of the last 12 h, so a later comment cannot hide it. [`.ai/platform/engine/pr-flow/kod/macierz` `claim`; `.ai/platform/engine/pr-flow/kod/test_macierz.py`]
- `macierz` rule `own-pr` (HOM-2135, status `queue`): an issue with its own open PR (`Closes HOM-x` or `hom-x` in the branch) does not start, unless that PR's head has `merge-guard` status `failure` with green CI and no conflict (from `gh pr list` `statusCheckRollup` and `mergeable`, input `guard`; red CI judged like `pr-powiadomienia` `ci_state`: cancelled runs skipped, newest finished run decides; else `failure-ci`, `failure-konflikt` or `pending` for a running check, which hold) and no issue of the PR is live or claimed; after a review FAIL only `nadzorca` starts a fix session, red CI and conflicts get theirs from `pr-powiadomienia`. A missing state (old replay history) holds.
- Agent scripts in the same `kod/`, run from a checkout of `main`, not installed or deployed: `linear` (Linear client), `linear-token` (weekly token of the Linear app, CT 103 job, HOM-623), `macierz` (which issues can start), `owner-inbox`, `affected-paths` (HOM-1818), `automerge` with `klasy.json` (class C), `pr-review`, `recenzja-b`, `etap2`, `ewaluacja_pr.py`, `kryteria-dowody`, `podziel-pr`, `pr-utworz`, `pr-etykiety` (HOM-1819). [kod/README.md]
- `linear` and the archive (HOM-2192): `comment` first restores that one issue when it is archived and says so on stderr; `przywroc HOM-x …` restores issues by hand; a `create` refused for the plan limit keeps all its arguments in a comment of HOM-2195 and exits 7, so do not create the issue again. The archive rules and the job that uses them: card [linear](../linear/card.md). [kod/linear]

## Do
- Own the CI result and the review loop until merged (policy [pr-loop](../../policies/pr-loop.md)).
- Before a PR run `python3 .ai/platform/engine/checks/kod/run_checks.py` (standard [verifiability](../../standards/verifiability/card.md)).

## Don't
- Never merge by hand or re-run a review on the same SHA. [card agent-workflow; `CLAUDE.md` „Changes to the repo”]

## Check
- merge-guard panel `:8090` `/api/status` (card merge-guard-panel); `journalctl -u merge-guard.service` in CT 103. [card merge-guard]
