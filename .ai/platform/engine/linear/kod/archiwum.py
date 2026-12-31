"""Which closed Linear issues are archived, and the archiving itself (HOM-2192; first rules HOM-984).

Used by the client's `linear archiwizuj-zakonczone` (dry run, or --apply by hand) and by `porzadek`, the
job that runs it. The rules are in ../card.md. Every function takes `client`, the loaded pr-flow/kod/linear
module (or its gql, Fail and TEAM).

A keep reason is `<kind>: <detail>` or just `<kind>`; `porzadek` counts the kinds.
"""
import datetime
import json
import os
import re
import subprocess
import sys

OWNER_LABEL = "czeka-na-właściciela"
OWNER_ASK = "**Dla właściciela**"  # an ask starts with it (policy owner-asks); a report only quotes the words
# the post-merge audit comments here every week (.ai/platform/engine/higiena/kod/po_scaleniu.py); archiving it
# between two comments would only make the client restore it each time (HOM-1461)
AUDIT_SUMMARY_MARKER = "`agent-key: audyt-po-scaleniu:podsumowania`"

CLOSED = ("completed", "canceled", "duplicate")
GRACE_H = 24            # a session may still owe the issue its final report
MAX_PER_RUN = 150       # upper bound of one run (A7)
BRANCH_DAYS = 7         # a remote branch without a newer commit is a leftover, not work

REPO = "pawellinkshell/homelab"
GH = [os.environ.get("LINEAR_GH", os.path.expanduser("~/.local/bin/gh"))]

_FIELDS = """
  id identifier title description completedAt canceledAt updatedAt state { type }
  labels { pageInfo { hasNextPage } nodes { name } }
  children { nodes { identifier } }
  comments(first: 100) { pageInfo { hasNextPage endCursor } nodes { body createdAt } }
"""
# archived issues are not returned, so a rerun only sees what is left
_CLOSED_Q = """query($team: String!, $types: [String!], $after: String) {
  issues(first: 100, after: $after, filter: {team: {key: {eq: $team}}, state: {type: {in: $types}}}) {
    pageInfo { hasNextPage endCursor }
    nodes {%s}
  }
}""" % _FIELDS
_ONE_Q = "query($id: String!) { issue(id: $id) {%s} }" % _FIELDS
_COMMENTS_Q = """query($id: String!, $after: String) { issue(id: $id) {
  comments(first: 100, after: $after) { pageInfo { hasNextPage endCursor } nodes { id body createdAt } } } }"""
_HISTORY_Q = """query($id: String!, $after: String) { issue(id: $id) {
  history(first: 100, after: $after) { pageInfo { hasNextPage endCursor } nodes { createdAt removedLabels { name } } }
} }"""
# every issue of the team, archived too: a sub-issue can sit below an archived one
_TREE_Q = """query($team: String!, $after: String) {
  issues(first: 250, after: $after, includeArchived: true, filter: {team: {key: {eq: $team}}}) {
    pageInfo { hasNextPage endCursor }
    nodes { id identifier archivedAt state { type } parent { id } }
  }
}"""
_REFS_Q = """query($owner: String!, $name: String!, $endCursor: String) { repository(owner: $owner, name: $name) {
  refs(refPrefix: "refs/heads/", first: 100, after: $endCursor) {
    pageInfo { hasNextPage endCursor } nodes { name target { ... on Commit { committedDate } } } } } }"""


def now():
    return datetime.datetime.now(datetime.timezone.utc)


def _time(text):
    return datetime.datetime.fromisoformat(text.replace("Z", "+00:00"))


def number(ident):
    return int(ident.rsplit("-", 1)[1])


# ---------- reading ----------

def _pages(fetch, after=None):
    while True:
        page = fetch(after)
        yield from page["nodes"]
        if not page["pageInfo"]["hasNextPage"]:
            return
        after = page["pageInfo"]["endCursor"]


def closed_issues(client):
    return list(_pages(lambda after: client.gql(
        _CLOSED_Q, {"team": client.TEAM, "types": list(CLOSED), "after": after})["issues"]))


def tree_of(client):
    return {n["id"]: n for n in _pages(lambda after: client.gql(
        _TREE_Q, {"team": client.TEAM, "after": after})["issues"])}


def comments_of(client, uid, after=None):
    return _pages(lambda a: client.gql(_COMMENTS_Q, {"id": uid, "after": a})["issue"]["comments"], after)


def _all_comments(client, issue):
    first = issue["comments"]
    yield from first["nodes"]
    if first["pageInfo"]["hasNextPage"]:
        yield from comments_of(client, issue["id"], first["pageInfo"]["endCursor"])


def _label_removed_at(client, uid):
    """Times the owner label was taken off the issue."""
    rows = _pages(lambda after: client.gql(_HISTORY_Q, {"id": uid, "after": after})["issue"]["history"])
    return [_time(h["createdAt"]) for h in rows
            if any(lb["name"] == OWNER_LABEL for lb in h.get("removedLabels") or [])]


def _gh(client, *args):
    try:
        r = subprocess.run([*GH, *args], capture_output=True, text=True, encoding="utf-8", timeout=120)
        if r.returncode:
            raise client.Fail(3, f"gh {args[0]} failed: {r.stderr.strip()[:200]}")
        return json.loads(r.stdout)
    except (OSError, subprocess.SubprocessError, ValueError) as e:
        raise client.Fail(3, f"cannot read GitHub ({type(e).__name__}), nothing is archived without it")


def in_work(client):
    """{issue number: where the work is}, from open PRs and fresh branches of the repo."""
    prs = _gh(client, "pr", "list", "-R", REPO, "--state", "open", "--limit", "1000",
              "--json", "number,headRefName,title,body")
    owner, name = REPO.split("/")
    pages = _gh(client, "api", "graphql", "--paginate", "--slurp", "-f", "query=" + _REFS_Q,
                "-F", "owner=" + owner, "-F", "name=" + name)
    try:
        refs = [(n["name"], n["target"]["committedDate"])
                for p in pages for n in p["data"]["repository"]["refs"]["nodes"]]
        return work_of(prs, refs)
    except (KeyError, TypeError, ValueError) as e:
        raise client.Fail(3, f"GitHub gave an unexpected answer ({type(e).__name__}), nothing is archived without it")


_IN_NAME = re.compile(r"(?<![a-z0-9])hom-(\d+)(?!\d)", re.I)
_CLOSES = re.compile(r"\b(?:close[sd]?|fix(?:e[sd])?|resolve[sd]?):?\s+(hom-\d+(?:\s*,\s*hom-\d+)*)", re.I)


def work_of(prs, refs):
    found = {}
    for name, committed in refs:
        if now() - _time(committed) < datetime.timedelta(days=BRANCH_DAYS):
            found.update((int(n), f"branch {name}") for n in _IN_NAME.findall(name))
    for pr in prs:
        text = " ".join([pr["headRefName"], pr["title"], *_CLOSES.findall(pr["body"] or "")])
        found.update((int(n), f"open PR #{pr['number']}") for n in _IN_NAME.findall(text))
    return found


# ---------- rules ----------

def closed_at(issue):
    """When the issue was closed, or None. Canceled and Duplicate have only canceledAt."""
    times = [_time(issue[k]) for k in ("completedAt", "canceledAt") if issue.get(k)]
    return max(times) if times else None


def keep_reasons(client, issue, grace_h, work, released):
    """Why this closed issue stays, its sub-issues aside; empty = archive it.
    A list that was not read to the end keeps the issue. `released` collects the identifiers whose owner ask
    ended only because the label was taken off."""
    reasons = []
    if any(lb["name"] == OWNER_LABEL for lb in issue["labels"]["nodes"]):
        reasons.append(f"label {OWNER_LABEL}")
    if (issue["labels"].get("pageInfo") or {}).get("hasNextPage") is not False:  # missing metadata = not read
        reasons.append("labels not fully read")
    if AUDIT_SUMMARY_MARKER in (issue.get("description") or ""):
        reasons.append("audit summary target")
    where = work.get(number(issue["identifier"]))
    if where:
        reasons.append(f"in work: {where}")
    closed = closed_at(issue)
    if not closed:
        return reasons + ["grace: no close time"]
    comments = list(_all_comments(client, issue))
    asks = [_time(c["createdAt"]) for c in comments if c["body"].lstrip().startswith(OWNER_ASK)]
    asks = [t for t in asks if t > closed]
    if asks:
        if any(t > max(asks) for t in _label_removed_at(client, issue["id"])):
            released.add(issue["identifier"])
        else:
            reasons.append("owner ask after the close")
    last = max([closed, *(_time(c["createdAt"]) for c in comments)])
    if now() - last < datetime.timedelta(hours=grace_h):
        reasons.append(f"grace: closed or commented < {grace_h} h ago")
    return reasons


def _descendants(tree, root):
    kids = {}
    for n in tree.values():
        kids.setdefault((n.get("parent") or {}).get("id"), []).append(n)
    found, todo, seen = [], [root], {root}
    while todo:
        for n in kids.get(todo.pop(), []):
            if n["id"] not in seen:
                seen.add(n["id"])
                todo.append(n["id"])
                found.append(n)
    return sorted(found, key=lambda n: number(n["identifier"]))


def _depth(tree, uid):
    seen = set()
    while uid in tree and uid not in seen:
        seen.add(uid)
        uid = (tree[uid].get("parent") or {}).get("id")
    return len(seen)


def _sub_issue_reasons(tree, root, ok=()):
    """Linear archives sub-issues with their parent (HOM-1414), so any one that is neither archived nor in
    `ok` (the ids that go before it) keeps every ancestor."""
    left = [n for n in _descendants(tree, root) if not n.get("archivedAt") and n["id"] not in ok]
    is_open = [n["identifier"] for n in left if n["state"]["type"] not in CLOSED]
    kept = [n["identifier"] for n in left if n["state"]["type"] in CLOSED]
    return ([f"open sub-issues: {','.join(is_open)}"] if is_open else []) + (
        [f"kept sub-issues: {','.join(kept)}"] if kept else [])


# ---------- one pass ----------

class Pass:
    """One reading of Linear and GitHub, and what follows from it."""

    def __init__(self, client, grace_h=GRACE_H):
        self.client, self.grace_h = client, grace_h
        self.work = in_work(client)
        self.closed = closed_issues(client)
        # read after the list: an issue closed in between is open in the list, so not in it at all
        self.tree = tree_of(client)
        self.released = set()
        self.keep = {i["id"]: r for i in self.closed
                     for r in [keep_reasons(client, i, grace_h, self.work, self.released)] if r}
        order = sorted(self.closed, key=lambda i: (
            -_depth(self.tree, i["id"]), str(closed_at(i)), number(i["identifier"])))
        self.todo, ok = [], set()
        for issue in order:  # deepest first, so `ok` already holds every sub-issue that goes
            reasons = self.keep.get(issue["id"]) or _sub_issue_reasons(self.tree, issue["id"], ok)
            if reasons:
                self.keep[issue["id"]] = reasons
            else:
                ok.add(issue["id"])
                self.todo.append(issue)
        self.archived = []  # identifiers Linear shows archived after apply()

    def active(self):
        """Issues that count to the plan limit."""
        return [n for n in self.tree.values() if not n.get("archivedAt")]

    def kept(self):
        """(issue, reasons) of every closed issue that stays, in list order."""
        return [(i, self.keep[i["id"]]) for i in self.closed if i["id"] in self.keep]

    def _changed(self, listed):
        """Reads the issue again just before the write; why it must stay now, empty = unchanged."""
        fresh = self.client.gql(_ONE_Q, {"id": listed["id"]})["issue"]
        if fresh["state"]["type"] not in CLOSED:
            return ["not closed any more"]
        children = [c["identifier"] for c in fresh["children"]["nodes"]]
        if children:  # archived ones are not returned
            return [f"open sub-issues: {','.join(children)}"]
        reasons = keep_reasons(self.client, fresh, self.grace_h, self.work, self.released)
        if not reasons and (not fresh.get("updatedAt") or fresh["updatedAt"] != listed.get("updatedAt")):
            reasons = ["changed after the read"]
        return reasons

    def apply(self, limit=None):
        """issueArchive (reversible) one by one, sub-issues before their parents, each right after a fresh
        read (HOM-1045). A refusal goes on; an API error stops, its result is unknown. What Linear archived is
        read back and printed either way; a rerun takes only what is left."""
        Fail = self.client.Fail
        limit = MAX_PER_RUN if limit is None else limit
        batch, rest = self.todo[:limit], self.todo[limit:]
        done, refused, error, tried = 0, [], None, []
        for issue in batch:
            try:
                # shortcut: the tree is read once, a sub-issue added or reopened below the first level during the
                # run is not seen; re-read per parent if that ever happens
                reasons = _sub_issue_reasons(self.tree, issue["id"]) or self._changed(issue)
                if reasons:
                    self.keep[issue["id"]] = reasons
                    print(_keep_line(issue, reasons))
                    continue
                tried.append(issue["id"])
                # limit (HOM-1107 B5, owner cf3635d5): issueArchive takes no condition, so a change between this
                # fresh read and the write cannot be refused; the window is one request, the archive is reversible
                res = self.client.gql("mutation($id: String!) { issueArchive(id: $id) { success } }",
                                      {"id": issue["id"]})
            except Fail as e:
                error = Fail(e.code, f'{issue["identifier"]}: {e}; result unknown, stopped; rerun')
                break
            if res["issueArchive"]["success"]:
                done += 1
                self.tree[issue["id"]]["archivedAt"] = now().isoformat()
            else:
                self.keep[issue["id"]] = ["refused by Linear"]
                refused.append(issue["identifier"])
        print(f"archived {done} of {len(batch)}")
        if rest:
            print(f"left for the next run: {len(rest)}")
        if refused:
            print("linear: Linear refused to archive " + ", ".join(refused), file=sys.stderr)
        if tried:
            try:
                self._read_back(tried)
            except Fail as e:
                error = error or Fail(e.code, f"cannot read back what Linear archived: {e}")
        if error:
            raise error
        if refused:
            raise Fail(3, f"{len(refused)} not archived")

    def _read_back(self, tried):
        gone = {n["id"] for n in self.tree.values() if n.get("archivedAt")} - set(tried)
        self.tree = tree_of(self.client)
        new = {n["id"]: n for root in tried for n in [self.tree[root], *_descendants(self.tree, root)]
               if n.get("archivedAt") and n["id"] not in gone}
        self.archived = [n["identifier"] for n in sorted(new.values(), key=lambda n: number(n["identifier"]))]
        print(f'Linear archived {len(self.archived)} issues: {", ".join(self.archived) or "-"}')
        if self.archived:
            print("undo: .ai/platform/engine/pr-flow/kod/linear przywroc " + " ".join(self.archived))


def _keep_line(issue, reasons):
    return f'KEEP {issue["identifier"]}: {"; ".join(reasons)} — {issue["title"][:70]}'


def report(run):
    """The plan of a pass: counts and every kept issue. Those that still carry the owner label are listed
    apart: the owner has to see them."""
    kept = run.kept()
    labelled = [k for k in kept if k[1][0] == f"label {OWNER_LABEL}"]
    other = [k for k in kept if k not in labelled]
    print(f"done issues: {len(run.closed)}; to archive: {len(run.todo)}; keep: {len(kept)}")
    for head, group in ((f"kept with label {OWNER_LABEL}", labelled), ("kept for other reasons", other)):
        print(f"{head}: {len(group)}")
        for issue, reasons in group:
            print(_keep_line(issue, reasons))


def command(client, apply, grace_h):
    """`linear archiwizuj-zakonczone`."""
    if grace_h < 0:
        raise client.Fail(2, "--min-wiek-h: 0 or more")
    run = Pass(client, grace_h)
    report(run)
    if apply:
        run.apply()
    else:
        print("dry run, nothing changed; to archive: " + (", ".join(i["identifier"] for i in run.todo) or "-"))
