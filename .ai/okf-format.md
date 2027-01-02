---
type: Guide
description: Format of the homelab OKF knowledge cards (OKF v0.3) and the local modular-monolith extensions.
generated: {by: claude-code/homelab, at: 2026-12-31T19:50:28Z}
---
# OKF cards: format (HOM-179, HOM-185, HOM-450, HOM-451, HOM-455)

Minimal, agent-facing knowledge cards in `.ai/okf/`: one card per module, aspect or workflow. Goal: an agent reads one short card instead of exploring READMEs, code and Linear history. Cards are English (agent-facing, HOM-76); the unit `README.md` files stay the owner-facing Polish source. The cards follow the Open Knowledge Format v0.3 (spec: https://github.com/open-knowledge-format/open-knowledge-format/blob/main/SPEC.md, §8.1 allows `title` and `description` next to `okf_version` in the root index). The bundle root is `.ai/`: `.ai/index.md` carries `okf_version: "0.3"` and lists the entry points.

## Card format

File `.ai/okf/<id>.md`, at most 60 lines (about 1k tokens). `index.md` and `log.md` are reserved names.

```markdown
---
type: Module | Workflow | Policy | Guide   # OKF: the only required key
description: one sentence: what the card is for
domain: <domain>                      # .ai/domains/<domain>/domena.yaml, or cross-cutting
code_refs: [paths or globs this card covers]   # may be [] on a Guide
docs: [owner docs with the full story]
generated: {by: claude-code/homelab, at: YYYY-MM-DDTHH:MM:SSZ}   # last content change
stale_after: "YYYY-MM-DD"             # OKF lifecycle: re-check the card by then (start of day UTC)
---
# <Title>

## Facts        what is true now (hosts, ports, units, versions, limits)
## Do           commands and the order to run them
## Don't        rules and traps that cost a failure before
## Check        how to verify the result (one or two commands)
```

Optional OKF v0.3 keys: `title`, `tags`, `status` (`draft`, `stable`, `deprecated`), `verified` (list of `{by, at}`: a person or agent checked the card against the code; counts only while `at` ≥ `generated.at`), `sources` (`{id, resource}`). Actors are `<producer>/<version>` (`claude-code/homelab`, `service-facts/1`) or `<scheme>:<id>` (`human:pawel`). `code_refs`, `docs`, `service` and `domain` are homelab keys (also read by okf-agent-memory).

Rules:
- Facts, not history. No changelog, no issue narratives; Linear keeps those.
- One fact in one card. Link another card with a Markdown link whose target is relative to the file (from `okf/x.md` the target `agent-workflow.md`, from a service card `../../../okf/backup.md`; `/okf/x.md` resolves from `.ai/`) instead of copying. `[[wikilinks]]` are not links in OKF.
- A PR that changes a file in a card's `code_refs` updates the card in the same PR and sets `generated.at` to now (issue IDs live in git log; an issue list made every PR conflict on this line, HOM-351). Merges resolve a clash of two `generated:` lines with the `okf` merge driver (`.gitattributes`, newer one wins; see [agent-workflow](okf/agent-workflow.md)). Nothing in the card changed (pure refactor, test only): add the line `OKF-unchanged: <id>` to a commit message.
- After checking a card against the code, move `stale_after` about 90 days ahead (optionally add a `verified` event).
- Timestamps (SPEC §5, HOM-508): `generated.at` and `verified[].at` as a UTC date-time (`2026-11-23T14:00:00Z`); `stale_after` as a quoted date (`"2027-02-21"`, the start of that day in UTC; `okf validate` warns on the date-time form). A trivial edit (format, link repair) keeps `generated.at`.
- Path fields (`superseded_by`, `sources[].resource`) and links resolve from the file's directory; a leading `/` resolves from `.ai/` (SPEC §6). A repo file outside `.ai/` (`CLAUDE.md`, `renovate.json`) is not in the bundle: use its URL `https://github.com/pawellinkshell/homelab/blob/main/<path>`. A bare repo path is the v0.2 form and fails the check.
- Link concepts, not navigation: `index.md` and `log.md` are not concepts, so name them as a path in backticks.
- When a card grows past 60 lines, split it.
- Layout by domain (HOM-451): `domain` names one of the 7 event-storming domains (a context file such as `documents` counts under its `parent`), or `cross-cutting` for entry points (`quickstart`). `.ai/okf/index.md` has one section per domain, heading `## <name_pl> (`<domain>`)` plus `## Cross-cutting`. The index is generated (HOM-1113): `.ai/platform/engine/okf/kod/indeks.py` lists every card of `.ai/okf/`, the service folders and the four roots in its `domain` section (a module card in the domain whose `wiring.yaml` lists it), row `* [<name>](<path>) - <description>`; never edit it by hand, run `python3 .ai/platform/engine/okf/kod/indeks.py --write` after adding, moving or re-describing a card (without `--write` it checks and exits 1 on a difference; `check_okf` in `run_checks.py` fails on the same difference with that command). A new card also gets a row in [quickstart](okf/quickstart.md) when it answers a new kind of task.
- Link a new card from at least one related card (not only from the index or `quickstart`): a card without such a link is an orphan in the knowledge graph.
- Never secrets; names of tokens and paths only.

## Claims with code evidence (HOM-455)

A fact a card states about code can carry its evidence: a footnote reference `[^c-<name>]` in the body and a `sources` entry with the same `id`, the line range as a GitHub URL and a hash of those lines. A `sources` entry without `x-homelab-sha` is not a claim (memory cards cite issues that way).

```markdown
sources:
  - {id: c-port, resource: "https://github.com/pawellinkshell/homelab/blob/main/deploy/x/docker-compose.yml#L10-L14", x-homelab-sha: "0123456789ab"}
---
## Facts
- The UI listens on 8175.[^c-port]
```

- When a fact gets a claim (HOM-473, [decision](platform/decisions/claims-with-evidence.md)): only a fact that changes (version pin, flag, schedule, port, list of names) and has one clear line range in code; at most about 5 per card, first in cards of stacks Renovate bumps. No claim for history, prose or host state (cron, firewall).
- `resource` = `git remote get-url origin` without `.git` + `/blob/main/<path>#L<a>-L<b>` (`#L<a>` for one line), quoted (the `#`). `x-homelab-sha` = first 12 hex of sha256 over the lines (trailing whitespace stripped, joined by `\n`), quoted. One flow mapping per line, `id` first.
- No footnote definition line is needed (OKF does not require one; it costs a line of the 60). Every `[^c-…]` in the body (outside code fences) needs a claim, and every claim a reference.
- States: `ok` (zgodne: the range still hashes to the sha), `moved` (przesunięte: the same hash at another window of the same length in the file; the nearest wins), `changed` (do sprawdzenia: re-check the fact), `missing` (brak pliku).

Commands (`.ai/platform/engine/okf/kod/claims.py`, card = id like `backup`, `services/paperless`, or a path; none = all cards):
- `check [card ...] [--json]`: state of every claim; exit 0 all ok, 1 one not ok, 2 a structural error.
- `fix [card ...]`: rewrite the range of moved claims.
- `pin <card> <id>`: after re-checking the fact against the code (and editing the range or the fact if needed), store the hash of the current range.
- `verify <card> [--by <actor>]`: only when every claim is `ok`, append `{by, at}` to `verified` (one-line flow list) and write the ledger event `factory.okf_card.verified` (data: card, claims, sha = HEAD); a ledger error only warns.

## Moved cards

A card whose content moved keeps a pointer file: frontmatter `type`, `description`, `status: deprecated`, `superseded_by: <path relative to the card>`, `generated`, and one line naming the new place. No `code_refs` or `stale_after`; it is never stale and never drifts.

## Service folders (HOM-380)

Each service has one agent folder (name = the module or `deploy/<service>/`, English): a module agent reads `.ai/modules/<m>/` (`card.md`, `generated.md`, `agent/`), a platform or host agent reads these five files in `.ai/platform/services/<s>/agent/` (HOM-1137: tier card `card.md` without `service`/`domain`, `generated.md` written by `service_facts.py`), or, for an engine or compute unit, `card.md` and `generated.md` in `.ai/platform/engine/<s>/` or `.ai/infra/compute/<s>/` with the YAML files in its `agent/` (HOM-1794; one name in one root only, `check_okf.py`). A domain agent reads it instead of the whole repo. Cross-cutting cards (agent-workflow, host-access, network-ip, backup, secrets, token-economy) stay in `.ai/okf/`.

| File | Written by | Content |
|---|---|---|
| `card.md` | hand | OKF card as above, max 60 lines and, with `generated.md`, at most 14 KiB (HOM-517: over it the agent owns too much; split it or move a narrow part to an OKF card), a tier card without `service`/`domain` keys (HOM-1137), optionally a `## Glossary` section (terms of the service, one line each). Card id `modules/<m>` or `platform/services/<s>/agent` (waiver `OKF-unchanged: <id>`). |
| `generated.md` | `.ai/platform/engine/okf/kod/service_facts.py --write <service>` | Facts computed from `deploy/<service>/` (compose, `manifest.json`, `.env.example` names, never values), Homepage tiles that hit its ports or tailnet name, nightly backup lines for its `/mnt/crucial` folders; a host stack without compose (nightly-backup, pve-op) gets its manifest files, destinations and timers instead. Image names without tags or digests (Renovate bumps them without running checks). Frontmatter `generated: {by: service-facts/1, at: …}`: `--write` keeps `at` while the facts are unchanged and stamps now when they change; the check ignores `at` but needs one. The body links back to `card.md`. Never edit by hand. |
| `invariants.yaml` | hand | `service:` and `invariants:` list of `{id, why, check: {kind, ...}}`. Kinds: `env_equals {container, name, value}`, `env_items_exclude {container, name, pattern}`, `key_set {containers, key}` (dotted `environment.NAME` allowed), `ports_bound_to {ip}`. All kinds read the compose file, so a host stack has `invariants: []`. Optional `documented:` list of `{id, rule, enforced_by}`: rules no kind can check, with what enforces them today (not machine-checked). |
| `events.yaml` | hand | `service:`, `emits:` `{name, carrier, consumers}`, `consumes:` `{name, carrier, producer}`. Names `<context>.<noun>.<past verb>` in English (owner, HOM-438): context = key in the domain file (`mail`, `finance`, `backup`, `deployments`, `host-access`, `voice`); the pilot's `paperless.*` names stay until the old-name mapping (HOM-442). Carrier = what carries it today (file, folder, API). `status: proposed` marks an event no code writes yet (its carrier says what is missing); optional `ledger:` = the old ledger type it is imported as today. Consumers/producers: service folder, `service.container`, or `agent-ledger`/`agent-factory`/`owner`. |
| `agent.yaml` | hand | `service`, `domain` (platform, engine and infra agents only; a module's domain is in `wiring.yaml`, HOM-2008), `model`, `effort`, `context` (files pasted into the prompt), `reference` (files only named there, read on demand; HOM-1989), `workflows`, `mcp` (MCP servers the session may use besides `okf` and `claude_ai_Linear`; handoff denies the rest, HOM-381), `tools` (`read`, `host`), `write_paths`, `never`. `.ai/platform/engine/handoff/kod/kontekst` puts `context`, invariants, `write_paths` and `never` into the prompt. |

A task names its Bounded Context with a Linear label `Obszar/<x>` or an `Obszar: <x>` line; `.ai/orca/obszary.yaml` maps `<x>` to `{service: <folder>}` or `{domain: <domain>}` (HOM-381, the only mapping; `.ai/platform/engine/handoff/kod/test_kontekst.py` checks every target exists).

A domain shared by several services is a thin file `.ai/domains/<domain>/domena.yaml`: `domain:`, `services: [..]`, `glossary:` (term: one-line meaning). Service-specific terms stay in the card's `## Glossary`. Domains from the event storming (HOM-438/439, `.ai/domains/README.md`) add `name_pl`, `type` (core, supporting, generic), `contexts` (key → `name_pl`, `aggregates`, `owns` or `file`), `pivotal_events`, `upstream`, `downstream`, optional `relations` and, for core domains, process `invariants` (`id`, `aggregate`, `rule`, `enforced_by`; documented, not machine-checked); `services: []` until their service folders exist. A context file such as `documents/domena.yaml` names its domain in `parent:`.

Start context budget (HOM-1989): the block `kontekst` builds for one module, without agent memory, is at most 16384 characters and 8000 estimated tokens (characters / 2.1, or / 1.8 when more than 0.5% are Polish letters); over it `check_okf.py` fails, so shorten the files or move one from `context` to `reference`.

The YAML files use the subset `.ai/platform/engine/okf/kod/miniyaml.py` reads (anchors, aliases and `<<` merge keys work since HOM-486; no tags, no multi-line quoted scalars), so the checks run without PyYAML. `.ai/platform/engine/okf/kod/indeks.py` lists each agent `card.md` in `index.md` with the other tier cards.

## Agent memory (HOM-452)

`.ai/platform/decisions/<x>.md` (`type: Decision`, card id `platform/decisions/<x>`, `okf:platform/decisions/<x>`) records an owner decision; `.ai/platform/policies/<x>.md` (`type: Policy`, id `platform/policies/<x>`, `okf:platform/policies/<x>`) a durable agent rule from owner feedback. Required keys: `type` (must match the folder), `description`, `generated`, `sources` (list of `{id, resource}`; resource = HOM issue URL, a repo file as its GitHub URL, or a bundle path like `/okf-format.md`). `check_okf.py` also requires `domain` (a known domain or `cross-cutting`). Optional `title`, `status`, `governance: constraint`. Body: Decision = Context/Decision/Consequences; Policy = Rules/Why/Check. Each folder has an `index.md` (no frontmatter) listing its cards; `.ai/okf/index.md` links both. Both folders are class C: a session proposes a new or changed card in a PR (distill-session), never writes it directly; local Claude memory keeps only current task state. `okf search --for-path <file> .ai` (okf-agent-memory) returns Module, Decision and Policy cards that govern a file.

The folders are flat (no `<x>/card.md`). **Old place (T3b of HOM-867):** the cards of `.ai/okf/decisions/` and `.ai/okf/policies/` moved to `.ai/platform/`; since HOM-1029 the old files are pointer files (Moved cards), still listed in their `index.md`, and both old folders stay class C. A rule or decision changes only in `.ai/platform/`.

## Local extensions (modular monolith)

Epic HOM-867 (HOM-870). These are local extensions of OKF v0.3, not part of the spec; an OKF tool that does not know them still reads every card. `@/` and `okf:` are resolved by `.ai/platform/engine/okf/kod/refs.py` in `check_okf.py` and `check_links.py` (HOM-892); the tier scan and Invariant 1 are checked since T1b (HOM-871), compute facts in `generated.md` since T1c. The roots sit under `.ai/` (KROOT = `.ai`) next to `.ai/okf/`, which stays until its content moves (copy + pointer card, see Moved cards).

Tiers (a lower tier never depends on a higher one):

| Tier | Directories | Holds |
|---|---|---|
| 0 | `.ai/infra/`, `.ai/platform/` | hosts and network (`infra/nodes/<n>`, `infra/compute/<id>`); shared platform services, engine, policies, decisions |
| 1 | `.ai/domains/<d>/` | one domain: glossary, contexts, `wiring.yaml` (its modules; which module produces and consumes which event; bindings of its modules). Next to the domains: `.ai/domains/wiring.yaml` (bindings across domains) and the generated `_spiecie/` ([offers and needs](#offers-needs-and-bindings-hom-2145)) |
| 2 | `.ai/modules/<m>/` | one module (an app or service) |

Exemption: flow cards in `.ai/platform/flows/` are navigation maps; they may name tier-1 and tier-2 cards as steps through `okf:` refs. No other tier-0 card may.

Module file roles (`.ai/modules/<m>/`):

| File | Written by | Role |
|---|---|---|
| `card.md` | hand | OKF card (format above, at most 60 lines): contract and routing; `code_refs: [deploy/<x>/**]` points at the code (no second `manifest.json`) |
| `deploy-exception.yaml` | hand, only for a unit pve-op does not deploy | the reason, the smoke check or why there is none, the rollback doc; see deploy-exception.yaml below |
| `generated.md` | generator only | computed facts; never edit by hand |
| `agent/AGENT.md` | hand, only with an own agent | instructions of a module that has tasks the shared caretaker cannot do (firefly, homeassistant, paperless, poczta, zdrowie); every other module has no such file and lists `.ai/platform/standards/agent-factory/CARETAKER.md` first in `context` of its `agent.yaml` (HOM-2003). Form: `type: Agent`, `description`, H2 `Role`, `Steps`, `Escalate`; prohibitions stay in `agent.yaml` `never`. `check_okf.py` checks the form; files not yet converted are in `.ai/platform/engine/checks/kod/leaf_known.json`, which only shrinks (HOM-1989) |
| `agent/agent.yaml` | hand | engine-neutral contract (`model`, `context`, `reference`, `write_paths`, …), the platform contract read by `.ai/platform/engine/handoff/kod/kontekst`, `.ai/platform/engine/pr-flow/kod/affected-paths` and the hooks `macierz-akcji`, `straznik-odczytu`. **Reading order (HOM-928, HOM-1794):** `.ai/modules/<m>/agent/`, then `.ai/platform/engine/`, `.ai/infra/compute/`, `.ai/platform/services/`; the first found wins, with its `invariants.yaml` |
| `agent/events.yaml` | hand | events the module emits and consumes: `events.yaml` of Service folders without `consumers`/`producer` (Invariant 1) |
| `agent/invariants.yaml` | hand | checkable rules, kinds as in Service folders; `service_facts.py` checks them against `deploy/<s>/docker-compose.yml`, `<s>` = the module's `deploy/<s>/**` code ref, else `<m>` (HOM-992) |
| `skills/<s>/SKILL.md` | hand | a procedure loaded by path; NOT a Claude Code skill (never in `.claude/skills/`) |
| `kod/` | hand | the unit's code (moved from `deploy/<x>/` and `scripts/<x>/`) and its one Polish `README.md`; see Code next to the card |
| `deploy/DEPLOY.md` | hand | how the agent deploys the module: `type: Deploy`, `description`, H2 `Deploy`, `Verify`, `Rollback`, optional `Traps`; long one-time steps stay in `kod/README.md` (same check and list as `AGENT.md`) |
| `module.yaml` | hand, optional | own metadata that `deploy/<x>/manifest.json` does not carry (format: [module.yaml](#moduleyaml-runner-contract-t5)) |

**Code next to the card** ([decision](platform/decisions/code-next-to-card.md), HOM-1657). Every unit keeps its code in `kod/` next to its `card.md`: `.ai/infra/compute/<ct>/kod/`, `.ai/infra/updates/<x>/kod/`, `.ai/platform/services/<x>/kod/`, `.ai/platform/engine/<x>/kod/`, `.ai/modules/<m>/kod/`; one Polish `README.md` per unit is its owner documentation (no `docs/` folder since HOM-1874). `.ai/platform/engine/okf/kod/jednostki.json` maps every folder still in `deploy/` or `scripts/` to its unit and stage; `.ai/platform/engine/okf/kod/jednostki.py` (oracle `unit-map`) fails on an unmapped folder or a row whose folder is gone. A move, in one PR: code to `kod/`, `code_refs` and every reader of the old path (KORZENIE in `.ai/platform/services/pve-op/kod/pve-op` and `.ai/platform/services/smoke/kod/stosy.py`, `klasy.json`, `renovate.json`, `verifiability-matrix.json`, hooks, managed settings, host files listed in the stage issue), the map row deleted, docs into the README.

No `SOUL.md` (D7: that is the Orca chat bot persona). Never name a file `AGENTS.md` or `CLAUDE.md` inside these roots (class C patterns).

- **Anchor `@/`:** a path starting with `@/` resolves from the nearest ancestor directory of the file that contains a `card.md` (the module, domain or infra unit root); `@/agent/agent.yaml` in `.ai/modules/m/skills/s/SKILL.md` is `.ai/modules/m/agent/agent.yaml`. No such ancestor: the path is an error.
- **Id `okf:<root>/<path>`:** names a card across roots. `<root>` is `infra`, `platform`, `domains` or `modules`; it resolves to whichever of `.ai/<root>/<path>.md` and `.ai/<root>/<path>/card.md` exists; neither or both existing is an error. Example: `okf:infra/nodes/pve` → `.ai/infra/nodes/pve.md` or `.ai/infra/nodes/pve/card.md`. Only tier 0 has a root card: a bare `okf:infra` / `okf:platform` is `.ai/infra/card.md` / `.ai/platform/card.md` (id `infra`, `platform`); a `card.md` directly in `.ai/domains/` or `.ai/modules/` is an error (HOM-904).
- **Invariant 1: a module names events, not modules.** A module never names another module (tier 0 cards such as its compute card are fine); module-to-module relations go only through events (`<context>.<noun>.<past verb>`), and `consumers:` and `producer:` live only in the parent domain's `wiring.yaml` (D3), never in a module.
- **`modules:` in `wiring.yaml` is the only module-to-domain record** (HOM-2008): every `.ai/domains/<d>/` with a `domena.yaml` has a `wiring.yaml` with a top-level one-line list `modules: [a, b]` (`[]` when it has none), and each module is in exactly one of them. A module does not name its domain: no `parent:` in its `card.md`, no `domain:` in its `agent.yaml`. The index, `kontekst` and the hook `macierz-akcji` read the list; `check_okf.py` checks it.
- **Compute card contract** (`.ai/infra/compute/<id>/card.md`, for T1c): frontmatter `type: lxc | vm` (a local extension of the `type` list above, only for compute cards), `vmid` (Proxmox VMID), `node` (`okf:infra/nodes/<n>`), `ip` (from `.ai/infra/nodes/network/kod/README.md`). The host of a module = field `ct` of `deploy/<x>/manifest.json` → `.ai/infra/compute/<ct>`. The control plane on the hypervisors themselves (`compute/pve-control`, HOM-902) has `type: host` and no `vmid`: it is no guest, so no manifest points at it.

### module.yaml: runner contract (T5)

Specification (HOM-1015, T5 of HOM-867). `.ai/platform/engine/okf/kod/module_contracts.py` reads and validates every `module.yaml` on every change (called by `service_facts.py`, HOM-1023); `test_module_contracts.py` holds its values equal to the runners' lists and fails when an owner that may carry the file is named by a runner and lacks it (HOM-1024). The smoke runner (HOM-1027), the nightly backup (HOM-1031) and hoststats (HOM-1039) have switched: `module_contracts.py --write` generates the `moduly.json` of the first two and the marked block of `.ai/modules/homepage/kod/hoststats/dziedziny/wspolne.py` (`MODULE_*`; `aktualizacje.py` and `kopie.py` keep only `RUNNER_*` entries no owner can hold; `hoststats.update_tile` works only for a stack in CT 101 or 109). A `backup.dump` works only for a stack in CT 101; `before: a-b` is the function `before_a_b` of `immich-pbs-backup`. Until a runner's T5 PR merges, that runner keeps its own lists. Line numbers below show where each value lived at commit `e5e0d93`.

**Owner.** `module.yaml` sits next to the card of a module (`.ai/modules/<m>/`) or of a platform service (`.ai/platform/services/<s>/`). Its stack `<x>` is the one folder `deploy/<x>/` in the card's `code_refs`, and `<x>/manifest.json` must exist. An owner without a `deploy/<x>/**` ref may carry only `smoke` (stack = folder name of the owner), `provides`, `needs` and `panel`. An owner with several deploy folders (`updates`) or a folder without a manifest (`vaultwarden`) gets no `module.yaml`.

**Only what nothing else holds.** Never repeat `ct` or `targets` and file lists (`manifest.json`; `host_ops.target` is the one exception, a need checked in HOM-1987), the host address (compute card of `ct`), container names, ports published and bind mounts (compose; a check names the one port it probes, a `url` offer the one port it serves, and `state` names host folders because only it says who owns them), or tile names and links (`.ai/modules/homepage/kod/config/services.yaml`). `LXC_TILES` (`.ai/modules/homepage/kod/hoststats/hoststats.py:78`) is per CT, not per stack, and is not part of this file. Data only: no commands or code, except the `command` of a `job` offer. `custom` and `before` name a function or step that the runner defines. Never name another module (Invariant 1). An unknown key or value is an error.

| Key | Meaning | Source today |
|---|---|---|
| `smoke.checks[]` | `name` (report label) and `kind`: `gate` (`path` under the gate's `/zdrowie/`) and `http` (`port`, `path` on the stack's CT), both with optional `body` (a text or a list of texts that must all appear), `ignore_case`, `status` (a number or a list), `accept` (request header) and `json` (the answer must be JSON); `json` (`path` under `/zdrowie/`; optional `field`, also `a.b`, with exactly one of `is`, `warn_from`, `fail_above`, and a `hint`); `gate-read` (`paths` on the gate port `e2e.port` with the agent token, `{name}` from `smoke.known`; exactly one of `count` = the field that must be above 0 and `bytes` = how many bytes to ask for at most; any non-empty answer passes); `probe` (the stack's `host_ops.probe` through `ct101-op`; today only a mail server: its folder list must hold `INBOX`); `containers` (optional `ct` when it is not the stack's, optional `link` {`service`, `host`}: a restart loop of `service` while CT 101 cannot reach `host` is WARN); `wyoming` (`port`, `want`); `units` (`unit`, optional `oneshot`; host = the manifest's single target); `skip` (`why`: always SKIP); never `custom` (`fn`): the validator still accepts it until HOM-2204, but `smoke.py` does not start with it, so its tests fail | `kontrakt()` in `.ai/platform/services/smoke/kod/smoke.py` |
| `smoke.known` | known objects a `gate-read` check searches for (never secrets) | `known()` in `smoke.py` |
| `smoke.dns` | the stack's `.home` name; AdGuard must answer it with the address of CT 101 | `adguard_home_name()` in `smoke.py` |
| `smoke.gate` | the gate must let `read` through and refuse every one of `writes` (`method`, `path`, optional `body`: a nonexistent object or an invalid body, harmless if it got through); optional `search` (`path`, `body`), the one POST that reads. Needs `e2e.port` | `BRAMKA` in `smoke.py` |
| `smoke.login` | login test of the account `agent-e2e`: `protocol` (`formularz-csrf`, `nextauth`, `basic`, `json-post`) and `port`, or `none: <reason>`; optional `name` when it is not the stack | `LOGOWANIE`, `logowania()` in `smoke.py` |
| `smoke.e2e` | `port` (gate), `expect` (regex in the page snapshot), optional `name` (page label when it is not the stack: `panel` for `homepage`) and `write_probe: false` (the page cannot send the write probe), or `none: <reason>`. A page of an owner with a stack also runs after its deploy; without a stack only on the timer | `STRONY`, `STOSY`, `BEZ_E2E`, `.ai/platform/services/smoke/kod/e2e.py:50`, `:353`, `:361` |
| `deploy.mode` | `auto` (renowacja deploys Renovate and other merges), `after-owner-merge` (the owner merges Renovate PRs, then deployed like the rest), `manual` with `why`; required for a stack or component of `.ai/platform/services/pve-op/kod/policy.toml`, forbidden otherwise. A `[deploy]` component that is not `manual` is deployed after every merge that is not Renovate-only (`KOMPONENTY`), whether it says `auto` or `after-owner-merge` | `AUTO`, `SCALENIA`, `KOMPONENTY`, `RECZNE`, `.ai/platform/services/smoke/kod/renowacja.py:72`, `:75`, `:78`, `:84` |
| `backup.pbs[]` | `folder` (below `/mnt/crucial`), `id` (PBS backup id), `archive`, `keep`: `long` or `media` (numbers stay in the runner), `order`, optional `required: true` (missing or empty folder is an error and a failed copy stops the run; without it an empty folder is skipped and a failure only sets the exit code), optional `before` (named step run first; its failure sets the exit code, the copy still runs) | `.ai/platform/services/nightly-backup/kod/immich-pbs-backup:25`, `:33`, `:38`, `:56` (paperless, with the export at `:61`), `:86`, `:108` |
| `backup.offsite[]` | `folder`, optional `optional: true` (sent only when not empty), `exclude` (folders below it) | `SOURCES`, `OPTIONAL_SOURCES`, `EXCLUDES`, `.ai/platform/services/nightly-backup/kod/kopia-poza-domem:55`, `:57`, `:58` |
| `backup.dump` | `kind: postgres` (`db` = database and user in compose service `db`, optional `files` {`service`, `path`} tarred with it), `order` | `STACKS`, `.ai/platform/services/nightly-backup/kod/zrzuty-baz:43` |
| `hoststats.name` | display name in the update rows | `STACK_NAMES`, `.ai/modules/homepage/kod/hoststats/dziedziny/aktualizacje.py:319` |
| `hoststats.update_tile` | `true`: the stack has its own `/api/updates/<x>` tile over all its compose containers; optional `pinned` {compose service: reason shown} | `CONTAINER_TILES`, `PINNED_BY`, `aktualizacje.py:35`, `:64` (`CONTAINER_TILES_109`, `:41`, follows from `ct`) |
| `hoststats.dump_name` | short name of the stack's dump on the dumps tile; required with `backup.dump` | `DUMPS_NAMES`, `.ai/modules/homepage/kod/hoststats/dziedziny/kopie.py:27` |

Full example, `.ai/modules/paperless/module.yaml`:

```yaml
smoke:
  checks:
    - {name: API, kind: gate, path: paperless, status: [200, 302, 401, 403]}
    - {name: wyszukiwanie, kind: gate-read, paths: ['/api/documents/?page_size=1&query={query}'], count: count}
    - {name: MCP, kind: http, port: 8130, path: /health, body: '"ok"'}
    - {name: MCP bez tokenu, kind: http, port: 8130, path: /mcp, status: 401}
  known: {query: umowa}
  e2e: {port: 8202, expect: Paperless}
  gate:
    read: '/api/documents/?page_size=1'
    writes:
      - {method: DELETE, path: /api/documents/0/}
      - {method: POST, path: /api/tags/, body: '{}'}
      - {method: PATCH, path: /api/documents/0/, body: '{}'}
  login: {protocol: basic, port: 8000}
deploy:
  mode: manual
  why: 'the image migrates its database at start'
backup:
  pbs:
    - {folder: dokumenty, id: documents-auto, archive: documents.pxar, keep: long, order: 20, before: paperless-export}
  offsite:
    - {folder: dokumenty}
hoststats: {name: Paperless-ngx}
state:
  owns:
    - /opt/paperless
    - /mnt/crucial/dokumenty
  shared: []
  databases:
    - {service: db, kind: postgres, dump: none, restore_tested: null}
    - {service: terminy, kind: sqlite, dump: none, restore_tested: null}
```

#### Risk, state, publishing and host commands (HOM-1986)

HOM-1990: `migrates` and the databases with `dump: pre_deploy` reach `moduly.json` of smoke, where `wdroz.py` acts on them, and the dump list also `moduly.json` of `ct101-op` once that component ships `pre_deploy_dump.py` (HOM-2156); `published.py` of metryki writes `publish` and `tile` into the generated block of `stan.py`; `check_isolation.py` reads `state.owns` and compares `host_ops` with pve-op and `policy.toml` (it also reads `panel.tailnet` and `provides`, HOM-2147); the remaining fields are read only by the validator. A non-empty `migrates` needs at least one database with `dump: pre_deploy`, `rollback: files+dump`, a stack in CT 101, and `mode: manual` until each of those databases has `restore_tested`. The one exception is `accepted_risk` (it replaces the proof, never the dump), and it does not count for firefly and paperless: the owner wants a real restore there (HOM-1991). `databases` of `immich` does not cover its Power Tools container, which was never checked: read that as unknown, not as none. Each section is optional, only for an owner with a stack; inside a section „yes” means required. An unknown key or bad value stops the generator with the file and field name.

| Field | Type | Required | Meaning | Example |
|---|---|---|---|---|
| `deploy.migrates` | list of compose services | no | services whose new image changes the database: `wdroz.py` dumps before it and never rolls back after it; `[]` = checked, none; no key = not recorded yet | `[app]` |
| `deploy.rollback` | `files` or `files+dump` | no | what a full rollback needs: only the stack files, or also a database restore | `files+dump` |
| `deploy.ct` | CT number of `CT_IP`, quoted | no | the CT of a stack deployed by hand (`mode: manual`), only when its manifest has no `ct`: pve-op refuses one in the manifest of a component (HOM-2176). A need or offer of a docker network or a mount compares it | `"109"` |
| `deploy.accepted_risk` | mapping | no | a risk the owner accepted for this deploy mode | the four fields below |
| `deploy.accepted_risk.issue` | `HOM-<n>` | yes | where the decision is recorded | `HOM-1984` |
| `deploy.accepted_risk.scope` | `patch`, `minor` or `major` | yes | highest update level the acceptance covers | `minor` |
| `deploy.accepted_risk.why` | text | yes | the risk and why it is accepted | `"no dump right before a deploy"` |
| `deploy.accepted_risk.review_by` | date `YYYY-MM-DD` | yes | when to look at it again; a past date is not an error, it must not turn other PRs red | `2027-03-22` |
| `state.owns` | list of absolute paths, may be `[]` | yes | host folders this module is responsible for (a handover subfolder may be in another module's `shared`); a named volume is `/var/lib/docker/volumes/<project>_<volume>` | `[/opt/firefly]` |
| `state.shared` | list of absolute paths, may be `[]` | yes | folders outside `owns` that the module mounts and others use too, as wide as the real mount; never a path with another module's name (Invariant 1): such a mount is debt and stays out of the list, and so do system files that hold no module data (`/etc/localtime`, `docker.sock`) | `[/mnt/crucial/media/muzyka]` |
| `state.databases` | list, may be `[]` | yes | databases with data worth restoring; a Redis or Valkey queue or cache is not listed | the fields below |
| `state.databases[].service` | compose service | yes | the service that holds the database or writes its file | `db` |
| `state.databases[].kind` | `postgres`, `sqlite`, `clickhouse` or `influxdb` | yes | engine | `postgres` |
| `state.databases[].dump` | `none` or `pre_deploy` | yes | `pre_deploy` (only `postgres` or `sqlite`, only with `deploy.migrates`, one database per service): a dump is taken right before a new image of a `migrates` service, and no dump = no deploy. This is what the contract accepts; `pre_deploy_dump.py` of smoke decides what it can dump, and `sqlite` support there comes with HOM-2156, so no module may use that pair before it; `none`: no dump (nightly copies are in `backup`) | `none` |
| `state.databases[].path` | absolute path | only for `sqlite` with `pre_deploy` | the main database file inside that service's container | `/data/navidrome.db` |
| `state.databases[].files` | `{service, path}` | no | folder in that service's container with the files the database points to; copied in the same dump (only with `dump: pre_deploy`) | `{service: app, path: /data}` |
| `state.databases[].restore_tested` | `null` or `{date, issue, version}` | yes | the last restore test that really ran: day, the issue with the evidence (counts and statuses only) and the restored app version; `null` = never | `{date: 2027-01-10, issue: HOM-1990, version: 6.7.15}` |
| `publish[].name` | one word, unique in the file | yes | name that `tile.from` points to | `summary` |
| `publish[].schema` | integer from 1 | yes | version of the file's shape (below) | `1` |
| `publish[].path` | `<file>.json`, no folder | yes | file inside the module's own folder `/opt/pub/<module>/` | `summary.json` |
| `publish[].max_age` | number with `m`, `h` or `d` | yes | how long the data counts as fresh | `26h` |
| `publish[].sample` | path below the module folder | yes | example file in the repo: JSON up to 8 KiB, with `schema` equal to the entry's and `generated_at` | `kod/summary.sample.json` |
| `tile.title` | text up to 120 characters | yes | tile heading | `Finanse` |
| `tile.view` | `lines`, `key-value` or `table` | yes | how Homepage draws it | `key-value` |
| `tile.from` | a `publish[].name` | yes | the file it shows | `summary` |
| `tile.link` | URL path | no | where a click leads | `/finanse` |
| `host_ops.target` | `ct<n>` or `pve` | yes | guest or host the commands run on | `ct101` |
| `host_ops.read` | non-empty list of `pve-op` commands | no | commands that change nothing | `[status, logs, app-diff]` |
| `host_ops.write` | non-empty list of `pve-op` commands | no | commands the agent may run alone; `app-rollback` restores **files only** | `[app-deploy, app-rollback]` |
| `host_ops.owner_consent` | non-empty list of `pve-op` commands | no | commands that need the owner's consent every time | `[db-restore]` |
| `host_ops.files` | non-empty list of exact paths `/opt/<module>/stan/<name>.jsonl`, `target: ct101` | no | state logs `ssh docker-op czytaj` may print; generated into `.ai/infra/compute/docker/kod/moduly.json` (HOM-2123) | `[/opt/pytania/stan/przejecia.jsonl]` |
| `host_ops.probe` | `{kind: dovecot, service: <compose service>, users: <exact path under /opt/<module>/>}`, `target: ct101` | no | `ssh docker-op sonda <module>` without a probe file: `doveadm` in the service's container for the first user of `users`; `users` is never printed | `{kind: dovecot, service: dovecot, users: /opt/poczta/webmail/sekrety/webmail.passwd}` |

```yaml
deploy:
  mode: manual
  why: "the image migrates its database at start"
  migrates: [app]
  rollback: files+dump
publish:
  - {name: summary, schema: 1, path: summary.json, max_age: 26h, sample: kod/summary.sample.json}
tile: {title: Finanse, view: key-value, from: summary, link: /finanse}
host_ops:
  target: ct101
  read: [status, logs, app-diff]
  write: [app-deploy, app-rollback]
  owner_consent: [db-restore]
```

**Two different rollbacks.** `app-rollback` puts back the stack's **files** and never touches data, so the agent may run it alone. A database restore (`db-restore`) overwrites data written since the dump, so it **always needs the owner's consent**, each time; the validator rejects it in `read` and `write`. `host_ops` only describes needs: what is allowed is decided by `policy.toml`, and a command listed here may not exist there yet.

**Publishing: write rules.**

- A module mounts only **its own subfolder**, `/opt/pub/<module>:rw`. Mounting the whole `/opt/pub:rw` is forbidden: it would let one module overwrite another's file.
- The file is replaced **atomically**: write a `tmp` file in the same folder, then `rename` it over the old one, so a reader never sees half a file.
- Only fields on the module's allow-list; no tokens, personal data or document content. The module masks amounts itself.
- The file carries `schema` and `generated_at` (ISO 8601 time of the data, not of the write). Raise `generated_at` only when every source was read; after a partial failure keep the old one and add `error` with the reason.
- Limits: file up to 8 KiB; `lines` up to 8 lines, `key-value` up to 12 pairs, `table` up to 6 × 20; one text up to 120 characters. The validator checks the size of the sample; the reader checks the limits per view and shows an error above them.
- Content by view: `key-value` has `pairs` (`[[name, value], …]`), `lines` has `lines` (`[text, …]`), `table` has `rows` (`[[cell, …], …]`); every value is a string.

**Publishing: read rules.** The reader is `metryki-stan` (`.ai/modules/metryki/kod/stan.py`, HOM-1992), for stacks in CT 101; its list of expected files (`PUBLISHED`) is generated from `publish` and `tile` by `.ai/modules/metryki/kod/published.py --write`, next to its reader and outside the generator below; `check_isolation.py` fails on every run when it differs (HOM-1996), so run the command after a change of `publish` or `tile`. Up to `max_age` after `generated_at` the tile is normal. After `max_age` Homepage shows the last value greyed, with its age. After 3 × `max_age`, for a missing file, an `error` field or a bad schema it shows an error, never zero. Without `generated_at` the freshness is unknown. A new field keeps the `schema` number, a breaking change raises it; the reader accepts N and N-1.

**How runners read it.** No runner reads `.ai/` at run time (the nightly backup runs on `pve`, `hoststats` in a container, smoke from `/usr/local/lib/homelab-smoke`). `module.yaml` is the source; a generator in `.ai/platform/engine/okf/kod/` writes a data file under the runner's `deploy/` folder, installed by that runner's manifest or kept inside an installed file (the Homepage manifest is at the `pve-op` limit of 40 files, `MAX_FILES`, `.ai/platform/services/pve-op/kod/pve-op:194`). The generated file is committed in the same PR, so a change that reaches a live runner has that runner's merge class and deploy path. `.ai/platform/engine/okf/kod/service_facts.py` (run on every change) fails, never only warns, when a `module.yaml` or a generated file changed and they differ. The generator rejects `..`, absolute folders and characters unsafe in a shell, an `id` or `folder` declared twice among the `pbs` or among the `offsite` entries, and a `custom` or `before` name the runner does not define. A runner whose data file is missing or unreadable fails; it never runs with fewer entries. `service_facts.py` takes the backup facts of module copies from the generated data, not by parsing the scripts; only the runner's own entries are still read there.

**One place per entry.** A runner switches in one PR (D9, no mixed mode): from then on every entry of an owner that can carry `module.yaml` comes from it, and the same key written by hand in the runner fails a test. Entries without such an owner stay in the runner: stacks and hosts with no module or platform-service card (`adguard`, `bramka`, `langfuse`, …), `updates`, `vaultwarden`, and copies no single owner writes (`/mnt/crucial/media`, used by several modules; `/mnt/crucial/zrzuty`; `/mnt/szybki`). Their `order` shares the number line of `backup.pbs`.

**No `module.yaml`.** The owner adds nothing to any runner, and that is no error by itself: a module without `module.yaml` and without code in `deploy/` is invisible to the runners (no generated entry, no warning), as is an archived folder without a manifest. A stack or component of `policy.toml` whose owner can carry `module.yaml` is the exception: once the smoke runner has switched, the generator fails without its `smoke` and `deploy`. A module without deploy code that has checks today (`homeassistant`) needs a `module.yaml` with `smoke` only before the smoke runner switches.

#### Offers, needs and bindings (HOM-2145)

A unit says in its own `module.yaml` what it offers (`provides`), what it needs (`needs`) and how it wants to be shown (`panel`), and must not name another unit (a rule; this script does not check it). The common parent joins the two in a `wiring.yaml`; `module_contracts.py --write` turns the bindings into files. All three keys are optional, and so is `render` (below). Besides the owners above, a unit of `.ai/platform/engine/`, `.ai/infra/compute/`, `.ai/infra/nodes/` or `.ai/infra/updates/` may have a `module.yaml` with only these four keys and `state`; it gives the runners nothing.

**Leaf or parent.** `check_isolation.py` sees names, addresses and paths, not that code knows another product's data model when the address comes from a variable, so review judges this rule (HOM-2147). A module may be a client of a product's standard protocol through a declared need (the Home Assistant websocket, OIDC, the read-only Docker API). Logic on the data of sibling modules belongs to their parent, `.ai/domains/<d>/kod/`.

`provides[]` has `name` and `kind`:

| Kind | Fields | The consumer gets (a mount only with `services`, else the path) |
|---|---|---|
| `url` | `port`, optional `path`, `health`, `scheme` (`http` when absent, `https`, `ws`, `wss`), `host` (a name or IP; when absent the address of the unit's CT), `tailnet` (the public name in the tailnet, one word) | `<scheme>://<host>:<port><path>`, `health` on the same base, `tailnet` unchanged; with `services` only the address |
| `folder` | `path` (a folder of `state.owns` or below one), `mode` (`ro`, `rw`), `format` (text, not empty) | the folder as a mount |
| `file` | `schema`, `path` (`<x>.json`), `max_age`, `sample`, as in `publish` | `/opt/pub/<unit>/<path>`; its folder as a mount |
| `report` | `path` (a file in a folder of `state.owns` or below one) | its folder as a mount |
| `job` | `command`, `schedule` (systemd `OnCalendar`), optional `persistent` (`true`: a run missed while the host was off is made up; absent = `false`) and `delay` (random delay, seconds; absent = 0) | the fields given, only in a collection |
| `network` | `network` (name of the docker network) | the network as an external one |
| `code` | `path` (an existing file or folder of the unit, relative to it, nothing hidden) | its path from the repo root, for code that runs from the repo |

A `folder` offer, or the folder of a `report`, is never a whole `/opt/<stack>`: it holds `.env`.

`needs[]` has `name` and `kind`: `url`, `folder` (+ `mode`), `file` (+ `schema`), `report`, `network`, `code`, `secret`, or `collection` (+ `of`: an offer kind except `network` and `code`, many offers of one kind; or `panel`, the `panel` entries of units). A need with `services` (compose services of the unit) is met in the container, a need without them in code that runs from the repo; `network` requires `services`, `code` forbids it. A `network` need with one service may have `alias`, the name (one word) under which others reach that service in the network (HOM-2176). A mounted need (`folder`, `file`, `report`, a `collection` of these) has `services` and `target`, the container path, or neither.

`panel`: `title`, `group`, `icon`, `view` (`admin`, `dom`), optional `offer` (an own `url` offer), `tailnet` (the public name in the tailnet, one word) and `readme` (a file of the unit). A collection `of: panel` gathers these entries (HOM-2178).

`render` (HOM-2151): files the unit draws itself from what it gets, for a format only it knows. It needs a non-empty `needs`.

```yaml
render: {script: kod/render.py, files: [services.yaml, dom/services.yaml]}
```

- `script` is a `.py` file of the unit; `files` are distinct paths below `.ai/domains/_spiecie/<stack>/`, nothing hidden, never one of the four names in the table below.
- `module_contracts.py` runs the script in the unit's folder, with and without `--write`, once all contracts and bindings are valid and no error was found up to this unit; any error means that no file changes. The script reads JSON `{"needs": <content of potrzeby.json>, "catalog": <content of katalog.json>}` from stdin (an empty one is `{}`) and prints one JSON object `{file: text}` with exactly the names in `files`, LF line ends. It may read the files its `code` needs name. It writes no file and does not read `_spiecie/`, whose copy may be stale. Standard library only, the same output for the same input and files, at most 20 seconds.
- A script that fails, runs too long or prints anything else is an error, and no file changes. The error never shows what the script printed.

**Bindings.** `wiring.yaml` has a list `bindings` of `{need, offer}`, `{need, offers: [...]}` or `{need, offers: all}` for a collection, and `{need, secret}`.

- In `.ai/domains/<d>/wiring.yaml` a name is `<module>/<name>` of a module in `modules:`. `exports` lists the offers other domains may use.
- In `.ai/domains/wiring.yaml` a name is `<unit path below .ai>/<name>` (`infra/compute/socket/read`). It holds what no single domain can bind: bindings between different domains, and every binding where the need or the offer belongs to a unit outside the domains, its secrets too. A row that fits in one domain is an error, and an offer of a module in a domain must be in that domain's `exports`; `offers: all` is free of both rules. A collection `of: panel` takes only `offers: all`: in the root every unit with a `panel`, in a domain only its modules.
- `secret` is a place, never a value: `{env: NAME}` in the `.env` of the stack for a need with `services`, `{file, key}` otherwise. The validator never prints the value of `secret`, nor the text of a file that does not parse; it does print other wrong fields and unknown keys.
- Errors include: an unknown kind, a binding without a matching need or offer, a binding outside the common parent, a need bound twice or not at all, a need with `services` for a folder, file, report or network from another CT (a mount and a docker network stay in one CT; the CT is `ct` of the manifest, else `deploy.ct`; none is an error too), a `url` offer without `host` in a CT that `CT_IP` does not know.

**Generated files**, `.ai/domains/_spiecie/<stack>/` (`<stack>` = folder name of the consumer; a unit without needs has no folder):

| File | Holds |
|---|---|
| `docker-compose.override.yml` | needs with `services`: `POTRZEBA_<NAME>_URL`, `POTRZEBA_<NAME>_TOKEN` (`${VAR:?…}` from `.env`), mounts, networks with their aliases. `app-deploy` installs it; for a stack deployed by hand the person who deploys copies it next to `docker-compose.yml` |
| `env.example` | names of the `.env` variables the override reads (no leading dot: pve-op refuses hidden files) |
| `potrzeby.json` | needs without `services`: address, path with the provider's `ct` (any CT; the code reaches it itself), a `code` path without `ct`, a secret as its `file` and `key`; each entry has its `kind` |
| `katalog.json` | each collection: a list of `{unit, offer, ...}`, a path with the provider's `ct`; a mounted one has no `ct` and lies in `<target>/<unit>-<offer>` (`<unit>` = folder name of the provider). A `panel` row has `offer: panel`, the fields of `panel` with `readme` as a path in the repo, and in place of its `offer` that offer's `url`, `health` and `tailnet` (the panel's own `tailnet` wins) |
| each of `render.files` | what the unit's own script printed for it |

Never edit them by hand. Once all contracts and bindings are valid, the script without `--write` reports a difference (a rendered file changed by hand too) and every file it neither generates nor finds in `render.files`; `--write` removes such a file. `_spiecie` and `wiring.yaml` next to the domain folders are no domains: a domain is a folder with `domena.yaml`.

Example (all names invented):

```yaml
# .ai/modules/archive/module.yaml
provides:
  - {name: store, kind: url, port: 8000, path: /api}
# .ai/modules/mail/module.yaml
needs:
  - {name: document-store, kind: url, services: [web]}
  - {name: store-key, kind: secret, services: [web]}
# .ai/domains/<d>/wiring.yaml
bindings:
  - {need: mail/document-store, offer: archive/store}
  - {need: mail/store-key, secret: {env: ARCHIVE_TOKEN}}
```

### deploy-exception.yaml: a unit pve-op does not deploy (HOM-2017)

A unit whose code runs somewhere but is not in `.ai/platform/services/pve-op/kod/policy.toml` gets one hand-written `deploy-exception.yaml` in its root folder, wherever its card sits (`pve-op` keeps it in `agent/`). The key is the folder, never the name: `.ai/platform/engine/langfuse` and `.ai/infra/compute/langfuse` are not the stack `langfuse`. There is no shared list. Write „nothing is installed on a host” in `policy.none` only when it is true for every file in `kod/`: `pr-etykiety` reads this phrase and then drops the label `do-wdrożenia` of a merged PR (HOM-2216), and `etap2` and `pr-utworz` ask for no deploy plan (HOM-2276). The phrase must end the line, and the gate reads the record from `origin/main`: merge the record of a new unit before the PR that relies on it.

```yaml
policy:
  none: 'why pve-op does not deploy this unit'
  deployed_by: 'how a change reaches the place it runs'
smoke:
  stack: orca         # the smoke.STACKS name that covers it
  # or, never both:
  # none: 'why there is nothing to check, and what proves it instead'
rollback: .ai/platform/engine/raport/kod/README.md   # the README.md or DEPLOY.md that describes it
```

`module_contracts.py` (`load_exceptions`) rejects: a record outside the root folder of a unit; a unit whose `kod/` is the folder of a stack or component in `policy.toml`; a missing, unknown or empty key; both or neither of `stack` and `none`; a stack that is not in `smoke.STACKS`, or whose checks are all `NOP:` (they always SKIP); a rollback file that does not exist or has another name.

`smoke.none` means **no check, justified**. It is not a passed check: the review matrix does not fail it, and the audit page shows the reason in a neutral colour, never green. A check that can only SKIP still counts as no check, so write `none` instead of adding one.

## Checks

`.ai/platform/engine/checks/kod/check_okf.py` (run by `run_checks.py`) fails on: missing frontmatter keys above, the v0.2 keys `updated` and `moved_to`, a v0.2 `sources[].resource` path (from the repo root or outside `.ai/`), a `generated`/`verified` event without an actor and a UTC instant, a `status` outside the list, a `superseded_by` or relative `.md` body link that resolves to no file, `.ai/index.md` without `okf_version: "0.3"`, a sub-`index.md` or `log.md` with frontmatter, a card over 60 lines, a card missing from `index.md`, a `code_refs` entry that matches no file, a changed file whose card did not change (no `OKF-unchanged`), a card past `stale_after` that the change touches, a card without a known `domain` or listed outside its domain's index section, a claim footnote without its `sources` entry or the reverse, a claim resource that is no line range in this repo, a claim not `ok` (changed, moved, missing) when the change touches its card or its evidence file. It warns on a claim not `ok` that the change does not touch (always for `PR_AUTHOR=renovate[bot]`), when `stale_after` is within 14 days, or past on an untouched card, and on an orphan card (no link from another card; indexes, `cross-cutting` cards and deprecated cards do not count) and prints the advisory `okf validate .ai --scorecard` summary when `~/.local/bin/okf` exists (`OKF_SCORECARD=0` turns it off). The OK line ends with trust tiers (like knowledge-compiler `vault-lint`): verified (a `verified` event at or after `generated.at`), unverified, deprecated. Memory cards (both places, HOM-1013) fail on a type that does not match the folder, missing `sources`, a non-URL resource that is not a tracked file, or a card missing from the folder index; a `card.md` below `.ai/platform/policies/` or `.ai/platform/decisions/` fails too. For service folders it also fails on a missing one of the five files, a YAML file that does not parse or lacks `service: <folder>`, and a card `domain` without `.ai/domains/<domain>/domena.yaml` listing the service.

Local extensions (HOM-892): `check_okf.py` also reads every `.md` under `.ai/infra`, `.ai/platform`, `.ai/domains` and `.ai/modules` for the bundle and body-link rules, and fails on an `@/` or `okf:` body link, `superseded_by`, `code_refs` or `docs` entry that does not resolve (no `card.md` ancestor, no card or two, no file); `check_links.py` fails on such links in any Markdown file.

Tiers (HOM-871): `check_okf.py` loads `.ai/infra/**/card.md`, `.ai/platform/**/card.md`, `.ai/domains/<d>/card.md` and `.ai/modules/<m>/card.md` as cards (id `<root>/<path>` as in `okf:`; same frontmatter, 60-line, `code_refs` and drift rules, `@/` expanded; listed by `.ai/platform/engine/okf/kod/indeks.py` in `.ai/okf/index.md` (HOM-1113), no `domain` key required). It fails when a file under `.ai/modules/<A>/` names another module (`okf:modules/<B>`, `.ai/modules/<B>/` or a relative link there; one error per file and module), on `consumers`/`producer` keys in a module's `agent/events.yaml`, on a domain without `wiring.yaml` or its one-line `modules:` list, on a module in no such list or in more than one, on a listed name without a module card, on `parent:` in a module's `card.md` or `domain:` in its `agent.yaml` (HOM-2008), on a domain with modules but no `card.md`, on a domain card without `.ai/domains/<d>/domena.yaml` (until T7), and on a `wiring.yaml` naming in `producer`/`consumers` a module outside its own `modules:`. Empty roots pass.

`.ai/platform/engine/okf/kod/service_facts.py` (run by `run_checks.py` on every change) fails when `generated.md` differs from what `deploy/` gives (fix: `python3 .ai/platform/engine/okf/kod/service_facts.py --write <service>`) and the change (diff against `HOMELAB_BASE` or `main`) touches its inputs (`deploy/<service>/`, Homepage `services.yaml`, `.ai/platform/services/nightly-backup/kod/`, `.ai/platform/engine/okf/kod/`, the service folder); otherwise, and always for `PR_AUTHOR=renovate[bot]`, it only warns. A broken `invariants.yaml` rule (service folder or module) and a `module.yaml` that breaks its [format](#moduleyaml-runner-contract-t5) always fail.

## Use

- Start with [quickstart](okf/quickstart.md) (task → card); `.ai/okf/index.md` lists every card by domain with a one-line hook. Read only the cards the task touches.
- Read READMEs or code only for the detail a card does not give, and use ranges (`grep -n`, `sed -n a,bp`).
- Skill: `.claude/skills/okf/SKILL.md`.
