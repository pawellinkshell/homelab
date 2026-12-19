# Deploy of module `tailnet`

Deploy knowledge for the shared tailnet nodes. Code lives in `kod/` of this module (`.ai/modules/tailnet/kod/`, HOM-1116); this file only routes. Card: [tailnet](@/card.md).

- Pipeline: stack in pve-op `[apps]` with `manifest.json` (`"ct": "101"`): `docker-compose.yml` plus one `ts-config/<node>/serve.json` per node, each with `restart: [<node>]`, so a changed `serve.json` restarts only its node. Install: `ssh pve-op app-deploy tailnet`; with smoke and rollback: `python3 .ai/platform/services/smoke/kod/wdroz.py tailnet`. [`.ai/modules/tailnet/kod/manifest.json`; `.ai/modules/tailnet/kod/README.md` table; `.ai/platform/services/pve-op/kod/policy.toml` `[apps]`]
- After a merge renowacja deploys it like the automatic stacks (set `SCALENIA`); it is outside `AUTO` only because the owner merges its Renovate PRs (image `tailscale/tailscale`, Renovate + WUD). [`.ai/platform/services/smoke/kod/renowacja.py` `SCALENIA`; `.ai/platform/standards/updates/kod/README.md` „Faza 4”]
- Not in the manifest, never touched by a deploy: `.env` (`TS_AUTHKEY`) and `ts-state/`. [`.ai/modules/tailnet/kod/manifest.json` description]
- A new node needs a login: the owner generates a reusable key with tag `tag:usluga` (1 day) and writes it into `/opt/tailnet/.env` with `read -rs`; the agent then runs `app-deploy`. Park this as a „Dla właściciela” ask; never ask for the key in chat. [`.ai/modules/tailnet/kod/README.md` „Logowanie węzłów”; card [tailscale](../../../okf/tailscale.md)]
- Check after deploy: `python3 .ai/platform/services/smoke/kod/smoke.py tailnet`; `docker compose exec <node> tailscale serve status` in `/opt/tailnet` shows `(tailnet only)` and the target. [card tailscale „Check”]
