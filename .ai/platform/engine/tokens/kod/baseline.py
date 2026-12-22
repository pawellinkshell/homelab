#!/usr/bin/env python3
"""Token baseline of agent workflows (HOM-694): usage numbers per run, CSV/JSON + summary.

Reads only files that already exist, never starts a run and never calls an API:
  --runs DIR        Orca run registry (`~/.local/state/homelab/orca-runs/*.json`, CT 104):
                    workflow, status, end, cost, repeated agent steps (retries).
  --results ROOT    roots searched for Orca agent step files `**/orca/<run>-<node>.result`
                    (claude -p stream-json): input, cache read/write, output, thinking,
                    tool calls, turns and model of each step. Repeatable.
  --transcripts DIR Claude Code transcripts (`~/.claude/projects`, CT 103): one row per session,
                    workflow = session class (handoff, supervisor, owner, orca-worker, other).

Writes no prompt or answer text: only ids, workflow names, models, statuses and numbers.
Output is deterministic for the same input (sorted rows, no clock): `--csv`, `--json`,
summary table on stdout (median and p90, nearest rank, per workflow and model).
USD in transcript rows is an estimate at API list prices; Orca rows carry the cost the
CLI reported (`total_cost_usd`). A row with any cost missing has cost_usd empty (null in JSON),
never 0; the summary takes USD from the other rows and counts it in cost_unknown.
"""
import argparse
import collections
import csv
import glob
import importlib.machinery
import importlib.util
import json
import math
import os
import re
import sys

# Prices and the split into billed requests come from task-cost (pricing.yaml, HOM-2009).
loader = importlib.machinery.SourceFileLoader(
    "task_cost", os.path.join(os.path.dirname(os.path.realpath(__file__)), "task-cost"))
tc = importlib.util.module_from_spec(importlib.util.spec_from_loader("task_cost", loader))
loader.exec_module(tc)
FIELDS = ("source", "run_id", "workflow", "model", "models", "status", "end", "success",
          "started", "agent_steps", "steps_with_usage", "retries", "turns", "requests",
          "tool_calls", "input", "cache_read", "cache_write", "output", "thinking",
          "cost_usd")
NUMS = ("retries", "turns", "requests", "tool_calls", "input", "cache_read", "cache_write",
        "output", "thinking", "cost_usd")
RESULT_RE = re.compile(r"([0-9a-f]{12})-([\w.-]+)\.result$")
WT_RE = re.compile(r"/worktrees/([a-z][a-z-]*?)-[0-9a-f]{6}/orca/")


def short_model(name):
    for fam in ("opus", "sonnet", "haiku", "fable"):
        if fam in (name or ""):
            return fam
    return name or "?"


def model_label(costs):
    """`opus` for one model, `opus+sonnet` (by cost, then name) for several, `?` for none."""
    names = sorted(costs, key=lambda m: (-(costs[m] or 0), m))
    return "+".join(dict.fromkeys(short_model(m) for m in names)) or "?"


def number(value):
    """A reported cost as float; None (unknown) when it is missing or not a number."""
    return float(value) if isinstance(value, (int, float)) and not isinstance(value, bool) else None


def add(total, cost):
    """Sum that stays None (unknown) once any part is unknown."""
    return None if total is None or cost is None else total + cost


def rounded(cost):
    return None if cost is None else round(cost, 6)


def models_text(costs):
    return ";".join("%s:%s" % (m, "unknown" if costs[m] is None else "%.4f" % costs[m])
                    for m in sorted(costs))


def read_jsonl(path):
    with open(path, errors="replace") as f:
        for line in f:
            try:
                d = json.loads(line)
            except ValueError:
                continue
            if isinstance(d, dict):
                yield d


def step_usage(path):
    """Usage of one claude -p stream-json step file; None when it has no result event."""
    tools, msgs, result = set(), set(), None
    for d in read_jsonl(path):
        if d.get("type") == "assistant":
            m = d.get("message") or {}
            msgs.add(m.get("id"))
            for c in m.get("content") or []:
                if isinstance(c, dict) and c.get("type") == "tool_use":
                    tools.add(c.get("id"))
        elif d.get("type") == "result":
            result = d
    if result is None:
        return None
    u = result.get("usage") or {}
    mu = result.get("modelUsage") or {}
    thinking = (u.get("output_tokens_details") or {}).get("thinking_tokens")
    if thinking is None:
        thinking = sum(int(v.get("thinkingTokens") or 0) for v in mu.values())
    return {
        "models": {k: number(v.get("costUSD")) for k, v in mu.items()},
        "input": int(u.get("input_tokens") or 0),
        "cache_read": int(u.get("cache_read_input_tokens") or 0),
        "cache_write": int(u.get("cache_creation_input_tokens") or 0),
        "output": int(u.get("output_tokens") or 0),
        "thinking": int(thinking or 0),
        "turns": int(result.get("num_turns") or 0),
        "requests": len(msgs - {None}),
        "tool_calls": len(tools - {None}),
        "cost_usd": number(result.get("total_cost_usd")),
        "is_error": bool(result.get("is_error")),
    }


def index_results(roots):
    """{run_id: {node: path}} of every step file under the roots; first path wins (sorted)."""
    out = collections.defaultdict(dict)
    for root in roots:
        for p in sorted(glob.glob(os.path.join(root, "**", "orca", "*.result"), recursive=True)):
            m = RESULT_RE.search(os.path.basename(p))
            if m:
                out[m.group(1)].setdefault(m.group(2), p)
    return out


def empty(source, run_id, workflow):
    r = dict.fromkeys(FIELDS, "")
    r.update(source=source, run_id=run_id, workflow=workflow, agent_steps=0, steps_with_usage=0)
    for k in NUMS:
        r[k] = 0
    r["cost_usd"] = 0.0
    return r


def add_steps(row, steps, costs):
    for s in steps:
        if s is None:
            continue
        row["steps_with_usage"] += 1
        for k in ("input", "cache_read", "cache_write", "output", "thinking", "turns",
                  "requests", "tool_calls"):
            row[k] += s[k]
        for m, c in s["models"].items():
            costs[m] = add(costs.get(m, 0.0), c)


def orca_rows(runs_dir, results):
    rows, seen = [], set()
    for path in sorted(glob.glob(os.path.join(runs_dir, "*.json"))):
        try:
            with open(path) as f:
                run = json.load(f)
        except (OSError, ValueError):
            continue
        rid = run.get("id") or os.path.basename(path)[:-5]
        seen.add(rid)
        row = empty("orca", rid, run.get("workflow") or "?")
        agent = [s for s in run.get("steps") or [] if s.get("type") == "agent"]
        per_node = collections.Counter(s.get("id") for s in agent)
        row.update(status=run.get("status") or "", end=run.get("end") or "",
                   started=run.get("createdAt") or "", agent_steps=len(agent),
                   cost_usd=None if run.get("stepsWithoutCost") else rounded(number(run.get("costUsd"))),
                   retries=sum(n - 1 for n in per_node.values()))
        row["success"] = int(row["status"] == "done")
        costs = {}
        # A repeated node overwrites its step file: only its last execution has detail.
        add_steps(row, [step_usage(results[rid][n]) for n in sorted(per_node)
                        if n in results.get(rid, {})], costs)
        for s in agent:  # models of steps without a file (codex, or file gone)
            o = s.get("outputs") or {}
            if o.get("model") and not any(short_model(o["model"]) == short_model(m) for m in costs):
                costs[o["model"]] = number(o.get("costUsd"))
        row["models"] = models_text(costs)
        row["model"] = model_label(costs)
        rows.append(row)
    for rid in sorted(set(results) - seen):  # step files of runs no longer in the registry
        nodes = results[rid]
        first = nodes[sorted(nodes)[0]]
        m = WT_RE.search(first)
        row = empty("orca-file", rid, m.group(1) if m else "?")
        steps = [step_usage(nodes[n]) for n in sorted(nodes)]
        costs = {}
        add_steps(row, steps, costs)
        cost = 0.0
        for s in steps:  # a file without a result event has no known cost
            cost = add(cost, s and s["cost_usd"])
        row.update(agent_steps=len(nodes), cost_usd=rounded(cost),
                   status="unknown", end="",
                   success=int(all(s and not s["is_error"] for s in steps)))
        row["models"] = models_text(costs)
        row["model"] = model_label(costs)
        rows.append(row)
    return rows


def session_class(text):
    if text.startswith("Session HOM-"):
        return "handoff"
    if "homelab-ea" in text[:300] or text.startswith("/loop"):
        return "supervisor"
    if "You are working inside Orca" in text[:400]:
        return "orca-worker"
    return "owner"


def transcript_rows(root):
    rows = []
    for path in sorted(glob.glob(os.path.join(root, "*", "*.jsonl"))):
        sid = os.path.basename(path)[:-6]
        cls, seen, tools, costs = None, set(), set(), {}
        row = empty("transcript", sid, "other")
        for d in read_jsonl(path):
            if d.get("isSidechain"):
                continue
            if d.get("type") == "user" and cls is None and not d.get("isMeta"):
                c = (d.get("message") or {}).get("content")
                if isinstance(c, list):
                    c = " ".join(x.get("text", "") for x in c if isinstance(x, dict))
                c = (c or "").strip() if isinstance(c, str) else ""
                if c and not c.startswith("<"):
                    cls = session_class(c)  # only the class is kept, never the text
            if d.get("type") != "assistant":
                continue
            m = d.get("message") or {}
            for c in m.get("content") or []:
                if isinstance(c, dict) and c.get("type") == "tool_use":
                    tools.add(c.get("id"))
            u, model = m.get("usage"), m.get("model") or "?"
            key = (m.get("id"), d.get("requestId"))
            if not isinstance(u, dict) or key in seen or model == "<synthetic>":
                continue
            seen.add(key)
            row["started"] = row["started"] or d.get("timestamp") or ""
            row["requests"] += 1
            for name, r in tc.requests_of(model, u):
                row["input"] += int(r.get("input_tokens") or 0)
                row["cache_read"] += int(r.get("cache_read_input_tokens") or 0)
                row["cache_write"] += int(r.get("cache_creation_input_tokens") or 0)
                row["output"] += int(r.get("output_tokens") or 0)
                costs[name] = add(costs.get(name, 0.0), tc.request_usd(name, r, d.get("timestamp")))
            row["thinking"] += int((u.get("output_tokens_details") or {}).get("thinking_tokens") or 0)
        if not row["requests"]:
            continue
        row.update(workflow=cls or "other", status="unknown", success="",
                   tool_calls=len(tools - {None}), turns=row["requests"],
                   cost_usd=None if None in costs.values() else rounded(sum(costs.values())),
                   models=models_text(costs),
                   model=model_label(costs))
        rows.append(row)
    return rows



def pct(values, q):
    """Nearest-rank percentile: the smallest value with at least q% of values at or below it."""
    v = sorted(values)
    return v[max(0, math.ceil(q / 100 * len(v)) - 1)] if v else 0


def median(values):
    v = sorted(values)
    n = len(v)
    if not n:
        return 0
    return v[n // 2] if n % 2 else (v[n // 2 - 1] + v[n // 2]) / 2


def summarize(rows, include_probes=False):
    groups = collections.defaultdict(list)
    for r in rows:
        if r["cost_usd"] is not None and r["cost_usd"] <= 0 and not r["requests"]:
            continue  # no agent work: cancelled before a step, codex only, gate probes
        if not include_probes and r["workflow"].startswith("proba"):
            continue
        groups[(r["source"].split("-")[0], r["workflow"], r["model"])].append(r)
    out = []
    for (src, wf, model), rs in sorted(groups.items()):
        known = [r["success"] for r in rs if r["success"] != ""]
        g = {"source": src, "workflow": wf, "model": model, "n": len(rs),
             "success_rate": round(sum(known) / len(known), 3) if known else None,
             "retries_total": sum(r["retries"] for r in rs),
             "cost_unknown": sum(r["cost_usd"] is None for r in rs)}
        for k in NUMS:
            vals = [r[k] for r in rs if r[k] is not None]
            if not vals:  # only cost_usd can be unknown
                g[k] = {"median": None, "p90": None, "total": None}
                continue
            g[k] = {"median": round(median(vals), 4), "p90": round(pct(vals, 90), 4),
                    "total": round(sum(vals), 4)}
        out.append(g)
    return out


def fmt_k(x):
    return "%.0fk" % (x / 1000) if x >= 1000 else "%g" % x


def table(summary):
    head = ("| source | workflow | model | n | ok | USD med / p90 | input+cache read med | "
            "cache write med | output med (thinking) | tool calls med | retries |")
    lines = [head, "|" + "---|" * 11]
    for g in summary:
        ok = "–" if g["success_rate"] is None else "%d%%" % round(100 * g["success_rate"])
        usd = "unknown" if g["cost_usd"]["median"] is None else "%.2f / %.2f" % (
            g["cost_usd"]["median"], g["cost_usd"]["p90"])
        if g["cost_unknown"]:
            usd += " (%d of %d without cost)" % (g["cost_unknown"], g["n"])
        lines.append("| %s | %s | %s | %d | %s | %s | %s | %s | %s (%s) | %g | %d |" % (
            g["source"], g["workflow"], g["model"], g["n"], ok,
            usd,
            fmt_k(g["input"]["median"] + g["cache_read"]["median"]),
            fmt_k(g["cache_write"]["median"]), fmt_k(g["output"]["median"]),
            fmt_k(g["thinking"]["median"]), g["tool_calls"]["median"], g["retries_total"]))
    return "\n".join(lines)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--runs", help="Orca run registry dir")
    ap.add_argument("--results", action="append", default=[], help="root with **/orca/*.result")
    ap.add_argument("--transcripts", help="Claude Code projects dir (JSONL transcripts)")
    ap.add_argument("--csv", help="write per-run rows here")
    ap.add_argument("--json", help="write rows + summary here")
    ap.add_argument("--with-probes", action="store_true", help="keep proba* workflows in the summary")
    a = ap.parse_args(argv)
    if not (a.runs or a.results or a.transcripts):
        ap.error("give at least one source: --runs, --results or --transcripts")
    rows = []
    if a.runs or a.results:
        rows += orca_rows(a.runs or "/nonexistent", index_results(a.results))
    if a.transcripts:
        rows += transcript_rows(a.transcripts)
    rows.sort(key=lambda r: (r["source"], r["workflow"], r["started"], r["run_id"]))
    summary = summarize(rows, a.with_probes)
    if a.csv:
        with open(a.csv, "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=FIELDS, lineterminator="\n")
            w.writeheader()
            w.writerows(rows)
    if a.json:
        with open(a.json, "w") as f:
            json.dump({"fields": FIELDS, "rows": rows, "summary": summary}, f, indent=1,
                      sort_keys=True, ensure_ascii=False)
            f.write("\n")
    print(table(summary))
    return 0


if __name__ == "__main__":
    sys.exit(main())
