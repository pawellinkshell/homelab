#!/usr/bin/env python3
"""Tests for pr-powiadomienia (HOM-351). Run: python3 deploy/claude-usage/test_pr_powiadomienia.py"""
import importlib.machinery
import importlib.util
import os
import subprocess
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
loader = importlib.machinery.SourceFileLoader("pr_pow", os.path.join(HERE, "pr-powiadomienia"))
spec = importlib.util.spec_from_loader("pr_pow", loader)
pp = importlib.util.module_from_spec(spec)
loader.exec_module(pp)

NOW = 1_800_000_000
MAIN = "m" * 40
ME = {"login": "pawellinkshell"}
BOT = {"login": "app/renovate"}


def pr(n, mergeable="MERGEABLE", sha="h" * 40, who=ME, draft=False, branch=None):
    return {"number": n, "title": "Zmiana (HOM-%d)" % n, "headRefName": branch or "hom-%d" % n,
            "headRefOid": sha, "mergeable": mergeable, "author": who, "isDraft": draft,
            "url": "https://github.com/o/r/pull/%d" % n}


def run(sha, concl, status="completed", at="2026-11-17T10:00:00Z"):
    return {"headSha": sha, "status": status, "conclusion": concl, "createdAt": at}


class Ci(unittest.TestCase):
    def test_newest_finished_run_decides(self):
        runs = [run("a", "failure", at="1"), run("a", "success", at="2")]
        self.assertEqual(pp.ci_state(runs, "a"), "green")
        self.assertEqual(pp.ci_state(list(reversed(runs))[:1] + [run("a", "failure", at="3")], "a"), "red")

    def test_running_or_missing_is_not_judged(self):
        self.assertIsNone(pp.ci_state([run("a", "", status="in_progress")], "a"))
        self.assertIsNone(pp.ci_state([], "a"))
        self.assertIsNone(pp.ci_state([run("a", "cancelled")], "a"))


class Pending(unittest.TestCase):
    def keys(self, state, merged=(), open_prs=(), runs=(), hb=None, fixed=(), ws=None):
        return [i["key"] for i in pp.pending(state, list(merged), list(open_prs), list(runs), MAIN,
                                             ws or {}, hb or {}, NOW, fixed)]

    def test_merged_once_renovate_skipped(self):
        st = {"merged": [1]}
        merged = [pr(1), pr(2), pr(3, who=BOT)]
        self.assertEqual(self.keys(st, merged), ["merged:2"])
        st = pp.record(st, pp.pending(st, merged, [], [], MAIN, {}, {}, NOW), set())
        self.assertEqual(self.keys(st, merged), [])

    def test_conflict_once_per_main(self):
        prs = [pr(5, "CONFLICTING")]
        items = pp.pending({}, [], prs, [], MAIN, {}, {}, NOW)
        self.assertEqual([i["key"] for i in items], ["konflikt:5:" + MAIN])
        st = pp.record({}, items, {5})
        self.assertEqual(self.keys(st, open_prs=prs), [])
        self.assertEqual(pp.pending(st, [], prs, [], "n" * 40, {}, {}, NOW)[0]["kind"], "konflikt")

    def test_red_ci_once_per_sha_not_when_live_or_draft(self):
        prs = [pr(6, sha="a")]
        runs = [run("a", "failure")]
        self.assertEqual(self.keys({}, open_prs=prs, runs=runs), ["ci:6:a"])
        hb = {"hom-6": {"ts": NOW - 60}}
        self.assertEqual(self.keys({}, open_prs=prs, runs=runs, hb=hb), [])
        self.assertEqual(self.keys({}, open_prs=[pr(6, sha="a", draft=True)], runs=runs), [])
        st = pp.record({}, pp.pending({}, [], prs, runs, MAIN, {}, {}, NOW), {6})
        self.assertEqual(self.keys(st, open_prs=prs, runs=runs), [])

    def test_fixed_replaces_conflict_and_suppresses_it(self):
        prs = [pr(7, "CONFLICTING")]
        items = pp.pending({}, [], prs, [], MAIN, {}, {}, NOW, fixed=[7])
        self.assertEqual([i["kind"] for i in items], ["naprawiono"])
        st = pp.record({}, items, {7})
        self.assertEqual(self.keys(st, open_prs=prs), [])

    def test_record_forgets_closed_prs(self):
        st = pp.record({"open": {"8": {"ci": "a"}, "9": {"ci": "b"}}}, [], {9})
        self.assertEqual(list(st["open"]), ["9"])

    def test_conflict_note(self):
        p = pr(5, "CONFLICTING")
        self.assertIn("Renovate", pp.conflict_note(pr(5, who=BOT), {}, {}, NOW))
        self.assertIn("Sesja na tej", pp.conflict_note(p, {}, {"hom-5": {"ts": NOW}}, NOW))
        ws = {"main": MAIN, "handoffs": {"5": {"main": MAIN, "ok": True}}}
        self.assertIn("Uruchomiono", pp.conflict_note(p, ws, {}, NOW))


class Batches(unittest.TestCase):
    def test_single_and_summary(self):
        items = pp.pending({"merged": []}, [pr(n) for n in range(1, 3)], [], [], MAIN, {}, {}, NOW)
        self.assertEqual(len(pp.batches(items)), 2)
        items = pp.pending({"merged": []}, [pr(n) for n in range(1, 6)], [], [], MAIN, {}, {}, NOW)
        b = pp.batches(items)
        self.assertEqual(len(b), 1)
        self.assertEqual(len(b[0][0]), 5)
        self.assertIn("scalone: 5", b[0][1]["title"])
        self.assertTrue(b[0][1]["url"].endswith("/pulls"))


class Autofix(unittest.TestCase):
    def test_candidates(self):
        prs = [pr(1, "CONFLICTING"), pr(2, "CONFLICTING", who=BOT), pr(3), pr(4, "CONFLICTING"),
               pr(5, "CONFLICTING")]
        st = {"autofix": {"4": {"main": MAIN}}}
        hb = {"hom-5": {"ts": NOW}}
        self.assertEqual([p["number"] for p in pp.autofix_candidates(st, prs, MAIN, hb, NOW)], [1])


CARD = "---\ntype: Module\nupdated: %s\n---\n# T\n\n%s\n"


class OkfMerge(unittest.TestCase):
    def test_dates_normalised(self):
        b, o, t = pp.okf_merge_text(CARD % ("2026-11-10 (HOM-1)", "a"), CARD % ("2026-11-17", "a"),
                                    CARD % ("2026-11-15", "a"))
        self.assertTrue(all("updated: 2026-11-17\n" in x for x in (b, o, t)))

    def test_driver_in_git_merge(self):
        with tempfile.TemporaryDirectory() as d:
            def g(*a):
                return subprocess.run(["git", "-C", d, *a], capture_output=True, text=True)
            g("init", "-q", "-b", "main")
            g("config", "user.email", "t@t"), g("config", "user.name", "t")
            attrs = os.path.join(d, "..", os.path.basename(d) + ".attrs")
            with open(attrs, "w") as f:  # global attributes file: the branches have no .gitattributes
                f.write("*.md merge=okf\n")
            body = "\n".join("line %d" % i for i in range(20))
            path = os.path.join(d, "c.md")

            def write(date, body):
                with open(path, "w") as f:
                    f.write(CARD % (date, body))
            write("2026-11-10", body)
            g("add", "."), g("commit", "-qm", "base")
            g("checkout", "-qb", "pr")
            write("2026-11-16", body.replace("line 18", "line 18 pr"))
            g("commit", "-qam", "pr")
            g("checkout", "-q", "main")
            write("2026-11-17", body.replace("line 2\n", "line 2 main\n"))
            g("commit", "-qam", "main")
            g("checkout", "-q", "pr")
            plain = g("merge", "--no-edit", "main")
            self.assertNotEqual(plain.returncode, 0)  # both changed the date: plain git conflicts
            g("merge", "--abort")
            driver = "python3 %s okf-merge %%O %%A %%B" % os.path.join(HERE, "pr-powiadomienia")
            r = g("-c", "core.attributesFile=" + attrs, "-c", "merge.okf.driver=" + driver,
                  "merge", "--no-edit", "main")
            os.remove(attrs)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            with open(path) as f:
                text = f.read()
            self.assertIn("updated: 2026-11-17\n", text)
            self.assertIn("line 18 pr", text)
            self.assertIn("line 2 main", text)


if __name__ == "__main__":
    unittest.main()
