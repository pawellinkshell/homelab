---
type: Module
description: Host events in the ledger: deploys from pve-op, nightly backup steps and night judgement, Cezar runs, restore tests.
domain: agent-factory
code_refs: [scripts/agent/zdarzenia-hostow, deploy/claude-usage/ct103-zdarzenia-hostow.timer, deploy/claude-usage/ct103-zadanie-zdarzenia-hostow.conf, scripts/agent/test_zdarzenia_hostow.py]
docs: [docs/event-storming.md]
generated: {by: claude-code/homelab, at: 2026-12-01T18:41:12Z}
stale_after: "2027-02-21"
---
# Host events in the ledger

Part of [event-ledger](event-ledger.md). Backup side: [backup](backup.md).

## Facts
- Restore test (HOM-479, context backup): type `backup.restore.tested`, one event per guest, written by hand; `make` refuses it without data `gosc`, `kopia`, `odtworzenie_s`, `start_s` (numbers ≥ 0) and `wynik` ok|blad; key `gosc`+`kopia` (`KEY_FIELDS`); `dodaj --ts ISO` sets the event time for a backfill (with an offset).
- Hosts in the ledger (HOM-386): `scripts/agent/zdarzenia-hostow` (timer `ct103-zdarzenia-hostow` every 15 min, HOM-418; journal `ct103-zadanie@zdarzenia-hostow`) imports (1) `ssh pve-op recent 999` (read, uncounted, not logged): executed enforce deploy/app-deploy/self-update → DEPLOY_STARTED (ts from backup stamp) + DEPLOYED | DEPLOY_FAILED (+ ROLLED_BACK when msg says restored), app-rollback and deploy-rollback (HOM-581) → ROLLED_BACK; data stos, op, sha, wersja, obrazy (compose images at sha, local git), rc, msg; nothing-to-do/shadow/denied skipped; (2) `ssh docker` cat of `/mnt/crucial/zrzuty-stan/kopia-zdarzenia.jsonl` (card [backup](backup.md)) → BACKUP_STEP_STARTED/DONE/FAILED. Dedupe by `data.id`. Each `cykl` judges yesterday and, after 07:30, today with `zdarzenie.NIGHT_STEPS` (all end, `poza-domem` start enough): INVARIANT_VIOLATED `noc-kompletna` (missing) / `noc-bez-bledow` (blad), once per rule+night, then one Linear issue (Bug, Obszar/backup, no `agent` label since HOM-816; state `~/.local/state/homelab/zdarzenia-hostow.json`), comments while it is open; issue and comments carry key `kopia:<night>` (HOM-548: a rerun after a timeout or lost state finds the marker and writes nothing; unreadable Linear = nothing written). Nights before the first backup event are not judged. (3, HOM-389) `cezar-api GET /runs` → `execution.cezar_run.started` (startedAt), `.finished|.failed|.cancelled` (finishedAt; data run, workflow, model, koszt_usd, min, krok = first failed step, pr, powod; every Cezar event also `konto`, `profil`, `tokeny_rozdzielone` from `.ai/cezar/tozsamosci.yaml`, HOM-595: workflow → profile, `homelab-pr` with one `kontekst` target in the task text → `agent/<service>` | `domena/<domain>`, unknown workflow → `inny`; runs imported before HOM-595 lack them) and `execution.cezar_pr.linked` once per PR in `prRefs`/`prNumber`; ids `cezar:<run uuid>:started|end:<finishedAt>|pr:<n>` (a run resumed with Continue gets a second end event); issue = HOM-xx from the run title only (task bodies quote other issues), so `pr-review` runs have none; ts converted from UTC to local. Polling, not Cezar webhooks (decision HOM-389). Read: `zdarzenie historia [stos]`, `zdarzenie noc DATE`.
