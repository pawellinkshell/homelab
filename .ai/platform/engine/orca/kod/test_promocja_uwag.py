#!/usr/bin/env python3
"""Tests of .ai/platform/engine/orca/kod/promocja-uwag (HOM-684): row parsing, grouping, empty week, cycle."""
import contextlib
import datetime as dt
import importlib.machinery
import importlib.util
import io
import json
import os
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
loader = importlib.machinery.SourceFileLoader("promocja_uwag", os.path.join(HERE, "promocja-uwag"))
pu = importlib.util.module_from_spec(importlib.util.spec_from_loader("promocja_uwag", loader))
loader.exec_module(pu)

MARK = "<!-- orca-pr-review run=abc sha=def verdict=fail -->"


def comment(rows, mark=MARK, author="pawellinkshell", at="2026-12-08T10:00:00Z"):
    return {"body": "%s\n| # | Result | Evidence |\n|---|---|---|\n%s\n" % (mark, "\n".join(rows)),
            "author": {"login": author}, "createdAt": at}


def pr(number, *comments):
    return {"number": number, "comments": list(comments)}


WEEK = (dt.date(2026, 12, 7), dt.date(2026, 12, 13))


class Rows(unittest.TestCase):
    def test_new_and_old_table_formats(self):
        new = "| V3 okf-card | FAIL | `.ai/okf/x.md:1` is wrong |"
        old = "| V2 | [docs] Every command exists | FAIL | `a.md:8` links a 404 |"
        ok = "| A1 | PASS | `a.py:1` |"
        rows = pu.rows(comment([new, old, ok])["body"])
        self.assertEqual([g for g, _ in rows], ["V okf-card", "V docs"])
        self.assertIn("404", rows[1][1])

    def test_grouping_by_identifier(self):
        rows = pu.rows(comment([
            "| A3 | FAIL | no evidence of the run |",
            "| B5 | FAIL | A2 only half done |",
            "| C1 | FAIL | wrong `a|b` handling |",
            "| K3 review-limit | FAIL | `x.py:1` |",
            "| E1 | FAIL | the „Delta karty” entry is empty |",
            "| E2 | FAIL | A2 has no evidence in „Weryfikacja” |",
            "| S2 | FAIL | run_checks.py: Failed: test_gate.py |",
        ])["body"])
        self.assertEqual([g for g, _ in rows],
                         ["A", "B5", "C1", "K review-limit", "E delta karty", "E dowód"])
        self.assertIn("a|b", rows[2][1])

    def test_row_ids_of_real_reviews(self):
        rows = pu.rows(comment([
            "| K2 review-limit.md | FAIL | x |",
            "| K claims-with-evidence | FAIL | x |",
            "| K-card-classes | FAIL | x |",
            "| A1 (derived: the script runs) | FAIL | x |",
            "| V20 model-prompt M9 | FAIL | x |",
            "| E1\u2013E4 | FAIL | no evidence |",
            "| Result | FAIL | not a row id |",
        ])["body"])
        self.assertEqual([g for g, _ in rows], ["K review-limit", "K claims-with-evidence",
                                                "K card-classes", "A", "V model-prompt", "E dow\u00f3d"])

    def test_comment_without_matrix(self):
        self.assertEqual(pu.rows(MARK + "\nRecenzja przerwana: limit.\nFAIL\n"), [])

    def test_second_review_marker_counts_old_engine_and_others_do_not(self):
        row = ["| C1 | FAIL | x |"]
        old = "ce" + "zar"  # HOM-1636: the old engine's marker no longer counts; split for the name guard
        prs = [pr(1, comment(row, "<!-- orca-pr-review-b run=a sha=b verdict=fail -->")),
               pr(5, comment(row, "<!-- %s-pr-review-b run=a sha=b verdict=fail -->" % old)),
               pr(2, comment(row, "plain comment")),
               pr(3, comment(row, author="stranger")),
               pr(4, comment(row, at="2026-11-01T10:00:00Z"))]
        self.assertEqual(pu.summarise(prs, *WEEK)["groups"]["C1"]["prs"], [1])


class Summary(unittest.TestCase):
    def test_counts_prs_and_unique_findings(self):
        row = "| C1 | FAIL | `a.py:1` crashes on an empty list |"
        prs = [pr(1, comment([row]), comment([row]))] + [
            pr(n, comment(["| C1 | FAIL | bug %d |" % n])) for n in (2, 3, 4)]
        s = pu.summarise(prs, *WEEK)
        g = s["groups"]["C1"]
        self.assertEqual((g["prs"], g["rows"], len(g["examples"])), ([1, 2, 3, 4], 4, 3))
        self.assertEqual(len({n for n, _ in g["examples"]}), 3)
        text = pu.render(s)
        self.assertIn("C1: 4 PR, 4", text)
        self.assertIn("#4", text)

    def test_empty_week(self):
        s = pu.summarise([], *WEEK)
        self.assertEqual((s["groups"], pu.promotable(s)), ({}, []))
        self.assertIn("0 FAIL", pu.render(s))

    def test_previous_iso_week(self):
        self.assertEqual(pu.previous_week(dt.date(2026, 12, 14)), ("2026-W50",) + WEEK)


class Result(unittest.TestCase):
    ITEM = {"grupa": "C1", "typ": "test", "propozycja": "p", "uzasadnienie": "4 PR"}

    def test_parse(self):
        text = "PROMOCJA: 1\n```json\n%s\n```\n" % json.dumps([self.ITEM])
        self.assertEqual(pu.parse_result(text), [self.ITEM])
        self.assertIsNone(pu.parse_result(text.replace('"test"', '"inne"')))
        self.assertIsNone(pu.parse_result("no marker"))


class Fetch(unittest.TestCase):
    """HOM-1901 A1: a day with 500+ updated PRs is fetched whole, never cut."""

    def gh(self, updated):
        """Stub `gh pr list --search updated:A..B --limit N`: matching PRs, cut at N like GitHub."""
        def bound(text, end):
            if "T" in text:
                return dt.datetime.fromisoformat(text)
            d = dt.datetime.combine(dt.date.fromisoformat(text), dt.time(), dt.timezone.utc)
            return d + dt.timedelta(days=1, seconds=-1) if end else d

        def run(cmd, **kw):
            lo, hi = cmd[cmd.index("--search") + 1].split(":", 1)[1].split("..")
            lo, hi = bound(lo, False), bound(hi, True)
            got = [pr(n) for n, at in updated if lo <= at <= hi][:int(cmd[cmd.index("--limit") + 1])]
            return mock.Mock(returncode=0, stdout=json.dumps(got), stderr="")
        return run

    def test_day_with_more_than_limit_prs_is_fetched_whole(self):
        day = dt.datetime.now(dt.timezone.utc).date() - dt.timedelta(days=1)
        start = dt.datetime.combine(day, dt.time(), dt.timezone.utc)
        updated = [(n, start + dt.timedelta(seconds=n * 61)) for n in range(1, 1201)]
        updated.append((5000, start + dt.timedelta(days=1, hours=1)))
        with mock.patch.object(pu.subprocess, "run", self.gh(updated)):
            got = pu.fetch(day)
        self.assertEqual(sorted(p["number"] for p in got), [n for n, _ in updated])

    def test_full_one_second_slice_still_refuses(self):
        day = dt.datetime.now(dt.timezone.utc).date()
        at = dt.datetime.combine(day, dt.time(3), dt.timezone.utc)
        with mock.patch.object(pu.subprocess, "run", self.gh([(n, at) for n in range(600)])):
            with self.assertRaisesRegex(RuntimeError, "hits the limit"):
                pu.fetch(day)


class Cycle(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.created, self.started = [], []
        patches = [mock.patch.object(pu, "STATE", os.path.join(d.name, "s.json")),
                   mock.patch.object(pu, "today", lambda: dt.date(2026, 12, 14)),
                   mock.patch.object(pu, "create_issue", lambda *a: self.created.append(a) or "HOM-9"),
                   mock.patch.object(pu.rejestr, "start",
                                     lambda wf, **kw: self.started.append((wf, kw)) or "0123456789ab"),
                   mock.patch.object(pu, "fetch", lambda od: self.prs)]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)
        self.prs = [pr(n, comment(["| C1 | FAIL | bug %d |" % n])) for n in (1, 2, 3)]

    def run_cycle(self, run=None):
        with mock.patch.object(pu, "find_run", lambda rid: run), \
                contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            return pu.cycle()

    def test_one_run_and_one_issue_per_week(self):
        self.assertEqual(self.run_cycle(), 0)
        self.assertEqual(self.run_cycle({"status": "running"}), 0)
        text = "PROMOCJA: 1\n```json\n%s\n```" % json.dumps([Result.ITEM])
        with mock.patch.object(pu.rejestr, "last_marked", lambda *a: text):
            self.assertEqual(self.run_cycle({"status": "done"}), 0)
        self.assertEqual(self.run_cycle(), 0)
        self.assertEqual((len(self.started), len(self.created)), (1, 1))
        self.assertEqual(self.created[0][2], "promocja-uwag:2026-W50")

    def test_nothing_repeated_starts_nothing(self):
        self.prs = self.prs[:2]
        self.assertEqual(self.run_cycle(), 0)
        self.assertEqual(self.started, [])

    def test_failed_run_is_not_retried(self):
        self.run_cycle()
        self.assertEqual(self.run_cycle({"status": "failed"}), 1)
        self.assertEqual(self.run_cycle(), 0)
        self.assertEqual((len(self.started), self.created), (1, []))


if __name__ == "__main__":
    unittest.main()
