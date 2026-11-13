---
type: Policy
description: Where secrets live, the registry in docs/sekrety.md, the vault, and what agents may do with them.
code_refs: [docs/sekrety.md, scripts/checks/check_secrets.py, scripts/checks/test_check_secrets.py]
docs: [docs/sekrety.md, docs/service-addresses.md]
updated: 2026-11-14 (HOM-247, HOM-227, HOM-233, HOM-235)
stale_after: 2027-02-11T00:00:00Z
---
# Secrets: registry, vault, agent rules

## Facts
- Values never go in the repo; paths and token names do (CLAUDE.md „Secrets”).
- Registry: `docs/sekrety.md` „Rejestr sekretów” lists every secret file and account: where it lives, purpose, rights, whether it belongs in the vault, the vault item name.
- `scripts/checks/check_secrets.py` runs on every change: each secret path in tracked files (stack `.env` and `<name>.env`, `admin-password`, `sekrety/…`, `~/.config/homelab/<name>`, claude-gate/pve-op/Caddy/PBS files under `/etc`) must appear in the registry. A directory counts when a file under it is listed. `~/` and `/home/claude/` are the same.
- Vault: Vaultwarden in CT 101 (`/opt/vaultwarden`, https://vault.tail5ef6d5.ts.net). Organization „Homelab”, collections Infrastruktura / Usługi — konta / Tokeny i klucze API / Agenci; item name `<Usługa> — <konto lub rola>`; URI match = Host (all CT 101 apps share 192.168.51.12). Vault backup, restore, emergency kit: card `vaultwarden`.
- Agent gate (HOM-233): app credentials live in CT 101 `/opt/bramka/.env`; agent tools use just `~/.config/homelab/bramka-token`, but `ssh docker` can still read the `.env` (isolation HOM-247, card `agent-gate`). The old smoke tokens `smoke-immich`/`smoke-paperless` are gone: smoke reads through the gate.
- Agents have no vault account yet (HOM-134); `scripts/agent/sekret` is planned (HOM-228).

## Do
1. New secret file or token: add its full path to the registry in the same PR (gdzie leży, do czego, uprawnienia, do sejfu).
2. Owner creates the value: give `read -rs` commands that write the file (mode 600); never ask for a value in chat.
3. Name the vault item per the registry column „Wpis w sejfie”.
4. Run `python3 scripts/checks/check_secrets.py`.

## Don't
- Never `cat`, echo or log a secret file; check existence with `test -s` or `stat`.
- Never add a path to `IGNORED` to silence the check; add the registry row. `IGNORED` is only for kill-switch files and prose placeholders.
- Never put a secret in a Homepage config, Linear, a PR body or agent memory.

## Check
- `python3 scripts/checks/check_secrets.py` → „Rejestr sekretów OK”.
- `python3 scripts/checks/test_check_secrets.py`.
