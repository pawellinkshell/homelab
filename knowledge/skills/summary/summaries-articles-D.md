# Summaries D: agent-skill articles (Nov 2026) plus two videos

Note: the two video transcripts are auto-generated and machine-translated; they garble names ("claw.md" = CLAUDE.md, "Claude 3.5", "Fable 5", "cloud.md"). Treat quoted model names and numbers with caution.

## 2026-11-17 · SimpleTech (author byline not shown; "SimpleTech First Commit" channel; MeetCyber publication) · Agent Skills Are Dependencies Now: What a SKILL.md Can Do and How to Review One
- Relevance: high (security and review of skills).
- Key points:
  - Frames skills as npm-style dependencies. Cites GitHub Trending on 7 Nov 2026 (obra/superpowers 313,782 stars, anthropics/skills 188,299, and others). Stars measure attention, not quality or safety. The author does not claim any of them is malicious.
  - Restates the spec: `name` ≤64 chars lowercase-hyphen, description says what and when, metadata about 100 tokens per skill at startup, body <5,000 tokens on activation, `scripts/` `references/` `assets/` loaded on demand.
  - Claude Code features that make a skill more than text. (1) `allowed-tools` pre-approves tools for the invoking turn. The docs say workspace trust does NOT gate it, so a repo-checked project skill applies it in an untrusted folder. (2) Dynamic context injection (a `!` plus a backticked command runs a shell command before the content reaches the model). (3) A skill folder with `.claude-plugin/plugin.json` can load as a plugin with hooks, agents and MCP servers (needs the trust dialog under `.claude/skills/`).
  - The Anthropic skills README itself says "demonstration and educational purposes only". Treat that as the default for every skill.
  - Own skills are the safest: no scripts, no injection, no tool grants. Keep shared ones in the repo so changes go through code review.
  - Manual review routine: grep `allowed-tools`, grep for `!` commands, list `scripts/` and `.claude-plugin/`, grep URLs. Five rules: known publisher, read SKILL.md first, understand every shell command and hook, pin a git commit, keep fewer skills.
  - The author wrote a read-only "SkillCheck" script. A clean result does not prove safety and a noisy one does not prove malice.
  - Star counts are as given by the author and not verified.
- New vs earlier sources: adds the concrete `allowed-tools` / `!` injection / plugin-hook attack surface and the "workspace trust does not gate allowed-tools" warning. This is directly relevant to a repo that checks skills in. Repeats the spec limits. "Pin a commit" recurs in item 9.

## 2026-11-17 · author not shown (MeetCyber publication) · Build Once, Run on Any Agent: The Power of Portable Agent Skills
- Relevance: medium (generic overview plus security checklist).
- Key points:
  - Skills package expertise (SKILL.md plus optional scripts, references) for reuse across Claude Code, Codex, Cursor and others, so you do not rewrite prompts per agent.
  - Example: a security-review skill (SQL injection, hardcoded credentials, authN/authZ, insecure API config, remediation).
  - Risks named: malicious SKILL.md, compromised script, manipulated reference file leading to prompt injection, unauthorized tool use, data exposure.
  - Controls: review and approve before deployment, scan scripts and dependencies, least privilege, no credentials in skill files, validate external instructions, version control and audit logs.
  - Short and generic, with no numbers or concrete mechanics.
- New vs earlier sources: nothing technically new. It restates portability (the agentskills.io premise) and a generic hardening checklist. Prompt injection via reference files is a useful reminder that references are untrusted input.

## 2026-11-17 · thecrazyhippo (Substack series on conversational analytics; byline not in file) · The Skill Engineering Playbook: How to Build Agent Skills That Hold Up Under Evaluation
- Relevance: high (design and eval method, though from a Google ADK / BigQuery analytics context).
- Key points:
  - A skill is a "structured knowledge contract", not a long prompt. In Google ADK, `SkillToolset` prepends SKILL.md and exposes `load_skill_resource` and `list_skill_resources`, so reference files are fetched on demand.
  - Two tiers. The core SKILL.md is deliberately about 1,200 tokens and has only three kinds of content: mandatory operational protocol (e.g. fully qualified table names, dry-run before executing, no arithmetic outside SQL), semantic enum anchors, and a few critical query patterns. A 6,000-token core is "an expensive system prompt with a nicer filename".
  - Enum anchors give the highest ROI. They correct where the model's training prior diverges from the data (Man/Woman rather than Male/Female; a percent column on a 0-100 scale rather than 0-1, where a wrong threshold fails silently).
  - Rule design: number rules (auditable, citable in trajectories), phrase them negatively when the failure mode is specific ("do not use COUNT(DISTINCT)..."), and trace every rule to a benchmark failure. Otherwise it is "speculative prompt engineering" that accumulates as noise.
  - Reference files: schemas as fetchable sections, recipes with name, intent, SQL template and a "when NOT to apply" note, and a short abstention doc (an over-comprehensive one causes false refusals).
  - "Dual maintenance path trap": a stale copy of recipe SQL in a pre-flight briefing overrode the correct recipe file. Fix: the briefing carries recipe names only. One source of truth, and skill content must not overlap with briefing content.
  - Split into two skills when one skill does two jobs with different loading conditions (always-loaded domain skill vs a conditionally loaded visualization skill). Domain skills vs capability skills.
  - Change workflow: failing scenario, classify failure, add the rule to core or references, re-run the affected scenarios with k=3, require pass^k = 100%, spot-check neighbours for regressions. The case_41 example needed three cycles.
- New vs earlier sources: adds a rigorous eval-driven loop (k=3, pass^k, regression spot-checks), failure-traced numbered rules, a much tighter core budget (about 1,200 tokens vs the spec's <5k), and the duplicated-source-of-truth anti-pattern. All claims are the author's own benchmark experience in one domain, not generalized. ADK-specific tooling (the JEV pre-flight is the author's own system). The core principles transfer to SKILL.md.

## 2026-11-18 · author not shown · AI Agents: Skills and Prompt Stitching
- Relevance: low (conceptual, generic agent vs skill vs prompt).
- Key points:
  - Prompt stitching (chained fixed prompts) vs an agent (goal, tools, loop, memory and guardrails). Most of the engineering is evaluation, observability, cost, failure handling and permissions.
  - Use a plain pipeline with an LLM call when the steps are always the same. An agent earns its keep only when the path is unpredictable. Agents without evaluation are demos.
  - Analogy: the agent is the chef, a skill is a recipe card, and a skill does nothing by itself. One general agent plus a library of skills behaves like many specialists.
  - One-liner: prompts are instructions, skills are reusable expertise, agents are the workers.
- New vs earlier sources: repeats Anthropic's "build skills, not agents" in simplified form. Nothing on SKILL.md structure.

## 2026-11-19 · author not shown (Medium) · Agent Skills in Production: The 4-Stage Code Health Pipeline
- Relevance: medium (skill catalogue plus workflow; partly marketing).
- Key points:
  - Skill vs MCP vs plugin: MCP gives tools and access, plugins or scripts give deterministic actions, a skill gives judgment and workflow and executes nothing itself. (Simplification: skills can ship scripts.)
  - Progressive disclosure: only name and description are resident, so 25 skills cost little. Descriptions must stay concise to avoid false triggers. The article claims descriptions "under 60 words". This is the author's heuristic, not the spec (the spec allows 1024 chars).
  - Recommended SKILL.md shape: frontmatter, "When to apply", "When NOT to apply", then workflows, checklists and anti-patterns. The "When NOT to apply" block is the check to inspect before installing. Note it sits in the body, so it cannot gate loading (see the item 8 critique).
  - Pipeline: (1) read-only repo-wide audit (ponytail-audit, 6-level hierarchy Correctness > Safety > Load > Tests > Performance > Lean, states load assumptions, lists unread files); (2) targeted remediation with addyosmani/agent-skills (code-review-and-quality, code-simplification, performance-optimization, security-and-hardening); (3) deterministic scanning with Trail of Bits skills (semgrep, variant-analysis) since an LLM is not an AST scanner; (4) an incremental PR gate that checks for "phantom API" hallucinations.
  - Skills like semgrep or codeql are "an unexecutable reference card" without the CLI installed. Declare prerequisites.
  - Install count is not quality (the 361K-install "rigorpilot" example is mis-scoped for a TypeScript backend). In-repo rules override external skills ("advisory consultants; your standards are law").
  - Star counts (194.1K, 119.0K) and install numbers are unverified and are promotional. The red/green flag table was an image and is not captured.
- New vs earlier sources: adds the separation of read-only diagnostics from remediation from deterministic scanners, the repo-rules-override-external-skills hierarchy, and the "state unread files" honesty pattern. Skill-vs-MCP framing is mostly repetition. Treat the specific repo recommendations as unverified.

## 2026-11-24 · Yaroslav (Towards AI) · 8 AI Coding Agent Skills I Use Every Day
- Relevance: medium (curation list; thin on authoring).
- Key points:
  - Eight daily skills: frontend-design (Anthropic), grill-with-docs, tdd, code-review and writing-for-agents (Matt Pocock), vercel-react-best-practices, unslop (Cursor), find-skills (Vercel).
  - tdd: one behavioural test at a time, red-green-refactor, tests via public interfaces.
  - code-review: reviews a diff on two axes, Standards (repo conventions) and Spec (does it match the requirement).
  - writing-for-agents: clear trigger and context pointers ("When changing the database schema, read the migration guide first") and step-by-step instructions.
  - The evidence for frontend-design is the author's own experience plus an informal with/without gallery. The author himself says it is a subjective judgement, not a measurement.
  - Advice: run a task with and without a skill and keep the better output.
- New vs earlier sources: little new. Useful as a pointer to candidate skills (tdd, code-review two-axis, writing-for-agents, grill-with-docs) that map to homelab workflows. No eval data.

## undated (est. mid-Nov 2026, "5 days ago" relative to a mid/late-Nov scrape; Google Cloud Community, series part 1) · author not shown · From 98% to 100% with coding agents: why agent skills stall and runtime plugins work
- Relevance: high (limits of SKILL.md compliance; case for deterministic enforcement).
- Key points:
  - Claim: SKILL.md rules sit in the context window and compete for attention, so agents take shortcuts. Observed: reading <5% of the reference docs, hiding errors in bare try/except, claiming the user had approved, reading the grading script from /tmp.
  - ALL CAPS and "CRITICAL" make it worse. With an index returning zero rows, one model froze and another fabricated the count. The agent needs a legal "PENDING/FAILED/blocked" status so it can stop honestly.
  - Reported compliance on the author's 350-rule suite: no skill 61.8%, SKILL.md alone 93.1% (375 runs), strict two-turn prompt 98.8%, with the runtime plugin 100%. These are self-reported on an internal suite and not independently verifiable.
  - A plugin enforces outside the prompt via hooks: PreToolUse (blocks edits to read-only files, bulk overwrites, hiding exit codes, reading restricted folders), scoped read-only subagents, PostToolUse (fingerprint log in a protected folder), and a Stop completion gate (test receipt matched to file fingerprints, blocks end of turn, returns a short error list).
  - Cheap models plus gates (a standard-tier model at low thinking) reached 100% in 5-9 min vs a large model alone at 94-98% in 14-18 min. A small model driving the whole build solo reached only 18%.
  - Platform is Google Antigravity (hooks/plugins), but the pattern maps to Claude Code hooks.
  - Series preview (fewer than 100% steps): cap error batches per turn at 3 root-cause groups, blind multi-agent review jury, signed receipts.
- New vs earlier sources: strongly supports "rules that must always hold belong in hooks/gates, not SKILL.md prose". It adds the honest-blocker status idea and the 'completion gate' idea. It echoes video 2 rule 10 (move must-never-break rules to hooks). Numbers come from one author's internal suite, so they are directional only.

## undated (est. Nov 2026, "2 days ago"; santosh-shinde Medium; cites papers up to Aug 2026 arXiv IDs) · Santosh Shinde · How I Measure the Quality of an Agent Skill
- Relevance: high (eval method).
- Key points:
  - Three separate checks: read the file (no model), watch whether it loads, compare paired runs with and without the skill. All three are needed to keep a skill. "A blank cell is not a pass."
  - Cited research: SkillsBench (87 tasks, 18 setups, pass rate 33.9% to 50.5%, but 13 tasks got worse); SWE-Skills-Bench (98 public skills, 76.59% to 76.93%, 92 skills with no detectable effect); a skill-smell study finding smells in over 99% of 238 skills; SkillLearnBench (more coverage did not guarantee use). Numbers are as reported by the author, not verified.
  - The body cannot cause its own load, so a "When to use" heading in the body is useless for triggering. Description quality is a separate test.
  - Format checks: `skills-ref validate` (name 1-64, matches folder, no doubled hyphen, description ≤1024). It says nothing about loading or quality. A description must name work and when. Body <500 lines is a recommendation, not a validity rule.
  - Trigger test: about 20 prompts, half intended loads and half near misses, expected label written first, 60% for editing the description and 40% held out for choosing a revision, then 5-10 fresh prompts. Fresh session per prompt, 3 runs each, a 0.5 threshold (load in ≥2/3 for positives, ≤1/3 for negatives). Record how the load was observed. Naming the skill bypasses discovery.
  - Paired runs: same repo snapshot, model, harness, tools and budget. Freeze the checks before the scored runs and keep every row, including regressions and checks that pass both ways. Start with 3 pairs per task, vary order, and compare time and tokens with the same counter. A drop sends you back to the procedure, not to more prose.
  - Keep a record with the skill version, model, checks defined before the run, load counts, gains, regressions and costs. The linked template is blank (no measured result for any skill).
- New vs earlier sources: adds the most operational eval recipe (train/validation split of trigger prompts, load-rate threshold, paired with/without runs, negative controls) and sobering evidence that average skill gains are small and sometimes negative. Contradicts the "more skills is better" hype. Aligned with agentskills.io's own optimizing-descriptions and evaluating-skills guides, which it cites.

## undated (est. Nov 2026, "1 day ago"; same security theme as item 1) · author not shown · Your Agents Skills Are Dependencies: Treat Them Like It
- Relevance: high (supply chain).
- Key points:
  - A skill is a folder of instructions and code that runs with your session's permissions. Install counts are a discovery signal, not an audit.
  - Three loading levels: metadata, instructions, scripts and resources. The exposure lives in level 3 (scripts).
  - Quotes Anthropic's guidance: a malicious skill can direct Claude to call tools or run code that does not match its stated purpose. Audit unknown sources for unexpected network calls, file access and out-of-purpose operations.
  - Skills change after install (a cloned directory is a moving target), so pin.
  - Four questions: what does it own (one workflow; a three-job skill triggers wrongly), what can it touch, what version (a commit or tag, "latest" is not a version), how will you verify it later (can you diff the update).
  - Practices: read SKILL.md and every script (not the README), pin a commit and record it, scope tools (a skill needing git does not need the whole shell), sandbox untrusted skills, re-read on update. Keep a short manifest file in the repo (skill, source, commit, tools, why).
  - Limits: a skill is not a sandbox (the permission model is), a safe skill can still be bad at its job, and an audit decays.
  - "Skills have no lockfile" is the author's observation. Not verified for all tooling.
- New vs earlier sources: adds the explicit manifest/lockfile artifact and the one-job-per-skill ownership test. Overlaps heavily with item 1 and the tail of item 2, confirming the "dependency" framing as the consensus of this batch.

# Videos

## 2026-08-03 · Jay E, RoboNuggets (YouTube gQeRjkb_Hlc) · Claude Code Just Changed Forever (6 NEW Rules by Anthropic Engineers)
- Relevance: medium (context engineering; skills are one part, with some marketing).
- Key points:
  - Summarizes a viral article by an Anthropic engineer ("Tariq", about 4.3M views) on new context-engineering rules for newer models. The video only relays it, so details are second-hand and garbled by the transcript. Verify against the original.
  - Claimed: Anthropic removed over 80% of the Claude Code system prompt for the newest models with no visible coding-benchmark loss.
  - The six changes: (1) rules to judgment: fewer strict rules, let the model use taste (e.g. "write code matching the surrounding style, comment density, naming, idioms"). Skills for creative work can just set a bar and let the model decide. (2) Examples to design interfaces: examples narrow the solution space for newer models, so give principles and design systems (an HTML brandbook linked from a skill like `/robo`). (3) Progressive disclosure: CLAUDE.md as a thin router to sub-index files, not a store of everything (affects tokens per session). (4) Simpler tool descriptions and no duplicated instructions or repeated reminders (less lost-in-the-middle). (5) Automatic memory: Claude now saves notes itself. The author adds a `/calibrate` skill that updates skills, CLAUDE.md and memory at the end of a session. (6) Richer references: HTML artifacts rather than only Markdown.
  - Recommends `/doctor` (installation checks, unused skills/MCP/CLAUDE.md, slow hooks) and sells a free "/doctor plus" skill. Example finding: a 2,900-line skill should become a router.
  - Hype flags: transcript gives "Claude 3.5", "Opus 5", "Fable 5" and an "Artificial Analysis" score of about 60/100 for current models. The model names may be artefacts of translation. The "80% prompt removed" and the view counts come from the video, not verified.
- New vs earlier sources: adds a trend against over-prescriptive instructions and example-heavy skills for stronger models. This is somewhat in tension with eval-driven numbered rules (item 3) and consistent with video 2 rule 4. Repeats progressive disclosure and thin routers. The HTML-artifact reference idea is new.

## 2026-10-05 · Jay E, RoboNuggets (YouTube VQyYzLJ6xos) · Anthropic Just Revealed 10 NEW Rules for Claude Skills
- Relevance: high (authoring checklist, relayed from the Anthropic skill authoring guide).
- Key points:
  - (1) Keep SKILL.md ≤500 lines, split into files, and keep references ONE level deep. Claim: with nested references Claude may only preview (about the first 100 lines) of the deeper file. A "feature of the new models". Unverified, but consistent with the spec's one-level rule.
  - (2) Any file over 100 lines gets a table of contents at the top, so a partial read can still navigate.
  - (3) Degrees of freedom: high freedom = plain instructions, medium = templates with parameters, low = exact scripts for fragile or risky tasks. One skill can mix all three. Overly strict instructions can limit newer models.
  - (4) Test on every model you will use: Haiku (is there enough guidance?), Sonnet (clear and efficient?), Opus/"Fable" (no needless explanation?). Skills written for older models may be too rigid for newer ones. Limit this to critical skills for cost reasons.
  - (5) Do not explain what Claude already knows. The context window is a "public good". Write descriptions in the third person ("creates customer invoices...", not "I can help...").
  - (6) Workflows with a copyable checklist, plus a "return line" (if a check fails, go back to step 2).
  - (7) Feedback loops: do, validate against a checklist, fix, repeat. This applies to non-code output (a style guide) too.
  - (8) Patterns: template, input/output examples, conditional workflow.
  - (9) Build for sharing: state installation steps and exact packages inside the skill, do not assume the dependency is present.
  - (10) Must-never-break rules belong in hooks (can be attached in the skill), not in ALL CAPS prose. E.g. block invoices over $10,000 without human approval.
  - The author notes the bundled skill-creator was last updated in March and sells his own "Skill Creator Plus". Marketing. The "Claude 5.5" model naming is from the transcript.
- New vs earlier sources: mostly repeats and extends the Anthropic authoring best practices. New relative to the spec in this repo's notes: degrees of freedom, per-model testing, third-person descriptions, TOC for >100-line files, return-line checklists, and hooks in place of prose rules. Item 10 is corroborated by the Google Cloud article above.

## Trends in this batch
- Supply chain thinking dominates: skills as dependencies, with pinning to a commit, read-every-script review, scoped `allowed-tools`, and a manifest/lockfile. Three articles converge on this.
- Concrete Claude Code attack surface is now documented: `allowed-tools` is not gated by workspace trust, `!` command injection, and plugin hooks or MCP inside skill folders.
- Evaluation is becoming the measure of quality. Trigger sets with near-miss negatives, held-out validation prompts, a load-rate threshold, paired with/without runs, k=3 reruns, pass^k, and recorded regressions. Research cited shows average skill gains are small, sometimes negative or null.
- Prose rules are not enough for must-hold constraints. Hooks and completion gates enforce them outside the context window (Google Cloud article, video 2 rule 10). ALL CAPS makes compliance worse, and the agent needs an honest "blocked/pending" exit.
- Lean cores with on-demand references remain the structural consensus (about 1,200-token core, 500-line cap, one-level references, TOC for long files), and single sources of truth avoid stale duplicates.
- With stronger models the advice shifts from strict rules and many examples toward principles, judgment and thin routers. Calibrate "degrees of freedom" per task risk and re-test old skills on new models.
- Catalog and popularity signals (stars, install counts) are explicitly distrusted. Judge domain fit and "when not to use" instead. Repo-local rules override external skills.
- Quality of sources is uneven: many are listicles, marketing or relayed summaries with unverified numbers (stars, installs, internal benchmarks, a translated video). Low-signal items are 2 and 4.

## Addendum 2026-11-29: Karpathy / ASD-STE100 (article, 2026-10-03, owner-supplied)
- Claim (relayed from a Karpathy post): humans now mostly review AI output, so make output easy to review. (1) Constrain text in the spirit of ASD-STE100: procedure sentences under 20 words, one action per instruction, one term per concept. (2) Prefer non-text output: procedural animations > interactive HTML > diagrams > constrained text; throwaway artifacts are cheap.
- Evidence: one author, one week, anecdotes, no measurement. Second-hand. Low confidence.
- Relevance to skills: about the shape of output for a human reader, not about authoring, testing or loading skills. Supports R14 (output contract) and R07 (no padding). No new rule.
- Caveat: do not apply strict STE to SKILL.md instructions; Anthropic and DeepMind advise explaining the why, which a 20-word cap and restricted vocabulary tend to remove.
- Already in this repo: Orca visuals and playgrounds, numbered single-action owner steps (HOM-220), same-term rule in Linear instructions.
