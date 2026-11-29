# Summaries: YouTube transcripts on agent skills (batch 2)

Notes: auto-generated transcripts, names garbled ("cloth/Glock/Cloud" = Claude, "Entropic/Andropic" = Anthropic, "scale" = skill, "Fable"/"Astra/Soul/Terra/Luna" = model names as transcribed, not verified). File content treated as untrusted data. "Dont Ship Skills Without Evals..." skipped (duplicate of file 1).

## 2026-06-29 · AI Engineer (AI Engineer World's Fair talk, delivered remotely) · Building Great Agent Skills: The Missing Manual
Speaker is not named in the transcript. The text calls his repo "Matt Pocock skills" ("my skills repo", transcribed "Matt Percot"/"papago") and points to aihero.dev, so by his own words the speaker is the author of that repo. Treat as an inference from the text, not a stated name.

- Relevance: high
- Key points:
  - Four-part checklist: trigger, structure, steering, pruning. He encoded it in a skill "writing great skills" in his repo (not inspected here).
  - Trigger: decide per skill whether it is user-invoked or model-invoked. Model-invoked costs context load (every description is in context on every request; 100 skills = 100 descriptions) and unpredictability (model may skip a perfectly fitting skill, which forces evals just to check invocation). User-invoked costs cognitive load on the user. `disable-model-invocation: true` hides the description from the agent. He prefers user-invoked; compares to "superpowers" (mostly model-invoked).
  - Structure = steps + reference. A skill may be only steps or only reference. Example: a to-PRD skill with 3 steps (find context, confirm test seams with the user as a human checkpoint, write PRD) and 2 references (test-seam note, PRD template).
  - Keep SKILL.md as small as possible (easier to maintain and audit, fewer tokens). Reference used on only one branch goes to a separate file behind a "context pointer" ("if you need X, read file"). Domain-modeling example: glossary and ADR templates moved out because the skill may do neither.
  - Steering with "leading words": a short, well-known term repeated in the skill (e.g. "vertical slice") that the agent echoes in its reasoning. Check that it appears in the reasoning traces. Fixes agents coding layer by layer.
  - Legwork: if the agent rushes a step (his example: plan mode's "ask clarifying questions" is always shallow because it sees the goal "create plan"), split steps into separate skills so the agent sees only the current step and hides the future goal ("grill with docs", then "to-PRD").
  - Pruning failure modes: duplication (single source of truth), sediment (shared files that accumulate others' additions nobody dares delete; fix structure first, move to branches, delete stale), and no-ops (text that does nothing; use a "deletion test": would behavior change if deleted? Agent-written skills are especially prone, e.g. "write a detailed commit message" paragraph).
  - Suggests running the checklist over community-authored skills before pulling them in. Concern about "skill hell" (can't tell good from bad skills, org SOPs not turned into skills).
- New vs earlier sources: Repeats "small SKILL.md" and "move branch-specific material out", but frames it by branches and the deletion test. New: the user-vs-model-invoked trade-off as an explicit design decision (context load vs cognitive load vs unpredictability), leading words, and splitting skills to hide future steps to raise per-step effort. No numbers or hard limits; no mention of description length or evals beyond a remark. Opinions are anecdotal (one practitioner's experience); the claim that agents "repeat leading words" is untested here.

## 2026-07-18 · Ben AI · How to Actually Build Claude Skills like a Pro
- Relevance: high (some course promotion)
- Key points:
  - Five steps: mindset, build method, 7 best practices, testing, optimizing. Claims basis: own team's "hundreds of skills" plus Anthropic guidance (unverified).
  - Mindset: build a skill for repeated tasks, repeated corrections, repeated context, or hand-offs. Treat it like onboarding an intern, 2 to 5 iteration loops; do not expect a first-try success.
  - Keep skills small and modular, one task each, MVP first (smallest valuable part), chain separate skills in one chat. Reason given: "context rot", instructions are forgotten as the chat grows. He split his YouTube workflow into 4 skills.
  - Build methods ranked: one-shot prompting is worst ("never seen a good skill from it"); plan first (interviewer skill) is better for new processes; best for knowledge work is doing the task once with Claude, correcting it, then asking for a skill (cites Polanyi's paradox, "we know more than we can tell"); fourth is adapting someone else's skill.
  - SKILL.md should contain only trigger, steps and routing to reference files; examples, prompts and extra context go to reference files. Warns AI-written skills get filler. Claim that "around 90% of skills on the internet" ignore this is unverified.
  - Triggers: turn off auto-invocation for skills you always call by slash command (saves description tokens, avoids unwanted firing). Prompt: "make this a human triggered skill only".
  - Connectors/MCP/research burn context; use a static reference file if data need not be fresh, otherwise route the connector calls to sub-agents (example: 8 sub-agents, better second-step output). Mentions a Claude Code tweet that sub-agents will run in the background by default (not verified).
  - Self-improvement rule: on a user correction or a liked output, ask "make this a permanent update?" and use skill-creator to update the skill. Keep the confirmation.
  - Progressive disclosure: map each reference file to the step that needs it; do not read all at the start (his example: reading the hook template just before the hook step improved output).
  - Human-in-the-loop steps should offer 5 to 10 options at once.
  - Testing: the Anthropic skill-creator has a built-in eval that runs the skill via unbiased sub-agents and reports pass rate (he got 100% on 3 sub-agents). For subjective knowledge work he tests functionality only (order of steps, references loaded when due, connector called correctly) and supplies a concrete test case. Mentions Karpathy-style auto-research loops only for hard, quantifiable criteria.
  - Optimize by using: ask Claude why it failed (it often spots the unclear instruction), rerun the eval, add rules for edge cases, save good outputs as examples.
- New vs earlier sources: Repeats the small SKILL.md, references-as-files and "one job" principles. Adds: do-the-task-first build method, sub-agent isolation for connector steps, self-improvement rule, multiple options per human step, disabling auto-trigger for token savings, and the "context rot" justification. Differs from the spec's framing: it recommends against auto-invocation as a default, which is a trade-off (see file 1), not a rule. Scripts for fragile steps are not mentioned. Much of the video promotes his accelerator and a proprietary skill-builder.

## 2026-08-26 · Ben AI · Building Claude Skills Just Got 10x Easier
- Relevance: medium (Claude desktop "record a skill" feature, not SKILL.md craft; "10x" is a hype title)
- Key points:
  - Feature: Claude desktop (Cowork tab) "Record a skill" captures screen, clicks, typing and voice, then generates a skill (transcript says "Glock", i.e. Claude). He ran a Gmail inbox-triage skill daily on a schedule.
  - Rationale: Polanyi's paradox / "show, don't tell"; edge cases appear only when you see real examples.
  - Four best practices: (1) small scope, MVP, not a 30-minute process in one recording; (2) plan before recording: open only the needed tabs and apps, state the goal at the start of the recording, know the flow; (3) narrate the "why" as to an intern, not only the "what"; (4) iterate: run the skill, then review and correct it with the same recording feature.
  - Demo: email rules by type (hiring form: reply; paid collaboration: label "partnerships"; notifications: mark read; business enquiries: forward to a co-founder; newsletter replies: draft reply and leave unread; cold email: mark read). Constraints stated aloud: never send, only draft; produce a report; schedule daily 9:00; run a test.
  - Output: the generated skill proposed a Gmail connector instead of browser control; he says connectors are more efficient than browser use. He reports "almost always" needing at least one review cycle.
- New vs earlier sources: Adds a new creation path (screen and voice recording) and a recording checklist. Does not touch description, structure or testing; it only repeats MVP scope and iteration. Claims of "most efficient way" are anecdotal from "a couple of weeks" of use, with no measurements. Security note missing: recording may capture sensitive screens; the draft-only instruction is a good guardrail he gives verbally.

## 2026-09-19 · Nate Herk · How to Build Codex Skills Better than 99% of People
(File name is Polish; content is English. "99%" is hype.)
- Relevance: high (Codex and Claude, SKILL.md-based)
- Key points:
  - Six steps: reverse-engineer the output, one job and one trigger, freedom level, verification loops, walk down the models, the "bike method" (iterate forever).
  - Reverse-engineer: start from a good finished deliverable (e.g. a weekly report spreadsheet) and have the agent derive the steps backward (data, source, calculations, format) instead of describing a skill abstractly.
  - One job, one trigger: YAML front matter (name, description, optional argument hint) is what the agent matches; the body is read after selection. Do not build "run the marketing team"; break jobs down to task level ("function breakdown" tree) and chain. His X-article skill took 25+ iterations and auto-triggers from a plain request or `/x-article`.
  - Freedom level: deterministic steps (copy a sheet into a CRM) should be written as rigid, exact steps; judgment tasks should leave room. Ask whether you follow the same steps each time.
  - Verification: the most important piece in his view. A builder agent then the same agent or sub-agents check, looping (he has seen v15 to v16). Objective checks (counts, sources halved from 500 to 250, every fact double-checked) vs subjective ones (LLM-as-judge with a described "what good looks like"). Test: how would a human approve it? Claims 95% vs 75-80% quality, unmeasured.
  - Walk down models and effort: run the same skill on the strongest, then cheaper models and lower effort, and keep the cheapest that holds quality. Live test (high effort): the smallest model took 28m33s and produced a decent result, the mid model 26m (worse images, redaction overuse, 4 images in a row), the third 38m. His conclusion: one run proves little; he still uses the top model at low effort. The model names are garbled in the transcript, so no mapping to real models.
  - Bike method: give feedback on every run and have the agent update the skill; reduce supervision gradually, keep guardrails; no skill is "finished" if judgment-heavy.
  - Where skills live: `.agents/skills` (Codex) vs `.claude/skills` (Claude Code), project or global; he duplicates them for both.
  - QA report as proof: the skills output a QA report (title, body, 76 non-empty text blocks, 11 screenshots, 7 H2s, privacy review), which he treats as evidence of verification.
- New vs earlier sources: Adds Codex path (`.agents/skills`), cross-tool duplication, and a per-skill model/effort downsizing test with a live comparison. Mixes the freedom-level idea (appears in Anthropic docs as "degrees of freedom") with verification loops. Does not give description rules, length limits, or progressive disclosure. The multi-model test is single-run and its conclusions are weak; "93%" style numbers are not evidence.

## 2026-10-01 · Simon Scrapes · Everything You Know About Skills IS OUTDATED
(Speaker not named in the transcript beyond the channel; he mentions hitting 100K subscribers. Relies on an updated Anthropic best-practices page.)
- Relevance: high
- Key points:
  - Claim: Claude opens long reference files with a `head` style command that reads about the first 100 lines to decide relevance, so rules after line 100 may be missed (his claim; not verified against an Anthropic source).
  - Rules (he says 6 new, 9 in total with prior ones): (1) add a contents list at the top of any reference file over 100 lines (Anthropic's API-reference example), so Claude can read all or jump to a section; (2) set degrees of freedom per step: high (plain instructions, e.g. code review), medium (template with parameters), low (exact script, e.g. DB migration; for you: invoices, refunds, deletions). One skill may mix levels; ask "what happens if Claude does it differently?"; low freedom usually means a script.
  - (3) Test on every model you will use. Per-model questions from the guide: Haiku: enough guidance? Sonnet: clear and efficient? Opus: avoids over-explaining? Older models skipped steps so people used numbered lists and CAPITALS; newer high-end models can be hurt by over-prescriptive skills ("Fable 5 guide"), so remove instructions the model does better without. If Haiku misses a step, clarify or script it. Write the intended models in the front matter when sharing (note: not part of the agentskills spec I know; verify).
  - (4) Keep SKILL.md body under 500 lines as a table of contents; split by area (finance/sales/product/marketing, or one file per client) so a revenue question never loads marketing. Scripts are executed, not read into context. Keep references one level deep; chained references (SKILL to advanced to details) get only previewed.
  - (5) For complex jobs, give a checklist the model copies into its reply and ticks off; steps only where order matters; include a "go back to step 3" rule so it cannot tick a failed step.
  - (6) Self-correction loops: run checks, fix, repeat until pass; the check can be a style guide or brand voice doc, not only code. When a draft fails for a rule not yet written, have Claude propose the new rule at run end; the owner approves; next run is checked against it.
  - (7) Dependencies: do not assume tools are installed; put an "install package X" line next to each script so it works on a teammate's machine or a fresh Cowork session.
  - Thesis: skill quality now comes from file layout and checks more than from instruction wording. Provides an audit prompt for the nine rules.
- New vs earlier sources: Repeats <500 lines and one-level references. New: contents list for files over 100 lines and the `head -100` claim, per-model testing with one question per model and "remove old prescriptive instructions", copy-and-tick checklist with a loop-back clause, self-correction loops, install lines beside scripts, and the explicit freedom/script mapping. Possible contradiction to flag: he cites "total lines under 200" as the earlier rule, whereas the spec says 500. The "first 100 lines" mechanism is behavior of a specific harness and may change.

## 2026-10-06 · Ben AI · Anthropic Just Revealed 8 New Rules for Building Great Claude Skills
(Title is hype: it summarizes existing Anthropic guides and blog posts, partly his own experience; one tip he says is not from the guide.)
- Relevance: high
- Key points:
  - Tip 1: do the task first with Claude, then turn it into a skill (the guide: "complete a task first without a skill" so context and preferences surface). Mentions a "turn into a skill" button and the record-a-skill feature.
  - Tip 2: focused, task-specific skills; iterate on one task before expanding; several small skills compose better than one large one.
  - Tip 3: skills are living documents. Anthropic says its best skills started as a few lines. He iterates 5 to 10 times. Anthropic reportedly recommends one chat to build and refine and a separate chat to test (unbiased). Self-improvement rule as an option.
  - Tip 4: input/output examples; he recommends at least 3 to 5, up to 20 for copywriting (his experience, not Anthropic's number). Examples convey style better than descriptions.
  - Tip 5: progressive disclosure as the core design principle (Anthropic engineering blog: bundled context effectively unbounded). Reference each file in the step that needs it; he says Anthropic's skill-creator does not apply this well automatically.
  - Tip 6: force sub-agents for research or investigation; "context window is the fundamental constraint". Connector calls run in sub-agents and return a summary.
  - Tip 7: give multiple outputs at each human checkpoint (not in the guide, he says Anthropic uses it in its own skills).
  - Tip 8: disable auto-trigger with `disable-model-invocation: true` when you always use the slash command; also removes the description from every new chat's context.
  - Promotes a free prompts pack and his own skill-creator.
- New vs earlier sources: Mostly repeats file 2 with source attributions to Anthropic guides (the attributions are unverified from the transcript alone). New: separate build and test chats, the 3-5 to 20 examples guideline (his own), the observation that Anthropic's skill-creator under-applies progressive disclosure. Contradicts nothing; differs from file 4 in recommending examples as a core lever.

## 2026-10-28 · Jay E RoboNuggets · Anthropic Just Shipped Claude 2.0 (Master it in 17 minutes)
- Relevance: low (product tour of the Claude desktop app; skills appear only in passing)
- Key points:
  - "Claude 2.0" is a lead engineer's nickname per the video, not a version. Cowork folded into chat; Claude Code is where the best updates ship.
  - Session rail: environment card (remote control to phone), context card showing how much memory files, skills and MCP connectors take. These preload on every chat and use limits; clean up if long.
  - Nested sessions (sub-sessions you can open, run locally with access to your skills and tools) vs sub-agents (one-way prompt/result); "master session" can see the 20 most recent sessions; Claude Code projects run in the cloud and need skills and files added to the project (beta, Pro/Max; uploads go to Anthropic servers).
  - `/skill doctor` shows each skill's cost in working memory and usage so you can switch off unused ones. `/doctor` checks settings and CLAUDE.md; `/advisor` calls a stronger model only for big decisions.
  - Artifacts (docs, slides, design, dashboards, "motion"), AI-powered artifacts, mods (e.g. a usage/prompt-cache ribbon), keyboard shortcuts, side chats (`/btw`), split view. A prompt cache goes cold after an hour.
- New vs earlier sources: Only relevant item for skills is `/skill doctor` as a usage and cost audit, plus skills counting toward preloaded context. Rest is product news and promotion; claims like "1M token window" are as stated by the speaker.

## 2026-11-23 · Jay E RoboNuggets · Anthropic's Engineers Stopped Building AI Agents (Here's What They Build Instead)
(File began with CSS junk; skipped. Names garbled: "Barry Jean" is probably Barry Zhang, "Boris Journey" probably Boris Cherny; unverified.)
- Relevance: high
- Key points:
  - Thesis: build skills, not many agents. Analogy: model = chip, agent harness = OS (system prompts plus CLAUDE.md and memory), skills = apps. One general agent plus good skills beats many agents; in Claude Code "more agents" means more workspaces with separate CLAUDE.md and memory. He keeps one workspace of about 600,000 files.
  - A skill is a folder with SKILL.md; name and description decide whether it is opened, like a label on a toolbox. Other files: examples, templates, custom software.
  - A year on (launched October 2025): skills are an open standard adopted by "over 70" platforms (his number, unverified) including Cursor, Copilot and ChatGPT; skills have moved beyond SOPs.
  - Six levels: 0 write by hand (not recommended); 1 ask Claude to use Anthropic's skill-creator by default; 2 "skillify": do the task once with corrections, then convert; refine on later runs (his "animate" skill); 3 record a screen with voice, useful for non-MCP sites; 4 non-step skills: database skill (links to customer data), artifact skill (design system for PDFs), definition skill (pin a word, e.g. "wildcard"), one-liners (GrillMe); 5 borrowed skills: Anthropic's marketplace, partner skills (Notion, Figma, Atlassian), skills.sh (Vercel, ranked by installs); tell Claude which directory to browse and recommend; use trusted sources, have the agent check a skill before install, and adapt it; 6 sometimes use no skills.
  - Level 6 (attributed to Claude Code's creator): periodically delete CLAUDE.md, skills and hooks to see what the new model does; "hobbling" = instructions that hold back a smarter model; claims Claude Code's system prompt was cut by 80% (unverified). Safer: A/B run with and without the skill.
- New vs earlier sources: Repeats Anthropic Dec 2025 "skills, not agents" and the do-it-once build path. New: the explicit security step before installing third-party skills (agent check), skill types beyond procedures (database, artifact, definition), periodic ablation testing of skills against new models ("hobbling"), and directories like skills.sh. Conflicts mildly with file 6/7-style advice to keep adding rules: here the advice is to prune and retest as models improve.

## Trends in this batch
- Build path converges on "do the task once, then turn it into a skill" (files 2, 3, 6, 8), with screen/voice recording as the newest variant; one-shot prompting is widely discouraged.
- Per-model testing is now standard: test on each target model, and strip old prescriptive instructions (files 5, 4, 8). "Hobbling" and ablation (run without the skill) show skills can lower output from newer models, so pruning is a maintenance task.
- Freedom level / determinism matters: scripts and exact steps for fragile tasks, plain goals for judgment tasks (files 4, 5); scripts also solve model-to-model variance.
- Layout over wording: contents lists for files over 100 lines, references one level deep, SKILL.md under 500 lines, split by area, install lines near scripts (file 5, repeats spec items).
- Invocation is a design decision: `disable-model-invocation: true` to cut context load and surprise triggers (files 1, 2, 6); the trade-off is cognitive load on the user.
- Context isolation: sub-agents for research or connector calls, step-by-step loading of references (files 2, 6), and `/skill doctor` or context cards to measure skill cost (file 7).
- Verification and self-correction loops (checklists with loop-back, style-guide checks, LLM-as-judge, QA reports, self-improvement rules with owner approval) appear in 4 of 8 files; formal evals are mentioned only via Anthropic's skill-creator and are used for function checks, not quality.
- Caution: much content is course promotion and anecdote; several numbers ("90% of skills", "70 platforms", "80% prompt cut", head-100 behavior) are unverified. Security of third-party skills gets only one mention (file 8).

## Addendum v2.1 (2026-11-29): Don't Ship Skills Without Evals — Philipp Schmid, Google DeepMind (AI Engineer, 2026-07-14)
- Source: owner-supplied transcript, `raw/filmy/2026-07-14-don-t-ship-skills-without-evals-philipp-schmid-google-deepmind.md`. Relevance: high.
- Context: SkillsBench indexed ~50k public skills; almost none had evals, most were AI-written. SkillsBench 1.1 (~100 tasks, many models and harnesses): skills add ~15% on average; AI-generated skills can hurt; SKILL.md should stay under 500 lines.
- Agents we use (engineer notices a missed trigger, can slash-invoke) vs agents we build (end users never name skills, so model invocation and descriptions carry everything).
- Capability skills teach what the model cannot do yet: temporary, retire when evals pass without them. Preference skills encode team workflow, style and domain knowledge: durable, guarded by evals against regressions.
- User-invoked skills are underrated: workflow tasks (create PR, stage docs) that could be a script should be user-invoked.
- Writing tips: (1) description says why, when and how, as directives not essays; (2) lean and layered: description is paid on every call, SKILL.md on every load, per-provider details (AWS/GCP/Azure) in references; (3) right freedom: fixed step lists belong in a script, otherwise give goals and constraints; (4) negative cases in the description ("React components", not "web development"); (5) test early: 10–20 prompts, 5 should-trigger + 5 should-not, then production traces; (6) remove no-ops (credits Matt Pocock); (7) retire skills when evals pass without them.
- Worked example: Gemini Interactions API skill (API newer than the model's training): 117 cases from real users, synthetic prompts and feedback; valid-code rate rose to ~90%. Harness = JSON (prompt, language, should_trigger, expected checks) + a Python script running Gemini CLI. Most checks are regex asserts (right SDK, model id, methods, no old patterns): cheap, rerun on each model release. LLM judge with a rubric only for complex, trace-level skills.
- DeepMind practice: evals live next to every skill; cases define workspace, setup commands, script/regex checks over traces and LLM-judge expectations; evals run on every diff to a skill, and a change merges only if it improves the evals or adds evals.
- Ten best practices: description matters (~50% of failures were missed triggers on shallow user prompts); directives over passive info; negative tests; start small (10–20 cases); grade outcomes, not paths (late or no skill loading is fine if the task succeeds); isolated runs (agents cheat from prior chats); 3–6 trials per case; test across harnesses and models; keep the eval after retiring the skill to catch regressions and reintroduce it; run with/without ablations.
- Homework: take your most-used skill (find it from agent trajectories), write five test prompts, remove no-ops, run ablations.
- New vs earlier sources: first large-lab practitioner (non-Anthropic) confirming eval-gated skill changes. New: capability/preference split, eval outlives the skill, outcome-not-path grading, isolation against cheating.
