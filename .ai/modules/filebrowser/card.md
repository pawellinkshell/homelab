---
type: Module
description: Module filebrowser - FileBrowser Quantum in CT 101 on :8090, context media of personal-data; browser uploads of films, music and documents into watched folders, password login (Pocket ID prepared, not deployed), deployed automatically except data/config.yaml.
code_refs: [.ai/modules/filebrowser/kod/**]
docs: [.ai/modules/filebrowser/kod/README.md, .ai/infra/nodes/network/kod/README.md, .ai/infra/nodes/lenovo/kod/README.md, .ai/platform/standards/sso/card.md, .ai/platform/services/vaultwarden/kod/README.md, .ai/platform/standards/updates/kod/README.md]
generated: {by: claude-code/homelab, at: 2027-01-01T01:06:40Z}
stale_after: "2027-03-04"
---
# Module: filebrowser

Tier 2 module of domain [personal-data](okf:domains/personal-data) (context `media`): the web upload door for the owner's files from a computer or iPhone. Host: CT 101 `docker` ([compute](okf:infra/compute/docker)). Computed facts: [generated.md](@/generated.md); agent: shared caretaker with [agent.yaml](@/agent/agent.yaml); events: [events.yaml](@/agent/events.yaml); deploy: [DEPLOY.md](@/deploy/DEPLOY.md); procedures: [apply-config](@/skills/apply-config/SKILL.md), [oidc-client](@/skills/oidc-client/SKILL.md). Sources in brackets.

## Facts
- Stack `filebrowser` in `/opt/filebrowser`: one container, image `gtstef/filebrowser` on a `X.Y.Z-stable` tag pinned by digest, runs as `1000:1000`, limit 256m. [`.ai/modules/filebrowser/kod/docker-compose.yml`]
- Access: `http://192.168.51.12:8090` (published on the CT 101 address only); `https://lab.home:8090` through Caddy in CT 107; off home `https://pliki.tail5ef6d5.ts.net`, a shared tailnet node (offer `web`). The stack has no sidecar and no Funnel. [compose `ports`; `.ai/infra/compute/lab/kod/Caddyfile`; [module.yaml](@/module.yaml) `provides`]
- Sources in the UI (all `defaultEnabled`): `media` (`/mnt/crucial/media`), `do-importu` (`dokumenty/consume`), `do-konwersji` and `do-druku` (same names under `/mnt/crucial/dokumenty`). New files get mode 664, folders 775. [compose `volumes`; `.ai/modules/filebrowser/kod/data/config.yaml`]
- What it needs from others (HOM-2144): the three document folders and the login address are `needs` in [module.yaml](@/module.yaml), bound in the root wiring; `app-deploy` installs them as the generated `docker-compose.override.yml`. `config.yaml` takes the login address from `${POTRZEBA_LOGIN_URL}`. [`.ai/domains/_spiecie/filebrowser/docker-compose.override.yml`]
- Uploads become events: films into `filmy/` (`media.film.uploaded`), music into `muzyka-do-importu/` (`media.track.uploaded`), documents into `do-importu` or `do-konwersji` (`scan.uploaded`; the files disappear once imported). `do-druku` holds sheets to print. [README; [events.yaml](@/agent/events.yaml)]
- Login: password (min 12, no signup) with the local `admin` as fallback. Pocket ID (OIDC) login is prepared in the repo, not deployed (HOM-319): CT 101 has no `.env` and its live `config.yaml` has no `oidc` block. In the repo config: callback only under `https://lab.home:8090` (`trustProxyHeaders`), group `filebrowser_admin` = admin, TLS verified with the homelab CA through `SSL_CERT_DIR`. Standard: [sso](okf:platform/standards/sso). [config; compose; README „Logowanie przez Pocket ID (HOM-231)”]
- Secrets, names only: `/opt/filebrowser/.env` (`FILEBROWSER_OIDC_CLIENT_ID`, `FILEBROWSER_OIDC_CLIENT_SECRET`, optional for the start) and `/opt/filebrowser/admin-password` (vault entry `File Browser — admin`). Standard: [secrets](okf:platform/standards/secrets). [compose `env_file`; `.env.example`; `.ai/platform/services/vaultwarden/kod/README.md`]
- Data: config and database in `/opt/filebrowser/data` (`config.yaml` from the repo, `database.sqlite`); previews and temporary files in `/mnt/crucial/cache/filebrowser`. [compose; README]
- Backup: `/opt/filebrowser` in vzdump of CT 101; `/mnt/crucial/media` in PBS `host/media-library-auto`; `/mnt/crucial/dokumenty` in PBS `host/documents-auto` and the offsite restic; the media folder is not an offsite source; the cache has no nightly copy. Standard: [backup](okf:platform/standards/backup). [`.ai/platform/services/nightly-backup/kod/immich-pbs-backup`; `.ai/platform/services/nightly-backup/kod/moduly.json` `offsite`; `.ai/platform/services/nightly-backup/kod/kopia-poza-domem` `RUNNER_SOURCES`; [generated.md](@/generated.md)]
- Monitoring: Gatus „FileBrowser Quantum” on `http://192.168.51.12:8090`; Homepage tile „FileBrowser Quantum” in group „Pliki”; smoke `filebrowser` checks the health path behind the gate; the browser test opens the start page through the gate (`:8216`). [Gatus config of the start panel; the start panel's services.yaml; `.ai/platform/services/smoke/kod/smoke.py`; `.ai/platform/services/smoke/kod/e2e.py`]
- Updates: Renovate merges non-major image bumps and renowacja deploys them with smoke and rollback (`AUTO`); majors stay with the owner. WUD follows only the stable tags. [`renovate.json`; `.ai/platform/services/smoke/kod/renowacja.py` `AUTO`; `.ai/platform/standards/updates/kod/README.md`; compose `labels`]

## Glossary
- Source: a mounted root shown in the UI.
- `pliki`: Tailscale node name under which the UI is reached off home.

## Do
- Change the stack in `.ai/modules/filebrowser/kod/`, then deploy per [DEPLOY.md](@/deploy/DEPLOY.md).

## Don't
- Never mount more than the media and document folders; never drop the password login.
- Never publish `:8090` on all addresses (invariant `lan-only-on-ct101`) and never put this instance behind Funnel.

## Check
- `python3 .ai/platform/services/smoke/kod/smoke.py filebrowser`.
