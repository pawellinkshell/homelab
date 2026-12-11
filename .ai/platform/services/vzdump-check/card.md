---
type: Module
description: Platform service vzdump-check - read-only verdict on the nightly backup on pve (all vzdump tasks since 01:55, ASUS wake, database dumps, offsite copy, network disk), daily 06:00 and after the night.
domain: foundations
code_refs: [deploy/vzdump-check/**]
docs: [deploy/vzdump-check/README.md, docs/asus-pve-pbs.md]
generated: {by: claude-code/homelab, at: 2026-12-11T12:45:00Z}
stale_after: "2027-03-04"
---
# Service: vzdump-check

Shared platform service (tier 0, [platform](../../card.md)) that checks the [backup](../../standards/backup/card.md) standard every night. Runs on [pve-control](okf:infra/compute/pve-control) (host `pve`). The backup timeline, dumps and offsite copy stay in card [backup](../../../okf/backup.md); it has no agent folder. Deploy: [DEPLOY.md](deploy/DEPLOY.md). Sources in brackets.

## Facts
- Script `/usr/local/sbin/vzdump-check` (Python, root on `pve`); it changes nothing and does not affect the ASUS power-off. [`deploy/vzdump-check/manifest.json`; `deploy/vzdump-check/README.md`]
- Reads `pvesh get /nodes/pve/tasks --typefilter vzdump` (last 50) and judges every vzdump task since the last 01:55, running ones too, so a later good run never hides a failed one from the same night; a failed wake counts from 00:55 (the wake starts at 01:00). [`deploy/vzdump-check/README.md` „Co sprawdza”; `deploy/vzdump-check/vzdump-check` `NIGHT_START`, `WAKE_LEAD_S`]
- Exit 0 = every task `OK`; 1 = a task with warnings or errors, still running, no task since 01:55, a failed `wake-pbs-for-backup.service`, a failed or missing database dump, an offsite-copy error, or a bad network disk; 2 = `pvesh` failed. [`deploy/vzdump-check/README.md` table; `deploy/vzdump-check/vzdump-check` docstring]
- Further inputs, all state files without secrets: `/mnt/crucial/zrzuty-stan/stan.json` (database dumps of the night), `/mnt/crucial/zrzuty-stan/poza-domem.json` (offsite copy: error after a failed run or no success for 30 h). [`deploy/vzdump-check/vzdump-check` `DUMPS_STATE`, `OFFSITE_STATE`, `OFFSITE_MAX_AGE`]
- Network disk of CT 106 (`/mnt/szybki`, only when it is in `/etc/fstab`): unmounted, SMART not `PASSED`, sectors 5/197/198 above 0, a failed self-test, or more than 85 % used = exit 1. [`deploy/vzdump-check/vzdump-check` `NAS_*`; `deploy/vzdump-check/README.md`]
- Runs twice: `vzdump-check.timer` daily 06:00 (`Persistent=true`, a failed check leaves the unit `failed`), and as a drop-in `ExecStopPost=-` on the nightly library-backup unit of `deploy/nightly-backup`, where a failure does not fail that unit. [`deploy/vzdump-check/vzdump-check.timer`; `deploy/vzdump-check/README.md` „Kiedy działa”]
- After each timer run the unit writes step `sprawdzenie` for the agents' ledger (`kopia-zdarzenie`, from nightly-backup, optional). [`deploy/vzdump-check/vzdump-check.service` `ExecStopPost`]
- No own state, only the journal; the Homepage tile „Ostatni vzdump” shows only the last task. [`deploy/vzdump-check/README.md` „Kiedy działa”, „Kopia i aktualizacje”]

## Do
- Read the result in the journal (Check), not from the tile, when a night looks wrong.
- Deploy `nightly-backup` before `vzdump-check` when both change. [card backup]

## Don't
- Never make it change anything (restart, retry, power): it only reports.

## Check
- `ssh pve-op status pve vzdump-check.service`; `ssh pve-op logs pve vzdump-check.service --since 1d`.
- Tests: `python3 deploy/vzdump-check/test_vzdump_check.py`.
