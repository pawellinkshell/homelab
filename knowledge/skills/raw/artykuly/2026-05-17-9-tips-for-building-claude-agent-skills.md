1.  [What Actually Is a Skill?](https://medium.com/?source=post_page-----3bca85c47a26------------------------------------------#802b "What Actually Is a Skill?")
2.  [The Categories That Emerged](https://medium.com/?source=post_page-----3bca85c47a26------------------------------------------#c0f7 "The Categories That Emerged")
    1.  [Library and API Reference](https://medium.com/?source=post_page-----3bca85c47a26------------------------------------------#0b39 "Library and API Reference")
    2.  [Product Verification](https://medium.com/?source=post_page-----3bca85c47a26------------------------------------------#8564 "Product Verification")
    3.  [Data Fetching and Analysis](https://medium.com/?source=post_page-----3bca85c47a26------------------------------------------#017c "Data Fetching and Analysis")
    4.  [Business Process and Team Automation](https://medium.com/?source=post_page-----3bca85c47a26------------------------------------------#4190 "Business Process and Team Automation")
    5.  [Code Scaffolding and Templates](https://medium.com/?source=post_page-----3bca85c47a26------------------------------------------#43be "Code Scaffolding and Templates")
    6.  [Code Quality and Review](https://medium.com/?source=post_page-----3bca85c47a26------------------------------------------#73e6 "Code Quality and Review")
    7.  [CI/CD and Deployment](https://medium.com/?source=post_page-----3bca85c47a26------------------------------------------#0861 "CI/CD and Deployment")
    8.  [Runbooks](https://medium.com/?source=post_page-----3bca85c47a26------------------------------------------#2362 "Runbooks")
    9.  [Infrastructure Operations](https://medium.com/?source=post_page-----3bca85c47a26------------------------------------------#fa29 "Infrastructure Operations")
3.  [Tips for Making Skills](https://medium.com/?source=post_page-----3bca85c47a26------------------------------------------#6740 "Tips for Making Skills")
    1.  [Don’t State the Obvious](https://medium.com/?source=post_page-----3bca85c47a26------------------------------------------#b06a "Don’t State the Obvious")
    2.  [Build a Gotchas Section](https://medium.com/?source=post_page-----3bca85c47a26------------------------------------------#283f "Build a Gotchas Section")
    3.  [Use the File System and Progressive Disclosure](https://medium.com/?source=post_page-----3bca85c47a26------------------------------------------#09cb "Use the File System and Progressive Disclosure")
    4.  [Avoid Railroading Claude](https://medium.com/?source=post_page-----3bca85c47a26------------------------------------------#4fc3 "Avoid Railroading Claude")
    5.  [Think Through the Setup](https://medium.com/?source=post_page-----3bca85c47a26------------------------------------------#1f62 "Think Through the Setup")
    6.  [The Description Field Is For the Model](https://medium.com/?source=post_page-----3bca85c47a26------------------------------------------#d784 "The Description Field Is For the Model")
    7.  [Memory and Storing Data](https://medium.com/?source=post_page-----3bca85c47a26------------------------------------------#fe5c "Memory and Storing Data")
    8.  [Store Scripts and Generate Code](https://medium.com/?source=post_page-----3bca85c47a26------------------------------------------#98a7 "Store Scripts and Generate Code")
    9.  [On Demand Hooks](https://medium.com/?source=post_page-----3bca85c47a26------------------------------------------#2e71 "On Demand Hooks")
4.  [Distributing Skills](https://medium.com/?source=post_page-----3bca85c47a26------------------------------------------#c5ad "Distributing Skills")
5.  [Managing a Marketplace](https://medium.com/?source=post_page-----3bca85c47a26------------------------------------------#36c2 "Managing a Marketplace")
6.  [Composing Skills](https://medium.com/?source=post_page-----3bca85c47a26------------------------------------------#30d1 "Composing Skills")
7.  [Measuring Success](https://medium.com/?source=post_page-----3bca85c47a26------------------------------------------#b92b "Measuring Success")
8.  [Where Anthropic Goes From Here](https://medium.com/?source=post_page-----3bca85c47a26------------------------------------------#5596 "Where Anthropic Goes From Here")
9.  [Further Reading:](https://medium.com/?source=post_page-----3bca85c47a26------------------------------------------#b0e0 "Further Reading:")


# 9 Tips for Building Claude Agent Skills



May 17, 2026


Press enter or click to view image in full size

![](https://miro.medium.com/v2/resize:fit:700/1*pD3l38W5meb6HrhaIInAEg.png)

TLDR:Learn how to build effective Claude Code skills from Anthropic’s internal experience. Tips, categories, and best practices for developers.

Full Credit:[**Thariq**](https://x.com/trq212)

Please Read the following First

[WHAT ARE AGENT SKILLS?](https://medium.com/@tahirbalarabe2/what-are-agent-skills-c7793b206daf)

[AI Agent Skills Explained Simply](https://medium.com/@tahirbalarabe2/ai-agent-skills-explained-simply-4010f6d9db92)

[**🛠️ Learn How to Write Effective Agent Skills**](https://medium.com/@tahirbalarabe2/learn-how-to-write-effective-agent-skills-303bbfe86d22)

When Anthropic first added skills to Claude Code, the team wasn’t sure what people would do with them. Would anyone use them at all? Would they just be a gimmick?

Turns out they were wrong to worry. Skills are now one of the most used features. Inside Anthropic, the team has hundreds of them in active use. Engineers add new ones every week.

The interesting thing is that everyone is still learning how to use skills well. What makes a skill actually useful? When should someone make one versus just telling Claude what to do? After watching hundreds of skills succeed and fail, Anthropic has some answers.

## What Actually Is a Skill?

People say skills are “just markdown files.” This is technically true but misses the point. A skill is a folder. That folder can contain scripts, templates, data files, images, anything. The agent can read these files, run the scripts, and use the contents to do real work.

The markdown file tells Claude what is available. But the real power comes from what the user puts alongside it.

Anthropic has seen skills that include SQLite databases, compiled binaries, full test harnesses, and video recording scripts. One skill the team uses for debugging ships with a small library of helper functions that Claude can import and call. Another includes a template for generating compliance reports that gets copied and filled in.

The markdown is just the map. The folder is the territory.

## The Categories That Emerged

After cataloging all of Anthropic’s internal skills, patterns appeared. Most good skills fit into one of nine buckets. If a skill tries to do two things at once, it is probably confusing.

### Library and API Reference

These skills explain how to use specific libraries or tools. They are most useful when the library has edge cases or footguns that Claude keeps hitting.

One of Anthropic’s most used skills just documents its internal billing library. It has three pages of gotchas. That is it. But it saves people hours of debugging.

Examples:

- Internal library documentation with edge cases
- CLI wrapper subcommands and when to use each
- Design system rules that push Claude away from defaults

### Product Verification

These skills test whether code actually works. They often pair with tools like Playwright or tmux. The best ones do not just run tests. They capture evidence.

One skill records a video of the browser during checkout flows. Another runs programmatic assertions on database state after each step.

If a team has limited time to invest in skills, they should put it here. Verification skills pay for themselves immediately.

Examples:

- Signup flow driver with headless browser
- Checkout verifier using test payment cards
- CLI testing harness for TTY applications

### Data Fetching and Analysis

These skills connect to internal data stacks. They include credentials, query templates, and dashboard IDs.

Instead of Claude guessing which table has the user_id, the skill just tells it. One skill Anthropic uses constantly knows exactly how to join signup, activation, and payment events. Claude can ask “show me activation rates by cohort” and get a real answer.

Examples:

- Funnel query templates with canonical table names
- Cohort comparison with statistical significance flags
- Grafana dashboard lookup by problem type

### Business Process and Team Automation

These skills turn repetitive workflows into one command. Standup posts. Ticket creation. Weekly recaps.

They are simple but valuable. The trick is having them save previous results in log files. When Claude can read what it did yesterday, it knows what changed.

Examples:

- Standup post aggregating tickets, GitHub activity, and Slack
- Ticket creation with schema validation
- Weekly recap of merged PRs and deploys

### Code Scaffolding and Templates

These skills generate boilerplate. New service handlers. Migration files. Internal app setups.

They work best when the scaffolding involves natural language choices that cannot be purely code. For example, a skill that asks “should this handler be async or sync?” and then generates accordingly.

Examples:

- New workflow handler with annotations
- Migration file template with gotchas
- Internal app with auth and logging pre-wired

### Code Quality and Review

These skills enforce standards. They run deterministic scripts when possible.

One of Anthropic’s favorites spawns a fresh subagent to critique code, then iterates fixes until the findings become nitpicks. Another just forces Claude to follow the team’s bracket style, which it refuses to learn on its own for some reason.

Examples:

- Adversarial review with fresh subagent
- Code style enforcement for patterns Claude misses
- Testing practices and what to test

### CI/CD and Deployment

These skills handle the pipeline. Monitoring PRs. Gradual rollouts. Cherry-picking to production.

They often reference other skills to collect data before acting.

Examples:

- PR babysitting with retry and auto-merge
- Deploy with smoke test and traffic rollout
- Production cherry-pick with conflict resolution

### Runbooks

These skills turn alerts into investigations. Given a symptom, they walk through tools and produce a structured report.

Anthropic’s oncall runner fetches the alert, checks the usual suspects, and formats findings. Engineers stopped writing manual debug docs after this shipped.

Examples:

- Service debugging mapping symptoms to tools
- Alert investigation with structured output
- Log correlation across distributed systems

### Infrastructure Operations

These skills perform maintenance. Finding orphaned resources. Following approval workflows. Investigating cost spikes.

They benefit from guardrails because some actions are destructive.

Examples:

- Orphaned resource finder with confirmation step
- Dependency approval workflow
- Cost spike investigation with specific query patterns

## Tips for Making Skills

Press enter or click to view image in full size

![](https://miro.medium.com/v2/resize:fit:700/1*smx0iX4ffgz42q_VQS9pzA.jpeg)

### Don’t State the Obvious

Claude already knows how to code. It knows the codebase from context. A skill that just repeats basic information wastes tokens.

The only thing worth putting in a skill is information that pushes Claude away from its defaults.

Anthropic’s frontend design skill is a perfect example. Claude loves Inter font and purple gradients. Everyone’s first draft looks the same. This skill explicitly tells Claude to avoid those patterns and gives examples of what the team actually wants. It changes behavior.

### Build a Gotchas Section

This is the highest signal content in any skill.

Every time Claude fails while using a skill, the owner should add that failure to the gotchas. Over time, the skill becomes robust not because someone predicted everything, but because they captured every mistake.

### Use the File System and Progressive Disclosure

A skill is a folder. Progressive disclosure is not just a buzzword.

- Put detailed API signatures in references/api.md
- Put templates in assets/
- Put examples in examples/

Claude will read what it needs when it needs it. No one has to dump everything into one file.

### Avoid Railroading Claude

Skills are reusable. If the instructions are too specific, the skill will fail in situations the author did not anticipate.

The author should give Claude the information it needs, then trust it to adapt. A standup skill should know how to fetch data, but not force a specific format. Claude can decide based on context.

### Think Through the Setup

Some skills need configuration from the user. For example, a standup posting skill needs to know which Slack channel to use.

The author can store this setup information in a config.json file in the skill directory. If the config is not set up, the agent can ask the user for the information.

### The Description Field Is For the Model

When Claude Code starts a session, it builds a listing of every available skill with its description. This listing is what Claude scans to decide “is there a skill for this request?”

The description is not a summary. It is a trigger. Write it as “use this skill when you need to X” not “this skill does X.”

### Memory and Storing Data

Some skills need memory. Anthropic’s standup skill keeps a log of every post it wrote. The next time it runs, Claude reads the log and knows what changed since yesterday.

Data can be stored in anything:

- Text files
- JSON
- SQLite

The author should not store data inside the skill directory itself. Upgrades might delete it. The team uses the provided stable folder location for each plugin.

### Store Scripts and Generate Code

Giving Claude scripts is more powerful than giving it instructions. Scripts let Claude spend its turns on composition instead of reconstruction.

One of Anthropic’s data skills includes a library of Python functions for fetching events. Claude imports the library, then writes small scripts to combine the functions for specific analyses. Claude does what it is good at (planning) and offloads what it is bad at (remembering exact API details) to code.

### On Demand Hooks

Skills can include hooks that only activate when the skill is called. Use this for opinionated hooks the user does not want running all the time.

Examples:

- A careful skill that blocks destructive commands, only enabled when touching prod
- A freeze skill that blocks edits outside a specific directory during debugging

## Distributing Skills

Teams have two options for sharing skills:

- Check them into the repo under .claude/skills
- Make a plugin for an internal marketplace

For smaller teams working across few repos, checking skills into repos works fine. But every skill checked in adds a little context for the model.

As the organization scales, an internal plugin marketplace lets each team decide which skills to install.

## Managing a Marketplace

Anthropic does not have a centralized committee deciding what goes in the marketplace. Anyone can upload a skill to a sandbox folder and share the link in Slack.

When a skill gets traction, the owner submits a PR to move it into the official marketplace.

One warning: it is easy to create bad or redundant skills. Without some curation, a marketplace becomes a landfill. Anthropic lets traction be the filter. If no one uses a skill, it stays in the sandbox.

## Composing Skills

A user might want skills that depend on each other. This is not built into marketplaces yet.

But the user can just reference other skills by name. The model will invoke them if they are installed.

## Measuring Success

Anthropic logs skill usage with a PreToolUse hook. This tells the team which skills get used and which get ignored.

Sometimes a skill the team thought was essential never gets triggered. Sometimes a skill the team barely noticed becomes a workhorse.

The data does not lie. If a skill is not being used, either no one needs it or the description is not triggering correctly. Both are fixable.

## Where Anthropic Goes From Here

Everyone is still early. No one has fully figured out skills.

The best skills at Anthropic started as a few lines and a single gotcha. They got better because people kept adding to them as Claude hit new edge cases.

The lesson is simple. Start with something small. Capture the first failure in the gotchas section. Add one script that automates something annoying. Share it with a teammate. See what happens.

Skills are just tools. But tools get sharper with use.
