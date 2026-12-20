---
name: writing-plans
description: Writes the plan for a homelab change into its Linear issue before work starts and returns the posted plan (owner steps, tasks with paths and commands, deploy with rollback and check). Use before any multi-step or multi-file change (more than ~3 files, a new CT or app, a deploy, a migration) and whenever the owner says "napisz plan", "zaplanuj", "rozpisz kroki" or "jak to zrobimy", even if Linear is not named. Not for a one-file fix such as a typo, and not for finding why something broke (skill systematic-debugging; plan the fix after the cause is known).
---

# Writing plans

Adapted from obra/superpowers `writing-plans` (MIT, see `../NOTICE-superpowers.md`).

The plan goes into the Linear issue, agent detail in a collapsible block (`+++ Agent notes` … `+++`), in English; never a new file in `docs/`. Write it for a reader with none of this session's context: a handoff, Sonnet, or the owner.

What a homelab plan needs that a generic one misses:

- **Owner and host steps first** (router reservation, tokens, toggles, a new CT via `pve-ask`), each parked in Linear with `czeka-na-właściciela`, so the code goes ahead meanwhile.
- **Side duties of a new CT or app** (CLAUDE.md „Changes to the repo”): address map `.ai/infra/nodes/network/kod/README.md`, Homepage tile (and `LXC_TILES` for a CT), backup, updates for every layer, docs.
- **Deploy, rollback and the check after it**: `python3 .ai/platform/services/smoke/kod/wdroz.py <stack|component>` (deploy + smoke + rollback), or `ssh pve-op app-deploy <stack>` / `app-rollback <stack>`.
- **Scope**: independent parts become separate issues, each with its own PR and „Kryteria akceptacji”. Every criterion maps to a task; tasks name exact paths and commands.
- **Lists come from data, not memory** (HOM-922: a plan copied six compute units and missed CT 101): take the items to change from a query (`grep` of `deploy/*/manifest.json`, `ls .ai/modules/*/agent .ai/platform/services/`, the domain YAML), put the query in the plan, and write the criterion as coverage („każdy X ma Y”).

Size the plan to the change: a one-file change needs a few lines, not a step per minute.

Before posting, check: every criterion maps to a task, no placeholder („TBD”, „handle errors”), names, paths and ports agree with `.ai/infra/nodes/network/kod/README.md`, and deploy, rollback and the check are in.

Then post it (`.ai/platform/engine/pr-flow/kod/linear comment ID -f file`, or the Linear MCP), in CT 103 record `python3 .claude/hooks/limit-guard.py progress plan --issue HOM-xx`, and implement in the same session when the context is small; otherwise hand off.

## Output

The link to the posted Linear comment and the plan itself, in this order: owner and host steps, tasks (criterion → paths → command), deploy with rollback and the check after it. The owner-facing part is Polish: short sentences, one action per step, one term for one thing.
