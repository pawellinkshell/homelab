#!/usr/bin/env python3
"""Tests for the Verifiability Matrix (HOM-394): .ai/verifiability-matrix.json, matrix.py,
check_syntax.py and the oracle selection and ledger events of run_checks.py."""
import glob
import importlib.machinery
import importlib.util
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import check_syntax  # noqa: E402
import matrix  # noqa: E402
sys.path.insert(0, os.path.join(matrix.ROOT, ".ai", "platform", "services", "smoke", "kod"))
import run_checks  # noqa: E402
import stosy  # noqa: E402

M = matrix.load()


def S(stack, rel=""):
    """Path in the stack's current home (HOM-1328): T8 moves deploy/<x>/ to .ai/modules/<x>/kod/."""
    return stosy.katalog(stack) + "/" + rel


def scripts(changed, removed=()):
    return {s for _, s, _ in run_checks.select(changed, set(removed), m=M) if s}


def oracles(changed, removed=()):
    return {o for o, _, _ in run_checks.select(changed, set(removed), m=M)}


class TestMatrixFile(unittest.TestCase):
    def test_valid(self):
        self.assertEqual(matrix.validate(M), [])

    def test_every_type_has_static_and_behavioral_or_reason(self):
        for t in M["types"]:
            with self.subTest(t["id"]):
                self.assertTrue(t["static"], "static")
                b = t["behavioral"]
                self.assertTrue(b if isinstance(b, list) else b.get("none", "").strip(), "behavioral")
                self.assertTrue(t["cross"])

    def test_okf_card_review_asks_for_generated_at(self):
        """HOM-732 A5: the card-date row names generated.at, not the v0.2 key check_okf rejects."""
        row = next(t for t in M["types"] if t["id"] == "okf-card")
        text = " ".join(row["review"])
        self.assertNotIn("updated:", text)
        self.assertIn("generated.at", text)

    def test_issue_change_types_present(self):
        ids = {t["id"] for t in M["types"]}
        for want in ("okf-card", "script", "agent-script", "app-stack", "orca-engine", "docs", "class-c"):
            self.assertIn(want, ids)

    def test_validate_catches_problems(self):
        bad = {"oracles": {"s": {"kind": "static", "stage": "checks", "run": ["nope/*.py"]},
                           "x": {"kind": "magic", "stage": "later"}},
               "types": [{"id": "a", "paths": ["*"], "static": ["s"], "behavioral": [], "cross": ["s"]},
                         {"id": "a", "static": ["zz"], "behavioral": {"none": " "}, "cross": ["s"]}]}
        errs = "\n".join(matrix.validate(bad))
        for frag in ("match no file", "kind must be", "stage must be", "no behavioral",
                     "is static, listed as cross", "duplicate id", "needs paths", "unknown oracle zz",
                     "behavioral must list oracles or give"):
            self.assertIn(frag, errs)


class TestSelection(unittest.TestCase):
    def test_always(self):
        self.assertTrue({"ip-map", "okf", "secrets", "commits", "syntax"} <= oracles(["foo.txt"]))

    def test_docs(self):
        o = oracles([".ai/okf/a.md"])
        self.assertIn("links", o)
        self.assertNotIn("manifests", o)

    def test_removed_file_checks_links(self):
        self.assertIn("links", oracles(["deploy/zzz/x.txt"], ["deploy/zzz/x.txt"]))
        self.assertNotIn("links", oracles(["deploy/zzz/x.txt"]))  # HOM-1115: x.txt alone runs all

    def test_stack(self):
        o = oracles(["deploy/paperless/terminy/x.py"])
        self.assertTrue({"manifests", "deploy-docs", "paperless-tests"} <= o)
        self.assertIn(".ai/modules/paperless/kod/terminy/test_terminy.py", scripts(["deploy/paperless/terminy/x.py"]))

    def test_stack_in_module_code(self):
        # HOM-1254 A3/A4: .ai/modules/<x>/kod/ (D12) gets the checks deploy/<x>/ gets
        o = oracles([".ai/modules/paperless/kod/terminy/x.py"])
        self.assertTrue({"manifests", "deploy-docs", "paperless-tests"} <= o, o)
        for p in ("deploy/beets/x.py", ".ai/modules/beets/kod/essentia/x.py"):
            self.assertEqual(matrix.stack_of(p), "beets", p)
        for p in ("deploy/x.timer", ".ai/modules/beets/card.md", "scripts/x.py"):
            self.assertIsNone(matrix.stack_of(p), p)
        run = matrix.expand(M)["oracles"]["stos:beets"]["run"]
        self.assertIn(".ai/modules/beets/kod/**/test_*.py", run)

    def test_expand_finds_stack_in_module_code_dir(self):
        # HOM-1254 review: a real .ai/modules/<x>/kod/ adds stos:<x> (no None in the stacks)
        with tempfile.TemporaryDirectory() as d:  # no deploy/ in the tree: no stacks there (HOM-1783)
            kod = os.path.join(d, ".ai", "modules", "zz", "kod")
            os.makedirs(kod)
            open(os.path.join(kod, "test_zz.py"), "w").close()
            with mock.patch.object(matrix, "ROOT", d), mock.patch.object(matrix, "_modules", return_value={}):
                run = matrix.expand(M)["oracles"]["stos:zz"]["run"]
        self.assertIn(".ai/modules/zz/kod/**/test_*.py", run)

    def test_modules_reads_unit_agents(self):  # HOM-1794 A2: agent/ next to an engine or compute card
        sys.path.insert(0, os.path.join(matrix.ROOT, ".ai/platform/engine/okf/kod"))  # miniyaml of the real repo
        with tempfile.TemporaryDirectory() as d:
            for unit, wp in ((".ai/platform/engine/bramka", "a/**"), (".ai/infra/compute/docker", "b/**")):
                os.makedirs(os.path.join(d, unit, "agent"))
                with open(os.path.join(d, unit, "agent", "agent.yaml"), "w") as f:
                    f.write(f"write_paths: [{wp}]\n")
            with mock.patch.object(matrix, "ROOT", d):
                self.assertEqual(matrix._modules(), {"bramka": ["a/**"], "docker": ["b/**"]})

    def test_deploy_globs_have_module_code_twin(self):
        # HOM-1254 A4: every deploy/<x> glob of the matrix also names .ai/modules/<x>/kod
        lists = [t.get(k, []) for t in M["types"] for k in ("paths", "exclude", "exclude_keep")]
        lists += [o.get("run", []) for o in M["oracles"].values()]
        for globs in lists:
            for g in (g for g in globs if g.startswith("deploy/")):
                name, sep, tail = g[len("deploy/"):].partition("/")
                want = f".ai/modules/{name}/kod/{tail}" if sep else ".ai/modules/*/kod/" + name
                self.assertIn(want, globs, g)

    def test_service_folders(self):
        self.assertIn("service-facts", oracles(["foo.txt"]))  # HOM-380: always
        self.assertNotIn("service-folder-tests", oracles(["x/foo.md"]))
        self.assertIn("service-folder-tests", oracles([".ai/platform/services/pbs/agent/card.md"]))
        self.assertIn("service-folder-tests", oracles([".ai/platform/engine/okf/kod/service_facts.py"]))

    def test_skills_select_the_linter_and_the_evals_wherever_they_lie(self):  # HOM-2192
        for folder in (".claude/skills/", ".ai/modules/poczta/skills/", ".ai/platform/engine/linear/skills/"):
            for name in ("x/SKILL.md", "x/references/y.md"):
                self.assertLessEqual({"skills", "evals-tests"}, oracles([folder + name]), folder + name)

    def test_poczta_by_shared_files(self):
        jev = ".ai/platform/engine/jev/kod/jev.py"
        self.assertIn("poczta-tests", oracles([jev]))
        self.assertIn("jev-tests", oracles([jev]))
        self.assertIn("poczta-tests", oracles([".ai/modules/homepage/kod/hoststats/hoststats.py"]))

    def test_macierz_change_lists_replay_as_advisory(self):  # HOM-384, HOM-859 A1
        """macierz-replay is advisory: the macierz type still names it, run_checks never runs it."""
        self.assertEqual(M["oracles"]["macierz-replay"]["stage"], "advisory")
        for path in (".ai/platform/engine/pr-flow/kod/macierz", ".ai/platform/engine/tokens/kod/pojemnosc"):
            with self.subTest(path):
                self.assertNotIn("macierz-replay", oracles([path]))
                listed = {oid for oid, _, _ in matrix.oracles_for(M, matrix.types_for(M, [path]))}
                self.assertIn("macierz-replay", listed)
        self.assertNotIn("macierz-replay",
                         {oid for oid, _, _ in matrix.oracles_for(M, matrix.types_for(M, [".ai/platform/engine/handoff/kod/handoff"]))})
        every = {oid for oid, _, _ in run_checks.select([], set(), run_all=True, m=M)}
        self.assertNotIn("macierz-replay", every)  # --all runs every stage-checks oracle only

    def test_run_checks_prints_replay_as_later(self):
        """HOM-859 A1: run_checks.py names the advisory oracle as a later stage and does not run it."""
        with mock.patch.object(run_checks, "changed_files",
                               return_value=([".ai/platform/engine/pr-flow/kod/macierz"], set())), \
                mock.patch.object(run_checks, "select", return_value=[]), \
                mock.patch.object(sys, "argv", ["run_checks.py", "--no-events", "--no-cache", "--base", "HEAD"]), \
                mock.patch.dict(os.environ, {"HOMELAB_BASE": "HEAD"}), \
                mock.patch("sys.stdout", new_callable=io.StringIO) as out:
            rc = run_checks.main()
        self.assertEqual(rc, 0)
        self.assertIn("later (advisory): macierz-replay", out.getvalue())

    def test_validate_advisory_stage(self):
        """HOM-859 A2: advisory is a valid stage and its run globs must match a file."""
        good = {"oracles": {"r": {"kind": "behavioral", "stage": "advisory",
                                  "run": [".ai/platform/engine/checks/kod/check_macierz_replay.py"]}}, "types": []}
        self.assertEqual(matrix.validate(good), [])
        bad = {"oracles": {"r": {"kind": "behavioral", "stage": "advisory", "run": ["nope/*.py"]},
                           "e": {"kind": "behavioral", "stage": "advisory"}}, "types": []}
        errs = "\n".join(matrix.validate(bad))
        self.assertIn("oracle r: run globs match no file", errs)
        self.assertIn("oracle e: stage advisory needs run globs", errs)

    def test_replay_check_skips_without_ledger(self):
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d, True)  # HOM-850
        env = {**os.environ, "ZDARZENIA_PLIK": os.path.join(d, "none.jsonl")}
        r = subprocess.run([sys.executable, os.path.join(HERE, "check_macierz_replay.py")],
                           capture_output=True, text=True, env=env)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("SKIP no ledger", r.stdout)

    def test_checks_change_runs_every_static_oracle(self):
        """HOM-858 A1: a check or matrix change runs every static oracle and the check tests,
        not every module's tests and not the 10-minute macierz-replay."""
        static = {o for o, d in M["oracles"].items() if d["stage"] == "checks" and d["kind"] == "static"}
        for path in (".ai/platform/engine/checks/kod/check_links.py", ".ai/verifiability-matrix.json"):
            with self.subTest(path):
                got = oracles([path])
                self.assertTrue(static <= got, static - got)
                self.assertIn("check-tests", got)
                for heavy in ("agent-tests", "macierz-replay", "smoke-tests", "jev-tests"):
                    self.assertNotIn(heavy, got)

    def test_all_values(self):
        bad = {"oracles": {}, "types": [{"id": "a", "paths": ["*"], "all": "yes", "static": {"none": "x"},
                                         "behavioral": {"none": "x"}, "cross": ["p"]}]}
        self.assertIn("all must be true", "\n".join(matrix.validate(bad)))
        self.assertEqual([t.get("all") for t in M["types"] if t.get("all")], ["static"])

    def test_merge_guard_change_runs_its_tests_only(self):
        """HOM-858 A2: merge_guard/** runs merge-guard-tests, not all 39 agent test files."""
        for path in (".ai/platform/engine/merge-guard/kod/merge_guard/engine.py", ".ai/platform/engine/merge-guard/kod/test_merge_guard_web.py"):
            with self.subTest(path):
                got = oracles([path])
                self.assertIn("merge-guard-tests", got)
                self.assertNotIn("agent-tests", got)
        names = {os.path.basename(s) for s in scripts([".ai/platform/engine/merge-guard/kod/merge_guard/executor.py"])}
        for want in ("test_merge_guard.py", "test_merge_guard_executor.py", "test_automerge.py",
                     "test_pr_review.py"):
            self.assertIn(want, names)
        self.assertNotIn("test_handoff.py", names)

    def test_tryb_runs_the_timer_tests(self):
        """HOM-858 A2: pr-powiadomienia (pr-flow) loads merge_guard/tryb.py."""
        got = oracles([".ai/platform/engine/merge-guard/kod/merge_guard/tryb.py"])
        self.assertTrue({"merge-guard-tests", "claude-usage-tests"} <= got)
        self.assertNotIn("deploy-docs", got)

    def test_macierz_change_runs_its_tests_only(self):
        """HOM-858 A3."""
        for path in (".ai/platform/engine/pr-flow/kod/macierz", ".ai/platform/engine/tokens/kod/pojemnosc", ".ai/platform/engine/pr-flow/kod/test_macierz.py"):
            with self.subTest(path):
                got = oracles([path])
                self.assertIn("macierz-tests", got)
                self.assertNotIn("agent-tests", got)
        names = {os.path.basename(s) for s in scripts([".ai/platform/engine/pr-flow/kod/macierz"])}
        for want in ("test_macierz.py", "test_pojemnosc.py", "test_handoff.py", "test_handoff_par.py"):
            self.assertIn(want, names)

    def test_macierz_row_not_selected_by_test_files(self):
        """HOM-2039 A1: test_*.py edits run macierz-tests but ask for no replay; code changes still do."""
        def of(paths):
            types = matrix.types_for(M, paths)
            return [t["id"] for t in types], " ".join(r for _, r in matrix.review_rows(types))

        macierz, pojemnosc = ".ai/platform/engine/pr-flow/kod/macierz", ".ai/platform/engine/tokens/kod/pojemnosc"
        tests = [".ai/platform/engine/pr-flow/kod/test_macierz.py", ".ai/platform/engine/tokens/kod/test_pojemnosc.py",
                 "scripts/agent/test_macierz.py", "scripts/agent/test_pojemnosc.py"]
        for paths in [[t] for t in tests] + [tests]:
            with self.subTest(paths):
                ids, rows = of(paths)
                self.assertNotIn("macierz", ids)
                self.assertNotIn("nightly replay", rows)
                self.assertIn("macierz-tests", oracles(paths))
                self.assertNotIn("agent-tests", oracles(paths))
        for path in (macierz, pojemnosc, "scripts/agent/macierz", "scripts/agent/pojemnosc"):
            for paths in ([path], [path] + tests):
                with self.subTest(paths):
                    ids, rows = of(paths)
                    self.assertIn("macierz", ids)
                    self.assertIn("nightly replay", rows)

    def test_hub_scripts_run_every_agent_test(self):
        """HOM-858 A4: scripts used by many others keep the full suite."""
        for path in (".ai/platform/engine/handoff/kod/handoff", ".ai/platform/engine/ledger/kod/zdarzenie", ".ai/platform/engine/pr-flow/kod/linear",
                     ".ai/platform/engine/pr-flow/kod/klasy.json", ".ai/platform/engine/pr-flow/kod/etap2", ".ai/platform/engine/handoff/kod/test_handoff.py"):
            with self.subTest(path):
                self.assertIn("agent-tests", oracles([path]))

    def test_raport_runs_linear_tests(self):
        got = oracles([".ai/platform/engine/raport/kod/raport.py"])
        self.assertTrue({"raport-tests", "linear-tests"} <= got)
        self.assertNotIn("agent-tests", got)

    def test_planted_old_path_keeps_its_checks(self):  # HOM-1821
        for path, oracle in (("scripts/agent/x", "agent-tests"), ("scripts/checks/x.py", "check-tests"),
                             ("scripts/okf/x.py", "service-folder-tests")):
            with self.subTest(path):
                self.assertIn(oracle, oracles([path]))
                self.assertIn("class-c", [t["id"] for t in matrix.types_for(M, [path])])

    def test_every_agent_test_reachable(self):
        """HOM-858: each agent test runs for a change of itself, and --all runs all."""
        tests = [p.replace(os.sep, "/") for p in matrix.resolve(M["oracles"]["agent-tests"])]
        self.assertGreater(len(tests), 30)
        every = {s.replace(os.sep, "/") for _, s, _ in run_checks.select([], set(), True, M) if s}
        for t in tests:
            with self.subTest(t):
                self.assertIn(t, {s.replace(os.sep, "/") for s in scripts([t])})
                self.assertIn(t, every)

    def test_all_flag(self):
        got = {s for _, s, _ in run_checks.select([], set(), True, M) if s}
        names = {os.path.basename(s) for s in got}
        self.assertLessEqual({"test_zdarzenie.py", "test_matrix.py"}, names)

    def test_class_c_excludes_okf_cards(self):
        ids = [t["id"] for t in matrix.types_for(M, [".ai/okf/backup.md"])]
        self.assertIn("okf-card", ids)
        self.assertNotIn("class-c", ids)
        self.assertIn("class-c", [t["id"] for t in matrix.types_for(M, [".ai/orca/workflows/x.yaml"])])

    def test_knowledge_roots_are_okf_cards(self):  # HOM-869: .ai/infra|platform|domains|modules
        for p in (".ai/modules/firefly/card.md", ".ai/infra/compute/103.md",
                  ".ai/platform/engine/card.md", ".ai/domains/papers-and-money/card.md"):
            with self.subTest(p):
                ids = [t["id"] for t in matrix.types_for(M, [p])]
                self.assertIn("okf-card", ids)
                self.assertNotIn("class-c", ids)
        for p in (".ai/platform/policies/x.md", ".ai/platform/decisions/x.md"):
            with self.subTest(p):
                self.assertIn("class-c", [t["id"] for t in matrix.types_for(M, [p])])

    def test_class_c_agrees_with_klasy(self):  # HOM-917 A2: class A paths of klasy.json are not class-c
        with open(os.path.join(matrix.ROOT, ".ai/platform/engine/pr-flow/kod/klasy.json"), encoding="utf-8") as f:
            klasy = json.load(f)

        def sample(pattern):
            p = pattern.lstrip("/").replace("*", "x")
            return p + "x.md" if p.endswith("/") else p
        for cls, pattern in klasy["reguly"]:
            if cls == "A" and pattern not in klasy["C_poza"]:  # tests of the checks keep the row (HOM-1809)
                with self.subTest(pattern):
                    self.assertNotIn("class-c", [t["id"] for t in matrix.types_for(M, [sample(pattern)])])
        for pattern in klasy["C"]:
            if pattern.startswith("/.ai/"):
                with self.subTest(pattern):
                    self.assertIn("class-c", [t["id"] for t in matrix.types_for(M, [sample(pattern)])])

    def test_class_c_globs_cover_real_files(self):
        # HOM-2271: `*` -> `x` above gives a path outside the excluded roots, so a glob needs its real files
        with open(os.path.join(matrix.ROOT, ".ai/platform/engine/pr-flow/kod/klasy.json"), encoding="utf-8") as f:
            patterns = [p for p in json.load(f)["C"] if p.startswith("/.ai/") and "*" in p]
        found = [os.path.relpath(p, matrix.ROOT).replace(os.sep, "/") + ("/x.md" if os.path.isdir(p) else "")
                 for pattern in patterns for p in glob.glob(matrix.ROOT + pattern)]
        self.assertIn(".ai/infra/compute/docker/kod/manifest.json", found)
        for path in found:
            with self.subTest(path):
                self.assertIn("class-c", [t["id"] for t in matrix.types_for(M, [path])])

    def test_platform_memory_model_prompt(self):  # HOM-1013 A2: the new places like the old ones
        for sub, name in (("policies", "clean-agent"), ("decisions", "model-routing")):
            for root in (".ai/okf", ".ai/platform"):
                p = f"{root}/{sub}/{name}.md"
                with self.subTest(p):
                    self.assertIn("model-prompt", [t["id"] for t in matrix.types_for(M, [p])])
        ids = [t["id"] for t in matrix.types_for(M, [".ai/platform/policies/pr-loop.md"])]
        self.assertNotIn("model-prompt", ids)

    def test_iphone_kopia_needs_no_pve_op_smoke(self):  # HOM-1973: owner-installed on ASUS and CT 201
        def of(*paths):
            types = matrix.types_for(M, paths)
            return ({oid for oid, _, _ in matrix.oracles_for(M, types)},
                    {tid: row for tid, row in matrix.review_rows(types)})

        oids, rows = of(".ai/modules/iphone-kopia/kod/asus/install.sh")
        self.assertNotIn("deploy-smoke", oids)
        self.assertNotIn("app-stack", rows)
        self.assertIn("no smoke check and no pve-op manifest entry are required", rows["app-stack-owner-install"])
        self.assertLessEqual({"manifests", "syntax", "deploy-docs", "stack-path-tests"}, oids)
        for other in (".ai/modules/firefly/kod/x.sh", ".ai/modules/iphone-kopia-x/kod/x.sh"):
            with self.subTest(other):
                oids, rows = of(other)
                self.assertIn("deploy-smoke", oids)
                self.assertIn("app-stack", rows)
                self.assertNotIn("app-stack-owner-install", rows)
        self.assertIn("app-stack", of(".ai/modules/iphone-kopia/kod/x.sh", ".ai/modules/firefly/kod/x.sh")[1])

    def test_justified_absence_of_a_check(self):  # HOM-2017: a valid deploy-exception.yaml, and nothing else
        rows = {tid: row for tid, row in matrix.review_rows(matrix.types_for(
            M, [".ai/modules/firefly/kod/x.sh", ".ai/platform/engine/pr-flow/kod/automerge"]))
            if tid == "app-stack" or row.startswith("WF-04 proof")}
        self.assertEqual(set(rows), {"app-stack", "workflow"})
        for tid, row in rows.items():
            with self.subTest(tid):
                allowed, _, fails = row.partition("Still a FAIL:")
                self.assertIn("valid `deploy-exception.yaml`", allowed)
                self.assertIn("`smoke.none`", allowed)
                self.assertIn("always SKIPs", fails)
                self.assertRegex(fails, "no smoke check and no such record|missing smoke check without such a record")

    def test_exception_record_alone_runs_the_audit_tests(self):  # HOM-2092: the page is built from the records
        for unit in ("platform/engine/raport", "modules/x", "infra/compute/x"):
            types = {t["id"]: t for t in matrix.types_for(M, [f".ai/{unit}/deploy-exception.yaml"])}
            self.assertIn("audyt", types, unit)
            self.assertIn("audyt-tests", types["audyt"]["behavioral"])

    def test_exclude_keep(self):  # HOM-869: exclude_keep wins over exclude, paths still needed
        m = {"types": [{"id": "t", "paths": ["a/*"], "exclude": ["a/b/*"], "exclude_keep": ["a/b/k/*"]}]}
        self.assertEqual([t["id"] for t in matrix.types_for(m, ["a/b/k/x"])], ["t"])
        self.assertEqual(matrix.types_for(m, ["a/b/x"]), [])
        self.assertEqual([t["id"] for t in matrix.types_for(m, ["a/x"])], ["t"])
        m["types"][0]["paths"] = ["z/*"]
        self.assertEqual(matrix.types_for(m, ["a/b/k/x"]), [])
        bad = {"oracles": {}, "types": [{"id": "t", "paths": ["a/*"], "exclude_keep": ["a/b/*"],
                                         "static": {"none": "x"}, "behavioral": {"none": "x"}, "cross": []}]}
        self.assertIn("type t: exclude_keep without exclude", matrix.validate(bad))

    def test_workflow_type_rows(self):  # HOM-535: process changes get the WF review rows
        for path in (".ai/orca/workflows/homelab-pr.yaml", ".ai/platform/engine/pr-flow/kod/automerge",
                     ".ai/platform/engine/handoff/kod/handoff", ".ai/platform/services/smoke/kod/renowacja.py", ".ai/platform/engine/pr-flow/kod/macierz",
                     ".ai/verifiability-matrix.json", ".claude/hooks/macierz-akcji.py"):
            with self.subTest(path):
                self.assertIn("workflow", [t["id"] for t in matrix.types_for(M, [path])])
        for path in (".ai/platform/engine/ledger/kod/zdarzenie", ".ai/platform/standards/clean-workflow/card.md", ".ai/okf/verifiability.md"):
            with self.subTest(path):
                self.assertNotIn("workflow", [t["id"] for t in matrix.types_for(M, [path])])
        rows = [r for tid, r in matrix.review_rows(matrix.types_for(M, [".ai/platform/engine/pr-flow/kod/automerge"]))
                if tid == "workflow"]
        for want in ("WF-03", "WF-04", "WF-07", "WF-08", "HOM-527"):
            self.assertEqual(sum(want in r for r in rows), 1, want)

    def test_review_rows_deduplicated(self):
        types = matrix.types_for(M, ["x/a.md", "README.md"])
        rows = matrix.review_rows(types)
        self.assertEqual(len(rows), len({r for _, r in rows}))
        self.assertEqual(rows[0][0], "docs")  # `any` has no row: S2 runs the checks (HOM-743)


class TestModuleSelection(unittest.TestCase):
    """HOM-1115: tests chosen by the touched stack (deploy/<x>/) and module (agent.yaml write_paths)."""

    def test_stack_change_runs_its_tests_not_other_stacks(self):
        # HOM-1115 A1: zakładając zmianę tylko w deploy/<x>/, wtedy testy <x> i wspólne, nie innych stosów
        for stack, want in (("beets", "test_enrich.py"), ("beets", "essentia/test_find_cutoff.py"),
                            ("nightly-backup", "test_nightly_backup.py"), ("docker", "test_docker.py")):
            with self.subTest(stack):
                got = scripts([S(stack, "zzz.py")])
                self.assertIn(S(stack, want), got)
                self.assertIn("check_syntax.py", {os.path.basename(s) for s in got})  # shared (type any)
                self.assertFalse({s for s in got if s.startswith(S("poczta"))})
        self.assertTrue(os.path.isdir(os.path.join(matrix.ROOT, S("poczta"))))  # else the check above is empty
        got = scripts([S("firefly", "app.py")])
        self.assertIn(S("firefly", "test_cron.py"), got)
        self.assertFalse({s for s in got if s.startswith((S("poczta"), S("beets")))})

    def test_module_change_runs_tests_of_its_other_write_paths(self):
        # HOM-1115 A2: zmiana deploy/firefly/ uruchamia też .ai/modules/firefly/kod/finanse/test_*.py (write_paths modułu)
        got = scripts([S("firefly", "app.py")])
        self.assertIn(".ai/modules/firefly/kod/finanse/test_finanse.py", got)
        self.assertIn(S("nightly-backup", "test_nightly_backup.py"),
                      scripts([S("vzdump-check", "x.sh")]))  # platform service nightly-backup
        self.assertIn(S("firefly", "test_cron.py"), scripts([".ai/modules/firefly/kod/finanse/x.py"]))

    def test_unassigned_change_runs_everything(self):
        # HOM-1115 A3: plik bez przypisania -> wszystko; *.md nie; scripts/checks/** bez zmian (HOM-858)
        every = {o for o, _, _ in run_checks.select([], set(), True, M)}
        for path in (".gitignore", ".github/workflows/x.yml", "scripts/tokeny/x.py"):
            with self.subTest(path):
                got = oracles([path])
                self.assertTrue(every <= got, every - got)
                self.assertIn(S("beets", "test_enrich.py"), scripts([path]))
        for path in ("x/a.md", "README.md", "deploy/zzz/x.txt", ".ai/platform/engine/checks/kod/check_links.py"):
            with self.subTest(path):
                self.assertNotIn("agent-tests", oracles([path]))
        self.assertIn(S("beets", "test_enrich.py"),
                      {s for _, s, _ in run_checks.select([], set(), True, M) if s})  # --all too

    def test_codeowners_is_owned_not_full_matrix(self):
        # HOM-1292 A1: CODEOWNERS (generated from klasy.json) + deploy/<x>/ -> no `nieprzypisany`, no full matrix
        changed = [".github/CODEOWNERS", S("firefly", "app.py")]
        types = {t["id"] for t in matrix.expand(M, changed)["types"]}
        self.assertNotIn("nieprzypisany ← .github/CODEOWNERS", types)
        got = scripts(changed)
        self.assertIn("test_automerge.py", {os.path.basename(s) for s in got})  # keeps CODEOWNERS equal to klasy.json
        self.assertTrue(os.path.isfile(os.path.join(matrix.ROOT, S("beets", "test_enrich.py"))))
        self.assertNotIn(S("beets", "test_enrich.py"), got)

    def test_log_names_module_and_path(self):
        # HOM-1115 A4: powód w logu, np. `modul: firefly ← deploy/firefly/app.py`
        app, op = S("firefly", "app.py"), S("codex", "x.py")  # codex: class C, no module owns it
        reasons = {r for _, s, r in run_checks.select([app], set(), m=M)
                   if s == ".ai/modules/firefly/kod/finanse/test_finanse.py"}
        self.assertTrue(any("modul: firefly ← " + app in r for r in reasons), reasons)
        reasons = {r for _, s, r in run_checks.select([op], set(), m=M)
                   if s == S("codex", "test_ssh_straznik.py")}
        self.assertTrue(any("stos: codex ← " + op in r for r in reasons), reasons)

    def test_code_folders_have_an_owner(self):
        # HOM-2235 A1, A2: K3 needs an agent for each folder; jev.py, gate.py and class C checks get none
        modules = matrix._modules()

        def owners(path):
            return [n for n, wp in modules.items() if any(matrix._owns(w, path) for w in wp)]

        folders = ("triage", "okf", "ledger", "higiena", "raport", "triaz",
                   "gniazdo-101", "gniazdo-109", "gniazdo-110")
        for path in [S(x, "x.py") for x in folders] + [
                S("merge-guard", "merge_guard/x.py"), S("merge-guard", "test_merge_guard_web.py"),
                S("jev", "measure.py"), S("jev", "results/x.jsonl")]:
            with self.subTest(path):
                self.assertTrue(owners(path))
        for path in (S("jev", "jev.py"), S("jev", "gate.py"), S("checks", "matrix.py")):
            with self.subTest(path):
                self.assertEqual(owners(path), [])
        # the owner's consent covers merge class A and B only
        loader = importlib.machinery.SourceFileLoader("automerge", os.path.join(matrix.ROOT, S("pr-flow", "automerge")))
        automerge = importlib.util.module_from_spec(importlib.util.spec_from_loader("automerge", loader))
        loader.exec_module(automerge)
        files = subprocess.run(["git", "ls-files", "--", *(S(x, "") for x in (*folders, "merge-guard", "jev"))],
                               cwd=matrix.ROOT, capture_output=True, text=True, check=True).stdout.splitlines()
        self.assertTrue(files)
        self.assertEqual([p for p in files if owners(p) and automerge.classify(p) not in ("A", "B")], [])

    def test_stack_move_runs_the_stack_path_tests(self):
        # HOM-1328 A2: zakładając PR, który przenosi stos (deploy/<x>/ -> .ai/modules/<x>/kod/),
        # wtedy selektywne CI uruchamia test_matrix i test_smoke (mają ścieżki stosów), nie cały check-tests
        want = {os.path.relpath(os.path.abspath(__file__), matrix.ROOT).replace(os.sep, "/"),
                ".ai/platform/services/smoke/kod/test_smoke.py"}
        for changed, removed in ((["deploy/zz/x.py"], ()), ([".ai/modules/zz/kod/x.py"], ()),
                                 (["deploy/zz/x.py", ".ai/modules/zz/kod/x.py"], ["deploy/zz/x.py"])):
            with self.subTest(changed):
                self.assertTrue(want <= scripts(changed, removed), changed)
                self.assertNotIn("check-tests", oracles(changed, removed))

    def test_agent_yaml_change_runs_this_test(self):
        # HOM-2224 A1: test_matrix.py reads the write_paths of these files; `zz` is no real module
        me = os.path.relpath(os.path.abspath(__file__), matrix.ROOT).replace(os.sep, "/")
        for pattern in matrix.AGENTS:
            with self.subTest(pattern):
                self.assertIn(me, scripts([pattern.replace("*", "zz")]))

    def test_klasy_change_runs_this_test(self):
        # HOM-2271 A2: test_class_c_agrees_with_klasy reads klasy.json
        me = os.path.relpath(os.path.abspath(__file__), matrix.ROOT).replace(os.sep, "/")
        self.assertIn(me, scripts([".ai/platform/engine/pr-flow/kod/klasy.json"]))

    def test_agent_yaml_change_runs_no_module_tests(self):
        # HOM-2224 A2: not every module's tests, not the whole check or agent suite
        for pattern in matrix.AGENTS:
            with self.subTest(pattern):
                path = pattern.replace("*", "zz")
                self.assertFalse({"check-tests", "agent-tests"} & oracles([path]))
                self.assertFalse({s for s in scripts([path]) if s.startswith((S("beets"), S("poczta"), S("firefly")))})

    def test_script_listed_once(self):
        # a stack or module oracle drops scripts a matrix oracle already runs (pve-op-tests)
        got = [s for _, s, _ in run_checks.select([S("pve-op", "x.py")], set(), m=M) if s]
        self.assertEqual(got.count(S("pve-op", "test_pve_op.py")), 1)
        units = [(o, s) for o, s, _ in run_checks.select([], set(), True, M) if s]
        hand = {s for o, s in units if o in M["oracles"]}
        extra = [s for o, s in units if o not in M["oracles"]]
        self.assertTrue(extra)
        self.assertFalse(hand & set(extra))
        self.assertEqual(len(extra), len(set(extra)))

    def test_expand_does_not_change_the_matrix(self):
        before = json.dumps(M, sort_keys=True)
        matrix.expand(M, ["deploy/firefly/app.py", ".gitignore"])
        self.assertEqual(json.dumps(M, sort_keys=True), before)

    def test_doc_in_write_paths_runs_module_tests(self):
        # HOM-1115, coordinator 12-06: a card in a module's write_paths can encode behaviour
        types = {t["id"] for t in matrix.expand(M, [".ai/okf/media.md"])["types"]}
        self.assertTrue(any(t.startswith("modul: ") and t.endswith("← .ai/okf/media.md")
                            for t in types), types)

    def _loose_test(self):
        """A test no oracle owns (HOM-1753: the repo has none left). In memory only: checks run in
        parallel, so a file in the repo would show up in the other tests' matrix."""
        loose, real = "nieprzypisany/test_luzem.py", matrix.resolve

        def resolve(oracle):
            return real(oracle) + ([loose] if {"**/test_*.py", loose} & set(oracle.get("run") or ()) else [])
        patcher = mock.patch.object(matrix, "resolve", resolve)
        patcher.start()
        self.addCleanup(patcher.stop)
        return loose

    def test_unmapped_tests_run_on_every_pr(self):
        # HOM-1115, coordinator 12-06: a test no oracle owns runs on every PR, also with --all
        loose = self._loose_test()
        for changed, run_all in ((["x/a.md"], False), (["deploy/firefly/app.py"], False), ([], True)):
            with self.subTest(changed):
                got = {s for _, s, _ in run_checks.select(changed, set(), run_all, M) if s}
                self.assertIn(loose, got)
        every = {p for o in matrix.expand(M)["oracles"].values() if o.get("stage") == "checks"
                 for p in matrix.resolve(o)}
        tests = {os.path.relpath(p, matrix.ROOT) for p in
                 glob.glob(os.path.join(matrix.ROOT, "**", "test_*.py"), recursive=True)}
        self.assertFalse(tests - every)

    def test_validate_lists_unmapped_tests(self):
        loose = self._loose_test()
        out = io.StringIO()
        with mock.patch("sys.stdout", out):
            self.assertEqual(matrix.main(["--validate"]), 0)
        self.assertIn("unmapped tests", out.getvalue())
        self.assertIn(loose, out.getvalue())


class TestSyntax(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.TemporaryDirectory()

    def tearDown(self):
        self.d.cleanup()

    def put(self, name, text):
        p = os.path.join(self.d.name, name)
        with open(p, "w") as f:
            f.write(text)
        return p

    def test_kinds_and_errors(self):
        self.assertIsNone(check_syntax.check(self.put("a.py", "x = 1\n")))
        self.assertIn("line 1", check_syntax.check(self.put("b.py", "def (:\n")))
        self.assertIsNotNone(check_syntax.check(self.put("tool", "#!/usr/bin/env python3\nif\n")))
        self.assertIsNotNone(check_syntax.check(self.put("c.sh", "if then fi\n")))
        self.assertIsNone(check_syntax.check(self.put("d.sh", "echo ok\n")))
        self.assertIsNotNone(check_syntax.check(self.put("run", "#!/bin/bash\nfi\n")))
        self.assertIsNotNone(check_syntax.check(self.put("e.json", "{,}")))
        err = check_syntax.check(self.put("f.yaml", "a:\n\tb: 1\n"))
        self.assertIsNotNone(err)  # PyYAML error with PyYAML, tab lint without it
        if check_syntax.yaml is None:
            self.assertIn("tab", err)
        self.assertIsNone(check_syntax.check(self.put("h.yaml", "a:\n  b: 1\n")))
        self.assertIsNone(check_syntax.check(self.put("i.yaml", "p: !include_dir_named x\nq: !!python/name:m.f\n")))
        self.assertIsNone(check_syntax.check(self.put("g.txt", "def (:")))

    def test_yaml_lint_without_pyyaml(self):
        with mock.patch.object(check_syntax, "yaml", None):
            self.assertIn("tab", check_syntax.check(self.put("f.yaml", "a:\n\tb: 1\n")))

    def test_cli_exit(self):
        bad = self.put("b.py", "def (:\n")
        out = subprocess.run([sys.executable, os.path.join(HERE, "check_syntax.py"), bad],
                             capture_output=True, text=True)
        self.assertEqual(out.returncode, 1)
        self.assertIn("FAIL", out.stdout)


class TestShown(unittest.TestCase):
    """HOM-779: a passing check prints its warnings and last line, a failing one everything."""

    TEXT = "start\nWARN a\nnoise\n\nOK all\n"

    def test_pass_is_short(self):
        self.assertEqual(run_checks.shown(self.TEXT, 0), ["WARN a", "OK all"])
        self.assertEqual(run_checks.shown("", 0), [])

    def test_warnings_are_capped(self):
        text = "\n".join(["WARN %d" % i for i in range(30)] + ["x" * 1000])
        out = run_checks.shown(text, 0)
        self.assertEqual((len(out), len(out[-1])), (11, 300))

    def test_failure_is_complete(self):
        self.assertEqual(run_checks.shown(self.TEXT, 1), ["start", "WARN a", "noise", "", "OK all"])

    def captured(self, argv, env):
        """True when main() prints only the short form of a passing check's output. HOM-862: the
        output is always captured (scripts run in a pool), --verbose and CI print all of it."""
        done = (0, "start\nnoise\nOK\n", False)  # HOM-887: run_script keeps a Popen, mock it whole
        with mock.patch.dict(os.environ, env), \
             mock.patch.object(sys, "argv", ["run_checks.py", "--no-events", "--no-cache", *argv]), \
             mock.patch.object(run_checks, "changed_files", return_value=(["README.md"], set())), \
             mock.patch.object(run_checks, "select", return_value=[("links", ".ai/platform/engine/checks/kod/x.py", "t")]), \
             mock.patch.object(run_checks, "run_script", return_value=done), \
             mock.patch("builtins.print") as out:
            self.assertEqual(run_checks.main(), 0)
        text = "\n".join(str(a) for c in out.call_args_list for a in c.args)
        self.assertIn("OK", text)
        return "start" not in text

    def test_ci_and_verbose_print_everything(self):
        self.assertTrue(self.captured([], {"CI": ""}))
        self.assertFalse(self.captured([], {"CI": "true"}))
        self.assertFalse(self.captured(["--verbose"], {"CI": ""}))


class TestLedger(unittest.TestCase):
    def test_events_pass_first_then_fail(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "z.jsonl")
            with mock.patch.dict(os.environ, {"ZDARZENIA_PLIK": path, "CLAUDE_CODE_SESSION_ID": "s1"}):
                # the module reads ZDARZENIA_PLIK at import, so record() loads it fresh
                run_checks.record([("links", "static", "check_links.py", False, "exit 1"),
                                   ("agent-tests", "behavioral", "test_a.py", True, ""),
                                   ("agent-tests", "behavioral", "test_b.py", False, "exit 1"),
                                   ("syntax", "static", "check_syntax.py", True, "")], "main", "HOM-394")
            with open(path) as f:
                ev = [json.loads(x) for x in f]
        self.assertEqual([(e["type"], e["data"]["oracle"]) for e in ev],
                         [("CHECK_PASSED", "syntax"), ("CHECK_FAILED", "links"), ("CHECK_FAILED", "agent-tests")])
        self.assertEqual(ev[2]["data"]["failed"], ["test_b.py"])
        self.assertEqual({e["issue"] for e in ev}, {"HOM-394"})
        self.assertEqual(ev[0]["session"], "s1")
        self.assertEqual(ev[0]["source"], "run_checks")

    def test_ledger_error_only_warns(self):
        with mock.patch.object(run_checks, "ZDARZENIE", "/nonexistent/zdarzenie"), \
                mock.patch("sys.stderr") as err:
            run_checks.record([("x", "static", "a", True, "")], "main", "HOM-1")
        self.assertTrue(err.write.called)

    def test_issue_from_branch(self):
        with mock.patch.object(run_checks, "git", side_effect=lambda *a: "pawel/hom-394-macierz\n"):
            self.assertEqual(run_checks.issue_of("main"), "HOM-394")
        with mock.patch.object(run_checks, "git",
                               side_effect=lambda *a: "main\n" if a[0] == "rev-parse" else "x\n\nCloses HOM-12\n"):
            self.assertEqual(run_checks.issue_of("main"), "HOM-12")


if __name__ == "__main__":
    unittest.main()
