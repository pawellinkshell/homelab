0:00

### Intro: Why Your Skills Are Failing

00:00


So when Claude opens a long reference file inside one of your skills, it doesn't always read the whole thing. It runs a head--on command, which basically reads the first 100 lines only to work out whether the reference file is going to add any information that it actually

0s

00:15

needs. So if your important rules sit after line 100, as far as Claude's concerned, they actually don't exist. Now, Skills launched early this year, and we all learned how to build them properly with good descriptions, total lines under 200, reference files

15s

00:30

separated, and writing them like a set of instructions. But the rules have now completely changed. If your reference file is over 100 lines and contains no contents list, then the chances of it being used are actually low. And Anthropics even updated their best

30s

00:43

practice guide with six more rules like this one, and they apply to every skill you've already built. So get these right and your skills will give you far more consistent results whichever model is

43s

0:53

### 1: Content Lists

00:53

running them. So number one then is putting a contents list like an index at the top of any reference file that is over 100 lines so that claude can read the whole file or literally just jump straight to the section it needs. So Anthropic's own example is an API

53s

01:07

reference here. So contents at the top. Then we've got five different lines. So we've got authentication and setup, core methods, advanced features, error handling patterns and code examples. Then the sections come underneath it for each of those sections. So you can see

67s

01:20

authentication is set up here. All you're going to do is go into claude code or co-work which is now actually merged with chat. So we've got claude code or chat. And you're going to go through every skill in your claude/skills folder. You're going to

80s

01:32

find any reference file over 100 lines and you're going to add a contents list at the top that matches its headings. It's as simple as that. Now for number

92s

1:38

### 2: Degrees of Freedom

01:40

two, this totally changed the way I think about skills. So before I treated every skill as having the same level of detail, giving the same precise instructions where I could, but in reality business processes aren't as black and white as that. Anthropics say

100s

01:54

the detail in the skill should depend on how fragile the task is and how much it varies. So they call this setting appropriate degrees of freedom and there are three different levels to this. So high freedom is plain instructions and their example is a code review process.

114s

02:08

So, it's going to check the structure, look for bugs, suggest improvements for readability and maintainability, and then check it's going to follow the project conventions. Now, there are lots of good ways to do a code review, and the right one depends on the actual

128s

02:21

code. So, Claude gets the goal and is actually able to work out the rest. The models are intelligent enough to work out how to achieve those goals. And if you're not a coder, you're a business owner, that might be reviewing a sales call or drafting a LinkedIn post where

141s

02:33

we've got high degrees of freedom. It's plain text and the approach can be ambiguous. So medium freedom is a template with different settings in basically. So they've got this template down here and we set up the different settings. So it can be including charts

153s

02:46

true or false and the format could be markdown, it could be HTML, it could be something else. So it's basically with medium freedom a preferred shape, a template with some variation allowed or some variation is absolutely fine. So that might be your weekly client report

166s

02:60

for example versus low degrees of freedom where basically operations are super fragile and errorprone. We need to be super consistent and a specific sequence must be followed. So think of low degrees of freedom as an exact command. So their example here is a

180s

03:12

database migration and the instruction here is to run exactly this script. Don't change the command. Don't add flags. And for you that might be anything touching money or deleting things. So it might be raising invoices, issuing refunds, removing members. These

192s

03:26

are things where we want it to have strict adherence and therefore we'd give it a specific script or few or no parameters where it can actually vary there. Now the three things I actually took from these rules. First, one skill can actually mix different levels. So

206s

03:39

the writing step in an invoicing skill can be high degrees of freedom while the create the invoice step might be really locked down and low degrees of freedom. Second, the question for each step is what happens if Claude actually does it differently. If the answer is nothing

219s

03:53

much changes, then we can actually give it higher degrees of freedom or loosen it. But actually, if there's something consequential, then we need to make sure that we give it low degrees of freedom. Then the third thing I learned is that low freedom usually means a script and

233s

04:05

not more plain text. With a script, we're able to ask Claude to do something the same way every single time. Now, the third rule change that we're going to go on to is about different models for different skills. Now, before we do that, I just want to give a massive

245s

04:17

shout out to you guys and say thank you so much for helping me hit 100K subs. I appreciate you all the time you spend watching and your kind comments

257s

4:25

### 3: Test on Every Model First

04:25

massively. So, number three seems so obvious, but actually nobody is doing it. So when you write and test your skills, you've likely done it with one model. You've chosen Sonnet, you've chosen Opus, you've chosen new Fable models, probably just using whatever is newest that

265s

04:39

month. And I know I'm guilty of doing this sometimes. But Anthropics say a skills result will depend on the model underneath it, which is quite obvious. So you need to test it on every model you plan to use it with. And then you're writing your skills based on the amount

279s

04:52

of detail that that model requires. And the right amount of detail has actually changed a lot. So around 6 to 8 months ago, some of the older models would skip steps. So he wrote numbered lists and capital letters emphasizing certain things like important. Now it's the

292s

05:05

total opposite with some of the newer higherend reasoning models. So the Fable 5 guide says that skills developed for older models are often too prescriptive for it and they can make the output worse. And as a result, Anthropica are telling you to remove older instructions

305s

05:18

if the model does better without them. But when you consider some of the smaller models, some of the earlier Sonic models, they haven't moved or progressed as far. So the best practices page gives you one question per model. So when you're testing these different

318s

05:29

models, for Claude Haiku, for example, does the skill provide enough guidance for Haiku? For Sonnet, is the skill clear and efficient? And for Opus, does the skill avoid overexplaining? So different levels of detail required for different models that they're required

329s

05:42

to be used with. So the skill has to sit somewhere that works for all three, unless you're going to use it with a very specific model. And I'd highly recommend running your mostused skill on the same task with Haiku, then with Opus, and then with Sonic. And if Hiq

342s

05:55

misses a step, that step either needs to be clearer or it should be a script. You should give it low degree of freedom because a script, remember, runs the same on every single model. And then if the same output with Opus does worse with the skill than without the skill,

355s

06:07

then you're going to basically start cutting instructions from the skill until Opus is able to perform better. And also, if you're planning on sharing these skills, make sure that in that YAML front matter, that block at the beginning of a skill, that you actually

367s

06:18

write what model these are intended to be used with. So on to the next rules which are about how the skill is actually laid out and how it checks its own work starting with the nesting of files or what you shouldn't do when it comes to actually nesting reference

378s

6:30

### 4: Nested References

06:30

files within skills. So anthropics say to keep the body of the skill.md file under 500 lines and treat it like the contents page for everything else. It also advises to split content into separate files when approaching this limit. And that's where nesting comes in

390s

06:43

because actually if we're splitting into separate reference files, we're going to have to point to that file from the skill.md. And their example here is a PDF skill. So the skill.md has the instructions and next to it there's a forms guide and there's a reference

403s

06:55

guide. This is an API reference and this is examples of how it should fill out forms. And when Claude is reading through this skill, it's only going to open the reference file and the forms file when it needs it in a step of that skill. So the actual skill directory

415s

07:07

structure might look a little bit like this. We have the PDF skill with the skill.md file, a forms.md file which is the form filling guide, the reference or which is the API reference examples and then a separate scripts file. Remember these scripts are where we have low

427s

07:20

degrees of freedom where we basically need it to complete this exactly and consistently as is. And it's important to know when you're using scripts that scripts actually get run. They don't get read into the memory. So Claude doesn't actually use up any of its context on

440s

07:33

those scripts. Then they proceed to give some more advice about how you should set up skills. And they say that when a skill covers several areas, split those references by the area. So their example is a data skill with separate files for finance, for sales, for product and

453s

07:47

marketing. So a question about revenue never loads their marketing.mmd file. So for a client reporting skill that you might have, that's one file per client, for example. Now on to nested references. So this is where that trick from earlier, the head- problem from the

467s

08:02

start actually comes in. So if skill.md points to advance.md and advance.md points to details.mmd then claude is more likely to only preview details.md. So the actual information at the bottom of the chain the details.md is only going to get read partially. So the fix

482s

08:18

for this is that every reference file is going to link directly from the skill.md just one level deep. So they recommend keeping all references one level deep from skill.md. So you're going to open your skill.md. You're going to list every file that it points to and look

498s

08:30

for any file that's only reachable through another file. And you can actually get Claude to do this, too. And you're going to make sure that all of those are linked directly straight from skill.md. Next, we're going to give longer processes a proper checklist

510s

08:42

because Claude actually loves that. So,

522s

8:43

### 5: Using Checklists

08:45

for these complex jobs, these complex skills, anthropics say to break the work into steps and give Claude a checklist that it copies into its reply and ticks off as it goes. So you can see here for this research progress, we've got the five different steps written down as a

525s

08:59

checklist. Now this does sound like the opposite advice of the updated prompting advice they've given to give it the whole job, not the prescriptive steps, but it actually isn't. So steps are for when the order actually matters, like checking the data before you build the

539s

09:12

report on the data. But if the order actually doesn't matter, then we're still going to leave this checklist out. And their example doesn't use any code. It's a research synthesis workflow and the checklist is basically five lines and they're not super prescriptive. Read

552s

09:26

all source documents, identify key themes, so it gives it a goal and still leaves it ambiguous. Each step is then going to get a short paragraph underneath it. And the important one I want to point out is step five, which is verify citations. Check that every claim

566s

09:39

references the correct source document. And if citations are incomplete, return to step three. So that go back to step three line is what stops it ticking a failed step in this checklist and actually moving on. So this is self-verification effectively and this

579s

09:52

is part of the next rule which is about making sure our skills have a self feedback loop to correct their own courses of action. So Anthropic's own

592s

9:58

### 6: Self-Correction Loops

10:00

pattern on running skill output validation is to run a check or set of checks. They're going to fix the errors and then repeat those steps until it passes. They say that this greatly improves output quality. And the check itself doesn't have to be code. In their

600s

10:13

first example, it's basically a style guide. Broad is going to draft, review the draft against the guide, know each issue with the section it breaks, revise it, and review it again. So, it only finalizes when everything passes. So, for you, that style guide might be your

613s

10:26

brand voice document that you're checking and verifying against. And this is the process under which the skill starts improving itself. So, when a draft fails for a reason that isn't in your voice document yet, have Claude suggest the new rule at the end of the

626s

10:39

run. You're going to approve that rule and it's going to go into the dock. And the next run gets checked against that new rule. And the Fable 5 guide says specifically that the model is good at updating skills from what it learns on

639s

10:50

### 7: Dependencies

10:50

the task. Which brings us to the final rule, building skills with portability in mind. So you may be working on your own now on Claude, but what happens when your teammate installs the skill that you use every day? Inevitably, it's going to break on day one for them. So

650s

11:04

the skill that you built is going to work on your laptop because you basically installed it and all the dependencies, the libraries six months ago and forgot which dependencies were in that. But on a teammate's machine or in a fresh co-work session, it's not

664s

11:15

going to be there. The dependency is going to need to be installed. And the rule is to avoid assuming tools are installed. So an example of doing this badly is actually use the PDF library to process the file. But instead what we would say in every single skill is

675s

11:28

something along the lines of install the required package and then give it the package name because if it's already installed it will effectively skip that step. It's intelligent enough to understand that it is installed and it will skip that step. So for every script

688s

11:38

in a skill put the install line next to that script so that if you are sharing skills with your team or selling your skills, this is going to be a massive difference between a skill that works for them on day one and one that you have to help them set up and potentially

698s

11:50

continue to maintain. So when we bring that all together, we've got a ton of new rules. We've got a contents list on long files over 100 lines. We've got multiple degrees of freedom that can be used on the same skill. We've got testing on the model that you're going

710s

12:01

to use and documenting that inside the skill front matter. We've got references which sit one level deep only. We've got checklists. We've got feedback loops and then the dependencies explicitly spelled out inside the skills. And you'll probably have noticed that most of these

721s

12:15

fixes weren't about the words inside the skill, which is why I think it's becoming more important that the quality of the skill comes from how its files are laid out and what checks they run, far more from how well the instructions are written, especially as models get

735s

12:27

better at interpreting different goals and creating the instructions for themselves. So, I've put an audit prompt in the description for free that checks a skill against all nine of these and shows you what it would change before it changes anything. And then if you stay

747s

12:39

on to the next video, I'm going to talk about Anthropics prompting updates as they've drastically changed in the last six months and you're going to need to update all of your skill prompts. See you in the next one.

759s
