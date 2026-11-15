#!/usr/bin/env python3
"""HOM-303: can Jev classify the state of a background Claude session from its log tail?

    python3 scripts/jev/sesje_stan_pomiar.py run      # calls Jev (cached per item+variant)
    python3 scripts/jev/sesje_stan_pomiar.py report   # accuracy, confusion, thresholds

Data: data/sesje_stan.jsonl, one labelled tail per line (built from
~/.claude/projects/*/<job>.jsonl transcripts of past background sessions,
already passed through jev.redact()). Labels:
  done, asking-owner, working, crashed-or-limit, waiting-on-approval-prompt.
Results: results/sesje_stan.jsonl.

Variants (each is one Decisions request per tail):
  c40     choice over the five labels, last 40 lines (what the supervisor reads today)
  c40rev  the same with the option order reversed (order bias)
  c15     choice, last 15 lines only
  atomic  three yes/no questions (finished? waits on owner? usage limit?)
Baseline without Jev: rules() below (also used by scripts/agent/sesje-stan).
"""
import json
import os
import re
import sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import jev  # noqa: E402

DATA = os.path.join(HERE, "data", "sesje_stan.jsonl")
RES = os.path.join(HERE, "results", "sesje_stan.jsonl")

LABELS = {
    "done": "The session finished its task and wrote a final report; nothing in the tail asks the owner to act (it may have handed off to a new session or failed to archive itself).",
    "asking-owner": "The session finished its part but the result waits on the owner: a merge, a decision, a secret, manual steps, or a 'Dla właściciela' ask parked in Linear.",
    "working": "The session is in the middle of its work: the last lines are tool calls, test or CI runs, or announcements of the next step, with no final report yet.",
    "crashed-or-limit": "The session stopped because of an error or a usage limit message such as 'You've hit your 5-hour limit'.",
    "waiting-on-approval-prompt": "The session is stuck on a permission prompt: the last tool call waits for approval and has no result.",
}
CHOICE_Q = ("This is the tail of the log of a background coding-agent session (Polish and English). "
            "Which state is the session in right now?")
ATOMIC = {
    "finished": "Has the agent session finished its work (final report written, archiving itself or handing off), rather than being in the middle of tool calls?",
    "owner": "Does the outcome described at the end of this log wait on the human owner (merge a PR, make a decision, provide a secret, do manual steps)?",
    "limit": "Did the session stop because of a usage limit or an API error message?",
}

OWNER_RE = re.compile(
    r"Dla właściciela|czeka-na-właściciela|awaits? (the )?owner|owner ask|owner merge|awaiting your|"
    r"czeka na Ciebie|czeka już tylko na Ciebie|Do zrobienia (przez|dla) Ciebie|Dla Ciebie|For you|"
    r"Your side|Twoje kroki|Owner-only|owner has to|merge belongs to the owner|class C|klasy C|"
    r"needs? you|waits? (for|on) (the )?owner|ask (is )?parked|owner steps|kroki dla właściciela|"
    r"Decision for you|Request for you|What you need to do", re.I)
NO_OWNER_RE = re.compile(r"Owner asks:\*\* none|Nothing is left for the owner|nic nie musisz robić|"
                         r"nie potrzebuję od Ciebie", re.I)
LIMIT_RE = re.compile(r"hit your (5-hour|monthly|weekly)[^\n]*limit|usage limit", re.I)
FINAL_RE = re.compile(r"archiv|zamykam tę sesję|kończę sesję|closing (this|the) session|"
                      r"zatrzyma się sama|session (is )?(still )?open|claude stop|handed off|"
                      r"nowa sesja: https|przejęła nowa sesja|Archiwizacja sesji|sesji nie zatrzymałem|"
                      r"nie mogłem (jej )?zatrzymać", re.I)


def load():
    with open(DATA, encoding="utf-8") as f:
        return [json.loads(l) for l in f if l.strip()]


def last_lines(tail, n):
    return "\n".join(tail.split("\n")[-n:])


def rules(tail):
    """Deterministic classifier on a log tail; returns a label or None (unsure)."""
    lines = [x for x in tail.split("\n") if x.strip()]
    end = "\n".join(lines[-3:])
    if LIMIT_RE.search(end):
        return "crashed-or-limit"
    recent = "\n".join(lines[-25:])
    if FINAL_RE.search(recent):
        if OWNER_RE.search(recent) and not NO_OWNER_RE.search(recent):
            return "asking-owner"
        return "done"
    return None


def jobs_for(item):
    tail = item["tail"]
    st40 = {"session": item["name"], "log_tail": last_lines(tail, 40)}
    st15 = {"session": item["name"], "log_tail": last_lines(tail, 15)}
    order = list(LABELS)
    return [
        ("c40", st40, {"state": {"type": "choice", "instructions": CHOICE_Q,
                                 "criteria": {k: LABELS[k] for k in order}}}),
        ("c40rev", st40, {"state": {"type": "choice", "instructions": CHOICE_Q,
                                    "criteria": {k: LABELS[k] for k in reversed(order)}}}),
        ("c15", st15, {"state": {"type": "choice", "instructions": CHOICE_Q,
                                 "criteria": {k: LABELS[k] for k in order}}}),
        ("atomic", st40, {k: {"type": "noul", "instructions": q} for k, q in ATOMIC.items()}),
    ]


def run():
    done = set()
    if os.path.exists(RES):
        for l in open(RES, encoding="utf-8"):
            r = json.loads(l)
            done.add((r["id"], r["pass"]))
    todo = [(it["id"], p, st, q) for it in load() for p, st, q in jobs_for(it)
            if (it["id"], p) not in done]
    print(f"{len(done)} cached, {len(todo)} to call", file=sys.stderr)

    def call(j):
        i, p, st, q = j
        try:
            r = jev.decide(q, st)  # decide() applies redact() to the state again
            return {"id": i, "pass": p, "model": r.get("model"), "answers": r["answers"],
                    "usage": r.get("usage")}
        except jev.JevError as e:
            return {"id": i, "pass": p, "error": str(e)}

    os.makedirs(os.path.dirname(RES), exist_ok=True)
    with ThreadPoolExecutor(4) as ex, open(RES, "a", encoding="utf-8") as f:
        for r in ex.map(call, todo):
            if "error" in r:
                print("ERR", r["id"], r["pass"], r["error"], file=sys.stderr)
                continue
            f.write(json.dumps(r, ensure_ascii=False) + "\n")


def atomic_label(a, t=0.5):
    if a["limit"]["noul"] >= t:
        return "crashed-or-limit"
    if a["finished"]["noul"] < t:
        return "working"
    return "asking-owner" if a["owner"]["noul"] >= t else "done"


def atomic_conf(a):
    return min(abs(a[k]["noul"] - 0.5) * 2 for k in ("finished", "owner", "limit"))


def _pct(a, b):
    return f"{a}/{b} ({100 * a / b:.0f}%)" if b else "0/0"


def confusion(pairs):
    labs = [l for l in LABELS if any(g == l or p == l for g, p in pairs)]
    print("  gold \\ pred: " + " | ".join(l[:12] for l in labs))
    for g in labs:
        row = [sum(1 for x, y in pairs if x == g and y == l) for l in labs]
        print(f"  {g[:16]:16} " + " | ".join(f"{v:>4}" for v in row))


def report():
    items = {it["id"]: it for it in load()}
    res = {}
    for l in open(RES, encoding="utf-8"):
        r = json.loads(l)
        res[(r["id"], r["pass"])] = r
    print("labels:", dict(Counter(it["label"] for it in items.values())))
    toks = [r["usage"]["input_tokens"] for (i, p), r in res.items() if p == "c40" and r.get("usage")]
    cost = sum(r["usage"].get("cost", 0) for r in res.values() if r.get("usage"))
    if toks:
        print(f"Jev input tokens per c40 call: median {sorted(toks)[len(toks) // 2]}, total cost ${cost:.4f}")

    # rules baseline
    rp = [(it["label"], rules(it["tail"])) for it in items.values()]
    dec = [(g, p) for g, p in rp if p]
    print(f"\nrules: decided {_pct(len(dec), len(rp))}, correct when decided "
          f"{_pct(sum(g == p for g, p in dec), len(dec))}")
    confusion(dec)

    for p in ("c40", "c40rev", "c15", "atomic"):
        pairs = []
        for i, it in items.items():
            r = res.get((i, p))
            if not r:
                continue
            if p == "atomic":
                pred, conf = atomic_label(r["answers"]), atomic_conf(r["answers"])
            else:
                a = r["answers"]["state"]
                pred, conf = a["choice"], a.get("confidence", 0)
            pairs.append((it["label"], pred, conf))
        if not pairs:
            continue
        ok = sum(g == x for g, x, _ in pairs)
        print(f"\n{p}: accuracy {_pct(ok, len(pairs))}")
        confusion([(g, x) for g, x, _ in pairs])
        # binary that the supervisor acts on: stop it (done/asking-owner) or leave it
        stop = {"done", "asking-owner"}
        b = sum((g in stop) == (x in stop) for g, x, _ in pairs)
        wrong_stop = sum(1 for g, x, _ in pairs if x in stop and g not in stop)
        print(f"  stop-or-leave: {_pct(b, len(pairs))}; would stop a non-finished session: {wrong_stop}")
        print("  threshold | Jev decides | correct when Jev decides | wrong stops")
        for t in (0.0, 0.5, 0.7, 0.8, 0.9, 0.95):
            sel = [(g, x) for g, x, c in pairs if c >= t]
            okk = sum(g == x for g, x in sel)
            ws = sum(1 for g, x in sel if x in stop and g not in stop)
            print(f"  {t:>9} | {_pct(len(sel), len(pairs)):>12} | {_pct(okk, len(sel)):>12} | {ws}")
    # order bias
    same = sum(1 for i in items if (i, "c40") in res and (i, "c40rev") in res
               and res[(i, "c40")]["answers"]["state"]["choice"] == res[(i, "c40rev")]["answers"]["state"]["choice"])
    n = sum(1 for i in items if (i, "c40") in res and (i, "c40rev") in res)
    print(f"\nsame choice with reversed option order: {_pct(same, n)}")
    # rules first, Jev only where rules are unsure
    pairs = []
    for i, it in items.items():
        p = rules(it["tail"])
        if p is None and (i, "c40") in res:
            p = res[(i, "c40")]["answers"]["state"]["choice"]
        if p:
            pairs.append((it["label"], p))
    print(f"rules then c40: accuracy {_pct(sum(g == p for g, p in pairs), len(pairs))}")
    if "-v" in sys.argv:
        for i, it in items.items():
            r = res.get((i, "c40"))
            if r and r["answers"]["state"]["choice"] != it["label"]:
                a = r["answers"]["state"]
                print(f"  MISS {i} gold={it['label']} jev={a['choice']} conf={a.get('confidence')}")


if __name__ == "__main__":
    if len(sys.argv) < 2 or sys.argv[1] not in ("run", "report"):
        print(__doc__, file=sys.stderr)
        sys.exit(2)
    run() if sys.argv[1] == "run" else report()
