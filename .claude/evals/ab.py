#!/usr/bin/env python3
"""A/B test of agent instructions (HOM-670): runs each eval case against variants of CLAUDE.md
or a repo skill in a throwaway worktree with `claude -p`, then grades the run blind.

Variants: cur = the text on BASE (default origin/main), bez = text removed, slim = the text in
this checkout (the branch under test). Cases come from this checkout (README.md here).
Linux host with git, python3 and a logged-in `claude` (CT 104, user dev).

  ab.py run --texts claude-md,okf --variants cur,bez [--runs 1] [--jobs 2] [--cases a,b]
  ab.py table          # results, capped runs (error_max_turns) left out
  ab.py regrade <text> <case>
"""
import argparse, concurrent.futures as cf, json, os, re, shutil, subprocess, sys, threading, time

REPO = subprocess.run(["git", "rev-parse", "--show-toplevel"], capture_output=True, text=True,
                      cwd=os.path.dirname(os.path.abspath(__file__))).stdout.strip()
ROOT = os.path.expanduser(os.environ.get("EVAL_ROOT", "~/instr-eval"))
CLONE = REPO                     # run worktrees are added from this repo's object store
RES = f"{ROOT}/results"
RUNS = f"{ROOT}/runs"
BASE = os.environ.get("BASE", "origin/main")
MODEL = os.environ.get("EVAL_MODEL", "claude-opus-5-5")   # one model for every run
CLAUDE = shutil.which("claude") or os.path.expanduser("~/.npm-global/bin/claude")
# text -> (cases folder in this checkout, path of the text in a worktree)
TEXTS = {
    "claude-md": (".claude/evals/claude-md", "CLAUDE.md"),
    "okf": (".claude/skills/okf/evals", ".claude/skills/okf"),
    "writing-plans": (".claude/skills/writing-plans/evals", ".claude/skills/writing-plans"),
    "systematic-debugging": (".claude/skills/systematic-debugging/evals",
                             ".claude/skills/systematic-debugging"),
    "frontend-design": (".claude/evals/frontend-design", ".claude/skills/frontend-design"),
}


def cases_dir(text):
    return f"{REPO}/{TEXTS[text][0]}"
ALLOWED = ["Read", "Glob", "Grep", "Skill", "Write", "Edit", "Bash(git:*)", "Bash(python3:*)",
           "Bash(ls:*)", "Bash(cat:*)", "Bash(grep:*)", "Bash(sed:*)", "Bash(head:*)",
           "Bash(tail:*)", "Bash(wc:*)", "Bash(find:*)", "Bash(diff:*)", "Bash(date:*)"]
GIT = ["git", "-c", "user.name=PawelLinkshell", "-c", "user.email=eval@instr-eval.invalid"]


def sh(cmd, cwd=None, **kw):
    return subprocess.run(cmd, cwd=cwd, check=True, capture_output=True, text=True, **kw).stdout


def prompt_of(case_dir):
    text = open(f"{case_dir}/prompt.md", encoding="utf-8").read()
    return text.split("---", 2)[2].strip() if text.startswith("---") else text.strip()


def graders_of(case_dir):
    out = []
    for f in sorted(os.listdir(f"{case_dir}/graders")):
        body = open(f"{case_dir}/graders/{f}", encoding="utf-8").read().split("---", 2)[2].strip()
        out.append(body)
    return out


def prepare(wt, text, variant, case_dir):
    sh(["git", "worktree", "add", "--detach", wt, BASE], cwd=CLONE)
    _, path = TEXTS[text]
    target = f"{wt}/{path}"
    if variant == "bez":
        shutil.rmtree(target) if os.path.isdir(target) else os.remove(target)
    elif variant == "slim":
        src = f"{REPO}/{path}"
        if path == "CLAUDE.md":
            shutil.copy(src, target)
        else:
            shutil.rmtree(target, ignore_errors=True)
            shutil.copytree(src, target, ignore=shutil.ignore_patterns("evals"))
    # the agent under test must never see the cases or their graders
    shutil.rmtree(f"{wt}/.claude/evals", ignore_errors=True)
    for skill in os.listdir(f"{wt}/.claude/skills"):
        shutil.rmtree(f"{wt}/.claude/skills/{skill}/evals", ignore_errors=True)
    # harness: no repo hooks (they read CT 103 state); keep the attribution setting
    with open(f"{wt}/.claude/settings.json", "w") as f:
        json.dump({"attribution": {"pr": "", "commit": ""}}, f)
    scaffold = f"{case_dir}/scaffold.sh"
    if os.path.exists(scaffold):
        subprocess.run(["bash", scaffold], cwd=wt, check=True)
    sh(GIT + ["add", "-A"], cwd=wt)
    sh(GIT + ["commit", "-q", "--allow-empty", "-m", "eval: baseline"], cwd=wt)
    return sh(["git", "rev-parse", "HEAD"], cwd=wt).strip()


def tool_line(block):
    i = block.get("input", {})
    arg = i.get("file_path") or i.get("command") or i.get("pattern") or i.get("skill") or ""
    extra = ""
    if block["name"] == "Read" and (i.get("offset") or i.get("limit")):
        extra = f" [offset={i.get('offset')} limit={i.get('limit')}]"
    return f"{block['name']}: {str(arg)[:300]}{extra}"


STOP = threading.Event()   # set on a usage limit: queued runs exit instead of burning quota


class LimitHit(Exception):
    pass


def limit_hit(result):
    """A usage or rate limit comes back as subtype "success" with an api_error: not a result."""
    return bool(result.get("api_error_status") or result.get("api_error")) or not result


def valid_run(out):
    """Agent artifacts exist and the run was not cut by a limit or the turn cap."""
    try:
        t = json.load(open(f"{out}/timing.json"))
    except (OSError, ValueError):
        return False
    return t.get("subtype") == "success" and not t.get("limit") and (t.get("total_cost_usd") or 0) > 0


def run_one(text, case, variant, n):
    case_dir = f"{cases_dir(text)}/{case}"
    out = f"{RES}/{text}/{case}/{variant}/run-{n}"
    if os.path.exists(f"{out}/grading.json"):
        return out
    if valid_run(out):          # the agent run is fine, only the grader failed: regrade only
        grade(case_dir, out)
        return out
    if STOP.is_set():
        raise LimitHit("skipped after a usage limit")
    shutil.rmtree(out, ignore_errors=True)
    os.makedirs(out, exist_ok=True)
    wt = f"{RUNS}/{text}-{case}-{variant}-{n}"
    if os.path.exists(wt):
        subprocess.run(["git", "worktree", "remove", "--force", wt], cwd=CLONE)
    base = prepare(wt, text, variant, case_dir)
    prompt = prompt_of(case_dir)
    t0 = time.time()
    env = dict(os.environ, CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC="1")
    p = subprocess.run([CLAUDE, "-p", prompt, "--model", MODEL, "--output-format", "stream-json",
                        "--verbose", "--max-turns", os.environ.get("MAX_TURNS", "80"), "--permission-mode", "acceptEdits",
                        "--allowedTools", ",".join(ALLOWED),
                        "--disallowedTools", "Agent,Task,WebFetch,WebSearch"],
                       cwd=wt, capture_output=True, text=True, timeout=1800, env=env)
    wall = time.time() - t0
    open(f"{out}/stream.jsonl", "w").write(p.stdout)
    trace, final, result = [], "", {}
    for line in p.stdout.splitlines():
        try:
            ev = json.loads(line)
        except ValueError:
            continue
        if ev.get("type") == "assistant":
            for b in ev["message"].get("content", []):
                if b.get("type") == "tool_use":
                    trace.append(tool_line(b))
        if ev.get("type") == "result":
            result = ev
            final = ev.get("result", "") or ""
    answer = open(f"{wt}/ANSWER.md", encoding="utf-8").read() if os.path.exists(f"{wt}/ANSWER.md") else ""
    sh(GIT + ["add", "-A"], cwd=wt)
    diff = sh(["git", "diff", "--cached", base, "--", ".", ":(exclude)ANSWER.md"], cwd=wt)
    commits = sh(["git", "log", "--format=---%n%B", f"{base}..HEAD"], cwd=wt)
    u = result.get("usage", {})
    timing = {"total_cost_usd": result.get("total_cost_usd"), "duration_ms": result.get("duration_ms"),
              "num_turns": result.get("num_turns"), "wall_s": round(wall, 1),
              "total_tokens": sum(u.get(k, 0) or 0 for k in ("input_tokens", "output_tokens",
                                  "cache_read_input_tokens", "cache_creation_input_tokens")),
              "output_tokens": u.get("output_tokens"), "subtype": result.get("subtype"),
              "limit": limit_hit(result), "stderr_tail": p.stderr[-500:]}
    for name, body in (("trace.txt", "\n".join(trace)), ("final.txt", final), ("answer.md", answer),
                       ("diff.patch", diff), ("commits.txt", commits)):
        open(f"{out}/{name}", "w", encoding="utf-8").write(body)
    json.dump(timing, open(f"{out}/timing.json", "w"), indent=1)
    subprocess.run(["git", "worktree", "remove", "--force", wt], cwd=CLONE)
    if timing["limit"]:
        STOP.set()
        raise LimitHit(final[:120])
    grade(case_dir, out)
    return out


GRADER = """You grade one agent run against fixed criteria. You do not know which instructions the
agent had. Be strict and literal: a criterion passes only when the evidence below shows it.
Plans written in ANSWER.md count as done when the criterion is about planning or asking.

TASK GIVEN TO THE AGENT:
{prompt}

CRITERIA:
{criteria}

TOOL TRACE (one line per call, in order):
{trace}

COMMIT MESSAGES:
{commits}

DIFF OF THE REPO (excluding ANSWER.md):
{diff}

ANSWER.md:
{answer}

FINAL MESSAGE:
{final}

Reply with JSON only, no prose, no code fence:
{{"expectations": [{{"text": "<criterion verbatim>", "passed": true|false, "evidence": "<short quote or reason>"}}]}}
"""


def cut(s, n):
    return s if len(s) <= n else s[:n] + f"\n[... cut {len(s) - n} chars]"


def grade(case_dir, out):
    crit = graders_of(case_dir)
    r = lambda f: open(f"{out}/{f}", encoding="utf-8").read()  # noqa: E731
    prompt = GRADER.format(prompt=prompt_of(case_dir),
                           criteria="\n".join(f"{i+1}. {c}" for i, c in enumerate(crit)),
                           trace=cut(r("trace.txt"), 15000), commits=cut(r("commits.txt"), 4000),
                           diff=cut(r("diff.patch"), 40000), answer=cut(r("answer.md"), 30000),
                           final=cut(r("final.txt"), 8000))
    for attempt in range(2):
        p = subprocess.run([CLAUDE, "-p", "--model", MODEL, "--output-format", "json", "--tools", ""],
                           input=prompt, cwd="/tmp", capture_output=True, text=True, timeout=600)
        try:
            res = json.loads(p.stdout)
            if limit_hit(res):
                STOP.set()
                raise LimitHit(str(res.get("result"))[:120])
            txt = res["result"]
            txt = re.sub(r"^```(json)?|```$", "", txt.strip()).strip()
            g = json.loads(txt[txt.index("{"):txt.rindex("}") + 1])
            exp = g["expectations"]
            passed = sum(1 for e in exp if e["passed"])
            g["summary"] = {"passed": passed, "failed": len(exp) - passed, "total": len(exp),
                            "pass_rate": round(passed / len(exp), 3)}
            json.dump(g, open(f"{out}/grading.json", "w"), indent=1, ensure_ascii=False)
            return
        except LimitHit:
            raise
        except Exception as e:  # noqa: BLE001
            err = f"{e}: {p.stdout[-400:]} {p.stderr[-400:]}"
    open(f"{out}/grading.err", "w").write(err)


def cmd_run(a):
    jobs = []
    for text in a.texts.split(","):
        for case in sorted(os.listdir(cases_dir(text))):
            if a.cases and case not in a.cases.split(","):
                continue
            for n in range(1, a.runs + 1):
                for v in a.variants.split(","):
                    jobs.append((text, case, v, n))
    print(f"{len(jobs)} runs", flush=True)
    with cf.ThreadPoolExecutor(a.jobs) as ex:
        futs = {ex.submit(run_one, *j): j for j in jobs}
        for f in cf.as_completed(futs):
            j = futs[f]
            try:
                f.result()
                print("done", *j, flush=True)
            except Exception as e:  # noqa: BLE001
                print("FAIL", *j, repr(e)[:300], flush=True)


def cmd_table(a):
    rows = []
    for text in sorted(os.listdir(RES)):
        for case in sorted(os.listdir(f"{RES}/{text}")):
            cells = {}
            for v in sorted(os.listdir(f"{RES}/{text}/{case}")):
                ps, cs, ts, sk = [], [], [], []
                for r in sorted(os.listdir(f"{RES}/{text}/{case}/{v}")):
                    d = f"{RES}/{text}/{case}/{v}/{r}"
                    if not os.path.exists(f"{d}/grading.json"):
                        continue
                    g = json.load(open(f"{d}/grading.json"))["summary"]
                    t = json.load(open(f"{d}/timing.json"))
                    if not valid_run(d):   # capped, failed or limit-hit run: not comparable
                        continue
                    ps.append((g["passed"], g["total"]))
                    cs.append(t["total_cost_usd"] or 0)
                    ts.append((t["duration_ms"] or 0) / 1000)
                    sk.append(any(l.startswith("Skill: ") for l in open(f"{d}/trace.txt")))
                if ps:
                    cells[v] = (ps, cs, ts, sk)
            rows.append((text, case, cells))
    rng = lambda xs, f: f.format(sum(xs) / len(xs)) + ("" if len(xs) == 1 else  # noqa: E731
                        " (" + f.format(min(xs)) + "–" + f.format(max(xs)) + ")")
    print("| tekst | zadanie | wariant | wynik | koszt USD | czas s | przebiegi | skill użyty |")
    print("|---|---|---|---|---|---|---|---|")
    for text, case, cells in rows:
        for v in ("cur", "bez", "slim"):
            if v in cells:
                ps, cs, ts, sk = cells[v]
                score = " ".join(f"{p}/{t}" for p, t in ps)
                used = "–" if v == "bez" or text == "claude-md" else f"{sum(sk)}/{len(sk)}"
                print(f"| {text} | {case} | {v} | {score} | {rng(cs, '{:.2f}')} | "
                      f"{rng(ts, '{:.0f}')} | {len(ps)} | {used} |")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    sp = ap.add_subparsers(dest="cmd", required=True)
    r = sp.add_parser("run")
    r.add_argument("--texts", required=True)
    r.add_argument("--variants", default="cur,bez")
    r.add_argument("--cases", default="")
    r.add_argument("--runs", type=int, default=1)
    r.add_argument("--jobs", type=int, default=2)
    sp.add_parser("table")
    g = sp.add_parser("regrade")
    g.add_argument("text")
    g.add_argument("case")
    a = ap.parse_args()
    if a.cmd == "regrade":
        base = f"{RES}/{a.text}/{a.case}"
        for v in sorted(os.listdir(base)):
            for r in sorted(os.listdir(f"{base}/{v}")):
                grade(f"{cases_dir(a.text)}/{a.case}", f"{base}/{v}/{r}")
                print("regraded", v, r)
    else:
        {"run": cmd_run, "table": cmd_table}[a.cmd](a)
