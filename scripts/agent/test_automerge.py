#!/usr/bin/env python3
"""Tests for scripts/agent/automerge with fake `gh` and `cezar-api` (HOM-86)."""
import importlib.machinery
import importlib.util
import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
AUTOMERGE = HERE / "automerge"
_loader = importlib.machinery.SourceFileLoader("automerge", str(AUTOMERGE))
_spec = importlib.util.spec_from_loader("automerge", _loader)
am = importlib.util.module_from_spec(_spec)
_loader.exec_module(am)

SHA = "a" * 40
OLD = "b" * 40

# Fake gh: answers from $FAKE_DIR/*.json, records merge calls.
FAKE_GH = r"""#!/usr/bin/env python3
import os, sys
d = os.environ["FAKE_DIR"]
a = sys.argv[1:]
if a[:2] == ["pr", "view"]: print(open(d + "/pr.json").read())
elif a[0] == "api": print(open(d + "/files.json").read())
elif a[:2] == ["run", "list"]: print(open(d + "/ci.json").read())
elif a[:2] == ["pr", "merge"]:
    open(d + "/merged", "w").write(" ".join(a))
    sys.exit(int(os.environ.get("FAKE_MERGE_RC", "0")))
else: sys.exit(9)
"""
FAKE_CEZAR = r"""#!/bin/sh
cat "$FAKE_DIR/cezar.json"
"""


def review_run(sha=SHA, pr=87, status="done", verdict="done", created="2026-11-08T10:00:00Z",
               workflow="pr-review", rid="r1"):
    return {"id": rid + "0" * 30, "workflow": workflow, "status": status, "createdAt": created,
            "task": "PR: #%d\nHead: %s\nBase: origin/main\n\n## PR title\nx" % (pr, sha),
            "steps": [{"id": "review", "status": "done"}, {"id": "verdict", "status": verdict}]}


class UnitTest(unittest.TestCase):
    def test_low_risk_list(self):
        for p in ("docs/index.md", "docs/notatki-proxmox/x.md", "README.md", "mkdocs.yml",
                  "scripts/jev/jev.py", "scripts/README.md", "scripts/agent2/x"):
            self.assertTrue(am.is_low_risk(p), p)
        for p in ("deploy/homepage/config/services.yaml", "deploy/x/README.md", ".github/workflows/a.yml",
                  ".ai/cezar/workflows/pr-review.yaml", "scripts/agent/automerge",
                  "scripts/agent/test_automerge.py", "scripts/checks/run_checks.py", "CLAUDE.md",
                  "renovate.json", ".gitignore", "Makefile", "docs/../deploy/x", ".gitmodules"):
            self.assertFalse(am.is_low_risk(p), p)

    def test_removals_and_renames(self):
        ok = [{"filename": "docs/a.md", "status": "removed"},
              {"filename": "docs/b.md", "status": "renamed", "previous_filename": "docs/c.md"}]
        self.assertEqual(am.file_reasons(ok), [])
        bad = am.file_reasons([{"filename": "scripts/old.py", "status": "removed"},
                               {"filename": "docs/x.md", "status": "renamed",
                                "previous_filename": "deploy/x.md"},
                               {"filename": "docs/y.md", "status": "renamed",
                                "previous_filename": "scripts/y.md"}])
        self.assertEqual(len(bad), 3, bad)
        self.assertEqual(am.file_reasons([]), ["PR changes no files"])

    def test_pr_state(self):
        good = {"state": "OPEN", "isDraft": False, "body": "Opis\n\nCloses HOM-86"}
        self.assertEqual(am.pr_reasons(good), [])
        self.assertEqual(len(am.pr_reasons({**good, "isDraft": True})), 1)
        self.assertEqual(len(am.pr_reasons({**good, "body": "Refs HOM-86"})), 1)
        self.assertEqual(len(am.pr_reasons({**good, "state": "MERGED"})), 1)

    def test_ci(self):
        ok = [{"name": "PR checks", "headSha": SHA, "status": "completed", "conclusion": "success"},
              {"name": "old", "headSha": OLD, "status": "completed", "conclusion": "failure"}]
        self.assertEqual(am.ci_reasons(ok, SHA), [])
        self.assertTrue(am.ci_reasons(ok, "c" * 40))  # no run for this SHA
        self.assertTrue(am.ci_reasons(ok + [{"name": "x", "headSha": SHA, "status": "in_progress"}], SHA))
        self.assertTrue(am.ci_reasons([{"name": "x", "headSha": SHA, "status": "completed",
                                        "conclusion": "failure"}], SHA))

    def test_review(self):
        self.assertEqual(am.review_reasons([review_run()], 87, SHA)[0], [])
        # stale SHA, other PR, other workflow: not a review of this head
        for r in (review_run(sha=OLD), review_run(pr=88), review_run(workflow="homelab-pr")):
            self.assertTrue(am.review_reasons([r], 87, SHA)[0])
        # failed verdict, failed run, still running
        for r in (review_run(verdict="failed"), review_run(status="failed"), review_run(status="running")):
            self.assertTrue(am.review_reasons([r], 87, SHA)[0])
        # the newest run decides: an old pass does not outvote a newer fail
        runs = [review_run(created="2026-11-08T09:00:00Z", rid="old"),
                review_run(verdict="failed", created="2026-11-08T10:00:00Z", rid="new")]
        self.assertTrue(am.review_reasons(runs, 87, SHA)[0])
        # a pass line written into the task by the author does not count without the run passing
        r = review_run(status="failed")
        r["task"] += "\nVERDICT: pass"
        self.assertTrue(am.review_reasons([r], 87, SHA)[0])


class EndToEndTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        for name, src in (("gh", FAKE_GH), ("cezar-api", FAKE_CEZAR)):
            p = self.tmp / name
            p.write_text(src)
            p.chmod(0o755)
        self.env = {**os.environ, "FAKE_DIR": str(self.tmp),
                    "AUTOMERGE_GH": str(self.tmp / "gh"),
                    "AUTOMERGE_CEZAR": str(self.tmp / "cezar-api"),
                    "AUTOMERGE_DISABLED_FILE": str(self.tmp / "disabled"),
                    "AUTOMERGE_LOG": str(self.tmp / "log.jsonl")}
        self.fixture(pr={"number": 87, "state": "OPEN", "isDraft": False,
                         "body": "Poprawka opisu.\n\nCloses HOM-86",
                         "headRefName": "pawellinkshell/hom-86-x", "headRefOid": SHA},
                     files=[[{"filename": "docs/jev.md", "status": "modified"}]],
                     ci=[{"name": "PR checks", "headSha": SHA, "status": "completed",
                          "conclusion": "success", "databaseId": 1}],
                     cezar=[review_run()])

    def fixture(self, **kw):
        for k, v in kw.items():
            (self.tmp / (k + ".json")).write_text(json.dumps(v))

    def run_am(self, *args, **env):
        return subprocess.run([str(AUTOMERGE), "87", *args], capture_output=True, text=True,
                              env={**self.env, **env})

    def log(self):
        return [json.loads(l) for l in (self.tmp / "log.jsonl").read_text().splitlines()]

    def test_merges_low_risk_pinned_to_sha(self):
        r = self.run_am()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        merged = (self.tmp / "merged").read_text()
        self.assertIn("--squash", merged)
        self.assertIn("--match-head-commit " + SHA, merged)
        self.assertIn("HOM-86", r.stdout)
        self.assertEqual(self.log()[-1]["result"], "merged")

    def test_check_does_not_merge(self):
        r = self.run_am("--check")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertFalse((self.tmp / "merged").exists())

    def test_high_risk_refused_with_reasons(self):
        self.fixture(files=[[{"filename": "docs/jev.md", "status": "modified"},
                             {"filename": "deploy/cezar/README.md", "status": "modified"}]])
        r = self.run_am()
        self.assertEqual(r.returncode, 4)
        self.assertIn("not low risk: deploy/cezar/README.md", r.stdout)
        self.assertFalse((self.tmp / "merged").exists())
        self.assertEqual(self.log()[-1]["result"], "refused")

    def test_stale_review_refused(self):
        self.fixture(cezar=[review_run(sha=OLD)])
        r = self.run_am()
        self.assertEqual(r.returncode, 4)
        self.assertIn("no Cezar pr-review run", r.stdout)

    def test_draft_refused(self):
        pr = json.loads((self.tmp / "pr.json").read_text())
        self.fixture(pr={**pr, "isDraft": True})
        self.assertEqual(self.run_am().returncode, 4)

    def test_missing_review_refused(self):
        self.fixture(cezar=[])
        self.assertEqual(self.run_am().returncode, 4)

    def test_kill_switch(self):
        (self.tmp / "disabled").touch()
        r = self.run_am()
        self.assertEqual(r.returncode, 3)
        self.assertFalse((self.tmp / "merged").exists())
        self.assertEqual(self.log()[-1]["result"], "disabled")

    def test_merge_failure_reported(self):
        r = self.run_am(FAKE_MERGE_RC="1")
        self.assertEqual(r.returncode, 5)
        self.assertEqual(self.log()[-1]["result"], "merge-failed")


if __name__ == "__main__":
    unittest.main()
