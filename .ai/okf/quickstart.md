---
type: Guide
title: Quickstart
description: Task → card map; open this first, then read only the cards your task touches.
domain: cross-cutting
code_refs: []
docs: [CLAUDE.md, .ai/okf-format.md]
generated: {by: claude-code/homelab, at: 2026-12-01T15:40:00Z}
stale_after: "2027-02-18"
---
# Quickstart: which card for which task

Every task: [agent-workflow](agent-workflow.md) (PR, CI, review loop, merge, handoff; links to [pr-review](pr-review.md), [handoff](handoff.md), [verifiability](verifiability.md)) and [token-economy](token-economy.md) (model, session length; links to [limit-guard](limit-guard.md), [ai-capacity](ai-capacity.md), [task-cost](task-cost.md), [agent-hooks](agent-hooks.md)).

| Task | Card |
|---|---|
| Run a command on `pve`, ASUS or a CT; deploy a stack | [host-access](host-access.md), service folder [pve-op](../cezar/services/pve-op/card.md) |
| New app or CT: tile, backup, updates | [homepage](../cezar/services/homepage/card.md), [backup](backup.md), [updates](updates.md) |
| Static IP, DNS name, port | [network-ip](network-ip.md) |
| HTTPS address `lab.home:<port>` | [lab-https](../cezar/services/lab/card.md) |
| Login, passkeys, OIDC, `import sso` | [sso](sso.md) |
| Remote access `*.ts.net` | [tailscale](tailscale.md) |
| Token, password, secret file | [secrets](secrets.md), [vaultwarden](../cezar/services/vaultwarden/card.md) |
| Agent reads a service API or page | [agent-gate](../cezar/services/bramka/card.md), [agent-browser](agent-browser.md) |
| Cezar workflow, pr-review run | [cezar](cezar.md), [cezar-workflows](cezar-workflows.md) |
| Jev command gate, agent-eval | [jev-gate](jev-gate.md), [agent-eval](agent-eval.md) |
| New PR dispatcher `merge-guard` (shadow mode) | [merge-guard](merge-guard.md) |
| Owner ask, owner inbox, PR notices, PR timer, factory metrics, hygiene scan, failure triage | [owner-loop](owner-loop.md), [owner-inbox](owner-inbox.md), [pr-watch](pr-watch.md), [pr-timer](pr-timer.md), [factory-metrics](factory-metrics.md), [hygiene-review](hygiene-review.md), [triage](triage.md) |
| See all cards as a graph, the „Wiedza” page | [wiedza](wiedza.md) |
| Metrics, health checks, Gatus | [monitoring](monitoring.md) |
| Nightly backup, restore, offsite | [backup](backup.md), [nas](nas.md), service folder [nightly-backup](../cezar/services/nightly-backup/card.md) |
| Image or OS update, Renovate PR | [updates](updates.md), deploy [updates-deploy](updates-deploy.md), smoke/drift [updates-checks](updates-checks.md), tools [updates-tools](updates-tools.md) |
| Mail archive, triage, mail reports | [mail](mail.md), triage [mail-odsiew](mail-odsiew.md), city break [mail-travel](mail-travel.md), cleanup [mail-cleanup](mail-cleanup.md), service folder [poczta](../cezar/services/poczta/card.md) |
| Documents, scans, Paperless | service folder [paperless](../cezar/services/paperless/card.md) |
| Money, bank sync, receipts, Spliit | [finance](finance.md), service folder [firefly](../cezar/services/firefly/card.md) |
| Photos | service folder [immich](../cezar/services/immich/card.md) |
| Films, music | [media](media.md), service folders [jellyfin](../cezar/services/jellyfin/card.md), [navidrome](../cezar/services/navidrome/card.md), [beets](../cezar/services/beets/card.md), [filebrowser](../cezar/services/filebrowser/card.md) |
| Health data | service folder [zdrowie](../cezar/services/zdrowie/card.md) |
| Home Assistant, hubs, voice | [smart-home](smart-home.md) (narrow cards: [matter](smart-home-matter.md), [lights](smart-home-lights.md), [appliances](smart-home-appliances.md), [inventory](smart-home-inventory.md), [voice](smart-home-voice.md), [questions](smart-home-questions.md)), service folder [glos](../cezar/services/glos/card.md) |

Domains and their cards: `.ai/okf/index.md` (navigation, not a card). Card format: [okf-format](../okf-format.md).
