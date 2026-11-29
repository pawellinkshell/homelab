1.  [What a skill has to improve](https://medium.com/?source=post_page-----544581564597------------------------------------------#e7a1 "What a skill has to improve")
2.  [Why I measure the load separately](https://medium.com/?source=post_page-----544581564597------------------------------------------#33c0 "Why I measure the load separately")
3.  [The three checks I use](https://medium.com/?source=post_page-----544581564597------------------------------------------#eb58 "The three checks I use")
    1.  [1\. I read the file before I start an agent](https://medium.com/?source=post_page-----544581564597------------------------------------------#b5f9 "1. I read the file before I start an agent")
    2.  [2\. I watch whether it loads](https://medium.com/?source=post_page-----544581564597------------------------------------------#7f32 "2. I watch whether it loads")
    3.  [3\. I compare the same task with and without it](https://medium.com/?source=post_page-----544581564597------------------------------------------#aae9 "3. I compare the same task with and without it")
4.  [The record I want beside the file](https://medium.com/?source=post_page-----544581564597------------------------------------------#5dd3 "The record I want beside the file")
5.  [Where this stops](https://medium.com/?source=post_page-----544581564597------------------------------------------#6a65 "Where this stops")
6.  [Top References](https://medium.com/?source=post_page-----544581564597------------------------------------------#f71e "Top References")



2 days ago


_Read the file. Watch when it loads. Compare quality, time, and tokens — with and without the skill._

**If you are not a member and would like to read this story,** [**click here**](https://santosh-shinde.medium.com/how-i-measure-the-quality-of-an-agent-skill-544581564597?sk=b77cb95cade86ed1fb1a60f88039101f)**.**

Press enter or click to view image in full size

> A finished `SKILL.md` is not a result.

The file can meet the spec and stay closed. It can open on the wrong task. It can add steps the agent already knows, or push it toward a worse result.

Before I keep one, I want three checks: read the file, watch whether it loads, and compare the same task with and without it. The papers give me reasons to run those checks. They do not fill the result table for my skill.

The example below shows how I would test a skill. The record linked later is blank. It does not report a completed evaluation.

## What a skill has to improve

I want to know what changes when the skill is available. Does the agent pass a check it otherwise fails? Does it reach the same required result with less time or fewer tokens? Those are claims I can test.

[SkillsBench](https://arxiv.org/html/2602.12670v4) compares the same tasks with and without curated skills. Across 87 tasks and 18 model-harness setups, the average task pass rate rises from 33.9% to 50.5%.

Press enter or click to view image in full size

Published task pass rates from SkillsBench. The gain is in percentage points.

[SWE-Skills-Bench](https://arxiv.org/html/2603.15401v2) tests 98 public software skills, each on ten repository-specific requirements under four setups. Its average share of executable checks passed moves from 76.59% to 76.93%. Ninety-two skills have no statistically detectable effect.

Press enter or click to view image in full size

Published mean share of checks passed per requirement. The 76–78% zoom shows the same two values on a narrower scale.

The graphs measure different things. Their task selection and skill invocation also differ. SkillsBench filters for tasks that reveal a difference and leaves discovery to the agent. SWE-Skills-Bench builds requirements around a skill and invokes it explicitly. The gap between their averages cannot tell me why a particular skill helps.

Even within SkillsBench, 13 tasks get worse. An average gain is not a reason to keep every skill.

That is why I need my own checks. First, is the file valid and its procedure usable? Then, does it load on the right task? Finally, does the result justify the cost?

## Why I measure the load separately

> _The body of the skill is invisible until the agent has already decided to use it._

The [Agent Skills specification](https://agentskills.io/specification) describes progressive loading. First come the `name` and `description`. The full `SKILL.md` loads when the skill is activated. Scripts and references are used when needed. A heading in the body that says "When to use" cannot cause that first load. The agent has not read it yet.

A skill that reads well to me can still sit closed. It can also open on the wrong job because the description is wide and the near miss shares a few words. A review of the markdown will not show either failure.

Agents may skip a skill for a simple task they can handle with ordinary tools. A miss on “read this PDF” does not, by itself, prove the description is bad. The useful question is whether this task needs a procedure, a format, or a rule the agent would otherwise miss.

Press enter or click to view image in full size

A valid file can still open on the wrong task. File review and discovery testing answer different questions.

## The three checks I use

My rule has three parts.

1.  The file is valid, and its procedure has a boundary: when to use it, when to stop, and what to do when the heavy path is the wrong path.
2.  The agent loads it on the tasks it is for and leaves it closed on near misses, against a target written down before testing.
3.  The paired runs support the claim I wrote down: better results at a cost I accept, or the same required quality with less time or fewer tokens.

I keep those checks separate. A valid file does not compensate for loading on the wrong task. Fewer tokens do not compensate for a broken requirement.

A blank cell is not a pass. Length is not a grade. A pile of neighboring skills is not a grade.

Press enter or click to view image in full size

Read, watch, compare. The keep decision needs evidence from all three.

I will use a skill for creating a new demo app as the example. It starts from the repository’s approved starter. It should leave existing apps alone. The paths and checks below are a test design, not measured results.

### 1\. I read the file before I start an agent

Press enter or click to view image in full size

The reading pass checks that the file can be selected and that its steps can do what the description promises.

This pass needs no model. The spec requires a name of 1 to 64 characters, using lowercase letters, numbers, and hyphens. It must match the folder, with no leading, trailing, or doubled hyphen. The description must be non-empty and no longer than 1024 characters.

Those are format rules. “Helps with PDFs” can fit the limit and still tell the agent very little. The description needs to name the work and when the skill applies. The body then has to deliver it. A description that promises a chart, followed by steps that never draw one, fails my reading check.

For the demo skill, I want the boundary in both places. The description says it creates a new app from the approved starter. The body checks the target folder before scaffolding. If an app already exists there, the skill stops scaffolding and reports the conflict. A request to change an existing app follows the repository’s ordinary workflow.

The steps need concrete commands, paths, or tools. Verification uses the command documented by the repository. If that command is missing, the file says how to identify it. It does not invent a successful check.

> The [skill-smell study](https://arxiv.org/html/2607.01456v2) found authoring smells in more than 99% of 238 sampled skills.

It gives me useful reading questions: is validation missing, is a warning buried, can the agent rationalize skipping a required step? The study leaves the performance cost of individual smells unmeasured. I use the questions, not a smell count as a grade.

The spec recommends keeping the body under 500 lines and moving detail into references. That is a recommendation, not a validity rule. A longer file needs to justify the context it asks the agent to carry. [SkillEval](https://arxiv.org/html/2608.06891v2) also studies whether document properties predict usefulness. A document score can guide a reading pass. It cannot replace the load record or the paired runs.

`skills-ref validate ./skill-name` checks frontmatter and naming conventions. It does not tell me whether the skill loads or whether the output improves.

### 2\. I watch whether it loads

Press enter or click to view image in full size

The prompt does not name the skill. Test both intended loads and near misses. The reserved 40% is a validation set; fresh prompts come after revision selection.

I write the prompts before I edit the description to fit them. The [description guide](https://agentskills.io/skill-creation/optimizing-descriptions) suggests about 20 queries, split roughly evenly between tasks that should load the skill and tasks that should not. The useful negatives are near misses.

> _I need a small new demo for our release data._

That should load the demo-app skill. This should not:

> _Add a release-status page to the demo app we already have._

Both ask for a demo. Only one asks for a new app. “What is the weather?” tests very little about that boundary.

I vary the wording: formal, casual, a typo, a named domain, a need described without the skill’s vocabulary. Each prompt gets its expected label before a run.

I use roughly 60% of the prompts to edit the description and 40% to choose a revision. Both sets contain intended loads and near misses. The second set is validation, because it helps choose the draft. After that choice, I test 5 to 10 fresh prompts that have not been used for editing or selection.

Each prompt starts in a fresh session. I calculate the load rate as activations divided by valid runs. Three runs is a practical starting point. The guide suggests a 0.5 threshold: an intended-load prompt passes if the skill loads in at least two of three runs; a near miss passes if it loads in no more than one. I write that rule down before testing and report the counts for both kinds separately.

I record how I saw the load: a file read, a native skill invocation, or a log entry that confirms activation. A session that cannot start because the harness fails is incomplete. Once the agent starts, I keep the run even if the task fails. The activation record determines the discovery score; task success is scored separately. No file read yet does not prove the skill will stay closed. For a negative result, I observe the full task or a fixed decision window that I declared in advance.

> [SkillLearnBench](https://arxiv.org/html/2604.20087v1) makes the adoption problem visible in skills generated from experience: covering more of a task did not guarantee that the solving agent used the skill. A better-looking file can still sit closed.

Naming the skill bypasses this discovery check. It can still test what happens after the file opens. I record which route I tested. A skill containing the benchmark’s answer fails a different check: the result is contaminated by the test.

### 3\. I compare the same task with and without it

Press enter or click to view image in full size

This is a key for reading results, not an experiment. Keep every row. A gain and a regression both belong in the decision.

A skill that loads is not yet a skill that helps. A demo that shows only the pretty run cannot support the claim.

I start with 2 or 3 realistic tasks and write down the expected outputs. For the demo example:

> _Create a release-status demo in_ `_examples/release-status_`_. Read the release name, state, and owner from_ `_fixtures/releases.json_`_. Keep the existing app unchanged. Do not call a live service._

The task-specific names belong in the prompt. The reusable skill should not contain the fixture values or the verifier’s answer.

An exploratory pair can show me a check I missed. The [output evaluation guide](https://agentskills.io/skill-creation/evaluating-skills) uses that development loop. Before the scored comparison, I freeze the checks and run both sides again. If I change the checks later, I start a new comparison.

For this task, the checks are concrete:

- The repository’s verification command exits successfully.
- The page shows the release name, state, and owner from the fixture.
- Changing the fixture changes the displayed data. A hardcoded answer fails.
- Existing app files remain unchanged.
- The demo makes no calls to a live service.

I use scripts and browser checks where they can decide. Logs and file diffs provide evidence. Writing and design also need human review; a file can meet mechanical checks and still be hard to use. I keep that judgment separate from the checks a script can rerun.

Both sides start from the same repository snapshot, input files, model, harness, tool access, and budget. The skill’s availability is the intended difference. A fresh chat does not reset a repository. Outputs from one side must not leak into the other. Any fixture changes used during verification are reset too.

I record whether the agent actually loaded the available skill. If it did not, that pair tests availability and discovery, not the effect of following the body. It stays in the comparison. An explicitly invoked comparison can help isolate execution, but it gets that label.

For a revision, the previous file tells me whether the edit helped. I keep the no-skill condition when I need to know whether either version earns its place. Beating an old skill that makes the agent worse is a low bar.

One pair shows me a difference. Repeated pairs tell me whether it keeps happening. I begin with three pairs per task, vary which condition goes first, and keep every run. That is an initial check, not a claim of statistical significance. A small or inconsistent gain needs more evidence.

For each pair, I record the checks passed on both sides, gains, regressions, duration, and tokens. I keep the full result table. A check that passes both ways shows no gain on that check. It stays as a regression check. A check that passed without the skill and fails with it is a loss. I do not let an extra heading compensate for a broken requirement.

If both sides fail, I inspect the task, setup, and assertion. I change a check only when it was wrong. A real requirement stays failed until the output meets it.

Then I compare time and tokens, using the same token counter and timing window on both sides. I write the acceptable trade-off before the scored runs. The same required quality with less work can be a useful result. A faster run that breaks a requirement is not a win. If the client does not expose a cost number, that cell stays empty and I make no claim about it.

A drop sends me back to the procedure.

- Was it too heavy?
- Did it displace a better default?
- Did it send the agent to a tool it could not use?

I do not answer a drop by adding more prose.

## The record I want beside the file

Press enter or click to view image in full size

The record connects each claim to a run and its evidence. Empty fields stay unmeasured.

A pass count without a task, a version, and a log is hard to use again. I want to reopen the record and see what happened without reconstructing the chat.

It needs to answer five questions:

- **What did I test?** The task, input snapshot, skill version, model, and agent setup.
- **What did I decide before the run?** The success checks, expected loads, and improvement worth keeping.
- **Did the skill load?** The count for each prompt and the file read or log that proves it.
- **What changed in the output?** The gains, regressions, and checks that passed both ways, with evidence for each.
- **What did it cost?** The time and tokens on both sides, when the client exposes them.

For the demo app, a screenshot of the page is not enough. I also need the fixture check, the verification output, and the diff that shows the existing app stayed unchanged. Those are the things I would reopen when the next version stops working.

I keep the detailed rows beside those files. [The skill quality record in Over AI Engineering](https://github.com/santoshshinde2012/over-ai-engineering/blob/main/templates/skill-quality-check.md) is the blank template. The repository also keeps [the procedure for filling it](https://github.com/santoshshinde2012/over-ai-engineering/blob/main/docs/skill-quality.md). Neither contains a measured result for my skill.

The decision follows the record. Keep the skill when repeated runs support the declared benefit and required checks still pass. A completed check that fails stays failed. A missing run stays unmeasured. Mixed evidence stays inconclusive.

## Where this stops

Press enter or click to view image in full size

Published averages do not fill the record for an individual skill.

These papers do not grade the skill on my desk.

A result belongs to a task, a skill version, and an agent setup. A description may load differently on another agent. A procedure that helps one repository may interfere with another. I write that boundary beside the pass count.

The evidence can also tell me to stop. If the skill repeats what the agent already does, I need a cost or reliability benefit to justify it. If it breaks a requirement, I fix the procedure before I keep it.

I still need the file checks, the load record, and the paired runs. Until those runs exist, the record stays unmeasured.

A blank cell is not a pass.

[

## GitHub - santoshshinde2012/over-ai-engineering: The minimum repo config for coding agents: one…

### The minimum repo config for coding agents: one AGENTS.md that Cursor, Claude Code, Copilot, Codex, and Gemini CLI all…

github.com

](https://github.com/santoshshinde2012/over-ai-engineering?source=post_page-----544581564597------------------------------------------)

## Top References

1.  [SkillsBench](https://arxiv.org/html/2602.12670v4) — whether curated skills improve task completion, and how that varies by task and agent setup.
2.  [SWE-Skills-Bench](https://arxiv.org/html/2603.15401v2) — whether individual public software skills improve the share of requirement checks passed.
3.  [Agent Skills specification](https://agentskills.io/specification) — the file format and what the agent sees before it opens the body.
