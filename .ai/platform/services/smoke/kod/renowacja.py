#!/usr/bin/env python3
"""renowacja.py: deploy every merge to main, with smoke, rollback and drift check (HOM-213, HOM-582).

    python3 .ai/platform/services/smoke/kod/renowacja.py            # one pass (timer homelab-renowacja, every 30 min)
    python3 .ai/platform/services/smoke/kod/renowacja.py --sucho    # dry run: what would be deployed, changes nothing

One pass:
0. Open Renovate PRs labelled `automerge`: Jev reads their release notes (notatki.py, HOM-302) once
   per head commit and sets commit status `jev/informacje-o-wydaniu`: success below the threshold,
   failure (+ PR comment, PR to draft) at or above it and on any Jev error (an error is retried, bounded;
   a later success marks the draft ready, HOM-1563). Renovate automerges only
   on all-green statuses and GitHub never merges a draft, so the PR stays for the owner.
   renovate.json opens these PRs Saturday 06:00–08:59 and automerges 10:00–13:59: several passes
   score a new PR before Renovate may merge it.
   Each PR stopped by a score gets one owner ask in Linear (`renowacja-jev:<PR>`, HOM-2199) once
   its CI has ended; the ask is closed when the PR is merged or closed.
   The same ask (same key, same closing) goes to every other open Renovate PR whose `merge-guard`
   status says it waits for the owner (class C merge, escalation after a failed merge; HOM-2221).
   A head whose CI result merge-guard could not read gets its own ask about a technical block
   (`renowacja-jev-ci:<PR>`, HOM-2317), closed with the PR.
   A PR whose Jev error ran out of tries gets its own ask (`renowacja-jev-blad:<PR>:<commit>`, HOM-2225),
   closed when Jev scores the PR or the PR is closed.
1. Never in the backup window (01:30–05:00: a deploy may take 20 min, the window is 01:55–05:00).
   Checked again before each stack: no deploy starts within LEAD of the window or after
   PASS_BUDGET of the pass (the unit's TimeoutStartSec must not cut wdroz.py before rollback);
   the remaining stacks stay pending for the next pass.
2. New commits on main since the last pass (GitHub API through `gh`): Renovate's and, since
   HOM-582, every other merge (agent automerge, owner merges). The first pass only records main.
   A queued stack with no file left on main leaves the queue with a PR comment (HOM-2203); when
   main's tree cannot be read whole, the queue stays as it is.
3. Per stack or component (paths: stosy.py), at most one deploy per pass, however many PRs
   touched it (host components from pve-op `[deploy]` after the stacks, `smoke` itself last);
   `tryb()` is the one branching (HOM-1192):
   - stack in SCALENIA (pve-op `[apps]`, not RECZNE), whatever files changed (app-deploy rebuilds
     images whose manifest file has `build`, app-rollback rebuilds the old ones) → `wdroz.py
     <stack>` (app-deploy, smoke + container health + probes, app-rollback on ❌);
   - Renovate update of a RECZNE stack (a database migrated on start: Immich, Pocket ID,
     Langfuse) → no deploy, a Linear issue `czeka-na-właściciela` with a „Dla właściciela” ask
     and a PR comment with the reason and the issue (Linear down: the stack stays pending, after
     MAX_TRIES passes the comment says the issue is missing);
   - zdrowie (HOM-1625): a Renovate update while the running Grafana already has main's image →
     `wdroz.py --renovate zdrowie` (it installs only a commit with that same image); with other
     files or another merge in the batch, or exit 6 → an agent issue, no owner ask; image
     different or unreadable → the owner ask with a `grafana-dane` backup and restore;
   - any other merge (HOM-582): also components in KOMPONENTY → `wdroz.py <name>` (components:
     deploy-diff → deploy → smoke → deploy-rollback on ❌); RECZNE → PR comment „wdrożenie
     ręczne” (the merging agent deploys); dirs without a pipeline → nothing;
   - Renovate in a dir without an app-deploy pipeline (component, stack outside `[apps]`) → PR
     comment with the reason;
   - `wdroz.py --renovate` (Renovate in the entry) exits 6 when `app-diff` lists a file besides
     docker-compose.yml: nothing is deployed, PR comment (no retry, no issue);
   - HOM-1256: a batch with Renovate and another merge (`inne`) left undeployed (the comment
     path above, or exit 6) also gets a Linear issue for the agent (call and labels as after
     MAX_TRIES, own key); Linear down: the batch stays queued, after MAX_TRIES the comment says
     the issue is missing;
   - wdroz.py killed at WDROZ_TIMEOUT (HOM-1241, a safety net: its own budget ends earlier) →
     state unknown, handled as a smoke ❌ without a rollback claim: hold + owner issue;
     the same for wdroz.py exit 1 with UNKNOWN_STATE (deploy or rollback SSH call with no
     answer in its limit, HOM-1265);
   - wdroz.py exit 1 after a possible database migration (its leave(), HOM-1990; or killed after
     the dump) → hold on the issue wdroz.py filed, no second ask, no revert PR, no advice to
     return to the old version; no issue in its output (Linear down) → `brak-zadania` (HOM-2059);
   - wdroz.py exit other than 0/1/6 (pve-op busy, denied, silent, fetch failed: not a smoke
     result) → the stack stays pending; after MAX_TRIES such passes a PR comment and a Linear
     issue for the agent (no hold, no owner label), and the stack leaves the queue.
4. The result goes as a comment under each PR of the stack. After the deploys of a pass, one
   `ssh pve-op drift json` (HOM-582) confirms them: state `ok` → PR label `wdrożone` (instead of
   `do-wdrożenia`); otherwise the label stays and the comment says what drift saw. A smoke ❌
   that app-rollback undid → label `wycofane`.
5. On ❌: Linear issue with label `czeka-na-właściciela` and a „Dla właściciela” comment, a PR
   reverting the update (when the stack had exactly one new commit, by Renovate, and nothing
   changed its files since; after other merges the agent prepares the revert), and the stack is
   held: later merges for it are not deployed until that Linear issue is Done or Canceled.
Merges of a held stack get a „Nie wdrażam” comment and leave the queue: after the hold ends,
the stack is deployed with its next change (or by hand), not retroactively.
Only the 100 newest commits on main are read: a gap longer than that (timer off for days) is
skipped with a stderr line. A failed `contents` PUT can leave a `renowacja/wycofanie-*` branch.
If app-rollback itself fails (wdroz.py line „app-rollback nie zadziałał”), CT 101 runs the new
version: no revert PR (main matches CT 101), and the owner ask says so (HOM-255).
If Linear is down after MAX_TRIES, the stack stays pending and the next pass tries again.
If Linear is down on ❌, the stack is held anyway as `brak-zadania` (the PR comment says so);
that hold never ends by itself: create the issue and set it in stan.json, or delete the entry.
Every pass outside the window also reads the open `renowacja-reczne:` asks (HOM-1613): when drift
shows their stack equal to main, they get a comment and lose `czeka-na-właściciela`.
State: $STATE_DIRECTORY/stan.json (default ~/.local/state/homelab-renowacja/stan.json).
Exit 0 = pass done (also when a deploy failed: that is reported, not a broken unit); 1 = pass
could not run (GitHub unreachable, state unreadable); 2 = bad usage.
"""
import argparse
import base64
import datetime as dt
import json
import os
import re
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:  # python3 -I skips it; appended, so importers keep their own order
    sys.path.append(HERE)
import public_text  # noqa: E402  (HOM-2029: the repo is public)
from stosy import stos_z_sciezki  # noqa: E402  (`stosy` is a function below)

REPO = os.environ.get("RENOWACJA_REPO", "pawellinkshell/homelab")
GH = os.environ.get("GH", os.path.expanduser("~/.local/bin/gh"))
STATE_DIR = os.environ.get("STATE_DIRECTORY",
                           os.path.expanduser("~/.local/state/homelab-renowacja"))
BOT = "renovate[bot]"

def tryby():
    """{stack: deploy} of moduly.json, generated from module.yaml (`deploy.mode`, HOM-1027).
    No fallback: without the file nothing may be deployed on a shorter list."""
    with open(os.path.join(HERE, "moduly.json"), encoding="utf-8") as f:
        return {stack: m["deploy"] for stack, m in json.load(f).items() if "deploy" in m}


TRYBY = tryby()


def stosy(mode):
    """pve-op `[apps]` stacks of the modules with this deploy mode."""
    return {s for s, d in TRYBY.items() if d["mode"] == mode and not d["component"]}


# The sets below list by hand only what no module.yaml owns; the rest comes from TRYBY.
# AUTO: stacks pve-op app-deploy can install (.ai/platform/services/pve-op/kod/policy.toml `[apps]`); wdroz.py smokes
# them. bramka is not here: CT 108, root `pve-op deploy bramka` after an owner merge (HOM-309).
# The gniazdo stacks (HOM-2144) are platform units: their module.yaml cannot hold a deploy mode.
AUTO = stosy("auto") | {"gniazdo-101", "gniazdo-109"}
# Stacks deployed after every merge, Renovate's too (HOM-582, HOM-1192). AUTO differs only in
# renovate.json automerge.
SCALENIA = AUTO | stosy("after-owner-merge")
# Host components (pve-op `[deploy] components`). Never here: pve-op (self-update) and claude-gate
# (HOM-2269); the agent installs both after the owner's merge. `smoke` replaces this script: deployed last.
KOMPONENTY = {"update-report", "orca", "unattended-upgrades", "nightly-backup", "tokens",
              "pr-flow", "claude", "lab", "bramka", "straznik-lacza", "nvme-lenovo", "docker",
              "merge-guard", "krytyczne", "zapora-agentow",
              *(s for s, d in TRYBY.items() if d["component"])}
# Deployed by hand on purpose (mode `manual`; the reason is the PR comment), e.g. a database
# migrated on start that app-rollback does not undo (HOM-420). homelab-drift reports them until
# someone deploys them.
RECZNE = {
    # HOM-625: pve-op changes CT 101 only at night (23:00-06:00), renowacja runs by day
    "docker": "komponent w CT 101, a pve-op zmienia CT 101 tylko w nocy (23:00–06:00); "
                "wdrożenie ręczne `ssh pve-op deploy docker` w nocy; w tym reguła zapory `porty-sso`",
    # HOM-2248 A4: a firewall file never deploys by itself at 05:20, an agent does it and checks the ports
    "krytyczne": "reguły zapory CT 109, a pve-op zmienia CT 109 tylko w nocy (23:00–06:00); "
                 "wdrożenie ręczne `ssh pve-op deploy krytyczne` w nocy",
    "zapora-agentow": "reguły zapory CT 103; wdrożenie ręczne `ssh pve-op deploy zapora-agentow` z CT 104, "
                      "potem `zapora.py` w CT 103",
    # HOM-2144: platform stack, no module.yaml deploy mode; moves to AUTO once it runs on its CT
    "gniazdo-110": "pierwsze wdrożenie czeka na klucz agenta Beszela, który przenosi właściciel (HOM-2144)",
    **{s: d["why"] for s, d in TRYBY.items() if d["mode"] == "manual"},
}
WINDOW = (dt.time(1, 30), dt.time(5, 0))
WDROZ_TIMEOUT = 5400
LEAD = dt.timedelta(minutes=95)          # no deploy starts later than 95 min before WINDOW (> WDROZ_TIMEOUT)
PASS_BUDGET = dt.timedelta(minutes=25)   # no new deploy after 25 min: budget + WDROZ_TIMEOUT
                                         # < unit TimeoutStartSec=7200 (HOM-255)
NO_ISSUE = "brak-zadania"                # hold whose Linear issue could not be created
clock = dt.datetime.now
LINEAR_API = "https://api.linear.app/graphql"
LINEAR_TOKEN = os.path.expanduser(os.environ.get("LINEAR_TOKEN_FILE",
                                                 "~/.config/homelab/linear-token"))
LINEAR_LABELS = ["czeka-na-właściciela", "Bug", "Obszar/lenovo-pve"]
AGENT_LABELS = ["Bug", "Obszar/lenovo-pve"]
OWNER_LABELS = ["czeka-na-właściciela", "Obszar/lenovo-pve"]  # RECZNE update (HOM-1192)
MAX_TRIES = 6
MANUAL_FILES = 6  # not a pve-op exit (1-4), not DEPLOY_FAILED; wdroz.py exit 6: files besides docker-compose.yml wait (HOM-1192)
ROLLED = "→ wycofuję"                    # wdroz.py started app-rollback or deploy-rollback
ROLLBACK_FAILED = "rollback nie zadziałał"  # ... and it failed (app- or deploy-, HOM-582): the
                                            # host runs the new files
KILLED = f"renowacja: wdroz.py przerwany po {WDROZ_TIMEOUT} s, stan nieznany"  # HOM-1241
UNKNOWN_STATE = "stan nieznany po limicie SSH"  # HOM-1265: wdroz.py has the same marker
LEFT = "niczego nie cofam"                # HOM-2059: wdroz.py leave(): the database may be migrated
LEFT_ASK = re.compile(r"^wdroz: decyzja właściciela: (HOM-\d+) (\S+)$", re.M)
OUT_LIMIT = 3500
JEV_CONTEXT = "jev/informacje-o-wydaniu"  # commit status Renovate's automerge waits for
AUTOMERGE_LABEL = "automerge"             # renovate.json adds it to the automerge rule
MG_CONTEXT = "merge-guard"                # its status descriptions for a head that waits for the owner
MG_OWNER_MERGE = "Wszystkie bramy zaliczone: czeka na scalenie przez właściciela"
MG_CI_UNKNOWN = "Czeka na właściciela: nieznany wynik CI"  # github_reporter.py `CI_UNKNOWN`
MG_WAITS = (MG_OWNER_MERGE, "Czeka na właściciela: ", "Limit rund wyczerpany")
CI_NAME = "Sprawdzenia PR"                 # .github/workflows/pr-checks.yml
CI_CHECKOUT = "Pobierz repozytorium"       # its first step skipped after a title or body edit
JEV_KEY = os.path.expanduser(os.environ.get("JEV_KEY_FILE", "~/.config/homelab/openrouter-jev"))
JEV_PROG_FALLBACK = 0.5                   # only for messages when notatki.py cannot load
DO_WDROZENIA, WDROZONE, WYCOFANE = "do-wdrożenia", "wdrożone", "wycofane"  # PR labels (HOM-582)


class Fail(Exception):
    pass


# --- GitHub (gh api) --------------------------------------------------------------------------
def gh(path, method="GET", fields=None):
    cmd = [GH, "api", "-X", method, path]
    for k, v in (fields or {}).items():
        cmd += ["-f", f"{k}={v}"]
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
    if r.returncode != 0:
        raise Fail(f"gh api {method} {path}: {(r.stderr or r.stdout).strip()[:200]}")
    return json.loads(r.stdout) if r.stdout.strip() else {}


def new_commits(last):
    """Commits on main after `last`, oldest first; (commits, head sha)."""
    page = gh(f"repos/{REPO}/commits?sha=main&per_page=100")
    if not page:
        raise Fail("pusta lista commitów main")
    head = page[0]["sha"]
    if last is None:
        return [], head
    out = []
    for c in page:
        if c["sha"] == last:
            return list(reversed(out)), head
        out.append(c)
    print(f"renowacja: ostatni commit {last[:8]} poza 100 najnowszymi; zaczynam od {head[:8]}",
          file=sys.stderr)
    return [], head


def is_renovate(c):
    return (c.get("author") or {}).get("login") == BOT or c["commit"]["author"]["name"] == BOT


def pr_number(message):
    """'Aktualizacje: Update x to v2 (#189)' → 189 (squash merge subject)."""
    first = message.splitlines()[0] if message else ""
    if first.endswith(")") and "(#" in first:
        n = first.rsplit("(#", 1)[1][:-1]
        if n.isdigit():
            return int(n)
    return None


def comment(pr, body, dry):
    """A match withholds the text; the first line stays: merge-guard reads the result from it (wdrozenie.py)."""
    first = body.split("\n", 1)[0]
    body = public_text.safe(body, "" if public_text.findings(first) else first + "\n\n")
    if dry or not pr:
        print(f"[PR #{pr}] {body[:300]}")
        return
    gh(f"repos/{REPO}/issues/{pr}/comments", "POST", {"body": body})


def set_label(pr, label, dry):
    """`label` on the PR, the other deploy labels off (HOM-582); errors only go to stderr."""
    if dry or not pr:
        print(f"[PR #{pr}] etykieta {label}")
        return
    try:
        gh(f"repos/{REPO}/issues/{pr}/labels", "POST", {"labels[]": label})
    except Fail as e:
        print(f"renowacja: PR #{pr}: etykieta {label} nie ustawiona ({e})", file=sys.stderr)
        return
    for old in (DO_WDROZENIA, WDROZONE, WYCOFANE):
        if old != label:
            try:
                gh(f"repos/{REPO}/issues/{pr}/labels/{urllib.parse.quote(old)}", "DELETE")
            except Fail:  # 404: the PR did not have it
                pass


def revert_pr(stack, entry, head, dry):
    """PR restoring the stack's files from before its one Renovate commit; URL or None."""
    if len(entry["commits"]) != 1 or entry.get("inne"):
        return None
    sha = entry["commits"][0]
    c = gh(f"repos/{REPO}/commits/{sha}")
    parent = c["parents"][0]["sha"]
    branch = f"renowacja/wycofanie-{stack}-{sha[:8]}"
    files = [f["filename"] for f in c["files"]]
    for path in files:  # nothing else may have changed these files since
        now = gh(f"repos/{REPO}/contents/{path}?ref={head}")
        then = gh(f"repos/{REPO}/contents/{path}?ref={sha}")
        if now["sha"] != then["sha"]:
            return None
    if dry:
        return f"(sucho) {branch}"
    prs = ", ".join(f"#{n}" for n in entry["prs"])
    title = f"Aktualizacje: wycofanie {stack} ({prs}) po nieudanym teście działania"
    body = (f"Automat `renowacja` (HOM-213): po wdrożeniu {prs} test działania stosu "
            f"`{stack}` miał ❌, `app-rollback` przywrócił poprzednie pliki w CT 101. "
            f"Ten PR cofa {sha[:8]} w repo, żeby `main` zgadzał się z CT 101. "
            f"Zmienia `docker-compose.yml`, więc scala właściciel.")
    hits = public_text.findings(title + "\n" + body)
    if hits:  # before the branch, so nothing is sent
        raise Fail(f"PR wycofania wstrzymany: {public_text.describe(hits)}")
    gh(f"repos/{REPO}/git/refs", "POST", {"ref": f"refs/heads/{branch}", "sha": head})
    for path in files:
        old = gh(f"repos/{REPO}/contents/{path}?ref={parent}")
        cur = gh(f"repos/{REPO}/contents/{path}?ref={branch}")
        gh(f"repos/{REPO}/contents/{path}", "PUT", {
            "message": f"Aktualizacje: wycofanie {stack} z {sha[:8]} (smoke ❌)",
            "content": base64.b64encode(base64.b64decode(old["content"])).decode(),
            "sha": cur["sha"], "branch": branch})
    p = gh(f"repos/{REPO}/pulls", "POST", {"title": title, "head": branch, "base": "main", "body": body})
    return p.get("html_url")


# --- Linear -----------------------------------------------------------------------------------
def linear(query, variables=None):
    with open(LINEAR_TOKEN) as f:
        tok = f.read().strip()
    if not tok.startswith("lin_api_"):  # token of the OAuth app (HOM-623), not the owner's key
        tok = "Bearer " + tok
        if "commentCreate" in query or "issueCreate" in query:
            variables = {**variables, "i": {**variables["i"], "createAsUser": "Renowacja"}}
    req = urllib.request.Request(LINEAR_API, method="POST", data=json.dumps(
        {"query": query, "variables": variables or {}}).encode(), headers={
        "Authorization": tok, "Content-Type": "application/json",
        "User-Agent": "homelab-renowacja"})
    with urllib.request.urlopen(req, timeout=30) as r:
        res = json.load(r)
    if res.get("errors"):
        raise Fail("Linear: " + "; ".join(e.get("message", "?") for e in res["errors"]))
    return res["data"]


def key_marker(key):
    """Idempotency marker (same format as `.ai/platform/engine/pr-flow/kod/linear --key`, HOM-523/HOM-548)."""
    return f"`agent-key: {key}`"


def linear_find_issue(marker):
    """{id, identifier, url} of the HOM issue whose description carries `marker`, or None.
    A failed read raises (caller writes nothing: result unknown)."""
    nodes = linear("""query($f: IssueFilter) { issues(filter: $f, first: 5, includeArchived: true) {
        nodes { id identifier url description } } }""", {"f": {
        "team": {"key": {"eq": "HOM"}}, "description": {"contains": marker}}})["issues"]["nodes"]
    return next((n for n in nodes if marker in (n.get("description") or "")), None)


def linear_has_comment(issue_id, marker):
    c = linear("""query($id: String!) { issue(id: $id) { comments(first: 250) { nodes { body } } } }""",
               {"id": issue_id})["issue"]["comments"]["nodes"]
    return any(marker in (x.get("body") or "") for x in c)


def linear_comment(issue_id, body):
    """Linear can answer 200 with success=false: that is a failed write, not an ask that exists."""
    res = linear("mutation($i: CommentCreateInput!) { commentCreate(input: $i) { success } }",
                 {"i": {"issueId": issue_id, "body": body}})
    if not (res.get("commentCreate") or {}).get("success"):
        raise Fail("Linear: commentCreate bez success")


def linear_issue(title, description, ask=None, labels=None, key=None):
    """New HOM issue (default: owner label + „Dla właściciela” comment); (identifier, url).
    With `key` (HOM-548) the description and the comment carry its marker and an existing issue
    with that marker is reused (no second issue or comment after a timeout or a crash)."""
    if key:
        marker = key_marker(key)
        old = linear_find_issue(marker)
        if old:
            if ask and not linear_has_comment(old["id"], marker):
                linear_comment(old["id"], ask + "\n\n" + marker)
            return old["identifier"], old["url"]
        description += "\n\n" + marker
        if ask:
            ask += "\n\n" + marker
    t = linear("""query { team(id: "HOM") { id labels(first: 100) {
        nodes { id name isGroup parent { name } } } } }""")["team"]
    names = {(f"{x['parent']['name']}/" if x.get("parent") else "") + x["name"]: x["id"]
             for x in t["labels"]["nodes"] if not x.get("isGroup")}
    ids = [names[n] for n in (labels or LINEAR_LABELS) if n in names]
    i = linear("""mutation($i: IssueCreateInput!) { issueCreate(input: $i) {
        issue { id identifier url } } }""", {"i": {
        "teamId": t["id"], "title": title, "description": description, "labelIds": ids}})
    i = (i.get("issueCreate") or {}).get("issue")
    if not i:  # HOM-1260: no GraphQL error, no issue: the callers' „Linear down” path
        raise Fail("Linear: issueCreate bez zgłoszenia")
    if ask:
        linear_comment(i["id"], ask)
    return i["identifier"], i["url"]


def open_asks(marker, **where):
    """Open HOM issues whose description carries `marker`."""
    return linear("""query($f: IssueFilter) { issues(filter: $f, first: 50) { nodes {
        id identifier description labels { nodes { id name } } } } }""", {"f": {
        "team": {"key": {"eq": "HOM"}}, "state": {"type": {"nin": ["completed", "canceled", "duplicate"]}},
        "description": {"contains": marker}, **where}})["issues"]["nodes"]


def release_ask(n, text, key, **change):
    """One note under the ask, then the owner label off (plus `change`, e.g. stateId)."""
    marker = key_marker(key)
    if not linear_has_comment(n["id"], marker):
        linear_comment(n["id"], f"{text}\n\n{marker}")
    res = linear("mutation($id: String!, $i: IssueUpdateInput!) { issueUpdate(id: $id, input: $i) "
                 "{ success } }", {"id": n["id"], "i": {"removedLabelIds": [
                     x["id"] for x in n["labels"]["nodes"] if x["name"] == OWNER_LABELS[0]], **change}})
    if not (res.get("issueUpdate") or {}).get("success"):
        raise Fail("Linear: issueUpdate bez success")


def linear_open(ident):
    """False when the issue is Done or Canceled (the hold on its stack ends)."""
    s = linear("query($id: String!) { issue(id: $id) { state { type } } }", {"id": ident})
    return s["issue"]["state"]["type"] not in ("completed", "canceled")


# --- Jev reads release notes before Renovate automerges (HOM-302) -----------------------------
def status(sha, st, description, dry):
    description = public_text.safe(description)
    if dry:
        print(f"[status {sha[:8]}] {st}: {description}")
        return
    gh(f"repos/{REPO}/statuses/{sha}", "POST",
       {"state": st, "context": JEV_CONTEXT, "description": description[:140]})


def to_draft(p, dry):
    """A draft cannot be merged: holds the PR even after Renovate rebases it (new head, no status)."""
    if dry:
        print(f"[PR #{p['number']}] → szkic")
        return True
    try:
        gh("graphql", "POST", {"query": "mutation { convertPullRequestToDraft(input: "
                                        f"{{pullRequestId: \"{p['node_id']}\"}}) "
                                        "{ clientMutationId } }"})
        return True
    except (Fail, KeyError) as e:  # the red status still holds this head commit
        print(f"renowacja: PR #{p['number']} nie przeszedł w szkic ({e})", file=sys.stderr)
        return False


def key_stamp():
    """Jev key file mtime: a replaced key lets an exhausted error retry (HOM-1563)."""
    try:
        return os.stat(JEV_KEY).st_mtime_ns
    except OSError:
        return None


def to_ready(p, dry):
    """Undo to_draft once Jev scores a PR held only for a Jev error (HOM-1563)."""
    if dry:
        print(f"[PR #{p['number']}] → gotowy do recenzji")
        return
    try:
        gh("graphql", "POST", {"query": "mutation { markPullRequestReadyForReview(input: "
                                        f"{{pullRequestId: \"{p['node_id']}\"}}) "
                                        "{ clientMutationId } }"})
    except (Fail, KeyError) as e:  # the owner can still mark it ready by hand
        print(f"renowacja: PR #{p['number']} nie wrócił ze szkicu ({e})", file=sys.stderr)


def jev_pass(state, dry, ocena=None):
    """Score every open Renovate automerge PR once per head commit.

    Score < threshold → status success; score ≥ threshold, Jev error or missing key → failure,
    PR comment and draft: Renovate does not automerge a PR with a red status, GitHub does not
    merge a draft; the PR stays for the owner (mark it ready, merge)."""
    try:
        if HERE not in sys.path:  # python3 -I (the unit) does not add the script directory
            sys.path.insert(0, HERE)
        import notatki
        PROG = notatki.PROG
        ocena = ocena or notatki.ocena
    except Exception as e:  # noqa: BLE001 — broken deploy (no jev.py): hold every PR
        PROG, err = JEV_PROG_FALLBACK, e

        def ocena(body):
            raise err
    seen = state.setdefault("jev", {})
    prs = [p for p in gh(f"repos/{REPO}/pulls?state=open&per_page=100")
           if (p.get("user") or {}).get("login") == BOT
           and any(lb.get("name") == AUTOMERGE_LABEL for lb in p.get("labels") or [])]
    for key in [k for k in seen if int(k) not in {p["number"] for p in prs}]:
        del seen[key]
    for p in prs:
        num, sha = p["number"], p["head"]["sha"]
        before = seen.get(str(num)) or {}
        stamp = key_stamp()
        tries = before.get("proby", 0) if before.get("sha") == sha else 0
        # HOM-1563: an error is retried up to MAX_TRIES passes, then only after the key file changes
        if before.get("sha") == sha and (before.get("wynik") != "blad" or (
                tries >= MAX_TRIES and before.get("klucz") == stamp)):
            continue
        status(sha, "pending", "Jev czyta informacje o wydaniu", dry)
        try:
            score, where = ocena(p.get("body") or "")
            verdict = "ok" if score < PROG else "stop"
        except Exception as e:  # noqa: BLE001 — any Jev/key/parse error keeps the PR (fail-closed)
            score, where, verdict = None, f"{type(e).__name__}: {str(e)[:200]}", "blad"
        if verdict == "ok":
            status(sha, "success", f"Jev {score:.2f} < {PROG}: bez ręcznych kroków", dry)
            # shortcut: assumes a draft held only for "blad" was drafted by us, not by the owner
            if before.get("wynik") == "blad" and not before.get("stop") and p.get("draft"):
                to_ready(p, dry)
        else:
            status(sha, "failure", (f"Jev {score:.2f} ≥ {PROG}: możliwe ręczne kroki"
                                    if score is not None else "Jev nie odpowiedział")
                   + ", PR dla właściciela", dry)
            drafted = p.get("draft") or to_draft(p, dry)
            if before.get("wynik") != verdict:  # a rebase of a held PR: no second comment
                what = (f"Jev ocenia, że informacje o wydaniu mogą wymagać ręcznej migracji, "
                        f"zmiany konfiguracji albo formatu danych (wynik {score:.2f}, próg "
                        f"{PROG}; fragment: „{where}”)" if verdict == "stop" else
                        f"Jev nie ocenił informacji o wydaniu ({where})")
                held = ("PR jest szkicem, Renovate nie scali go sam" if drafted else
                        "PR nie przeszedł w szkic, czerwony status wstrzymuje tylko ten commit: "
                        "po rebase Renovate może go scalić")
                comment(num, f"{'⏸️' if verdict == 'stop' else '⚠️'} `renowacja`: {what}. "
                             f"{held}. Decyzja właściciela: przeczytać informacje o wydaniu, "
                             f"„Ready for review”, merge. Pomiar: .ai/platform/engine/jev/kod/README.md, „Renovate: "
                             f"informacje o wydaniu” (HOM-302).", dry)
        print(f"renowacja: PR #{num} {sha[:8]}: Jev {verdict}"
              + (f" {score:.2f}" if score is not None else ""))
        seen[str(num)] = {"sha": sha, "wynik": verdict}
        if "stop" in (verdict, before.get("wynik")) or before.get("stop"):  # a stop hold stays the owner's across heads, also for entries without the flag
            seen[str(num)]["stop"] = True
        if verdict == "blad":
            seen[str(num)].update(proby=tries + 1, klucz=stamp)
        if not dry:
            save(state)


JEV_ASKS = "agent-key: renowacja-jev"  # every kind below
JEV_ASK_MARKER = JEV_ASKS + ":"


def full_ci(run):
    """False for a run after a title or body edit: pr-checks.yml then skips the checkout and all code steps."""
    return not any(x["name"] == CI_CHECKOUT and x["conclusion"] == "skipped" for j in
                   gh(f"repos/{REPO}/actions/runs/{run['id']}/jobs")["jobs"] for x in j["steps"])


def ci_state(sha):
    """„CI …” of the head commit for the ask; None while any run goes on. Green = the newest run and
    the newest run with the full checks are both green."""
    runs = sorted((x for x in gh(f"repos/{REPO}/actions/runs?head_sha={sha}&per_page=100")["workflow_runs"]
                   if x["name"] == CI_NAME and x["conclusion"] != "cancelled"),
                  key=lambda x: x["run_number"], reverse=True)
    if any(x["status"] != "completed" for x in runs):
        return None
    full = next(filter(full_ci, runs), None)
    if not full:  # e.g. a merge conflict: GitHub starts no pull_request workflow
        return "CI nie ruszyło"
    return "CI zielone" if runs[0]["conclusion"] == full["conclusion"] == "success" else "CI czerwone"


def jev_ask(p, dry):
    """Owner ask for a PR stopped by Jev; without green CI it asks for a decision, not for a merge (HOM-564)."""
    num, sha = p["number"], p["head"]["sha"]
    ci = ci_state(sha)
    jev = next((x for x in gh(f"repos/{REPO}/commits/{sha}/status")["statuses"]
                if x["context"] == JEV_CONTEXT and x["state"] != "pending"), None)
    if not ci or not jev:
        print(f"renowacja: PR #{num}: prośba do właściciela czeka na CI albo status Jev")
        return
    url = f"https://github.com/{REPO}/pull/{num}"
    facts = (f"{ci} (commit {sha[:7]}), bramka Jev {'zielona' if jev['state'] == 'success' else 'czerwona'} "
             f"(„{jev['description']}”)")
    read = (f"1. Przeczytaj informacje o wydaniu w opisie PR-a: {url} (fragment, który zatrzymał Jev, jest "
            f"w komentarzu `renowacja` pod PR-em).\n")
    if ci == "CI zielone":
        steps = (read + "2. Jeśli aktualizacja ma wejść: kliknij „Ready for review”, poczekaj na zielony status "
                 "`merge-guard` i scal PR („Squash and merge”).\n"
                 "3. Jeśli ma nie wejść: zamknij PR („Close pull request”).\n"
                 "4. Jeśli najpierw trzeba coś przygotować (kopia, zmiana ustawień): napisz to w komentarzu "
                 "tego zadania i nie scalaj.")
        after = ("po scaleniu albo zamknięciu PR-a automat `renowacja` zamknie to zadanie. Jeśli sam wdraża tę "
                 "usługę, wdroży aktualizację z testem działania i wycofaniem przy ❌. Jeśli nie, napisze to pod "
                 "PR-em, a gdy wdrożenie wymaga Twojej zgody, założy osobną prośbę.")
    else:
        steps = (read + "2. Napisz w komentarzu tego zadania, czy aktualizacja ma wejść.\n"
                 "3. Jeśli ma nie wejść, możesz od razu zamknąć PR („Close pull request”).")
        after = "naprawi CI tego PR-a i dopiero wtedy poprosi o scalenie. Po zamknięciu PR-a automat zamknie to zadanie."
    title = f"Renovate: PR #{num} zatrzymany przez Jev czeka na właściciela"
    desc = (f"Automat `renowacja` (HOM-2199) wstrzymał PR Renovate „{p['title']}”: {url}. Bramka Jev uznała, że "
            f"informacje o wydaniu mogą wymagać ręcznych kroków. Stan: {facts}.")
    ask = ("**Dla właściciela**\n\n"
           f"**Co:** aktualizacja „{p['title']}” ({url}) czeka na Twoją decyzję. Stan: {facts}.\n\n"
           "**Po co:** według Jev informacje o wydaniu mogą wymagać ręcznej migracji, zmiany konfiguracji albo "
           "formatu danych, więc PR nie wejdzie bez Twojej decyzji.\n\n"
           f"**Kroki:**\n\n{steps}\n\n"
           "**Jak sprawdzić:** PR ma stan „Merged” albo „Closed”, a to zadanie zamyka się samo w ciągu około "
           "30 minut (poza nocną przerwą 01:30–05:00).\n\n"
           f"**Co agent zrobi potem:** {after}")
    if dry:
        print(f"[Linear] {title}\n{ask}")
        return
    ident, _ = linear_issue(title, desc, ask, labels=OWNER_LABELS, key=f"renowacja-jev:{num}")
    print(f"renowacja: PR #{num}: prośba do właściciela {ident}")


def unscored_jev(p, state, ocena=None):
    """HOM-2221: Jev result for the ask of a PR without the automerge label, once per head; None on an error.
    Read-only: no status, label, comment or draft change."""
    seen, num, sha = state.setdefault("jev_prosby", {}), str(p["number"]), p["head"]["sha"]
    if seen.get(num, {}).get("sha") != sha:
        try:
            if HERE not in sys.path:
                sys.path.insert(0, HERE)
            import notatki
            score = (ocena or notatki.ocena)(p.get("body") or "")[0]
        except Exception as e:  # noqa: BLE001 — the ask then asks for a decision, not for a merge
            print(f"renowacja: PR #{num}: Jev nie ocenił ({type(e).__name__}: {str(e)[:200]})", file=sys.stderr)
            seen[num] = {"sha": sha, "tekst": None}  # an outage must not cost a timeout every pass
            return None
        seen[num] = {"sha": sha, "tekst": f"bramka Jev {'zielona' if score < notatki.PROG else 'czerwona'} "
                                          f"(wynik {score:.2f}, próg {notatki.PROG})"}
    return seen[num]["tekst"]


def wait_ask(p, dry, state):
    """HOM-2221: owner ask for a PR merge-guard leaves to the owner; nothing for any other status.
    Same key as the Jev ask: one ask per PR. The merge is never retried here."""
    num, sha = p["number"], p["head"]["sha"]
    st = {x["context"]: x for x in gh(f"repos/{REPO}/commits/{sha}/status")["statuses"]}
    mg = (st.get(MG_CONTEXT) or {}).get("description") or ""
    if not mg.startswith(MG_WAITS):
        return
    if mg == MG_CI_UNKNOWN:
        return ci_unknown_ask(p, dry)
    ci, jev = ci_state(sha), st.get(JEV_CONTEXT)
    if jev and jev["state"] == "pending":
        jev = None
    scored = any(x.get("name") == AUTOMERGE_LABEL for x in p.get("labels") or [])  # Jev reads only these
    if not ci or (scored and not jev):
        print(f"renowacja: PR #{num}: prośba do właściciela czeka na CI albo status Jev")
        return
    url = f"https://github.com/{REPO}/pull/{num}"
    owner_merge = mg.startswith(MG_OWNER_MERGE)
    if jev:  # a Jev error is a `failure` status too: only one with a score is a result
        gate = (f"bramka Jev {'zielona' if jev['state'] == 'success' else 'czerwona'} („{jev['description']}”)"
                if re.match(r"Jev \d", jev["description"]) else None)
    else:
        gate = unscored_jev(p, state) if owner_merge and ci == "CI zielone" else None
    merge = owner_merge and ci == "CI zielone" and bool(gate)  # HOM-1361: no merge ask without a Jev result
    # the owner-merge status says „scalenie”: quoted only when the ask does ask for a merge (HOM-564)
    said = f"„{mg}”" if merge or not owner_merge else "czeka na właściciela"
    facts = f"{ci} (commit {sha[:7]}), {gate or 'Jev nie ocenił tego PR-a'}, status `merge-guard`: {said}"
    if ci != "CI zielone":
        steps = (f"1. Otwórz PR: {url}\n"
                 "2. Napisz w komentarzu tego zadania, czy aktualizacja ma wejść.\n"
                 "3. Jeśli ma nie wejść, możesz od razu zamknąć PR („Close pull request”).")
        after = "naprawi CI tego PR-a i dopiero wtedy poprosi o scalenie."
    elif merge:
        steps = (f"1. Przeczytaj informacje o wydaniu w opisie PR-a: {url}\n"
                 "2. Jeśli aktualizacja ma wejść: scal PR („Squash and merge”).\n"
                 "3. Jeśli ma nie wejść: zamknij PR („Close pull request”).")
        after = ("po scaleniu albo zamknięciu PR-a automat `renowacja` zamknie to zadanie. Gdy wdrożenie "
                 "wymaga Twojej zgody, założy osobną prośbę.")
    elif owner_merge:
        steps = (f"1. Przeczytaj informacje o wydaniu w opisie PR-a: {url}\n"
                 "2. Zdecyduj, czy aktualizacja ma wejść, i napisz to w komentarzu tego zadania.\n"
                 "3. Jeśli ma nie wejść, możesz od razu zamknąć PR („Close pull request”).")
        after = "po Twojej decyzji sprawdzi bramkę Jev i dopiero wtedy poprosi o kolejny krok."
    else:
        steps = (f"1. Otwórz PR: {url}\n"
                 "2. Jeśli aktualizacja ma wejść: w opisie PR-a zaznacz pole „If you want to rebase/retry this PR, "
                 "check this box”. Renovate utworzy nowy commit, a `merge-guard` sprawdzi go od nowa.\n"
                 "3. Jeśli ma nie wejść: zamknij PR („Close pull request”).\n"
                 "4. Jeśli po godzinie PR nadal czeka: napisz to w komentarzu tego zadania.")
        after = "sprawdzi w logu merge-guard, dlaczego PR stoi, i naprawi przyczynę."
    title = f"Renovate: PR #{num} czeka na właściciela"
    desc = (f"`merge-guard` zostawił PR Renovate „{p['title']}” właścicielowi: {url} (prośbę założył automat "
            f"`renowacja`, HOM-2221). Stan: {facts}.")
    ask = ("**Dla właściciela**\n\n"
           f"**Co:** aktualizacja „{p['title']}” ({url}) czeka na Twoją decyzję. Stan: {facts}.\n\n"
           "**Po co:** automat nie scali tego PR-a sam, więc bez Twojej decyzji zostanie otwarty.\n\n"
           f"**Kroki:**\n\n{steps}\n\n"
           "**Jak sprawdzić:** PR ma stan „Merged” albo „Closed”, a to zadanie zamyka się samo w ciągu około "
           "30 minut (poza nocną przerwą 01:30–05:00).\n\n"
           f"**Co agent zrobi potem:** {after}")
    if dry:
        print(f"[Linear] {title}\n{ask}")
        return
    ident, _ = linear_issue(title, desc, ask, labels=OWNER_LABELS, key=f"renowacja-jev:{num}")
    print(f"renowacja: PR #{num}: prośba do właściciela {ident}")


def ci_unknown_ask(p, dry):
    """HOM-2317: merge-guard could not read the CI result: a technical block, nothing for the owner to decide.
    Its own key: with the key of the merge ask, this issue would swallow a later merge ask."""
    num, url = p["number"], f"https://github.com/{REPO}/pull/{p['number']}"
    title = f"Renovate: PR #{num} stoi, nieznany wynik CI"
    desc = (f"`merge-guard` nie umie ocenić CI PR-a Renovate „{p['title']}”: {url} (commit {p['head']['sha'][:7]}; "
            "prośbę założył automat `renowacja`, HOM-2317). Przyczyna jest w logu merge-guard w CT 103.")
    ask = ("**Dla właściciela**\n\n"
           f"**Co:** blokada techniczna: `merge-guard` nie umie odczytać wyniku CI aktualizacji „{p['title']}” ({url}).\n\n"
           "**Po co:** dopóki agent nie usunie przyczyny, ten PR stoi w miejscu.\n\n"
           "**Kroki:**\n\n"
           "1. W samym PR-ze niczego nie zmieniaj.\n"
           "2. Jeśli następnego dnia to zadanie nadal jest otwarte: napisz w jego komentarzu „sprawdź”.\n\n"
           "**Jak sprawdzić:** zadanie zamyka się samo, gdy PR ma stan „Merged” albo „Closed”.\n\n"
           "**Co agent zrobi potem:** sprawdzi w logu merge-guard, dlaczego wynik CI jest nieznany, i naprawi przyczynę.")
    if dry:
        print(f"[Linear] {title}\n{ask}")
        return
    ident, _ = linear_issue(title, desc, ask, labels=OWNER_LABELS, key=f"renowacja-jev-ci:{num}")
    print(f"renowacja: PR #{num}: nieznany wynik CI, zadanie {ident}")


def error_ask(p, dry, key):
    """HOM-2225: owner ask for a PR Jev could not score in MAX_TRIES passes. Its own key per head: with the key
    of the Jev ask, the closed issue would swallow a later ask about a score."""
    num, url = p["number"], f"https://github.com/{REPO}/pull/{p['number']}"
    title = f"Renovate: PR #{num} bez oceny (błąd Jev)"
    desc = (f"Automat `renowacja` (HOM-2225) wstrzymał PR Renovate „{p['title']}”: {url}. Jev zwrócił błąd "
            f"w {MAX_TRIES} kolejnych próbach (commit {p['head']['sha'][:7]}), więc nie ocenił informacji o wydaniu.")
    ask = ("**Dla właściciela**\n\n"
           f"**Co:** błąd Jev: aktualizacja „{p['title']}” ({url}) nie dostała oceny w {MAX_TRIES} kolejnych próbach.\n\n"
           "**Po co:** bez oceny Jev ten PR zostanie szkicem i aktualizacja nie wejdzie sama.\n\n"
           "**Kroki:**\n\n"
           f"1. Otwórz PR i przeczytaj przyczynę w komentarzu `renowacja`: {url}\n"
           "2. Jeśli przyczyną jest klucz (HTTP 401, 402 albo 403, brak pliku albo pusty plik klucza): sprawdź klucz "
           "i jego limit na https://openrouter.ai/settings/keys i w razie potrzeby utwórz nowy. Potem w powłoce "
           "Proxmoxa wpisz `pct enter 103`, następnie `su - claude` i zapisz klucz (także ten sam po zmianie "
           "limitu, bo dopiero zapis pliku wznawia próby):\n\n"
           "```bash\n"
           "read -rs -p 'Klucz OpenRouter (Jev): ' H && printf '%s' \"$H\" > ~/.config/homelab/openrouter-jev; "
           "unset H; echo\n"
           "```\n\n"
           "3. Jeśli przyczyna jest inna: napisz ją w komentarzu tego zadania.\n"
           "4. Jeśli aktualizacja ma nie wejść: zamknij PR („Close pull request”).\n\n"
           "**Jak sprawdzić:** w ciągu około 30 minut od zapisania klucza (poza nocną przerwą 01:30–05:00) status "
           f"`{JEV_CONTEXT}` w PR-ze pokazuje wynik liczbowy, a to zadanie zamyka się samo.\n\n"
           "**Co agent zrobi potem:** po zapisaniu klucza automat `renowacja` oceni PR od nowa. Gdy wynik jest "
           "poniżej progu, zdejmie szkic, a gdy nie jest, założy osobną prośbę o decyzję. Przy innej przyczynie "
           "agent ją naprawi i wznowi ocenę.")
    if dry:
        print(f"[Linear] {title}\n{ask}")
        return
    ident, _ = linear_issue(title, desc, ask, labels=OWNER_LABELS, key=key)
    print(f"renowacja: PR #{num}: prośba o błąd Jev {ident}")


def ready_ask(n, p, dry):
    """HOM-2225: Jev scored the PR, but to_ready failed MAX_TRIES times: one more ask in the same issue."""
    num, url = p["number"], f"https://github.com/{REPO}/pull/{p['number']}"
    marker = key_marker(f"renowacja-jev-szkic:{num}:{p['head']['sha'][:12]}")
    if linear_has_comment(n["id"], marker):
        return
    ask = ("**Dla właściciela**\n\n"
           f"**Co:** Jev ocenił już aktualizację „{p['title']}” ({url}) poniżej progu, ale automat {MAX_TRIES} razy "
           "nie zdjął szkicu z PR-a.\n\n"
           "**Po co:** dopóki PR jest szkicem, aktualizacja nie wejdzie.\n\n"
           "**Kroki:**\n\n"
           f"1. Otwórz PR: {url}\n"
           "2. Kliknij „Ready for review” na dole strony.\n\n"
           "**Jak sprawdzić:** PR nie ma oznaczenia „Draft”, a to zadanie zamyka się samo w ciągu około 30 minut "
           "(poza nocną przerwą 01:30–05:00).\n\n"
           "**Co agent zrobi potem:** automat `renowacja` zamknie to zadanie, a PR pójdzie dalej zwykłą drogą.")
    if dry:
        print(f"[Linear {n['identifier']}]\n{ask}")
        return
    linear_comment(n["id"], f"{ask}\n\n{marker}")
    print(f"renowacja: PR #{num}: nadal szkic, prośba do właściciela w {n['identifier']}")


def close_jev_ask(n, num, p, dry, scored=False):
    """The PR is gone (or `scored`: Jev answered after the error ask): note, owner label off, issue Done
    or Canceled (closed without a merge), so it can be archived."""
    end, name = ("scalony", "Done") if p.get("merged") else ("zamknięty bez scalenia", "Canceled")
    if scored:
        end, name = "już oceniony (Jev ocenił informacje o wydaniu)", "Done"
    if dry:
        print(f"(sucho) {n['identifier']}: PR #{num} {end}, zamknąłbym prośbę ({name})")
        return
    states = linear("""query { team(id: "HOM") { states { nodes { id name } } } }""")["team"]["states"]["nodes"]
    release_ask(n, f"ℹ️ `renowacja`: PR #{num} jest {end}, więc ta prośba nie czeka na właściciela. "
                   f"Zamykam zadanie.", f"renowacja-jev-koniec:{num}",
                stateId=next(s["id"] for s in states if s["name"] == name))
    print(f"renowacja: {n['identifier']}: PR #{num} {end}, prośba zamknięta")


def prosby_jev(state, dry):
    """HOM-2199, HOM-2221: one owner ask per PR that Jev ever stopped or merge-guard leaves to the
    owner, until that PR is merged or closed. HOM-2225: one ask per PR whose Jev error ran out of tries.
    Linear and GitHub are read again every pass, so whatever failed is retried. Fail-soft per PR."""
    try:
        nodes = open_asks(JEV_ASKS)
        asks = {int(m[1]): n for n in nodes if (m := re.search(JEV_ASK_MARKER + r"(\d+)`", n["description"]))}
        errors = {int(m[2]): (n, m[1]) for n in nodes  # (issue, its key: the head may have changed since)
                  if (m := re.search(r"agent-key: (renowacja-jev-blad:(\d+):\w+)`", n["description"]))}
        blocked = {int(m[1]): n for n in nodes if (m := re.search(JEV_ASKS + r"-ci:(\d+)`", n["description"]))}
    except Exception as e:  # noqa: BLE001 — the PR stays a draft with its comment; next pass retries
        print(f"renowacja: prośby o PR-y Renovate pominięte ({type(e).__name__}: {str(e)[:200]})",
              file=sys.stderr)
        return
    held = {int(k) for k, v in state.get("jev", {}).items() if v.get("stop") or v.get("wynik") == "stop"}
    held |= {k for k, n in asks.items() if "HOM-2199" in n["description"]}  # a Jev ask stays a Jev ask
    failing = {int(k): v for k, v in state.get("jev", {}).items() if v.get("wynik") == "blad" and int(k) not in held}
    try:
        opened = {p["number"] for p in gh(f"repos/{REPO}/pulls?state=open&per_page=100")
                  if (p.get("user") or {}).get("login") == BOT}
        state["jev_prosby"] = {k: v for k, v in state.get("jev_prosby", {}).items() if int(k) in opened}
    except Exception as e:  # noqa: BLE001 — Jev asks and closing go on; next pass lists again
        opened = set()
        print(f"renowacja: lista PR-ów Renovate nieodczytana ({type(e).__name__}: {str(e)[:200]})",
              file=sys.stderr)
    for num in sorted(held | set(asks) | set(errors) | set(blocked) | set(failing) | opened):
        try:
            p = gh(f"repos/{REPO}/pulls/{num}")
            if p["state"] == "closed":
                for n in filter(None, (asks.get(num), blocked.get(num), errors.get(num, (None,))[0])):
                    close_jev_ask(n, num, p, dry)
                continue
            if num in errors:
                n, key = errors[num]
                e = state.get("jev", {}).get(str(num), {})
                scored = e.get("wynik") == "ok" and e["sha"] == p["head"]["sha"]  # jev_pass may have failed after a push
                if num in held or (scored and not p.get("draft")):  # held: the Jev ask below takes over
                    close_jev_ask(n, num, p, dry, scored=True)
                else:
                    if scored and e.get("szkic", 0) < MAX_TRIES:  # jev_pass tried once; the ask stays while a draft
                        e["szkic"] = e.get("szkic", 0) + 1
                        if not dry:
                            save(state)
                        to_ready(p, dry)
                    elif scored:
                        ready_ask(n, p, dry)
                    elif not linear_has_comment(n["id"], key_marker(key)):
                        error_ask(p, dry, key)
                    continue
            if num in failing:  # the merge-guard ask waits for the score or for the end of the tries
                if failing[num].get("proby", 0) >= MAX_TRIES and failing[num]["sha"] == p["head"]["sha"]:
                    error_ask(p, dry, f"renowacja-jev-blad:{num}:{failing[num]['sha'][:12]}")
                continue
            if num not in asks or not linear_has_comment(asks[num]["id"], key_marker(f"renowacja-jev:{num}")):
                jev_ask(p, dry) if num in held else wait_ask(p, dry, state)
        except Exception as e:  # noqa: BLE001 — one PR never stops the others or the deploys
            print(f"renowacja: PR #{num}: prośba do właściciela nie wyszła ({type(e).__name__}: {str(e)[:200]})",
                  file=sys.stderr)


# --- one pass ---------------------------------------------------------------------------------
def load():
    try:
        with open(os.path.join(STATE_DIR, "stan.json"), encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return {"ostatni": None, "czeka": {}, "wstrzymane": {}}


def save(state):
    os.makedirs(STATE_DIR, exist_ok=True)
    path = os.path.join(STATE_DIR, "stan.json")
    with open(path + ".tmp", "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False, indent=1)
    os.replace(path + ".tmp", path)


def in_window(now):
    return WINDOW[0] <= now.time() < WINDOW[1]


def provenance(e):
    """HOM-1192: an entry queued before the flags: classify its commits by SHA; on a GitHub error it stays unknown."""
    try:
        cs = [gh(f"repos/{REPO}/commits/{sha}") for sha in e["commits"]]
    except (Fail, OSError, subprocess.SubprocessError, ValueError):  # timeout, no gh, bad JSON: retry next pass
        return
    e["inne"] = any(not is_renovate(c) for c in cs)
    e["renovate"] = any(is_renovate(c) for c in cs)
    e["rprs"] = [n for c in cs if is_renovate(c) for n in [pr_number(c["commit"]["message"])] if n]


def collect(commits, pending):
    """Merge new commits into pending: {stack: {prs, commits, files[, inne, renovate]}}. `inne`: at
    least one commit is not Renovate's (HOM-582), `renovate`: at least one is; those count only for dirs with a deploy pipeline."""
    for e in pending.values():
        if e["commits"] and "renovate" not in e:
            provenance(e)
    for c in commits:
        bot = is_renovate(c)
        files = [f["filename"] for f in gh(f"repos/{REPO}/commits/{c['sha']}").get("files", [])]
        pr = pr_number(c["commit"]["message"])
        for stack in sorted({stos_z_sciezki(f) for f in files} - {None}):
            if not bot and stack not in SCALENIA | KOMPONENTY | set(RECZNE):
                continue
            e = pending.setdefault(stack, {"prs": [], "commits": [], "files": []})
            if pr and pr not in e["prs"]:
                e["prs"].append(pr)
            if not (e["commits"] and "renovate" not in e):  # unresolved legacy entry: provenance() flags all its SHAs later
                e.setdefault("renovate", False)
                e["inne" if not bot else "renovate"] = True
                if bot and pr and pr not in e.setdefault("rprs", []):
                    e["rprs"].append(pr)
            e["commits"].append(c["sha"])
            e["files"] = sorted(set(e["files"]) | {f for f in files
                                                   if stos_z_sciezki(f) == stack})
    return pending


def main_stacks(head):
    """Stacks with a file on main at `head`; None unless main was read whole (HOM-2203)."""
    try:
        tree = gh(f"repos/{REPO}/git/trees/{head}?recursive=1")
        if tree["truncated"]:
            raise Fail("drzewo ucięte")
        found = {stos_z_sciezki(x["path"]) for x in tree["tree"] if x["type"] == "blob"} - {None}
        if not found:
            raise Fail("drzewo bez stosów")
        return found
    except (Fail, OSError, subprocess.SubprocessError, ValueError, KeyError, TypeError) as e:
        print(f"renowacja: drzewo main nieodczytane ({type(e).__name__}: {e}); kolejka bez zmian", file=sys.stderr)
        return None


def wdroz(stack, renovate=False):
    """(exit code, output) of wdroz.py. Killed at WDROZ_TIMEOUT (its own budget failed, HOM-1241):
    state unknown, reported as a smoke ❌ (issue + hold), never retried into a second deploy."""
    try:
        r = subprocess.run([sys.executable, "-I", os.path.join(HERE, "wdroz.py"), *(["--renovate"] if renovate else []), stack],
                           capture_output=True, text=True, timeout=WDROZ_TIMEOUT)
    except subprocess.TimeoutExpired as e:
        part = "".join(x.decode(errors="replace") if isinstance(x, bytes) else x
                       for x in (e.stdout, e.stderr) if x)  # POSIX gives the partial output as bytes
        return 1, f"{part.strip()}\n{KILLED}: sprawdź `ssh pve-op recent 10` i `ssh pve-op app-diff {stack}`"
    return r.returncode, ((r.stdout or "") + (r.stderr or "")).strip()


def block(out):
    out = out if len(out) <= OUT_LIMIT else "…\n" + out[-OUT_LIMIT:]
    return f"\n\n<details><summary>wdroz.py</summary>\n\n```\n{out}\n```\n</details>"


def rollback_state(out):
    """'ok' (the rollback restored the old files), 'failed' (the host runs the new ones), None."""
    if KILLED in out or UNKNOWN_STATE in out:  # a rollback cut short proves nothing
        return None
    if ROLLBACK_FAILED in out:
        return "failed"
    return "ok" if ROLLED in out else None


def stack_key(prefix, stack, entry):
    """Business key of one update of `stack`: its newest commit (HOM-548)."""
    sha = (entry.get("commits") or ["bez-commita"])[-1][:12]
    return f"{prefix}:{stack}:{sha}"


def rollback_op(stack):
    """wdroz.py's rollback operation for `stack` (components: deploy-rollback, HOM-581)."""
    return "deploy-rollback" if stack in KOMPONENTY else "app-rollback"


def host_of(stack):
    return "na hoście komponentu" if stack in KOMPONENTY else "w CT 101"


def left_migrated(stack, out):
    """wdroz.py left the new version on a database it may have migrated, or was killed after the
    pre-deploy dump: the old version must not be advised or restored (HOM-1990, HOM-2059)."""
    return LEFT in out or (KILLED in out and f"wdroz: dump {stack}: " in out)


def fail_report(stack, entry, out, head, dry):
    if left_migrated(stack, out):  # wdroz.py has asked the owner already: hold on that issue
        asked = LEFT_ASK.search(out)
        return (*asked.groups(), None) if asked else (
            NO_ISSUE, "(zadania nie ma, Linear niedostępny albo `wdroz.py` przerwany: agent zakłada je "
                      "ręcznie i wpisuje do stan.json `wstrzymane`)", None)
    prs = ", ".join(f"#{n}" for n in entry["prs"]) or "(bez numeru PR)"
    state = rollback_state(out)
    rolled = state == "ok"
    unknown = KILLED in out or UNKNOWN_STATE in out
    cut = (f"`wdroz.py` przerwany po {WDROZ_TIMEOUT} s" if KILLED in out
           else "`pve-op` nie odpowiedział w limicie SSH")
    try:
        revert = revert_pr(stack, entry, head, dry) if rolled else None
    except Fail as e:
        revert, out = None, out + f"\nrenowacja: PR cofający się nie udał: {e}"
    gh_url = f"https://github.com/{REPO}/pull"
    src = "Wdrożenie" if entry.get("inne") else "Renovate"
    title = f"{src}: {stack} po {'scaleniu' if entry.get('inne') else 'aktualizacji'} {prs} " \
            f"nie przeszedł testu działania"
    desc = (f"Automat `renowacja` (HOM-213, HOM-582) wdrożył "
            f"{'scalenia' if entry.get('inne') else 'aktualizacje Renovate'} {prs} `{stack}`. "
            + (f"{cut}: stan nieznany, sprawdź `ssh pve-op recent 10`. " if unknown
               else "Test działania miał ❌. ")
            + (f"`{rollback_op(stack)}` przywrócił poprzednie pliki {host_of(stack)}. "
               if rolled else
               f"`{rollback_op(stack)}` się nie udał: {host_of(stack)} działa nowa wersja. "
               if state == "failed" else "" if unknown else
               "Wycofania nie było (nic nowego nie wdrożono albo stos był zepsuty wcześniej). ")
            + (f"PR cofający wersję w repo: {revert}. " if revert else
               f"PR cofającego nie ma: `main` zgadza się z tym, co działa {host_of(stack)}. "
               if state == "failed" else
               "PR cofającego nie ma: stan po przerwaniu jest nieznany. " if unknown else
               "PR cofającego nie ma (kilka commitów albo pliki zmieniły się później). ")
            + f"Kolejne scalenia `{stack}` czekają z wdrożeniem, aż to zadanie będzie zamknięte."
            + "\n\n+++ Agent notes\n\n```\n" + out[-OUT_LIMIT:] + "\n```\n\n+++")
    steps = (f"1. Przejrzyj wynik testu pod PR-em: {gh_url}/{entry['prs'][0]}\n" if entry["prs"]
             else "1. Przejrzyj opis tego zadania.\n")
    steps += (f"2. Scal PR cofający: {revert}\n" if revert and not dry else
              "2. Zdecyduj: agent naprawi stos na nowej wersji albo przywróci starą ręcznie "
              "(PR cofający + wdrożenie); napisz to w komentarzu.\n" if state == "failed" else
              "2. Zdecyduj: zostaw starą wersję (agent przygotuje PR cofający) albo zleć "
              "agentowi naprawę.\n")
    steps += ("3. Jeśli ta wersja ma zostać pominięta na stałe, napisz to w komentarzu: agent "
              "doda regułę w `renovate.json`.\n")
    ask = ("**Dla właściciela**\n\n"
           f"**Co:** aktualizacja `{stack}` ({prs}) nie przeszła testu działania"
           + (f" i została wycofana {host_of(stack)}.\n\n" if rolled else
              f"; wycofanie się nie udało, więc {host_of(stack)} działa nowa wersja (może nie "
              f"działać poprawnie).\n\n" if state == "failed" else
              f"; {cut}, stan stosu jest nieznany.\n\n" if unknown else
              "; nic nie wycofano (stos mógł być zepsuty już wcześniej).\n\n")
           + f"**Po co:** żeby `main` zgadzał się z tym, co działa, a automat znów wdrażał "
           f"aktualizacje `{stack}`.\n\n**Kroki:**\n\n{steps}\n"
           f"**Jak sprawdzić:** kafelek „Testy działania” na Homepage pokazuje `{stack}` bez ❌.\n\n"
           f"**Co agent zrobi potem:** naprawi albo przypnie wersję i zamknie to zadanie; wtedy "
           f"automat wznowi wdrożenia `{stack}`.")
    if dry:
        print(f"[Linear] {title}\n{ask}")
        return "HOM-?", "(sucho)", revert
    try:
        ident, url = linear_issue(title, desc, ask, key=stack_key("renowacja", stack, entry))
    except (Fail, OSError, urllib.error.URLError, KeyError, ValueError) as e:
        print(f"renowacja: zadanie w Linear nie powstało ({e}); {stack} wstrzymany jako "
              f"{NO_ISSUE}", file=sys.stderr)
        ident, url = NO_ISSUE, (f"(Linear niedostępny, zadania nie ma: agent zakłada je ręcznie "
                                f"i wpisuje do stan.json `wstrzymane`)")
    return ident, url, revert


def one_pass(now, dry=False):
    state = load()
    if in_window(now):
        print(f"renowacja: okno backupu ({now:%H:%M}), nic nie robię")
        return 0
    for stack, ident in list(state["wstrzymane"].items()):
        if ident == NO_ISSUE:
            print(f"renowacja: {stack} wstrzymany bez zadania w Linear (stan.json)",
                  file=sys.stderr)
            continue
        try:
            if not linear_open(ident):
                print(f"renowacja: {ident} zamknięte, wznawiam {stack}")
                del state["wstrzymane"][stack]
        except (Fail, OSError, urllib.error.URLError, KeyError) as e:
            print(f"renowacja: stan {ident} nieznany ({e}); {stack} nadal wstrzymany",
                  file=sys.stderr)
    zamknij_prosby(dry)
    try:
        jev_pass(state, dry)
    except Fail as e:  # GitHub down: no statuses this pass, deploys go on as before
        print(f"renowacja: Jev/informacje o wydaniu pominięte ({e})", file=sys.stderr)
    prosby_jev(state, dry)
    commits, head = new_commits(state["ostatni"])
    pending = collect(commits, state["czeka"])
    state["ostatni"] = head
    if not dry:
        save(state)  # commits are now in "czeka": a crash below does not lose them
    on_main = main_stacks(head) if pending else None
    for stack in sorted(set(pending) - on_main if on_main else ()):  # HOM-2203: nothing left to deploy
        print(f"renowacja: {stack}: nie ma go już w main, wypada z kolejki")
        gone = pending.pop(stack)
        if not dry:
            save(state)  # before the comments: a cut pass must not repeat them
        for pr in gone["prs"]:
            comment(pr, f"ℹ️ `renowacja`: `{stack}` bez automatycznego wdrożenia: stosu nie ma już w `main`, "
                        f"więc nie ma czego wdrażać.", dry)
    done = []  # (stack, prs, wdroz.py output) deployed this pass: drift confirms them below
    wynik, prs_of = {}, {}  # stack → "wdrozony" | "wycofany" (else no label); stack → its PRs
    for stack, entry in sorted(pending.items(), key=lambda kv: order(kv[0])):
        prs = entry["prs"]
        prs_of[stack] = prs
        t = clock()
        if not dry and (in_window(t) or in_window(t + LEAD) or t - now >= PASS_BUDGET):
            print(f"renowacja: {t:%H:%M}, za blisko okna backupu albo przebieg za długi; "
                  f"{', '.join(sorted(pending))} czekają na następny przebieg")
            break
        if stack in state["wstrzymane"]:
            ident = state["wstrzymane"][stack]
            for pr in prs:
                comment(pr, f"⏸️ `renowacja`: `{stack}` wstrzymany do zamknięcia {ident} "
                            f"(poprzednia aktualizacja nie przeszła testu działania). "
                            f"Nie wdrażam.", dry)
            del pending[stack]
            continue
        if entry["commits"] and "renovate" not in entry:  # HOM-1192: provenance lookup failed, retry next pass
            entry["proby"] = entry.get("proby", 0) + 1
            print(f"renowacja: {stack}: pochodzenie wpisu nieznane (GitHub), próba "
                  f"{entry['proby']}/{MAX_TRIES}", file=sys.stderr)
            if entry["proby"] < MAX_TRIES:
                continue
            entry["renovate"], entry["proby"] = True, 0  # conservative: count Renovate in, as tryb() does without the key
        if stack == "zdrowie":
            entry["grafana_ok"] = grafana_bez_zmian()  # fresh every pass, never trusted from stan.json
        how, why = tryb(stack, entry)
        if how == "wlasciciel":
            try:
                ident, url = owner_ask(stack, entry, why, dry)
                tail = f"Czeka na właściciela. Zadanie: {url}."
            except (Fail, OSError, urllib.error.URLError, KeyError, ValueError) as e:
                entry["proby"] = entry.get("proby", 0) + 1
                print(f"renowacja: {stack}: zadanie dla właściciela nie powstało ({e}), próba "
                      f"{entry['proby']}/{MAX_TRIES}", file=sys.stderr)
                if entry["proby"] < MAX_TRIES:
                    if not dry:
                        save(state)
                    continue
                tail = (f"Zadanie dla właściciela nie powstało po {MAX_TRIES} próbach (Linear "
                        f"niedostępny): agent zakłada je ręcznie.")
            for pr in prs:
                comment(pr, f"ℹ️ `renowacja`: `{stack}` bez automatycznego wdrożenia: {why}. "
                            + tail, dry)
            del pending[stack]
            continue
        if how == "komentarz":
            tail = batch_tail(stack, entry, why, "", dry)
            if tail is None:  # Linear down: the agent's merge must not leave the queue unseen
                if not dry:
                    save(state)
                continue
            for pr in prs:
                comment(pr, f"ℹ️ `renowacja`: `{stack}` bez automatycznego wdrożenia: {why}. "
                            f"Wdrożenie ręczne: .ai/platform/services/smoke/kod/README.md, „Procedura wdrożenia "
                            f"(agent)”." + tail, dry)
            del pending[stack]
            continue
        if dry:
            print(f"(sucho) wdroz.py {stack} dla {prs}")
            continue
        rc, out = wdroz(stack, entry.get("renovate", True))
        print(f"== {stack}: wdroz.py kod {rc}\n{out}")
        if rc == 0:
            done.append((stack, prs, out, clock()))
            wynik[stack] = "wdrozony"
        elif rc == MANUAL_FILES:
            why = "zmienione pliki poza docker-compose.yml czekają (`pve-op app-diff`)"
            tail = batch_tail(stack, entry, why, out, dry)
            if tail is None:
                save(state)
                continue
            for pr in prs:
                comment(pr, f"ℹ️ `renowacja`: `{stack}` bez automatycznego wdrożenia: {why}. Wdrożenie "
                            f"ręczne: .ai/platform/services/smoke/kod/README.md, „Procedura wdrożenia (agent)”." + tail, dry)
        elif rc == 1:
            ident, url, revert = fail_report(stack, entry, out, head, dry)
            state["wstrzymane"][stack] = ident
            save(state)  # a failing PR comment below must not lose the hold
            if rollback_state(out) == "ok":
                wynik[stack] = "wycofany"
            for pr in prs:
                comment(pr, f"❌ `renowacja`: `{stack}` po wdrożeniu nie przeszedł testu "
                            f"działania" + {"ok": f", wycofany {host_of(stack)}",
                                            "failed": f", wycofanie się nie udało: "
                                                      f"{host_of(stack)} działa nowa wersja"
                                            }.get(rollback_state(out), "")
                            + (", niczego nie cofnięto: baza mogła już migrować, więc nie uruchamiaj "
                               "`app-rollback` ani starego obrazu" if left_migrated(stack, out) else "")
                            + f". Zadanie: {url}" + (f", PR cofający: {revert}" if revert else "")
                            + "." + block(out), dry)
        else:
            entry["proby"] = entry.get("proby", 0) + 1
            print(f"renowacja: {stack}: wdroz.py kod {rc} (nie wynik smoke: pve-op zajęty, "
                  f"odmowa albo błąd wdrożenia), próba {entry['proby']}/{MAX_TRIES}",
                  file=sys.stderr)
            if entry["proby"] < MAX_TRIES:
                if not dry:
                    save(state)
                continue
            try:
                ident, url = ("HOM-?", "(sucho)") if dry else linear_issue(
                        f"{'Wdrożenie' if entry.get('inne') else 'Renovate'}: nie udało się "
                        f"wdrożyć {stack} ({', '.join(f'#{n}' for n in prs)})",
                    f"Automat `renowacja` (HOM-213) {MAX_TRIES} razy nie wdrożył `{stack}` "
                    f"(wdroz.py kod {rc}: to nie wynik testu działania). Agent: sprawdzić "
                    f"`ssh pve-op recent 10` i `ssh pve-op app-diff {stack}`, wdrożyć ręcznie "
                    f"przez `wdroz.py`.\n\n+++ Agent notes\n\n```\n{out[-OUT_LIMIT:]}\n```\n\n+++",
                    labels=AGENT_LABELS, key=stack_key("renowacja-proby", stack, entry))
            except (Fail, OSError, urllib.error.URLError, KeyError, ValueError) as e:
                print(f"renowacja: {stack}: zadanie w Linear nie powstało ({e}); stos zostaje "
                      f"w kolejce, następny przebieg spróbuje znowu", file=sys.stderr)
                save(state)
                continue
            for pr in prs:
                comment(pr, f"⚠️ `renowacja`: `{stack}` niewdrożony po {MAX_TRIES} próbach "
                            f"(kod {rc}, nie wynik testu). Zadanie: {url}." + block(out), dry)
        del pending[stack]
        save(state)
    state["czeka"] = pending
    for stack, entry in pending.items():  # still waiting (pve-op busy, window): no wdrożone yet
        prs_of.setdefault(stack, entry["prs"])
    if not dry:
        save(state)
    confirm(done, wynik, prs_of, dry)
    return 0


def agent_issue(stack, entry, why, out):
    """HOM-1256: agent issue (labels and call as after MAX_TRIES) for a batch left undeployed:
    mixed, or Renovate-only with files besides docker-compose.yml (HOM-1524)."""
    prs = ", ".join(f"#{n}" for n in entry["prs"]) or "(bez numeru PR)"
    return linear_issue(
        f"Wdrożenie: {stack} ({prs}) czeka na agenta",
        f"Automat `renowacja` (HOM-1256) nie wdrożył `{stack}`: {why}. "
        + ("W tej partii jest też scalenie spoza Renovate, więc" if entry.get("inne") else
           "Zmiany Renovate poza docker-compose.yml wdraża agent, a")
        + f" nikt go jeszcze nie wdrożył. Agent: przejrzeć "
        f"`ssh pve-op app-diff {stack}` i wdrożyć ręcznie przez `wdroz.py {stack}` "
        f"(.ai/platform/services/smoke/kod/README.md, „Procedura wdrożenia (agent)”)."
        + (f"\n\n+++ Agent notes\n\n```\n{out[-OUT_LIMIT:]}\n```\n\n+++" if out else ""),
        labels=AGENT_LABELS, key=stack_key("renowacja-partia", stack, entry))


def batch_tail(stack, entry, why, out, dry):
    """HOM-1256 A1: end of the PR comment for an undeployed batch. A mixed batch (agent merge +
    Renovate) also gets an agent issue, and so does a Renovate-only batch of an AUTO stack with files
    besides docker-compose.yml (HOM-1524); None = Linear down, the batch stays queued (MAX_TRIES)."""
    mixed = entry.get("inne") and entry.get("renovate")
    lokalne = (not entry.get("inne") and entry.get("renovate", True)
               and (entry.get("grafana_ok")  # HOM-1625: zdrowie without Grafana never asks the owner
                    or stack in AUTO and any(not f.endswith("/docker-compose.yml") for f in entry["files"])))
    if not (mixed or lokalne):
        return ""
    kto, co = (("scalenie spoza Renovate w tej partii",) * 2 if mixed else  # (who waits, whom the agent deploys)
               (f"aktualizacja `{stack}`", f"aktualizację `{stack}`"))
    try:
        _, url = ("HOM-?", "(sucho)") if dry else agent_issue(stack, entry, why, out)
    except (Fail, OSError, urllib.error.URLError, KeyError, ValueError) as e:
        entry["proby"] = entry.get("proby", 0) + 1
        print(f"renowacja: {stack}: zadanie dla agenta nie powstało ({e}), próba "
              f"{entry['proby']}/{MAX_TRIES}", file=sys.stderr)
        if entry["proby"] < MAX_TRIES:
            return None
        return (f" Zadanie dla agenta nie powstało po {MAX_TRIES} próbach (Linear niedostępny): "
                f"{co} wdraża agent ręcznie.")
    return f" {kto[0].upper()}{kto[1:]} czeka na wdrożenie przez agenta. Zadanie: {url}."


def order(stack):
    """Stacks first, then host components, `smoke` (this script's own component) last."""
    return (stack == "smoke", stack in KOMPONENTY, stack)


BACKUP = {"beets": "`library.db` i plików muzyki z tagami, które import przepisuje (sprawdzi, że da się je odtworzyć)",
          "paperless": "bazy i plików dokumentów"}


GRAFANA_COMPOSE = ".ai/modules/zdrowie/kod/docker-compose.yml"
GRAFANA = "zdrowie-grafana-1"


def images_at(compose, ref):
    """Every `image:` of a compose file at `ref`; raises on a failed read."""
    f = gh(f"repos/{REPO}/contents/{compose}?ref={ref}")
    return re.findall(r"^\s*image:\s*([^\s\"']+)", base64.b64decode(f["content"]).decode(), re.M)


def grafana_w_repo(ref):
    """grafana/grafana images in zdrowie's compose file at `ref` (HOM-1625); raises on a failed read."""
    return [i for i in images_at(GRAFANA_COMPOSE, ref) if i.startswith("grafana/grafana")]


def grafana_bez_zmian():
    """HOM-1625: True only when the running Grafana has main's image, so app-deploy of zdrowie cannot
    migrate its database (the deployed state, not the commit diff: an older undeployed Grafana update
    would ride along). Any doubt = False."""
    import smoke
    try:
        main = grafana_w_repo("main")
    except (Fail, OSError, subprocess.SubprocessError, ValueError, KeyError) as e:
        print(f"renowacja: obraz Grafany nieznany ({e})", file=sys.stderr)
        return False
    running = smoke.obraz(GRAFANA)
    return running is not None and main == [running]


def tryb(stack, entry):
    """The one branching (HOM-1192): ("wdroz", None) deploy with smoke and rollback,
    ("wlasciciel", why) owner issue + PR comment, ("komentarz", why) PR comment only."""
    inne = entry.get("inne")  # HOM-582: a merge that is not only Renovate's
    if stack == "zdrowie" and entry.get("grafana_ok") and entry.get("renovate", True):  # HOM-1625
        other = [f for f in entry["files"] if not f.endswith("/docker-compose.yml")]
        if inne or other:
            return "komentarz", "aktualizacja bez Grafany, ale z plikami poza docker-compose.yml lub z innym scaleniem"
        return "wdroz", None
    if stack in RECZNE:
        # the agent's own merge alone, or a night-only component, is the agent's to deploy; a Renovate PR in the batch still gets the owner ask
        return ("komentarz" if (inne and entry.get("renovate") is False) or stack in KOMPONENTY
                else "wlasciciel"), RECZNE[stack]
    renovate = entry.get("renovate", True)  # no key = queued before HOM-1192, provenance unknown: count Renovate in
    other = [f for f in entry["files"] if not f.endswith("/docker-compose.yml")]
    if stack in AUTO and renovate and other:  # also in a batch with the agent's merge
        return "komentarz", (f"zmienione pliki poza docker-compose.yml ({', '.join(other)}): "
                             f"obraz budowany lokalnie, automat wdraża tylko docker-compose.yml")
    if inne and renovate and stack in (SCALENIA - AUTO) | KOMPONENTY:  # Renovate's part has no pipeline here
        return "komentarz", "w partii jest aktualizacja Renovate stosu lub komponentu, który po Renovate wdraża agent"
    if inne and (stack in SCALENIA or stack in KOMPONENTY):
        return "wdroz", None
    if stack in AUTO:  # Renovate only: compose file, as before HOM-1192
        return "wdroz", None
    if stack in SCALENIA:
        return "komentarz", "stos poza automatem Renovate: wdraża go agent po scaleniu"
    if stack in KOMPONENTY:
        return "komentarz", "komponent hosta: renowacja wdraża go tylko po scaleniach spoza Renovate"
    return "komentarz", "brak potoku `app-deploy` (stos poza `[apps]` w pve-op)"


def grafana_backup(sha):
    """HOM-1613 A2: the commands of the zdrowie ask: copy `grafana-dane` before the deploy, restore it."""
    copy = f"grafana-dane.pre-{sha}.tar.gz"
    return ("\n\nKopia bazy Grafany, przed wdrożeniem:\n\n```\n"
            f"ssh docker 'cd /opt/zdrowie && docker compose stop grafana && {{ (umask 077; "
            f"tar -czpf {copy} grafana-dane); rc=$?; docker compose start grafana; exit $rc; }}'\n```\n\n"
            "Przywrócenie, gdy nowa Grafana nie działa (mogła już zmienić bazę). `app-rollback` tylko "
            "wtedy, gdy `wdroz.py` sam nie wycofał wersji:\n\n```\n"
            f"ssh docker 'cd /opt/zdrowie && docker compose stop grafana && mv grafana-dane grafana-dane.po-{sha} "
            f"&& tar -xzpf {copy}'\n"
            "ssh pve-op app-rollback zdrowie\n"
            "ssh docker 'cd /opt/zdrowie && docker compose up -d grafana'\n```")


ASK_MARKER = "agent-key: renowacja-reczne:"


def zamknij_prosby(dry):
    """HOM-1613 A3: an open `renowacja-reczne` ask whose stack `ssh pve-op drift` now shows equal to
    main (deployed by hand or by a later pass) gets a note and loses the owner label. Fail-soft."""
    try:
        nodes = open_asks(ASK_MARKER, labels={"some": {"name": {"eq": OWNER_LABELS[0]}}})
        asks = [(n, m[1]) for n in nodes
                if (m := re.search(ASK_MARKER + r"([\w-]+):", n.get("description") or ""))]
        if not asks:
            return
        states = drift_states()
        for n, stack in asks:
            if states.get(stack) != "ok":
                continue
            if dry:
                print(f"(sucho) {n['identifier']}: `{stack}` zgodny z main, zdjąłbym {OWNER_LABELS[0]}")
                continue
            release_ask(n, f"ℹ️ `renowacja`: `{stack}` jest już zgodny z `main` (kontrola dryfu), więc ta "
                           f"prośba nie czeka na właściciela. Zdejmuję etykietę `{OWNER_LABELS[0]}`; zadanie "
                           f"można zamknąć.", f"renowacja-wdrozone:{n['identifier']}")
            print(f"renowacja: {n['identifier']}: {stack} zgodny z main, etykieta właściciela zdjęta")
    except Exception as e:  # noqa: BLE001 — bookkeeping only: it never stops the deploys of the pass
        print(f"renowacja: otwarte prośby o wdrożenie niesprawdzone ({type(e).__name__}: {str(e)[:200]})",
              file=sys.stderr)


def owner_ask(stack, entry, why, dry):
    """Linear issue `czeka-na-właściciela` with the ask for a RECZNE update; (ident, url)."""
    prs = ", ".join(f"#{n}" for n in entry["prs"]) or "(bez numeru PR)"
    title = f"Renovate: wdrożenie {stack} ({prs}) czeka na właściciela"
    desc = (f"Automat `renowacja` (HOM-1192) nie wdraża `{stack}` sam: {why}. Scalone "
            f"aktualizacje Renovate: {prs}. Do wdrożenia kontrola dryfu pokazuje `{stack}` "
            f"jako niezgodny z `main`.")
    read = (f"1. Przeczytaj informacje o wydaniu pod PR-em: "
            f"https://github.com/{REPO}/pull/{(entry.get('rprs') or entry['prs'])[0]}\n" if entry["prs"] else
            "1. Przeczytaj informacje o wydaniu w opisie PR-a Renovate.\n")
    copy = BACKUP.get(stack, "bazy")
    how = (f"zrobi kopię {copy}, wdroży `{stack}` przez `wdroz.py {stack}` (test działania, wycofanie przy ❌)"
           if not TRYBY.get(stack, {}).get("migrates") else   # HOM-1990
           f"wdroży `{stack}` przez `wdroz.py {stack}`: skrypt zrobi kopię {copy}, a przy ❌ po migracji bazy "
           f"nic nie wycofa sam, tylko zapyta Cię o odtworzenie z tej kopii")
    ask = ("**Dla właściciela**\n\n"
           f"**Co:** aktualizacja `{stack}` ({prs}) jest scalona, ale niewdrożona: {why}.\n\n"
           f"**Po co:** automat celowo nie wdraża `{stack}`; bez decyzji stos zostaje na starej "
           f"wersji, a `main` się z nim nie zgadza.\n\n"
           f"**Kroki:**\n\n{read}"
           f"2. Napisz w komentarzu tego zadania, kiedy agent ma wdrożyć `{stack}`, albo że tę "
           f"wersję trzeba pominąć (agent doda regułę w `renovate.json`).\n\n"
           f"**Jak sprawdzić:** po wdrożeniu kafelek „Testy działania” na Homepage pokazuje "
           f"`{stack}` bez ❌, a agent wpisze tu wynik.\n\n"
           f"**Co agent zrobi potem:** w ustalonym czasie {how}. Potem wpisze wynik i zamknie "
           f"zadanie.")
    if stack == "zdrowie":
        ask += grafana_backup((entry.get("commits") or ["bez-commita"])[-1][:12])
    if dry:
        print(f"[Linear] {title}\n{ask}")
        return "HOM-?", "(sucho)"
    return linear_issue(title, desc, ask, labels=OWNER_LABELS,
                        key=stack_key("renowacja-reczne", stack, entry))


def drift_states():
    """{name: state} from one `ssh pve-op drift json` (drift.fetch: retries while pve-op is busy)."""
    if HERE not in sys.path:
        sys.path.insert(0, HERE)
    import drift
    return {c.get("name"): c.get("state") for c in drift.fetch().get("components", [])}


def confirm(done, wynik, prs_of, dry):
    """HOM-582: drift check after this pass's deploys, a comment per deployed stack, then one
    deploy label per PR over all its dirs of this pass (pr_label)."""
    states, err = {}, None
    if done:
        try:
            states, err = ({}, "(sucho)") if dry else (drift_states(), None)
        except Exception as e:  # noqa: BLE001 — drift unreadable: deploy stands, label stays
            states, err = {}, f"{type(e).__name__}: {str(e)[:200]}"
    for stack, prs, out, when in done:
        st = states.get(stack)
        if st == "ok":
            note = "kontrola dryfu: zgodny z `main`"
        elif err:
            note = f"kontrola dryfu nie odpowiedziała ({err}), etykieta `{DO_WDROZENIA}` zostaje"
        else:
            note = (f"kontrola dryfu: stan `{st or 'brak'}` zamiast `ok`, etykieta "
                    f"`{DO_WDROZENIA}` zostaje (sprawdzi agent albo dzienna kontrola dryfu)")
        print(f"renowacja: {stack}: {note}")
        for pr in prs:
            comment(pr, f"{'✅' if st == 'ok' else '⚠️'} `renowacja`: `{stack}` wdrożony, test "
                        f"działania bez ❌ ({when:%Y-%m-%d %H:%M}); {note}." + block(out), dry)
    for pr in sorted({n for prs in prs_of.values() for n in prs}):
        label = pr_label([s for s, prs in prs_of.items() if pr in prs], wynik, states)
        if label:
            set_label(pr, label, dry)


def pr_label(dirs, wynik, states):
    """`wycofane` when any dir of the PR was rolled back, `wdrożone` when every dir was deployed
    and drift says `ok`, else None (`do-wdrożenia` stays)."""
    if any(wynik.get(d) == "wycofany" for d in dirs):
        return WYCOFANE
    if dirs and all(wynik.get(d) == "wdrozony" and states.get(d) == "ok" for d in dirs):
        return WDROZONE
    return None


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--sucho", action="store_true", help="dry run: change nothing")
    a = ap.parse_args(argv)
    try:
        return one_pass(clock(), dry=a.sucho)
    except (Fail, OSError, ValueError, subprocess.TimeoutExpired) as e:
        print(f"renowacja: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    from pathlib import Path
    repo = next((p for p in Path(__file__).resolve().parents if (p / ".ai").is_dir()), None)
    if repo:  # no repo = an installed copy; in a repo a missing zdalnie.py must crash (HOM-1810)
        sys.path.insert(0, str(repo / ".ai/platform/engine/claude-code/kod"))
        import zdalnie
        zdalnie.tylko_ct103("renowacja.py")
    sys.exit(main())
