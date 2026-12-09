---
type: Module
description: File exchange with friends (.ai/modules/wymiana/kod): second FileBrowser Quantum behind Tailscale Funnel, 30-day cleanup.
service: wymiana
domain: personal-data
code_refs: [.ai/modules/wymiana/kod/**, .ai/cezar/services/wymiana/events.yaml, .ai/cezar/services/wymiana/invariants.yaml, .ai/cezar/services/wymiana/agent.yaml]
docs: [.ai/modules/wymiana/kod/README.md, docs/udostepnianie-plikow.md]
generated: {by: claude-code/homelab, at: 2026-12-09T17:34:44Z}
stale_after: "2027-02-18"
---
# Wymiana (service card)

Moved: module [wymiana](okf:modules/wymiana) (HOM-867 T6.15) now holds the contract, events, agent and deploy; this folder stays until T7.

Context „Media” (`media`) of domain personal-data. Generated facts: `generated.md`; rules: `invariants.yaml`; events: `events.yaml`; agent: `agent.yaml`.

## Facts
- CT 101 `/opt/wymiana`; public only through Tailscale Funnel `https://wymiana.tail5ef6d5.ts.net` (owner consent 2026-11-14, this instance only); local `127.0.0.1:8140` for tests (invariant `no-lan-port`).
- Sees only `/mnt/crucial/wymiana` (`/srv`); cache `/mnt/crucial/cache/wymiana`; config `data/config.yaml` from the repo, sign-up off.
- Container `sprzatanie` deletes files older than 30 days once a day; empty folders go after 30 days without change.
- Funnel is enabled only by `ts-config/serve.json` (`AllowFunnel`); changing it changes what is public: owner-merged PR only.
- Manifest + pve-op `[apps]`, renowacja `AUTO` + Renovate automerge (HOM-459): renowacja deploys after a merge via `wdroz.py` (smoke: containers only, no e2e).
- No backup of `/mnt/crucial/wymiana` (`generated.md`): exchange files are short-lived copies by design; `/opt/wymiana` in vzdump CT 101.
- Emits no event we read: shares and uploads stay inside FileBrowser.

## Do
1. Change: PR, `ssh pve-op app-diff wymiana`, `app-deploy wymiana`, then open the public URL.

## Don't
- Never mount anything besides `/mnt/crucial/wymiana`; never publish a LAN port; never turn on sign-up.

## Check
- `curl -s -o /dev/null -w '%{http_code}' https://wymiana.tail5ef6d5.ts.net/` (200).

## Glossary
- **Funnel**: Tailscale feature that publishes a tailnet HTTPS name to the internet.
- **Share**: FileBrowser link with expiry and password; the owner sends the password by another channel.
