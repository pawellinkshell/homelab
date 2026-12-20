---
type: Workflow
description: Homelab failure triage (HOM-689): .ai/platform/engine/triage/kod/zbierz digests failure signals, Orca workflow triage ranks root causes with verbatim evidence and an Obszar, Linear issues only after the owner's gate; a session skill follows in HOM-690.
domain: agent-factory
code_refs: [.ai/platform/engine/triage/kod/zbierz, .ai/platform/engine/triage/kod/triage, .ai/platform/engine/triage/kod/test_triage.py, .ai/platform/engine/triage/kod/fixtures/**, .ai/orca/workflows/triage.yaml]
docs: [.ai/platform/standards/handoff/README.md]
generated: {by: claude-code/homelab, at: 2026-12-20T21:30:34Z}
stale_after: "2027-02-25"
---
# Triage of failure signals

Part of [owner-loop](owner-loop.md). Same shape as [hygiene-review](hygiene-review.md): fixed rules first, one Sonnet judgement, a script writes to Linear.

## Facts
- Phase 1 `.ai/platform/engine/triage/kod/zbierz` (stdlib, no model). Coverage contract (`POKRYCIE`, tested): window+cap sources `gatus` (`:8170/api/v1/endpoints/statuses?pageSize=100`: Gatus keeps 100 results per endpoint, so most endpoints cover only hours; `UCIĘTE` then names the real coverage start; failed results count also after recovery), `pve-backup` (`pve-diag backups --limit 100`, plus TASK ERROR and per-guest `ERROR:` lines), `pve-zadania` (`tasks --errors --limit 300`), `pve-op` (`ssh pve-op recent 999`, its maximum: refused, rc != 0, `drift`), `orca` (`rejestr.py runs --json --limit 1000`: failed), `ci` (`gh run list -b main -L 300`: failure, timed_out, startup_failure); snapshot sources `metryki` (`:8180/zdrowie`, [monitoring](monitoring.md)) and `glances` (`/api/4/fs` >= 90 %, needs `~/.config/homelab/glances`) say nothing about the past; `git` is context only. Window 72 h. Parsers print `pominięto N nieczytelnych`.
- Guard (SPC rule): failing records are never dropped. Repeats merge per (source, signature) with count, first → last, newest sample; the 12 kB cap trims samples and git lines, never signatures. An unreadable source prints `niedostępne: <reason>`; live, an unreadable key source (`KLUCZOWE`) is also a problem of source `zrodla`. A capped source that hit its cap always says `UCIĘTE` (sources do not sort by the window key).
- Problem id `P<6 hex>` = sha1(source|signature); state file `~/.local/state/homelab/triage-stan.json` (on the host that collects) marks `nowy`/`trwa`. `--bez-stanu` for sessions, `--fixture DIR` (+ `teraz.txt`) for tests and skill evals.
- Workflow `.ai/orca/workflows/triage.yaml`: `collect` (check, digest to `<git dir>/triage-skrot.md`) → `triage` (Sonnet, read-only, `triage.json` + last answer `TRIAGE:` with a json block) → `check` (`triage sprawdz --run-file`: also refuses a digest whose sha256 differs from the `SKROT-SHA` that `collect` printed; 1 fix round) → `pusty` (no ranked problems → end `empty`) → gate `owner` (9 h) → `ok` | `rejected`.
- `triage sprawdz`: evidence lines verbatim in the digest, every digest id ranked or in `pozostale` with a reason, at most 5 ranked, `obszar` ∈ `.ai/orca/obszary.yaml` or `brak`, `karta` exists.
- `triage cykl` (one tick; the CT 103 timer every 15 min lands with HOM-690, none is installed now): a finished run with `owner.approve`, a report of valid shape (`ksztalt`) whose canonical sha256 equals the `TRIAGE-SHA` the `check` step printed for triage.json → `triage zglos --tak` = `.ai/platform/engine/pr-flow/kod/linear create --key triage-<id>` (one issue per problem across runs), label `Obszar/<obszar>`, priority 1/2 for krytyczna/wysoka; a malformed report is logged and dropped, a Linear error (exit 3) keeps the run for the next tick, at most 8 tries (`MAX_PROB_ZGLOSZENIA`, 2 h), then drops it; else starts a run in slots 07:15 / 17:15 (open 2 h, CT 103 local time). State `~/.local/state/homelab/triage.json`.
- Starting (and so `cykl`) needs `triage` in `START_WORKFLOWS` of `.ai/platform/engine/orca/kod/rejestr.py` and `.ai/platform/engine/orca/kod/orca-rejestr-http` (class C).

## Do
- Session: `python3 -I .ai/platform/engine/triage/kod/zbierz --bez-stanu` on CT 104 (skill `homelab-triage` planned in HOM-690).
- Draft without writing: `.ai/platform/engine/triage/kod/triage zglos --wynik triage.json`.
- Code change: `python3 .ai/platform/engine/triage/kod/test_triage.py`.

## Don't
- Don't let the agent collect data or write Linear: collection is a check, writing is `cykl` after the gate.
- Don't filter failing records to shrink the digest; trim samples instead.

## Check
- `.ai/platform/engine/triage/kod/triage cykl --proba` prints what it would start or file.
