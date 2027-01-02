---
type: Guide
description: Engine part checks - the repo checks `run_checks.py` runs per the verifiability matrix (CI, review, hooks, agents before a PR) and the commit-msg hook; which check covers what is in card verifiability.
domain: agent-factory
code_refs: [.ai/platform/engine/checks/kod/**]
docs: [.ai/platform/engine/pr-flow/kod/README.md]
generated: {by: claude-code/homelab, at: 2027-01-02T09:21:45Z}
stale_after: "2027-03-20"
---
# Engine part: checks (repo checks)

Part of [engine](../card.md). Detail stays in card [verifiability](../../../okf/verifiability.md); this card only routes. Sources in brackets.

## Facts
- `kod/run_checks.py` runs the oracles `.ai/verifiability-matrix.json` gives the changed files; `--all` runs every one; builtin `deploy-docs` still fails under `--all` only when the normal selection includes it (HOM-2133). `test_merge_guard_web.py` needs `node` and fails without it, never skips (HOM-1100). `kod/test_matrix.py` reads the real `write_paths` of the `agent.yaml` files that `AGENTS` in `kod/matrix.py` matches (modules, engine parts, infra/compute, platform services; not domains); a change of such a file selects it (type `agent-yaml`, HOM-2224), and a pattern added to `AGENTS` needs the same path in that type. It also compares the class C list of `klasy.json` with type `class-c`, so a change of `klasy.json` selects it (type `klasy`, HOM-2271). [`kod/run_checks.py`; `kod/matrix.py`; kod/README.md]
- Form rules of commits and PR bodies are data in `kod/forma.json`, read by `kod/check_forma.py` and the `commit-msg` hook. [`kod/check_forma.py`; `kod/hooks/commit-msg`]
- `kod/check_isolation.py` (HOM-1987, HOM-2147, type `any`): no module reaches into another one, by path, mount, network, address (also `*.ts.net`), secret name or module name (also inside an identifier); no module names a folder of `.ai/platform` or `.ai/infra`; infra and smoke name no module; parent code in `.ai/domains/<d>/kod/` names only its own children that have `provides`. Known violations: `kod/isolation_known.json` (`{file: {rule: [target]}}`, class C, only shrinks). An entry waives a violation only when the merge base with `origin/main` has the same one, so a new entry waives nothing; an entry whose violation is gone is a warning, exit 0, so leave the list alone in the PR that fixes it. No entry waives a wiring that `module_contracts.py` rejects, a file in `_spiecie/` that is not its output, or a `PUBLISHED` block of metryki's `stan.py` that differs from the output of `published.py` (HOM-1996). The files `module_contracts.py` generates and compares (`GENERATED`: `moduly.json` of smoke and of `ct101-op`) are skipped, a test keeps both lists equal (HOM-2123). [`kod/check_isolation.py`; kod/README.md]
- `kod/check_manifests.py` (type `app-stack`) validates every pve-op manifest and keeps each `COPIES` group byte-identical: a file shared by stacks has one copy per stack folder, and the modules do not name each other's copies (HOM-2121). [`kod/check_manifests.py`]
- `kod/test_nazwy_stosow.py` (type `stack-files`: manifests, `_spiecie/`, pve-op) calls `app_files()` of pve-op for every `[apps]` stack on a tree of the working copy, so a file name `app-deploy` refuses (`*.env`, secret, data directory) fails before the merge (HOM-2182). [`kod/test_nazwy_stosow.py`]
- `kod/check_okf.py` also measures the start context of every module agent (the `kontekst` block, at most 16384 characters and 8000 est_tokens) and the form of its `DEPLOY.md` and, for a module with an own agent, `AGENT.md`; unconverted files: `kod/leaf_known.json` (only shrinks). `kod/check_skills.py` lints `.claude/skills`, `.ai/modules/*/skills` and `.ai/platform/engine/*/skills` (HOM-2192); known errors: `kod/skills_znane.json` (HOM-1989). [`kod/check_okf.py` `leaf_sizes`, `leaf_format`; `kod/check_skills.py` `lint_repo`]
- `kod/public_text.py` (HOM-2029) finds amounts, bank accounts (mod 97) and contract numbers in text bound for the public GitHub; it returns kind and line, never the match. PR writers refuse; `pr-review`, merge-guard and `renowacja.py` post a notice and keep the header and markers. `services/smoke/kod/public_text.py` is a byte copy. [`kod/public_text.py`; kod/README.md]
- `kod/check_secrets.py` (type `any`): the registry of secret paths and, since HOM-691, secret values in added lines and `*.example` files, with rules from the merge base; detail in card [secrets](../../../okf/secrets.md). [`kod/check_secrets.py`]
- `kod/check_okf.py` reads which domain a module belongs to only from `modules:` in `.ai/domains/<d>/wiring.yaml`: a domain without that file, a module in no list or in two, and a module naming its domain all fail (HOM-2008). [`kod/check_okf.py` `domain_modules`, `validate_tiers`]
- Nothing is installed: callers run the files from a checkout. The hook is off in a clone until `core.hooksPath` is set; in CT 104 `homelab-repo-sync` turns it on for every homelab clone (HOM-790), elsewhere the owner does. [kod/README.md]

## Do
- A new check gets its oracle in the matrix and a `test_*.py` next to it.

## Don't
- Never add an entry to `kod/isolation_known.json`, `kod/leaf_known.json` or `kod/skills_znane.json` to get green: fix the code. An isolation entry added later waives nothing anyway (HOM-2147); that includes the mandatory Homepage tile, Gatus and smoke entries of a new app as long as they name it.
- Never point `core.hooksPath` at a folder a worktree of the clone lacks: git skips a missing hook without a word.

## Check
- `python3 .ai/platform/engine/checks/kod/run_checks.py`; hook: `.ai/platform/engine/checks/kod/test_hook.py`.
