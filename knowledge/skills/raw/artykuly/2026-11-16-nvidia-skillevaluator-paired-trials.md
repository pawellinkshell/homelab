1.  [What it is](https://medium.com/?source=post_page-----2fc6d9f10226------------------------------------------#1340 "What it is")
2.  [How it works: three tiers, three questions](https://medium.com/?source=post_page-----2fc6d9f10226------------------------------------------#6cf9 "How it works: three tiers, three questions")
    1.  [The paired trial is the core](https://medium.com/?source=post_page-----2fc6d9f10226------------------------------------------#e941 "The paired trial is the core")
3.  [Where it sits among scan-only gates](https://medium.com/?source=post_page-----2fc6d9f10226------------------------------------------#3e53 "Where it sits among scan-only gates")
4.  [Static scores and live lift measure different things](https://medium.com/?source=post_page-----2fc6d9f10226------------------------------------------#8f71 "Static scores and live lift measure different things")
5.  [What the results show](https://medium.com/?source=post_page-----2fc6d9f10226------------------------------------------#bb79 "What the results show")
6.  [Try it](https://medium.com/?source=post_page-----2fc6d9f10226------------------------------------------#eb1f "Try it")
7.  [Limitations and open questions](https://medium.com/?source=post_page-----2fc6d9f10226------------------------------------------#451b "Limitations and open questions")
8.  [Why it matters](https://medium.com/?source=post_page-----2fc6d9f10226------------------------------------------#c28d "Why it matters")
9.  [Links](https://medium.com/?source=post_page-----2fc6d9f10226------------------------------------------#e8ff "Links")


Nov 16, 2026


Press enter or click to view image in full size

_Header image of NVIDIA’s technical blog post on SkillEvaluator. Credit: NVIDIA Technical Blog. (_[_source_](https://developer.nvidia.com/blog/evaluating-ai-agent-skill-performance-with-nvidia-skillevaluator/)_)_

Most agent skills ship with a description and a hope. NVIDIA’s SkillEvaluator replaces the hope with a measurement: run the same task with and without the skill, and report the difference.

That matters now because skill libraries are piling up (stitch-skills, ffmpeg-skill and claude-trading-skills are trending alongside it), and there is no standard way to test what you install. The repo gained 953 GitHub stars today and has 2,426 in total, with 308 forks and an Apache-2.0 license. NVIDIA published a benchmark of 300+ verified skills on Aug 19, 2026, and the paper (arXiv 2608.20614) followed on Aug 20.

My read is that the useful idea is not any single check. It is the argument that a skill is code that changes agent behaviour, so it deserves tests that observe the behaviour.

## What it is

SkillEvaluator is an open-source, multi-tier framework for evaluating agent skills. Skills are folders of instructions and supporting files, defined by the Agent Skills specification. The tool is part of the NVIDIA Verified Skills pipeline, where “verified” means the skill passed the measurement.

It splits testing into three independent tiers. Each answers a different question and can run on its own.

Press enter or click to view image in full size

_The three tiers in order: validation, deduplication, live evaluation, then reports. Credit: NVIDIA SkillEvaluator docs. (_[_source_](https://github.com/NVIDIA/SkillEvaluator/blob/main/docs/assets/three-tier-overview.svg)_)_

## How it works: three tiers, three questions

**Tier 1, safety and structure.** Static checks cover schema and frontmatter validation, quality scoring, security scanning for prompt injection and data exfiltration, secret and PII detection, license checks and script linting. It fetches pinned, verified releases of SkillSpector (NVIDIA’s skill security scanner) and Gitleaks when they are missing. Semgrep is optional.

**Tier 2, distinctiveness.** Embedding similarity finds duplicated guidance inside one skill and overlapping coverage across a catalog. With many skills competing for one agent, overlap is a real cost.

**Tier 3, live evaluation.** An agent runs generated tasks in an isolated sandbox, once with the skill and once without. SkillEvaluator uses Harbor, an open-source agent evaluation framework, and handles the setup so you do not configure it directly.

Press enter or click to view image in full size

_How the tiers and their gates fit together. By default Tier 1 gates validate, Tier 2 gates unless you opt out, and Tier 3 gates only on request. Diagram: made for this article from the SkillEvaluator README. (_[_source_](https://github.com/NVIDIA/SkillEvaluator)_)_

### The paired trial is the core

For each eval case, the agent harness runs twice. Each run gets its own sandbox with the same prompt, model, task inputs and grading criteria. In NVIDIA’s words: “Within each harness, the only experimental variable is whether the skill is installed.”

The difference between the two scores is Skill Lift, in points.

Press enter or click to view image in full size

_How a skill flows into an agent run, which is the behaviour Tier 3 measures. Credit: NVIDIA SkillEvaluator docs. (_[_source_](https://github.com/NVIDIA/SkillEvaluator/blob/main/docs/assets/agent-skill-flow.svg)_)_

Press enter or click to view image in full size

_The only variable inside a harness is whether the skill is installed, and Skill Lift is the score gap. Diagram: made for this article from the NVIDIA Technical Blog. (_[_source_](https://developer.nvidia.com/blog/evaluating-ai-agent-skill-performance-with-nvidia-skillevaluator/)_)_

Eval sets come from `create-eval-dataset ./my-skill --full`, which produces explicit, implicit, contextual and negative cases. The negative cases matter: a skill that loads when it is not relevant can hurt the agent.

## Where it sits among scan-only gates

The paper’s complaint about current practice is specific. Existing gates scan skills for structure, style and security, but they do not answer whether the package helps a live agent finish tasks under the same model, sandbox and grading policy. Its abstract puts the principle this way: “reusable skills, tools, and workflow packages must be reviewed with evidence rather than prose.”

The paper calls the methodology ACES (Agentic Continuous Evaluation of Skills). It normalizes trajectories into the Agent Trajectory Interchange Format (ATIF) and grades six default runtime metrics. SkillEvaluator is its open-source implementation.

Press enter or click to view image in full size

_Evaluation results surfaced in repository CI, where a skill is reviewed before it merges. Credit: NVIDIA SkillEvaluator docs. (_[_source_](https://github.com/NVIDIA/SkillEvaluator/blob/main/docs/assets/repository-ci-results-example.png)_)_

The tool plugs into the places where skills are discovered, installed and merged. `skillevaluator ci init` opens a setup PR on GitHub (GitLab is also supported). OpenClaw is piloting it on ClawHub with an Evals tab. Nous Research tested it in Hermes Agent with a SkillSpector scan in the install flow, covered by 29 passing tests at about 1.4 to 1.5 seconds per skill scan.

## Static scores and live lift measure different things

The paper reports that scan-only gates surface useful authoring issues but measure complementary facets: structural and LLM-judge scores correlate at Spearman rho = 0.14. A skill can look clean and still not help.

Press enter or click to view image in full size

_The paper’s card on Hugging Face, Evaluating Skills, Not Just Agents. Credit: Hugging Face Papers. (_[_source_](https://huggingface.co/papers/2608.20614)_)_

On the live side, across 947 scored paired cases from 58 of 64 production skills and four primary harnesses, the paper reports a mean composite Skill Lift of 0.2134 (95% paired-case CI \[0.1967, 0.2301\]). Composite lift is positive in 72.8% of paired cases. That also means about a quarter of paired cases did not improve. This is a 0 to 1 scale on a different dataset, so do not mix it with the blog’s point scores below.

## What the results show

The blog’s benchmark covers more than 300 verified skills across over 30 NVIDIA products, on two harnesses (Claude Code and Codex), using an August 12, 2026 snapshot. Without a skill, baselines for Correctness, Discoverability, Effectiveness and Efficiency sat between 39 and 46 out of 100. Security started at 97.

Press enter or click to view image in full size

_Without-skill baseline: the benchmark card before the skill is applied. Credit: NVIDIA SkillEvaluator docs. (_[_source_](https://github.com/NVIDIA/SkillEvaluator/blob/main/docs/assets/benchmark-card-before.png)_)_

Press enter or click to view image in full size

_With-skill results: compare this card with the baseline to read the lift. Credit: NVIDIA SkillEvaluator docs. (_[_source_](https://github.com/NVIDIA/SkillEvaluator/blob/main/docs/assets/benchmark-card-after.png)_)_

With the skill installed, Correctness rose from 46 to 87 (+41), Discoverability from 42 to 82 (+40), Effectiveness from 39 to 78 (+39) and Efficiency from 43 to 78 (+35). Security moved from 97 to 98 (+1). Average lift is +31 across all dimensions and +39 excluding Security.

Press enter or click to view image in full size

_Four of five dimensions gain 35 to 41 points with a skill, while Security starts at 97 and barely moves. Diagram: made for this article from the NVIDIA Technical Blog (Table 2, Aug 12, 2026 snapshot). (_[_source_](https://developer.nvidia.com/blog/evaluating-ai-agent-skill-performance-with-nvidia-skillevaluator/)_)_

Two details sharpen the reading. First, the harness matters less than the domain. Claude Code averages +34 versus +29 for Codex across all dimensions (+42 versus +36 excluding Security), about 5 points. Per-product Skill Lift ranges from roughly +2 to +46. In the authors’ words: “Skill Lift varies far more across products than across harnesses.”

Second, better answers can cost more. In single-attempt examples, `jetson-optimize-memory` cut tokens from 617,306 to 142,540 (76.9%), while `cuopt-install` increased tokens by 120.3%. SkillEvaluator tracks tokens separately from Efficiency for exactly this reason.

## Try it

The first step needs no API key, scanner, GPU or Docker. Install the CLI and run the Tier 1 checks on your own skill:

pip install skillevaluator

skillevaluator validate \\  
 ./my-skill --tiers 1

To see a score before touching your own skill, run the bundled `text-analyzer` example. The README reports 88.8/100 (B), exit code 0, with a passing threshold that defaults to 70:

uv run --python 3.13 skillevaluator quality-check \\  
 src/skillevaluator/tier3/reference_skills/text-analyzer \\  
 -r cli -r json -o reports/first-quality

Publication evidence stays INCOMPLETE at this stage, because security needs scanners and agent impact needs live evaluation. For the live comparison, generate an eval set, review it, then run both arms in Docker sandboxes:

skillevaluator create-eval-dataset ./my-skill --full

skillevaluator tier3 evaluate ./my-skill \\  
 --agents codex \\  
 --env-mode docker

To gate merges, `skillevaluator ci init` opens a setup PR in your GitHub repository. Tier 1 gates `validate`, Tier 2 gates unless `--no-block-on-dedup` is set, and Tier 3 gates only with `--block-on-agent-eval`.

## Limitations and open questions

- **Thin repetition.** 85% of skills ran one attempt and 15% ran two. The blog reports no confidence intervals, so individual skill scores are noisy.
- **Discoverability and Efficiency are not unaided behaviour.** They are scored against the skill itself, and baselines of 42 and 43 exist because agents earn partial credit.
- **Points, not probabilities.** Skill Lift is in points rather than percent change, and the scores are not pass-probability estimates.
- **Narrow headline data.** The benchmark covers NVIDIA’s own verified skills on two harnesses. It is unclear how it transfers to community skills or other domains.
- **Setup and cost.** Tier 3 needs provider access, a supported agent and a sandbox, and usage can incur charges. A scanner that cannot run leaves the result INCOMPLETE and exits nonzero.
- **Generated evals need review.** Autopilot reuses existing sources or creates one skill-grounded case with limited coverage, and templates omit unauthored negatives.
- **Experimental support.** Community-supported, best-effort, no SLA.

Open questions: how stable is Skill Lift across repeated runs and model versions? Does a skill that scores well alone still help when many skills compete in one environment? How much do synthetic eval sets over- or understate real benefit? And how should a team weigh a correctness gain against a 120.3% token increase?

## Why it matters

Skills are becoming a distribution channel for agent behaviour, and today they are installed on trust. A cheap static check plus a paired live trial gives a reader something better than a README: a number tied to a task, a model and a grader. The Tier 1 score is one signal, and the paper’s rho = 0.14 is a good reason not to over-read it.

What to watch next is whether skill hubs such as ClawHub and Hermes Hub adopt paired-run results as a shared standard, and whether lift holds up with more attempts per skill. If you build or install skills, run Tier 1 first, then compare with and without the skill on your own agent, tracking Skill Lift, tokens and time instead of trusting the description.

## Links

- [NVIDIA/SkillEvaluator on GitHub](https://github.com/NVIDIA/SkillEvaluator)
- [NVIDIA Technical Blog: Evaluating AI Agent Skill Performance with NVIDIA SkillEvaluator](https://developer.nvidia.com/blog/evaluating-ai-agent-skill-performance-with-nvidia-skillevaluator/)
- [Paper: Evaluating Skills, Not Just Agents (arXiv 2608.20614)](https://arxiv.org/abs/2608.20614)
- [Documentation](https://docs.nvidia.com/skills/skillevaluator/)
- [Paper page on Hugging Face](https://huggingface.co/papers/2608.20614)

_You can also read this story as_ [_the long read on Substack_](https://sajjadpakdamansavoji.substack.com/p/nvidia-skillevaluator-tests-agent)_,_ [_the Hugging Face post_](https://huggingface.co/posts/savoji/267595412442369) _and_ [_the thread on X_](https://x.com/saavoji/status/2122378973871321378)_._

_Every version of this story, and every other story, is listed at_ [_sajjadpsavoji.github.io/blog_](https://sajjadpsavoji.github.io/blog#nvidia-skillevaluator)_._
