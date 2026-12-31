---
type: Module
description: Vaultwarden vault in CT 109 krytyczne: stack, nightly DB copy, restore, /admin state, owner emergency access.
code_refs: [.ai/platform/services/vaultwarden/kod/**, .ai/platform/services/vaultwarden/agent/events.yaml, .ai/platform/services/vaultwarden/agent/invariants.yaml, .ai/platform/services/vaultwarden/agent/agent.yaml]
docs: [.ai/platform/services/vaultwarden/kod/README.md]
generated: {by: claude-code/homelab, at: 2026-12-31T13:25:00Z}
stale_after: "2027-02-12"
---
# Vaultwarden: the only vault
Platform service (tier 0): [platform/services/vaultwarden](../card.md).

Generated facts: `generated.md`; rules: `invariants.yaml`; events: `events.yaml`; agent: `agent.yaml`.

## Facts
- CT 109 `krytyczne` `/opt/vaultwarden` (moved from CT 101 on 2026-11-22, HOM-370; stopped old copy stays in CT 101 until the owner confirms): `vaultwarden/server` + Tailscale sidecar `vault` (https://vault.tail5ef6d5.ts.net, Tailscale only, no LAN port). One user (owner), `SIGNUPS_ALLOWED=false`.
- Data `/opt/vaultwarden/vw-data` (SQLite `db.sqlite3` + WAL, `attachments/`, `rsa_key.pem`, `icon_cache/`), root-owned; on the CT 109 disk, so in nightly vzdump (nights before 2026-11-22: CT 101 backups).
- Not an `app-deploy` stack (not in `.ai/platform/services/pve-op/kod/policy.toml` `[apps]`): compose changes are deployed by hand (the pve-op component `vaultwarden` installs only the copy script on `pve`, HOM-1710; lane 2/3, `.bak-pr<n>`), see `.ai/platform/standards/updates/kod/README.md`. Decision kept in HOM-417: the password vault stays out of `[apps]` and class B (owner deploys it). The sidecar is on the external Docker network `sejf-zdrowie` (alias `sejf`) through the wiring, file `docker-compose.override.yml` (need `sonda-zdrowia`, HOM-2176): Gatus and the tile probe `http://sejf/alive` (HOM-370); deploy the stack that offers the network (homepage) first.
- Nightly DB copy (HOM-227): vzdump hook phase `job-start` (pbs-wd12) runs `pve:/usr/local/sbin/vaultwarden-db-backup` → `pct exec 109` `vaultwarden backup` (built-in CLI, VACUUM INTO) → `vw-data/kopie/db_<UTC>.sqlite3` (700/600 root), `integrity_check` + users ≥ 1, keep 7. A failure never stops vzdump.
- Offsite input (HOM-250): `zrzuty-baz` right after copies the newest `kopie/` file (< 3 h old, rechecked) + `attachments/`/`sends/` tar to `pve:/mnt/crucial/zrzuty/vaultwarden/` (host root 700/600), card [backup](../../../../okf/backup.md).
- Result line lands in the vzdump task log (PVE API `/nodes/pve/tasks/<UPID>/log`): `Vaultwarden: kopia kopie/db_…: integrity ok, …` or `BŁĄD: …`.
- `/admin` disabled (no `ADMIN_TOKEN`, no `config.json`), checked 2026-11-14. No SMTP, `INVITATIONS_ALLOWED` default (true): an org invite to a new address is auto-accepted and that address can register despite `SIGNUPS_ALLOWED=false`; the owner then confirms the member.
- Agent access (HOM-134, `.ai/platform/services/vaultwarden/kod/README.md`): sidecar publishes `127.0.0.1:8222` in CT 109 only (no LAN port); CT 103 tunnels via `ssh krytyczne` (`.ai/platform/services/vaultwarden/kod/sekret` default), CT 104 via a key limited to `permitopen="127.0.0.1:8222"` (`.ai/platform/services/vaultwarden/kod/tunel-ct104`, run on pve as root).
- Restore test on a copy passed 2026-11-14 (separate container on 127.0.0.1, 1 user, 478 ciphers). Master-password login is owner-only.

## Do
1. Restore / emergency steps: `.ai/platform/services/vaultwarden/kod/README.md` (Polish, owner-facing).
2. Change the copy: edit `.ai/platform/services/vaultwarden/kod/vaultwarden-db-backup`, run `python3 .ai/platform/services/vaultwarden/kod/test_vaultwarden_db_backup.py`; class C, after the owner's merge `ssh pve-op deploy vaultwarden` outside 01:00–05:00.

## Don't
- Never read, copy out or log `vw-data` files beyond a throwaway restore test that is deleted afterwards (`rsa_key.pem` signs sessions).
- Never enable `/admin` with a plain-text token; Argon2 hash only, removed after use.
- Never restart the stack in 01:55–05:00.

## Check
- `ssh krytyczne 'ls -ld /opt/vaultwarden/vw-data/kopie'` → mtime = last night.
- `ssh krytyczne 'docker ps --filter name=vaultwarden --format "{{.Names}} {{.Status}}"'` → healthy.

## Glossary
- **sejf**: the vault; also the Docker alias on network `sejf-zdrowie` used by probes.
- **kopie/**: nightly SQLite copies in `vw-data/kopie` (keep 7).
- **vault**: Tailscale node name of the sidecar.
