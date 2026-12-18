---
type: Module
description: Host events in the ledger: deploys from pve-op, nightly backup steps and night judgement, Orca runs, restore tests.
domain: agent-factory
code_refs: [scripts/agent/zdarzenia-hostow, .ai/infra/compute/claude/kod/ct103-zdarzenia-hostow.timer, .ai/infra/compute/claude/kod/ct103-zadanie-zdarzenia-hostow.conf, scripts/agent/test_zdarzenia_hostow.py]
docs: [docs/event-storming.md]
generated: {by: claude-code/homelab, at: 2026-12-18T13:50:00Z}
stale_after: "2027-02-21"
---
# Host events in the ledger

Part of [event-ledger](event-ledger.md). Backup side: [backup](backup.md).

## Facts
- Restore test (HOM-479, context backup): type `backup.restore.tested`, one event per guest, written by hand; `make` refuses it without data `gosc`, `kopia`, `odtworzenie_s`, `start_s` (numbers ≥ 0) and `wynik` ok|blad; key `gosc`+`kopia` (`KEY_FIELDS`); `dodaj --ts ISO` sets the event time for a backfill (with an offset).
- Hosts in the ledger (HOM-386): `scripts/agent/zdarzenia-hostow` (timer `ct103-zdarzenia-hostow` every 15 min, HOM-418; journal `ct103-zadanie@zdarzenia-hostow`) imports (1) `ssh pve-op recent 999` (read, uncounted, not logged): executed enforce deploy/app-deploy/self-update → DEPLOY_STARTED (ts from backup stamp) + DEPLOYED | DEPLOY_FAILED (+ ROLLED_BACK when msg says restored), app-rollback and deploy-rollback (HOM-581) → ROLLED_BACK; data stos, op, sha, wersja, obrazy (compose images at sha, local git), rc, msg; nothing-to-do/shadow/denied skipped; (2) `ssh docker` cat of `/mnt/crucial/zrzuty-stan/kopia-zdarzenia.jsonl` (card [backup](backup.md)) → BACKUP_STEP_STARTED/DONE/FAILED. Dedupe by `data.id`. Each `cykl` judges yesterday and, after 07:30, today with `zdarzenie.NIGHT_STEPS` (all end, `poza-domem` start enough): INVARIANT_VIOLATED `noc-kompletna` (missing) / `noc-bez-bledow` (blad), once per rule+night, then one Linear issue (Bug, Obszar/backup, no `agent` label since HOM-816; state `~/.local/state/homelab/zdarzenia-hostow.json`), comments while it is open; issue and comments carry key `kopia:<night>` (HOM-548: a rerun after a timeout or lost state finds the marker and writes nothing; unreadable Linear = nothing written). Nights before the first backup event are not judged. (3, HOM-809) Orca run registry (`scripts/orca/rejestr.py`: local dir in CT 104, `orca-rejestr` over http from CT 103) → `execution.orca_run.started` (createdAt), `.finished|.failed|.cancelled` (finishedAt; data run, workflow, koszt_usd, min, krok, pr, `konto`/`profil`/`tokeny_rozdzielone` from `.ai/orca/tozsamosci.yaml` (HOM-595), `silnik: orca`, `model` of the first agent step, `powod` = run `error`), `execution.orca_pr.linked` for the run `pr`; ids `orca:<run id>:started|end:<finishedAt>|pr:<n>`; issue = run `issue`, else HOM-xx from the title; `waiting` (gate) is not an end. `cykl` runs the three imports (wdrozenia, kopie, orca); one failing source = exit 3, the others still run. `macierz` budget (HOM-392) counts `orca_run` end events; the previous engine's run events stay in the ledger file but left `zdarzenie.TYPES` (HOM-1636), so readers skip them as unreadable lines. Read: `zdarzenie historia [stos]`, `zdarzenie noc DATE`.
