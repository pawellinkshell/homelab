# Deploy of module `navidrome`

Deploy knowledge for the Navidrome stack. Code lives in `kod/` of this module (`.ai/modules/navidrome/kod/`, HOM-1116); this file only routes. Card: [navidrome](@/card.md); host: [CT 101](okf:infra/compute/docker).

- Pipeline: stack in pve-op `[apps]` with `manifest.json` (`"ct": "101"`): `docker-compose.yml`, `navidrome.toml` (a change restarts `navidrome`) and `ts-config/serve.json` (a change restarts `tailscale`). Preview `ssh pve-op app-diff navidrome`; install with smoke and rollback: `python3 scripts/smoke/wdroz.py navidrome`, or `ssh pve-op app-deploy navidrome` and then the smoke. [`.ai/modules/navidrome/kod/manifest.json`; `deploy/pve-op/policy.toml`; `.ai/okf/updates-deploy.md`]
- A `.ai/modules/navidrome/kod/` change is class B (stack in `scripts/agent/klasy.json` `stosy`): merge, then deploy and verify. [`scripts/agent/klasy.json`]
- Automatic: Renovate merges non-major image bumps and renowacja deploys them (`AUTO`); majors are the owner's. [`.ai/platform/services/smoke/kod/renowacja.py` `AUTO`; `docs/aktualizacje.md`]
- After a change of `navidrome.toml` the deploy is not enough: run a full scan ([library-rescan](@/skills/library-rescan/SKILL.md)). [`.ai/modules/navidrome/kod/README.md`]
- Not in the manifest, never touched by a deploy: `.env`, `admin-password`, `data/` and `ts-state/`. A change of `.env` therefore needs `docker compose up -d` in CT 101 ([lastfm-key](@/skills/lastfm-key/SKILL.md)). [`.ai/modules/navidrome/kod/manifest.json`; README „Last.fm (HOM-119)”]
- Host preconditions on a fresh CT: directory `/opt/navidrome` (created by the owner, owned by `claude`) with `data` and `ts-state`. The first install is the manual copy in README „Wdrożenie (CT 101, `ssh docker`)”. The README says the admin account was created through the API right after the start, because otherwise the first person on the LAN to open the page would become administrator: do the same on an empty `data`. [README „Wdrożenie”, „Pierwsze logowanie”]
- The deploy does not log the sidecar into the tailnet: on a fresh CT or a lost `ts-state` the owner does it once ([music-node-login](@/skills/music-node-login/SKILL.md)); the LAN address works without it. [README „Tailscale”; compose comment]
- Timing: `app-deploy` of one stack is allowed in CT 101 by day; never in the backup window 01:55–05:00. [`.ai/infra/compute/docker/card.md`; `docs/aktualizacje.md`]
- Check after deploy: `python3 scripts/smoke/smoke.py navidrome`; Gatus „Navidrome”. [`.ai/platform/services/smoke/kod/smoke.py`; Gatus config of the start panel]
