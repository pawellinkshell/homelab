---
type: Policy
description: Where secrets live, the registry in docs/sekrety.md, the vault, and what agents may do with them.
domain: foundations
code_refs: [docs/sekrety.md, docs/sejf-agenci.md, docs/tozsamosc-agentow.md, docs/klucze-ssh-agenta.md, scripts/sejf/**, scripts/agent/sekret, scripts/agent/test_sekret.py, scripts/checks/check_secrets.py, scripts/checks/test_check_secrets.py]
docs: [docs/sekrety.md, docs/tozsamosc-agentow.md, docs/service-addresses.md]
generated: {by: claude-code/homelab, at: 2026-11-25T08:30:00Z}
stale_after: "2027-02-11"
---
# Secrets: registry, vault, agent rules

## Facts
- Values never go in the repo; paths and token names do (CLAUDE.md „Secrets”).
- Registry: `docs/sekrety.md` „Rejestr sekretów” lists every secret file and account: where it lives, purpose, rights, whether it belongs in the vault, the vault item name.
- `scripts/checks/check_secrets.py` runs on every change: each secret path in tracked files (stack `.env` and `<name>.env`, `admin-password`, `sekrety/…`, `~/.config/homelab/<name>`, claude-gate/pve-op/Caddy/PBS files under `/etc`) must appear in the registry. A directory counts when a file under it is listed. `~/` and `/home/claude/` are the same.
- `check_secrets.py` also holds `VALUE_RULES` / `secret_values()` (HOM-524): token-shaped values (GitHub, Linear, Anthropic, OpenAI, AWS, Slack, Telegram, Google, private key header, JWT, PVE token secret, URL password, `NAME_TOKEN=value` with letters+digits ≥16 chars). Hook `.claude/hooks/sekrety-wychodzace.py` uses them on outgoing text; see [clean-agent](policies/clean-agent.md). A new token format → add a rule and a test there.
- Vault: Vaultwarden in CT 109 (`/opt/vaultwarden`, HOM-370; https://vault.tail5ef6d5.ts.net). Organization „Homelab”, collections Infrastruktura / Usługi — konta / Tokeny i klucze API / Agenci; item name `<Usługa> — <konto lub rola>`; URI match = Host (all CT 101 apps share 192.168.51.12). Vault backup, restore, emergency kit: card [vaultwarden](../cezar/services/vaultwarden/card.md).
- Agent gate (HOM-233): app credentials live in CT 108 `/etc/bramka/bramka.env` (root 0600, no agent access since HOM-309; owner writes via `pct exec 108`); agent tools use just `~/.config/homelab/bramka-token`, one token per host (`BRAMKA_TOKEN_CT103`/`_CT104`, valid only from that host, HOM-592) (card [agent-gate](../cezar/services/bramka/card.md)). The old smoke tokens `smoke-immich`/`smoke-paperless` are gone: smoke reads through the gate.
- Agent vault access (HOM-134, `docs/sejf-agenci.md`): accounts `agent-ct103@sejf.home.arpa` / `agent-ct104@sejf.home.arpa`, org `Homelab`, role User, only collection `Agenci`, „Can view”. Keys: `~/.config/homelab/sejf-agent/{client_id,client_secret,haslo}` (dir 700, files 600). API reached only by SSH tunnel to CT 109 `127.0.0.1:8222` (CT 101 before HOM-370). Check: `scripts/sejf/sejf-dostep --tunel krytyczne` (counts only).
- Offsite copy (HOM-251): restic password `pve:/etc/kopia-poza-domem/haslo` must also exist printed outside the home (the vault is inside the backup); never in `Agenci`. Google Drive token `rclone.conf` next to it. Not matched by `check_secrets.py` (its `/etc` list is fixed), registered by hand.
- Internal app keys are generated in place at install (`openssl rand` inside the app CT, value never leaves the host; moving a stack moves `.env` with its data, HOM-370), e.g. `/opt/pocket-id/.env` `POCKET_ID_ENCRYPTION_KEY` (HOM-231): never rotate it (the DB becomes unreadable); vzdump keeps `.env` and `data/` together.
- OIDC client secrets (HOM-231): the owner creates the client in Pocket ID (agent has no admin API key) and writes ID + secret with `read -rs` into the stack `.env` (Pocket ID: CT 109); never in `Agenci`, one registry row per client.
- Agent identities (audit, `docs/tozsamosc-agentow.md`): table agent → account/token → rights → usage log. Finding: all CT 103 roles run as OS user `claude` and all Cezar runs as `dev` in CT 104, so tokens are shared per host, not per role; remediation issues are linked in the table. Cezar target tokens per profile: `.ai/cezar/tozsamosci.yaml` (HOM-595, card [cezar](cezar.md)). A new agent role or agent token: add its row there with the registry row. Linear (T3, HOM-589): every Linear API key is personal (acts as the owner); decision = one OAuth app „Agenci homelab” (`actor=app`, `read,write`, role via `createAsUser`), rollout HOM-623; claude.ai Linear connector stays read-only (images, attachments). GitHub in CT 103 (HOM-588): planned split read (`github-odczyt.env`, PR Read) / write (`gh/hosts.yml`) / merge (`github-automerge.env`, automerge only); all three are the agent's own access, so never in `Agenci` and not moved by `sekret`: the owner writes them in CT 103 with `read -rs`; GitHub has no merge-only right, so merge = write rights, separate only for revocation and audit. T1 stage 1 done (HOM-587): the `deploy/smoke` units see only an allow list of `~/.config/homelab/` files; stages 2–3 (nadzorca, `pr-powiadomienia`, `ct103-zadanie@`) are open. Registry has every Cezar CT 104 token (HOM-596): GitHub PAT `ct104-cezar`, `pve-diag` `pve-token`, OpenRouter `jev-ct104-agenci`. CT 103 `smart-home/withings-*` = separate Withings app `homelab-inwentarz`, not `homelab-zdrowie`.
- HA admin tokens (HOM-593): `HA_ADMIN_TOKEN` (CT 108 `bramka.env`, only the `ha-admin` container behind the :8206 allow-list, log `/var/log/bramka/ha-admin.log`) has a registry row with rotation steps. Speech-to-Phrase (CT 101 `/opt/glos/.env`, visible in `docker inspect`) cannot use a non-admin token: HA requires admin for `homeassistant/expose_entity/list`, `conversation/sentences/list`, `automation/config`, `script/config`; owner risk decision in HOM-619.
- OpenRouter Jev keys (HOM-594): four separate keys, $2/month each, same list in `docs/sekrety.md` and `docs/jev.md`: `jev-ct101-poczta` (CT 101 odsiew), `jev-pve-gate` (`pve:/etc/claude-gate/jev-key`), `jev-ct103-pomiary` (CT 103 `~/.config/homelab/openrouter-jev`, measurements + renowacja), `jev-ct104-agenci` (CT 104 `~dev/.config/homelab/openrouter-jev`, jev-gate). `GET https://openrouter.ai/api/v1/key` shows a key's limit and usage but a masked label, not its name; names are checked only in the owner's OpenRouter panel.
- Agent SSH keys (HOM-590, `docs/klucze-ssh-agenta.md`): CT 103 `~/.ssh/` has one key per lane for `pve` (2), `pve-ask`/`asus-ask` (3), `pve-op`; `docker` uses `id_ed25519_ct101`, `krytyczne` uses `id_ed25519_ct109` (both `from="192.168.51.15"`; CT 109 only `permitopen="127.0.0.1:8222"` for the vault tunnel; HOM-624, switched 2026-11-25); old shared `id_ed25519` (`claude@ct103-homelab-agent`) stays in both `authorized_keys` until 2026-11-26, then removed (HOM-635). `id_ed25519_ct101_op` (`docker-op`, forced `ct101-op`, no sudo; HOM-625) for timers; switch `~/.ssh/config` only at `:10`–`:18` (renowacja `:20/:50`, smoke and `wiedza-budowa` `:07/:37`).
- Never in `Agenci`: claude-gate password, SSH keys, PVE/PBS tokens, the agent's own vault key, GitHub/Claude/Tailscale credentials, owner logins.
- `bw` is never run directly (gates CT 104 + lane 2 hard rules, CT 103 managed settings) and is not installed.
- `scripts/agent/sekret` (HOM-228): pure-Python Bitwarden client (PBKDF2 only, no `bw`, no pip modules). `lista` (names), `pobierz <wpis> <plik> [--host docker] [--zmienna NAME] [--pole …]` (file 600 / one `.env` line, value over SSH stdin), `utworz <wpis> <plik>` (generates, stores in collection `Agenci — wygenerowane`, then writes). Never prints a value; refuses `-`, `/dev`, `/proc`; never overwrites without `--nadpisz`. CT 104 gate stops it with such targets and stops inline code loading it (`python3 -c`/`-`). Vaultwarden ≥1.35 rejects a new item (HTTP 422, HTML body) without `encryptedFor` = own user id (`/api/sync` `profile.id`); the agents need „Edytuj elementy” on `Agenci — wygenerowane`.
- `Agenci — wygenerowane`: the only collection where agents have „Edit items”; `sejf-dostep` allows exactly one writable collection. Owner ask to create it: HOM-228.

## Do
1. New secret file or token: add its full path to the registry in the same PR (gdzie leży, do czego, uprawnienia, do sejfu).
2. Owner creates the value: ask for a vault item in `Agenci` named per „Wpis w sejfie”, then `scripts/agent/sekret pobierz`. `read -rs` only for what may not go to `Agenci` (list above) or targets the script cannot reach (`pve:/etc`, CT 104). Never ask for a value in chat.
3. Agent-made password: `scripts/agent/sekret utworz` (stored in the vault, no owner step).
4. Name the vault item per the registry column „Wpis w sejfie”.
5. Run `python3 scripts/checks/check_secrets.py`.

## Don't
- Never `cat`, echo or log a secret file; check existence with `test -s` or `stat`.
- Never add a path to `IGNORED` to silence the check; add the registry row. `IGNORED` is only for kill-switch files and prose placeholders.
- Never put a secret in a Homepage config, Linear, a PR body or agent memory.

## Check
- `python3 scripts/checks/check_secrets.py` → „Rejestr sekretów OK”.
- `python3 scripts/checks/test_check_secrets.py`, `python3 scripts/agent/test_sekret.py`.
- `scripts/agent/sekret lista` → names only, exit 0.
