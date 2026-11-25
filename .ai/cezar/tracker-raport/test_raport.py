#!/usr/bin/env python3
"""Tests of the HOM-71 Linear report (raport.py). Run: python3 .ai/cezar/tracker-raport/test_raport.py"""
import contextlib
import io
import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import raport  # noqa: E402

CTX = {"issueId": "uuid-issue-1", "item": {"key": "HOM-999", "title": "Test"}, "statusId": "st-todo",
       "fetchedAt": "2026-11-25T05:00:00Z", "comments": [], "limitations": [],
       "transitions": [{"id": "tr-done", "name": "Done", "statusId": "st-done"},
                       {"id": "tr-review", "name": "In Review", "statusId": "st-review"}]}
RUN = {"id": "run-1", "tokensUsed": 1234, "prRefs": [{"number": 7, "url": "https://example.invalid/pr/7"}],
       "steps": [{"id": "implement", "name": "Change", "status": "done", "costUsd": 0.5},
                 {"id": "review", "name": "Review", "status": "done", "costUsd": 0.25},
                 {"id": "ci", "name": "Wait for CI", "status": "failed", "costUsd": None}]}


class Raport(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = self.tmp.name
        self.ctx = os.path.join(self.dir, "ctx.json")
        self.runf = os.path.join(self.dir, "run.json")
        self.write_ctx(CTX)
        json.dump(RUN, open(self.runf, "w"))
        with open(os.path.join(self.dir, "cezar-review.md"), "w") as f:
            f.write("Task: HOM-999\n| # | Criterion | Result | Evidence |\nVERDICT: pass\n")
        os.environ["CEZ_RUN_ID"] = "run-1"

    def tearDown(self):
        self.tmp.cleanup()
        os.environ.pop("CEZ_RUN_ID", None)

    def write_ctx(self, ctx):
        json.dump(ctx, open(self.ctx, "w"))

    def prepare(self, wynik, ctx=None):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            rc = raport.main(["prepare", "--wynik", wynik, "--kontekst", ctx or self.ctx,
                              "--przebieg", self.runf, "--git-dir", self.dir])
        plan = None
        if rc == 0:
            plan = json.load(open(os.path.join(self.dir, "cezar-raport.json")))
        return rc, plan, out.getvalue()

    def body(self):
        return open(os.path.join(self.dir, "cezar-raport.md")).read()

    def test_ok_comment_and_in_review(self):
        rc, plan, _ = self.prepare("ok")
        self.assertEqual(rc, 0)
        self.assertEqual(len(plan["polecenia"]), 2)
        self.assertIn("tracker comment --id ", plan["polecenia"][0])
        self.assertIn("--body-file %s/cezar-raport.md" % self.dir, plan["polecenia"][0])
        self.assertIn("--transition tr-review --expected-status st-todo", plan["polecenia"][1])
        b = self.body()
        for part in ("PR gotowy, CI zielone", "https://example.invalid/pr/7", "0.75 USD, 1234 tokenów",
                     "VERDICT: pass", "`run-1`"):
            self.assertIn(part, b)

    def test_ids_are_stable_per_run_and_action(self):
        _, p1, _ = self.prepare("ok")
        _, p2, _ = self.prepare("ok")
        self.assertEqual(p1["polecenia"], p2["polecenia"])
        _, p3, _ = self.prepare("blad")
        self.assertNotEqual(p1["polecenia"][0], p3["polecenia"][0])
        os.environ["CEZ_RUN_ID"] = "run-2"
        _, p4, _ = self.prepare("ok")
        self.assertNotEqual(p1["polecenia"][0], p4["polecenia"][0])

    def test_failure_comment_only(self):
        rc, plan, _ = self.prepare("blad")
        self.assertEqual(rc, 0)
        self.assertEqual(len(plan["polecenia"]), 1)
        self.assertIn("tracker comment", plan["polecenia"][0])
        self.assertIn("krok Wait for CI (ci)", self.body())

    def test_already_in_review(self):
        self.write_ctx(dict(CTX, statusId="st-review"))
        _, plan, _ = self.prepare("ok")
        self.assertEqual(len(plan["polecenia"]), 1)
        self.assertTrue(plan["uwagi"])

    def test_no_in_review_transition(self):
        self.write_ctx(dict(CTX, transitions=[{"id": "tr-done", "name": "Done", "statusId": "st-done"}]))
        _, plan, _ = self.prepare("ok")
        self.assertEqual(len(plan["polecenia"]), 1)
        self.assertIn("Status nie zmieniony", self.body())

    def test_manual_run_has_no_report(self):
        rc, _, out = self.prepare("ok", ctx=os.path.join(self.dir, "missing.json"))
        self.assertEqual(rc, 1)
        self.assertIn("not started from Linear", out)
        self.assertFalse(os.path.exists(os.path.join(self.dir, "cezar-raport.json")))

    def test_bad_context(self):
        with open(self.ctx, "w") as f:
            f.write("{nope")
        self.assertEqual(self.prepare("ok")[0], 1)
        self.write_ctx({"issueId": "x"})
        self.assertEqual(self.prepare("ok")[0], 1)

    def test_missing_matrix_and_run_data(self):
        os.remove(os.path.join(self.dir, "cezar-review.md"))
        json.dump({}, open(self.runf, "w"))
        rc, _, _ = self.prepare("ok")
        self.assertEqual(rc, 0)
        b = self.body()
        self.assertIn("Brak macierzy", b)
        self.assertIn("**PR:** brak", b)
        self.assertIn("nieznany", b)

    def verify(self, statuses):
        _, plan, _ = self.prepare("ok")
        rec = tempfile.mkdtemp(dir=self.dir)
        for op, st in zip(plan["operacje"], statuses):
            if st:
                json.dump({"result": {"operationId": op, "status": st, "message": "m"}},
                          open(os.path.join(rec, op + ".json"), "w"))
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            rc = raport.main(["verify", "--git-dir", self.dir, "--potwierdzenia", rec])
        return rc, out.getvalue()

    def test_verify_all_completed(self):
        rc, out = self.verify(["completed", "completed"])
        self.assertEqual(rc, 0, out)
        self.assertIn("HOM-999 written (2 operation(s))", out)

    def test_verify_unknown_or_missing_fails(self):
        self.assertEqual(self.verify(["completed", "unknown"])[0], 1)
        rc, out = self.verify(["completed", None])
        self.assertEqual(rc, 1)
        self.assertIn("missing", out)

    def test_verify_without_plan(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(raport.main(["verify", "--git-dir", self.dir]), 1)

    def test_long_matrix_is_cut(self):
        with open(os.path.join(self.dir, "cezar-review.md"), "w") as f:
            f.write("x" * 40000)
        self.prepare("ok")
        self.assertLess(len(self.body()), 30000)


if __name__ == "__main__":
    unittest.main()
