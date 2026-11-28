1.  [The idea behind it, in one minute](https://medium.com/?source=post_page-----680d016c23f5------------------------------------------#8375 "The idea behind it, in one minute")
2.  [1\. Stop paying your agent to solve the same problem twice](https://medium.com/?source=post_page-----680d016c23f5------------------------------------------#8f4b "1. Stop paying your agent to solve the same problem twice")
3.  [2\. Make sure your agent can find the right skill](https://medium.com/?source=post_page-----680d016c23f5------------------------------------------#713c "2. Make sure your agent can find the right skill")
4.  [3\. Turn every correction into something that lasts](https://medium.com/?source=post_page-----680d016c23f5------------------------------------------#ba2d "3. Turn every correction into something that lasts")
5.  [A word on “model-proof” skills](https://medium.com/?source=post_page-----680d016c23f5------------------------------------------#da16 "A word on “model-proof” skills")
6.  [4\. Make the skill check its own work before showing you](https://medium.com/?source=post_page-----680d016c23f5------------------------------------------#58ec "4. Make the skill check its own work before showing you")
7.  [A simple checklist to take with you](https://medium.com/?source=post_page-----680d016c23f5------------------------------------------#8099 "A simple checklist to take with you")
8.  [How to start without feeling overwhelmed](https://medium.com/?source=post_page-----680d016c23f5------------------------------------------#c36b "How to start without feeling overwhelmed")
9.  [One honest caveat](https://medium.com/?source=post_page-----680d016c23f5------------------------------------------#48d6 "One honest caveat")
10. [The takeaway](https://medium.com/?source=post_page-----680d016c23f5------------------------------------------#79d4 "The takeaway")


# How to Make AI Agent Skills Work Better: 4 Habits From Anthropic’s Engineers

Nov 8, 2026



Have you ever watched an AI do a task beautifully, then asked it to do the exact same task the next day and gotten something totally different?

Press enter or click to view image in full size

![](https://miro.medium.com/v2/resize:fit:700/1*rIfCeFcJxCntEX6nlkGE6A.png)

That quiet frustration is what most people hit sooner or later when they build AI workflows. You teach it, it works, you feel great. Then the next run slips, a step gets skipped, or the formatting breaks again. You start wondering if you’re doing something wrong.

Usually, you’re not. You just haven’t given the agent a way to _keep_ what it learned. That’s what skills are for, and there’s a right way to build them.

In this post, I’ll walk you through four practical habits for making skills reliable, based on a talk from Anthropic’s own team and the best practices that have grown around it. I’ll keep it simple, and I’ll be honest about the limits too.

## The idea behind it, in one minute

Barry Zhang and Mahesh Murag, the two Anthropic engineers who created Agent Skills, gave a talk with a bold title: _Don’t Build Agents, Build Skills Instead._ Their argument is that instead of building domain-specific agents, developers should build reusable skills: organized folders of files that package procedural knowledge for an agent.

Notice what they did _not_ say. They didn’t say agents are dead. They argue that agents increasingly share a common foundation, even when their assignments differ. So you don’t need a brand-new agent for every job. You need one capable agent plus the right expertise.

Their favorite way to explain it is a tax story. Would you rather have a math genius figure out the tax code from scratch, or an experienced tax professional who already knows it? Agents today are like the brilliant generalist: they can reason from first principles, but they don’t come preloaded with specific knowledge, workflows, or institutional memory. Skills are how you hand them that experience.

A simple way to picture the whole stack is your phone. The model is the processor. The agent is the operating system. Skills are the apps. You don’t buy a new phone for each new task. You install an app.

Now, let’s make those apps good.

## 1\. Stop paying your agent to solve the same problem twice

Here’s a scenario that will feel familiar. Every time you ask your agent to style a slide deck, it writes a fresh script from scratch. Same task, brand-new code, every single time.

That’s wasteful in two ways. It burns tokens re-creating something that already exists. And because it’s rebuilt from scratch, the result can change from one run to the next. So you never quite know what you’ll get.

The fix is a principle developers have followed for decades: **DRY, or “don’t repeat yourself.”** If you’ve solved a problem in code, save the solution and reuse it.

So when your agent writes a script you love, don’t let it vanish into a closed chat. Ask it to save that script inside the skill’s scripts folder, and update the `SKILL.md` so future runs use that file instead of rewriting it. You can try a prompt like this:

> _“Save the script you just used inside this skill’s scripts folder. Update SKILL.md so future runs execute that file instead of rewriting it. Then run the skill again and verify the result.”_

One caution, because it matters: **still test it.** Run the same type of task twice and check that the skill really calls the saved file. The text around the output may vary a little, but you’ve replaced a fresh guess with proven code.

Official guidance backs up the spirit of this. One best-practice checklist suggests bundling scripts only when the agent would otherwise reinvent the logic on every run. In other words, save the parts that should never change, and let the agent be creative with the parts that should.

The takeaway: don’t pay your agent to rediscover a solution you already have.

## 2\. Make sure your agent can find the right skill

Once you own a handful of skills, a new problem appears. When you ask for something, which skill should the agent pick?

Think of a mechanic with hundreds of tools. He doesn’t dump them all on the bench before changing a tire. He figures out the job, grabs the few he needs, and leaves the rest in the toolbox.

Skills work the same way, through a design called **progressive disclosure.** At the start, the agent reads only each skill’s name and description. Only when your request matches a description does it open the full instructions. The descriptions are always loaded and kept short, the main skill file loads when triggered, and extra bundled resources are read only as needed. That keeps irrelevant instructions out of the working context and helps avoid the clutter sometimes called context rot.

But here’s the catch, and it’s a big one. **This only works if your descriptions are clear.** Imagine two skills described as “help with content” and “create marketing assets.” They overlap. The agent is basically guessing.

Compare that with a sharper version:

> _“Creates LinkedIn carousels from a topic, transcript, or outline. Use when the user asks for a carousel, carousel slides, or a LinkedIn document post.”_

Now the agent knows what the skill does _and_ when to use it.

A few practical rules help here:

- **Keep each skill focused on one job.**
- **Use the words a real person would actually say** in the description.
- **Write it in the third person.** Best-practice guides recommend this, for example “Processes Excel files and generates reports” instead of “I can help you process Excel files.”
- **Make sure two skills aren’t competing** for the same request.
- **Mind the limits.** The description can be up to 1,024 characters and must be non-empty.

You can even ask your agent to audit this for you:

> _“Review all my skill descriptions. For each one, tell me what it does, when it should trigger, and where it overlaps with other skills. Rewrite only the ones that are ambiguous.”_

Then test three things: an obvious request that _should_ trigger the skill, a differently worded request that _should_ still trigger it, and an unrelated request that _shouldn’t._

A skill the agent can’t find is a skill you don’t have. That’s worth remembering.

## 3\. Turn every correction into something that lasts

This one hits an emotional nerve for many of us. You correct your agent, it fixes the problem, you move on, and then you close the chat. The lesson is gone. Next time, the same mistake appears again, and you feel that small groan of “didn’t we already do this?”

If all you say is “fix it,” the output may get fixed, but the _process_ stays broken.

A better habit is to treat each correction as a chance to improve the skill. Say the agent can’t find a file you know exists. Instead of just handing it the path, ask it to retrace its steps: where did it look, why did it miss, and what should change so the next run starts in the right place?

Remember what a skill is for. It doesn’t record every conversation you’ve ever had. It stores **procedural knowledge**, the “how to do this job” part. So match the fix to the problem:

- **The process was wrong?** Update the instructions in `SKILL.md`.
- **It’s missing your voice, brand, or examples?** Add a reference file.
- **The same mistake keeps coming back?** Add a clear rule that prevents it.
- **The code is unreliable?** Fix or replace the saved script.

Here’s a prompt you can reuse:

> _“Review what went wrong during this run. Decide whether the cause was the process, missing context, a weak rule, or unreliable code. Update the skill in the smallest durable place. Then rerun the same task and verify the fix.”_

Over time, your skill becomes a living record of how you like things done. It gets better with use, which is a lovely feeling after months of repeating yourself.

Anthropic’s own talk points in this direction. The speakers describe where they believe this leads: agents writing their own skills from experience.

## A word on “model-proof” skills

Let’s be precise here, because it’s easy to overpromise. No skill can force a weaker model to perform exactly like a stronger one. Different models read skills differently. But your _process_ can be portable, because Agent Skills are an open format and the same folder can work across compatible tools.

So test your important skills on more than one model. Best-practice guidance suggests asking things like, for the smallest model, does the skill provide enough guidance? Another guide puts it simply: what works for the most capable model might need more detail for a smaller one, so aim for instructions that work across models. If a skill falls apart elsewhere, look for hidden assumptions, missing examples, or wording that only one model understands.

## 4\. Make the skill check its own work before showing you

If I had to pick the most important habit on this list, it’s this one.

Picture the usual routine. You run a skill. It creates the file, saves it, and proudly reports that it’s done. Then you open it and sigh: the formatting is broken, the sources don’t support the claims, or the script falls flat for the audience you’re trying to reach.

So the AI did maybe 70 or 80 percent of the job, and now _you_ are doing the last 20 or 30 by hand. That’s the tiring part. And if you already know how you personally check that work, you can build those checks right into the skill.

Here’s what that can look like:

- **Slide deck:** render each slide as an image, look for anything cropped or hard to read, fix it, and render again.
- **Research report:** open the primary sources, match each claim to evidence, and remove anything that can’t be verified.
- **Scripts, ads, or other subjective work:** have a few “reviewer” sub-agents with different viewpoints. A beginner can point out what confuses them, a skeptical buyer can say what they don’t believe, and a member of your audience can say where they’d click away.

You don’t have to accept every suggestion. That could even make things worse. But the skill can look for issues that show up more than once, make the strongest revisions, and review again.

One important point: **real verification isn’t the agent saying “looks good to me.”** It needs evidence from outside the first draft, such as a screenshot, a test result, a source, a reference example, or feedback from different perspectives.

Here’s a prompt you can add to almost any skill:

> _“Before returning the final output, define acceptance criteria. Create a first version, inspect it using the right verification method, fix every issue you find, and run another pass. Return the output only after it meets the criteria, along with a short summary of what you checked. If something can’t be verified, tell me exactly what remains.”_

Even better, if there’s a measurable success target, tell the agent to keep working until it hits it.

The goal is a simple shift in who sees what first. **Your first look shouldn’t be the agent’s first look.** It should be the agent’s fourth, fifth, or sixth look. You’re still the final judge, especially where taste, strategy, and business judgment are involved. But you stop spending energy on problems the AI could have caught itself.

## A simple checklist to take with you

Habit Ask yourself **Save what works** Is any script being rewritten every run? **Write clear descriptions** Would the agent know _when_ to use this skill? **Learn from corrections** Did I fix the output or the process? **Verify before delivery** What would I check myself, and can the skill check it first?

## How to start without feeling overwhelmed

You don’t need to rebuild everything. Try this small plan:

1.  **Pick your most-used skill** and look for one script worth saving.
2.  **Rewrite its description** so it states what it does and when to use it.
3.  **Next time you correct the agent,** pause and update the skill instead of just the output.
4.  **Add one verification step** that matches how you already check the result.
5.  **Test it twice,** and on a second model if you can.

Start with just one skill. Progress here comes from small, steady improvements, not a big overhaul.

## One honest caveat

Skills are powerful, but they aren’t magic. They store procedures, not everything the agent has ever seen. They can be written badly, and a vague skill is only slightly better than none. Also, be careful with skills from strangers. Because skills can include scripts, treat third-party ones like any other code you download: read them before you trust them.

## The takeaway

Anthropic’s engineers weren’t saying agents are over. They were saying something quieter and more useful: the agent is already capable, and what it often lacks is _your_ way of doing things.

So save the code that works. Describe each skill so it’s easy to find. Turn corrections into lasting instructions. And let the skill check its own work before it ever reaches you.

Do those four things, and your skills stop being one-time tricks and start becoming something that gets a little better every week. That’s a pretty good feeling.
