#!/usr/bin/env python3
"""Tests for .ai/platform/engine/pr-flow/kod/linear with a fake Linear API, no network (HOM-210)."""
import contextlib
import importlib.machinery
import importlib.util
import io
import json
import os
import tempfile
import unittest
from unittest import mock
from pathlib import Path
import atexit
import shutil


def _mkdtemp():  # HOM-848: a temp dir of this test module, removed when the process exits
    d = tempfile.mkdtemp()
    atexit.register(shutil.rmtree, d, True)
    return d


SCRIPT = Path(__file__).with_name("linear")


def load():
    loader = importlib.machinery.SourceFileLoader("linear_cli", str(SCRIPT))
    spec = importlib.util.spec_from_loader("linear_cli", loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod


TEAM = {"team": {"id": "team-1",
                 "states": {"nodes": [{"id": "s-todo", "name": "Todo", "type": "unstarted"},
                                      {"id": "s-prog", "name": "In Progress", "type": "started"}]},
                 "labels": {"nodes": [{"id": "l-agent", "name": "agent", "isGroup": False, "parent": None},
                                      {"id": "l-obszar", "name": "Obszar", "isGroup": True, "parent": None},
                                      {"id": "l-backup", "name": "backup", "isGroup": False,
                                       "parent": {"name": "Obszar"}},
                                      {"id": "l-feat", "name": "Feature", "isGroup": False, "parent": None}]}}}
PROJECTS = {"projects": {"nodes": [{"id": "p-auto", "name": "Autonomiczny flow agentów", "slugId": "d29"},
                                   {"id": "p-fin", "name": "Finanse domowe", "slugId": "411"}]}}
ISSUE = {"identifier": "HOM-1", "title": "T", "url": "https://linear.app/x/HOM-1", "priority": 0,
         "updatedAt": "2026-11-13T00:00:00Z", "state": {"name": "Todo", "type": "unstarted"},
         "labels": {"nodes": [{"name": "backup", "parent": {"name": "Obszar"}}]},
         "project": None, "assignee": None, "parent": None, "description": "opis", "dueDate": None,
         "relations": {"nodes": [{"type": "blocks", "relatedIssue": {"identifier": "HOM-2"}}]},
         "inverseRelations": {"nodes": [{"type": "blocks", "issue": {"identifier": "HOM-3"}}]},
         "attachments": {"nodes": [{"url": "https://x/pr/1", "title": "PR"}]}}


class LinearTest(unittest.TestCase):
    def setUp(self):
        self.m = load()
        self.calls = []
        self.responses = []

        def fake_post(query, variables):
            self.calls.append((query, variables))
            for match, data in self.responses:
                if match in query:
                    return data
            raise AssertionError("unexpected query: " + query[:80])

        self.m._post = fake_post
        self.respond("team(id:", {"data": TEAM})
        self.respond("projects(first", {"data": PROJECTS})
        self.respond("viewer { id app }", {"data": {"viewer": {"id": "u-me", "app": False}}})
        fd, self.token_file = tempfile.mkstemp(dir=_mkdtemp())
        os.close(fd)
        self.m.TOKEN_FILE = self.token_file
        self.token("lin_api_x")

    def token(self, text):
        Path(self.token_file).write_text(text + "\n")

    def respond(self, match, data):
        self.responses.append((match, data))

    def run_cli(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = self.m.main(list(argv))
        return code, out.getvalue(), err.getvalue()

    def last_vars(self, match):
        return [v for q, v in self.calls if match in q][-1]

    def test_get_prints_issue(self):
        self.respond("description relations", {"data": {"issue": ISSUE}})
        code, out, _ = self.run_cli("get", "HOM-1")
        self.assertEqual(code, 0)
        self.assertIn("HOM-1: T", out)
        self.assertIn("Labels: Obszar/backup", out)
        self.assertIn("opis", out)
        self.assertIn("Relations: blocks HOM-2, blocked by HOM-3", out)
        self.assertIn("Link: https://x/pr/1 PR", out)

    def test_list_filter_state_type_name_label_project(self):
        self.respond("issues(filter", {"data": {"issues": {"nodes": [ISSUE], "pageInfo": {"hasNextPage": True}}}})
        code, out, err = self.run_cli("list", "--state", "started", "--label", "Obszar/backup",
                                      "--project", "autonom", "--updated=-P1D", "--limit", "5")
        self.assertEqual(code, 0)
        f = self.last_vars("issues(filter")["f"]
        self.assertEqual(f["state"], {"type": {"eqIgnoreCase": "started"}})
        self.assertEqual(f["labels"], {"some": {"name": {"eqIgnoreCase": "backup"}}})
        self.assertEqual(f["project"], {"id": {"eq": "p-auto"}})
        self.assertEqual(f["updatedAt"], {"gt": "-P1D"})
        self.assertEqual(f["team"], {"key": {"eq": "HOM"}})
        self.assertIn("HOM-1\tTodo\t[Obszar/backup]\tT", out)
        self.assertIn("more", err)
        self.run_cli("list", "--state", "In Progress")
        self.assertEqual(self.last_vars("issues(filter")["f"]["state"], {"name": {"eqIgnoreCase": "In Progress"}})

    def test_create_resolves_names(self):
        self.respond("issueCreate", {"data": {"issueCreate": {"success": True, "issue": {
            "identifier": "HOM-9", "url": "u"}}}})
        code, out, _ = self.run_cli("create", "--title", "X", "--description", "D", "--label", "agent",
                                    "--label", "Obszar/backup", "--project", "Autonomiczny",
                                    "--state", "in progress", "--assignee", "me")
        self.assertEqual(code, 0, out)
        i = self.last_vars("issueCreate")["i"]
        self.assertEqual(i, {"teamId": "team-1", "title": "X", "description": "D",
                             "labelIds": ["l-agent", "l-backup"], "projectId": "p-auto",
                             "stateId": "s-prog", "assigneeId": "u-me"})
        self.assertIn("HOM-9", out)

    def test_label_short_name_and_unknown(self):
        self.assertEqual(self.m.label_id("backup"), "l-backup")
        self.assertEqual(self.m.label_id("feature"), "l-feat")
        with self.assertRaises(self.m.Fail) as e:
            self.m.label_id("Obszar")  # a group label cannot be set
        self.assertEqual(e.exception.code, 2)

    def test_unknown_state_and_ambiguous_project(self):
        code, _, err = self.run_cli("update", "HOM-1", "--state", "Nope")
        self.assertEqual(code, 2)
        self.assertIn("states: Todo, In Progress", err)
        self.responses.insert(0, ("projects(first", {"data": {"projects": {"nodes": [
            {"id": "a", "name": "Media A", "slugId": "1"}, {"id": "b", "name": "Media B", "slugId": "2"}]}}}))
        with self.assertRaises(self.m.Fail):
            self.m.project_id("media")

    def test_update_labels_and_state(self):
        self.respond("issueUpdate", {"data": {"issueUpdate": {"success": True, "issue": ISSUE}}})
        code, out, _ = self.run_cli("update", "HOM-1", "--state", "Todo", "--add-label", "agent",
                                    "--remove-label", "backup")
        self.assertEqual(code, 0)
        v = self.last_vars("issueUpdate")
        self.assertEqual(v["id"], "HOM-1")
        self.assertEqual(v["i"], {"stateId": "s-todo", "addedLabelIds": ["l-agent"],
                                  "removedLabelIds": ["l-backup"]})
        code, _, err = self.run_cli("update", "HOM-1")
        self.assertEqual(code, 2)
        self.assertIn("nothing to update", err)

    def test_update_relations_parent_priority_links(self):
        self.respond("issue(id", {"data": {"issue": {"id": "u-x"}}})
        self.respond("issueRelationCreate", {"data": {"issueRelationCreate": {"success": True}}})
        self.respond("attachmentCreate", {"data": {"attachmentCreate": {"success": True}}})
        self.respond("issueUpdate", {"data": {"issueUpdate": {"success": True, "issue": ISSUE}}})
        code, _, _ = self.run_cli("update", "HOM-1", "--parent", "HOM-5", "--priority", "2",
                                  "--blocked-by", "HOM-7", "--link", "https://x/pr/2|PR 2")
        self.assertEqual(code, 0)
        self.assertEqual(self.last_vars("issueUpdate")["i"], {"parentId": "u-x", "priority": 2})
        self.assertEqual(self.last_vars("issueRelationCreate")["i"],
                         {"issueId": "u-x", "relatedIssueId": "u-x", "type": "blocks"})
        self.assertEqual(self.last_vars("attachmentCreate")["i"]["title"], "PR 2")
        code, _, err = self.run_cli("update", "HOM-1", "--link", "nope")
        self.assertEqual(code, 2)

    def test_unlink_and_label_create_and_comments_last(self):
        self.respond("relations { nodes { id", {"data": {"issue": {
            "relations": {"nodes": [{"id": "r1", "relatedIssue": {"identifier": "HOM-9"}}]},
            "inverseRelations": {"nodes": [{"id": "r2", "issue": {"identifier": "HOM-9"}}]}}}})
        self.respond("issueRelationDelete", {"data": {"issueRelationDelete": {"success": True}}})
        self.assertEqual(self.run_cli("update", "HOM-1", "--unlink", "HOM-9")[0], 0)
        self.assertEqual([v["id"] for q, v in self.calls if "issueRelationDelete" in q], ["r1", "r2"])
        self.assertEqual(self.run_cli("update", "HOM-1", "--unlink", "HOM-8")[0], 2)
        self.respond("issueLabelCreate", {"data": {"issueLabelCreate": {"success": True,
                                                                       "issueLabel": {"name": "nowa"}}}})
        code, out, _ = self.run_cli("label-create", "nowa", "--parent", "Obszar")
        self.assertEqual((code, out.strip()), (0, "nowa"))
        self.assertEqual(self.last_vars("issueLabelCreate")["i"]["parentId"], "l-obszar")
        self.respond("comments(first", {"data": {"issue": {"comments": {"nodes": [
            {"createdAt": "2026-11-01T00:00", "body": "old", "user": None, "parent": None},
            {"createdAt": "2026-11-02T00:00", "body": "new", "user": None, "parent": None}]}}}})
        out = self.run_cli("comments", "HOM-1", "--last", "1")[1]
        self.assertIn("new", out)
        self.assertNotIn("old", out)

    def test_comment_from_file_and_empty(self):
        self.respond("issue(id: $id) { id", {"data": {"issue": {"id": "uuid-1", "archivedAt": None}}})
        self.respond("commentCreate", {"data": {"commentCreate": {"success": True, "comment": {"url": "cu"}}}})
        with tempfile.NamedTemporaryFile("w", suffix=".md", delete=False) as f:
            f.write("Checkpoint")
        try:
            code, out, _ = self.run_cli("comment", "HOM-1", "-f", f.name)
        finally:
            os.unlink(f.name)
        self.assertEqual(code, 0)
        self.assertEqual(self.last_vars("commentCreate")["i"], {"issueId": "uuid-1", "body": "Checkpoint"})
        code, _, err = self.run_cli("comment", "HOM-1", "  ")
        self.assertEqual(code, 2)

    def test_personal_key_raw_other_token_bearer(self):  # HOM-623 A1
        self.assertEqual(self.m._auth(), "lin_api_x")
        self.token("lin_oauth_y")
        self.assertEqual(self.m._auth(), "Bearer lin_oauth_y")

    def test_app_token_signs_with_role(self):  # HOM-623 A1, A2
        self.respond("issue(id: $id) { id", {"data": {"issue": {"id": "uuid-1", "archivedAt": None}}})
        self.respond("commentCreate", {"data": {"commentCreate": {"success": True, "comment": {"url": "cu"}}}})
        self.respond("issueCreate", {"data": {"issueCreate": {"success": True, "issue": {
            "identifier": "HOM-9", "url": "u"}}}})
        self.run_cli("comment", "HOM-1", "x")
        self.assertNotIn("createAsUser", self.last_vars("commentCreate")["i"])
        self.token("lin_oauth_y")
        self.run_cli("comment", "HOM-1", "x")
        self.assertEqual(self.last_vars("commentCreate")["i"]["createAsUser"], "Sesja")
        self.m.ROLA = "Nadzorca"
        self.assertEqual(self.run_cli("create", "--title", "X")[0], 0)
        self.assertEqual(self.last_vars("issueCreate")["i"]["createAsUser"], "Nadzorca")

    def test_direct_gql_write_is_signed(self):  # HOM-623 A2: zrzuty.py posts through gql()
        q = "mutation($i: CommentCreateInput!) { commentCreate(input: $i) { success } }"
        self.respond("commentCreate", {"data": {"commentCreate": {"success": True}}})
        inp = {"issueId": "uuid-1", "body": "x"}
        self.m.gql(q, {"i": inp})
        self.assertEqual(self.last_vars("commentCreate")["i"], inp)
        self.token("lin_oauth_y")
        self.m.gql(q, {"i": inp})
        self.assertEqual(self.last_vars("commentCreate")["i"], {**inp, "createAsUser": "Sesja"})
        self.assertNotIn("createAsUser", inp)

    def test_role_from_environment(self):  # HOM-623 A2
        with mock.patch.dict(os.environ, {"LINEAR_ROLA": "Higiena"}):
            self.assertEqual(load().ROLA, "Higiena")

    def test_assignee_me_is_the_owner_under_app_token(self):  # HOM-623 A3
        self.responses = [r for r in self.responses if "viewer" not in r[0]]
        self.respond("viewer { id app }", {"data": {"viewer": {"id": "u-app", "app": True}}})
        self.respond("issueUpdate", {"data": {"issueUpdate": {"success": True, "issue": ISSUE}}})
        admins = {"nodes": [{"id": "u-owner"}]}
        self.respond("users(", {"data": {"users": admins}})
        self.assertEqual(self.run_cli("update", "HOM-1", "--assignee", "me")[0], 0)
        self.assertEqual(self.last_vars("issueUpdate")["i"], {"assigneeId": "u-owner"})
        for nodes in ([], [{"id": "a"}, {"id": "b"}]):
            admins["nodes"], self.calls[:] = nodes, []
            self.assertEqual(self.run_cli("update", "HOM-1", "--assignee", "me")[0], 2)
            self.assertFalse([q for q, _ in self.calls if "issueUpdate" in q])

    def test_comments_show_app_author(self):  # HOM-623 A4
        base = {"createdAt": "2026-12-27T00:00", "body": "b", "parent": None}
        self.respond("comments(first", {"data": {"issue": {"comments": {"nodes": [
            {**base, "user": None, "botActor": {"name": "Agenci homelab", "userDisplayName": "Sesja"}},
            {**base, "user": None, "botActor": {"name": "Agenci homelab", "userDisplayName": None}},
            {**base, "user": {"name": "Pawel"}, "botActor": None}]}}}})
        out = self.run_cli("comments", "HOM-1")[1]
        self.assertIn("Sesja (via Agenci homelab)\n", out)
        self.assertIn(" Agenci homelab\n", out)
        self.assertIn(" Pawel\n", out)

    def test_comment_key_writes_once(self):
        """HOM-523: a retry with the same --key finds the marker and does not write again."""
        posted = []
        self.respond("issue(id: $id) { id", {"data": {"issue": {"id": "uuid-1", "archivedAt": None}}})

        def fake_post(query, variables, _orig=self.m._post):
            if "comments(first: 250)" in query:
                self.calls.append((query, variables))
                return {"data": {"issue": {"comments": {"nodes": [
                    {"url": f"cu{i}", "body": b} for i, b in enumerate(posted)]}}}}
            if "commentCreate" in query:
                self.calls.append((query, variables))
                posted.append(variables["i"]["body"])
                return {"data": {"commentCreate": {"success": True, "comment": {"url": "new"}}}}
            return _orig(query, variables)

        self.m._post = fake_post
        code, out, _ = self.run_cli("comment", "HOM-1", "Checkpoint", "--key", "hom-1.done")
        self.assertEqual((code, out.strip()), (0, "new"))
        self.assertEqual(posted, ["Checkpoint\n\n`agent-key: hom-1.done`"])
        code, out, err = self.run_cli("comment", "HOM-1", "Checkpoint", "--key", "hom-1.done")
        self.assertEqual((code, out.strip()), (0, "cu0"))
        self.assertIn("already exists", err)
        self.assertEqual(len(posted), 1)
        self.assertEqual(self.run_cli("comment", "HOM-1", "x", "--key", "bad key")[0], 2)

    def test_create_key_creates_once_and_after_timeout(self):
        """HOM-548: same --key twice = one issue; a timeout after the write does not create a second."""
        created = []
        state = {"timeout": True}

        def fake_post(query, variables, _orig=self.m._post):
            if "issues(filter: $f" in query:
                self.calls.append((query, variables))
                needle = variables["f"]["description"]["contains"]
                return {"data": {"issues": {"nodes": [
                    {"identifier": f"HOM-{50 + n}", "url": f"u{n}", "description": d}
                    for n, d in enumerate(created) if needle in d]}}}
            if "issueCreate" in query:
                self.calls.append((query, variables))
                created.append(variables["i"]["description"])
                if state.pop("timeout", False):
                    raise self.m.Fail(3, "network error: timed out")
                return {"data": {"issueCreate": {"success": True, "issue": {
                    "identifier": f"HOM-{49 + len(created)}", "url": "new"}}}}
            return _orig(query, variables)

        self.m._post = fake_post
        code, _, err = self.run_cli("create", "--title", "Nocna kopia", "--description", "D",
                                    "--key", "kopia:2026-11-24")
        self.assertEqual(code, 3)
        self.assertIn("result unknown", err)
        self.assertEqual(created, ["D\n\n`agent-key: kopia:2026-11-24`"])
        code, out, err = self.run_cli("create", "--title", "Nocna kopia", "--description", "D",
                                      "--key", "kopia:2026-11-24")
        self.assertEqual((code, out.strip()), (0, "HOM-50 u0"))
        self.assertIn("already exists", err)
        self.assertEqual(len(created), 1)
        code, out, _ = self.run_cli("create", "--title", "Inna", "--key", "kopia:2026-11-25")
        self.assertEqual(code, 0)
        self.assertEqual(created[1], "`agent-key: kopia:2026-11-25`")
        self.assertEqual(self.run_cli("create", "--title", "x", "--key", "bad key")[0], 2)

    def test_create_key_unreadable_does_not_write(self):
        self.respond("issues(filter: $f", {"errors": [{"message": "timeout"}]})
        code, _, err = self.run_cli("create", "--title", "X", "--key", "k1")
        self.assertEqual(code, 5)
        self.assertIn("result unknown", err)
        self.assertFalse([q for q, _ in self.calls if "issueCreate" in q])

    def test_comment_key_unreadable_does_not_write(self):
        self.respond("comments(first: 250)", {"errors": [{"message": "timeout"}]})
        code, _, err = self.run_cli("comment", "HOM-1", "Checkpoint", "--key", "k1")
        self.assertEqual(code, 5)
        self.assertIn("result unknown", err)
        self.assertFalse([q for q, _ in self.calls if "commentCreate" in q])

    def test_comment_raport_rejects_bad_report(self):
        """HOM-550: --raport writes nothing when `raport check` fails, exit 6."""
        code, _, err = self.run_cli("comment", "HOM-1", "**Status:** prawie gotowe", "--raport")
        self.assertEqual(code, 6)
        self.assertIn("nothing written", err)
        self.assertIn("Zmiany", err)
        self.assertFalse([q for q, _ in self.calls if "commentCreate" in q])

    def test_comment_raport_passes_good_report(self):
        self.respond("issue(id: $id) { id", {"data": {"issue": {"id": "uuid-1", "archivedAt": None}}})
        self.respond("commentCreate", {"data": {"commentCreate": {"success": True, "comment": {"url": "cu"}}}})
        body = "**Zmiany**\n- x\n\n**Weryfikacja**\n- CI na abc1234\n\n**Status:** gotowe\n"
        code, out, _ = self.run_cli("comment", "HOM-1", body, "--raport")
        self.assertEqual((code, out.strip()), (0, "cu"))
        self.assertEqual(self.last_vars("commentCreate")["i"]["body"], body)

    def test_api_error_exit_3(self):
        self.respond("description relations", {"errors": [{"message": "Entity not found: Issue"}]})
        code, _, err = self.run_cli("get", "HOM-404")
        self.assertEqual(code, 3)
        self.assertIn("Entity not found", err)

    def test_missing_key_file_exit_4(self):
        m = load()
        m.TOKEN_FILE = os.path.join(_mkdtemp(), "none")
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = m.main(["get", "HOM-1"])
        self.assertEqual(code, 4)
        self.assertIn("no key file", err.getvalue())

    def test_token_never_printed(self):
        d = _mkdtemp()
        tok = os.path.join(d, "t")
        Path(tok).write_text("lin_api_SECRET123\n")
        m = load()
        m.TOKEN_FILE = tok
        self.assertEqual(m._token(), "lin_api_SECRET123")
        self.assertNotIn("SECRET", SCRIPT.read_text())


class ArchivedAndLimitTest(unittest.TestCase):
    """HOM-2192: a comment restores an archived issue; a create refused for the plan limit keeps its content."""
    PARKING = "HOM-90"
    LIMIT = "Usage limit exceeded: this workspace has exceeded the free issue limit"

    def setUp(self):
        self.m = load()
        self.archived = {"HOM-1": True, "HOM-2": False, "HOM-3": True, self.PARKING: False}
        self.comments = {}  # identifier -> bodies
        self.writes = []
        self.refuse = {}  # part of a mutation name -> error message
        self.parking = True

        def error(text):
            return {"errors": [{"message": text}]}

        def fake_post(query, variables):
            for name, text in self.refuse.items():
                if name in query:
                    return error(text)
            ident = variables.get("id", "").replace("uuid-", "")
            if "issueUnarchive" in query:
                self.writes.append(("unarchive", ident))
                self.archived[ident] = False
                return {"data": {"issueUnarchive": {"success": True}}}
            if "commentCreate" in query:
                ident = variables["i"]["issueId"].replace("uuid-", "")
                self.writes.append(("comment", ident))
                self.comments.setdefault(ident, []).append(variables["i"]["body"])
                return {"data": {"commentCreate": {"success": True, "comment": {"url": "c-url"}}}}
            if "comments(first: 250)" in query:
                return {"data": {"issue": {"comments": {"nodes": [
                    {"url": "c-old", "body": b} for b in self.comments.get(ident, [])]}}}}
            if "issues(filter: $f" in query:
                want = variables["f"]["description"]["contains"]
                hit = self.parking and self.m._PARKING_KEY in want
                return {"data": {"issues": {"nodes": [
                    {"identifier": self.PARKING, "url": "p-url", "description": want}] if hit else []}}}
            if "team(id:" in query:
                return {"data": TEAM}
            if "issue(id: $id) { id" in query:
                if ident not in self.archived:
                    return error("Entity not found: Issue")
                return {"data": {"issue": {"id": f"uuid-{ident}", "archivedAt":
                                           "2026-12-04T00:53:00.000Z" if self.archived[ident] else None}}}
            raise AssertionError("unexpected query: " + query[:80])

        self.m._post = fake_post
        self.m._is_app = lambda: False

    run_cli = LinearTest.run_cli

    def test_comment_restores_an_archived_issue_first(self):  # A5
        code, out, err = self.run_cli("comment", "HOM-1", "raport")
        self.assertEqual((code, out.strip()), (0, "c-url"))
        self.assertEqual(self.writes, [("unarchive", "HOM-1"), ("comment", "HOM-1")])
        self.assertIn("HOM-1 was archived, restored", err)
        self.writes.clear()
        self.assertEqual(self.run_cli("comment", "HOM-2", "raport")[0], 0)
        self.assertEqual(self.writes, [("comment", "HOM-2")])

    def test_comment_repeated_with_the_same_key_does_not_restore_again(self):  # A5
        self.assertEqual(self.run_cli("comment", "HOM-1", "raport", "--key", "k1")[0], 0)
        self.archived["HOM-1"] = True  # archived again before the retry
        self.writes.clear()
        code, out, _ = self.run_cli("comment", "HOM-1", "raport", "--key", "k1")
        self.assertEqual((code, out.strip(), self.writes), (0, "c-old", []))

    def test_comment_that_fails_after_the_restore_says_the_issue_is_restored(self):  # A5
        self.refuse["commentCreate"] = "internal error"
        code, out, err = self.run_cli("comment", "HOM-1", "raport", "--key", "k1")
        self.assertEqual((code, out), (3, ""))
        self.assertIn("HOM-1 was archived, restored", err)
        self.assertIn("internal error", err)
        self.assertEqual(self.writes, [("unarchive", "HOM-1")])
        del self.refuse["commentCreate"]
        self.assertEqual(self.run_cli("comment", "HOM-1", "raport", "--key", "k1")[0], 0)
        self.assertEqual(self.writes, [("unarchive", "HOM-1"), ("comment", "HOM-1")])

    def test_comment_is_not_written_when_the_restore_is_refused(self):  # A5
        self.refuse["issueUnarchive"] = self.LIMIT
        code, _, err = self.run_cli("comment", "HOM-1", "raport")
        self.assertEqual((code, self.writes), (3, []))
        self.assertIn("free issue limit", err)

    def test_przywroc_restores_each_archived_issue_and_reports_the_rest(self):  # A7
        code, out, err = self.run_cli("przywroc", "HOM-1", "HOM-2", "HOM-77", "HOM-3")
        self.assertEqual(self.writes, [("unarchive", "HOM-1"), ("unarchive", "HOM-3")])
        self.assertEqual(out.splitlines(), ["HOM-1 restored", "HOM-2 not archived", "HOM-3 restored"])
        self.assertEqual(code, 3)
        self.assertIn("HOM-77", err)
        self.assertEqual(self.run_cli("przywroc", "HOM-2")[0], 0)

    def parked(self):
        body, = self.comments[self.PARKING]
        return body, json.loads(body.split("```json\n")[1].split("\n```")[0])

    def test_create_refused_for_the_limit_keeps_the_whole_content(self):  # A6
        self.refuse["issueCreate"] = self.LIMIT
        argv = ("create", "--title", "Nowe", "--description", "Zakres\n```\nkod\n```", "--label", "agent",
                "--priority", "2", "--related", "HOM-2", "--link", "https://x|X", "--key", "k9")
        code, out, err = self.run_cli(*argv)
        self.assertEqual((code, out), (7, ""))
        self.assertIn("c-url", err)
        body, args = self.parked()
        self.assertIn("`agent-key: odlozone:k9`", body)
        self.assertEqual(args, {"title": "Nowe", "description": "Zakres\n```\nkod\n```", "label": ["agent"],
                                "priority": 2, "related": ["HOM-2"], "link": ["https://x|X"], "key": "k9"})
        self.assertEqual(self.run_cli(*argv)[0], 7)  # a retry parks nothing twice
        self.assertEqual(len(self.comments[self.PARKING]), 1)

    def test_create_refused_for_the_limit_without_a_key_gets_one(self):  # A6
        self.refuse["issueCreate"] = self.LIMIT
        for _ in range(2):
            self.assertEqual(self.run_cli("create", "--title", "Nowe", "--description", "D")[0], 7)
        _, args = self.parked()
        self.assertRegex(args["key"], r"^odlozone-[0-9a-f]{16}$")

    def test_create_refused_for_another_reason_is_not_parked(self):  # A6
        for text in ("Rate limit exceeded", "Argument Validation Error"):
            self.refuse["issueCreate"] = text
            self.assertEqual(self.run_cli("create", "--title", "Nowe")[0], 3)
        self.assertEqual(self.comments, {})

    def test_create_that_cannot_be_parked_says_so(self):  # A6
        self.refuse["issueCreate"] = self.LIMIT
        self.parking = False
        code, _, err = self.run_cli("create", "--title", "Nowe")
        self.assertEqual(code, 3)
        self.assertIn("free issue limit", err)
        self.assertIn("NOT kept", err)
        self.parking = True
        self.refuse["commentCreate"] = "internal error"
        code, _, err = self.run_cli("create", "--title", "Nowe")
        self.assertEqual(code, 3)
        self.assertIn("NOT kept", err)


if __name__ == "__main__":
    unittest.main()
