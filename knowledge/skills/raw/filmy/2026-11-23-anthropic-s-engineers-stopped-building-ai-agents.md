\[data-radix-scroll-area-viewport\]{scrollbar-width:none;-ms-overflow-style:none;-webkit-overflow-scrolling:touch;}\[data-radix-scroll-area-viewport\]::-webkit-scrollbar{display:none}

0:00

### Intro

00:00

Entropic's own engineers said that they have stopped building new agents for every single task. And that sounds a bit backward until you actually see what they started building instead. Here's an analogy \[music\] that they used. So think

0s

00:11

of the computer you're using right now. The chip powering that computer is the AI model, while the operating system you use to harness that chip is the agent. And the apps you install on top of your OS are the skills. And if you want your

11s

00:24

computer to do something new, you don't actually go and buy a new computer every time, right? What you do is you just install an app and all of a sudden it can do things it couldn't do a minute ago. And so that's the same idea when

24s

00:35

you let your agents use skills. And you might think you already know everything there is to know about skills, but now that it's been a full year since skills were first released, and yes, my friend, it's only been a year, they're now one

35s

00:46

of the few AI features that have pretty much stood the test of time. So if you master them, you will be using AI and agents better than 99% of people. So today I'll take you through six levels of agent skills so you can stop babysitting a pile of half-trained agents. You'll know that skills are not

46s

01:01

just SOPs and written instructions, and you'll use skills so dangerously well that you will head into the next year ahead of everyone still trying to build ineffective agents. And if you're new, my name's Jay. I spent over a decade

61s

01:13

working with brands you probably know, have been in AI since my masters in data science, and now I'm leading our AI business in one of the largest AI communities globally. Now a lot of people think that the way to get more

73s

1:20

### Agents vs Skills

01:23

out of AI is to build more agents. In fact, it's become sort of a flex recently to say in platforms like LinkedIn that you are orchestrating a fleet of hundreds of agents. But Barry Jean, one of those Entropic engineers, said they used to think that too until they found that in a code the agent

83s

01:38

underneath is actually more universal than we thought, which just means that one general agent, like Claude Code for example, can already do the work in several fields. And what's missing usually is just your own expertise, and

98s

01:51

that is exactly what skills give it. So in today's age, the fewer agents that you have in principle, the better. Because you can sort of liken this to being a manager. You probably would rather manage a small core team of A+ people than 100 people because 100 digital employees is just really

111s

02:07

difficult to manage, especially if they don't have the right skills. So to take a step back, what actually is a skill? Well, in Barry's words, they're essentially just folders. And the key thing within that folder is this text file that is called skill.md, which stands for a markdown file. At the top

127s

02:23

of that markdown file is the name of the skill as well as the description of the skill. That's probably the one that matters the most in this folder because it is what Claude matches your request against just to decide whether to use

143s

02:35

the skill or not. So if the skill folder is a toolbox, then the name and description of the skill is sort of the label outside of it, which Claude then uses to decide if it will even open that toolbox and read the contents or not.

155s

02:48

And within that folder, usually people write the steps for the job in plain English. And you can also, of course, add other files too, like examples, templates, or even custom software that is specific to that skill, which we'll

168s

02:59

go through in further levels. So going back to the idea of having many good skills instead of many agents, Anthropic actually showed this really useful visualization. And at the core of this chart is the model. And we all get the

179s

03:11

same options there pretty much. But the second layer, which Anthropic calls the agent harness, is in its essence just a set of system prompts, so literally plain English instructions that Anthropic themselves adds whenever you use Claude code. So whenever you open a new chat with Claude, those system

191s

03:26

prompts are actually pre-injected into that chat the moment you send your very first prompt. And apart from Anthropic's own harness prompts, that layer also usually includes your own context, like for example, your Claude.md files as

206s

03:38

well as your agent's memory. In the third layer, of course, are the skills, which are the folders or data that your agent can plug into to get really good at things. Now what these Anthropic engineers are essentially saying is two

218s

03:49

things. First, when they say don't make a lot of agents, in practice in Claude code, that usually means that you don't need to make a lot of workspace folders, which are those folders that you see on the left sidebar. Those can essentially

229s

04:02

represent the agents that you make, each with their own separate Claude.mds, which are their instructions files, as well as their own set of memory files. In fact, I do this too. I just have this one workspace folder called Robo with

242s

04:14

every single file that Claude code makes for me. And last I checked, if I go to my second brain system visualization in here, I actually have now 600,000 files in here. And second, with just that one agent, you can actually skill max it,

254s

04:25

which is basically just loading it up with really good skills and just focusing on honing and refining those skills that you use a lot instead of having to set up a separate agent workspace that you will then have to train up again in order to become a really good agent. Now, skills have

265s

4:37

### How they changed in a year

04:38

changed a lot since they came out. And like I said, they actually launched in October of last year, so a little over a year ago, which in AI terms is a pretty long time. And the first big change with skills is that they are actually now an

278s

04:49

open standard. So Anthropic led the charge here. And since it became an open standard, over 70 AI platforms, including ChatGPT, Cursor, GitHub Copilot, these platforms have all taken on the same format, which for you means that a skill you build for Claude can work in other tools too. So that goes

289s

05:04

back to the point that if you get really good with skills, then that will pay dividends for you down the line even if you switch providers. The second change is the way that we use skills because skills started out as SOPs or standard

304s

05:16

operating procedures. And in the beginning, a lot of people just used them to write out a list of steps for the agent to follow. But now they can actually be much more than that. So in this next part, I'll go through how to create them, how to best use them, and how to level up your skill in using

316s

05:29

skills across multiple levels. Now, level zero is writing a skill yourself.

329s

5:31

### Level 0 - By hand

05:35

And I call it level zero because I never recommend this to anyone. If you open up Claude, this is run by an AI agent, so you can just ask the AI model to write out skills for you honestly. So I'm actually just going to skip this and

335s

5:43

### Level 1 - Skill Creator

05:46

bring you straight to level one, which lets you use Claude to create skills for you using Anthropic's best practices. And this is all done using a skill that comes with Claude code that is called Skill Creator. And Skill Creator is

346s

05:58

basically Anthropic's own free skill. And in the Claude app, it is already listed and available from the get-go. Then you just tell Claude to use the creator skill every time that you ask it to create new skills, and to do that by

358s

06:09

default, so that every skill that you create from then on will adhere to the best practices that Anthropic themselves are writing. So if you run a consultancy, for example, you could say, make me a skill that turns my call notes

369s

06:20

or transcripts into a one-page proposal, and you can also include in there the best proposals that you have ever sent and created before so that it can copy and learn from your layout and tone. And if you've already mentioned to Claude to

380s

06:31

use skill creator in order to create all of your skills, then it will look at those best practices first before it writes out and builds your skill for

391s

6:38

### Free PDF guide: every prompt in this video

06:38

you. By the way, as usual, I've put all of the prompts and resources in this lesson into this one PDF guide, which you can just grab below, send that to Claude, and just pick out the nuggets that can improve your setup by asking

398s

06:49

Claude to do it. So that's just below if you need it. Now that level assumes that

409s

6:51

### Level 2 - Skillify

06:53

you already know the skills that you actually need on the day-to-day, but in reality, a lot of the animations that we need actually come up as we do the work itself. So level two then is how I recommend most people create their

413s

07:04

skills, which is essentially to do it once, then skillify it so that the next time you do this same task, it is already automated at a certain degree. Because if in level one you are describing the job, then level two is you do the job with Claude once, and at the end of that session, you just tell

424s

07:19

Claude to make it into a skill. So for example, a good way to start it is with a prompt like this where you say to Claude that you're going to do this task together once. Make sure to watch how we do it in every correction that you make

439s

07:30

because at the end I want you to turn this session into a skill using skill creator. Then you work through that task, correcting Claude the way that you would with an intern, for example. And at the end you just say to turn what we

450s

07:40

just did into a skill. And because its own instructions say to pull the steps and your corrections straight from the chat, then it can do that no problem. And the next time that you do that same task, you already have the process

460s

07:50

automated. And the second time that you do that task and you provide more edge use cases to Claude, then it's able to refine that skill further so it becomes more and more polished and attuned to the work that you do. And this level is

470s

08:02

exactly how I and a lot of other advanced users of Claude whom I know actually create and refine their skills. So for example, the animations that you're seeing in this video, because I need to do them a lot, obviously, then I

482s

08:12

have a skill called animate, which I just continuously refine every time that I give feedback to Claude on what not to do when it comes to these animations. And that's how I get mostly good results every time that is also consistent in

492s

08:23

the design across our several videos. Now, quick one before we dive further. If you want your business to earn more and work better with AI agents, that is exactly what we help people do inside the Robo Nuggets community. Inside you

503s

08:35

get the Claude Code Masterclass where you go from never having touched Claude Code to running parts of your business with your own team of agents. We also now have the AI Content Accelerator and it basically sets you up with an AI

515s

08:45

content team that helps you grow your marketing and your following. You also, of course, get access to Rubric, which is our own set of custom software for working with agents, including the editor that cuts and animates this very

525s

08:56

video. And on top of all of that, you're in a room with a great group of AI business owners. And here are just a few of the wins that our members have been sharing lately. So, if you're running a business and you want to grow with AI

536s

09:06

and automation, then check out that community just in the pinned comment below to see if it's a good fit. All right, back to it. Now, even though

546s

9:11

### Level 3 - Screen recording

09:12

level two that walk through with Claude is probably the most common way by which a lot of users, including advanced ones, teach Claude how to create skills, there's actually other levels by which you can create these skills. And level

552s

09:24

three is a good example of that because it is specifically for the jobs that are a bit more visual because you may have some tasks where you need to click around your computer and it's actually easier to show Claude than to explain it

564s

09:35

via words. And this is level three, which is recording your screen. So, in the Claude desktop app, you click the plus button in the message box here and click record a skill. Then you click start recording, do the task, and click done. And the key here, by the way, is while you are recording, you can

575s

09:49

actually talk it through the same way that you would train a new hire, for example. Then once you have that screen recording, including the audio of what you said during that training process, then Claude just reviews that recording

589s

09:60

and proposes a skill which you can now save. So, for example, every week you need to log into a supplier's website, which is not MCP enabled, so there's no connectors to Claude, then potentially what you can do is to just yourself

600s

10:11

doing that once, talk to which buttons you click and why, and give that to Claude so that it can learn how to click those buttons through itself and drive your browser if you want to automate this part of your business. Now, as I

611s

10:21

### Level 4 - Beyond steps

10:22

mentioned, a lot of people think skills are just instructions or written steps, but level four is actually understanding that skills don't have to be a list of steps at all. And here are different types of skills that I use all the time.

622s

10:33

The first specialized type of skill is what I call a database skill, where the skill is basically a shortcut that you have that contains links to your own data. So a good example is creating a database skill for your customers, because if you run or serve a small business, you can actually make a

633s

10:48

database skill which just points to the different information, purchasing history, as well as communications that you have for each and every customer that you serve. For example, for this database skill that we have, what it is in essence is just a folder which includes some links around information

648s

11:02

for each customer that provide background around things like what they purchased before, what are the communications that we have as a brand to them, what their customer lifetime value is, and so on and so forth. And this is really useful if you want Claude or your agent to have more personalized

662s

11:17

context with these customers that you have, because if you're an e-commerce brand, for example, then this way if you have a database skill pointing to your customers, you just invoke that skill in your automations, then Claude will be

677s

11:27

able to find out the information around those customers to provide more personalized feedback or communications to each of them. Then you also have artifact skills, which are basically skills that create artifacts for you. So usually these contains design systems like your brand's colors, your fonts,

687s

11:42

your layouts all in one place. So we definitely have our own artifact skill, which is how we create all those PDF guides automatically using Claude. Every single one of those is created by Claude and it comes out on brand because of

702s

11:53

this artifact skill. Then we have definition skills, and these are usually really short skills which just pin down what you mean by a word. So for example, I have a skill called slash wildcard, which just tells Claude what I mean when

713s

12:05

I ask for wildcard ideas, which to me is really useful if you don't want to constrain your agents and your models, which we'll get to on level seven. And then there's also other one-liner skills, like a popular one called GrillMe by BadPoka, which is just a few lines telling Claude to interview you

725s

12:19

about your plan one question at a time. So the point is a skill can be as big as a library or even as small as one sentence. Now level five is using skills

739s

12:26

### Level 5 - Borrowed skills

12:28

that other people have built because honestly because of how popular Claude Code has been, plenty of the ones that you probably want are already out there for free. The first place to look is Anthropic's own marketplace, which are right there with your skills in the Claude app. And there's a whole

748s

12:41

directory that you can browse there too with skills from their partners like Notion, Figma, and Atlassian. Now apart from the official ones, there are also skills that other people share. And because skills are an open standard now,

761s

12:52

skills made for another tool like Codex or Cursor for example usually works in Claude as well. One popular directory is skills.sh, which is from the guys at Vercel, and they just rank the skills based on the number of installs. Now the

772s

13:05

best way to use these directories in my view is instead of browsing them yourself, you can just tell Claude the directory of your choice and have it browse those different skills for you and recommend which ones apply for your

785s

13:16

setup. Now just note that you should use skills only from the sources that you trust. So before you install anything, always have your agent check it first to make sure they're safe before you use them. And generally even if you get

796s

13:26

these skills from online, it's actually usually better to just tweak them for your own setup and even personalize them so that they can fit your own setup. And

806s

13:33

### Level 6 - Smarter models

13:34

now we go to level six, which might sound a bit strange after everything that we've just covered. And it is occasionally using Claude with no skills at all. So this comes straight from Boris Journey, who is the creator and technical lead for Claude Code. In this interview, he even said that every six

814s

13:49

months you should delete your Claude.mds, delete your skills, your hooks, and see what the model does because it might just surprise you. Now I probably won't recommend for you to start deleting your files on your own, but essentially what he's saying here is that with the advent of these new

829s

14:03

smarter models like Fable and Opus 5.5, they're actually finding that with most people's setups, the very specific and detailed instructions that a lot of people's skills have built up over time is actually sometimes hamstringing the

843s

14:15

output of these smarter models. And so what he's saying here is that for these newer models it's probably good to try running them without skills just to see what their maximum capability is the moment that you don't constrain them

855s

14:27

with so many specific instructions. Now the good news is you don't have to delete your cloud.md or your skill files for this. You can just send a prompt like this or if you're testing it out for a particular task you just run it

867s

14:38

once with the skill that you have and you do another run without the skill and just compare if it is actually better or not. And like I mentioned in the previous level I have this definition skill called wild card which I use a lot

878s

14:49

for example with these video animations because even though I would like to see the video styles that we have agreed on already that are baked into the skill actually sometimes want the model to surprise me a bit with different styles

889s

14:59

that it will come up with and more often than not that actually results to really good styles that I myself haven't thought of to provide as an instruction before. And this whole idea by the way of no skills it's sort of like that meme

899s

15:10

with the bell curve where at the start you keep things simple and in the middle as you start to use more skills you pile on all of this knowledge and specific steps and by the end you realize that it didn't probably need to be that complex

910s

15:22

because if a skill for example holds your own operating procedures then that SOP might be built on old beliefs and on what the models could do back when you wrote it and as newer models get launched they actually can sometimes do

922s

15:34

more than we even think to ask for. So instead of helping you become more ambitious your skills can actually end up holding the model back. In fact Boris even has a name for this which is hobbling defined as when the model could

934s

15:45

do something and you're just probably getting in its way. In fact this idea of

945s

15:48

### Wrap up

15:50

hobbling was so prevalent in the cloud code team that they actually cut cloud code's system prompt by 80% because they realized that a lot of the instructions and system prompts that they applied for older models simply do not apply with

950s

16:02

the level of intelligence that the current models already have. So that is how you use skills a year after they launched and why having fewer agents with really great skills is probably a better idea than having hundreds of different agents that you need to manage every time. Thanks for watching till

962s

16:16

till end and I usually do sessions like these where I just talk about how to use AI better for your business. So if that's your thing, then feel free to subscribe below. I'll see you next time. \[music\] Cheers.

976s
