0:00

### Intro


00:00

AI agents on Cloud Code, Co-work, and Code X are becoming more powerful by the day, but in order to actually automate work reliably, we need to get great at building agent skills. Skills are extremely powerful, but because they can be built with a one-line prompt and

0s

00:13

hundreds of them can be downloaded in one click, most people end up with dozens of skills that never get used and don't actually automate anything. So, in this video, I'll show you why most skills don't work, walk you through a simple five-step framework to building

13s

00:27

good skills that actually automate work reliably, show you all the best practices to follow that separate great skills from bad ones, and give away a skill that helps you build or optimize existing skills according to these best practices. Now, this five-step framework

27s

00:40

that I walk you through on building agent skills comes out of my own and my team's experience of building hundreds of skills ourselves. We failed with many of them, but have also been able to automate many of our business processes eventually. We've also been looking at what worked

40s

00:54

and what didn't work across business owners and professionals in my AI accelerator, and we've looked into all best practices from Anthropic and other trusted resources. Now, this framework

54s

1:02

### What Are Skills?

01:03

can both be used to build new ones or to optimize existing ones. But before walking you through very quickly, if you're still new to this, what are skills and what types of skills do we have? Skills are essentially just a preset instruction for your AI agent on

63s

01:16

Co-work or Cloud Code or wherever you work on how to do a specific task. They include a skill.md, which is just a text file that your agent reads to know what steps to follow to get to the goal. And it can also include reference files that add additional context or information in

76s

01:32

order to do that task better. For example, in my LinkedIn writer skill, it has a skill.md that lays out the steps for the the AI agent to follow and has additional reference files here that help the agent do its task better. For example, my voice personality guide,

92s

01:49

some LinkedIn examples, and some hook templates. Now, skills are so important because of course with skills, AI agents on these platforms remember how you do specific tasks without having to re-explain the process or context again. And besides that, they can also be

109s

02:03

easily shared with other people. Now,

123s

2:04

### Type of Skills

02:05

there are essentially two types of skills. We first have general skills, which you can see sort of like little helper tools that can support the work you do with AI. I've covered some of these in a previous video like the fact checker skill, the humanizer skill, even

125s

02:18

the skill builder skill can be an example of this, or the find skills skill. Now, these can be generally applied to many different tasks, many different types of people and use cases. Now, you can find really good general skills uh usually on the internet and

138s

02:32

just download them. I break down uh eight of the most useful ones in a previous video that I did which I highly recommend checking out after this video if you haven't yet. Um but although these are very useful, the second type of skill uh which is what I call work

152s

02:44

skills is in my opinion the most important type of skill because they actually help you automate your day-to-day tasks and workflows. For example, my LinkedIn writer skill or our call preparation skill. We've built skills essentially for all the repetitive workflows across all our

164s

02:59

business departments from marketing to sales. For example, here we have a set of 11 skills, uh business operations, YouTube, basically any part uh of our business. Now, these skills of course tend to be unique and specific for each business and each professional, which

179s

03:13

means they have to be built by you. And it's also the type of skill that I see most people still struggle with. So, the framework that I'll show you today will be applicable for building these types of skills. Now, if you want to see some of the skills we've built for ourselves

193s

03:26

or maybe customize them for yourself, we list all of the skills that me and my team are building out in my AI accelerator together with one-on-one live tech help and full cloud courses. Um but for these types of skills, these work skills, we basically also have two

206s

03:37

types. We have uh work skills that can run autonomously without human in the loop. For example, my email trier skill or YouTube research skill. They run every morning at 8:00 a.m. without my involvement through a scheduled task. And then we have assistant type skills

217s

03:51

where there's human in the loop necessary, for example, in my LinkedIn writer skill, where it still follows a specific process, but I'm steering the model towards the right direction during the process. Now, again, the entire framework will be applicable to both

231s

04:04

these types of skills inside of the

244s

4:06

### 1\. Skill Building Mindset

04:06

bucket of work skills. So, let's start with the first thing, which is mindset, which is really essential to actually building good skills. So, when should you build them? What should you actually build them for? And how should you think about building skills?

246s

04:17

So, firstly, when should you build them? Now, as I said before, skills are just a way for your AI agent to remember how to do something specific. So, we should first of all build them for any repetitive task we do. Second, anytime you repeatedly give the same

257s

04:30

corrections, it could be a good signal for you to build a skill around it. Or anytime you keep repeating and giving it the same context to get a better output. Also, when we want to hand over one of these processes or tasks to someone else, which is actually a very powerful

270s

04:44

thing with these skills. We can essentially give our own knowledge and expertise on a task to someone else by embedding it into a skill. Now, secondly, one of the most common mistakes I see people make is expecting skills to work perfectly on the first

284s

04:56

try. In reality, you want to think of skills much more like onboarding an intern, or if you come from software engineering, building software. The process of building the product or training up the employee is never really finished. You don't build the first

296s

05:09

version of your pet startup and expect it to be the final product, and you don't onboard your intern in one day and expect him or her to be able to do the entire job. And skills are very much the same, only when you actually use them, observe how they work, and continuously

309s

05:22

optimize them, do you get them to a point where they actually deliver value to you. Now, sometimes that means two iteration loops, and sometimes that means five. But, the point is you have to be conscious of this and actually put in the effort to observe and optimize,

322s

05:35

instead of expecting it to work perfectly on the first try, and if not, conclude that the skill is bad or the technology isn't there yet. And this feeds into one more important thing to keep in mind, which is an error I fell into a lot when I started building

335s

05:47

skills, which is trying to automate an entire end-to-end workflow or process right away inside of one skill. So, if we have a content process like doing research, based on the research, maybe writing a LinkedIn post and a newsletter, and for each also create an

347s

06:00

image to go along with this post. We don't want to include all of these tasks inside of one skill, because we want to build small, modular skills in order for them to be most reliable and efficient. And this is basically because AI will forget skill instructions the more steps

360s

06:14

it will go through because of a concept called context rot. And it basically means the further you are in a chat, the less it remembers the initial skill instruction and the dumber the AI model gets. So again, if you come from software engineering or building

374s

06:26

automations, you want to take the MVP approach, the minimum viable product, and start simple and break it up. Now, where's the line? Where should you break it up? Now, the way I like to think about it is, if you think about automating a process or a repetitive

386s

06:39

task, start with thinking about what the smallest part of this process is that would still give you value, and only start with that. For example, in this process, only the research part would already give me value. So, only when you've built that smallest part and it

399s

06:52

works well, then you build on top of it. And even then, it's often better to build a second skill for that next part of the process, because we can use these skills inside of the same chat anyway, and we avoid the AI model forgetting the skill instructions. For example, I've

412s

07:06

broken up my YouTube workflow into a YouTube ideation skill, a YouTube title generation skill, a packaging skill, and a YouTube outline skill, which essentially are part of the same process, but I often use right after each other inside of the same chat. And

426s

07:20

in my experience, it works far more efficient if you break them up like that, because it reads the skill instructions each time you land to the

440s

7:26

### 2\. Skill Building Methods

07:26

new step in the process. So, now that we got the mindset around building skills, let me go over how to actually build skills, because there are three different ways we can build them. Of course, we can build skills by simply prompting Claude, but the pitfall with

446s

07:38

that is that unfortunately, most people take the lazy approach and choose method one, which is one-shot prompting a skill into existence. And I've yet to see one good skill coming out of that method because AI generally just needs more context in order to build a good skill.

458s

07:51

So, the second way we can build them is by actually planning out the process first together with AI. For example, in the plan mode or through a skill that helps you plan. Now, in my experience, the plan mode, which it sometimes does if you one-shot prompt a skill, it asks

471s

08:05

you some questions, Claude just takes conclusions and goes ahead and creates the skill far too fast, in my opinion, without having a full understanding of what you're actually trying to do, which often ends up with a bad skill that you have endlessly have to optimize. So,

485s

08:18

that's why I built a process interviewer skill that goes far more in-depth about asking you questions before building the skill. So, here you can see I used that process interviewer skill to help me plan building a YouTube ideation skill. Then it goes through lots of questions

498s

08:32

that I can answer in order to, as the goal, get a shared understanding about the entire process between me and the AI model before it actually starts building. Now, this is already a far better approach than this first one, and it's probably the approach you want to

512s

08:46

take when you're building something new into existence. For example, a new software, a new feature, a new product, or an entirely new process because this basically helps you think through what it actually needs to look like and get on the same page with AI. But if you're

526s

09:00

like me and you skills mostly for knowledge work in your marketing, sales, or operations, you're actually building skills for workflows and processes that you already do. And that means for that these types of tasks, I highly recommend always using the third approach, which

540s

09:15

is doing the task once together with Claude in a chat, and then ask Claude to build a skill out of that process. For example, here I just did the task of trying to scrape some of my LinkedIn posts to find potential leads for my AI offer. So, I just went through the process. I

555s

09:30

want you to scrape the most recent 10 posts of my profile using a specific connector. Then I asked it to remove duplicates. Then I asked it to qualify these against my ICP. Then it made a mistake, so I corrected it a bit. Then I asked it to scrape some of the profiles

570s

09:45

to get more information about the qualified leads. I corrected it again with what data points I want. And then after I corrected it a bit, it gave me a list with the post engagers with the scraped data. Then I asked to build a scale out of the process we did

585s

09:57

together. Now, the reason this approach works best for most knowledge work is because most of us can't actually explain the work we do every day. Uh there's even a name for this. It's called Polanyi's Paradox, which comes out of a book from Michael Polanyi,

597s

10:11

um a scientist who basically studied how expertise works. And what he found is that the better you get at something, the more it becomes automatic, and the more knowledge you have that you can't actually put into words. Or as he puts it, we know more than we can tell or

611s

10:25

articulate. So, when you're trying to plan for a skill for work you already do, just by answering questions like with the process interviewer, you end up with describing a process that doesn't really include maybe the edge cases and all the little rules that you can

625s

10:39

only articulate when you see them. That's why doing the task once with Claude works so much better because instead of trying to remember and explain your process or all your qualification criteria in this case, you just do it, you correct Claude, and Claude understands by actually going

639s

10:53

through the actual steps, the corrections you make along the way, and the edge cases you never thought about articulating. So, in short, it's just far easier to correct Claude when it does something slightly wrong than explain your whole process from a blank

653s

11:06

page. So, generally, for most knowledge work, I always recommend to go with this option. For me, it's worked by far the best. It's probably the one where you also spend a bit more time than the other ones, but it's completely worth it. And it's going to save you time in

666s

11:18

the long run because you end up with skills that are actually functional. Now, there is, of course, a fourth way, which is actually using someone else's skill, some skill that you found on a marketplace or from someone else. We have, for example, many of our skills

678s

11:29

listed in my AI accelerator, and this can be a great method too. Um but of course, these skills won't apply to your specific workflow, your specific connectors, etc. Those are the generally need to be adapted. So, if you use someone else's skill, you still need

689s

11:43

to adapt it, which means you either have to use the plan mode or um use it yourself and correct it to adapt it to your specific needs and your specific workflow. But it can be a great method too to get to some good skills fast. So,

703s

11:56

### 3\. 7 Skill Best Practices

11:56

now that you understand how to think about skills and how to build them most efficiently, let's look at some best practices for structuring the actual skill files and what separates well-built skills from bad ones that are not actually useful. By the end of this

716s

12:09

section, I'll also show you a skill that uh automatically helps you apply all of these best practices to your skills automatically or uh to optimize your existing ones. Starting with the two most fundamental best practices, firstly, how to structure the skill.md.

729s

12:23

Now, the key for the skill.md, and this is according to all the best practices and guides from Anthropic, is to keep the skill.md simple, clean, and straight to the point. The shorter and clearer it is, the more efficient it's going to work. So, the purpose of the skill.md is

743s

12:36

to only have the trigger, the steps of the process, and the routing to the context files. Nothing else. Anything else bloats the skill.md and makes it works uh less reliably. So, everything else should either be taken out or added as a reference file in the skill. So,

756s

12:51

the three common problems to avoid, which are very common, is firstly, of course, not having a too large uh scoped uh skill, which I talked about before. Um but just having one task inside of one skill, not a entire end-to-end workflow. Second, any other context,

771s

13:07

like output examples, extra context, uh maybe prompts, should not be added inside of the skill.md, but always added as a reference file in the skill. And your skill.md just routes to those reference files in each of the step. And thirdly, a common problem is with AI

787s

13:23

writing the actual skills is that it often leads to a lot of unnecessary filler words and bloat inside of the skill that I'm reading. For example, we here we have a win-loss analysis skill that I created a long time ago. I wasn't aware of these best practices. You can

803s

13:36

see there's lots of data living inside of this skill that shouldn't be living there, and therefore it's also really long. But this can be reduced to a much smaller version, and all the extra context should be living in the reference files. Well, if you look at

816s

13:48

the LinkedIn writer skill, it's straight to the point, lays out the steps, routes to the right reference files in each of the steps, and is short and straight to the point. So, in order to avoid this, what I always recommend adding as an additional instruction when building

828s

14:02

your skill is something like the following prompt. Keep the skill that I'm reading steps short and direct, write each step as a plain instruction, etc., etc. Now, all of these skills for all of these best practices that I'm going to cover uh will be available for free in the

842s

14:15

first link in the description below. Now, these are really essential best practices to follow, and uh surprisingly around 90% of skills on the internet don't apply uh even these essential uh best practices, but let me cover a few more. Firstly, the trigger. Now, skills

855s

14:29

are of course always human triggered with the slash command, and then of course they can be AI triggered. This description of the skill is something the AI reads always, and according to that description, it may decide to use a skill whenever it thinks appropriate.

869s

14:41

For example, my video outline builder uh it has a description here. This is basically what the agent always reads, and whenever it identify that I maybe do a brain dump and I want a YouTube video outline, it may decide to run this skill automatically. Now, many people don't

881s

14:54

actually notice, but it's actually possible to turn this AI trigger off, and this is what I've been doing more and more with my own skills, taking out these AI triggers, because I tend to notice it starts invoking and using these skills when I don't necessarily

894s

15:06

want them to be used, and it and it does cost some tokens too if it has to read the description of all of the skills inside of the chat each time. And whenever I use a skill, I use the slash command anyway. So, firstly, you want to actually think about this, because if

906s

15:19

you don't want the AI to actually automatically use the skill, all you need to do is just adding a simple prompt, which again will be in the same resource in the first link in the description below, something like make this a human triggered skill only. I

919s

15:30

don't want Claude to auto invoke it. And if you do this, you'll see something like this, and it will never be auto triggered again. Now, the next one has to do when you use skills that use connectors, MCPs, or do extensive research, which is a very common use

930s

15:42

case. And using connectors and doing research is one of the biggest token burns for AI. And the problem with this is that the way skills work is that whenever you use a skill, for example, at the beginning of a chat, Claude reads that skill, and of course has all of the

942s

15:56

instructions and the steps fresh in mind. But for example, when I have a YouTube ideation skill that first does extensive research on the internet and through some tools like VidIQ to find a potential new topics for my YouTube videos, it burns a lot of tokens inside

956s

16:10

of my context window, and this means that often whenever it's done this initial research or connector step, it is already burned a lot of tokens. This means Claude is already a lot dumber in this chat, but more importantly, it might already start forgetting some of

970s

16:22

these skill instructions it read at the beginning of the chat. And this means if you have follow-up steps after the connector or the research, they're going to work far less efficient or not work at all. For example, if I have something like, "Based on the research, you should

982s

16:35

now come up with good title suggestions," it's already going to significantly impact the performance of those results or that second step. So, how do we solve it? Firstly, you want to ask yourself one question. Do you really need the connector or the research, or

995s

16:48

can it live as a static document or information inside of the skill? Because if you're actually getting data that doesn't need to be up-to-date, a far more efficient way to add that data is as a reference file in your skill, and it will burn much less tokens. And if

1008s

17:03

you do actually need it because you need up-to-date info, for example, my YouTube research, I need the latest data on the newest YouTube videos, what you want to do is actually make sure that the skill uses sub agents that uses the connector or does the research because sub agents

1023s

17:18

can do that same work but don't populate that context window. For example, here my title ideation skill that first does research on YouTube looking for recent title patterns that work well using a connector called VidIQ. I instructed it to do that through uh sub agents here.

1038s

17:35

So, when I ran that skill here, you can see it ran eight sub agents that uses the connector to do research on YouTube and then continues the process based on what these sub agents found. And I've noticed a big performance increase in the second step of this process when

1055s

17:50

it's suggesting the actual titles uh for this video. So, again, highly recommend adding that uh sub agent instruction in skills where you use connectors or do research. The creator of Cloud Code just tweeted something about this too where he says that in the next version of

1070s

18:04

Cloud Code, sub agents will be running in the background by default for these types of things exactly to attack this problem. Again, you can easily update existing skills with this instruction or build new ones uh by using a prompt like this, use the skill creator skill to

1084s

18:17

update uh this skill so it keeps connectors and research out of the main context, have the skill uh route the connector call or research to a sub agent. Again, this prompt will be available together with all the other uh prompts in the free resource. Then the

1097s

18:30

next best practice is to add a self-improvement rule to the skill so it essentially allows the skill to auto improve itself while you're using it. For example, here my LinkedIn writer skill, I have this self-improvement rule in the skill.md which basically says,

1110s

18:43

"Watch for two signals, the user corrects an output or the user explicitly likes an output. On either signal, ask, 'Should this become a permanent update to the LinkedIn skill?' And if yes, it'll use the skill creator skill to automatically update the skill

1123s

18:57

right away. So, basically, whenever I make a correction, adding a an edge case, or I like an output, it can automatically save that right away. Now, I recommend having this confirmation question just to make sure that it it's a change you actually want to apply to

1137s

19:08

the skill, but you can also make it do it automatically. For example, in that same title ideation skill and chat that I showed, I have that same rule and when I chose two titles that I liked, it automatically asked me, "Want me to log these two formats as saved examples in

1148s

19:23

the title ideation skill." Now again, can be easily added to a skill by just giving Claude a prompt with something like, "Add a self-improvement rule to this skill anytime I correct your output during the process or get an output I I explicitly like, ask me whether that

1163s

19:37

should become a permanent update to the skill." So again, simple one that can really help you improve skills the more you work with them. Now the next best practice that you want to apply is to make sure you have progressive disclosure of your reference file. Now

1177s

19:49

this might sound complicated, but it basically means to only use a context file when it's required. So if you have a skill with lots of reference files, you want to make sure that the skill only reads the relevant reference files at each of the steps and not all of the

1189s

20:03

reference files at the start of the process because because again, it pollutes the context window and it also often leads to worse outputs because it already forgets a lot of this context in step four, for example. So again, you can see my LinkedIn writer skill in each

1203s

20:16

of the steps, I specifically mention the specific reference files it has to read before executing that step. And I do that for each of the steps. So again, you can see when I run this skill, it only reads two of the files when starting, my ICP and what we do. In the

1216s

20:31

next step, it reads another three that are most relevant for this step and in the step after, it reads another one. So I recommend thinking about it like this, when you're building a skill, think about which reference files or context it most needs in each step of the

1231s

20:44

process to get the best output. And again, you can add in a simple prompt like, "Use the skill creator skill to update this skill or to build the skill so it uses progressive disclosure for reference files. Map each reference file to the specific step where it's actually

1244s

20:57

needed." And here's of course where you can specify that in more detail yourself too, of course. Now again, it might sound like a small thing, but in my experience, for example, in this LinkedIn process, reading the hook template document right before the step of suggesting hooks

1257s

21:12

really improved the outputs a lot instead of the model reading this this document all the way at the start. And then the last one is when you have a scale where you have a human in the loop, which I recommend especially for scales with more steps to make sure you direct and

1272s

21:25

steer the model into the right direction. And that is to give multiple suggestions when you have human in the loop. Now, this sounds stupidly simple, but it makes a huge difference in how efficient you can work with AI in my experience. For example, again, in that

1285s

21:38

LinkedIn repurposing scale, I usually go through a step-by-step process of thinking through the angle, then the hook, then the writing framework, and then the post. I make each step of that process a human in the loop, so I make sure I steer it into the right direction

1298s

21:51

before writing the actual post. And then in each of the human in the loop steps before goes into the next step of the process, I instruct Claude in the scale to give me five or 10 variations or options immediately, as you can see here. And this simply means

1311s

22:05

there's a far higher likelihood there's one that I actually like. And second, if you don't do this, what you tend to have to do is constantly prompt Claude on why the angle is not good or why the hook is not good, what you're looking for, etc. This simplifies the process a lot. It

1325s

22:21

takes a lot of the friction out of this process, and in my experience, just makes it far more efficient to work with AI. So, you can see I apply this to each of the steps in the process. Same, picking the writing framework, it suggests me a couple of writing

1341s

22:33

frameworks. I choose the one I like most. Then I pick my hook, and from there it actually writes the LinkedIn post. Again, can be easily embedded or updated in an existing scale by just using a prompt like this. Use the scale create the scale to update the scale, so

1353s

22:46

every human in the loop step gives me multiple options to choose from. Again, prompt will be available in the free resource. And like I said, if you

1366s

22:51

### My Skill Builder Skill

22:52

automatically want to apply all of these best practices when building a new scale or updating your existing scales, we've also built our own skill builder skill that applies all of these best practices automatically whenever you use it. You can use it

1372s

23:05

anytime you build a new skill out of a process you've done once in a chat, or you can use it to optimize your existing skills. For example, here I did it to use the Vana AI skill creator skill to optimize the title ideation skill. And you can see it then gives me a button to

1385s

23:18

update the skill, and here's the changes it made. It applied basically all the best practices that I covered before. It added in sub agents, a self-improvement role, it disabled auto triggers, and split the skill MD and the reference files. So, if you're interested in that

1398s

23:32

one, it's available in my AI accelerator in the first link in the description below together with all the other skills me and my team are building out and that I showed in this video for all business departments. We also have unlimited one-on-one live tech help. We have

1412s

23:43

beginner to advanced cloud courses and multiple weekly Q&As with me and my team. So, if that's interesting to you, definitely check it out in the first link in the description below. So, now that we've covered mindset building and

1423s

23:52

### 4\. Testing Skills

23:53

structuring, you're already being able to build far better skills than most people out there. But, there are two important things missing, of course, which is testing and optimizing. Now, firstly, for testing, this is again a step most people skip over, but it's

1433s

24:05

actually really fast and easy to do and is a vital step in my opinion to do right after you've built the skill. And the reason is because inside of the skill creator skill of Anthropic, they have a built-in eval feature, which just means basically a testing feature. Now,

1445s

24:19

without going into the technical details, what it basically does, it runs the skill through a couple of sub agents that are unbiased to test the skill on the criteria you define and then gives you a report with the results and possible suggestions or fixes to the

1459s

24:33

skill. For example, here I ran the eval or the test against the LinkedIn writer skill, and I said use the skill creator skill to run an eval using three sub agents, test whether the skill functions the way it's supposed to according to the goals and steps laid out in the

1473s

24:46

skill.md. Does it execute the process in the right order? Does it load the reference files when it should? And does it call the connector correctly? And I gave it a test case to run this test upon. So, in this case, a specific YouTube video to run this skill against.

1486s

25:00

It then, of course, used Entropic skill creator skill because they have the built-in eval or testing feature. It then basically ran the skill with three different sub agents, as you can see here, and it will then give you a verdict and a full report on the test

1500s

25:13

results. So, in the report, you can see the outputs of the test, the benchmarks, so you can see 100% pass rate. You can see each of the steps where it failed, where it didn't, but it did give me some small adjustments I could apply to this skill to make it even better. And it's

1513s

25:28

just a nice and easy way to know that your skill actually functions the way it should function, and if it doesn't, you can adjust and make lot adjust the skill really fast based on the suggestions it gives. Now, these eval features are extremely popular in the developer and

1528s

25:42

software engineering community, but it becomes a bit trickier for skills in knowledge work. And the reason is because these evals work best, of course, when they have hard and well-defined criteria to run against. But for many knowledge-type tasks, output quality is not always easily

1542s

25:57

verifiable or quantifiable because it has a lot to do, of course, with taste and subjectivity. For example, testing my LinkedIn writer skill on copy is very subjective and has to do with taste and is therefore hard to quantify. But what we can do, even if we don't have

1557s

26:12

quantifiable one, and is what I recommend to always do immediately after building the skill, is to test the skill functionality because this is quantifiable. We essentially just test if the skill functions the way it's supposed to according to what's laid out

1572s

26:26

in the skill already, the goal, the steps, the reference files, and the connectors. So, again, the prompt I will make sure to put in the free resources, too. And then, if it's necessary, you do want to define the test case, so you can actually run a real test on this skill.

1586s

26:41

Otherwise, it'll have to make something up entirely. Now, of course, you can get a lot fancier here if you actually define hard criteria that are verifiable. That's where we can start using auto improvement loops like Karpathy's auto-research framework, for

1601s

26:54

example, which I've uh covered exactly in one of my previous videos on how to use, uh which I'll make sure to uh put in the link in the description below, too. Essentially, what it does is similar. You can give it a criteria or goal to reach, and then it keeps testing

1614s

27:07

and making changes until it reaches the goal. But again, for most knowledge work, it's hard to have hard and well-defined criteria to actually run these loops against. Uh that's why I won't include it in this video. But if you do have a skill with hard uh

1627s

27:20

criteria and and quantifiable criteria, and you want to optimize like that, make sure to check out my video because it can speed up that iteration improvement loop a lot. Which brings me to the last point, optimization. So again, assuming

1640s

27:29

### 5\. Optimizing Skills

27:31

you mostly use these skills for knowledge work that are hard to quantify, the best way to actually optimize these skills is by actually using using them. As I said before, just like with uh building software software or onboarding an intern, you often need

1651s

27:44

a few of these iteration loops before it actually really becomes valuable. And optimizing and improving really consists of three things. First of all, not expecting it to be perfect right away when you just build it. Two, actually using it, even if it doesn't work

1664s

27:58

perfectly yet on the first few tries. And thirdly, actively putting in the effort to uh observe and optimize. Now, a few simple things you want to look out for and be aware of is firstly, if you see that the skill doesn't work the way it's supposed to work, often one of the

1678s

28:12

most efficient ways is to first ask Claude why this happened. Uh because often there's some unclear instruction or error in the skill or reference file itself, which Claude can very often spot itself. Uh now, once you've done that, you can of course then update the skill

1692s

28:26

based on the suggestion Claude gives. You can also rerun an eval or a test again if you see it failing to test its core functionality. And second, which is more often what you see, it did actually follow the process, but you do have to correct the model output, or the

1706s

28:41

suggestion is just not good enough, or maybe there's an edge case that you hadn't thought of when building the skill. Um but it did actually execute it correctly. That's when you really want to start optimizing the skill and want to add new rules to the skill. Again,

1721s

28:53

this is really part of that optimization loop, uh, of think again of onboarding an intern. All these little rules and things about the process that live in your head, but are hard to articulate, they really come out when you use the skill more and more. So, ideally, slowly

1733s

29:07

but surely, your skill gets updated with more and more corrections, decision-making frameworks, and rules. That's really how these skills get good. Now, ideally, that self-optimization instruction that you've added in the structuring part will automatically

1747s

29:20

suggest these updates to you after you're using the skill, um, but you just want to be aware of this because it might not always work. And then lastly, for many knowledge work, uh, type skills and tasks, the best way for AI to improve outputs is by learning from real

1760s

29:34

examples of what good looks like. For example, with a LinkedIn writer, good LinkedIn post examples is one of the best ways to improve the skill. So, you want to actively try to save each good output the skill generates back into an output example inside of the skill.

1774s

29:49

Again, uh, the self-optimization rule will, uh, prompt you to do this automatically, but again, it's good to be conscious of this because sometimes it might forget it or not do it. And that's really it. You want to just start using and observing and improving.

1789s

30:02

Again, you want to be a bit patient. Building good skills, especially for knowledge work, requires time and iteration loops. It will feel like work at the start, but again, have the onboarding analogy in mind. It's an investment in the future, uh, because once you have them, they can be

1802s

30:16

extremely powerful and really start automating work and freeing up your time. And again, if you want access to, uh, our skill, create a skill that applies all of these best practices automatically, and get access to all of the other skills me and my team are

1816s

30:27

building out across all business departments, definitely check out my AI accelerator. We also give you unlimited one-on-one live tech help and, um, full beginner to advanced cloud courses and multiple weekly Q&As with me and my team. So, if that's interesting to you,

1827s

30:40

check it out in the first link in the description. If you want the prompt templates that I showed you before to apply these best practices, you can check out the second link in the description. And if you want to learn about the eight most practical general

1840s

30:51

skills that are useful for anyone without customizing, you can check out the video here above.

1851s
