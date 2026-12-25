---
type: Module
description: Module iphone-kopia - the evening encrypted iPhone backup (idevicebackup2 over the USB cable) in CT 201 on the ASUS, its PBS history host/iphone-auto and the HA alert; context backup of data-continuity.
code_refs: [.ai/modules/iphone-kopia/kod/**, .ai/infra/compute/iphone-kopia/kod/**]
docs: [.ai/modules/iphone-kopia/kod/README.md, .ai/platform/services/nightly-backup/kod/README.md, .ai/domains/README.md]
generated: {by: claude-code/homelab, at: 2026-12-25T14:42:52Z}
stale_after: "2027-03-04"
---
# Module: iphone-kopia

Tier 2 module of domain [data-continuity](okf:domains/data-continuity) (context `backup`): a full encrypted iPhone backup every evening instead of iCloud Backup (HOM-120); photos are in Immich, this holds the rest. Host: CT 201 on the ASUS ([compute](okf:infra/compute/iphone-kopia), [node](okf:infra/nodes/asus)). Computed facts: [generated.md](@/generated.md); agent: shared caretaker with [agent.yaml](@/agent/agent.yaml); events: [events.yaml](@/agent/events.yaml); deploy: [DEPLOY.md](@/deploy/DEPLOY.md); procedure: [night-check](@/skills/night-check/SKILL.md). Sources in brackets.

## Facts
- State: live, read on the ASUS 2026-12-06: CT 201 running, timer active; phone paired 2026-11-15 per HOM-120 (not re-checked); first full backup not recorded (HOM-120 steps 7-12 open); evening mode decided by the owner 2026-11-23, code HOM-1966 (install on the ASUS pending); CT systemd fault fixed with `nesting=1` 2026-12-21 (HOM-1147). [HOM-1099; HOM-120; `.ai/platform/services/nightly-backup/kod/README.md`; compute card]
- Evening (HOM-1966; iOS asks for the passcode at every backup): pve wakes the ASUS ~20:40 (HOM-1967); `iphone-kopia-noc.timer` (`OnBootSec=3min`, once per boot) runs `iphone-kopia-noc`, which backs up only after a boot in 20:30–23:00 (`TRIGGER_UNIT` set; the 01:00 night boot exits 0). It starts CT 201 if needed, POSTs `{"wynik":"start"}` from the CT to the HA webhook (passcode prompt), then `pct exec 201 -- iphone-kopia`; phone absent (exit 3) → retry every 20 min, no new attempt after 22:30; two errors or encryption off (exit 4) stop. Afterwards it powers the ASUS off before 00:15 when `proxmox-backup-manager task list` is `[]` and no `iphone-kopia`/`idevicebackup2` process of a manual backup runs in CT 201 (`pgrep -x`, visible from the host). A manual `systemctl start` backs up once and never powers off. [`.ai/modules/iphone-kopia/kod/asus/iphone-kopia-noc.timer`; `asus/iphone-kopia-noc`]
- One attempt in the CT (HOM-1980): cable only, through Debian `usbmuxd`, restarted while the phone is not visible (no udev in the CT); a `flock` on `/run/iphone-kopia.lock` lets only one run at a time (a second exits 1 at once); `idevicebackup2` runs under `timeout -k 60 150m` (SIGKILL after SIGTERM); refuses to back up when `WillEncrypt` is not `true`; after `idevicebackup2` requires a fresh `Status.plist` and `IsEncrypted` in `Manifest.plist`; writes `/srv/iphone/stan.json` (`wynik`, `ostatnia_udana`); on success POSTs to the HA webhook in `/etc/iphone-kopia/ha.webhook`. [`.ai/infra/compute/iphone-kopia/kod/ct/iphone-kopia`]
- Data: WD12 `/mnt/datastore/wd12/iphone-kopia` (in the CT `/srv/iphone`, `mp0` with `backup=0`): `kopia/<UDID>/` one current state, `lockdown/` pairing records (survive a CT rebuild), `stan.json`. A folder beside the PBS datastore, not in it. [README „Jak działa”; `ct/usbmuxd.service`]
- History: after a success a pxar copy of that folder to the local PBS, group `host/iphone-auto`, change detection `metadata`, token `iphone-kopia@pbs!asus` from `/etc/proxmox-backup/iphone-kopia.env`; retention 7 daily / 4 weekly / 6 monthly, not the 14/8/12 of the vzdump night. Same disk, not a second location (offsite: HOM-17). [`asus/iphone-kopia-noc` `KEEP`; `asus/iphone-kopia-noc.service`; README „Historia w PBS”]
- Power-off: Lenovo's power-off key on the ASUS runs `asus-poweroff-po-iphone` as forced command (`command=` swapped, HOM-120 2026-11-22); while `iphone-kopia-noc.service` runs (`Type=oneshot`, so `activating` counts as busy, read as the state word) or a manual `iphone-kopia`/`idevicebackup2` runs in CT 201 (HOM-1980) it waits at most 90 min, then powers off. [`asus/asus-poweroff-po-iphone` `WAIT_S`; README „Wyłączanie ASUS-a”]
- Alerts: one HA webhook automation (HA allows one per `webhook_id`) with `choose`: `wynik: start` sends the passcode prompt, only `wynik: ok` sets the helper `input_datetime.iphone_kopia_ostatnia`; at 09:00 a phone notice when the last backup is older than 3 days. Unofficial tools: a major iOS update can break the backup until a fix. [`ha/iphone-kopia.yaml`; README]
- Manual install behind a NOP skeleton (HOM-1980): the host side is installed by root on the ASUS (`asus/install.sh`), the CT side by `ct/setup.sh` pushed with `pct push`. pve-op has no ASUS target, so the `[deploy]` component `iphone-kopia` installs only the marker `/usr/local/lib/iphone-kopia/NOP` on pve; `module.yaml` has `deploy: mode: manual` and a smoke check that is always SKIP (`iphone_kopia_nop`). Rollback: `git revert`, then rerun both scripts. [`kod/manifest.json`; `module.yaml`; [DEPLOY.md](@/deploy/DEPLOY.md)]
- Events: emits `backup.iphone.done` and `backup.iphone.stored`; who reads them: `wiring.yaml` of [the domain](okf:domains/data-continuity). [`.ai/domains/README.md` „Big Picture”, „Kopia iPhone'a zrobiona”]
- Monitoring: Homepage tile „Kopia iPhone'a” (hoststats `/api/pbs/grupa/iphone-auto`); Gatus group „ASUS · CT 201 kopia iPhone'a” pings `192.168.51.18` only in the window. Standard: [backup](okf:platform/standards/backup). [the start panel's services.yaml; hoststats `kopie.py` of the start panel]

## Glossary
- kopia iPhone'a: one `idevicebackup2` full encrypted backup; one state on disk, history in PBS.
- parowanie: trust record between the iPhone and the CT, in `lockdown/`; owner only.
- hasło kopii: the iOS backup encryption password, in Vaultwarden; never handled by agents.

## Do
- Change code in `kod/` (CT part: `.ai/infra/compute/iphone-kopia/kod/ct/`) with its tests; install per [DEPLOY.md](@/deploy/DEPLOY.md) (owner, lane 3).
- Check an evening and night with [night-check](@/skills/night-check/SKILL.md).

## Don't
- Never read or copy backup contents; never handle the backup password; never pair or unpair the phone.
- Never treat silence outside the evening and night windows as a failure.

## Check
- `python3 .ai/modules/iphone-kopia/kod/test_iphone_kopia.py` (scripts on fakes).
