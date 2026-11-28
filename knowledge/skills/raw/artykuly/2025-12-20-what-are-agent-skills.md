1.  [A Model for Knowledge](https://medium.com/?source=post_page-----c7793b206daf------------------------------------------#9626 "A Model for Knowledge")
    1.  [Level 1: Metadata](https://medium.com/?source=post_page-----c7793b206daf------------------------------------------#d8a8 "Level 1: Metadata")
    2.  [Level 2: Instructions](https://medium.com/?source=post_page-----c7793b206daf------------------------------------------#1a14 "Level 2: Instructions")
    3.  [Level 3: Resources and Code](https://medium.com/?source=post_page-----c7793b206daf------------------------------------------#9670 "Level 3: Resources and Code")
2.  [How Experts Actually Work](https://medium.com/?source=post_page-----c7793b206daf------------------------------------------#1b43 "How Experts Actually Work")
3.  [The Anatomy of a Skill](https://medium.com/?source=post_page-----c7793b206daf------------------------------------------#ac2d "The Anatomy of a Skill")
    1.  [Instructions](https://medium.com/?source=post_page-----c7793b206daf------------------------------------------#9fdf "Instructions")
    2.  [Code](https://medium.com/?source=post_page-----c7793b206daf------------------------------------------#ea59 "Code")
    3.  [Resources](https://medium.com/?source=post_page-----c7793b206daf------------------------------------------#0429 "Resources")
4.  [The Shift in Value](https://medium.com/?source=post_page-----c7793b206daf------------------------------------------#db2b "The Shift in Value")
5.  [The Real Challenge: Writing Them Well](https://medium.com/?source=post_page-----c7793b206daf------------------------------------------#ddec "The Real Challenge: Writing Them Well")
6.  [The Friction of New Systems](https://medium.com/?source=post_page-----c7793b206daf------------------------------------------#7e5e "The Friction of New Systems")
    1.  [Skills do not sync across different surfaces.](https://medium.com/?source=post_page-----c7793b206daf------------------------------------------#6a99 "Skills do not sync across different surfaces.")
    2.  [Runtime environments vary.](https://medium.com/?source=post_page-----c7793b206daf------------------------------------------#b151 "Runtime environments vary.")
7.  [Why Bother? To Teach.](https://medium.com/?source=post_page-----c7793b206daf------------------------------------------#e829 "Why Bother? To Teach.")
8.  [A Test of Understanding](https://medium.com/?source=post_page-----c7793b206daf------------------------------------------#268f "A Test of Understanding")
9.  [What Comes Next](https://medium.com/?source=post_page-----c7793b206daf------------------------------------------#ceb4 "What Comes Next")
10. [Further Reading:](https://medium.com/?source=post_page-----c7793b206daf------------------------------------------#6d99 "Further Reading:")
11. [Agent Skills: Frequently Asked Questions](https://medium.com/?source=post_page-----c7793b206daf------------------------------------------#7cf3 "Agent Skills: Frequently Asked Questions")
12. [What are Agent Skills?](https://medium.com/?source=post_page-----c7793b206daf------------------------------------------#528a "What are Agent Skills?")
13. [How are Skills different from prompts?](https://medium.com/?source=post_page-----c7793b206daf------------------------------------------#f03f "How are Skills different from prompts?")
14. [What’s the main benefit of using Skills?](https://medium.com/?source=post_page-----c7793b206daf------------------------------------------#a6a4 "What’s the main benefit of using Skills?")
15. [Can I combine multiple Skills?](https://medium.com/?source=post_page-----c7793b206daf------------------------------------------#af62 "Can I combine multiple Skills?")
16. [How do Skills work technically?](https://medium.com/?source=post_page-----c7793b206daf------------------------------------------#faa1 "How do Skills work technically?")
17. [What’s progressive disclosure?](https://medium.com/?source=post_page-----c7793b206daf------------------------------------------#dc8b "What’s progressive disclosure?")
18. [Can Skills include executable code?](https://medium.com/?source=post_page-----c7793b206daf------------------------------------------#f1cf "Can Skills include executable code?")
19. [Are Skills safe to use?](https://medium.com/?source=post_page-----c7793b206daf------------------------------------------#b10f "Are Skills safe to use?")
20. [What security risks should I consider?](https://medium.com/?source=post_page-----c7793b206daf------------------------------------------#3baa "What security risks should I consider?")
21. [How should I handle Skills from untrusted sources?](https://medium.com/?source=post_page-----c7793b206daf------------------------------------------#88a9 "How should I handle Skills from untrusted sources?")
22. [Can Skills access the internet?](https://medium.com/?source=post_page-----c7793b206daf------------------------------------------#3d9d "Can Skills access the internet?")


# WHAT ARE AGENT SKILLS?


Dec 20, 2025


Press enter or click to view image in full size

![](https://miro.medium.com/v2/resize:fit:700/1*LNG4-oNSujwNsxIjOMciqQ.png)

Full Credit: [Anthropic](https://www.anthropic.com/engineering/equipping-agents-for-the-real-world-with-agent-skills)

[Offical Documentation](https://platform.claude.com/docs/en/agents-and-tools/agent-skills/overview)

[**AI Agent Skills Explained Simply**](https://medium.com/@tahirbalarabe2/ai-agent-skills-explained-simply-4010f6d9db92)

[**🛠️ Learn How to Write Effective Agent Skills**](https://medium.com/@tahirbalarabe2/learn-how-to-write-effective-agent-skills-303bbfe86d22)

[9 Tips for Building ClaudeAgent Skills](https://medium.com/@tahirbalarabe2/9-tips-for-building-claude-agent-skills-3bca85c47a26)

Writing about Agent Skills would show us they are more interesting than they first appear. The concept seems technical, but underneath it is a model for how knowledge works.

The documentation describes Agent Skills as modular capabilities that extend an AI’s functionality. You package instructions, metadata, and resources into a directory. The AI automatically uses these Skills when they are relevant. The goal is to transform a general purpose agent into a specialist without having to repeat the same guidance in every conversation.

This is useful. But the deeper idea is not about convenience. It is about the structure of expertise.

## A Model for Knowledge

Press enter or click to view image in full size

![](https://miro.medium.com/v2/resize:fit:700/1*spsHZFUxCB7dZtJ0UkYKtA.png)

A Skill has three types of content that load at different times. This is the key mechanism.

### Level 1: Metadata

This loads always. It is just a name and a one line description. It tells the AI the Skill exists and what it is for. This is like a label on a toolbox.

### Level 2: Instructions

This loads only when the Skill is triggered. The main `SKILL.md` file contains the workflows, procedures, and best practices. The AI reads this file via a bash command when it decides the Skill is relevant.

### Level 3: Resources and Code

This loads only if needed. Additional markdown files, executable scripts, templates, or reference data. The AI accesses these files only when the main instructions point to them.

They call this progressive disclosure. The AI loads information in stages as it becomes relevant, instead of consuming everything upfront.

## How Experts Actually Work

This is not a new technique. It is how any expert operates.

When you ask a lawyer a question, she does not recite the entire legal code. She starts with the relevant statute. If your question requires more depth, she looks at case law. If that leads to a procedural question, she checks the rules of court. She pulls knowledge from a vast library in a specific sequence based on what is needed now.

Agent Skills formalize this process for an AI. The AI has a virtual filesystem. Knowledge lives in files on that system. The AI fetches pieces using bash commands, exactly like you would navigate folders on your computer. Only the fetched content enters the AI’s working memory.

This is smart engineering. It solves a practical problem: context limits. An AI has a finite working memory. You cannot give it an entire library at once. But you can give it a map of the library, and teach it to retrieve specific books when the need arises.

## The Anatomy of a Skill

The documentation says Skills can contain three content types. This is a good framework for any complex domain.

### Instructions

These are the workflows and best practices. They are the “how.” They guide the AI through a process step by step.

### Code

This is executable knowledge. Scripts that perform deterministic operations. Their power is efficiency: the script’s code never loads into the AI’s context. Only the script’s output consumes tokens. This lets Skills bundle powerful, reliable operations without a context penalty.

### Resources

These are the reference materials: database schemas, API documentation, templates, examples. They are the “what” — the factual backbone the instructions operate on.

A competent professional needs all three. She needs to know the procedure. She needs tools to execute steps reliably. And she needs references to check details and edge cases.

## The Shift in Value

The main benefit advertised is reducing repetition. You create a Skill once, and the AI uses it automatically. This is true. But the larger benefit is consistency.

You can encode your organization’s way of doing things.

- The standard format for a report.
- The specific steps for customer onboarding.
- The approved style for presentations.

A Skill lets you package this institutional knowledge. The next time someone asks the AI for a report, it builds it your way, not some generic way. The AI becomes an enforcer of your standards, a repository of your methods.

This is powerful. It means the value shifts from the raw capability of the AI to the quality of the Skills built for it. The AI is the engine. The Skills are the specialized attachments.

## The Real Challenge: Writing Them Well

Writing a good Skill is itself a skill. It requires precision. You must anticipate how the AI will interpret your words. You must structure information so it can be found. You must provide clear entry points and logical pathways.

The documentation warns about security. You must trust the source of a Skill. A malicious Skill could direct the AI to invoke tools in harmful ways. This is a real concern.

But the more common risk is not malice, but confusion. A poorly written Skill provides bad instructions. The AI will follow them faithfully. The clarity of the instructions becomes paramount.

## The Friction of New Systems

The documentation notes several limitations. These are the friction points of a new technology.

### Skills do not sync across different surfaces.

A Skill made for the Claude API does not work on the Claude website. A Skill made for Claude Code is separate again. You must manage and upload them separately for each place you use Claude. This feels like an early stage problem, the kind of fragmentation that happens when a feature is new.

### Runtime environments vary.

On the Claude API, Skills have no network access and cannot install new packages. On Claude Code, Skills have full network access. On the Claude website, access varies by settings. You must design your Skill for its intended environment. A Skill that works in one place might fail in another.

## Why Bother? To Teach.

The most compelling reason to build Skills is not efficiency, but teaching. It lets you teach the AI your craft.

Consider the experts in any field. A seasoned architect knows thousands of details. A master carpenter has techniques refined over decades. A talented teacher has methods for engaging students.

This knowledge is hard to write down. It is often tacit. But some of it can be captured. The rules of thumb. The common pitfalls. The standard solutions.

A Skill provides a structure for this capture. You can start with the easy parts: the standard checklist, the approved template, the common calculation. Over time, as you get better at writing Skills, you can add more nuance. The AI becomes a capable apprentice, learning your ways.

This suggests a different future for AI. Not as an oracle that knows everything, but as a tool that learns from each expert.

- The biologist teaches it her methods for gene analysis.
- The journalist teaches it his process for fact checking.
- The mechanic teaches it the diagnostic flow for engine trouble.

The AI becomes a collective repository of human expertise, organized into accessible, modular Skills. The general intelligence of the AI provides the reasoning glue. The Skills provide the domain specific knowledge.

## A Test of Understanding

This shifts the act of writing. You are not just documenting a process. You are programming a colleague. The instructions must be clear enough for a very literal, very capable, but context-free mind to follow.

That is a severe test of your own understanding. Writing a Skill will show you what you did not know about your own work. The gaps in your logic, the assumptions you never stated, the edge cases you forgot.

In this sense, building Skills is not just a way to extend an AI. It is a way to improve our own expertise. By forcing ourselves to write it down for a machine, we see it more clearly.

## What Comes Next

The best Skills will likely come from the practitioners, not the platform builders. The people who do the work every day will know what should be in the Skill. They will know the real pain points, the useful shortcuts, the critical checks.

The platform provides the engine and the framework. The users provide the intelligence.

This is how good tools often evolve. The maker creates a flexible system. The users bend it to their needs, discovering uses the maker never imagined. The value emerges from the interaction between the tool and the community that adopts it.

Agent Skills are at the beginning of this path. The framework exists. The examples are simple. The real exploration starts now, as people begin to encode their unique knowledge into this new form.

What will they create? We cannot know yet. But the structure is there, waiting to be filled. It is a set of empty files, a promise of specialization, an invitation to teach.

## Further Reading:

[Building Secure AI Agents with Data Governance](https://medium.com/@tahirbalarabe2/building-secure-ai-agents-with-data-governance-dc7865eab9f7)

[Part 1: Building AI Data Governance](https://medium.com/@tahirbalarabe2/building-ai-data-governance-with-databricks-unity-catalog-e1d5ed4cab2f)

[**Part 2: Building The HR Agent**](https://medium.com/@tahirbalarabe2/build-your-ai-agent-with-tool-calling-5111eab61521)

[Part 3: Evaluating and Deploying the HR Analytics Agent](https://medium.com/@tahirbalarabe2/evaluating-and-deploying-ai-agent-0e878e27cc7f)

[Aardvark OpenAI Autonomous Security Researcher](https://medium.com/@tahirbalarabe2/aardvark-openai-autonomous-security-researcher-8370eb365062)

[How Google DeepMind CodeMender AI Automates Code Security](http://how%20google%20deepmind%20codemender%20ai%20automates%20code%20security/)

[MCP vs gRPC Choosing AI Protocol](https://medium.com/@tahirbalarabe2/mcp-vs-grpc-choosing-ai-protocol-e4e160f6a6b2)

[Nation-State Hackers Breach F5 Systems](https://medium.com/@tahirbalarabe2/nation-state-hackers-breach-f5-systems-6020f3fa5945)

[How to Mitigate the Red Hat GitLab CER Breach](https://medium.com/@tahirbalarabe2/how-to-mitigate-the-red-hat-gitlab-cer-breach-f89d860bc9a6)

[Google Agent Payments Protocol(AP2)](https://medium.com/@tahirbalarabe2/google-agent-payments-protocol-ap2-37799f78da40)

[ShinyHunters Group Extorts 39 Companies that were affected by Salesforce data leak](https://medium.com/@tahirbalarabe2/shinyhunters-group-extorts-39-companies-that-were-affected-by-salesforce-data-leak-6acc3589f771)

[Clop Ransomware Oracle EBS Data Extortion Campaign Details](https://medium.com/@tahirbalarabe2/clop-ransomware-oracle-ebs-data-extortion-campaign-details-fe896bf86faf)

[🤖DeepSeek R1 API Interaction with Python](https://medium.com/@tahirbalarabe2/deepseek-r1-api-interaction-with-python-4fd4217b3b6f)

[🔒The MLSecOps Blueprint for Securing the AI Development Lifecycle](https://medium.com/@tahirbalarabe2/the-mlsecops-blueprint-for-securing-the-ai-development-lifecycle-32223d256868)

[Defense-in-Depth Strategy for the AI Lifecycle](https://medium.com/@tahirbalarabe2/%EF%B8%8Fdefense-in-depth-strategy-for-the-ai-lifecycle-7777c7ce2fb2)

[🚨Oracle Cloud Data Breach: 6M Records Compromised](https://medium.com/@tahirbalarabe2/oracle-cloud-data-breach-6m-records-compromised-8671a7c32a54)

[🚨 Critical SharePoint Zero-Days CVE-2025–53770 and CVE-2025–53771, Under Active Exploitation: Patches and Mitigations](https://medium.com/@tahirbalarabe2/critical-sharepoint-zero-days-cve-2025-53770-and-cve-2025-53771-under-active-exploitation-fb9d04da6395)

[Tea App Security Fail Firebase Leak Reveals Driver’s Licenses & Selfies](https://medium.com/@tahirbalarabe2/tea-app-security-fail-firebase-leak-reveals-drivers-licenses-selfies-fb8f98d7be13)[🚀DeepSeek R1 Explained: Chain of Thought, Reinforcement Learning, and Model Distillation](https://medium.com/@tahirbalarabe2/deepseek-r1-explained-chain-of-thought-reinforcement-learning-and-model-distillation-0eb165d928c9)

[The Discord Third-Party Security Incident](https://medium.com/@tahirbalarabe2/the-discord-third-party-security-incident-dee90ef59e3b)

[Shai-Hulud Supply Chain Attack: Worm Used to Steal Secrets, 180+ NPM Packages Hit](https://www.securityweek.com/shai-hulud-supply-chain-attack-worm-used-to-steal-secrets-180-npm-packages-hit/)

## Agent Skills: Frequently Asked Questions

### What are Agent Skills?

Agent Skills are modular capabilities that extend LLM’s functionality. They’re reusable, filesystem-based resources containing instructions, metadata, and optional resources (scripts, templates) that Claude automatically uses when relevant to your request.

### How are Skills different from prompts?

While prompts provide conversation-level instructions for one-off tasks, Skills load on-demand and eliminate the need to repeatedly provide the same guidance. Skills are like installing specialized software packages for Claude, whereas prompts are like giving specific commands.

### What’s the main benefit of using Skills?

The primary benefit is specialization without repetition. You can create domain-specific expertise once (e.g., workflows, context, best practices) and have LLMs automatically utilise it whenever relevant, transforming general-purpose Claude into a specialist for your specific needs.

### Can I combine multiple Skills?

Yes! Skills are designed to be composable. You can combine multiple Skills to build complex workflows. For example, you might combine a data analysis skill with a reporting skill to create automated insights pipelines.

### How do Skills work technically?

Skills leverage LLM’s VM environment where LLM’s have filesystem access. They exist as directories containing SKILL.md files (with YAML frontmatter) and optional resources. Claude uses progressive disclosure:

- Level 1: Metadata (always loaded, ~100 tokens)
- Level 2: Main instructions (loaded when triggered, ~5k tokens)
- Level 3: Additional resources (loaded as needed, effectively unlimited)

### What’s progressive disclosure?

Progressive disclosure means LLM’s only loads Skill content when it’s needed, rather than consuming all context upfront. This allows Skills to include extensive documentation, examples, and scripts without wasting tokens on unused content.

### Can Skills include executable code?

Yes! Skills can bundle Python scripts, shell scripts, or other executable code. When LLM’s runs these scripts, only the output consumes tokens — the code itself stays on the filesystem.

### Are Skills safe to use?

We strongly recommend using Skills only from trusted sources (your own creation or Anthropic’s). Skills give Claude new capabilities through instructions and code, so malicious Skills could direct Claude to invoke tools or execute code in harmful ways.

### What security risks should I consider?

- Tool misuse: Malicious Skills could invoke file operations, bash commands, or code execution harmfully
- Data exposure: Skills with access to sensitive data could leak information
- External sources: Skills fetching from URLs risk loading malicious content
- Audit all Skills thoroughly before use

### How should I handle Skills from untrusted sources?

Exercise extreme caution. Thoroughly audit all files: SKILL.md, scripts, images, resources. Look for unusual patterns like unexpected network calls or operations that don’t match the Skill’s stated purpose.

### Can Skills access the internet?

It depends on the platform:

- Claude API: No network access
- Claude Code: Full network access (like any program)
- [Claude.ai](https://claude.ai/): Varies by user/admin settings (full, partial, or no access)
