---
name: exchange-node-login
description: Logs the Tailscale sidecar `wymiana` of the file exchange back into the tailnet with a one-time tagged auth key the owner generates; run when https://wymiana.tail5ef6d5.ts.net stops working while the containers run, when the node shows as logged out or removed, or after ts-state was lost.
---

# Procedure: log in the node `wymiana`

Unit of work: the sidecar `tailscale` of the stack (`ts-state`, `ts-config/serve.json`) and `TS_AUTHKEY` in `/opt/wymiana/.env`. Module card: [card.md](@/card.md); secrets: [standard](okf:platform/standards/secrets).

## When
- The public address fails, or `ssh docker 'cd /opt/wymiana && docker compose exec tailscale tailscale serve status'` (CT 103) does not show `(Funnel on)`. [README „Tailscale i Funnel”]

## Steps
1. These are owner steps (Tailscale admin and a secret): park them as a „Dla właściciela” ask. [README „Tailscale i Funnel (właściciel)”]
2. Owner: in Access controls the tag `tag:wymiana` must exist and have the `funnel` node attribute, for this tag only. [README; `docs/service-addresses.md`]
3. Owner: Settings → Keys → Generate auth key, one-time, with tag `tag:wymiana`. If a stale machine `wymiana` is listed, remove it first so the new node keeps the name. [README; compose `hostname`]
4. Owner, in CT 101 (`pct enter 101` on `pve`):
   `cd /opt/wymiana && read -rs -p "Klucz Tailscale: " k && echo && sed -i "s|^TS_AUTHKEY=.*|TS_AUTHKEY=$k|" .env && unset k && docker compose up -d`
   The command replaces the existing `TS_AUTHKEY=` line. `TS_AUTH_ONCE=true`: the key is used only while the node is logged out, afterwards `ts-state` keeps the login; tagged nodes do not expire. [README; compose]
5. Never enable Funnel for another node or change `ts-config/serve.json` here. [[invariants.yaml](@/agent/invariants.yaml)]

## Check
- `serve status` shows `(Funnel on)` for `https://wymiana.tail5ef6d5.ts.net`.
- The public health check from the [card](@/card.md) gives `200`.
