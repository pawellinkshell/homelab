1.  [What is trending, and what stars tell you](https://medium.com/?source=post_page-----3302af8c3cf9------------------------------------------#d2fb "What is trending, and what stars tell you")
2.  [Anatomy of a skill](https://medium.com/?source=post_page-----3302af8c3cf9------------------------------------------#cba9 "Anatomy of a skill")
3.  [Three ways a skill can do more than talk](https://medium.com/?source=post_page-----3302af8c3cf9------------------------------------------#f5a1 "Three ways a skill can do more than talk")
4.  [Installing, and the official disclaimer](https://medium.com/?source=post_page-----3302af8c3cf9------------------------------------------#0efb "Installing, and the official disclaimer")
5.  [Often the best skill is your own](https://medium.com/?source=post_page-----3302af8c3cf9------------------------------------------#5dde "Often the best skill is your own")
6.  [A review routine before you install](https://medium.com/?source=post_page-----3302af8c3cf9------------------------------------------#ff58 "A review routine before you install")
7.  [Sources](https://medium.com/?source=post_page-----3302af8c3cf9------------------------------------------#e0ff "Sources")

Nov 17, 2026


Press enter or click to view image in full size

_I used AI tools to help draft this story from my SimpleTech video and the sources behind it._

On 7 November 2026, GitHub’s weekly Trending page looked like a storefront for AI agents. Among its 18 repositories were Anthropic’s own skills collection, obra/superpowers, multica-ai/andrej-karpathy-skills, pbakaus/impeccable, Nutlope/hallmark and several more skill and instruction repositories. Some of them have hundreds of thousands of stars.

Developers are installing agent skills the way they install npm packages: find something popular, add it, move on. The comparison is closer than it first appears. A skill is mostly text, but it can also ship scripts, pre-approve tools and, in Claude Code, run shell commands as it loads.

That does not make skills dangerous. It makes them dependencies. This article covers what is trending, what a skill is made of, the parts that can execute, and a short routine for reviewing a skill before you trust it.

## What is trending, and what stars tell you

Star counts on 7 November, according to the GitHub API: obra/superpowers had 313,782, multica-ai/andrej-karpathy-skills 230,403, anthropics/skills 188,299, pbakaus/impeccable 105,050 and Nutlope/hallmark 49,831.

The descriptions show the range. Superpowers calls itself “an agentic skills framework & software development methodology”. The Karpathy repository is a single CLAUDE.md file derived from Andrej Karpathy’s observations on LLM coding pitfalls. Impeccable and Hallmark are design skills aimed at catching generic, AI-looking interfaces.

Stars measure attention. They say nothing reliable about quality or safety. I did not find, and am not claiming, that any of these repositories is malicious. The point is simply that popularity is not a review.

## Anatomy of a skill

According to the Agent Skills specification, a skill is a folder containing a `SKILL.md` file: YAML front matter followed by Markdown instructions. The `name` field is limited to 64 characters of lowercase letters, numbers and hyphens, and the `description` should say what the skill does and when to use it.

\---  
name: commit-message-helper  
description: Writes a conventional commit message from the staged diff. Use when the user asks for a commit message.  
\---

1\. Read the staged changes.  
2\. Summarise the intent in one line under 72 characters.  
3\. Add a short body explaining why.

The specification describes progressive disclosure. At startup an agent loads only the name and description, roughly 100 tokens per skill. The full body loads when the skill is activated, with fewer than 5,000 tokens recommended. Extra files in `scripts/`, `references/` or `assets/` load only when needed. Claude Code's documentation makes the contrast explicit: unlike CLAUDE.md, a skill's body loads only when it is used. That is why people are comfortable installing dozens of them.

If that were the whole story, a skill would just be a well-organised prompt. But the specification also allows a `scripts/` folder containing, in its own words, executable code that agents can run.

## Three ways a skill can do more than talk

Claude Code adds features that turn a skill from text into something closer to software.

**Pre-approved tools.** The `allowed-tools` field lists tools Claude can use without asking permission during the turn that invokes the skill. The grant clears when you send your next message, but within that turn the skill decides. The documentation adds an important warning: workspace trust does not gate this field. A project skill's `allowed-tools` is applied even in a folder you have never trusted, so the docs advise reviewing the `allowed-tools` of skills checked into a repository before running Claude Code there.

**Dynamic context injection.** An exclamation mark followed by a command in backticks runs a shell command before the skill content is sent to Claude, and the output replaces the placeholder. The documentation’s example inlines the output of `git diff HEAD`, which is genuinely useful. The same mechanism will run whatever command the author wrote.

**Plugin behaviour.** A skill folder containing `.claude-plugin/plugin.json` can load as a plugin with its own agents, hooks and MCP servers. In a project's `.claude/skills/` folder, this requires accepting the workspace trust dialog first.

None of this is a flaw. These features are what make skills powerful. They also mean that installing a skill is closer to adding a package than to copying a prompt.

## Installing, and the official disclaimer

Installation depends on the tool. In Claude Code, Anthropic’s repository can be registered as a plugin marketplace:

/plugin marketplace add anthropics/skills  
/plugin install example-skills@anthropic-agent-skills

Its README is worth reading closely. It says the skills are “provided for demonstration and educational purposes only” and recommends testing them thoroughly in your own environment before relying on them. If the publisher of the official examples says that, it is a reasonable default for every skill you find.

## Often the best skill is your own

Claude Code’s documentation suggests creating a skill when you keep pasting the same instructions, checklist or multi-step procedure into chat. Anthropic’s repository includes a template skill to start from.

A self-written skill with a name, a one-line description and the steps you keep repeating has no scripts, no shell injection and no tool grants. You know exactly what it does. If your team shares it, keep it in the repository so changes go through code review like any other file.

## A review routine before you install

For the video I wrote SkillCheck, a small read-only script that lists what a skill folder could run: `allowed-tools` grants, `!` commands, files in `scripts/`, plugin hooks and MCP servers, risky patterns such as piping a download into a shell, and external URLs. You can do the same review by hand in a few minutes:

grep -n "allowed-tools" SKILL.md  
grep -rn '!\`' .  
ls scripts/ .claude-plugin/ 2>/dev/null  
grep -rnoE "https?://\[^ \\"')\]+" .

Then apply five rules, the same ones I use for npm packages:

1.  Prefer publishers you can identify, with a real repository and an issue tracker.
2.  Read the `SKILL.md` before installing, starting with the front matter.
3.  Find every shell command, script and plugin hook, and understand each one.
4.  Pin a specific git commit rather than always pulling the latest, so the skill you reviewed is the skill you run.
5.  Keep fewer skills. Each one adds to what your agent reads at startup and is one more thing that can change under you.

A clean result from any checker does not prove a skill is safe, and a noisy one does not prove it is malicious. It tells you what to read before you trust it.

## Sources

- [https://github.com/trending?since=weekly](https://github.com/trending?since=weekly)
- [https://agentskills.io/specification](https://agentskills.io/specification)
- [https://code.claude.com/docs/en/skills](https://code.claude.com/docs/en/skills)
- [https://github.com/anthropics/skills](https://github.com/anthropics/skills)
- [https://github.com/obra/superpowers](https://github.com/obra/superpowers)

I explain this in more detail, with diagrams, in my SimpleTech video: [https://www.youtube.com/watch?v=FFTzOvoQreg](https://www.youtube.com/watch?v=FFTzOvoQreg) More developer explainers on my channel: [https://www.youtube.com/@SimpleTechFirstCommit](https://www.youtube.com/@SimpleTechFirstCommit)