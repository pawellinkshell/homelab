# Summaries articles C (9 articles, 2026-11-07 to 2026-11-16)

## 2026-11-07 · author not found (publication: Binary Notes) · Are Agent Skills Overrated
Relevance: medium (skeptical take on skills vs AGENTS.md, not a how-to).
Key points:
- Cites SkillsBench: well-prepared skills raised task success +16.2 pp on average, but in software engineering only +4.5 pp (34.4% to 38.9%). Numbers are the author's citation of studies; not verified here.
- Cites SWE-Skills-Bench: of 98 skills, 92 had no statistically significant effect; average success 76.6% to 76.9%.
- Cites an "Evaluating AGENTS.md" study: repo-level instruction files can raise inference cost by 20%+ without consistent success gains, so even a short AGENTS.md is not automatically good.
- "Subagents vs Agent Skills" study: subagents lower peak context per agent but raise total token use; multi-agent chains plus skills repeat and transfer context.
- Progressive disclosure and prompt caching solve context management, not the question of whether the instructions are needed.
- Author's practice: one small AGENTS.md as a map of the repo (concepts, where things are, conventions, links), no mandatory spec-driven process; use a spec only for tasks with real design decisions (e.g. a new ingestion workflow), not for a small dbt fix.
- Skills are justified for frequent, specialized procedures or tools the model does not know; not for "how to write Python or make a small change" with capable models.
- Maintenance cost: someone must write, verify, sync and de-conflict skills; cost grows with more agents/frameworks.
- Admits a research gap: no study compares a skill collection to a well-made minimal AGENTS.md, so his own approach is unproven too.
New vs earlier: contradicts the "build skills" enthusiasm with evidence-based doubt; adds the "skills vs AGENTS.md" framing and cost/maintenance argument. Repeats progressive disclosure only in passing.

## 2026-11-08 · author not found · How to Make AI Agent Skills Work Better: 4 Habits From Anthropic's Engineers
Relevance: high.
Key points:
- Based on the Anthropic talk "Don't Build Agents, Build Skills Instead" (Barry Zhang, Mahesh Murag); analogy: model = processor, agent = OS, skills = apps.
- Habit 1 (DRY): when the agent writes a script you like, save it in scripts/ and update SKILL.md to run that file; bundle scripts only where the agent would otherwise reinvent logic every run. Still test that the saved file is actually called.
- Habit 2 (findability): description = what + when, in the words a user would type, third person, one job per skill, no overlap between skills; max 1,024 chars. Example: "Creates LinkedIn carousels from a topic, transcript, or outline. Use when...". Test three prompts: obvious trigger, reworded trigger, unrelated non-trigger. Suggests asking the agent to audit all descriptions for overlap.
- Habit 3: turn corrections into skill edits; map the cause to the place: wrong process -> SKILL.md, missing voice/examples -> reference file, recurring mistake -> explicit rule, flaky code -> fix script. Reusable "review what went wrong, update smallest durable place, rerun" prompt.
- Test on more than one model (smallest model must still get enough guidance); no skill makes a weak model equal a strong one.
- Habit 4 (most important per author): the skill verifies its own output before delivery with external evidence (render slides to images, match claims to sources, multiple "reviewer" sub-agents with different viewpoints); "looks good to me" is not verification; give acceptance criteria.
- Security caveat: third-party skills can contain scripts, so read them before trusting.
- Hype flag: "agents writing their own skills" is presented as the talk's direction, not demonstrated.
New vs earlier: adds the correction-to-skill feedback loop, save-the-script habit, and self-verification with sub-agent reviewers; repeats description and progressive-disclosure rules and the Dec 2025 "skills not agents" thesis.

## 2026-11-09 · author not found (Medium, id 7de4bad6f136) · Skills Never Fire
Relevance: high.
Key points:
- Problem: a skill works when named by hand but is not picked automatically; routing depends on the description visible to the model, not the body.
- Vague example ("Helps with CI/CD, builds, testing, debugging, and engineering workflows") gives a category; a good one names the moment: "Diagnose a failed GitHub Actions run from its job logs. Use when the user asks why a workflow went red... Requests to create or edit workflow YAML belong outside this skill."
- Description should include a negative boundary (what is out of scope) to separate near neighbours.
- Test with four prompts in fresh sessions, same repo, model and settings; change only the description between runs; one of the prompts must be one the skill should ignore.
- Score selection (was the skill invoked or read, from the trace) and workflow adherence (evidence quoted, next check) separately; they fail for different reasons. If no trace, mark selection "unknown". Run several times per prompt.
- Paths: Claude Code `.claude/skills/<name>/SKILL.md`, Codex `.agents/skills/<name>/SKILL.md`.
- Manual-only switches: Claude Code `disable-model-invocation: true` in frontmatter; Codex `policy.allow_implicit_invocation: false` in `agents/openai.yaml`. Malformed YAML can leave the slash command working while stripping metadata used for matching.
- Practical drill: take the exact original prompt from when you had to name the skill, paste it in a fresh session.
New vs earlier: adds a concrete trigger-testing protocol with negative cases and the select-vs-follow distinction, plus Codex-specific details; repeats description what+when. Detail on Codex policy file is not in the agentskills.io spec (tool-specific).

## 2026-11-10 · author not found (publication: Level Up Coding) · How to Build AI Agent Skills That Work
Relevance: high.
Key points:
- Description is the trigger, not a summary: only descriptions are read at startup. "Write it like a pushy colleague": what it does, when to use, in user words, even if the user does not name the output; third person. Cites Anthropic guidance that models under-trigger, so be a bit pushy.
- Keep SKILL.md under 500 lines, aim for about 100; push detail into references one hop away; deterministic work into scripts. Say "run scripts/x.py" vs "see scripts/x.py" to separate execute from read.
- Strictness should match fragility: exact command for extraction ("do not change it"); definitions plus two examples for judgment calls. Over-constraining a judgment is a bug as much as under-constraining a fragile step.
- Side effects (post, ticket, deploy) behind a human-only invocation switch; scope allowed tools to the one script needed, not the whole shell.
- Test before polish: three realistic prompts, run without the skill first for a baseline, then with it; fix the description if it does not trigger, add an example if output drifts. Try the smallest model you would use.
- Worked example: weekly call-transcript categorization skill.
New vs earlier: mostly repeats agentskills.io plus Anthropic guidance; the distinctive parts are "pushy" description advice, strictness-by-fragility rule, and side effects behind a human switch.

## 2026-11-10 · author not found (publication: Models to Systems, "Building with Claude" series, Part 12) · Part 12: Agent Skills, Teaching Claude Your Procedures
Relevance: high (most technical article in the batch).
Key points:
- Limits: name up to 64 chars (lowercase, digits, hyphens, no "claude"/"anthropic"), description up to 1,024, body under 500 lines; in Claude Code the combined description plus when_to_use is truncated at 1,536 chars in the listing, so put trigger words first.
- Three loading levels: description (about 100 tokens per skill; measured about 90 for the example), body (about 350 on invoke), resources/scripts on demand. Script code never enters context, only its output, so a script is cheaper and more consistent than prose; keep script output short because failure messages cost tokens.
- Frontmatter portability: Claude Code accepts extra keys (`disable-model-invocation`, `allowed-tools`, `context: fork`, `paths`, `effort`, `model`); API and claude.ai accept only name, description, license, compatibility, metadata, allowed-tools and reject others with a hard error. Claude Code's own validator passed a skill the API would reject, so lint for the target surface (author wrote a `--portable` linter).
- Write for a smart reader; match specificity to fragility (heuristics / preferred pattern / exact command); add a validator loop to multi-step procedures (run checker, fix, rerun, only then answer); MCP tools referenced as `ServerName:tool_name`; link references directly from SKILL.md (nested links may be read partially); table of contents for reference files over 100 lines.
- Scripts must be stdlib-only for the API container (no network, no installs) and print actionable errors written for Claude.
- Worked example: a checker that verifies quotes against cited pages; its blind spot (unquoted claims pass beside one real quote) is documented. Lesson: a skill is advice, so enforce must-never-fail checks in your own application code.
- Cost notes: 20 skills is roughly 2,000 always-on tokens; a fired skill stays in context and after compaction the first 5,000 tokens of each recent skill are kept within a 25,000 budget; `disable-model-invocation: true` removes the description from context. API needs the code execution container (billing details quoted; verify against current docs).
- API: pin skill versions (`skver_` id), never "latest" in production; upload limit 30 MB; skills do not sync between surfaces.
- Security: skill = software you install; read every bundled file; skills that fetch URLs are riskiest; `allowed-tools` pre-approves rather than restricts and applies even in untrusted folders with `-p`; name collisions: enterprise > personal > project; failing `!` shell command aborts the skill; skills not eligible for ZDR/HIPAA; enterprise scanning covers claude.ai uploads not API uploads.
- Evaluate with and without skill (at least three cases, baseline first); test on each model (Haiku needs more guidance, Opus should not be over-explained). Keep a rule in one place (CLAUDE.md for always-true, skill for task procedures) to avoid drift.
- Caveat: author did not run live sessions or the API call (said so); token estimates are from the CLI.
New vs earlier: strongest addition: cross-surface frontmatter incompatibility, token accounting after compaction, version pinning, `allowed-tools` semantics, CLAUDE.md vs skill vs MCP split. Confirms spec limits. Some Claude Code specifics (1,536 limit, 25,000 budget) may change; check current docs.

## 2026-11-12 · author not found · How to Install NVIDIA SkillSpector and Scan AI Agent Skills Before You Trust Them
Relevance: medium-high (security/review of skills, tool-specific).
Key points:
- Frames a skill as a software package: instructions, code with agent permissions, references that redirect, dependencies, hidden exfiltration content; risk includes tampered copies and changed dependencies, not just malicious authors.
- NVIDIA SkillSpector (open source; Python 3.12+, uv or venv, `make install`) scans dirs, files, zips, Git repos, URLs; static checks by default, optional LLM semantic pass. Article cites release 2.12.0 (unverified).
- Workflow: `skillspector scan ./my-skill/ --no-llm`; formats markdown/json/sarif; Docker and MCP-server modes exist (do not give the MCP scanner to broadly-permissioned agents).
- Data egress: LLM mode sends skill file contents to the provider; `--no-llm` is not necessarily offline (dependency lookups may use network).
- Review habits: clone, record commit (`git rev-parse HEAD`), scan the local path; a finding is a prompt for investigation, not a verdict; incomplete scan is not a clean scan; shell use is not automatically malicious (ask: necessary, transparent, bounded).
- Red flags: reading browser cookies, SSH keys, uploads, disabling security controls, downloading payloads.
- CI: `--fail-on-findings`, `--fail-on-incomplete`, SARIF output; exit 0 is not a safety guarantee; keep commit, scanner version, config with the report.
- Checklist: pin source, scan, check completeness, decide on LLM egress, keep reports, minimal permissions, monitor after install.
New vs earlier: spec and Anthropic sources say "review third-party skills"; this adds concrete tooling and a repeatable procedure. Tool-specific, no new authoring rules. Version/flag details should be checked against the repo.

## 2026-11-14 · author not found (publication: Women in Technology) · What Are AI Agent Skills? How They Teach AI Agents to Perform Tasks
Relevance: medium (introductory overview).
Key points:
- Skills supply procedural knowledge (how), as opposed to factual knowledge the LLM already has.
- Structure: folder with SKILL.md (YAML name + description required, optional metadata such as author/version) and optional scripts/, references/, assets/.
- Progressive disclosure in three tiers: metadata at startup, full SKILL.md on match, resources on demand; the LLM itself judges relevance, hence description quality matters.
- Comparison: MCP = connectivity to tools; RAG = fetching facts at runtime; fine-tuning = weight changes, costly; skills = reusable file-based procedures that can be versioned and shared, and work with MCP (MCP provides the tool, the skill says when and how).
- Open standard at AgentSkills.io (Apache 2.0), supported by Claude Code and OpenAI Codex.
- Memory analogy: semantic = RAG, episodic = conversation logs, procedural = skills (labelled an analogy).
- Security: scripts can reach files, env vars and keys; treat skills like dependencies; review source, instructions, scripts, permissions.
- Weak example: description "Use this skill when the user asks to extract content from a PDF" is minimal.
New vs earlier: nothing new; repeats the spec and progressive disclosure; useful only as a primer. The "47-step workflow" is an illustration, not data.

## 2026-11-16 · author not found (publication: Level Up Coding) · A Software Engineer's Workflow with Matt Pocock's Agent Skills
Relevance: high for workflow design (skills as a dev pipeline); not about authoring format.
Key points:
- Pipeline of six small skills, each handing an artifact to the next: `/grill-me` (decision interview) -> `/to-spec` -> `/to-tickets` -> `/implement` with `/tdd` -> `/code-review` -> `/pr`. Illustrated by a fictional engineer; author says contents come from the skill files.
- Skills are tiny (`/implement` is five sentences); commit-making stages (grill, spec, tickets, implement) are user-invoked only, so the agent cannot start them on its own (human gate in line with disable-model-invocation).
- `/grill-me`: design-tree interview in numbered rounds, each question with a recommended answer; facts are looked up by a sub-agent, decisions belong to the human; ends only when no questions remain and the human confirms. `/grill-with-docs` records vocabulary in CONTEXT.md and ADRs.
- `/to-spec`: synthesise only, no new questions; fixed template (problem, solution, user stories, implementation and testing decisions, out of scope); no file paths or snippets (they go stale); agree test seams first; publish to the tracker with a `ready-for-agent` label.
- `/to-tickets`: vertical slices that can be verified alone, fit a single fresh context window, declare blocking edges; confirm granularity before publishing.
- `/tdd`: behaviour through public interfaces; three anti-patterns (implementation-coupled, tautological, horizontal slicing); red before green; one slice at a time; refactoring excluded from the loop.
- `/code-review`: two separate sub-agents, standards (repo conventions plus 12 Fowler smells as judgment calls) and spec; reports never merged.
- `/pr`: Summary as a picture (pseudocode, call tree, diff sketch), Evidence (before/after), Merge Danger (one-way vs two-way door, blast radius); noted as in-progress and not in the plugin.
- Trade-offs: heavy for small changes, grilling needs discipline, skills are opinions: edit them. Install: `claude plugins install mattpocock-skills` or `npx skills@latest add mattpocock/skills`; `/setup-matt-pocock-skills` once per repo.
New vs earlier: shows composition of many small single-purpose skills with artifacts between them and human gates; not a spec topic. Install commands and skill set are as of the article date; verify before use.

## 2026-11-16 · author likely Sajjad Psavoji (blog link at the end; not stated as byline) · NVIDIA SkillEvaluator Says Agent Skills Should Be Tested Like Code, With Paired Trials
Relevance: high for evaluation of skills.
Key points:
- SkillEvaluator (NVIDIA, Apache-2.0, open source) measures a skill by running the same task with and without it and reporting "Skill Lift" in points; paper "Evaluating Skills, Not Just Agents" (arXiv 2608.20614, ACES methodology). Star counts and dates in the article are unverified.
- Three tiers: (1) safety and structure (schema/frontmatter validation, quality score, prompt-injection/exfiltration scan via SkillSpector, Gitleaks secrets, PII, license, script lint); (2) distinctiveness via embedding similarity (duplicate guidance, overlap across a catalog); (3) live paired trials in isolated sandboxes (Harbor); only variable is whether the skill is installed.
- Eval sets via `create-eval-dataset ./my-skill --full` with explicit, implicit, contextual and negative cases; negative cases matter because a wrongly loaded skill can hurt.
- Reported numbers: static LLM-judge vs structural score correlation rho 0.14 (a clean skill may not help); 947 paired cases from 58 of 64 skills: mean composite lift 0.2134, positive in 72.8% of cases (so about a quarter did not improve).
- NVIDIA benchmark (300+ own skills, Claude Code and Codex): Correctness 46 to 87, Discoverability 42 to 82, Effectiveness 39 to 78, Efficiency 43 to 78, Security 97 to 98; lift varies far more across products (+2 to +46) than across harnesses. Treat as vendor numbers on its own skills.
- Tokens are tracked separately: one skill cut tokens 76.9%, another raised them 120.3%.
- CI: `skillevaluator ci init` opens a setup PR; Tier 1 gates by default, Tier 3 only with `--block-on-agent-eval`; `pip install skillevaluator`, `skillevaluator validate ./my-skill --tiers 1`.
- Limitations noted by author: 85% of skills ran one attempt (noisy, no CIs), generated evals need human review, narrow data, experimental/no SLA.
New vs earlier: adds a formal paired-trial methodology, overlap detection and CI gating. Contrasts with the 11-07 skeptical article (SkillsBench: +4.5 pp in SWE; SWE-Skills-Bench: 92 of 98 skills no effect), which is evidence that lift is domain dependent. Supports the "test with and without" rule from Anthropic guidance.

## Trends in this batch
- Evidence replaces enthusiasm: paired with/without trials (SkillEvaluator) and skeptical benchmark citations (SkillsBench, SWE-Skills-Bench) both say a skill's value depends on domain and must be measured; static quality scores correlate weakly with real lift.
- Triggering is the dominant practical failure ("Skills Never Fire", "pushy" descriptions): advice converges on describing the moment of need, user wording, a negative boundary, and testing with positive, reworded and negative prompts.
- Security and supply chain are mainstream: skills treated as dependencies, scanners (SkillSpector) with CI gates and SARIF, pinned commits and versions, `allowed-tools` pitfalls, human-only invocation for side effects.
- Verification built into skills: validator loops, bundled checker scripts, reviewer sub-agents, with the caveat that a skill is advice and hard guarantees belong in application code or CI.
- Cross-surface and cross-tool portability issues surface (Claude Code extra frontmatter keys rejected by API/claude.ai, Codex `agents/openai.yaml`, different paths); the standard is now under the Agentic AI Foundation (announced 2026-10-22 per one article).
- Cost accounting is concrete: about 100 tokens per skill always-on, fired skills persist and are partly re-attached after compaction, script output costs tokens, `disable-model-invocation` removes descriptions from context.
- Composition of many small single-purpose skills into pipelines with artifacts and human gates (Pocock workflow), alongside the counterview that a lean AGENTS.md may suffice for most tasks.
- Maintenance loop: treat corrections as skill edits, put skills under version control with owners and regression cases; several sources are shallow primers that only repeat the spec.
