---
type: Workflow
description: Hygiene review: scripts/higiena scan (duplicates, orphan files, stale cards, glossary), Cezar workflow higiena, one Linear issue, ct103-higiena timer.
domain: agent-factory
code_refs: [scripts/higiena/higiena, scripts/higiena/test_higiena.py, deploy/claude-usage/ct103-higiena.timer, scripts/higiena/po_scaleniu.py, scripts/higiena/test_po_scaleniu.py]
docs: [docs/agent-handoff.md]
generated: {by: claude-code/homelab, at: 2026-12-01T06:45:00Z}
stale_after: "2027-02-21"
---
# Hygiene review

Part of [owner-loop](owner-loop.md) (what runs around the owner without a session).

## Facts
- Hygiene review (HOM-405): `scripts/higiena/higiena cykl` (timer `ct103-higiena` daily 07:10; due after 7 days or 10 merged PRs) scans with fixed rules (duplicate code in scripts/+deploy/ except byte-identical mirrors, files no other file names, OKF cards past `stale_after`, glossary name conflicts), sends candidates to Cezar workflow `higiena` (Sonnet), creates ONE Linear issue (project Dark factory) from the confirmed list, none when empty, and writes `factory.hygiene.reported` (the issue's HYGIENE_REPORT; key `skan`; data skan, sha, kandydaci, potwierdzone, rodzaje, run). Read-only: fixes are separate issues. State `~/.local/state/homelab/higiena.json`; `skanuj` / `cykl --proba` start nothing. The run's text = last `HYGIENE:` message, read by `rejestr.cezar_last_marked` / `rejestr.last_marked` in `scripts/orca/rejestr.py` (HOM-631, HOM-659, as [pr-review](pr-review.md)).
- Engine (HOM-659, default Orca since HOM-728): `silnik()` = `HIGIENA_SILNIK`, else `HOMELAB_SILNIK`, else `orca`; `cezar` in either goes back to the Cezar workflow. Orca starts the workflow `higiena` via `scripts/orca/rejestr.py`; the state file records `silnik`, so a started run is finished on its own engine. Orca run text = `rejestr.last_marked(run, "HYGIENE:")`.

## Post-merge audit (HOM-799)
Same job, second step, detection only like the scan above but with no model and no Cezar run.
- `scripts/higiena/po_scaleniu.py` (HOM-799, owner 2026-12-01), runs daily as the second step of `ct103-zadanie higiena` (timer `ct103-higiena` 07:10, after `higiena cykl`; job exit = the worse of the two). No timer of its own: reverting this change leaves nothing installed or scheduled (second review B4). Findings: (a) `bez-recenzji` = merged PR whose merged head SHA (`headRefOid`) has no PASS: no `cezar-`/`orca-pr-review ... sha= verdict=pass` comment marker from a trusted publisher (the repo owner from the PR URL, whose token pr-review posts with; env `AUDYT_RECENZENCI`; the `-b` second review does not count) and no passing `pr-review` run for that PR and SHA in the Orca registry (walk `verdict.pass->`, as `automerge`), recorded at or before `mergedAt` (marker comment created by then and never edited, or run `finishedAt` by then; second review B5). Exempt only PRs by the Renovate App (author `app/renovate`, `is_bot`); a person's `renovate/` branch is audited. (b) `niewdrozony` = merged > 24 h ago, label `do-wdrożenia` still on. (c) `sprzeczna-etykieta` = `recenzja:pass|fail` unlike the newest verdict for the head (one timeline: registry `pr-review` runs at `finishedAt`, a review FAIL being status `failed` with walk `verdict.fail->`; trusted markers at comment `createdAt`, an Orca marker whose run id is in the registry counted once, an edited comment as newest since `pr-review` edits its marker in place only on a later review of the same SHA), or on a merged PR whose head has no marker (open PRs pushed after review are skipped: `pr-etykiety` fixes them at the next review).
- Scope: merged PRs of the last `--dni` (14) days for (a)/(c), all merged PRs labelled `do-wdrożenia` for (b), open PRs for (c).
- Reads only: `gh_read` refuses anything but `gh pr list`; the registry only via `rejestr.runs()` (unreadable registry: warning, comment markers only). `test_po_scaleniu.py` `ReadOnly` checks both. Writes: Linear and its state `~/.local/state/homelab/audyt-po-scaleniu.json` (known keys, weeks summarised).
- Linear: each new finding → `linear create --key audyt-po-scaleniu:<kind>:<pr>[:<sha12>[:<verdict>]]` (project Dark factory), so a lost state file still gives no duplicate; at most `--max-nowych` (10) per run, the rest next run. Once per ISO week one summary comment on HOM-799 (`linear comment --key audyt-po-scaleniu:tydzien:<YYYY-Www>`, env `AUDYT_PODSUMOWANIE` changes the issue).
- Backlog: findings about PRs merged before `AUDYT_OD` (2026-12-01T00:00Z) get no issue, only a PR list in the weekly summary (first live scan 2026-12-01: 186 = 50 (a) + 136 (b), all backlog).
- Dry runs: `skanuj [--json]` prints findings and writes nothing; `cykl --proba` prints the issues and summary it would write. Exit 0 done, 1 a Linear write failed, 2 usage, 3 GitHub unreadable.
- Fixing a finding (deploy, review, label, revert) is never done by the audit: a separate task.
