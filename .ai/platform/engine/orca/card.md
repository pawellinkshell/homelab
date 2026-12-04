---
type: Guide
description: Engine part orca - the workflow engine of unattended agent runs in CT 104 (graph files, run registry, local fallback), successor of Cezar; routed to card orca.
domain: agent-factory
code_refs: []
docs: [scripts/orca/README.md]
generated: {by: claude-code/homelab, at: 2026-12-04T22:00:00Z}
stale_after: "2027-03-04"
---
# Engine part: orca

Part of [engine](../card.md). Host: [cezar](okf:infra/compute/cezar) (CT 104). Detail (node types, ports, run file, locks, ported workflows) stays in card [orca](../../../okf/orca.md). Sources in brackets.

## Facts
- Orca has no declarative workflow engine, so `scripts/orca/silnik.py` walks `.ai/orca/workflows/*.yaml` itself in Cezar's `version: 2` graph shape; gates, checks and retry limits stay outside the prompt (policy clean-workflow). [card orca]
- Every agent node names its runner (`claude` or `codex`) and model; check nodes are bash exit codes and are never templated with task text. [card orca]
- Run records live in `~/.local/state/homelab/orca-runs/<id>.json`, one registry per host; CT 103 reads them through `orca-rejestr` behind Caddy `/orca/*` on CT 104. [cards orca, [cezar](../../../okf/cezar.md)]
- Server: the Orca SSH-managed server in CT 104, repo `homelab` = clean clone `/home/dev/orca/homelab`, worktrees under `/home/dev/orca/workspaces/homelab/`. [card orca]
- Default engine since HOM-728: `scripts/agent/pr-review` and `scripts/higiena/higiena` start Orca runs; `HOMELAB_SILNIK=cezar` switches back. [card orca]
- `ORCA_ENGINE_LOCAL=1` forces the local fallback (plain git worktree, decision by `przebieg decyzja`). [card orca]
- Every agent step passes the [jev](../jev/card.md) gate of CT 104's managed settings. [cards orca, [jev-gate](../../../okf/jev-gate.md)]

## Do
- A new or changed workflow follows policy [clean-workflow](../../../okf/policies/clean-workflow.md): one effect, bounded retries, gates outside the prompt.
- Engine flags in `scripts/orca/silnik.py` are class C (owner only). [`CLAUDE.md` „Changes to the repo”]

## Don't
- Never start a second engine on a run (`walk()` holds the run lock); cancel with `przebieg cancel`. [card orca]

## Check
- `orca-rejestr` `GET /api/v1/runs` from CT 103 lists the run. [card cezar]
