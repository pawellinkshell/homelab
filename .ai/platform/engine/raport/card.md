---
type: Guide
description: Engine part raport - checker of the final report (Clean Agent M6) that `.ai/platform/engine/pr-flow/kod/linear comment --raport` runs before it writes; rules stay in policy clean-agent.
domain: agent-factory
code_refs: [.ai/platform/engine/raport/kod/**]
docs: [.ai/platform/standards/clean-workflow/README.md]
generated: {by: claude-code/homelab, at: 2026-12-20T23:09:50Z}
stale_after: "2027-03-17"
---
# Engine part: raport (report checker)

Part of [engine](../card.md). The rules are in policy [clean-agent](../../policies/clean-agent.md) (M6); this card only routes. Sources in brackets.

## Facts
- `kod/raport check [FILE|-]` checks a final report: sections Zmiany / Weryfikacja / Otwarte, one status from the policy list, **Ruch**/**Wznawia**, a SHA for `gotowe`. [`kod/raport`]
- The status list is read from the policy at run time (`REPO/.ai/platform/policies/clean-agent.md`). [`kod/raport`]
- `.ai/platform/engine/pr-flow/kod/linear comment --raport` loads `kod/raport` and writes nothing on a finding (exit 6). [`.ai/platform/engine/pr-flow/kod/linear` `_raport_problems`]

## Do
- Change the status list in the policy, never in the script.

## Don't
- Never move the script without `.ai/platform/engine/pr-flow/kod/linear`: it builds the path from the repo root.

## Check
- `python3 .ai/platform/engine/raport/kod/test_raport.py` (oracle `raport-tests`).
