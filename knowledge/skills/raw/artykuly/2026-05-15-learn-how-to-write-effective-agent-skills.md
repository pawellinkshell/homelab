1.  [9 Tips for Building ClaudeAgent Skills](https://medium.com/?source=post_page-----303bbfe86d22------------------------------------------#ebe4 "9 Tips for Building ClaudeAgent Skills")
2.  [What exactly is an Agent Skill?](https://medium.com/?source=post_page-----303bbfe86d22------------------------------------------#db84 "What exactly is an Agent Skill?")
3.  [The anatomy of a SKILL.md file](https://medium.com/?source=post_page-----303bbfe86d22------------------------------------------#6f5f "The anatomy of a SKILL.md file")
    1.  [1\. YAML frontmatter (the “label on the box”)](https://medium.com/?source=post_page-----303bbfe86d22------------------------------------------#4305 "1. YAML frontmatter (the “label on the box”)")
    2.  [2\. Markdown body (the “instruction manual”)](https://medium.com/?source=post_page-----303bbfe86d22------------------------------------------#c223 "2. Markdown body (the “instruction manual”)")
4.  [Your first Skill: “friendly_greeter”](https://medium.com/?source=post_page-----303bbfe86d22------------------------------------------#0722 "Your first Skill: “friendly_greeter”")
    1.  [Step 1: Create a folder](https://medium.com/?source=post_page-----303bbfe86d22------------------------------------------#b0f4 "Step 1: Create a folder")
    2.  [Step 2: Inside the folder, create SKILL.md](https://medium.com/?source=post_page-----303bbfe86d22------------------------------------------#2b7d "Step 2: Inside the folder, create SKILL.md")
    3.  [Step 3: Save the file](https://medium.com/?source=post_page-----303bbfe86d22------------------------------------------#e193 "Step 3: Save the file")
5.  [How would Claude use it?](https://medium.com/?source=post_page-----303bbfe86d22------------------------------------------#56f9 "How would Claude use it?")
6.  [The superpower of progressive disclosure](https://medium.com/?source=post_page-----303bbfe86d22------------------------------------------#973c "The superpower of progressive disclosure")
    1.  [Level 1: Metadata](https://medium.com/?source=post_page-----303bbfe86d22------------------------------------------#99df "Level 1: Metadata")
    2.  [Level 2: Instructions](https://medium.com/?source=post_page-----303bbfe86d22------------------------------------------#4f12 "Level 2: Instructions")
    3.  [Level 3: Resources](https://medium.com/?source=post_page-----303bbfe86d22------------------------------------------#c476 "Level 3: Resources")
    4.  [Why is this a superpower?](https://medium.com/?source=post_page-----303bbfe86d22------------------------------------------#f594 "Why is this a superpower?")
7.  [5 beginner friendly best practices](https://medium.com/?source=post_page-----303bbfe86d22------------------------------------------#b5c4 "5 beginner friendly best practices")
    1.  [1\. Write a description that makes trigger decisions obvious](https://medium.com/?source=post_page-----303bbfe86d22------------------------------------------#c178 "1. Write a description that makes trigger decisions obvious")
    2.  [2\. Keep instructions concise but not cryptic](https://medium.com/?source=post_page-----303bbfe86d22------------------------------------------#cca3 "2. Keep instructions concise but not cryptic")
    3.  [3\. Use concrete examples](https://medium.com/?source=post_page-----303bbfe86d22------------------------------------------#8495 "3. Use concrete examples")
    4.  [4\. Start with a simple workflow](https://medium.com/?source=post_page-----303bbfe86d22------------------------------------------#aec8 "4. Start with a simple workflow")
    5.  [5\. Test with real requests](https://medium.com/?source=post_page-----303bbfe86d22------------------------------------------#9a9f "5. Test with real requests")
8.  [A simple workflow pattern: the checklist](https://medium.com/?source=post_page-----303bbfe86d22------------------------------------------#a827 "A simple workflow pattern: the checklist")
9.  [Where can you use Agent Skills?](https://medium.com/?source=post_page-----303bbfe86d22------------------------------------------#55d2 "Where can you use Agent Skills?")
10. [Safety first (a gentle reminder)](https://medium.com/?source=post_page-----303bbfe86d22------------------------------------------#ed78 "Safety first (a gentle reminder)")
11. [You’re ready to create your first Skill](https://medium.com/?source=post_page-----303bbfe86d22------------------------------------------#80ca "You’re ready to create your first Skill")
12. [Further Reading:](https://medium.com/?source=post_page-----303bbfe86d22------------------------------------------#78dd "Further Reading:")

May 15, 2026

# 🛠️ Learn How to Write Effective Agent Skills

[

![Tahir](https://miro.medium.com/v2/resize:fill:64:64/1*-ggDcHgIQSbhwkpWwqLaEw.png)

Press enter or click to view image in full size

![](https://miro.medium.com/v2/resize:fit:700/1*URCMmkDEN4pGF0SOPyi1xQ.png)

TLDR: Learn to create Agent Skills for Claude. No coding needed. Write SKILL.md files with examples and best practices.

Please Read the following First

[WHAT ARE AGENT SKILLS?](https://medium.com/@tahirbalarabe2/what-are-agent-skills-c7793b206daf)

[AI Agent Skills Explained Simply](https://medium.com/@tahirbalarabe2/ai-agent-skills-explained-simply-4010f6d9db92)

[9 Tips for Building Claude Agent Skills](https://medium.com/@tahirbalarabe2/9-tips-for-building-claude-agent-skills-3bca85c47a26)

## 9 Tips for Building ClaudeAgent Skills

Imagine you’ve just hired a brilliant new teammate. They’re eager to help, but they don’t know your team’s inside jokes, your preferred file-naming system, or the exact way you like to greet customers. You could explain everything from scratch every time you ask for help… or you could hand them an onboarding guide a short, friendly document that says: “Here’s how we do things around here.”

Press enter or click to view image in full size

![](https://miro.medium.com/v2/resize:fit:700/1*UAH1P-1os9pmyERD5wUwuw.jpeg)

That’s exactly what an Agent Skill is for Claude. It’s a reusable bundle of instructions and optional resources that teaches Claude how to perform a specific task your way. No coding required. Just plain English (or your language of choice) and a little bit of structure.

In this beginner’s guide, you’ll learn what Skills are, how to build your very first one, and a handful of best practices that keep things simple and effective. Let’s get started.

## What exactly is an Agent Skill?

> [Agent Skills are modular capabilities that extend LLM’s functionality.](https://medium.com/@tahirbalarabe2/what-are-agent-skills-c7793b206daf) They’re reusable, filesystem-based resources containing instructions, metadata, and optional resources (scripts, templates) that Claude automatically uses when relevant to your request.
>
> You give the agent a skill.

An Agent Skill is a folder containing a special file called `SKILL.md`. That file holds two things:

1.  A short name and description (so Claude knows when to use the Skill).
2.  Instructions written in markdown, the same lightweight formatting you might use in a readme or a chat message.

You can also add extra files like checklists, templates, or small scripts but for your first Skill, we will stick to plain text.

Think of a Skill as a _playbook_. Once you give it to Claude, he can read it and follow your preferred steps whenever a relevant situation comes up.

## The anatomy of a `SKILL.md` file

Every Skill needs a `SKILL.md` file. It has two sections.

### 1\. YAML frontmatter (the “label on the box”)

At the very top of the file, you write a short block that starts and ends with three hyphen characters. Because this article avoids showing hyphens, we will describe the content instead.

YAML Frontmatter: The SKILL.md frontmatter requires two fields:

You write:

i.`name` followed by a colon and a simple identifier. Use only lowercase letters, numbers, and underscores. No spaces. Example: `friendly_greeter:`

- Maximum 64 characters
- Must contain only lowercase letters, numbers, and hyphens
- Cannot contain XML tags
- Cannot contain reserved words: “anthropic”, “claude”

ii.`description` followed by a colon and a plain language sentence that tells Claude _when_ to use this Skill. This is key for discovery. Write it like a user story: "Use this Skill when someone asks for a warm welcome message."

- Must be non-empty
- Maximum 1024 characters
- Cannot contain XML tags
- Should describe what the Skill does and when to use it

### 2\. Markdown body (the “instruction manual”)

After the closing three hyphens (which we are not showing here), you write the actual guidance. You can use headings, asterisk lists, numbered steps, even short code examples. Keep it conversational and concrete.

That is it. No hidden magic. Let us build one together.

## Your first Skill: “friendly_greeter”

We will create a Skill that teaches Claude how to greet people in a warm, consistent way, perfect for a customer facing chatbot or just for fun.

### Step 1: Create a folder

Give the folder the same name as your skill (spaces are not allowed, so use underscores).  
Example: `friendly_greeter/`

### Step 2: Inside the folder, create `SKILL.md`

Open a plain text editor (Notepad, TextEdit, VS Code anything works). Paste the following content. Note that the opening and closing three hyphens are represented here as `[three hyphens]` because this article cannot show them.

\[three hyphens\]  
name: friendly_greeter  
description: Use this Skill when a user asks to be greeted or when a conversation starts. It provides a warm, personalised welcome.  
\[three hyphens\]

\# Friendly Greeter

Follow these steps whenever you use this Skill:

1. Ask the user for their name (if you do not already know it).
2. Once you have their name, say: "Hello \[name\]! It is lovely to meet you. How can I brighten your day today?"
3. Wait for their reply before offering any help.

\## Example

User: "Can you greet me?"  
Claude (using this Skill): "Of course! What is your name?"  
User: "Sam"  
Claude: "Hello Sam! It is lovely to meet you. How can I brighten your day today?"

### Step 3: Save the file

Make sure it is named exactly `SKILL.md` (capitalisation matters on some systems, stick to all caps).

That is your first Skill! You have just taught Claude a mini workflow.

## How would Claude use it?

In tools like [Claude.ai](https://claude.ai/), the API, or Claude Code, you can upload or reference the `friendly_greeter` folder. When a user says something like "greet me" or "say hello", the description tells Claude, _"Hey, this Skill fits!"_ He then reads the instructions and follows your steps.

## The superpower of progressive disclosure

One of the smartest things about Agent Skills is how they handle context. Claude has a limited “working memory” like a sticky note that can only hold so much. Skills use a three level system to avoid wasting that memory.

### Level 1: Metadata

This is the `name` and `description`. Claude always sees this information in the background.

### Level 2: Instructions

This is the markdown body of `SKILL.md`. Claude reads it only when he decides the Skill is relevant.

### Level 3: Resources

These are extra files (checklists, scripts, templates). Claude loads them only when the instructions explicitly refer to them.

### Why is this a superpower?

You can write very detailed, step by step guides without cluttering Claude’s working memory. He only loads the heavy details when he needs them. That means your Skills can be as rich as you want without slowing down general conversation.

For a beginner, just remember: put the most important trigger information in the `description`, keep your main instructions clear and focused, and if you ever add extra files, only mention them inside the instructions when needed.

## 5 beginner friendly best practices

Based on real world experience, here are five tips to keep your first Skills clean and effective.

### **1\. Write a description that makes trigger decisions obvious**

The `description` is how Claude finds your Skill. Instead of "Greets users", write:  
`"Use this Skill when a user asks to be greeted or when a new conversation starts."`  
Be specific about the situation and the user's intent.

### 2\. Keep instructions concise but not cryptic

Claude is smart, but he follows what you write. Short, numbered steps are better than long paragraphs. If a step feels vague, add a concrete example (like the one in our friendly_greeter).

### 3\. Use concrete examples

Examples are worth a thousand tokens. Show exactly what you want Claude to say or do. You can even show a “bad” example followed by a “good” example that works wonderfully.

### 4\. Start with a simple workflow

Do not try to build a “complete customer support manager” on your first day. Begin with a Skill that does exactly one thing (like greeting, or formatting a date, or checking a mood). You can always add more steps later.

### 5\. Test with real requests

After you create a Skill, talk to Claude like a normal user. Say something the description would trigger on, and watch if he follows your instructions. If he misses a step, tweak the wording. You will improve quickly.

## A simple workflow pattern: the checklist

You do not need code to create powerful, multi step workflows. One of the most effective patterns is the checklist. Here is an example Skill for writing a friendly email reply.

\---  
name: email-reply-writer  
description: Use this Skill when a user asks for help replying to an email in a warm, professional tone.  
\---

\# Email reply checklist

Follow this checklist in order:

\- \[ \] \*\*Acknowledge\*\* \- Thank the sender for their message.  
\- \[ \] \*\*Answer\*\* \- Respond to the main question or request.  
\- \[ \] \*\*Add value\*\* \- Offer one helpful piece of extra information (a link, a tip, or a follow-up question).  
\- \[ \] \*\*Close warmly\*\* \- Use a friendly sign-off like "Best regards" or "Looking forward to hearing from you."

\## Example

Original email: "Can you send me the quarterly report by Friday?"

Reply built with this Skill:  
"Thanks for reaching out! I'll send you the quarterly report by Friday. In the meantime, here's a link to last quarter's report for reference. Best regards, \[Your Name\]"

Claude will walk through each checklist item, producing a reply that’s both complete and consistent. You can use this pattern for anything like debugging steps, content outlines, packing lists, you name it.

## Where can you use Agent Skills?

Right now, Skills work in three places:

- [Claude.ai](https://claude.ai/) — the web chat interface.
- Anthropic API — if you’re building your own app.
- Claude Code — Anthropic’s command-line tool (don’t worry if you’ve never used a terminal; the web interface is the easiest place to start).

One important practical note:  
Custom Skills you create on one surface (say, [Claude.ai](https://claude.ai/)) won’t automatically appear on another (like the API). Think of each surface as having its own “toolbox”. You can copy your Skill folder to other surfaces, but there’s no automatic sync yet.

## Safety first (a gentle reminder)

Agent Skills are just instructions, they can’t “run” malicious code on their own. However, if a Skill tells Claude to visit a website, read a file, or follow a certain process, Claude will try to obey. For that reason, only use Skills from sources you trust (your own writing, teammates, or Anthropic’s official examples). Treat Skills like you would treat a recipe from a friend, fine to use, but always give it a quick read first.

## You’re ready to create your first Skill

You’ve learned what a Skill is, how to write a `SKILL.md` file, the power of progressive disclosure, and a handful of best practices that keep things simple. More importantly, you've already built a working example - the `friendly-greeter`.

The best next step? Pick a small, repetitive task you wish Claude did a little better. It could be:

- Formatting dates as “Monday, 15 May 2026”
- Writing a two-sentence meeting summary
- Asking clarifying questions before answering a tough question

Create a folder, write the `SKILL.md` with a clear name and description, add a few steps, and test it. You'll be surprised how much personality and reliability a few paragraphs can add.

If you want to dive deeper, Anthropic provides an official quickstart guide and a cookbook full of ready-to-use Skill examples. They’re the perfect next stop after this tutorial.

Now go write your first Skill and give Claude a warm “hello” from all of us.
