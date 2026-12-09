---
name: movies-node-login
description: Logs the Tailscale sidecar `movies` of Jellyfin back into the tailnet with a one-time auth key the owner generates; run when https://movies.tail5ef6d5.ts.net stops working while the LAN address answers, when the node shows as logged out or removed, or after ts-state was lost.
---

# Procedure: log in the node `movies`

Unit of work: the sidecar `tailscale` of the stack (`ts-state`, `ts-config/serve.json`) and `TS_AUTHKEY` in `/opt/jellyfin/.env`. Module card: [card.md](@/card.md); secrets: [standard](okf:platform/standards/secrets).

## When
- Off-home access fails while `http://192.168.51.12:8096` works (Jellyfin has its own network, so the LAN does not depend on the node). [compose comment; `.ai/modules/jellyfin/kod/README.md` „Tailscale”]

## Steps
1. These are owner steps (Tailscale admin and a secret): park them as a „Dla właściciela” ask. Logging in through the link in the container logs does not work (`tailscale up` waits 60 s, then the container restarts with a new link). [README „Tailscale”]
2. Owner: Settings → Keys → Generate auth key, not „Reusable”, valid 1 day; in Machines remove a stale node `movies`, otherwise the new one is named `movies-1`. [README „Logowanie węzła”]
3. Owner, in CT 101 (`pct enter 101` on `pve`):
   `cd /opt/jellyfin && read -rs -p "Klucz Tailscale: " k && printf 'TS_AUTHKEY=%s\n' "$k" > .env && unset k && chmod 600 .env && chown claude:claude .env && docker compose up -d`
   `.env` holds only this key, so overwriting it is safe. [README; `.ai/modules/jellyfin/kod/.env.example`]
4. Owner: in Machines on `movies` choose „Disable key expiry”. `TS_AUTH_ONCE=true`: the key is used only while the node is logged out, afterwards `ts-state` keeps the login. [README; compose]

## Check
- `https://movies.tail5ef6d5.ts.net` opens from a tailnet device; `ssh pve-op diag 101 docker` shows the sidecar running.
