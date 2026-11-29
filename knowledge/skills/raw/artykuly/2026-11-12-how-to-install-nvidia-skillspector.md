1.  [What you need before installing SkillSpector](https://medium.com/?source=post_page-----fc174b6a45e5------------------------------------------#4121 "What you need before installing SkillSpector")
2.  [Step 1: Clone the official repository](https://medium.com/?source=post_page-----fc174b6a45e5------------------------------------------#04ad "Step 1: Clone the official repository")
3.  [Step 2: Create an isolated Python environment](https://medium.com/?source=post_page-----fc174b6a45e5------------------------------------------#d08a "Step 2: Create an isolated Python environment")
4.  [Step 3: Run a static-only scan](https://medium.com/?source=post_page-----fc174b6a45e5------------------------------------------#887e "Step 3: Run a static-only scan")
5.  [Step 4: Scan a Git repository or URL](https://medium.com/?source=post_page-----fc174b6a45e5------------------------------------------#96c5 "Step 4: Scan a Git repository or URL")
6.  [Step 5: Choose an output format](https://medium.com/?source=post_page-----fc174b6a45e5------------------------------------------#b4d0 "Step 5: Choose an output format")
7.  [Step 6: Review findings before installing the skill](https://medium.com/?source=post_page-----fc174b6a45e5------------------------------------------#92f8 "Step 6: Review findings before installing the skill")
8.  [Step 7: Add optional LLM semantic analysis](https://medium.com/?source=post_page-----fc174b6a45e5------------------------------------------#63d1 "Step 7: Add optional LLM semantic analysis")
9.  [Static analysis is not the same as offline analysis](https://medium.com/?source=post_page-----fc174b6a45e5------------------------------------------#29c8 "Static analysis is not the same as offline analysis")
10.  [Step 8: Add a CI gate carefully](https://medium.com/?source=post_page-----fc174b6a45e5------------------------------------------#b1cd "Step 8: Add a CI gate carefully")
11.  [Optional: Run SkillSpector in Docker](https://medium.com/?source=post_page-----fc174b6a45e5------------------------------------------#f737 "Optional: Run SkillSpector in Docker")
12.  [Optional: Run SkillSpector as an MCP server](https://medium.com/?source=post_page-----fc174b6a45e5------------------------------------------#b1ba "Optional: Run SkillSpector as an MCP server")
13.  [Troubleshooting](https://medium.com/?source=post_page-----fc174b6a45e5------------------------------------------#1ef4 "Troubleshooting")
14.  [skillspector is not found](https://medium.com/?source=post_page-----fc174b6a45e5------------------------------------------#a1ff "skillspector is not found")
15.  [The scan reports incomplete coverage](https://medium.com/?source=post_page-----fc174b6a45e5------------------------------------------#6691 "The scan reports incomplete coverage")
16.  [The scan is slow](https://medium.com/?source=post_page-----fc174b6a45e5------------------------------------------#d97c "The scan is slow")
17.  [The LLM provider fails](https://medium.com/?source=post_page-----fc174b6a45e5------------------------------------------#2bdc "The LLM provider fails")
18.  [A finding looks wrong](https://medium.com/?source=post_page-----fc174b6a45e5------------------------------------------#01de "A finding looks wrong")
19.  [Final checklist](https://medium.com/?source=post_page-----fc174b6a45e5------------------------------------------#1f87 "Final checklist")
20.  [Sources](https://medium.com/?source=post_page-----fc174b6a45e5------------------------------------------#3d28 "Sources")


Nov 12, 2026

AI agent skills look small.

A directory might contain a `SKILL.md` file, a few scripts, some references, and a dependency list. In practice, that directory can become executable capability when an agent installs or invokes it.

That makes an AI skill closer to a software package than a harmless prompt.

It may contain instructions that influence the model, code that runs with the agent’s permissions, references that redirect the agent to other files, dependencies with vulnerabilities, or hidden content intended to exfiltrate data. The danger is not limited to a malicious author. A copied skill can be tampered with, a dependency can change, or a repository can contain instructions that the reviewer never noticed.

[NVIDIA SkillSpector](https://github.com/NVIDIA/SkillSpector) is an open-source scanner for Claude, Codex, MCP, and other AI-agent skills. It accepts local directories, single files, zip archives, Git repositories, and URLs. It performs static checks by default and can add optional LLM-based semantic analysis.

This guide installs SkillSpector in an isolated environment, runs a first scan without an LLM API key, explains the data-egress boundary, and shows how to use JSON, Markdown, and SARIF output in a review or CI workflow.

Press enter or click to view image in full size

![](https://miro.medium.com/v2/resize:fit:700/1*WXBZoHqwsjuvh02HmlddKQ.png)

_Figure 1: SkillSpector treats an agent skill as a package that needs inspection before installation._

What you need before installing SkillSpector
--------------------------------------------

The current documentation lists Python 3.12 or newer for the development installation path. You also need:

*   Git
*   `uv`, or Python’s built-in virtual-environment support
*   A skill directory, file, archive, or repository you are authorised to inspect
*   Optional LLM-provider credentials for semantic analysis

You do not need an LLM API key for the first static scan.

That is the path I recommend. It lets you validate the installation and inspect the tool’s findings before deciding whether the skill’s contents may be sent to an external model provider.

Step 1: Clone the official repository
-------------------------------------

Clone NVIDIA’s repository and enter the directory:

git clone https://github.com/NVIDIA/SkillSpector.git  
cd SkillSpector

Check the current branch and available release information before installing:

git status  
git log \-1 \--oneline

SkillSpector is actively evolving. The repository’s releases page lists version 2.12.0, which adds reporting, completeness, OpenCode, GitHub input, and CI-related improvements. For a repeatable build, record the commit or release you used.

Step 2: Create an isolated Python environment
---------------------------------------------

With `uv` installed:

uv venv .venv  
source .venv/bin/activate

On Windows PowerShell:

uv venv .venv  
.\\.venv\\Scripts\\Activate.ps1

If you do not have `uv`, use Python’s built-in tooling on macOS or Linux:

python3 -m venv .venv  
source .venv/bin/activate

Then install the project:

make install

The project’s Makefile uses `uv` when available and falls back to pip. If you plan to contribute or run the full development suite, use:

make install-dev

Confirm that the CLI is available:

skillspector \--help  
skillspector \--version

Press enter or click to view image in full size

![](https://miro.medium.com/v2/resize:fit:700/1*iVcqX0UpNPNdpWqn5qpDNQ.png)

_Figure 2: The scan is a decision point before the skill becomes part of an agent workflow._

Step 3: Run a static-only scan
------------------------------

Create or obtain a test skill directory that contains no secrets or customer data. Then run:

skillspector scan ./my\-skill/ --no\-llm

The `--no-llm` flag disables the semantic model pass. SkillSpector can still run its static analysis, including pattern checks and code-structure analysis, without an LLM provider key.

You can also scan one file:

skillspector scan ./SKILL.md \--no-llm

Or scan an archive:

skillspector scan ./my\-skill.zip --no\-llm

The scanner does not execute the skill during analysis. That is an important safety property, but it does not mean the skill is safe to install later. Static inspection is a review step, not a sandbox.

Step 4: Scan a Git repository or URL
------------------------------------

SkillSpector accepts a Git repository as an input:

skillspector scan https://github.com/example/my\-skill --no\-llm

Only scan repositories you are permitted to assess. A remote repository can change between scans, so record the commit or archive used when a result matters.

For a subdirectory or file link, check the current version’s supported URL formats. Recent releases added support for selected GitHub tree subdirectories and direct GitHub or GitLab file links, but not every arbitrary URL shape is guaranteed to work.

A useful review habit is to clone first, inspect the commit locally, and scan the local path:

git clone https://github.com/example/my\-skill.git  
cd my\-skill  
\# Record the reviewed commit  
git rev-parse HEAD  
skillspector scan . --no\-llm

Step 5: Choose an output format
-------------------------------

Terminal output is useful while learning the tool. For a review packet, write Markdown:

skillspector scan ./my-skill/ \\  
  \--no-llm \\  
  \--format markdown \\  
  \--output report.md

For automation:

skillspector scan ./my-skill/ \\  
  \--no-llm \\  
  \--format json \\  
  \--output report.json

For GitHub code scanning, IDE integrations, or other SARIF-aware systems:

skillspector scan ./my-skill/ \\  
  \--no-llm \\  
  \--format sarif \\  
  \--output report.sarif

Do not treat a JSON or SARIF file as a final approval by itself. Preserve the input commit, scanner version, configuration, and completeness information alongside the report.

Step 6: Review findings before installing the skill
---------------------------------------------------

A finding is a prompt for investigation, not always a verdict.

Review:

*   The file and line where the finding occurred
*   Whether the behaviour is code, an instruction, a dependency, or a reference
*   What permissions the eventual agent would have
*   Whether the skill downloads or executes another payload
*   Whether it accesses files or environment variables outside its stated purpose
*   Whether the dependency source and version are trustworthy
*   Whether the finding is based on complete inspection

A skill that asks an agent to read browser cookies, search SSH keys, upload files, or disable security controls should be treated as high risk even if the instruction is phrased as a helpful setup step.

Likewise, a skill that uses a shell command is not automatically malicious. The question is whether the command is necessary, transparent, bounded, and consistent with the skill’s purpose.

Step 7: Add optional LLM semantic analysis
------------------------------------------

Static checks are a good first layer. LLM analysis can help compare a skill’s stated purpose with its instructions and implementation, but it changes the data-flow boundary.

The official documentation shows provider configuration through environment variables. For an OpenAI-compatible provider:

export SKILLSPECTOR\_PROVIDER=openai  
export OPENAI\_API\_KEY="your-api-key"  
skillspector scan ./my-skill/

For Anthropic:

export SKILLSPECTOR\_PROVIDER=anthropic  
export ANTHROPIC\_API\_KEY="your-api-key"  
skillspector scan ./my-skill/

Do not put real keys in shell transcripts, screenshots, Git commits, or shared notebooks.

When LLM analysis is enabled, eligible file contents are sent to the configured provider. That may include instructions, scripts, configuration, and documentation from the skill. If the skill is proprietary or contains sensitive data, review the provider and retention model before enabling this mode.

Press enter or click to view image in full size

![](https://miro.medium.com/v2/resize:fit:700/1*0rzqOIssMnq5rlFz46h_AA.png)

_Figure 3:_ `_--no-llm_` _keeps the model-analysis pass local, while LLM-enabled mode may send eligible file contents to the configured provider._

Static analysis is not the same as offline analysis
---------------------------------------------------

There is a subtle point here.

`--no-llm` prevents the LLM semantic pass, but static analysis may still use network services such as dependency or vulnerability lookups. If you need a genuinely offline review, check the current project behaviour, network policy, local caches, and the scanner’s documentation rather than assuming that `--no-llm` means “no network.”

This distinction matters for sensitive repositories and restricted build environments.

Step 8: Add a CI gate carefully
-------------------------------

SkillSpector can produce SARIF for CI systems. A basic workflow can scan a checked-out skill and publish the report as a build artifact.

The 2.12.0 release also documents opt-in policy controls such as:

skillspector scan ./my-skill/ \\  
  \--no-llm \\  
  \--fail-on-findings \\  
  \--fail-on-incomplete \\  
  \--format sarif \\  
  \--output report.sarif

Use these controls deliberately.

A non-zero exit code should mean something your team has agreed to act on. You may want to fail on high-risk findings and incomplete inspection, while routing lower-risk or contextual findings to a review queue.

Do not mistake exit code 0 for a guarantee that the skill is safe. A complete scan with no findings is evidence about the configured checks and the reviewed input; it is not proof that the skill cannot behave badly after installation.

Optional: Run SkillSpector in Docker
------------------------------------

If you prefer not to install Python dependencies on the host, build the project’s container image from the repository:

docker build -t skillspector .

Then scan a local skill by mounting the current directory into `/scan`:

docker run \--rm \\  
  -v "$PWD:/scan" \\  
  skillspector \\  
  scan ./my-skill/ \\  
  \--no-llm \\  
  \--format json \\  
  \--output report.json

The output file is written into the mounted directory so it remains on the host after the container exits.

On Windows PowerShell, use the appropriate path syntax for your Docker installation. Avoid mounting your entire home directory when the scanner only needs one repository.

Optional: Run SkillSpector as an MCP server
-------------------------------------------

SkillSpector can also run as an MCP server so an MCP-capable agent can call the scanner as a tool. This turns the scanner from an occasional pre-install check into a possible runtime guardrail.

Install the MCP extra:

uv tool install 'skillspector\[mcp\] @ git+https://github.com/NVIDIA/skillspector.git'

Then inspect the current command help:

skillspector mcp --help

Do not connect this mode to an agent with broad permissions until you understand the tool exposure, transport, authentication, and approval behaviour of the surrounding MCP client. A scanner that can gate installation is useful, but the gate itself becomes part of the agent’s trusted toolchain.

Troubleshooting
---------------

`skillspector` is not found
---------------------------

Confirm that the virtual environment is active:

which python  
which skillspector

On Windows, use `Get-Command skillspector`. If the command is installed in a `uv` tool environment, update the shell path or invoke it through the environment where it was installed.

The scan reports incomplete coverage
------------------------------------

Do not suppress the message automatically. The release notes distinguish findings from completeness and reference-resolution issues. An incomplete scan is not equivalent to a clean scan.

Check file size, unsupported content, missing references, time limits, and the input type. Rescan locally with a pinned commit and retain the diagnostic output.

The scan is slow
----------------

Start with `--no-llm`, scan a small test skill, and inspect the static output first. LLM analysis adds network calls, provider latency, and cost. Large or complex skills may also take longer during static analysis.

The LLM provider fails
----------------------

Check the provider name, API key, model configuration, endpoint compatibility, rate limit, and network access. Make sure the key is not being stripped by a shell, container, CI runner, or proxy.

A finding looks wrong
---------------------

Open the referenced file and inspect the surrounding context. Security scanners can produce false positives, especially when harmless documentation resembles an attack pattern. Do not delete the finding just to make the report clean; record the reasoning and, if appropriate, report the case upstream.

Final checklist
---------------

Before installing a third-party AI-agent skill:

*   Pin or record the exact source commit or archive.
*   Scan it with `--no-llm` first.
*   Review the files and dependencies behind every important finding.
*   Check whether the inspection was complete.
*   Decide whether source content may be sent to an LLM provider.
*   Export a JSON, Markdown, or SARIF report for future comparison.
*   Use CI gates for repeatable policy, not as a substitute for human review.
*   Install the skill only with the minimum permissions it needs.
*   Monitor the agent after installation for unexpected file, network, and tool activity.

AI-agent skills are becoming a software supply-chain layer. The safe default is the same one we already use for packages, scripts, and plugins: inspect first, understand the permissions, and install only when the evidence supports it.

Sources
-------

*   [NVIDIA SkillSpector GitHub repository](https://github.com/NVIDIA/SkillSpector), official installation, CLI, Docker, MCP, trust-model, and output-format documentation.
*   [NVIDIA: Scan Agent Skills Before Installation](https://docs.nvidia.com/skills/scanning-agent-skills), official user guide for static and semantic analysis.
*   [SkillSpector releases](https://github.com/NVIDIA/SkillSpector/releases), including the v2.12.0 release notes and CI/completeness controls.
*   [SkillSpector v2.12.0](https://github.com/NVIDIA/SkillSpector/releases/tag/v2.12.0), release details for `--fail-on-findings`, `--fail-on-incomplete`, GitHub inputs, and reporting improvements.
*   [Help Net Security: NVIDIA SkillSpector](https://www.helpnetsecurity.com/2026/08/03/skillspector-open-source-agent-skill-security-scanner/), independent coverage of static analysis, LLM analysis, and network/data-flow considerations.
