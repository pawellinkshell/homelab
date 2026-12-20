---
type: Module
description: Nightly backup chain service card (.ai/platform/services/nightly-backup/kod on pve): events, process rules and agent profile; facts stay in OKF card backup.
code_refs: [.ai/platform/services/nightly-backup/agent/events.yaml, .ai/platform/services/nightly-backup/agent/invariants.yaml, .ai/platform/services/nightly-backup/agent/agent.yaml, .ai/platform/services/nightly-backup/kod/kopia-poza-domem-narzedzia.*]
docs: [.ai/platform/services/nightly-backup/kod/README.md, .ai/infra/nodes/asus/kod/README.md]
generated: {by: claude-code/homelab, at: 2026-12-20T10:15:45Z}
stale_after: "2027-02-18"
---
# Noc kopii (service card)

Context „Kopie zapasowe” (`backup`) of domain data-continuity. Host stack on `pve` (no containers): `generated.md` lists the files `ssh pve-op deploy nightly-backup` installs and the timers. Rules: `invariants.yaml`; events: `events.yaml`; agent: `agent.yaml`.

## Facts
- Chain, retention and step order live in card [backup](../../../../okf/backup.md); this card does not copy them.
- Step events exist: `kopia-zdarzenie KROK [WYNIK]` appends to `/mnt/crucial/zrzuty-stan/kopia-zdarzenia.jsonl`; CT 103 `zdarzenia-hostow` imports them as ledger types `BACKUP_STEP_STARTED|DONE|FAILED` (old names; mapping HOM-442). Steps: wybudzenie, vzdump, kopia, sprawdzenie (from `.ai/platform/services/vzdump-check/kod`), poza-domem.
- „Noc sprawdzona” (`backup.night.checked`) is proposed: nothing writes a positive verdict. Today `zdarzenia-hostow` judges each night and writes only the bad side, `INVARIANT_VIOLATED` `noc-kompletna` / `noc-bez-bledow` plus a Linear bug; `.ai/platform/engine/ledger/kod/zdarzenie noc DATE` shows a night.
- „Test odtworzenia” (`backup.restore.tested`) is written to the ledger by hand per guest (HOM-479); `.ai/platform/engine/ledger/kod/zdarzenie lista` shows it. Details in card backup.
- `invariants.yaml` has no compose checks (host stack); its `documented` list names what enforces each night rule.
- restic and rclone on pve (offsite copy, HOM-251): `kopia-poza-domem-narzedzia.timer` Sat 10:30 runs their signed self-update; first install from `PINS` in `.ai/platform/services/nightly-backup/kod/kopia-poza-domem` (sha256). Versions on tile „Kopia poza domem”.

## Do
1. Read card [backup](../../../../okf/backup.md) before a change in `.ai/platform/services/nightly-backup/kod/`; deploy only outside 01:00–05:00.
2. A new step: call `kopia-zdarzenie <krok>` in its unit, add the step to `zdarzenie.NIGHT_STEPS` and to `events.yaml`.

## Don't
- Never let `kopia-zdarzenie` or `zrzuty-baz` fail the chain (exit 0 by design).
- Never list an event without `status: proposed` unless code writes its carrier.

## Check
- `python3 .ai/platform/services/nightly-backup/kod/test_nightly_backup.py`; `.ai/platform/engine/ledger/kod/zdarzenie noc YYYY-MM-DD`.

## Glossary
- noc: one nightly run; `noc` field = local date of (time − 45 min; `poza-domem`: − 1 h 45 min).
- krok: one step of the night; wynik start, ok, przerwane (timeout) or blad.
- zrzuty: database dumps in `/mnt/crucial/zrzuty`, state `zrzuty-stan/stan.json`.
- poza domem: the offsite restic copy to Google Drive at 05:00.
