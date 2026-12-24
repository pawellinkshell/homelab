---
name: service-account
description: Creates or repairs a token-only Paperless service account from a fixed profile (ha, mcp, bramka, dopasowanie, terminy) with konto-podgladu.py, resets its permissions, grants view on documents of other owners and writes a new API token straight to a file; run when a reader of Paperless gets 401/403, a token must be rotated, or an account's permissions drifted.
---

# Procedure: service accounts and tokens

Unit of work: `.ai/modules/paperless/kod/konto-podgladu.py` (env `KONTO` picks the profile). Module card: [card.md](@/card.md); host: [CT 101](okf:infra/compute/docker). Commands run in CT 101 in `/opt/paperless`.

## When
- A reader gets 403 on documents it should see, or 401 with a revoked token; a token must be rotated; someone added a permission by hand. [`.ai/modules/paperless/kod/konto-podgladu.py` header]

## Steps
1. Profiles: `ha` (counters: view document, tag, correspondent, type), `mcp` and `bramka` (all `view_*`), `dopasowanie` (view document, custom field, tag + `change_document`), `terminy` (deadline sidecar: view + `change_document`, `add_correspondent`, `add_note`). No other profile exists; the Homepage account `homepage` is made elsewhere. [`konto-podgladu.py` `PROFILES`; README „Kafelek Homepage”, „Terminy z dokumentów”]
2. Run: `docker compose exec -T -e KONTO=<profile> webserver python3 manage.py shell < konto-podgladu.py`. It creates the user without a password, drops superuser/staff, resets permissions to the profile, grants view on every document owned by another account and creates the view workflow if missing. A permission added in the UI disappears. [script]
3. New token, value never on screen: `umask 077`, then `docker compose exec -T webserver python3 manage.py drf_create_token <account> | grep -o '[0-9a-f]\{40\}' > <file>`. Files: `sekrety/ha/token`, `sekrety/terminy/token`, `sekrety/mcp/env` (as `PAPERLESS_MCP_API_TOKEN=…`), the gate per `.ai/platform/engine/bramka/kod/README.md` „Wdrożenie”; the `dopasowanie` token belongs to the side that emits `finance.transaction.matched` (domain `wiring.yaml`), so hand the file path to that stack's owner step. [README „Home Assistant”, „Serwer MCP”; `.ai/modules/paperless/kod/manifest.json` description]
4. MCP client tokens are separate: add a line to `sekrety/mcp/tokens.toml` and `docker compose restart mcp`; remove the line to revoke. [README „Serwer MCP”]
5. Never add `change_*`, `add_*` or `delete_*` to `mcp` or `bramka`, or write tools to `PAPERLESS_MCP_TOOLS_ALLOW`, without an owner decision (invariant `mcp-read-only`, [invariants.yaml](@/agent/invariants.yaml)).

## Check
- Last line `perms [...]` equals the profile; for `mcp`: `python3 .ai/platform/services/smoke/kod/smoke.py paperless` (MCP and „MCP bez tokenu” rows).
- Never print token files or `tokens.toml`.
