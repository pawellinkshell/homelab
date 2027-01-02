#!/usr/bin/env python3
"""UserPromptSubmit hook (HOM-179, HOM-1606): the first prompt after the cache expired in a big session.

The prompt cache lives 1 hour. After a longer break the next request writes the whole context to
the cache again (Opus, 140k: ~1.12 USD instead of ~0.03 warm). The hook checks on return (no
timer: the laptop sleeps, and a read before expiry would refresh the cache): it has Haiku write a
handoff prompt from the transcript (~0.01-0.02 USD, needs no cache), blocks that first prompt once
and shows the cost and the summary path. Sending the prompt again goes through to the old session.
If the summary fails (no `claude`, API error), the prompt goes through with the reason.
A blocked prompt is erased and only a human sends it again (HOM-2319), so a background task
notification and every prompt of a background session pass.
Off: CACHE_GUARD=0.
"""
import importlib.machinery
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from datetime import datetime

IDLE_MIN = 60          # cache TTL; a longer break means a cold resume (HOM-1606 A0)
MIN_CONTEXT = 70_000   # below it a fresh session saves little (HOM-1606 A0)
TAIL_BYTES = 2_000_000
STATE_DIR = os.path.expanduser("~/.cache/claude-cache-guard")
MARKER_DAYS = 7
CHILD_ENV = "CACHE_GUARD_CHILD"  # set for the Haiku call, whose own hooks must not recurse
HAIKU = "claude-haiku-5-5"
SUMMARY_TIMEOUT = 60   # settings.json gives the hook 90 s
SUMMARY_TAIL = 8_000_000
SUMMARY_CAP = 240_000  # chars, < 100k tokens: Haiku's long-prompt tier costs 5x
PIECE = 400            # chars kept of one tool call or tool result
TASK_COST = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..",
                         ".ai", "platform", "engine", "tokens", "kod", "task-cost")
SYSTEM = """You write the handoff prompt for a fresh Claude Code session that continues the work of an \
old session whose prompt cache expired. Input: the old session's transcript, condensed, oldest to \
newest, cut at the start. Output only the prompt text: English, at most 250 words, no preamble, no \
headings. Rules of .ai/platform/engine/handoff/kod/handoff (.ai/platform/standards/handoff/README.md, part 2):
1. Start with "Continue HOM-<n>: " when the session works on a Linear issue.
2. One unit of work: what is done (commits, PR numbers, SHAs, branch), what this session does next.
3. Refer, do not copy: name the Linear issue, branch, files and cards instead of repeating them.
4. Name exceptions to scope (comments on other issues) and class C files (owner merges).
5. Decisions already taken, stated, so the next session does not guess.
6. Open questions to the owner and what waits on him.
7. Out of scope: follow-up issues this session does not start."""


def last_entry(path):
    """Return (timestamp, context tokens, uuid, model) of the last main-thread assistant message."""
    with open(path, "rb") as f:
        f.seek(0, os.SEEK_END)
        f.seek(max(0, f.tell() - TAIL_BYTES))
        lines = f.read().decode("utf-8", "replace").splitlines()
    for line in reversed(lines):
        if '"usage"' not in line:
            continue
        try:
            d = json.loads(line)
        except ValueError:
            continue
        msg = (d.get("message") or {}) if d.get("type") == "assistant" else {}
        u = msg.get("usage")
        if not u or d.get("isSidechain"):
            continue
        # On advisor turns the top level adds up every "message" iteration (about 2x): take the last one.
        u = next((i for i in reversed(u.get("iterations") or []) if i.get("type") == "message"), u)
        ctx = (u.get("input_tokens", 0) + u.get("cache_creation_input_tokens", 0)
               + u.get("cache_read_input_tokens", 0))
        ts = datetime.fromisoformat(d["timestamp"].replace("Z", "+00:00")).timestamp()
        return ts, ctx, d.get("uuid") or str(int(ts)), msg.get("model")
    return None, 0, None, None


def last_usage(path):
    """Return (timestamp, context tokens) of the last assistant message (shared with other hooks)."""
    return last_entry(path)[:2]


def prune(now):
    """Delete markers and summaries older than MARKER_DAYS."""
    for name in os.listdir(STATE_DIR):
        path = os.path.join(STATE_DIR, name)
        try:
            if now - os.path.getmtime(path) > MARKER_DAYS * 86400:
                os.remove(path)
        except OSError:
            pass


def usd(n):
    return ("%.2f USD" % n).replace(".", ",")


def cost_text(model, ctx):
    """Cold resume vs warm cost at list prices of task-cost; '' when the model or table is unknown."""
    try:
        spec = importlib.util.spec_from_loader(
            "task_cost", importlib.machinery.SourceFileLoader("task_cost", TASK_COST))
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        cold = mod.request_usd(model, {"cache_creation_input_tokens": ctx})
        warm = mod.request_usd(model, {"cache_read_input_tokens": ctx})
    except Exception:  # never block on our own error
        return ""
    if cold is None or warm is None:
        return ""
    return "Wznowienie tutaj kosztuje ok. %s (zapis cache), przy ciepłym cache byłoby %s. " % (
        usd(cold), usd(warm))


def pieces(d):
    """Condensed text lines of one transcript entry."""
    msg = d.get("message") or {}
    content = msg.get("content")
    who = "USER" if d.get("type") == "user" else "ASSISTANT"
    if isinstance(content, str):
        return ["%s: %s" % (who, content)]
    out = []
    for b in content or []:
        kind = b.get("type")
        if kind == "text":
            out.append("%s: %s" % (who, b.get("text", "")))
        elif kind == "tool_use":
            out.append("TOOL %s: %s" % (b.get("name"), json.dumps(b.get("input"), ensure_ascii=False)[:PIECE]))
        elif kind == "tool_result":
            c = b.get("content")
            if isinstance(c, list):
                c = " ".join(x.get("text", "") for x in c if isinstance(x, dict))
            out.append("RESULT: %s" % str(c)[:PIECE])
    return out


def condense(path):
    """The newest part of the transcript as text, at most SUMMARY_CAP chars, oldest first."""
    with open(path, "rb") as f:
        f.seek(0, os.SEEK_END)
        f.seek(max(0, f.tell() - SUMMARY_TAIL))
        lines = f.read().decode("utf-8", "replace").splitlines()
    out, size, head = [], 0, ""
    for line in reversed(lines):
        try:
            d = json.loads(line)
        except ValueError:
            continue
        if d.get("type") not in ("user", "assistant") or d.get("isSidechain"):
            continue
        if not head and d.get("gitBranch"):
            head = "Branch: %s, cwd: %s\n" % (d.get("gitBranch"), d.get("cwd"))
        for p in reversed(pieces(d)):
            if size + len(p) + 1 > SUMMARY_CAP:
                return head + "\n".join(reversed(out))
            out.append(p)
            size += len(p) + 1
    return head + "\n".join(reversed(out))


def summarize(transcript):
    """Return (handoff prompt, None) or (None, reason)."""
    exe = shutil.which("claude")
    if not exe:
        return None, "brak polecenia claude"
    env = dict(os.environ, **{CHILD_ENV: "1"})
    try:
        text = condense(transcript)
        with tempfile.TemporaryDirectory() as tmp:  # no CLAUDE.md or project settings around
            p = subprocess.run(
                [exe, "-p", "--model", HAIKU, "--system-prompt", SYSTEM, "--tools", "",
                 "--setting-sources", "", "--strict-mcp-config", "--no-session-persistence",
                 "--output-format", "json"],
                input=text, cwd=tmp, env=env, capture_output=True, text=True,
                encoding="utf-8", timeout=SUMMARY_TIMEOUT)
    except subprocess.TimeoutExpired:
        return None, "Haiku nie odpowiedział w %d s" % SUMMARY_TIMEOUT
    except OSError as e:
        return None, "błąd uruchomienia claude: %s" % e
    try:
        r = json.loads(p.stdout)
    except ValueError:
        return None, "claude -p exit %d: %s" % (p.returncode, (p.stderr or p.stdout).strip()[:200])
    # A hit limit comes back as subtype success with api_error_status 429.
    if p.returncode or r.get("is_error") or r.get("api_error_status") or not (r.get("result") or "").strip():
        return None, "błąd API %s: %s" % (r.get("api_error_status") or "exit %d" % p.returncode,
                                          str(r.get("result"))[:200])
    return r["result"].strip(), None


def main():
    # Claude Code sets CLAUDE_JOB_DIR only in background sessions (`claude --bg`, handoff).
    if (os.environ.get("CACHE_GUARD") == "0" or os.environ.get(CHILD_ENV)
            or os.environ.get("CLAUDE_JOB_DIR")):
        return 0
    try:
        data = json.load(sys.stdin)
        # The hook input names no prompt source (Claude Code 2.1.358): the tag is the only sign.
        if str(data.get("prompt") or "").startswith("<task-notification>"):
            return 0
        ts, ctx, uuid, model = last_entry(data["transcript_path"])
    except (OSError, ValueError, KeyError):
        return 0  # never block on our own error
    if ts is None:
        return 0
    idle = (time.time() - ts) / 60
    if idle <= IDLE_MIN or ctx <= MIN_CONTEXT:
        return 0
    os.makedirs(STATE_DIR, exist_ok=True)
    prune(time.time())
    marker = os.path.join(STATE_DIR, "%s-%s" % (data.get("session_id", "x"), uuid))
    if os.path.exists(marker):
        return 0  # already handled this break: the owner chose to continue here
    open(marker, "w").close()
    head = "Strażnik cache (HOM-1606): przerwa %d min, kontekst %d tys. tokenów, cache wygasł. %s" % (
        idle, ctx // 1000, cost_text(model, ctx))
    summary = os.path.join(STATE_DIR, "handoff-%s.md" % uuid)
    if not os.path.exists(summary):  # A3: one summary per last model message
        text, why = summarize(data["transcript_path"])
        if why:
            print(json.dumps({"systemMessage": head + "Podsumowanie handoff nie powstało (%s), więc "
                              "wiadomość idzie do tej sesji." % why}))
            return 0
        with open(summary, "w", encoding="utf-8") as f:
            f.write(text + "\n")
    print(json.dumps({
        "decision": "block",
        "reason": head + "Podsumowanie handoff (Haiku): %s. Taniej: nowa sesja z tym plikiem jako "
                  "poleceniem (w CT 103: .ai/platform/engine/handoff/kod/handoff --model <opus|sonnet> --issue HOM-xx "
                  "\"$(cat %s)\"). Aby mimo to kontynuować tutaj, wyślij wiadomość jeszcze raz." % (
                      summary, summary),
    }))
    return 0


if __name__ == "__main__":
    sys.exit(main())
