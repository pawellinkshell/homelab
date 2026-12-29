"""merge-guard panel (HOM-813): a read-only web page with the decisions and the Claude limit.

    python3 -m merge_guard.web          # PYTHONPATH: the folder of the package (merge-guard-ui.service)

GET /            the page (panel.html), which asks /api/status every few seconds
GET /api/status  claude (the active account), prs (the dispatcher's snapshot), decisions (the log)
GET /api/pr?n=N  HOM-891: one PR's run (stage times, stage 2 and its sieve, the eval, its log)
GET /api/macierz HOM-891: the Verifiability Matrix types hit by open PRs, the nightly replay

Standard library only. It writes nothing, starts no process and never calls GitHub or Linear: the
PR table and the decisions are the two files of merge_guard (state.json, decisions.jsonl). The one
outside call is the usage request of .ai/platform/engine/tokens/kod/claude-usage (api.anthropic.com), with the
login of the active account. The token stays inside that function: no response or log carries it.

Active account: CLAUDE_CONFIG_DIR, read again from the environment file on every request, else the
process environment, else claude-usage's default (~/.claude). The plan is read from the login file
on every request; the usage is asked at most once per MERGE_GUARD_UI_USAGE_TTL seconds for one
login, and at once after the login file changes (a switch or a new login).
HOM-890: a failed ask keeps the last good reading for up to 15 min (`stale`, `read_at`, `error`);
after a 429 the next ask waits Retry-After (above 0), else twice the last gap (TTL..15 min).
HOM-1000: the default account (the one the claude-usage timer reads) is never asked here: its
reading is the timer's usage.json (MERGE_GUARD_USAGE, at most 15 min old by its `ts`, stale past
6 min); only another CLAUDE_CONFIG_DIR is asked (`source`: endpoint | usage.json).

Environment: MERGE_GUARD_UI_PORT (8090), MERGE_GUARD_UI_HOST (0.0.0.0), MERGE_GUARD_UI_USAGE_TTL
(s, 60, at least 10), MERGE_GUARD_UI_ENV_FILE (/etc/default/merge-guard), CLAUDE_CONFIG_DIR,
MERGE_GUARD_LOG (as for merge_guard), SHADOW_MODE (the fuse, also read from the environment file).
K7 (HOM-855): `mode` is `ACTIVE` or `SHADOW_MODE=all` (the fuse, merge_guard.tryb, read on every
request from the environment file), `fuse` the same as a bool, `classes` ({A, B, C: LIVE|SHADOW})
and `merging` (the classes merge-guard merges: A and B, none under the fuse). Rows carry `mode` per
PR and log lines of executed actions `executed`, `key`, `outcome`. `deploys`: the newest merges of
merge-guard with the class B deploy, smoke and rollback that homelab-renowacja reported (read from
executor.json next to the log).
HOM-852: `next_tick` (the snapshot's time + interval, `overdue` once a minute late), `upcoming` (what
the next ticks do per live PR, from the snapshot rows and the keys of executor.json: a snapshot row
says what the last tick did, a key says the action already ran) and `timeline` (the newest
`executed: true` log lines, apart from the decisions).
The process ends (exit 0) when its code changes on disk; systemd starts it again.
Exit codes: 0 done, 2 bad usage.
"""
import datetime as dt
import email.utils
import itertools
import json
import math
import os
import re
import sys
import threading
import time
import urllib.error
import urllib.parse
from types import SimpleNamespace
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from . import __main__ as dispatcher
from . import account as account_files
from . import executor as executor_mod
from . import engine, github_reporter, shadow, sources, tryb, wdrozenie
from .model import RUN_LIMIT_DETAIL, Action, Facts, Stage

PAGE = os.path.join(sources.HERE, "panel.html")
ENV_FILE, CONFIG_KEY, PLANS = account_files.ENV_FILE, account_files.CONFIG_KEY, account_files.PLANS
DEFAULT_PORT = 8090
USAGE_TTL, MIN_USAGE_TTL = 60, 10
MAX_WAIT = 15 * 60               # s, the longest gap between usage asks after a 429 (HOM-890)
USAGE_FILE = "/var/lib/claude-usage/usage.json"  # the claude-usage timer's reading (MERGE_GUARD_USAGE)
TIMER_FRESH = 6 * 60             # s: an older timer reading is shown as stale (the timer runs every 5 min)
DEFAULT_INTERVAL = 300           # s, of the dispatcher, for a snapshot that does not name it
MAX_INTERVAL = 86400             # s: a longer interval in a snapshot is not believed
DECISIONS = 50
TIMELINE = 30                    # executed actions shown, apart from the decisions
LATE = 60                        # s after the expected tick before the countdown says overdue
TAIL = 256 * 1024                # bytes of the log read per request: some hundreds of lines
WATCH = 60                       # s between looks for new code
WINDOWS = (("5h", "five_hour"), ("7d", "seven_day"))
RECORD_KEYS = ("ts", "mode", "pr", "sha", "stage", "action", "klasa", "reason", "rounds",
               "burns_round", "until", "prs", "statuses", "note", "override", "gates", "override_gates",
               "override_reason", "executed", "key", "outcome", "head")
DEPLOYS = 10
# HOM-891: the files of the per-PR view and the matrix view. main() names them from the same
# environment as the dispatcher; these defaults hold for merge-guard-ui.service (HOME=/home/claude)
ETAP2_DIR = "/home/claude/.local/state/homelab/etap2"
MATRIX = os.path.join(sources.ROOT, ".ai", "verifiability-matrix.json")
MACIERZ_PODSUMOWANIE = "/var/lib/claude-usage/macierz-replay.json"
SHA_RE = re.compile(r"[0-9a-f]{40}")
NUMBER_RE = re.compile(r"[0-9]{1,6}")
REVIEW_RUN = re.compile(r"przebieg ([0-9a-f]{8})")  # executor.review_outcome's detail
HEAD_LOG = 50                    # log lines of one head in the PR view
CSP = ("default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; "
       "connect-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'")
# HOM-1011: .ai/platform/engine/merge-guard-rundy/kod (root, its own TOTP page); the panel only links to it
RUNDY_PORT = 8091
HOM_RE = re.compile(r"HOM-[1-9][0-9]{0,5}")


_json_file, _section = account_files.json_file, account_files.section
env_file_value = account_files.env_file_value


# ---------- the active Claude account ----------

def retry_after(headers, now):
    """Seconds of a Retry-After header (a number or an HTTP date), None when absent, unreadable or
    not above 0 (HOM-1000: the usage endpoint answers its 429 with `Retry-After: 0`)."""
    try:
        value = (headers.get("Retry-After") or "").strip() if headers is not None else ""
    except Exception:  # noqa: BLE001 - odd header object
        return None
    if not value:
        return None
    if value.isdigit():
        return int(value) or None
    try:
        return max(0, int(email.utils.parsedate_to_datetime(value).timestamp() - now)) or None
    except (TypeError, ValueError, OverflowError):
        return None


def usage_script(root=sources.ROOT):
    """claude-usage in the directory the resolver names for its component (`tokens`, HOM-1781)."""
    return os.path.join(root, sources.stosy().katalog("tokens", root=root), "claude-usage")


class Account:
    """The plan and the limit of the account Claude Code is logged in to right now."""

    def __init__(self, env, script=None, env_file=ENV_FILE, ttl=USAGE_TTL,
                 clock=time.time, usage_file=None):
        self.script, self.env_file, self.ttl, self.clock = script, env_file, ttl, clock
        self.usage_file = usage_file
        self.home = env.get("HOME") or os.path.expanduser("~")
        # What systemd took from the file at the start must not outlive its removal from the file.
        base = env.get(CONFIG_KEY) or None
        self.base = None if base == env_file_value(env_file, CONFIG_KEY) else base
        self._lock = threading.Lock()
        # HOM-890: the last good reading survives a failed ask; the next ask waits
        self._login = None   # the login signature the three below belong to
        self._good = None    # (asked at, windows) of the last answer with limit windows
        self._next = 0.0     # no ask before this time
        self._wait = ttl     # s, the gap after the last ask (doubles after a 429)
        self._error = None   # the error of the last ask, None after a good one
        self._parser = None  # parse_usage() of limit-guard, for usage.json

    def config_dir(self):
        return env_file_value(self.env_file, CONFIG_KEY) or self.base

    def _module(self):
        """A fresh copy of claude-usage: its CREDENTIALS is set per account."""
        return sources._load("merge_guard_claude_usage", self.script or usage_script())

    plan = staticmethod(account_files.plan_of)

    def _ask(self, module, now):
        """(windows, error, wait) of one usage request; `wait` is the endpoint's Retry-After in
        s (None: not said, or no 429). The error names a type or an HTTP code only: an exception
        text could quote the login file."""
        try:
            usage = module.fetch_usage()
        except urllib.error.HTTPError as e:
            wait = retry_after(e.headers, now) if e.code == 429 else None
            return {}, "usage endpoint: HTTP %d" % e.code, wait
        except Exception as e:  # noqa: BLE001 - network, missing login, not JSON
            return {}, "usage endpoint: %s" % type(e).__name__, None
        windows = {}
        for name, key in WINDOWS:
            window = _section(usage if isinstance(usage, dict) else None, key)
            pct, reset = window.get("utilization"), window.get("resets_at")
            if isinstance(pct, (int, float)) and not isinstance(pct, bool):
                windows[name] = {"used_pct": pct,
                                 "resets_at": reset if isinstance(reset, str) else None}
        return windows, None if windows else "usage endpoint: no limit windows in the answer", None

    def _usage(self, module, now):
        """(read at, windows, error, stale) for this login. A failed ask keeps the last good
        reading for USAGE_MAX_AGE (stale); after a 429 the next ask waits Retry-After, else twice
        the last gap, from the TTL up to MAX_WAIT (HOM-890)."""
        try:
            st = os.stat(module.CREDENTIALS)
            login = (module.CREDENTIALS, st.st_mtime_ns, st.st_size)
        except OSError:
            login = (module.CREDENTIALS, None, None)
        with self._lock:  # one request at a time, whatever the number of open pages
            if login != self._login:  # another account or a new login: nothing of the old one
                self._login, self._good, self._next = login, None, 0.0
                self._wait, self._error = self.ttl, None
            if not self._next - self._wait <= now < self._next:  # also a clock set back
                windows, self._error, wait = self._ask(module, now)
                if windows:
                    self._good, self._wait = (now, windows), self.ttl
                elif self._error and self._error.endswith("HTTP 429"):
                    self._wait = wait if wait is not None else 2 * self._wait
                    self._wait = min(MAX_WAIT, max(self.ttl, self._wait))
                else:
                    self._wait = self.ttl
                self._next = now + self._wait
            good, error = self._good, self._error
        if good and 0 <= now - good[0] <= sources.USAGE_MAX_AGE:
            return good[0], good[1], error, error is not None
        return None, {}, error, False

    def _timer_reading(self, now):
        """(read at, windows) of the claude-usage timer's usage.json when it is fresh, else None.
        The timer reads the default account only: the caller checks that it is the active one."""
        path = self.usage_file or USAGE_FILE
        try:
            with open(path, encoding="utf-8") as f:
                at = os.fstat(f.fileno()).st_mtime
                data = json.load(f)
            at = sources.usage_read_at(data, at)  # HOM-1000: the reading's own time
            if not 0 <= now - at <= sources.USAGE_MAX_AGE:
                return None
            if self._parser is None:
                self._parser = sources._load(
                    "merge_guard_ui_limit", os.path.join(sources.ROOT, sources.USAGE_PARSER)
                ).parse_usage
            windows = {}
            for name, key in (("5h", "limit_5h"), ("7d", "limit_tydzien")):
                read = self._parser(data.get(key, ""), at)
                if read:
                    windows[name] = {"used_pct": read[0], "resets_at": shadow.iso(read[1])}
        except Exception:  # noqa: BLE001 - no file, not JSON, parser missing: no reading
            return None
        return (at, windows) if windows else None

    def read(self):
        now = self.clock()
        directory = self.config_dir()
        out = {"plan": "unknown", "state": "nieznane", "used_pct": None, "window": None,
               "resets_at": None, "seconds_to_reset": None, "windows": {}, "read_at": None,
               "config_dir": directory, "error": None, "stale": False, "source": None}
        try:
            module = self._module()
            timer_login = os.path.realpath(module.CREDENTIALS)  # the account claude-usage reads
            if directory:
                module.CREDENTIALS = os.path.join(directory, ".credentials.json")
                state_file = os.path.join(directory, ".claude.json")
            else:
                state_file = os.path.join(self.home, ".claude.json")
            out["plan"] = self.plan(module.CREDENTIALS, state_file)
            if os.path.realpath(module.CREDENTIALS) == timer_login:
                # HOM-1000: one reading per account. The timer asks for its account; a second
                # asker here every 60 s made the timer's ask get 429 (2026-12-01..04)
                asked, windows = self._timer_reading(now) or (None, {})
                if windows:
                    out["source"], out["stale"] = "usage.json", now - asked > TIMER_FRESH
                else:
                    out["error"] = "usage.json: no fresh limit reading"
            else:
                asked, windows, out["error"], out["stale"] = self._usage(module, now)
                out["source"] = "endpoint" if windows else None
        except Exception as e:  # noqa: BLE001 - claude-usage missing or changed
            out["error"] = "claude-usage: %s" % type(e).__name__
            return out
        if not windows:
            return out
        out["read_at"] = shadow.iso(asked)
        out["windows"] = windows
        full = [n for n, w in windows.items() if sources.used_up(w["used_pct"])]
        if full:  # the window that frees the account last
            name = max(full, key=lambda n: sources.epoch(windows[n]["resets_at"]))
            out["state"] = "LIMIT"
        elif "5h" in windows:  # "free" needs the 5-hour reading itself, as in the engine
            name, out["state"] = "5h", "OK"
        else:
            return out
        reset = windows[name]["resets_at"]
        out.update(window=name, used_pct=windows[name]["used_pct"], resets_at=reset)
        if reset and sources.epoch(reset):
            out["seconds_to_reset"] = max(0, int(sources.epoch(reset) - now))
        return out


# ---------- the files of the dispatcher ----------

def record_state(record):
    """The state a log line is filtered by: FAIL, nieznane, LIMIT or None."""
    action, stage = record.get("action"), record.get("stage")
    statuses = record.get("statuses")
    status = statuses.get(stage) if isinstance(statuses, dict) and isinstance(stage, str) else None
    status = status if isinstance(status, str) else ""
    if action == "HOLD_LIMIT" or status == "LIMIT":
        return "LIMIT"
    if status == "FAIL" or action == "RETURN_FOR_FIX" or record.get("burns_round") is True:
        return "FAIL"
    if status.startswith("nieznane") or action in ("NO_DECISION", "RETRY"):
        return "nieznane"
    return None


def read_decisions(path, limit=DECISIONS, tail=TAIL):
    """The newest log lines first. No file, an empty one and a cut line give fewer lines, never
    an error."""
    return list(itertools.islice(log_records(path, tail), limit))


def log_records(path, tail=TAIL):
    """Every usable line of the last `tail` bytes of the log, newest first."""
    try:
        with open(path, "rb") as f:
            size = f.seek(0, os.SEEK_END)
            start = max(0, size - tail)
            f.seek(max(0, start - 1))  # one byte early: is `start` the first byte of a line?
            data = f.read()
    except OSError:
        return []
    if start:
        data = data.partition(b"\n")[2]
    for line in reversed(data.split(b"\n")):
        try:
            record = json.loads(line.decode("utf-8", "replace"), parse_constant=lambda _: None)
        except (ValueError, RecursionError):
            continue
        if not isinstance(record, dict) or not isinstance(record.get("ts"), str):
            continue
        record = {k: record[k] for k in RECORD_KEYS if k in record}
        record["state"] = record_state(record)
        yield record


def read_snapshot(path, now):
    """(PR rows, hold, description) of state.json."""
    data = _json_file(path)
    rows = (data or {}).get("prs")
    at = sources.epoch(data["ts"]) if data and isinstance(data.get("ts"), str) else 0.0
    if not isinstance(rows, list) or not at:
        return [], None, {"available": False, "updated_at": None, "age_s": None, "stale": True,
                          "mode": None, "classes": None,
                          "interval": None, "interval_assumed": True}
    interval = data.get("interval")
    assumed = isinstance(interval, bool) or not isinstance(interval, int)         or not 0 < interval <= MAX_INTERVAL
    if assumed:
        interval = DEFAULT_INTERVAL
    age = max(0, int(now - at))
    hold = data.get("hold")
    return ([r for r in rows if isinstance(r, dict)], hold if isinstance(hold, dict) else None,
            {"available": True, "updated_at": data["ts"], "age_s": age,
             # two ticks missed, a minute for a slow one
             "stale": age > 2 * interval + 60, "mode": data.get("mode"),
             "classes": data.get("classes") if isinstance(data.get("classes"), dict) else None,
             "interval": interval, "interval_assumed": assumed})


# ---------- what comes next (HOM-852) ----------

STAGE_PL = {"wejscie": "wejście", "ci": "CI", "run_checks": "run_checks",
            "recenzja_claude": "recenzja Claude", "recenzja_b": "recenzja B",
            "ewaluacja": "ewaluacja", "scalenie": "scalenie", "wdrozenie": "wdrożenie"}
KEY_FIELDS = ("pr", "sha", "stage", "action", "outcome", "ts", "detail")  # detail: never sent
# outcomes of a start key while its stage still runs (executor.augment); `result` and `watchdog`
# mean a result is stored (a failed launch is a `nieznane`) and the next tick decides on it
RUNNING = ("started", "starting", "exists", "noop")


def _iso(epoch):
    """shadow.iso, or None for a time no date can hold (a year-9999 file, a huge interval)."""
    try:
        return shadow.iso(epoch)
    except (OverflowError, ValueError, OSError):
        return None


def _epoch(value):
    """sources.epoch of a string, 0.0 for anything else or a time the platform cannot hold."""
    try:
        return sources.epoch(value) if isinstance(value, str) else 0.0
    except (OverflowError, OSError):
        return 0.0


def _finite(value):
    """A finite int or float of a JSON file, else None."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    try:
        return float(value) if math.isfinite(value) else None
    except OverflowError:
        return None


def _int(value):
    return isinstance(value, int) and not isinstance(value, bool)


def next_tick(snapshot, now):
    """When the dispatcher's next tick is due: the snapshot is written at the end of a tick and
    the loop sleeps one interval after it. `overdue`: a minute past that and no new snapshot (the
    service stands, a tick runs long, or the PR list was not read)."""
    at = _epoch(snapshot["updated_at"]) if snapshot["available"] else 0.0
    if not at:
        return {"available": False, "at": None, "interval": None, "assumed": False,
                "overdue": False}
    due = at + snapshot["interval"]
    if _iso(due) is None:
        return {"available": False, "at": None, "interval": None, "assumed": False,
                "overdue": False}
    return {"available": True, "at": _iso(due), "interval": snapshot["interval"],
            "assumed": snapshot["interval_assumed"], "overdue": now > due + LATE}


def read_executor(log):
    """(keys, results) of executor.json next to the log, both empty when unreadable. keys: which
    actions already ran (only the fields the panel needs); results: (pr, sha, stage) -> the state
    of the newest stored result."""
    data = _json_file(executor_mod.state_path(log)) or {}
    keys, stored = data.get("keys"), data.get("results")
    keys = {k: {f: v.get(f) for f in KEY_FIELDS} for k, v in keys.items()
            if isinstance(k, str) and isinstance(v, dict)} if isinstance(keys, dict) else {}
    results = {}
    for r in stored if isinstance(stored, list) else ():
        if isinstance(r, dict) and _int(r.get("pr")) and all(
                isinstance(r.get(f), str) for f in ("sha", "stage", "state")):
            limited = r["state"] == "nieznane" and _text(r.get("detail")).startswith(RUN_LIMIT_DETAIL)
            results[(r["pr"], r["sha"], r["stage"])] = (
                "limit_recenzji" if limited else r["state"], _finite(r.get("reset_at")), _finite(r.get("at")))  # newest last
    return keys, results


def read_reports(log):
    """PR number -> (head SHA, signature) of the `merge-guard` status the reporter wrote last for
    that PR (report.json next to the log; a failed write pending = nothing). {} when unreadable."""
    checks = (_json_file(github_reporter.report_path(log)) or {}).get("checks")
    out = {}
    for pr, c in checks.items() if isinstance(checks, dict) else ():
        if isinstance(c, dict) and isinstance(c.get("sha"), str) and isinstance(c.get("sig"), str)                 and not c.get("fail_sig"):
            out[pr] = (c["sha"], c["sig"])
    return out


def success_written(row, reports):
    """True when report.json holds, for this head, the very `success` the reporter makes of this
    snapshot row (github_reporter.outcome of a MERGE or a merge WAIT/RETRY depends on the row
    only). A status of an older tick, of another head or of other content is no confirmation."""
    pr, sha = row.get("pr"), row.get("sha")
    written = reports.get(str(pr))
    if not written or written[0] != sha:
        return False
    try:
        decision = SimpleNamespace(action=Action(row["action"]), exhausted=row.get("exhausted") is True,
                                   stages=tuple(Stage(x) for x in row.get("stages") or ()))
        out = github_reporter.outcome(Facts(pr, sha), decision, row)
    except Exception:  # noqa: BLE001 - a row the reporter cannot render confirms nothing
        return False
    return out is not None and out.conclusion == "success" and out.signature() == written[1]


def _text(value):
    return value if isinstance(value, str) else ""


def upcoming(rows, keys, tick, results=None, reports=None, live=None, claude_until=()):
    """What the next ticks do for every live PR, soonest first. `tick` is next_tick(). `live`: the
    live classes the environment file names now (the next tick reads it anew; none under the
    fuse); None = as the snapshot says. A live A/B row is merged by merge-guard (tryb.MERGING)."""
    results, reports = results or {}, reports or {}
    claude_until = [t for t in claude_until if t]  # ends of the queue-wide Claude pause
    if live is not None:
        rows = [r for r in rows
                if (r.get("klasa") if isinstance(r.get("klasa"), str) else None) in live]
    if not tick["available"]:
        return []
    due, interval = _epoch(tick["at"]), tick["interval"]
    out = [item for item in (_upcoming(r, keys, due, interval, results, reports, claude_until) for r in rows) if item]
    return sorted(out, key=lambda i: (i["at"] is None, i["at"] or "", i["pr"]))


def _upcoming(row, keys, due, interval, results, reports, claude_until):
    """The rule of one snapshot row (see the module doc). None: nothing to announce."""
    pr = row.get("pr")
    if row.get("mode") != "LIVE" or isinstance(pr, bool) or not isinstance(pr, int):
        return None  # a shadow row: merge-guard runs nothing for it
    sha, action, klasa = _text(row.get("sha")), _text(row.get("action")), row.get("klasa")
    stages = [s for s in row.get("stages") or () if isinstance(s, str)] \
        if isinstance(row.get("stages"), list) else []
    row_keys = [k for k in row.get("keys") or () if isinstance(k, str)] \
        if isinstance(row.get("keys"), list) else []
    named = ", ".join(STAGE_PL.get(s, s) for s in stages) or "etap"
    reason = _text(row.get("reason"))

    def item(kind, text, at=None, **more):
        return {"pr": pr, "sha": sha[:7], "klasa": klasa if isinstance(klasa, str) else None,
                "kind": kind, "text": text, "stages": more.pop("stages", stages),
                "at": _iso(at) if at else None, "until": None, "since": None, **more}

    merging = stages == ["scalenie"]
    if merging and action in ("MERGE", "WAIT", "RETRY"):
        # tick N marks the MERGE key (`automerge`) and writes `success`; tick N+1 merges.
        # Announced only when both are on disk for this head.
        handed = bool(row_keys) and all((keys.get(k) or {}).get("outcome") == "automerge"
                                        for k in row_keys) and success_written(row, reports)
        waiting = item("scalenie_czeka", "Bramki przeszły; merge-guard scali po zapisaniu "
                       "zgody i statusu success dla tej głowy (jeszcze niepotwierdzone)")
        # HOM-861 runs automerge in the MERGE tick itself, so a MERGE row may already have its
        # automerge key: its outcome goes first (HOM-888: a failed merge forecasts the retry)
        retry = keys.get("mg:%d:%s:automerge:retry" % (pr, sha))
        outcome = (retry or keys.get("mg:%d:%s:automerge" % (pr, sha)) or {}).get("outcome")
        if outcome == "merged":
            return None  # done: the timeline shows it
        if outcome == "starting":
            return item("sprawdzenie", "merge-guard sprawdzi, czy PR jest scalony", due)
        if outcome == "nieudane":  # the engine's one retry rule: the retry key is the 2nd failure
            if engine.after_unknown(2 if retry else 1) == Action.ESCALATE:
                return item("eskalacja", "Scalenie nie wyszło drugi raz: pytanie do właściciela", due)
            return item("ponowienie", "Scalenie nie wyszło: merge-guard ponowi je raz", due)
        if action == "RETRY":
            return item("ponowienie", "merge-guard ponowi scalenie", due)
        return item("scalenie", "merge-guard scali PR (automerge)", due) if handed else waiting
    if merging and klasa == "C" and action in ("ASK_OWNER_MERGE", "WAIT_OWNER"):
        return item("wlasciciel_scala", "Czeka na scalenie przez właściciela (klasa C)")
    if action == "SYNC":  # HOM-864: one update-branch per head, no round
        key = "mg:%d:%s%s" % (pr, sha, engine.SYNC)
        if key + engine.SYNC_FAILED in keys:
            return item("eskalacja", "Aktualizacja gałęzi z main nie wyszła: pytanie do właściciela")
        if key + engine.SYNC_CONFLICT in keys:
            return item("poprawka", "Konflikt z main: czeka na nowy commit")
        if key in keys:
            return item("sync", "Gałąź zaktualizowana z main: czeka na nową głowę")
        return item("sync", "Aktualizacja gałęzi z main (update-branch) w tym przebiegu; bez rundy",
                    due)
    if action in ("START", "RETRY"):
        return _step(item, action, stages, row_keys, keys, results, row, pr, sha, due, interval,
                     claude_until)
    if action == "WAIT":
        return item("w_toku", "Czeka na wynik: %s" % named)
    if action in ("ESCALATE", "WAIT_OWNER"):
        return item("eskalacja", "Pytanie do właściciela" + (": " + reason if reason else ""))
    if action in ("RETURN_FOR_FIX", "WAIT_PUSH"):
        return item("poprawka", "Zwrócony do poprawki: czeka na nowy commit")
    if action == "HOLD_LIMIT":
        until = _epoch(row.get("until"))
        at = None
        if until:  # the first tick at or after the end of the pause; a free reading ends it sooner
            at = due + max(0, math.ceil((until - due) / interval)) * interval
        if at is not None and _iso(at) is None:
            at = None  # past any date: no time to show
        return item("pauza", "Pauza limitu: %s rusza najpóźniej w tym przebiegu" % named,
                    at, until=_iso(until) if until else None)
    if action == "HOLD_GATE":
        return item("brama", "Wstrzymany na wejściu" + (": " + reason if reason else ""))
    return None


# The engine's answer per stage once tick N left a trace (engine.TRANSITIONS, PRIORITY): a step
# takes the first of these that any of its stages asks for.
# A LIMIT is dropped before the priority (engine._flow `paused`): it only shows when nothing
# else of the step asks for anything.
CLAUDE_STAGES = tuple(x.value for x in engine.CLAUDE_STAGES)
STEP_PRIORITY = ("RETURN_FOR_FIX", "ESCALATE", "RETRY", "START", "WAIT", "LIMIT")
STEP_TEXT = {"RETURN_FOR_FIX": ("poprawka", "FAIL: merge-guard zwróci PR do poprawki (%s)"),
             "ESCALATE": ("eskalacja", "merge-guard zapyta właściciela (%s)"),
             "RETRY": ("ponowienie", "Ponowienie: %s"),
             "START": ("start", "Start: %s"),
             "LIMIT": ("pauza", "LIMIT: %s rusza najpóźniej w tym przebiegu")}


def _step(item, action, stages, row_keys, keys, results, row, pr, sha, due, interval,
          claude_until):
    """START/RETRY of a step that tick N carried out: what the next tick asks of each stage, from
    its key (running, a stored result, or missing = released) and the stored result's state."""
    if len(row_keys) != len(stages) or not stages:
        named = ", ".join(STAGE_PL.get(x, x) for x in stages) or "etap"
        kind = "ponowienie" if action == "RETRY" else "start"
        return item(kind, "%s: %s" % ("Ponowienie" if action == "RETRY" else "Start", named), due)
    unknown = row.get("unknown") if isinstance(row.get("unknown"), dict) else {}
    rounds, budget = row.get("rounds"), row.get("max_rounds")
    # this head's FAIL is one more burned round (the row counted the rounds before it)
    last_round = _int(rounds) and _int(budget) and rounds + 1 >= budget
    asks, since, ends = {}, [], []
    for stage, key in zip(stages, row_keys):
        rec = keys.get(key)
        if rec is None:  # released (`api_transient`) or never marked: the row's action again
            ask = action
        elif rec["outcome"] in RUNNING:
            ask = "WAIT"
            if isinstance(rec["ts"], (int, float)) and not isinstance(rec["ts"], bool):
                since.append(rec["ts"])
        else:  # a result is stored: the engine's transition of its state
            state, reset_at, at = results.get((pr, sha, stage)) or (None, None, None)
            before = unknown.get(stage) if _int(unknown.get(stage)) else 0
            ask = {"PASS": None, "FAIL": "ESCALATE" if last_round else "RETURN_FOR_FIX",
                   "LIMIT": "LIMIT", "limit_recenzji": "ESCALATE",
                   "nieznane": engine.after_unknown(before + 1).value}.get(state, "?")
            if state == "LIMIT":  # engine._limit_end: a later reset time, else 5 h after it
                end = reset_at if reset_at and at and reset_at > at else (
                    at + engine.LIMIT_WINDOW if at else None)
                if end and stage in CLAUDE_STAGES:  # one pause for the whole queue
                    end = max([end] + claude_until)
                if end:
                    ends.append(end)
        held = max(claude_until) if claude_until else 0.0
        if stage in CLAUDE_STAGES and ask in ("START", "RETRY") and held > due:
            ask = "LIMIT"  # the queue-wide Claude pause holds a new attempt (engine.ATTEMPTS)
            ends.append(held)
        asks[stage] = ask
    if any((results.get((pr, sha, x)) or (None,))[0] == "limit_recenzji" for x in stages):
        # the engine's drop (HOM-1188): a PR past the run limit gets no return and no new run
        asks = {x: None if a in ("RETURN_FOR_FIX", "START", "RETRY") else a for x, a in asks.items()}
    wanted = [a for a in asks.values() if a]
    if "?" in wanted:  # a result the panel cannot read: say so, the next tick decides
        return item("wynik", "Wynik zapisany; następny przebieg zdecyduje", due)
    if not wanted:  # every stage passed: the next step starts
        return item("wynik", "Etap zaliczony; następny przebieg idzie dalej", due)
    best = min(wanted, key=STEP_PRIORITY.index)
    chosen = [x for x in stages if asks[x] == best]
    named = ", ".join(STAGE_PL.get(x, x) for x in chosen)
    if best == "WAIT":
        return item("w_toku", "Uruchomiono: %s; czeka na wynik" % named, stages=chosen,
                    since=_iso(min(since)) if since else None)
    kind, text = STEP_TEXT[best]
    if best == "ESCALATE" and any((results.get((pr, sha, x)) or (None,))[0] == "limit_recenzji"
                                  for x in chosen):
        text = "limit recenzji: " + text
    if best == "LIMIT":
        until = max(ends) if len(ends) == len(chosen) else None
        at = due + max(0, math.ceil((until - due) / interval)) * interval if until else None
        return item(kind, text % named, at, stages=chosen,
                    until=_iso(until) if until else None)
    return item(kind, text % named, due, stages=chosen)


def queue_state(hold, account, now):
    """Are the Claude stages held? The dispatcher's pause, else a used up limit of the active
    account. Every other stage goes on either way. `held` is None when neither is known to be
    free."""
    until = (hold or {}).get("until")
    if isinstance(until, str) and sources.epoch(until) > now:
        return {"held": True, "until": until, "reason": str(hold.get("reason") or ""),
                "source": "merge-guard"}
    if account["state"] == "LIMIT":
        return {"held": True, "until": account["resets_at"],
                "reason": "limit aktywnego konta wyczerpany", "source": "konto"}
    return {"held": False if account["state"] == "OK" else None, "until": None, "reason": None,
            "source": None}


# ---------- the per-PR view, the sieve and the matrix (HOM-891) ----------

def _s(value, n=200):
    """A string of a file, cut to `n`; None for anything else."""
    return value[:n] if isinstance(value, str) else None


def _strs(value, items=10, n=200):
    return [v[:n] for v in value if isinstance(v, str)][:items] if isinstance(value, list) else []


def _dicts(value, items):
    return [v for v in value if isinstance(v, dict)][:items] if isinstance(value, list) else []


def _bool(value):
    return value if isinstance(value, bool) else None


SITO_ITEMS = 100  # etap2.SITO_PLIKI


def sieve(s):
    """The whitelisted `run_checks.sito` of etap2 (HOM-894); None when the result has none."""
    if not isinstance(s, dict):
        return None
    files = s.get("pliki")
    count = s.get("plikow")
    return {"pliki": _strs(files, SITO_ITEMS, 300),
            "plikow": count if _int(count) and count >= 0 else len(_strs(files, 10 ** 6)),
            "usuniete": _strs(s.get("usuniete"), SITO_ITEMS, 300),
            "typy": _strs(s.get("typy"), SITO_ITEMS, 120),
            "wybrane": [{"ok": _bool(c.get("ok")), "rodzaj": _s(c.get("rodzaj"), 40),
                         "id": _s(c.get("id"), 80), "nazwa": _s(c.get("nazwa"), 120),
                         "powod": _s(c.get("powod")), "cache": _bool(c.get("cache"))}
                        for c in _dicts(s.get("wybrane"), SITO_ITEMS)],
            "pozniej": [{"etap": _s(c.get("etap"), 40), "id": _s(c.get("id"), 80)}
                        for c in _dicts(s.get("pozniej"), SITO_ITEMS)]}


def read_stage2(directory, sha, alive):
    """(view, end) of the stage-2 files of a head (.ai/platform/engine/pr-flow/kod/etap2), as sources.checks_facts
    reads them: a lock with a live pid = running since the lock's mtime; `<sha>.json` = the
    result, whitelisted (never `tail`, `findings` or the run id); `<sha>.err` = failed, no text.
    `end`: the mtime of the result (etap2 writes it after run_checks, K1-K3 and the plan)."""
    if not isinstance(sha, str) or not SHA_RE.fullmatch(sha):
        return {"stan": "brak"}, None
    base = os.path.join(directory, sha)
    try:
        with open(base + ".lock", encoding="utf-8") as f:
            pid = int(f.read().strip())
        if pid > 0 and alive(pid):
            return {"stan": "trwa", "od": _iso(os.path.getmtime(base + ".lock"))}, None
    except (OSError, ValueError, OverflowError):
        pass
    try:
        at = os.path.getmtime(base + ".json")
    except OSError:
        return ({"stan": "blad"} if os.path.exists(base + ".err") else {"stan": "brak"}), None
    res = _json_file(base + ".json")
    if not isinstance(res, dict) or res.get("sha") != sha:
        return {"stan": "blad"}, at
    rc = res.get("run_checks") if isinstance(res.get("run_checks"), dict) else {}
    k = res.get("k1_k3") if isinstance(res.get("k1_k3"), dict) else None
    mp = res.get("model_prompt") if isinstance(res.get("model_prompt"), dict) else None
    plan = res.get("plan_wdrozenia") if isinstance(res.get("plan_wdrozenia"), dict) else None
    code = rc.get("exit")
    return {"stan": "wynik", "ok": _bool(res.get("ok")),
            "exit": code if _int(code) else _s(code, 20), "failed": _s(rc.get("failed")),
            "czas": _s(res.get("czas"), 40), "koniec": _s(rc.get("koniec"), 40),
            "zapis": _iso(at), "sito": sieve(rc.get("sito")),
            # no K1-K3 findings: script output on a panel without login (review B 3c0f63bf)
            "k1_k3": {"wymagany": _bool(k.get("wymagany")), "ok": _bool(k.get("ok"))} if k else None,
            "model_prompt": {"paths": _strs(mp.get("paths"), 20)} if mp else None,
            "plan_wdrozenia": {"wymagany": _bool(plan.get("wymagany")), "ok": _bool(plan.get("ok")),
                               "braki": _strs(plan.get("braki"))} if plan else None}, at


EVAL_PL = {"brak": "brak", "w_toku": "trwa", "PASS": "przeszla", "FAIL": "odmowa",
           "za_main": "za_main", "nie_dotyczy": "nie_dotyczy", "LIMIT": "LIMIT",
           "nieznane_1": "nieznane", "nieznane_2": "nieznane"}
# a stage status that ends the stage (the first log line with it is the ≈ end)
VIEW_STAGES = tuple(s.value for s in shadow.SHOWN) + ("scalenie",)
ROW_FIELDS = ("title", "sha", "klasa", "action", "stages", "reason", "rounds", "max_rounds",
              "unknown", "statuses", "mode", "until", "gates", "override", "draft")


def rounds_offer(row):
    """HOM-1011: what the page's „Dodaj rundy” form offers for a row with used-up rounds, else None:
    `od` = the smallest useful grant (github_reporter.needed_grant), `do` = engine.MAX_EXTRA, `bazowe` = the
    engine's rounds, `hom` = the first HOM-xx of the title (the owner can change it), `port` of
    merge-guard-rundy. The page only links to that service's own form: the TOTP code is never typed
    into this page, which `claude` serves (an agent could change it), and this process writes
    nothing."""
    if row.get("exhausted") is not True or row.get("action") not in ("ESCALATE", "WAIT_OWNER"):
        return None
    hom = HOM_RE.search(row.get("title") or "") if isinstance(row.get("title"), str) else None
    return {"od": github_reporter.needed_grant(row), "do": engine.MAX_EXTRA, "bazowe": engine.MAX_ROUNDS,
            "hom": hom.group(0) if hom else None, "port": RUNDY_PORT}


FULL_SHA = re.compile(r"[0-9a-f]{40}")


def b_offer(row):
    """HOM-1251: the „Odrzuć uwagi B” link of a class B row whose review B of the head failed,
    else None: the head `sha` (the dismissal holds for that commit only), `hom` as in rounds_offer,
    `port` of merge-guard-rundy. As there, the TOTP code is typed only on that service's page."""
    statuses = row.get("statuses") if isinstance(row.get("statuses"), dict) else {}
    sha = row.get("sha")
    if row.get("klasa") != "B" or statuses.get("recenzja_b") != "FAIL" \
            or not isinstance(sha, str) or not FULL_SHA.fullmatch(sha):
        return None
    hom = HOM_RE.search(row.get("title") or "") if isinstance(row.get("title"), str) else None
    return {"sha": sha, "hom": hom.group(0) if hom else None, "port": RUNDY_PORT}


def _key_ts(rec):
    return _finite(rec.get("ts"))


def _head_keys(keys, pr, sha, stage):
    """The executor keys of one stage of one head, oldest first."""
    if stage == "scalenie":
        names = ("mg:%d:%s:automerge" % (pr, sha), "mg:%d:%s:automerge:retry" % (pr, sha))
        found = [keys[k] for k in names if k in keys]
    else:
        prefix = "mg:%d:%s:%s:" % (pr, sha, stage)
        found = [v for k, v in keys.items() if k.startswith(prefix)]
    return sorted((v for v in found if _key_ts(v) is not None), key=_key_ts)


def _run_id(stage, rec):
    detail = _text((rec or {}).get("detail"))
    m = (executor_mod.STARTED_RUN if stage == "ewaluacja" else REVIEW_RUN).search(detail)
    return m.group(1)[:36] if m and stage in ("ewaluacja", "recenzja_claude", "recenzja_b") \
        else None


def _line_status(record, stage):
    statuses = record.get("statuses")
    return statuses.get(stage) if isinstance(statuses, dict) else None


def _ended(status):
    # by exclusion: retained log lines also hold statuses the engine has since removed
    return isinstance(status, str) and status not in ("brak", "w_toku", shadow.NOT_NEEDED)


def _started(status):
    return status == "w_toku"


def _first(lines, stage, wanted, after=0.0):
    """The time of the oldest log line (oldest first) after `after` whose `stage` status passes
    `wanted`."""
    for r in lines:
        at = _epoch(r.get("ts"))
        if at and at >= after and wanted(_line_status(r, stage)):
            return at
    return None


def merge_status(keys, pr, sha):
    found = _head_keys(keys, pr, sha, "scalenie")
    outcome = found[-1].get("outcome") if found else None
    return {"merged": "PASS", "starting": "w_toku", "nieudane": "FAIL"}.get(outcome, "brak")


def stage_times(pr, sha, statuses, keys, results, lines, stage2_end, merged_at, now):
    """A4: start, end and length of every stage of the current head. Start: the executor key of
    the stage (its newest attempt), else the first log line `w_toku` (≈). End: the stored result,
    for stage 2 the result file's mtime, for the merge the merge time; else the first log line
    where the stage ended (≈: the log holds status changes only). A running stage counts to now."""
    out = []
    for stage in VIEW_STAGES:
        status = merge_status(keys, pr, sha) if stage == "scalenie" else statuses.get(stage)
        status = status if isinstance(status, str) else None
        found = _head_keys(keys, pr, sha, stage)
        start = _key_ts(found[0] if stage == "scalenie" else found[-1]) if found else None
        approx = False
        if start is None and status not in (None, shadow.NOT_NEEDED, "brak"):
            start = _first(lines, stage, _started)
            approx = start is not None
        end, running = None, status == "w_toku"
        stored = results.get((pr, sha, stage))
        if running or status in (None, shadow.NOT_NEEDED, "brak"):
            pass
        elif stage == "run_checks" and stage2_end:
            end = stage2_end
        elif stored and stored[2]:
            end = stored[2]
        elif stage == "scalenie" and merged_at:
            end = merged_at
        elif _ended(status):
            end = _first(lines, stage, _ended, start or 0.0)
            approx = approx or end is not None
        last = now if running else end
        took = int(round(last - start)) if start and last and last >= start else None
        out.append({"etap": stage, "nazwa": STAGE_PL.get(stage, stage), "status": status,
                    "start": _iso(start) if start else None, "koniec": _iso(end) if end else None,
                    "trwa_s": took, "przyblizony": approx, "w_toku": running,
                    "przebieg": _run_id(stage, found[-1] if found else None)})
    return out


def history(entries, records, limit=DEPLOYS):
    """A4: approximate stage lengths of the newest merged PRs from the log (status changes only,
    newest first in `records`). A PR older than the log tail: `w_dzienniku` false, no numbers."""
    out = []
    for e in entries[:limit]:
        pr, sha = e.get("pr"), e.get("sha")
        if not _int(pr) or not isinstance(sha, str):
            continue
        merged = _finite(e.get("merged_at"))
        lines = [r for r in reversed(records) if r.get("pr") == pr]
        item = {"pr": pr, "sha": sha[:7], "klasa": _s(e.get("klasa"), 4),
                "merged_at": _iso(merged) if merged else None, "w_dzienniku": bool(lines),
                "calosc_s": None, "etapy": None, "przyblizony": True}
        if lines:
            first = _epoch(lines[0].get("ts"))
            item["calosc_s"] = int(round(merged - first)) if merged and first and merged >= first \
                else None
            head = [r for r in lines if r.get("sha") == sha]
            item["etapy"] = {}
            for stage in (s.value for s in shadow.SHOWN):
                start = _first(head, stage, _started)
                end = _first(head, stage, _ended, start) if start else None
                item["etapy"][stage] = int(round(end - start)) if end else None
            # the merge: from the first MERGE decision of the head (gates passed) to the merge
            asked = next((_epoch(r.get("ts")) for r in head if r.get("action") == "MERGE"), 0.0)
            item["etapy"]["scalenie"] = int(round(merged - asked)) \
                if merged and asked and merged >= asked else None
        out.append(item)
    return out


def read_replay(path):
    """The whitelisted summary of the nightly matrix replay (macierz --zapisz), None if unusable."""
    data = _json_file(path)
    if not isinstance(data, dict):
        return None
    out = {k: _s(data.get(k)) for k in ("starty", "decyzje", "roznice", "zakres", "wersja", "czas",
                                         "aktualizacja")}
    out.update({k: data.get(k) if _int(data.get(k)) else None for k in ("ts", "punkty", "bez_stanu")})
    return out


def matrix_types(data):
    """id, name, oracle counts per stage and review rows of every type of the Verifiability
    Matrix; [] for a file of another shape."""
    if not isinstance(data, dict) or not isinstance(data.get("types"), list):
        return []
    oracles = data.get("oracles") if isinstance(data.get("oracles"), dict) else {}
    out = []
    for t in data["types"]:
        if not isinstance(t, dict) or not isinstance(t.get("id"), str):
            continue
        counts = {}
        for part in ("static", "behavioral"):
            for oid in t.get(part) if isinstance(t.get(part), list) else ():
                o = oracles.get(oid) if isinstance(oid, str) else None
                stage = _s((o or {}).get("stage"), 40) if isinstance(o, dict) else None
                stage = stage or "checks"
                counts[stage] = counts.get(stage, 0) + 1
        review = t.get("review")
        out.append({"id": t["id"][:80], "nazwa": _s(t.get("name"), 120), "wyrocznie": counts,
                    "recenzja": len(review) if isinstance(review, list) else 0, "prs": []})
    return out


class Panel:
    def __init__(self, log, account, env=None, clock=time.time, env_file=None, etap2_dir=None,
                 matrix=None, replay=None, alive=None):
        self.log, self.account, self.clock = log, account, clock
        self.env = env if env is not None else {}
        self.env_file = env_file or tryb.env_file_path(self.env)
        # None: the module defaults, read on use (tests point them at their own files)
        self.etap2_dir, self.matrix, self.replay = etap2_dir, matrix, replay
        self.alive = alive or sources.pid_alive
        self._matrix = (None, [])  # ((path, mtime), types): the matrix is read again only when it changes

    def _stage2(self, sha):
        return read_stage2(self.etap2_dir or ETAP2_DIR, sha, self.alive)

    def pr(self, number):
        """The per-PR view (`/api/pr?n=`), None when the snapshot has no such PR. Reads the
        snapshot, the log, executor.json, report.json and the head's stage-2 files: no account
        read, no GitHub or model call."""
        now = self.clock()
        rows, hold, snapshot = read_snapshot(shadow.snapshot_path(self.log), now)
        row = next((r for r in rows if _int(r.get("pr")) and r["pr"] == number), None)
        if row is None:
            return None
        sha = row.get("sha") if isinstance(row.get("sha"), str) and SHA_RE.fullmatch(row["sha"]) \
            else ""
        keys, results = read_executor(self.log)
        records = list(log_records(self.log))
        head = [r for r in records if r.get("pr") == number and r.get("sha") == sha]
        statuses = row.get("statuses") if isinstance(row.get("statuses"), dict) else {}
        stage2, stage2_end = self._stage2(sha)
        merged = next((_finite(e.get("merged_at")) for e in executor_mod.read_deploys(self.log)
                       if e.get("pr") == number and e.get("sha") == sha), None)
        items = upcoming([row], keys, next_tick(snapshot, now), results, read_reports(self.log),
                         None, (_epoch((hold or {}).get("until")),))
        now_item = items[0] if items else None
        evals = statuses.get("ewaluacja")
        stan = EVAL_PL.get(evals, "nieznane") if isinstance(evals, str) else "brak"
        found = _head_keys(keys, number, sha, "ewaluacja")
        return {"generated_at": shadow.iso(now), "pr": number,
                **{f: row.get(f) for f in ROW_FIELDS}, "sha": sha,
                "retries": engine.MAX_UNKNOWN_RETRIES, "teraz": now_item,
                "wlasciciel": bool(now_item and now_item["kind"] in ("eskalacja", "wlasciciel_scala")),
                "etapy": stage_times(number, sha, statuses, keys, results, list(reversed(head)),
                                     stage2_end, merged, now),
                "etap2": stage2,
                "ewaluacja": {"stan": stan, "przebieg": _run_id("ewaluacja", found[-1])
                              if stan == "trwa" and found else None},
                "log": head[:HEAD_LOG], "dodaj_rundy": rounds_offer(row), "odrzuc_b": b_offer(row)}

    def _matrix_types(self):
        path = self.matrix or MATRIX
        try:
            stamp = (path, os.path.getmtime(path))
        except OSError:
            return []
        if self._matrix[0] != stamp:
            self._matrix = (stamp, matrix_types(_json_file(path)))
        return json.loads(json.dumps(self._matrix[1]))  # a copy: the hits are added per request

    def macierz(self):
        """A8 (`/api/macierz`, asked only while the view is open): the matrix types with the open
        PRs whose stage-2 sieve hit them, and the nightly replay summary."""
        now = self.clock()
        rows, _, _ = read_snapshot(shadow.snapshot_path(self.log), now)
        types = self._matrix_types()
        by_id = {t["id"]: t for t in types}
        missing = []
        for row in rows:
            pr = row.get("pr")
            if not _int(pr):
                continue
            view, _ = self._stage2(row.get("sha"))
            if not view.get("sito"):
                missing.append(pr)
                continue
            for t in view["sito"]["typy"]:
                if t in by_id and pr not in by_id[t]["prs"]:
                    by_id[t]["prs"].append(pr)
        for t in types:
            t["prs"].sort()
        return {"generated_at": shadow.iso(now), "dostepna": bool(types), "typy": types,
                "bez_sita": sorted(set(missing)),
                "powtorka": read_replay(self.replay or MACIERZ_PODSUMOWANIE)}

    def status(self):
        now = self.clock()
        claude = self.account.read()
        records = list(log_records(self.log))
        decisions = records[:DECISIONS]
        prs, hold, snapshot = read_snapshot(shadow.snapshot_path(self.log), now)
        tick = next_tick(snapshot, now)
        keys, results = read_executor(self.log)
        reports = read_reports(self.log)
        deploys = executor_mod.read_deploys(self.log)
        claude["queue"] = queue_state(hold, claude, now)
        # the fuse as the environment file says now (the dispatcher reads the same file on its
        # next tick); the snapshot's `mode` and `classes` say what its last tick did
        classes, notes = tryb.live_classes(self.env, self.env_file)  # one read of the fuse
        merging = dispatcher.merging_of(classes)
        return {"generated_at": shadow.iso(now), "mode": tryb.ACTIVE if classes else tryb.SHADOW,
                "fuse": not classes, "classes": tryb.class_modes(classes),
                "merging": sorted(merging),
                "classes_notes": notes, "claude": claude, "snapshot": snapshot,
                # HOM-1011: every row with used-up rounds carries its „Dodaj rundy” offer
                "prs": [dict(r, dodaj_rundy=rounds_offer(r), odrzuc_b=b_offer(r)) for r in prs],
                "decisions": decisions, "next_tick": tick,
                "upcoming": upcoming(prs, keys, tick, results, reports, set(classes), (
                    _epoch((hold or {}).get("until")),
                    _epoch(claude["resets_at"]) if claude["state"] == "LIMIT" else 0.0)),
                "timeline": [r for r in records if r.get("executed") is True][:TIMELINE],
                "deploys": deploy_rows(deploys),
                "historia": history(deploys, records),  # HOM-891: ≈ stage lengths of merges
                "retries": engine.MAX_UNKNOWN_RETRIES}


def deploy_rows(entries, limit=DEPLOYS):
    """The newest merges of merge-guard for the panel: no comment ids, only what the page shows."""
    out = []
    for e in entries[:limit]:
        status = e.get("status") or ""
        rb = wdrozenie.rollback_of(e) if isinstance(e.get("results"), dict) else None
        detail = ", ".join("%s: %s" % (d, wdrozenie.dir_text((e.get("results") or {}).get(d)))
                           for d in e.get("dirs") or ())
        out.append({"pr": e.get("pr"), "klasa": e.get("klasa"), "sha": e.get("sha"),
                    "merge_sha": e.get("merge_sha"), "merged_at": e.get("merged_at"),
                    "status": status, "status_text": wdrozenie.STATUS_PL.get(status, status),
                    "rollback": rb, "dirs": e.get("dirs"), "closed": bool(e.get("closed")),
                    "keys": sorted((e.get("keys") or {}).keys()), "detail": detail})
    return out


# ---------- HTTP ----------

class Handler(BaseHTTPRequestHandler):
    """GET and HEAD of four paths (/, /api/status, /api/pr?n=, /api/macierz). No file is ever
    served by name; other methods get 501."""
    server_version, sys_version = "merge-guard-ui", ""
    timeout = 30  # s: a silent client does not keep its thread

    def _json(self, data):
        self._send(200, "application/json", json.dumps(data).encode("ascii"))

    def do_GET(self):
        path, _, query = self.path.partition("?")
        try:
            if path == "/":
                with open(PAGE, "rb") as f:
                    self._send(200, "text/html; charset=utf-8", f.read())
            elif path == "/api/status":
                self._json(self.server.panel.status())
            elif path == "/api/pr":
                n = urllib.parse.parse_qs(query, keep_blank_values=True).get("n") or []
                if len(n) != 1 or not NUMBER_RE.fullmatch(n[0]):
                    self._send(400, "text/plain; charset=utf-8", b"n: a PR number\n")
                    return
                view = self.server.panel.pr(int(n[0]))
                if view is None:
                    self._send(404, "text/plain; charset=utf-8", b"no such PR in the snapshot\n")
                else:
                    self._json(view)
            elif path == "/api/macierz":
                self._json(self.server.panel.macierz())
            else:
                self._send(404, "text/plain; charset=utf-8", b"not found\n")
        except (BrokenPipeError, ConnectionError):
            pass
        except Exception as e:  # noqa: BLE001 - the type only: no file content in logs or replies
            self.log_message("error on %s: %s", path, type(e).__name__)
            self._send(500, "text/plain; charset=utf-8", b"internal error\n")

    do_HEAD = do_GET

    def _send(self, code, kind, body):
        self.send_response(code)
        for name, value in (("Content-Type", kind), ("Content-Length", str(len(body))),
                            ("Cache-Control", "no-store"), ("X-Content-Type-Options", "nosniff"),
                            ("Referrer-Policy", "no-referrer"), ("Content-Security-Policy", CSP)):
            self.send_header(name, value)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def log_request(self, code="-", size="-"):
        if not str(getattr(code, "value", code)).startswith("2"):  # a poll every 3 s: no line
            super().log_request(code, size)


def make_server(panel, host, port):
    server = ThreadingHTTPServer((host, port), Handler)
    server.daemon_threads = True
    server.panel = panel
    return server


def code_state():
    return dispatcher.fingerprint() + ((PAGE, os.path.getmtime(PAGE) if os.path.exists(PAGE) else 0),)


def watch(server, loaded, sleep=time.sleep, current=code_state):
    """Stop the server once the code on disk differs from the loaded one."""
    while True:
        sleep(WATCH)
        try:
            changed = current() != loaded
        except OSError:  # a file went away during a checkout: look again later
            continue
        if changed:
            print("merge-guard-ui: code changed; restarting", flush=True)
            server.shutdown()
            return


def _number(env, name, default, low, high):
    value = int(env.get(name) or default)
    if not low <= value <= high:
        raise ValueError("%s is %d..%d" % (name, low, high))
    return value


def main(argv=None, env=None):
    env = os.environ if env is None else env
    argv = sys.argv[1:] if argv is None else argv
    if argv:
        print(__doc__, file=sys.stderr)
        return 2
    home = env.get("HOME") or os.path.expanduser("~")
    log = env.get("MERGE_GUARD_LOG") or os.path.join(home, ".local/state/merge-guard/decisions.jsonl")
    host = env.get("MERGE_GUARD_UI_HOST") or "0.0.0.0"
    try:
        port = _number(env, "MERGE_GUARD_UI_PORT", DEFAULT_PORT, 1, 65535)
        ttl = _number(env, "MERGE_GUARD_UI_USAGE_TTL", USAGE_TTL, MIN_USAGE_TTL, 3600)
    except ValueError as e:
        print("merge-guard-ui: %s; nothing started" % e, file=sys.stderr)
        return 2
    account = Account(env, env_file=env.get("MERGE_GUARD_UI_ENV_FILE") or ENV_FILE, ttl=ttl,
                      usage_file=env.get("MERGE_GUARD_USAGE") or None)
    # HOM-891: the stage-2 dir as the dispatcher (__main__) names it; the matrix of the code's repo
    etap2_dir = env.get("MERGE_GUARD_ETAP2_DIR") or env.get("ETAP2_DIR") \
        or os.path.join(home, ".local/state/homelab/etap2")
    panel = Panel(log, account, env, env_file=account.env_file, etap2_dir=etap2_dir,
                  replay=env.get("MACIERZ_PODSUMOWANIE") or None)
    server = make_server(panel, host, port)
    print("merge-guard-ui: read only, http://%s:%d/ , log %s" % (host, port, log), flush=True)
    threading.Thread(target=watch, args=(server, code_state()), daemon=True).start()
    with server:
        server.serve_forever()
    return 0


if __name__ == "__main__":
    sys.dont_write_bytecode = True
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        sys.exit(0)
