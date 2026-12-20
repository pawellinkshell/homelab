"""ewaluacja_pr: the pre-merge eval of a PR head (agent-eval-rfc, Clean Agent M9) as one answer
for the scripts that act before the merge (HOM-788, HOM-761): `pr-review` (no paid review without
a passed eval) and `owner-inbox check` (no merge ask without one).

The rules are those of `automerge`, loaded from origin/main (git archive into a temp dir), so a PR
cannot weaken them; matrix and workflow come from main too. Nothing is copied here except the
start of automerge's reason texts (test_ewaluacja_pr.py holds them against the real ones).
PR_REVIEW_EWALUACJA=<dir> loads the rules from another tree (tests).

Stricter than the merge gate in one point: a PR with a class C file gets no exception for a case
that fails on main too (automerge never merges such a PR; HOM-786).
"""
import collections
import fcntl
import importlib.machinery
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = os.path.dirname(os.path.realpath(__file__))
ROOT = str(next((p for p in Path(__file__).resolve().parents if (p / ".ai").is_dir()),
                Path(__file__).resolve().parent.parent.parent))
sys.path.insert(0, os.path.join(ROOT, ".ai", "platform", "engine", "orca", "kod"))
import rejestr  # noqa: E402

# What automerge needs to load; only the ones origin/main has are extracted.
DIRS = ("scripts/checks", "scripts/agent", ".ai/platform/engine/orca/kod",
        # HOM-1810: the new folders of scripts/agent and scripts/checks
        ".ai/platform/engine/pr-flow/kod", ".ai/platform/engine/ledger/kod", ".ai/platform/engine/checks/kod")
MAX_STARTS = 3  # eval runs per head in the registry, ungraded ones included
NIEPOTRZEBNA, PRZESZLA, BRAK, TRWA, ODMOWA, NIECZYTELNE = (
    "niepotrzebna", "przeszla", "brak", "trwa", "odmowa", "nieczytelne")
# The start of the reasons of automerge's eval_gate → state; any other reason is a refusal.
PREFIKSY = (("no agent-eval-rfc result for head", BRAK),
            ("agent-eval-rfc still running for head", TRWA),
            ("cannot tell", NIECZYTELNE), ("cannot read", NIECZYTELNE))
# stan: one of the states; opis: the reason (refusal) or the passing run id / "override";
# na_main: its cases that fail on main too
Wynik = collections.namedtuple("Wynik", "stan opis na_main", defaults=("", ()))


class Blad(RuntimeError):
    """GitHub or the rules on main cannot be read."""


def _call(cmd, **kw):
    """gh resolves {owner}/{repo} from the working directory: always this repo."""
    return subprocess.run(cmd, capture_output=True, text=True, cwd=ROOT, **kw)


def _load(tree):
    path = next((p for p in (os.path.join(tree, d, "automerge") for d in
                             (".ai/platform/engine/pr-flow/kod", "scripts/agent")) if os.path.exists(p)), None)
    if not path:
        raise Blad("no scripts/agent/automerge (nor in pr-flow/kod) in %s" % tree)
    loader = importlib.machinery.SourceFileLoader("automerge_reguly", path)
    mod = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
    before = list(sys.path)
    try:
        loader.exec_module(mod)
    finally:
        sys.path[:] = before  # the tree may be a temp dir that is gone in a moment
    return mod


def reguly(gh):
    """The `automerge` module of origin/main."""
    try:
        src = os.environ.get("PR_REVIEW_EWALUACJA")
        if src:
            mod = _load(src)
        else:
            with tempfile.TemporaryDirectory(prefix="ewaluacja-") as tmp:
                got = _call(["git", "fetch", "-q", "origin", "main"], timeout=60)
                if got.returncode:  # origin/main may be stale: old rules are no rules
                    why = "git fetch origin main: %s" % got.stderr.strip()[:200]
                    try:  # review c22ce3f9 B3: main from GitHub, never this checkout's rules
                        tgz = _tarball(gh)
                    except Blad as e:
                        raise Blad("%s; %s" % (why, e))
                    # tar fails on a pattern with no member, so it checks no exit code: _load
                    # below fails when .ai/platform/engine/pr-flow/kod/automerge is missing.
                    subprocess.run(["tar", "-xz", "-C", tmp, "--strip-components=1", "--wildcards",
                                    *("*/%s/*" % d for d in DIRS)],
                                   input=tgz, capture_output=True, timeout=60)
                else:
                    have = _call(["git", "-C", ROOT, "ls-tree", "-d", "--name-only", "origin/main",
                                  *DIRS], timeout=60)
                    arch = subprocess.run(["git", "-C", ROOT, "archive", "origin/main",
                                           *have.stdout.split()], capture_output=True, timeout=60)
                    if have.returncode or arch.returncode:
                        raise Blad("git archive origin/main failed")
                    subprocess.run(["tar", "-x", "-C", tmp], input=arch.stdout, check=True,
                                   timeout=60)
                mod = _load(tmp)
    except Blad:
        raise
    except Exception as e:  # noqa: BLE001 - whatever breaks on loading: the rules are unreadable
        raise Blad("cannot load automerge of origin/main: %s" % e)
    mod.GH, mod.call = gh, _call
    return mod


def _tarball(gh):
    """main of this repo as GitHub's tar.gz (one top folder), for when `git fetch` fails."""
    try:
        r = subprocess.run([gh, "api", "repos/{owner}/{repo}/tarball/main"], capture_output=True,
                           cwd=ROOT, timeout=120)
    except (OSError, subprocess.SubprocessError) as e:
        raise Blad("GitHub tarball of main: %s" % e)
    if r.returncode or not r.stdout:
        raise Blad("GitHub tarball of main: %s" % r.stderr.decode(errors="replace").strip()[:200])
    return r.stdout


def _gh(gh, *args):
    r = _call([gh, *args])
    if r.returncode:
        raise Blad("gh %s: %s" % (" ".join(args[:3]), r.stderr.strip()[:200]))
    try:
        return json.loads(r.stdout)
    except ValueError as e:
        raise Blad("gh %s: %s" % (" ".join(args[:3]), e))


def glowica(number, gh):
    """(state, head SHA) of the PR."""
    pr = _gh(gh, "pr", "view", str(number), "--json", "state,headRefOid")
    return pr["state"], pr["headRefOid"]


def _runs():
    try:
        return [dict(r, _silnik="orca") for r in rejestr.runs()]
    except rejestr.RejestrError as e:
        raise Blad("Orca run registry: %s" % e)


def _na_main(am, runs, run, cases):
    """`case (main run <id>)` for each of `cases` that fails on main too: the newest of the graded runs
    of main (the ones automerge's eval_known reads, trusted as the passing `run` is) that failed
    it (HOM-1206, review B of #1090, B3)."""
    main = sorted((r for r in runs if am.eval_trusted(r, run.get("workflowSha"))
                   and am.header_head(r.get("task")) is None),
                  key=lambda r: r.get("createdAt") or "", reverse=True)
    graded = [(r["id"], res) for r in main for res in [am.eval_result(r, "-")] if res is not None]
    ids = {}
    for rid, res in graded[:am.EVAL_TRIES]:
        for c in res["fail"]:
            ids.setdefault(str(c), rid)
    return tuple("%s (main run %s)" % (c, ids[c]) if c in ids else c for c in cases)


def _ocen(am, pr, files, runs):
    klasy = [am.classify(n) for f in files for n in (f["filename"], f.get("previous_filename")) if n]
    if any(k not in ("A", "B") for k in klasy):  # no exception: hide the runs of main itself
        runs = [r for r in runs if am.header_head(r.get("task")) is not None]
    reasons, passed = am.eval_gate(pr, files, runs, am.fetcher(pr))
    if not reasons:
        run = next((r for r in runs if r["id"] == passed), {})
        res = am.eval_result(run, pr["headRefOid"]) if run else None
        return Wynik(PRZESZLA if passed else NIEPOTRZEBNA, passed or "",
                     _na_main(am, runs, run, tuple(map(str, (res or {}).get("fail") or ()))))
    why = "; ".join(reasons)
    state = next((s for p, s in PREFIKSY if reasons[0].startswith(p)), ODMOWA)
    if state != BRAK:
        return Wynik(state, why)
    # The merge gate ignores runs it does not trust and runs without a grade; a start must not.
    mine = [r for r in runs if r.get("workflow") == am.EVAL_WORKFLOW
            and am.header_head(r.get("task")) == pr["headRefOid"]]
    alive = [r["id"][:8] for r in mine if r.get("status") not in rejestr.FINISHED]
    if alive:
        return Wynik(TRWA, "%s is running (run %s)" % (am.EVAL_WORKFLOW, ", ".join(alive)))
    if len(mine) >= MAX_STARTS:
        return Wynik(ODMOWA, "%d runs of %s for head %s ended without a usable result (%s): find "
                             "out why before another one" % (
                                 len(mine), am.EVAL_WORKFLOW, pr["headRefOid"][:7],
                                 ", ".join(r["id"][:8] for r in mine)))
    return Wynik(BRAK, why)


def _sciezki(am, number, pr, gh):
    """(changed files, model-prompt paths among them) by the matrix on main."""
    pages = _gh(gh, "api", "--paginate", "--slurp",
                "repos/{owner}/{repo}/pulls/%d/files?per_page=100" % number)
    files = [f for page in pages for f in page]
    try:
        return files, am.eval_paths(am.fetcher(pr)(am.MATRIX_FILE, "main"), files)
    except ValueError as e:
        raise Blad("matrix on main: %s" % e)


def stan(number, head, gh):
    """The state of the eval of `head` (Wynik). Never starts anything."""
    pr = {"headRefOid": head}
    try:
        am = reguly(gh)  # review c22ce3f9 B3: only main's rules may say no eval is needed
        files, paths = _sciezki(am, number, pr, gh)
        # the registry is read only for a PR that needs the eval
        w = _ocen(am, pr, files, _runs()) if paths else Wynik(NIEPOTRZEBNA)
        # last: the file list is of the current head, and nothing read above may outlive a push
        now = glowica(number, gh)[1]
        if now != head:
            raise Blad("the head moved from %s to %s during the check" % (head[:7], now[:7]))
        return w
    except (Blad, OSError, subprocess.SubprocessError, KeyError, TypeError) as e:
        return Wynik(NIECZYTELNE, str(e) or type(e).__name__)


def zapewnij(number, head, gh):
    """As `stan`, but a missing eval is started, once per head: the registry is read and the run
    started under a file lock (session and PR timer run on one host). A started one is TRWA."""
    w = stan(number, head, gh)
    if w.stan != BRAK:
        return w
    path = os.path.expanduser(os.environ.get("PR_REVIEW_EVAL_LOCK")
                              or "~/.local/state/pr-review/eval.lock")
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            w = stan(number, head, gh)
            if w.stan == BRAK:
                w = Wynik(TRWA, "started run %s" % rejestr.start_eval(number, head)[:12])
            return w
    except (OSError, rejestr.RejestrError) as e:
        return Wynik(NIECZYTELNE, "eval not started: %s" % e)
