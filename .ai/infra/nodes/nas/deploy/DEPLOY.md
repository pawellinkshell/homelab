# Deploy on node `nas`

Deploy knowledge for the network disk. Code is in `.ai/infra/compute/nas/kod/` (HOM-1685); this file only routes. Card: [nas](../card.md).

- No pipeline: `.ai/infra/compute/nas/kod` has no `manifest.json` and is not a pve-op component; every host step is root on `pve`. [`.ai/infra/compute/nas/kod/README.md` „Wdrożenie”; `.ai/platform/services/pve-op/kod/policy.toml`]
- The agent sends host steps from a `git archive origin/main .ai/infra/compute/nas/kod .ai/infra/updates/unattended-upgrades/kod` copy in one lane-3 call (`ssh pve-ask`, the owner approves), with checks before and after in the same call. [`.ai/infra/compute/nas/kod/README.md` „Wdrożenie”]
- Order: owner adds the router reservation `192.168.51.23` for MAC `BC:24:11:4E:A5:06` (name `nas`) → `nas-dysk lista`, `nas-dysk sprawdz <serial>` (read only) → `nas-dysk formatuj <serial> --potwierdz <serial>` (erases that disk, owner approval) → `utworz-ct.sh` (creates CT 106, runs `ct/setup.sh` and the unattended-upgrades install) → owner sets Samba passwords. [`.ai/infra/compute/nas/kod/README.md` „Wdrożenie”, „Hasła”]
- A Samba config change: edit `ct/smb.conf`, run `python3 .ai/infra/compute/nas/kod/test_nas.py`, after merge rerun only `ct/setup.sh` in CT 106 (README „Wycofanie” step 2, lane 3); never rerun `utworz-ct.sh` on an existing CT 106 (`never` in `.ai/platform/services/nas/agent/agent.yaml`). [card [nas](../../../../okf/nas.md)]
- After the first deploy the agent deploys `homepage`, `nightly-backup` and `vzdump-check` through pve-op and checks group `host/nas-auto` after the first night. [`.ai/infra/compute/nas/kod/README.md` „Wdrożenie” step 6]
