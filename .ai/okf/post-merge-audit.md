---
type: Workflow
description: Post-merge audit: scripts/higiena/po_scaleniu.py finds merges without PASS, undeployed PRs, contradicting review labels; one Linear issue per new finding, weekly summary, ct103-audyt-po-scaleniu timer.
domain: agent-factory
code_refs: [scripts/higiena/po_scaleniu.py, scripts/higiena/test_po_scaleniu.py, deploy/claude-usage/ct103-audyt-po-scaleniu.timer]
docs: [deploy/claude-usage/README.md]
generated: {by: claude-code/homelab, at: 2026-12-01T05:00:00Z}
stale_after: "2027-03-01"
---
# Post-merge audit

Part of [owner-loop](owner-loop.md) (what runs around the owner without a session); detection only, like [hygiene-review](hygiene-review.md), but with no model.

## Facts
- `scripts/higiena/po_scaleniu.py` (HOM-799, owner 2026-12-01), timer `ct103-audyt-po-scaleniu` daily 07:40 → `ct103-zadanie audyt-po-scaleniu` → `cykl`. Findings: (a) `bez-recenzji` = merged PR whose merged head SHA (`headRefOid`) has no PASS: no `cezar-`/`orca-pr-review ... sha= verdict=pass` comment marker (the `-b` second review does not count) and no passing `pr-review` run for that PR and SHA in the Orca registry (walk `verdict.pass->`, as `automerge`); Renovate PRs exempt. (b) `niewdrozony` = merged > 24 h ago, label `do-wdrożenia` still on. (c) `sprzeczna-etykieta` = `recenzja:pass|fail` unlike the latest marker for the head, or on a merged PR whose head has no marker (open PRs pushed after review are skipped: `pr-etykiety` fixes them at the next review).
- Scope: merged PRs of the last `--dni` (14) days for (a)/(c), all merged PRs labelled `do-wdrożenia` for (b), open PRs for (c).
- Reads only: `gh_read` refuses anything but `gh pr list`; the registry only via `rejestr.runs()` (unreadable registry: warning, comment markers only). `test_po_scaleniu.py` `ReadOnly` checks both. Writes: Linear and its state `~/.local/state/homelab/audyt-po-scaleniu.json` (known keys, weeks summarised).
- Linear: each new finding → `linear create --key audyt-po-scaleniu:<kind>:<pr>[:<sha12>[:<verdict>]]` (project Dark factory), so a lost state file still gives no duplicate; at most `--max-nowych` (10) per run, the rest next run. Once per ISO week one summary comment on HOM-799 (`linear comment --key audyt-po-scaleniu:tydzien:<YYYY-Www>`, env `AUDYT_PODSUMOWANIE` changes the issue).
- Backlog: findings about PRs merged before `AUDYT_OD` (2026-12-01T00:00Z) get no issue, only a PR list in the weekly summary (first live scan 2026-12-01: 186 = 50 (a) + 136 (b), all backlog).
- Dry runs: `skanuj [--json]` prints findings and writes nothing; `cykl --proba` prints the issues and summary it would write. Exit 0 done, 1 a Linear write failed, 2 usage, 3 GitHub unreadable.
- Fixing a finding (deploy, review, label, revert) is never done by the audit: a separate task.
