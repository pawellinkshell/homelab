---
type: Module
description: Module wymiana - second FileBrowser Quantum in CT 101 for file exchange with friends, context media of personal-data; configured as the public instance behind Tailscale Funnel, sees only its own folder, files cleaned after 30 days, deployed automatically except data/config.yaml.
code_refs: [.ai/modules/wymiana/kod/**]
docs: [.ai/modules/wymiana/kod/README.md, .ai/infra/nodes/network/kod/README.md, .ai/infra/nodes/lenovo/kod/README.md, .ai/platform/standards/sso/card.md, .ai/platform/services/vaultwarden/kod/README.md, .ai/platform/standards/updates/kod/README.md]
generated: {by: claude-code/homelab, at: 2026-12-30T22:54:52Z}
stale_after: "2027-03-04"
---
# Module: wymiana

Tier 2 module of domain [personal-data](okf:domains/personal-data) (context `media`): exchange of files with friends through a browser link. Host: CT 101 `docker` ([compute](okf:infra/compute/docker)). Computed facts: [generated.md](@/generated.md); agent: shared caretaker with [agent.yaml](@/agent/agent.yaml); events: [events.yaml](@/agent/events.yaml); deploy: [DEPLOY.md](@/deploy/DEPLOY.md); procedures: [exchange-apply-config](@/skills/exchange-apply-config/SKILL.md), [exchange-node-login](@/skills/exchange-node-login/SKILL.md). Sources in brackets.

## Facts
- Stack `wymiana` in `/opt/wymiana`, three containers: `pliki` (`gtstef/filebrowser` on a `X.Y.Z-stable` tag, 256m), `sprzatanie` (`alpine`, no network, 64m) and the sidecar `tailscale` (node `wymiana`, userspace, 128m); images pinned by digest. `pliki` and `sprzatanie` run as `1000:1000` with `cap_drop: ALL` and `no-new-privileges`. [`.ai/modules/wymiana/kod/docker-compose.yml`]
- Public exposure: `ts-config/serve.json` serves `:443` to `pliki:80` with `AllowFunnel` on, and share links use `https://wymiana.tail5ef6d5.ts.net`; Funnel also needs the owner's tailnet policy for this node. Owner consent 2026-11-14 covers this instance only. Whether the node is logged in right now is not a repo fact. [`.ai/modules/wymiana/kod/ts-config/serve.json`; `.ai/modules/wymiana/kod/data/config.yaml` `externalUrl`; compose comments; README]
- Inside CT 101 the app listens on `127.0.0.1:8140` for tests; no LAN port. [compose `ports`]
- Sees only `/mnt/crucial/wymiana` (`/srv`, source `wymiana`), besides its own `./data` and cache `/mnt/crucial/cache/wymiana`. [compose `volumes`; config `server.sources`]
- Login: password only (min 16, no signup, passkey off), session 4 h. [`.ai/modules/wymiana/kod/data/config.yaml` `auth`]
- Sharing is the owner's action in the UI: a link with expiry and password, optionally a download limit or „allow create” so a friend can upload; the password goes by another channel. [README „Jak wysłać plik znajomemu”]
- `sprzatanie` once a day deletes files with `ctime` older than 30 days, then empty folders unchanged that long. [compose `command`]
- Secrets, names only: `/opt/wymiana/.env` (`TS_AUTHKEY`, used only while the node is logged out) and `/opt/wymiana/admin-password` (vault entry `Wymiana plików — admin`). Standard: [secrets](okf:platform/standards/secrets). [compose; `.env.example`; `.ai/platform/services/vaultwarden/kod/README.md`]
- Data: `/opt/wymiana/data` (`config.yaml` from the repo, which also sets the path of `database.sqlite`; without it the app starts on a new, empty database) and `/opt/wymiana/ts-state` (node identity). [compose; README „Kopia i aktualizacje”]
- Backup: `/opt/wymiana` in vzdump of CT 101; `/mnt/crucial/wymiana` and the cache have no nightly copy, on purpose for the temporary exchange files. Standard: [backup](okf:platform/standards/backup). [[generated.md](@/generated.md); README „Kopia i aktualizacje”; `.ai/okf/backup.md`]
- Monitoring: Homepage tile „Wymiana plików (FileBrowser)” in group „Pliki”, its status from the metrics exporter for `pliki` and `tailscale`; smoke `wymiana` checks container state only, and there is no browser test. [the start panel's services.yaml; `.ai/platform/services/smoke/kod/smoke.py`; `.ai/platform/services/smoke/kod/e2e.py` `BEZ_E2E`]
- Updates: Renovate merges non-major image bumps and renowacja deploys them with smoke and rollback (`AUTO`); majors stay with the owner. [`renovate.json`; `.ai/platform/services/smoke/kod/renowacja.py` `AUTO`; `.ai/platform/standards/updates/kod/README.md`]

## Glossary
- Funnel: the Tailscale feature that publishes a tailnet HTTPS name to the internet.
- Share: a FileBrowser link to one file or folder.

## Do
- Change the stack in `.ai/modules/wymiana/kod/`, then follow [DEPLOY.md](@/deploy/DEPLOY.md).

## Don't
- Never mount into the app anything but the exchange folder, its data and its cache; never turn on sign-up.
- Never publish a LAN port (invariant `no-lan-port`).
- Never change what Funnel exposes (`ts-config/serve.json`) without an owner-merged PR.

## Check
- `python3 .ai/platform/services/smoke/kod/smoke.py wymiana` (containers).
- From outside the tailnet: `curl -s -o /dev/null -w '%{http_code}' https://wymiana.tail5ef6d5.ts.net/health` gives `200`. [README „Tailscale i Funnel”]
