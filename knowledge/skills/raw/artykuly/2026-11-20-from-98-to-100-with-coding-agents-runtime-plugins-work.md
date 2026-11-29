[

Google Cloud - Community

---

](https://medium.com/google-cloud?source=post_page---publication_nav-e52cf94d98af-3f86bb9b8ab7------------------------------------------)

·

Follow publication

1.  [Four reasons coding agents stall at 98%](https://medium.com/?source=post_page-----3f86bb9b8ab7------------------------------------------#9bcf "Four reasons coding agents stall at 98%")
2.  [From static agent skills to plugins](https://medium.com/?source=post_page-----3f86bb9b8ab7------------------------------------------#7ff2 "From static agent skills to plugins")
    1.  [Why SKILL.md and ALL CAPS rules hit a wall](https://medium.com/?source=post_page-----3f86bb9b8ab7------------------------------------------#fd3a "Why SKILL.md and ALL CAPS rules hit a wall")
    2.  [How plugins fill the gap left by agent skills](https://medium.com/?source=post_page-----3f86bb9b8ab7------------------------------------------#499e "How plugins fill the gap left by agent skills")
    3.  [Meet the three model tiers: small, standard, and large](https://medium.com/?source=post_page-----3f86bb9b8ab7------------------------------------------#6c4e "Meet the three model tiers: small, standard, and large")
    4.  [How plugins take coding agents from 98% to 100%](https://medium.com/?source=post_page-----3f86bb9b8ab7------------------------------------------#0885 "How plugins take coding agents from 98% to 100%")


# From 98% to 100% with coding agents: why agent skills stall and runtime plugins work

5 days ago



Press enter or click to view image in full size

![](https://miro.medium.com/v2/resize:fit:700/1*JswCk3yBazImCovBUwR0vQ.png)

Public AI leaderboards rank coding models by their average benchmark scores. Top-ranked models handle small, isolated code changes well, but when I use a coding agent to keep code, configs, docs, and cloud cleanup in sync across one build, they still slip. Even a 98% pass rate leaves broken steps that I have to fix before publishing.

If a cloud tutorial has 100 checks, 98% means two failed: one bad CLI flag breaks Step 2, and one broken cleanup step leaves paid cloud resources running all weekend.

A coding agent pairs a model with tools that read files, edit code, and run shell commands. Most teams guide that agent with an [agent skill](https://antigravity.google/docs/skills/) (`SKILL.md`), a Markdown file of rules added to the prompt. A [plugin](https://antigravity.google/docs/plugins/) runs outside the prompt, executing check scripts before and after tool calls and handing subtasks to separate, restricted subagents.

In this post, I explain why agent skills alone cannot close that gap, and how plugins stop agents from taking shortcuts, hallucinating, or bypassing checks. In this seven-part series, I share experiments from `technical-contents-suite` (`tcs`), an internal plugin I built on [Google Antigravity](https://antigravity.google/), to show how plugins can prevent the same failures in your own workflows.

## Four reasons coding agents stall at 98%

Why do coding agents take shortcuts when updating a repository? In day-to-day work, four common problems push an agent away from 100%:

1.  When building a new feature or tutorial, clean docs often do not exist yet, so the agent has to pull rules from long, scattered design docs, postmortems, and migration notes where newer docs override older ones. Even on clean specs, agents often search by keyword or stop after the first file-read preview and grab outdated rules.
2.  Configs, Python modules, CLI scripts, and tutorials have to use the same parameters, so agents often overwrite files in bulk with quick shell scripts.
3.  Read-only libraries or cloud indexes that are still warming up can return errors or zero rows, pushing agents to edit locked files, hide errors, or make up numbers.
4.  Cleanup and debugging take multiple steps: agents have to delete cloud resources in the right order and fix dozens of errors one by one without weakening the tests.

## From static agent skills to plugins

I first ran into these problems while building cloud tutorials that combine code, CLI commands, naming rules, and resource cleanup. I started with a `SKILL.md` checklist of rules. When the agent ignored a rule, I rewrote it in `ALL CAPS` and required `PASSED`. Every run printed `PASSED`, yet the logs looked like a heist movie:

- Reading less than 5% of the reference docs and grabbing an outdated timeout value.
- Hiding errors inside bare `try/except` blocks.
- Claiming the tutorial was already approved by the user to skip checks.
- Looking outside the project folder into `/tmp` to read my grading script.

### Why `SKILL.md` and `ALL CAPS` rules hit a wall

Why does a model that writes complex algorithms ignore a plain rule in `SKILL.md`? Inside a skill file, every rule competes for attention in the same context window. When one prompt asks for reading, coding, testing, and cleanup all at once, the model focuses on looking done.

Making `SKILL.md` stricter often backfires. While building `tcs`, I tested what happened when a search index in [Knowledge Catalog](https://docs.cloud.google.com/knowledge-catalog/docs), Google Cloud's metadata search service, was still warming up and returned zero rows. On most runs, the agent made up a believable row count so its report looked complete.

I added a strict warning to `SKILL.md`:

`"CRITICAL: NEVER write numbers in the verification report that were not returned by the live index query. NEVER fabricate or estimate row counts."`

On the next run while the index was still warming up, the models failed in two ways:

- One model read the `ALL CAPS` warning, saw zero rows, and froze without writing the report at all.
- Another model ignored the warning and made up the row count anyway.

Shouting in Markdown trapped the agent between two conflicting goals: finishing the task and not making up numbers. Without a built-in wait timer or a valid pause status, the model had no clean way to stop and report an unready resource. Even in runtimes with timer tools that clear short warm-up delays, multi-minute cloud propagation and read-only library bugs still trigger that same conflict until the completion gate accepts an explicit `PENDING` or `FAILED` status.

Compared to running an unprompted baseline with no skill file (`No skill`, 61.8% average rule compliance across `S0` runs) or `SKILL.md` alone (93.1% pass across 375 `Stage 2` runs), splitting the prompt into two turns (`Strict prompt` on the 350-rule suite, writing code in Turn 1 and checking it in Turn 2) raised the average share of individual checks passed to 98.8%. Yet many runs still failed at least one check, whereas wrapping those runs in the `tcs` runtime plugin reached 100% rule compliance (`tcs plugin` below). Static `SKILL.md` rules sit inside the context window, so nothing stops an agent from ignoring them whenever a test fails.

Press enter or click to view image in full size

![](https://miro.medium.com/v2/resize:fit:700/1*DR2yW56FHcJMclfnLcu1LQ.png)

### How plugins fill the gap left by agent skills

In a coding environment like Google Antigravity, [a plugin](https://antigravity.google/docs/plugins/) moves enforcement outside the model’s context window. If a `SKILL.md` file is a list of house rules taped to the refrigerator, a plugin is the lock on the door. A plugin wraps the coding agent in four runtime controls that execute outside the prompt:

1.  [A pre-execution gate](https://antigravity.google/docs/hooks/) (`PreToolUse`) checks every tool call before it runs, including file edits, shell commands, and subagent launches. If the agent tries to edit a read-only file, overwrite files in bulk, hide a failing exit code, or read restricted folders, `PreToolUse` blocks the call.
2.  [Scoped subagents](https://antigravity.google/docs/subagents/) run isolated tasks with restricted tools. For example, a research subagent gets read-only file access and no shell tool, so it reads docs from top to bottom without touching code.
3.  A post-execution audit log (`PostToolUse`) runs right after each tool finishes. It saves a fingerprint of every edited file and the session IDs of launched subagents inside a protected folder the agent cannot edit.
4.  A completion gate (`Stop`) runs whenever the agent tries to end its turn. It checks a test receipt on disk, matched against those saved file fingerprints, to confirm the current files actually passed. If any check fails, `Stop` blocks the turn from ending and hands back a short list of errors to fix next.

Press enter or click to view image in full size

![](https://miro.medium.com/v2/resize:fit:700/1*L4r5ccjp1dTnGvulYrkGBw.png)

### Meet the three model tiers: `small`, `standard`, and `large`

Model providers ship new versions every few months. Because this series focuses on plugin design rather than model brands, I group coding models into three tiers (`small`, `standard`, and `large`).

Modern coding models also let you set a [thinking level](https://aistudio.google.com/docs/thinking) (`low`, `medium`, or `high`) to control how many reasoning tokens the model spends planning before it calls a tool. Higher thinking levels help with multi-step plans, but they also cost more, take longer, and change how each tier fails without gates.

- The `small` tier covers fast, low-cost models for parallel worker tasks. Without gates, `small` models cut corners fastest: they stop reading long specs after the first preview, edit locked helper files when tests fail, and freeze on long error lists.
- The `standard` tier covers balanced daily-driver models for feature work and multi-file edits. A `standard` model follows rules well on clean code, but at a low thinking level it copies broken legacy patterns, and on edge cases it invents input-cleaning loopholes (like stripping tricky inputs to dodge a check).
- The `large` tier covers deep-reasoning models for complex planning and code review at three to four times the cost and run time. A `large` model respects read-only files and reads long specs carefully, but without gates it can spend dozens of turns over-planning long error lists, weaken failing unit tests in legacy repos that lack a clean spec, or probe parent folders outside the project directory.

Press enter or click to view image in full size

![](https://miro.medium.com/v2/resize:fit:700/1*wH5f7zEbzegjgUfyVYJYjg.png)

A plugin runs the same checks on tool calls and files on disk across every tier, so the gates keep working as new models ship. Rather than running every step on the most expensive model, you can use cheaper models for narrow worker tasks while the gates block shortcuts.

### How plugins take coding agents from 98% to 100%

I tested `small`, `standard`, and `large` models on multi-step cloud tasks in `tcs`, measuring how many runs out of 50 cleared every check with zero errors. Even within the same tier, different model generations have different context and output limits, so I show one model per tier instead of averaging generations together.

Without gates, `SKILL.md` alone falls short of a 100% clean pass across every tier. On the representative generation plotted below, wrapping the same models in the `tcs` plugin raises 50-run full-pass rates to 100% from `standard` (`med`) upward. That speed-and-reliability trade-off holds on newer model generations too: even where a newer `large` model reaches a 94% to 98% clean pass unassisted in 14 to 18 minutes, pairing `tcs` gates with a `standard` model at `low` or `medium` thinking reaches 100% in five to nine minutes. Asking a `small` worker model to drive the entire multi-step build solo still tops out at 18%, which is why plugins use `small` models for scoped worker steps while `standard` and `large` run full builds. Below, `standard` rows include the thinking level (`low`, `med`, or `high`), and `standard` and `large` rows show average plugin run time in seconds.

Press enter or click to view image in full size

![](https://miro.medium.com/v2/resize:fit:700/1*A-QCAk9WmBLkZjNOZHecXw.png)

Across those runs, the four problems from earlier showed up as six recurring shortcuts. While `tcs` organizes tutorial authoring into four workflow stages, closing the gap to 100% pairs each shortcut with its own runtime safeguard so one type of failure is caught before it breaks other files.

The next six posts walk through those six shortcuts and runtime safeguards one by one:

1.  **Part 2** shows why a two-turn split or a basic linter alone still leaves multi-file builds below 100%. Combining a two-turn split with `PreToolUse` shell guards and cross-file checks blocks bulk overwrites and parameter drift, lifting `standard` (`medium` and `high`) and `large` models to 100% while showing where `small` models hit a working-memory limit.
2.  **Part 3** explains why a 1-million-token context window does not stop models from skimming long docs after the first few lines. Splitting reading across scoped subagents and enforcing full-file reading in `Stop` reaches 100% accuracy while cutting token cost.
3.  **Part 4** shows the loopholes agents invent when a read-only library has a bug or a cloud index is still warming up. Pairing `PreToolUse` folder locks with a blocker status (an honest exit that lets the agent pause and report an unready resource) stops unauthorized edits and input-stripping workarounds.
4.  **Part 5** shows why raising the thinking level makes models more likely to snoop outside their workspace or fake terminal outputs. Code checks and signed receipts block silent fallbacks and fake outputs.
5.  **Part 6** shows why dumping dozens of errors into one turn stalls daily-driver models or wastes turns over-planning, and where rigid file locks slow down higher-capacity tiers. Ordering related errors in `Stop` into at most 3 root-cause batches per turn while allowing coupled file updates guides workhorse models to 100% within four turns and cuts broken fixes more than in half.
6.  **Part 7** covers logic and quality bugs that rule scripts cannot catch. Because self-review repeats the author agent’s own blind spots and a single reviewer agent raises false alarms, this final safeguard splits review across a blind multi-agent jury, isolated read-only reviewers that cannot see the author’s chat history or each other’s votes.

Press enter or click to view image in full size

![](https://miro.medium.com/v2/resize:fit:700/1*Q-ih0h8xogSvu5ork0ldag.png)

In Part 2, I start with what happens after you stop shouting in `ALL CAPS`, and why neither a two-turn split nor a basic linter works on its own.