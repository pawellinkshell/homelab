# Deploy on node `lenovo` (host `pve`)

Deploy knowledge for files that land on the Proxmox host itself. The code stays in `deploy/<component>/` until T8 (HOM-867, D1); this file only routes. Card: [lenovo](../card.md).

- Host components whose `deploy/<x>/manifest.json` has `"targets": ["pve"]`: `glances`, `nightly-backup`, `nvme-lenovo`, `straznik-lacza`, `update-report`, `vzdump-check`. [the manifests]
- `ssh pve-op deploy <component>` installs a component listed in `[deploy] components` of `.ai/platform/services/pve-op/kod/policy.toml`, only from `origin/main`, so the approval is the PR merge; `ssh pve-op deploy-diff <component>` shows what differs first, `deploy-rollback <component>` restores the files of the last deploy (up to 24 h). [`.ai/platform/services/pve-op/kod/README.md`]
- In the backup window 01:55–04:47 no pve-op operation runs, reads included (only `help` and `recent`). [`.ai/platform/services/pve-op/kod/README.md`]
- Not in any pipeline (owner only): `/etc/network/interfaces` (bond and bridge), fstab, storage, guest config, `/etc/pve/jobs.cfg` (vzdump job). [`.ai/infra/nodes/lenovo/kod/README.md` „Łącze zapasowe”; card [backup](../../../../okf/backup.md)]
- `pve-op` and `claude-gate` are refused by `deploy` in code; their changes are owner-only (class C). [`.ai/platform/services/pve-op/kod/policy.toml` comment; `CLAUDE.md`]
