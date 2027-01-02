---
type: Module
description: The „Wiedza” page — every OKF card as a graph and a reader (domains, trust, stale cards) on lab.home:8175, built from origin/main in CT 103.
domain: foundations
code_refs: [.ai/modules/wiedza/kod/**, .ai/platform/engine/okf/kod/zbuduj.py, .ai/platform/engine/okf/kod/szablon.html, .ai/infra/compute/claude/kod/ct103-zadanie-strona-okf.conf]
docs: [.ai/modules/wiedza/kod/README.md]
generated: {by: claude-code/homelab, at: 2027-01-01T01:25:25Z}
stale_after: "2027-02-18"
---
# Wiedza: OKF card viewer (HOM-453)
Module (tier 2, domain foundations, context observation; deploy routing): [modules/wiedza](../modules/wiedza/card.md).

## Facts
- Generator `.ai/platform/engine/okf/kod/zbuduj.py` (standard library only) + template `szablon.html`: one self-contained `index.html` (data JSON and JS inline, no CDN, own SVG force layout) and `zdrowie` (`ok <sha7> <time> karty=N`). Card loading, domain sections, trust tiers, link resolution and `stale_after` come from `.ai/platform/engine/checks/kod/check_okf.py` (+ `.ai/platform/engine/okf/kod/miniyaml.py`); a new card rule there shows up here without changes.
- Nodes = `.ai/okf/**/*.md` cards, tier cards (every id `check_okf` loads from `.ai/{infra,platform,domains,modules}`, e.g. `.ai/infra/nodes/<n>/card.md`; an `okf:<id>` link is an edge; HOM-903); colour = domain, green border = verified, faded = deprecated, red dot on the node, amber badge in the reader and an entry in the „Przeterminowane” list = past `stale_after` (re-checked against the browser clock). Edges = card-to-card links in the body (cross-cutting cards such as quickstart add none, they would link everything) and dashed `superseded_by`. Other repo links open on GitHub (`REPO_URL`).
- Build: job `strona-okf` in CT 103 (`ct103-zadanie@strona-okf`, timer at :07 and :37, `User=claude`, sandbox drop-in `ct103-zadanie-strona-okf.conf`) runs `.ai/modules/wiedza/kod/budowa/strona-okf` from main-ro: `git archive` of the checked-out commit (never the working tree), finds the builder in `potrzeby.json` (need `builder`), builds and pipes `tar` over `ssh docker` into `/opt/wiedza/strona` via `.nowa/` + rename. Only when the SHA differs from `~/.local/state/homelab/strona-okf.sha`; `--force` rebuilds. Env for tests: `WIEDZA_STAN`, `WIEDZA_KATALOG`, `WIEDZA_CEL`.
- Serve: stack `wiedza` in CT 101 (`pve-op app-deploy wiedza`, class B, Renovate automerge + renowacja): nginx alpine as `1000:1000`, read-only, `cap_drop ALL`, 32 MB, `192.168.51.12:8175`. GET/HEAD only, CSP `default-src 'none'` + inline script/style. `/` page, `/zdrowie` build stamp, `/serwer` = nginx alive (container healthcheck); everything else 404.
- People: `https://lab.home:8175` with `import sso admin`. Agents: gate `http://192.168.51.25:8200/zdrowie/wiedza` (stamp) and `/zdrowie/wiedza-strona` (whole page, for the agent browser, see [agent-browser](agent-browser.md)). Smoke `wiedza` checks both; Gatus „Wiedza agentów” the stamp.
- No backup: `strona/` is rebuilt on the next run. First install order: `ssh pve-op mkdir-app 101 wiedza`, `.ai/modules/wiedza/kod/budowa/strona-okf --force` from the root of main-ro (creates `strona/` owned by claude; if Docker creates it first it is root-owned and the copy fails), then `deploy bramka` + `deploy smoke` (smoke reads the page through the gate; without the `/zdrowie/wiedza` route it gets 404 and `wdroz.py` rolls back), then `wdroz.py wiedza`. Tile and Gatus entry ship with `wdroz.py homepage` (CT 109).

## Rules
- Tests: `python3 .ai/platform/engine/okf/kod/test_zbuduj.py` (builder), `python3 .ai/modules/wiedza/kod/budowa/test_strona_okf.py` (job) (matrix type `wiedza`). Keep the page free of external URLs except GitHub links (test checks it) and keep `</` escaped in the JSON.
- A new card field the reader should show: add it in `build_data()` and the template, not in the cards.
