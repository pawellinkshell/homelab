---
type: Module
description: CT 106 `nas` (192.168.51.23): Samba on the 750 GB HDD /mnt/szybki; shares wspolne, prywatne-pawel, prywatne-wiktoria.
code_refs: [.ai/infra/compute/nas/kod/**, .ai/platform/services/nas/agent/events.yaml, .ai/platform/services/nas/agent/invariants.yaml, .ai/platform/services/nas/agent/agent.yaml]
docs: [.ai/infra/compute/nas/kod/README.md, docs/szybki-dysk-sieciowy.md]
generated: {by: claude-code/homelab, at: 2026-12-16T13:55:00Z}
stale_after: "2027-02-22"
---
# CT 106 `nas` (Samba network disk) (host agent card)
Infra compute card (tier 0): [infra/compute/nas](../../../../infra/compute/nas/card.md).

Narrow host agent (HOM-516). Rules: `invariants.yaml`; events: `events.yaml`; agent: `agent.yaml`. Services on this host keep their own folders.

## Facts
- Unprivileged Debian 13 CT, `nas.home`; disk ext4 label `szybki` on pve `/mnt/szybki` → `mp0` `/srv/szybki` (`backup=0`).
- SMB3 with signing, no guest, no NetBIOS, port 445 only from the LAN; Apple `fruit` extensions.
- Accounts `pawel`, `wiktoria`: Samba only, passwords only in the vault.
- Backup: CT system in vzdump; data `host/nas-auto` in `immich-pbs-backup`.
- Details and disk rules: card [nas](../../../../okf/nas.md). pve-op: apt-upgrade only.

## Do
1. Share or account changes: a PR to `.ai/infra/compute/nas/kod/` and an owner lane-3 step (`utworz-ct.sh` only once).

## Don't
- Never read users' private shares.
- Never set or print Samba passwords.

## Check
- `python3 .ai/infra/compute/nas/kod/test_nas.py`; `smbclient -L //nas.home -N` shows no guest access.

## Glossary
- udział: a Samba share.
- szybki: the 750 GB HDD label.
