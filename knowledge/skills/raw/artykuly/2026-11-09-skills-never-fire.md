1.  [The skill can be good and still get passed over](https://medium.com/?source=post_page-----7de4bad6f136------------------------------------------#d1c1 "The skill can be good and still get passed over")
2.  [Rewrite the description around the moment you need it](https://medium.com/?source=post_page-----7de4bad6f136------------------------------------------#9989 "Rewrite the description around the moment you need it")
3.  [Give the skill four prompts, including one it should ignore](https://medium.com/?source=post_page-----7de4bad6f136------------------------------------------#f0bd "Give the skill four prompts, including one it should ignore")
4.  [Read the failure before you rewrite anything else](https://medium.com/?source=post_page-----7de4bad6f136------------------------------------------#5095 "Read the failure before you rewrite anything else")
5.  [Try it on the prompt you already typed](https://medium.com/?source=post_page-----7de4bad6f136------------------------------------------#d949 "Try it on the prompt you already typed")


Nov 9, 2026


_I have eighteen skills installed. Last week I used three, and I typed the name of all three myself._

Press enter or click to view image in full size

![](https://miro.medium.com/v2/resize:fit:700/1*uXWCZ4qu-Ty1enhsy3n01A.png)

You ask Claude Code why the build went red. It reads the code, offers three plausible explanations, and tells you to rerun CI. So you try again, this time with the name of the skill you installed for failed builds. Now it starts with the job log, finds the first useful error, and shows you the line that matters.

The two requests ask for the same work. Only one tells the assistant which workflow to use.

That gap is worth debugging. If a skill works when you name it, you have evidence that you can call it. To find out whether Claude Code or Codex would pick it on its own, you need to ask the way you did the first time, when the build was red and the name of a Markdown file was the last thing on your mind.

## The skill can be good and still get passed over

A skill usually lives in a folder with a `SKILL.md` file. Its front matter gives it a name and description. Its body holds the instructions, such as which logs to read first, what evidence to quote, and what to do when the logs are missing.

For ordinary automatic selection, Claude Code and Codex start with skill metadata. The full instructions come into play when the skill is selected. A paragraph explaining exactly how to diagnose a failed GitHub Actions job can sit in the body while the description visible to the model says only “Helps with engineering workflows.” [Claude Code skills documentation](https://code.claude.com/docs/en/skills#control-who-invokes-a-skill) · [OpenAI’s skills documentation](https://learn.chatgpt.com/docs/build-skills)

Think about what happens when the prompt is “CI went red after I bumped Kotlin.” The agent can try to solve that on its own. It might also see a test-debugging skill, a Gradle skill, and a catch-all code review skill. A description that mentions **diagnosing a failed GitHub Actions job from its logs** gives it a reason to choose a particular workflow. “Engineering workflows” gives it a category.

## Rewrite the description around the moment you need it

Take a skill called `triage-ci-failure`. Here’s a description that would be easy to write and hard to route.

name: triage-ci-failure  
description: Helps with CI/CD, builds, testing, debugging, and engineering workflows.

The practical question is what has to happen for you to want this skill. A workflow went red, you have a run or a log, and you want to know where the failure starts. Put that in the description.

\---  
name: triage-ci-failure  
description: \>-  
 Diagnose a failed GitHub Actions run from its job logs. Use when the user  
 asks why a workflow went red or shares a failed job log for diagnosis.  
 Requests to create or edit workflow YAML belong outside this skill.  
\---

1. Identify the failed job and step. If the logs are unavailable,  
   ask for the failed step's log excerpt.
2. Find the earliest error that explains the failure and quote the relevant  
   lines. If the cause is unclear, label the leading explanation as a hypothesis.
3. Return the failed step, the evidence, and one concrete next check.  
   Keep the task read-only.

For a local repo, the example can live at `.claude/skills/triage-ci-failure/SKILL.md` in Claude Code or `.agents/skills/triage-ci-failure/SKILL.md` in Codex. The scope is deliberately narrow. Someone asking to add a Gradle cache to a workflow might use all the same nouns. The difference is what they want done. [Claude Code skill locations](https://code.claude.com/docs/en/skills#choose-where-skills-load) · [Codex skill locations](https://learn.chatgpt.com/docs/build-skills)

## Give the skill four prompts, including one it should ignore

Start each prompt in a fresh session in the same repo. Keep the model and settings fixed. If you’re comparing two descriptions, change the description alone and run the same prompts again. For the log-based prompts, paste the same failed-job excerpt every time.

Press enter or click to view image in full size

![](https://miro.medium.com/v2/resize:fit:700/1*gPqiWISd9ab70Z4IhV2sVw.png)

Here’s a synthetic log you can use if you don’t have a failed run handy.

Job: Android CI / Step: Compile debug Kotlin  
\> Task :app:compileDebugKotlin FAILED  
e: app/src/main/java/example/HomeViewModel.kt:42:17 Unresolved reference: refreshFeed  
Error: Process completed with exit code 1.

The expected evidence is the unresolved reference at line 42. The exit code tells you the step failed. A concrete next check would be to open that line and verify whether `refreshFeed` is in scope.

Score two things separately. **Did the assistant select the skill?** Look for an invocation or a read of its instructions in the trace, depending on the tool. **Did it follow the workflow?** Check whether it identified the failed step, quoted evidence that exists in the log, and gave a next check that follows from that evidence.

A polished diagnosis can happen without the skill. An invocation can also produce a bad diagnosis. Those failures call for different edits. If the trace is unavailable, mark selection as unknown and score the output on its own. A few runs per prompt can reveal whether a promising result holds up across sessions. [OpenAI’s skill evaluation guide](https://developers.openai.com/blog/eval-skills) · [Claude Code skill troubleshooting](https://code.claude.com/docs/en/skills#skill-not-triggering)

## Read the failure before you rewrite anything else

Press enter or click to view image in full size

![](https://miro.medium.com/v2/resize:fit:700/1*TOH8OlUMHC0w6ee_bct72g.png)

One detail is easy to miss. Claude Code’s `disable-model-invocation: true` goes in the `SKILL.md` front matter. Codex’s `policy.allow_implicit_invocation: false` goes in `agents/openai.yaml` inside the skill folder. Both keep automatic selection off while allowing direct invocation under the normal settings. For a workflow you deliberately start by hand, like a deployment, that’s a sensible test expectation. Claude Code also documents a subtler case. Malformed YAML can leave a slash command callable while stripping the metadata Claude needs to match it. [Claude Code invocation and troubleshooting](https://code.claude.com/docs/en/skills#control-who-invokes-a-skill) · [Codex invocation policy](https://learn.chatgpt.com/docs/build-skills#optional-metadata)

## Try it on the prompt you already typed

Pick the skill you keep remembering one turn too late. Find the original request from the last time you had to call it by name. Paste that request into a fresh session, exactly as you wrote it. Then try the closest request where the skill would get in the way.

For the CI skill, that means the question you type when the build breaks and the question you type when you want to change the workflow. If the assistant can tell those two apart, you can get back to thinking about the build.