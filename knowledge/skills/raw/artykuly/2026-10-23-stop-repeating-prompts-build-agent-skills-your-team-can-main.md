1.  [A practical way to turn recurring AI instructions into portable, reviewable engineering knowledge.](https://medium.com/?source=post_page-----abacfa4a54c9------------------------------------------#61b8 "A practical way to turn recurring AI instructions into portable, reviewable engineering knowledge.")
2.  [What goes into a skill?](https://medium.com/?source=post_page-----abacfa4a54c9------------------------------------------#fbc7 "What goes into a skill?")
3.  [Build one useful release-note workflow](https://medium.com/?source=post_page-----abacfa4a54c9------------------------------------------#c729 "Build one useful release-note workflow")
4.  [Keep the entry file easy to follow](https://medium.com/?source=post_page-----abacfa4a54c9------------------------------------------#f431 "Keep the entry file easy to follow")
5.  [Review changes like changes to code](https://medium.com/?source=post_page-----abacfa4a54c9------------------------------------------#8cde "Review changes like changes to code")


1 day ago



## A practical way to turn recurring AI instructions into portable, reviewable engineering knowledge.

Preparing release notes sounds like a good task to give an AI assistant. We already have the commits, the pull requests, and the issue descriptions. Surely it can turn those into a few paragraphs for our users?

Then we read the draft. An internal refactor gets a whole sentence. A feature behind a disabled flag is described as available. The checkout fix that customers actually need is missing. We explain the rules, get a better result, and repeat the same explanation for the next release.

If that sounds familiar, the useful thing to save is the procedure behind those corrections. This is where an agent skill can help.

On October 22, 2026, Anthropic [announced the donation of the Agent Skills standard to the Agentic AI Foundation](https://www.anthropic.com/news/donating-agent-skills-to-the-agentic-ai-foundation). A shared format makes instructions easier to reuse across compatible agents. But we still have to decide what belongs in those instructions and how to keep them working.

Let’s use release notes as a small example.

## What goes into a skill?

A tool gives the agent an operation it can call. For example, a repository tool might return the diff between two revisions. The [MCP tools specification](https://modelcontextprotocol.io/specification/2026-07-28/server/tools) describes how these callable capabilities are exposed.

A skill explains how to use the available capabilities for a particular job. Our release-note skill might tell the agent to check the release range, separate customer changes from maintenance, and verify whether a feature is enabled before mentioning it.

That distinction also helps with permissions. Installing the skill doesn’t give the agent repository credentials. An instruction to publish something doesn’t grant permission to publish it either. We still need the relevant access and authorization.

The [Agent Skills specification](https://agentskills.io/specification) uses a directory containing a `SKILL.md` file. That file has YAML metadata followed by Markdown instructions. We can put scripts, references, and other assets beside it. The agent can discover the skill through its metadata, then load the full instructions and supporting resources when needed.

I would keep the first version small enough that another developer could read it and understand the expected result without running the agent.

## Build one useful release-note workflow

Suppose version 4.8 of a mobile app contains four changes: a checkout fix, a crash fix, a logging refactor, and a new search screen behind a disabled flag. We want a customer-facing draft, plus an internal record of the evidence used to prepare it.

Here is a possible starting point:

\---  
name: mobile-release-notes  
description: Draft customer release notes from a confirmed release range.  
 Use when preparing mobile release communication; do not publish.  
\---

Inputs: base revision, target revision, rollout evidence.  
Output: customer draft plus internal source references.1\. Confirm the revision range before collecting changes.  
2\. Separate customer-visible behavior from internal maintenance.  
3\. Check rollout evidence before claiming feature availability.  
4\. Mark unsupported claims as questions for the release owner.  
5\. Run the draft checker; report remaining uncertainty.Read references/editorial.md for wording rules.  
Read references/rollout.md when feature availability is unclear.

This is an example, so the referenced files and checker still need an implementation. Even at this stage, though, we can discuss the behavior much more clearly than with a vague instruction to “write good release notes.”

For our sample release, the checkout and crash fixes should appear in language customers understand. The logging refactor can stay out of the public draft. The search screen needs a question for the release owner because a merged change doesn’t prove that customers can use it.

Keep the evidence in the internal output. Private issue links may help us review a claim, but they don’t belong in the text we send to customers.

Press enter or click to view image in full size

![A release-note skill uses instructions and supporting resources to draft notes, checks their evidence, and sends them for human review.](https://miro.medium.com/v2/resize:fit:700/1*ReoSvY3ILT32KmtfcT5Lyg.png)

A release-note skill loads relevant instructions and checks evidence before review.

## Keep the entry file easy to follow

It is tempting to put every possible rule into `SKILL.md`. That becomes awkward once the same team has iOS and Android repositories, different rollout systems, and a few years of exceptions.

We can keep the common process in the main file and move platform details into references. After identifying the target app, the agent reads the relevant rollout instructions. It doesn’t need Android-specific details to prepare an iOS release.

There is one detail I would be careful about: important constraints must remain easy to find. “Do not publish” belongs in the main instructions. A rare wording exception can live elsewhere, as long as the main file explains when to read it.

Also check the clients your team actually uses. [VS Code’s skills documentation](https://code.visualstudio.com/docs/agent-customization/agent-skills) describes skill locations and supported behavior. A shared file format doesn’t make every client’s discovery, permissions, or execution environment identical. If a skill needs a particular executable or private connector, document that requirement.

## Review changes like changes to code

Once the skill is useful, put its instructions, scripts, and references under version control. Give someone responsibility for maintaining it. Record the Git revision used for a run so a later investigation can recover the exact package.

Now imagine someone changes the instruction to “include all fixed issues.” It reads like a harmless improvement. In our example, it would put the logging refactor back into the public release notes. This deserves the same kind of review as a code change: what behavior are we changing, and what should continue to work?

A few regression cases are enough to get started. Try a release containing only maintenance, one containing a disabled feature, and one with an unclear revision range. Include an unrelated task too; the agent shouldn’t activate the skill just because it happens to be available. Record the agent and tool versions when running these checks.

We don’t need the draft to use the same sentences every time. We need it to ask for missing release boundaries, avoid unsupported availability claims, and keep internal evidence out of the public copy.

A script can check simple rules, such as forbidden internal URL patterns or missing sections. Whether “search feels faster” is supported by a change still needs closer review. A successful checker run should make that review easier, rather than suggest it has already happened.

For a first skill, choose a task where you already repeat the same corrections. Write those decisions down, try a few cases, and see where the instructions remain unclear. The next correction can then improve the shared workflow instead of disappearing into another chat.
