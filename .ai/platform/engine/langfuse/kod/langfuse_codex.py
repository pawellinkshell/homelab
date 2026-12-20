"""Codex rollout lines (~/.codex/sessions) into observations of `langfuse-import --codex` (HOM-1435).
A parser only: keys, state and sending stay in the importer, which also describes the usage.
  - one span per owner prompt, one generation per `token_usage_record` (model, tokens), one tool
    span per `function_call` / `custom_tool_call` with its `*_output`;
  - Codex stores no cost: metadata `koszt: nieznany`, none is sent (Langfuse still estimates one from
    the tokens when it has a price for the model);
  - only turns with a native (UUID) id are sent: the rest Codex imported from Claude, in Langfuse already.
shortcut: archived sessions (*.jsonl.zst) are not read; add them if sessions get archived within 10 min.
"""
import datetime as dt
import glob
import json
import os
import re
from pathlib import Path

SESSIONS = os.environ.get("CODEX_SESSIONS", str(Path.home() / ".codex/sessions"))
UNKNOWN_COST = {"koszt": "nieznany"}
# Codex's own turns have a UUID id; imports use `external-import-*` or `rollout-N` (HOM-1495)
NATIVE_TURN = re.compile(r"[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}")


def joined(content):
    """Text of Codex content blocks (input_text, output_text, text) or a plain string."""
    if isinstance(content, list):
        return "\n".join(x.get("text", "") for x in content if isinstance(x, dict))
    return content if isinstance(content, str) else ""


class Codex:
    """Rollout lines of one file -> observations in the importer's Builder. `s` is the file's
    context kept between runs (session, model, reply not yet closed by its usage record)."""

    def __init__(self, li, builder, s):
        self.li, self.b, self.s = li, builder, s

    def trace(self):
        t = self.b.trace({"sessionId": self.s["sid"], "cwd": self.s.get("cwd"), "gitBranch": self.s.get("branch")})
        t["tags"].add("codex")
        t["metadata"].update(UNKNOWN_COST)
        return t

    def reply(self):
        return self.s.setdefault("reply", {"text": [], "tools": [], "calls": []})

    def close(self, ts, oid=None, model=None, usage=None):
        """Emit the buffered reply as one generation (without usage when Codex wrote none)."""
        r = self.s.pop("reply", None)
        if not r or not (usage or r["text"] or r["tools"]):
            return
        t = self.trace()
        oid = oid or f"{self.s['sid']}:{r.get('start', ts)}"
        g = {"id": oid, "sid": self.s["sid"], "type": "generation", "name": "odpowiedź modelu",
             "start": r.get("start", ts), "end": ts, "model": model or self.s.get("model") or "?",
             "metadata": dict(UNKNOWN_COST), "_text": r["text"], "_tools": r["tools"]}
        if usage:
            cached = int(usage.get("cached_input_tokens") or 0)
            written = int(usage.get("cache_write_input_tokens") or 0)
            # OpenAI counts cached tokens inside input_tokens and reasoning inside output_tokens
            g["usage"] = {"input": max(int(usage.get("input_tokens") or 0) - cached - written, 0),
                          "output": int(usage.get("output_tokens") or 0),
                          "cache_read_input_tokens": cached, "cache_creation_input_tokens": written}
        self.b.gens[oid] = g
        for cid in r["calls"]:
            if cid in self.b.pending:
                self.b.pending[cid]["parent"] = oid
        if r["text"]:
            t["output"] = self.li.short("\n".join(r["text"]))

    def line(self, e):
        kind, p, ts = e.get("type"), e.get("payload") or {}, e.get("timestamp")
        pt = p.get("type")
        if kind == "session_meta" and not self.s.get("sid"):   # forks repeat it: the first one counts
            self.s.update(sid=p.get("session_id") or p.get("id"), cwd=p.get("cwd"),
                          branch=(p.get("git") or {}).get("branch"))
        if pt == "task_started":
            self.s["imported"] = not NATIVE_TURN.fullmatch(str(p.get("turn_id")))
        if not self.s.get("sid") or not ts or self.s.get("imported"):
            return
        if kind == "turn_context":
            self.s["model"] = p.get("model")
        elif kind == "token_usage_record":
            self.close(ts, p.get("response_id"), p.get("model"), p.get("usage") or {})
        elif pt in ("task_complete", "turn_aborted", "task_started"):
            self.close(ts)
        elif kind == "event_msg" and pt == "item_completed" and (p.get("item") or {}).get("type") == "UserMessage":
            self.prompt(ts, joined(p["item"].get("content")))
        elif kind == "response_item" and pt == "message" and p.get("role") == "assistant":
            text = joined(p.get("content"))
            if text.strip():
                self.reply().setdefault("start", ts)
                self.reply()["text"].append(text)
        elif kind == "response_item" and pt in ("function_call", "custom_tool_call") and p.get("call_id"):
            cid, name = p["call_id"], p.get("name") or "narzędzie"
            r = self.reply()
            r.setdefault("start", ts)
            r["tools"].append(name)
            r["calls"].append(cid)
            self.trace()
            self.b.pending[cid] = {"id": cid, "sid": self.s["sid"], "type": "tool", "name": name, "start": ts,
                                   "input": self.li.short(p.get("arguments", p.get("input")))}
        elif kind == "response_item" and pt in ("function_call_output", "custom_tool_call_output"):
            o = self.b.pending.pop(p.get("call_id"), None)
            if o:
                self.trace()
                o.update(end=ts, output=self.li.short(joined(p.get("output"))))
                self.b.obs.append(o)

    def prompt(self, ts, text):
        if not text.strip():
            return
        t = self.trace()
        self.b.obs.append({"id": f"{self.s['sid']}:{ts}", "sid": self.s["sid"], "type": "span",
                           "name": "polecenie", "start": ts, "end": ts, "input": self.li.short(text)})
        if not self.s.get("named"):
            self.s["named"] = True
            t["input"] = self.li.short(text)
            t["name"] = self.li.short("codex · " + text.strip().splitlines()[0], 80)


def build(li, state, days):
    """New lines of all session files -> (builder, new state, files read). `li` is the importer
    module; `state` is not changed."""
    cutoff = dt.datetime.now().timestamp() - days * 86400
    b = li.Builder({}, lambda model, u: None, state.get("_pending"), source=li.SOURCE)
    new_state = json.loads(json.dumps(state))
    files = 0
    for path in glob.glob(os.path.join(SESSIONS, "**", "*.jsonl"), recursive=True):
        size = os.path.getsize(path)
        s = new_state.get(path) or {"off": 0}
        if s["off"] > size:          # file replaced or truncated: read it again from the start
            s = {"off": 0}
        if s["off"] == size or (path not in state and os.path.getmtime(path) < cutoff):
            continue
        lines, s["off"] = li.read_new(path, s["off"])
        c = Codex(li, b, s)
        for raw in lines:
            try:
                c.line(json.loads(raw))
            except (ValueError, AttributeError, TypeError, KeyError):
                continue
        new_state[path] = s
        files += 1
    return b, new_state, files
