# OKF cards

Format: [okf-format.md](../okf-format.md) (OKF v0.3, bundle root `.ai/`, see [.ai/index.md](../index.md)). Start with [quickstart](quickstart.md) (task → card), then read only the cards the task touches.

Generated from the cards' front matter by `.ai/platform/engine/okf/kod/indeks.py` (HOM-1113); do not edit by hand (run: python3 .ai/platform/engine/okf/kod/indeks.py --write). Sections follow the 7 domains of the event storming (`.ai/domains/<d>/domena.yaml`, HOM-439): a card is listed under its `domain`, a module card under its `parent` domain. Cards of `.ai/infra`, `.ai/platform`, `.ai/domains` and `.ai/modules` are listed with their path.

## Cross-cutting

* [quickstart](quickstart.md) - Task → card map; open this first, then read only the cards your task touches.

## Fabryka agentów (`agent-factory`)

* [agent-browser](agent-browser.md) - Headless Chromium (Playwright MCP) for agents that sees only the read-only gate; how to look at a service page cheaply.
* [agent-eval](agent-eval.md) - agent-eval (Orca, weekly and after a Claude Code update) and agent-eval-rfc (pre-merge gate per PR head): gate check gates.json, cost comment.
* [agent-hooks](agent-hooks.md) - Claude Code session hooks (claude ps guard, PATH, work cursor, pr-watch cost), plugins and skills, OKF MCP search.
* [agent-memory](agent-memory.md) - Where agent knowledge lives: owner decisions and policies as cards, the okf CLI and MCP server, distill-session.
* [agent-workflow](agent-workflow.md) - The path every change takes (issue → PR → CI → review → merge → handoff) and its limits; details in linked cards.
* [ai-capacity](ai-capacity.md) - How many agent sessions run at once: nadzorca supervisor, pace from limits and resources, budget per issue, parallel handoff.
* [event-hosts](event-hosts.md) - Host events in the ledger: deploys from pve-op, nightly backup steps and night judgement, Orca runs, restore tests.
* [event-ledger](event-ledger.md) - The JSONL event ledger (zdarzenie): writers, readers, ids and keys, restart point, weekly metrics.
* [event-names](event-names.md) - Ledger event type names: old UPPER_CASE types and their <context>.<noun>.<past verb> names (NEW_NAMES).
* [factory-metrics](factory-metrics.md) - Weekly factory metrics: zdarzenie metryki (FPY, fixes, owner asks, cost, Kaizen/Ralph commits), P-HOM-16 status update, ct103-metryki timer, label kaizen.
* [handoff](handoff.md) - Starting the next session: handoff flags and exit codes, preamble, issue state, bounded context, prompt body.
* [hygiene-review](hygiene-review.md) - Hygiene review: .ai/platform/engine/higiena/kod scan (duplicates, orphan files, stale cards, glossary), Orca workflow higiena, one Linear issue, ct103-higiena timer.
* [claude](../infra/compute/claude/card.md) - Compute unit CT 103 `claude` on node lenovo (192.168.51.15) - container of the resident Claude Code agent and its timers.
* [gh-runner](../infra/compute/gh-runner/card.md) - Compute unit CT 105 `gh-runner` on node lenovo (192.168.51.17) - locked-down container of the self-hosted CI runner, no inbound services.
* [orca](../infra/compute/orca/card.md) - Compute unit CT 104 `orca` on node lenovo (192.168.51.16) - container that is the security boundary for unattended CLI agents.
* [jev-gate](jev-gate.md) - Jev: command gate hook in Orca runs (Claude and Codex) (hard rules, .claude/ reads, git disk reads) and Jev measurements (NO-GO decisions).
* [limit-guard](limit-guard.md) - Cache guard, 5-hour limit guard, weekly limit forecast and the progress file agents write at each stage.
* [merge-guard](merge-guard.md) - merge-guard, the PR dispatcher in CT 103 (target architecture after K7) - every class A, B, C live by default, the only switch SHADOW_MODE=all, entry gates, stage flow, four states, Claude limit pause, the merge-guard status (required check of main) and checklist comment, sources, run and unit, label cleanup.
* [merge-guard-executor](merge-guard-executor.md) - merge-guard executor - what each engine action starts (etap2, reviews A and B, eval, automerge of A/B), exit codes as facts, idempotency keys in executor.json, watchdog, passing GitHub API errors, the class B deploy delegated to homelab-renowacja and read back (deploy, smoke, rollback keys), session automerge stepping back (owns_merge, K5 marker).
* [merge-guard-panel](merge-guard-panel.md) - merge-guard read-only panel on CT 103 :8090 (merge-guard-ui.service) - /api/status fields (mode ACTIVE or SHADOW_MODE=all, fuse, merging, PR queue, decisions, timeline, upcoming, next tick, merges and deploys, merged-PR stage times), the per-PR view /api/pr (stage times, stage 2 and its sieve, eval), the matrix view /api/macierz, the page, the Claude account and usage shown, and what it must never do.
* [orca](orca.md) - Orca workflow engine for the agent factory - graph files, run registry, Orca hooks and local fallback.
* [orca-ct104](orca-ct104.md) - Orca host in CT 104 - Caddy and run registry, orcad, repo sync, identity, tokens and terminal limits of unattended agent runs.
* [owner-inbox](owner-inbox.md) - Owner inbox: „Właściciel · do zrobienia” session, .ai/platform/engine/pr-flow/kod/owner-inbox commands, ct103-owner-inbox timer, CT 103 schedules.
* [owner-loop](owner-loop.md) - What runs without a session around the owner: nadzorca pace brake and owner answers; links to inbox, pr-watch, PR timer, metrics, hygiene cards.
* [engine](../platform/engine/card.md) - Root of the agent engine in the platform tier - which part runs, gates or merges agent work, and which older card holds the detail; domain agent-factory keeps its name (D5).
* [agent-eval](../platform/engine/agent-eval/card.md) - Engine part agent-eval - grader, answer key and gate set of the Orca eval workflows, and the runner of module evals; mechanics in card agent-eval.
* [checks](../platform/engine/checks/card.md) - Engine part checks - the repo checks `run_checks.py` runs per the verifiability matrix (CI, review, hooks, agents before a PR) and the commit-msg hook; which check covers what is in card verifiability.
* [claude-code](../platform/engine/claude-code/card.md) - CT 103 `claude` (192.168.51.15): Claude Code Remote Control sessions, handoff, managed settings, hooks, usage timer; engine part claude-code.
* [claude-gate](../platform/engine/claude-gate/card.md) - claude-gate on pve and ASUS: owner toggle for lane 2 `ssh pve|asus`, hard rules, read list, Jev judge, log and snapshot, lane 3 owner approval; owner installs.
* [codex](../platform/engine/codex/card.md) - Engine part codex - managed requirements and the SSH guard hook that keep Codex on the owner's laptop on lane 1 (ssh pve-op); installed by the owner.
* [gh-runner](../platform/engine/gh-runner/card.md) - CT 105 `gh-runner` (192.168.51.17): the one self-hosted GitHub Actions runner for PR checks, locked down by nftables; engine part gh-runner.
* [handoff](../platform/engine/handoff/card.md) - Engine part handoff - the scripts that start the next agent session, give it its context, read session state and clean up after a finished task; flags and exit codes stay in card handoff.
* [higiena](../platform/engine/higiena/card.md) - Engine part higiena - repo hygiene scan and the post-merge audit, run daily by ct103-zadanie higiena from main-ro; mechanics in card hygiene-review.
* [jev](../platform/engine/jev/card.md) - Engine part jev - the command gate hook of every unattended Claude and Codex step in CT 104, the lane 2 judge, and the Jev measurements; routed to card jev-gate.
* [langfuse](../platform/engine/langfuse/card.md) - Engine part langfuse - the scripts that send agent work to Langfuse and read it back (import, sources, scores, dashboard, cache report, laptop schedule, CT 104 reader), where each one runs and how to check them; facts about the traces stay in the langfuse card.
* [ledger](../platform/engine/ledger/card.md) - Engine part ledger - the scripts of the factory event ledger (write, read, host import, emit helper), who calls them and how to check them; event facts stay in the event cards.
* [linear](../platform/engine/linear/card.md) - Engine part linear - everything about our work tracker Linear (team HOM), the client, the plan limit, the automatic archiving and its rules, issues Linear refused, skills for archiving and triage.
* [merge-guard](../platform/engine/merge-guard/card.md) - Engine part merge-guard - the PR dispatcher and its read-only panel in CT 103: package merge_guard, tests and systemd units; routed to the merge-guard cards.
* [merge-guard-rundy](../platform/engine/merge-guard-rundy/card.md) - Engine part merge-guard-rundy - root service in CT 103 (port 8091, TOTP) that adds review rounds for a PR; class C, installed and updated from main over HTTPS; routed to card merge-guard-panel.
* [okf](../platform/engine/okf/card.md) - Engine part okf - the scripts that read, generate and check the OKF cards, service facts, module.yaml contracts and the unit map; the card format itself stays in okf-format.md.
* [orca](../platform/engine/orca/card.md) - CT 104 `orca` (192.168.51.16): workflow engine of unattended agent runs, run registry and Orca server behind Caddy basic auth; workflows homelab-pr, pr-review, host-op.
* [pr-flow](../platform/engine/pr-flow/card.md) - Engine part pr-flow - the path of a PR from CI to merge and deploy (merge-guard, pr-review, automerge classes, PR timer) and the event ledger behind it; routed to the older cards.
* [raport](../platform/engine/raport/card.md) - Engine part raport - checker of the final report (Clean Agent M6) that `.ai/platform/engine/pr-flow/kod/linear comment --raport` runs before it writes; rules stay in policy clean-agent.
* [tokens](../platform/engine/tokens/card.md) - Engine part tokens - subscription usage and limits of agent work (limit guards, supervisor pace, budget per issue, cost per task); routed to the older cards and standard token-economy.
* [triage](../platform/engine/triage/card.md) - Engine part triage - failure-signal digest zbierz and the triage harness behind Orca workflow triage; mechanics in card triage.
* [triaz](../platform/engine/triaz/card.md) - Engine part triaz - read-only Linear triage: fixed-rule candidates, Orca workflow linear-triaz judges them, one report comment on HOM-674; mechanics in card orca.
* [issue-to-session](../platform/flows/issue-to-session/card.md) - Flow from a Linear HOM issue through executability matrix, supervisor pacing and handoff into an agent session that opens a PR or parks an owner ask.
* [pr-to-deploy](../platform/flows/pr-to-deploy/card.md) - Flow of a Pull Request from CI and local checks through merge-guard review, eval, merge and post-merge deploy with smoke verification and rollback.
* [handoff](../platform/standards/handoff/card.md) - Platform standard for handoff - one unit per session, checkpoint first, then a fresh pinned-model session with a short English prompt, and the old session archives itself.
* [model-routing](../platform/standards/model-routing/card.md) - Platform standard for model routing - the cheapest model that keeps quality, always pinned, Opus where judgment or root safety matters.
* [token-economy](../platform/standards/token-economy/card.md) - Platform standard for token economy - short sessions, pinned models, effort medium, small context and cache-aware breaks, to keep the owner's subscription limits.
* [verifiability](../platform/standards/verifiability/card.md) - Platform standard for verifiability - every change type has its oracles in the verifiability matrix, checks run from the matrix, and agents act only inside their bounded context.
* [pr-review](pr-review.md) - Orca PR review runs, their limit and usage-limit stop, PR labels, and automerge classes A/B/C.
* [pr-timer](pr-timer.md) - PR timer pr-powiadomienia in CT 103: conflict auto-merge, iPhone notices, red CI loop, draft → ready, collect of uncollected review verdicts, owner merges, okf merge driver. Starts no review (merge-guard K7).
* [pr-watch](pr-watch.md) - PR watch session hook: heartbeat, detached scan, merge/conflict/red-CI context notes, handoff of abandoned conflicting PRs.
* [task-cost](task-cost.md) - Cost per agent task and per handoff session: task-cost tasks.json and tasks-all.json, handoff-cost, where the numbers come from.
* [token-economy](token-economy.md) - Keep the owner's Pro plan 5-hour limit alive. Measured 2026-11-06..12 in HOM-178.
* [triage](triage.md) - Homelab failure triage (HOM-689): .ai/platform/engine/triage/kod/zbierz digests failure signals, Orca workflow triage ranks root causes with verbatim evidence and an Obszar, Linear issues only after the owner's gate; a session skill follows in HOM-690.
* [verifiability](verifiability.md) - Which checks a change type needs (verifiability matrix), which paths an issue touches, and whether an issue can run now (executability matrix).

## Platforma (`platform`)

* [agent-gate (moved)](agent-gate.md) - Moved: the Agent gate card is now the engine part card .ai/platform/engine/bramka/card.md.
* [ha-admin](ha-admin.md) - HA admin door :8206 of the read-only gate (CT 108) - allow-list OPERACJE in ha_admin.py, the ha-admin CLI, logs and error codes.
* [homepage (moved)](homepage.md) - Moved: the Homepage card is now the service folder .ai/modules/homepage/.
* [homepage-hoststats](homepage-hoststats.md) - hoststats API behind the panel tiles: updates, ASUS, PBS, dumps, offsite, owner to-do, deadlines for HA, agents, health, CT 101 disk/memory.
* [homepage-layout](homepage-layout.md) - Homepage layout: pages (tabs), mobile bar, tile addresses, CSS/JS cache, family panel Dom, look changes.
* [homepage-monitoring](homepage-monitoring.md) - Homepage monitoring parts: smoke/drift tiles, Glances live charts and 24 h/7 d charts, Beszel and Gatus, tailnet-only app probes.
* [host-access](host-access.md) - How the agent changes hosts without root shells.
* [infra](../infra/card.md) - Root card of tier 0 `.ai/infra/` - topology, network, power and the LXC-vs-VM rule; routes to the node cards (nodes/) and the compute cards (compute/).
* [adguard](../infra/compute/adguard/card.md) - Compute unit CT 102 `adguard` on node lenovo (192.168.51.13) - the container of the home network's primary DNS.
* [bramka](../infra/compute/bramka/card.md) - Compute unit CT 108 `bramka` on node lenovo (192.168.51.25) - sealed container of the agents' read-only gate; no agent account.
* [docker](../infra/compute/docker/card.md) - Compute unit CT 101 `docker` on node lenovo (192.168.51.12) - the shared Docker container that hosts most app stacks.
* [gniazdo-101](../infra/compute/gniazdo-101/card.md) - Platform stack `gniazdo-101` in CT 101 - owner of the Docker socket there - three read-only socket proxies (Beszel agent, container statistics, image list) and the Beszel agent.
* [gniazdo-109](../infra/compute/gniazdo-109/card.md) - Platform stack `gniazdo-109` in CT 109 - owner of the Docker socket there - two read-only socket proxies (Beszel agent, image list) and the Beszel agent.
* [gniazdo-110](../infra/compute/gniazdo-110/card.md) - Platform stack `gniazdo-110` in CT 110 - owner of the Docker socket there - one read-only socket proxy and the Beszel agent.
* [krytyczne](../infra/compute/krytyczne/card.md) - Compute unit CT 109 `krytyczne` on node lenovo (192.168.51.26) - Docker host that must survive a CT 101 failure.
* [pve-control](../infra/compute/pve-control/card.md) - Compute unit pve-control - the Proxmox control plane, not a guest - PVE on `pve`, PBS on `pbs` and the root lanes pve-op and claude-gate.
* [lenovo](../infra/nodes/lenovo/card.md) - Physical node Lenovo ThinkPad L480 - Proxmox VE host `pve` (192.168.51.10) - hardware, disks, NICs, power and host access.
* [network](../infra/nodes/network/card.md) - Physical node network - router ASUS RT-AX89X, LAN 192.168.51.0/24, DNS (AdGuard + router fallback), cabling, link guard and remote access.
* [monitoring](monitoring.md) - Per-container and per-stack metrics of CT 101 (stack `metryki`), what each metric means, where storage and dashboard go.
* [platform](../platform/card.md) - Root card of the platform tier - cross-cutting software standards every module and agent follows, and where each one lives.
* [bramka](../platform/engine/bramka/card.md) - Read-only Caddy gate through which agents read Immich, Paperless, the PVE API and HA without holding app credentials; plus the allow-listed HA admin door :8206.
* [zapora-agentow](../platform/engine/zapora-agentow/card.md) - Engine part zapora-agentow - PVE egress firewall rules of the agent CTs 103 and 104 that force them through the read-only gate; installed by the owner.
* [flows](../platform/flows/card.md) - Root of cross-module and cross-tier flows in the platform tier - routes end-to-end homelab processes to the owning module, domain, platform and infra cards without copying facts.
* [image-updates](../platform/flows/image-updates/card.md) - Flow of container image updates (Renovate, Jev release-notes gate, renowacja deploy/rollback) and automated host/CT security patching and update reporting.
* [monitoring-and-alerts](../platform/flows/monitoring-and-alerts/card.md) - Flow of observability read models, Homepage tiles, Gatus/Home Assistant alerts and automated failure triage across infra, platform and business domains.
* [adguard](../platform/services/adguard/agent/card.md) - CT 102 AdGuard Home (192.168.51.13): primary DNS of the home network; router 192.168.51.1 is the fallback.
* [glances](../platform/services/glances/agent/card.md) - Glances REST API unit on pve and pbs: temperatures, battery, disks, NIC, live Lenovo charts for Homepage.
* [krytyczne](../platform/services/krytyczne/agent/card.md) - CT 109 krytyczne: Docker host for the panel, login, vault and WUD, independent of CT 101 (HOM-359).
* [nvme-lenovo](../platform/services/nvme-lenovo/agent/card.md) - nvme-lenovo on pve: no power saving on the system NVMe, and the kernel log mirrored to the Crucial USB disk so it survives the loss of that disk.
* [pve-op](../platform/services/pve-op/agent/card.md) - pve-op service card (.ai/platform/services/pve-op/kod on pve): deploy and host-operation events, rules and agent profile; facts stay in OKF card host-access.
* [pve](../platform/services/pve/agent/card.md) - Lenovo ThinkPad L480 `pve` (192.168.51.10): Proxmox VE host of VM 100 and CT 101–110; agent for host-level changes.
* [router](../platform/services/router/agent/card.md) - Router ASUS RT-AX89X 192.168.51.1: gateway, DHCP, reservations, fallback DNS; agents read only, the owner changes it.
* [smoke](../platform/services/smoke/agent/card.md) - .ai/platform/services/smoke/kod in CT 103: smoke every 30 min, renowacja (deploy after every merge + rollback + drift), drift check, image cleanup.
* [straznik-lacza](../platform/services/straznik-lacza/agent/card.md) - straznik-lacza on pve: pings the router every minute; a failing USB bond primary leaves bond0 for good (manual return), other ports recover step by step; never reboots.
* [unattended-upgrades](../platform/services/unattended-upgrades/agent/card.md) - Security-only unattended-upgrades config for CT 101-110: lists 05:15, install 05:30, no reboot, no removal.
* [update-report](../platform/services/update-report/agent/card.md) - update-report on pve (and by hand on ASUS): pending host/CT packages, kernels, AdGuard/HAOS versions, agent lane counters for hoststats.
* [host-access](../platform/standards/host-access/card.md) - Platform standard for host access - three lanes (pve-op, claude-gate toggle, owner approval), their limits and what never to work around.
* [updates](updates.md) - Docker image updates - Renovate PRs, merge by merge-guard, deploy by renowacja, rollback; the platform's image mechanism.
* [updates-checks](updates-checks.md) - Checks after updates: smoke of all stacks every 30 min, E2E via the agent browser, image cleanup, drift check.
* [updates-deploy](updates-deploy.md) - Deploying merges and image updates: wdroz.py per stack with smoke and rollback, renowacja timer for every merge (HOM-582), Jev before automerge.

## Fundamenty (`foundations`)

* [foundations](../domains/foundations/card.md) - Domain card of foundations (Fundamenty) - shared configuration every app relies on (identity, secrets, addresses, read models of the shared host, agent traces, knowledge cards, the CT 109 images and the start panel), its modules and which card to read today.
* [lab](../infra/compute/lab/card.md) - Compute unit CT 107 `lab` on node lenovo (192.168.51.24) - small container for the HTTPS reverse proxy with the homelab CA, no Docker.
* [langfuse](../infra/compute/langfuse/card.md) - Compute unit CT 110 `langfuse` on node lenovo (192.168.51.27) - Docker container for LLM agent traces, LAN only.
* [lab-https (moved)](lab-https.md) - Moved: the lab.home HTTPS card is now the service folder .ai/platform/services/lab/agent/.
* [langfuse](langfuse.md) - Langfuse in CT 110 for LLM agent traces; langfuse-import sends CT 103, laptop and WSL sessions, langfuse-zrodla Orca runs, CT 104 transcripts and Jev gate decisions, pve claude-gate decisions and CT 101 claude -p calls, langfuse-import --codex laptop Codex sessions, every 10 min, tags HOM-xx.
* [homepage](../modules/homepage/card.md) - Module homepage - the start panel that renders one tile per host and app, its hoststats API, the family panel, Gatus and the Beszel hub, context observation of foundations; stack homepage in CT 109, deployed automatically.
* [langfuse](../modules/langfuse/card.md) - Module langfuse - Langfuse v4 in CT 110 for traces of LLM agent work, context observation of foundations; stack langfuse, deployed by hand after a snapshot.
* [metryki](../modules/metryki/card.md) - Module metryki - per-container and per-stack metrics exporter, state-file mirror for tiles, image-version watcher and Beszel agent of CT 101, context observation of foundations; stack metryki, deployed automatically.
* [pocket-id](../modules/pocket-id/card.md) - Module pocket-id - the one passkey identity provider (OIDC) plus oauth2-proxy forward auth, context identity of foundations; stack pocket-id in CT 109, deployed by hand.
* [tailnet](../modules/tailnet/card.md) - Module tailnet - shared Tailscale Serve nodes in CT 101 that give LAN apps without their own sidecar an HTTPS name in the tailnet; context network of foundations, stack tailnet.
* [wiedza](../modules/wiedza/card.md) - Module wiedza - the knowledge page that shows every OKF card as a graph and a reader, built from origin/main in CT 103 and served read-only by nginx in CT 101, context observation of foundations; stack wiedza, deployed automatically.
* [wud-krytyczne](../modules/wud-krytyczne/card.md) - Module wud-krytyczne - What's Up Docker for CT 109, read-only image check for the Aplikacje tile, context observation of foundations; stack wud-krytyczne, deployed after every merge.
* [network-ip](network-ip.md) - Pick a free address and keep DNS working.
* [audit](../platform/services/audit/card.md) - Platform service audit - generated audit pages of the homelab (C4 context, containers, schedule, use cases, gaps, deploy board) with a local Mermaid copy, served by Caddy in CT 107 at lab.home:3000/audyt/.
* [glances](../platform/services/glances/card.md) - Platform service glances - REST-only Glances API on the Proxmox hosts (temperature, battery, disks, NIC, live CPU and memory) for Homepage, unit glances-api@<ip>.
* [lab](../platform/services/lab/agent/card.md) - HTTPS for LAN services through Caddy with the homelab CA in CT 107 (lab.home).
* [smoke](../platform/services/smoke/card.md) - Platform service smoke - smoke checks of every stack and component every 30 min, renowacja (deploy after merge with rollback), daily drift check and weekly image cleanup, timers in CT 103.
* [vaultwarden](../platform/services/vaultwarden/card.md) - Platform service Vaultwarden - the only password vault, in CT 109 behind a Tailscale sidecar; stack deployed by hand by the owner (deploy manual); pve-op component `vaultwarden` installs only the database copy script on pve.
* [vaultwarden](../platform/services/vaultwarden/agent/card.md) - Vaultwarden vault in CT 109 krytyczne: stack, nightly DB copy, restore, /admin state, owner emergency access.
* [vzdump-check](../platform/services/vzdump-check/card.md) - Platform service vzdump-check - read-only verdict on the nightly backup on pve (all vzdump tasks since 01:55, ASUS wake, database dumps, offsite copy, network disk), daily 06:00 and after the night.
* [secrets](../platform/standards/secrets/card.md) - Platform standard for secrets - registry, vault, one token per service, what agents may and may not do with a secret.
* [sso](../platform/standards/sso/card.md) - Platform standard for login - one passkey identity provider (Pocket ID, OIDC), forward auth behind Caddy, access by group, a local emergency account per app.
* [updates](../platform/standards/updates/card.md) - Platform standard for updates - every layer is updated automatically or reported, the risk model per layer, and the rules every layer's update path keeps.
* [secrets](secrets.md) - Where secrets live, the registry in .ai/platform/services/vaultwarden/kod/README.md, the vault, and what agents may do with them.
* [sso](sso.md) - One login for LAN services - Pocket ID passkeys (OIDC) and oauth2-proxy forward auth behind Caddy in CT 107.
* [tailscale](tailscale.md) - Tailnet names (*.tail5ef6d5.ts.net) for apps: per-stack sidecars, the shared `tailnet` stack, subnet route for the rest.
* [vaultwarden (moved)](vaultwarden.md) - Moved: the Vaultwarden card is now the service folder .ai/platform/services/vaultwarden/agent/.
* [wiedza](wiedza.md) - The „Wiedza” page — every OKF card as a graph and a reader (domains, trust, stale cards) on lab.home:8175, built from origin/main in CT 103.

## Ciągłość danych (`data-continuity`)

* [backup](backup.md) - What is backed up, when, and how to verify the night.
* [data-continuity](../domains/data-continuity/card.md) - Domain card of data-continuity (Ciągłość danych) - context backup, the nightly backup flow and its events, the planned modules and which tier 0 card holds the detail.
* [iphone-kopia](../infra/compute/iphone-kopia/card.md) - Compute unit CT 201 `iphone-kopia` on node asus (192.168.51.18) - privileged container that runs only while the ASUS is on (evening backup, night window).
* [nas](../infra/compute/nas/card.md) - Compute unit CT 106 `nas` on node lenovo (192.168.51.23) - thin contract card; the container is described by node nas.
* [asus](../infra/nodes/asus/card.md) - Physical node ASUS N550JK - Proxmox VE `pbs` + Proxmox Backup Server (192.168.51.14) - backup disk, WoL, power strip, battery charging and the nightly window.
* [nas](../infra/nodes/nas/card.md) - Physical node nas - the 750 GB HDD on Lenovo and the Samba container CT 106 (192.168.51.23) that shares it, with its firewall.
* [iphone-kopia](../modules/iphone-kopia/card.md) - Module iphone-kopia - the evening encrypted iPhone backup (idevicebackup2 over the USB cable) in CT 201 on the ASUS, its PBS history host/iphone-auto and the HA alert; context backup of data-continuity.
* [nas](nas.md) - Network disk for the home: CT 106 nas (Samba) on the owner's 750 GB HDD at /mnt/szybki.
* [nightly-backup](../platform/flows/nightly-backup/card.md) - Flow of the nightly backup chain across Lenovo PVE, ASUS PBS, Home Assistant, data domains, offsite storage, morning verification and manual ASUS power.
* [nas](../platform/services/nas/agent/card.md) - CT 106 `nas` (192.168.51.23): Samba on the 750 GB HDD /mnt/szybki; shares wspolne, prywatne-pawel, prywatne-domownik.
* [nightly-backup](../platform/services/nightly-backup/agent/card.md) - Nightly backup chain service card (.ai/platform/services/nightly-backup/kod on pve): events, process rules and agent profile; facts stay in OKF card backup.
* [pbs](../platform/services/pbs/agent/card.md) - ASUS N550JK `pbs` (192.168.51.14): Proxmox VE + PBS, datastore wd12; on only ~01:00–04:47 for the nightly backup.
* [backup](../platform/standards/backup/card.md) - Platform standard for backup - what the nightly vzdump covers, what needs its own job, the offsite copy, restore tests and how to check a night.

## Papiery i pieniądze (`papers-and-money`)

* [documents (moved)](documents.md) - Moved: the Paperless-ngx card is now the service folder .ai/modules/paperless/.
* [papers-and-money](../domains/papers-and-money/card.md) - Domain card of papers-and-money (Papiery i pieniądze) - contexts mail, documents and finance, the events that tie them, and which module card to read.
* [finance](finance.md) - Household ledger fed by banks, plus partner settlements.
* [finance-bank-sync](finance-bank-sync.md) - bank-sync extras after each pull: balance check, consents and history copies, own transfers, run lock.
* [finance-documents](finance-documents.md) - dokumenty container: linking mail documents, attachments and receipt scans to Firefly transactions, Paperless backlinks, nakladka column.
* [finance-loans](finance-loans.md) - Loans page behind the Firefly login: kredyty.py state file, contract terms on the host, contract linking in Paperless.
* [finance-receipts](finance-receipts.md) - Spliit stack, receipts page paragony (split, Do Spliit, month view, Spliit state) and currency at the gates.
* [mail](mail.md) - Read-only local archive of private mailboxes: mbsync, accounts, webmail, deploy; triage, city break and cleanup in narrower cards.
* [mail-cleanup](mail-cleanup.md) - Manual source cleanup of mailboxes (sprzatanie.py): IMAP MOVE of approved bulk domains to the provider Trash.
* [mail-odsiew](mail-odsiew.md) - odsiew triage of the mail archive: labels, rule tree, Jev, reports, summaries, subscriptions, rule review, documents and PDFs for Paperless and Firefly.
* [mail-travel](mail-travel.md) - City break proposals from the mail stack: wyjazdy.py scoring, loty.py fares (Travelpayouts), hotels via Claude, mail signals.
* [firefly](../modules/firefly/card.md) - Module firefly - household ledger (Firefly III, Data Importer, bank-sync, dokumenty, paragony, nakladka, cron, Tailscale) in CT 101, context finance of papers-and-money.
* [paperless](../modules/paperless/card.md) - Module paperless - document archive (Paperless-ngx with OCR, import folders, ASN barcodes, converter, terminy sidecar, read-only MCP, Tailscale) in CT 101, context documents of papers-and-money.
* [poczta](../modules/poczta/card.md) - Module poczta - read-only local archive of private mailboxes (mbsync, odsiew triage with Jev, webmail Dovecot + Roundcube, manual source cleanup, Tailscale) in CT 101, context mail of papers-and-money.
* [spliit](../modules/spliit/card.md) - Module spliit - shared-cost settlement with the partner (Spliit, Postgres, nginx overlay, Tailscale sidecar) in CT 101, context finance of papers-and-money.
* [paperless-terminy](paperless-terminy.md) - Paperless sidecar `terminy`: deadline rules, Claude, OCR, receipt and date steps, mail documents into consume/poczta.
* [paper-to-money](../platform/flows/paper-to-money/card.md) - Flow from incoming mail and scanned documents through Paperless OCR/deadlines/receipts into Firefly bank matching and Spliit shared-expense settlement.

## Dane osobiste (`personal-data`)

* [personal-data](../domains/personal-data/card.md) - Domain card of personal-data (Dane osobiste) - contexts health and media, the upload and import flows, its modules and which card to read today.
* [immich (moved)](immich.md) - Moved: the Immich card is now the service folder .ai/modules/immich/.
* [media](media.md) - Media stack in CT 101 on `/mnt/crucial/media`.
* [beets](../modules/beets/card.md) - Module beets - the music tagger in CT 101, context media of personal-data; hourly import from an inbox into the music library, essentia sound analysis, music moved aside instead of deleted, deployed by hand after a merge.
* [filebrowser](../modules/filebrowser/card.md) - Module filebrowser - FileBrowser Quantum in CT 101 on :8090, context media of personal-data; browser uploads of films, music and documents into watched folders, password login plus Pocket ID, deployed automatically except data/config.yaml.
* [immich](../modules/immich/card.md) - Module immich - the photo and video library (Immich server, machine learning, Valkey, Postgres) in CT 101, context media of personal-data; storage, access, OIDC, duplicates.
* [immich-power-tools](../modules/immich-power-tools/card.md) - Module immich-power-tools - the owner-only helper web app for bulk Immich work in CT 101 on :8001, context media of personal-data; no agent use, deployed automatically.
* [jellyfin](../modules/jellyfin/card.md) - Module jellyfin - the film server in CT 101 on :8096, context media of personal-data; read-only film library, Intel QSV transcoding, Tailscale `movies`, deployed automatically.
* [navidrome](../modules/navidrome/card.md) - Module navidrome - the music server in CT 101 on :4533, context media of personal-data; read-only music library with an hourly rescan, Tailscale `music`, optional Last.fm, deployed automatically.
* [wymiana](../modules/wymiana/card.md) - Module wymiana - second FileBrowser Quantum in CT 101 for file exchange with friends, context media of personal-data; configured as the public instance behind Tailscale Funnel, sees only its own folder, files cleaned after 30 days, deployed automatically except data/config.yaml.
* [zdrowie](../modules/zdrowie/card.md) - Module zdrowie - the health data stack in CT 101, context health of personal-data; Garmin, Withings, Tanita and export files in an append-only raw archive, charts in InfluxDB and Grafana rebuilt from it, deployed by hand after a merge.
* [zdrowie (moved)](zdrowie.md) - Moved: the Health card is now the service folder .ai/modules/zdrowie/.

## Dom (`home`)

* [home](../domains/home/card.md) - Domain card of home (Dom) - contexts automation and voice, the voice takeover flow, its modules and which card to read today.
* [homeassistant](../infra/compute/homeassistant/card.md) - Compute unit VM 100 `homeassistant` on node lenovo (192.168.51.11) - the only VM, an appliance OS with its own updater.
* [ezviz-proxy](../modules/ezviz-proxy/card.md) - Module ezviz-proxy - EZVIZ DP2C doorbell live view in CT 101 (pyezvizapi cloud proxy + go2rtc web player with a password), context automation of home.
* [glos](../modules/glos/card.md) - Module glos - Polish voice assistant stack (Wyoming Piper, Speech-to-Phrase 1.4.x) in CT 101, the single-source dictionary and the weekly takeover-to-dictionary PR, context voice of home.
* [homeassistant](../modules/homeassistant/card.md) - Module homeassistant - Home Assistant OS in VM 100 (hub integrations, room lights, dashboard Dom, appliance automations, Assist), context automation of home.
* [pytania](../modules/pytania/card.md) - Module pytania - stack in CT 101 that gives Home Assistant a Claude conversation agent (fake Ollama API, tool takeovers, daily limit, cost log) and Parakeet speech to text, context voice of home.
* [voice-to-dictionary](../platform/flows/voice-to-dictionary/card.md) - Flow from an unrecognised voice command in Home Assistant through Claude takeover and cost tracking to a weekly dictionary PR and glos redeploy.
* [smart-home](smart-home.md) - Smart home hubs on the LAN, how each reaches Home Assistant, and the rules for automations across them.
* [smart-home-appliances](smart-home-appliances.md) - Samsung washer/dryer, Electrolux dishwasher and oven in HA: entities, end-of-cycle automations, 2.4 GHz router settings.
* [smart-home-inventory](smart-home-inventory.md) - Smart home device inventory (smart-home-inwentarz), Aqara API limits, raw mDNS discovery from CT 103.
* [smart-home-lights](smart-home-lights.md) - Power-gated room lights, HA areas and the Dom dashboard, Hue scenes and sockets hidden from Assist.
* [smart-home-matter](smart-home-matter.md) - Matter fabrics, Thread/Zigbee radio plan, and how Aqara, DIRIGERA and Tuya reach HA and Apple Home (HomeKit Bridge).
* [smart-home-questions](smart-home-questions.md) - Stack pytania: fake Ollama API for HA, Claude answers with a daily limit, Parakeet STT, tool takeovers and the weekly dictionary update.
* [smart-home-voice](smart-home-voice.md) - Voice assistant stack glos (Piper, Speech-to-Phrase), the Polish sentence dictionary and its generated files.

## Agent memory

Owner decisions and durable agent rules (HOM-452), class C. Search them with `okf search "<words>" .ai` or MCP `okf_search` (card [agent-memory](agent-memory.md)). The cards that apply are listed in [platform decisions](../platform/decisions/index.md) and [platform policies](../platform/policies/index.md); the two folders below hold pointer cards to them (HOM-1029).

* [decisions](decisions/index.md) - owner decisions (`type: Decision`): event storming 2026-11-20, merge settings, AI from the subscription, review limit, language, models
* [policies](policies/index.md) - durable agent rules (`type: Policy`): owner asks, session lifecycle, PR loop, host safety, new service, Linear
