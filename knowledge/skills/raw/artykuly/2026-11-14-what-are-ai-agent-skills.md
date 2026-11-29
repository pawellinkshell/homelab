[

Women in Technology

---

](https://medium.com/womenintechnology?source=post_page---publication_nav-e3421a76bb3f-a6d1dbe5de25------------------------------------------)

·

Follow publication

1.  [What Does an AI Agent Skill Look Like?](https://medium.com/?source=post_page-----a6d1dbe5de25------------------------------------------#746a "What Does an AI Agent Skill Look Like?")
2.  [How Do Agents Handle Hundreds of Skills?](https://medium.com/?source=post_page-----a6d1dbe5de25------------------------------------------#23eb "How Do Agents Handle Hundreds of Skills?")
3.  [Tier 1: Metadata](https://medium.com/?source=post_page-----a6d1dbe5de25------------------------------------------#d7d3 "Tier 1: Metadata")
4.  [Tier 2: Instructions](https://medium.com/?source=post_page-----a6d1dbe5de25------------------------------------------#21a9 "Tier 2: Instructions")
5.  [Tier 3: Additional Resources](https://medium.com/?source=post_page-----a6d1dbe5de25------------------------------------------#2dd2 "Tier 3: Additional Resources")
6.  [AI Agent Skills vs. MCP vs. RAG vs. Fine-Tuning](https://medium.com/?source=post_page-----a6d1dbe5de25------------------------------------------#b9d9 "AI Agent Skills vs. MCP vs. RAG vs. Fine-Tuning")
7.  [1\. MCP (Model Context Protocol)](https://medium.com/?source=post_page-----a6d1dbe5de25------------------------------------------#a31c "1. MCP (Model Context Protocol)")
8.  [2\. RAG (Retrieval-Augmented Generation)](https://medium.com/?source=post_page-----a6d1dbe5de25------------------------------------------#77f3 "2. RAG (Retrieval-Augmented Generation)")
9.  [3\. Fine-Tuning](https://medium.com/?source=post_page-----a6d1dbe5de25------------------------------------------#12ee "3. Fine-Tuning")
10. [4\. AI Agent Skills](https://medium.com/?source=post_page-----a6d1dbe5de25------------------------------------------#eb9a "4. AI Agent Skills")
11. [Why Are Agent Skills an Open Standard?](https://medium.com/?source=post_page-----a6d1dbe5de25------------------------------------------#905a "Why Are Agent Skills an Open Standard?")
12. [AI Agent Skills and Human Memory](https://medium.com/?source=post_page-----a6d1dbe5de25------------------------------------------#59d0 "AI Agent Skills and Human Memory")
13. [Security Risks of AI Agent Skills](https://medium.com/?source=post_page-----a6d1dbe5de25------------------------------------------#bf58 "Security Risks of AI Agent Skills")
14. [Final Thoughts](https://medium.com/?source=post_page-----a6d1dbe5de25------------------------------------------#74da "Final Thoughts")



Nov 14, 2026


AI agents are good at reasoning, and Large Language Models (LLMs) already have extensive factual knowledge. They can explain Kubernetes architecture, the history of SQL, or even the airspeed velocity of an unladen swallow.

But there is something they lack: **procedural knowledge** — the knowledge of how to perform specific tasks.

For example, imagine a 47-step workflow for generating a compliant financial report. An AI agent might know what a financial report is, but does it know all the steps required to generate one correctly?

Without specific instructions, someone would need to provide all 47 steps every time. Alternatively, the agent might attempt to complete the task based on its existing knowledge and make mistakes.

This is where AI Agent Skills come in. Skills provide reusable instructions that teach agents how to perform specific tasks.

## What Does an AI Agent Skill Look Like?

An AI Agent Skill is built around a `SKILL.md` file stored inside a folder.

At the top of this file is YAML frontmatter containing two mandatory fields:

- **Name:** Identifies the skill.
- **Description:** Explains what the skill does and when it should be used.

The description is particularly important because it helps the agent determine when a skill is relevant to a user’s request.

For example:

- **Name:** PDF Builder
- **Description:** Use this skill when the user asks to extract content from a PDF.

Additional metadata, such as author and version, can also be included.

Below the frontmatter is the body, which contains the actual instructions. These may include step-by-step workflows, rules, examples of inputs and outputs, and other information the agent needs to perform the task.

The instructions are written in Markdown.

A skill folder can also contain three optional directories:

- **Scripts:** Contains executable scripts written in languages such as Python, JavaScript, or Bash.
- **References:** Contains additional documentation that the agent can access when needed.
- **Assets:** Contains static resources such as templates and data files.

These directories are optional and can be included depending on the requirements of the skill.

## How Do Agents Handle Hundreds of Skills?

Imagine an agent has hundreds of skills available. Loading every complete instruction into the LLM’s context window at startup would consume a significant number of tokens.

To address this, Agent Skills use a concept called **Progressive Disclosure**.

It works through three levels.

## Tier 1: Metadata

At startup, the agent loads only the name and description of each skill. This creates a lightweight index of available skills without loading all their instructions into the context window.

## Tier 2: Instructions

When a user makes a request that matches a skill’s description, the agent loads the complete instructions from the corresponding `SKILL.md` file.

The LLM uses its reasoning capabilities to determine which available skill is relevant to the task.

This is why writing a clear and descriptive skill description is important.

## Tier 3: Additional Resources

The agent accesses additional resources, such as scripts, references, and assets, when the task requires them.

This approach allows agents to start with a lightweight overview, load detailed instructions when needed, and access additional resources only when necessary. It helps manage context efficiently, especially when many skills are available.

## AI Agent Skills vs. MCP vs. RAG vs. Fine-Tuning

There are several ways to provide knowledge and capabilities to AI agents. However, each serves a different purpose.

## 1\. MCP (Model Context Protocol)

MCP provides standardized connectivity between AI applications and external tools or services. It allows agents to interact with external systems, access information, and invoke tools.

In simple terms, MCP defines what an agent can connect to and use. However, it does not necessarily define the workflow or decision-making process for using those tools.

## 2\. RAG (Retrieval-Augmented Generation)

RAG retrieves relevant information from external knowledge sources and provides it to the LLM at runtime. It is useful when an agent needs access to factual information, documentation, or other reference material.

RAG can also retrieve procedural documents, but retrieving information is different from providing a structured set of reusable instructions for completing a task.

## 3\. Fine-Tuning

Fine-tuning involves additional training that adjusts a model’s weights to improve specific behaviors, patterns, or domain-specific performance.

However, it requires training resources and can be expensive. Updating the model’s behavior may also require further training.

## 4\. AI Agent Skills

Skills provide **procedural knowledge**. They describe how to perform tasks, the steps to follow, and the rules or guidelines to apply.

Because skills are file-based, they can be version-controlled, updated, shared, and reused across platforms that support the specification. Skills can also work alongside MCP.

For example, MCP provides the capability to connect to and invoke an external tool, while a skill provides instructions on when and how to use that tool.

## Why Are Agent Skills an Open Standard?

The Agent Skills format is an open standard published at [AgentSkills.io](https://agentskills.io/) under the Apache 2.0 license. It is supported by several AI development platforms, including Claude Code and OpenAI Codex.

This allows developers to create skills using a common specification and reuse them across compatible platforms.

Because the format is based on Markdown files and a simple folder structure, developers can create, share, update, and maintain skills without depending entirely on a single platform.

## AI Agent Skills and Human Memory

An interesting way to understand AI Agent Skills is through the different types of human memory described in cognitive science.

Humans have three commonly discussed types of memory:

- **Semantic memory:** Knowledge of facts, such as Rome being the capital of Italy.
- **Episodic memory:** Memories of personal experiences, such as visiting Rome last summer.
- **Procedural memory:** Knowledge of how to perform tasks, such as riding a scooter.

AI agent architectures have concepts that can be compared to these memory types:

- Semantic memory → RAG and knowledge bases.
- Episodic memory → Conversation history and interaction logs.
- Procedural memory → Agent Skills.

This is an analogy rather than an exact architectural mapping, but it helps explain the different roles these concepts play in AI systems.

Press enter or click to view image in full size

![](https://miro.medium.com/v2/resize:fit:700/1*AjG6C3n9h_KIg76jIX-mQQ.jpeg)

Created using Word

## Security Risks of AI Agent Skills

Skills can include executable scripts that may access local files, environment variables, API keys, and other resources, depending on the permissions available to the agent.

This makes security an important consideration.

When an agent executes a script, it may run commands on the local machine. Malicious skills could potentially expose sensitive information, execute unwanted commands, or manipulate agent behavior through prompt injection.

Therefore, installing a skill should be treated like installing any other software dependency.Review the skill’s source, inspect its instructions and scripts, understand the permissions it requires, and verify its trustworthiness before using it.

## Final Thoughts

AI Agent Skills provide reusable procedural instructions for AI agents. They are built around Markdown files that teach agents how to perform specific tasks. Through progressive disclosure, agents can load instructions and additional resources only when needed.

With an open specification, skills can also be shared and reused across compatible AI platforms.

**In simple terms, skills help AI agents move beyond knowing things to knowing how to do things.**