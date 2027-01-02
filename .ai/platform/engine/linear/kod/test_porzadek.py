#!/usr/bin/env python3
"""Tests of the scheduled Linear tidy-up (HOM-2192): the real client and archive rules on a fake Linear."""
import contextlib
import io
import json
import os
import re
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import test_archiwum as base  # noqa: E402

LIMIT = "Usage limit exceeded: this workspace has exceeded the free issue limit"
PARKING = 90


class FakeLinear(base.FakeLinear):
    """Also creates issues, finds them by their key and edits comments."""

    def __init__(self, fail):
        super().__init__(fail)
        self.created, self.writes = [], []
        self.no_create = None  # an error instead of the next creations

    def answer(self, query, v):
        if "issueCreate(" in query:
            if self.no_create:
                raise self.fail(3, "Linear API error: " + self.no_create)
            n = max(self.issues) + 1
            self.add(n, state="unstarted", description=v["i"].get("description") or "")
            self.created.append(v["i"])
            return {"issueCreate": {"success": True, "issue": {"identifier": f"HOM-{n}", "url": f"u/HOM-{n}"}}}
        if "issues(filter: $f" in query:
            want = v["f"]["description"]["contains"]
            return {"issues": {"nodes": [dict(self.node(i), url=f"u/{i['identifier']}")
                                         for i in self.issues.values() if want in i["description"]]}}
        if "commentUpdate" in query:
            for i in self.issues.values():
                for c in i["comments"]:
                    if c["id"] == v["id"]:
                        c["body"] = v["b"]
            return {"commentUpdate": {"success": True}}
        if "team(id:" in query:
            return {"team": {"id": "t", "states": {"nodes": []}, "labels": {"nodes": [
                {"id": "l-bug", "name": "Bug", "isGroup": False, "parent": None}]}}}
        for name in ("issueRelationCreate", "attachmentCreate"):
            if name in query:
                self.writes.append((name, v["i"]))
                return {name: {"success": True}}
        return super().answer(query, v)


class Case(base.Case):
    def setUp(self):
        super().setUp()
        self.m = base.load("porzadek", HERE / "porzadek")
        self.api = FakeLinear(self.client.Fail)
        self.client._post = self.api.post
        self.client._is_app = lambda: False
        self.api.add(PARKING, state="backlog", description="x\n`agent-key: linear-odlozone-zgloszenia`")
        self.ledger = []
        self.m.load = {"linear": self.client, "archiwum": self.arch}.__getitem__
        self.m.events = lambda: self.ledger
        self.m.record = lambda data: self.ledger.append({"ts": base.ago(0), "data": data})
        self.m.locked = contextlib.nullcontext

    def run_job(self, *argv, code=0):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            got = self.m.main(list(argv))
        self.out, self.err = out.getvalue(), err.getvalue()
        self.assertEqual(got, code, self.out + self.err)
        return self.ledger[-1]["data"] if self.ledger else None

    def fill(self, count, start=1000):
        for n in range(start, start + count):
            self.api.add(n, state="backlog")

    def park(self, i=0, **args):
        """What the client leaves when Linear refuses `create`, written by the client itself."""
        self.api.issues[PARKING]["comments"].append(None)
        a = self.client.parser().parse_args(["create", "--title", "x"])
        for k, value in args.items():
            setattr(a, k, value)
        kept = {}
        with mock.patch.object(self.client, "_write_comment",
                               lambda ident, body, key: kept.update(body=body, key=key) or "u"):
            with self.assertRaises(self.client.Fail):
                self.client._park(a, args.get("description"), "refused")
        self.api.issues[PARKING]["comments"][-1] = {
            "id": f"park-{len(self.api.issues[PARKING]['comments'])}", "createdAt": base.ago(1),
            "body": f"{kept['body']}\n\n`agent-key: {kept['key']}`"}

    def parked(self):
        return [c["body"] for c in self.api.issues[PARKING]["comments"]]


class RunTest(Case):
    def test_a_run_archives_and_records_what_went_and_what_stayed_and_why(self):  # A3
        self.api.add(1)
        self.api.add(2, closed_h=3)
        self.api.add(3, labels=[base.OWNER_LABEL], closed_h=24 * 9)
        self.api.add(4, closed_h=24 * 9, comments=[(base.ASK, 24 * 8)])
        self.api.add(5, comments=[(base.ASK, 50)], history=[(base.OWNER_LABEL, 40)])
        self.api.add(6, closed_h=24 * 9, description=self.arch.AUDIT_SUMMARY_MARKER)
        data = self.run_job()
        self.assertEqual(data, {
            "ok": True, "archived": ["HOM-1", "HOM-5"], "released": ["HOM-5"],
            "kept": {"grace": ["HOM-2"], "label " + base.OWNER_LABEL: ["HOM-3"],
                     "owner ask after the close": ["HOM-4"], "audit summary target": ["HOM-6"]},
            "held": ["HOM-3", "HOM-4"], "active": 5, "open": 1, "created": [], "errors": [], "alarm": False})

    def test_nothing_to_do_is_a_recorded_success(self):  # A3
        self.assertEqual(self.run_job()["archived"], [])

    def test_the_short_grace_only_at_235_active_after_the_normal_pass(self):  # A5, A6
        self.api.add(1, closed_h=13)
        self.api.add(2, closed_h=11)
        self.api.add(3)
        self.fill(231)  # + the parking issue + HOM-1, HOM-2 = 234 after the normal pass
        self.assertEqual(self.run_job()["archived"], ["HOM-3"])
        self.fill(1, start=2000)
        data = self.run_job()
        self.assertEqual((data["archived"], data["active"]), (["HOM-1"], 234))

    def test_both_passes_share_the_upper_bound(self):  # A7
        self.arch.MAX_PER_RUN = 2
        self.api.add(1)
        for n in (2, 3):
            self.api.add(n, closed_h=13)
        self.fill(240)
        self.assertEqual(self.run_job()["archived"], ["HOM-1", "HOM-2"])

    def test_too_many_active_alarms_once_a_day(self):  # A6
        self.fill(254)
        self.assertTrue(self.run_job(code=1)["alarm"])
        self.assertFalse(self.run_job()["alarm"])
        self.ledger = [{"ts": base.ago(25), "data": {"alarm": True}}]
        self.assertTrue(self.run_job(code=1)["alarm"])

    def test_a_github_error_archives_nothing_and_fails_and_is_recorded(self):  # A7
        def broken(client):
            raise client.Fail(3, "gh pr failed")
        self.arch.in_work = broken
        self.api.add(1)
        data = self.run_job(code=1)
        self.assertEqual((data["ok"], data["errors"], self.api.archived), (False, ["archive: gh pr failed"], []))

    def test_a_refused_issue_does_not_stop_the_rest_of_the_run(self):  # A7
        self.api.add(1)
        self.api.add(2)
        self.api.refuse[1] = False
        self.park(title="Nowe", key="k1")
        data = self.run_job(code=1)
        self.assertEqual((data["archived"], data["created"]), (["HOM-2"], ["HOM-91"]))
        self.assertEqual(data["kept"], {"refused by Linear": ["HOM-1"]})

    def test_a_crash_is_recorded_too(self):  # A7
        self.arch.closed_issues = lambda client: 1 / 0
        self.assertEqual(self.run_job(code=1)["errors"], ["archive: ZeroDivisionError"])


class ReplayTest(Case):
    def test_a_parked_issue_is_created_with_everything_and_the_comment_names_it(self):  # A6
        self.api.add(5, state="started")
        self.park(title="Nowe", description="Zakres\n```\nkod\n```", label=["Bug"], priority=2,
                  related=["HOM-5"], link=["https://x|X"], key="k1")
        self.assertEqual(self.run_job()["created"], ["HOM-91"])
        new, = self.api.created
        self.assertEqual((new["title"], new["labelIds"], new["priority"]), ("Nowe", ["l-bug"], 2))
        self.assertEqual(new["description"], "Zakres\n```\nkod\n```\n\n`agent-key: k1`")
        self.assertEqual([w[0] for w in self.api.writes], ["issueRelationCreate", "attachmentCreate"])
        body, = self.parked()
        self.assertTrue(body.startswith("Założone jako HOM-91 u/HOM-91"), body)
        self.assertIn("`agent-key: odlozone:k1`", body)
        self.assertEqual(self.run_job()["created"], [])
        self.assertEqual(len(self.api.created), 1)

    def test_an_issue_created_by_a_broken_run_is_not_created_twice(self):  # A6
        self.api.add(7, state="backlog", description="D\n\n`agent-key: k1`")
        self.park(title="Nowe", related=["HOM-7"], key="k1")
        self.run_job()
        self.assertEqual((self.api.created, len(self.api.writes)), ([], 1))
        self.assertTrue(self.parked()[0].startswith("Założone jako HOM-7 "))

    def test_an_issue_that_already_exists_is_not_counted_as_created(self):  # HOM-2237 A1
        self.api.add(7, state="backlog", description="D\n\n`agent-key: k1`")
        self.park(title="Nowe", key="k1")
        self.park(title="Drugie", key="k2")
        before = self.run_job()
        self.assertEqual(before["created"], ["HOM-91"])
        again = self.run_job()
        self.assertEqual((before["active"], before["open"]), (again["active"], again["open"]))

    def test_a_new_issue_counts_once_when_its_comment_edit_fails(self):  # HOM-2237 A1
        self.park(title="Nowe", key="k1")
        answer = self.api.answer

        def refuse_edit(query, v):
            if "commentUpdate" in query:
                raise self.client.Fail(3, "edit refused")
            return answer(query, v)
        with mock.patch.object(self.api, "answer", refuse_edit):
            self.assertEqual(self.run_job(code=1)["created"], ["HOM-91"])
        self.assertEqual(self.run_job()["created"], [])

    def test_an_archived_issue_with_the_key_gets_no_writes(self):  # A6
        self.api.add(7, description="D\n\n`agent-key: k1`", archived=True)
        self.park(title="Nowe", related=["HOM-5"], key="k1")
        self.run_job()
        self.assertEqual((self.api.created, self.api.writes), ([], []))

    def test_a_limit_that_still_holds_keeps_the_comments_and_alarms(self):  # A6
        self.park(title="Nowe", key="k1")
        self.park(title="Drugie", key="k2")
        before = self.parked()
        self.api.no_create = LIMIT
        data = self.run_job(code=1)
        self.assertEqual((self.parked(), data["created"], len(data["errors"])), (before, [], 1))
        self.assertIn("free issue limit", data["errors"][0])

    def test_a_broken_parked_comment_does_not_block_the_others(self):  # A6
        self.park(title="Zły", key="k0", label=["nie ma"])
        self.park(title="Nowe", key="k1")
        broken = self.api.issues[PARKING]["comments"]
        broken.insert(0, dict(broken[0], id="x", body="Odłożone, bo Linear odmówił\n\n`agent-key: odlozone:k9`"))
        broken.insert(0, dict(broken[0], id="y", body="Odłożone, bo Linear odmówił\n\n```json\n"
                              '{"title": "a", "key": "k8", "fn": "x"}\n```\n\n`agent-key: odlozone:k8`'))
        data = self.run_job(code=1)
        self.assertEqual(data["created"], ["HOM-91"])
        self.assertEqual([re.match(r"parked (\S+):", e)[1] for e in data["errors"]], ["k8", "k9", "k0"])

    def test_other_comments_are_left_alone_and_a_missing_parking_issue_fails(self):  # A6
        self.api.issues[PARKING]["comments"].append({"id": "z", "body": "uwaga", "createdAt": base.ago(1)})
        self.run_job()
        self.assertEqual(self.parked(), ["uwaga"])
        del self.api.issues[PARKING]
        self.api.add(1)
        self.assertEqual(self.run_job(code=1)["archived"], ["HOM-1"])


class WatchTest(Case):
    def test_freshness_fails_without_a_run_for_13_hours(self):  # A7
        self.run_job("swiezosc", code=1)
        self.ledger = [{"ts": base.ago(12), "data": {"ok": True}}]
        self.run_job("swiezosc")
        self.ledger = [{"ts": base.ago(14), "data": {"ok": True}}]
        self.run_job("swiezosc", code=1)

    def test_the_owner_line_says_how_many_and_what_is_held(self):  # A3
        self.run_job("stan")
        self.assertEqual(self.out, "Linear: automat jeszcze nie sprzątał.\n")
        data = {"ok": True, "active": 180, "open": 136, "held": ["HOM-3"]}
        self.ledger = [{"ts": base.ago(2), "data": data}]
        self.run_job("stan")
        self.assertEqual(self.out, "Linear: 180 aktywnych zadań, w tym 136 otwartych; sprzątanie 2 h temu; "
                                   "zamknięte, a trzymane ponad 7 dni: HOM-3.\n")
        self.ledger = [{"ts": base.ago(2), "data": {"ok": False, "held": []}}]
        self.run_job("stan")
        self.assertEqual(self.out, "Linear: sprzątanie 2 h temu nieudane.\n")


@unittest.skipUnless(os.name == "posix", "flock and the ledger need Linux")
class HostTest(unittest.TestCase):
    def test_a_second_run_at_the_same_time_fails(self):  # A7
        with tempfile.TemporaryDirectory() as d:
            m = base.load("porzadek", HERE / "porzadek")
            m.LOCK = os.path.join(d, "lock")
            with m.locked(), self.assertRaises(SystemExit) as e:
                m.main([])
            self.assertIn("another run", str(e.exception.code))

    def test_the_event_reaches_the_real_ledger(self):  # A3
        with tempfile.TemporaryDirectory() as d, mock.patch.dict(
                os.environ, {"ZDARZENIA_PLIK": os.path.join(d, "z.jsonl")}):
            m = base.load("porzadek", HERE / "porzadek")
            m.record({"ok": True})
            line = json.loads(Path(d, "z.jsonl").read_text(encoding="utf-8"))
            self.assertEqual((line["type"], line["source"], line["data"]), (m.EVENT, "linear", {"ok": True}))
            self.assertEqual(len(m.events()), 1)


if __name__ == "__main__":
    unittest.main()
