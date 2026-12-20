---
type: Policy
description: Platform standard for backup - what the nightly vzdump covers, what needs its own job, the offsite copy, restore tests and how to check a night.
domain: data-continuity
code_refs: [.ai/platform/services/nightly-backup/kod/README.md]
docs: [.ai/platform/services/nightly-backup/kod/README.md, .ai/platform/services/vzdump-check/kod/README.md]
generated: {by: claude-code/homelab, at: 2026-12-20T10:15:45Z}
stale_after: "2027-03-04"
---
# Standard: backup

Platform standard (tier 0, [platform](../../card.md)). The nightly chain (timers, units, the backup host, retention, open incidents) stays in card [backup](../../../okf/backup.md); this card holds the rules. Sources in brackets.

## Facts
- Every guest is in the nightly vzdump job (`all=1`, new guests included) to PBS storage `pbs-wd12`, keep daily 14, weekly 8, monthly 12; the job lives in `/etc/pve/jobs.cfg` (owner), its copy in `.ai/modules/homepage/kod/audyt-budowa/vzdump.json`, compared by `python3 .ai/modules/homepage/kod/audyt-budowa/vzdump.py`. [card backup; `CLAUDE.md` „Easy to forget”]
- Not in vzdump: bind-mount data under `/mnt/crucial` (own pxar jobs after vzdump), the PVE host itself (its files are in the repo), rebuildable indexes and caches, temporary shares. [card backup]
- Database dumps (`zrzuty-baz`, never fatal) run at vzdump job start, keep 7 per kind and write a state file without secrets for the tile and `vzdump-check`. [card backup; `.ai/platform/services/nightly-backup/kod/README.md` „Zrzuty baz”]
- Offsite copy: restic over rclone to Google Drive, daily, retention 7/4/12, weekly prune and partial data check; secrets owner-only on the host; refuses unmounted or empty source disks. [card backup; `.ai/platform/services/nightly-backup/kod/README.md` „Wysyłka poza dom”]
- `vzdump-check` judges the night (exit 0 OK, 1 error or warning job or no vzdump, 2 pvesh failed) and also runs daily at 06:00. [card backup]
- Night steps write events (`kopia-zdarzenie`); a restore test writes ledger event `backup.restore.tested` by hand (`.ai/platform/engine/ledger/kod/zdarzenie`). [card backup]
- Never start a restored guest with network while the original runs (same Tailscale identities). [card backup]
- A new PVE guest, app or service gets backup in the same PR: data in vzdump or its own job, checked after the first night. [`CLAUDE.md` „Changes to the repo”]

## Do
1. New app with data outside vzdump: add `backup` to its `module.yaml` and regenerate (without an owner that can carry one: its own step in the nightly chain); add a line in card backup. [card backup]
2. Deploy chain changes only outside the backup window (see card backup). [card backup]
3. After a restore test: `.ai/platform/engine/ledger/kod/zdarzenie dodaj backup.restore.tested --issue HOM-xx …`. [card backup]

## Don't
- Never touch hosts in the window 01:55–05:00, or backup-host power in 01:00–05:00. [card backup]
- Never show backup env files or power-off keys. [card backup]

## Check
- `ssh pve-op logs pve vzdump-check.service --since 1d`. [card backup]
- `.ai/platform/engine/ledger/kod/zdarzenie noc YYYY-MM-DD` (steps of a night, what is missing). [card backup]
