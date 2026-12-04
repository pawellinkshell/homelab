# Deploy on node `nas`

Deploy knowledge for the network disk. Code stays in `deploy/nas/` until T8 (HOM-867, D1); this file only routes. Card: [nas](../card.md).

- No pipeline: `deploy/nas` has no `manifest.json` and is not a pve-op component; every host step is root on `pve`. [`deploy/nas/README.md` „Wdrożenie”; `deploy/pve-op/policy.toml`]
- The agent sends host steps from a `git archive origin/main deploy/nas deploy/unattended-upgrades` copy in one lane-3 call (`ssh pve-ask`, the owner approves), with checks before and after in the same call. [`deploy/nas/README.md` „Wdrożenie”]
- Order: owner adds the router reservation `192.168.51.23` for MAC `BC:24:11:4E:A5:06` (name `nas`) → `nas-dysk lista`, `nas-dysk sprawdz <serial>` (read only) → `nas-dysk formatuj <serial> --potwierdz <serial>` (erases that disk, owner approval) → `utworz-ct.sh` (creates CT 106, runs `ct/setup.sh` and the unattended-upgrades install) → owner sets Samba passwords. [`deploy/nas/README.md` „Wdrożenie”, „Hasła”]
- A Samba config change: edit `ct/smb.conf`, run `python3 deploy/nas/test_nas.py`, after merge re-run `utworz-ct.sh` (idempotent). [card [nas](../../../../okf/nas.md)]
- After the first deploy the agent deploys `homepage`, `nightly-backup` and `vzdump-check` through pve-op and checks group `host/nas-auto` after the first night. [`deploy/nas/README.md` „Wdrożenie” step 6]
