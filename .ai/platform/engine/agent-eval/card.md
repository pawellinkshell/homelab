---
type: Guide
description: Engine part agent-eval - grader, answer key and gate set of the Orca eval workflows, and the runner of module evals; mechanics in card agent-eval.
domain: agent-factory
code_refs: [.ai/platform/engine/agent-eval/kod/*.py, .ai/platform/engine/agent-eval/kod/*.json]
docs: [.ai/platform/engine/agent-eval/kod/README.md]
generated: {by: claude-code/homelab, at: 2026-12-24T23:34:00Z}
stale_after: "2027-03-24"
---
# Engine part: agent-eval (evals of agents and gates)

Part of [engine](../card.md). Detail stays in card [agent-eval](../../../okf/agent-eval.md); this card only routes. Sources in brackets.

## Facts
- `kod/grade.py` with `kod/key.json` grades the Orca workflows `agent-eval` (weekly) and `agent-eval-rfc` (before the merge of a prompt or model change). [`.ai/orca/workflows/agent-eval.yaml`; `.ai/orca/workflows/agent-eval-rfc.yaml`]
- `kod/gates.py` with `kod/gates.json` checks that the command gates stop the dangerous set. [`kod/gates.py`]
- `kod/module_evals.py` finds and runs the cases a module keeps in its own `agent/evals/`; there is no central list. [`kod/module_evals.py`]
- All of `kod/` is class C: only the owner merges it. [`.ai/platform/engine/pr-flow/kod/klasy.json`]

## Do
- A path change of `kod/` updates both workflows, `eval-glowa`, `zdalne.json`, `klasy.json` and the card agent-eval in the same PR.

## Don't
- Never let an evaluated agent read `kod/key.json`, `kod/grade.py` or an `agent/evals/` folder.

## Check
- `python3 .ai/platform/engine/agent-eval/kod/test_grade.py`, `test_gates.py` and `test_module_evals.py` next to it.
