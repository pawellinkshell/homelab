1.  [Motivation](https://medium.com/?source=post_page-----07b8897217b1------------------------------------------#a4c0 "Motivation")
2.  [What Are Agent Skills?](https://medium.com/?source=post_page-----07b8897217b1------------------------------------------#6a84 "What Are Agent Skills?")
3.  [Installing the Skills](https://medium.com/?source=post_page-----07b8897217b1------------------------------------------#ca75 "Installing the Skills")
4.  [Using the k6-create-xk6docs Skill](https://medium.com/?source=post_page-----07b8897217b1------------------------------------------#5b8d "Using the k6-create-xk6docs Skill")
    1.  [Example 1: A Simple HTTP Load Test](https://medium.com/?source=post_page-----07b8897217b1------------------------------------------#5602 "Example 1: A Simple HTTP Load Test")
    2.  [Example 2: A Browser Test](https://medium.com/?source=post_page-----07b8897217b1------------------------------------------#ece0 "Example 2: A Browser Test")
    3.  [Example 3: Extensions and Cloud](https://medium.com/?source=post_page-----07b8897217b1------------------------------------------#c37a "Example 3: Extensions and Cloud")
5.  [The Comparison](https://medium.com/?source=post_page-----07b8897217b1------------------------------------------#19e7 "The Comparison")
6.  [Try It Yourself](https://medium.com/?source=post_page-----07b8897217b1------------------------------------------#e2cc "Try It Yourself")
7.  [A Note on the MCP Skill](https://medium.com/?source=post_page-----07b8897217b1------------------------------------------#9984 "A Note on the MCP Skill")
8.  [Sources](https://medium.com/?source=post_page-----07b8897217b1------------------------------------------#a3c7 "Sources")


# Authoring k6 Tests with AI Agent Skills


Apr 10, 2026



Writing k6 test scripts that follow best practices and actually run without errors.

## Motivation

If you’ve ever written k6 load tests, you’ll know that the API surface is surprisingly wide. Between HTTP, WebSocket, gRPC, browser automation, cloud execution, custom metrics, and the growing xk6 extension ecosystem, there’s a lot to remember. I’ve found myself constantly tabbing between the k6 docs, example repos, and my editor, just to get the import paths and option shapes right.

What if an AI coding agent could do the heavy lifting? Not just generate a rough skeleton that you’d need to fix up, but produce a complete, runnable script that passes validation and follows k6 best practices out of the box?

I created two agent skills for authoring k6 test scripts, and then put them through a rigorous comparison to see how well they actually performed. In this post I’ll walk through how to install the skills, how they work, and how you can try them out yourself.

## What Are Agent Skills?

Before we jump in, a quick bit of context. “Skills” are essentially a set of instructions and resources that teach the agent how to do something specific. Think of it like giving the agent a reference manual and a set of examples to work from, so it doesn’t have to rely solely on its training data.

The two skills I built teach the agent how to write k6 scripts:

1\. **k6-create-xk6docs** — the agent works from built-in example scripts and uses the `k6 x docs` CLI subcommand to look up documentation and fill any gaps.

2\. **k6-create-mcp** — the agent looks up k6 documentation, type definitions, and validates scripts via the [mcp-k6](https://github.com/grafana/mcp-k6) MCP server running in Docker. This gives the agent access to richer documentation and a built-in validation tool.

Both skills follow the same 8-step workflow: research the relevant k6 APIs, review best practices, write the script, save it, validate it, do a best-practices review, present the results, and optionally execute the test.

## Installing the Skills

The easiest way to get started is via [skills.sh](https://skills.sh):

\# Install both skills  
npx skills add ankur22/k6-create-skills

\# Or install just the xk6docs skill (recommended to start with)  
npx skills add ankur22/k6-create-skills --skill k6-create-xk6docs

\# Or install just the MCP skill  
npx skills add ankur22/k6-create-skills --skill k6-create-mcp

For the **k6-create-xk6docs** skill, you’ll need k6 v1.7.0 or later. The `k6 x docs` subcommand auto-provisions on first use — no manual binary build required:

k6 x docs # works out of the box with k6 v1.7.0+

On first run k6 auto-downloads the extension binary, which takes around 30 seconds. After that it serves from cache and is instant.

For the **k6-create-mcp** skill, you’ll need Docker and the mcp-k6 server configured, for example if working with opencode, in `opencode.json`:

{  
 "mcpServers": {  
 "k6": {  
 "command": "docker",  
 "args": \["run", "--rm", "-i", "grafana/mcp-k6"\]  
 }  
 }  
}

## Using the k6-create-xk6docs Skill

This is the one I’d recommend starting with. Once installed, you just ask the agent to write a k6 test in natural language. Let’s walk through a few examples.

### Example 1: A Simple HTTP Load Test

Open your project in OpenCode and type something like:

\> Create a k6 load test for https://quickpizza.grafana.com/api/quotes with 5 VUs for 30 seconds, p95 under 500ms

The agent will pick up the skill automatically. Behind the scenes, here’s what happens:

**Step 1 — Pick the right example.** The skill comes bundled with 18 example scripts covering all the major k6 features. For an HTTP load test, the agent loads `examples/http.js` which gives it the correct import paths, option shapes, and patterns for `check()`, `sleep()`, thresholds, and authenticated flows.

**Step 2 — Adapt the example.** The agent takes the example as a starting point and adapts it to your specific request — changing the URL, VU count, duration, and thresholds to match what you asked for.

**Step 3 — Fill gaps with docs.** If the agent needs an API that isn’t covered by the example, it runs `k6 x docs <path>` to look up the exact signature. This is really the clever bit — the documentation stays current because it’s fetched from the k6 binary itself, not baked into the skill.

**Step 4 — Save.** The script gets written to `k6/scripts/<descriptive-name>.js`.

**Step 5 — Validate.** The agent runs the script through k6 to make sure it actually works. For HTTP tests it uses `k6 run — vus 1 — iterations 1`, for browser tests it does a full `k6 run`. If validation fails, it reads the error, fixes the issue, and retries — up to 3 attempts.

**Step 6 — Best-practices review.** The agent checks the script against a set of rules: does it have `export const options`? Are thresholds defined? Are there `check()` assertions? Is there `sleep()` for think time? No deprecated imports? No mutable top-level variables? If anything is off, it fixes it before presenting the final result.

**Step 7 — Present.** You get the full script, validation output, best-practices notes, and a suggested run command.

The end result is a complete, runnable k6 script that you can execute immediately. No placeholders, no `// TODO` comments, no stubs.

### Example 2: A Browser Test

Browser tests are where the skill really shines, because there’s a lot of nuance to get right. Try:

\> Write a k6 browser test that navigates to https://quickpizza.grafana.com, clicks the pizza button, rates the pizza, and checks for a confirmation message

The agent loads `examples/browser.js` and produces a script using the recommended `getBy*` APIs for element selection (not brittle CSS selectors), proper `try/finally` with `page.close()`, and the correct `scenarios` block with browser options. It also knows not to use `waitForLoadState()` after navigation or `waitFor()` before click actions — these are common mistakes that the skill has been taught to avoid.

The skill goes further and automatically reviews the generated script against all 9 of k6’s recommended browser practices by looking them up via `k6 x docs`. Things like element selection strategy, dynamic element handling, user input delay simulation, and page object model patterns.

### Example 3: Extensions and Cloud

The skill covers the full xk6 extension ecosystem too. You can ask for tests using xk6-faker for fake data generation, xk6-redis for caching, xk6-sql for database logging, or even xk6-dns and xk6-tls for infrastructure checks. And for cloud execution:

\> Create a k6 cloud test that runs from US Ashburn (60%) and EU Dublin (40%) with 20 RPS for 2 minutes

The agent knows the `ext.loadimpact` configuration shape and produces a cloud-ready script with the correct load zones.

## The Comparison

I wasn’t satisfied with just having the skills work — I wanted to know how well they worked, and whether one approach was better than the other. So I built a comparison harness that runs 20 diverse test scenarios against both skills and measures three things: does the script pass k6 validation, what’s the best-practices score, and how many tokens did it consume.

The 20 scenarios cover everything from basic HTTP load tests through WebSocket, gRPC, browser automation, all the executor types, custom metrics, cloud execution, and every xk6 extension. All targeting the [QuickPizza](https://quickpizza.grafana.com) demo application.

The results:

- **Both skills produced valid scripts for all 20 scenarios — 40/40 pass.**
- **Best-practices scores were near-identical:** 9.75/10 for the MCP skill, 9.65/10 for xk6docs.
- **Token usage:** the xk6docs skill used 36% fewer tokens overall (553k vs 869k).

The xk6docs skill is more token-efficient because it works from bundled examples and only reaches for documentation when there’s a gap. The MCP skill fetches richer documentation upfront for every request, which adds token overhead but means it has more context available.

In practice, both skills produce excellent results. The xk6docs approach is leaner and doesn’t require Docker, which makes it easier to set up and cheaper to run. The MCP approach gives the agent access to a validation tool built into the MCP server, which could be valuable for more complex scenarios.

## Try It Yourself

The fastest way to get started:

\# Install the xk6docs skill  
npx skills add ankur22/k6-create-skills - skill k6-create-xk6docs

\# Open your project in OpenCode and ask:  
\# "Create a k6 load test for <your-api-url> with 10 VUs for 30s, p95 < 500ms"

Here are a few prompts to try that cover different areas of k6:

- _“Write a k6 WebSocket test for wss://quickpizza.grafana.com/ws with 5 VUs and 10 iterations”_
- _“Create a k6 browser test that navigates to quickpizza.grafana.com and orders a pizza”_
- _“Write a k6 test using ramping-vus that simulates a dinner-time peak: ramp to 20 VUs over 5 minutes, hold for 10 minutes, then ramp down”_
- _“Create a k6 gRPC test against localhost:3334 that calls the Status and RatePizza methods”_

Each time, the agent will produce a complete, validated script with best practices applied. If you want to see what the generated code looks like before trying it yourself, the full set of example scripts is in the skill’s `examples/` directory.

## A Note on the MCP Skill

If you’re interested in comparing the two approaches, give the MCP skill a try too:

npx skills add ankur22/k6-create-skills - skill k6-create-mcp

You’ll need Docker running and the mcp-k6 server configured. The MCP skill uses a different mechanism to access documentation — it queries the MCP server’s `list_sections`, `get_documentation`, and `validate_script` tools instead of the CLI. The results are very similar in terms of script quality, but you might notice differences in the documentation the agent surfaces and the validation feedback it receives. It’s worth trying both and seeing which workflow you prefer.

## Sources

\- k6-create-skills on skills.sh: [https://skills.sh](https://skills.sh)  
\- mcp-k6: [https://github.com/grafana/mcp-k6](https://github.com/grafana/mcp-k6)  
\- xk6-subcommand-docs: [https://github.com/grafana/xk6-docs](https://github.com/grafana/xk6-docs)  
\- OpenCode: [https://opencode.ai](https://opencode.ai)  
\- QuickPizza demo app: [https://quickpizza.grafana.com](https://quickpizza.grafana.com)  
\- k6 documentation: [https://grafana.com/docs/k6/latest/](https://grafana.com/docs/k6/latest/)