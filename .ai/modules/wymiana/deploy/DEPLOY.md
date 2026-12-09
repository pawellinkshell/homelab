# Deploy of module `wymiana`

Deploy knowledge for the file exchange stack. Code lives in `.ai/modules/wymiana/kod/` (moved from `deploy/wymiana/` in T8, D12); this file only routes. Card: [wymiana](@/card.md); host: [CT 101](okf:infra/compute/docker).

- Pipeline: stack in pve-op `[apps]` with `manifest.json` (`"ct": "101"`), which installs `docker-compose.yml` and `ts-config/serve.json` (a changed `serve.json` restarts `tailscale`). Preview `ssh pve-op app-diff wymiana`; install with smoke and rollback: `python3 scripts/smoke/wdroz.py wymiana`. [`.ai/modules/wymiana/kod/manifest.json`; `deploy/pve-op/policy.toml`; `.ai/okf/updates-deploy.md`]
- A `.ai/modules/wymiana/kod/` change is class B (stack in `scripts/agent/klasy.json` `stosy`), except `ts-config/**`, which the owner merges: it decides what is public. [`scripts/agent/klasy.json`; `scripts/agent/automerge` `runtime_file`]
- After any merge renowacja deploys the stack with `wdroz.py` (timer every 30 min): verify that result, and deploy by hand only if it did not. The smoke is container state only, so after a change also run the public health check from the card. [`deploy/smoke/renowacja.py` `SCALENIA`; `deploy/smoke/smoke.py`]
- `data/config.yaml` is not deployed by `app-deploy` (app data directory): after a merge copy it by hand ([exchange-apply-config](@/skills/exchange-apply-config/SKILL.md)). A green deploy says nothing about the config. [`.ai/modules/wymiana/kod/manifest.json`; README „Kopia i aktualizacje”]
- Not in the manifest, never touched by a deploy: `.env`, `data/`, `ts-state/` and `admin-password`. A change of `.env` needs `docker compose up -d` in CT 101 ([exchange-node-login](@/skills/exchange-node-login/SKILL.md)). [manifest `description`]
- Automatic: Renovate merges non-major image bumps and renowacja deploys them (`AUTO`); majors are the owner's. [`deploy/smoke/renowacja.py` `AUTO`; `renovate.json`; `docs/aktualizacje.md`]
- First install on a fresh CT: README „Wdrożenie od zera (agent)”: `mkdir-app`, folders and files, the `admin` account before the first start (so no start password lands in the logs), `filebrowser` and `sprzatanie` first, the sidecar after the owner steps. [`.ai/modules/wymiana/kod/README.md`]
- Timing: `app-deploy` of one stack is allowed in CT 101 by day; never in the backup window 01:55–05:00. A restart cuts running transfers. [`.ai/infra/compute/docker/card.md`; `docs/aktualizacje.md`]
- Rollback: `wdroz.py` rolls back on a failed smoke; by hand `ssh pve-op app-rollback wymiana`. [`deploy/smoke/wdroz.py`]
