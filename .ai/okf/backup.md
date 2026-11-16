---
type: Module
description: What is backed up, when, and how to verify the night.
code_refs: [deploy/nightly-backup/**, deploy/vzdump-check/**, deploy/iphone-kopia/**, deploy/nas/**]
docs: [deploy/nightly-backup/README.md, deploy/vzdump-check/README.md, docs/asus-pve-pbs.md]
updated: 2026-11-15 (HOM-281, HOM-272, HOM-251, HOM-120, HOM-257, HOM-227, HOM-250)
stale_after: 2027-02-11T00:00:00Z
---
# Backup: nightly vzdump + Crucial copies to PBS

## Facts
- ASUS (192.168.51.14, PBS datastore `wd12`) is woken by WoL; window roughly 01:55–04:47. Outside it ASUS services do not answer (normal).
- Timeline on `pve`: 01:55 `wake-pbs-for-backup.timer` → 02:00 `vzdump` job (`all=1`, new guests included) to `pbs-wd12`; hook `immich-after-vzdump` on `job-start` runs `vaultwarden-db-backup` (consistent vault DB copy, card `vaultwarden`), then `zrzuty-baz` (HOM-250, below), on `job-end`/`job-abort` starts `immich-library-backup.service`.
- That service copies (pxar) to PBS: `/mnt/crucial/immich`, `/mnt/crucial/dokumenty` → `host/documents-auto` and `/mnt/crucial/poczta` → `host/mail-auto`, `/mnt/crucial/zdrowie/surowe` → `host/zdrowie-auto` (HOM-278) (KEEP_LONG: daily 14, weekly 8, monthly 12), `/mnt/crucial/media` → `host/media-library-auto` (KEEP_MEDIA: daily 7, weekly 4), HOM-26. Before media: `/mnt/szybki` (CT 106 nas disk, HOM-281) → `host/nas-auto` (KEEP_LONG, `--exclude lost+found`); no fstab entry = skip, in fstab but unmounted = error (card `nas`). Before documents it runs a fresh Paperless export.
- vzdump job retention lives in `/etc/pve/jobs.cfg` (not in the repo); target daily 14, weekly 8, monthly 12; set by the owner (HOM-26), check with `pvesh get /cluster/backup`.
- `ExecStopPost`: `pbs-poweroff` always powers ASUS off (waits up to 2 h for vzdump), then `vzdump-check`.
- `vzdump-check` also runs daily 06:00 (`vzdump-check.timer`); exit 0 OK, 1 error/warning job or no vzdump, 2 pvesh failed. Also `nas_check` (HOM-281, only when `/mnt/szybki` is in fstab): unmounted, SMART not PASSED / sectors 5,197,198 > 0 / failed self-test, or usage > 85 % = exit 1.
- NOT in vzdump: `/mnt/crucial` data (own pxar jobs above), `pve` host itself (files are in the repo), Dovecot indexes `/mnt/crucial/poczta-indeks` (rebuildable), Jellyfin cache, `/mnt/crucial/wymiana` (temporary friend shares, deleted after 30 days; `/opt/wymiana` is in vzdump, HOM-257).
- iPhone (HOM-120, `deploy/iphone-kopia`): ASUS timer `iphone-kopia-noc` 02:05 runs `idevicebackup2` over Wi-Fi in CT 201 (retries to 04:15), data on WD12 `/mnt/datastore/wd12/iphone-kopia` (bind mount, backup=0), then pxar → `host/iphone-auto` (7/4/6, token `iphone-kopia@pbs!asus`). ASUS poweroff key's forced command becomes `asus-poweroff-po-iphone` (waits ≤90 min for that unit). Not deployable via pve-op: owner installs on ASUS.
- `zrzuty-baz` (Python, pve root, `timeout 900`, never fatal): newest vault copy (< 3 h) + `attachments/`/`sends/` tar, `pg_dump -Fc` of Firefly and Spliit (+ Firefly `upload` volume tar) → `/mnt/crucial/zrzuty/<item>/` (host root 700/600; unreadable from unprivileged CT 101), staged in CT `/var/tmp/zrzuty-baz`, `pct pull` + sha256 match, keep 7 per kind. State without secrets `/mnt/crucial/zrzuty-stan/stan.json` (`ts`, `wynik`, `pozycje`) → Homepage tile „Zrzuty baz” (`/api/zrzuty`) and `vzdump-check` (missing/older than 01:55/failed item = exit 1). Input for offsite restic (HOM-251, `docs/kopia-poza-domem.md`). `/mnt/crucial/zrzuty` is in no pxar job (sources are in vzdump).
- Offsite (HOM-251; own Google client_id switch HOM-269 documented in `docs/kopia-poza-domem.md` „Wspólny klucz rclone”: scope `drive` keeps old data visible, do only after first good night; Google app `homelab-rclone-514818` published with homepage/privacy page `pawellinkshell.github.io` (public repo, HOM-307), client `rclone-pve` in owner vault; `kopia-poza-domem` in nightly-backup, `docs/kopia-poza-domem.md` „Wysyłka poza dom”): pve timer 05:00 → restic over rclone to Google Drive `rclone:gdrive:homelab-restic`, sources `/mnt/crucial/{immich,dokumenty,poczta,zrzuty}` minus Immich `thumbs`/`encoded-video`; upload limit `KOPIA_LIMIT_KIB` (default 1500 KiB/s, in unit), `TimeoutStartSec=20h30min` (`RuntimeMaxSec` is ignored with `Type=oneshot`; ends ~01:30, unit shows `failed (timeout)`, SIGTERM → SIGINT to restic, state `przerwane`, resumes next day). `restic backup` is retried up to `KOPIA_PROB`=3 times per night, `KOPIA_PAUZA_S`=600 s apart, with `unlock` before each (Drive HTTP 500 on 15.11); error state only after the last try. All tries on 15.11 and 16.11 died the same way after 15-20 min (~1.5 GB): rclone turns a Drive refusal into a bare 500 and restic gives up after its 15 min retry window, so it is systematic. rclone args `--tpslimit` `KOPIA_TPS`=8, `--drive-chunk-size` `KOPIA_DRIVE_CHUNK`=32M, `--low-level-retries 20`, restic `-o rclone.connections=` `KOPIA_POLACZENIA`=2. `causes()` logs `przyczyna: …` lines (first distinct rclone `ERROR`, no `context canceled`, URLs cut) and puts the first into `opis`; read with `ssh pve-op logs pve kopia-poza-domem.service`. Rate-limit/403 cause before any snapshot = do the HOM-269 own client_id switch now (`docs/kopia-poza-domem.md` „Błędy Drive”). Retention 7/4/12, Sunday prune + `check --read-data-subset=0.5%`. Refuses unmounted/empty Crucial. `restic()` returns stdout+stderr with rclone NOTICE lines (shared client_id warning, retiring 2026) dropped; `short()` keeps the tail. Secrets owner-only `/etc/kopia-poza-domem/{haslo,rclone.conf}`; missing = `brak-konfiguracji`, exit 0. State `/mnt/crucial/zrzuty-stan/poza-domem.json` (+ `poza-domem-narzedzia.json`) → tile „Kopia poza domem” (`/api/poza-domem`) and `vzdump-check` (error: last run `blad` or no success > 30 h, except first upload). Tools: `kopia-poza-domem narzedzia` (Sat 10:30 + 10 min after timer start) installs pinned restic/rclone with sha256, then `self-update`/`selfupdate`.
- Manual ASUS power (HOM-272): `asus-zasilanie.service` (root, pve, in nightly-backup) polls `/var/lib/claude-gate/asus-zadanie.json` every 2 s (written by claude-gate `POST /api/asus`, owner password; requests > 120 s old dropped). `wlacz` = run `wake-pbs-for-backup` script (not the unit, so vzdump-check never sees a day wake); `wylacz` = `pve-op asus-poweroff` (backup window, nightly units, vzdump, PBS tasks; counts toward the pve-op daily limit). Result `/run/asus-zasilanie/wynik.json` → claude-gate `GET /api/asus` → Homepage. Tests: `deploy/nightly-backup/test_asus_zasilanie.py`.
- CT 101 cannot take snapshots (Crucial bind mount); vzdump is its protection.

## Do
1. Change files in `deploy/nightly-backup/`, run `python3 deploy/nightly-backup/test_nightly_backup.py` (and `test_asus_zasilanie.py`).
2. After merge, outside 01:55–04:47: `ssh pve-op deploy-diff nightly-backup`, then `deploy nightly-backup`.
3. New app with data outside vzdump: add its own pxar step in `immich-pbs-backup` and a card line here.

## Don't
- Never touch hosts or ASUS power in the window 01:55–05:00.
- Never show `/etc/proxmox-backup/immich-backup.env` or the `pbs-poweroff-auto` key.
- Do not use `RequiresMountsFor=` in the service (ExecStopPost would not run); keep `WantsMountsFor=`.

## Check
- `ssh pve-op logs pve immich-library-backup.service --since 1d` (expect "Wynik backupu Immicha: success", "Wyłączam ASUS").
- `ssh pve-op logs pve vzdump-check.service --since 1d` (also `zrzuty baz OK: …`).
- `ssh docker 'cat /mnt/crucial/zrzuty-stan/stan.json'` → `ts` = last night, `wynik` `ok`.
- Offsite: `ssh docker 'cat /mnt/crucial/zrzuty-stan/poza-domem.json /mnt/crucial/zrzuty-stan/poza-domem-narzedzia.json'` → `wynik` and `ostatni_sukces` (no pve-op read access to its units yet).
