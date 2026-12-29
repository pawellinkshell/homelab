---
type: Module
description: Platform service audit - generated audit pages of the homelab (C4 context, containers, schedule, use cases, gaps, deploy board) with a local Mermaid copy, served by Caddy in CT 107 at lab.home:3000/audyt/.
domain: foundations
code_refs: [.ai/platform/services/audit/kod/**]
docs: [.ai/platform/services/audit/kod/README.md, .ai/infra/compute/lab/kod/README.md]
generated: {by: claude-code/homelab, at: 2026-12-29T02:26:35Z}
stale_after: "2027-03-23"
---
# Service: audit

Shared platform service (tier 0, [platform](../../card.md)): static pages that describe the whole homelab, built from repo facts. It moved out of the module [homepage](okf:modules/homepage) (HOM-2007), which only links to it. The pages are served by [lab](../lab/agent/card.md) and it has no agent folder. Deploy: [DEPLOY.md](deploy/DEPLOY.md). Sources in brackets.

## Facts
- Address `https://lab.home:3000/audyt/<page>.html`, behind the login of the admin panel (`import sso admin`): Caddy in CT 107 serves `/etc/caddy/audit/`, every other path of `:3000` goes to Homepage. The direct Homepage port and the agents' preview gate do not have these pages. [`.ai/infra/compute/lab/kod/Caddyfile`]
- `build.py` writes every page in `kod/www/` from `audit.json`, `extra/*.json`, timers, manifests, the pve-op policy, Homepage tiles and the OKF index; `build.py --sprawdz` fails on a stale page, a leftover file or a wrong Mermaid copy. [`.ai/platform/services/audit/kod/build.py`]
- A new tile without an entry in the tile descriptions (`extra/homepage.json`) or a new timer without `timer_meta` (`audit.json`) stops the build. [`.ai/platform/services/audit/kod/tiles.py`; `.ai/platform/services/audit/kod/README.md`]
- Mermaid is a pinned copy in parts `www/lib/mermaid-1.js` … `mermaid-7.js` (pve-op takes files up to 1 MiB), checked by sha256; the browser loads nothing from outside. [`.ai/platform/services/audit/kod/mermaid.json`; `.ai/platform/services/audit/kod/mermaid.py`]
- On „Wdrożenia i klasa C” a smoke check named `NOP: …` (always SKIP) counts as no check: no green control, no rollback after smoke (HOM-2015). [`.ai/platform/services/audit/kod/deployments.py`]
- The same board has one row per code folder, so units that share a name are separate rows (`langfuse (infra/compute)`). A unit with a valid `deploy-exception.yaml` is in its own group: a missing check shows as justified with the reason, never green and never „brak” (HOM-2017). [`.ai/platform/services/audit/kod/deployments.py` `jednostki`, `wiersz_wyjatku`]
- `vzdump.json` is the repo copy of the nightly backup job of pve, compared by `vzdump.py`. [`.ai/platform/services/audit/kod/vzdump.py`]
- Old Polish page names redirect to the English ones until 2027-01-22. [`.ai/infra/compute/lab/kod/Caddyfile` `remove_after`]

## Do
- After a change of a card, tile, timer or manifest: run `python3 .ai/platform/services/audit/kod/build.py` and commit the pages; on a merge conflict regenerate, never hand-merge.
- A new page file goes into `kod/manifest.json` too (at most 40 files).

## Don't
- No CDN and no request to another host from a page.

## Check
- `python3 .ai/platform/services/audit/kod/build.py --sprawdz`
- `ssh pve-op deploy-diff audit`; `ssh pve-op status 107 caddy.service`
