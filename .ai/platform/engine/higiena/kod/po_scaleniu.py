#!/usr/bin/env python3
"""po_scaleniu: post-merge audit, detection only, no model (HOM-799, owner 2026-12-01).

Finds three kinds of findings and reports each new one as one Linear issue:
  (a) bez-recenzji     a merged PR whose merged head SHA has no pr-review PASS: no
                       `orca-pr-review` comment marker with verdict=pass for that
                       SHA from a trusted publisher (the repo owner, env AUDYT_RECENZENCI), and no
                       passing `pr-review` run for that PR and SHA in the Orca registry, recorded
                       at or before mergedAt (PRs by the Renovate App are exempt: no pr-review;
                       so is a SHA automerge merged as docs-only: ledger `PR_MERGED` with
                       `review_run: docs-only`, HOM-866)
  (b) niewdrozony      a PR merged more than 24 h ago that still has the label `do-wdrożenia`;
                       one issue per waiting stack with its PRs, none for a PR that an open deploy
                       task of that stack names (HOM-2272) or that is older than the oldest change
                       the stack still waits for (HOM-2308)
  (c) sprzeczna-etykieta  a `recenzja:pass|fail` label that disagrees with the latest review
                       verdict for the PR head (registry, else trusted marker; e.g. `recenzja:pass` after a later FAIL), or such a
                       label on a merged PR whose head has no review marker at all

Reads only: GitHub (`gh pr list`, `gh pr view` and one fixed GraphQL query, never a write call), the Orca run registry
(`rejestr.runs()`, never start/archive), the factory event ledger (REVIEW_PASS/FAIL and
PR_MERGED lines) and the open deploy tasks in Linear and `pve-op drift json`. A queued finding is rechecked before its issue is created. Writes only to Linear (`linear create --key`, one issue
per finding key, so a later run never duplicates it) and once per ISO week one summary comment
(`linear comment --key`, on the issue keyed SUMMARY_KEY, created if missing), plus its own state file. Fixing a finding is a separate task.

Usage:
    .ai/platform/engine/higiena/kod/po_scaleniu.py skanuj [--json]      # print findings, write nothing
    .ai/platform/engine/higiena/kod/po_scaleniu.py cykl [--proba]       # report new findings + weekly summary
Options: --dni N (merged PRs of the last N days for (a)/(c), default 14), --max-nowych N
(new issues per run, default 10; the rest waits for the next run).
Exit codes: 0 done (findings or not), 1 a Linear write failed or Linear or `pve-op` is unreadable, 2 bad usage, 3 GitHub unreadable.
"""
import argparse
import datetime as dt
import json
import os
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[4]  # .ai/platform/engine/higiena/kod
sys.path.insert(0, str(ROOT / ".ai/platform/engine/orca/kod"))
import rejestr  # noqa: E402  read-only use: runs()

GH = os.environ.get("AUDYT_GH") or os.environ.get("GH_BIN") or (
    str(Path.home() / ".local/bin/gh") if (Path.home() / ".local/bin/gh").exists() else "gh")
LINEAR = os.environ.get("AUDYT_LINEAR", str(ROOT / ".ai/platform/engine/pr-flow/kod/linear"))
STATE = Path(os.environ.get("AUDYT_STAN", "~/.local/state/homelab/audyt-po-scaleniu.json")).expanduser()
PROJECT = "Dark factory"   # P-HOM-16, as the hygiene review
SUMMARY_ISSUE = os.environ.get("AUDYT_PODSUMOWANIE", "")   # empty = the issue with SUMMARY_KEY
# factory event ledger in CT 103 (.ai/platform/engine/ledger/kod/zdarzenie), read only: REVIEW_PASS/REVIEW_FAIL
LEDGER = Path(os.environ.get("AUDYT_ZDARZENIA") or os.environ.get("ZDARZENIA_PLIK")
              or "~/.local/state/homelab/zdarzenia.jsonl").expanduser()
KEY = "audyt-po-scaleniu"
# its marker keeps the issue out of `linear archiwizuj-zakonczone` (HOM-1461)
SUMMARY_KEY = KEY + ":podsumowania"
SUMMARY_TITLE = "Audyt po scaleniu: tygodniowe podsumowania"
SUMMARY_BODY = ("Tu audyt po scaleniu (`.ai/platform/engine/higiena/kod/po_scaleniu.py`) dodaje raz w tygodniu "
                "komentarz z podsumowaniem. To nie jest zadanie do wykonania: nie zamykać i nie "
                "archiwizować.")
DO_WDROZENIA = "do-wdrożenia"
REC_PASS, REC_FAIL = "recenzja:pass", "recenzja:fail"
GRACE_H = 24
RENOVATE_LOGINS = {"app/renovate", "renovate[bot]"}   # gh pr list shows the App as app/renovate
# Findings about PRs merged before the audit started are backlog: counted in the weekly summary,
# never one issue each (186 of them on 2026-12-01; Linear's issue limit).
START = os.environ.get("AUDYT_OD", "2026-12-01T00:00:00Z")
# same marker as .ai/platform/engine/pr-flow/kod/pr-etykiety (HOM-659): the Orca marker, never the -b second review
MARKER = re.compile(r"<!-- orca-pr-review run=(\S+) sha=([0-9a-f]+) verdict=(\w+) -->")
PR_FIELDS = "number,title,url,author,headRefName,headRefOid,mergedAt,labels,comments"
LABELLED_FIELDS = PR_FIELDS + ",files,changedFiles"   # the files say which stacks wait
EDITED_QUERY = "query($id: ID!) { node(id: $id) { ... on IssueComment { lastEditedAt } } }"
KIND_TITLE = {
    "bez-recenzji": "Scalenie bez PASS recenzji",
    "niewdrozony": "Scalony PR nadal z etykietą do-wdrożenia",
    "sprzeczna-etykieta": "Etykieta recenzji sprzeczna z werdyktem",
}
STACK_TITLE = "Audyt po scaleniu: wdrożenie stosu %s czeka"   # `covering` must recognise it
LABEL_TITLE = "Audyt po scaleniu: wdrożenie stosu %s, do sprawdzenia sama etykieta"   # the same
DEPLOYS_QUERY = """{ issues(first: 50%s, filter: {team: {key: {eq: "HOM"}}, title: {containsIgnoreCase: "wdroż"},
  state: {type: {nin: ["completed", "canceled", "duplicate"]}}}) { pageInfo { hasNextPage endCursor }
  nodes { identifier title description comments(first: 100) { nodes { body } } } } }"""


# ---------- pure functions (tested) ----------

def same_sha(a, b):
    return bool(a and b) and (a.startswith(b) or b.startswith(a))


def trusted_logins(pr):
    """Who may publish a review marker: env AUDYT_RECENZENCI (comma list), else the repo owner
    from the PR URL (pr-review posts with the owner's agent token). Anyone else's marker is text."""
    env = os.environ.get("AUDYT_RECENZENCI")
    if env:
        return {x.strip().lower() for x in env.split(",") if x.strip()}
    m = re.search(r"github\.com/([^/]+)/", pr.get("url") or "")
    return {m.group(1).lower()} if m else set()


def markers(pr, sha):
    """Trusted review markers for `sha`: [(engine, run id, verdict, comment)]."""
    trusted = trusted_logins(pr)
    out = []
    for c in pr.get("comments") or []:
        if ((c.get("author") or {}).get("login") or "").lower() not in trusted:
            continue
        for m in MARKER.finditer(c.get("body") or ""):
            if same_sha(m.group(2), sha) and m.group(3).lower() in ("pass", "fail"):
                out.append(("orca", m.group(1), m.group(3).lower(), c))
    return out


def entries(pr, sha, runs, edit_times=False):
    """Every review verdict for `sha` from both sources: [(time or None, verdict)]. Registry runs
    at `finishedAt` (when the verdict landed); trusted markers at the comment's createdAt, except an
    marker whose run is in the registry or ledger (counted there, with its real time) and an edited
    comment, whose verdict time is unknown (`gh pr list` has no edit time; pr-review edits its
    marker in place on a later review of the same SHA, post_comment HOM-373): time None, or with
    `edit_times` its last edit (one GitHub read each, HOM-2116)."""
    mine = [r for r in runs or [] if r.get("workflow") == "pr-review"
            and task_ids(r.get("task")) == (sha, pr["number"]) and run_verdict(r)]
    ids = {r.get("id") for r in mine}
    out = [(ts_key(r.get("finishedAt") or r.get("updatedAt") or r.get("createdAt")), run_verdict(r))
           for r in mine]
    for engine, run_id, verdict, c in markers(pr, sha):
        if run_id in ids:
            continue
        if not c.get("includesCreatedEdit"):
            at = ts_key(c.get("createdAt"))
        else:
            at = parse_ts(last_edited(c["id"])) if edit_times and c.get("id") else None
        out.append((at, verdict))
    return out


def ts_key(s):
    """Sortable UTC time; unparsable or missing = the epoch (oldest)."""
    try:
        return parse_ts(s) or EPOCH
    except ValueError:
        return EPOCH


def timeline(pr, sha, runs):
    """Verdicts for `sha`, timed ones oldest first, then those of unknown time."""
    found = entries(pr, sha, runs)
    return [v for t, v in sorted((e for e in found if e[0] is not None), key=lambda e: e[0])] \
        + [v for t, v in found if t is None]


def newest_verdicts(pr, sha, runs, edit_times=False):
    """Verdicts that may be the newest: the last timed one and every one of unknown time. One
    element = the newest verdict is known; several = ambiguous; empty = no review."""
    found = entries(pr, sha, runs, edit_times)
    timed = sorted((e for e in found if e[0] is not None), key=lambda e: e[0])
    return ({timed[-1][1]} if timed else set()) | {v for t, v in found if t is None}


def verdicts(pr, sha):
    """Verdicts of trusted markers for `sha` alone, oldest first (see timeline)."""
    return timeline(pr, sha, [])


def task_ids(task):
    """(head SHA, PR number) from a review run's task text (as automerge.task_ids)."""
    sha = re.search(r"^Head: ([0-9a-f]{40})$", task or "", re.M)
    pr = re.search(r"^PR: #(\d+)$", task or "", re.M)
    return (sha.group(1) if sha else None), (int(pr.group(1)) if pr else None)


def run_passed(run):
    """A finished pr-review run whose walk left `verdict` by `pass` (automerge.review_reasons)."""
    if run.get("status") != "done":
        return False
    taken = (run.get("graphState") or {}).get("taken") or []
    if taken:
        return taken[-1].startswith("verdict.pass->")
    steps = run.get("steps") or []
    return any(s.get("id") == "verdict" and s.get("status") == "done"
               for s in steps if isinstance(s, dict))


_LOADED = {}


def pr_flow(name):
    """A script of pr-flow as a module (no .py suffix)."""
    if name not in _LOADED:
        import importlib.machinery
        import importlib.util
        loader = importlib.machinery.SourceFileLoader(
            name.replace("-", "_") + "_regula", str(ROOT / ".ai/platform/engine/pr-flow/kod" / name))
        mod = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
        loader.exec_module(mod)
        _LOADED[name] = mod
    return _LOADED[name]


def report_ok(run):
    """HOM-2138: a passed run's report passes werdykt, as automerge judges it (report_reason).
    Ledger records carry no report: their verdict was already published by the old engine."""
    if run.get("zrodlo") == "dziennik":
        return True
    return not pr_flow("automerge").report_reason(run)


def run_verdict(run):
    """'pass'/'fail' of a finished pr-review run from its walk; None if unknown. A review FAIL
    ends the run with status `failed` (walk `verdict.fail->failed`), a PASS with `done`; any other
    end (e.g. `checks.fail`, still running) is no verdict. A passed walk whose report fails
    werdykt (a FAIL row under `VERDICT: pass`, HOM-2138) is a fail."""
    status = run.get("status")
    taken = (run.get("graphState") or {}).get("taken") or []
    last = taken[-1] if taken else ""
    if status in ("done", "failed") and last.startswith("verdict.fail->"):
        return "fail"
    if status == "done" and (last.startswith("verdict.pass->") or not taken and run_passed(run)):
        return "pass" if report_ok(run) else "fail"
    return None


def renovate(pr):
    """Exempt only PRs authored by the Renovate GitHub App (a bot login no person can hold);
    a person's PR on a `renovate/` branch is audited like any other."""
    author = pr.get("author") or {}
    return (author.get("login") or "").lower() in RENOVATE_LOGINS and author.get("is_bot") is not False


def passed_before_merge(pr, sha, runs):
    """A PASS for `sha` recorded at or before the merge: a trusted marker comment created and last
    edited by then, or a registry pr-review run finished by then. The edit time costs one GitHub
    read per comment, so it is asked only when no other source has the PASS (HOM-2115)."""
    merged = parse_ts(pr.get("mergedAt"))
    if not merged:
        return False
    for _, _, verdict, c in markers(pr, sha):
        made = parse_ts(c.get("createdAt"))
        if verdict == "pass" and not c.get("includesCreatedEdit") and made and made <= merged:
            return True
    for r in runs or []:
        done = parse_ts(r.get("finishedAt") or r.get("updatedAt"))
        if (r.get("workflow") == "pr-review" and task_ids(r.get("task")) == (sha, pr["number"])
                and run_verdict(r) == "pass" and done and done <= merged):
            return True
    for _, _, verdict, c in markers(pr, sha):
        if verdict == "pass" and c.get("includesCreatedEdit") and c.get("id"):
            edited = parse_ts(last_edited(c["id"]))
            if edited and edited <= merged:
                return True
    return False


def labels_of(pr):
    return {l.get("name") for l in pr.get("labels") or []}


EPOCH = dt.datetime(1970, 1, 1, tzinfo=dt.timezone.utc)


def parse_ts(s):
    return dt.datetime.fromisoformat(s.replace("Z", "+00:00")) if s else None


def finding(kind, pr, key_tail, detail):
    return {"kind": kind, "pr": pr["number"], "url": pr.get("url", ""), "title": pr.get("title", ""),
            "key": "%s:%s:%d%s" % (KEY, kind, pr["number"], key_tail), "detail": detail,
            "zalegle": bool(parse_ts(pr.get("mergedAt")) and parse_ts(pr["mergedAt"]) < parse_ts(START))}


def find_unreviewed(merged, runs, docs_only=frozenset()):
    """(a) merged PRs without a PASS for the merged head SHA recorded by the merge time.
    `docs_only`: (PR, SHA) pairs automerge merged without a review by design (HOM-866)."""
    out = []
    for pr in merged:
        sha = pr.get("headRefOid") or ""
        if not pr.get("mergedAt") or renovate(pr) or not sha:
            continue
        if (pr["number"], sha) in docs_only or passed_before_merge(pr, sha, runs):
            continue
        seen = timeline(pr, sha, runs)
        detail = ("scalony SHA %s nie ma PASS recenzji sprzed scalenia (werdykty dla tego SHA: %s)"
                  % (sha[:12], ", ".join(seen) if seen else "brak"))
        out.append(finding("bez-recenzji", pr, ":" + sha[:12], detail))
    return out


def stacks_of(pr):
    """(stack, its files for which `pve-op drift` proves nothing) for each stack a labelled PR waits
    for, by the rules that set the label; stack None = unknown (none found, or GitHub cut the file list)."""
    files = [{"filename": f["path"], "status": "removed" if f.get("changeType") == "DELETED" else ""}
             for f in pr.get("files") or []]
    pe = pr_flow("pr-etykiety")
    stacks = [(s, [row[0]["filename"] for row in pe.stack_files(files) if row[1] == s and pe.drift_blind([row[0]])])
              for s in sorted(pe.deploy_dirs(files))]
    return stacks + [(None, [])] * (not stacks or len(files) < pr.get("changedFiles", 0))


def find_undeployed(labelled, now):
    """(b) merged PRs still labelled do-wdrożenia more than 24 h after the merge, one per stack."""
    out = []
    for pr in labelled:
        merged = parse_ts(pr.get("mergedAt"))
        if not merged or DO_WDROZENIA not in labels_of(pr):
            continue
        hours = (now - merged).total_seconds() / 3600
        if hours > GRACE_H:
            for stack, by_hand in stacks_of(pr):
                f = finding("niewdrozony", pr, ":" + stack if stack else "",
                            "%sscalony %s (%d h temu), nadal `%s`"
                            % ("stos `%s`, " % stack if stack else "", pr["mergedAt"], int(hours), DO_WDROZENIA))
                out.append(dict(f, stos=stack, reczne=by_hand, scalony=pr["mergedAt"]))
    return out


def reported(f, known):
    """The state entry of a finding already filed, also under its key from before the split by
    stack (HOM-2272), else None."""
    return known.get(f["key"]) or (known.get("%s:niewdrozony:%d" % (KEY, f["pr"])) if f.get("stos") else None)


def covering(f, deploys):
    """The open deploy task (or audit issue) of the finding's stack that names its PR, else None."""
    for i in deploys:
        text = "\n".join([i["title"], i.get("description") or ""] + [c["body"] for c in i["comments"]["nodes"]])
        if (re.search(r"\bwdroż(yć|enie)\b", i["title"], re.I)   # not „po wdrożeniu”: a check, not the deploy
                and re.search(r"(?<![\w-])%s(?![\w-])" % re.escape(f["stos"]), i["title"], re.I)
                and re.search(r"(#|/pull/)%d\b" % f["pr"], text)):
            return i["identifier"]
    return None


def stack_issue(prefix, deploys):
    """The open audit issue with this key prefix, else None: a PR that starts to wait later joins it."""
    return next((i["identifier"] for i in deploys
                 if "`agent-key: " + prefix in (i.get("description") or "")), None)


def stack_body(stack, group, label_only=False):
    if label_only:
        return ("Audyt po scaleniu (HOM-799): według `pve-op drift` stos `%s` jest zgodny z `main`, a te PR-y nadal "
                "mają etykietę `%s`. Do sprawdzenia została sama etykieta:\n\n%s\n\n"
                "Przy każdym PR-ze są pliki, dla których `drift` niczego nie dowodzi: nie porównuje ich albo służą do "
                "budowy obrazu. Gdy taki plik nie trafia na hosta albo jego wersja już tam działa, wystarczy zmienić "
                "etykietę na `wdrożone`. Audyt tylko wykrywa."
                % (stack, DO_WDROZENIA, "\n".join("- #%d %s: %s" % (
                    f["pr"], f["url"], ", ".join("`%s`" % p for p in f["reczne"]) or "brak takich plików")
                    for f in group)))
    return ("Audyt po scaleniu (HOM-799): te PR-y są scalone i czekają na wdrożenie stosu `%s`:\n\n%s\n\n"
            "Audyt tylko wykrywa; wdrożenie to osobny krok."
            % (stack, "\n".join("- #%d %s (%s)" % (f["pr"], f["url"], f["detail"]) for f in group)))


def find_contradicting(prs, runs=()):
    """(c) recenzja:* labels that disagree with the newest verdict for the PR head."""
    out = []
    for pr in prs:
        have = labels_of(pr) & {REC_PASS, REC_FAIL}
        if not have:
            continue
        sha = pr.get("headRefOid") or ""
        newest = newest_verdicts(pr, sha, runs)
        if len(newest) > 1:   # edit times cost a GitHub read each: asked only when ambiguous
            newest = newest_verdicts(pr, sha, runs, edit_times=True)
        for label in sorted(have):
            want = label.split(":", 1)[1]
            if newest == {want}:
                continue
            if not newest and not pr.get("mergedAt"):
                continue   # open PR pushed after its review: pr-etykiety catches up at the next review
            # several candidates (an edited marker with no edit time): reported, the owner checks
            detail = ("etykieta `%s`, ostatni werdykt dla SHA %s: %s"
                      % (label, sha[:12], " albo ".join(sorted(v.upper() for v in newest))
                         if newest else "brak recenzji"))
            out.append(finding("sprzeczna-etykieta", pr, ":%s:%s" % (sha[:12], want), detail))
    return out


def all_findings(merged, labelled, open_prs, runs, now, docs_only=frozenset()):
    out = find_unreviewed(merged, runs, docs_only) + find_undeployed(labelled, now) \
        + find_contradicting(merged + open_prs, runs)
    uniq = {}
    for f in out:
        uniq.setdefault(f["key"], f)
    return list(uniq.values())


def issue_body(f):
    return ("Audyt po scaleniu (HOM-799) znalazł: **%s**.\n\n"
            "- PR: #%d %s\n- %s\n- Rodzaj: (%s) `%s`\n\n"
            "Audyt tylko wykrywa; naprawa (wdrożenie, recenzja, etykieta) to osobny krok."
            % (KIND_TITLE[f["kind"]], f["pr"], f["url"], f["detail"],
               {"bez-recenzji": "a", "niewdrozony": "b", "sprzeczna-etykieta": "c"}[f["kind"]],
               f["kind"]))


def week_of(now):
    y, w, _ = now.isocalendar()
    return "%d-W%02d" % (y, w)


def summary_body(week, findings, created, known):
    current = [f for f in findings if not f["zalegle"]]
    backlog = [f for f in findings if f["zalegle"]]
    counts = {k: sum(1 for f in current if f["kind"] == k) for k in KIND_TITLE}
    lines = ["**Audyt po scaleniu — podsumowanie tygodnia %s** (HOM-799)" % week, "",
             "Znaleziska od startu audytu (%s): %d (a: %d, b: %d, c: %d)."
             % (START[:10], len(current), counts["bez-recenzji"], counts["niewdrozony"],
                counts["sprzeczna-etykieta"]), ""]
    for f in current:
        ident = created.get(f["key"]) or (reported(f, known) or {}).get("issue") or "—"
        lines.append("- %s #%d: %s (%s)" % (f["kind"], f["pr"], f["detail"], ident))
    if not current:
        lines.append("Brak nowych znalezisk.")
    if backlog:
        lines += ["", "Zaległe (PR-y scalone przed startem audytu, bez osobnych zadań): %d."
                  % len(backlog)]
        for kind in KIND_TITLE:
            prs = sorted({f["pr"] for f in backlog if f["kind"] == kind}, reverse=True)
            if prs:
                lines.append("- %s (%d): %s" % (kind, len(prs), ", ".join("#%d" % n for n in prs)))
    return "\n".join(lines) + "\n"


# ---------- reads: GitHub and the registry ----------

def gh_read(*args):
    """Run a read-only gh command; refuses anything that is not `pr list` or `pr view`."""
    if args[:2] not in (("pr", "list"), ("pr", "view")):
        raise ValueError("po_scaleniu: only `gh pr list|view` is allowed, got %r" % (args[:2],))
    r = subprocess.run([GH, *args], capture_output=True, text=True, timeout=180)
    if r.returncode:
        raise RuntimeError("gh %s: %s" % (" ".join(args[:3]), r.stderr.strip()[:300]))
    return json.loads(r.stdout or "[]")


def last_edited(comment_id):
    """`lastEditedAt` of a PR comment, None if unknown. Fixed GraphQL query, never a mutation:
    `gh pr list|view` does not give the edit time."""
    r = subprocess.run([GH, "api", "graphql", "-f", "query=" + EDITED_QUERY, "-f", "id=" + comment_id],
                       capture_output=True, text=True, timeout=180)
    if r.returncode:
        raise RuntimeError("gh api graphql (lastEditedAt): %s" % r.stderr.strip()[:300])
    return ((json.loads(r.stdout).get("data") or {}).get("node") or {}).get("lastEditedAt")


def fetch(now, days):
    since = (now - dt.timedelta(days=days)).strftime("%Y-%m-%d")
    merged = gh_read("pr", "list", "--state", "merged", "--search", "merged:>=%s" % since,
                     "--limit", "300", "--json", PR_FIELDS)
    labelled = gh_read("pr", "list", "--state", "merged", "--label", DO_WDROZENIA,
                       "--limit", "300", "--json", LABELLED_FIELDS)
    open_prs = gh_read("pr", "list", "--state", "open", "--limit", "100", "--json", PR_FIELDS)
    return merged, labelled, open_prs


def open_deploys():
    """Open Linear issues whose title speaks of a deploy. RuntimeError when Linear does not answer."""
    out, after = [], ""
    while True:
        r = subprocess.run([sys.executable, LINEAR, "gql", DEPLOYS_QUERY % after], stdin=subprocess.DEVNULL,
                           capture_output=True, text=True, timeout=60)
        if r.returncode:
            raise RuntimeError("linear gql: %s" % r.stderr.strip()[:300])
        try:
            page = json.loads(r.stdout)["issues"]
            out += page["nodes"]
            more, cursor = page["pageInfo"]["hasNextPage"], page["pageInfo"]["endCursor"]
        except (ValueError, KeyError, TypeError) as e:
            raise RuntimeError("linear gql: unexpected answer (%r)" % e)
        if not more:
            return out
        after = ', after: "%s"' % cursor


def deployed_stacks():
    """(stacks that `pve-op drift json` shows as deployed from main, {stack that differs: time of its oldest
    change not deployed}). RuntimeError when it does not answer."""
    r = subprocess.run(["ssh", "pve-op", "drift", "json"], stdin=subprocess.DEVNULL,
                       capture_output=True, text=True, timeout=600)
    try:   # its exit code says whether anything differs, so only the answer counts
        rows = json.loads(r.stdout)["components"] + [pr_flow("pr-etykiety").self_update_row()]
        return ({c["name"] for c in rows if c["state"] == "ok"},
                {c["name"]: parse_ts(c["oldest"]) for c in rows if c["state"] == "differs" and c.get("oldest")})
    except (ValueError, KeyError, TypeError) as e:
        raise RuntimeError("pve-op drift json: unexpected answer (%r) %s" % (e, r.stderr.strip()[:200]))


def registry_runs():
    try:
        return rejestr.runs()
    except (rejestr.RejestrError, OSError, ValueError) as e:
        print("po_scaleniu: registry unreadable (%s); (a) uses comment markers only" % e,
              file=sys.stderr)
        return []


def ledger_runs(lines, known_ids=()):
    """First-review verdicts from the event ledger (REVIEW_PASS/REVIEW_FAIL with data pr + full
    sha; `pr-review-b` excluded) as run-shaped records, so reviews of the old engine recorded only there
    count. A run id already in the registry is skipped (same run, one verdict)."""
    out = []
    for line in lines:
        try:
            e = json.loads(line)
        except ValueError:
            continue
        d = e.get("data") if isinstance(e, dict) else None
        if not isinstance(d, dict) or e.get("type") not in ("REVIEW_PASS", "REVIEW_FAIL"):
            continue
        sha, pr = str(d.get("sha") or ""), d.get("pr")
        if d.get("workflow") not in (None, "pr-review") or not isinstance(pr, int) \
                or not re.fullmatch(r"[0-9a-f]{40}", sha) or d.get("run") in known_ids:
            continue
        ok = e["type"] == "REVIEW_PASS"
        out.append({"id": d.get("run"), "workflow": "pr-review", "status": "done" if ok else "failed",
                    "task": "PR: #%d\nHead: %s\n" % (pr, sha), "finishedAt": e.get("ts"),
                    "createdAt": e.get("ts"), "zrodlo": "dziennik",
                    "graphState": {"taken": ["verdict.%s->end" % ("pass" if ok else "fail")]}})
    return out


def docs_only_merges(lines):
    """(PR, full SHA) of every `PR_MERGED` that automerge wrote with `review_run: docs-only`."""
    out = set()
    for line in lines:
        try:
            e = json.loads(line)
        except ValueError:
            continue
        d = e.get("data") if isinstance(e, dict) else None
        if isinstance(d, dict) and e.get("type") == "PR_MERGED" and d.get("review_run") == "docs-only":
            out.add((d.get("pr"), d.get("sha")))
    return out


def ledger_lines():
    """The event ledger; unreadable only warns (verdicts then come from registry and markers)."""
    try:
        return LEDGER.read_text(encoding="utf-8").splitlines()
    except OSError as e:
        print("po_scaleniu: ledger unreadable (%s); registry and markers only" % e, file=sys.stderr)
        return []


def review_runs(lines):
    """Registry runs plus ledger verdicts not in the registry."""
    runs = registry_runs()
    return runs + ledger_runs(lines, {r.get("id") for r in runs})


# ---------- writes: Linear and own state ----------

def load_state():
    try:
        return json.loads(STATE.read_text())
    except (OSError, ValueError):
        return {"znane": {}, "tygodnie": []}


def save_state(st):
    STATE.parent.mkdir(parents=True, exist_ok=True)
    tmp = STATE.with_suffix(".tmp")
    tmp.write_text(json.dumps(st, ensure_ascii=False, indent=1))
    tmp.replace(STATE)


def linear(*args, body):
    r = subprocess.run([sys.executable, LINEAR, *args, "-f", "-"], input=body,
                       capture_output=True, text=True, timeout=60)
    if r.returncode:
        raise RuntimeError("linear %s: %s" % (args[0], r.stderr.strip()[:300]))
    m = re.search(r"HOM-\d+", r.stdout)
    return m.group(0) if m else ""


def recheck_pending(pending, findings, known, seen, recheck):
    """Which queued findings still hold (HOM-1441): current ones get today's text; one the scan no
    longer yields is dropped if the scan saw its PR, else checked live with `recheck(number)`.
    Returns the confirmed ones; one that cannot be checked stays queued, unfiled."""
    current, ok = {f["key"]: f for f in findings}, []
    for key, old in list(pending.items()):
        if key in known:
            continue
        found = current.get(key)
        if not found and old["pr"] not in seen.get(old["kind"], ()):
            if not recheck:
                continue
            try:
                found = {f["key"]: f for f in recheck(old["pr"])}.get(key)
            except (RuntimeError, ValueError, OSError, subprocess.SubprocessError) as e:
                print("po_scaleniu: #%d not rechecked, stays queued: %s" % (old["pr"], e), file=sys.stderr)
                continue
        if found:
            pending[key] = found
            ok.append(found)
        else:
            del pending[key]
    return ok


def holding(findings, done, oldest):
    """Keys of the findings that hold the label of their PR: its stacks that drift does not show as
    deployed; when all are, those with a file copied by hand; else the first, so the PR cannot vanish.
    A stack that differs only by changes newer than the PR has the PR deployed (HOM-2308): it is never
    reported, and the first is not either, since the deploy of that stack clears the label."""
    # shortcut: `oldest` has no date for a file that differs only in mode or owner; date it in pve-op if one is missed
    def newer(f):
        return not f["reczne"] and f["stos"] in oldest and oldest[f["stos"]] > parse_ts(f["scalony"])
    prs = {}
    for f in findings:
        prs.setdefault(f["pr"], []).append(f)
    out = set()
    for rows in prs.values():
        left = [f for f in rows if not newer(f)]
        out |= {f["key"] for f in ([f for f in left if f["stos"] not in done] or [f for f in left if f["reczne"]]
                                   or (rows[:1] if left == rows else []))}
    return out


def stack_jobs(waiting, findings, created):
    """Linear writes for the PRs that wait for a stack: one issue per stack, or a comment on its open
    audit issue. A PR named by an open deploy task of the stack is left queued: if that task is closed
    and the label is still on, the next run reports it (HOM-2272). So is a stack that does
    not hold the label. `findings`: every stack finding, also those filed before."""
    deploys, groups = open_deploys(), {}
    done, oldest = deployed_stacks()
    hold = holding({f["key"]: f for f in findings + waiting}.values(), done, oldest)
    for f in waiting:
        if f["key"] not in hold:
            continue
        ident = covering(f, deploys)
        if ident:
            created[f["key"]] = ident   # named in the weekly summary
            print("czeka w %s: #%d, stos %s" % (ident, f["pr"], f["stos"]))
        else:
            groups.setdefault(f["stos"], []).append(f)
    jobs = []
    for stack, group in sorted(groups.items()):
        label_only = stack in done   # `holding` lets such a stack through only when no other one waits
        # own key for each kind: closing a label issue must not hide a PR that waits for the deploy
        prefix = "%s:%s:%s:" % (KEY, "etykieta" if label_only else "niewdrozony", stack)
        # the newest PR in the key: the key of a closed issue must not swallow the next PRs
        key = prefix + str(max(f["pr"] for f in group))
        ident = stack_issue(prefix, deploys)
        title = (LABEL_TITLE if label_only else STACK_TITLE) % stack
        args = ("comment", ident) if ident else ("create", "--title", title, "--project", PROJECT)
        jobs.append((group, args + ("--key", key), stack_body(stack, group, label_only), ident))
    return jobs


def report(findings, st, now, max_new, proba, seen=None, recheck=None):
    """New findings → one Linear issue each, or per stack (key = idempotency); weekly summary once per week.
    A new finding is saved as pending first and stays pending until its issue is created, so one
    left over by the cap (or a failed create) is not lost when it drops out of the scan window;
    it is filed only while it still holds (`recheck_pending`)."""
    known, created, rc = st.setdefault("znane", {}), {}, 0
    pending = st.setdefault("oczekujace", {})
    for f in findings:
        if not f["zalegle"] and not reported(f, known):
            pending.setdefault(f["key"], f)
    new = recheck_pending(pending, findings, known, seen or {}, recheck)
    if pending and not proba:
        save_state(st)   # pending survives a run that stops before the end
    jobs = [([f], ("create", "--title", "Audyt po scaleniu: %s (#%d)" % (KIND_TITLE[f["kind"]], f["pr"]),
                   "--project", PROJECT, "--key", f["key"]), issue_body(f), None) for f in new if not f.get("stos")]
    waiting = [f for f in new if f.get("stos")]
    if waiting:
        try:
            jobs += stack_jobs(waiting, [f for f in findings if "stos" in f], created)
        except (RuntimeError, OSError, subprocess.SubprocessError) as e:
            print("po_scaleniu: %d findings stay queued, Linear or pve-op unreadable: %s" % (len(waiting), e),
                  file=sys.stderr)
            rc = 1
    for group, args, body, ident in jobs[:max_new]:
        prs = ", ".join("#%d" % f["pr"] for f in group)
        if proba:
            print("proba: %s — %s" % (" ".join(args), prs))
            continue
        try:
            written = linear(*args, body=body)
            ident = ident or written   # `comment` prints no issue number
        except (RuntimeError, OSError, subprocess.SubprocessError) as e:
            print("po_scaleniu: %s" % e, file=sys.stderr)
            rc = 1
            continue
        for f in group:
            created[f["key"]] = ident
            known[f["key"]] = {"issue": ident, "kind": f["kind"], "pr": f["pr"],
                               "od": now.isoformat(timespec="seconds")}
            pending.pop(f["key"], None)
        print("nowe: %s %s (%s)" % (ident, args[-1], prs))
    if len(jobs) > max_new:
        print("po_scaleniu: %d more new findings wait for the next run" % (len(jobs) - max_new))
    week = week_of(now)
    if week not in st.setdefault("tygodnie", []):
        body = summary_body(week, findings, created, known)
        if proba:
            print("proba: podsumowanie %s na %s\n%s" % (week, SUMMARY_ISSUE or SUMMARY_KEY, body))
        else:
            try:
                target = SUMMARY_ISSUE or linear("create", "--title", SUMMARY_TITLE, "--project", PROJECT,
                                                 "--state", "Backlog", "--key", SUMMARY_KEY, body=SUMMARY_BODY)
                linear("comment", target, "--key", "%s:tydzien:%s" % (KEY, week), body=body)
                st["tygodnie"] = (st["tygodnie"] + [week])[-12:]
                print("podsumowanie %s na %s" % (week, target))
            except (RuntimeError, OSError, subprocess.SubprocessError) as e:
                print("po_scaleniu: %s" % e, file=sys.stderr)
                rc = 1
    if not proba:
        save_state(st)
    return rc


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("cmd", choices=("skanuj", "cykl"))
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--proba", action="store_true", help="cykl: print what would be written")
    ap.add_argument("--dni", type=int, default=14)
    ap.add_argument("--max-nowych", type=int, default=10)
    a = ap.parse_args(argv)
    now = dt.datetime.now(dt.timezone.utc)
    try:
        merged, labelled, open_prs = fetch(now, a.dni)
        lines = ledger_lines()
        runs, docs_only = review_runs(lines), docs_only_merges(lines)
        findings = all_findings(merged, labelled, open_prs, runs, now, docs_only)
    except (RuntimeError, ValueError, OSError, subprocess.SubprocessError) as e:
        print("po_scaleniu: GitHub unreadable: %s" % e, file=sys.stderr)
        return 3
    if a.cmd == "skanuj":
        if a.json:
            print(json.dumps(findings, ensure_ascii=False, indent=1))
        else:
            for f in findings:
                print("%s%s #%d %s" % ("zaległe " if f["zalegle"] else "", f["kind"], f["pr"],
                                       f["detail"]))
            print("znaleziska: %d (zaległe sprzed %s: %d)"
                  % (len(findings), START[:10], sum(f["zalegle"] for f in findings)))
        return 0
    def recheck(number):
        pr = gh_read("pr", "view", str(number), "--json", LABELLED_FIELDS)
        return all_findings([pr], [pr], [], runs, now, docs_only)
    # per kind: a PR seen only by label was never checked for a review (HOM-1445)
    seen = {kind: {p["number"] for p in prs} for kind, prs in (
        ("bez-recenzji", merged), ("niewdrozony", labelled), ("sprzeczna-etykieta", merged + open_prs))}
    return report(findings, load_state(), now, a.max_nowych, a.proba, seen, recheck)


if __name__ == "__main__":
    repo = next((p for p in Path(__file__).resolve().parents if (p / ".ai").is_dir()), None)
    if repo:  # no repo = an installed copy; in a repo a missing zdalnie.py must crash (HOM-1810)
        sys.path.insert(0, str(repo / ".ai/platform/engine/claude-code/kod"))
        import zdalnie
        zdalnie.tylko_ct103("po_scaleniu")  # HOM-810: its state lives in CT 103
    sys.exit(main())
