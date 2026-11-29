[

Binary Notes

---

](https://medium.com/binary-notes?source=post_page---publication_nav-c4bc1be3e546-1e60adc6803b------------------------------------------)

·

1.  [Researches say “it depends”](https://medium.com/?source=post_page-----1e60adc6803b------------------------------------------#d2d4 "Researches say “it depends”")
2.  [Tokens are drained](https://medium.com/?source=post_page-----1e60adc6803b------------------------------------------#ed1d "Tokens are drained")
3.  [Multi-agent development is draining tokens](https://medium.com/?source=post_page-----1e60adc6803b------------------------------------------#8e59 "Multi-agent development is draining tokens")
4.  [What I do which looks quite efficient](https://medium.com/?source=post_page-----1e60adc6803b------------------------------------------#150c "What I do which looks quite efficient")
    1.  [Just task](https://medium.com/?source=post_page-----1e60adc6803b------------------------------------------#9c1f "Just task")
    2.  [With specification](https://medium.com/?source=post_page-----1e60adc6803b------------------------------------------#eedc "With specification")
5.  [Are skills really necessary?](https://medium.com/?source=post_page-----1e60adc6803b------------------------------------------#3e31 "Are skills really necessary?")
    1.  [Maintenance cost of skill files](https://medium.com/?source=post_page-----1e60adc6803b------------------------------------------#4066 "Maintenance cost of skill files")
6.  [A Gap in Researches](https://medium.com/?source=post_page-----1e60adc6803b------------------------------------------#67f8 "A Gap in Researches")


Nov 7, 2026


Recently, I got curious about how skill files actually affect AI agents. Especially when we start using multi-agent setups, subagents, and all those frameworks around AI-assisted development. Do they really improve the quality, help agents consume fewer tokens? Or are we just adding more complexity?

Press enter or click to view image in full size

Photo by [Axel Richter](https://unsplash.com/@trisolarian?utm_source=medium&utm_medium=referral) on [Unsplash](https://unsplash.com?utm_source=medium&utm_medium=referral)

I started looking into this because my own approach is quite different. I usually keep a relatively small `AGENTS.md` file with a high-level description of the repository, its architecture, development conventions, and links to relevant documentation. The agent reads these instructions first and then explores only what is necessary for the task. No large collection of skills or mandatory specification-driven development process for every change.

And I was wondering whether I was missing something.

## Researches say “it depends”

I found several interesting studies from 2026, and the results aren’t as straightforward. For example, [SkillsBench](https://www.skillsbench.ai/skillsbench.pdf) found that well-prepared skills improved task success rates by 16.2 percentage points on average. But when you look specifically at Software Engineering, the improvement was only 4.5 percentage points, from 34.4% to 38.9%. Still an improvement, of course. But not exactly something that makes me want to restructure my entire development process.

Another study, [SWE-Skills-Bench](https://arxiv.org/abs/2603.15401), tested skills on real-world software engineering tasks. The results were even more interesting. Out of 98 tested skills, 92 had no statistically significant effect. The average success rate barely changed, from 76.6% to 76.9%.

So far, my impression is that skills can be useful, but their value depends heavily on the particular task.

## Tokens are drained

One of the arguments for skills is that they make agents more efficient. Instead of figuring everything out, the agent receives instructions explaining how to do the work. That sounds reasonable. But does it actually save tokens?

Here are some numbers from SkillsBench:

So even here, we don’t have a consistent pattern. Of course, modern agent harnesses are smarter than simply loading every instruction file into the context. They use mechanisms such as progressive disclosure. The agent initially sees information about available skills, and the full instructions are loaded only when required. There’s also prompt caching, which can make repeated context cheaper. That’s good engineering. But it solves the problem of managing context, not necessarily the problem of whether those instructions are needed in the first place.

And there’s another interesting study: [Evaluating AGENTS.md](https://arxiv.org/abs/2602.11988). Researchers found that repository-level instruction files could increase inference costs by over 20% without consistently improving task success. Which means even my preferred approach isn’t automatically better. A short `AGENTS.md` can also be useless or counterproductive if it contains unnecessary instructions.

## Multi-agent development is draining tokens

This is actually the part that interests me most. Imagine we have an orchestrator, a developer, a reviewer, and maybe a few specialized subagents. The orchestrator receives a task, decides what needs to be done, and delegates some work. Each subagent needs instructions and context. It reads files, performs its task, and returns the result. The orchestrator then processes that result, perhaps passes it to another agent, and so on.

Now imagine we’re also using skills.

Some instructions may be loaded by the orchestrator, others by subagents. Depending on the harness, context may be repeated, summarized, or transferred between agents.

All this consumes tokens.

A study called [Subagents vs Agent Skills](https://arxiv.org/abs/2609.09233) examined this trade-off. One interesting result was that subagents often reduced the peak context length of individual agents, but increased total token consumption.

Press enter or click to view image in full size

Figure 2 — Peak context length vs. total token consumption. _Source:_ [_Subagents vs Agent Skills, Figure 4._](https://arxiv.org/pdf/2609.09233#page=6)

Instead of one agent maintaining a large context, several agents work with smaller contexts, but communication and repeated processing introduce additional overhead. This doesn’t mean subagents are a bad idea. For example, if I have three independent development tasks, I can delegate them to three agents working in parallel. That’s useful, especially if each task has a clear scope. But creating a separate agent for every minor operation or forcing every task through a chain of specialized agents could be counterproductive.

The same goes for skills. If the agent already knows how to perform the operation, what exactly are we gaining by introducing another instruction layer?

## What I do which looks quite efficient

I use one main `AGENTS.md` file. It acts as a map of the repository rather than a detailed manual. It explains the important concepts, where things are located, which conventions matter, and where the agent can find additional information. I don’t want the agent to start by scanning the entire repository. I want it to understand the project’s structure and then navigate directly to what is relevant.

### Just task

For example, suppose I need to fix a problem in a dbt model. Why would the agent need to read specifications for the entire data platform, understand the complete deployment process, or load several skills about Python, SQL, architecture, and testing? It probably needs to find the model, understand its dependencies, check the relevant conventions, and make the smallest necessary change. That’s it.

### With specification

Now consider a different task: designing a new data ingestion workflow involving Kafka, Iceberg, orchestration, and data quality requirements. Here, a specification makes sense. There are architectural decisions, dependencies, and behavior that need to be defined. I might even use a separate agent to review the design before implementation. The point is that the task should determine how much structure we need, not the framework.

This is also why I prefer keeping documentation conceptual and linking to details when necessary.

And when I use multiple agents, I want clearly separated responsibilities, not a complicated hierarchy where agents spend more effort coordinating than actually solving the problem.

## Are skills really necessary?

I don’t think skills are useless.

If you have a specialized procedure that is repeated frequently, requires specific knowledge, or involves tools that the agent wouldn’t otherwise know how to use, a skill can be valuable. But do we really need a skill to explain how to write Python code and to navigate a repository? How to make a small change following existing conventions? I doubt it, at least for capable coding models.

### Maintenance cost of skill files

We also tend to forget that skills aren’t free to maintain. Someone needs to create them, verify them, keep them synchronized with the project, and make sure they don’t contradict other instructions. And the more agents and frameworks we introduce, the more coordination we need. That’s additional complexity, regardless of how many tokens the harness manages to save through caching.

## A Gap in Researches

There is one important limitation in the research, though.

The studies don’t directly establish whether a collection of skills performs better than a well-designed, minimal `AGENTS.md` on the same development tasks. So I can’t claim my approach is scientifically proven to be more efficient. But I also don’t see convincing evidence that a more complex, skills-driven setup is generally worth adopting.
