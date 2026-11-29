#!/usr/bin/env python3
"""Usage count of the repo skills in session transcripts (HOM-740, step 0 of the skill-rules
decision in knowledge/skills/decisions/2026-11-29-reguly-skilli.md).

Counts, per skill in .claude/skills/: Skill tool calls, slash commands typed by a person, and
reads of its SKILL.md (Read tool, or a shell command that names the file). Sessions that edit
a skill (Edit/Write/apply_patch or a shell write on .claude/skills/) are left out, and so are
ab.py eval runs (recognised by their cwd, see EVAL_CWD): both would inflate the count.

Reads Claude Code transcripts (~/.claude/projects/**.jsonl, subagents count for their parent
session) and Codex rollouts (~/.codex/sessions/**.jsonl). Standard library only, so it can be
piped to a host that has no checkout:

  python3 uzycie.py [--host NAME] [--json]          # this machine
  ssh <host> 'python3 - --host ct103 --json' < uzycie.py > ct103.json
  python3 uzycie.py merge ct103.json ct104.json ... # one Markdown table
"""
import glob, json, os, re, sys

SKILLS = ["frontend-design", "kryterium-test-najpierw", "linear-triaz", "model-routing", "okf",
          "systematic-debugging", "verification-before-completion", "writing-plans"]
SKILL_MD = re.compile(r"\.claude/skills/([a-z0-9-]+)/SKILL\.md")
# cwd of an ab.py run: <EVAL_ROOT>/runs/<text>-<case>-<variant>-<n>; EVAL_ROOT varies per task
EVAL_CWD = re.compile(r"instr-eval|/runs/[a-z0-9-]+-(cur|bez|slim)-\d+(/|$)")
EDIT_SHELL = re.compile(r"(sed\s+-i|>\s*\S*\.claude/skills/|tee\s+\S*\.claude/skills/|"
                        r"git\s+mv\s+\S*\.claude/skills/|rm\s+(-\S+\s+)*\S*\.claude/skills/|"
                        r"\*\*\* (Add|Update|Delete) File: \S*\.claude/skills/)")


def new_session(kind):
    return {"kind": kind, "calls": {}, "slash": {}, "reads": {}, "edits": False, "eval": False,
            "first": None, "last": None, "cwd": ""}


def bump(d, k):
    d[k] = d.get(k, 0) + 1


def shell_text(cmd):
    """A shell call: SKILL.md reads it names, and whether it writes under .claude/skills/."""
    if ".claude/skills/" not in cmd:
        return [], False
    if EDIT_SHELL.search(cmd):
        return [], True
    return SKILL_MD.findall(cmd), False


def seen(s, ts):
    if ts:
        s["first"] = min(s["first"] or ts, ts)
        s["last"] = max(s["last"] or ts, ts)


def place(cwd):
    """cwd with ids and numbers masked, so sessions of one kind of run group together."""
    cwd = re.sub(r"^/home/[^/]+", "~", cwd or "?")
    return re.sub(r"[0-9a-f]{8}(-[0-9a-f]{4,12})*|(?<=hom-)\d+", "*", cwd)


def claude_event(s, ev):
    seen(s, ev.get("timestamp"))
    s["cwd"] = s["cwd"] or str(ev.get("cwd") or "")
    if EVAL_CWD.search(str(ev.get("cwd") or "")):
        s["eval"] = True
    msg = ev.get("message") or {}
    content = msg.get("content")
    if ev.get("type") == "user" and isinstance(content, str):
        m = re.search(r"<command-name>/?([a-z0-9:-]+)</command-name>", content)
        if m:
            bump(s["slash"], m.group(1))
        return
    if ev.get("type") != "assistant" or not isinstance(content, list):
        return
    for b in content:
        if b.get("type") != "tool_use":
            continue
        name, inp = b.get("name"), b.get("input") or {}
        path = str(inp.get("file_path") or inp.get("notebook_path") or "")
        if name == "Skill":
            bump(s["calls"], str(inp.get("skill", "")))
        elif name in ("Edit", "Write", "MultiEdit", "NotebookEdit") and "/.claude/skills/" in path:
            s["edits"] = True
        elif name == "Read":
            for sk in SKILL_MD.findall(path):
                bump(s["reads"], sk)
        elif name == "Bash":
            reads, edit = shell_text(str(inp.get("command", "")))
            s["edits"] |= edit
            for sk in reads:
                bump(s["reads"], sk)


def codex_event(s, ev):
    seen(s, ev.get("timestamp"))
    p = ev.get("payload") or {}
    if ev.get("type") == "session_meta":
        s["cwd"] = s["cwd"] or str(p.get("cwd", ""))
        if EVAL_CWD.search(s["cwd"]):
            s["eval"] = True
    if ev.get("type") != "response_item" or p.get("type") not in (
            "function_call", "custom_tool_call", "local_shell_call"):
        return   # skill listings in the developer prompt name every SKILL.md: not a read
    text = json.dumps(p.get("arguments") or p.get("input") or p.get("action") or "")
    text = text.replace("\\/", "/")
    reads, edit = shell_text(text)
    s["edits"] |= edit
    for sk in reads:
        bump(s["reads"], sk)


def collect(home):
    sessions = {}
    for f in glob.glob(f"{home}/.claude/projects/**/*.jsonl", recursive=True):
        rel = os.path.relpath(f, f"{home}/.claude/projects").split(os.sep)
        sid = rel[1] if len(rel) > 2 else rel[-1][:-6]   # subagents: <project>/<sid>/subagents/
        s = sessions.setdefault(("claude", sid), new_session("claude"))
        for line in open(f, encoding="utf-8", errors="replace"):
            try:
                claude_event(s, json.loads(line))
            except (ValueError, AttributeError):
                continue
    for f in glob.glob(f"{home}/.codex/sessions/**/*.jsonl", recursive=True):
        s = sessions.setdefault(("codex", f), new_session("codex"))
        for line in open(f, encoding="utf-8", errors="replace"):
            try:
                codex_event(s, json.loads(line))
            except (ValueError, AttributeError):
                continue
    return list(sessions.values())


def summarise(host, sessions):
    kept = [s for s in sessions if not s["edits"] and not s["eval"] and s["first"]]
    out = {"host": host, "sessions": len(kept),
           "by_kind": {k: sum(1 for s in kept if s["kind"] == k) for k in ("claude", "codex")},
           "left_out": {"edit_skills": sum(1 for s in sessions if s["edits"]),
                        "eval_runs": sum(1 for s in sessions if s["eval"] and not s["edits"])},
           "from": min((s["first"] for s in kept), default=None),
           "to": max((s["last"] for s in kept), default=None), "skills": {}}
    for sk in SKILLS:
        row = {"calls": 0, "slash": 0, "reads": 0, "sessions": 0, "where": {}}
        for s in kept:
            c, sl, r = s["calls"].get(sk, 0), s["slash"].get(sk, 0), s["reads"].get(sk, 0)
            row["calls"] += c
            row["slash"] += sl
            row["reads"] += r
            if c or sl or r:
                row["sessions"] += 1
                bump(row["where"], place(s["cwd"]))
        out["skills"][sk] = row
    return out


def table(results):
    hosts = [r["host"] for r in results]
    lines = ["| skill | " + " | ".join(f"{h}: Skill / slash / odczyt / sesje" for h in hosts)
             + " | razem sesji z użyciem |", "|---|" + "---|" * (len(hosts) + 1)]
    for sk in SKILLS:
        cells, total = [], 0
        for r in results:
            x = r["skills"][sk]
            cells.append(f"{x['calls']} / {x['slash']} / {x['reads']} / {x['sessions']}")
            total += x["sessions"]
        lines.append(f"| `{sk}` | " + " | ".join(cells) + f" | {total} |")
    lines.append("")
    for r in results:
        lines.append(f"- {r['host']}: {r['sessions']} sesji (Claude {r['by_kind']['claude']}, "
                     f"Codex {r['by_kind']['codex']}), {(r['from'] or '?')[:10]} – "
                     f"{(r['to'] or '?')[:10]}; pominięte: {r['left_out']['edit_skills']} "
                     f"edytujących skille, {r['left_out']['eval_runs']} przebiegów ab.py")
    return "\n".join(lines)


def places(results):
    """Where the counted sessions ran: shows whether a count comes from real work."""
    lines = ["| skill | host | sesje według katalogu roboczego |", "|---|---|---|"]
    for sk in SKILLS:
        for r in results:
            where = r["skills"][sk].get("where") or {}
            if where:
                top = sorted(where.items(), key=lambda kv: (-kv[1], kv[0]))
                lines.append(f"| `{sk}` | {r['host']} | "
                             + ", ".join(f"`{k}` {v}" for k, v in top) + " |")
    return "\n".join(lines)


if __name__ == "__main__":
    args = sys.argv[1:]
    if args and args[0] == "merge":
        results = [json.load(open(f)) for f in args[1:]]
        print(table(results) + "\n\n" + places(results))
        sys.exit(0)
    host = args[args.index("--host") + 1] if "--host" in args else os.uname().nodename
    res = summarise(host, collect(os.path.expanduser("~")))
    print(json.dumps(res, indent=1) if "--json" in args else table([res]))
