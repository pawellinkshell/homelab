#!/usr/bin/env python3
"""Limit guard (HOM-183): decide continue / compact / handoff before the 5-hour limit runs out.

When the 5-hour limit is hit the server refuses requests, the prompt cache (1 h) cannot be kept
alive, and after the reset the whole context is written again. The decision has to be made
earlier, while the cache is alive. Extends the cache guard (cache-guard.py, HOM-179).

Hook mode (PostToolUse and UserPromptSubmit, JSON on stdin): for a context over 100k tokens it
  1. samples /var/lib/claude-usage/usage.json (written every 5 min by claude-usage) into a history,
  2. forecasts the minutes until the 5-hour limit reaches 100% (least-squares rate of the last hour),
  3. estimates the minutes this task still needs from the session progress file,
  4. applies the rule in decide(); Jev (OpenRouter, outside the Claude limit) only in the
     borderline zone, with a short timeout and `compact` as the safe default,
  5. adds the decision to the session context once per change of state, and logs every change.
A background session (started by .ai/platform/engine/handoff/kod/handoff) acts on it itself; in the owner's
session the decision is also shown as a warning. A background session cannot run /compact,
so `compact` becomes `handoff` there.

Weekly limit (HOM-340): on every check, whatever the context size, the `limit_tydzien` reading
is sampled into its own history and forecast to the weekly reset (week_forecast); a change of
state is logged and told once per session (the owner also gets a Polish warning).
.ai/platform/engine/handoff/kod/handoff reads the same forecast through week_status(): while it is `over`, only
--urgent sessions (on Sonnet) and --on-demand sessions (owner asked, HOM-458) start.

Progress mode (agents call it at each stage; the format is in the OKF card token-economy):
    python3 .claude/hooks/limit-guard.py progress <stage> [--criteria 3/5] [--issue HOM-xx]
With an issue, each call also writes execution.stage.reached (stage, HEAD sha, branch) to the
event ledger (HOM-396): a replay point for `handoff --od`.

The hook never blocks and never fails the tool call: any error means "no decision".
"""
import importlib.util
import json
import os
import re
import sys
import time
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

HOME = os.path.expanduser("~")
USAGE = os.environ.get("LIMIT_GUARD_USAGE", "/var/lib/claude-usage/usage.json")
HANDOFF_LOG = os.environ.get("HANDOFF_LOG", os.path.join(HOME, ".local/state/claude-handoff/log.jsonl"))
STATE_DIR = os.environ.get("LIMIT_GUARD_STATE", os.path.join(HOME, ".cache/claude-limit-guard"))
LOG = os.environ.get("LIMIT_GUARD_LOG",
                     os.path.join(HOME, ".local/state/claude-limit-guard/decisions.jsonl"))
TZ = ZoneInfo("Europe/Warsaw")

# --- Thresholds: the whole rule is tuned here (review the log after a week). ---
MIN_CONTEXT = 100_000    # smaller sessions are cheap to re-cache: no decision
CHECK_EVERY = 120        # s between checks in one session (the hook runs on every tool call)
WINDOW_MIN = 60          # forecast from readings of the last hour ...
MIN_SPAN_MIN = 10        # ... spanning at least 10 min, at least 3 readings
MIN_READINGS = 3
USAGE_MAX_AGE = 15 * 60  # s; an older usage.json is ignored (the timer writes every 5 min)
HISTORY_KEEP = 6 * 3600  # s of readings kept
SAFE = 1.25              # forecast ≥ 1.25 × time needed → continue
SHORT = 0.75             # forecast < 0.75 × time needed → act now; between: borderline (Jev)
CACHE_SAFE_MIN = 50      # limit hit ≤ 50 min before the reset → the cache outlives the wait
HANDOFF_FROM = 60        # progress % (PR open) from which handoff beats compact
UNIT_MIN = 60            # minutes for a whole unit when the session has no usable progress yet
MIN_PROGRESS = 15        # below this the session's own pace is not trusted
JEV_TIMEOUT = 8          # s; the hook timeout in settings.json is 20 s

# Weekly limit (HOM-340): projected % at the weekly reset; from WEEK_FULL on, handoff starts
# only urgent sessions and moves Opus to Sonnet (.ai/platform/engine/handoff/kod/handoff).
WEEK_FULL = 100          # projected % at the reset that counts as "over"
WEEK_DAYS = 7            # length of the weekly window (start = reset - 7 days)
WEEK_WINDOW_H = 24       # trend from the readings of the last 24 h ...
WEEK_MIN_SPAN_H = 6      # ... spanning at least 6 h and 3 readings, else the week's average pace
WEEK_MAX_AGE = 2 * 3600  # s; an older usage.json gives no weekly forecast (as in handoff)
WEEK_KEEP = 8 * 86400    # s of weekly readings kept
WEEK_MIN_ELAPSED_H = 24  # no "over" in the first day of a week (pace of a few busy hours is noise)

# Stage → progress %. "implement" grows with the checked acceptance criteria up to "tests".
STAGES = {"plan": 5, "implement": 15, "tests": 45, "pr": 55, "ci": 65, "review": 75,
          "merge": 85, "deploy": 92, "done": 100}

MESSAGES = {
    "compact": ("Limit guard (HOM-183): the 5-hour limit will run out before this task ends "
                "({why}). Finish the current step, write a checkpoint (Linear comment, push), "
                "then the owner runs /compact."),
    "handoff": ("Limit guard (HOM-183): the 5-hour limit will run out before this task ends "
                "({why}). Finish the current step, checkpoint (Linear comment, memory, push) and "
                "run .ai/platform/engine/handoff/kod/handoff for the rest now, while the cache is alive. If handoff "
                "refuses because of the limit, stop after the checkpoint."),
}
WARN_PL = {
    "compact": "Strażnik limitu: limit 5 h skończy się przed końcem zadania ({why}). "
               "Po bieżącym kroku: /compact albo nowa sesja.",
    "handoff": "Strażnik limitu: limit 5 h skończy się przed końcem zadania ({why}). "
               "Po bieżącym kroku: checkpoint i przekazanie (handoff).",
}
WEEK_MESSAGES = {
    "over": ("Limit guard (HOM-340): the weekly limit will reach 100% before its reset ({why}). "
             ".ai/platform/engine/handoff/kod/handoff now starts only --urgent sessions (on Sonnet) and --on-demand ones (owner asked). "
             "Finish this unit economically (read ranges, no subagents, no extra review rounds); "
             "park non-urgent next steps in Linear instead of handing off."),
    "ok": ("Limit guard (HOM-340): the weekly forecast is back under 100% ({why}); handoff "
           "works as usual."),
}
WEEK_WARN_PL = {
    "over": "Strażnik limitu: limit tygodniowy dojdzie do 100% przed odnowieniem ({why}). "
            "Nowe sesje w tle startują tylko pilne (--urgent, na Sonnecie) albo na Twoją prośbę (--on-demand).",
    "ok": "Strażnik limitu: prognoza limitu tygodniowego znów poniżej 100% ({why}).",
}


# --- Readings and forecast ---

def parse_usage(text, now):
    """(pct, reset_ts) from a usage.json `limit_5h` value like '9% · odnowienie 06:59'
    or '40% · odnowienie pt 14.11 06:59'; None when there is no reading."""
    m = re.match(r"\s*(\d+)\s*%.*?odnowienie\s+(?:\S+\s+(\d{1,2})\.(\d{1,2})\s+)?(\d{1,2}):(\d{2})",
                 text or "")
    if not m:
        return None
    pct, day, month, hh, mm = m.groups()
    local = datetime.fromtimestamp(now, TZ)
    if day:
        reset = local.replace(month=int(month), day=int(day), hour=int(hh), minute=int(mm),
                              second=0, microsecond=0)
        if reset.timestamp() < now - 86400 * 180:  # December reading of a January reset
            reset = reset.replace(year=reset.year + 1)
    else:
        reset = local.replace(hour=int(hh), minute=int(mm), second=0, microsecond=0)
        if reset.timestamp() < now - 60:
            reset += timedelta(days=1)
    return int(pct), reset.timestamp()


def sample(now, history_path, key="limit_5h", keep=HISTORY_KEEP, usage=None, max_age=USAGE_MAX_AGE):
    """Append the current usage.json `key` reading to the history (once per file write);
    return readings."""
    usage = usage or USAGE
    readings = []
    try:
        with open(history_path) as f:
            readings = [json.loads(line) for line in f if line.strip()]
    except (OSError, ValueError):
        readings = []
    try:
        with open(usage) as f:
            at = os.fstat(f.fileno()).st_mtime
            u = json.load(f)
        # HOM-1647: the time of the reading is `ts` (a failed ask keeps old lines up to 15 min),
        # never later than the write; the mtime without `ts` (same as merge-guard usage_read_at)
        ts = u.get("ts")
        if isinstance(ts, (int, float)) and not isinstance(ts, bool) and ts > 0:
            at = min(float(ts), at)
        if now - at <= max_age and not any(r.get("ts") == at for r in readings):
            parsed = parse_usage(u.get(key, ""), at)
            if parsed:
                readings.append({"ts": at, "pct": parsed[0], "reset": parsed[1]})
                readings = [r for r in readings if now - r["ts"] <= keep]
                os.makedirs(os.path.dirname(history_path), exist_ok=True)
                tmp = history_path + ".tmp"
                with open(tmp, "w") as f:
                    f.write("".join(json.dumps(r) + "\n" for r in readings))
                os.replace(tmp, history_path)
    except (OSError, ValueError, AttributeError):
        pass
    return readings


def forecast(readings, now):
    """Return {pct, rate (%/min), to_full (min or None), to_reset (min)} or None without data."""
    if not readings or now - readings[-1]["ts"] > USAGE_MAX_AGE:
        return None
    last = readings[-1]
    # Same 5-hour window only: the reset time moves by minutes at most within one window.
    win = [r for r in readings if now - r["ts"] <= WINDOW_MIN * 60 and abs(r["reset"] - last["reset"]) < 600]
    to_reset = (last["reset"] - now) / 60
    if len(win) < MIN_READINGS or (win[-1]["ts"] - win[0]["ts"]) / 60 < MIN_SPAN_MIN:
        return None
    xs = [(r["ts"] - win[0]["ts"]) / 60 for r in win]
    ys = [r["pct"] for r in win]
    mx, my = sum(xs) / len(xs), sum(ys) / len(ys)
    sxx = sum((x - mx) ** 2 for x in xs)
    rate = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / sxx if sxx else 0.0
    to_full = None
    if rate > 0:
        to_full = max(0.0, (100 - last["pct"]) / rate - (now - last["ts"]) / 60)
    return {"pct": last["pct"], "rate": round(rate, 3), "to_full": to_full, "to_reset": to_reset}


def week_forecast(readings, now):
    """Weekly limit forecast (HOM-340): {pct, rate (%/h), source, to_reset (h), to_full (h or None),
    projected (% at the reset), state 'ok'|'over'} or None without a fresh reading.
    Rate: least-squares trend of the last 24 h of the same week (>= 3 readings over >= 6 h),
    else the average pace since the week started (one reading is enough)."""
    if not readings or now - readings[-1]["ts"] > WEEK_MAX_AGE:
        return None
    last = readings[-1]
    to_reset = (last["reset"] - now) / 3600
    if to_reset <= 0:
        return None
    win = [r for r in readings if now - r["ts"] <= WEEK_WINDOW_H * 3600
           and abs(r["reset"] - last["reset"]) < 3600]
    if len(win) >= MIN_READINGS and (win[-1]["ts"] - win[0]["ts"]) / 3600 >= WEEK_MIN_SPAN_H:
        xs = [(r["ts"] - win[0]["ts"]) / 3600 for r in win]
        ys = [r["pct"] for r in win]
        mx, my = sum(xs) / len(xs), sum(ys) / len(ys)
        sxx = sum((x - mx) ** 2 for x in xs)
        rate = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / sxx if sxx else 0.0
        source = "trend"
    else:
        elapsed = WEEK_DAYS * 24 - (last["reset"] - last["ts"]) / 3600
        rate = last["pct"] / elapsed if elapsed > 1 else 0.0
        source = "average"
    rate = max(rate, 0.0)
    elapsed_h = WEEK_DAYS * 24 - to_reset
    gone = (now - last["ts"]) / 3600
    projected = last["pct"] + rate * (to_reset + gone)
    to_full = max(0.0, (100 - last["pct"]) / rate - gone) if rate > 0 else None
    return {"pct": last["pct"], "rate": round(rate, 3), "source": source,
            "to_reset": round(to_reset, 1), "to_full": None if to_full is None else round(to_full, 1),
            "projected": round(projected), "reset": last["reset"],
            "state": "over" if last["pct"] >= 100 or (
                projected >= WEEK_FULL and elapsed_h >= WEEK_MIN_ELAPSED_H) else "ok"}


def week_why(fw):
    reset = datetime.fromtimestamp(fw["reset"], TZ).strftime("%d.%m %H:%M")
    return "%d%% used, %.2f%%/h (%s), about %d%% at the reset %s" % (
        fw["pct"], fw["rate"], fw["source"], fw["projected"], reset)


def week_status(now, usage=None, source="hook"):
    """Sample the weekly reading, forecast it and log a change of state (HOM-340).
    Shared state: STATE_DIR/week.json (last forecast). Never raises; None without data."""
    try:
        readings = sample(now, os.path.join(STATE_DIR, "week-history.jsonl"), key="limit_tydzien",
                          keep=WEEK_KEEP, usage=usage, max_age=WEEK_MAX_AGE)
        fw = week_forecast(readings, now)
        if fw is None:
            return None
        path = os.path.join(STATE_DIR, "week.json")
        prev = read_json(path, {}).get("state")
        write_json(path, {**fw, "ts": now})
        if fw["state"] != prev:
            log({"ts": datetime.fromtimestamp(now, TZ).isoformat(timespec="seconds"),
                 "kind": "week", "used_pct": fw["pct"], "rate_h": fw["rate"],
                 "rate_source": fw["source"], "projected": fw["projected"],
                 "to_reset_h": fw["to_reset"], "decision": "week-" + fw["state"],
                 "source": source, "why": week_why(fw)})
        return fw
    except Exception:  # noqa: BLE001 — a guard never fails on its own error
        return None


# --- Progress ---

def progress_pct(p):
    """Progress % from a progress record {stage, criteria: [done, total]}."""
    stage = p.get("stage")
    if stage not in STAGES:
        return None
    pct = STAGES[stage]
    crit = p.get("criteria")
    if stage == "implement" and isinstance(crit, list) and len(crit) == 2 and crit[1]:
        pct += (STAGES["tests"] - STAGES["implement"]) * min(1.0, crit[0] / crit[1])
    return pct


def need_minutes(p, now):
    """Minutes this task still needs: the session's own pace when it is known, else UNIT_MIN."""
    pct = progress_pct(p) if p else None
    if pct is None:
        return UNIT_MIN, None
    if pct >= 100:
        return 0.0, pct
    started = p.get("started")
    if pct >= MIN_PROGRESS and started and now - started >= MIN_SPAN_MIN * 60:
        return (now - started) / 60 * (100 - pct) / pct, pct
    return UNIT_MIN * (100 - pct) / 100, pct


# --- Decision ---

def decide(ctx, fc, need, pct):
    """Pure rule. Returns (decision, why); decision is None, 'continue', 'borderline',
    'compact' or 'handoff'."""
    if ctx < MIN_CONTEXT or fc is None:
        return None, "no data" if fc is None else "small context"
    to_full = fc["to_full"]
    if to_full is None:
        return "continue", "usage not growing"
    if fc["to_reset"] - to_full <= CACHE_SAFE_MIN:
        return "continue", "limit resets %d min after it is hit; the cache outlives the wait" % max(
            0, fc["to_reset"] - to_full)
    why = "%d%% used, about %d min to 100%%, task needs about %d min" % (fc["pct"], to_full, need)
    if to_full >= need * SAFE:
        return "continue", why
    if to_full < need * SHORT:
        return ("handoff" if (pct or 0) >= HANDOFF_FROM else "compact"), why
    return "borderline", why


def ask_jev(ctx, fc, need, pct):
    """Jev chooses in the borderline zone; any error → None (caller uses the safe default)."""
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../.ai/platform/engine/jev/kod"))
    try:
        import jev
        q = {"d": {"type": "choice", "instructions": (
            "A Claude Code session may hit its 5-hour usage limit before the task ends. After the "
            "limit the prompt cache expires and the whole context is written again (expensive). "
            "Choose what the session should do now."),
            "criteria": {
                "continue": "Enough limit is left to finish; carry on.",
                "compact": "Shrink the context now so a later re-cache is cheap.",
                "handoff": "Checkpoint and move the rest of the task to a fresh session now."}}}
        state = {"title": "limit guard", "description": json.dumps({
            "context_tokens": ctx, "limit_used_pct": fc["pct"], "minutes_to_100pct": round(fc["to_full"]),
            "minutes_to_reset": round(fc["to_reset"]), "task_progress_pct": pct,
            "task_minutes_left": round(need)})}
        choice = jev.decide(q, state, timeout=JEV_TIMEOUT, retries=0)["answers"]["d"]["choice"]
        return choice if choice in ("continue", "compact", "handoff") else None
    except Exception:  # noqa: BLE001 — network, key, format: the safe default applies
        return None


# --- Hook plumbing ---

def last_context(transcript):
    spec = importlib.util.spec_from_file_location(
        "cache_guard", os.path.join(os.path.dirname(os.path.abspath(__file__)), "cache-guard.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.last_usage(transcript)[1]


def is_background(session_id):
    """Started by .ai/platform/engine/handoff/kod/handoff: the log holds the short id (`claude agents` id)."""
    try:
        with open(HANDOFF_LOG) as f:
            for line in f:
                try:
                    e = json.loads(line)
                except ValueError:
                    continue
                if e.get("result") == "started" and e.get("id") and session_id.startswith(e["id"]):
                    return True
    except OSError:
        pass
    return False


def read_json(path, default):
    try:
        with open(path) as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def write_json(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        json.dump(data, f)
    os.replace(tmp, path)


def prune(now):
    """Drop per-session state and progress files untouched for 7 days."""
    for sub in ("state", "progress"):
        d = os.path.join(STATE_DIR, sub)
        try:
            names = os.listdir(d)
        except OSError:
            continue
        for name in names:
            p = os.path.join(d, name)
            try:
                if now - os.path.getmtime(p) > 7 * 86400:
                    os.remove(p)
            except OSError:
                pass


def log(entry):
    os.makedirs(os.path.dirname(LOG), exist_ok=True)
    with open(LOG, "a") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")


def hook(data, now):
    sid = data.get("session_id") or "x"
    state_path = os.path.join(STATE_DIR, "state", sid + ".json")
    st = read_json(state_path, {})
    if now - st.get("checked", 0) < CHECK_EVERY:
        return None
    st["checked"] = now
    os.makedirs(STATE_DIR, exist_ok=True)
    prune(now)
    readings = sample(now, os.path.join(STATE_DIR, "usage-history.jsonl"))
    week = week_hook(st, week_status(now))
    ctx = last_context(data["transcript_path"])
    fc = forecast(readings, now)
    prog = read_json(os.path.join(STATE_DIR, "progress", sid + ".json"), None)
    need, pct = need_minutes(prog, now)
    decision, why = decide(ctx, fc, need, pct)
    source = "rule"
    if decision == "borderline":
        choice = ask_jev(ctx, fc, need, pct)
        decision, source = (choice, "jev") if choice else ("compact", "default: Jev unavailable")
    background = is_background(sid)
    if background and decision == "compact":
        decision = "handoff"  # nobody types /compact in a background session
    changed = decision != st.get("decision")
    st["decision"] = decision
    write_json(state_path, st)
    event = data.get("hook_event_name") or "PostToolUse"
    if not changed or decision is None:
        return merge_week(None, week, background, event)
    log({"ts": datetime.fromtimestamp(now, TZ).isoformat(timespec="seconds"), "session": sid[:8],
         "background": background, "context": ctx, "used_pct": fc and fc["pct"],
         "rate": fc and fc["rate"], "to_full": fc and fc["to_full"] and round(fc["to_full"]),
         "to_reset": fc and round(fc["to_reset"]), "progress": pct, "need_min": round(need),
         "decision": decision, "source": source, "why": why})
    if decision == "continue":
        return merge_week(None, week, background, event)
    out = {"hookSpecificOutput": {"hookEventName": event,
                                  "additionalContext": MESSAGES[decision].format(why=why)}}
    if not background:
        out["systemMessage"] = WARN_PL[decision].format(why=why)
    return merge_week(out, week, background, event)


def week_hook(st, fw):
    """Per-session change of the weekly state: (state, why) to announce once, else None.
    A session starts as 'ok', so only 'over' and a later return to 'ok' are announced."""
    if fw is None:
        return None
    prev = st.get("week", "ok")
    st["week"] = fw["state"]
    return (fw["state"], week_why(fw)) if fw["state"] != prev else None


def merge_week(out, week, background, event):
    """Add the weekly note (context for the agent, Polish warning in the owner's session)."""
    if not week:
        return out
    state, why = week
    out = out or {"hookSpecificOutput": {"hookEventName": event, "additionalContext": ""}}
    hso = out["hookSpecificOutput"]
    hso["additionalContext"] = "\n".join(
        x for x in (hso["additionalContext"], WEEK_MESSAGES[state].format(why=why)) if x)
    if not background:
        out["systemMessage"] = " ".join(
            x for x in (out.get("systemMessage"), WEEK_WARN_PL[state].format(why=why)) if x)
    return out


_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
_ZDARZENIE = [os.path.join(_ROOT, d, "zdarzenie")  # HOM-1809: new folder first, then the old one
              for d in (".ai/platform/engine/ledger/kod", "scripts/agent")]
ZDARZENIE = os.environ.get("ZDARZENIE_BIN", next((p for p in _ZDARZENIE if os.path.exists(p)), _ZDARZENIE[-1]))


def stage_event(stage, issue, sid):
    """HOM-396: the stage as execution.stage.reached in the ledger, with HEAD and the branch of
    the current directory: a replay point (`handoff --od 'execution.stage.reached stage=plan'`).
    Best effort: a missing git or ledger error never fails `progress`."""
    import subprocess

    def git(*a):
        try:
            r = subprocess.run(["git", *a], capture_output=True, text=True, timeout=10)
            return r.stdout.strip() if r.returncode == 0 else ""
        except (OSError, subprocess.SubprocessError):
            return ""
    kv = ["stage=" + stage]
    sha, branch = git("rev-parse", "HEAD"), git("rev-parse", "--abbrev-ref", "HEAD")
    kv += ["sha=" + sha] if sha else []
    kv += ["branch=" + branch] if branch and branch != "HEAD" else []
    try:
        subprocess.run([sys.executable, ZDARZENIE, "dodaj", "execution.stage.reached", "--issue", issue,
                        "--session", sid, "--source", "limit-guard", *kv],
                       capture_output=True, text=True, timeout=15)
    except (OSError, subprocess.SubprocessError):
        pass


def progress_cli(argv, now):
    """`progress <stage> [--criteria d/t] [--issue HOM-xx]`: write the session progress file."""
    sid = os.environ.get("CLAUDE_CODE_SESSION_ID", "")
    if not argv or argv[0] not in STAGES:
        print("usage: limit-guard.py progress {%s} [--criteria done/total] [--issue HOM-xx]"
              % "|".join(STAGES), file=sys.stderr)
        return 2
    if not sid:
        print("limit-guard: CLAUDE_CODE_SESSION_ID is not set; run it from a Claude Code session",
              file=sys.stderr)
        return 2
    path = os.path.join(STATE_DIR, "progress", sid + ".json")
    rec = read_json(path, {})
    rest = argv[1:]
    if "--issue" in rest and rest.index("--issue") + 1 < len(rest) and rec.get("issue") not in (
            None, rest[rest.index("--issue") + 1]):
        rec = {}  # a new task in the same session: its pace starts again
    rec.setdefault("started", now)
    rec.update({"stage": argv[0], "ts": now})
    for flag, key in (("--criteria", "criteria"), ("--issue", "issue")):
        if flag in rest and rest.index(flag) + 1 < len(rest):
            val = rest[rest.index(flag) + 1]
            if key == "criteria":
                m = re.fullmatch(r"(\d+)/(\d+)", val)
                if not m:
                    print("limit-guard: --criteria must be done/total, e.g. 3/5", file=sys.stderr)
                    return 2
                val = [int(m.group(1)), int(m.group(2))]
            rec[key] = val
    write_json(path, rec)
    if re.fullmatch(r"HOM-\d{1,5}", str(rec.get("issue") or "")):
        stage_event(argv[0], rec["issue"], sid)
    print("progress %s: %d%%" % (argv[0], progress_pct(rec)))
    return 0


def main(argv):
    now = time.time()
    if argv[1:2] == ["progress"]:
        return progress_cli(argv[2:], now)
    try:
        out = hook(json.load(sys.stdin), now)
    except Exception:  # noqa: BLE001 — never fail the user's tool call on our own error
        return 0
    if out:
        print(json.dumps(out, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
