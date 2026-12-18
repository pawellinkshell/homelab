# Agent skills (SKILL.md): research synthesis and homelab gap analysis

Date: 2026-11-28. Repo state: worktree `stingaree`, branch `pawellinkshell/skill-authoring-research`, base `0b3a4a8`. Read-only on the repo.

## 0. Corpus and caveats

| Kind | Count | Notes |
|---|---|---|
| Web pages | 2 | agentskills.io spec (undated, fetched 2026-11-28); addyosmani/agent-skills (fetched 2026-11-28) |
| Medium/Substack articles | 36 | 2025-12-20 → ~2026-11-27; most authors not identifiable; 3 dates estimated from "N days ago" |
| Videos with transcript | 13 | 11 in batch 1 + 2 (RoboNuggets 08-03, 10-05) in batch D; auto-generated transcripts |
| Videos without transcript | 9 | listed in §0.1; **not used for any rule** |

All inputs are second-hand summaries. Many articles recap the same Anthropic sources, so "N sources agree" overstates independence. Recaps are counted but treated as weaker.

### 0.1 Gap: 9 videos without transcripts

| Date | Channel | Title | Why it matters |
|---|---|---|---|
| 2026-06-29 | AI Engineer | Building Great Agent Skills: The Missing Manual | likely primary practitioner talk on authoring; would fill the thin Apr–Jul period |
| 2026-07-14 | AI Engineer | Don't Ship Skills Without Evals — Philipp Schmid, Google DeepMind | primary eval source; only relayed second-hand |
| 2026-07-18 | Ben AI | How to Actually Build Claude Skills like a Pro | creator tutorial |
| 2026-08-26 | Ben AI | Building Claude Skills Just Got 10x Easier | probably skill-creator update |
| 2026-09-19 | Nate Herk | How to Build Codex Skills Better than 99% of People | Codex side of portability |
| 2026-10-01 | Simon Scrapes | Everything You Know About Skills IS OUTDATED | likely a "prune for new models" take |
| 2026-10-06 | Ben AI | Anthropic Just Revealed 8 New Rules for Building Great Claude Skills | probably the same Anthropic guide as RoboNuggets 10-05 |
| 2026-10-28 | Jay E RoboNuggets | Anthropic Just Shipped Claude 2.0 | harness news, relevance unknown |
| 2026-11-23 | Jay E RoboNuggets | Anthropic's Engineers Stopped Building AI Agents | probably relays "build skills not agents" |

The two AI Engineer talks are the most important gap: the eval rules (R17–R19) rest on articles and retellings, not on the DeepMind talk itself.

## 1. Timeline

### P1 — Launch and concept (2025-12 → 2026-01)
Sources: Anthropic talk "Don't Build Agents, Build Skills Instead" (2025-12-08), "What Are Agent Skills?" (12-20), "Complete Tutorials…" (01-22), "Skills vs MCP vs Prompts…" (01-31), agentskills.io spec.
- Established: skill = folder with SKILL.md + optional scripts/references/assets; progressive disclosure (metadata ~100 tokens → body <5k tokens → files on demand); scripts as tools whose source never enters context; MCP = connectivity, skill = procedure; when NOT to make a skill (one-off, highly variable, fast-changing).
- Open questions named by Anthropic itself: evals, trigger reliability, versioning, dependencies.
- Noise: bulk-cloning "230+ skills" (01-22) — later treated as a supply-chain anti-pattern.

### P2 — Practical authoring recipe (2026-02 → 2026-05)
Sources: "Complete Guide to Building Skills for Claude" (02-11, paraphrase of Anthropic's guide), Nate Herk (02-27), Simon Scrapes (03-13), k6 case study (04-10), "Explained Simply" (04-24), Tahir (05-15), "9 Tips" (Thariq recap, 05-17), IBM/Google career talks (low value).
- Added: description = what + when + trigger phrases; negative triggers; ask the model when it would use the skill; test taxonomy (should-trigger / should-not / functional / baseline); 20–50+ skills = context bloat; no README inside the skill folder.
- Added (Thariq): gotchas as highest-signal content; don't state the obvious; avoid railroading; config/memory outside the skill dir; PreToolUse usage telemetry; on-demand hooks.
- Added (creators): interview-driven creation; watch-and-fix loop; debug table (wrong steps → SKILL.md, missing context → reference, repeated mistake → rule, not triggering → description); binary-assertion loop with keep/reset (Simon Scrapes); measured skill-vs-skill comparison (k6).
- Overturned: Dec 2025 "skills do not sync across surfaces" → Feb "write once, run everywhere" (still partly false for API vs Claude Code frontmatter, see P4). "Be specific and prescriptive" (Feb) vs "avoid railroading" (Thariq) — resolved later as "match strictness to fragility".

### P3 — Consolidation: real expertise and determinism (2026-07 → 2026-09)
Sources: IBM "MCP vs Skills" (07-07), "Why Skills Matter" (07-10), RoboNuggets "6 NEW rules" (08-03), "5 Claude Tricks" (08-07), IBM "5 Best Practices" (08-10), Shailesh Sharma (09-06), "AI Agents (06)" (09-21).
- Added: spec limits as a checklist (64/1024); "pushy" descriptions because models under-trigger; build from real expertise, not LLM boilerplate; "run, not see" wording; money/policy logic in code; one skill = one job (~20 skills, not 200); output format + "avoid" list; first supply-chain numbers (~4,000 skills audited).
- New direction (RoboNuggets 08-03, relaying Thariq): stronger models need fewer rules, more judgment; examples narrow the solution space; thin routers instead of giant files.
- Thin period: the two key primary talks (06-29, 07-14) are missing.

### P4 — Skills as engineering artifacts and supply chain (2026-10 → 2026-11-12)
Sources: RoboNuggets "10 NEW rules" (10-05), "Stop Repeating Prompts" (~10-23), "Agentic AI Engineer" (10-16, low), "5 Best Practices" (10-27), "Writing Better Agent Skills" (10-28), "book-to-skill" (10-29), "3 NEW Rules" (11-01), "Are Agent Skills Overrated" (11-07), "4 Habits" (11-08), "Skills Never Fire" (11-09), "Skills That Work" (11-10), "Part 12" (11-10), Lydia Hallie (11-12), SkillSpector (11-12).
- Added: degrees of freedom per step; TOC for files >100 lines; references one level deep; critical content in the first ~100 lines; per-model testing; must-never-break rules → hooks, not ALL CAPS; ownership and revision per run; regression cases incl. unrelated prompts; instruction vs enforcement; explicit skill binding in agent definitions; one default, not a menu; output contracts; cross-surface frontmatter incompatibility; `allowed-tools` pre-approves rather than restricts; side effects behind `disable-model-invocation`; trigger-test protocol (fresh sessions, change only the description, score selection separately from adherence); security scanning with CI gates.
- Overturned: Hallie: IMPORTANT/NEVER now cause worse results; CLAUDE.md/skills hold only what the model cannot see; `/doctor prompt-audit` to prune. Skeptic (11-07): small SWE gains, 92/98 skills with no effect — "more skills is better" is challenged.

### P5 — Evidence, measurement and pruning (2026-11-14 → 2026-11-27)
Sources: "What Are AI Agent Skills?" (11-14), Pocock workflow (11-16), SkillEvaluator (11-16), "Dependencies Now" (11-17), "Build Once" (11-17), "Skill Engineering Playbook" (11-17), "Prompt Stitching" (11-18), "4-Stage Code Health" (11-19), "98% → 100%" (~11-20), RoboNuggets Code Mode (11-20), "8 Skills I Use" (11-24), RoboNuggets "NEW Rules of Claude Code" (11-24), "How I Measure Quality" (~11-25), "Your Agents Skills Are Dependencies" (~11-26), Hype Kevin / Uber (11-27).
- Added: paired with/without trials against a noise baseline (Uber, SkillEvaluator, Santosh); trigger sets with near-miss negatives and a train/held-out split, thresholds ≥2/3 positives, ≤1/3 negatives; k=3 reruns, pass^k plus neighbour spot-checks; static quality score ≠ lift (ρ 0.14); prune absorbed skills (Uber: 4 of 11 kinds within noise); Chesterton's fence; completion gates and honest PENDING/blocked status; pinned commits + manifest for third-party skills; `allowed-tools` not gated by workspace trust; `!` command injection; dual-maintenance trap; tiny single-purpose skills chained with human gates (Pocock).
- Overturned: "skills always help"; emphatic instructions; "a 'When to use' heading in the body helps triggering" (Santosh: the body cannot cause its own load).

**Net direction:** from "write a skill for everything, be exhaustive" → "few skills from real expertise, a description that fires (and stays quiet), a lean body with gotchas, scripts for exact steps, hooks/permissions for must-hold rules, and evals that prove lift — re-run on model change, delete when absorbed."

## 2. Consolidated rules

Enforceable: **Y** = a static check can verify it; **P** = partly (shape only, or needs an eval run); **N** = judgment only.

| ID | Rule | Why | Strength (sources) | Conf. | Enf. |
|---|---|---|---|---|---|
| R01 | Frontmatter spec-valid: `name` 1–64, `[a-z0-9-]`, no leading/trailing/double hyphen, equals folder; `description` 1–1024; file named exactly `SKILL.md`; extra keys only where the target surface accepts them | discovery depends on it; the API rejects Claude Code-only keys | 8: agentskills.io; addyosmani; IBM 5BP (08-10); Part 12 (11-10); Santosh (~11-25); 5BP (10-27); Tahir (05-15); SimpleTech (11-17) | high | Y |
| R02 | Description says **what** and **when**, in users' words (Polish here), third person, trigger words first | only name+description load at startup; listing is truncated (1,536 chars, unverified) | 14: spec; addyosmani; Feb guide; Nate Herk; IBM 5BP; Shailesh; 5BP; RoboNuggets 10 rules; 4 Habits; Never Fire; Level Up; Part 12; Hype Kevin; Santosh | high | P |
| R03 | Negative boundary ("Not for …") when a neighbour skill or near-miss exists | over-triggering hurts; a wrongly loaded skill can lower quality | 6: Feb guide; Shailesh; Stop Repeating; Never Fire; 4-Stage; SkillEvaluator | med-high | P |
| R04 | Slightly "pushy", no keyword stuffing | under-triggering is the common failure | 3: IBM 5BP; Level Up; Why Skills Matter. Contra: 4-Stage "<60 words" | medium | N |
| R05 | SKILL.md < 500 lines / ~5k tokens; must-know content in the first ~100 lines | long bodies lose the middle; partial reads | 500: 11 (spec; addyosmani; Nate; IBM; Shailesh; Level Up; Part 12; RN 10 rules; 3 NEW; Uber; Santosh). 100-line: 2 (3 NEW, RN 10 rules) | high / low | Y |
| R06 | References one level deep, linked from SKILL.md as "read X when Y"; pre-decision rules stay in SKILL.md; TOC on references >100 lines | nested refs read partially or not at all | 8: spec; addyosmani; Shailesh; Stop Repeating; Writing Better; Part 12; RN 10 rules; 3 NEW | high | P |
| R07 | Don't state the obvious; re-prune on model change | wasted context; new models absorb generic advice | 8: 9 Tips; IBM 5BP; RN 6 rules; RN 10 rules; Hallie; RN 11-24; Uber; Overrated | high | N |
| R08 | Gotchas section from real failures; each rule traceable; root cause confirmed before a rule becomes permanent | highest-signal content; speculative rules become noise | 7: 9 Tips; IBM 5BP; Shailesh; 5BP; Writing Better; Playbook; 4 Habits | high | P |
| R09 | Build from real expertise, not generated boilerplate | generated bodies give generic mush | 6: IBM 5BP; Shailesh; 5BP; Writing Better; Nate; Feb guide. Contra: book-to-skill, skill-creator | high | N |
| R10 | Strictness matches fragility; one default, not a menu | over-constraining new models is a bug; under-constraining fragile steps too | 8: Feb guide; 9 Tips; IBM 5BP; Level Up; Part 12; RN 10 rules; 3 NEW; Writing Better | high | N |
| R11 | Exact/fragile work in a script the skill says to **run**; stdlib, actionable errors, short stdout, own tests | determinism; script source stays out of context | 11: Anthropic talk; spec; addyosmani; IBM 5BP; Shailesh; 5BP; Writing Better; Part 12; 4 Habits; Uber; k6 | high | P |
| R12 | Must-hold rules → hooks, permissions, checks, CI; no ALL-CAPS emphasis | prose is advisory; caps worsen compliance on new models | 8: Hallie; RN 10 rules; 98→100; Writing Better; Part 12; Uber; Stop Repeating; RN 11-24 | high | Y (caps lint) |
| R13 | Multi-step: checklist, validation loop, retry cap, legal blocked/pending exit | prevents loops and fabricated success | 7: Feb guide; 3 NEW; RN 10 rules; Part 12; k6; 4 Habits; 98→100 | high | P |
| R14 | Output contract (fixed sections, status line, schema when machine-read) | consumers and graders need stable output | 5: Writing Better; Why Skills Matter; Stop Repeating; addyosmani; Pocock | medium | P |
| R15 | One job per skill, no overlap, small catalog, disable unused | each description is always-on context; overlap mis-routes | 9: Why Skills Matter; 4 Habits; Writing Better; Your Agents Skills; 9 Tips; Feb guide; SkillEvaluator; Playbook; addyosmani | high | P |
| R16 | Single source of truth; others link | stale copies override correct ones | 5: Playbook; Part 12; addyosmani; RN 6 rules; Stop Repeating | med-high | P |
| R17 | Trigger evals: ≥3 should, ≥2 should-not (near-miss), fresh sessions, ≥3 runs; train/held-out split | "never fires" is the commonest failure; naming the skill bypasses discovery | 9: Feb guide; Simon Scrapes; Never Fire; 4 Habits; 5BP; Stop Repeating; addyosmani; Santosh; SkillEvaluator | high | P |
| R18 | Prove lift: paired with/without runs, same snapshot/model, blind judge or frozen checks, noise baseline; keep only skills beating noise; re-run on model change | average lift is small; absorbed skills; static scores barely correlate | 11: Uber; SkillEvaluator; Santosh; Level Up; Part 12; RN 10 rules; 4 Habits; 5BP; Overrated; Anthropic talk; Yaroslav | high / medium (method) | P |
| R19 | Binary assertions frozen before scored runs; regression set; k=3 on change; spot-check neighbours | subjective checks can't be scored | 6: Simon Scrapes; Playbook; Santosh; addyosmani; Stop Repeating; 5BP | med-high | P |
| R20 | Skills as code: Git, PR review, owner, revision per run, delete outdated rules | maintainability, traceability | 5: Stop Repeating; Writing Better; Anthropic talk; 9 Tips; SimpleTech | high | P |
| R21 | Third-party skills are dependencies: read every file, pin commit, manifest, scan, re-review | Snyk ToxicSkills: 36.82% flawed, 13.4% critical, 76 malicious (dataset-specific) | 10: IBM 5BP; 5BP; Shailesh; SkillSpector; SimpleTech; Your Agents Skills; Build Once; Explained Simply; Part 12; Dec 2025 article | high | Y |
| R22 | Side effects user-invoked only or gated; minimal `allowed-tools`; review `!` injection | `allowed-tools` pre-approves, not gated by workspace trust | 6: Level Up; Pocock; Never Fire; Part 12; SimpleTech; Nate | med-high | Y |
| R23 | Corrections → smallest durable place; usage telemetry; prune unused/absorbed — Chesterton's fence first | skills go stale as models improve | 7: Nate; 4 Habits; 9 Tips; Uber; Hallie; RN 6 rules; Playbook | high | P |
| R24 | Declare prerequisites and runtime | a skill without its CLI is an unexecutable card | 5: RN 10 rules; 4-Stage; Stop Repeating; Dec 2025 article; Part 12 | medium | P |

### 2.1 Disagreements between sources

| Topic | Positions | Resolution used here |
|---|---|---|
| Body size | spec: <500 lines/<5k tokens; Level Up: ~100 lines; Playbook: ~1,200-token core; Feb guide: <5,000 words; 3 NEW: critical in first 100 lines | hard 500 lines; soft ≤150; front-load. "Words" is likely a paraphrase error |
| Description length | spec 1,024; 4-Stage "<60 words"; Part 12: listing truncated at 1,536 | ≤1,024 hard; trigger words first |
| Prescriptive vs free | Feb guide: exact commands; Thariq: avoid railroading; RN 08-03: rules → judgment; 5 Tricks: new models read literally | strictness by fragility (R10), verify per model |
| Examples | Feb guide/Tahir: give examples; RN 08-03: examples narrow; Playbook: enum anchors high ROI | examples for format/fragile anchors only |
| Rule phrasing | Playbook: numbered negative rules; 5 Tricks: positive phrasing; Hallie: no emphasis | specific negative rule fine; emphasis not |
| "When to use" in body | addyosmani, Why Skills, 4-Stage templates include it; Santosh: useless for triggering | triggers belong in description |
| Auto-discovery vs binding | most: description; Writing Better: bind explicitly | both (our CLAUDE.md/AGENTS.md name must-use skills) |
| Testing vs scripting | IBM: "can't test your way to trust"; Simon/Uber: test | script must-be-right parts, test fit and lift |
| Generated skills | skill-creator, book-to-skill vs IBM/Shailesh/5BP | generate scaffolding only |
| Value of skills | creators: big gains; Overrated/Santosh: small or null; SkillEvaluator: lift in 72.8% | measure per skill |
| Cadence | "review weekly, audit monthly" (01-31) | arbitrary; event-driven instead |

### 2.2 Unverified numbers (do not quote as fact)
~20% activation with vague descriptions (Simon Scrapes); Vercel 56% unused skill; Snyk ToxicSkills 3,984 / 36.82% / 13.4% / 76; SkillsBench +16.2 pp / +4.5 pp SWE; SWE-Skills-Bench 92/98 null; skill-smell >99% of 238; SkillEvaluator ρ 0.14, 72.8%; "98→100": 61.8 / 93.1 / 98.8 / 100%; Claude Code system prompt cut >80%; listing truncation 1,536 chars, 25,000-token compaction budget, `head -100` preview; k6 −36% tokens; Uber >5,300 skills, 91% win, −32% cost; Hallie 14% / 89%; cost test $2.77 / $4.60 / $6.28; Feb guide 90% trigger target; star counts.

## 3. Gap analysis of the homelab repo

### 3.1 Inventory
- `.claude/skills/`: `frontend-design` (Anthropic copy, pinned `41bbe19d…`, Apache-2.0), `kryterium-test-najpierw`, `linear-triaz` (wrapper → `.ai/orca/boty/homelab/skills/linear-triaz/`), `model-routing`, `okf` (+`references/cards.md`), `systematic-debugging`, `verification-before-completion`, `writing-plans` (3 Superpowers adaptations pinned in `NOTICE-superpowers.md:3`).
- `.ai/orca/boty/homelab/skills/`: `homelab-bramka`, `homelab-przebiegi`, `homelab-status`, `linear-triaz` (each with `references/` and `evals/`); copied to the bot **without** `evals/` (`scripts/orca/README.md:77`).
- Evals: `evals/<case>/{case.yaml (schema_version "1.1"), prompt.md, graders/*.md}` for okf, systematic-debugging, writing-plans, kryterium and the 4 bot skills. **No runner or CI hook found**; format resembles `claude plugin eval` (unverified).
- `scripts/checks/`: 13 checks, **none for skills**.
- `deploy/claude-code/managed-settings.d/10-wspolne.json:2-10`: claude.ai skill sync off, 6 built-in skills off (R15).
- `AGENTS.md:7`: Codex reads skills by name from `.claude/skills/<name>/SKILL.md` (explicit binding).
- Max SKILL.md 86 lines (`model-routing`); 0 ALL-CAPS emphasis words.

### 3.2 Per rule

| Rule | Status | Evidence | Fix |
|---|---|---|---|
| R01 | partial | names = folders (`.claude/skills/*/SKILL.md:2`); no linter in `scripts/checks/` | `check_skills.py` (§4c) |
| R02 | partial | good: `okf/SKILL.md:3`, `systematic-debugging/SKILL.md:3`, `writing-plans/SKILL.md:3`, `linear-triaz/SKILL.md:3`. Weak: `verification-before-completion/SKILL.md:3` (no what, no Polish phrases); `frontend-design/SKILL.md:3` (no "Use when") | rewrite verification description; frontend-design is vendored (`SOURCE.md` "Do not edit") → accept |
| R03 | partial | only `writing-plans/SKILL.md:3` ("Not for a one-file fix"), `linear-triaz` ("Never changes…") | add "Not for …" to okf, systematic-debugging, verification, model-routing |
| R04 | met | "even if Linear is not named" (`writing-plans:3`), "even if they only say „zrób A2”" (`kryterium:3`) | – |
| R05 | met, unenforced | max 86 lines | linter: error >500, warn >150 |
| R06 | partial | `okf/SKILL.md:10` conditional link (good); `linear-triaz/SKILL.md:9-10` two-hop chain | document the exception or link `kryteria.md` directly |
| R07 | partial | `model-routing/SKILL.md:64-68` status/measurement prose | move status to Linear/card; run `/doctor prompt-audit` after model changes |
| R08 | partial | `systematic-debugging/SKILL.md:12-18`, `writing-plans/SKILL.md:12-17` are gotchas in all but name; okf, verification, model-routing have none | name a `## Gotchas` section; feed from review FAILs and memories |
| R09 | met | Superpowers rewritten with homelab specifics; kryterium from repo workflow | – |
| R10 | met | kryterium strict on evidence (`:24-27`); writing-plans "Size the plan to the change" (`:19`) | – |
| R11 | met | `scripts/okf/service_facts.py` (`okf:9`), `scripts/agent/kryteria-dowody` (`kryterium:10`), `.ai/platform/services/smoke/kod/wdroz.py` (`writing-plans:16`) | – |
| R12 | partial | enforced: `check_okf.py`, `check_pr_ci_claim.py`, `check_stopka.py`. Prose only: verification gate (`verification:12-17`), kryterium 3-attempt cap (`:27`), debugging "three failed fixes" (`:17`) | Stop/PreToolUse hook for "done/green" claims without a fresh `run_checks` |
| R13 | met | kryterium steps + cap + `zablokowane` (`:12-30`); debugging stop (`:17`) | – |
| R14 | partial | kryterium template (`:38-47`); others state returns only in description | add "Output" section to systematic-debugging and writing-plans |
| R15 | met, unenforced | 8 skills; built-ins off; mild overlap verification ↔ CLAUDE.md | overlap heuristic in linter |
| R16 | partial | `model-routing/SKILL.md:9` "keep both in sync" with `docs/model-routing.md` | skill = single English source; docs summarise and link |
| R17 | partial | evals for 4/8 project skills + 4 bot skills; only negative case `writing-plans/evals/literowka-bez-planu`; no trigger-rate runs | `evals/triggers.yaml` per skill + runner |
| R18 | missing | only token cost measured (`.ai/okf/agent-hooks.md:22`: 309→807) | paired runs; `evals/results.md` |
| R19 | partial | graders per case, `expected_outcome` in `case.yaml`; no k-runs, no gate | k=3 on change via runner |
| R20 | met | Git; `.claude/**` class C (CLAUDE.md „Changes to the repo”) | record skill SHA in eval results |
| R21 | partial | pins in `NOTICE-superpowers.md:3`, `frontend-design/SOURCE.md:4`; no manifest, no scan | `SOURCES.json` or `metadata.source/commit/license`, checked by linter |
| R22 | met/partial | no `allowed-tools`, no `!` injection; writing-plans posts to Linear, kryterium commits (intended, low risk) | linter blocks `allowed-tools`/`!` unless allowlisted |
| R23 | missing | no usage telemetry, no pruning process | Skill-use log + quarterly prune review |
| R24 | partial | kryterium Linux-only (`:35`, mentions a Windows laptop — outdated since WSL 2026-11-28, `agent-hooks.md:17`); okf binary checked by `stanowisko-check` | `compatibility:` / "Requires" line |

### 3.3 Per-skill review

| Skill | Score | Top issues |
|---|---|---|
| kryterium-test-najpierw | 9/10 | long description (~830 chars) containing process; `:35` outdated Windows-laptop note; no with/without run |
| okf | 8/10 | no negative boundary; no gotchas; no should-not-trigger eval; dense step 1 (`:8`) |
| systematic-debugging | 8/10 | no "Not for…"; output contract only in description; overlap with verification |
| writing-plans | 8/10 | good negative eval; no plan output template |
| linear-triaz (wrapper) | 7/10 | two-hop chain; wrapper has no evals; bot evals not shipped |
| verification-before-completion | 6/10 | thin description; no evals; must-hold rule in prose (hook candidate); overlaps CLAUDE.md |
| frontend-design | 6/10 | vendored description without "Use when"; no evals; supply chain fine (pinned, licensed) |
| model-routing | 5/10 | reference tables, not a procedure; dual source with docs; stale-prone status `:64-68`; no evals; longest (86 lines) |
| bot skills (homelab-status etc.) | 8/10 | strong Polish triggers and out-of-scope; evals exist but not run in CI |

## 4. Proposal

### 4a. Rule block for `claudeMd` (English, 13 lines)

The worktree copy of `10-wspolne.json` has **no `claudeMd` key**, but the installed `/etc/claude-code/managed-settings.d/10-wspolne.json` does (HOM-735). Rebase on current `main` before editing; append as a new section:

```
## Skills (HOM-xx)

Before you create or change a skill (any `SKILL.md`), read the guide `.ai/okf/policies/skill-authoring.md` in the `homelab` repo (outside it: the local homelab clone, or `gh api repos/pawellinkshell/homelab/contents/.ai/okf/policies/skill-authoring.md -H 'Accept: application/vnd.github.raw'`).
- Make a skill only for a repeated procedure that needs knowledge the model lacks; one job per skill.
- `name` = folder name (lowercase, hyphens, ≤64). `description` ≤1024 chars: what it does, when to use it in the user's own words (Polish too), and what it is not for.
- Body under 500 lines, aim for 150; rules needed before a decision stay in `SKILL.md`; detail goes to `references/`, one level deep, linked as "read X when Y".
- Write only what the model would get wrong: gotchas from real failures, no generic advice, no ALL-CAPS emphasis.
- Exact or fragile steps: a script the skill says to run. Rules that must always hold: a hook, permission or check, not prose.
- Every skill has evals: at least 3 should-trigger and 2 should-not-trigger prompts plus 1 behaviour case; compare runs with and without the skill before merge and after a model change.
- Third-party skills: read every file, pin the commit, record source and license beside the skill.
- Run `python3 scripts/checks/run_checks.py` (skill linter) before the PR.
```

The GitHub owner slug in the `gh api` fallback is a guess — verify with `gh repo view` before merging.

### 4b. Where the guide lives

**Verified:** `10-wspolne.json` is installed to `/etc/claude-code/managed-settings.d/` on all three instances (`deploy/claude-code/README.md:80-97`): CT 104 via `homelab-repo-sync` from `origin/main` (~5 min); CT 103 and laptop by the owner. It applies to every project, so the text must not assume the cwd is the homelab repo. Laptop: clones under `~/orca/workspaces/homelab/*`. CT 103: repo is the work dir. CT 104: a `homelab-repo-sync` checkout exists (README:84).

**Uncertain:** clone path on CT 104 and outside Orca on the laptop; `gh` auth on CT 104; whether the repo is private; whether HOM-735 is on `main`.

**Recommendation:** OKF policy card `.ai/okf/policies/skill-authoring.md` (English, ≤60 lines, `check_okf`, `code_refs: [.claude/skills/**, .ai/orca/boty/*/skills/**, scripts/checks/check_skills.py]`), plus `.ai/okf/policies/skill-evals.md` for the eval recipe. Optional later: a thin `skill-authoring` skill that points to the card. A new key in the shared settings file must also be documented in `deploy/claude-code/README.md` (guarded by `scripts/agent/test_przycinanie_ustawien.py`); `claudeMd` itself should already be there after HOM-735.

**Outline:**
1. When to make a skill (vs CLAUDE.md line, OKF card, script, hook, Orca workflow); when not.
2. Layout and frontmatter (spec + allowed Claude Code extras; Codex via `AGENTS.md`; bot skills).
3. Description recipe (what / when / user words incl. Polish / not-for), one good and one bad example.
4. Body recipe: goal, steps with checks and retry cap, gotchas, output contract, blocked status; strictness by fragility; no caps.
5. References and scripts: one level, "read X when Y", TOC >100 lines, "run", stdlib, tests.
6. Enforcement ladder: prose → script → check → hook → permission.
7. Evals: case format, `triggers.yaml`, with/without protocol, k=3, results file.
8. Third-party skills: read, pin, manifest, license, re-review.
9. Maintenance: corrections → smallest place; usage log; prune with Chesterton's fence; re-run on model change.
10. Pre-PR checklist mapped to linter codes.

### 4c. Checks and evals

**`scripts/checks/check_skills.py`** (class C; scans `.claude/skills/*/` and `.ai/orca/boty/*/skills/*/`; tests in `test_check_skills.py`; wired into `run_checks.py`):

| Code | Severity | Check |
|---|---|---|
| S01 | error | file named exactly `SKILL.md`; frontmatter parses |
| S02 | error | `name` matches `^[a-z0-9]+(-[a-z0-9]+)*$`, ≤64, equals folder |
| S03 | error | `description` 1–1024 chars, no XML tags |
| S04 | warn | description has a trigger cue (Use/Użyj/when/gdy) |
| S05 | warn | no negative boundary while another description overlaps ≥30% of content words |
| S06 | error/warn | body >500 lines error; >150 warn |
| S07 | error/warn | relative links resolve (error); reference linking another reference (warn) |
| S08 | warn | reference >100 lines without a TOC |
| S09 | warn | ALL-CAPS emphasis words |
| S10 | error | `allowed-tools` or `!` injection outside an allowlist |
| S11 | warn | non-spec frontmatter keys outside the Claude Code extras allowlist |
| S12 | error | vendored skill (LICENSE/SOURCE.md/NOTICE) without a 40-hex commit pin |
| S13 | warn → error | no `evals/`; later: `evals/triggers.yaml` with ≥3 should, ≥2 should_not |
| S14 | warn | README.md in a skill folder; empty `scripts/` |
| S15 | warn | script without shebang or exec bit |

**Eval approach:**
1. Keep `evals/<case>/` for behaviour; add `evals/triggers.yaml` per skill: `should` (≥3, reworded, Polish) and `should_not` (≥2 near-misses from neighbour skills), labels written first; 60/40 split once ≥10 prompts.
2. Trigger runner (`scripts/agent/skill-trigger-eval`, class B): fresh `claude -p --model sonnet --output-format stream-json` per prompt in a clean worktree, 3 runs; loaded = Skill tool call or Read of that `SKILL.md`; pass = should ≥2/3, should_not ≤1/3. Run on every PR that touches a skill (advisory first).
3. Lift: per behaviour case 3 pairs with vs without (skill off via `skillOverrides` in a temp settings file), same model/snapshot; frozen graders + blinded Opus pairwise judge; 1 identical pair for noise. Keep if it beats noise or saves ≥20% tokens at equal grades. Record skill SHA, model, date, k, W/L/T, tokens, cost in `evals/results.md`.
4. When: triggers per skill PR; lift after merge via an Orca agent-eval-style workflow, after each default-model change, quarterly prune review using usage counts.
5. Budget: Sonnet runs, Opus judge only; bounded retries (clean-workflow P2).
6. Bot skills: `evals/` are stripped on deploy, so run them from the repo.

## 5. Gaps and open questions
- 9 videos without transcripts, including the two most relevant primary talks (06-29 "Missing Manual", 07-14 "Don't Ship Skills Without Evals").
- Most Medium authors unknown; 3 article dates estimated.
- No runner found for the existing `evals/` folders; how they run today is unknown.
- `claudeMd` (HOM-735) is in the installed laptop file but not in this branch's `10-wspolne.json`.
- CT 104 repo path, `gh` auth and GitHub owner slug unverified.
- Harness details (1,536-char listing, reserved words in names, `/doctor prompt-audit`) come from articles; verify against current Claude Code docs before making them linter errors.
