1.  [1\. What a Skill Actually Is](https://medium.com/?source=post_page-----f7ed7e368d90------------------------------------------#9549 "1. What a Skill Actually Is")
2.  [2\. The Directory Structure](https://medium.com/?source=post_page-----f7ed7e368d90------------------------------------------#a1c9 "2. The Directory Structure")
3.  [3\. The Lean Core Principle](https://medium.com/?source=post_page-----f7ed7e368d90------------------------------------------#ef3b "3. The Lean Core Principle")
4.  [A. Mandatory Operational Protocol](https://medium.com/?source=post_page-----f7ed7e368d90------------------------------------------#f856 "A. Mandatory Operational Protocol")
5.  [B. Semantic Enum Anchors](https://medium.com/?source=post_page-----f7ed7e368d90------------------------------------------#1c47 "B. Semantic Enum Anchors")
6.  [C. Critical Query Patterns](https://medium.com/?source=post_page-----f7ed7e368d90------------------------------------------#88ae "C. Critical Query Patterns")
7.  [4\. Rule Design: Every Rule Should Be Traceable](https://medium.com/?source=post_page-----f7ed7e368d90------------------------------------------#ea8b "4. Rule Design: Every Rule Should Be Traceable")
8.  [5\. References: The On-Demand Knowledge Layer](https://medium.com/?source=post_page-----f7ed7e368d90------------------------------------------#29d0 "5. References: The On-Demand Knowledge Layer")
9.  [schemas.md](https://medium.com/?source=post_page-----f7ed7e368d90------------------------------------------#d54b "schemas.md")
10. [sql_recipes.md](https://medium.com/?source=post_page-----f7ed7e368d90------------------------------------------#3954 "sql_recipes.md")
11. [abstention.md](https://medium.com/?source=post_page-----f7ed7e368d90------------------------------------------#78ae "abstention.md")
12. [6\. The Dual Maintenance Path Trap](https://medium.com/?source=post_page-----f7ed7e368d90------------------------------------------#3043 "6. The Dual Maintenance Path Trap")
13. [7\. The Second Skill: When to Split](https://medium.com/?source=post_page-----f7ed7e368d90------------------------------------------#7029 "7. The Second Skill: When to Split")
14. [8\. Testing a Skill Change](https://medium.com/?source=post_page-----f7ed7e368d90------------------------------------------#7d50 "8. Testing a Skill Change")
15. [Closing](https://medium.com/?source=post_page-----f7ed7e368d90------------------------------------------#71ce "Closing")


Nov 17, 2026


_Structure, content strategy, and the design principles behind knowledge contracts for analytics agents_

Full Conversational Analytics Article series available here:  
[https://thecrazyhippo.substack.com/](https://thecrazyhippo.substack.com/)

Press enter or click to view image in full size

![](https://miro.medium.com/v2/resize:fit:700/1*eLppJbn0_z-T400UY16seQ.png)

Everyone reaches for `SKILL.md` as if it were a long system prompt. The instinct is understandable — you have domain knowledge to convey, so you write it down. You know your schema has an unusual column. You know your metric definitions diverge from conventions. You know there are three query patterns that will silently produce wrong answers if the agent reasons from its training prior. So you describe them. You write them down. You append them to the context.

But a skill is not a prompt. It is a **structured knowledge contract** between the agent and the domain, and the difference matters enormously at evaluation time. A prompt is written once and hoped to be sufficient. A skill is engineered, tested, and refined against benchmark failures. The structure is the point. The discipline is the point. A well-formed skill is a precision instrument — not a wall of text the model has to parse under pressure, but a navigable knowledge layer that the agent can query, fetch from, and reason with at the right moment.

If you’re building an ADK agent for a non-trivial analytics domain and you’re treating your skill as a long system prompt, this article is for you.

Press enter or click to view image in full size

![](https://miro.medium.com/v2/resize:fit:700/1*Bt9et-tbFV6t5Na1YVjGwg.png)

A skill is not a prompt..

## 1\. What a Skill Actually Is

In the Agent Development Kit (Google Agent Framework), a skill is a directory-based knowledge structure loaded via `SkillToolset`. When the skill is mounted, its core instructions (the `SKILL.md`) are prepended to the agent's context. But — and this is the part most people miss — the skill also exposes a callable interface. The agent has access to `load_skill_resource` and `list_skill_resources` tools, which means it can navigate the skill's reference files on demand, fetching specific documents only when they're relevant to the current query.

This is the key architectural insight: **the skill is on the execution path, not just in the context window.** It’s not passive context the model receives and processes once. It’s a callable knowledge layer the agent can interrogate at reasoning time.

Compare this to raw system prompt injection. A system prompt is static — you load everything you know into the context on every turn and hope the model attends to the right parts. A skill exposes structure the agent can navigate. The `SKILL.md` core gets loaded every time. The reference files get fetched only when needed. You pay the token cost precisely when the knowledge is required — not on every turn regardless of relevance.

What `load_skill_resource` enables, concretely: the agent can fetch a full schema reference, a library of verified SQL recipes, or an abstention boundary document at the moment it needs them, without those documents consuming context budget on queries where they're irrelevant. That's not a detail — it's the whole design premise.

## 2\. The Directory Structure

Here is the structure I use for the analytics skill in this evaluation system:

Press enter or click to view image in full size

![](https://miro.medium.com/v2/resize:fit:700/1*Ki4c-m7o0IEe2c5aWH688A.png)

The design is **two-tier**, and the tiers are not arbitrary. They reflect two distinct questions: what does the agent need on _every_ query, and what does the agent need for _specific_ query types?

**The core (**`**SKILL.md**`**)** answers the first question. It contains the operational protocol, the critical enum anchors, and the small number of query patterns that, if wrong, cause systematic benchmark failures across many scenarios. The budget is tight — deliberately. I target around 1,200 tokens. Everything that exceeds that budget belongs in references.

**The references** answer the second question. A complex schema relationship only matters when the query touches those tables. A time-windowed attribution recipe only matters when the prompt involves campaign attribution. The agent fetches these files when relevant; the token cost is zero when they’re not.

The trap — and I’ve seen it repeatedly — is putting everything in the core. A 6,000-token `SKILL.md` is just a very expensive system prompt with a nicer filename. It defeats the on-demand architecture, forces the model to attend to irrelevant content on every turn, and makes the skill nearly impossible to maintain because every change requires reasoning about interference with every other section. Keep the core lean. Move depth into references. That's the structure the ADK architecture was designed for.

## 3\. The Lean Core Principle

The `SKILL.md` core should contain exactly three categories of content, and nothing else.

Press enter or click to view image in full size

![The Lean Core..](https://miro.medium.com/v2/resize:fit:700/1*WhqFlcaTzzKLCZTd0gFxJw.png)

The Lean Core..

## A. Mandatory Operational Protocol

Rules the agent must follow on every single query without exception. Not guidelines. Not suggestions. Mandatory constraints that are non-negotiable regardless of query type.

Examples from the analytics skill:

- Always use fully-qualified table names (`{PROJECT_ID}.{DATASET_ID}.table`)
- Never compute aggregates outside SQL — all arithmetic over result sets happens in the query, not in Markdown
- Always dry-run before executing — zero byte tolerance for unvalidated queries
- Return intermediate reasoning steps as inline comments in the SQL, not as prose

These rules are always relevant. They belong in the core.

## B. Semantic Enum Anchors

This is the highest-ROI content category in the entire skill, and it’s the one most engineers underinvest in.

For every column where the model’s training prior diverges from the actual data, you need an explicit, machine-readable anchor. Not a note. Not a reminder. A precise specification with the exact values that exist in the dataset.

Here’s what this looks like in the analytics skill:

Press enter or click to view image in full size

![](https://miro.medium.com/v2/resize:fit:700/1*oX2vmUvYKieYhS3lMUeXdQ.png)

The model’s training prior for `gender` leans toward `'Male'` and `'Female'`. The actual dataset uses `'Man'` and `'Woman'`. No amount of prompt engineering will fix this reliably — you need an explicit, machine-readable anchor. When the agent encounters a gender-based filter query, it should not be _inferring_ what values to use. It should be _reading_ them from the skill.

The same applies to `return_rate_percent`. A model reasoning about return rates from its training prior will assume a 0.0–1.0 ratio. The dataset uses 0–100. A threshold query like `WHERE return_rate_percent > 0.15` returns no rows and fails silently. The anchor closes this failure mode precisely.

The enum anchor is a precision correction, not a suggestion. Treat it accordingly.

## C. Critical Query Patterns

The small number of domain-specific patterns that, if the agent gets wrong, produce confident but incorrect answers. Not all query patterns belong here — only the ones with no obvious fallback, where the model’s default reasoning leads to a systematically wrong result.

Complex patterns — everything beyond the critical handful — belong in `references/sql_recipes.md`. The decision of what goes in the core versus references should be driven by data: if a pattern type causes benchmark failures, it's core material. If it's been stable across all scenarios, it can stay in references.

## 4\. Rule Design: Every Rule Should Be Traceable

Rules are the spine of the `SKILL.md`. Three principles govern how I write them.

**Number them.** Numbered rules are auditable. When a benchmark failure is traced to a missing or incorrectly specified rule, I can say “add Rule 13” rather than “add something somewhere about derived metrics.” The number is a handle — the agent can reference it in its reasoning chain, which makes trajectory evaluation considerably cleaner. When the evaluation harness flags a trajectory quality failure, a numbered rule citation in the agent’s reasoning is far easier to diagnose than an unmarked reference to an implicit constraint.

**Make them negative when the failure mode is specific.** “Do not use `COUNT(DISTINCT clicked) / COUNT(DISTINCT opened)` for CTR calculations" is more reliable than "use the correct CTR formula." The negative form closes the specific failure mode rather than leaving interpretation open. The model's training prior may have a well-formed belief about what a "correct CTR formula" looks like. What you want is for that prior to be overridden by an explicit prohibition on the specific failure pattern you observed.

**Trace every rule to a benchmark failure.** If you cannot point to the scenario that motivated a rule, it’s speculative prompt engineering. Rules without evidence accumulate into noise. The discipline is firm: no rule that isn’t traceable to a real failure or near-miss in the evaluation harness.

Three examples from the analytics skill, with the failures that motivated them:

- **Rule 6 (CTR formula):** Motivated by `case_05`, where the agent used `COUNT(DISTINCT clicked) / COUNT(DISTINCT opened)` and returned a 100% CTR. The ground truth was approximately 900% (more clicks than opens, due to repeat-click behaviour and the metric being computed per-event rather than per-user). The rule explicitly prohibits the `COUNT(DISTINCT)` formulation for this metric.
- **Rule 5 (Unresolved ticket anti-join):** Motivated by `case_12` and `case_40`, where the agent used an `ARRAY_AGG` heuristic to identify unresolved tickets instead of the correct `NOT IN` anti-join against the resolution event set. Both scenarios returned plausible-looking but wrong counts. The rule specifies the anti-join pattern explicitly and prohibits the aggregation-based alternative.
- **Rule 13 (Derived Metric Rule):** Discovered not via a scenario failure but via the typed faithfulness guard flagging a `derived_arithmetic` discrepancy — the agent was computing `average × count` in Markdown prose to produce a total, rather than using `SUM()` in SQL. The rule prohibits post-query arithmetic and mandates that all aggregate metrics be computed inside the SQL statement.

Rule 13 is a good example of the value of automated evaluation. Without the faithfulness guard scanning for derived arithmetic, this failure mode would have looked like a correct answer — the numbers would have been close, the reasoning would have sounded right, and a manual reviewer would likely have passed it. The harness caught it. The rule now prevents it.

## 5\. References: The On-Demand Knowledge Layer

`references/` is where the depth lives. Three files cover the full knowledge surface.

## `schemas.md`

Full schema documentation — everything the core omits for token economy. Column types, foreign key relationships, scale notes for ambiguous columns, sample values for columns whose actual distribution matters for query design.

In the evaluation system, the JEV (Judge Evaluation Vector) pre-flight can pre-fetch the relevant table section from `schemas.md` before System 2 starts reasoning. This saves a `get_table_schema` tool call — a meaningful latency reduction on queries where the relevant schema section is predictable from the prompt classification. The schema reference is written to be fetched as a section, not as a monolithic document, which means the agent can retrieve exactly the tables it needs.

## `sql_recipes.md`

Verified, tested BigQuery patterns. Fifteen recipes in the current version, each in a structured format:

- **Named, numbered recipe** — so the agent can reference it by name in its reasoning
- **Intent statement** — one line describing what the recipe computes and why it’s non-obvious
- **SQL template with inline comments** — not pseudocode; actual runnable BigQuery SQL
- **Usage note** — when to apply the recipe, and critically, **when not to**

The “when not to apply” field is not an afterthought. It’s what prevents window discipline failures, join type misapplication, and the category of error where the agent recognises a surface-level similarity between a recipe and a prompt and applies the recipe incorrectly. The recipe library is only useful if the agent knows when to reach for each recipe and when to reason from first principles instead.

Recipe 15, the email-to-purchase attribution join, illustrates the two-variant structure that’s become standard for recipes with conditional logic:

Press enter or click to view image in full size

![](https://miro.medium.com/v2/resize:fit:700/1*U4VAzRBXiTWlmCrA82DKcg.png)

The two-variant structure makes the default explicit. The warning makes the failure mode explicit. The agent doesn’t have to infer which variant applies — the recipe tells it how to decide.

## `abstention.md`

The hard boundary document. A list of what the agent will not answer and why. This is fundamentally different from the operational rules — it’s not a reasoning guide, it’s a contract with the deployment context. The agent operates over a specific dataset in a specific domain. Questions outside that domain should be refused cleanly, not answered approximately.

The abstention document is short. Unambiguous. It lists out-of-domain request categories, gives a one-line refusal template for each, and does not attempt to be comprehensive — because an overly comprehensive abstention document creates its own failure mode, where the agent refuses queries it should be answering because the prompt superficially resembles an abstention category.

## 6\. The Dual Maintenance Path Trap

One of the most important lessons from building this system, and the one I’d most want to save another engineer from learning the hard way.

When the JEV pre-flight was briefing the agent with pre-fetched recipe SQL for high-confidence attribution queries, there were two sources of truth for Recipe 15: the recipe in `sql_recipes.md` and the pre-fetched snippet in the briefing. The briefing was generated early in the system's development, when Recipe 15 had a hardcoded `INTERVAL 7 DAY` window. The recipe file was subsequently updated with the two-variant structure and the window discipline warning. The `SKILL.md` had the window discipline rule from the beginning.

The result: the agent followed the pre-fetched briefing, because it received it first. It applied a 7-day window to a prompt that didn’t ask for one, and produced an attribution figure dramatically lower than the ground truth. The `SKILL.md` rule was correct. The recipe file was correct. But the pre-fetched copy in the briefing was out of sync.

Three correct sources, one stale copy, one wrong answer.

Press enter or click to view image in full size

![](https://miro.medium.com/v2/resize:fit:700/1*n4vXORAdc4vYMkde9Anlvg.png)

**The principle:** skill content and pre-flight briefing content must never overlap. The pre-flight handles routing and UX classification — it tells the agent which skill sections are likely relevant, what query complexity class this prompt falls into, what output format the response should use. The skill handles domain knowledge. The moment you start copying recipe content into the briefing, you create a maintenance surface that will eventually diverge.

The fix was straightforward: the pre-flight stopped pre-fetching recipe SQL and instead pre-fetched recipe _names_. The agent fetches the full recipe from `sql_recipes.md` when it needs it. One source of truth. The pre-flight tells the agent which recipe to look up; the recipe file tells the agent what to do with it.

## 7\. The Second Skill: When to Split

The analytics evaluation system uses two skills: `bigquery-analytics` and `a2ui-visualization`. They're separate for reasons that are instructive about skill design more generally.

They serve different agents on the execution path. The analytics skill guides SQL reasoning — how to query the data, which patterns to apply, what the schema says. The viz skill guides response formatting — when to produce a chart, what chart type to use, how to structure a table for readability. These are genuinely different concerns, and mixing them in a single skill creates a loading strategy problem.

They have different loading patterns. The analytics skill is always loaded — every query touches the BigQuery domain. The viz skill is pre-fetched only when the JEV classifies the query as `requires_visualization`. On a pure count query, the viz skill's content is irrelevant. Loading it anyway costs tokens and adds noise. The separate skill structure means the loading decision can be made independently for each skill.

The signal that you need to split a skill: when a single skill is doing two distinct jobs and the loading strategy can’t be optimised independently for each job. If one set of rules is always relevant and another set is conditionally relevant, you have two skills merged into one.

The viz skill also illustrates a broader design point: skills can be domain-specific _or_ capability-specific. `bigquery-analytics` is domain knowledge — it's about this dataset, this schema, these business metric definitions. `a2ui-visualization` is a capability contract — it tells the agent how to express answers in a structured UI format, regardless of what dataset the answer comes from. Both are valid skill types. The distinction matters for reuse: the viz skill is portable to any dataset; the analytics skill is not.

## 8\. Testing a Skill Change

The workflow for every skill modification is the same, and discipline here matters as much as the content strategy.

Press enter or click to view image in full size

![](https://miro.medium.com/v2/resize:fit:700/1*6F_3UQCj6fgV259Nx_M2dw.png)

1.  A benchmark scenario fails — the harness reports it, the trajectory is logged
2.  Identify the failure mode: wrong formula, wrong pattern, wrong interpretation, wrong enum value
3.  Add the rule or recipe to the appropriate file — core if it’s universally relevant, references if it’s query-type-specific
4.  Re-run only the affected scenario(s) with k=3
5.  Verify pass^k = 100% and fidelity = 1.0 for the affected scenario
6.  Check that no other scenario regressed — spot-check related scenarios that share schema, metric type, or query pattern with the fixed scenario

The key discipline is the one that doesn’t feel important until it saves you: **k=3 on every fix.** A scenario that passes once is not fixed. The model’s behaviour at non-zero temperature is stochastic. A scenario that passes three times in a row has the reliability gap closed — pass^k becomes your confidence metric for whether the skill change actually worked, not just whether it worked this time.

The `case_41` timeline is a good illustration of how this cycle plays out in practice. The initial failure was a query timeout — the agent was generating a Cartesian join across two large tables. Fix one was a rule prohibiting unguarded cross-joins. That deployed, and the scenario passed. On the k=3 run, it failed on the second execution — the attribution logic was now applying a 7-day window that the prompt hadn't requested. That was the Recipe 15 divergence described above. Fix two was the pre-flight restructuring. The scenario passed k=3. But a spot-check on `case_38` — a related attribution scenario — showed a regression: the recipe name pre-fetch was routing to the wrong recipe variant. Fix three was a clarification in the recipe index. After that, `case_41` passed k=3 and `case_38` was stable.

Three cycles. Each one precisely targeted because the harness told us exactly what failed and where. Without k=3 on each cycle, the window regression would have gone undetected until a production failure exposed it.

## Closing

The skill is where agent intelligence is made _reliable_. The model already knows how to reason about analytics in general — it has extensive training on SQL, on aggregate metrics, on data exploration patterns. What it doesn’t know is the specific quirks of your dataset, your business metric definitions, your schema design decisions, the places where your data diverges from the conventions the model was trained on.

The skill is where you encode that knowledge in a form the agent can use precisely, fetch efficiently, and reason from correctly. Not as a wall of instructions to be hoped at. As a structured knowledge contract with a lean core, a navigable reference layer, and rules that are numbered, negative where necessary, and traceable to real failures.

The evaluation harness is what tells you whether the encoding worked. Not vibes. Not manual testing. The benchmark. Every rule in the analytics skill exists because a scenario failed without it. Every recipe exists because an agent got a pattern wrong without it. The skill and the harness are in a feedback loop — the harness finds the gap, the skill closes it, the harness confirms the closure.

That’s the engineering discipline. The skill isn’t done when you’ve written down everything you know. It’s done when the benchmark says it’s done.

Full Conversational Analytics Article series available here:  
[https://thecrazyhippo.substack.com/](https://thecrazyhippo.substack.com/)
