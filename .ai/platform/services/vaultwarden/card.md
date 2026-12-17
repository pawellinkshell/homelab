---
type: Module
description: Platform service Vaultwarden - the only password vault, in CT 109 behind a Tailscale sidecar; deployed by hand by the owner (deploy manual, no pve-op manifest).
domain: foundations
deploy: manual
code_refs: [.ai/platform/services/vaultwarden/kod/**, deploy/nightly-backup/vaultwarden-db-backup]
docs: [docs/sekrety.md, .ai/platform/services/vaultwarden/kod/README.md, .ai/platform/services/vaultwarden/kod/README.md, docs/aktualizacje.md]
generated: {by: claude-code/homelab, at: 2026-12-17T19:01:41Z}
stale_after: "2027-03-04"
---
# Service: Vaultwarden

Shared platform service (tier 0, [platform](../../card.md)): the vault named by the [secrets](../../standards/secrets/card.md) standard. Runs on [krytyczne](okf:infra/compute/krytyczne) (CT 109). Nightly copy, restore test and `/admin` state stay in agent folder [vaultwarden](agent/card.md). Deploy: [DEPLOY.md](deploy/DEPLOY.md). Sources in brackets.

## Facts
- **Deploy: manual.** No `.ai/platform/services/vaultwarden/kod/manifest.json`, not a pve-op `[apps]` stack and no renowacja run: the owner deploys compose changes by hand and rolls back from `.bak-pr<n>` (owner decision kept in HOM-417). [`deploy/pve-op/policy.toml` comment above `stacks`; `docs/aktualizacje.md` „Faza 4”]
- Stack in CT 109 `/opt/vaultwarden`: `vaultwarden/server` sharing the network of a Tailscale sidecar `vault` (Serve → `https://vault.tail5ef6d5.ts.net`); tailnet only, no LAN port. [`.ai/platform/services/vaultwarden/kod/docker-compose.yml`]
- One user (the owner), `SIGNUPS_ALLOWED=false`; master-password login is owner-only. [`.ai/platform/services/vaultwarden/kod/docker-compose.yml`; agent folder vaultwarden]
- Agent access: the sidecar publishes `127.0.0.1:8222` inside CT 109 only; agents reach it through an SSH tunnel (CT 103 via `ssh krytyczne`, CT 104 via a key limited to `permitopen="127.0.0.1:8222"`). [`.ai/platform/services/vaultwarden/kod/docker-compose.yml`; `.ai/platform/services/vaultwarden/kod/tunel-ct104`; `.ai/platform/services/vaultwarden/kod/README.md`]
- Health probe: the sidecar joins the external Docker network `sejf-zdrowie` (alias `sejf`, created by stack `homepage`), so Gatus and the tile probe `http://sejf/alive` without a LAN port. [`.ai/platform/services/vaultwarden/kod/docker-compose.yml`; `.ai/modules/homepage/kod/docker-compose.yml`]
- Data `vw-data/` (SQLite, attachments, `rsa_key.pem`) is root-owned on the CT 109 disk, so in the nightly vzdump; plus a nightly checked DB copy (vzdump hook, keep 7) that `zrzuty-baz` takes offsite, card [backup](../../../okf/backup.md). [`deploy/nightly-backup/vaultwarden-db-backup`; agent folder vaultwarden; card backup]

## Do
- Change of the stack: only as described in [DEPLOY.md](deploy/DEPLOY.md). Restore or emergency: `.ai/platform/services/vaultwarden/kod/README.md` (owner-facing).

## Don't
- Never read, copy out or log `vw-data` files (`rsa_key.pem` signs sessions). [agent folder vaultwarden]
- Never add a manifest or the stack to `[apps]` without a new owner decision. [`deploy/pve-op/policy.toml`]
- Never restart the stack in 01:55–05:00. [agent folder vaultwarden]

## Check
- `ssh krytyczne 'docker ps --filter name=vaultwarden --format "{{.Names}} {{.Status}}"'` → healthy; Homepage tile (probe `http://sejf/alive`) green.
