---
type: Module
description: Ledger event type names: old UPPER_CASE types and their <context>.<noun>.<past verb> names (NEW_NAMES).
domain: agent-factory
code_refs: [.ai/platform/decisions/event-names.md]
docs: [.ai/domains/README.md]
generated: {by: claude-code/homelab, at: 2026-12-20T10:15:45Z}
stale_after: "2027-02-21"
---
# Event type names

Part of [event-ledger](event-ledger.md). Decision: [event names](../platform/decisions/event-names.md).

## Facts
- Type names (HOM-442): old types keep their names in the file (never renamed in place; old lines read as before); their names in the convention `<context>.<noun>.<past verb>` ([decision](../platform/decisions/event-names.md)) live in `NEW_NAMES` in `.ai/platform/engine/ledger/kod/zdarzenie`, shown by `zdarzenie typy [--json]`. Every new type uses the convention (first `factory.owner_ask.answered`, HOM-441); `test_zdarzenie.py` refuses a new UPPER_CASE type and checks `ledger:` fields of `.ai/platform/services/*/agent/events.yaml` against the table. Mapping: `TASK_READY` → `planning.task.released`, `TASK_BLOCKED` → `planning.task.blocked`, `TASK_SKIPPED` → `planning.task.skipped`, `RUN_STARTED` → `execution.run.started`, `SESSION_STOPPED` → `execution.session.stopped`, `CHECK_PASSED` → `verification.check.passed`, `CHECK_FAILED` → `verification.check.failed`, `CI_FAILED` → `verification.ci.failed`, `AUTOFIX_STARTED` → `verification.autofix.started`, `AUTOFIX_GAVE_UP` → `verification.autofix.abandoned`, `REVIEW_PASS` → `verification.review.passed`, `REVIEW_FAIL` → `verification.review.failed`, `MERGE_REFUSED` → `integration.merge.refused`, `PR_MERGED` → `integration.pr.merged`, `OWNER_ASKED` → `factory.owner_ask.posted`, (HOM-395, new) `execution.action.denied`, `INVARIANT_VIOLATED` → `factory.invariant.violated`, `DEPLOYED` → `deployments.change.deployed`, `DEPLOY_STARTED` → `deployments.deploy.started`, `DEPLOY_FAILED` → `deployments.deploy.failed`, `ROLLED_BACK` → `deployments.version.restored`, `BACKUP_STEP_STARTED` → `backup.step.started`, `BACKUP_STEP_DONE` → `backup.step.finished`, `BACKUP_STEP_FAILED` → `backup.step.failed`.
