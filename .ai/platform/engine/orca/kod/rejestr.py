#!/usr/bin/env python3
"""rejestr: one client for the Orca run registry (HOM-659), the successor of the old engine API.

Scripts that read runs (pr-review, automerge, higiena, the event ledger, costs, Langfuse) import
this module instead of calling the old engine API. Stdlib only, so CT 103 can use it without the engine.

Where the runs are:
  local  the registry directory exists on this machine (CT 104): `$ORCA_RUNS_DIR`, default
         ~/.local/state/homelab/orca-runs, written by every engine (.ai/platform/engine/orca/kod/silnik.py).
  http   anywhere else (CT 103): the registry server `orca-rejestr` in CT 104 behind
         Caddy, `<url>/runs`. Login and URL from the 600 file ~/.config/homelab/orca-rejestr
         (`$ORCA_REJESTR_CONF`; keys ORCA_REJESTR_URL, _USER, _PASS; HOM-1531);
         `$ORCA_REJESTR_URL` in the env forces http and overrides the URL.

A run is the JSON the engine writes (field names of the old engine's /api/v1/runs: `status`, `workflow`,
`costUsd`, `tokensUsed`, `steps`, `graphState.taken`, `archived`, plus `issue`, `pr`, `end`).
The agent's text of a run = the `summary` of its agent steps (old engine: `item.completed` messages);
`last_marked` picks the last one that carries a marker such as `VERDICT:` or `HYGIENE:`.
The engine keeps only the last OUTPUT_LIMIT characters of an answer; `review_text` (HOM-807) reads
the full review report of pr-review / pr-review-b from the files the engine keeps in `<id>.files/`
(local: the directory, http: GET /runs/<id>/files/<name>).

CLI (for shells and checks): rejestr runs [--json] | get ID | tekst ID --znacznik M | recenzja ID
  | zrodlo
  | start-eval --pr N --head SHA
"""
import base64
import json
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "../../../../.."))
DEFAULT_DIR = "~/.local/state/homelab/orca-runs"   # same default as silnik.RUNS_DIR
CONF = "~/.config/homelab/orca-rejestr"
# what scripts may start (the server has its own list)
START_WORKFLOWS = ("pr-review", "pr-review-b", "higiena", "linear-triaz", "agent-eval-rfc",
                   "promocja-uwag")
FINISHED = ("done", "failed", "cancelled")
RUN_ID = re.compile(r"^[0-9a-f]{6,32}$")
TIMEOUT = 30
OUTPUT_LIMIT = 20000   # silnik.OUTPUT_LIMIT: the run file keeps the last 20000 chars of an answer
# HOM-807: the review file each review workflow saves (silnik.REVIEW_FILES, kept in <id>.files/)
REVIEW_FILES = {"pr-review": "orca-review.md", "pr-review-b": "orca-review-b.md"}
# HOM-728 (review 2226b67c B1): how long start() looks for a run whose POST answer timed out.
RECOVER_S = 120


class RejestrError(RuntimeError):
    """The registry cannot be reached or does not know the run."""


def run_cost(run):
    """(known USD or None, steps without a cost) of a run (HOM-2010). A missing or malformed
    `costUsd` is unknown, never 0; so is a 0 with tokens (a model with no price, HOM-773)."""
    cost = run.get("costUsd")
    if isinstance(cost, bool) or not isinstance(cost, (int, float)) or (
            not cost and any((run.get("tokensUsed") or {}).values())):
        cost = None
    return cost, run.get("stepsWithoutCost") or 0


def usd_text(run):
    """`0.1234 USD` or `unknown`, plus the number of steps without a cost."""
    cost, missing = run_cost(run)
    return ("unknown" if cost is None else "%.4f USD" % cost) + (
        ", %d steps without cost" % missing if missing else "")


def katalog():
    return os.path.expanduser(os.environ.get("ORCA_RUNS_DIR") or DEFAULT_DIR)


def _conf_file(path):
    """KEY=VALUE lines (shell style, optional quotes) of a 600 config file; {} when missing."""
    out = {}
    try:
        with open(os.path.expanduser(path), encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if "=" not in line or line.startswith("#"):
                    continue
                k, v = line.split("=", 1)
                out[k.strip().removeprefix("export ").strip()] = v.strip().strip("'\"")
    except OSError:
        pass
    return out


def zrodlo():
    """("local", dir) or ("http", url, user, password). RejestrError when neither is set up."""
    url = os.environ.get("ORCA_REJESTR_URL")
    if not url and os.path.isdir(katalog()):
        return ("local", katalog())
    path = os.environ.get("ORCA_REJESTR_CONF") or CONF
    conf = _conf_file(path)
    url = url or conf.get("ORCA_REJESTR_URL")
    if not url:
        raise RejestrError("no Orca run registry: no %s and no %s" % (katalog(), CONF))
    return ("http", url.rstrip("/"), conf.get("ORCA_REJESTR_USER") or "", conf.get("ORCA_REJESTR_PASS") or "")


# ---------------------------------------------------------------- backends

def _http(src, method, path, body=None):
    _, url, user, password = src
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url + path, data=data, method=method)
    if data is not None:
        req.add_header("Content-Type", "application/json")
    if user:
        token = base64.b64encode(("%s:%s" % (user, password)).encode()).decode()
        req.add_header("Authorization", "Basic " + token)
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
            return json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        detail = e.read().decode("utf-8", "replace")[:300]
        raise RejestrError("orca-rejestr %s %s: HTTP %d %s" % (method, path, e.code, detail))
    except (urllib.error.URLError, OSError, ValueError) as e:
        err = RejestrError("orca-rejestr %s %s: %s" % (method, path, e))
        err.no_answer = True  # the server may have acted (start(): look for the run)
        raise err


def _recover_start(src, workflow, title, since):
    """HOM-728: the id of the run a timed-out POST /runs started. The run carries this request's
    start tag in its title (review 81926eb1 B1: an earlier or overlapping start with the same
    task never matches); created at most 2 min before the request (clock skew).
    None when not exactly one shows up in time."""
    deadline = time.time() + RECOVER_S
    while True:
        try:
            found = [r["id"] for r in _http(src, "GET", "/runs") or []
                     if isinstance(r, dict) and r.get("workflow") == workflow
                     and r.get("title") == title and (r.get("createdAt") or "") >= since]
        except (RejestrError, KeyError):
            found = []
        if len(found) == 1:
            return found[0]
        if len(found) > 1 or time.time() >= deadline:
            return None
        time.sleep(min(5, max(RECOVER_S / 10, 0.1)))


def start_tag():
    """A tag unique to one start request, appended to the run title (HOM-728)."""
    return " [start:%s]" % os.urandom(4).hex()


def _read(path):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None   # a run file being replaced right now; the next read sees it


def _local_runs(d):
    out = []
    for f in sorted(os.listdir(d)):
        if f.endswith(".json"):
            r = _read(os.path.join(d, f))
            if isinstance(r, dict) and r.get("id"):
                out.append(r)
    out.sort(key=lambda r: r.get("createdAt") or "", reverse=True)
    return out


def _local_path(d, run_id):
    if not RUN_ID.match(run_id or ""):
        raise RejestrError("bad run id %r" % run_id)
    path = os.path.join(d, run_id + ".json")
    if os.path.exists(path):
        return path
    hits = [f for f in os.listdir(d) if f.startswith(run_id) and f.endswith(".json")]
    if len(hits) != 1:
        raise RejestrError("no single Orca run matches %r" % run_id)
    return os.path.join(d, hits[0])


# ---------------------------------------------------------------- API

def runs(src=None):
    """Every run, newest first (archived ones too, as the old engine's GET /runs)."""
    src = src or zrodlo()
    if src[0] == "local":
        return _local_runs(src[1])
    data = _http(src, "GET", "/runs")
    if not isinstance(data, list):
        raise RejestrError("orca-rejestr GET /runs: not a list")
    return data


def run(run_id, src=None):
    src = src or zrodlo()
    if src[0] == "local":
        r = _read(_local_path(src[1], run_id))
        if r is None:
            raise RejestrError("Orca run %s cannot be read" % run_id)
        return r
    if not RUN_ID.match(run_id or ""):
        raise RejestrError("bad run id %r" % run_id)
    return _http(src, "GET", "/runs/" + run_id)


def find_run(run_id):
    """The run, None when there is no such run, RuntimeError for any other registry error."""
    try:
        return run(run_id)
    except RejestrError as e:
        # local or HTTP: no such run; "bad run id" = an old engine's UUID left in a script's state
        if any(m in str(e) for m in ("no single", "HTTP 404", "bad run id")):
            return None
        raise RuntimeError("Orca run registry: %s" % e)


def messages(r):
    """The agent's answers of a run, in step order (agent steps carry `outputs.runner`)."""
    out = []
    for s in r.get("steps") or []:
        o = s.get("outputs") or {}
        if o.get("runner") and o.get("summary"):
            out.append(o["summary"])
    return out


def last_marked(r, marker, default=""):
    """The last agent answer of the run that contains `marker`, else `default`."""
    hits = [t for t in messages(r) if marker in t]
    return hits[-1] if hits else default


def review_file(run_id, name, src=None):
    """HOM-807: the text of a review file the engine kept for a run (`<id>.files/<name>`).
    RejestrError when it is not there or cannot be read."""
    if name not in REVIEW_FILES.values():
        raise RejestrError("not a review file: %r" % name)
    src = src or zrodlo()
    if src[0] == "http":
        if not RUN_ID.match(run_id or ""):
            raise RejestrError("bad run id %r" % run_id)
        data = _http(src, "GET", "/runs/%s/files/%s" % (run_id, name))
        if not isinstance(data, dict) or not isinstance(data.get("text"), str):
            raise RejestrError("orca-rejestr GET files/%s: no text" % name)
        return data["text"]
    rid = os.path.basename(_local_path(src[1], run_id))[:-len(".json")]
    path = os.path.join(src[1], rid + ".files", name)
    if os.path.islink(path) or not os.path.isfile(path):
        raise RejestrError("run %s has no %s" % (rid, name))
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            return f.read()
    except OSError as e:
        raise RejestrError("%s: %s" % (name, e))


TRUNCATED = ("> **Raport obcięty:** pełnego pliku `%s` nie da się odczytać z rejestru przebiegów "
             "(%s). Poniżej ostatnie %d znaków odpowiedzi recenzenta z rekordu przebiegu, "
             "bez początku raportu.\n\n")


def review_text(r, marker="VERDICT:", default="", src=None):
    """HOM-807: the full review report of a pr-review / pr-review-b run: its saved review file
    when it can be read and carries `marker`; else the run record's text (`last_marked`), and
    when that one was cut to OUTPUT_LIMIT, a note in front saying so (the verdict line stays
    last). Other workflows: `last_marked`."""
    text = last_marked(r, marker, default)
    name = REVIEW_FILES.get(r.get("workflow"))
    if not name:
        return text
    try:
        full = review_file(r.get("id") or "", name, src)
        if marker in full:
            return full
        why = "plik nie zawiera `%s`" % marker.strip()
    except RejestrError as e:
        why = str(e)[:200]
    if len(text) >= OUTPUT_LIMIT:
        return TRUNCATED % (name, why, OUTPUT_LIMIT) + text
    return text


def start(workflow, task=None, pr=None, issue=None, title=None, src=None):
    """Start a run detached and return its id. Only START_WORKFLOWS (the server allows no more)."""
    if workflow not in START_WORKFLOWS:
        raise RejestrError("workflow %r may not be started from a script" % workflow)
    src = src or zrodlo()
    if src[0] == "http":
        tag = start_tag()
        base = title or (task.splitlines()[0][:80] if task else workflow)  # silnik.py default
        title = base[:200 - len(tag)] + tag
        body = {k: v for k, v in (("workflow", workflow), ("task", task), ("pr", pr),
                                  ("issue", issue), ("title", title)) if v}
        since = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() - 120))
        try:
            res = _http(src, "POST", "/runs", body)
        except RejestrError as e:
            rid = getattr(e, "no_answer", False) and _recover_start(src, workflow, title, since)
            if not rid:
                raise
            print("rejestr: POST /runs gave no answer (%s); found the started run %s"
                  % (str(e)[:80], rid), file=sys.stderr)
            return rid
        if not isinstance(res, dict) or not RUN_ID.match(str(res.get("id") or "")):
            raise RejestrError("orca-rejestr POST /runs: no run id in %r" % (res,))
        return res["id"]
    # HOM-1002: the engine gets this PATH; without claude every agent step exits 127 and the
    # run still counts against automerge's two tries per SHA
    if not shutil.which("claude"):
        raise RejestrError("claude is not on PATH, so no run was started; "
                           "run again with PATH=$HOME/.npm-global/bin:$PATH")
    repo =os.path.expanduser(os.environ.get("ORCA_REPO") or ROOT)
    engine = os.path.join(repo, ".ai", "platform", "engine", "orca", "kod", "przebieg")
    cmd = [sys.executable, engine, "start",
           "--workflow", workflow, "--detach"]
    for flag, val in (("--task", task), ("--pr", pr), ("--issue", issue), ("--title", title)):
        if val:
            cmd += [flag, str(val)]
    try:
        p = subprocess.run(cmd, cwd=repo, capture_output=True, text=True, timeout=600,
                           env=dict(os.environ, ORCA_RUNS_DIR=src[1]))
    except (OSError, subprocess.TimeoutExpired) as e:
        raise RejestrError("przebieg start: %s" % e)
    m = re.search(r"^run ([0-9a-f]{12})\b", p.stdout, re.M)
    if p.returncode not in (0, 1, 3) or not m:
        raise RejestrError("przebieg start exit %d: %s" % (
            p.returncode, (p.stderr or p.stdout).strip()[-300:]))
    return m.group(1)


def _main_workflow(repo, rel=".ai/orca/workflows/agent-eval-rfc.yaml"):
    """HOM-1406 p. 3: a local start walks `repo`'s workflow file, and automerge trusts only a run
    whose workflowSha is main's, so another file would spend a run that can never count.
    shortcut: compares with this clone's origin/main as last fetched, so a stale ref refuses (or
    lets through) until the next fetch; upgrade if that ever blocks merge-guard's main-ro."""
    try:
        with open(os.path.join(repo, rel), "rb") as f:
            mine = f.read()
        main = subprocess.run(["git", "-C", repo, "show", "origin/main:" + rel],
                              capture_output=True, timeout=30)
    except (OSError, subprocess.TimeoutExpired) as e:
        raise RejestrError("start-eval: cannot compare %s with origin/main: %s" % (rel, e))
    if main.returncode:
        raise RejestrError("start-eval: cannot read %s of origin/main in %s: %s"
                           % (rel, repo, main.stderr.decode(errors="replace").strip()[-200:]))
    if main.stdout != mine:
        raise RejestrError("start-eval: %s in %s differs from origin/main, so the run would not be "
                           "trusted; start it from a clone at main" % (rel, repo))


def start_eval(pr, head, src=None):
    """HOM-761: start agent-eval-rfc for one PR head (the merge gate reads its result)."""
    if not re.match(r"^[0-9a-f]{40}$", head or ""):
        raise RejestrError("head must be a full commit SHA, got %r" % head)
    src = src or zrodlo()
    if src[0] == "local":
        _main_workflow(os.path.expanduser(os.environ.get("ORCA_REPO") or ROOT))
    return start("agent-eval-rfc", task="PR: #%d\nHead: %s\n" % (pr, head), pr=pr,
                 title="agent-eval-rfc: PR #%d %s" % (pr, head[:7]), src=src)


def archive(run_id, src=None):
    """Mark a finished run archived (old engine: POST /runs/<id>/archive). Returns the run."""
    src = src or zrodlo()
    if src[0] == "http":
        if not RUN_ID.match(run_id or ""):
            raise RejestrError("bad run id %r" % run_id)
        return _http(src, "POST", "/runs/%s/archive" % run_id, {"archived": True})
    path = _local_path(src[1], run_id)
    r = _read(path)
    if r is None or r.get("status") not in FINISHED:
        raise RejestrError("Orca run %s is not finished" % run_id)
    r["archived"] = True
    tmp = path + ".archive.tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(r, f, ensure_ascii=False, indent=1)
    os.replace(tmp, path)
    return r


# ---------------------------------------------------------------- CLI

def main(argv=None):
    import argparse
    p = argparse.ArgumentParser(prog="rejestr", description=__doc__.splitlines()[0])
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("runs")
    s.add_argument("--json", action="store_true")
    s.add_argument("--limit", type=int, default=20)
    sub.add_parser("get").add_argument("id")
    s = sub.add_parser("tekst")
    s.add_argument("id")
    s.add_argument("--znacznik", default="")
    sub.add_parser("recenzja", help="full review report of a pr-review run (HOM-807)").add_argument("id")
    sub.add_parser("zrodlo")
    s = sub.add_parser("start-eval", help="agent-eval-rfc for a PR head (merge gate, HOM-761)")
    s.add_argument("--pr", type=int, required=True)
    s.add_argument("--head", required=True)
    a = p.parse_args(argv)
    try:
        if a.cmd == "zrodlo":
            src = zrodlo()
            print(src[0], src[1])
        elif a.cmd == "runs":
            rs = runs()[:a.limit]
            if a.json:
                print(json.dumps([{k: v for k, v in r.items() if k != "workflowText"} for r in rs],
                                 ensure_ascii=False, indent=1))  # HOM-804: no workflow text in the list
            for r in [] if a.json else rs:
                print("%s  %-9s %-14s %11s  %s  %s" % (
                    r["id"], r.get("status"), r.get("workflow"), usd_text(r),
                    r.get("createdAt", ""), (r.get("title") or "")[:60]))
        elif a.cmd == "start-eval":
            print(start_eval(a.pr, a.head))
        elif a.cmd == "get":
            print(json.dumps(run(a.id), ensure_ascii=False, indent=1))
        elif a.cmd == "recenzja":
            print(review_text(run(a.id)))
        else:
            print(last_marked(run(a.id), a.znacznik))
    except RejestrError as e:
        print("rejestr: %s" % e, file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    from pathlib import Path
    repo = next((p for p in Path(__file__).resolve().parents if (p / ".ai").is_dir()), None)
    if repo:  # no repo = an installed copy; in a repo a missing zdalnie.py must crash (HOM-1809)
        sys.path.insert(0, str(repo / ".ai/platform/engine/claude-code/kod"))
        import zdalnie
        zdalnie.tylko_ct103("rejestr.py")
    sys.exit(main())
