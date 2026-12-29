---
type: Policy
description: Platform standard for secrets - registry, vault, one token per service, what agents may and may not do with a secret.
domain: foundations
code_refs: [.ai/platform/services/vaultwarden/kod/README.md]
docs: [.ai/platform/services/vaultwarden/kod/README.md, .ai/platform/standards/secrets/README.md]
generated: {by: claude-code/homelab, at: 2026-12-26T23:25:13Z}
stale_after: "2027-03-04"
---
# Standard: secrets

Platform standard (tier 0, [platform](../../card.md)). Host paths, token lists and vault details stay in card [secrets](../../../okf/secrets.md); this card holds the rules. Sources in brackets.

## Facts
- Secret values never go to the repo, chat, Linear or logs; token names and file paths may. [`.ai/platform/services/vaultwarden/kod/README.md` „Zasady”; `CLAUDE.md` „Secrets”]
- On a host a secret lives in a file with mode `600` (or `640` for the service group), in the stack `.env` or in a `sekrety/` directory. [`.ai/platform/services/vaultwarden/kod/README.md` „Zasady”]
- Every service has its own token with the least rights (read-only where possible); one leak = one token to replace. [`.ai/platform/services/vaultwarden/kod/README.md` „Zasady”]
- The vault holds what cannot be recreated or what a person uses (logins, recovery codes, third-party keys); internal DB passwords generated at install stay only in `.env` and are covered by the nightly vzdump. [`.ai/platform/services/vaultwarden/kod/README.md` „Zasady”]
- Registry: `.ai/platform/services/vaultwarden/kod/README.md` „Rejestr sekretów” lists every secret file and account (where, purpose, rights, vault or not, vault item name). `.ai/platform/engine/checks/kod/check_secrets.py` fails when a secret path in tracked files is missing from it. [card secrets]
- `check_secrets.py` also holds token-shaped value rules, used by the outgoing-text hook `.claude/hooks/sekrety-wychodzace.py`; a new token format = a new rule and test there. It also fails on such a value in a line the change adds, and on a real value of a secret-named variable in `*.example` (HOM-691). [card secrets]
- Agent collection `Agenci` holds only secrets the agent must place on a host for a service; `Agenci — wygenerowane` is the only collection where agents may edit items (passwords the agent generates). [`.ai/platform/services/vaultwarden/kod/README.md` „Zasady”; `.ai/platform/services/vaultwarden/kod/README.md` „Co zostaje poza sejfem agentów”; card secrets]
- Never in `Agenci`: the claude-gate password, SSH keys, PVE/PBS tokens, the agent's own vault key, GitHub/Claude/Tailscale credentials, owner logins: they would widen the agent's own access. [`.ai/platform/services/vaultwarden/kod/README.md` „Co zostaje poza sejfem agentów”; card secrets]
- Internal app keys are generated in place at install and never leave the host; an encryption key such as an OIDC provider's must never be rotated. [card secrets]
- Agent identities (agent → account/token → rights → log) are tabled in `.ai/platform/standards/secrets/README.md`; a new agent role or token adds its row there and in the registry. [card secrets]

## Do
1. New secret file or token: add its full path to the registry in the same PR. [card secrets]
2. Owner creates the value in `Agenci` under the registry's vault item name; the agent moves it with `.ai/platform/services/vaultwarden/kod/sekret pobierz`. `read -rs` only for what may not go to `Agenci` or targets the script cannot reach. [`.ai/platform/services/vaultwarden/kod/README.md` „Zasady”; card secrets]
3. Agent-made password: `.ai/platform/services/vaultwarden/kod/sekret utworz`. [card secrets]
4. Run `python3 .ai/platform/engine/checks/kod/check_secrets.py`. [card secrets]

## Don't
- Never ask for a value in chat; never `cat`, echo or log a secret file (check with `test -s` or `stat`). [card secrets; `CLAUDE.md` „Secrets”]
- Never add a path to `IGNORED` to silence the check; add the registry row. [card secrets]
- Never run `bw` directly. [card secrets]

## Check
- `python3 .ai/platform/engine/checks/kod/check_secrets.py` → „Rejestr sekretów OK”.
- `.ai/platform/services/vaultwarden/kod/sekret lista` → names only, exit 0.
