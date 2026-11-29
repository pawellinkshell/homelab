# Summaries: YouTube videos on agent skills (batch 1)

Caveats: transcripts are auto-generated (some machine-translated, e.g. "Karpaty" = Karpathy, "Claw Code" = Claude Code, "Cloud" = Claude). Model names (Opus 5.5, Fable 5.2) are quoted as the speakers say them. All claims are speaker claims unless noted.

## 2025-12-08 · AI Engineer · Don't Build Agents, Build Skills Instead – Barry Zhang & Mahesh Murag, Anthropic (CEvIs9y1uog)
Relevance: high (foundational, from the skill authors).
- Anthropic speakers define a skill as "organized collections of files that package composable procedural knowledge", i.e. a folder. Simplicity is deliberate: version in Git, share via Drive, zip for a team.
- Rationale: agents are "brilliant but lack expertise" (the tax-professional analogy). Skills give consistent domain procedure. Thin scaffolding (bash + filesystem) plus skills replaces per-domain agents.
- Structure: SKILL.md (core instructions + directory of the rest) plus scripts, assets, references. Scripts act as tools. Example: Claude kept rewriting the same Python to style slides, so they had Claude save it inside the skill "for its future self". Code is self-documenting, modifiable, and stays out of context until needed.
- Progressive disclosure: only metadata (name/description) is in context at runtime, so hundreds of skills fit. The agent reads the rest of SKILL.md when needed, then other files.
- Skill types seen after 5 weeks, "thousands of skills": foundational (Anthropic document skills, Cadence scientific skills), partner skills (Browserbase/Stagehand, Notion), enterprise and team skills (Fortune 100, dev-productivity teams teaching code style). Non-technical staff (finance, legal, recruiting) also author them.
- Skills complement MCP: MCP supplies connectivity, skills supply expertise and orchestrate several MCP tools. Pattern: agent loop + runtime + MCP servers + skills library.
- Roadmap, stated as open questions rather than shipped features: treat skills like software with testing/evals (does it trigger at the right time, is output quality on par), versioning and lineage, explicit dependencies on other skills, MCP servers and packages. Skills may take weeks or months to build and maintain.
- Sharing and continuous learning: skills as transferable procedural memory, so "anything Claude writes down can be used by a future version of itself". The `skill-creator` skill lets Claude write skills. Goal: "Claude on day 30 better than day 1".
- Vs earlier: baseline source. It already names evals, triggering reliability and versioning as unsolved. Later videos (Simon Scrapes, Uber) show those gaps being filled.

## 2026-02-27 · Nate Herk · Master 95% of Claude Code Skills in 28 Minutes (zKBPwDpBfhs)
Relevance: high (practical, beginner level, some self-promotion).
- Creator frames skills as "SOPs for your AI agents". Anatomy: `.claude/skills/<name>/SKILL.md` with YAML front matter (`name`, `description`), then step-by-step workflow, plus optional `scripts/` and `references/`. Supporting files can sit inside the skill folder or elsewhere in the project, as long as SKILL.md points to the path.
- Triggering: explicit (`/skill-name`) or natural language. Claude matches the request against skill descriptions and falls back to general knowledge if none fits. Three-level progressive loading: front matter about 100 tokens, SKILL.md about 1-2k tokens, extra files only on demand. He cites the docs: keep SKILL.md under 500 lines and move detail to separate files.
- Six-step framework: (1) name and trigger, (2) goal in one sentence, (3) step-by-step process, (4) reference files (tone, brand, priorities), (5) rules for what could go wrong, (6) self-improvement loop.
- Authoring method: do the task with Claude interactively, then say "turn this into a skill, ask me questions". Never expect a perfect first draft. Watch the first runs, give feedback, let it update the skill; after 10-30 runs it gets "better and better".
- Token-saving tweaks from watching runs: hardcode stable IDs (ClickUp list IDs) so the agent skips repeated MCP lookups; delegate heavy searches to a sub-agent; save scraped docs as `reference.md` instead of re-searching the web. Rule of thumb: build a skill whenever you repeat a prompt or correction (e.g. "no em dashes"); a skill can be 50 lines.
- Debug table: wrong steps -> edit SKILL.md; missing tone/context -> add reference files; repeated mistake -> add a rule; struggles with a tool -> reference doc; not triggering -> make YAML description more specific; triggers too often -> `disable-model-invocation`. Other front-matter fields mentioned: allowed tools, argument hint, model, context, hooks, agent.
- Scope: project skills (`.claude/skills`) vs global (home directory `~/.claude/skills`) for company-wide context.
- Sharing and security: Anthropic's official library, community repos, marketplaces; skills work in Cursor, Antigravity, Codex since they are markdown. One-line warning to check third-party skills for malicious intent (no specifics).
- Flags: the "95%" title, "never been as productive", monetization angle and free school-community downloads are promotional. The skill-builder demo is the creator's own tool.
- Vs earlier: confirms the Anthropic talk on progressive disclosure and adds the practical feedback loop and debug table. The "watch it run, then edit" loop is manual, which Simon Scrapes then automates.

## 2026-03-13 · Simon Scrapes · Build Self-Improving Claude Code Skills (wQ0duoTeAAU)
Relevance: high (eval and iteration mechanics).
- Idea: apply Karpathy's "autoresearch" loop to skills. Edit one thing, run a test, check the metric; keep and commit if better, `git reset` if worse. Instruct "never stop, don't ask permission". Karpathy's `program.md` is about 10 lines (as the creator says).
- Two levels. Level 1: description optimisation (Anthropic's skill-creator has a built-in eval/improve loop, with `improve_description` script) using test prompts that should or should not trigger the skill, run several times. Level 2 (creator's own): improve skill output with a binary-assertion loop.
- Triggering claim: the description decides activation, and "community testing" found about 20% activation with vague descriptions (unverified, no source given).
- Level 2 set-up: `evals/evals.json` with test prompts plus 25 binary true/false assertions across 5 tests (e.g. no em dashes, under 300 words, last line not a question, contains a specific number). Binary because subjective checks ("is the headline compelling") cannot be scored reliably. Claude Code can write the assertions from SKILL.md.
- Loop: run the tests, score, make ONE change to SKILL.md, re-run, commit if score rises, reset if not, log everything. Example: 23/24 (95.8%) first run; the failure was a rule that existed in a reference file (tone of voice) but not in SKILL.md, so instructions conflicted. One added rule gave a perfect score on run 2. This was a version-5 skill, so the gain is small.
- Limits stated by creator: binary loop covers structure, format, word count and banned patterns, not tone or creative quality. Those still need human judgement and the skill-creator comparison panel / A/B tests.
- Flags: results are one anecdote (2 iterations). The video ends with a product pitch (agent operating system).
- Vs earlier: new, automates the manual feedback loop of Nate Herk. Practical complement to Anthropic's "treat skills like software" wish. Later, Uber's ablation test (with vs without skill) answers a different question: whether the skill is worth having at all.

## 2026-04-14 · IBM Technology · The 7 Skills You Need to Build AI Agents (mtiOK2QG9Q0)
Relevance: low (human/career "skills", not SKILL.md).
- Seven engineer competencies: system design, tool/contract design, retrieval engineering, reliability engineering, security/safety, evaluation/observability, product thinking.
- Only loosely transferable points: tight tool schemas with types, patterns and examples ("highest leverage fix"); permission boundaries and input validation against prompt injection; test cases and metrics instead of "it seems better"; trace failures back to the system rather than re-tweaking the prompt.
- Vs earlier: nothing about SKILL.md. Skip for skill authoring.

## 2026-05-21 · Google for Developers · Build core skills to thrive as an AI-era developer (q_Jq4IgYImk)
Relevance: low (career talk by Google developer-intelligence researchers; skimmed and keyword-searched, no SKILL.md content found).
- Claims "three quarters of Google code is written by AI" and a "T-shaped engineer" model. Verification becomes the core skill ("delegate tasks, not judgment"). Engineers give agents "the right context and the right skills" in passing only.
- Mentions a DORA finding of a productivity paradox (individual gain, team-level loss). No concrete guidance on authoring skills.
- Vs earlier: nothing new for skill authoring.

## 2026-07-07 · IBM Technology · MCP vs Skills (goU9VIXA8II)
Relevance: medium (short conceptual comparison).
- MCP = standardized, permissioned connection to live data and services (token scope, read/write). Use for real-time state ("what VMs am I running", CRM lookups).
- Skill = markdown plus metadata (title, when-to-use description, prompt) in a folder with optional scripts and resources, auto-loaded when relevant. Use for repeatable procedure and formatting (the CRM-output-format example). Lightweight versus MCP setup, which is "overkill" for a reusable capability.
- Both open source, widely adopted; use both together. Context engineering framing: prompt plus extra context plus tool results.
- Vs earlier: confirms Anthropic's "MCP connects, skills teach". No new mechanics.

## 2026-08-10 · IBM Technology · 5 Best Practices for Building AI Agent Skills (qYNs80FKIVc)
Relevance: high (compact best-practice list, references the agentskills.io spec).
- Spec limits (stated per agentskills.io): `name` max 64 characters, `description` max 1,024 characters. Only name and description load at startup, so they must say what the skill does AND when to use it. Bad: "generates reports". Good: "Generates the monthly compliance report from internal data. Use when asked for the compliance report or monthly filing". Be somewhat "pushy" because models under-trigger.
- Build from real expertise, not LLM-generated boilerplate (which produces "generic mush"). Either walk through the task by hand once and record the corrections, or synthesise from runbooks, old reports, review comments, PR feedback. Quote attributed to Simon Willison: keep the domain expertise, let the agent do the routine part.
- Highest-value body section: "gotchas", environment-specific facts that defy reasonable assumptions. Every manual correction is a gotcha.
- Spend context wisely: body under about 500 lines or about 5,000 tokens; write only what the model would not know; split into `references/` (progressive disclosure).
- Deterministic scripts for fragile steps in `scripts/`. Match prescriptiveness to fragility: loose step -> instructions, fragile step -> code. Say explicitly "run this script" versus "read as reference". Example: a compliance report whose row totals did not reconcile; fixed by a math script, not more tests. Works similarly in Codex.
- Vet third-party skills like dependencies. Cites an audit (unnamed, "earlier this year") of almost 4,000 public skills: over 35% had a security flaw and 13% something critical (prompt injection, malware). The open standard says nothing about safety. Read what it does and what it reaches out to. (Figures unverified here.)
- Vs earlier: consolidates earlier advice into a checklist, and adds the gotchas section, explicit spec limits, "pushy" descriptions and the supply-chain audit numbers. Contradiction to note: "you can't test your way to trust" for fragile steps, versus Simon Scrapes and Uber leaning on testing. They are compatible: test for fit, script for must-be-right parts.

## 2026-11-12 · AI Engineer · Rethinking Claude Code Best Practices — Lydia Hallie, Anthropic (vlfCjWuv4es)
Relevance: medium (Claude Code practice around skills and CLAUDE.md, no SKILL.md authoring).
- Anthropic speaker says old habits ("IMPORTANT", "NEVER" in CLAUDE.md) now cause more tool calls and worse results on new models. CLAUDE.md should contain only what Claude cannot see from the code (e.g. an undocumented legacy dependency). Not the stack or where to look.
- `/doctor prompt-audit` checks CLAUDE.md and skills for lines the current model no longer needs.
- Reversibility test: "if Claude gets this wrong once, can I undo it?" Reversible -> trust the model or auto mode. Irreversible (deleting uncommitted work, reading `.env`) -> deny rules. Deny rules are checked before the auto-mode classifier. Stats she cites: humans noticed a dangerous command about 14% of the time, auto mode blocked 89%, about 1 in 10 still passes.
- Sandboxing limits what a running command (e.g. `npm test` executing dependencies) can touch; it covers only shell commands, not hooks, MCP servers or CLAUDE files. Cloud sessions give an isolated machine; keep deny rules committed to the repo.
- Verification: checkpoints with pass/fail results (tests, build, screenshot); ask the agent to show real output; hooks for enforcement (lint on edit, tests before finish). Hook scripts must exit with code 2 (not 1) to make Claude go back and fix.
- CI on every PR, a reviewer that is not the writing session, risk-tiered human review (docs: none; normal: one; risky: two). Orchestrator session plus worker sessions with separate models.
- Vs earlier: new and partly contradicts 2025 advice. Emphatic, exhaustive instructions are now counterproductive, so skills written for older models need pruning. Rule enforcement belongs in permissions and hooks, not prose.

## 2026-11-20 · RoboNuggets · Anthropic Just Shipped Claude's BIGGEST Harness Change Yet (Code Mode) (Qf0EzOEall8)
Relevance: low (about "code mode" for tools and MCP, not skills; relation to skills is indirect).
- Code mode (experimental, off by default, terminal only) lets Claude write code that orchestrates tool calls outside the context window, so large intermediate data (e.g. a call transcript) does not pass through the conversation twice.
- Claimed numbers, all vendor or creator claims: Cloudflare exposes 2 tools (search, execute) instead of 2,500 tools (about 1.17M tokens to about 1,000), Anthropic example 150k -> 2k tokens, Datadog 160k -> 43k with accuracy 74% -> 90%, creator's own test about 35% fewer tokens over 5 tasks. Hype risk: headline "99%" figures come from best-case examples.
- Relevance to skills: same theme as skill scripts, namely moving deterministic work out of the model's context. The creator echoes the "models absorb constraints, Claude Code system prompt cut by 80%" idea.
- Vs earlier: no change for SKILL.md authoring.

## 2026-11-24 · RoboNuggets · Anthropic Just Revealed the NEW Rules of Claude Code (nT_oMAIZ3P4)
Relevance: medium-low (secondary retelling of the Lydia Hallie talk; skills touched only via audit).
- Five shifts: steerability (use latest model, medium effort), approval (auto mode), rejection (deny rules and the reversibility test), verification (done criteria, per-task checks, show output, fresh-context reviewer, risk-based review), session start (coordinator session plus worker sessions, `/advisor`).
- Skills-relevant: remove screaming "IMPORTANT/NEVER" from CLAUDE.md and skill files; run `/doctor prompt-audit` (creator says it fixes lines "with your approval").
- Flags: hype framing ("everything you know may be outdated", "autopilot"), community upsell; "30,000 changes/day" is attributed to Anthropic's own post as relayed in the talk. Adds nothing beyond the original talk.
- Vs earlier: confirms vlfCjWuv4es.

## 2026-11-27 · The Hype Kevin · Uber Tested 11 Kinds of Claude Code and Codex Skills. Only 7 Still Help (uxOFtimifMo)
Relevance: high (maintenance and eval of existing skills; secondary source, so check Uber's original post).
- Uber reportedly went from 1 skill to more than 5,300 in a year, with more than a million runs in a month, across Claude Code and Codex.
- Ablation method: take a real prompt from a real session, run it twice in clean environments, with and without the skill. A judge that is not told which is which picks the better answer. Repeat across many prompts. Also run identical pairs to measure noise, and count a skill as helping only if it wins by more than the noise.
- Result: 7 of 11 kinds helped. Top: skills that bring internal context (doc downloader about 91% win rate, internal site reader, internal data queries). Warehouse skill off meant +13% tool calls, 6x tool errors, +31% time. Four were "absorbed" (within noise): chat reader, dataset metadata lookup, code search (49%), tool discovery (48%). Generic abilities a good agent already has are the weak ones. But two internal-data skills also landed in noise, so the pattern is not a substitute for testing. The creator warns against reading it as "cut your skills".
- Keep rules: description must say when to use the skill (Vercel claim: in 56% of runs an agent never used a Next.js skill; putting a docs index into always-loaded AGENTS.md passed all tests, so a skill that never fires equals no skill). Keep body under 500 lines with detail in linked files; move repeatable steps into scripts (Uber search skill: 4 -> 3 round trips, 32% cheaper); delegate large tool output to a cheaper worker sub-agent returning a summary (trace-reader 46% cheaper). Lauren Tan quoted: turn rules into lint rules because prose "can and will be ignored and go stale".
- Line-level pruning: Hallie quotes (CLAUDE.md only what Claude cannot see; irreversible actions become deny rules). Anthropic reportedly cut over 80% of Claude Code's system prompt for Claude 5 models with no measurable coding-eval loss (via Thariq Shihipar, per this video). A Philipp Schmid/Gemini item is also relayed, without numbers.
- Third-party cost test (one author, small tasks, 20 runs each, Opus 5.5): 3-line CLAUDE.md $2.77 / 19 passed; 1,500-word file $4.60 / 18 passed; long legacy file plus skills $6.28 / 19 passed. Creator notes it is one author and small tasks.
- Tooling: `/doctor prompt-audit` (Claude Code 2.1.283 or later per video) flags old or contradictory lines; skill-creator benchmark runs 2-3 real tasks with and without the skill in clean subagents and grades both. Before deleting a line, find the prompt that caused it (Chesterton's fence).
- Flags: secondary retelling; numbers from Uber and Vercel not independently checked here; the creator's own channel framing is "hype" in name.
- Vs earlier: new and the strongest on maintenance. It turns Anthropic's 2025 "we want testing/evals" into a concrete recipe and adds the idea that skills can go stale as models improve (prune them). Partly contradicts the early "more skills is better" growth framing.

## Timeline of ideas
- Dec 2025 (Anthropic launch talk): skills are folders of procedural knowledge, progressive disclosure, scripts as tools, MCP = connectivity vs skills = expertise, enterprise and community sharing. Evals, versioning and dependencies are stated as future work.
- Feb to Mar 2026 (creators): practical authoring recipe (interview-driven creation, six-step template, watch-and-fix loop, debug table, 500-line limit, project vs global scope). Then automation of iteration: binary-assertion evals plus Karpathy-style keep/reset loop, and a separate description-trigger loop in skill-creator.
- Apr to Jul 2026: low-signal period for authoring. IBM and Google content is career or concept level. MCP-vs-skill positioning is settled as complementary.
- Aug 2026 (IBM best practices): consolidated checklist anchored in the agentskills.io spec (64/1,024 character limits), gotchas, deterministic scripts for fragile steps, and supply-chain vetting with security audit numbers.
- Nov 2026 (Anthropic Claude Code talk and retellings): shift from "add more instructions" to "prune what the model no longer needs". Enforce with deny rules, hooks (exit 2), sandbox, CI, fresh-context reviewers. `/doctor prompt-audit` introduced for skills and CLAUDE.md.
- Late Nov 2026 (Uber via Hype Kevin): skills are now managed like dependencies. Test each with and without a clean-room A/B against a noise baseline, and drop skills the model has absorbed. Description-trigger reliability, script extraction and sub-agent summarisation are the cost levers.
- Net direction: from "write skills for everything" to "write few, high-value skills from real expertise and gotchas, make them trigger, put must-be-right steps in scripts and enforcement in permissions or hooks, then re-test them against newer models".
