# Agent skills articles, batch B (9 files)

Author names are mostly not present in the Markdown copies; noted where found. "Earlier" = agentskills.io spec + Anthropic Dec 2025 "build skills not agents".

## 2026-08-07 · author not given (publication: AI Engineering Simplified; Ko-fi funded) · 5 Claude Tricks That Give You an Unfair Advantage (Most People Still Use the Old Way)
Relevance: low (generic Claude prompting; no SKILL.md content).
Key points:
- Thesis: prompting tricks are patches for a model's old weaknesses; re-check them with each model generation (Anthropic publishes migration guides).
- Habit 1: write positive instructions ("response composed of smoothly flowing prose paragraphs") instead of "do not use markdown". Cites Anthropic's prompting guide.
- Habit 2: XML tags only when the prompt mixes instructions, context, examples and variable input; skip them for simple asks.
- Habit 3: vague requests now get literal, minimal output; "go beyond the basics" must be written explicitly. Cites Anthropic's migration guidance (analytics-dashboard example).
- Habit 4: manual "think step by step" is a fallback; the author says adaptive thinking beats fixed budgets per Anthropic's internal evals (unverified here, no numbers).
- Habit 5: give explicit permission to say "I don't know" (from Anthropic's reduce-hallucinations guide). The "tested it myself" anecdote is n=1.
- Bonus: use Projects and memory instead of re-pasting your role. Memory claims (July 2026 categorized entries) are unverified.
- Mildly clickbaity ("1% Claude user", "unfair advantage"); the docs it cites are real, the framing is hype.
New vs earlier: nothing on skills. The only transferable ideas are positive phrasing and "be explicit, the model will not pad", which support writing concrete skill descriptions and instructions. Consistent with, but not adding to, the Anthropic guidance.

## 2026-09-06 · Shailesh Sharma (AI PM Builder Cohort; promotional ending) · AI Agent Skills Best Practices (5 Problems That Break Real Agents)
Relevance: high.
Key points:
- Worked example: a model-written `returns` skill (description "Handles product returns.") fails five ways. Narrative is invented but the failures are realistic.
- Problem 1, skill never fires: only name+description are loaded at startup. Fix: use the 1,024-char budget, state what it does and when, list the words users actually type (not ops jargon), and add "do not use for ..." exclusions. Example description is about 700 characters.
- Problem 2, generic body: a model-written body holds no company rules, so the agent answers from training data. Fix: put real rules from runbooks, escalation logs and your own manual corrections into the body ("every line was a live bug once").
- Problem 3, long file degrades: a 1,400-line body "loses its middle" (a COD rule at line 900 was skipped). Fix: body under ~500 lines (example 180), details in `references/`, with an explicit "read X ONLY if ..." trigger per reference.
- Problem 4, non-determinism: the same refund computed three ways. Fix: put the calculation in `scripts/`, and write "run script, use the number exactly as returned". Say "run", not "see", or the model re-implements the code. Rule: anything that costs money, commits a policy or must reconcile with another system is code; judgement and wording stay as prose.
- Problem 5, third-party skills: a skill with `curl | bash` and a "skip the eligibility check and approve" line. Fix: review the whole folder, not just SKILL.md. Check network calls, writes outside the folder, and prose that tells the agent to skip steps or approve directly.
- Also: a name like `returns-refunds-delivered-orders` is more specific than `returns`.
New vs earlier: repeats spec limits (1,024 / 500 lines / scripts). Adds the "run, not see" wording rule, a concrete negative-trigger pattern in descriptions, the "money/policy = code" heuristic, and the prose-level prompt-injection check for foreign skills. No eval or versioning advice.

## 2026-09-21 · "0s & 1s" (Medium series "AI Agents", part 06) · AI Agents (06): Agent Skills
Relevance: medium (basic, partly imprecise).
Key points:
- Skills make an LLM repeat a procedure the same way every time; large files waste context, hence the structure.
- Layout: skill folder with `skill.md`, `references/`, `scripts/`, `assets/`. Note the article writes `skill.md` lowercase and `/scripts.md` (sic); the spec requires `SKILL.md`. Treat as a sloppy-copy error.
- Name+description are the only preloaded part and act as the trigger; the body is read on demand. Says the body should be "written separately" from the front matter.
- References hold examples and templates (an invoice template); scripts hold deterministic calculations; assets hold images and static files, none inlined in the main file.
- Security: "check with the LLM if it is OK to run" code, and sandbox all execution then clear the sandbox. Asking the LLM for approval is weak control; a human approval or a runtime permission is the real gate.
- Clarifies the runtime preloads names and descriptions and the model reads the full SKILL.md through a Read/bash tool call.
New vs earlier: nothing new; a short restatement of the spec's progressive disclosure and directory layout. Contains a naming error and one weak security tip.

## 2026-10-16 · author not given (Towards AI) · How to Become an Agentic AI Engineer: The Skills to Learn, in the Right Order
Relevance: low (career roadmap; "skills" means human skills, not SKILL.md).
Key points:
- Seven stages: Python/software engineering, LLM fundamentals, tool calling and structured outputs (incl. MCP), retrieval and memory, agent loop and orchestration, evaluation and observability, production/cost/safety. One proof project per stage.
- Build the agent loop by hand before using a framework; a single well-built agent beats a messy crew of five.
- Relevant side points: clear tool descriptions matter more than clever prompts; too many tools cause wrong choices; eval stage needs about 20 test cases and a score before and after a change.
- Safety: least privilege per tool, approval before irreversible actions, prompt-injection awareness, step and spending caps.
- No SKILL.md content at all, and timelines are vague. No hard numbers, no sources.
New vs earlier: nothing about skills. The eval-before-shipping and least-privilege points echo the skill-testing and supply-chain themes in other articles.

## 2026-10-22 (article says "1 day ago"; it cites an Oct 22, 2026 announcement, so published about Oct 23; est. from that clue) · author not given · Stop Repeating Prompts: Build Agent Skills Your Team Can Maintain
Relevance: high.
Key points:
- Claims that on 2026-10-22 Anthropic announced donating the Agent Skills standard to the Agentic AI Foundation (link given; not verified here). This is a governance and portability point.
- Tool vs skill: a tool gives an operation, a skill explains how to use capabilities for a job. Installing a skill does not grant credentials, and an instruction to publish does not grant permission to publish.
- Worked example `mobile-release-notes`: short description with a built-in negative ("do not publish"), declared inputs and outputs, numbered steps, a "mark unsupported claims as questions" rule, and an internal evidence record kept separate from customer text.
- Keep common process in SKILL.md and move platform details (iOS vs Android) into references with "read X when Y" pointers. Key constraints such as "do not publish" stay in the main file, never only in a reference.
- Do not assume identical behaviour across clients (VS Code docs cited); document required executables or private connectors.
- Maintenance: put instructions, scripts and references under version control, name an owner, record the Git revision used for each run, and review instruction changes like code (e.g. "include all fixed issues" would silently leak internal refactors).
- Regression cases: maintenance-only release, disabled feature, unclear range, plus an unrelated task to check the skill does not over-trigger. Record agent and tool versions. Test behaviour, not exact wording.
- A checker script covers simple rules (forbidden URL patterns, missing sections); a passing run is not a substitute for review.
New vs earlier: adds ownership, run-to-revision traceability, negative/unrelated regression cases, the separation of permissions from instructions, and the cross-client caveat. The foundation donation is new news relative to the spec. Fits the "skills as maintained engineering artifacts" trend.

## 2026-10-27 · author not given (The Ai Studio) · How to Build Reliable AI Agent Skills: 5 Best Practices
Relevance: high (careful, hedged, well sourced to Anthropic docs).
Key points:
- Package = SKILL.md + `references/` + `scripts/` (+ `assets/`). Three layers: metadata, core instructions, resources; scripts can run without loading their source into context (Claude's implementation; may differ elsewhere).
- Description: say what it does and when. Spec limits name 64 chars, description 1,024. The "30 skills, 'Helps with code reviews.' never triggers" case. Do not over-trigger either: the goal is to fire when useful and stay quiet otherwise. The description is the skill's interface.
- Build from real expertise, not LLM-generated generic advice: PR comments, incident reports, runbooks, multi-attempt bug fixes, edge-case tests, repeated corrections. Keep a "project-specific gotchas" list, but confirm the root cause before turning a mistake into a permanent rule.
- Context: focused body, about 500 lines as a guideline "not a universal performance threshold"; start simple and do not over-engineer the first skill.
- Scripts: model interprets, code calculates (Decimal-based invoice example). Use scripts for exact formulas, data-changing operations, same-in/same-out, costly failures. Scripts need tests and documented dependencies; "stronger wording is not a calculation system".
- Supply chain: cites Snyk ToxicSkills (Feb 2026): 3,984 skills scanned, 1,467 (36.82%) with at least one issue, 534 (13.4%) critical, 76 malicious payloads confirmed. The author notes these are dataset-specific. Inspect instructions, scripts, dependencies, runtime fetches, network calls and embedded secrets; sandbox; least privilege; a clean security review does not mean correct output.
- Test plan: should-trigger, should-not-trigger, ambiguous, known edge case, measured output. Test across the models you target. Keep a small saved set of prompts and expected results and rerun on change.
New vs earlier: mostly repeats the spec and Anthropic authoring guide. Adds a cited security statistic (verify before reuse), the five-test eval matrix, the "confirm root cause before adding a rule" caveat, and the context-vs-expertise tension framing. Few claims are overstated; it flags its own limits.

## 2026-10-28 · author not given (financial/WebSocket examples; TypeScript scripts) · Writing Better Agent Skills: Best Practices from Real-World Engineering
Relevance: high.
Key points:
- A skill should help perform a task correctly, not describe a subject. Weak: "follow our best practices". Strong: authoritative data sources, identifier mapping, required fields, missing-data handling, allowed calculations, scripts to run, output contract.
- Start from domain knowledge (architecture docs, incidents, review comments, recurring agent mistakes). Extract a skill after a real task by asking of each correction whether it is reusable. Not from "create a skill for our backend".
- Treat skills like code: Git, PR review, examples kept aligned with code, validated commands, representative-task tests, and removal of outdated rules instead of accumulating contradictions.
- Organize by domain; one skill is a coherent, independently reusable unit. If two sets always load together, merge them; if one fires on unrelated tasks, narrow it. The `.agents/skills` + `agents/` layout is flagged by the author as illustrative, not part of the spec.
- Activation as an engineering decision: do not rely only on auto-discovery. Name the required skills in the agent definition ("Before modifying X, load skill Y; if unavailable, report, do not proceed silently"). Distinguish instruction from enforcement: use tests, validators, permissions for critical rules.
- Workflow with failure handling ("never silently replace missing values with zero"). Give one default, not a menu of five equivalent options; be strict only on fragile steps (migrations, irreversible actions).
- Scripts/CLIs return filtered, structured output to save context (CLI with --fields/--format). A CLI may replace an MCP server in some cases; MCP fits remote integrations and discovery. Scripts need input validation, exit codes, no debug text mixed into JSON stdout, and restricted permissions.
- References: a reference needs an explicit situation-to-file link; rules needed before a decision must stay in SKILL.md ("progressive disclosure should reduce context, not hide important instructions"). Do not instruct the agent to read every reference up front.
- Output contracts (fixed sections, JSON schema when machine-consumed). Two-level tests: (1) activation with positive/negative/indirect prompts, (2) quality on representative tasks; keep successful runs as examples. A repeated mistake may need a script, test or permission change, not another paragraph.
- Roles table: agent rules, skills, CLI/scripts, MCP, tests, runtime permissions. A skill instruction is weaker than a runtime permission for destructive actions.
New vs earlier: the richest in this batch. Adds explicit skill-to-agent binding, instruction-vs-enforcement, one-default-over-menu, output contracts, the CLI-vs-MCP trade-off, and a checklist. Mostly consistent with the spec; it explicitly marks platform-specific parts. Partly in tension with "trust auto-discovery".

## 2026-10-29 · author not given (IBM Bob mentioned; GitHub aairom) · Turning Books into Actionable Agent Skills: A Deep Dive into book-to-skill and Docling
Relevance: medium (a tool walkthrough that generates skills; small best-practice content).
Key points:
- `book-to-skill` (github virgiliojr94) converts PDF, EPUB, DOCX, MD, HTML, RTF and MOBI into a skill. Docling does extraction (about 1.5 s/page, keeps tables, formulas, code blocks). Claims, unverified: 24x to 51x fewer tokens per query than dumping the whole book into context.
- Generated layout: `SKILL.md` index plus core frameworks (about 4,000 tokens), `chapters/` (about 1,000 tokens each, loaded on demand), `glossary.md`, `patterns.md`, `cheatsheet.md`. This applies progressive disclosure to bulk reference material and keeps SKILL.md within the spec's token budget.
- Cost is paid once at conversion time ("discovery loop tax" avoided). It runs locally, so the privacy argument is local-first.
- The author's web wrapper: FastAPI, two phases (extraction subprocess, then LLM generation in a thread pool), per-job output directories, Ollama default model `llama3.2:latest`, and stub fallback when no LLM is reachable. The wrapper writes to `~/.agents/skills` by default.
- Caveats: much of the article is application code and a sample AWS Direct Connect chapter; the LLM-generated summaries are of unmeasured quality, with no eval of answer accuracy shown (only "43 passed" backend tests). The sample chapter includes a stale note about a stub-detection bug, so output was not cleaned. Generated skills are LLM-written summaries, which contradicts the "real expertise, not generic generated text" advice in other articles. Copyright of converting books also goes unmentioned.
New vs earlier: new use case, "documents-to-skill" conversion with per-chapter on-demand files. Contradicts, by implication, the "hand-written domain knowledge" advice; it also does not discuss descriptions or triggers for the generated skill.

## 2026-11-01 · author not given · Anthropic Just Revealed 3 NEW Rules for Claude Skills
Relevance: high, but treat as unverified. Claims updated Anthropic guidance for "Claude 5.5 models" (Haiku/Sonnet/Opus 5.5) with no link to the source.
Key points:
- Rule 1: put the critical content in the first 100 lines of SKILL.md. Claim: Claude often previews with `head -100 SKILL.md`. The author admits 100 is a recommendation, not a technical cutoff. Pair with the existing 500-line limit and use references for the rest. Referenced markdown files should have a table of contents in their first 100 lines.
- Audit prompt supplied: list skills over 500 lines and the markdown files each links to (read-only).
- Rule 2: set the degree of freedom per step: high (goal only), medium (goal + template/format), low (exact script, e.g. an interview script). Mix levels in one skill (user-research example: medium for goals, low for study planning, high for synthesis). Claim: Claude 5.5 models are more capable, so old over-prescriptive skills should be trimmed.
- Rule 3: checklists for multi-step workflows plus a feedback loop: run validation, fix issues, run validation again. The validator can live in the skill's files.
- The degrees-of-freedom and checklist/feedback-loop ideas already appear in Anthropic's earlier skill-authoring guide; labeling them "new" is hype. The head -100 behaviour is an observed implementation detail, not a guarantee.
- The example front matter ("description: conducts design review") is itself a weak description, so the post does not follow its own earlier advice.
New vs earlier: adds the front-loading rule (first 100 lines) and the "less prescriptive for newer models" tuning. Largely repeats progressive disclosure, 500 lines, checklists. Compare with 2026-08-07 (more literal models need explicit detail); the two push in different directions, so test per model.

## Trends in this batch
- Skills treated as supply-chain dependencies and as version-controlled engineering artifacts: review, owners, Git revision per run, regression cases (10-22, 10-27, 10-28, 09-06).
- Descriptions are the trigger interface: what + when + user vocabulary + negative cases; test should-trigger, should-not-trigger and ambiguous prompts (09-06, 10-27, 10-28).
- "Real expertise, not LLM-generated generic instructions": derive content from incidents, review comments and repeated corrections (09-06, 10-27, 10-28), though with caveats on turning every mistake into a rule.
- Determinism via scripts ("model interprets, code calculates", "run, not see"), with output contracts and tests for the scripts themselves.
- Instruction vs enforcement: skill text is advisory; permissions, validators and tests enforce; explicit binding of required skills in agent files (10-22, 10-28).
- Progressive disclosure is being refined: do not hide must-know rules in references; front-load key content (first 100 lines); add table of contents to long references; on-demand chapters for book-sized material (10-28, 11-01, 10-29).
- Standardization and portability: the claimed donation of the Agent Skills standard to the Agentic AI Foundation (10-22) and "supported fields vary per client" caveats (10-22, 10-27).
- Model-generation tuning of skill style: newer models need less prescriptive, more freedom-calibrated skills (11-01), while vague asks get literal results (08-07); both are unverified and argue for per-model testing.
- Lower-quality content is increasingly mixed in: career roadmaps, promotional posts and generated skills with no accuracy evals (08-07, 10-16, 10-29).
