#!/usr/bin/env python3
"""Tests of .ai/platform/engine/orca/kod/raport and .ai/platform/engine/orca/kod/pr-opis (HOM-657).
Run: python3 -m unittest .ai/platform/engine/orca/kod/test_raport.py

`orca` is a fake on ORCA_BIN that keeps the issue's comments and status in a JSON file and can
be told to lose the answer of a write (the write happens, the CLI fails)."""
import importlib.machinery
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))

FAKE = r'''#!/usr/bin/env python3
import json, os, sys
state_file = os.environ["FAKE_ORCA_STATE"]
st = json.load(open(state_file))
a = [x for x in sys.argv[1:] if x != "--json"]
st["calls"].append(a)
def out(obj, rc=0):
    json.dump(st, open(state_file, "w"))
    print(json.dumps(obj)); sys.exit(rc)
if a[:2] == ["linear", "issue"] and "--comments" in a and st.get("fail_reads"):
    st["fail_reads"] -= 1
    out({"ok": False}, 1)
if a[:2] == ["linear", "issue"]:
    out({"ok": True, "result": {"issue": {"identifier": a[2], "state": {"name": st["status"]}},
                                "comments": [{"body": b} for b in st["comments"]]}})
if a[:3] == ["linear", "comment", "add"]:
    st["comments"].append(sys.stdin.read())
    out({"ok": not st.get("lose")}, 1 if st.get("lose") else 0)
if a[:3] == ["linear", "status", "set"]:
    st["status"] = a[a.index("--to") + 1]
    out({"ok": True})
out({"ok": False}, 2)
'''


def load(name):
    loader = importlib.machinery.SourceFileLoader(name.replace("-", "_"), os.path.join(HERE, name))
    spec = importlib.util.spec_from_loader(loader.name, loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod


raport = load("raport")
pr_opis = load("pr-opis")


class RaportTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        fake = os.path.join(self.tmp.name, "orca")
        with open(fake, "w") as f:
            f.write(FAKE)
        os.chmod(fake, 0o755)
        self.state = os.path.join(self.tmp.name, "state.json")
        self.set_state(comments=[], status="In Progress", calls=[])
        self.env = {"ORCA_BIN": fake, "FAKE_ORCA_STATE": self.state}
        self.old = {k: os.environ.get(k) for k in self.env}
        os.environ.update(self.env)
        self.addCleanup(self.restore)
        self.gd = os.path.join(self.tmp.name, "gd")
        os.makedirs(self.gd)
        with open(os.path.join(self.gd, "orca-review.md"), "w") as f:
            f.write("Task: HOM-9\n| A1 | x | PASS | y |\nVERDICT: pass\n")
        self.run = {"id": "r1", "workflow": "homelab-pr", "issue": "HOM-9", "pr": 77, "costUsd": 1.5,
                    "tokensUsed": {"input": 10, "output": 5},
                    "steps": [{"id": "checks", "name": "Repo checks", "status": "failed"}]}

    def restore(self):
        for k, v in self.old.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v

    def set_state(self, **kw):
        with open(self.state, "w") as f:
            json.dump(kw, f)

    def get_state(self):
        with open(self.state) as f:
            return json.load(f)

    def test_ok_comments_and_moves_to_in_review(self):
        self.assertEqual(raport.report("ok", self.run, self.gd), 0)
        st = self.get_state()
        self.assertEqual(st["status"], "In Review")
        self.assertEqual(len(st["comments"]), 1)
        self.assertIn("PR gotowy, CI zielone", st["comments"][0])
        self.assertIn("#77", st["comments"][0])
        self.assertIn("VERDICT: pass", st["comments"][0])
        self.assertIn(raport.marker("r1", "ok"), st["comments"][0])

    def test_cache_tokens_shown_apart_from_input(self):
        # HOM-1656 A2: a step's `input` includes cache reads and writes (HOM-727)
        self.assertIn("1.50 USD, 15 tokenów\n", raport.build("ok", self.run, self.gd))
        run = dict(self.run, tokensUsed={"input": 1010, "output": 5}, steps=[
            {"id": "implement", "status": "done",
             "outputs": {"tokens": {"input": 1010, "output": 5, "cacheRead": 900, "cacheWrite": 100}}}])
        self.assertIn("1.50 USD, 15 tokenów (+1000 z cache)", raport.build("ok", run, self.gd))

    def test_missing_cost_is_unknown(self):  # HOM-2010
        for cost, want in (({"costUsd": None, "stepsWithoutCost": 2}, "nieznany (kroki bez kosztu: 2), 15 tokenów"),
                           ({"costUsd": 0.5, "stepsWithoutCost": 1}, "0.50 USD (kroki bez kosztu: 1), 15 tokenów")):
            self.assertIn(want, raport.build("ok", dict(self.run, **cost), self.gd))
        absent = {k: v for k, v in self.run.items() if k != "costUsd"}
        self.assertIn("nieznany, 15 tokenów", raport.build("ok", absent, self.gd))
        for cost in (0, True, "1.5"):
            self.assertIn("nieznany, 15 tokenów", raport.build("ok", dict(self.run, costUsd=cost), self.gd))

    def test_runs_as_a_single_file(self):  # HOM-2010: homelab-pr.yaml copies only this file and runs it with -I
        alone = shutil.copy(os.path.join(os.path.dirname(os.path.abspath(__file__)), "raport"), self.gd)
        run_file = os.path.join(self.gd, "run.json")
        with open(run_file, "w") as f:
            json.dump(dict(self.run, costUsd=None, stepsWithoutCost=1), f)
        out = subprocess.run([sys.executable, "-I", alone, "ok"], capture_output=True, text=True, cwd=self.gd,
                             env=dict(os.environ, ORCA_RUN_FILE=run_file))
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
        self.assertIn("nieznany (kroki bez kosztu: 1)", self.get_state()["comments"][0])

    def test_second_call_writes_nothing(self):
        self.assertEqual(raport.report("ok", self.run, self.gd), 0)
        self.assertEqual(raport.report("ok", self.run, self.gd), 0)
        st = self.get_state()
        self.assertEqual(len(st["comments"]), 1)
        self.assertEqual(sum(1 for c in st["calls"] if c[:3] == ["linear", "status", "set"]), 1)

    def test_blad_keeps_status(self):
        self.assertEqual(raport.report("blad", self.run, self.gd), 0)
        st = self.get_state()
        self.assertEqual(st["status"], "In Progress")
        self.assertIn("Repo checks", st["comments"][0])

    def test_lost_answer_is_read_back_not_resent(self):
        self.set_state(comments=[], status="In Progress", calls=[], lose=True)
        self.assertEqual(raport.report("blad", self.run, self.gd), 0)
        self.assertEqual(len(self.get_state()["comments"]), 1)

    def test_no_issue_nothing_to_do(self):
        self.run["issue"] = None
        self.assertEqual(raport.report("ok", self.run, self.gd), 0)
        self.assertEqual(self.get_state()["calls"], [])

    def test_unreadable_issue_fails_without_write(self):
        os.environ["ORCA_BIN"] = "/bin/false"
        self.assertEqual(raport.report("ok", self.run, self.gd), 1)
        self.assertEqual(self.get_state()["comments"], [])

    def test_blad_reads_comments_again_after_a_failed_read(self):
        """HOM-1208 A1: a read that fails once (run 2abaaed1d8b8) is retried; the comment still lands."""
        self.set_state(comments=[], status="In Progress", calls=[], fail_reads=1)
        raport.RETRY_WAIT = 0
        self.assertEqual(raport.report("blad", self.run, self.gd), 0)
        self.assertEqual(len(self.get_state()["comments"]), 1)

    def test_blad_names_branch_without_pr(self):
        """HOM-1207 A2: a pushed branch with no PR is named in the Linear comment."""
        self.run.update(pr=None, branch="hom-9-abc", steps=[{"id": "push", "status": "done"}])
        self.assertIn("hom-9-abc", raport.build("blad", self.run, self.gd))
        self.run["pr"] = 5
        self.assertNotIn("hom-9-abc", raport.build("blad", self.run, self.gd))

    def test_blad_no_branch_claim_before_push(self):
        """HOM-1207 review C1: the branch is set at worktree creation; claim a push only after `push` is done."""
        for steps in ([{"id": "checks", "status": "failed"}], [{"id": "push", "status": "failed"}], []):
            self.run.update(pr=None, branch="hom-9-abc", steps=steps)
            out = raport.build("blad", self.run, self.gd)
            self.assertNotIn("hom-9-abc", out)
            self.assertNotIn("wypchnięta", out)

    def test_pr_text_eval_rule_matches_forma(self):
        """HOM-1207 A1: every path of the `Eval:` rule that needs agent-eval-rfc, and listed in the
        pr-text prompt, is not excused from naming it."""
        import yaml
        root = os.path.abspath(os.path.join(HERE, "../../../../.."))
        with open(os.path.join(root, ".ai/orca/workflows/homelab-pr.yaml"), encoding="utf-8") as f:
            nodes = {n["id"]: n for n in yaml.safe_load(f)["nodes"]}
        forma = os.path.join(root, ".ai/platform/engine/checks/kod/forma.json")
        with open(forma, encoding="utf-8") as f:
            rules = [r for r in json.load(f)["pr"]["linie"] if r.get("wymaga") == "agent-eval-rfc"]
        self.assertTrue(rules)
        field = nodes["pr-text"]["prompt"].split('"eval":', 1)[1]
        self.assertNotIn("other than .ai/orca/workflows/", field)
        self.assertIn("agent-eval-rfc", field)
        self.assertIn(".ai/orca/workflows/*", rules[0]["sciezki"])


def sent(args, flag):
    """The text pr-utworz reads for `flag`: the content of the file the argument names."""
    with open(args[args.index(flag) + 1].split("=", 1)[-1], encoding="utf-8") as f:
        return f.read().strip()


class PrOpisTest(unittest.TestCase):
    def test_arguments(self):
        with tempfile.TemporaryDirectory() as tmp:
            z = os.path.join(tmp, "orca-pr-zmiany.md")
            args = pr_opis.arguments({"tytul": "Tytuł (HOM-9)", "zmiany": "- a", "dowody": ["A1=ok"],
                                      "delta": ["orca=Zmienione: x"], "uwagi": "u"},
                                     "HOM-9", "/i", z, existing=12)
            self.assertEqual(args[:4], ["--issue", "HOM-9", "--tytul", "Tytuł (HOM-9)"])
            self.assertIn("--dowod", args)
            self.assertEqual(args[-2:], ["--edytuj", "12"])
            self.assertEqual(args[args.index("--base") + 1], "origin/main")
            self.assertIn("--uwagi", args)
            with open(z) as f:
                self.assertEqual(f.read(), "- a\n")

    def test_deploy_and_eval_lines_forwarded(self):
        """HOM-732: the lines check_forma.py requires reach pr-utworz; empty ones are left out."""
        with tempfile.TemporaryDirectory() as tmp:
            z = os.path.join(tmp, "orca-pr-zmiany.md")
            data = {"tytul": "t (HOM-9)", "zmiany": "- a", "wdrozenie": "brak: x",
                    "eval": "redakcyjna: y"}
            args = pr_opis.arguments(data, "HOM-9", "/i", z)
            self.assertEqual(sent(args, "--wdrozenie"), "brak: x")
            self.assertEqual(sent(args, "--eval"), "redakcyjna: y")
            args = pr_opis.arguments(dict(data, wdrozenie="", eval=None), "HOM-9", "/i", z)
            self.assertNotIn("--wdrozenie", args)
            self.assertNotIn("--eval", args)

    def test_dry_run_validates_before_the_push(self):
        """HOM-1207 B5: `--dry-run` asks pr-utworz only for the form check (no GitHub write, so no
        pushed branch needed) and never edits an open PR, even when one exists."""
        with tempfile.TemporaryDirectory() as tmp:
            data = {"tytul": "t (HOM-9)", "zmiany": "- a", "eval": "redakcyjna: y"}
            args = pr_opis.arguments(data, "HOM-9", "/i", os.path.join(tmp, "orca-pr-zmiany.md"),
                                     existing=12, dry_run=True)
            self.assertEqual(args[-1], "--dry-run")
            self.assertNotIn("--edytuj", args)
            self.assertEqual(sent(args, "--eval"), "redakcyjna: y")

    def test_agent_text_is_never_a_path(self):
        """HOM-1498: pr-utworz reads an argument naming a file; agent text must reach the body as written."""
        with tempfile.TemporaryDirectory() as tmp:
            secret = os.path.join(tmp, "secret")
            with open(secret, "w") as f:
                f.write("TOKEN")
            data = {"tytul": "t (HOM-9)", "zmiany": secret, "uwagi": secret, "wdrozenie": secret,
                    "eval": secret, "dowody": ["A1=" + secret, "A2=-"], "delta": ["orca=" + secret]}
            args = pr_opis.arguments(data, "HOM-9", "/i", os.path.join(tmp, "orca-pr-zmiany.md"))
            for flag in ("--zmiany", "--uwagi", "--wdrozenie", "--eval", "--dowod", "--delta"):
                self.assertEqual(sent(args, flag), secret, flag)
            self.assertTrue(args[args.index("--dowod") + 1].startswith("A1="))
            self.assertTrue(args[args.index("--delta") + 1].startswith("orca="))

    def test_bad_data(self):
        for bad in ([], {"tytul": "t"}, {"tytul": "t", "zmiany": "z", "dowody": "A1=x"},
                    {"tytul": "t", "zmiany": "z", "dowody": [""]}):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                pr_opis.arguments(bad, "HOM-9", "/i", "/tmp/orca-pr-zmiany-test.md")


if __name__ == "__main__":
    unittest.main()
