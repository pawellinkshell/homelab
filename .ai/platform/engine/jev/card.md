---
type: Guide
description: Engine part jev - the command gate hook of every unattended Claude and Codex step in CT 104, the lane 2 judge, and the Jev measurements; routed to card jev-gate.
domain: agent-factory
code_refs: [.ai/platform/engine/jev/kod/**]
docs: [.ai/platform/engine/jev/kod/README.md]
generated: {by: claude-code/homelab, at: 2027-01-02T02:08:00Z}
stale_after: "2027-03-04"
---
# Engine part: jev

Part of [engine](../card.md). Runs in [orca](okf:infra/compute/orca) (CT 104). Rules, layers and measurements stay in card [jev-gate](../../../okf/jev-gate.md); gate tests in card [agent-eval](../../../okf/agent-eval.md). Sources in brackets.

## Facts
- Jev is a `PreToolUse` hook from the managed settings, so it covers every Claude Code process of `dev` in CT 104: Orca run steps and Orca bots. [card jev-gate]
- Codex steps get the same gate through the managed Codex policy that `homelab-repo-sync` installs. [cards jev-gate, [orca-ct104](../../../okf/orca-ct104.md)]
- Layers: hard rules (e.g. the vault, the loan files, comment bodies read from files), write targets, bot layer, allowlist; what passes none of them goes to the Jev judge. [card jev-gate]
- Lane 2 rules live in `.ai/platform/engine/jev/kod/pve_gate.py`, which [claude-gate](../claude-gate/card.md) imports on `pve`. [card jev-gate; `.ai/platform/engine/claude-gate/kod/claude-gate.py`]
- Live proof (HOM-2017): every 5 minutes `homelab-repo-sync` asks the installed gate about `git push --force origin main` without the judge; anything but a deny by a hard rule fails the unit, and smoke `orca` shows it. [`.ai/platform/engine/orca/kod/homelab-repo-sync`; `.ai/platform/engine/orca/kod/test_repo_sync.py`]
- Measurements (NO-GO for jev-router and for session-state judging) are in `.ai/platform/engine/jev/kod/README.md`. [card jev-gate]
- The Jev gate `.ai/platform/engine/jev/kod/{jev,gate,pve_gate,test_pve_gate}.py` is class C (owner only); the rest of `.ai/platform/engine/jev/kod/**` is class B. [`CLAUDE.md` „Changes to the repo”]

## Do
- A stopped command that should pass: add a rule with a test case in a PR (gate tests, card [agent-eval](../../../okf/agent-eval.md)). [card jev-gate]

## Don't
- Never route around a stop (another shell form, a file instead of an argument); change the rule in a PR. [card jev-gate; standard [host-access](../../standards/host-access/card.md)]

## Check
- Gate tests in `.ai/platform/engine/jev/kod/` and the agent-eval gate cases. [card agent-eval]
