---
type: Module
description: Module immich-power-tools - the owner-only helper web app for bulk Immich work in CT 101 on :8001, context media of personal-data; no agent use, deployed automatically.
code_refs: [.ai/modules/immich-power-tools/kod/**]
docs: [.ai/infra/nodes/network/kod/README.md, .ai/infra/nodes/lenovo/kod/README.md, .ai/platform/engine/bramka/kod/README.md, .ai/platform/standards/updates/kod/README.md]
generated: {by: claude-code/homelab, at: 2026-12-25T14:42:52Z}
stale_after: "2027-03-04"
---
# Module: immich-power-tools

Tier 2 module of domain [personal-data](okf:domains/personal-data) (context `media`): a third-party web UI for bulk Immich work (people, albums, missing locations) that the owner uses in the browser; agents never use it. Host: CT 101 `docker` ([compute](okf:infra/compute/docker)). Computed facts: [generated.md](@/generated.md); agent: shared caretaker with [agent.yaml](@/agent/agent.yaml); events: [events.yaml](@/agent/events.yaml); deploy: [DEPLOY.md](@/deploy/DEPLOY.md). Sources in brackets.

## Facts
- Stack `immich-power-tools` in `/opt/immich-power-tools`: one service `power-tools` (container `immich_power_tools`, image `ghcr.io/immich-power-tools/immich-power-tools` v0.26.0 pinned by digest), port `8001` → `3000` on all CT addresses, `mem_limit` 512m (95 MB in use on 2026-11-24, HOM-542), state in the named volume `data` (`/app/data`). [`.ai/modules/immich-power-tools/kod/docker-compose.yml`]
- Coupling to the Immich stack: it joins the external Docker network `immich_default` and reads `/opt/immich/.env` (the Immich DB and path settings) plus its own `power-tools.env`. If the Immich compose project is renamed, the network name changes and Power Tools loses it. [compose `networks`, `env_file`; `.ai/infra/nodes/lenovo/kod/README.md` CT 101]
- Login: with the user's own Immich account in the browser, and at `https://lab.home:8001` Pocket ID first (`import sso admin`, HOM-2040). Checked live 2026-12-25 (v0.26.0): without a session cookie data routes answer 401/500, so no API key is in effect. Never set `IMMICH_API_KEY`: the app then serves every request without a session as that key's user. Some API routes need no session at all (`import-shared/*`, `albums/[id]/public-info`), so the SSO and the closed port are what guard them. [upstream `src/handlers/serverUtils/user.utils.ts` `getCurrentUser`; `.ai/infra/compute/lab/kod/Caddyfile`]
- Events: emits nothing we read; reads the Immich library and database (the proposed `media.photo.uploaded`); every change it makes lands in the Immich library. Who produces what: `wiring.yaml` of [the domain](okf:domains/personal-data). [`.ai/domains/personal-data/wiring.yaml`]
- Access: `https://lab.home:8001`; LAN `:8001` answers only `.24`, `.25`, `.26` (`porty-sso.service`, HOM-1940/HOM-2040; installed by the owner), so curl it through the gate `192.168.51.25:8217`; off home only through the Tailscale subnet route (tile field `tailscale: trasa`). [`.ai/infra/nodes/network/kod/README.md`; the start panel's services.yaml; `.ai/platform/engine/bramka/kod/Caddyfile` `:8217`]
- Secrets: `power-tools.env` (600) and `/opt/immich/.env` stay on the host, never in the manifest; `power-tools.env.example` lists no names (the host file was never read); whether it holds an Immich API key is open (HOM-970). Standard: [secrets](okf:platform/standards/secrets). [`.ai/modules/immich-power-tools/kod/manifest.json` description; `power-tools.env.example`]
- Backup: no bind mounts; the volume and `/opt/immich-power-tools` are in the nightly vzdump of CT 101. Standard: [backup](okf:platform/standards/backup). [`generated.md` Backup]
- Monitoring: Gatus „Immich Power Tools” on `:8001`; Homepage tile „Immich Power Tools” in group „Zdjęcia, filmy i muzyka” (missing from `generated.md`: port published on `0.0.0.0`, same cause as HOM-955); smoke = containers only. [Gatus config of the start panel; the start panel's services.yaml; `.ai/platform/services/smoke/kod/smoke.py`]
- Updates: Renovate merges non-major image updates and renowacja deploys them (`AUTO`), with smoke and rollback; see [DEPLOY.md](@/deploy/DEPLOY.md). [`renovate.json` automerge rule; `.ai/platform/services/smoke/kod/renowacja.py` `AUTO`]

## Glossary
- Power Tools: the third-party web UI on `:8001`, acting with the owner's own Immich browser session.

## Do
- Change the stack in `.ai/modules/immich-power-tools/kod/`, then deploy per [DEPLOY.md](@/deploy/DEPLOY.md).

## Don't
- Never use Power Tools as an agent API and never change the Immich library through it.
- Never read or print `power-tools.env` or `/opt/immich/.env`.

## Check
- `ssh docker "curl -s -o /dev/null -w '%{http_code}' http://192.168.51.12:8001/"` (200 = page served); `python3 .ai/platform/services/smoke/kod/smoke.py immich-power-tools`.
