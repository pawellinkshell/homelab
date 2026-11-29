[

Level Up Coding

---

](https://medium.com/?source=post_page---publication_nav-5517fd7b58a6-e3fd2f55e690------------------------------------------)

·

Follow publication

1.  [Rule 1: Write the description like a pushy colleague](https://medium.com/?source=post_page-----e3fd2f55e690------------------------------------------#e7d6 "Rule 1: Write the description like a pushy colleague")
2.  [Rule 2: Keep the main file lean](https://medium.com/?source=post_page-----e3fd2f55e690------------------------------------------#5e2d "Rule 2: Keep the main file lean")
3.  [Rule 3: Match how strict you are to how fragile the step is](https://medium.com/?source=post_page-----e3fd2f55e690------------------------------------------#fcad "Rule 3: Match how strict you are to how fragile the step is")
4.  [Rule 4: Side effects stay behind a human switch](https://medium.com/?source=post_page-----e3fd2f55e690------------------------------------------#e82f "Rule 4: Side effects stay behind a human switch")
5.  [Rule 5: Test before you polish](https://medium.com/?source=post_page-----e3fd2f55e690------------------------------------------#cf0b "Rule 5: Test before you polish")
6.  [Let’s run the whole thing.](https://medium.com/?source=post_page-----e3fd2f55e690------------------------------------------#c827 "Let’s run the whole thing.")
7.  [Wrapping Up](https://medium.com/?source=post_page-----e3fd2f55e690------------------------------------------#b833 "Wrapping Up")
8.  [Liked this?](https://medium.com/?source=post_page-----e3fd2f55e690------------------------------------------#a248 "Liked this?")


Nov 10, 2026


> Grab the [**Modern Software Engineering: Architecture, Cloud & Security**](https://www.udemy.com/course/road-from-software-engineer-to-software-architect/?couponCode=RAKIA_SOFT_ENG_16_N) video course with [79% DISCOUNT](https://www.udemy.com/course/road-from-software-engineer-to-software-architect/?couponCode=RAKIA_SOFT_ENG_16_N) (available for a limited time).

Every Friday, the same thing. Someone drops two hundred customer call transcripts into a shared folder and asks, “_Can you tell me what people are complaining about this week?_” So you open a chat with your AI assistant, paste in your eight-paragraph explanation of how you like things categorized, and get a decent answer.

Next Friday, you paste the same eight paragraphs again. And the Friday after that.

That eight-paragraph paste is a skill. You just haven’t saved it yet.

Here’s what a skill actually is. It’s a folder. Inside is one Markdown file called `SKILL.md` with a short header and some instructions. The header has a name and a description. The body says how to do the job. That’s it. No framework, no deployment, no API keys. It’s documentation that runs.

Press enter or click to view image in full size

![AI Agent Skill](https://miro.medium.com/v2/resize:fit:700/1*4ZlR0-ArFJfWb-cS56OcAw.jpeg)

AI Agent Skill

And here’s the trick that makes it work. Your assistant only ever reads the description at startup. All of them, for every skill you have, in one list. The full instructions load only when a skill is chosen. So the description is not a summary. It’s the trigger.

## Rule 1: Write the description like a pushy colleague

Which brings me to rule one. Write the description like a pushy colleague.

- **Bad:** “Helps analyze documents.” That triggers nothing.
- **Good:** “Reads a folder of call transcripts, categorizes each one by complaint type, and produces a weekly insights report. Use whenever the user mentions transcripts, call notes, customer feedback, or asks what customers are complaining about, even if they don’t say the word report.”

What it does, when to use it, in the words a real person would type. Third person, always. [Anthropic’s own guidance](https://code.claude.com/docs/en/skills) says models tend to under-trigger skills, so be a little pushy on purpose.

Press enter or click to view image in full size

![Rule 1: Write the description like a pushy colleague](https://miro.medium.com/v2/resize:fit:700/1*AEfMcy9Pkgd0KYgsLzC6zQ.jpeg)

Rule 1: Write the description like a pushy colleague

## Rule 2: Keep the main file lean

Under five hundred lines, and aim for a hundred. Push the long stuff into reference files that sit one hop away. For our transcript skill:

- the category definitions go in `references/categories.md`.
- The exact report template goes in `references/report-template.md`.
- And anything deterministic, like pulling text out of PDFs, becomes a script. Say “run `scripts/extract.py`” when you want it executed, and “see `scripts/extract.py`” when you want it read.

Be explicit. Ambiguity there is where inconsistent output comes from.

Press enter or click to view image in full size

![Rule 2: Keep the main file lean](https://miro.medium.com/v2/resize:fit:700/1*bgDlj97uUKOdjc6Q-DQnLw.jpeg)

Rule 2: Keep the main file lean

## Rule 3: Match how strict you are to how fragile the step is

Rule three. Match how strict you are to how fragile the step is.

Extracting text? Give the exact command and say don’t change it. Deciding whether a complaint is “billing” or “pricing”? Give the definitions, give two examples, and let the model judge. Over-constraining a judgment call is a bug just like under-constraining a fragile one.

Press enter or click to view image in full size

![Rule 3: Match how strict you are to how fragile the step is](https://miro.medium.com/v2/resize:fit:700/1*bMtOkFd7ukmCXAtWgP8iFQ.jpeg)

Rule 3: Match how strict you are to how fragile the step is

## Rule 4: Side effects stay behind a human switch

If a skill does anything with side effects, posting to a channel, opening a ticket, deploying, you flip one setting so only a human can start it.

The assistant should never decide to send a message because your report “looks done.” And scope the tools. Allow the one script the skill needs, not the whole shell.

Press enter or click to view image in full size

![Rule 4: Side effects stay behind a human switch](https://miro.medium.com/v2/resize:fit:700/1*VvRiz2KB0zAXgv4U0P7Cbw.jpeg)

Rule 4: Side effects stay behind a human switch

## Rule 5: Test before you polish

Rule five, and this is the one everybody skips. Test before you polish. Write three realistic prompts your teammates would actually type. Run them without the skill first, so you know what you’re improving. Then run them with it.

If the skill doesn’t trigger, fix the description. If the output drifts, add an example to the template.

> Try it on the smallest model you’d ever use. If the small model gets it right, the instructions are clear.

Press enter or click to view image in full size

![Rule 5: Test before you polish](https://miro.medium.com/v2/resize:fit:700/1*EwhZ46VDYdLfxmURTZGEEQ.jpeg)

Rule 5: Test before you polish

## Let’s run the whole thing.

Monday, the transcripts land. You type “_what are customers upset about this week?_”

The description matches, the skill loads. It runs the extraction script, reads the category definitions, tags each transcript, counts by category, pulls three representative quotes per category, and fills the report template. Same structure every week, so the trend from last week is visible at a glance.

You review it, you share it. Eight paragraphs you never paste again.

## Wrapping Up

- So. Pushy description.
- Lean main file with details one hop away.
- Strictness that matches fragility.
- Side effects behind a human switch.
- Three tests before you ship.

That’s the whole method, and it works for any workflow where you keep re-explaining the same thing: triaging tickets, summarizing meeting notes, auditing configs, reviewing merge requests.

Pick the one thing you explain every week. Put it in a folder. Give it a description that would make a colleague roll their eyes a little. That’s your first skill.

Press enter or click to view image in full size

![AI Agent skills best practices](https://miro.medium.com/v2/resize:fit:700/1*4DolJcLHJ1kyTL5RM4fhNg.png)

AI Agent skills best practices

