# OKF cards

Format: [okf-format.md](../okf-format.md) (OKF v0.3, bundle root `.ai/`, see [.ai/index.md](../index.md)). Start with [quickstart](quickstart.md) (task → card), then read only the cards the task touches.

Sections follow the 7 domains of the event storming (`.ai/cezar/domains/`, HOM-439); every card's `domain` key names its section. Service folders (`.ai/cezar/services/<service>/`, HOM-380) hold `card.md`, and `generated.md` with facts computed from `deploy/<service>/`.

## Cross-cutting

* [quickstart](quickstart.md) - task → card map; open first

## Fabryka agentów (`agent-factory`)

* [agent-workflow](agent-workflow.md) - any change: PR, CI, review loop (max 5 runs), merge, handoff; core path only
* [pr-review](pr-review.md) - pr-review runs, limit, resume, PR labels, automerge classes A/B/C
* [merge-guard](merge-guard.md) - PR dispatcher (target after K7): classes A, B, C live, the one switch SHADOW_MODE=all, gates, stage flow, four states, limit pause, required `merge-guard` status and checklist, merge-guard.service (HOM-811, HOM-855)
* [merge-guard-executor](merge-guard-executor.md) - merge-guard executor: etap2/review/eval starts, exit codes, executor.json keys, watchdog, API errors, automerge of A/B, class B deploy via renowacja, session automerge stepping back
* [merge-guard-panel](merge-guard-panel.md) - merge-guard panel :8090: /api/status (mode ACTIVE or SHADOW_MODE=all, queue, upcoming, merges and deploys), account and usage
* [handoff](handoff.md) - handoff flags and exit codes, preamble, issue state, bounded context, prompt body
* [verifiability](verifiability.md) - verifiability matrix (checks per change type), affected-paths, executability matrix (macierz)
* [event-ledger](event-ledger.md) - ledger `zdarzenie`: events, writers, readers, ids, restart point
* [event-names](event-names.md) - ledger type names: old UPPER_CASE → `<context>.<noun>.<past verb>`
* [event-hosts](event-hosts.md) - host events: deploys, backup nights, Cezar runs, restore tests
* [owner-loop](owner-loop.md) - nadzorca pace brake and owner answers; hub for the owner-side cards below
* [owner-inbox](owner-inbox.md) - owner to-do session „Właściciel · do zrobienia”, owner-inbox commands, ct103-owner-inbox timer
* [pr-watch](pr-watch.md) - session hook: heartbeat, merge/conflict/red-CI notes, handoff of abandoned conflicting PRs
* [pr-timer](pr-timer.md) - pr-powiadomienia: conflict auto-merge, iPhone notices, red CI loop, draft → ready, collect of review verdicts, owner merges (starts no review)
* [factory-metrics](factory-metrics.md) - weekly factory metrics (zdarzenie metryki), P-HOM-16 status update
* [hygiene-review](hygiene-review.md) - periodic hygiene scan (higiena: daily timer, due after 7 days or 10 merged PRs), one Linear issue from confirmed candidates
* [triage](triage.md) - failure triage (twice daily once its timer lands, HOM-690): digest of Gatus/PVE/Orca/CI signals, ranked root causes with evidence, Linear per Obszar after the owner's gate
* [agent-memory](agent-memory.md) - decisions and policies as cards, okf CLI and MCP, distill-session
* [token-economy](token-economy.md) - model/effort choice, long sessions, breaks, cache; core rules only
* [limit-guard](limit-guard.md) - cache guard, 5-hour limit guard, weekly limit forecast (exit 9), progress file
* [ai-capacity](ai-capacity.md) - nadzorca supervisor, pace (pojemnosc tempo), resource brake, budget per issue, handoff-par
* [task-cost](task-cost.md) - cost per task (task-cost tasks.json, top 5), handoff-cost, where numbers come from
* [agent-hooks](agent-hooks.md) - session hooks (claude ps guard, PATH, work cursor), plugins and skills, OKF MCP
* [langfuse](langfuse.md) - Langfuse CT 110: LLM agent traces, langfuse-import of CT 103 sessions, tags HOM-xx
* [cezar](cezar.md) - CT 104, cezar-api, archive, repo sync, context node, CT 104 tokens
* [cezar-workflows](cezar-workflows.md) - workflow files, v1 vs version 2 graphs, homelab-pr path, engine 0.20.0 capabilities
* [orca](orca.md) - Orca workflow engine (scripts/orca/przebieg), run registry, graph shape, local fallback; successor of Cezar (HOM-654)
* [jev-gate](jev-gate.md) - Jev command gate in Cezar runs, .claude/ and git disk reads, Jev measurements
* [agent-eval](agent-eval.md) - agent-eval and agent-eval-rfc runs, gates.json check, task-cost comment
* [agent-browser](agent-browser.md) - look at a service page as an agent: Playwright MCP behind the gate, snapshot not screenshots, e2e.py
* [wiedza](wiedza.md) - the OKF cards as a graph and reader on lab.home:8175: generator, CT 103 build, stack `wiedza`
* [claude-code](../cezar/services/claude-code/card.md) - host folder: CT 103 agent host, managed settings, usage timer (HOM-516)
* [cezar](../cezar/services/cezar/card.md) - host folder: CT 104 Cezar panel, deploy cezar, timers
* [gh-runner](../cezar/services/gh-runner/card.md) - host folder: CT 105 Actions runner, firewall, restart unit
* [langfuse agent](../cezar/services/langfuse/card.md) - service folder: CT 110 Langfuse agent, write paths, deploy steps

## Platforma (`platform`)

* [host-access](host-access.md) - anything on `pve`, ASUS, CT 101/103/104: pve-op, toggle, limits
* [pve-op](../cezar/services/pve-op/card.md) - service folder: deploy and host-operation events, rules
* [homepage](../cezar/services/homepage/card.md) - service folder: dashboard stack, tile rules, secrets, app-deploy homepage
* [homepage-layout](homepage-layout.md) - panel pages (tabs), mobile bar, tile addresses, panel Dom, audit pages, look
* [homepage-hoststats](homepage-hoststats.md) - hoststats API behind tiles: updates, ASUS, PBS, dumps, to-do, deadlines, CT 101 disk/memory
* [homepage-monitoring](homepage-monitoring.md) - smoke/drift tiles, Glances and 24 h/7 d charts, Beszel, Gatus, tailnet probes
* [metryki](../cezar/services/metryki/card.md) - service folder: CT 101 exporter :8180, state mirror :8185, WUD :8190, beszel-agent
* [glances](../cezar/services/glances/card.md) - service folder: Glances REST API on pve and pbs for host tiles and live charts
* [homepage (moved)](homepage.md) - moved: now the service folder homepage
* [agent-gate (moved)](agent-gate.md) - moved: now the service folder bramka
* [krytyczne](../cezar/services/krytyczne/card.md) - service folder: CT 109 Docker host for panel, login, vault, WUD
* [straznik-lacza](../cezar/services/straznik-lacza/card.md) - service folder: router ping guard and USB NIC recovery on pve
* [updates](updates.md) - unattended-upgrades, Renovate, WUD, who updates what, Renovate PR rules
* [updates-deploy](updates-deploy.md) - deploy of image updates: wdroz.py, renowacja, Jev before automerge
* [updates-checks](updates-checks.md) - smoke every 30 min, E2E, image cleanup, drift check
* [updates-tools](updates-tools.md) - restic/rclone, Node tools in CT 103, CT 201, Mermaid, pinned pip
* [smoke](../cezar/services/smoke/card.md) - service folder: smoke every 30 min, renowacja deploys and rollback, drift, cleanup
* [update-report](../cezar/services/update-report/card.md) - service folder: pending packages and agent lane counters for the update tiles
* [unattended-upgrades](../cezar/services/unattended-upgrades/card.md) - service folder: security-only CT upgrades 05:30, no reboot
* [wud-krytyczne](../cezar/services/wud-krytyczne/card.md) - service folder: WUD for CT 109 images, read token
* [bramka](../cezar/services/bramka/card.md) - service folder: read-only gate for agents (Immich, Paperless, PVE API, HA), ports 8200–8206
* [pve](../cezar/services/pve/card.md) - host folder: Lenovo Proxmox host, guests, disks, network (HOM-516)
* [docker](../cezar/services/docker/card.md) - host folder: CT 101 app host, /opt stacks, app-deploy only
* [adguard](../cezar/services/adguard/card.md) - host folder: CT 102 AdGuard DNS .13, router fallback
* [router](../cezar/services/router/card.md) - host folder: router .1, DHCP reservations, read only (owner changes)
* [claude-gate](../cezar/services/claude-gate/card.md) - gate folder: lane 2 toggle and judge on pve and ASUS, owner installs
* [monitoring](monitoring.md) - per-stack/per-container metrics of CT 101 (stack `metryki` :8180), Beszel/Gatus pointers, store in CT 109

## Fundamenty (`foundations`)

* [network-ip](network-ip.md) - new static IP, DNS `*.home`, address map, ports
* [lab](../cezar/services/lab/card.md) - service folder: HTTPS via Caddy + own CA in CT 107 `lab.home`, ports per service, SSO snippet
* [sso](sso.md) - Pocket ID passkeys, OIDC clients, oauth2-proxy forward auth, groups admin/rodzina
* [lab-https (moved)](lab-https.md) - moved: now the service folder lab
* [vaultwarden (moved)](vaultwarden.md) - moved: now the service folder vaultwarden
* [pocket-id](../cezar/services/pocket-id/card.md) - service folder: Pocket ID + oauth2-proxy stack in CT 109
* [tailscale](tailscale.md) - *.ts.net names for apps: sidecars, `tailnet` stack (immich, ha, pliki, status, kontenery), subnet route
* [tailnet](../cezar/services/tailnet/card.md) - service folder: shared Tailscale Serve nodes in CT 101
* [secrets](secrets.md) - secret files, tokens, docs/sekrety.md registry, vault, check_secrets.py
* [vaultwarden](../cezar/services/vaultwarden/card.md) - service folder: vault in CT 109, nightly DB copy, restore, /admin, emergency access

## Ciągłość danych (`data-continuity`)

* [backup](backup.md) - nightly vzdump, ASUS wake, pxar copies, vzdump-check
* [nightly-backup](../cezar/services/nightly-backup/card.md) - service folder: step events, night rules, timers
* [pbs](../cezar/services/pbs/card.md) - host folder: ASUS PVE + PBS, datastore wd12, nightly window only
* [nas](../cezar/services/nas/card.md) - host folder: CT 106 Samba on /mnt/szybki
* [iphone-kopia](../cezar/services/iphone-kopia/card.md) - host folder: CT 201 nightly encrypted iPhone backup on ASUS
* [nas](nas.md) - network disk: CT 106 Samba, /mnt/szybki HDD, nas-dysk, SMART/usage check, HOM-281

## Papiery i pieniądze (`papers-and-money`)

* [paperless](../cezar/services/paperless/card.md) - service folder: Paperless-ngx, consume folders, ASN, accounts, MCP, document backup
* [paperless-terminy](paperless-terminy.md) - sidecar terminy: deadlines, Claude, OCR, receipt and date steps, mail documents
* [mail](mail.md) - mailbox archive, mbsync, accounts, webmail, deploy
* [mail-odsiew](mail-odsiew.md) - odsiew triage, reports, summaries, subscriptions, rule review, documents and PDFs
* [mail-travel](mail-travel.md) - city break: fares, hotels, mail signals
* [mail-cleanup](mail-cleanup.md) - manual source cleanup (sprzatanie) to the provider Trash
* [poczta](../cezar/services/poczta/card.md) - service folder: events (fetched, labelled, attachment saved, document queue, report), agent profile
* [finance](finance.md) - Firefly III stack, bank pull, tokens, bills, scripts/finanse, deploy and Don't rules
* [finance-bank-sync](finance-bank-sync.md) - bank-sync balance check, consents and history copies, own transfers, run lock
* [finance-loans](finance-loans.md) - loans tab kredyty.py, instalment schedule, contract linking
* [finance-documents](finance-documents.md) - dokumenty matching: mail documents, attachments, receipt scans, Paperless backlinks, nakladka
* [finance-receipts](finance-receipts.md) - Spliit, receipts page paragony, month view, Spliit tile, currency at gates
* [firefly](../cezar/services/firefly/card.md) - service folder: events (bank import, matching, Spliit), agent profile
* [documents](documents.md) - moved: Paperless is now the service folder above

## Dane osobiste (`personal-data`)

* [immich](../cezar/services/immich/card.md) - service folder: Immich library in CT 101, storage, OIDC, agent read access, duplicates (HOM-9)
* [immich-power-tools](../cezar/services/immich-power-tools/card.md) - service folder: Power Tools :8001, owner-only
* [media](media.md) - Jellyfin, Navidrome, beets, music import, Spotify recordings (Resona)
* [jellyfin](../cezar/services/jellyfin/card.md) - service folder: films, QSV, Tailscale `movies`
* [navidrome](../cezar/services/navidrome/card.md) - service folder: music, hourly scan, Tailscale `music`
* [beets](../cezar/services/beets/card.md) - service folder: music import inbox, nothing deleted
* [filebrowser](../cezar/services/filebrowser/card.md) - service folder: uploads of films, music and documents
* [wymiana](../cezar/services/wymiana/card.md) - service folder: file exchange with friends via Funnel
* [zdrowie](../cezar/services/zdrowie/card.md) - service folder: health data, Garmin, Withings, Tanita raw archive, Grafana :8150, HOM-278
* [immich (moved)](immich.md) - moved: now the service folder immich
* [zdrowie (moved)](zdrowie.md) - moved: now the service folder zdrowie

## Dom (`home`)

* [smart-home](smart-home.md) - hubs on the LAN (Aqara M3, Hue, DIRIGERA, Tuya, HomePod), Matter paths into HA, automation split
* [smart-home-matter](smart-home-matter.md) - Matter fabrics, Thread/Zigbee radio plan, Aqara/DIRIGERA/Tuya in HA, HomeKit Bridge to Apple Home
* [smart-home-lights](smart-home-lights.md) - power-gated room lights, areas, Dom dashboard, Hue scenes and sockets hidden from Assist
* [smart-home-appliances](smart-home-appliances.md) - washer, dryer, dishwasher, oven: entities and end-of-cycle automations
* [smart-home-inventory](smart-home-inventory.md) - device inventory, Aqara API limits, raw mDNS discovery
* [smart-home-voice](smart-home-voice.md) - stack glos: Piper, Speech-to-Phrase, Polish dictionary
* [smart-home-questions](smart-home-questions.md) - stack pytania: Claude for HA, daily limit, Parakeet STT, takeovers
* [glos](../cezar/services/glos/card.md) - service folder: voice takeovers, weekly dictionary PR events
* [homeassistant](../cezar/services/homeassistant/card.md) - host folder: VM 100 Home Assistant as a whole, read via bramka
* [pytania](../cezar/services/pytania/card.md) - service folder: Claude questions for HA, Whisper, daily limit
* [ezviz-proxy](../cezar/services/ezviz-proxy/card.md) - service folder: EZVIZ doorbell stream via go2rtc
* [ha-asus-ladowanie](../cezar/services/ha-asus-ladowanie/card.md) - service folder: proposed HA package for the ASUS charger plug (HOM-20)

## Agent memory

Owner decisions and durable agent rules (HOM-452), class C. Search them with `okf search "<words>" .ai` or MCP `okf_search` (card [agent-memory](agent-memory.md)). The cards that apply are listed in [platform decisions](../platform/decisions/index.md) and [platform policies](../platform/policies/index.md); the two folders below hold pointer cards to them (HOM-1029).

* [decisions](decisions/index.md) - owner decisions (`type: Decision`): event storming 2026-11-20, merge settings, AI from the subscription, review limit, language, models
* [policies](policies/index.md) - durable agent rules (`type: Policy`): owner asks, session lifecycle, PR loop, host safety, new service, Linear

Other modules (EZVIZ, AdGuard): no card yet; read `docs/` by range and add the card in the same PR.
