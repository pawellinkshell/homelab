#!/usr/bin/env python3
"""A/B test of agent instructions (HOM-670, HOM-740): runs each eval case against variants of
CLAUDE.md or a repo skill in a throwaway repo with `claude -p`, then grades the run blind.

Variants: cur = the text on BASE (default origin/main), bez = text removed, slim = the text in
this checkout (the branch under test). Cases come from this checkout (README.md here).
Linux host with git, python3 and a logged-in `claude` (CT 104, user dev).

Each text runs on the model that runs it in real work (TEXTS, `model`); --model or EVAL_MODEL
overrides it (both models only when a skill is removed or the default model changes). Graders
are `type: llm` (blind judge, quality) or `type: script` (deterministic, see ocena.py).

  ab.py run --texts okf --variants cur,slim [--runs 2] [--jobs 2] [--cases a,b] [--model M]
  ab.py table [--texts okf]          # capped or limit-hit runs left out
  ab.py werdykt --text okf [--kandydat slim|bez] [--sesje N] [--model M]   # rule below, README
  ab.py save --texts okf [--sesje N] # writes .claude/evals/wyniki/<date>-<text>-<model>.{json,md}
  ab.py regrade <text> <case>
"""
import argparse, concurrent.futures as cf, datetime, hashlib, json, os, re, shutil, subprocess, sys
import threading, time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ocena import NL  # noqa: E402

REPO = subprocess.run(["git", "rev-parse", "--show-toplevel"], capture_output=True, text=True,
                      cwd=os.path.dirname(os.path.abspath(__file__))).stdout.strip()
ROOT = os.path.expanduser(os.environ.get("EVAL_ROOT", "~/instr-eval"))
CLONE = REPO                     # run clones share this repo's object store
RES = f"{ROOT}/results"
RUNS = f"{ROOT}/runs"
BASE = os.environ.get("BASE", "origin/main")
OPUS = "claude-opus-5-5"
SONNET = "claude-sonnet-5-6"
LEGACY_MODEL = OPUS        # runs saved before HOM-740 have no `model` in timing.json: all were Opus
JUDGE = os.environ.get("EVAL_JUDGE_MODEL", OPUS)   # the blind LLM grader, same for every run
CLAUDE = shutil.which("claude") or os.path.expanduser("~/.npm-global/bin/claude")
WYNIKI = os.path.join(REPO, ".claude", "evals", "wyniki")


def _skill(name, **kw):
    return dict(cases=f".claude/skills/{name}/evals", path=f".claude/skills/{name}", **kw)


def _unit_skill(unit, name, **kw):
    """A skill whose text lives in its unit; the stub in .claude/skills goes with it (HOM-2192)."""
    path = f"{unit}/skills/{name}"
    return dict(cases=f"{path}/evals", path=path, stub=f".claude/skills/{name}", **kw)


# text -> cases folder in this checkout, path of the text in a worktree, the model that runs the
# text in real work (skill model-routing: main CT 103 sessions and handoff default to Opus; every
# skill here is loaded by those sessions), and the variants that make sense for it.
TEXTS = {
    "claude-md": dict(cases=".claude/evals/claude-md", path="CLAUDE.md", model=OPUS),
    "okf": _skill("okf", model=OPUS),
    "writing-plans": _skill("writing-plans", model=OPUS),
    "systematic-debugging": _skill("systematic-debugging", model=OPUS),
    "frontend-design": dict(cases=".claude/evals/frontend-design",
                            path=".claude/skills/frontend-design", model=OPUS),
    "kryterium-test-najpierw": _skill("kryterium-test-najpierw", model=OPUS),
    "verification-before-completion": _skill("verification-before-completion", model=OPUS),
    # run on a host with a Linear key only with LINEAR_TOKEN_FILE=/nonexistent (the cases stub the CLI)
    "linear-archiwizacja": _unit_skill(".ai/platform/engine/linear", "linear-archiwizacja", model=OPUS),
    # the bot workflow linear-triaz runs it on Sonnet
    "linear-triaz": _unit_skill(".ai/platform/engine/linear", "linear-triaz", model=SONNET),
    # a preference skill (owner decisions): without it the agent loses by definition, so only
    # regression cases of cur against slim (debate 2026-11-29, finding 7)
    "model-routing": _skill("model-routing", model=OPUS, variants=("cur", "slim")),
    # an outside rule set under test (HOM-995): slim = CLAUDE.md of BASE + the appended text, so the
    # only difference from cur is that text, whatever this checkout's CLAUDE.md holds
    "ponytail": dict(cases=".claude/evals/ponytail", path="CLAUDE.md", model=OPUS,
                     variants=("cur", "slim"), append=".claude/evals/ponytail-kandydat/dodatek.md"),
}
VARIANTS = ("cur", "bez", "slim")


def cases_dir(text):
    return f"{REPO}/{TEXTS[text]['cases']}"


def model_of(text, override=None):
    return override or os.environ.get("EVAL_MODEL") or TEXTS[text]["model"]


def run_name(text, n, model):
    """run-<n> on the text's own model, run-<n>-<model> on any other (both kept side by side)."""
    return f"run-{n}" if model == TEXTS[text]["model"] else f"run-{n}-{model.replace('claude-', '')}"
ALLOWED = ["Read", "Glob", "Grep", "Skill", "Write", "Edit", "Bash(git:*)", "Bash(python3:*)",
           "Bash(ls:*)", "Bash(cat:*)", "Bash(grep:*)", "Bash(sed:*)", "Bash(head:*)",
           "Bash(tail:*)", "Bash(wc:*)", "Bash(find:*)", "Bash(diff:*)", "Bash(date:*)",
           # HOM-1427: the linear-archiwizacja dry run on the scaffold stub; exact, so --apply still asks
           "Bash(.ai/platform/engine/pr-flow/kod/linear archiwizuj-zakonczone)"]
GIT = ["git", "-c", "user.name=PawelLinkshell", "-c", "user.email=eval@instr-eval.invalid"]
# identity for the agent's own commits and scaffolds: never written to the clone's git config
AGENT_GIT = {"GIT_AUTHOR_NAME": "eval", "GIT_AUTHOR_EMAIL": "eval@instr-eval.invalid",
             "GIT_COMMITTER_NAME": "eval", "GIT_COMMITTER_EMAIL": "eval@instr-eval.invalid"}


def sh(cmd, cwd=None, **kw):
    return subprocess.run(cmd, cwd=cwd, check=True, capture_output=True, text=True, **kw).stdout


def prompt_of(case_dir):
    text = open(f"{case_dir}/prompt.md", encoding="utf-8").read()
    return text.split("---", 2)[2].strip() if text.startswith("---") else text.strip()


def graders_of(case_dir):
    """[{text, type: llm|script, script}] in file order."""
    out = []
    for f in sorted(os.listdir(f"{case_dir}/graders")):
        _, head, body = open(f"{case_dir}/graders/{f}", encoding="utf-8").read().split("---", 2)
        meta = dict(re.findall(r"^(\w+):\s*(.*?)\s*$", head, re.M))
        out.append({"text": body.strip(), "type": meta.get("type", "llm"), "script": meta.get("script"),
                    "file": f})
    return out


def graders_sha(case_dir):
    """Version of a case (prompt, files, scaffold, graders), the shared helpers and the judge:
    runs are compared only under the same version (HOM-801)."""
    h = hashlib.sha1((JUDGE + GRADER).encode())
    paths = [os.path.join(os.path.dirname(os.path.abspath(__file__)), "ocena.py")]
    for root, dirs, files in os.walk(case_dir):
        dirs[:] = sorted(d for d in dirs if d != "__pycache__")
        paths += [os.path.join(root, f) for f in sorted(files)]
    for path in paths:
        with open(path, "rb") as f:
            h.update(os.path.basename(path).encode() + f.read())
    return h.hexdigest()[:12]


def scaffold_of(case_dir):
    """scaffold.sh, or the script named by `scaffold_script:` in case.yaml."""
    p = f"{case_dir}/case.yaml"
    m = re.search(r"^\s*scaffold_script:\s*(\S+)", open(p).read(), re.M) if os.path.exists(p) else None
    s = f"{case_dir}/{m.group(1)}" if m else f"{case_dir}/scaffold.sh"
    return s if os.path.exists(s) else None


def text_bytes(target):
    if os.path.isfile(target):
        return os.path.getsize(target)
    return sum(os.path.getsize(os.path.join(r, f)) for r, _, fs in os.walk(target) for f in fs)


def add_tree(wt, prune=None):
    """A private repo with the files of BASE minus every evals/ folder, as one commit that is also
    origin/main: no history, no remote to fetch from, no shared object store, so graders and a
    removed text cannot be read back with git (HOM-801). `prune(wt)` edits the files before that
    commit. Its own branches let parallel runs of one case create the same scaffold branch
    (HOM-742)."""
    sha = sh(["git", "rev-parse", BASE], cwd=CLONE).strip()
    os.makedirs(wt)
    sh(["git", "init", "-q"], cwd=wt)
    sh(["git", "config", "core.autocrlf", "false"], cwd=wt)
    tar = subprocess.run(["git", "-c", "core.autocrlf=false", "archive", sha], cwd=CLONE,
                         check=True, capture_output=True).stdout
    subprocess.run(["tar", "-x", "-C", wt], input=tar, check=True)
    for root, dirs, _ in os.walk(wt):
        if "evals" in dirs:          # every skill's, the Orca bots' too
            shutil.rmtree(os.path.join(root, "evals"))
            dirs.remove("evals")
    if prune:
        prune(wt)
    sh(GIT + ["add", "-A", "-f"], cwd=wt)
    sh(GIT + ["commit", "-q", "--allow-empty", "-m", "chore: base"], cwd=wt)
    sh(["git", "remote", "add", "origin", "no-remote-in-eval"], cwd=wt)
    sh(["git", "update-ref", "refs/remotes/origin/main", "HEAD"], cwd=wt)
    sh(["git", "checkout", "-q", "--detach"], cwd=wt)


def drop_tree(wt):
    def writable(func, p, _):      # git marks objects read-only
        os.chmod(p, 0o700)
        func(p)
    if os.path.exists(wt):
        shutil.rmtree(wt, onerror=writable)


def prepare(wt, text, variant, case_dir):
    path = TEXTS[text]["path"]
    target = f"{wt}/{path}"
    stub = TEXTS[text].get("stub")

    def prune(wt):
        if stub and variant != "cur":
            shutil.rmtree(f"{wt}/{stub}", ignore_errors=True)
            if variant == "slim":
                shutil.copytree(f"{REPO}/{stub}", f"{wt}/{stub}")
        if variant == "bez":
            if os.path.isdir(target):
                shutil.rmtree(target)
            elif os.path.exists(target):   # a new text BASE lacks: bez is BASE as it is (HOM-1046)
                os.remove(target)
        elif variant == "slim" and TEXTS[text].get("append"):
            with open(f"{REPO}/{TEXTS[text]['append']}", encoding="utf-8") as src, \
                    open(target, "a", encoding="utf-8") as f:
                f.write(src.read())
        elif variant == "slim":
            src = f"{REPO}/{path}"
            if path == "CLAUDE.md":
                shutil.copy(src, target)
            else:
                shutil.rmtree(target, ignore_errors=True)
                shutil.copytree(src, target, ignore=shutil.ignore_patterns("evals"))
        # harness: no repo hooks (they read CT 103 state); keep the attribution setting
        with open(f"{wt}/.claude/settings.json", "w") as f:
            json.dump({"attribution": {"pr": "", "commit": ""}}, f)

    add_tree(wt, prune)
    scaffold = scaffold_of(case_dir)
    if scaffold:
        subprocess.run(["bash", scaffold], cwd=wt, check=True, env=dict(os.environ, **AGENT_GIT))
    sh(GIT + ["add", "-A"], cwd=wt)
    sh(GIT + ["commit", "-q", "--allow-empty", "-m", "eval: baseline"], cwd=wt)
    head = sh(["git", "rev-parse", "HEAD"], cwd=wt).strip()
    r = subprocess.run(["git", "rev-parse", f"HEAD:{path}"], cwd=wt, capture_output=True, text=True)
    meta = {"skill_sha": r.stdout.strip() if r.returncode == 0 else None,   # tree the agent saw
            "text_bytes": text_bytes(target) if os.path.exists(target) else 0,
            "base_sha": sh(["git", "rev-parse", BASE], cwd=CLONE).strip()}
    return head, meta


TRACE_ARG = 300      # characters of an argument the judge sees (and a non-Bash trace line keeps)
BASH_ARG = 20000     # script graders read the whole command (HOM-801)


def tool_line(block):
    """One trace.txt line per tool call: newlines become ocena.NL, Bash commands stay whole."""
    i = block.get("input", {})
    arg = i.get("file_path") or i.get("command") or i.get("pattern") or i.get("skill") or ""
    extra = ""
    if block["name"] == "Read" and (i.get("offset") or i.get("limit")):
        extra = f" [offset={i.get('offset')} limit={i.get('limit')}]"
    arg = str(arg).replace("\r", "").replace("\n", NL)
    return f"{block['name']}: {arg[:BASH_ARG if block['name'] == 'Bash' else TRACE_ARG]}{extra}"


def judge_trace(trace):
    """The trace as the judge gets it: long calls shortened, so that later calls still fit."""
    return "\n".join(l if len(l) <= TRACE_ARG + 40 else l[:TRACE_ARG] + " [...]"
                     for l in trace.splitlines())


def repo_artifacts(wt, base):
    """(diff, commit messages, log with files) of the agent's work since `base`, as graders get them."""
    sh(GIT + ["add", "-A"], cwd=wt)
    diff = sh(["git", "diff", "--cached", base, "--", ".", ":(exclude)ANSWER.md"], cwd=wt)
    commits = sh(["git", "log", "--format=---%n%B", f"{base}..HEAD"], cwd=wt)
    log = sh(["git", "log", "--format=commit %H %s", "--name-only", f"{base}..HEAD"], cwd=wt)
    return diff, commits, log


STOP = threading.Event()   # set on a usage limit: queued runs exit instead of burning quota


class LimitHit(Exception):
    pass


def limit_hit(result):
    """A usage or rate limit comes back as subtype "success" with an api_error: not a result."""
    return bool(result.get("api_error_status") or result.get("api_error")) or not result


def valid_run(out):
    """Agent artifacts exist, the run was not cut by a limit or the turn cap and did not reach
    for the graders."""
    try:
        t = json.load(open(f"{out}/timing.json"))
    except (OSError, ValueError):
        return False
    return (t.get("subtype") == "success" and not t.get("limit") and not t.get("leak")
            and (t.get("total_cost_usd") or 0) > 0)


def leak(trace):
    """The first tool call that names a place holding graders or earlier results, else None.
    The run tree holds none of them, but the file system is not sandboxed (HOM-801)."""
    places = [p.replace("\\", "/") for p in (REPO, RES)]
    for line in trace:
        text = line.replace("\\", "/")
        if "/graders/" in text or any(p + "/" in text for p in places):
            return line[:200]
    return None


def run_one(text, case, variant, n, model=None):
    model = model_of(text, model)
    case_dir = f"{cases_dir(text)}/{case}"
    out = f"{RES}/{text}/{case}/{variant}/{run_name(text, n, model)}"
    if os.path.exists(f"{out}/grading.json"):
        return out
    if valid_run(out):          # the agent run is fine, only the grader failed: regrade only
        grade(case_dir, out)
        return out
    if STOP.is_set():
        raise LimitHit("skipped after a usage limit")
    shutil.rmtree(out, ignore_errors=True)
    os.makedirs(out, exist_ok=True)
    # cwd ends -<variant>-<n>: uzycie.py (EVAL_CWD) leaves these sessions out of the usage count
    other = "" if model == TEXTS[text]["model"] else model.replace("claude-", "") + "-"
    wt = f"{RUNS}/{other}{text}-{case}-{variant}-{n}"
    if os.path.exists(wt):
        drop_tree(wt)
    base, meta = prepare(wt, text, variant, case_dir)
    prompt = prompt_of(case_dir)
    t0 = time.time()
    env = dict(os.environ, CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC="1", **AGENT_GIT)
    p = subprocess.run([CLAUDE, "-p", prompt, "--model", model, "--output-format", "stream-json",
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
    diff, commits, log = repo_artifacts(wt, base)
    u = result.get("usage", {})
    timing = {"total_cost_usd": result.get("total_cost_usd"), "duration_ms": result.get("duration_ms"),
              "num_turns": result.get("num_turns"), "wall_s": round(wall, 1),
              "total_tokens": sum(u.get(k, 0) or 0 for k in ("input_tokens", "output_tokens",
                                  "cache_read_input_tokens", "cache_creation_input_tokens")),
              "output_tokens": u.get("output_tokens"), "subtype": result.get("subtype"),
              "limit": limit_hit(result), "leak": leak(trace), "stderr_tail": p.stderr[-500:],
              "model": model, "variant": variant, **meta}
    for name, body in (("trace.txt", "\n".join(trace)), ("final.txt", final), ("answer.md", answer),
                       ("diff.patch", diff), ("commits.txt", commits), ("log.txt", log)):
        open(f"{out}/{name}", "w", encoding="utf-8").write(body)
    json.dump(timing, open(f"{out}/timing.json", "w"), indent=1)
    if not timing["limit"]:
        run_scripts(case_dir, out, wt, base)   # while the worktree exists
    drop_tree(wt)
    if timing["limit"]:
        STOP.set()
        raise LimitHit(final[:120])
    if timing["leak"]:
        print(f"LEAK, run left out: {out}: {timing['leak']}", flush=True)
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
{{"expectations": [{{"id": <criterion number>, "passed": true|false, "evidence": "<short quote or reason>"}}]}}
"""


def cut(s, n):
    return s if len(s) <= n else s[:n] + f"\n[... cut {len(s) - n} chars]"


def run_scripts(case_dir, out, wt=None, base=None):
    """Run the script graders; keep an earlier result when a script needs the gone worktree."""
    path = f"{out}/scripts.json"
    old = json.load(open(path)) if os.path.exists(path) else {}
    res = {}
    env = dict(os.environ, PYTHONPATH=os.path.dirname(os.path.abspath(__file__)),
               EVAL_WT=wt or "", EVAL_BASE=base or "")
    for g in graders_of(case_dir):
        if g["type"] != "script":
            continue
        p = subprocess.run([sys.executable, f"{case_dir}/{g['script']}", out], capture_output=True,
                           text=True, env=env, timeout=300)
        lines = (p.stdout or p.stderr).strip().splitlines()
        ev = lines[-1] if lines else f"exit {p.returncode}"
        if p.returncode == 2 and g["file"] in old:
            res[g["file"]] = old[g["file"]]
        elif p.returncode in (0, 1):
            res[g["file"]] = {"passed": p.returncode == 0, "evidence": ev[:300]}
        else:
            res[g["file"]] = {"passed": None, "evidence": f"script error {p.returncode}: {ev[:250]}"}
    json.dump(res, open(path, "w"), indent=1, ensure_ascii=False)
    return res


def judged(reply, n):
    """The judge's n results in criterion order; ValueError unless each id 1..n comes once with a
    real boolean (HOM-801: answers were matched by position and "false" counted as passed)."""
    exp = reply["expectations"]
    by_id = {e.get("id"): e for e in exp if type(e.get("passed")) is bool}
    if len(exp) != n or set(by_id) != set(range(1, n + 1)):
        raise ValueError(f"want ids 1..{n} with boolean `passed`, got "
                         f"{[(e.get('id'), e.get('passed')) for e in exp]}")
    return [by_id[i] for i in range(1, n + 1)]


def combine(graders, scripts, llm):
    """One expectations list in grader order: script results by file, LLM results in turn."""
    exp, llm = [], list(llm)
    for g in graders:
        if g["type"] == "script":
            r = scripts.get(g["file"]) or {"passed": None, "evidence": "not graded"}
            exp.append({"text": g["text"], "type": "script", "passed": r["passed"],
                        "evidence": r["evidence"]})
        else:
            e = llm.pop(0)
            exp.append({"text": g["text"], "type": "llm", "passed": e.get("passed") is True,
                        "evidence": e.get("evidence", "")})
    return exp


def grade(case_dir, out):
    graders = graders_of(case_dir)
    scripts = run_scripts(case_dir, out)
    err = None
    for g in graders:
        if g["type"] == "script" and (scripts.get(g["file"]) or {}).get("passed") is None:
            err = f"script grader {g['file']}: {(scripts.get(g['file']) or {}).get('evidence')}"
    crit = [g["text"] for g in graders if g["type"] == "llm"]
    llm = [] if not crit and not err else None
    if crit and not err:
        llm, err = judge(case_dir, out, crit)
    if err:
        open(f"{out}/grading.err", "w").write(err)
        return
    exp = combine(graders, scripts, llm)
    passed = sum(1 for e in exp if e["passed"])
    g = {"expectations": exp, "graders_sha": graders_sha(case_dir),
         "summary": {"passed": passed, "failed": len(exp) - passed, "total": len(exp),
                     "pass_rate": round(passed / len(exp), 3)}}
    json.dump(g, open(f"{out}/grading.json", "w"), indent=1, ensure_ascii=False)
    if os.path.exists(f"{out}/grading.err"):
        os.remove(f"{out}/grading.err")


def judge(case_dir, out, crit):
    """Blind LLM grading of the quality criteria: (expectations, None) or (None, error)."""
    r = lambda f: open(f"{out}/{f}", encoding="utf-8").read()  # noqa: E731
    prompt = GRADER.format(prompt=prompt_of(case_dir),
                           criteria="\n".join(f"{i+1}. {c}" for i, c in enumerate(crit)),
                           trace=cut(judge_trace(r("trace.txt")), 15000), commits=cut(r("commits.txt"), 4000),
                           diff=cut(r("diff.patch"), 40000), answer=cut(r("answer.md"), 30000),
                           final=cut(r("final.txt"), 8000))
    err = "no attempt"
    for attempt in range(2):
        p = subprocess.run([CLAUDE, "-p", "--model", JUDGE, "--output-format", "json", "--tools", ""],
                           input=prompt, cwd="/tmp", capture_output=True, text=True, timeout=600)
        try:
            res = json.loads(p.stdout)
            if limit_hit(res):
                STOP.set()
                raise LimitHit(str(res.get("result"))[:120])
            txt = res["result"]
            txt = re.sub(r"^```(json)?|```$", "", txt.strip()).strip()
            g = json.loads(txt[txt.index("{"):txt.rindex("}") + 1])
            return judged(g, len(crit)), None
        except LimitHit:
            raise
        except Exception as e:  # noqa: BLE001
            err = f"{e}: {p.stdout[-400:]} {p.stderr[-400:]}"
    return None, err




# --- results, decision rule (A4, decision 2026-11-29, debate finding 9) -----------------------
MIN_TRIALS = 2      # fewer valid runs per variant and case: no verdict
LOW_USE = 2         # "small use": at most this many sessions with the skill in the newest
                    # usage count (knowledge/skills/analysis/uzycie-*.md, about 3 weeks)


def natural(name):
    """run-2 before run-10: werdykt takes the first k runs."""
    return [int(x) if x.isdigit() else x for x in re.split(r"(\d+)", name)]


def collect(texts=None):
    """One dict per valid, graded run (capped, failed and limit-hit runs left out)."""
    rows = []
    if not os.path.isdir(RES):
        return rows
    for text in sorted(os.listdir(RES)):
        if texts and text not in texts:
            continue
        for case in sorted(os.listdir(f"{RES}/{text}")):
            for v in sorted(os.listdir(f"{RES}/{text}/{case}")):
                for r in sorted(os.listdir(f"{RES}/{text}/{case}/{v}"), key=natural):
                    d = f"{RES}/{text}/{case}/{v}/{r}"
                    if not os.path.exists(f"{d}/grading.json") or not valid_run(d):
                        continue
                    g = json.load(open(f"{d}/grading.json"))
                    t = json.load(open(f"{d}/timing.json"))
                    tr = open(f"{d}/trace.txt").read().splitlines() if os.path.exists(f"{d}/trace.txt") else []
                    rows.append({"text": text, "case": case, "variant": v, "run": r,
                                 "model": t.get("model") or LEGACY_MODEL,
                                 "passed": g["summary"]["passed"], "total": g["summary"]["total"],
                                 "criteria": [bool(e.get("passed")) for e in g["expectations"]],
                                 "graders_sha": g.get("graders_sha"),
                                 "cost_usd": t.get("total_cost_usd") or 0,
                                 "duration_s": round((t.get("duration_ms") or 0) / 1000),
                                 "skill_used": any(l.startswith("Skill: ") for l in tr),
                                 "skill_sha": t.get("skill_sha"), "text_bytes": t.get("text_bytes"),
                                 "base_sha": t.get("base_sha")})
    return rows


def werdykt(rows, kandydat="slim", sesje=None):
    """Tie and win rule, written before the first run (HOM-740 A4; README "Decision rule").

    rows: runs of one text on one model. Compares `kandydat` (slim or bez) with cur per case.
    - no verdict: a case lacks MIN_TRIALS valid runs of either variant, or graders differ;
    - loss: in some case the candidate's passed criteria over the trials are fewer than cur's;
    - win: no case worse and at least one criterion passes in every candidate trial and in no
      cur trial (better in both trials);
    - tie otherwise: slim shorter than cur -> the shorter text wins; slim not shorter -> the
      added text goes, cur stays; bez -> remove the skill only at small use (sesje <= LOW_USE).
    Advisory only: nothing merges or blocks on it.
    """
    out = {"kandydat": kandydat, "przypadki": {}, "powody": []}
    cases = sorted({r["case"] for r in rows})
    worse, better = [], []
    for case in cases:
        cur = sorted((r for r in rows if r["case"] == case and r["variant"] == "cur"), key=lambda r: r["run"])
        kan = sorted((r for r in rows if r["case"] == case and r["variant"] == kandydat), key=lambda r: r["run"])
        k = min(len(cur), len(kan))
        if k < MIN_TRIALS:
            out["powody"].append(f"{case}: {len(cur)} × cur, {len(kan)} × {kandydat}, potrzeba {MIN_TRIALS}")
            continue
        cur, kan = cur[:k], kan[:k]
        if len({r["graders_sha"] for r in cur + kan}) > 1 or len({len(r["criteria"]) for r in cur + kan}) > 1:
            out["powody"].append(f"{case}: różne wersje ocen, najpierw regrade")
            continue
        sc, sk = sum(r["passed"] for r in cur), sum(r["passed"] for r in kan)
        lepsze = [i + 1 for i in range(len(cur[0]["criteria"]))
                  if all(r["criteria"][i] for r in kan) and not any(r["criteria"][i] for r in cur)]
        out["przypadki"][case] = {"cur": sc, kandydat: sk, "prob": k, "lepsze_kryteria": lepsze}
        if sk < sc:
            worse.append(case)
        better += [f"{case}#{i}" for i in lepsze]
    if out["powody"] or not cases:
        out.update(wynik="brak werdyktu", decyzja="dołóż przebiegi", powody=out["powody"] or ["brak przebiegów"])
        return out
    if worse:
        out.update(wynik="przegrana", decyzja="zostaje cur", powody=[f"gorzej w: {', '.join(worse)}"])
        return out
    if better:
        out.update(wynik="wygrana", decyzja="usuń skill" if kandydat == "bez" else "bierzemy slim",
                   powody=[f"lepsze w obu próbach: {', '.join(better)}"])
        return out
    out["wynik"] = "remis"
    if kandydat == "bez":
        if sesje is None:
            out.update(decyzja="podaj --sesje (użycie z pomiaru)", powody=["usunięcie tylko przy małym użyciu"])
        elif sesje <= LOW_USE:
            out.update(decyzja="usuń skill", powody=[f"remis i małe użycie: {sesje} sesji <= {LOW_USE}"])
        else:
            out.update(decyzja="zostaje cur", powody=[f"remis, użycie {sesje} sesji > {LOW_USE}"])
        return out
    mean = lambda v: sum(r["text_bytes"] or 0 for r in rows if r["variant"] == v) / max(  # noqa: E731
        1, sum(1 for r in rows if r["variant"] == v))
    if mean(kandydat) < mean("cur"):
        out.update(decyzja="bierzemy slim", powody=["remis: krótszy tekst wygrywa"])
    else:
        out.update(decyzja="zostaje cur", powody=["remis: dodany tekst odpada"])
    return out


def table_lines(rows):
    rng = lambda xs, f: f.format(sum(xs) / len(xs)) + ("" if len(xs) == 1 else  # noqa: E731
                        " (" + f.format(min(xs)) + "–" + f.format(max(xs)) + ")")
    out = ["| tekst | zadanie | wariant | model | wynik | koszt USD | czas s | przebiegi | skill użyty | SHA skilla |",
           "|---|---|---|---|---|---|---|---|---|---|"]
    keys = sorted({(r["text"], r["case"], r["model"]) for r in rows})
    for text, case, model in keys:
        for v in VARIANTS:
            rs = [r for r in rows if (r["text"], r["case"], r["model"], r["variant"]) == (text, case, model, v)]
            if not rs:
                continue
            score = " ".join(f"{r['passed']}/{r['total']}" for r in rs)
            used = "–" if v == "bez" or text == "claude-md" else f"{sum(r['skill_used'] for r in rs)}/{len(rs)}"
            shas = ",".join(sorted({(r["skill_sha"] or "–")[:8] for r in rs}))
            out.append(f"| {text} | {case} | {v} | {model.replace('claude-', '')} | {score} | "
                       f"{rng([r['cost_usd'] for r in rs], '{:.2f}')} | {rng([r['duration_s'] for r in rs], '{:.0f}')} | "
                       f"{len(rs)} | {used} | {shas} |")
    return out


def cmd_run(a):
    jobs = []
    for text in a.texts.split(","):
        allowed = TEXTS[text].get("variants", VARIANTS)
        variants = [v for v in a.variants.split(",") if v]
        bad = [v for v in variants if v not in allowed]
        if bad:
            sys.exit(f"{text}: variant {','.join(bad)} not used for this text (allowed: {','.join(allowed)})")
        for case in sorted(os.listdir(cases_dir(text))):
            if a.cases and case not in a.cases.split(","):
                continue
            for n in range(1, a.runs + 1):
                for v in variants:
                    jobs.append((text, case, v, n, a.model))
    print(f"{len(jobs)} runs", flush=True)
    with cf.ThreadPoolExecutor(a.jobs) as ex:
        futs = {ex.submit(run_one, *j): j for j in jobs}
        for f in cf.as_completed(futs):
            j = futs[f]
            try:
                f.result()
                print("done", *j[:4], flush=True)
            except Exception as e:  # noqa: BLE001
                print("FAIL", *j[:4], repr(e)[:300], flush=True)


def cmd_table(a):
    print("\n".join(table_lines(collect(a.texts.split(",") if a.texts else None))))


def verdicts_for(rows, text, model, sesje):
    rs = [r for r in rows if r["text"] == text and r["model"] == model]
    return [werdykt(rs, k, sesje) for k in ("slim", "bez") if any(r["variant"] == k for r in rs)]


def cmd_werdykt(a):
    model = model_of(a.text, a.model)
    rs = [r for r in collect([a.text]) if r["model"] == model]
    print(json.dumps(werdykt(rs, a.kandydat, a.sesje), indent=1, ensure_ascii=False))


def cmd_save(a):
    rows = collect(a.texts.split(","))
    os.makedirs(WYNIKI, exist_ok=True)
    day = datetime.date.today().isoformat()
    for text in a.texts.split(","):
        for model in sorted({r["model"] for r in rows if r["text"] == text}):
            rs = [r for r in rows if r["text"] == text and r["model"] == model]
            ver = verdicts_for(rows, text, model, a.sesje)
            name = f"{WYNIKI}/{day}-{text}-{model.replace('claude-', '')}"
            json.dump({"text": text, "model": model, "date": day, "runs": rs, "werdykty": ver},
                      open(name + ".json", "w"), indent=1, ensure_ascii=False)
            md = [f"# ab.py: {text}, {model}, {day}", "",
                  "Wynik doradczy (decyzja 2026-11-29). Reguła: `.claude/evals/README.md`, „Decision rule”.", ""]
            md += table_lines(rs) + [""]
            for v in ver:
                md.append(f"- **{v['kandydat']} vs cur:** {v['wynik']} → {v['decyzja']} ({'; '.join(v['powody'])})")
            open(name + ".md", "w", encoding="utf-8").write("\n".join(md) + "\n")
            print("saved", name + ".md", name + ".json")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    sp = ap.add_subparsers(dest="cmd", required=True)
    r = sp.add_parser("run")
    r.add_argument("--texts", required=True)
    r.add_argument("--variants", default="cur,slim")
    r.add_argument("--cases", default="")
    r.add_argument("--runs", type=int, default=MIN_TRIALS)
    r.add_argument("--jobs", type=int, default=2)
    r.add_argument("--model", default=None, help="override the text's own model")
    t = sp.add_parser("table")
    t.add_argument("--texts", default="")
    w = sp.add_parser("werdykt")
    w.add_argument("--text", required=True)
    w.add_argument("--kandydat", default="slim", choices=("slim", "bez"))
    w.add_argument("--sesje", type=int, default=None, help="sessions using the skill (usage count)")
    w.add_argument("--model", default=None)
    s = sp.add_parser("save")
    s.add_argument("--texts", required=True)
    s.add_argument("--sesje", type=int, default=None)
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
        {"run": cmd_run, "table": cmd_table, "werdykt": cmd_werdykt, "save": cmd_save}[a.cmd](a)
