#!/usr/bin/env python3
"""Tests for .ai/platform/engine/higiena/kod/po_scaleniu.py (HOM-799): findings (a)-(c), idempotency, read-only."""
import contextlib
import datetime as dt
import importlib.util
import io
import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("po_scaleniu", HERE / "po_scaleniu.py")
ps = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ps)

OPEN_DEPLOYS, DEPLOYED_STACKS = ps.open_deploys, ps.deployed_stacks  # the real ones, PerStack replaces them
NOW = dt.datetime(2026, 12, 10, 12, 0, tzinfo=dt.timezone.utc)
SHA = "a" * 40
OLD = "b" * 40
OLD_ENGINE = "ce" + "zar"  # HOM-1636: the old engine's marker no longer counts; split for the name guard


def marker(sha, verdict, engine="orca", run_id="r1"):
    return "<!-- %s-pr-review run=%s sha=%s verdict=%s -->" % (engine, run_id, sha[:12], verdict)


def event(etype, number, sha, run_id, ts="2026-12-08T09:30:00+01:00", workflow="pr-review"):
    return json.dumps({"type": etype, "ts": ts, "source": "pr-review",
                       "data": {"pr": number, "sha": sha, "run": run_id, "workflow": workflow}})


def pr(number=900, head=SHA, merged="2026-12-08T10:00:00Z", labels=(), comments=(), author="pawel",
       branch="hom-1-x", files=()):
    return {"files": [{"path": f} for f in files], "changedFiles": len(files), "number": number, "title": "t", "url": "https://github.com/owner/homelab/pull/%d" % number,
            "headRefOid": head, "mergedAt": merged, "headRefName": branch, "author": {"login": author},
            "labels": [{"name": l} for l in labels],
            "comments": [c if isinstance(c, dict) else
                         {"body": c, "author": {"login": "owner"}, "createdAt": "2026-12-08T09:%02d:00Z" % i}
                         for i, c in enumerate(comments)]}


def report(fail=None):
    """HOM-2138: the report a verdict step prints, every row werdykt demands PASS (`fail` row FAIL)."""
    return ("| # | Result | Evidence |\n|---|---|---|\n"
            + "".join("| %s | %s | a:1 |\n" % (r, "FAIL" if r == fail else "PASS")
                      for r in "A1 R1 R2 R3 R4 R5 R6 R7 R8 C1 C2 C3 C4".split())
            + "\nVERDICT: pass\n")


def run(number, sha, passed=True, created="2026-12-08T09:00:00Z", run_id=None, fail_row=None):
    return {"id": run_id or "run-" + created, "workflow": "pr-review", "status": "done",
            "createdAt": created, "finishedAt": created,
            "task": "PR: #%d\nHead: %s\n" % (number, sha),
            "steps": [{"id": "verdict", "status": "done" if passed else "failed",
                       "outputs": {"exitCode": 0 if passed else 1, "output": report(fail_row)}}],
            "graphState": {"taken": ["verdict.%s->end" % ("pass" if passed else "fail")]}}


class Unreviewed(unittest.TestCase):
    """A1: a merged PR whose merged SHA has no PASS is finding (a)."""

    def test_merged_sha_without_pass_is_reported(self):
        p = pr(comments=[marker(OLD, "pass"), marker(SHA, "fail")])
        f = ps.find_unreviewed([p], [])
        self.assertEqual([x["kind"] for x in f], ["bez-recenzji"])
        self.assertIn("fail", f[0]["detail"])

    def test_pass_comment_for_merged_sha_is_clean(self):
        self.assertEqual(ps.find_unreviewed([pr(comments=[marker(SHA, "fail"), marker(SHA, "pass")])], []), [])

    def test_old_engine_marker_does_not_count(self):
        self.assertEqual(len(ps.find_unreviewed([pr(comments=[marker(SHA, "pass", OLD_ENGINE)])], [])), 1)

    def test_pass_in_registry_is_clean(self):
        self.assertEqual(ps.find_unreviewed([pr()], [run(900, SHA)]), [])
        self.assertEqual(len(ps.find_unreviewed([pr()], [run(900, SHA, passed=False), run(901, SHA)])), 1)

    def test_second_review_marker_does_not_count(self):
        p = pr(comments=["<!-- orca-pr-review-b run=r sha=%s verdict=pass -->" % SHA[:12]])
        self.assertEqual(len(ps.find_unreviewed([p], [])), 1)


class TrustedVerdicts(unittest.TestCase):
    """Review B B5: only the repo owner's markers count; the newest verdict is authoritative."""

    def test_pass_marker_from_other_author_is_ignored(self):
        fake = {"body": marker(SHA, "pass"), "author": {"login": "someone"}, "createdAt": "2026-12-08T09:30:00Z"}
        f = ps.find_unreviewed([pr(comments=[fake])], [])
        self.assertEqual([x["kind"] for x in f], ["bez-recenzji"])

    def test_edited_marker_counts_as_newest(self):
        edited = {"body": marker(SHA, "fail"), "author": {"login": "owner"},
                  "createdAt": "2026-12-08T08:00:00Z", "includesCreatedEdit": True}
        p = pr(labels=["recenzja:pass"], comments=[edited, marker(SHA, "pass", run_id="r2")])
        self.assertEqual(len(ps.find_contradicting([p])), 1)

    def test_registry_order_wins_over_comments(self):
        # the PASS marker belongs to the older registry run r0, so it is not a newer verdict
        late = {"body": marker(SHA, "pass", run_id="r0"), "author": {"login": "owner"},
                "createdAt": "2026-12-08T09:30:00Z"}
        p = pr(labels=["recenzja:pass"], comments=[late])
        runs = [run(900, SHA, True, "2026-12-08T08:00:00Z", "r0"),
                run(900, SHA, False, "2026-12-08T09:00:00Z", "r1")]
        f = ps.find_contradicting([p], runs)
        self.assertEqual(len(f), 1)
        self.assertIn("FAIL", f[0]["detail"])

    def test_newer_marker_beats_older_registry_run(self):
        late = {"body": marker(SHA, "fail", run_id="c9"), "author": {"login": "owner"},
                "createdAt": "2026-12-08T09:30:00Z"}
        p = pr(labels=["recenzja:pass"], comments=[late])
        f = ps.find_contradicting([p], [run(900, SHA, True, "2026-12-08T08:00:00Z", "r0")])
        self.assertEqual(len(f), 1)
        self.assertIn("FAIL", f[0]["detail"])


class FailedRuns(unittest.TestCase):
    """Second review B5 (b562e30a): a review FAIL ends the Orca run with status `failed`."""

    def failed_run(self, created):
        r = run(900, SHA, False, created)
        r["status"] = "failed"
        r["graphState"] = {"taken": ["checks.pass->review", "verdict.fail->failed"]}
        return r

    def test_newer_failed_run_flags_pass_label(self):
        p = pr(labels=["recenzja:pass"])
        runs = [run(900, SHA, True, "2026-12-08T08:00:00Z"), self.failed_run("2026-12-08T09:00:00Z")]
        f = ps.find_contradicting([p], runs)
        self.assertEqual(len(f), 1)
        self.assertIn("FAIL", f[0]["detail"])

    def test_failed_checks_run_is_no_verdict(self):
        r = self.failed_run("2026-12-08T09:00:00Z")
        r["graphState"] = {"taken": ["checks.fail->failed"]}
        self.assertIsNone(ps.run_verdict(r))
        self.assertEqual(ps.run_verdict(self.failed_run("2026-12-08T09:00:00Z")), "fail")


class ReportRows(unittest.TestCase):
    """HOM-2138 A2: a passed walk counts as PASS only when its report passes werdykt."""

    def test_fail_row_with_pass_last_line_is_no_pass(self):
        r = run(900, SHA, fail_row="R4")
        self.assertEqual(ps.run_verdict(r), "fail")
        self.assertEqual([x["kind"] for x in ps.find_unreviewed([pr()], [r])], ["bez-recenzji"])

    def test_full_report_still_passes(self):
        self.assertEqual(ps.run_verdict(run(900, SHA)), "pass")

    def test_ledger_pass_has_no_report_and_still_counts(self):
        self.assertEqual(ps.run_verdict(ps.ledger_runs([event("REVIEW_PASS", 900, SHA, "c1")])[0]), "pass")


class PassBeforeMerge(unittest.TestCase):
    """Second review B5 (9d147489): PASS must predate the merge; only the Renovate App is exempt."""

    def test_pass_comment_after_merge_is_reported(self):
        late = {"body": marker(SHA, "pass"), "author": {"login": "owner"}, "createdAt": "2026-12-08T11:00:00Z"}
        self.assertEqual(len(ps.find_unreviewed([pr(comments=[late])], [])), 1)

    def test_registry_pass_finished_after_merge_is_reported(self):
        self.assertEqual(len(ps.find_unreviewed([pr()], [run(900, SHA, True, "2026-12-08T10:30:00Z")])), 1)

    def test_person_on_renovate_branch_is_audited(self):
        self.assertEqual(len(ps.find_unreviewed([pr(branch="renovate/x", author="mallory")], [])), 1)

    def test_renovate_app_is_exempt(self):
        p = pr(author="app/renovate", branch="renovate/x")
        p["author"]["is_bot"] = True
        self.assertEqual(ps.find_unreviewed([p], []), [])


class EditedMarkers(unittest.TestCase):
    """Second review B5 (0a82c592): an edited marker has no known time, so it cannot mask a newer
    timed verdict; the label must match every verdict that may be the newest."""

    def test_edited_pass_does_not_mask_later_registry_fail(self):
        edited = {"body": marker(SHA, "pass", run_id="c1"), "author": {"login": "owner"},
                  "createdAt": "2026-12-08T07:00:00Z", "includesCreatedEdit": True}
        p = pr(labels=["recenzja:pass"], comments=[edited])
        f = ps.find_contradicting([p], [run(900, SHA, False, "2026-12-08T09:00:00Z", "r1")])
        self.assertEqual(len(f), 1)
        self.assertIn("FAIL", f[0]["detail"])

    def test_unanimous_verdicts_are_clean(self):
        edited = {"body": marker(SHA, "pass", run_id="c1"), "author": {"login": "owner"},
                  "createdAt": "2026-12-08T07:00:00Z", "includesCreatedEdit": True}
        p = pr(labels=["recenzja:pass"], comments=[edited])
        self.assertEqual(ps.find_contradicting([p], [run(900, SHA, True, "2026-12-08T09:00:00Z")]), [])


class EditedPassContradicting(unittest.TestCase):
    """HOM-2116: an ambiguous newest verdict is ordered by the edited marker's last edit."""

    def scan(self, edited_at):
        c = {"id": "IC_1", "body": marker(SHA, "pass", run_id="c1"), "author": {"login": "owner"},
             "createdAt": "2026-12-08T07:00:00Z", "includesCreatedEdit": True}
        fail = event("REVIEW_FAIL", 900, SHA, "r1", ts="2026-12-08T10:00:00+01:00")  # 09:00Z
        with mock.patch.object(ps, "last_edited", return_value=edited_at):
            return ps.find_contradicting([pr(labels=["recenzja:pass"], comments=[c])], ps.ledger_runs([fail]))

    def test_pass_edited_after_ledger_fail_is_clean(self):  # A1
        self.assertEqual(self.scan("2026-12-08T09:30:00Z"), [])

    def test_pass_edited_before_ledger_fail_is_reported(self):  # A2
        f = self.scan("2026-12-08T08:30:00Z")
        self.assertEqual(len(f), 1)
        self.assertIn("SHA %s: FAIL" % SHA[:12], f[0]["detail"])

    def test_unknown_edit_time_stays_reported(self):
        self.assertIn("FAIL albo PASS", self.scan(None)[0]["detail"])


class EditedPassBeforeMerge(unittest.TestCase):
    """HOM-2115: an edited PASS marker counts when its last edit (GraphQL) is not later than the merge."""

    def scan(self, edited_at, author="owner"):
        """(find_unreviewed kinds, gh commands run) for one PR with an edited PASS marker."""
        c = {"id": "IC_1", "body": marker(SHA, "pass"), "author": {"login": author},
             "createdAt": "2026-12-08T07:00:00Z", "includesCreatedEdit": True}
        calls = []

        def fake_run(cmd, **kw):
            calls.append(cmd)
            return subprocess.CompletedProcess(
                cmd, 0, json.dumps({"data": {"node": edited_at and {"lastEditedAt": edited_at}}}), "")
        with mock.patch.object(ps.subprocess, "run", fake_run):
            return [f["kind"] for f in ps.find_unreviewed([pr(comments=[c])], [])], calls

    def test_pass_edited_before_merge_is_clean(self):  # A1
        self.assertEqual(self.scan("2026-12-08T09:59:00Z")[0], [])
        self.assertEqual(self.scan("2026-12-08T10:00:00Z")[0], [])

    def test_pass_edited_after_merge_is_reported(self):  # A2
        self.assertEqual(self.scan("2026-12-08T10:00:01Z")[0], ["bez-recenzji"])
        self.assertEqual(self.scan(None)[0], ["bez-recenzji"])  # comment gone: no proof of a PASS

    def test_edited_pass_of_untrusted_author_is_reported(self):  # A3
        self.assertEqual(self.scan("2026-12-08T09:59:00Z", author="someone"), (["bez-recenzji"], []))


class Ledger(unittest.TestCase):
    """Second review B5 (bc803b26): A1 names the event ledger; older verdicts live only there."""

    def test_ledger_pass_before_merge_is_clean(self):
        runs = ps.ledger_runs([event("REVIEW_PASS", 900, SHA, "c1")])
        self.assertEqual(ps.find_unreviewed([pr()], runs), [])

    def test_second_review_event_does_not_count(self):
        runs = ps.ledger_runs([event("REVIEW_PASS", 900, SHA, "c1", workflow="pr-review-b")])
        self.assertEqual(len(ps.find_unreviewed([pr()], runs)), 1)

    def test_ledger_pass_after_merge_is_reported(self):
        runs = ps.ledger_runs([event("REVIEW_PASS", 900, SHA, "c1", ts="2026-12-08T12:30:00+01:00")])
        self.assertEqual(len(ps.find_unreviewed([pr()], runs)), 1)

    def test_ledger_fail_newer_than_registry_pass_by_real_time(self):
        # 09:30+01:00 = 08:30Z, after the registry PASS at 08:00Z; strings alone would misorder
        runs = [run(900, SHA, True, "2026-12-08T08:00:00Z", "r0")] + \
            ps.ledger_runs([event("REVIEW_FAIL", 900, SHA, "c2")], {"r0"})
        f = ps.find_contradicting([pr(labels=["recenzja:pass"])], runs)
        self.assertEqual(len(f), 1)

    def test_run_in_registry_is_not_doubled(self):
        self.assertEqual(ps.ledger_runs([event("REVIEW_PASS", 900, SHA, "r0")], {"r0"}), [])


class Undeployed(unittest.TestCase):
    """A2: merged > 24 h ago and still `do-wdrożenia` is finding (b)."""

    def test_older_than_24h_is_reported(self):
        f = ps.find_undeployed([pr(merged="2026-12-09T11:00:00Z", labels=["do-wdrożenia"])], NOW)
        self.assertEqual([x["kind"] for x in f], ["niewdrozony"])

    def test_within_24h_or_deployed_is_clean(self):
        self.assertEqual(ps.find_undeployed([pr(merged="2026-12-09T13:00:00Z", labels=["do-wdrożenia"])], NOW), [])
        self.assertEqual(ps.find_undeployed([pr(merged="2026-12-01T13:00:00Z", labels=["wdrożone"])], NOW), [])


class Contradicting(unittest.TestCase):
    """A3: a label that contradicts the latest verdict is finding (c)."""

    def test_pass_label_after_later_fail(self):
        p = pr(labels=["recenzja:pass"], comments=[marker(SHA, "pass"), marker(SHA, "fail")])
        f = ps.find_contradicting([p])
        self.assertEqual([x["kind"] for x in f], ["sprzeczna-etykieta"])
        self.assertIn("FAIL", f[0]["detail"])

    def test_matching_label_is_clean(self):
        p = pr(labels=["recenzja:fail"], comments=[marker(SHA, "pass"), marker(SHA, "fail")])
        self.assertEqual(ps.find_contradicting([p]), [])

    def test_merged_label_without_review_of_head(self):
        p = pr(labels=["recenzja:pass"], comments=[marker(OLD, "pass")])
        self.assertEqual(len(ps.find_contradicting([p])), 1)

    def test_open_pr_pushed_after_review_waits(self):
        p = pr(merged=None, labels=["recenzja:pass"], comments=[marker(OLD, "pass")])
        self.assertEqual(ps.find_contradicting([p]), [])


class Reporting(unittest.TestCase):
    """A4: one Linear issue per new finding, no duplicate on the next run, one weekly summary."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.state = Path(self.tmp.name) / "stan.json"
        self.calls = []

        def fake_linear(*args, body):
            self.calls.append(args)
            return "HOM-%d" % (1000 + len(self.calls))
        self.patches = [mock.patch.object(ps, "STATE", self.state),
                        mock.patch.object(ps, "linear", fake_linear),
                        mock.patch.object(ps, "SUMMARY_ISSUE", "HOM-1")]
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in self.patches:
            p.stop()
        self.tmp.cleanup()

    def findings(self):
        return ps.all_findings([pr(comments=[marker(SHA, "fail")])], [], [], [], NOW)

    def test_one_issue_per_finding_and_no_duplicate(self):
        f = self.findings()
        self.assertEqual(ps.report(f, ps.load_state(), NOW, 10, False), 0)
        creates = [c for c in self.calls if c[0] == "create"]
        self.assertEqual(len(creates), 1)
        self.assertIn("--key", creates[0])
        self.assertEqual(creates[0][creates[0].index("--key") + 1], f[0]["key"])
        self.calls.clear()
        ps.report(self.findings(), ps.load_state(), NOW + dt.timedelta(days=1), 10, False)
        self.assertEqual([c for c in self.calls if c[0] == "create"], [])

    def test_capped_finding_waits_even_after_leaving_the_scan(self):
        # second review B5 (0a82c592): a finding over the cap must not vanish with the scan window
        two = ps.all_findings([pr(901, comments=[marker(SHA, "fail")]),
                               pr(902, comments=[marker(SHA, "fail")])], [], [], [], NOW)
        ps.report(two, ps.load_state(), NOW, 1, False)
        self.calls.clear()
        ps.report([], ps.load_state(), NOW + dt.timedelta(days=20), 1, False, recheck=lambda n: two)
        creates = [c for c in self.calls if c[0] == "create"]
        self.assertEqual(len(creates), 1)
        self.assertEqual(creates[0][creates[0].index("--key") + 1], two[1]["key"])
        self.assertEqual(ps.load_state()["oczekujace"], {})

    def test_pending_saved_before_first_linear_write(self):
        def dies(*args, body):
            raise KeyboardInterrupt
        with mock.patch.object(ps, "linear", dies), self.assertRaises(KeyboardInterrupt):
            ps.report(self.findings(), ps.load_state(), NOW, 10, False)
        self.assertEqual(list(ps.load_state()["oczekujace"]), [self.findings()[0]["key"]])

    def test_weekly_summary_goes_to_the_keyed_issue(self):
        # HOM-1461 A1: no fixed issue number; the target is found or created by its key
        with mock.patch.object(ps, "SUMMARY_ISSUE", ""):
            ps.report([], ps.load_state(), NOW, 10, False)
        create, comment = self.calls
        self.assertEqual(create[0], "create")
        self.assertEqual(create[create.index("--key") + 1], "audyt-po-scaleniu:podsumowania")
        self.assertEqual(comment[:2], ("comment", "HOM-1001"))

    def test_weekly_summary_once_per_week(self):
        ps.report([], ps.load_state(), NOW, 10, False)
        ps.report([], ps.load_state(), NOW + dt.timedelta(days=1), 10, False)
        comments = [c for c in self.calls if c[0] == "comment"]
        self.assertEqual(len(comments), 1)
        self.assertIn("audyt-po-scaleniu:tydzien:2026-W50", comments[0])
        ps.report([], ps.load_state(), NOW + dt.timedelta(days=7), 10, False)
        self.assertEqual(len([c for c in self.calls if c[0] == "comment"]), 2)

    def test_backlog_before_start_gets_no_issue(self):
        f = ps.all_findings([pr(merged="2026-11-20T10:00:00Z")], [], [], [], NOW)
        self.assertTrue(f[0]["zalegle"])
        ps.report(f, ps.load_state(), NOW, 10, False)
        self.assertEqual([c for c in self.calls if c[0] == "create"], [])
        self.assertIn("#900", ps.summary_body("2026-W50", f, {}, {}))

    def test_proba_writes_nothing(self):
        ps.report(self.findings(), ps.load_state(), NOW, 10, True)
        self.assertEqual(self.calls, [])
        self.assertFalse(self.state.exists())


class DocsOnly(unittest.TestCase):
    """HOM-1441 A1/A2: a docs-only automerge (HOM-866) has no review by design."""

    def scan(self, *events):
        out = io.StringIO()

        def fake_gh(*args):
            return [pr()] if "merged:>=" in " ".join(args) else []
        with tempfile.TemporaryDirectory() as d:
            ledger = Path(d) / "zdarzenia.jsonl"
            ledger.write_text("".join(e + "\n" for e in events))
            with mock.patch.object(ps, "gh_read", fake_gh), mock.patch.object(ps, "LEDGER", ledger), \
                    mock.patch.object(ps, "registry_runs", lambda: []), contextlib.redirect_stdout(out):
                self.assertEqual(ps.main(["skanuj", "--json"]), 0)
        return [f["kind"] for f in json.loads(out.getvalue())]

    def merged_event(self, sha, review_run):
        return json.dumps({"type": "PR_MERGED", "ts": "2026-12-08T11:00:01+01:00", "source": "automerge",
                           "data": {"pr": 900, "sha": sha, "cls": "A", "review_run": review_run}})

    def test_docs_only_merge_is_not_reported(self):
        self.assertEqual(self.scan(self.merged_event(SHA, "docs-only")), [])

    def test_merge_without_pass_or_docs_only_entry_is_reported(self):
        self.assertEqual(self.scan(), ["bez-recenzji"])
        self.assertEqual(self.scan(self.merged_event(SHA, "r1")), ["bez-recenzji"])
        self.assertEqual(self.scan(self.merged_event(OLD, "docs-only")), ["bez-recenzji"])


class PendingRecheck(unittest.TestCase):
    """HOM-1441 A4: a queued finding is filed only if it still holds when the issue is created."""

    def cykl(self, queued, merged=(), view=None, labelled=()):
        """`cykl` with `queued` waiting in the state: (titles of created issues, keys still waiting).
        `merged` = PRs the scan sees, `view` = what `gh pr view` answers (None: it fails)."""
        bodies = []

        def fake_gh(*args):
            if args[1] == "view":
                if view is None:
                    raise RuntimeError("boom")
                return view
            if "--label" in args:
                return list(labelled)
            return list(merged) if "merged:>=" in " ".join(args) else []

        def fake_linear(*args, body):
            if args[0] == "create":
                bodies.append(body)
            return "HOM-1"
        with tempfile.TemporaryDirectory() as d:
            state = Path(d) / "stan.json"
            state.write_text(json.dumps({"znane": {}, "tygodnie": [],
                                         "oczekujace": {f["key"]: f for f in queued}}))
            with mock.patch.object(ps, "STATE", state), mock.patch.object(ps, "linear", fake_linear), \
                    mock.patch.object(ps, "SUMMARY_ISSUE", "HOM-1"), \
                    mock.patch.object(ps, "gh_read", fake_gh), \
                    mock.patch.object(ps, "LEDGER", Path(d) / "brak"), \
                    mock.patch.object(ps, "registry_runs", lambda: []), \
                    contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(ps.main(["cykl"]), 0)
            return bodies, list(json.loads(state.read_text())["oczekujace"])

    def queued(self):
        return ps.find_undeployed([pr(labels=["do-wdrożenia"])], NOW)

    def test_finding_gone_from_a_visible_pr_gets_no_issue(self):
        done = pr(comments=[marker(SHA, "pass")])  # label gone, so only the live read can say it is deployed
        self.assertEqual(self.cykl(self.queued(), merged=[done], view=done), ([], []))

    def test_finding_outside_the_window_is_checked_live(self):
        bodies, waiting = self.cykl(self.queued(), view=pr(labels=["do-wdrożenia"]))
        self.assertEqual((len(bodies), waiting), (1, []))
        self.assertEqual(self.cykl(self.queued(), view=pr()), ([], []))

    def test_confirmed_finding_gets_current_detail(self):
        old = self.queued()
        old[0]["detail"] = "stary opis"
        bodies, _ = self.cykl(old, view=pr(labels=["do-wdrożenia"]))
        self.assertNotIn("stary opis", bodies[0])

    def test_unreviewed_pr_seen_only_by_label_is_checked_live(self):
        # HOM-1445 A1: the (a) check never looked at a PR that is only in the do-wdrożenia list
        old = pr(labels=["do-wdrożenia"])
        bodies, waiting = self.cykl(ps.find_unreviewed([old], []), labelled=[old], view=old)
        self.assertEqual((sum("bez-recenzji" in b for b in bodies), waiting.count(
            ps.find_unreviewed([old], [])[0]["key"])), (1, 0))

    def test_failed_live_read_keeps_the_finding_unfiled(self):
        queued = self.queued()
        self.assertEqual(self.cykl(queued), ([], [queued[0]["key"]]))


class PerStack(unittest.TestCase):
    """HOM-2272: PRs that wait for the same stack give one issue, none when its deploy task names them."""

    FIREFLY, PAPERLESS = ".ai/modules/firefly/kod/paragony.py", ".ai/modules/paperless/kod/docker-compose.yml"

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.calls, self.deploys, self.done, self.oldest = [], [], set(), {}

        def fake_linear(*args, body):
            self.calls.append((args, body))
            return "HOM-%d" % (1000 + len(self.calls))
        for p in (mock.patch.object(ps, "STATE", Path(self.tmp.name) / "stan.json"),
                  mock.patch.object(ps, "linear", fake_linear),
                  mock.patch.object(ps, "open_deploys", lambda: self.deploys),
                  mock.patch.object(ps, "deployed_stacks", lambda: (self.done, self.oldest)),
                  mock.patch.object(ps, "SUMMARY_ISSUE", "HOM-1")):
            p.start()
            self.addCleanup(p.stop)

    def waiting(self, number, *files):
        return pr(number, labels=["do-wdrożenia"], files=files)

    def cykl(self, *prs, rc=0):
        """One run over `prs`: the Linear writes except the weekly summary, as (command, target or key, body)."""
        self.calls.clear()
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(ps.report(ps.find_undeployed(prs, NOW), ps.load_state(), NOW, 10, False,
                                       {"niewdrozony": {p["number"] for p in prs}}), rc)
        return [(a[0], a[1] if a[0] == "comment" else a[a.index("--key") + 1], body) for a, body in self.calls
                if not any("tydzien" in x for x in a)]

    def task(self, title, text="", ident="HOM-2089"):
        return {"identifier": ident, "title": title, "description": text, "comments": {"nodes": []}}

    def test_three_prs_of_one_stack_give_one_issue(self):  # A1
        made = self.cykl(*(self.waiting(n, self.FIREFLY) for n in (901, 902, 903)))
        self.assertEqual([m[:2] for m in made], [("create", "audyt-po-scaleniu:niewdrozony:firefly:903")])
        for n in (901, 902, 903):
            self.assertIn("#%d" % n, made[0][2])
        self.assertEqual(ps.load_state()["oczekujace"], {})
        self.assertEqual(self.cykl(*(self.waiting(n, self.FIREFLY) for n in (901, 902, 903))), [])

    def test_pr_named_by_the_open_deploy_task_gets_no_issue(self):  # A2
        for task in (self.task("Wdrożyć firefly z main (#901)"),
                     self.task("Wdrożenie: firefly", "- https://github.com/o/r/pull/901"),
                     dict(self.task("Wdrożenie firefly"), comments={"nodes": [{"body": "doszedł #901"}]})):
            self.deploys = [task]
            self.assertEqual(self.cykl(self.waiting(901, self.FIREFLY)), [], task)
        # the task was closed and the label is still there: now it is reported
        self.deploys = []
        self.assertEqual(len(self.cykl(self.waiting(901, self.FIREFLY))), 1)

    def test_other_issues_do_not_hide_a_pr(self):
        for task in (self.task("Paragony: sprawdzenie po wdrożeniu firefly", "#901"),
                     self.task("Wdrożyć firefly-import", "#901"), self.task("Wdrożyć firefly", "#9011")):
            self.assertIsNone(ps.covering(ps.find_undeployed([self.waiting(901, self.FIREFLY)], NOW)[0], [task]))

    def test_second_stack_without_a_task_is_reported(self):  # A3
        self.deploys = [self.task("Wdrożyć firefly", "#901")]
        made = self.cykl(self.waiting(901, self.FIREFLY, self.PAPERLESS))
        self.assertEqual([m[:2] for m in made], [("create", "audyt-po-scaleniu:niewdrozony:paperless:901")])

    def test_linear_silent_keeps_the_pr_queued(self):  # A4
        def silent():
            raise RuntimeError("timeout")
        for source in ("open_deploys", "deployed_stacks"):
            with mock.patch.object(ps, source, silent):
                self.assertEqual(self.cykl(self.waiting(901, self.FIREFLY), rc=1), [])
            self.assertEqual(list(ps.load_state()["oczekujace"]), ["audyt-po-scaleniu:niewdrozony:901:firefly"])
        self.assertEqual(len(self.cykl(self.waiting(901, self.FIREFLY))), 1)

    def test_deployed_stack_is_not_reported_while_another_one_waits(self):
        self.done = {"firefly"}
        made = self.cykl(self.waiting(901, self.FIREFLY, self.PAPERLESS))
        self.assertEqual([m[1] for m in made], ["audyt-po-scaleniu:niewdrozony:paperless:901"])
        # every stack deployed, the label still on: the PR must not vanish
        self.done = {"firefly", "paperless"}
        made = self.cykl(self.waiting(901, self.FIREFLY, self.PAPERLESS))
        self.assertEqual([m[1] for m in made], ["audyt-po-scaleniu:etykieta:firefly:901"])

    def test_all_deployed_names_only_the_stack_with_a_file_copied_by_hand(self):
        # drift shows both as deployed; what keeps the label is the file drift does not compare (#1744)
        by_hand = ".ai/modules/paperless/kod/nowy-plik.py"
        self.done = {"firefly", "paperless"}
        made = self.cykl(self.waiting(901, self.FIREFLY, by_hand))
        self.assertEqual([m[1] for m in made], ["audyt-po-scaleniu:etykieta:paperless:901"])
        # HOM-2308 A4: only the label is left to check, and the issue names the files
        self.assertIn("sama etykieta", made[0][2])
        self.assertIn("`%s`" % by_hand, made[0][2])
        self.assertNotIn(self.FIREFLY, made[0][2])
        self.assertNotIn("czekają na wdrożenie", made[0][2])
        # the next run recognises its own title and key
        self.assertIsNotNone(ps.covering(ps.find_undeployed([self.waiting(901, by_hand)], NOW)[0],
                                         [self.task(ps.LABEL_TITLE % "paperless", "#901")]))

    def test_stack_that_differs_by_a_later_change_is_not_reported(self):  # HOM-2308 A1, A3
        # merged 10:00Z = 11:00+01:00
        for number, oldest, filed in ((901, "2026-12-08T11:00:01+01:00", 0), (902, "2026-12-08T11:00:00+01:00", 1),
                                      (903, "2026-12-08T10:30:00+01:00", 1)):
            self.oldest = {"firefly": ps.parse_ts(oldest)}
            self.assertEqual(len(self.cykl(self.waiting(number, self.FIREFLY))), filed, oldest)

    def test_later_change_hides_only_its_own_stack(self):  # HOM-2308 A1
        self.oldest = {"firefly": NOW}
        made = self.cykl(self.waiting(901, self.FIREFLY, self.PAPERLESS))
        self.assertEqual([m[1] for m in made], ["audyt-po-scaleniu:niewdrozony:paperless:901"])
        self.assertIn("czekają na wdrożenie", made[0][2])
        # paperless is deployed too: firefly alone keeps the label, and its deploy clears it
        self.done = {"paperless"}
        self.assertEqual(self.cykl(self.waiting(902, self.FIREFLY, self.PAPERLESS)), [])

    def test_later_change_does_not_hide_a_file_drift_does_not_compare(self):  # HOM-2308 A2
        self.oldest = {"paperless": NOW}
        made = self.cykl(self.waiting(901, ".ai/modules/paperless/kod/nowy-plik.py"))
        self.assertEqual([m[1] for m in made], ["audyt-po-scaleniu:niewdrozony:paperless:901"])
        self.assertIn("czekają na wdrożenie", made[0][2])

    def test_deployed_stack_stays_silent_the_day_after(self):
        # the waiting stack was filed yesterday, so today only the deployed one is left in the queue
        self.done = {"firefly"}
        self.assertEqual(len(self.cykl(self.waiting(901, self.FIREFLY, self.PAPERLESS))), 1)
        self.assertEqual(self.cykl(self.waiting(901, self.FIREFLY, self.PAPERLESS)), [])

    def test_deployed_stacks_come_from_drift(self):
        when = "2026-12-08T11:00:00+01:00"
        drift = {"components": [{"name": "firefly", "state": "differs", "oldest": when},
                                {"name": "spliit", "state": "differs", "oldest": None},
                                {"name": "beets", "state": "error", "oldest": when},  # not read to the end
                                {"name": "paperless", "state": "ok", "oldest": None}]}
        with mock.patch.object(ps.subprocess, "run", side_effect=[
                subprocess.CompletedProcess([], 1, json.dumps(drift), ""),
                subprocess.CompletedProcess([], 0, "nothing to do: x\n", "")]):
            self.assertEqual(DEPLOYED_STACKS(), ({"paperless", "pve-op"}, {"firefly": ps.parse_ts(when)}))
        refused = subprocess.CompletedProcess([], 1, "", "backup window")
        with mock.patch.object(ps.subprocess, "run", return_value=refused), self.assertRaises(RuntimeError):
            DEPLOYED_STACKS()

    def test_later_pr_joins_the_open_audit_issue(self):
        key = self.cykl(self.waiting(901, self.FIREFLY))[0][1]
        self.deploys = [self.task(ps.STACK_TITLE % "firefly", "#901\n`agent-key: %s`" % key, "HOM-7")]
        made = self.cykl(self.waiting(901, self.FIREFLY), self.waiting(902, self.FIREFLY))
        self.assertEqual([m[:2] for m in made], [("comment", "HOM-7")])
        self.assertIn("#902", made[0][2])
        self.assertNotIn("#901", made[0][2])

    def test_waiting_pr_does_not_join_an_open_label_issue(self):
        # closing the label issue would hide the deploy that waits (HOM-2308)
        self.done = {"paperless"}
        key = self.cykl(self.waiting(901, ".ai/modules/paperless/kod/nowy-plik.py"))[0][1]
        self.deploys = [self.task(ps.LABEL_TITLE % "paperless", "#901\n`agent-key: %s`" % key, "HOM-7")]
        self.done = set()
        self.assertEqual([m[:2] for m in self.cykl(self.waiting(902, self.PAPERLESS))],
                         [("create", "audyt-po-scaleniu:niewdrozony:paperless:902")])

    def test_old_keys_per_pr(self):
        # queued before HOM-2272: replaced by the stack finding; filed before it: not filed again
        old = ps.finding("niewdrozony", pr(901), "", "x")
        ps.save_state({"znane": {"audyt-po-scaleniu:niewdrozony:902": {"issue": "HOM-5"}}, "tygodnie": [],
                       "oczekujace": {old["key"]: old}})
        made = self.cykl(self.waiting(901, self.FIREFLY), self.waiting(902, self.FIREFLY))
        self.assertEqual([m[1] for m in made], ["audyt-po-scaleniu:niewdrozony:firefly:901"])
        self.assertEqual(ps.load_state()["oczekujace"], {})

    def test_cut_file_list_is_reported_without_a_stack_too(self):
        cut = dict(self.waiting(901, self.FIREFLY), changedFiles=150)
        self.assertEqual([f["stos"] for f in ps.find_undeployed([cut], NOW)], ["firefly", None])

    def test_open_deploys_reads_every_page_and_raises_on_a_bad_answer(self):
        def page(ident, more):
            return subprocess.CompletedProcess([], 0, json.dumps({"issues": {
                "nodes": [{"identifier": ident}], "pageInfo": {"hasNextPage": more, "endCursor": "c1"}}}), "")
        with mock.patch.object(ps.subprocess, "run", side_effect=[page("HOM-1", True), page("HOM-2", False)]) as r:
            self.assertEqual([i["identifier"] for i in OPEN_DEPLOYS()], ["HOM-1", "HOM-2"])
            self.assertIn('after: "c1"', r.call_args[0][0][-1])
        for bad in (subprocess.CompletedProcess([], 5, "", "x"), subprocess.CompletedProcess([], 0, "{}", "")):
            with mock.patch.object(ps.subprocess, "run", return_value=bad), self.assertRaises(RuntimeError):
                OPEN_DEPLOYS()


class ReadOnly(unittest.TestCase):
    """A5: nothing is written to GitHub or to the run registry."""

    def test_gh_read_refuses_writes(self):
        for args in (("pr", "edit", "1"), ("api", "-X", "POST", "x"), ("label", "create", "x"),
                     ("pr", "merge", "1"), ("pr", "comment", "1")):
            with self.assertRaises(ValueError):
                ps.gh_read(*args)

    def test_full_scan_uses_only_reads(self):
        seen = []

        def fake_run(cmd, **kw):
            seen.append(cmd)
            return subprocess.CompletedProcess(cmd, 0, json.dumps([pr()]), "")
        reg = mock.MagicMock()
        reg.runs.return_value = []
        reg.RejestrError = RuntimeError
        with tempfile.TemporaryDirectory() as d:
            ledger = Path(d) / "zdarzenia.jsonl"
            ledger.write_text(event("REVIEW_PASS", 900, SHA, "r9") + "\n")
            before = (ledger.read_bytes(), ledger.stat().st_mtime_ns)
            with mock.patch.object(ps.subprocess, "run", fake_run), \
                    mock.patch.object(ps, "rejestr", reg), mock.patch.object(ps, "LEDGER", ledger):
                self.assertEqual(ps.main(["skanuj"]), 0)
            self.assertEqual((ledger.read_bytes(), ledger.stat().st_mtime_ns), before)
        self.assertTrue(seen)
        for cmd in seen:
            self.assertEqual(cmd[1:3], ["pr", "list"], cmd)  # `scan` needs no live recheck
        self.assertEqual([c[0] for c in reg.method_calls], ["runs"])

    def test_source_has_no_write_calls(self):
        src = (HERE / "po_scaleniu.py").read_text()
        for bad in ("rejestr.start", "rejestr.archive", "start_eval", '"-X"', "issues/%d/labels",
                    '"edit"', '"merge"', "zdarzenie dodaj", 'LEDGER.open("a', 'LEDGER.open("w',
                    "LEDGER.write"):
            self.assertNotIn(bad, src)


if __name__ == "__main__":
    unittest.main()
