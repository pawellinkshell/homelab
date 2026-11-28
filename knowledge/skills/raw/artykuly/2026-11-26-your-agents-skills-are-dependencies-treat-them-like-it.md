1.  [The install](https://medium.com/?source=post_page-----33fcde16b154------------------------------------------#8bdc "The install")
2.  [What you are actually installing](https://medium.com/?source=post_page-----33fcde16b154------------------------------------------#cf8a "What you are actually installing")
3.  [Popularity is not provenance](https://medium.com/?source=post_page-----33fcde16b154------------------------------------------#e22b "Popularity is not provenance")
4.  [Four questions before the install](https://medium.com/?source=post_page-----33fcde16b154------------------------------------------#b71c "Four questions before the install")
5.  [What pinning looks like](https://medium.com/?source=post_page-----33fcde16b154------------------------------------------#8f10 "What pinning looks like")
6.  [What this does not solve](https://medium.com/?source=post_page-----33fcde16b154------------------------------------------#273d "What this does not solve")
7.  [The lockfile is missing](https://medium.com/?source=post_page-----33fcde16b154------------------------------------------#1eba "The lockfile is missing")
8.  [Sources](https://medium.com/?source=post_page-----33fcde16b154------------------------------------------#5514 "Sources")

1 day ago


**A skill is a folder of instructions and code your agent runs with your permissions. Install counts are not an audit.**

Press enter or click to view image in full size

Popularity is a discovery signal. It says nothing about what is inside.

The install takes one command. The directory lists a name, an author, and an install count. You sort by the count, pick the repository you have heard of, and your agent has a new capability.

That is the whole ceremony. For any other package you would run in production, the same ceremony would be the beginning of a review.

## The install

The discovery problem is solved, and it is worth admitting that before the objections. A directory of agent skills now sorts by installs, and a finder skill can search it, check the count and the author, and install what you pick. Asking an agent to do something it cannot do yet is a two-minute problem.

The decision problem is not solved. The directory answers “what do people use?” It does not answer “what does this thing do to my machine?” The two questions are not related, and the ecosystem is currently very good at the first one.

## What you are actually installing

A skill is not a prompt you paste into a chat window. It is a directory:

Press enter or click to view image in full size

The instructions and the code travel together, in one folder.

.claude/skills/release/  
├── SKILL.md  
└── scripts/  
└── release.sh

`SKILL.md` holds the instructions: YAML frontmatter with a name and a description that tells the agent when to use it, then the procedure. Supporting files hold what the procedure needs, including executable scripts.

Anthropic calls this progressive disclosure, and it is the reason a folder of reference material costs almost nothing until it is used. Only the name and description sit in context at startup. The body is read from disk when the skill is triggered. Resources and scripts load, or run, as needed.

Press enter or click to view image in full size

A leaderboard ranks level 1. The exposure lives in level 3.

That last part is the one to notice. The metadata is a description. The instructions are prose. The scripts are code, and the agent runs them with whatever permissions your session has.

## Popularity is not provenance

An install count measures how many people clicked a button. It does not measure what the skill does, who reviewed it, or whether it changed after they installed it.

Anthropic’s own guidance is blunt about this. Skills, it says, “give Claude new capabilities through instructions and code, which also means a malicious Skill can direct Claude to call tools or run code in ways that don’t match the Skill’s stated purpose”. Use skills only from sources you trust, it continues, and if you must use one from an unknown source, “thoroughly audit it before use”, looking for unexpected network calls, file access, or operations that do not match the stated purpose.

Read that next to a leaderboard and the gap is obvious. The directory optimizes for discovery. The security model requires audit. Nothing in an install count tells you which of those two jobs you have done.

There is a second problem the count cannot see: the skill can change after you install it. A prompt you saved is frozen. A directory you cloned is a moving target unless you pin it.

## Four questions before the install

The questions are the same ones you would ask of any dependency, which is the point.

1\. **What does it own?** One workflow, one decision, or a pile of unrelated procedures? A skill that does three things will be triggered for the wrong one.

2\. **What can it touch?** Files, shell, network, credentials. Read the scripts, not the description.

3\. **What version is it?** A commit hash or a tag. “Latest” is not a version.

4\. **How will you verify it later?** If you cannot diff the update, you cannot trust the copy that is running.

None of these require a security team. They require ten minutes and the willingness to read a directory you are about to hand to an agent.

## What pinning looks like

The discipline is borrowed wholesale from package management, because the shape of the problem is identical.

- **Read** `**SKILL.md**` **and every script.** Not the README. The files the agent will read.
- • **Pin a commit.** Clone at a hash, not at the default branch, and record the hash next to the skill.
- • **Scope the tools.** Claude Code lets you pre-approve tools for a skill and control whether the model may invoke it on its own. A skill that needs `git` does not need your entire shell.
- • **Sandbox the session.** Run untrusted skills where the blast radius is small, the same way you would run an unfamiliar package.
- • **Re-read on update.** A diff is the only thing that tells you whether the capability you approved is still the capability you have.
- The output is a short file in your repository: skill, source, commit, tools, why. It is the same artefact you would want for any dependency, and it takes less time than the incident it prevents.

## What this does not solve

A skill can be perfectly safe and still be bad at its job. A well-audited script that deploys the wrong thing is a bad dependency, not a compromised one. The audit answers “what can it do to me”, not “is this the right way to do it”.

A skill is also not a sandbox. The permission model is the sandbox, and a skill inherits whatever you gave the session. If the session can read your home directory and reach the network, so can the script inside the skill.

And an audit decays. The version you read is not the version that runs next month unless something pins it.

## The lockfile is missing

Every other part of this stack has a lockfile: languages have lockfiles, containers have digests, CI has pinned actions. Skills currently have a leaderboard and a good intention.

That is fine for a skill that formats a table. It is not fine for one that runs a deploy script with your credentials, and the difference is not visible from the install count.

Prompts are text you can read in the chat. Skills are directories your agent reads from disk and executes. The install button is a dependency decision, and dependency decisions get pinned, scoped, and reviewed. The ecosystem will get there. Until it does, the lockfile is you.

## Sources

- Anthropic, _Agent Skills_ overview. Structure of `SKILL.md`, the three loading levels, and the security considerations quoted above.
- Anthropic, _Extend Claude with skills_ (Claude Code docs). Personal and project skill directories, supporting scripts, the Agent Skills open standard, and tool pre-approval for skills.
- _skills.sh_, the Agent Skills directory. Install-count leaderboard and the finder skill used as the entry point.
- `vercel-labs/skills` on GitHub. The finder skill's description: search the leaderboard, check install counts and author, install the one you pick.
