1.  [What “forget prompt stitching, architect real LLM systems” means](https://medium.com/?source=post_page-----8170d6621c43------------------------------------------#99c2 "What “forget prompt stitching, architect real LLM systems” means")
2.  [Who should actually build agents?](https://medium.com/?source=post_page-----8170d6621c43------------------------------------------#8a5a "Who should actually build agents?")
3.  [Are skills and agents the same?](https://medium.com/?source=post_page-----8170d6621c43------------------------------------------#fa86 "Are skills and agents the same?")

Nov 18, 2026



Press enter or click to view image in full size

![](https://miro.medium.com/v2/resize:fit:700/0*hmRABh5MMd2dTFpQ)

Photo by [BoliviaInteligente](https://unsplash.com/@boliviainteligente?utm_source=medium&utm_medium=referral) on [Unsplash](https://unsplash.com?utm_source=medium&utm_medium=referral)

People are talking about Build AI agents ,saying forget Prompt Stiching , Architect real LLM systems etc etc . What is this all about. Who should be building AI agents in the first place. Are Skills and Agents Same ?

## What “forget prompt stitching, architect real LLM systems” means

Prompt stitching is what most people did first. You write one prompt, take the output, paste it into another prompt, then another, and glue the steps together with code or copy-paste.

It’s like a kid who makes a sandwich by asking you for each step:

“What now? And now?”

Every step is fixed ahead of time. When something unexpected happens, like no bread, the whole thing breaks.

An LLM system (people usually mean an agent) works differently. You give the model:

- **A goal**: “make lunch”
- **Tools**: the fridge, the toaster, a knife (in software: APIs, databases, a code runner, search)
- **A loop**: look around, decide, act, check the result, decide again
- **Memory and guardrails**: what happened so far, and what it must never do

The model picks the steps itself. If there’s no bread, it checks the pantry or makes a wrap instead.

You already know this pattern from data engineering.

- Prompt stitching is a hardcoded shell script that chains SQL files together.
- An LLM system is closer to an orchestrated pipeline: Airflow-style control flow, retries, state, logging, data quality checks and access controls.
- The model is only one component. Most of the “architecture” is everything around it: evaluation, observability, cost control, failure handling and permissions.

That’s where the real engineering work is. Writing the prompt is the small part.

## Who should actually build agents?

Fewer people than the hype suggests. A useful test is to ask whether the path to the goal is unpredictable.

- The steps are always the same (extract, summarize, load): you don’t need an agent. Use a plain pipeline with an LLM call in it. It’s cheaper, faster and easier to debug. Most “agent” projects should really be this.
- The steps depend on what you find along the way (debugging a failed job, researching a question, triaging tickets): an agent earns its keep.

As for who should build them:

- Engineers who already think in systems, meaning state, retries, idempotency and monitoring.
- Teams with a real, repeated, messy task and a way to measure whether the agent did it right.
- Not anyone building one only because it’s trendy. An agent without evaluation is a demo, not a product.

## Are skills and agents the same?

No, but they fit together.

- An agent is the worker. It has the loop: it thinks, uses tools, checks its work and keeps going until the goal is met.
- A skill is a recipe card the worker can pick up. It’s a packaged set of instructions, and sometimes scripts or reference files, for doing one kind of task well. Examples are “how to build a clean Excel file” or “how to run a mock data engineering interview.”

The agent is the chef and skills are the recipe cards in the drawer. A skill does nothing by itself, because someone has to read it and act on it. An agent with no skills can still cook, just less consistently. The power comes from combining them: one general agent plus a library of skills behaves like many specialists, without you building a separate agent for every job.

**In one line:** prompts are instructions, skills are reusable expertise, and agents are the workers who decide which expertise to use and when. Real LLM systems are the factory you build around those workers so they’re reliable.
