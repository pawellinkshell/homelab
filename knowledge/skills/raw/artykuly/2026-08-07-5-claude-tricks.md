[

AI Engineering Simplified

---

](https://medium.com/ai-engineering-simplified?source=post_page---publication_nav-a2218b2c40fc-0385a58057c7------------------------------------------)

·

Follow publication

1.  [Why prompting advice comes with an expiration date](https://medium.com/?source=post_page-----0385a58057c7------------------------------------------#497b "Why prompting advice comes with an expiration date")
2.  [Habit 1: Phrasing instructions as what not to do](https://medium.com/?source=post_page-----0385a58057c7------------------------------------------#dd38 "Habit 1: Phrasing instructions as what not to do")
3.  [Habit 2: Wrapping every prompt in XML tags out of habit](https://medium.com/?source=post_page-----0385a58057c7------------------------------------------#ed84 "Habit 2: Wrapping every prompt in XML tags out of habit")
4.  [Habit 3: Trusting Claude to fill in the gaps](https://medium.com/?source=post_page-----0385a58057c7------------------------------------------#84e1 "Habit 3: Trusting Claude to fill in the gaps")
5.  [Habit 4: Typing “think step by step” into every prompt](https://medium.com/?source=post_page-----0385a58057c7------------------------------------------#034f "Habit 4: Typing “think step by step” into every prompt")
6.  [Habit 5: Never permitting Claude to be uncertain](https://medium.com/?source=post_page-----0385a58057c7------------------------------------------#9f9d "Habit 5: Never permitting Claude to be uncertain")
7.  [Bonus habit: re-explaining who you are in every new chat](https://medium.com/?source=post_page-----0385a58057c7------------------------------------------#841c "Bonus habit: re-explaining who you are in every new chat")
8.  [Where the old habits still earn their keep](https://medium.com/?source=post_page-----0385a58057c7------------------------------------------#b0e8 "Where the old habits still earn their keep")
9.  [The takeaway](https://medium.com/?source=post_page-----0385a58057c7------------------------------------------#fd4b "The takeaway")
10. [References](https://medium.com/?source=post_page-----0385a58057c7------------------------------------------#5a3e "References")


# **5 Claude Tricks That Give You an Unfair Advantage (Most People Still Use the Old Way)**

## _Five habits pulled straight from Anthropic’s own documentation, not the recycled prompting tips still circulating everywhere else._


Aug 7, 2026


Press enter or click to view image in full size

![](https://miro.medium.com/v2/resize:fit:700/1*NmecE-HT-Mxm54BZv4tPYg.png)

Photo from AI

For almost two years, I used the same Claude prompt without questioning it.

It worked, so I never had a reason to.

Then I changed just seven words.

Same task. Same model. Same day.

Claude followed my instructions noticeably better.

**I wasn’t discovering a clever prompt trick. I was discovering that one of my oldest prompting habits had quietly become outdated.**

That sent me down a rabbit hole through Anthropic’s own documentation.

What I found surprising was that several of the prompting habits that made Claude better in 2023 now have official alternatives — or are no longer the default recommendation at all.

If you’ve been prompting Claude the same way for a year or two, there’s a good chance you’re carrying around advice that’s already expired.

**Quick aside:** If you’re getting value from these breakdowns, you can support me on [**Ko-fi;**](https://ko-fi.com/divyyadav?utm_source=aiengsimplified.beehiiv.com&utm_medium=newsletter&utm_campaign=5-claude-ai-tricks-that-make-you-look-smarter-most-people-still-get-these-wrong-in-2026&_bhlid=f905cf0393849484b2343dc3e4c53a57099aecf8) it helps me keep publishing more helpful content.

- **C**[**omplete advanced Rag guide book.**](https://divy77.gumroad.com/l/sfsln)
- [**Master Claude and become a 1% Claude User**](https://divy77.gumroad.com/l/puzdv)
- [**Agentic ai from basics to advanced playbook.**](https://divy77.gumroad.com/l/agcdoq)
- [**Python:from basic to advance for building AI agents.**](https://divy77.gumroad.com/l/fxqgol)

And if you want more like this, [**subscribe to my newsletter**](https://aiengsimplified.beehiiv.com/?utm_source=chatgpt.com) for practical, noise-free AI breakdowns every week. Either way, let’s get back to it.

## Why prompting advice comes with an expiration date

Press enter or click to view image in full size

![](https://miro.medium.com/v2/resize:fit:700/1*LDIX6an2Ne9MBKDpb9bR5A.png)

Photo from AI

Here’s the idea worth understanding before any of the five habits below make sense: a prompting trick isn’t a universal law. It’s a patch for whatever the model happened to be bad at when you learned it.

Early Claude models sometimes needed to be told exactly what to avoid, because they’d wander if you didn’t fence them in. Newer models don’t wander the same way, so the fence stops helping and starts getting in the way.

That cuts in both directions, and this is the part most “top Claude tips” posts miss entirely. Some old habits need to loosen. Others need to tighten, because the model stopped compensating for the very vagueness you used to get away with.

It’s a bit like learning to drive on a car with a stiff, unpredictable clutch. You ride it carefully, feather the pedal, treat every gear change like it might stall the engine. Then you switch to an automatic, and you’re still hovering your foot over a pedal that isn’t there. The caution wasn’t wrong when you learned it. It’s just aimed at a problem the car doesn’t have anymore.

AS THE MODEL GETS MORE LITERAL

Loosen these Tighten these  
\----------------------------- -----------------------------  
Telling it what NOT to do Vague, open-ended requests  
XML tags on simple asks Assuming "go above and beyond"  
Manually writing "think step by step" Giving it permission to be unsure

This isn’t random drift. Anthropic publishes migration guidance every time a new model generation ships, specifically because prompts tuned for the old behavior stop being optimal for the new one. If you’ve never read one of those migration guides, you’ve been prompting on inherited folklore instead of on what the current model actually needs.

Five habits map onto that chart. Here’s each one, with the actual line from Anthropic’s documentation behind it.

## Habit 1: Phrasing instructions as what not to do

Press enter or click to view image in full size

![](https://miro.medium.com/v2/resize:fit:700/1*UZQPYmpBBEX2OvL-hr4_sw.png)

Photo from AI

Anthropic’s current prompting guide gives this exact pairing as an example of steering output formatting. Instead of “Do not use markdown in your response,” it recommends: “Your response should be composed of smoothly flowing prose paragraphs.”

Same intent, opposite grammar. A negative instruction tells the model what to avoid without telling it what to aim for instead, so it’s left guessing at the target. A positive instruction gives it something to walk toward.

     BEFORE                              AFTER

"Do not use markdown "Your response should be  
 in your response." composed of smoothly flowing  
 prose paragraphs."

vague fence clear destination

This generalizes past formatting. Anywhere you catch yourself writing “don’t,” try rewriting it as the positive version of the same request first.

## Habit 2: Wrapping every prompt in XML tags out of habit

Press enter or click to view image in full size

![](https://miro.medium.com/v2/resize:fit:700/1*8WyvG7dHUH4i_P88vCbp3w.png)

Photo from AI

XML tags didn’t stop working. They’re still exactly the right tool when a prompt mixes several kinds of content: instructions, background context, examples, and a variable input all in one message. Anthropic’s guidance is specific about this: tags reduce misinterpretation when content types would otherwise blur together.

What changed is the default. For a short, single-purpose ask, that scaffolding is now overhead the model doesn’t need to parse your intent. Save the tags for prompts complicated enough that a human reading them cold might also get confused about where one section ends and another begins.

You can feel the difference by comparing two real requests. “Summarize this email in three bullet points” doesn’t need a single tag. But a prompt that hands over a support ticket, a policy document, and three past resolved examples all at once genuinely benefits from wrapping each one: `<ticket>`, `<policy>`, `<examples>`. The tags aren't decoration there. They're the only reason Claude knows the policy document isn't also an example.

## Habit 3: Trusting Claude to fill in the gaps

Press enter or click to view image in full size

![](https://miro.medium.com/v2/resize:fit:700/1*nP6Tx9aecO6TRp88GSKPdQ.png)

Photo from AI

This is the one that surprised me most, because it runs opposite to the first two. As models get better at literal instruction-following, vague requests get worse results, not better.

Anthropic’s own migration guidance uses a plain example. “Create an analytics dashboard” produces something generic. “Create an analytics dashboard. Include as many relevant features and interactions as possible. Go beyond the basics to create a fully-featured implementation” produces something closer to what most people actually meant. Same model, same day, wildly different ceiling.

Older models used to pad an underspecified request with assumed context. Current models are more likely to build exactly what you asked for, gaps included. If you want more than the bare minimum, that has to be written down now, not implied.

## Habit 4: Typing “think step by step” into every prompt

Press enter or click to view image in full size

![](https://miro.medium.com/v2/resize:fit:700/1*g4yvlDh1Y9hA-HMrMunkUQ.png)

Photo from AI

Manual chain-of-thought prompting used to be one of the most reliable tricks in the book, and it isn’t gone. It’s just been demoted to a fallback.

Claude’s newest models use what Anthropic calls adaptive thinking: the model decides on its own when a problem needs deeper reasoning and how much, based on the complexity of the query. According to Anthropic’s internal evaluations, adaptive thinking reliably outperforms the older manual approach where you set a fixed reasoning budget yourself.

Manually spelling out “think step by step” still works as a fallback when thinking is switched off. But for anything genuinely complex, most current models will already reach for deeper reasoning without being told to, and doing it themselves tends to beat a human-written script for how to think.

## Habit 5: Never permitting Claude to be uncertain

Press enter or click to view image in full size

![](https://miro.medium.com/v2/resize:fit:700/1*a42PurZ_vDv5xbATGZvFWA.png)

Photo from AI

This one isn’t a formatting preference.

**It’s sitting in Anthropic’s official guide to reducing hallucinations, under a heading that says exactly what it does:** allow Claude to say “I don’t know.”

Explicitly telling the model it’s allowed to admit uncertainty, instead of implicitly demanding an answer no matter what, measurably cuts down on confidently wrong responses.

**It sounds almost too small to matter.**

The mechanism is simple: without that permission, a model under pressure to answer will sometimes fill a gap with something plausible-sounding instead of flagging the gap.

Here’s roughly what that looks like as a real system prompt, using the same structure Anthropic’s own examples follow:

import anthropic

client \= anthropic.Anthropic()  
message = client.messages.create(  
 model="claude-sonnet-5",  
 max_tokens=1024,  
 system=(  
 "If the data provided is insufficient to draw a confident "  
 "conclusion, say so directly rather than speculating."  
 ),  
 messages=\[  
 {"role": "user", "content": "What caused the drop in signups last week?"}  
 \],  
)

One line in the system prompt. That’s the entire technique. It costs you nothing and it’s the cheapest accuracy improvement on this whole list.

Think about why the default behavior works against you here. A model that’s never given permission to say “I’m not sure” is still being asked to produce a complete-sounding answer every single time. Somewhere between having the information and not having it, that pressure to sound complete is exactly where a plausible-sounding wrong answer sneaks in. Removing the pressure removes the incentive to fake it.

I tested this on a question I already knew didn’t have a clean answer: a specific statistic from a report that only partially covered the topic. Without the permission line, I got a confident number back. With it, I got a direct answer that the report didn’t cover enough ground to say for sure, plus what it could tell me instead. The second answer was less satisfying to read and considerably more useful.

## Bonus habit: re-explaining who you are in every new chat

Press enter or click to view image in full size

![](https://miro.medium.com/v2/resize:fit:700/1*yd3HDb2DbHLibbR4HdM-jQ.png)

If you’re pasting the same “here’s my role and what I’m working on” paragraph into every fresh conversation, you’re doing setup work Claude’s own features already handle.

A Claude Project holds your custom instructions, your files, and your conversation history in one workspace, so a new chat inside it doesn’t start from zero. Claude’s memory feature goes a step further and works outside Projects too: as of Anthropic’s July 2026 update, it stores what it learns about you as individual, categorized entries instead of one blurry running summary. You can open Settings, then Memory, and read, edit, or delete each entry on its own.

One thing worth checking yourself: some accounts are still on the older version of memory, which lives under Settings, then Capabilities, and summarizes rather than itemizes. Which version you have decides how precisely you can edit it, so it’s worth a quick look before you assume either behavior.

## Where the old habits still earn their keep

Press enter or click to view image in full size

![](https://miro.medium.com/v2/resize:fit:700/1*eevcX8Fa13g0p77ttYeGmA.png)

None of this means throw structure away completely. A genuinely complex prompt, several documents, nested instructions, strict output rules, still benefits from XML tags exactly the way it always did. Giving Claude a consistent role still helps when you need the same persona across dozens of outputs.

The mistake was never using these techniques. It’s reaching for all of them on every single prompt, out of habit, on tasks simple enough that the scaffolding outweighs the ask itself.

Press enter or click to view image in full size

![](https://miro.medium.com/v2/resize:fit:700/1*oqGfy6GUJSKMi3miL5lBUw.png)

Press enter or click to view image in full size

![](https://miro.medium.com/v2/resize:fit:700/1*LhCbT3iAxMYyueNnSpo1yQ.png)

## The takeaway

I’d been treating my old prompting habits like muscle memory: things I’d learned once and never had a reason to question again. That’s exactly the wrong way to think about a tool that changes underneath you every few months.

The people who look like Claude power users in 2026 haven’t memorized more tricks than everyone else. They’ve just stopped assuming last year’s tricks are still doing what they think they’re doing. That’s the actual unfair advantage here: not a secret prompt, just reading the documentation everyone else skipped.

Test one habit from your own prompts this week. Pick the one you use the most, the one you’d swear by, and check it against what’s actually documented right now. I did that with a two-year-old formatting instruction and found out it had been quietly working against me the entire time.

None of this is a criticism of the people still using the older habits. Most of them worked when they were learned, and nobody ships a memo every time a piece of advice quietly stops applying. The only real fix is treating your prompting habits the same way you’d treat a skill in a fast-moving field: worth revisiting on purpose, not just trusting because it worked once.

## **References**

1.  Anthropic, “Prompting best practices” (Claude Platform Docs) — [https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/claude-prompting-best-practices](https://platform.claude.com/docs/en/build-with-claude/prompt-engineering/claude-prompting-best-practices)
2.  Anthropic, “Reduce hallucinations” (Claude Platform Docs) — [https://platform.claude.com/docs/en/test-and-evaluate/strengthen-guardrails/reduce-hallucinations](https://platform.claude.com/docs/en/test-and-evaluate/strengthen-guardrails/reduce-hallucinations)
3.  Anthropic, “Prompt engineering overview” (Claude Docs) — [https://docs.claude.com/en/docs/build-with-claude/prompt-engineering/overview](https://docs.claude.com/en/docs/build-with-claude/prompt-engineering/overview)
