# Summaries, batch A (agent skills articles)

## 2025-12-20 · author not found (security-blog style; "Full Credit: Anthropic") · What Are Agent Skills?
Relevance: high (concept), low on actionable detail.
Key points:
- Explains the 3-level progressive disclosure model: L1 metadata (name + one-line description, always loaded), L2 SKILL.md body (loaded on trigger, read via bash), L3 resources/code (loaded only when SKILL.md points to them).
- Frames skills as three content types: instructions (the "how"), code (deterministic scripts), resources (schemas, templates, examples).
- Scripts save context: the script source never enters context, only its output costs tokens (restates Anthropic docs).
- Main value claimed: consistency/encoding organisational standards, not just less repetition; "value shifts from the model to the quality of its skills" (opinion).
- Warns writing good skills is hard; a poorly written skill is followed faithfully, so clarity matters more than malice risk. Security: only trusted sources, audit before use.
- Platform friction (Dec 2025): skills do not sync between Claude API, claude.ai and Claude Code; API has no network and no package install, Claude Code has full network, claude.ai varies. Design for the target runtime.
- Appended FAQ repeats docs figures: metadata ~100 tokens, instructions ~5k tokens, resources "effectively unlimited"; security risks listed (tool misuse, data exposure, external URL fetches); audit SKILL.md, scripts, images for unexpected network calls.
- Mostly philosophical; the long "Further Reading" list is unrelated security-news filler.
New vs earlier: repeats the spec/Anthropic docs (progressive disclosure, scripts, token figures). Adds only the cross-surface sync and network-access caveats (likely outdated by 2026, see the Feb guide's "write once, run everywhere") and the audit checklist.

## 2026-01-22 · author not found · AI Agent Skills: Complete Tutorials, Implementation Guide, and Best Practices for 2026
Relevance: medium (SKILL.md-based but promotional, shallow).
Key points:
- Describes a skill as a folder with SKILL.md containing "trigger conditions, step-by-step workflows, supporting resources, constraints" (loose description; the spec has only name/description frontmatter plus a free body).
- Lists tools that read skills: Claude Code, Cursor, Gemini CLI, Google Antigravity IDE, GitHub Copilot. Install dirs: `.claude/skills`, `.cursor/skills`, `.agent/skills`, `~/.gemini/antigravity/skills`.
- Main content is promotion of a third-party repo (sickn33/antigravity-awesome-skills, "230+ skills") installed via `git clone` straight into the skills dir. Security anti-pattern: no mention of reviewing the cloned skills, although it lists 50+ "ethical hacking" skills.
- Invocation with `@skillname` in chat (tool-specific, not in the spec).
- Custom-skill tutorial: ask the agent to generate the skill, review the SKILL.md, add resources, test on the next real task, edit. Tip: start the trigger text with "This skill activates whenever...".
- Best practices (thin): test on small tasks first, keep team standards global and project rules local, never put secrets in skills (use env vars), pull community updates regularly (the last one is risky without review).
- Hype: "autonomous AI workforce", "fully autonomous development cycles"; no numbers or evidence.
New vs earlier: nothing new on structure; the only addition is the multi-tool install path list. Contradicts safe practice by recommending blind bulk cloning of community skills.

## 2026-01-31 · author not found · Agent Skills Vs MCP Vs Prompts Vs Projects Vs Subagents: A Comparative Analysis
Relevance: medium-high (conceptual positioning).
Key points:
- Decision table: one-off instruction = prompt; repeatable procedure = skill; persistent background facts = Project (context vs procedure: "what" vs "how"); isolated/tool-restricted worker = subagent; live data/tool connectivity = MCP.
- Rule of thumb: if you keep retyping the same prompt, or copying the same how-to into several Projects, make a skill.
- Do not bake reusable knowledge (e.g. how to do a security review) into a subagent prompt; put it in a skill and let subagents apply it ("skills = shared library, subagents = specialists").
- MCP gets Claude to the data, a skill says what to do with it; combine: skill (method) + MCP (live data) + Project (context).
- When NOT to make a skill: one-time procedures, highly variable tasks, frequently changing content.
- Maintenance suggestion: review used skills weekly, audit all monthly (arbitrary cadence, unverified).
- FAQ numbers: metadata ~100 tokens, instructions <5,000 tokens. Several FAQ claims look outdated or doubtful: "skills are personal, no team sharing", "no built-in versioning", "subagents do not inherit skills", "MCP primarily Claude Desktop", "skills work on mobile".
- Claims that conflicting skills are "rare" and Claude may "ask for clarification" or merge them are unverified.
New vs earlier: adds the skill-vs-subagent-vs-Project boundary and the "when not to" list. Repeats the ~100/<5k token figures. Several FAQ items contradict the Feb 2026 guide (org-wide deployment, API versioning).

## 2026-02-11 · author not found (publication "Think in AI Agents") · The Complete Guide to Building Skills for Claude: Teach Your AI Once, Benefit Forever
Relevance: high (essentially a paraphrase of Anthropic's official skills guide, Feb 2026).
Key points:
- Three principles: progressive disclosure, composability (several skills loaded at once; don't assume you are the only skill), portability (same skill on claude.ai, Claude Code, API). Open standard, `compatibility` field for platform-specific skills.
- Three categories: document/asset creation (e.g. frontend-design), workflow automation (skill-creator), MCP enhancement (Sentry code review). Kitchen analogy: MCP = kitchen, skill = recipe.
- Structure: `SKILL.md` exactly (case-sensitive), folder in kebab-case, `scripts/`, `references/`, `assets/`; no README.md inside the skill folder (docs go in SKILL.md or references/). Optional frontmatter: license, compatibility, metadata (author, version, mcp-server, tags).
- Description = what + when + key capabilities, with real trigger phrases and file types. Bad: "Helps with projects". Troubleshoot triggering by asking Claude "When would you use skill X?" so it quotes the description back. Over-triggering: add negative triggers ("Do NOT use for ..."), narrower scope.
- Instructions: specific and actionable (give exact commands and expected output), include error handling/troubleshooting, put critical instructions at the top, keep SKILL.md under 5,000 words, move detail to references/. For critical validations bundle a script ("code is deterministic, language isn't"). Adds a claim that "take your time/quality over speed" lines work better in user prompts than in SKILL.md.
- Five patterns: sequential workflow, multi-MCP coordination, iterative refinement (validation script loop), context-aware tool selection (decision tree), domain-specific intelligence (compliance check before action, audit trail).
- Testing: start by iterating on one hard task until it succeeds, then extract the skill. Three test areas: triggering (should / should-not lists), functional (given/when/then), performance vs baseline (example: 15 messages and 12k tokens down to 2 questions and 6k tokens; illustrative, not measured). Aspirational targets: triggers on ~90% of relevant queries across 10-20 test queries, 0 failed API calls, 3-5 repeated runs for consistency; self-described "vibes-based". skill-creator reviews but runs no quantitative evals.
- Context-bloat symptom with 20-50+ enabled skills; suggests selective enablement or "packs". Distribution (Feb 2026): zip upload via Settings > Capabilities, org-wide admin deployment, API `/v1/skills` and `container.skills` (needs code execution beta), GitHub repo + README outside the skill folder.
New vs earlier: adds concrete trigger/undertrigger/overtrigger diagnosis, negative triggers, the five patterns, test taxonomy with the "should NOT trigger" list, the no-README rule, and the 20-50 skills warning. Contradicts the Dec piece on cross-surface portability. The 5,000-WORDS limit differs from the spec's <5k TOKENS / <500 lines (words is looser; follow the spec).

## 2026-04-10 · ankur22 (name inferred from repo `ankur22/k6-create-skills`; Grafana k6 context) · Authoring k6 Tests with AI Agent Skills
Relevance: medium-high (a real-world case study with measurements).
Key points:
- Two skills for one domain (k6 load tests): `k6-create-xk6docs` (bundled examples + `k6 x docs` CLI lookups) vs `k6-create-mcp` (docs and validation through the mcp-k6 MCP server in Docker).
- Both follow an explicit 8-step workflow: research APIs, review best practices, write, save, validate, best-practices review, present, optionally run. Validation retries capped at 3 attempts.
- Bundle: 18 example scripts in `examples/`; the agent picks the nearest example and adapts it. Documentation is fetched live from the tool binary so it never goes stale inside the skill (good anti-staleness pattern: point at an authoritative source, don't copy docs).
- Built-in best-practices checklist (options block, thresholds, `check()`, `sleep()`, no deprecated imports, no top-level mutable state) applied as a self-review step, plus an "encode known mistakes" approach for browser tests.
- Eval harness: 20 scenarios x 2 skills. Result: 40/40 valid scripts; practice score 9.75/10 (MCP) vs 9.65/10 (docs-CLI); the CLI variant used 36% fewer tokens (553k vs 869k). Author's own harness, single target app, score method not described: treat as indicative.
- Install via `npx skills add <owner>/<repo> [--skill name]` (skills.sh); needs k6 v1.7.0+; first run auto-downloads the extension (~30 s).
- Takeaway: bundled examples + on-demand docs beat always-fetching docs for token cost at equal quality; no Docker dependency.
New vs earlier: adds one of the few quantitative skill-vs-skill comparisons, the validate-and-retry loop with a cap, the "examples + CLI docs lookup" design and the skills.sh installer. Supports the spec's "scripts for fragile steps".

## 2026-04-24 · author not found (curated recap of an IBM Technology video; "Full Credit: IBM Technology") · AI Agent Skills Explained Simply
Relevance: high (conceptual), light on practice.
Key points:
- Skill = markdown file in a folder; mandatory frontmatter name + description; optional scripts/, references/, assets/. (Writes `skill.md` lowercase; the spec and Claude Code use `SKILL.md`: minor error.)
- Progressive disclosure in three tiers; matching is done by the model's own reasoning, so the description is the whole trigger mechanism.
- Comparison: MCP = tool access (not when/what), RAG = facts (reference), fine-tuning = baked-in, costly to redo on model change, skills = procedural knowledge that is versionable, portable files. Memory analogy: semantic (RAG), episodic (logs), procedural (skills).
- Open standard at agentskills.io, Apache 2.0 (the author says), adopted by Claude Code, OpenAI Codex, others.
- Trust: skills may reach file system, env vars, API keys; public audits found prompt injection, tool poisoning, hidden malware (no source or numbers given). Advice: treat as any software dependency; review before installing.
- Best-fit tasks: repeatable multi-step workflows with judgment (financial report, PDF extraction).
New vs earlier: repeats spec and Anthropic docs. Adds the RAG/fine-tuning/memory-type framing and the "skills are dependencies" security stance that appears more prominently in later sources.

## 2026-05-15 · Tahir (by image alt text; Medium, tagged "Full Credit" to prior articles) · Learn How to Write Effective Agent Skills
Relevance: medium (beginner tutorial; partly wrong on naming).
Key points:
- Beginner tutorial: folder + `SKILL.md`, frontmatter name + description, markdown body; example `friendly_greeter` and an `email-reply-writer` checklist skill.
- Quotes the correct name constraints (<=64 chars, lowercase letters/digits/hyphens, no XML tags, no reserved words "anthropic"/"claude"; description non-empty, <=1024 chars, no XML tags, what + when). But the tutorial itself names the skill with underscores (`friendly_greeter`) and says the folder uses underscores; this contradicts its own constraint and the spec (hyphens). Do not copy.
- Five beginner tips: description makes the trigger decision obvious ("Use this Skill when..." not "Greets users"), short numbered steps, concrete examples (also bad-then-good pairs), start with one simple workflow, test with real requests and tweak wording.
- Checklist pattern (`- [ ] Acknowledge / Answer / Add value / Close`) as a no-code multi-step workflow.
- Notes no cross-surface sync; safety: skills are only instructions, but if they tell Claude to fetch URLs or read files, Claude will comply, so use trusted sources. The claim "can't run malicious code on their own" understates scripts.
- Trivial example (greeting) shows the "don't state the obvious" anti-pattern that the 9 Tips article warns against.
New vs earlier: adds nothing beyond spec limits (repeated) and the checklist pattern; naming error is a contradiction of the spec. Largely derivative of the Dec 2025 article's FAQ (copied quote).

## 2026-05-17 · Thariq (original author, Anthropic; this Medium copy is a recap, "Full Credit: Thariq") · 9 Tips for Building Claude Agent Skills
Relevance: high (most practical, based on Anthropic-internal experience with hundreds of skills).
Key points:
- A skill is a folder, not just markdown: scripts, templates, SQLite databases, binaries, test harnesses, helper libraries. "Markdown is the map, the folder is the territory."
- Nine categories seen internally: library/API reference, product verification, data fetching/analysis, business process automation, scaffolding/templates, code quality/review, CI/CD and deployment, runbooks, infrastructure operations. A skill that tries to span two is probably confusing. If time is limited, invest in verification skills (capture evidence: video, DB assertions).
- Don't state the obvious: only put what pushes Claude away from its defaults (frontend-design example: avoid Inter font and purple gradients).
- Gotchas section is the highest-signal content: every time Claude fails with the skill, add that failure there. Best skills began as a few lines plus one gotcha.
- Use the filesystem: API signatures in references/, templates in assets/, examples in examples/. Avoid railroading: give information and trust Claude to adapt; don't over-prescribe format.
- Setup: store user config (e.g. Slack channel) in `config.json`; ask the user if unset. Memory: append-only logs/JSON/SQLite so the next run knows what changed; do NOT store data inside the skill directory (upgrades may delete it); use the stable per-plugin data folder.
- Description is for the model, a trigger: "use this skill when you need to X", not a summary; Claude builds a listing of all descriptions at session start.
- Ship scripts and helper libraries so Claude composes instead of reconstructs. On-demand hooks: hooks active only while the skill is invoked (e.g. block destructive commands for prod, freeze edits outside a directory).
- Distribution: check into repo `.claude/skills` (each adds context) or an internal plugin marketplace; no central committee, traction decides (sandbox folder, then PR); curation warning ("landfill"). Composition: reference other skills by name; not built in. Measurement: PreToolUse hook logging skill usage; unused = no need or bad description.
New vs earlier: adds gotchas-first maintenance, category taxonomy, "don't state the obvious", config.json/memory storage guidance, on-demand hooks, usage telemetry via PreToolUse and marketplace governance. Partly contradicts Feb guide's "be specific and prescriptive" (here: avoid railroading); both are valid, depending on fragility.

## 2026-07-10 · author not found (humorous Medium style; QA/testing focus) · Why Skills Matter in the Agentic World: Best Practices for Writing Skills
Relevance: medium (SKILL.md-focused but generic, example-driven).
Key points:
- Skill = procedure, vs tool (action) and memory (context). Argues moving from prompt engineering per request to "process engineering once".
- Example layout: `SKILL.md`, `references/`, `scripts/validate_tests.py`, `assets/`. Attributes the progressive disclosure term to LangChain (it is Anthropic's term in the skills docs).
- Description must carry what + when + user keywords + boundaries ("written for routing like a search query, job description and warning label"); contrasts "Helps with testing" vs a keyword-rich description. Risk: very keyword-stuffed descriptions can overtrigger and hit the 1024-char cap.
- Body should answer six questions: when to use, inputs to look for, steps, output format, what to avoid, which supporting files to use when. Provides a reusable template (Purpose, When to Use, Inputs, Workflow, Decision Rules, Output Format, Quality Checklist, Avoid, Supporting Files). Note the redundancy with the description ("when to use" repeated in the body), which costs tokens.
- Golden rule: one skill, one job; merge overlaps, split bloated ones; aim for ~20 skills the agent can choose between correctly rather than 200 (an unsupported heuristic that agrees with the Feb guide's 20-50+ concern).
- Specific advice: retry only for known transient failures; state assumptions; ask only when blocked.
- No evals, security, versioning or maintenance guidance.
New vs earlier: repeats spec/description guidance; adds the output-format-and-avoid-list template and the "one job" heuristic. Informal tone; little evidence.

## Trends in this batch
- Convergence on progressive disclosure and "description = trigger" as the most-repeated rules; nearly every article recaps them with the ~100-token / ~5k figures from Anthropic docs, so the content is highly derivative (many pieces are recaps with "Full Credit" lines).
- Maturation from concept (Dec 2025) to operational guidance (Feb to May 2026): testing (triggering/functional/baseline), gotchas-driven maintenance, usage telemetry, marketplaces, on-demand hooks.
- Descriptions with negative triggers, user phrases and file types, plus diagnosing triggers by asking the model to quote its description, are the dominant debugging technique.
- Skills are positioned against MCP, RAG, subagents, Projects and memory: "MCP = access, skill = procedure" is now the standard line; knowledge shared by subagents belongs in skills.
- Growing, but still anecdotal, evidence: only the k6 article offers measured results (40/40, 36% token saving); the "performance vs baseline" figures elsewhere are illustrative.
- Security framing shifts from "trust the source" (Dec) to "treat skills as dependencies; audits found injection/malware" (Apr), while community-bundle promotion (230+ skills cloned blindly) persists as an anti-pattern.
- Quality of beginner tutorials is uneven: naming with underscores, `skill.md` lowercase, "words not tokens" limit, and platform-sync caveats conflict with the spec or became outdated; check against agentskills.io.
- Cross-vendor portability (Claude Code, Codex, Cursor, Gemini CLI, Antigravity, OpenCode, skills.sh installer) is now assumed; tool-specific bits (`@skill`, `container.skills`, PreToolUse hooks) remain non-portable.
