---
type: Policy
description: Platform standard for verifiability - every change type has its oracles in the verifiability matrix, checks run from the matrix, and agents act only inside their bounded context.
domain: agent-factory
code_refs: [.ai/verifiability-matrix.json]
docs: [.ai/platform/standards/handoff/README.md, .ai/platform/standards/clean-workflow/README.md]
generated: {by: claude-code/homelab, at: 2027-01-02T02:18:44Z}
stale_after: "2027-03-04"
---
# Standard: verifiability

Platform standard (tier 0, [platform](../../card.md)). Oracle lists, test groups, replay and cache detail stay in card [verifiability](../../../okf/verifiability.md); this card holds the rules. Sources in brackets.

## Facts
- `.ai/verifiability-matrix.json` (class C) maps change types (path globs, `exclude`, `exclude_keep`, `removed`, `all`) to oracles: static, behavioral (stage `checks`, `advisory`, `ci` or `deploy`) and cross (`pr-review`), plus review rows. [card verifiability]
- Every type has at least one static and one behavioral oracle, or `{"none": reason}`; `matrix.py --validate` and `test_matrix.py` enforce it. [card verifiability]
- `run_checks.py` runs the union of stage-`checks` oracles of the matched types; `advisory` oracles are listed, never run (not even with `--all`). [card verifiability]
- Tests of a stack or module come from the folders, not hand types: `matrix.expand` adds `stos:<x>` (`deploy/<x>/**/test_*.py`) and `modul:<m>` (tests under the `/**` write paths of its `agent.yaml`); a non-doc path that only generic types match runs everything; a test no oracle owns runs on every PR (`nieprzypisane-testy`) (HOM-1115). [card verifiability]
- `pr-review` adds the matched types' rows as `V:` lines and deterministic `E:` rows (criteria without evidence, open questions, card delta). [card verifiability]
- Type `model-prompt` (CLAUDE.md, `.claude/settings.json`, hooks, model-routing skill and decision, clean-agent policy, both in `.ai/okf/` or `.ai/platform/`, workflows, eval cases) needs a passed `agent-eval-rfc` for the head SHA before merge. [card verifiability]
- Type `workflow` (process paths: workflows, `automerge`, `pr-review`, `handoff`, the matrix) carries review rows for gates, proof, at most one effect and bounded retries ([clean-workflow](../../policies/clean-workflow.md)). [card verifiability; `CLAUDE.md` „Clean Agent and Clean AI Workflow”]
- A valid `deploy-exception.yaml` of a unit justifies a missing smoke check or pve-op entry in the review rows; it is never evidence, and a check that always SKIPs still fails (HOM-2017). [card verifiability]
- Knowledge roots `.ai/{infra,platform,domains,modules}/*` are type `okf-card`; `.ai/platform/policies/*` and `.ai/platform/decisions/*` and the code dirs of class C components `.ai/modules/<c>/kod/*` (HOM-1117) and the other class C paths of `klasy.json` there stay class C via `exclude_keep`; a change of `klasy.json` runs `test_matrix.py`, which compares both lists (HOM-2271). [card verifiability]
- Before a run: `.ai/platform/engine/pr-flow/kod/affected-paths` lists the paths an issue will touch and their merge class; `.ai/platform/engine/pr-flow/kod/macierz` rates each open issue `blocked`, `running`, `queue` or `ready`. Both are model-free. [card verifiability; `.ai/platform/standards/handoff/README.md` „Ścieżki zadania przed startem”, „Macierz wykonywalności”]
- Action matrix: hook `.claude/hooks/macierz-akcji.py` denies a role session's edit outside its bounded context, dependency changes and `gh pr create` before a passed check; the read guard warns on reads outside it. [card verifiability; `.ai/platform/standards/handoff/README.md` „Macierz akcji”]

## Do
- New check script = add an oracle and a type in the matrix; never a rule in `run_checks.py`. [card verifiability]
- Preview the types of a path: `python3 .ai/platform/engine/checks/kod/matrix.py <path>…`. [card verifiability]
- Before a PR: `python3 .ai/platform/engine/checks/kod/run_checks.py` (`--all` for every check). [`CLAUDE.md` „Changes to the repo”]

## Don't
- Never edit the matrix or class lists outside an owner-merged PR (class C). [`CLAUDE.md` „Changes to the repo”]
- Never rerun checks just to read a long log: a passing check prints only warnings and its last line, `--verbose` prints all. [card verifiability]

## Check
- `python3 .ai/platform/engine/checks/kod/matrix.py --validate`. [card verifiability]
