#!/usr/bin/env python3
"""Tests of the archive rules (HOM-2192, HOM-984) through the Linear client's own command, with a fake
Linear and a fake GitHub: no network."""
import contextlib
import datetime
import importlib.machinery
import importlib.util
import io
import os
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
CLIENT = HERE.parents[1] / "pr-flow" / "kod" / "linear"
OWNER_LABEL = "czeka-na-właściciela"
ASK = "**Dla właściciela**\n\n**Co:** kliknij"
NOW = datetime.datetime(2026, 12, 31, 12, 0, tzinfo=datetime.timezone.utc)


def load(name, path):
    loader = importlib.machinery.SourceFileLoader(name, str(path))
    mod = importlib.util.module_from_spec(importlib.util.spec_from_loader(name, loader))
    loader.exec_module(mod)
    return mod


def ago(hours):
    return (NOW - datetime.timedelta(hours=hours)).isoformat().replace("+00:00", "Z")


def number(ident):
    return int(ident.rsplit("-", 1)[1])


class FakeLinear:
    """The issues of one team, answering the queries of the client and of archiwum.py. Like Linear it
    hides archived issues from `children`, and an archive takes every sub-issue along."""

    def __init__(self, fail):
        self.fail = fail
        self.issues = {}
        self.calls = []
        self.archived = []
        self.refuse = {}         # n -> False (success: false) or an exception raised instead of the write
        self.before_write = {}   # n -> function run once when that issue is read again
        self.page = 100

    def add(self, n, state="completed", closed_h=100, parent=None, labels=(), comments=(), history=(),
            description="", archived=False):
        """comments: (body, hours ago); history: (label removed, hours ago)."""
        self.issues[n] = {
            "id": f"uuid-{n}", "identifier": f"HOM-{n}", "title": f"title {n}", "description": description,
            "state": {"type": state}, "updatedAt": ago(closed_h or 0),
            "completedAt": ago(closed_h) if state == "completed" and closed_h is not None else None,
            "canceledAt": ago(closed_h) if state in ("canceled", "duplicate") else None,
            "archivedAt": ago(1) if archived else None, "parent": parent, "labels": list(labels),
            "comments": [{"id": f"c-{n}-{i}", "body": b, "createdAt": ago(h)} for i, (b, h) in enumerate(comments)],
            "history": [{"createdAt": ago(h), "removedLabels": [{"name": x}] if x else None}
                        for x, h in history]}

    def children(self, n):
        return [i for i in self.issues.values() if i["parent"] == n]

    def node(self, i):
        n = number(i["identifier"])
        rows = i["comments"]
        return dict(
            i, parent={"id": f"uuid-{i['parent']}"} if i["parent"] else None,
            labels={"pageInfo": {"hasNextPage": False}, "nodes": [{"name": x} for x in i["labels"]]},
            children={"nodes": [{"identifier": c["identifier"]} for c in self.children(n) if not c["archivedAt"]]},
            comments={"pageInfo": {"hasNextPage": len(rows) > self.page, "endCursor": str(self.page)},
                      "nodes": rows[:self.page]})

    def archive(self, n):
        self.issues[n]["archivedAt"] = ago(0)
        for c in self.children(n):
            if not c["archivedAt"]:
                self.archive(number(c["identifier"]))

    def post(self, query, variables):
        self.calls.append((query, variables))
        return {"data": self.answer(query, variables or {})}

    def answer(self, query, v):
        n = number(v["id"]) if str(v.get("id", "")).startswith(("uuid-", "HOM-")) else None
        if "issueArchive" in query:
            result = self.refuse.get(n, True)
            if isinstance(result, Exception):
                raise result
            if result:
                self.archived.append(n)
                self.archive(n)
            return {"issueArchive": {"success": result}}
        if "issues(" in query:
            rows = [self.node(i) for i in self.issues.values()]
            if "includeArchived: true" not in query:
                rows = [r for r in rows if not r["archivedAt"]]
            if "$types" in query:
                rows = [r for r in rows if r["state"]["type"] in v["types"]]
            start = int(v.get("after") or 0)
            return {"issues": {"nodes": rows[start:start + self.page], "pageInfo": {
                "hasNextPage": len(rows) > start + self.page, "endCursor": str(start + self.page)}}}
        if "history(" in query:
            rows = self.issues[n]["history"]
        elif "comments(" in query and "$after" in query:
            rows = self.issues[n]["comments"]
        elif "issue(id:" in query:
            self.before_write.pop(n, lambda: None)()
            return {"issue": self.node(self.issues[n])}
        else:
            raise AssertionError("unexpected query: " + query[:80])
        start = int(v.get("after") or 0)
        page = {"nodes": rows[start:start + self.page], "pageInfo": {
            "hasNextPage": len(rows) > start + self.page, "endCursor": str(start + self.page)}}
        return {"issue": {"history" if "history(" in query else "comments": page}}


class Case(unittest.TestCase):
    def setUp(self):
        self.client = load("linear_cli", CLIENT)
        self.arch = load("archiwum", HERE / "archiwum.py")
        self.api = FakeLinear(self.client.Fail)
        self.client._post = self.api.post
        self.work = {}  # issue number -> why it is still in work, as GitHub shows it
        self.arch.now = lambda: NOW
        self.arch.in_work = lambda client: dict(self.work)
        self.client._archiwum = lambda: self.arch

    def cli(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = self.client.main(["archiwizuj-zakonczone", *argv])
        self.out, self.err = out.getvalue(), err.getvalue()
        return code

    def apply(self, *argv, code=0):
        self.assertEqual(self.cli("--apply", *argv), code, self.out + self.err)
        return self.api.archived


class RulesTest(Case):
    def test_dry_run_names_every_kept_issue_and_changes_nothing(self):
        # HOM-984 A1
        self.api.add(1)
        self.api.add(2, labels=["Bug", OWNER_LABEL])
        self.api.add(3)
        self.api.add(31, state="started", parent=3)
        self.assertEqual(self.cli(), 0, self.err)
        self.assertIn("done issues: 3; to archive: 1; keep: 2", self.out)
        self.assertIn(f"kept with label {OWNER_LABEL}: 1\nKEEP HOM-2: label {OWNER_LABEL} — title 2\n", self.out)
        self.assertIn("kept for other reasons: 1\nKEEP HOM-3: open sub-issues: HOM-31 — title 3\n", self.out)
        self.assertIn("dry run, nothing changed; to archive: HOM-1\n", self.out)
        self.assertFalse([q for q, _ in self.api.calls if "mutation" in q])

    def test_canceled_and_duplicate_are_archived_like_done_and_open_never(self):  # HOM-2192 A4
        self.api.add(1)
        self.api.add(2, state="canceled")
        self.api.add(3, state="duplicate")
        for n, state in enumerate(("triage", "backlog", "unstarted", "started"), 10):
            self.api.add(n, state=state)
        self.assertEqual(sorted(self.apply()), [1, 2, 3])

    def test_a_canceled_issue_with_the_owner_label_stays(self):  # A5
        self.api.add(1, state="canceled", labels=[OWNER_LABEL])
        self.assertEqual(self.apply(), [])

    def test_the_grace_counts_from_the_close_and_from_the_last_comment(self):  # A4, A5
        self.api.add(1, closed_h=23)
        self.api.add(2, closed_h=24)
        self.api.add(3, closed_h=100, comments=[("raport", 23)])
        self.api.add(4, closed_h=100, comments=[("raport", 24)])
        self.api.add(5, state="canceled", closed_h=23)
        self.api.add(6, closed_h=None)
        self.assertEqual(sorted(self.apply()), [2, 4])
        self.assertIn("KEEP HOM-1: grace: closed or commented < 24 h ago — title 1", self.out)
        self.assertIn("KEEP HOM-6: grace: no close time — title 6", self.out)
        self.api.archived.clear()
        self.assertEqual(sorted(self.apply("--min-wiek-h", "23")), [1, 3, 5])
        self.assertEqual(self.cli("--min-wiek-h", "-1"), 2)

    def test_an_owner_ask_after_the_close_holds_until_the_label_is_removed(self):  # A4, A5
        self.api.add(1, comments=[(ASK, 50)])
        self.api.add(2, comments=[(ASK, 50)], history=[(OWNER_LABEL, 40)])
        self.api.add(3, comments=[(ASK, 50)], history=[(OWNER_LABEL, 60), ("Bug", 40), (None, 30)])
        self.api.add(4, comments=[(ASK, 150)])  # before the close
        self.assertEqual(sorted(self.apply()), [2, 4])
        self.assertIn("KEEP HOM-1: owner ask after the close — title 1", self.out)
        self.assertIn("KEEP HOM-3: owner ask", self.out)
        self.assertEqual({v["id"] for q, v in self.api.calls if "history(" in q}, {"uuid-1", "uuid-2", "uuid-3"})

    def test_a_comment_that_only_quotes_the_owner_ask_does_not_hold(self):  # A4
        self.api.add(1, comments=[("Raport: prośba „Dla właściciela” załatwiona", 50)])
        self.assertEqual(self.apply(), [1])

    def test_an_owner_ask_past_the_first_comment_page_is_seen(self):  # A5
        self.api.page = 2
        self.api.add(1, comments=[("a", 90), ("b", 80), (ASK, 50)])
        self.assertEqual(self.apply(), [])
        self.assertIn("owner ask after the close", self.out)

    def test_work_visible_on_github_holds_the_issue(self):  # A5
        self.api.add(1)
        self.api.add(2)
        self.work = {1: "open PR #7"}
        self.assertEqual(self.apply(), [2])
        self.assertIn("KEEP HOM-1: in work: open PR #7 — title 1", self.out)

    def test_an_unreadable_github_fails_the_run_before_any_write(self):  # A5, A7
        self.api.add(1)

        def down(client):
            raise client.Fail(3, "gh: down")
        self.arch.in_work = down
        self.assertEqual(self.apply(code=3), [])
        self.assertIn("gh: down", self.err)

    def test_the_audit_summary_issue_always_stays(self):  # HOM-1461 A2
        self.api.add(1, description="x\n\n`agent-key: audyt-po-scaleniu:podsumowania`")
        self.assertEqual(self.apply(), [])
        self.assertIn("KEEP HOM-1: audit summary target", self.out)

    def test_labels_not_read_to_the_end_keep_the_issue(self):  # HOM-1045 A4, HOM-1107 B5
        self.api.add(1)
        for page in ({"hasNextPage": True}, None):
            node = self.api.node

            def cut(i, page=page, node=node):
                labels = dict(node(i)["labels"], pageInfo=page)
                return dict(node(i), labels={k: x for k, x in labels.items() if x is not None})
            with mock.patch.object(self.api, "node", cut):
                self.assertEqual(self.apply(), [])
            self.assertIn("KEEP HOM-1: labels not fully read", self.out)


class TreeTest(Case):
    def test_a_kept_or_open_descendant_keeps_every_ancestor(self):  # HOM-1414 A1, the 55 issues of 04.12
        self.api.add(1)
        self.api.add(2, parent=1)
        self.api.add(3, parent=2, state="started")
        self.api.add(4)
        self.api.add(5, parent=4, labels=[OWNER_LABEL], state="canceled")
        self.api.add(6)
        self.api.add(7, parent=6, archived=True)
        self.api.add(8, parent=7, state="backlog")  # below an archived one
        self.assertEqual(self.apply(), [])
        self.assertIn("KEEP HOM-1: open sub-issues: HOM-3", self.out)
        self.assertIn("KEEP HOM-4: kept sub-issues: HOM-5", self.out)
        self.assertIn("KEEP HOM-6: open sub-issues: HOM-8", self.out)

    def test_sub_issues_go_first_and_the_cascade_takes_nothing(self):  # HOM-1414 A1
        self.api.add(1)
        self.api.add(2, parent=1, state="canceled")
        self.api.add(3, parent=2, state="duplicate")
        self.assertEqual(self.apply(), [3, 2, 1])
        self.assertIn("archived 3 of 3\n", self.out)
        self.assertIn("Linear archived 3 issues: HOM-1, HOM-2, HOM-3\n", self.out)

    def test_a_refused_sub_issue_protects_its_parent(self):  # HOM-1414 A1
        self.api.add(1)
        self.api.add(2, parent=1)
        self.api.refuse[2] = False
        self.assertEqual(self.apply(code=3), [])
        self.assertIn("HOM-2", self.err)
        self.assertIn("archived 0 of 2\n", self.out)

    def test_a_sub_issue_added_during_the_run_protects_its_parent(self):  # A5
        self.api.add(1)
        self.api.before_write[1] = lambda: self.api.add(9, parent=1, state="backlog")
        self.assertEqual(self.apply(), [])
        self.assertIn("KEEP HOM-1: open sub-issues: HOM-9", self.out)


class WriteTest(Case):
    def test_an_issue_changed_after_the_list_stays(self):  # HOM-1045 A4
        for n in (1, 2, 3, 4):
            self.api.add(n)
        self.api.before_write = {
            1: lambda: self.api.issues[1]["comments"].append({"id": "c", "body": ASK, "createdAt": ago(0)}),
            2: lambda: self.api.issues[2].update(state={"type": "started"}, completedAt=None),
            3: lambda: self.api.issues[3].update(updatedAt=ago(0)),
            4: lambda: self.api.issues[4].update(updatedAt=None)}
        self.assertEqual(self.apply(), [])
        self.assertIn("KEEP HOM-1: owner ask after the close", self.out)
        self.assertIn("KEEP HOM-2: not closed any more", self.out)
        self.assertIn("KEEP HOM-3: changed after the read", self.out)
        self.assertIn("KEEP HOM-4: changed after the read", self.out)

    def test_every_write_follows_a_fresh_read_of_the_same_issue(self):  # HOM-1107 B5
        for n in (1, 2):
            self.api.add(n)
        self.apply()
        calls = self.api.calls
        writes = [i for i, (q, _) in enumerate(calls) if "issueArchive" in q]
        self.assertEqual(len(writes), 2)
        for i in writes:
            self.assertIn("issue(id:", calls[i - 1][0])
            self.assertEqual(calls[i - 1][1]["id"], calls[i][1]["id"])

    def test_an_api_error_stops_the_writes(self):  # HOM-984 A2
        for n in (1, 2, 3):
            self.api.add(n, closed_h=100 - n)
        self.api.refuse[2] = self.client.Fail(3, "network error: timed out")
        self.assertEqual(self.apply(code=3), [1])
        self.assertIn("archived 1 of 3", self.out)
        self.assertIn("HOM-2: network error", self.err)

    def test_the_archive_of_a_call_with_an_unknown_result_is_reported(self):  # HOM-1414 A2
        self.api.add(1)

        def timed_out(query, variables, post=self.api.post):
            res = post(query, variables)
            if "issueArchive" in query:
                raise self.client.Fail(3, "network error: timed out")
            return res
        self.client._post = timed_out
        self.apply(code=3)
        self.assertIn("archived 0 of 1\n", self.out)
        self.assertIn("Linear archived 1 issues: HOM-1\n", self.out)

    def test_one_run_has_an_upper_bound_and_takes_sub_issues_and_the_oldest_first(self):  # A7
        self.api.add(1, closed_h=500)
        self.api.add(2, parent=1, closed_h=30)
        self.api.add(3, closed_h=40)
        self.api.add(4, closed_h=300)
        self.arch.MAX_PER_RUN = 2
        self.assertEqual(self.apply(), [2, 1])
        self.assertIn("left for the next run: 2", self.out)

    def test_the_undo_command_is_printed(self):  # A7
        self.api.add(1)
        self.api.add(2)
        self.apply()
        self.assertRegex(self.out, r"undo: \S*linear przywroc HOM-1 HOM-2\n")

    def test_the_client_finds_the_rules_in_this_unit(self):
        self.assertEqual(load("linear_cli", CLIENT)._archiwum().MAX_PER_RUN, 150)

    def test_without_a_key_file_exit_4_and_no_key_in_the_output(self):  # HOM-984 A3
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d, True)
        self.client = load("linear_cli", CLIENT)
        self.client._archiwum = lambda: self.arch
        self.client.TOKEN_FILE = os.path.join(d, "none")
        self.apply(code=4)
        self.client.TOKEN_FILE = os.path.join(d, "t")
        Path(d, "t").write_text("lin_api_SECRET123\n")
        down = self.client.urllib.error.URLError("down")
        with mock.patch.object(self.client.urllib.request, "urlopen", side_effect=down):
            self.apply(code=3)
        self.assertNotIn("SECRET", self.out + self.err)


class InWorkTest(unittest.TestCase):
    """What GitHub says about running work (A5)."""

    def setUp(self):
        self.arch = load("archiwum", HERE / "archiwum.py")
        self.arch.now = lambda: NOW

    def test_an_open_pr_and_a_fresh_branch_hold_and_an_old_branch_does_not(self):
        prs = [{"number": 7, "headRefName": "worktree-hom-12", "title": "x", "body": "Closes HOM-13, HOM-14\nsee HOM-15"},
               {"number": 8, "headRefName": "renovate/x", "title": "fix (HOM-16)", "body": None}]
        refs = [("hom-20-a", ago(24)), ("pawellinkshell/hom-21", ago(24 * 8)), ("hom-220", ago(1)), ("main", ago(1))]
        self.assertEqual(self.arch.work_of(prs, refs), {
            12: "open PR #7", 13: "open PR #7", 14: "open PR #7", 16: "open PR #8",
            20: "branch hom-20-a", 220: "branch hom-220"})

    def test_a_failed_gh_is_an_error_not_an_empty_answer(self):
        client = load("linear_cli", CLIENT)
        for gh in (["false"], ["/nonexistent/gh"], ["echo", "not json"]):
            with mock.patch.object(self.arch, "GH", gh), self.assertRaises(client.Fail):
                self.arch.in_work(client)


if __name__ == "__main__":
    unittest.main()
