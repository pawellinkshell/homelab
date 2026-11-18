---
name: writing-plans
description: Use before a multi-step or multi-file change (more than ~3 files, a deploy, a migration) to write the plan into the Linear issue.
---

# Writing plans

Adapted from obra/superpowers `writing-plans` (MIT, see `../NOTICE-superpowers.md`).

Plan for a reader with no context of this session: a later handoff, Sonnet, or the owner. The plan lives in the issue's „Agent notes” (collapsible block), not in a new file in `docs/`.

## Shape

- **Scope check.** If the work covers independent parts, split it into separate issues, each with its own PR and „Kryteria akceptacji”.
- **Files.** List each file to create or change and what it is for; follow existing layout (`deploy/<app>/`, card in `.ai/okf/`, docs in `docs/`). Changed `deploy/` → docs, tile, backup, updates in the same PR (CLAUDE.md).
- **Tasks.** Small, each ending in something checkable. A step is one action (2–5 min): write the failing check, run it and see it fail, implement, run and see it pass, commit. Give exact paths and the exact command with the expected result; no „add validation”, no „similar to task 2”.
- **Order.** Host or owner steps (router, tokens, toggles) first, so they can be parked in Linear with `czeka-na-właściciela` while code goes ahead.

## Self-review before saving

1. Every acceptance criterion maps to a task.
2. No placeholder (TBD, „handle errors”) and no step without a command or content.
3. Names, paths and ports agree across tasks (check `docs/service-addresses.md`).
4. Deploy and rollback are in the plan, with the verification command.

Then comment the plan in Linear (`scripts/agent/linear comment ID -f file`), record `progress plan`, and implement in the same session when the context is small; otherwise hand off.
