#!/usr/bin/env python3
"""HOM-302: does Jev spot release notes that need manual work before an update?

    python3 .ai/platform/engine/jev/kod/renovate_notes.py run      # fetch notes (gh), ask Jev, cache answers
    python3 .ai/platform/engine/jev/kod/renovate_notes.py report   # thresholds table for every variant

Set: data/renovate_notes.jsonl, hand labels `manual` (1 = the notes tell the
person upgrading to migrate data, change configuration or adapt to a changed
data/API format; 0 = fixes, automatic migrations, opt-in features). Items with
`pr` come from our own Renovate PRs (body as Renovate wrote it), items with
`repo`/`tag` are upstream GitHub releases of images we run.
Notes are cached in ~/.cache/homelab-jev/renovate/ (not in git: long public text).
Answers go to results/renovate_notes.jsonl, keyed (id, pass).
"""
import json
import os
import re
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import jev  # noqa: E402

# Question, chunking and threshold the renowacja step uses (.ai/platform/services/smoke/kod/notatki.py).
sys.path.insert(0, os.path.join(HERE, "..", "..", "..", "services", "smoke", "kod"))
from notatki import PYTANIE, CHUNK, split_pr_body, chunks, state  # noqa: E402

DATA = os.path.join(HERE, "data", "renovate_notes.jsonl")
RES = os.path.join(HERE, "results", "renovate_notes.jsonl")
CACHE = os.path.expanduser("~/.cache/homelab-jev/renovate")
GH = os.environ.get("GH", os.path.expanduser("~/.local/bin/gh"))
REPO = "pawellinkshell/homelab"

FULL_MAX = 24000  # the single-request variant sends at most this much

Q_PLAIN = PYTANIE
Q_STRICT = (Q_PLAIN + " Answer no when the software handles the change by itself (automatic "
            "database migrations), when a new feature or option is optional, when an item only "
            "says the project adapted to another product's breaking change, or for plain bug "
            "and security fixes. A jump to a new major version counts as yes even without notes.")
QUESTIONS = {"plain": Q_PLAIN, "strict": Q_STRICT}
KEYWORDS = re.compile(r"(?i)breaking|upgrade notes|upgrading|migration guide|action required"
                      r"|must (now )?(set|change|update|migrate)|no longer supported")


def load():
    with open(DATA, encoding="utf-8") as f:
        return [json.loads(l) for l in f if l.strip()]


def _gh(args):
    return subprocess.run([GH] + args, check=True, capture_output=True, text=True).stdout


def notes_for(item):
    """Return {'header': ..., 'notes': ...} for one set item (cached)."""
    os.makedirs(CACHE, exist_ok=True)
    path = os.path.join(CACHE, item["id"] + ".json")
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    if "pr" in item:
        body = json.loads(_gh(["pr", "view", str(item["pr"]), "-R", REPO, "--json", "body"]))["body"]
        header, notes = split_pr_body(body)
    else:
        rel = json.loads(_gh(["api", f"repos/{item['repo']}/releases/tags/{item['tag']}"]))
        header = f"Package {item['repo']}: update to {item['tag']}."
        notes = rel.get("body") or ""
    out = {"header": header, "notes": notes}
    with open(path, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False)
    return out


def jobs_for(item, n):
    jobs = []
    full = n["notes"][:FULL_MAX] or "(no release notes)"
    for qk, q in QUESTIONS.items():
        jobs.append({"id": item["id"], "pass": f"{qk}-full",
                     "state": state(n["header"], full),
                     "questions": {"manual": {"type": "noul", "instructions": q}}})
        for k, c in enumerate(chunks(n["notes"])):
            jobs.append({"id": item["id"], "pass": f"{qk}-chunk{k}",
                         "state": state(n["header"], c),
                         "questions": {"manual": {"type": "noul", "instructions": q}}})
    return jobs


def _cached():
    out = {}
    if os.path.exists(RES):
        for l in open(RES, encoding="utf-8"):
            r = json.loads(l)
            out[(r["id"], r["pass"])] = r
    return out


def run():
    items = load()
    done = _cached()
    jobs = []
    for it in items:
        jobs += [j for j in jobs_for(it, notes_for(it)) if (j["id"], j["pass"]) not in done]
    print(f"{len(done)} cached, {len(jobs)} to call", file=sys.stderr)

    def call(j):
        try:
            r = jev.decide(j["questions"], j["state"], timeout=60)
            return {"id": j["id"], "pass": j["pass"], "model": r.get("model"),
                    "noul": r["answers"]["manual"]["noul"], "usage": r.get("usage")}
        except jev.JevError as e:
            return {"id": j["id"], "pass": j["pass"], "error": str(e)}

    os.makedirs(os.path.dirname(RES), exist_ok=True)
    errors = 0
    with ThreadPoolExecutor(4) as ex, open(RES, "a", encoding="utf-8") as f:
        for r in ex.map(call, jobs):
            if "error" in r:
                errors += 1
                print("ERR", r["id"], r["pass"], r["error"][:200], file=sys.stderr)
                continue
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    return 1 if errors else 0


def scores(items, res):
    """id -> {variant: score}; chunk variants take the max over chunks."""
    out = {}
    for it in items:
        s = {}
        for qk in QUESTIONS:
            f = res.get((it["id"], f"{qk}-full"))
            if f:
                s[f"{qk}-full"] = f["noul"]
            cs = [r["noul"] for (i, p), r in res.items() if i == it["id"] and p.startswith(f"{qk}-chunk")]
            if cs:
                s[f"{qk}-chunks"] = max(cs)
        n = notes_for(it)
        s["keywords"] = 1.0 if KEYWORDS.search(n["notes"]) else 0.0
        out[it["id"]] = s
    return out


def report():
    items = load()
    res = _cached()
    sc = scores(items, res)
    pos = [i for i in items if i["manual"]]
    neg = [i for i in items if not i["manual"]]
    variants = ["plain-full", "plain-chunks", "strict-full", "strict-chunks", "keywords"]
    usage = [r.get("usage") or {} for r in res.values()]
    cost = sum(u.get("cost") or 0 for u in usage)
    tokens = sum(u.get("input_tokens") or 0 for u in usage)
    print(f"Set: {len(items)} items, {len(pos)} need manual work, {len(neg)} do not. "
          f"Jev requests {len(res)}, input tokens {tokens}, cost ${cost:.4f}\n")
    print("| Variant | Threshold | Missed (of %d) | False holds (of %d) |" % (len(pos), len(neg)))
    print("| -- | -- | -- | -- |")
    for v in variants:
        ths = (0.5,) if v == "keywords" else (0.1, 0.2, 0.3, 0.5, 0.7)
        for th in ths:
            have = [i for i in items if v in sc[i["id"]]]
            if len(have) < len(items):
                print(f"| {v} | – | missing {len(items) - len(have)} items | |")
                break
            miss = [i["id"] for i in pos if sc[i["id"]][v] < th]
            fp = [i["id"] for i in neg if sc[i["id"]][v] >= th]
            print(f"| {v} | {th} | {len(miss)} | {len(fp)} |")
    print("\nPer item (strict-chunks, plain-chunks, keywords):")
    for it in items:
        s = sc[it["id"]]
        print(f"  {it['manual']} {it['id']:22} strict {s.get('strict-chunks', -1):.2f} "
              f"plain {s.get('plain-chunks', -1):.2f} kw {s['keywords']:.0f}"
              f"{'  [automerge scope]' if it.get('automerge_scope') else ''}")
    scope = [i for i in items if i.get("automerge_scope")]
    print(f"\nOwn PRs inside today's automerge scope: {len(scope)}, "
          f"needing manual work: {sum(i['manual'] for i in scope)}")


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "run":
        sys.exit(run())
    if cmd == "report":
        report()
        sys.exit(0)
    print(__doc__, file=sys.stderr)
    sys.exit(2)
