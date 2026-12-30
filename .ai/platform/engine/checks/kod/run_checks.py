#!/usr/bin/env python3
"""Run the oracles of the Verifiability Matrix that the changed files call for (HOM-70, HOM-394).

Used by the Orca workflow `homelab-pr` and by PR checks in CI.

Changed files = diff of the merge base with --base, plus uncommitted and untracked files.
Which checks run comes from `.ai/verifiability-matrix.json` (.ai/platform/engine/checks/kod/matrix.py), not from
this file: every change type whose paths match a changed file (or `removed: true` when a file was
deleted or renamed) adds its static and behavioral oracles of stage `checks`; the union runs in
the matrix's oracle order. Type `checks` (.ai/platform/engine/checks/kod/**, the matrix itself) has `all: "static"`:
every static oracle plus the check tests, not every module's tests (HOM-858); --all runs every
oracle of stage `checks`. Oracles of stage `advisory` (macierz-replay, HOM-859: information for
the review, run by hand in CT 103), `review` (pr-review) and `deploy`
(wdroz.py smoke, Orca load) are listed, not run here, not even with --all.

Fixed rules outside the matrix:
- no changes at all -> error with --require-changes (the task was not done), else nothing to check,
- an invalid matrix -> error (matrix.py --validate),
- builtin oracle `deploy-docs`: deploy/ changed without documentation (any *.md) ->
  error; skipped for Renovate PRs (PR_AUTHOR=renovate[bot]): image updates have no docs.
  With --all it fails only where the normal selection would include it (HOM-2133).

Ledger (HOM-379): each oracle's result is one CHECK_PASSED/CHECK_FAILED event with
data.oracle (passes first, then failures), via .ai/platform/engine/ledger/kod/zdarzenie, issue from the branch
name (hom-n) or the newest HOM-xx in base..HEAD commit messages. Not written in GitHub CI
(CI set), with --no-events, or without an issue; a ledger error only warns. HOM-396: data.sha
and data.branch of HEAD (sha only for a clean tree) make a passing run a restart point.

Parallel (HOM-862): the selected scripts run in a pool of --jobs threads (default $RUN_CHECKS_JOBS,
else the CPUs this process may use, at most MAX_JOBS; --jobs 1 = one after another). A script that
two oracles list runs once. Output, summary, exit code and ledger events keep the selection order,
so they are the same as in a serial run; with a pool the output always is captured (--verbose
prints all of it, stderr merged into stdout).

Cache (HOM-862): a PASS is stored per host under $RUN_CHECKS_CACHE, else
~/.local/state/homelab/run-checks (never /tmp, never shared), and reused when the key is equal:
HEAD tree, merge base, authors and messages of base..HEAD, script, the oracle's matrix entry,
Python version and the environment variables oracles read (KEY_ENV). Only with a clean tree
(untracked files feed oracles but not the tree hash), never in CI, never with --no-cache; a FAIL
is never stored. Entries older than CACHE_DAYS are removed.

Stop (HOM-887): on SIGTERM (etap2's limit) it prints `run_checks: stopped by signal 15; still
running: <scripts>`, kills those scripts and exits 124.

Usage: python3 .ai/platform/engine/checks/kod/run_checks.py [--base main] [--require-changes] [--all] [--no-events]
       [--verbose] [--jobs N] [--no-cache]
Run from the repo root. Exit code 0 = all selected checks passed.
"""
import argparse
import concurrent.futures
import hashlib
import importlib.machinery
import importlib.util
import json
import os
import re
import signal
import subprocess
import sys
import tempfile
import threading
import time

CHECKS_DIR = os.path.dirname(os.path.abspath(__file__))
RUNNING = {}  # HOM-887: script -> Popen of the oracle scripts running now
RUNNING_LOCK = threading.Lock()
STOP_EXIT = 124  # HOM-887: stopped by SIGTERM
sys.path.insert(0, CHECKS_DIR)
import matrix  # noqa: E402

ROOT = matrix.ROOT
ZDARZENIE = os.path.join(ROOT, ".ai/platform/engine/ledger/kod/zdarzenie")
MAX_JOBS = 8
CACHE_FORMAT = 1
CACHE_DAYS = 7
# Environment the oracle scripts read (grep os.environ in their sources); HOMELAB_BASE is the merge base.
KEY_ENV = ("PR_AUTHOR", "GITHUB_EVENT_PATH", "PR_BODY", "HEAD_SHA", "GH", "GH_BIN",
           "OKF_BIN", "OKF_SCORECARD", "ZDARZENIA_PLIK")


def git(*args, text=True):
    return os.fsdecode(subprocess.run(["git", *args], check=True, capture_output=True, text=text).stdout)


def changed_files(base):
    """Return (all changed paths, deleted or renamed-away paths)."""
    merge_base = git("merge-base", base, "HEAD").strip()
    changed, removed = set(), set()
    # --no-renames: a rename shows up as D old + A new, so the old path counts as removed.
    # -z: without it Git C-quotes unusual paths; bytes: text mode would turn a CR in a path into LF.
    fields = git("diff", "--name-status", "-z", "--no-renames", merge_base, text=False).split("\0")[:-1]
    for status, path in zip(fields[::2], fields[1::2]):
        changed.add(path)
        if status == "D":
            removed.add(path)
    changed.update(git("ls-files", "-z", "--others", "--exclude-standard", text=False).split("\0")[:-1])
    return sorted(changed), removed


def is_doc(path):
    return path.endswith(".md")


def select(changed, removed, run_all=False, m=None):
    """Return [(oracle id, script path or None for builtin, reason)] of stage `checks`."""
    m = m or matrix.load()
    if not m.get("expanded"):
        m = matrix.expand(m, () if run_all else changed)
    if run_all:
        types = [{"id": "--all", "all": True}]
    else:
        types = matrix.types_for(m, changed, removed)
    out = []
    for oid, o, tids in matrix.oracles_for(m, types, stage="checks"):
        reason = "--all" if run_all else "types: " + ", ".join(tids)
        if o.get("builtin"):
            out.append((oid, None, reason))
        out += [(oid, p, reason) for p in matrix.resolve(o)]
    # a stack or module oracle (HOM-1115, after the matrix's own) skips scripts already listed
    kept, listed = [], set()
    for u in out:
        if ":" in u[0] and u[1] in listed:
            continue
        listed.add(u[1])
        kept.append(u)
    return kept


def issue_of(base):
    """HOM-xx for the ledger: branch name first, then the newest commit message naming one."""
    try:
        branch = git("rev-parse", "--abbrev-ref", "HEAD").strip()
    except subprocess.CalledProcessError:
        branch = ""
    hit = re.search(r"(?:^|[/_-])hom-(\d{1,5})(?=$|[/_-])", branch, re.I)
    if hit:
        return "HOM-" + hit.group(1)
    try:
        log = git("log", "--format=%B", "%s..HEAD" % base)
    except subprocess.CalledProcessError:
        return None
    hit = re.search(r"\bHOM-\d{1,5}\b", log)
    return hit.group(0) if hit else None


def head_commit():
    """(sha, branch) of HEAD when the tree is clean, else (None, branch): a SHA is a restart point
    (HOM-396) only when the checks ran on exactly that commit."""
    try:
        branch = git("rev-parse", "--abbrev-ref", "HEAD").strip()
        branch = None if branch == "HEAD" else branch
        if git("status", "--porcelain").strip():
            return None, branch
        return git("rev-parse", "HEAD").strip(), branch
    except (subprocess.CalledProcessError, OSError):
        return None, None


def record(results, base, issue):
    """One CHECK_PASSED/CHECK_FAILED per oracle (passes first, so the last event of a red run is
    a failure). Never fails the caller."""
    try:
        loader = importlib.machinery.SourceFileLoader("zdarzenie", ZDARZENIE)
        spec = importlib.util.spec_from_loader("zdarzenie", loader)
        zd = importlib.util.module_from_spec(spec)
        loader.exec_module(zd)
        per = {}
        for oid, kind, script, ok, _ in results:
            r = per.setdefault(oid, {"oracle": oid, "kind": kind, "ok": True, "failed": []})
            if not ok:
                r["ok"] = False
                r["failed"].append(script)
        session = os.environ.get("CLAUDE_CODE_SESSION_ID")
        sha, branch = head_commit()
        for r in sorted(per.values(), key=lambda r: not r["ok"]):
            data = {"oracle": r["oracle"], "kind": r["kind"], "base": base}
            data.update({k: v for k, v in (("sha", sha), ("branch", branch)) if v})
            if r["failed"]:
                data["failed"] = r["failed"]
            zd.append(zd.make("CHECK_PASSED" if r["ok"] else "CHECK_FAILED", issue, session,
                              "run_checks", data))
    except Exception as e:  # noqa: BLE001 - the ledger never changes the check result
        print("run_checks: ledger: %s" % e, file=sys.stderr)


def default_base():
    """origin/main when the clone has it: a worktree cannot move the local `main` checked out in the
    main checkout, and moving it by hand leaves that checkout's files stale (HOM-720)."""
    r = subprocess.run(["git", "rev-parse", "--verify", "-q", "origin/main"], capture_output=True, text=True)
    return "origin/main" if r.returncode == 0 else "main"


def shown(text, rc):
    """Output lines of one check: all when it failed, else the last line and the warnings. A Claude
    Code session saves long output to a file under ~/.claude that the gate then refuses to read,
    so agents ran the checks again (HOM-779)."""
    lines = [l for l in text.splitlines() if l.strip()]
    if rc:
        return text.splitlines()
    return [l[:300] for l in lines if l.startswith(("WARN", "warning:"))][:10] + [l[:300] for l in lines[-1:]]


def default_jobs():
    """$RUN_CHECKS_JOBS, else the CPUs this process may use (an LXC guest's os.cpu_count() can be
    the host's), capped at MAX_JOBS."""
    env = os.environ.get("RUN_CHECKS_JOBS", "").strip()
    if env.isdigit() and int(env) > 0:
        return min(int(env), MAX_JOBS)
    try:
        n = len(os.sched_getaffinity(0))
    except AttributeError:  # not Linux
        n = os.cpu_count() or 1
    return max(1, min(n, MAX_JOBS))


def cache_dir():
    return os.environ.get("RUN_CHECKS_CACHE") or os.path.join(
        os.path.expanduser("~"), ".local", "state", "homelab", "run-checks")


def cache_context(base):
    """Key inputs shared by every oracle, or None when the tree is not clean."""
    try:
        if git("status", "--porcelain").strip():
            return None
        merge_base = git("merge-base", base, "HEAD").strip()
        log = git("log", "--format=%an%x00%ae%x00%B%x00", merge_base + "..HEAD")
        return {"format": CACHE_FORMAT, "tree": git("rev-parse", "HEAD^{tree}").strip(),
                "base": merge_base, "log": hashlib.sha256(log.encode("utf-8")).hexdigest(),
                "python": sys.version, "env": {k: os.environ.get(k, "") for k in KEY_ENV}}
    except (subprocess.CalledProcessError, OSError):
        return None


def cache_key(ctx, oid, oracle, script):
    data = dict(ctx, oracle=oid, entry=oracle, script=script)
    return hashlib.sha256(json.dumps(data, sort_keys=True).encode("utf-8")).hexdigest()


def cache_get(key):
    try:
        with open(os.path.join(cache_dir(), key + ".json"), encoding="utf-8") as f:
            hit = json.load(f)
        return hit["out"] if hit.get("rc") == 0 else None
    except (OSError, ValueError, KeyError, TypeError):
        return None


def cache_put(key, out):
    """Atomic write; a cache error never changes the check result."""
    d = cache_dir()
    try:
        os.makedirs(d, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=d, suffix=".tmp")
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump({"rc": 0, "out": out, "at": int(time.time())}, f)
        os.replace(tmp, os.path.join(d, key + ".json"))
    except OSError as e:
        print("run_checks: cache: %s" % e, file=sys.stderr)


def cache_prune():
    d = cache_dir()
    old = time.time() - CACHE_DAYS * 86400
    try:
        for name in os.listdir(d):
            p = os.path.join(d, name)
            if os.path.getmtime(p) < old:
                os.remove(p)
    except OSError:
        pass


def run_script(script, key):
    """(exit code, output, from cache) of one oracle script; output always captured."""
    if key:
        out = cache_get(key)
        if out is not None:
            return 0, out, True
    p = subprocess.Popen([sys.executable, os.path.join(ROOT, script)], stdout=subprocess.PIPE,
                         stderr=subprocess.STDOUT, text=True, errors="replace")
    with RUNNING_LOCK:
        RUNNING[script] = p
    try:
        out, _ = p.communicate()
    finally:
        with RUNNING_LOCK:
            RUNNING.pop(script, None)
    if key and p.returncode == 0:
        cache_put(key, out)
    return p.returncode, out, False


def _stop(signum, frame):
    """HOM-887: a SIGTERM (etap2's limit) names the scripts still running, the only trace of a hung
    check (headers print when a script ends), kills them and ends at once."""
    with RUNNING_LOCK:
        left = dict(RUNNING)
    print("\nrun_checks: stopped by signal %d; still running: %s"
          % (signum, ", ".join(sorted(os.path.basename(s) for s in left)) or "none"), flush=True)
    for p in left.values():
        try:
            p.kill()
        except OSError:
            pass
    os._exit(STOP_EXIT)


def install_stop():
    signal.signal(signal.SIGTERM, _stop)


def main():
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n")[0])
    ap.add_argument("--base", default=os.environ.get("HOMELAB_BASE") or default_base(),
                    help="base branch or commit (default: $HOMELAB_BASE, else origin/main, else main)")
    ap.add_argument("--require-changes", action="store_true",
                    help="fail when nothing changed vs base (agent workflows)")
    ap.add_argument("--all", action="store_true", help="run every check regardless of changes")
    ap.add_argument("--no-events", action="store_true", help="write nothing to the event ledger")
    ap.add_argument("--verbose", action="store_true", default=bool(os.environ.get("CI")),
                    help="print the full output of passing checks too (default: only in CI)")
    ap.add_argument("--jobs", type=int, default=None,
                    help="scripts run at once (default: $RUN_CHECKS_JOBS, else CPUs, max %d)" % MAX_JOBS)
    ap.add_argument("--no-cache", action="store_true", help="neither read nor store cached results")
    args = ap.parse_args()
    jobs = max(1, args.jobs or default_jobs())

    os.environ["HOMELAB_BASE"] = args.base  # check_okf.py and check_syntax.py diff against the same base
    changed, removed = changed_files(args.base)
    results = []  # (oracle id, kind, name, ok, reason)

    if not changed:
        msg = f"no changes vs {args.base}"
        if args.require_changes:
            print(f"FAIL {msg}: the task was not done. Change files as the task requires and commit.")
            return 1
        print(f"OK   {msg}: nothing to check.")
        if not args.all:
            return 0
    else:
        print(f"Changed files vs {args.base} ({len(changed)}):")
        for p in changed:
            print("  " + p + (" (removed)" if p in removed else ""))

    m = matrix.load()
    errs = matrix.validate(m)
    if errs:
        print("\nFAIL .ai/verifiability-matrix.json is invalid:\n  " + "\n  ".join(errs))
        return 1
    m = matrix.expand(m, () if args.all else changed)  # stack and module tests (HOM-1115)
    if not args.all:
        types = matrix.types_for(m, changed, removed)
        print("\nChange types (Verifiability Matrix): " + ", ".join(t["id"] for t in types))
        later = [(oid, o) for oid, o, _ in matrix.oracles_for(m, types) if o.get("stage") != "checks"]
        for oid, o in later:
            print(f"  later ({o['stage']}): {oid} - {o.get('what', '')}")

    units = select(changed, removed, args.all, m)
    ctx = None if args.no_cache or os.environ.get("CI") else cache_context(args.base)
    if ctx:
        cache_prune()
    with concurrent.futures.ThreadPoolExecutor(max_workers=jobs) as pool:
        runs = {}  # script -> future; a script two oracles list runs once
        for oid, script, _ in units:
            if script is not None and script not in runs:
                key = ctx and cache_key(ctx, oid, m["oracles"][oid], script)
                runs[script] = pool.submit(run_script, script, key)
        for oid, script, reason in units:  # selection order, whatever order the scripts end in
            kind = m["oracles"][oid]["kind"]
            if script is None:  # builtin deploy-docs
                deploy = [p for p in changed if (p.startswith("deploy/") or matrix.stack_of(p)) and not p.endswith(".md")]
                # HOM-2133: --all runs every check but gives no file a docs duty the normal run would not
                if args.all and oid not in {u[0] for u in select(changed, removed)}:
                    deploy = []
                if deploy and os.environ.get("PR_AUTHOR") != "renovate[bot]":
                    ok = any(is_doc(p) for p in changed)
                    results.append((oid, kind, "deploy/ needs docs", ok,
                                    "docs updated" if ok else
                                    "deploy/ changed without a README.md or card (CLAUDE.md: same PR)"))
                continue
            name = os.path.basename(script)
            rc, out, cached = runs[script].result()
            print(f"\n== {name} [{oid}] ({reason})" + (" [cache]" if cached else ""))
            lines = out.rstrip("\n").splitlines() if args.verbose else shown(out, rc)
            print("\n".join(lines), flush=True)
            results.append((oid, kind, name, rc == 0, reason if rc == 0 else f"exit {rc}, see output above"))

    print("\nSummary:")
    for oid, kind, name, ok, reason in results:
        print(f"  {'PASS' if ok else 'FAIL'}  {kind:<10} {oid}: {name}: {reason}")
    if results and not args.no_events and not os.environ.get("CI"):
        issue = issue_of(args.base)
        if issue:
            record(results, args.base, issue)
    failed = [name for _, _, name, ok, _ in results if not ok]
    if failed:
        print("Failed: " + ", ".join(failed))
        return 1
    print("All selected checks passed.")
    return 0


if __name__ == "__main__":
    install_stop()  # only as a script: an importer keeps its own SIGTERM handling
    sys.exit(main())
