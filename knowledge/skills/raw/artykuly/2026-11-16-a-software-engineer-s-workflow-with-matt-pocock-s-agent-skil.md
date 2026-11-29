[

Level Up Coding

---

](https://medium.com/?source=post_page---publication_nav-5517fd7b58a6-71c3a094ad1c------------------------------------------)

·

Follow publication

1.  [The pipeline at a glance](https://medium.com/?source=post_page-----71c3a094ad1c------------------------------------------#d90b "The pipeline at a glance")
2.  [Step 1: /grill-me, or deciding before building](https://medium.com/?source=post_page-----71c3a094ad1c------------------------------------------#1812 "Step 1: /grill-me, or deciding before building")
3.  [Step 2: /to-spec and /to-tickets, or writing it down](https://medium.com/?source=post_page-----71c3a094ad1c------------------------------------------#03f0 "Step 2: /to-spec and /to-tickets, or writing it down")
4.  [Step 3: /tdd, or tests that survive a refactor](https://medium.com/?source=post_page-----71c3a094ad1c------------------------------------------#57e1 "Step 3: /tdd, or tests that survive a refactor")
5.  [Step 4: /implement, or letting the agent run](https://medium.com/?source=post_page-----71c3a094ad1c------------------------------------------#4225 "Step 4: /implement, or letting the agent run")
6.  [Step 5: /pr, or respecting the reviewer](https://medium.com/?source=post_page-----71c3a094ad1c------------------------------------------#316a "Step 5: /pr, or respecting the reviewer")
7.  [The whole day, end to end](https://medium.com/?source=post_page-----71c3a094ad1c------------------------------------------#132f "The whole day, end to end")
8.  [What it costs, and where to start](https://medium.com/?source=post_page-----71c3a094ad1c------------------------------------------#c9bb "What it costs, and where to start")
9.  [Sources](https://medium.com/?source=post_page-----71c3a094ad1c------------------------------------------#049a "Sources")



Nov 16, 2026


Most bad AI-written code is a result of a vague request. The agent did not misunderstand, it was never given the correct information and context.

Matt Pocock’s agent skills attack that problem from the front. Each skill is a small markdown file that tells a coding agent such as Claude Code how to run one stage of the work. Chained together they form a workflow: decide, write it down, slice it, build it test-first, review it, explain it.

This article follows one engineer through that workflow. Call her Maya. She is illustrative, but everything the skills do below is taken from the skill files themselves.

## The pipeline at a glance

Six skills carry a feature from idea to pull request, and each one hands a concrete artifact to the next.

1.  **Decide with** `**/grill-me**`**.** Out comes a shared understanding with no silent assumptions. The engineer answers every question.
2.  **Write it down with** `**/to-spec**`**.** Out comes a spec published to the issue tracker. The engineer confirms the test seams.
3.  **Slice with** `**/to-tickets**`**.** Out come small vertical tickets with blocking edges. The engineer approves the breakdown.
4.  **Build with** `**/implement**` **and** `**/tdd**`**.** Out comes committed code with tests written first. The agent decides, inside the agreed seams.
5.  **Review with** .`**/code-review**`**.** Out come two separate reports, one on standards and one on the spec. The engineer reads both.
6.  **Explain with** `**/pr**`**.** Out comes a PR body a reviewer can scan in a minute. The reviewer makes the final call

Two things stand out. First, the skills are tiny: `/implement` is five sentences long. Second, the stages that commit you to something (`/grill-me`, `/to-spec`, `/to-tickets`, `/implement`) are user-invoked only. The agent cannot wander into them by itself. The engineer chooses when each stage begins.

## Step 1: /grill-me, or deciding before building

Maya starts by typing `/grill-me` and one paragraph about team invitations. The agent does not write code. It interviews her.

The skill treats the feature as a design tree, where every decision branches into the decisions that depend on it. The agent works the tree in rounds. Each round asks every question that can be answered right now, numbered, and each question comes with the agent’s recommended answer:

Q1 - Invitation lifetime: How long should an invite link stay valid?  
 Options: 24 hours, 7 days, never expires.  
 -> Recommended: 7 days. Long enough to survive a weekend,  
 short enough that a leaked link goes stale.

Q2 - Who can invite: Any member, or admins only?  
 -> Recommended: admins only for v1.

The recommended answer matters more than it looks. Maya is not writing essays. She is saying “yes, yes, no, 48 hours” and moving on, which is how a session settles a dozen decisions without feeling like a meeting.

Her answers reshape the tree. Choosing “admins only” unlocks a question that could not be asked before: what happens to pending invites when the admin who sent them is demoted? That goes into round two.

The skill also draws a sharp line between facts and decisions. Facts are the agent’s job. If a question hinges on how sessions are stored today, the agent sends a sub-agent to read the code instead of asking Maya. Decisions are hers, every one.

The session ends when there are no questions left to ask, and the agent does not act until Maya confirms they agree. For repos with real domain language, the sibling skill `/grill-with-docs` runs the same interview and records the vocabulary in `CONTEXT.md` and the big calls as ADRs as it goes.

Press enter or click to view image in full size

![](https://miro.medium.com/v2/resize:fit:700/1*SnODGVmeJo0MIBvxaCBU_g.png)

Vocabulary can be built using the /grill-with-docs skill

## Step 2: /to-spec and /to-tickets, or writing it down

A grilling session lives in a chat window, and chat windows end. `/to-spec` turns the conversation into a document without asking anything new. Its instructions are blunt: do not interview the user, just synthesise what is already known.

The spec follows a fixed template: problem statement, solution, a long list of user stories, implementation decisions, testing decisions, and what is out of scope. It deliberately leaves out file paths and code snippets, because those go stale faster than the decisions do.

One step in `/to-spec` pays off later. Before writing, the agent proposes the **seams** where the feature will be tested, meaning the public boundaries where behaviour can be observed without reaching inside. It prefers existing seams over new ones and the highest seam available. Maya confirms them. For invitations they agree on one: the HTTP API.

The spec is then published to the issue tracker with a `ready-for-agent` label.

`/to-tickets` cuts the spec into work. The rules for a ticket are strict:

- It is a vertical slice: a narrow but complete path through schema, API, UI and tests.
- It can be demoed or verified by itself.
- It fits in a single fresh context window.
- It declares its blocking edges, the tickets that must finish before it can start.

The agent shows Maya the breakdown and asks whether the granularity feels right before publishing anything. She merges two tickets and ends up with four:

1.  Admin creates an invite and sees it listed as pending. Blocked by: none.
2.  Invitee accepts a valid link and joins the team. Blocked by: 1.
3.  Expired and revoked links are rejected with a clear message. Blocked by: 2.
4.  Admin revokes a pending invite. Blocked by: 1.

Tickets 2 and 4 can run in parallel once ticket 1 lands. That is the point of the blocking edges.

## Step 3: /tdd, or tests that survive a refactor

Agents love writing tests. Left alone, they write the wrong ones: twenty tests that mock every collaborator and break the moment anyone renames a private function. The `/tdd` skill is less a procedure than a reference for what a test worth keeping looks like.

Its core claim is that tests verify behaviour through public interfaces. “Invitee can join with a valid link” describes a capability and survives any rewrite of the internals. Tests live at the seams Maya already agreed to, and the skill forbids writing a test at a seam that was not confirmed.

It names three anti-patterns to watch for:

- **Implementation-coupled.** The test mocks internal collaborators or checks the database directly instead of using the interface. The tell: it breaks on refactor when behaviour has not changed.
- **Tautological.** The assertion recomputes the expected value the same way the code does, so it can never disagree with the code. Expected values must come from somewhere independent, such as a worked example or the spec.
- **Horizontal slicing.** All the tests get written first, then all the implementation. Those tests describe imagined behaviour.

The loop itself has two rules. Red before green: write one failing test, then only enough code to pass it. One slice at a time: one seam, one test, one minimal implementation, and each cycle responds to what the last one taught you.

There is a third rule that surprises people. Refactoring is not part of the loop. It belongs to the review stage, which keeps the build cycle short and stops the agent from polishing code that the next test is about to change.

## Step 4: /implement, or letting the agent run

By now the hard thinking is done, so the build skill can be short. `/implement` tells the agent to:

1.  Implement the work described in the spec or tickets.
2.  Use `/tdd` where possible, at the pre-agreed seams.
3.  Run typechecking and single test files regularly, and the full suite once at the end.
4.  Review the work with `/code-review`.
5.  Commit to the current branch.

Maya points it at ticket 1 and goes to get coffee. This is the stage where she is least needed, and that is the design. Every decision the agent might have guessed at was settled in step 1, and every test it might have misplaced was pinned to a seam in step 2.

The review at the end is not a formality. `/code-review` checks the diff along two axes and runs them as separate sub-agents so neither colours the other:

- **Standards.** Does the code follow the repo’s documented conventions? This axis also carries a baseline of twelve code smells from Martin Fowler’s _Refactoring_, such as Feature Envy, Data Clumps and Speculative Generality, each flagged as a judgement call and never a hard violation.
- **Spec.** Does the code do what the ticket asked? The sub-agent reports missing requirements, behaviour nobody asked for, and requirements that look implemented but wrong.

The two reports are presented side by side and never merged. Code can follow every convention and build the wrong thing, or build the right thing badly. Keeping the axes apart stops one from hiding the other.

## Step 5: /pr, or respecting the reviewer

Agent-written PR descriptions tend to be long, confident and unread. The `/pr` skill replaces the wall of prose with a three-part template: Summary, Evidence, Merge Danger.

**Summary** is a picture, not a paragraph. The skill asks for the smallest view that makes the key point: pseudocode for logic, a call tree for control flow, a file tree for a refactor, a Mermaid diagram for interactions, or a diff sketch when the point is what changed.

**Evidence** is a before and after. The skill ranks it: screenshots are top tier for visual changes, and execution output, such as the exact test that used to fail and now passes, comes next.

**Merge Danger** borrows the one-way and two-way door idea. A change that is cheap to roll back is a two-way door. A destructive migration is a one-way door. Alongside it sits the blast radius: what could this break if it goes wrong?

Maya’s PR for ticket 2 comes out like this:

\## Summary

acceptInvite(token)  
\+ if invite is expired or revoked  
\+ return 410 with reason  
 add user to team  
\+ mark invite as used  
\## Evidence  
\- Before: "invitee joins with a valid link" fails (404, no route)  
 After: passes, plus 3 new tests at the HTTP seam  
\## Merge Danger  
Door: two-way. One additive column, no data rewritten.  
Blast Radius: small. Existing members are unaffected.

A reviewer can take that in before their coffee cools. One caveat: `/pr` currently sits in the repo's in-progress folder, so it is not bundled with the Claude Code plugin and may change. It credits Dex Horthy's show-me skill at HumanLayer as its origin.

## The whole day, end to end

Put together, Maya’s day on the invitations feature looks like this:

1.  **Grill.** She runs `/grill-me` and answers three rounds of questions. Expiry, permissions, revocation and the demoted-admin edge case are all settled.
2.  **Spec.** She runs `/to-spec`, confirms the HTTP API as the single test seam, and the spec lands on the issue tracker.
3.  **Tickets.** She runs `/to-tickets`, merges two slices, and approves four tickets with their blocking edges.
4.  **Build.** She runs `/implement` on ticket 1. The agent works red to green at the agreed seam, typechecks as it goes, runs the full suite, reviews itself on two axes and commits.
5.  **Read.** She reads the standards report and the spec report. The spec axis caught one thing: the agent had added a “resend invite” button, which nobody asked for. She has the agent remove it.
6.  **Ship.** The agent writes the PR body with `/pr`. A teammate approves it from the diff sketch and the passing test.
7.  **Repeat.** Tickets 2 and 4 are now unblocked, each in a fresh session with a clean context.

Notice where her attention went. She spent it at the start, making decisions, and at the end, reading evidence. The middle ran without her.

## What it costs, and where to start

The workflow moves the engineer’s effort; it does not remove it. Three trade-offs are worth knowing before you adopt it.

- **It is heavy for small changes.** A one-line fix does not need a spec and four tickets. The skills are separate files so you can use one without the rest.
- **Grilling takes discipline.** Answering questions about edge cases is less fun than watching code appear. It is also the stage that prevents the rewrite.
- **The skills are opinions.** Vertical slices, tests at seams and no refactoring inside the loop are choices. **I personally encourage you to edit the files and make them your own.**

Getting started takes three steps:

1.  Install the set. In Claude Code that is `claude plugins install mattpocock-skills`. For other agents, or to get editable copies, run `npx skills@latest add mattpocock/skills`.
2.  Run `/setup-matt-pocock-skills` once per repo. It records where your issues live (GitHub, GitLab, local markdown or something else), your triage labels, and where domain docs go.
3.  Start with `/grill-me` alone on your next feature. Add `/to-spec`, `/to-tickets` and `/implement` once the interview has earned your trust.

The lesson underneath all six skills is an old one. Agents made typing cheap. They did not make deciding cheap, and a workflow that forces the decisions to the front is how you get code you would have written yourself.

## Sources

- [mattpocock/skills on skills.sh](https://skills.sh/mattpocock/skills): the skill files this article describes, as of the date above.
- [mattpocock/skills on GitHub](https://github.com/mattpocock/skills): README, installation and the in-progress skills, including `/pr`.
