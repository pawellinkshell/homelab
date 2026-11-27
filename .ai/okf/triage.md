---
type: Workflow
description: Homelab failure triage (HOM-689, HOM-690): scripts/triage/zbierz digests failure signals, Orca workflow triage ranks root causes with verbatim evidence and an Obszar, Linear issues only after the owner's gate; timer ct103-triage starts it twice a day, skill homelab-triage runs the same process in a session.
domain: agent-factory
code_refs: [scripts/triage/zbierz, scripts/triage/triage, scripts/triage/test_triage.py, scripts/triage/fixtures/**, .ai/orca/workflows/triage.yaml, .claude/skills/homelab-triage/**, .claude/agents/homelab-triage.md, deploy/claude-usage/ct103-triage.timer]
docs: [docs/agent-handoff.md, deploy/claude-usage/README.md]
generated: {by: claude-code/homelab, at: 2026-11-27T15:00:00Z}
stale_after: "2027-02-25"
---
# Triage of failure signals

Part of [owner-loop](owner-loop.md). Same shape as [hygiene-review](hygiene-review.md): fixed rules first, one Sonnet judgement, a script writes to Linear.

## Facts
- Phase 1 `scripts/triage/zbierz` (stdlib, no model). Coverage contract (`POKRYCIE`, tested): window+cap sources `gatus` (`:8170/api/v1/endpoints/statuses?pageSize=100`: Gatus keeps 100 results per endpoint, so most endpoints cover only hours; `UCIĘTE` then names the real coverage start; failed results count also after recovery), `pve-backup` (`pve-diag backups --limit 100`, plus TASK ERROR and per-guest `ERROR:` lines), `pve-zadania` (`tasks --errors --limit 300`), `pve-op` (`ssh pve-op recent 999`, its maximum: refused, rc != 0, `drift`), `orca` (`rejestr.py runs --json --limit 1000`: failed), `ci` (`gh run list -b main -L 300`: failure, timed_out, startup_failure); snapshot sources `metryki` (`:8180/zdrowie`, [monitoring](monitoring.md)) and `glances` (`/api/4/fs` >= 90 %, needs `~/.config/homelab/glances`) say nothing about the past; `git` is context only. Window 72 h. Parsers print `pominięto N nieczytelnych`.
- Guard (SPC rule): failing records are never dropped. Repeats merge per (source, signature) with count, first → last, newest sample; the 12 kB cap trims samples and git lines, never signatures. An unreadable source prints `niedostępne: <reason>`; live, an unreadable key source (`KLUCZOWE`) is also a problem of source `zrodla`. A capped source that hit its cap always says `UCIĘTE` (sources do not sort by the window key).
- Problem id `P<6 hex>` = sha1(source|signature); state file `~/.local/state/homelab/triage-stan.json` (on the host that collects) marks `nowy`/`trwa`. `--bez-stanu` for sessions, `--fixture DIR` (+ `teraz.txt`) for tests and skill evals.
- Workflow `.ai/orca/workflows/triage.yaml`: `collect` (check, digest to `<git dir>/triage-skrot.md`) → `triage` (Sonnet, read-only, `triage.json` + last answer `TRIAGE:` with a json block) → `check` (`triage sprawdz --run-file`: also refuses a digest whose sha256 differs from the `SKROT-SHA` that `collect` printed; 1 fix round) → `pusty` (no ranked problems → end `empty`) → gate `owner` (9 h) → `ok` | `rejected`.
- `triage sprawdz`: evidence lines verbatim in the digest, every digest id ranked or in `pozostale` with a reason, at most 5 ranked, `obszar` ∈ `.ai/cezar/obszary.yaml` or `brak`, `karta` exists.
- `triage cykl` (one tick; CT 103 timer `ct103-triage` every 15 min → `ct103-zadanie@triage`, HOM-690; installed by `ssh pve-op deploy claude-usage` after `deploy cezar`, rollback steps in `deploy/claude-usage/README.md`): a finished run with `owner.approve`, a report of valid shape (`ksztalt`) whose canonical sha256 equals the `TRIAGE-SHA` the `check` step printed for triage.json → `triage zglos --tak` = `scripts/agent/linear create --key triage-<id>` (one issue per problem across runs), label `Obszar/<obszar>`, priority 1/2 for krytyczna/wysoka; a malformed report is logged and dropped, a Linear error (exit 3) keeps the run for the next tick, at most 8 tries (`MAX_PROB_ZGLOSZENIA`, 2 h), then drops it; else starts a run in slots 07:15 / 17:15 (open 2 h, CT 103 local time). State `~/.local/state/homelab/triage.json`.
- Starting (and so `cykl`) needs `triage` in `START_WORKFLOWS` of `scripts/orca/rejestr.py` and `deploy/cezar/orca-rejestr-http` (class C, both since HOM-690). Exit 1 (report refused) and 3 (registry or Linear down) leave the unit `failed` on purpose, no drop-in.
- Skill `homelab-triage` (`.claude/skills/homelab-triage/`, HOM-690): forks into the read-only subagent `.claude/agents/homelab-triage.md` (Sonnet; read-only by its instructions, not by a sandbox), runs `scripts/triage/zbierz --zapisz /tmp/homelab-triage/skrot.md` itself (`--bez-stanu` live, `--fixture DIR` for evals; `--zapisz` saves the digest without a shell redirect; no script or reference file under `.claude/`, since the CT 104 Jev gate refuses running or reading those outside run worktrees), validates with `triage sprawdz`, drafts with `triage zglos` without `--tak`. Evals `awaria-backupu`, `brak-zrodel`, `poza-zakresem` in `evals/`. Not for Linear backlog triage (that is `linear-triaz`).

## Do
- Session: skill `homelab-triage` („zrób triage”, „co się sypie”), or `python3 -I scripts/triage/zbierz --bez-stanu` on CT 104.
- Draft without writing: `scripts/triage/triage zglos --wynik triage.json`.
- Code change: `python3 scripts/triage/test_triage.py`.

## Don't
- Don't let the agent collect data or write Linear: collection is a check, writing is `cykl` after the gate.
- Don't filter failing records to shrink the digest; trim samples instead.

## Check
- `scripts/triage/triage cykl --proba` prints what it would start or file.
