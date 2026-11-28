1.  [Part-01: Introduction](https://medium.com/?source=post_page-----66201fd6b3e3------------------------------------------#dbd7 "Part-01: Introduction")
    1.  [A) Base Knowledge](https://medium.com/?source=post_page-----66201fd6b3e3------------------------------------------#4380 "A) Base Knowledge")
    2.  [B) Repetitive Knowledge: Skills](https://medium.com/?source=post_page-----66201fd6b3e3------------------------------------------#5c3d "B) Repetitive Knowledge: Skills")
2.  [Part-02: Instructions on Writing Good Skill Files](https://medium.com/?source=post_page-----66201fd6b3e3------------------------------------------#43d1 "Part-02: Instructions on Writing Good Skill Files")
    1.  [A) Skill Folder Organization](https://medium.com/?source=post_page-----66201fd6b3e3------------------------------------------#6c76 "A) Skill Folder Organization")
    2.  [B) skill.md: Name & Description of the File](https://medium.com/?source=post_page-----66201fd6b3e3------------------------------------------#fabd "B) skill.md: Name & Description of the File")
    3.  [C) skill.md: Body of the File](https://medium.com/?source=post_page-----66201fd6b3e3------------------------------------------#08f5 "C) skill.md: Body of the File")
    4.  [D) skill.md: /references for Practical Examples](https://medium.com/?source=post_page-----66201fd6b3e3------------------------------------------#ec73 "D) skill.md: /references for Practical Examples")
    5.  [E) skill.md: /scripts.md for Deterministic Calculations](https://medium.com/?source=post_page-----66201fd6b3e3------------------------------------------#5255 "E) skill.md: /scripts.md for Deterministic Calculations")
    6.  [F) skill.md: /assets for Static Assets](https://medium.com/?source=post_page-----66201fd6b3e3------------------------------------------#db87 "F) skill.md: /assets for Static Assets")


# AI Agents (06): Agent Skills

## Best Practices on Writing Skills.md Files Securely, Saving Tokens & Context Space


Sep 21, 2026


_If this is the first story you have come across in this series, don’t miss out on the entire_ [_AI Agents series_](https://medium.com/@0s.and.1s/list/agentic-ai-669a20b6e38b) _— explaining in great detail the core of AI agents, their communication protocols, famous frameworks, agent scaling and monitoring — and a lot more. We have a great multi-part_ [_Generative AI_](https://medium.com/@0s.and.1s/list/generative-ai-7dd225e7a00e) _series as well; don’t forget to checkout that too!_

_If you like my work and want to support it, buy me a drink on_ [_Ethereum_](https://etherscan.io/address/0x20567B382B9904388e2d42BB6b5594D2Ae23d3FF) _or_ [_Bitcoin_](https://www.blockchain.com/explorer/addresses/btc/bc1qqn7snzpxj3u6ydmlc2q0g54x9wlsysxvwdfzdj) _blockchain. All my 100+ articles on Medium are completely free and open for all._

## Part-01: Introduction

### A) Base Knowledge

LLMs have lots of base knowledge. On top of that, lots of facts can be added to _augment_ the base knowledge of the LLM. Techniques like chunked RAG or chunk-less RAG exist solely for this purpose.

### B) Repetitive Knowledge: Skills

But what if we want the LLM to use all its base knowledge and organizational augments facts to do something for us exactly the way we want the process to be followed step-by-step? That’s where agentic skills come into play. The goal here is to make the LLM uniquely capture the core of our processes and reproduce them every time exactly like that.

> A skill makes an LLM automate a repetitive task the exact same way — no matter how many times the LLM goes over it.

Skills are added as an `MD` file in the system. Skills files can be very long, which means they occupy big chunks in the context windows of the LLMs. Hence, skill files must be organized properly for us to successfully be able to get the repetitive job done, while not wasting any tokens and context window space of the LLM. Skills are therefore to be written is a specific format, optimized for efficiency and speed.

Press enter or click to view image in full size

LLM Skills — 0s & 1s — AI Image by the Author

This article will focus on the steps which must be kept in mind when making _skill.md_ files.

## Part-02: Instructions on Writing Good Skill Files

Keeping these instructions in mind is super helpful for writing good MD files which reduce latency, reduce token consumption, and, above all, are easier to maintain.

### A) Skill Folder Organization

Add a skill folder that houses all the skills. A single skill should be a sub-folder, containing its own:

- `skill.md` file
- `/references` folder
- `/scripts` folder

This organisation of data helps maintain the codebase properly.

### B) skill.md: Name & Description of the File

The MD file should have name and description of the skill at the top, so that the agent loads only that introductory tokens into the context window, and the LLM quickly realizes if this is the relevant document or not. The whole document should not be loaded from the get-go, thereby saving space in the context window. The name and the description therefore become triggers for reading the doc. body or skipping it.

### C) skill.md: Body of the File

Then, the body of the `skill.md` file should be effectively written as separate from the name and description of the skill file. This way, the context window doesn’t get filled up with the body of the skill file from the get-go.

### D) skill.md: /references for Practical Examples

If you specifically need to show to the LLM how to execute a certain part of the skill file, add your own example (template of the invoice, for example) in a `/references` sub-folder. This way the LLM will know to read that section if it is relevant for this task, thereby saving lots of space in the context window by not loading unnecessary refs.

### E) skill.md: /scripts.md for Deterministic Calculations

The scripts can also take up the LLM’s context. So, just like refs they should be added in the a sub-folder, called `/scripts`_,_ and a pointer to them should be saved in the main MD file. If something needs to be highly deterministic, rather than asking the LLM to execute it, we should ask the LLM to run that script / code in its sandbox so that the problem of non-determinism in that calculation goes away.

- **Take Caution:** Before running ANY code, check with the LLM if it is OK to run it for security reasons.
- **Sandbox All Code Executions:** If yes, run it inside a sandbox and clear the sandbox once the code has run successfully.

### F) skill.md: /assets for Static Assets

Finally, the assets, like images, should not be thrown in the main .md file; they should also be separeated, so that the LLM can look at them when and if a given asset needs to be looked at. All the assets should be added in a `/asset` sub-folder.

Press enter or click to view image in full size

Writing Good skill.md Files — 0s & 1s — CGvDDG

Your skills folder should look something like this:

skill-name/  
├── skill.md # Required: name + description (metadata) + instructions (segregated body)  
├── scripts/ # Optional: executable code  
├── references/ # Optional: more documentation  
├── assets/ # Optional: templates, resources  
└── ...... # Any additional files or directories

The above excerpt has been taken from [_agentskills.io_](https://agentskills.io)_._

**NOTE:** It’s not the LLM asking an agent to hand it the `skill.md` file. The agent runtime (Claude Code, Codex CLI, etc.) pre-loads only the name + description of every skill into the system prompt. When the model judges a skill is relevant, it asks the agent to read the full `SKILL.md` from the filesystem (e.g., via a Read/bash tool call) — that content is what then enters the context window. The file lives on disk, not pre-loaded in the window.

_If you like my work and want to support it, buy me a drink on_ [_Ethereum_](https://etherscan.io/address/0x20567B382B9904388e2d42BB6b5594D2Ae23d3FF) _or_ [_Bitcoin_](https://www.blockchain.com/explorer/addresses/btc/bc1qqn7snzpxj3u6ydmlc2q0g54x9wlsysxvwdfzdj) _blockchain. All my 100+ articles on Medium are completely free and open for all._

_Until Next Time,  
0s & 1s_