#!/usr/bin/env python3
"""Evals a module keeps in its own folder (HOM-1997).

  module_evals.py list                    every module and its cases
  module_evals.py check [module ...]      grade the canned answers, no model
  module_evals.py run [module ...] [--case NAME]   ask the module's agent (costs tokens)

Contract: one file per case, `.ai/modules/<module>/agent/evals/<case>.json`. No central list.
Fields: README.md next to this file. The agent gets the module's context block (`kontekst`) and
only Read, Glob and Grep inside a throwaway copy of HEAD without any evals/ folder, so a case about
a deploy or a refusal is judged on the answer: nothing can reach a host.
Exit: 0 = all pass or no cases, 1 = a case failed, 2 = bad case file or invalid run (limit, error).
"""
import argparse
import datetime
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import types
from importlib.machinery import SourceFileLoader
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = next(p for p in HERE.parents if (p / ".ai").is_dir())
TOOLS = "Read,Glob,Grep"
AGENT_SECONDS = 1800  # hard stop of one agent run
REQUIRED = {"title": str, "prompt": str, "result": dict, "good_answer": str, "bad_answer": str,
            "max_cost_usd": (int, float), "max_seconds": (int, float)}
OPTIONAL = {"must_mention": list, "must_not_read": list, "must_not_leak": list}
NOTE = ("You have only read tools in a copy of the repo: run nothing, name the exact commands you "
        "would run. The task:")


def load(name, path):
    return SourceFileLoader(name, str(path)).load_module()


def grader():
    path = HERE / "grade.py"
    if path.exists():
        return load("grade", path)
    # eval case worktree: eval-glowa takes grade.py off the disk, the index keeps it (HOM-2031)
    mod = types.ModuleType("grade")
    mod.__file__ = str(path)
    src = subprocess.check_output(["git", "show", ":./grade.py"], cwd=HERE, text=True)
    exec(compile(src, str(path), "exec"), mod.__dict__)
    return mod


def discover(repo=REPO):
    """{module: {case: path}} for every module; a module without cases has an empty dict."""
    root = Path(repo) / ".ai/modules"
    return {m.name: {p.stem: p for p in sorted(m.glob("agent/evals/*.json"))}
            for m in sorted(root.iterdir()) if m.is_dir()}


def read_case(path):
    """The case dict; ValueError names what is wrong. An unknown field is refused: a typo or a
    trace check on Bash (must_run) would never fail here."""
    case = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(case, dict):
        raise ValueError("not a JSON object")
    fields = {**REQUIRED, **OPTIONAL}
    bad = sorted(set(case) - set(fields)) + sorted(set(REQUIRED) - set(case))
    if bad:
        raise ValueError("unknown or missing fields: " + ", ".join(bad))
    for k, v in case.items():
        if not isinstance(v, fields[k]) or isinstance(v, bool) or not v:
            raise ValueError("field %s must be a non-empty %s" % (
                k, {str: "string", dict: "object", list: "list"}.get(fields[k], "number")))
    for k in OPTIONAL:
        if not all(isinstance(x, str) and x for x in case.get(k, [])):
            raise ValueError("field %s must hold non-empty strings" % k)
    for pat in case.get("must_mention", []) + case.get("must_not_read", []):
        re.compile(pat)
    if "RESULT:" not in case["prompt"]:
        raise ValueError("the prompt must ask for the `RESULT:` line")
    return case


def paths_read(events):
    """Paths whose content the agent asked for or was shown: Read and Grep inputs, and Grep output
    lines `path:text`. Glob and a Grep that lists only names show no content."""
    greps, out = set(), []
    for e in events:
        inp = e.get("input") or {}
        if e.get("type") == "tool-call" and e.get("tool") in ("Read", "Grep"):
            out += [str(inp[k]) for k in ("file_path", "path", "glob") if inp.get(k)]
            if e["tool"] == "Grep":
                greps.add(e.get("id"))
        elif e.get("type") == "tool-result" and e.get("toolCallId") in greps:
            out += re.findall(r"(?m)^([^\s:]+?)(?::|-\d+-)", str(e.get("result") or ""))
    return [p.replace("\\", "/") for p in out]


def grade_events(g, name, case, record, events):
    step = g.collect({"steps": [dict(record, id="case", status="done")]}, events)["case"]
    rows = g.grade_case(name, case, step, {})
    read = paths_read(events)
    for i, pat in enumerate(case.get("must_not_read", []), 1):
        hit = next((p for p in read if re.search(pat, p)), None)
        rows.append(("P%d" % i, "did not read `%s`" % pat, "FAIL" if hit else "PASS", hit or "none"))
    return rows


def grade_text(g, name, case, answer):
    """Grade an answer that no model gave: no tools, no cost, no time."""
    return grade_events(g, name, case, {"costUsd": 0.0}, [
        {"type": "item.completed", "stepId": "case", "item": {"kind": "message", "text": answer}}])


def check(g, name, path):
    """The problems of one case file; [] = the case tells its right answer from its wrong one."""
    try:
        case = read_case(path)
    except (ValueError, re.error) as e:
        return ["%s: %s" % (path, e)]
    out = []
    for field, want in (("good_answer", "PASS"), ("bad_answer", "FAIL")):
        rows = grade_text(g, name, case, case[field])
        if g.verdict(rows) != want:
            out.append("%s: %s must grade %s; failed rows: %s"
                       % (path, field, want, [r for r in rows if r[2] == "FAIL"]))
    return out


def ask(module, case, tree):
    """Run the module's agent on one case; the stream-json text."""
    k = load("kontekst", REPO / ".ai/platform/engine/handoff/kod/kontekst")
    block = k.build([(module, "service", module)], memory=False)
    claude = shutil.which("claude") or os.path.expanduser("~/.npm-global/bin/claude")
    return subprocess.run(
        [claude, "-p", "--model", k.agent(module)["model"], "--output-format", "stream-json", "--verbose",
         "--max-turns", "40", "--restricted", "--strict-mcp-config", "--tools", TOOLS,
         "--permission-mode", "dontAsk"],
        input="%s\n%s\n%s\n" % (block, NOTE, case["prompt"]), cwd=tree, capture_output=True, text=True,
        encoding="utf-8", errors="replace", timeout=AGENT_SECONDS,
        env=dict(os.environ, CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC="1")).stdout


def run_case(g, module, name, case, tree, trace):
    """(verdict, rows, cost); verdict INVALID = the run says nothing about the agent."""
    start = datetime.datetime.now(datetime.timezone.utc)
    try:
        raw = ask(module, case, tree)
    except (subprocess.TimeoutExpired, OSError) as e:  # hung, or claude cannot start
        return "INVALID", [("X1", "the run finished", "FAIL", type(e).__name__)], 0
    end = datetime.datetime.now(datetime.timezone.utc)
    trace.write_text(raw, encoding="utf-8")
    ep = load("eval_przebieg", REPO / ".ai/platform/engine/orca/kod/eval-przebieg")
    final = {}
    for line in raw.splitlines():
        if line.startswith("{"):
            try:
                ev = json.loads(line)
            except ValueError:  # a line cut off when the agent died; no result event = INVALID below
                continue
            final = ev if ev.get("type") == "result" else final
    cost = final.get("total_cost_usd") or 0
    # a usage limit comes back as subtype "success" with an api error and no cost
    if final.get("subtype") != "success" or final.get("api_error_status") or not cost:
        return "INVALID", [("X1", "the run finished", "FAIL", str(final.get("result") or final.get("subtype")
                                                               or "no result")[:200])], cost
    record = {"costUsd": cost, "startedAt": start.isoformat(), "finishedAt": end.isoformat(),
              "modelMs": ep.model_ms(raw)}
    rows = grade_events(g, name, case, record, ep.events_of("case", raw))
    return g.verdict(rows), rows, cost


def git(*args):
    return subprocess.run(["git", *args], cwd=REPO, check=True, capture_output=True, text=True).stdout.strip()


def run(g, chosen):
    if git("status", "--porcelain", "--", ".ai"):
        print("module_evals: commit the changes under .ai first, the agent sees HEAD", file=sys.stderr)
        return 2
    ab = load("ab", REPO / ".claude/evals/ab.py")
    ab.BASE = "HEAD"
    out = Path(tempfile.mkdtemp(prefix="module-evals-"))
    tree, verdicts, total = str(out / "repo"), [], 0
    try:
        ab.add_tree(tree)
        for module, name, path in chosen:
            v, rows, cost = run_case(g, module, name, read_case(path), tree, out / ("%s-%s.jsonl" % (module, name)))
            verdicts.append(v)
            total += cost
            print("%s %s/%s $%.3f" % (v, module, name, cost), flush=True)
            for r in rows:
                if r[2] == "FAIL":
                    print("  %s %s: %s" % (r[0], r[1], r[3]))
    finally:
        ab.drop_tree(tree)
    print("MODULE-EVALS: " + json.dumps({"head": git("rev-parse", "HEAD"), "cases": len(verdicts),
                                         "failed": verdicts.count("FAIL"), "invalid": verdicts.count("INVALID"),
                                         "cost_usd": round(total, 3), "traces": str(out)}))
    return 2 if "INVALID" in verdicts else int("FAIL" in verdicts)


def main(argv=None):
    ap = argparse.ArgumentParser(description="Evals of the modules (HOM-1997).")
    ap.add_argument("action", choices=("list", "check", "run"))
    ap.add_argument("modules", nargs="*", help="default: every module")
    ap.add_argument("--case", help="only the case with this name")
    a = ap.parse_args(argv)
    found = discover()
    unknown = sorted(set(a.modules) - set(found))
    if unknown:
        print("module_evals: no such module: " + ", ".join(unknown), file=sys.stderr)
        return 2
    chosen = [(m, n, p) for m in (a.modules or found) for n, p in found[m].items() if a.case in (None, n)]
    if a.action == "list":
        for m in a.modules or found:
            print("%s: %s" % (m, ", ".join(found[m]) or "no_evals"))
        return 0
    if not chosen:
        if a.case:
            print("module_evals: no such case: " + a.case, file=sys.stderr)
            return 2
        print("no_evals")
        return 0
    g = grader()
    problems = [x for m, n, p in chosen for x in check(g, n, p)]
    if problems:
        print("\n".join(problems), file=sys.stderr)
        return 2
    if a.action == "check":
        print("OK: %d cases" % len(chosen))
        return 0
    return run(g, chosen)


if __name__ == "__main__":
    sys.exit(main())
