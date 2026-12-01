#!/usr/bin/env python3
"""Tests for scripts/agent/etap2: one stage-2 result per PR head SHA (HOM-800)."""
import contextlib
import importlib.machinery
import importlib.util
import io
import json
import os
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
SHA = "c" * 40


def load():
    loader = importlib.machinery.SourceFileLoader("etap2_test", str(HERE / "etap2"))
    mod = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
    loader.exec_module(mod)
    return mod


et = load()
STACK = [{"filename": "deploy/homepage/compose.yaml", "status": "modified"}]
PLAN = ("Closes HOM-1\n\n## Zmiany\n- x\n\nWdrożenie: `ssh pve-op app-deploy homepage`, potem smoke "
        "i curl 200; wycofanie: app-deploy wycofuje sam po czerwonym smoke\n")


def result(**kw):
    res = {"sha": SHA, "pr": 7, "klasa": "B", "body_sha256": et.body_hash(PLAN),
           "run_checks": {"ok": True, "exit": 0}, "k1_k3": {"wymagany": True, "ok": True},
           "model_prompt": {"paths": [], "ok": True},
           "plan_wdrozenia": et.plan(PLAN, STACK, "B")}
    res.update(kw)
    return et.podsumuj(res)


class RulesTest(unittest.TestCase):
    def test_plan_needs_method_check_and_rollback(self):
        """A1: a class B stack change names method, check after deploy and rollback."""
        self.assertTrue(et.plan(PLAN, STACK, "B")["ok"])
        p = et.plan("Wdrożenie: `ssh pve-op app-deploy homepage`\n", STACK, "B")
        self.assertFalse(p["ok"])
        self.assertEqual(len(p["braki"]), 2)  # check and rollback
        p = et.plan("Wdrożenie: deploy lab, smoke, wycofanie revert\n", STACK, "B")
        self.assertEqual(p["braki"], ["metoda: `app-deploy homepage` albo `deploy homepage`"])

    def test_plan_section_counts_and_scope(self):
        body = "## Wdrożenie\n`app-deploy homepage`; smoke; rollback: poprzedni obraz\n## Uwagi\nx\n"
        self.assertTrue(et.plan(body, STACK, "B")["ok"])
        # not class B, docs, tests and *.md under deploy/ need no plan
        self.assertFalse(et.plan("", STACK, "A")["wymagany"])
        for f in ("deploy/homepage/README.md", "deploy/homepage/test_x.py", "docs/a.md"):
            self.assertFalse(et.plan("", [{"filename": f}], "B")["wymagany"], f)

    def test_summary_and_header(self):
        ok = result()
        self.assertTrue(ok["ok"])
        self.assertEqual(et.naglowek(ok), "S2: pass %s run_checks K1-K3\n" % SHA)
        self.assertEqual(et.naglowek(result(k1_k3={"wymagany": False, "ok": True})),
                         "S2: pass %s run_checks\n" % SHA)
        bad = result(run_checks={"ok": False, "exit": 1, "failed": "Failed: test_x.py"},
                     k1_k3={"wymagany": True, "ok": False, "findings": ["K2 token in a"]},
                     model_prompt={"paths": [".ai/orca/workflows/x.yaml"], "zawiera_main": False,
                                   "ok": False})
        self.assertFalse(bad["ok"])
        self.assertEqual(et.naglowek(bad), "")
        self.assertEqual(bad["findings"][:2], ["run_checks: Failed: test_x.py", "K1–K3: K2 token in a"])
        self.assertIn("nie zawiera origin/main", bad["findings"][2])


class ReuseTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        et.DIR = self.dir
        et.POLL = 0
        self.spawned = []
        self.real_spawn = et.spawn

    def tearDown(self):
        et.spawn = self.real_spawn

    def fake_spawn(self, res=None, err=None):
        def spawn(number, sha):
            self.spawned.append((number, sha))
            if res:
                et.write_result(res)
            if err:
                Path(et.path_of(sha, "err")).write_text(err)

            class P:
                pid = 1

                def poll(self):
                    return 0
            return P()
        et.spawn = spawn

    def test_saved_result_is_used_without_running_checks(self):
        """A2: a saved result for the SHA is used; no worker, no checks."""
        et.write_result(result())
        self.fake_spawn()
        res = et.wynik(7, SHA, PLAN, STACK)
        self.assertTrue(res["ok"])
        self.assertEqual(self.spawned, [])

    def test_no_result_computes_once(self):
        """A2: no result for the SHA → stage 2 first; the second call reuses it."""
        self.fake_spawn(res=result())
        self.assertTrue(et.wynik(7, SHA, PLAN, STACK)["ok"])
        self.assertTrue(et.wynik(7, SHA, PLAN, STACK)["ok"])
        self.assertEqual(self.spawned, [(7, SHA)])
        self.assertTrue(Path(self.dir, SHA + ".json").exists())  # A1: SHA in the name

    def test_other_sha_is_not_reused(self):
        other = dict(result(), sha="d" * 40)
        et.write_result(other)
        os.replace(et.path_of("d" * 40), et.path_of(SHA))  # a file whose content names another SHA
        self.fake_spawn(res=result())
        et.wynik(7, SHA, PLAN, STACK)
        self.assertEqual(self.spawned, [(7, SHA)])

    def test_body_change_rereads_only_the_plan(self):
        et.write_result(result(run_checks={"ok": True, "exit": 0, "tail": "kept"}))
        self.fake_spawn()
        res = et.wynik(7, SHA, "Wdrożenie: brak\n", STACK)
        self.assertFalse(res["ok"])
        self.assertIn("plan wdrożenia", res["findings"][0])
        self.assertEqual(res["run_checks"]["tail"], "kept")
        self.assertEqual(self.spawned, [])
        saved = json.loads(Path(et.path_of(SHA)).read_text())
        self.assertEqual(saved["body_sha256"], et.body_hash("Wdrożenie: brak\n"))

    def test_worker_error_is_no_result(self):
        self.fake_spawn(err="2026-12-01 git fetch failed")
        with self.assertRaises(et.Brak) as c:
            et.wynik(7, SHA, PLAN, STACK)
        self.assertIn("git fetch failed", str(c.exception))
        self.assertFalse(c.exception.timeout)

    def test_bad_sha_refused(self):
        with self.assertRaises(et.Brak):
            et.wynik(7, "HEAD; rm -rf /")


class RecomputeTest(unittest.TestCase):
    """HOM-814: the recompute flag never answers with the result saved before the call."""

    def setUp(self):
        self.dir = tempfile.mkdtemp()
        et.DIR = self.dir
        et.POLL = 0
        self.spawned = []
        for name in ("spawn", "pr_view", "pr_files"):
            self.addCleanup(setattr, et, name, getattr(et, name))
        et.pr_view = lambda number: {"headRefOid": SHA, "body": PLAN, "state": "OPEN"}
        et.pr_files = lambda number: STACK
        et.write_result(result(run_checks={"ok": False, "exit": 1, "failed": "Failed: test_old.py"}))

    def slow_spawn(self, res):
        """A worker still running at the first looks: it saves its result only when it ends."""
        def spawn(number, sha):
            self.spawned.append((number, sha))

            class Worker:
                pid = 1
                looks = 2

                def poll(self):
                    self.looks -= 1
                    if self.looks > 0:
                        return None
                    et.write_result(res)
                    return 0
            return Worker()
        et.spawn = spawn

    def test_recompute_prints_the_new_result_not_the_saved_fail(self):
        """A1: given a saved FAIL, a recompute waits for the new result and prints that one."""
        self.slow_spawn(result())
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = et.main(["7", "--nowy"])
        self.assertEqual((code, self.spawned), (0, [(7, SHA)]), out.getvalue())
        self.assertIn("PASS", out.getvalue())
        self.assertNotIn("test_old.py", out.getvalue())

    def test_failed_recompute_gives_no_result_not_the_saved_one(self):
        def spawn(number, sha):
            Path(et.path_of(sha, "err")).write_text("2026-12-01 git fetch failed")

            class Worker:
                pid = 1

                def poll(self):
                    return 2
            return Worker()
        et.spawn = spawn
        with self.assertRaises(et.Brak) as c:
            et.wynik(7, SHA, PLAN, STACK, nowy=True)
        self.assertIn("git fetch failed", str(c.exception))
        self.assertIsNone(et.read_result(SHA))

    def older_worker(self, looks):
        """An earlier run that holds the lock for `looks` looks and then saves its result."""
        left = [looks]
        lock = Path(et.path_of(SHA, "lock"))
        lock.write_text("4242")
        self.addCleanup(setattr, et, "alive", et.alive)

        def alive(pid):
            left[0] -= 1
            if left[0] > 0:
                return True
            et.write_result(result(run_checks={"ok": False, "exit": 1,
                                               "failed": "Failed: test_older_run.py"}))
            lock.unlink()
            return False
        et.alive = alive

    def test_recompute_lets_an_older_worker_end_and_runs_its_own(self):
        self.older_worker(looks=3)
        self.slow_spawn(result())
        res = et.wynik(7, SHA, PLAN, STACK, nowy=True)
        self.assertEqual((res["ok"], self.spawned), (True, [(7, SHA)]), res["findings"])

    def test_recompute_timeout_behind_an_older_worker_is_exit_4(self):
        self.older_worker(looks=10**9)
        self.slow_spawn(result())
        with self.assertRaises(et.Brak) as c:
            et.wynik(7, SHA, PLAN, STACK, nowy=True, wait=0)
        self.assertTrue(c.exception.timeout)
        self.assertEqual(self.spawned, [])

    def test_without_the_flag_the_saved_result_still_answers(self):
        self.slow_spawn(result())
        res = et.wynik(7, SHA, PLAN, STACK)
        self.assertEqual((res["ok"], self.spawned), (False, []))


if __name__ == "__main__":
    unittest.main()
