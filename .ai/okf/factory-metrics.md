---
type: Workflow
description: Weekly factory metrics: zdarzenie metryki (FPY, fixes, owner asks, cost, Kaizen/Ralph commits), P-HOM-16 status update, ct103-metryki timer, label kaizen.
domain: agent-factory
code_refs: [.ai/infra/compute/claude/kod/ct103-metryki.timer, .ai/platform/engine/ledger/kod/zdarzenie]
docs: [.ai/platform/standards/handoff/README.md]
generated: {by: claude-code/homelab, at: 2026-12-22T22:40:55Z}
stale_after: "2027-02-21"
---
# Factory metrics

Part of [owner-loop](owner-loop.md) (what runs around the owner without a session). Events come from the ledger: [event-ledger](event-ledger.md).

## Facts
- Factory metrics (HOM-406): `zdarzenie metryki [--tydzien [YYYY-Www]] [--json] [--koszty PATH] [--repo DIR] [--opublikuj]`; pure `metrics(events, start, end, costs)`. FPY = PRs whose first REVIEW_* is in the window with no REVIEW_FAIL and no CI_FAILED up to the window end; fixes = REVIEW_FAIL + CI_FAILED of a PR up to its PR_MERGED, averaged over PR_MERGED in the window (automerge only; owner merges are not in the ledger); owner asks = issues with RUN_STARTED in the window with an ask in the window, reasons from `ask_reason` (MERGE_REFUSED `OWNER_CLASS` markers (class C, not class A or B, removal or rename: `(owner only)`) → `merge klasy C`, `OWNER_RUNTIME` (compose, .env file) → `merge plików runtime`, other refusals none; AUTOFIX_GAVE_UP, OWNER_ASKED, `factory.owner_ask.answered`); cost = known review `cost_usd` per merged PR, with the number of reviews without a full cost beside it (`koszt.reviews_without_cost`; a PR with no known cost is left out of the average, HOM-2010), plus task-cost `tasks.json` `usd` per issue when present (`ZDARZENIA_KOSZTY`). `--tydzien` = ISO week in Europe/Warsaw (default last complete), trend to the week before. `--opublikuj` posts once per week a status update of Linear project P-HOM-16 (`METRICS_PROJECT`) via `.ai/platform/engine/pr-flow/kod/linear` and writes `factory.metrics.published` (key `tydzien`); Linear error exit 5; an empty week with `--opublikuj` still posts and exits 0. Timer `ct103-metryki` Mon 07:10 (`ct103-zadanie metryki`).
- Kaizen / Ralph (HOM-680): `--tydzien` adds `* Kaizen / Ralph: K / R commitów (Ralph P%, dokumentacja D)` with the trend of the Ralph share. Pure `kaizen_ralph(commits, wzorce)` over `git log --first-parent origin/main` of `--repo` (default the script's repo; commit time in the week). Per path, first match wins: documentation (`/docs/`, `/.ai/okf/*.md`, `/.ai/platform/services/*/agent/card.md` (HOM-1137), `README.md`, `/mkdocs.yml`), then factory (class C of `klasy.json` + `FACTORY_PATHS`: `/scripts/agent/`, `/.ai/platform/engine/orca/kod/`, `/scripts/okf/`, `/.ai/`, `/.agents/`, `/.codex/`, `/AGENTS.md`, `/.ai/modules/homepage/kod/audyt-budowa/` and `/.ai/modules/homepage/kod/audyt/` (audit pages built from OKF cards)), except stack code `.ai/modules/*/kod/` outside those audit pages, which stays product (HOM-1411); else product. A commit with a product path = Ralph, else with a factory path = Kaizen, else documentation; Ralph share = R / (K + R), meant to grow. Matching = automerge `matches` (CODEOWNERS syntax). Git error or no repo → no line, metrics unchanged.
- Kaizen backlog = Linear label `kaizen` (team HOM) on issues in project Dark factory, not a file in the repo (decision `task-state-source`).
