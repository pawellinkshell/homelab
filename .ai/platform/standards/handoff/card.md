---
type: Workflow
description: Platform standard for handoff - one unit per session, checkpoint first, then a fresh pinned-model session with a short English prompt, and the old session archives itself.
domain: agent-factory
code_refs: [.ai/platform/standards/handoff/README.md]
docs: [.ai/platform/standards/handoff/README.md]
generated: {by: claude-code/homelab, at: 2026-12-24T00:30:00Z}
stale_after: "2027-03-04"
---
# Standard: handoff

Platform standard (tier 0, [platform](../../card.md)). Flags, exit codes, issue-state block and bounded-context detail stay in card [handoff](../../../okf/handoff.md); this card holds the rules. Sources in brackets.

## Facts
- Flow: the agent finishes a unit (PR with green CI, or a deploy verified on the host), writes a checkpoint (Linear comment, agent memory, pushed branch), runs `.ai/platform/engine/handoff/kod/handoff`, sends one message with the link to the new session and archives itself. [`.ai/platform/standards/handoff/README.md` „Jak to działa”; `CLAUDE.md` „Sessions, handoff and tokens”]
- `.ai/platform/engine/handoff/kod/handoff --model opus|sonnet --issue HOM-xx --domain <research|impl|ci|review|conflict|deploy|docs|ops> "<prompt>"` starts a fresh background session `HOM-xx · domain · #n` with a clean context; no `--model` = Opus. [card handoff; `.ai/platform/standards/handoff/README.md` „Jak to działa”]
- Exit codes stop it on purpose: 3 kill switch, 4 daily limit, 6 another background session busy, 7 5-hour limit ≥ 85 %, 8 another live session has the same issue, 9 weekly-limit forecast ≥ 100 %. [card handoff]
- The script prepends a preamble (scope = the issue, first session or resume, owner text in Polish) and the issue state from Linear, so the new session does not re-fetch it. [card handoff]
- Bounded Context: a label `Obszar/<x>` or an `Obszar: <x>` line mapped in `.ai/orca/obszary.yaml` (the only mapping) puts the agent's context files, invariants, write paths and never-rules into the prompt; a module task gets no domain card or `wiring.yaml` (HOM-1988), its `reference:` files are named, not pasted; a domain task gets the domain card (HOM-1989). [card handoff]
- From the owner's laptop the same command runs in CT 103 through `.ai/platform/engine/claude-code/kod/zdalnie.py`; refused with uncommitted or unpushed work. [card handoff]

## Do
- Hand off when the unit is done, when context passes ~150k tokens, or before a break longer than ~50 min ([token-economy](../token-economy/card.md)). [`CLAUDE.md` „Sessions, handoff and tokens”]
- Prompt body in English: one unit per session (say what goes to #n+1), point to Linear instead of copying, say up front if the PR is class C, give design decisions or the default, only feasible mechanisms, name follow-ups out of scope. [card handoff]
- Exit 8: act on the other session's state as the message says; never start a duplicate. [card handoff; `CLAUDE.md` „Sessions, handoff and tokens”]
- Always pass `--model` (standard [model-routing](../model-routing/card.md)). [`CLAUDE.md` „Sessions, handoff and tokens”]

## Don't
- No handoff while your CI is red or to retry a failing step; record the next step in Linear instead. [`CLAUDE.md` „Sessions, handoff and tokens”]
- Never idle on the owner: park the ask in Linear with label `czeka-na-właściciela` and continue or hand off. [`CLAUDE.md` „Sessions, handoff and tokens”; `.ai/platform/standards/handoff/README.md` „Agent nie czeka na Ciebie”]

## Check
- `.ai/platform/engine/handoff/kod/handoff --tree HOM-xx` (chain of sessions of the issue). [card handoff]
