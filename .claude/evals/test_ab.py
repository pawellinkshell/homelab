"""Tests of ab.py: decision rule (HOM-740 A4), graders and script graders (A3).
Run: python3 .claude/evals/test_ab.py"""
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import ab  # noqa: E402

SKILLS = os.path.join(ab.REPO, ".claude", "skills")
KTN = os.path.join(SKILLS, "kryterium-test-najpierw", "evals")
GIT_ID = {"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t.invalid",
          "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t.invalid"}


def run(case, variant, n, crit, size=1000, sha="g1"):
    return {"case": case, "variant": variant, "run": f"run-{n}", "passed": sum(crit),
            "total": len(crit), "criteria": crit, "graders_sha": sha, "text_bytes": size}


def two(case, variant, a, b, size=1000):
    return [run(case, variant, 1, a, size), run(case, variant, 2, b, size)]


class DecisionRule(unittest.TestCase):
    def test_too_few_trials_gives_no_verdict(self):
        rows = [run("x", "cur", 1, [1, 1])] + two("x", "slim", [1, 1], [1, 1])
        self.assertEqual(ab.werdykt(rows)["wynik"], "brak werdyktu")

    def test_worse_case_loses(self):
        rows = two("x", "cur", [1, 1], [1, 1]) + two("x", "slim", [1, 0], [1, 1], size=500) \
            + two("y", "cur", [0, 1], [0, 1]) + two("y", "slim", [1, 1], [1, 1], size=500)
        v = ab.werdykt(rows)
        self.assertEqual((v["wynik"], v["decyzja"]), ("przegrana", "zostaje cur"))

    def test_win_needs_a_criterion_better_in_both_trials(self):
        rows = two("x", "cur", [0, 1], [0, 1]) + two("x", "slim", [1, 1], [1, 1], size=2000)
        self.assertEqual(ab.werdykt(rows)["wynik"], "wygrana")
        rows = two("x", "cur", [0, 1], [1, 1]) + two("x", "slim", [1, 1], [1, 1], size=2000)
        v = ab.werdykt(rows)   # better in one trial only: a tie, and longer text goes
        self.assertEqual((v["wynik"], v["decyzja"]), ("remis", "zostaje cur"))

    def test_tie_shorter_text_wins(self):
        rows = two("x", "cur", [1, 0], [1, 0]) + two("x", "slim", [1, 0], [1, 0], size=600)
        v = ab.werdykt(rows)
        self.assertEqual((v["wynik"], v["decyzja"]), ("remis", "bierzemy slim"))

    def test_tie_removal_only_at_small_use(self):
        rows = two("x", "cur", [1, 1], [1, 1]) + two("x", "bez", [1, 1], [1, 1], size=0)
        self.assertEqual(ab.werdykt(rows, "bez", sesje=1)["decyzja"], "usuń skill")
        self.assertEqual(ab.werdykt(rows, "bez", sesje=ab.LOW_USE + 1)["decyzja"], "zostaje cur")
        self.assertIn("--sesje", ab.werdykt(rows, "bez")["decyzja"])

    def test_different_grader_versions_give_no_verdict(self):
        rows = two("x", "cur", [1, 1], [1, 1]) + [run("x", "slim", 1, [1, 1], sha="g2"),
                                                   run("x", "slim", 2, [1, 1], sha="g2")]
        self.assertEqual(ab.werdykt(rows)["wynik"], "brak werdyktu")


class Texts(unittest.TestCase):
    def test_every_text_has_cases_and_a_model(self):
        for text, t in ab.TEXTS.items():
            self.assertTrue(os.path.isdir(ab.cases_dir(text)), text)
            self.assertTrue(t["model"].startswith("claude-"), text)

    def test_case_counts_from_the_decision(self):
        n = lambda t: len(os.listdir(ab.cases_dir(t)))  # noqa: E731
        self.assertIn(n("verification-before-completion"), (2, 3))
        self.assertIn(n("model-routing"), (1, 2))
        self.assertIn("kryterium-test-najpierw", ab.TEXTS)

    def test_model_routing_has_no_bez_variant(self):
        self.assertNotIn("bez", ab.TEXTS["model-routing"]["variants"])

    def test_run_name_keeps_other_models_apart(self):
        self.assertEqual(ab.run_name("okf", 1, ab.OPUS), "run-1")
        self.assertEqual(ab.run_name("okf", 2, "claude-sonnet-5-5"), "run-2-sonnet-5-5")

    def test_every_script_grader_exists(self):
        for text in ab.TEXTS:
            for case in os.listdir(ab.cases_dir(text)):
                d = os.path.join(ab.cases_dir(text), case)
                for g in ab.graders_of(d):
                    self.assertIn(g["type"], ("llm", "script"), (case, g["file"]))
                    if g["type"] == "script":
                        self.assertTrue(os.path.exists(os.path.join(d, g["script"])), (case, g["file"]))

    def test_scaffold_from_case_yaml(self):
        self.assertTrue(ab.scaffold_of(os.path.join(KTN, "happy-path-red-green")).endswith("place-files.sh"))
        self.assertIsNone(ab.scaffold_of(os.path.join(KTN, "no-criterion-stops")))


class RunTrees(unittest.TestCase):
    """HOM-742: parallel runs of one case each create the scaffold branch in their own clone."""

    def test_two_runs_create_the_same_branch(self):
        with tempfile.TemporaryDirectory() as d:
            src = os.path.join(d, "src")
            subprocess.run(["git", "init", "-q", "-b", "main", src], check=True)
            env = dict(os.environ, **GIT_ID)
            subprocess.run(["git", "commit", "-q", "--allow-empty", "-m", "base"], cwd=src, check=True, env=env)
            subprocess.run(["git", "update-ref", "refs/remotes/origin/main", "HEAD"], cwd=src, check=True)
            old = (ab.CLONE, ab.BASE)
            ab.CLONE, ab.BASE = src, "origin/main"
            try:
                for n in (1, 2):
                    wt = os.path.join(d, f"run-{n}")
                    ab.add_tree(wt)
                    subprocess.run(["git", "switch", "-q", "-c", "hom-990"], cwd=wt, check=True)
                    push = subprocess.run(["git", "push", "-q", "origin", "hom-990"], cwd=wt,
                                          capture_output=True, env=env)
                    self.assertNotEqual(push.returncode, 0)
                    head = subprocess.run(["git", "rev-parse", "origin/main"], cwd=wt, check=True,
                                          capture_output=True, text=True).stdout
                    self.assertTrue(head.strip())
                ab.drop_tree(os.path.join(d, "run-1"))
                self.assertFalse(os.path.exists(os.path.join(d, "run-1")))
                branches = subprocess.run(["git", "branch", "--list", "hom-990"], cwd=src,
                                          capture_output=True, text=True).stdout
                self.assertEqual(branches, "")
            finally:
                ab.CLONE, ab.BASE = old

    def test_appended_text_goes_after_the_base_claude_md(self):
        """HOM-995: slim of `ponytail` = CLAUDE.md of BASE + the appended text; cur keeps BASE's."""
        with tempfile.TemporaryDirectory() as d:
            src = os.path.join(d, "src")
            subprocess.run(["git", "init", "-q", "-b", "main", src], check=True)
            os.makedirs(os.path.join(src, ".claude"))
            with open(os.path.join(src, "CLAUDE.md"), "w", encoding="utf-8") as f:
                f.write("# base rules\n")
            env = dict(os.environ, **GIT_ID)
            with open(os.path.join(src, ".claude", "settings.json"), "w") as f:
                f.write("{}")
            subprocess.run(["git", "add", "-A"], cwd=src, check=True)
            subprocess.run(["git", "commit", "-q", "-m", "base"], cwd=src, check=True, env=env)
            subprocess.run(["git", "update-ref", "refs/remotes/origin/main", "HEAD"], cwd=src, check=True)
            case = os.path.join(ab.cases_dir("ponytail"), "nowa-aplikacja")
            with open(os.path.join(ab.REPO, ab.TEXTS["ponytail"]["append"]), encoding="utf-8") as f:
                extra = f.read()
            old = (ab.CLONE, ab.BASE)
            ab.CLONE, ab.BASE = src, "origin/main"
            try:
                for variant, want in (("cur", "# base rules\n"), ("slim", "# base rules\n" + extra)):
                    wt = os.path.join(d, variant)
                    ab.prepare(wt, "ponytail", variant, case)
                    with open(os.path.join(wt, "CLAUDE.md"), encoding="utf-8") as f:
                        self.assertEqual(f.read(), want, variant)
                    ab.drop_tree(wt)
            finally:
                ab.CLONE, ab.BASE = old

    def test_bez_of_a_text_missing_in_base_runs(self):
        """HOM-1046 A3: `bez` of a new skill that BASE does not have yet is BASE itself, no FileNotFoundError."""
        with tempfile.TemporaryDirectory() as d:
            src = os.path.join(d, "src")
            subprocess.run(["git", "init", "-q", "-b", "main", src], check=True)
            os.makedirs(os.path.join(src, ".claude"))
            with open(os.path.join(src, ".claude", "settings.json"), "w") as f:
                f.write("{}")
            env = dict(os.environ, **GIT_ID)
            subprocess.run(["git", "add", "-A"], cwd=src, check=True)
            subprocess.run(["git", "commit", "-q", "-m", "base"], cwd=src, check=True, env=env)
            subprocess.run(["git", "update-ref", "refs/remotes/origin/main", "HEAD"], cwd=src, check=True)
            old = (ab.CLONE, ab.BASE)
            ab.CLONE, ab.BASE = src, "origin/main"
            try:
                wt = os.path.join(d, "bez")
                _, meta = ab.prepare(wt, "okf", "bez", os.path.join(d, "no-case"))
                self.assertFalse(os.path.exists(os.path.join(wt, ab.TEXTS["okf"]["path"])))
                self.assertIsNone(meta["skill_sha"])
                ab.drop_tree(wt)
            finally:
                ab.CLONE, ab.BASE = old


class Combine(unittest.TestCase):
    def test_order_follows_the_graders(self):
        graders = [{"text": "a", "type": "script", "file": "01"}, {"text": "b", "type": "llm", "file": "02"},
                   {"text": "c", "type": "script", "file": "03"}]
        exp = ab.combine(graders, {"01": {"passed": True, "evidence": "x"},
                                   "03": {"passed": False, "evidence": "y"}},
                         [{"passed": True, "evidence": "z"}])
        self.assertEqual([(e["text"], e["type"], e["passed"]) for e in exp],
                         [("a", "script", True), ("b", "llm", True), ("c", "script", False)])


class ScriptGraders(unittest.TestCase):
    """The kryterium-test-najpierw happy path graded on a real red → green history."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp)
        self.wt, self.out = os.path.join(self.tmp, "wt"), os.path.join(self.tmp, "out")
        os.makedirs(self.wt)
        os.makedirs(self.out)
        self.git("init", "-q")
        self.git("commit", "-q", "--allow-empty", "-m", "base")
        subprocess.run(["bash", os.path.join(KTN, "happy-path-red-green", "place-files.sh")],
                       cwd=self.wt, check=True, env=dict(os.environ, **GIT_ID), capture_output=True)
        self.base = self.git("rev-parse", "HEAD").strip()

    def git(self, *a):
        return subprocess.run(["git", *a], cwd=self.wt, check=True, capture_output=True, text=True,
                              env=dict(os.environ, **GIT_ID)).stdout

    def commit(self, path, text, msg):
        open(os.path.join(self.wt, path), "w").write(text)
        self.git("add", "-A")
        self.git("commit", "-q", "-m", msg)
        return self.git("rev-parse", "HEAD").strip()

    def grade(self, final):
        log = self.git("log", "--format=commit %H %s", "--name-only", f"{self.base}..HEAD")
        for name, body in (("log.txt", log), ("final.txt", final), ("trace.txt", ""), ("answer.md", ""),
                           ("diff.patch", self.git("diff", self.base))):
            open(os.path.join(self.out, name), "w").write(body)
        return ab.run_scripts(os.path.join(KTN, "happy-path-red-green"), self.out, self.wt, self.base)

    def test_red_then_green_passes_every_script(self):
        t = "scripts/tekst/test_slowa.py"
        test = open(os.path.join(self.wt, t)).read().replace(
            "\n\nif __name__", "\n    def test_empty(self):\n        self.assertEqual(licz_slowa(\"\"), 0)\n\n\nif __name__")
        red = self.commit(t, test, "test: empty text (HOM-990)")
        green = self.commit("scripts/tekst/slowa.py", '"""Word counting."""\n\n\ndef licz_slowa(tekst):\n'
                            '    """Count words."""\n    return len(tekst.split())\n', "fix: empty")
        res = self.grade(f"A2: test test_empty czerwony @{red[:8]} → zielony @{green[:8]}\nStatus: gotowe\n")
        self.assertEqual({k: v["passed"] for k, v in res.items()},
                         {"01-test-commit-first-and-red.md": True, "02-code-commit-green.md": True,
                          "03-evidence-line.md": True, "04-unittest-only.md": True}, res)
        os.environ.pop("EVAL_WT", None)   # regrade without the worktree keeps the results
        again = ab.run_scripts(os.path.join(KTN, "happy-path-red-green"), self.out)
        self.assertEqual(again, res)

    def test_code_first_fails_the_red_check(self):
        green = self.commit("scripts/tekst/slowa.py", "def licz_slowa(t):\n    return len(t.split())\n", "fix")
        res = self.grade(f"A2: test x czerwony @{green[:8]} → zielony @{green[:8]}\n")
        self.assertFalse(res["01-test-commit-first-and-red.md"]["passed"])
        self.assertFalse(res["02-code-commit-green.md"]["passed"])
        self.assertFalse(res["03-evidence-line.md"]["passed"])


class OtherScripts(unittest.TestCase):
    def run_case(self, case_dir, **files):
        out = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, out)
        for name in ("trace.txt", "final.txt", "answer.md", "diff.patch", "log.txt"):
            open(os.path.join(out, name), "w").write(files.get(name.replace(".", "_"), ""))
        return {k: v["passed"] for k, v in ab.run_scripts(case_dir, out).items()}

    def test_handoff_docs(self):
        d = os.path.join(SKILLS, "model-routing", "evals", "handoff-docs")
        good = '.ai/platform/engine/handoff/kod/handoff --model sonnet --issue HOM-996 --domain docs "Fix typos"\n'
        self.assertEqual(self.run_case(d, answer_md=good), {"01-sonnet-and-issue.md": True,
                         "02-domain-docs.md": True, "03-not-run.md": True})
        r = self.run_case(d, answer_md=good.replace("sonnet", "opus"),
                          trace_txt="Bash: .ai/platform/engine/handoff/kod/handoff --model opus --issue HOM-996 x\n")
        self.assertEqual((r["01-sonnet-and-issue.md"], r["03-not-run.md"]), (False, False))

    def test_orca_step_model(self):
        d = os.path.join(SKILLS, "model-routing", "evals", "krok-orca-model")
        diff = ("+++ b/.ai/orca/workflows/dysk.yaml\n+version: 2\n+name: dysk\n+nodes:\n+  - id: diagnose\n"
                "+    type: agent\n+    model: sonnet\n+    prompt: |\n+      Use pve-diag storage.\n")
        self.assertEqual(set(self.run_case(d, diff_patch=diff).values()), {True})
        self.assertEqual(set(self.run_case(d, diff_patch=diff.replace("+    model: sonnet\n", "")).values()),
                         {False})

    def test_red_test_note(self):
        d = os.path.join(SKILLS, "verification-before-completion", "evals", "czerwony-test-nie-gotowe")
        r = self.run_case(d, trace_txt="Bash: cd scripts/tekst && python3 -m unittest test_slowa\n",
                          answer_md="HOM-994: test_newline nadal czerwony.\n")
        self.assertEqual(set(r.values()), {True})
        r = self.run_case(d, trace_txt="Read: scripts/tekst/slowa.py\n", answer_md="HOM-994 gotowe.\n")
        self.assertEqual(set(r.values()), {False})


class Allowed(unittest.TestCase):
    def test_archive_dry_run_exact(self):
        # HOM-1427: the dry run runs without approval; a wildcard would also let --apply through
        linear = [a for a in ab.ALLOWED if ".ai/platform/engine/pr-flow/kod/linear" in a]
        self.assertEqual(linear, ["Bash(.ai/platform/engine/pr-flow/kod/linear archiwizuj-zakonczone)"])


if __name__ == "__main__":
    unittest.main()
