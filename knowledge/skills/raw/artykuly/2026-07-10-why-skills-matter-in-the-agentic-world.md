1.  [How to Write SKILL.md Files That Turn Agents From Chatty Interns Into Repeatable Workers](https://medium.com/?source=post_page-----335c6912a6e7------------------------------------------#855a "How to Write SKILL.md Files That Turn Agents From Chatty Interns Into Repeatable Workers")
2.  [First, What Exactly Is a Skill?](https://medium.com/?source=post_page-----335c6912a6e7------------------------------------------#9a79 "First, What Exactly Is a Skill?")
3.  [Why Skills Matter in the Agentic World](https://medium.com/?source=post_page-----335c6912a6e7------------------------------------------#7b00 "Why Skills Matter in the Agentic World")
4.  [The Simple Structure of a Good Skill](https://medium.com/?source=post_page-----335c6912a6e7------------------------------------------#566f "The Simple Structure of a Good Skill")
5.  [The Most Important Part: The Description](https://medium.com/?source=post_page-----335c6912a6e7------------------------------------------#745a "The Most Important Part: The Description")
6.  [A Bad Skill vs a Good Skill](https://medium.com/?source=post_page-----335c6912a6e7------------------------------------------#605b "A Bad Skill vs a Good Skill")
7.  [What Should Go Inside SKILL.md?](https://medium.com/?source=post_page-----335c6912a6e7------------------------------------------#07cc "What Should Go Inside SKILL.md?")
8.  [1\. When should this skill be used?](https://medium.com/?source=post_page-----335c6912a6e7------------------------------------------#484e "1. When should this skill be used?")
9.  [2\. What inputs should the agent look for?](https://medium.com/?source=post_page-----335c6912a6e7------------------------------------------#6451 "2. What inputs should the agent look for?")
10. [3\. What steps should the agent follow?](https://medium.com/?source=post_page-----335c6912a6e7------------------------------------------#ddb0 "3. What steps should the agent follow?")
11. [4\. What should the output look like?](https://medium.com/?source=post_page-----335c6912a6e7------------------------------------------#8720 "4. What should the output look like?")
12. [5\. What should the agent avoid?](https://medium.com/?source=post_page-----335c6912a6e7------------------------------------------#eb22 "5. What should the agent avoid?")
13. [6\. What supporting files should it use?](https://medium.com/?source=post_page-----335c6912a6e7------------------------------------------#3753 "6. What supporting files should it use?")
14. [Skills Are Not Just for Coding](https://medium.com/?source=post_page-----335c6912a6e7------------------------------------------#4efe "Skills Are Not Just for Coding")
15. [Business analyst skill](https://medium.com/?source=post_page-----335c6912a6e7------------------------------------------#8beb "Business analyst skill")
16. [QA skill](https://medium.com/?source=post_page-----335c6912a6e7------------------------------------------#ac7a "QA skill")
17. [RAG skill](https://medium.com/?source=post_page-----335c6912a6e7------------------------------------------#b07f "RAG skill")
18. [Incident management skill](https://medium.com/?source=post_page-----335c6912a6e7------------------------------------------#8aa4 "Incident management skill")
19. [Resume skill](https://medium.com/?source=post_page-----335c6912a6e7------------------------------------------#758d "Resume skill")
20. [Medium article skill](https://medium.com/?source=post_page-----335c6912a6e7------------------------------------------#6880 "Medium article skill")
21. [The Golden Rule: One Skill, One Job](https://medium.com/?source=post_page-----335c6912a6e7------------------------------------------#d7d6 "The Golden Rule: One Skill, One Job")
22. [Skills vs Tools vs Memory](https://medium.com/?source=post_page-----335c6912a6e7------------------------------------------#86bb "Skills vs Tools vs Memory")
23. [Tool](https://medium.com/?source=post_page-----335c6912a6e7------------------------------------------#071d "Tool")
24. [Memory](https://medium.com/?source=post_page-----335c6912a6e7------------------------------------------#03c8 "Memory")
25. [Skill](https://medium.com/?source=post_page-----335c6912a6e7------------------------------------------#cae4 "Skill")
26. [A Practical Template You Can Reuse](https://medium.com/?source=post_page-----335c6912a6e7------------------------------------------#a097 "A Practical Template You Can Reuse")
27. [Final Thought: Skills Are Process Memory](https://medium.com/?source=post_page-----335c6912a6e7------------------------------------------#2a63 "Final Thought: Skills Are Process Memory")



# Why Skills Matter in the Agentic World. Best Practices for Writing Skills


Jul 10, 2026


## How to Write SKILL.md Files That Turn Agents From Chatty Interns Into Repeatable Workers

Most people build AI agents like this:

They write a big prompt.

Then they add a few tools.

Then they add more instructions.

Then the agent forgets something.

Then they add more instructions.

Then the prompt becomes a 900-line haunted mansion where every sentence begins with “You must always…”

Congratulations. You have not built an agent.

You have built a nervous intern with a very long sticky note.

This is exactly where **skills** enter the agentic world.

A skill is not just another prompt. A skill is a reusable, structured workflow that tells an agent:

“Whenever this kind of task appears, follow this process.”

That small idea changes everything.

Because in agentic systems, the problem is no longer:

“How do I get the model to answer once?”

The real problem is:

“How do I make the agent behave correctly again and again?”

And that is what skills are for.

## First, What Exactly Is a Skill?

Think of a skill as a mini operating manual for your agent.

Not a tool.

Not memory.

Not a giant system prompt.

A **tool** is something the agent can call.

A **memory** is something the agent remembers.

A **skill** is a procedure the agent follows.

For example:

A PDF tool can extract text from a PDF.

But a PDF skill tells the agent:

- when to extract text
- when to extract tables
- how to validate extracted data
- what output format to use
- what to do if the PDF is scanned
- when to ask the user for clarification
- which script or reference file to use

That is the difference between giving your agent a hammer and teaching it carpentry.

In plain English:

A skill is how you package your best human process into something an agent can reuse.

## Why Skills Matter in the Agentic World

Traditional chatbots are reactive.

You ask. They answer.

Agents are different.

An agent plans, reads files, uses tools, writes code, checks results, retries, and sometimes behaves like a junior developer who discovered coffee at 2 AM.

That power is useful, but it creates a new problem: **inconsistency**.

One day the agent writes a clean test case.

The next day it forgets assertions.

One day it follows your coding standard.

The next day it invents a design pattern that looks like Factory, Singleton, and emotional damage combined.

Skills solve this by giving agents reusable operating procedures.

Instead of saying:

“Generate Playwright tests. Use page objects. Add assertions. Keep locators clean. Add reporting. Don’t use sleeps. Follow our framework conventions.”

…every single time, you create a skill called:

`playwright-test-generation`

Now the agent knows:

“When the user asks for test generation, activate this skill and follow the defined workflow.”

This makes the agent more predictable, reusable, and scalable.

That is the real unlock.

Skills let us move from:

“Prompt engineering every request”

to:

“Process engineering once, reuse everywhere.”

## The Simple Structure of a Good Skill

A basic skill usually looks like this:

skills/  
 playwright-test-generation/  
 SKILL.md  
 references/  
 framework-rules.md  
 locator-guidelines.md  
 scripts/  
 validate_tests.py  
 assets/  
 test-template.md

And the `SKILL.md` may start like this:

\---  
name: playwright-test-generation  
description: Generate Playwright automated tests from user stories, acceptance criteria, existing UI flows, or manual test cases. Use this skill when the user asks for UI test automation, Playwright scripts, page objects, locators, or test framework structure.  
\---  
\# Playwright Test Generation Skill  
Use this skill to generate clean, maintainable Playwright tests.  
\## Workflow  
1\. Understand the user story or test case.  
2\. Identify the page, user action, validation, and test data.  
3\. Generate page object methods if needed.  
4\. Generate the test using existing framework conventions.  
5\. Prefer stable locators such as role, label, test id, or accessible name.  
6\. Avoid hard waits.  
7\. Add meaningful assertions.  
8\. Mention assumptions clearly.  
\## Output Format  
Return:  
\- test scenario summary  
\- page object code  
\- test code  
\- required test data  
\- assumptions

This may look simple, but it is powerful.

Why?

Because the `description` helps the agent decide **when to use the skill**.

The body tells the agent **how to execute the work**.

The supporting files give the agent **extra knowledge only when required**.

That last part is important.

Good skills do not dump everything into the agent’s context all the time. They load information only when needed. LangChain calls this progressive disclosure: metadata loads first, full instructions load when the skill is invoked, and supporting resources load only when referenced.

In human terms:

Do not force the agent to carry the entire library.

Give it the library card.

## The Most Important Part: The Description

Most people write skill descriptions like this:

description: Helps with testing.

This is technically a description.

It is also almost useless.

The agent does not magically understand when to use vague skills. The description is the matching signal. If the description is weak, the skill may never activate, or worse, it may activate at the wrong time.

A better description is:

description: Generate, review, and improve Playwright UI automation tests using page object models, stable locators, assertions, fixtures, and framework conventions. Use when the user asks for Playwright tests, UI automation, locator strategy, test generation, or test framework code.

Notice what changed.

It includes:

- what the skill does
- when to use it
- keywords the user may say
- boundaries of the skill

This is one of the biggest secrets of writing good skills:

**Your description is not for humans. It is for agent routing.**

Write it like a search query, a job description, and a warning label had a baby.

## A Bad Skill vs a Good Skill

Bad skill:

\---  
name: api-testing  
description: Helps with API testing.  
\---  
Write API tests properly.  
Use good practices.  
Validate response.

This is too vague.

The agent will still have to guess what “properly” means. And when agents guess, they guess with confidence. That is dangerous.

Good skill:

\---  
name: api-testing  
description: Create, review, and debug API automation tests using pytest, requests, FastAPI clients, schemas, status-code validation, contract checks, retries, and negative test cases. Use when the user asks for API testing, backend validation, REST test automation, or contract testing.  
\---# API Testing Skill  
\## Use This Skill When  
The user asks to:  
\- create API automation tests  
\- validate REST endpoints  
\- test FastAPI services  
\- design contract tests  
\- generate positive and negative API scenarios  
\- debug failing API tests  
\## Workflow  
1\. Identify endpoint, method, headers, auth, payload, and expected response.  
2\. Separate happy-path, negative, boundary, and contract scenarios.  
3\. Validate both status code and response body.  
4\. Use schema validation where possible.  
5\. Avoid hardcoded test data if fixtures are available.  
6\. Add retry only for known transient failures, not for real defects.  
7\. Clearly mention assumptions.  
\## Output Format  
Return:  
1\. Test scenarios  
2\. Test data  
3\. Pytest code  
4\. Validation strategy  
5\. Edge cases

Now the agent has a process.

Not vibes.

Not “do your best.”

A process.

## What Should Go Inside SKILL.md?

A good `SKILL.md` should answer six questions.

## 1\. When should this skill be used?

Do not assume the agent will know.

Tell it clearly.

Example:

Use this skill when the user asks to convert manual test cases into automation scripts.

## 2\. What inputs should the agent look for?

Example:

Look for:  
\- user story  
\- acceptance criteria  
\- existing manual test cases  
\- API contract  
\- test data  
\- expected result

## 3\. What steps should the agent follow?

Agents perform better when the workflow is explicit.

Example:

1\. Read the acceptance criteria.  
2\. Identify happy path and edge cases.  
3\. Generate test scenarios.  
4\. Generate automation code.  
5\. Add assertions.  
6\. Mention assumptions.

## 4\. What should the output look like?

Never leave format to imagination.

Example:

Return the answer in this structure:  
\- Summary  
\- Test scenarios  
\- Code  
\- Assumptions  
\- Next improvements

## 5\. What should the agent avoid?

This is where you prevent classic agent crimes.

Example:

Avoid:  
\- hard waits  
\- fake locators  
\- unverified assumptions  
\- over-engineered abstractions  
\- adding dependencies unless required

## 6\. What supporting files should it use?

If your skill has references, scripts, or templates, mention exactly when to use them.

Example:

For framework conventions, read references/framework-rules.md.  
For code template, use assets/test-template.md.  
For validation, run scripts/validate_tests.py.

## Skills Are Not Just for Coding

Many people think skills are only for coding agents.

They are not.

Skills can be written for almost any repeatable knowledge-work process.

For example:

## Business analyst skill

Convert rough business requirements into clear user stories.

## QA skill

Generate test scenarios from acceptance criteria.

## RAG skill

Evaluate retrieval quality, chunking, citations, and hallucination risks.

## Incident management skill

Summarize logs, identify probable root cause, and draft incident notes.

## Resume skill

Rewrite experience for AI engineer roles without making it sound like a LinkedIn motivational poster.

## Medium article skill

Take rough notes and produce a humorous, structured, 5-minute Medium article.

That last one is obviously very important.

Society depends on it.

## The Golden Rule: One Skill, One Job

A common mistake is creating one monster skill:

ultimate-agent-skill/  
 SKILL.md

And inside it:

This skill handles coding, testing, deployment, architecture, resume writing, database design, school homework, Kubernetes, and emotional support.

Please do not do this.

That is not a skill.

That is a midlife crisis in Markdown.

A good skill should have a clear job.

For example:

- `playwright-test-generation`
- `api-test-design`
- `rag-evaluation`
- `incident-summary`
- `medium-article-writing`
- `code-review-python`
- `system-design-interview-answer`

If two skills overlap heavily, merge them.

If one skill becomes too large, split it.

The goal is not to create 200 skills.

The goal is to create 20 skills your agent can actually choose correctly.

## Skills vs Tools vs Memory

This distinction matters.

## Tool

A tool does something.

Example:

search_database()  
run_tests()  
extract_pdf_text()

## Memory

Memory stores information.

Example:

User prefers Python.  
Project uses Playwright.  
Team follows page object model.

## Skill

A skill explains how to perform a workflow.

Example:

When generating Playwright tests, inspect the story, identify flows, create page objects, use stable locators, add assertions, and avoid sleeps.

So the best agentic systems use all three:

- tools for action
- memory for context
- skills for repeatable procedure

Without skills, agents become tool-calling machines with no operating discipline.

With skills, they become process-aware workers.

Still occasionally weird, but much more useful.

## A Practical Template You Can Reuse

Here is a simple template for writing your own skill:

\---  
name: skill-name-here  
description: Clearly explain what this skill does and when the agent should use it. Include common user phrases and keywords that should trigger this skill.  
\---# Skill Name  
\## Purpose  
Use this skill to...  
\## When to Use  
Use this skill when the user asks for:  
\- ...  
\- ...  
\- ...  
\## Inputs to Look For  
Before starting, identify:  
\- ...  
\- ...  
\- ...  
\## Workflow  
1\. ...  
2\. ...  
3\. ...  
4\. ...  
\## Decision Rules  
\- If ..., then ...  
\- If ..., then ...  
\- If information is missing, state assumptions or ask only when blocking.  
\## Output Format  
Return:  
1\. ...  
2\. ...  
3\. ...  
\## Quality Checklist  
Before final response, verify:  
\- ...  
\- ...  
\- ...  
\## Avoid  
Do not:  
\- ...  
\- ...  
\- ...  
\## Supporting Files  
Use:  
\- \`references/example.md\` when ...  
\- \`scripts/example.py\` when ...  
\- \`assets/template.md\` when ...

This template alone can improve how your agent behaves.

Not because the model became smarter.

Because you stopped asking it to reinvent your process every time.

## Final Thought: Skills Are Process Memory

The agentic world is moving from prompts to procedures.

Prompts are temporary.

Skills are reusable.

Prompts are conversational.

Skills are operational.

Prompts say:

“Please do this.”

Skills say:

“This is how we do this here.”

That difference is huge.

Because as agents become more capable, the winning teams will not be the ones with the longest prompts.

They will be the ones who can convert expert knowledge into reusable skills.

Your best tester’s checklist?

Skill.

Your architect’s review process?

Skill.

Your production incident playbook?

Skill.

Your Medium writing style that adds one joke every 90 seconds so readers don’t escape?

Also skill.

So the next time your agent gives an inconsistent answer, don’t just make the prompt longer.

Write a skill.

Because in the agentic world, prompts are instructions.

But skills are habits.

And habits are what turn a clever chatbot into a dependable worker.
