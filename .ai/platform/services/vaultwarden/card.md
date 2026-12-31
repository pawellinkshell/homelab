---
type: Module
description: Platform service Vaultwarden - the only password vault, in CT 109 behind a Tailscale sidecar; stack deployed by hand by the owner (deploy manual); pve-op component `vaultwarden` installs only the database copy script on pve.
domain: foundations
deploy: manual
code_refs: [.ai/platform/services/vaultwarden/kod/**]
docs: [.ai/platform/services/vaultwarden/kod/README.md, .ai/platform/standards/updates/kod/README.md]
generated: {by: claude-code/homelab, at: 2026-12-31T13:25:00Z}
stale_after: "2027-03-04"
---
# Service: Vaultwarden

Shared platform service (tier 0, [platform](../../card.md)): the vault named by the [secrets](../../standards/secrets/card.md) standard. Runs on [krytyczne](okf:infra/compute/krytyczne) (CT 109). Nightly copy, restore test and `/admin` state stay in agent folder [vaultwarden](agent/card.md). Deploy: [DEPLOY.md](deploy/DEPLOY.md). Sources in brackets.

## Facts
- **Deploy: manual.** The stack is not in pve-op `[apps]` and renowacja never deploys it (`module.yaml` mode `manual`): the owner deploys compose changes by hand and rolls back from `.bak-pr<n>` (owner decision kept in HOM-417). [`.ai/platform/services/pve-op/kod/policy.toml` comment above `stacks`; `.ai/platform/services/smoke/kod/README.md` „Faza 4”]
- pve-op component `vaultwarden` (HOM-1710): target `pve`, one file `/usr/local/sbin/vaultwarden-db-backup`; `ssh pve-op deploy vaultwarden` outside 01:00–05:00. It never touches CT 109. [`.ai/platform/services/vaultwarden/kod/manifest.json`; `.ai/platform/services/pve-op/kod/policy.toml`]
- Stack in CT 109 `/opt/vaultwarden`: `vaultwarden/server` sharing the network of a Tailscale sidecar `vault` (Serve → `https://vault.tail5ef6d5.ts.net`); tailnet only, no LAN port. [`.ai/platform/services/vaultwarden/kod/docker-compose.yml`]
- One user (the owner), `SIGNUPS_ALLOWED=false`; master-password login is owner-only. [`.ai/platform/services/vaultwarden/kod/docker-compose.yml`; agent folder vaultwarden]
- Agent access: the sidecar publishes `127.0.0.1:8222` inside CT 109 only; agents reach it through an SSH tunnel (CT 103 via `ssh krytyczne`, CT 104 via a key limited to `permitopen="127.0.0.1:8222"`). [`.ai/platform/services/vaultwarden/kod/docker-compose.yml`; `.ai/platform/services/vaultwarden/kod/tunel-ct104`; `.ai/platform/services/vaultwarden/kod/README.md`]
- Agent login (`sejf-dostep`, shared by `sekret` and `tokeny-claude`) must send `Bitwarden-Client-Version`: Vaultwarden 1.38.0+ answers `version_header_missing` without it. The value stays below 2026.10.1 because `sekret` reads only V1 encryption (HOM-2084). [`.ai/platform/services/vaultwarden/kod/sejf-dostep`]
- `tokeny-claude` (HOM-1964): job `ct103-zadanie@tokeny-claude` (CT 103, :14/:44) carries the Claude subscription tokens from the vault to the Paperless, odsiew and pytania services in CT 101; facts in card [secrets](../../../okf/secrets.md). Which services: the offers bound to the need `claude-tokens` (`format` = vault item, `path` = token folder, name = container); a new one also needs its row in `test_tokeny_claude.py`. [`.ai/domains/_spiecie/vaultwarden/katalog.json`; `.ai/platform/services/vaultwarden/kod/tokeny-claude`]
- Health probe: the need `sonda-zdrowia` (kind `network`, alias `sejf`, HOM-2176) puts the sidecar on the external Docker network `sejf-zdrowie`, so Gatus and the tile probe `http://sejf/alive` without a LAN port. The network comes only from `docker-compose.override.yml`, a second file next to `docker-compose.yml` in `/opt/vaultwarden`: without it the vault works and the probe fails. [`module.yaml`; `.ai/domains/wiring.yaml`; `.ai/domains/_spiecie/vaultwarden/docker-compose.override.yml`]
- Data `vw-data/` (SQLite, attachments, `rsa_key.pem`) is root-owned on the CT 109 disk, so in the nightly vzdump; plus a nightly checked DB copy (vzdump hook, keep 7) that `zrzuty-baz` takes offsite, card [backup](../../../okf/backup.md). [`.ai/platform/services/vaultwarden/kod/vaultwarden-db-backup`; agent folder vaultwarden; card backup]

## Do
- Change of the stack: only as described in [DEPLOY.md](deploy/DEPLOY.md). Restore or emergency: `.ai/platform/services/vaultwarden/kod/README.md` (owner-facing).

## Don't
- Never read, copy out or log `vw-data` files (`rsa_key.pem` signs sessions). [agent folder vaultwarden]
- Never add the stack to `[apps]` or a file other than `vaultwarden-db-backup` to `manifest.json` without a new owner decision (HOM-1710 allowed that one script); `kod/` is class C. [`.ai/platform/services/pve-op/kod/policy.toml`]
- Never restart the stack in 01:55–05:00. [agent folder vaultwarden]

## Check
- `ssh krytyczne 'docker ps --filter name=vaultwarden --format "{{.Names}} {{.Status}}"'` → healthy; Homepage tile (probe `http://sejf/alive`) green.
