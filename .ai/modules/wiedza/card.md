---
type: Module
description: Module wiedza - the knowledge page that shows every OKF card as a graph and a reader, built from origin/main in CT 103 and served read-only by nginx in CT 101, context observation of foundations; stack wiedza, deployed automatically.
code_refs: [.ai/modules/wiedza/kod/**]
docs: [.ai/modules/wiedza/kod/README.md]
generated: {by: claude-code/homelab, at: 2027-01-01T01:25:25Z}
stale_after: "2027-03-04"
---
# Module: wiedza

Tier 2 module of domain [foundations](okf:domains/foundations) (context `observation`, coordinator's choice 2026-12-09, HOM-1116): a read model of the agents' knowledge cards for people and the agent browser, no domain events; maintenance agent: shared caretaker with [agent.yaml](@/agent/agent.yaml). Built on [claude](okf:infra/compute/claude) (CT 103), served from [docker](okf:infra/compute/docker) (CT 101). Generator detail (what becomes a node, an edge, a trust mark) stays in card [wiedza](../../okf/wiedza.md). Computed facts: [generated.md](@/generated.md); runner contract: [module.yaml](@/module.yaml); deploy: [DEPLOY.md](@/deploy/DEPLOY.md). Sources in brackets.

## Facts
- Two parts: the build, job `strona-okf` in CT 103 (offer in `module.yaml`, timer at :07 and :37), and the stack `wiedza` in CT 101 `/opt/wiedza`, which only serves files. [`.ai/modules/wiedza/kod/docker-compose.yml` header; `.ai/modules/wiedza/kod/README.md` „Jak to działa”]
- Build: `git archive` of `origin/main` (never a working tree); the builder is the need `builder` (`zbuduj.py` of engine part `okf`, path in `potrzeby.json`) and writes one self-contained `index.html` (data and script inline, nothing loaded from the internet) and `zdrowie`; copied over `ssh docker` into `/opt/wiedza/strona`; runs only when `main` changed. [`.ai/modules/wiedza/kod/README.md` „Jak to działa”; card wiedza]
- The page loads cards through `.ai/platform/engine/checks/kod/check_okf.py`, so every card the checker loads (also from the tier roots under `.ai/`) is on the page without a generator change. [card wiedza]
- Serve: nginx alpine as `1000:1000`, `read_only`, `cap_drop: ALL`, `no-new-privileges`, 32 MB, port `192.168.51.12:8175`; healthcheck on `/serwer`. [`.ai/modules/wiedza/kod/docker-compose.yml`]
- GET and HEAD only; `/` the page, `/zdrowie` the build stamp (`ok <sha> <time> karty=N`), `/serwer` nginx alive. [`.ai/modules/wiedza/kod/nginx.conf`; `.ai/modules/wiedza/kod/README.md` table]
- Access: people at `https://lab.home:8175` behind the one login (group `admin`; direct `:8175` only from `.24`, `.25`, `.26`, HOM-1940); agents through the gate `http://192.168.51.25:8200/zdrowie/wiedza` (stamp) and `/zdrowie/wiedza-strona` (whole page). [`.ai/modules/wiedza/kod/README.md` table]
- No backup: `strona/` is rebuilt on the next build. [`.ai/modules/wiedza/kod/docker-compose.yml` header]

## Do
- A new card field the reader should show: add it to the generator and template, not to the cards. [card wiedza]
- Tests: `python3 .ai/modules/wiedza/kod/budowa/test_strona_okf.py` (the job); the builder is tested in engine part `okf`.

## Don't
- Never load anything external into the page except GitHub links (the test checks it). [card wiedza]
- Never let Docker create `strona/` (it would be root-owned and the copy from CT 103 fails). [`.ai/modules/wiedza/kod/README.md` „Pierwsza instalacja”]

## Check
- `curl -s http://192.168.51.25:8200/zdrowie/wiedza` (gate; the direct port refuses other LAN hosts, HOM-1940) → `ok <sha7> …` matching `origin/main`; `python3 .ai/platform/services/smoke/kod/smoke.py wiedza`.
