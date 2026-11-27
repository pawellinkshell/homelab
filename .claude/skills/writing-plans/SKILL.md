---
name: writing-plans
description: Write the plan for a homelab change into its Linear issue before starting. Use before any multi-step or multi-file change (more than ~3 files, a new CT or app, a deploy, a migration) and whenever the owner asks for a plan ("napisz plan", "zaplanuj"), even if Linear is not named.
---

# Writing plans

Adapted from obra/superpowers `writing-plans` (MIT, see `../NOTICE-superpowers.md`).

The plan goes into the Linear issue, agent detail in a collapsible block (`+++ Agent notes` … `+++`), in English; never a new file in `docs/`. Write it for a reader with none of this session's context: a handoff, Sonnet, or the owner.

What a homelab plan needs that a generic one misses:

- **Owner and host steps first** (router reservation, tokens, toggles, a new CT via `pve-ask`), each parked in Linear with `czeka-na-właściciela`, so the code goes ahead meanwhile.
- **Side duties of a new CT or app** (CLAUDE.md „Changes to the repo”): address map `docs/service-addresses.md`, Homepage tile (and `LXC_TILES` for a CT), backup, updates for every layer, docs.
- **Deploy, rollback and the check after it**: `python3 scripts/smoke/wdroz.py <stack|component>` (deploy + smoke + rollback), or `ssh pve-op app-deploy <stack>` / `app-rollback <stack>`.
- **Scope**: independent parts become separate issues, each with its own PR and „Kryteria akceptacji”. Every criterion maps to a task; tasks name exact paths and commands.

Size the plan to the change: a one-file change needs a few lines, not a step per minute.

Then post it (`scripts/agent/linear comment ID -f file`, or the Linear MCP), in CT 103 record `python3 .claude/hooks/limit-guard.py progress plan --issue HOM-xx`, and implement in the same session when the context is small; otherwise hand off.
