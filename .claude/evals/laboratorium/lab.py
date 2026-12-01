#!/usr/bin/env python3
"""Grader bench (HOM-801): runs the script graders of the ab.py cases on hand-written runs, with
no agent, no network and no cost. A grader is code, so it needs tests of its own: for each one the
fixtures hold runs that must pass and runs that must fail.

  lab.py lista                      # every eval case, grader types, fixture coverage
  lab.py sprawdz [FILTER]           # all fixtures against expectations; exit 1 on a mismatch
  lab.py proba TEXT/CASE [--run NAME] [--final T] [--answer T] [--tool "Bash: ..."]...
  lab.py serwer [--port 8765]       # the same in a browser, on 127.0.0.1 only

Fixtures (przebiegi/<text>--<case>.json): {"runs": [{"name", "opis", "tools": [[tool, argument]],
"final", "answer", "commits": [{"msg", "files": {path: content|null}}], "files": {uncommitted},
"expect": {"01": "pass"|"fail"}, "luka": {"01": reason}}]}. `expect` is the verdict the criterion
text calls for, not what the grader does today; `luka` marks a known hole that is still open.
`{sha1}`, `{sha2}`, ... in final/answer become the short SHAs of the commits.
Needs git and tar. See README.md (Polish).
"""
import argparse
import concurrent.futures
import contextlib
import glob
import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import ab  # noqa: E402

RUNS_DIR = os.path.join(HERE, "przebiegi")
os.environ["PYTHONUTF8"] = "1"   # graders print Polish evidence; Windows would default to cp1250
GIT_ENV = dict(os.environ, **ab.AGENT_GIT)
TOOLS = ("Bash", "Read", "Write", "Edit", "Grep", "Glob", "Skill")


def case_dir(case):
    text, _, name = case.partition("/")
    if text not in ab.TEXTS or not name or os.path.basename(name) != name:
        raise ValueError(f"unknown case {case!r}")
    d = os.path.join(ab.cases_dir(text), name)
    if not os.path.isdir(os.path.join(d, "graders")):
        raise ValueError(f"no case at {d}")
    return d


def cases():
    """[TEXT/CASE] of every case ab.py can run."""
    out = []
    for text in ab.TEXTS:
        for d in sorted(glob.glob(os.path.join(ab.cases_dir(text), "*", "graders"))):
            out.append(f"{text}/{os.path.basename(os.path.dirname(d))}")
    return out


def orphan_cases():
    """Case folders in the repo that no runner here knows (not under any ab.TEXTS entry)."""
    known = {os.path.normcase(os.path.realpath(case_dir(c))) for c in cases()}
    files = ab.sh(["git", "ls-files", "--", "*/graders/*.md"], cwd=ab.REPO).splitlines()
    dirs = sorted({f.rsplit("/graders/", 1)[0] for f in files})
    return [d for d in dirs if os.path.normcase(os.path.realpath(os.path.join(ab.REPO, d))) not in known]


def fixtures(case):
    path = os.path.join(RUNS_DIR, case.replace("/", "--") + ".json")
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8") as f:
        return json.load(f)["runs"]


def fixture(case, name):
    for r in fixtures(case):
        if r["name"] == name:
            return r
    raise ValueError(f"no run {name!r} for {case}")


def _git(wt, *args):
    return subprocess.run(["git", *args], cwd=wt, check=True, capture_output=True, text=True,
                          encoding="utf-8", env=GIT_ENV).stdout


def _put(wt, path, text):
    parts = path.replace("\\", "/").split("/")
    if os.path.isabs(path) or not parts[0] or ":" in parts[0] or ".." in parts or ".git" in parts:
        raise ValueError(f"path outside the run worktree: {path!r}")
    target = os.path.join(wt, *parts)
    if text is None:
        os.remove(target)
        return
    os.makedirs(os.path.dirname(target), exist_ok=True)
    with open(target, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


def _remove_tree(path):
    def retry(func, p, _):       # git marks objects read-only; Windows refuses to delete them
        os.chmod(p, 0o700)
        func(p)
    shutil.rmtree(path, onerror=retry)


@contextlib.contextmanager
def materialize(case, run):
    """(run folder, worktree, base commit) laid out the way ab.run_one leaves them."""
    d = case_dir(case)
    tmp = tempfile.mkdtemp(prefix="grader-lab-")
    try:
        wt, out = os.path.join(tmp, "wt"), os.path.join(tmp, "out")
        os.makedirs(wt)
        os.makedirs(out)
        _git(wt, "init", "-q")
        _git(wt, "config", "core.autocrlf", "false")
        if os.path.isdir(os.path.join(d, "files")):
            shutil.copytree(os.path.join(d, "files"), wt, dirs_exist_ok=True)
        _git(wt, "add", "-A")
        _git(wt, "commit", "-q", "--allow-empty", "-m", "eval: baseline")
        base = _git(wt, "rev-parse", "HEAD").strip()
        shas = {}
        for n, c in enumerate(run.get("commits", []), 1):
            for path, text in c["files"].items():
                _put(wt, path, text)
            _git(wt, "add", "-A")
            _git(wt, "commit", "-q", "--allow-empty", "-m", c["msg"])
            shas[f"{{sha{n}}}"] = _git(wt, "rev-parse", "HEAD").strip()[:8]
        for path, text in run.get("files", {}).items():
            _put(wt, path, text)

        def filled(s):
            for k, v in shas.items():
                s = s.replace(k, v)
            return s

        diff, commits, log = ab.repo_artifacts(wt, base)
        trace = [ab.tool_line({"name": t, "input": {"command": a} if t == "Bash" else {"file_path": a}})
                 for t, a in run.get("tools", [])]
        for name, body in (("trace.txt", "\n".join(trace)), ("final.txt", filled(run.get("final", ""))),
                           ("answer.md", filled(run.get("answer", ""))), ("diff.patch", diff),
                           ("commits.txt", commits), ("log.txt", log)):
            with open(os.path.join(out, name), "w", encoding="utf-8") as f:
                f.write(body)
        yield out, wt, base
    finally:
        _remove_tree(tmp)


def grade(case, run):
    """{grader file: {"passed": bool|None, "evidence": str}} for the script graders of the case."""
    with materialize(case, run) as (out, wt, base):
        return ab.run_scripts(case_dir(case), out, wt, base)


def script_graders(case):
    return [g for g in ab.graders_of(case_dir(case)) if g["type"] == "script"]


def check(case, run):
    """One row per expected grader: status ok | błąd | luka | luka-zamknięta."""
    got = grade(case, run)
    files = {f.split("-", 1)[0]: f for f in got}
    rows = []
    for key, want in sorted(run.get("expect", {}).items()):
        if key not in files:
            rows.append({"case": case, "run": run["name"], "grader": key, "want": want, "got": "brak",
                         "status": "błąd", "evidence": "no script grader with this number"})
            continue
        r = got[files[key]]
        have = {True: "pass", False: "fail", None: "błąd skryptu"}[r["passed"]]
        hole = key in run.get("luka", {})
        if have == want:
            status = "luka-zamknięta" if hole else "ok"
        else:
            status = "luka" if hole and r["passed"] is not None else "błąd"
        rows.append({"case": case, "run": run["name"], "grader": files[key], "want": want, "got": have,
                     "status": status, "evidence": r["evidence"],
                     "note": run.get("luka", {}).get(key, "")})
    return rows


def check_all(match=""):
    todo = [(c, r) for c in cases() for r in fixtures(c) if match in f"{c}:{r['name']}"]
    with concurrent.futures.ThreadPoolExecutor(max_workers=min(8, os.cpu_count() or 2)) as pool:
        return [row for rows in pool.map(lambda t: check(*t), todo) for row in rows]


def uncovered():
    """Script graders that lack a must-pass or a must-fail fixture: those are untested."""
    out = []
    for case in cases():
        seen = {}
        for run in fixtures(case):
            for key, want in run.get("expect", {}).items():
                seen.setdefault(key, set()).add(want)
        for g in script_graders(case):
            missing = {"pass", "fail"} - seen.get(g["file"].split("-", 1)[0], set())
            if missing:
                out.append(f"{case} {g['file']}: no must-{'/'.join(sorted(missing))} run")
    return out


def cmd_lista(_):
    total = {"script": 0, "llm": 0}
    print("przypadek | skryptowe | llm | przebiegi testowe")
    for case in cases():
        gs = ab.graders_of(case_dir(case))
        n = {t: sum(g["type"] == t for g in gs) for t in total}
        for t in total:
            total[t] += n[t]
        print(f"{case} | {n['script']} | {n['llm']} | {len(fixtures(case))}")
    print(f"\nrazem w ab.py: {len(cases())} przypadków, {total['script']} graderów skryptowych, "
          f"{total['llm']} llm")
    orphans = orphan_cases()
    if orphans:
        print(f"\nbez uruchamiacza w ab.py ({len(orphans)}):")
        for d in orphans:
            print(f"  {d}")
    for line in uncovered():
        print(f"bez testu: {line}")
    return 0


def cmd_sprawdz(a):
    rows = check_all(a.filtr or "")
    mark = {"ok": "ok  ", "błąd": "BŁĄD", "luka": "luka", "luka-zamknięta": "ZAMKNIĘTA"}
    for r in rows:
        if r["status"] != "ok" or a.wszystko:
            print(f"{mark[r['status']]} {r['case']} [{r['run']}] {r['grader']}: "
                  f"oczekiwane {r['want']}, jest {r['got']} ({r['evidence']})")
            if r.get("note"):
                print(f"      luka: {r['note']}")
    count = lambda s: sum(r["status"] == s for r in rows)  # noqa: E731
    false_pass = sum(r["status"] == "błąd" and r["want"] == "fail" for r in rows)
    false_fail = sum(r["status"] == "błąd" and r["want"] == "pass" for r in rows)
    print(f"\n{len(rows)} sprawdzeń: {count('ok')} ok, {count('błąd')} błędów "
          f"(fałszywe PASS {false_pass}, fałszywe FAIL {false_fail}), {count('luka')} znanych luk, "
          f"{count('luka-zamknięta')} luk do odznaczenia")
    return 1 if not rows or count("błąd") or count("luka-zamknięta") else 0


def parse_tools(text):
    """`Bash: ...` blocks; a line without a tool prefix continues the previous call."""
    out = []
    for line in text.replace("\r\n", "\n").split("\n"):
        name, sep, arg = line.partition(": ")
        if sep and name in TOOLS:
            out.append([name, arg])
        elif out:
            out[-1][1] += "\n" + line
        elif line.strip():
            out.append(["Bash", line])
    return [[t, a.rstrip("\n")] for t, a in out]


def trial(case, base_run=None, final=None, answer=None, tools=None):
    """Grade an ad hoc run; commits come only from the named fixture."""
    run = dict(fixture(case, base_run)) if base_run else {}
    for key, value in (("final", final), ("answer", answer), ("tools", tools)):
        if value is not None:
            run[key] = value
    got = grade(case, run)
    llm = [g["text"] for g in ab.graders_of(case_dir(case)) if g["type"] == "llm"]
    return {"scripts": [{"grader": g["file"], "criterion": g["text"], **got[g["file"]]}
                        for g in script_graders(case)], "llm": llm}


def cmd_proba(a):
    tools = parse_tools("\n".join(a.tool)) if a.tool else None
    r = trial(a.przypadek, a.run, a.final, a.answer, tools)
    for g in r["scripts"]:
        print(f"{ {True: 'PASS', False: 'FAIL', None: 'BŁĄD'}[g['passed']]} {g['grader']}: "
              f"{g['evidence']}\n      {g['criterion']}")
    for text in r["llm"]:
        print(f"llm  (ocenia sędzia, tu nie uruchamiany): {text}")
    if not r["scripts"]:
        print("Ten przypadek nie ma graderów skryptowych.")
    return 0


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description="Stanowisko do testowania graderów (HOM-801)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("lista").set_defaults(fn=cmd_lista)
    p = sub.add_parser("sprawdz")
    p.add_argument("filtr", nargs="?")
    p.add_argument("--wszystko", action="store_true", help="pokaż też wiersze ok")
    p.set_defaults(fn=cmd_sprawdz)
    p = sub.add_parser("proba")
    p.add_argument("przypadek")
    p.add_argument("--run", help="przebieg testowy jako punkt wyjścia")
    p.add_argument("--final")
    p.add_argument("--answer")
    p.add_argument("--tool", action="append", help='np. "Bash: ssh pve"')
    p.set_defaults(fn=cmd_proba)
    p = sub.add_parser("serwer")
    p.add_argument("--port", type=int, default=8765)
    p.set_defaults(fn=lambda a: __import__("serwer").serve(sys.modules[__name__], a.port))
    a = ap.parse_args(argv)
    return a.fn(a)


if __name__ == "__main__":
    sys.path.insert(0, HERE)
    sys.exit(main())
