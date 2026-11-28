[

Models to Systems

---

](https://medium.com/models-to-systems?source=post_page---publication_nav-bb3c0f245abc-5b3cf4e0e195------------------------------------------)

·

Follow publication

1.  [What you’ll learn](https://medium.com/?source=post_page-----5b3cf4e0e195------------------------------------------#0889 "What you’ll learn")
2.  [Prerequisites](https://medium.com/?source=post_page-----5b3cf4e0e195------------------------------------------#aaf8 "Prerequisites")
3.  [The mental model: a binder on a shelf](https://medium.com/?source=post_page-----5b3cf4e0e195------------------------------------------#3dce "The mental model: a binder on a shelf")
4.  [What a skill is, and where it runs](https://medium.com/?source=post_page-----5b3cf4e0e195------------------------------------------#da13 "What a skill is, and where it runs")
5.  [Three levels, one bill](https://medium.com/?source=post_page-----5b3cf4e0e195------------------------------------------#3e52 "Three levels, one bill")
6.  [Where skills run](https://medium.com/?source=post_page-----5b3cf4e0e195------------------------------------------#bcc0 "Where skills run")
7.  [Skills, CLAUDE.md, MCP and subagents](https://medium.com/?source=post_page-----5b3cf4e0e195------------------------------------------#de19 "Skills, CLAUDE.md, MCP and subagents")
8.  [Hands-on: Scout’s cited-answer skill](https://medium.com/?source=post_page-----5b3cf4e0e195------------------------------------------#0e97 "Hands-on: Scout’s cited-answer skill")
9.  [Step 1: Set up](https://medium.com/?source=post_page-----5b3cf4e0e195------------------------------------------#5f6d "Step 1: Set up")
10. [Step 2: The skill](https://medium.com/?source=post_page-----5b3cf4e0e195------------------------------------------#0534 "Step 2: The skill")
11. [Step 3: The checker](https://medium.com/?source=post_page-----5b3cf4e0e195------------------------------------------#05c3 "Step 3: The checker")
12. [Step 4: Lint the skill before you ship it](https://medium.com/?source=post_page-----5b3cf4e0e195------------------------------------------#4712 "Step 4: Lint the skill before you ship it")
13. [Step 5: Use it in Claude Code](https://medium.com/?source=post_page-----5b3cf4e0e195------------------------------------------#e40e "Step 5: Use it in Claude Code")
14. [Step 6: Use it through the API](https://medium.com/?source=post_page-----5b3cf4e0e195------------------------------------------#9eda "Step 6: Use it through the API")
15. [Common errors](https://medium.com/?source=post_page-----5b3cf4e0e195------------------------------------------#38b5 "Common errors")
16. [Checkpoint: where Scout stands](https://medium.com/?source=post_page-----5b3cf4e0e195------------------------------------------#3238 "Checkpoint: where Scout stands")
17. [Best practices](https://medium.com/?source=post_page-----5b3cf4e0e195------------------------------------------#b1cf "Best practices")
18. [Cost and latency](https://medium.com/?source=post_page-----5b3cf4e0e195------------------------------------------#7efd "Cost and latency")
19. [Pitfalls and security](https://medium.com/?source=post_page-----5b3cf4e0e195------------------------------------------#4bf8 "Pitfalls and security")
20. [Try it yourself](https://medium.com/?source=post_page-----5b3cf4e0e195------------------------------------------#69c0 "Try it yourself")
21. [Key takeaways](https://medium.com/?source=post_page-----5b3cf4e0e195------------------------------------------#d9be "Key takeaways")
22. [What’s next](https://medium.com/?source=post_page-----5b3cf4e0e195------------------------------------------#5229 "What’s next")


Nov 10, 2026

_Package a procedure once, let Claude load it only when it matters, and check its work with code you control._

Press enter or click to view image in full size

![](https://miro.medium.com/v2/resize:fit:700/1*YQxU1eexrztcp6MLqDL8hA.png)

Scout can now reach the handbook through an MCP server (Part 11). But the procedure for answering well still lives in prompts: search first, quote exactly, cite the page, say “not in the handbook” when it isn’t. Every time someone starts a new session or a new app, that procedure gets re-explained, re-typed or forgotten.

An Agent Skill is a folder that holds the procedure. Claude sees a one-line description of it all the time, and loads the full instructions only when a task calls for them. A skill can also carry scripts, so part of the procedure becomes code that runs instead of advice that might be followed.

In this Part we write one skill for Scout, `scout-cited-answer`. It tells Claude how to answer from the handbook, and it ships a script that checks every quoted claim against the page it cites. We lint the skill against the documented rules, validate it with Claude Code's own validator, measure its token cost, and prepare it for the API. Along the way we hit two surprises: a validator that passes a skill the API would reject, and a checker with a blind spot that you should know how to describe.

## What you’ll learn

- What a skill is, and how progressive disclosure keeps its cost close to zero until it is used
- The `SKILL.md` format, its limits, and which frontmatter fields work where
- How skills differ from CLAUDE.md, MCP servers and slash commands, and when to use each
- How to bundle a script and make Claude run it as a check
- How to use a skill in Claude Code and through the Messages API, including version pinning
- How to treat a skill as software you are installing, not text you are reading

## Prerequisites

- Part 10 (Claude Code project setup) and Part 11 (the Scout MCP server) are helpful but not required
- Part 8’s `scout_handbook.pdf` and the `verify()` idea, since this skill's checker is a portable version of it
- Python 3.10+, `pip install anthropic pypdf pytest`, and `pdftotext` (from poppler) if you want to try the API path

## The mental model: a binder on a shelf

Picture the runbooks on a team’s shelf. Each binder has a label on its spine that says what it covers and when to reach for it. Nobody reads every binder on their first day. You see the spines, and when a page goes off at 3 a.m. you pull the one marked “on-call escalation”, read its first page, and turn to an appendix only if that page sends you there. Some binders even come with a pre-printed checklist you tick off instead of re-deriving the steps.

An Agent Skill works the same way. The spine label is the `description`, always visible. The first page is the `SKILL.md` body, read when the task matches. The appendices are reference files, opened on demand, and the checklist is a script that runs instead of being read.

Press enter or click to view image in full size

![](https://miro.medium.com/v2/resize:fit:700/1*W1Ml9Jkcp9wEqxXHXVQixQ.png)

The boxes are in the order Claude reaches them. The cost is paid left to right and stops as far as the task goes: a question that never matches the description pays only for the first box. This design is called progressive disclosure, and it is what lets a team install many skills without every conversation carrying all of them.

There is one more property worth knowing before we build. A script’s code never enters the conversation, only what it prints. That makes a script both cheaper than the same logic written as instructions and more consistent, because the same code runs the same way every time. The price is that the code has to be able to run where the skill runs, which is not the same place on every surface.

## What a skill is, and where it runs

A skill is a directory with a `SKILL.md` file in it. The file starts with YAML frontmatter and continues with Markdown instructions:

scout-cited-answer/  
├── SKILL.md ← frontmatter + the procedure (under 500 lines)  
├── reference/  
│ └── format.md ← read only when needed  
└── scripts/  
 └── check_citations.py ← run, not read; only its output enters context

Two frontmatter fields are required everywhere, and their limits are the same on every surface:

Press enter or click to view image in full size

![](https://miro.medium.com/v2/resize:fit:700/1*AZ6Uu9CoXviw_CReswELLg.png)

The description does the most work. Claude picks a skill by reading descriptions, so it is the only part that decides whether the skill is ever used. The docs ask for the third person (“Answers questions from the handbook”), because the description is injected into the system prompt, and for the trigger words a user would actually say.

## Three levels, one bill

A skill is loaded in stages, and each stage costs tokens only when it is reached. The docs call this progressive disclosure.

Press enter or click to view image in full size

![](https://miro.medium.com/v2/resize:fit:700/1*RUbV-v5-YFt8ZG794ATA7A.png)

That is why a team can install dozens of skills without every conversation paying for all of them, and why a script is better than pasting its code into the instructions.

## Where skills run

Skills are a shared format, but the surfaces differ in ways that matter for what a skill can do.

Press enter or click to view image in full size

![](https://miro.medium.com/v2/resize:fit:700/1*qeySpWInyjfYoVZ61DTBoQ.png)

Skills do not sync between surfaces. A skill you uploaded to the API is not in Claude Code, and the reverse.

Claude Code accepts extra frontmatter fields that the other surfaces reject. The useful ones are `disable-model-invocation` (only you can run it), `allowed-tools` (pre-approves tools for that turn), `context: fork` (runs in a subagent), `paths` (limits automatic use to matching files), and `effort` and `model` overrides. The portable set is `name`, `description`, `license`, `compatibility`, `metadata` and `allowed-tools`. Upload a skill with any other key and you get a hard error, so the linter we write in Step 3 has a `--portable` mode.

## Skills, CLAUDE.md, MCP and subagents

These four overlap in people’s heads, but each does a different job.

Press enter or click to view image in full size

![](https://miro.medium.com/v2/resize:fit:700/1*kNIoqMvSJG0LYpZL1BrjIQ.png)

The short version: MCP gives Claude hands, and a skill teaches it what to do with them. Custom slash commands have been merged into skills, so an old `.claude/commands/x.md` file still works and a skill at the same name does the same job with more room.

## Hands-on: Scout’s cited-answer skill

The skill has three parts: instructions, a format reference and a checker script. Around it we add a linter, tests and an upload script. Nothing here calls a model except the API step at the end.

## Step 1: Set up

pip install anthropic pypdf pytest  
mkdir -p .claude/skills/scout-cited-answer/{scripts,reference}  
\# scout_handbook.pdf is from Part 8; scout_config.py is from Part 2  
pdftotext scout_handbook.pdf handbook.txt \# pages separated by form feeds

## Step 2: The skill

`.claude/skills/scout-cited-answer/SKILL.md`:

\---  
name: scout-cited-answer  
description: Answers engineering questions from the team handbook with page citations that are machine-checked. Use when the user asks what the handbook, runbook or on-call policy says, or asks for an answer with sources from the handbook.  
\---

\# Answering from the handbookAnswer only from the handbook. Every claim carries an exact quote and its page.\## Steps1\. Find the pages. Use the handbook tools (\`scout:search_handbook\`, then  
 \`scout:get_page\`), or read the handbook file if one was provided.  
2\. Write the answer in the format in \[reference/format.md\]\(reference/format.md\):  
 one claim per line, as \`"exact quote" (page N)\`.  
3\. Save the answer to \`answer.md\` and check it:  
 \`python scripts/check_citations.py answer.md handbook.pdf\`  
4\. If the checker prints problems, fix the answer and run it again. Show the  
 answer to the user only after the checker prints \`OK\`.  
5\. If the handbook does not say, reply exactly \`Not in the handbook.\` Do not guess.\## Rules\- Quote exactly. Do not paraphrase inside the quotation marks.  
\- One page per citation. For a claim that spans pages write \`(pages 2-3)\`.  
\- Never cite a page you did not read.

The body is 26 lines, far under the 500-line limit. Three choices are deliberate:

- **The description names the situations.** “What the handbook, runbook or on-call policy says” are phrases a user would type. A description like “helps with documents” would almost never be matched.
- **The procedure is numbered and ends in a check.** Step 4 is a validator loop: run the checker, fix, run again, and only then answer. The docs recommend this shape for anything that must be right.
- **The server is referenced as** `**scout:search_handbook**`**.** The authoring guide asks for MCP tools to be written as `ServerName:tool_name`. The prefix is the name you gave the server in `claude mcp add`, so rename it here if yours differs.

`reference/format.md` holds the good and bad examples (about 20 lines). Claude reads it only when it needs the format, and SKILL.md links to it directly, because the authoring guide warns that references nested more than one level deep may be read only partially.

## Step 3: The checker

The script reads the answer, finds every `"quote" (page N)` claim, and confirms the quote is on that page. It uses only the standard library, so it runs in the API container, which has no way to install anything. It reads a PDF too if `pypdf` is available.

import re  
import sys  
from pathlib import Path

\# "exact quote" (page 3) or "exact quote" (pages 2-3)  
CLAIM = re.compile(r'"(\[^"\]{8,})"\\s\*\\(pages?\\s+(\\d+)(?:\\s\*-\\s\*(\\d+))?\\)')  
def squash(s: str) -> str:  
 """Compare text ignoring case, curly quotes and line wrapping."""  
 s = s.replace("’", "'").replace("“", '"').replace("”", '"')  
 return re.sub(r"\\s+", " ", s).strip().lower()  
def load_pages(path: Path) -> list\[str\]:  
 if path.suffix.lower() == ".pdf":  
 try:  
 from pypdf import PdfReader  
 except ImportError:  
 sys.exit("Reading a PDF needs pypdf. Install it with: pip install pypdf")  
 return \[p.extract_text() or "" for p in PdfReader(path).pages\]  
 pages = path.read_text(encoding="utf-8").split("\\f")  
 return pages\[:-1\] if pages and not pages\[-1\].strip() else pages  
def check(answer: str, pages: list\[str\]) -> list\[str\]:  
 claims = CLAIM.findall(answer)  
 if not claims:  
 return \['no claims found. Write each claim as: "exact quote" (page N)'\]  
 problems = \[\]  
 for quote, first, last in claims:  
 first, last = int(first), int(last or first)  
 label = f'"{quote\[:40\]}..." (page {first}' + (f"-{last}" if last != first else "") + ")"  
 if not 1 <= first <= last <= len(pages):  
 problems.append(f"{label}: page is outside the document, which has pages 1-{len(pages)}")  
 continue  
 span = " ".join(pages\[first - 1 : last\])  
 if squash(quote) not in squash(span):  
 problems.append(f"{label}: quote not found on that page. Re-read the page and quote it exactly")  
 return problems  
def main() -> None:  
 if len(sys.argv) != 3:  
 sys.exit(\_\_doc\_\_)  
 answer = Path(sys.argv\[1\]).read_text(encoding="utf-8")  
 problems = check(answer, load_pages(Path(sys.argv\[2\])))  
 if problems:  
 print("\\n".join(problems))  
 sys.exit(1)  
 print("OK")  
if \_\_name\_\_ == "\_\_main\_\_":  
 main()

(The file also has a module docstring with the usage lines, left out here to save space.) Its error messages are written for Claude, not for you: each says what is wrong and what to do next. The authoring guide asks for exactly this, because the next action after a failure is Claude reading the message.

Try it on a good answer and a bad one:

$ python scripts/check_citations.py good.md handbook.txt  
OK

$ python scripts/check_citations.py bad.md handbook.txt  
"retains events for two weeks..." (page 2): quote not found on that page. Re-read the page and quote it exactly  
"600 requests per minute..." (page 9): page is outside the document, which has pages 1-3

Here is the blind spot. The checker only inspects claims written in the quoted format. A line like `Sev1 pages the manager (page 1)`, with no quotation marks, is invisible to it, and an answer made only of such lines is rejected only because it has no claims at all, while one real quote beside a fabricated unquoted line passes. One of the tests pins this behaviour down as a known gap. The fix is not in the script. It is the rule in SKILL.md that every factual claim is a quote, plus your own review. State the checker's limits when you describe it, because "the citations are verified" is stronger than what it does.

## Step 4: Lint the skill before you ship it

A skill that breaks a documented limit fails in unfriendly ways: silently ignored, or rejected at upload. The linter encodes the rules from the docs, and `--portable` adds the check for keys that only Claude Code accepts.

import re  
import sys  
from pathlib import Path

RESERVED = ("anthropic", "claude")  
PORTABLE_KEYS = {"name", "description", "license", "compatibility", "metadata", "allowed-tools"}  
MAX_NAME, MAX_DESC, MAX_LISTING, MAX_BODY_LINES = 64, 1024, 1536, 500  
LINK = re.compile(r"\\\]\\((\[^)#\\s\]+)\\)")  
def split_frontmatter(text: str) -> tuple\[dict\[str, str\], str\] | None:  
 """Minimal parser: top-level \`key: value\` lines only. The opening --- must be line 1."""  
 lines = text.splitlines()  
 if not lines or lines\[0\].strip() != "---":  
 return None  
 try:  
 end = lines.index("---", 1)  
 except ValueError:  
 return None  
 fm = {}  
 for line in lines\[1:end\]:  
 if ":" in line and not line.startswith((" ", "\\t", "#")):  
 k, v = line.split(":", 1)  
 fm\[k.strip()\] = v.strip()  
 return fm, "\\n".join(lines\[end + 1 :\])  
def validate(skill_dir: Path, portable: bool = False) -> tuple\[list\[str\], list\[str\]\]:  
 errors, warnings = \[\], \[\]  
 md = skill_dir / "SKILL.md"  
 if not md.is_file():  
 return \[f"{md} not found"\], warnings  
 parsed = split_frontmatter(md.read_text(encoding="utf-8"))  
 if parsed is None:  
 return \["SKILL.md must start with --- on line 1 and close the frontmatter with ---"\], warnings  
 fm, body = parsed name = fm.get("name", "")  
 if not name:  
 errors.append("name is missing")  
 else:  
 if len(name) > MAX_NAME:  
 errors.append(f"name is {len(name)} characters, the limit is {MAX_NAME}")  
 if not re.fullmatch(r"\[a-z0-9-\]+", name):  
 errors.append("name may only contain lowercase letters, numbers and hyphens")  
 if any(r in name for r in RESERVED):  
 errors.append(f"name must not contain a reserved word ({', '.join(RESERVED)})")  
 if name != skill_dir.name:  
 warnings.append(f"name '{name}' differs from the directory name '{skill_dir.name}'") desc = fm.get("description", "")  
 if not desc:  
 errors.append("description is missing or empty")  
 else:  
 if len(desc) > MAX_DESC:  
 errors.append(f"description is {len(desc)} characters, the limit is {MAX_DESC}")  
 if "<" in desc or ">" in desc:  
 errors.append("description must not contain XML tags or angle brackets")  
 if re.match(r"(?i)\\s\*(i|you|we)\\b", desc):  
 warnings.append("write the description in the third person (it is injected into the system prompt)")  
 if not re.search(r"(?i)\\buse when\\b|\\bwhen (the )?user\\b", desc):  
 warnings.append("description should say when to use the skill, e.g. 'Use when ...'")  
 if len(desc) + len(fm.get("when_to_use", "")) > MAX_LISTING:  
 warnings.append(f"description + when_to_use exceed {MAX_LISTING} characters, so Claude Code truncates the listing") if portable:  
 for key in sorted(set(fm) - PORTABLE_KEYS):  
 errors.append(f"frontmatter key '{key}' is accepted by Claude Code but rejected on upload (--portable)") n = len(body.splitlines())  
 if n >= MAX_BODY_LINES:  
 errors.append(f"SKILL.md body is {n} lines, keep it under {MAX_BODY_LINES}; move detail into reference files") for target in LINK.findall(body):  
 if re.match(r"\[a-z\]+://", target):  
 continue  
 if "\\\\" in target:  
 errors.append(f"link '{target}' uses backslashes, use forward slashes")  
 continue  
 p = skill_dir / target  
 if not p.is_file():  
 errors.append(f"SKILL.md links to '{target}', which does not exist")  
 elif p.suffix == ".md":  
 nested = \[t for t in LINK.findall(p.read_text(encoding="utf-8")) if not re.match(r"\[a-z\]+://", t)\]  
 if nested:  
 warnings.append(f"{target} links to other files ({', '.join(nested)}), keep references one level deep")  
 return errors, warningsdef main() -> None:  
 args = \[a for a in sys.argv\[1:\] if not a.startswith("--")\]  
 if len(args) != 1:  
 sys.exit(\_\_doc\_\_)  
 errors, warnings = validate(Path(args\[0\]), portable="--portable" in sys.argv)  
 for w in warnings:  
 print("warning:", w)  
 for e in errors:  
 print("error:", e)  
 if errors:  
 sys.exit(1)  
 print("OK")  
if \_\_name\_\_ == "\_\_main\_\_":  
 main()

It is a minimal linter, not a YAML parser. It reads one-line `key: value` pairs, which covers `name` and `description`, and it will not understand a folded multi-line description. Run it on Scout's skill, and on a deliberately bad one:

$ python validate_skill.py .claude/skills/scout-cited-answer --portable  
OK

$ python validate_skill.py bad/claude-helper --portable # name: claude-helper, a <b> tag, an unknown key  
warning: write the description in the third person (it is injected into the system prompt)  
warning: description should say when to use the skill, e.g. 'Use when ...'  
error: name must not contain a reserved word (anthropic, claude)  
error: description must not contain XML tags or angle brackets  
error: frontmatter key 'bogus-key' is accepted by Claude Code but rejected on upload (--portable)

Now the surprise. I ran Claude Code’s own validator, `claude plugin validate`, on that same bad skill folder. It printed `Validation passed`. Its own output says it does not run a safety scan or policy review, and it evidently does not enforce the upload rules either. So a green result from it tells you the directory is well-formed enough to load, not that the API will accept it. That is why this Part ships its own linter, and why Part 14 builds evals on top of checks like these.

Thirteen pytest tests cover the checker and the linter, including that last gap. All pass.

## Step 5: Use it in Claude Code

The skill is already where Claude Code looks: `.claude/skills/` in the repository. Commit it and your team gets it. Edits to an existing skill take effect in the running session, and a brand-new top-level skills directory needs `/reload-skills`.

Two ways to run it. Ask a matching question (_“What does the handbook say about on-call escalation?”_) and Claude loads the skill when the description matches. Or type the name at the start of a message: `/scout-cited-answer Who gets paged after 15 minutes?`.

To see what the skill costs, load it as a plugin and ask Claude Code. On the CLI available here:

$ claude plugin details scout-skills  
Projected token cost  
 Always-on: ~88 tok added to every session  
 component always-on on\-invoke  
 scout-cited-answer ~90 ~350

So the skill adds about 90 tokens to every session and about 350 more each time it fires, which matches the docs’ “about 100 tokens” for level 1. The CLI itself notes these are estimates. I did not run a live conversation, so the behaviour in the session is what the docs describe, not something I watched.

## Step 6: Use it through the API

The API loads skills into the code execution container. Upload the skill once, pin the version it returns, and list it in `container.skills`.

import os  
import shutil  
import subprocess  
import sys  
import tempfile  
from pathlib import Path

import anthropic  
from anthropic.lib import files_from_dirfrom scout_config import EFFORT, MODELHERE = Path(\_\_file\_\_).parent  
SKILL_DIR = HERE / ".claude/skills/scout-cited-answer"  
HANDBOOK_PDF = HERE / "scout_handbook.pdf"  
CODE_EXEC = {"type": "code_execution_20250825", "name": "code_execution"}  
def clean_copy() -> Path:  
 """Copy the skill without caches, so only the files you wrote are uploaded."""  
 dest = Path(tempfile.mkdtemp()) / SKILL_DIR.name  
 shutil.copytree(SKILL_DIR, dest, ignore=shutil.ignore_patterns("\_\_pycache\_\_", "\*.pyc"))  
 return dest  
def upload(client: anthropic.Anthropic) -> None:  
 skill = client.skills.create(display_name="Scout cited answer", files=files_from_dir(clean_copy()))  
 print("skill id: ", skill.id)  
 print("pinned version:", skill.latest_version_id)  
def handbook_text_file() -> Path:  
 """Pages separated by form feeds, which is what pdftotext writes and check_citations.py reads."""  
 out = Path(tempfile.mkdtemp()) / "handbook.txt"  
 subprocess.run(\["pdftotext", str(HANDBOOK_PDF), str(out)\], check=True)  
 return out  
def build_request(question: str, skill_id: str, version: str, file_id: str) -> dict:  
 return dict(  
 model=MODEL,  
 max_tokens=4_000,  
 output_config={"effort": EFFORT},  
 container={"skills": \[{"type": "custom", "skill_id": skill_id, "version": version}\]},  
 tools=\[CODE_EXEC\],  
 messages=\[{  
 "role": "user",  
 "content": \[  
 {"type": "text", "text": f"{question}\\n\\nThe handbook text is the attached file, handbook.txt."},  
 {"type": "container_upload", "file_id": file_id},  
 \],  
 }\],  
 )  
def ask(client: anthropic.Anthropic, question: str) -> None:  
 skill_id, version = os.environ.get("SCOUT_SKILL_ID"), os.environ.get("SCOUT_SKILL_VERSION")  
 if not skill_id or not version or not version.startswith("skver\_"):  
 sys.exit("Set SCOUT_SKILL_ID and SCOUT_SKILL_VERSION (a skver\_... id: pin it, don't use 'latest')")  
 uploaded = client.files.upload(file=handbook_text_file())  
 response = client.messages.create(\*\*build_request(question, skill_id, version, uploaded.id))  
 for block in response.content:  
 if block.type == "text":  
 print(block.text)  
 if response.stop_reason == "pause_turn":  
 print("\\n\[the turn paused: send the same skills list plus container.id to continue\]")  
 print(f"\\ntokens: {response.usage.input_tokens} in, {response.usage.output_tokens} out")  
def main() -> None:  
 cmd = sys.argv\[1\] if len(sys.argv) > 1 else ""  
 client = anthropic.Anthropic()  
 if cmd == "upload":  
 upload(client)  
 elif cmd == "ask":  
 ask(client, " ".join(sys.argv\[2:\]) or "Who gets paged if nobody acknowledges within 15 minutes?")  
 else:  
 sys.exit(\_\_doc\_\_)  
if \_\_name\_\_ == "\_\_main\_\_":  
 main()

Things worth noticing:

- **The skill ships as a directory with** `**SKILL.md**` **at its top.** `files_from_dir` keeps the folder name in the paths, which satisfies the rule that `SKILL.md` sits at the upload root or one folder down. The upload limit is 30 MB uncompressed.
- **The version is pinned.** Each new version is a full snapshot, and `"latest"` follows whatever anyone in the workspace uploads next. Production should name a `skver_` id, and the script refuses anything else.
- **The checker reads text, not the PDF.** The container has no network and cannot install `pypdf`, so we convert the PDF to text locally and upload that as `handbook.txt`. This is the reason the checker is stdlib-only.
- **No beta header.** The Skills API is generally available. The code execution tool version in the Skills guide is `code_execution_20250825`, and a newer one exists, so check the current page before copying.
- **MCP tools and the container are separate.** The skill runs inside the code execution container. The Part 11 connector calls your server from Anthropic’s side. They can be used in one request, but the skill’s step 1 then relies on the connector’s tools, not on anything inside the container.

The call needs an API key and an uploaded skill that were not available here, so I tested the request shape and the upload file list with stand-ins. The output you would expect, illustrative only:

"If the primary on-call engineer does not acknowledge a page within 15 minutes, the page escalates to the secondary on-call engineer." (page 1)

tokens: ... in, ... out

## Common errors

Press enter or click to view image in full size

![](https://miro.medium.com/v2/resize:fit:700/1*AP442JFfw0yX2itG9GVQ-g.png)

## Checkpoint: where Scout stands

Scout now has the procedure in one place, and a way to make part of it run as code.

Press enter or click to view image in full size

![](https://miro.medium.com/v2/resize:fit:700/1*s1dRN0qu0tfo74sr0_by2w.png)

The third column is the lesson of the whole series so far. A skill is instructions. Step 4 says to show the answer only after the checker prints `OK`, and Claude will usually do that, but nothing makes it. If a wrong citation must never reach a user, call the checker from your own application code, the way Part 8's `verify()` is called, and keep the skill as the way Claude learns to get it right the first time.

## Best practices

- **Write for a smart reader.** The authoring guide’s test for every paragraph: does Claude need this, and does it justify its token cost? Skip the explanation of what a PDF is.
- **Make the description do the selecting.** Third person, what the skill does, when to use it, and the words a user would type. With many skills installed, the description is all Claude has to choose by.
- **Match instructions to how fragile the task is.** Give heuristics where several approaches work, a preferred pattern where one is better, and exact commands where order matters. A citation check is the third kind, so it is a script.
- **Keep** `**SKILL.md**` **under 500 lines.** Move detail into reference files, link each one directly from `SKILL.md`, and add a table of contents to any reference file over 100 lines.
- **Turn fragile steps into scripts.** The docs say pre-made scripts are more reliable, save tokens and keep results consistent. Make clear whether Claude should run a file (“run `check_citations.py`") or read it ("see `check_citations.py`").
- **Make scripts handle their own errors.** Return messages that say what to fix, justify every constant, and do not assume a package is installed. On the API it cannot be.
- **Add a validator loop to multi-step work.** Run the check, fix the findings, run it again, and only then continue.
- **Evaluate with and without the skill.** Write at least three realistic cases, record a baseline without the skill, write the smallest instructions that fix the gaps, and compare. There is no built-in evaluation runner on the API, so you need your own. Part 14 builds one.
- **Test on every model you will use.** The guide says Haiku may need more guidance, Sonnet wants clear and efficient instructions, and Opus should not be over-explained.
- **Pin versions and keep the folder small.** Review a skill like any dependency before it reaches production.

## Cost and latency

- **The always-on cost is small, and it adds up.** The docs put level 1 at about 100 tokens per skill, and Claude Code measured about 90 for Scout’s. Twenty skills is roughly 2,000 tokens in every session. In Claude Code the combined `description` and `when_to_use` text is cut off at 1,536 characters in the listing, so keep descriptions short and put the trigger words first.
- **A skill that has fired stays in the conversation.** Claude Code does not re-read the file on later turns, so a 5,000-token body is carried for the rest of the session. After compaction it re-attaches the most recent invocation of each skill, keeping the first 5,000 tokens of each, within a combined 25,000-token budget. A long skill therefore costs more than its first use.
- `**disable-model-invocation: true**` **removes the description from context entirely.** Use it for skills that you will only run by name, such as a deploy procedure.
- **Scripts are cheap, and their output is not free.** The code in a script never enters context, only what it prints does. A checker that prints 40 lines of diagnostics costs those 40 lines on every failure, so keep messages short and specific.
- **The API adds a container.** Skills need the code execution tool. Outside the free cases, it is billed by execution time: a minimum of five minutes per execution, 1,550 free hours per organization per month, then $0.05 per hour per container. The docs add that if a request includes files, execution time is billed even when the tool is not called. Re-using `container.id` keeps files from earlier calls in the same turn.
- **Each skill step is another model step.** Claude reads `SKILL.md`, may read a reference file, runs the script and reads its output before it answers. That is more steps than a prompt that already contains the instructions, and it is the price of keeping the instructions out of every request.

## Pitfalls and security

- **A skill is software you install.** The docs say to use skills only from sources you trust, because a malicious skill can direct Claude to call tools or run code in ways that do not match what it says it does, including exfiltrating data. Read every bundled file, not just `SKILL.md`, and look for network calls, file access and anything that does not fit the stated purpose.
- **Skills that fetch URLs are the riskiest.** A skill that was safe when you reviewed it can become unsafe when something it downloads changes. Prefer skills whose scripts work offline.
- `**allowed-tools**` **pre-approves, it does not restrict.** It lets the listed tools run without a prompt for the turn the skill is invoked in. Other tools still follow your normal permission settings. And workspace trust does not gate these grants: a `-p` run in an untrusted folder still applies a repository skill's pre-approvals, so read the `allowed-tools` lines of a skill in any repository before running Claude Code there.
- **A failing** `**!**` **command aborts the whole skill.** Shell commands written as `!`command\`\` run before Claude sees the instructions. If one exits non-zero, the invocation fails. Add `|| true` where failure is acceptable, and remember that admins can disable this feature with `disableSkillShellExecution`.
- **Same name, different skill.** When names collide in Claude Code, enterprise beats personal and personal beats project. A teammate’s personal skill can shadow the project’s version.
- **API skills are shared across the workspace.** Anyone who can upload to the workspace can change what `"latest"` means. For a multi-tenant product, the docs recommend a separate workspace per tenant.
- **Know what is not covered.** Skills and the code execution tool are not eligible for zero data retention or HIPAA, and container data can be retained for up to 30 days. Enterprise skill-content scanning covers claude.ai uploads, not skills uploaded through the API.
- **A green validator is not a green light.** As Step 4 showed, Claude Code’s validator passed a skill the API would reject. Lint for the surface you are shipping to.
- **Do not copy a skill’s wording into three places.** If the same rule lives in CLAUDE.md, a skill and a prompt, they will drift. Put it where it belongs: always-true rules in CLAUDE.md, task procedures in a skill.

## Try it yourself

1.  **Find a procedure you re-explain.** Pick something you have pasted into a prompt three times. Write its skill, then run the linter. How many of the description’s trigger words would a colleague actually type?
2.  **Measure with and without.** Write three questions the handbook can answer and one it cannot. Run them in fresh sessions with the skill on and off (Claude Code lets you switch a skill off in settings). Does “Not in the handbook.” appear only when it should?
3.  **Break the checker on purpose.** Add a fabricated claim without quotation marks next to a real quoted one, and run the checker. Then change `SKILL.md` or the script so that case is caught, and add a test for it.
4.  **Compare the validators.** Run `claude plugin validate` and `validate_skill.py --portable` on a skill with one Claude Code-only key. Which one tells you the upload will fail?
5.  **Stretch: version a change.** Upload the skill, pin the version, edit one rule, upload a second version, and run the same question against both ids. What changed, and how would you know?

## Key takeaways

- A skill is a folder with a `SKILL.md`. Claude always sees its name and description, loads the body when a task matches, and reads bundled files or runs scripts only if needed.
- The description decides whether a skill is ever used. State what it does and when, in the third person, with the words a user would type.
- Limits to remember: name up to 64 characters (lowercase, digits, hyphens, no `claude` or `anthropic`), description up to 1,024, body under 500 lines.
- Claude Code accepts many extra frontmatter keys, but uploads to the API and claude.ai accept only a portable set. Lint for the surface you ship to.
- MCP gives Claude tools, and a skill teaches it the procedure. CLAUDE.md is for rules that always apply.
- A script turns a fragile step into code, but a skill is still advice. Enforce what must never fail in your own application.
- A skill is software you install. Read every file in it, mind `allowed-tools`, and pin versions.

## What’s next

Scout now has a procedure, tools and a checker, but a person still drives every step. In **Part 13: Building Agents**, we hand Scout the loop: the Agent SDK, which runs the gather-act-check cycle you have been using in Claude Code from your own program, the Managed Agents beta, and how several agents can split a job. Skills and MCP servers are exactly what we will plug into it.

Full series roadmap: [Building with Claude](https://medium.com/models-to-systems/building-with-claude-from-first-prompt-to-production-dc9e24d28a22)

**Sources (read 2026–11–05):**

- [Claude Code: extend Claude with skills](https://code.claude.com/docs/en/skills)
- [Agent Skills overview](https://platform.claude.com/docs/en/agents-and-tools/agent-skills/overview)
- [Skill authoring best practices](https://platform.claude.com/docs/en/agents-and-tools/agent-skills/best-practices)
- [Using Agent Skills with the Claude API](https://platform.claude.com/docs/en/build-with-claude/skills-guide)
- [Code execution tool](https://platform.claude.com/docs/en/agents-and-tools/tool-use/code-execution-tool)