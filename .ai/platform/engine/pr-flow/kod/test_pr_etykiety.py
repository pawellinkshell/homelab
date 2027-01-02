#!/usr/bin/env python3
"""Tests for .ai/platform/engine/pr-flow/kod/pr-etykiety (HOM-462): pure functions, no GitHub or Linear."""
import importlib.machinery
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
_loader = importlib.machinery.SourceFileLoader("pr_etykiety", str(HERE / "pr-etykiety"))
_spec = importlib.util.spec_from_loader("pr_etykiety", _loader)
pe = importlib.util.module_from_spec(_spec)
_loader.exec_module(pe)

SHA = "a" * 40


def f(name, status="modified", **kw):
    return {"filename": name, "status": status, **kw}


def manifest(*srcs, **build):
    return json.dumps({"files": [{"src": x, "mode": "0644", **build} for x in srcs]})


def marker(sha, verdict):
    return "**Recenzja**\n<!-- orca-pr-review run=r1 sha=%s verdict=%s -->" % (sha, verdict)


class Klasa(unittest.TestCase):
    def test_docs_and_scripts_are_a(self):
        self.assertEqual(pe.klasa([f(".ai/okf/x.md"), f(".ai/platform/engine/okf/kod/claims.py"), f(".ai/okf/media.md")]), "A")

    def test_stack_file_is_b(self):
        self.assertEqual(pe.klasa([f("deploy/homepage/config/services.yaml"), f(".ai/okf/x.md")]), "B")

    def test_compose_is_b_tailscale_goes_to_owner(self):  # HOM-584
        self.assertEqual(pe.klasa([f("deploy/immich/docker-compose.yml")]), "B")
        self.assertEqual(pe.klasa([f("deploy/immich/ts-config/serve.json")]), "C")

    def test_class_c_and_unclassified(self):
        self.assertEqual(pe.klasa([f("CLAUDE.md")]), "C")
        self.assertEqual(pe.klasa([f(".ai/platform/engine/pr-flow/kod/automerge")]), "C")
        self.assertEqual(pe.klasa([f("deploy/unknown-thing/x.conf")]), "C")

    def test_removal_and_rename_go_to_the_owner(self):
        self.assertEqual(pe.klasa([f("scripts/x.py", "removed")]), "C")
        self.assertEqual(pe.klasa([f(".ai/okf/old.md", "removed")]), "C")
        self.assertEqual(pe.klasa([f("scripts/y.py", "renamed", previous_filename="scripts/x.py")]), "C")

    def test_pure_stack_move_keeps_class(self):  # HOM-1271 A1
        old, new = "deploy/filebrowser/docker-compose.yml", ".ai/modules/filebrowser/kod/docker-compose.yml"
        self.assertEqual(pe.klasa([f(new, "renamed", previous_filename=old, changes=0)]), "B")
        self.assertEqual(pe.klasa([f(".ai/modules/filebrowser/kod/x.md", "renamed",
                                     previous_filename="deploy/filebrowser/x.md", changes=0)]), "B")

    def test_move_with_edit_removal_or_other_target_stay_c(self):  # HOM-1271 A2
        old, new = "deploy/filebrowser/docker-compose.yml", ".ai/modules/filebrowser/kod/docker-compose.yml"
        self.assertEqual(pe.klasa([f(new, "renamed", previous_filename=old, changes=2)]), "C")
        self.assertEqual(pe.klasa([f(old, "removed")]), "C")
        self.assertEqual(pe.klasa([f(".ai/modules/filebrowser/kod/x.yml", "renamed",
                                     previous_filename="deploy/other/x.yml", changes=0)]), "C")
        self.assertEqual(pe.klasa([f(".ai/modules/immich/kod/ts-config/serve.json", "renamed",
                                     previous_filename="deploy/immich/ts-config/serve.json", changes=0)]), "C")
        self.assertEqual(pe.klasa([f(".ai/modules/pve-op/kod/x", "renamed",
                                     previous_filename="deploy/pve-op/x", changes=0)]), "C")

    def test_empty_pr(self):
        self.assertEqual(pe.klasa([]), "C")


class RodzajRecenzja(unittest.TestCase):
    def test_rodzaj_priority(self):
        self.assertEqual(pe.rodzaj(["agent", "Improvement", "Bug"]), "bug")
        self.assertEqual(pe.rodzaj(["Obszar/dokumentacja"]), "docs")
        self.assertIsNone(pe.rodzaj(["agent"]))

    def test_recenzja_only_for_head(self):
        self.assertEqual(pe.recenzja([marker("b" * 40, "pass")], SHA), None)
        self.assertEqual(pe.recenzja([marker(SHA, "fail"), marker(SHA, "pass")], SHA), "pass")
        self.assertEqual(pe.recenzja([marker(SHA, "pass"), marker(SHA, "fail")], SHA), "fail")
        self.assertEqual(pe.recenzja(["no marker"], SHA), None)


class Plan(unittest.TestCase):
    def pr(self, state="OPEN", labels=()):
        return {"headRefOid": SHA, "state": state, "labels": [{"name": n} for n in labels]}

    def test_open_pr(self):
        want = pe.desired(self.pr(), [f(".ai/platform/engine/okf/kod/claims.py")], [marker(SHA, "pass")],
                          ["Feature", "czeka-na-właściciela"])
        self.assertEqual(want, {"klasa": {"klasa:A"},
                                "recenzja": {"recenzja:pass"}, "rodzaj": {"rodzaj:feature"},
                                "czeka": {"czeka-na-właściciela"}})

    def test_linear_unknown_leaves_groups(self):
        want = pe.desired(self.pr(), [f(".ai/okf/x.md")], [], None)
        self.assertNotIn("rodzaj", want)
        self.assertNotIn("czeka", want)
        add, remove = pe.plan({"rodzaj:bug", "czeka-na-właściciela", "recenzja:pass", "renovate"}, want)
        self.assertEqual(add, ["klasa:A"])
        self.assertEqual(remove, ["recenzja:pass"])  # new push without review

    def test_deploy_labels(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / "deploy/homepage").mkdir(parents=True)
            (root / "deploy/homepage/manifest.json").write_text(manifest("config/services.yaml"))
            files = [f("deploy/homepage/config/services.yaml")]
            merged = pe.desired(self.pr("MERGED"), files, [], [], root=root)
            self.assertEqual(merged["wdrozenie"], {"do-wdrożenia"})
            done = pe.desired(self.pr("MERGED"), files, [], [], wdrozone=True, root=root)
            self.assertEqual(done["wdrozenie"], {"wdrożone"})
            sticky = pe.desired(self.pr("MERGED", ["wdrożone"]), files, [], [], root=root)
            self.assertEqual(sticky["wdrozenie"], {"wdrożone"})
            rolled = pe.desired(self.pr("MERGED", ["wycofane", "do-wdrożenia"]), files, [], [], root=root)
            self.assertEqual(rolled["wdrozenie"], {"wycofane"})  # HOM-582: stays until redeployed
            self.assertEqual(pe.plan({"wycofane", "do-wdrożenia"}, {"wdrozenie": rolled["wdrozenie"]}), ([], ["do-wdrożenia"]))
            again = pe.desired(self.pr("MERGED", ["wycofane"]), files, [], [], wdrozone=True, root=root)
            self.assertEqual(pe.plan({"wycofane"}, {"wdrozenie": again["wdrozenie"]}), (["wdrożone"], ["wycofane"]))
            self.assertNotIn("wdrozenie", pe.desired(self.pr(), files, [], [], root=root))
            self.assertNotIn("wdrozenie", pe.desired(self.pr("MERGED"), [f(".ai/okf/a.md")], [], [], root=root))

    def test_drift_marks_deployed(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            for x, src in (("homepage", "a.yaml"), ("wiedza", "b.conf")):
                (root / "deploy" / x).mkdir(parents=True)
                (root / "deploy" / x / "manifest.json").write_text(manifest(src))
            files = [f("deploy/homepage/a.yaml"), f("deploy/wiedza/b.conf")]
            ok = {"components": [{"name": "homepage", "state": "ok"}, {"name": "wiedza", "state": "ok"}]}
            behind = {"components": [{"name": "homepage", "state": "ok"}, {"name": "wiedza", "state": "drift"}]}
            pr = self.pr("MERGED")
            self.assertEqual(pe.desired(pr, files, [], [], root=root, drift=ok)["wdrozenie"], {"wdrożone"})
            self.assertEqual(pe.desired(pr, files, [], [], root=root, drift=behind)["wdrozenie"], {"do-wdrożenia"})

    def test_plan_swaps_within_group_only(self):
        add, remove = pe.plan({"klasa:C", "rodzaj:bug", "do-wdrożenia", "bug"},
                              {"klasa": {"klasa:A"}, "wdrozenie": {"wdrożone"}})
        self.assertEqual(add, ["klasa:A", "wdrożone"])
        self.assertEqual(remove, ["do-wdrożenia", "klasa:C"])

    def test_the_dead_area_labels_are_neither_set_nor_touched(self):  # HOM-816
        want = pe.desired(self.pr(), [f(".ai/platform/engine/okf/kod/claims.py"), f("deploy/homepage/a.yaml")], [], [])
        self.assertNotIn("obszar", want)
        add, remove = pe.plan({"obszar:media"}, want)
        self.assertFalse([x for x in add + remove if x.startswith("obszar:")])



class OrcaMarkerTest(unittest.TestCase):
    """HOM-659: the Orca review comment counts; a second review (-b) and, HOM-1636, the old engine's
    marker do not."""

    def test_orca_marker(self):
        sha = "c" * 40
        orca = "**Recenzja Orca**\n<!-- orca-pr-review run=0123456789ab sha=%s verdict=pass -->" % sha
        self.assertEqual(pe.recenzja([marker(sha, "fail"), orca], sha), "pass")
        second = "<!-- orca-pr-review-b run=0123456789ab sha=%s verdict=fail -->" % sha
        self.assertEqual(pe.recenzja([orca, second], sha), "pass")
        legacy = "<!-- %s-pr-review run=0123456789ab sha=%s verdict=pass -->" % ("ce" + "zar", sha)
        self.assertIsNone(pe.recenzja([legacy], sha))

class StackPaths(unittest.TestCase):  # HOM-1155: stack paths come from .ai/platform/services/smoke/kod/stosy.py
    def test_a1_parity_for_every_manifest_file_of_this_repo(self):
        root = HERE.parents[4]
        seen = 0
        stosy = pe._load("stosy_mod", root / ".ai/platform/services/smoke/kod/stosy.py")
        for name in stosy.stosy(root):
            m = root / stosy.manifest(name, root=root)
            for entry in json.loads(m.read_text(encoding="utf-8")).get("files", []):
                path = "%s/%s" % (stosy.katalog(name, root=root), entry["src"])
                self.assertEqual(pe.deploy_dirs([f(path)]), {name}, path)
                seen += 1
            self.assertEqual(pe.deploy_dirs([f("%s/README.md" % stosy.katalog(name, root=root))]), set(), m)
        self.assertTrue(seen)

    def test_a2_moved_stack_needs_deploy(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / ".ai/modules/foo/kod").mkdir(parents=True)
            (root / ".ai/modules/foo/kod/manifest.json").write_text(manifest("docker-compose.yml"))
            files = [f(".ai/modules/foo/kod/docker-compose.yml")]
            self.assertEqual(pe.deploy_dirs(files, root), {"foo"})
            pr = {"state": "MERGED", "headRefOid": SHA, "labels": []}
            self.assertEqual(pe.desired(pr, files, [], [], root=root)["wdrozenie"], {"do-wdrożenia"})
            self.assertEqual(pe.deploy_dirs([f(".ai/modules/foo/card.md")], root), set())

    def test_a4_the_call_of_the_workflow_labels_a_merged_stack_change(self):
        # .github/workflows/pr-etykiety.yml: full checkout of main, `pr-etykiety N --bez-linear`; gh is faked
        pr = {"number": 7, "state": "MERGED", "headRefOid": SHA, "body": "", "labels": []}
        with tempfile.TemporaryDirectory() as d:
            gh = Path(d) / "gh"
            gh.write_text("#!%s\nimport json, sys\na = ' '.join(sys.argv[1:])\n"
                          "if a.startswith('pr view'):\n    print(%r)\n"
                          "elif '/files' in a:\n    print(%r)\n"
                          "elif a.endswith('pulls/7'):\n    print(%r)\n"
                          % (sys.executable, json.dumps(pr), json.dumps(f("deploy/homepage/config/services.yaml")),
                             json.dumps({"base": {"sha": "b" * 40}})))
            gh.chmod(0o755)
            r = subprocess.run([sys.executable, str(HERE / "pr-etykiety"), "7", "--bez-linear", "--dry-run"],
                               capture_output=True, text=True, timeout=60,
                               env={**os.environ, "PR_ETYKIETY_GH": str(gh)})
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(r.stdout.strip(), "#7 +do-wdrożenia +klasa:B (dry-run)")

    def test_klasa_loads_from_a_tree_without_scripts_smoke(self):
        # pr-review form_check extracts only these dirs of origin/main and loads pr-etykiety there
        with tempfile.TemporaryDirectory() as d:
            for sub in (".ai/platform/engine/checks/kod", ".ai/platform/engine/pr-flow/kod",
                        ".ai/platform/engine/orca/kod", ".ai/platform/engine/ledger/kod"):
                if (HERE.parents[4] / sub).is_dir():
                    shutil.copytree(HERE.parents[4] / sub, Path(d) / sub,
                                    ignore=shutil.ignore_patterns("__pycache__"))
            code = ("import importlib.machinery as m, importlib.util as u, sys;"
                    "l = m.SourceFileLoader('pe', sys.argv[1]); mod = u.module_from_spec(u.spec_from_loader('pe', l));"
                    "l.exec_module(mod); print(mod.klasa([{'filename': '.ai/okf/x.md'}]))")
            r = subprocess.run([sys.executable, "-c", code, str(Path(d) / ".ai/platform/engine/pr-flow/kod/pr-etykiety")],
                               capture_output=True, text=True, timeout=60)
            self.assertEqual((r.returncode, r.stdout.strip()), (0, "A"), r.stderr)


class UndeployedFiles(unittest.TestCase):  # HOM-1347
    def stack(self, d, name, text):
        path = Path(d) / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        return Path(d)

    def pr(self, *labels):
        return {"state": "MERGED", "headRefOid": SHA, "labels": [{"name": x} for x in labels]}

    def test_no_deployed_file_drops_the_waiting_label(self):  # A2
        with tempfile.TemporaryDirectory() as d:
            root = self.stack(d, "deploy/foo/manifest.json", manifest("app.py"))
            files = [f("deploy/foo/README.md"), f("deploy/foo/test_app.py")]
            self.assertEqual(pe.desired(self.pr(), files, [], [], root=root).get("wdrozenie", set()), set())
            want = pe.desired(self.pr("do-wdrożenia"), files, [], [], root=root)
            self.assertEqual(pe.plan({"do-wdrożenia"}, {"wdrozenie": want.get("wdrozenie", {"do-wdrożenia"})}),
                             ([], ["do-wdrożenia"]))

    def test_old_path_of_a_moved_stack_is_still_a_deployed_file(self):  # A1
        with tempfile.TemporaryDirectory() as d:
            root = self.stack(d, ".ai/modules/foo/kod/manifest.json", manifest("docker-compose.yml"))
            self.assertEqual(pe.deploy_dirs([f("deploy/foo/docker-compose.yml")], root), {"foo"})

    def test_wiring_file_is_deployed_by_drift(self):  # HOM-2146: installed without a manifest entry, drift compares it
        ok = {"components": [{"name": "foo", "state": "ok"}]}
        with tempfile.TemporaryDirectory() as d:
            root = self.stack(d, ".ai/modules/foo/kod/manifest.json", manifest("docker-compose.yml"))
            files = [f(".ai/domains/_spiecie/foo/config/services.yaml")]
            self.assertEqual(pe.deploy_dirs(files, root), {"foo"})
            got = pe.desired(self.pr("do-wdrożenia"), files, [], [], root=root, drift=ok)
            self.assertEqual(got["wdrozenie"], {"wdrożone"})

    def test_dockerfile_without_a_rebuild_is_not_deployed_by_drift(self):  # A3
        ok = {"components": [{"name": "foo", "state": "ok"}]}
        files = [f("deploy/foo/Dockerfile")]
        for text, want in ((manifest("Dockerfile"), "do-wdrożenia"), (manifest("app.py"), "do-wdrożenia"),
                           (manifest("Dockerfile", build=["foo"]), "do-wdrożenia")):
            with tempfile.TemporaryDirectory() as d:
                root = self.stack(d, "deploy/foo/manifest.json", text)
                got = pe.desired(self.pr("do-wdrożenia"), files, [], [], root=root, drift=ok)
                self.assertEqual(got["wdrozenie"], {want}, text)

    def test_build_input_is_not_deployed_by_drift(self):  # A3: a failed build leaves the files installed
        ok = {"components": [{"name": "foo", "state": "ok"}]}
        with tempfile.TemporaryDirectory() as d:
            root = self.stack(d, "deploy/foo/manifest.json", manifest("app.py", build=["foo"]))
            got = pe.desired(self.pr("do-wdrożenia"), [f("deploy/foo/app.py")], [], [], root=root, drift=ok)
            self.assertEqual(got["wdrozenie"], {"do-wdrożenia"})

    def test_hand_deployed_file_outside_the_manifest_keeps_the_label(self):  # A2
        ok = {"components": [{"name": "foo", "state": "ok"}]}
        with tempfile.TemporaryDirectory() as d:
            root = self.stack(d, "deploy/foo/manifest.json", manifest("app.py"))
            for files in (["data/config.yaml"], ["data/config.yaml", "app.py"]):
                got = pe.desired(self.pr("do-wdrożenia"), [f("deploy/foo/" + x) for x in files], [], [],
                                 root=root, drift=ok)
                self.assertEqual(got["wdrozenie"], {"do-wdrożenia"}, files)

    def test_stack_without_a_manifest_keeps_the_label(self):  # A2: installed by hand, drift proves nothing
        ok = {"components": [{"name": "foo", "state": "ok"}]}
        with tempfile.TemporaryDirectory() as d:
            root = self.stack(d, "deploy/foo/manifest.json", manifest("app.py"))
            self.stack(d, "deploy/bar/tool", "")  # HOM-1379: the dir exists; a gone one installs nothing
            for paths in (["deploy/bar/tool"],["deploy/foo/app.py", "deploy/bar/tool"]):
                got = pe.desired(self.pr("do-wdrożenia"), [f(x) for x in paths], [], [], root=root, drift=ok)
                self.assertEqual(got.get("wdrozenie", {"do-wdrożenia"}), {"do-wdrożenia"}, paths)

    def test_reconcile_marks_a_manual_deploy_without_arguments(self):  # A1
        pr = {"number": 7, "state": "MERGED", "headRefOid": SHA, "body": "",
              "labels": [{"name": "do-wdrożenia"}, {"name": "recenzja:pass"}]}
        stack, src = next((m.parent.parent.name, json.loads(m.read_text(encoding="utf-8"))["files"][0]["src"])
                          for m in sorted((HERE.parents[4] / ".ai/modules").glob("homepage/kod/manifest.json")))
        with tempfile.TemporaryDirectory() as d:
            log = Path(d) / "calls"
            gh = Path(d) / "gh"
            gh.write_text("#!%s\nimport json, sys\na = ' '.join(sys.argv[1:])\n"
                          "open(%r, 'a').write(a + '\\n')\n"
                          "if a.startswith('pr list'):\n    print(%r)\n"
                          "elif a.startswith('pr view'):\n    print(%r)\n"
                          "elif a.startswith('label list'):\n    print(%r)\n"
                          "elif '/files' in a:\n    print(%r)\n"
                          "elif a.endswith('pulls/7'):\n    print(%r)\n"
                          % (sys.executable, str(log), json.dumps([{"number": 7}]), json.dumps(pr),
                             json.dumps([{"name": "wdrożone"}]),
                             json.dumps(f(".ai/modules/%s/kod/%s" % (stack, src))), json.dumps({"base": {"sha": "b" * 40}})))
            gh.chmod(0o755)
            ssh = Path(d) / "ssh"
            ssh.write_text("#!%s\nprint(%r)\n" % (sys.executable,
                           json.dumps({"components": [{"name": stack, "state": "ok"}]})))
            ssh.chmod(0o755)
            r = subprocess.run([sys.executable, str(HERE / "pr-etykiety"), "--uzgodnij"],
                               capture_output=True, text=True, timeout=60,
                               env={**os.environ, "PR_ETYKIETY_GH": str(gh),
                                    "PATH": d + os.pathsep + os.environ["PATH"]})
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertEqual(r.stdout.strip(), "#7 +wdrożone -do-wdrożenia")  # recenzja:pass untouched


class NeverInstalled(unittest.TestCase):  # HOM-1379
    def run_fake(self, labels, paths, args):
        """The script against a fake gh and ssh; every stack with a manifest is `ok` in drift."""
        pr = {"number": 7, "state": "MERGED", "headRefOid": SHA, "body": "",
              "labels": [{"name": n} for n in labels]}
        drift = {"components": [{"name": n, "state": "ok"} for n in ("homepage", "bramka", "glos")]}
        with tempfile.TemporaryDirectory() as d:
            gh, ssh = Path(d) / "gh", Path(d) / "ssh"
            gh.write_text("#!%s\nimport sys\na = ' '.join(sys.argv[1:])\n"
                          "if a.startswith('pr list'):\n    print(%r)\n"
                          "elif a.startswith('pr view'):\n    print(%r)\n"
                          "elif a.startswith('label list'):\n    print('[]')\n"
                          "elif '/files' in a:\n    print(%r)\n"
                          "elif a.endswith('pulls/7'):\n    print(%r)\n"
                          % (sys.executable, json.dumps([{"number": 7}]), json.dumps(pr),
                             "\n".join(json.dumps(f(p)) for p in paths), json.dumps({"base": {"sha": "b" * 40}})))
            ssh.write_text("#!%s\nprint(%r)\n" % (sys.executable, json.dumps(drift)))
            gh.chmod(0o755)
            ssh.chmod(0o755)
            r = subprocess.run([sys.executable, str(HERE / "pr-etykiety"), *args], capture_output=True,
                               text=True, timeout=60, env={**os.environ, "PR_ETYKIETY_GH": str(gh),
                                                           "PATH": d + os.pathsep + os.environ["PATH"]})
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout.strip()

    def test_reconcile_marks_installed_and_never_installed_files_as_deployed(self):  # A1
        paths = ["deploy/homepage/config/services.yaml", "deploy/homepage/.env.example",
                 ".ai/platform/engine/bramka/kod/utworz-ct.sh", ".ai/modules/glos/kod/przejecia.py",
                 "deploy/stary/managed-settings.json"]  # a stack dir that no longer exists
        self.assertEqual(self.run_fake(["do-wdrożenia"], paths, ["--uzgodnij"]), "#7 +wdrożone -do-wdrożenia")

    def test_reconcile_drops_the_label_of_ct_creation_scripts(self):  # HOM-2022 A1
        paths = [".ai/infra/compute/krytyczne/kod/ct/setup.sh", ".ai/infra/compute/krytyczne/kod/utworz-ct.sh",
                 ".ai/infra/compute/docker/kod/instaluj-docker-apt.sh", ".ai/infra/compute/docker/kod/README.md",
                 ".ai/platform/engine/bramka/kod/ct/setup.sh", ".ai/platform/engine/bramka/kod/utworz-ct.sh"]
        self.assertEqual(self.run_fake(["do-wdrożenia"], paths, ["--uzgodnij"]), "#7 -do-wdrożenia")  # docker is not in drift
        only = [".ai/infra/compute/krytyczne/kod/ct/setup.sh"]  # a stack without a manifest
        self.assertEqual(self.run_fake(["do-wdrożenia"], only, ["--uzgodnij"]), "#7 -do-wdrożenia")

    def test_hand_run_setup_of_a_running_host_keeps_the_label(self):  # HOM-2022 A2
        pr = {"state": "MERGED", "headRefOid": SHA, "labels": [{"name": "do-wdrożenia"}]}
        for path in (".ai/infra/compute/iphone-kopia/kod/ct/setup.sh",  # no utworz-ct.sh: rerun by hand
                     ".ai/infra/compute/krytyczne/kod/ct/panel-3000.service"):
            got = pe.desired(pr, [f(path)], [], [])
            self.assertEqual(got.get("wdrozenie", {"do-wdrożenia"}), {"do-wdrożenia"}, path)

    def test_setup_sh_waits_for_wdrozone(self):  # HOM-1404: it is rerun by hand, drift cannot see that
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / "deploy/foo").mkdir(parents=True)
            (root / "deploy/bar").mkdir()
            (root / "deploy/foo/manifest.json").write_text(manifest("app.py"))
            ok = {"components": [{"name": "foo", "state": "ok"}]}
            pr = {"state": "MERGED", "headRefOid": SHA, "labels": []}
            for x in ("deploy/foo/ct/setup.sh", "deploy/bar/ct/setup.sh"):  # with and without a manifest
                got = pe.desired(pr, [f("deploy/foo/app.py"), f(x)], [], [], root=root, drift=ok)
                self.assertEqual(got["wdrozenie"], {"do-wdrożenia"}, x)

    def test_every_never_installed_kind_is_deployed_by_drift(self):  # A1
        ok = {"components": [{"name": "foo", "state": "ok"}]}
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / "deploy/foo").mkdir(parents=True)
            (root / "deploy/foo/manifest.json").write_text(manifest("app.py"))
            pr = {"state": "MERGED", "headRefOid": SHA, "labels": [{"name": "do-wdrożenia"}]}
            for x in (f("deploy/foo/a.env.example"), f("deploy/foo/utworz-ct.sh"),
                      f("deploy/foo/x-schemat.py"), f("deploy/foo/przejecia.py"), f("deploy/foo/zestaw.py"),
                      f("deploy/foo/old.conf", "removed"), f("deploy/gone/tool")):
                got = pe.desired(pr, [f("deploy/foo/app.py"), x], [], [], root=root, drift=ok)
                self.assertEqual(got["wdrozenie"], {"wdrożone"}, x)

    def test_reconcile_drops_the_label_of_repo_run_scripts(self):  # HOM-2021 A1
        d = ".ai/platform/engine/pr-flow/kod/"
        paths = [d + x for x in ("automerge", "pr-etykiety", "pr-review", "linear", "klasy.json",
                                 "README.md", "test_automerge.py", "dane-testowe/x.json")]
        self.assertEqual(self.run_fake(["do-wdrożenia"], paths, ["--uzgodnij"]), "#7 -do-wdrożenia")

    def test_repo_run_scripts_outside_pr_flow_do_not_hold_the_label(self):  # HOM-2036 A2
        e = ".ai/platform/engine/"
        repo = [e + x for x in (
            "langfuse/kod/langfuse-import", "langfuse/kod/langfuse-zrodla", "ledger/kod/zdarzenia-hostow",
            "orca/kod/przebieg", "orca/kod/silnik.py", "tokens/kod/baseline.py", "tokens/kod/handoff-cost",
            "tokens/kod/session-cost", "checks/kod/isolation_known.json")]
        for p in repo:
            self.assertTrue((HERE.parents[4] / p).is_file(), p)
        pr = {"state": "MERGED", "headRefOid": SHA, "labels": [{"name": "do-wdrożenia"}]}
        ok = {"components": [{"name": "tokens", "state": "ok"}]}  # langfuse, ledger, orca: no evidence needed

        def label(*paths):
            return pe.desired(pr, [f(p) for p in paths], [], [], drift=ok).get("wdrozenie", {"do-wdrożenia"})
        self.assertEqual(label(e + "tokens/kod/task-cost", *repo), {"wdrożone"})
        self.assertEqual(label(*repo), set())  # nothing to deploy
        for p in ("langfuse/kod/langfuse-czytnik", "orca/kod/codex-requirements.toml", "tokens/kod/new-script",
                  "tokens/kod/silnik.py"):  # an installed copy, an unlisted file, a listed name in another unit
            self.assertEqual(label(e + "tokens/kod/task-cost", e + p), {"do-wdrożenia"}, p)

    def test_the_rest_of_the_checkout_scripts_do_not_hold_the_label(self):  # HOM-2077 A1, A2
        e = ".ai/platform/engine/"
        repo = [e + u + "/kod/" + x for u, names in (
            ("langfuse", ("langfuse-cache-raport", "langfuse-dashboard", "langfuse-laptop", "langfuse-oceny",
                          "langfuse_codex.py")),
            ("ledger", ("emisja.py", "zdarzenie")),
            ("orca", ("automatyzacje", "eval-glowa", "eval-przebieg", "glowa-pr", "pr-opis", "promocja-uwag",
                      "przebiegi", "raport", "rejestr.py", "weryfikatory", "wyzwalacz")),
            ("tokens", ("pojemnosc", "aag_bench/bench.py", "aag_bench/hook.py", "aag_bench/rules.json")),
        ) for x in names]
        pr = {"state": "MERGED", "headRefOid": SHA, "labels": [{"name": "do-wdrożenia"}]}
        ok = {"components": [{"name": "tokens", "state": "ok"}]}

        def label(*paths):
            return pe.desired(pr, [f(p) for p in paths], [], [], drift=ok).get("wdrozenie", {"do-wdrożenia"})
        for p in repo:
            self.assertTrue((HERE.parents[4] / p).is_file(), p)
            self.assertEqual(label(p), set(), p)
        self.assertEqual(label(e + "tokens/kod/task-cost", *repo), {"wdrożone"})
        for p in ("langfuse/kod/langfuse-czytnik", "orca/kod/claude-managed-settings.json",
                  "orca/kod/codex-managed-config.toml", "orca/kod/codex-requirements.toml"):  # installed on a host
            self.assertEqual(label(e + p), {"do-wdrożenia"}, p)
            self.assertEqual(label(e + "tokens/kod/task-cost", e + p), {"do-wdrożenia"}, p)

    def test_node_update_run_from_the_checkout_does_not_hold_the_label(self):  # HOM-2117 A1
        path = ".ai/infra/compute/claude/kod/node-update"  # ct103-zadanie@node-update runs main-ro's copy
        self.assertTrue((HERE.parents[4] / path).is_file())
        pr = {"state": "MERGED", "headRefOid": SHA, "labels": [{"name": "do-wdrożenia"}]}
        self.assertEqual(pe.desired(pr, [f(path)], [], []).get("wdrozenie", {"do-wdrożenia"}), set())

    def test_tokeny_claude_run_from_the_checkout_leaves_the_label_to_the_drift(self):  # HOM-2262 A1
        timer = ".ai/infra/compute/claude/kod/ct103-tokeny-claude.timer"  # in the claude manifest
        vw = ".ai/platform/services/vaultwarden/kod/"
        self.assertTrue((HERE.parents[4] / (vw + "tokeny-claude")).is_file())
        pr = {"state": "MERGED", "headRefOid": SHA, "labels": [{"name": "do-wdrożenia"}]}
        ok = {"components": [{"name": "claude", "state": "ok"}, {"name": "vaultwarden", "state": "ok"}]}

        def label(*paths):
            return pe.desired(pr, [f(p) for p in paths], [], [], drift=ok).get("wdrozenie", {"do-wdrożenia"})
        self.assertEqual(label(timer, vw + "tokeny-claude"), {"wdrożone"})
        self.assertEqual(label(timer, vw + "tokeny-claude", vw + "docker-compose.yml"), {"do-wdrożenia"})

    def test_reconcile_drops_the_label_of_units_with_nothing_installed(self):  # HOM-2216 A1
        e = ".ai/platform/engine/"
        repo = [e + x for x in ("checks/kod/check_skills.py", "claude-code/kod/zdalne.json",
                                "linear/kod/archiwum.py", "linear/kod/porzadek", "triaz/kod/triaz")]
        for p in repo:
            self.assertTrue((HERE.parents[4] / p).is_file(), p)
        self.assertEqual(self.run_fake(["do-wdrożenia"], repo, ["--uzgodnij"]), "#7 -do-wdrożenia")

    def test_units_with_a_hand_installed_part_keep_the_label(self):  # HOM-2216 A1
        e = ".ai/platform/engine/"
        pr = {"state": "MERGED", "headRefOid": SHA, "labels": [{"name": "do-wdrożenia"}]}
        for p in ("claude-code/kod/managed-settings.json", "jev/kod/gate.py",
                  "langfuse/kod/langfuse-czytnik"):
            self.assertTrue((HERE.parents[4] / e / p).is_file(), p)
            got = pe.desired(pr, [f(e + "linear/kod/porzadek"), f(e + p)], [], [])
            self.assertEqual(got.get("wdrozenie", {"do-wdrożenia"}), {"do-wdrożenia"}, p)

    def test_an_unreadable_record_keeps_the_label(self):  # HOM-2276 A2: one matcher with etap2
        good = b"policy:\n  none: 'run from main-ro; nothing is installed on a host'\n"
        for record, want in ((good, True), (b"\xff" + good, False), (good.replace(b"host'", b"host but CT 103'"), False)):
            with tempfile.TemporaryDirectory() as d:
                (Path(d) / "x").mkdir()
                (Path(d) / "x/deploy-exception.yaml").write_bytes(record)
                self.assertEqual(pe.nothing_installed("x/kod/a", Path(d)), want, record)

    def test_hand_copied_file_outside_the_manifest_still_waits(self):  # HOM-2021 A2
        pr = {"state": "MERGED", "headRefOid": SHA, "labels": [{"name": "do-wdrożenia"}]}
        ok = {"components": [{"name": "pr-flow", "state": "ok"}]}
        d = ".ai/platform/engine/pr-flow/kod/"
        for path in (d + "reczny.conf", ".ai/platform/engine/zapora-agentow/kod/linear"):
            got = pe.desired(pr, [f(d + "automerge"), f(path)], [], [], drift=ok)
            self.assertEqual(got.get("wdrozenie", {"do-wdrożenia"}), {"do-wdrożenia"}, path)

    PAPERLESS, CHECKS, AUDIT = (".ai/modules/paperless/kod/", ".ai/platform/engine/checks/kod/",
                                ".ai/platform/services/audit/kod/")

    def json_label(self, paths, *labels):
        pr = {"state": "MERGED", "headRefOid": SHA, "labels": [{"name": n} for n in labels]}
        ok = {"components": [{"name": n, "state": "ok"} for n in ("paperless", "audit")]}
        return pe.desired(pr, [f(p) for p in paths], [], [], drift=ok).get("wdrozenie")

    def test_repo_only_json_beside_deployed_files_is_deployed_by_drift(self):  # HOM-2048 A2
        repo = [self.PAPERLESS + "summary.sample.json", self.CHECKS + "isolation_known.json",
                self.AUDIT + "audit.json", self.AUDIT + "extra/homepage.json"]
        for p in repo:
            self.assertTrue((HERE.parents[4] / p).is_file(), p)
        installed = [self.PAPERLESS + "docker-compose.yml", self.AUDIT + "www/homepage.html"]
        self.assertEqual(self.json_label(installed + repo, "do-wdrożenia"), {"wdrożone"})
        self.assertEqual(self.json_label(repo, "do-wdrożenia"), set())  # nothing to deploy
        self.assertIsNone(self.json_label(repo))

    def test_other_json_outside_the_manifest_still_waits(self):  # HOM-2048 A2
        for p in (self.PAPERLESS + "config.json", self.PAPERLESS + "audit.json", self.CHECKS + "new.json",
                  self.AUDIT + "new.json"):
            self.assertEqual(self.json_label([self.PAPERLESS + "docker-compose.yml", p], "do-wdrożenia"),
                             {"do-wdrożenia"}, p)

    def test_wdrozone_on_a_merged_pr_changes_only_the_deploy_label(self):  # A2
        got = self.run_fake(["klasa:C", "recenzja:pass", "do-wdrożenia"], ["deploy/homepage/config/services.yaml"],
                            ["7", "--wdrozone", "--bez-linear", "--dry-run"])
        self.assertEqual(got, "#7 +wdrożone -do-wdrożenia (dry-run)")

    def test_hand_copied_files_keep_the_waiting_label(self):  # A3
        ok = {"components": [{"name": "filebrowser", "state": "ok"}]}
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            (root / "deploy/filebrowser").mkdir(parents=True)
            (root / "deploy/filebrowser/manifest.json").write_text(manifest("docker-compose.yml"))
            (root / ".ai/platform/engine/zapora-agentow/kod").mkdir(parents=True)
            pr = {"state": "MERGED", "headRefOid": SHA, "labels": [{"name": "do-wdrożenia"}]}
            for path in ("deploy/filebrowser/data/config.yaml", ".ai/platform/engine/zapora-agentow/kod/103.fw"):
                files = [f(path), f("deploy/filebrowser/.env.example")]
                got = pe.desired(pr, files, [], [], root=root, drift=ok)
                self.assertEqual(got.get("wdrozenie", {"do-wdrożenia"}), {"do-wdrożenia"}, path)

    def moved(self, rel, **kw):
        return f(".ai/modules/homepage/kod/" + rel, "renamed",
                 **{"previous_filename": "deploy/homepage/" + rel, "changes": 0, **kw})

    def test_pure_stack_move_outside_the_manifest_does_not_hold_the_label(self):  # HOM-1578 A1
        files = [self.moved(x) for x in (".gitignore", "hoststats/laduj.py", "install.sh")]
        self.assertEqual(self.homepage_label(files + [self.moved("app.py")]), {"wdrożone"})

    def test_edited_or_renamed_file_outside_the_manifest_keeps_the_label(self):  # HOM-1578 A2
        for x in (self.moved("install.sh", changes=2),
                  self.moved("install.sh", previous_filename="deploy/homepage/setup.sh"),
                  self.moved("install.sh", previous_filename="deploy/other/install.sh")):
            self.assertEqual(self.homepage_label([x, self.moved("app.py")]), {"do-wdrożenia"}, x)

    def homepage_label(self, files):
        ok = {"components": [{"name": "homepage", "state": "ok"}]}
        with tempfile.TemporaryDirectory() as d:
            kod = Path(d) / ".ai/modules/homepage/kod"
            kod.mkdir(parents=True)
            (kod / "manifest.json").write_text(manifest("app.py"))
            pr = {"state": "MERGED", "headRefOid": SHA, "labels": [{"name": "do-wdrożenia"}]}
            return pe.desired(pr, files, [], [], root=Path(d), drift=ok)["wdrozenie"]


class HostEvidence(unittest.TestCase):  # HOM-1384: files outside a manifest that pve-op compares
    SAME = "nothing to do: pve-op and policy match origin/main"
    DIFFERS = "  changed  pve:/usr/local/sbin/pve-op (0755)"

    def uzgodnij(self, paths, self_diff=SAME, rc=0, gate="ok", built=None, compare="ahead"):
        """--uzgodnij against a fake gh and ssh that answers `drift json` and `self-update-diff`."""
        pr = {"number": 7, "state": "MERGED", "headRefOid": SHA, "body": "",
              "labels": [{"name": "do-wdrożenia"}]}
        drift = {"components": [{"name": "homepage", "state": "ok"}, {"name": "claude-gate", "state": gate},
                                {"name": "beets", "state": "ok", **({"built": built} if built else {})}]}
        with tempfile.TemporaryDirectory() as d:
            gh, ssh = Path(d) / "gh", Path(d) / "ssh"
            gh.write_text("#!%s\nimport sys\na = ' '.join(sys.argv[1:])\n"
                          "if a.startswith('pr list'):\n    print(%r)\n"
                          "elif a.startswith('pr view'):\n    print(%r)\n"
                          "elif a.startswith('label list'):\n    print('[]')\n"
                          "elif '/compare/%s...%s' in a:\n    if %r == 'error':\n        sys.exit(1)\n    print(%r)\n"
                          "elif '/files' in a:\n    print(%r)\n"
                          "elif a.endswith('pulls/7'):\n    print(%r)\n"
                          % (sys.executable, json.dumps([{"number": 7}]), json.dumps(pr),
                             "c" * 40, "d" * 40, compare, compare,
                             "\n".join(json.dumps(f(p)) for p in paths), json.dumps({"base": {"sha": "b" * 40}, "merge_commit_sha": "c" * 40})))
            ssh.write_text("#!%s\nimport sys\nif 'self-update-diff' in sys.argv:\n"
                           "    print(%r)\n    sys.exit(%d)\nprint(%r)\n"
                           % (sys.executable, self_diff, rc, json.dumps(drift)))
            gh.chmod(0o755)
            ssh.chmod(0o755)
            r = subprocess.run([sys.executable, str(HERE / "pr-etykiety"), "--uzgodnij"], capture_output=True,
                               text=True, timeout=60, env={**os.environ, "PR_ETYKIETY_GH": str(gh),
                                                           "PATH": d + os.pathsep + os.environ["PATH"]})
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout.strip()

    def test_host_match_marks_files_outside_a_manifest_deployed(self):  # A1
        for paths in (["deploy/pve-op/pve-op", "deploy/pve-op/policy.toml", "deploy/pve-op/test_pve_op.py"],
                      [".ai/platform/engine/claude-gate/kod/claude-gate.py", ".ai/platform/engine/claude-gate/kod/claude-gate.service"],
                      ["deploy/pve-op/pve-op", "deploy/homepage/config/services.yaml"]):
            self.assertEqual(self.uzgodnij(paths), "#7 +wdrożone -do-wdrożenia", paths)

    def test_no_evidence_or_a_difference_keeps_the_waiting_label(self):  # A2
        pve_op = ["deploy/pve-op/pve-op"]
        gate = [".ai/platform/engine/claude-gate/kod/claude-gate.py"]
        for paths, kw in ((pve_op, {"self_diff": self.DIFFERS}),
                          (pve_op, {"self_diff": "pve-op: denied: backup window", "rc": 3}),
                          (pve_op + ["deploy/homepage/config/services.yaml"], {"self_diff": self.DIFFERS}),
                          (pve_op + gate, {"gate": "differs"}),
                          (gate, {"gate": "differs"}),
                          ([".ai/platform/engine/claude-gate/kod/extra.conf"], {}),
                          ([".ai/platform/engine/zapora-agentow/kod/103.fw"], {}),
                          ([".ai/platform/engine/claude-gate/kod/claude-gate-check"], {})):  # also on ASUS, unchecked
            self.assertEqual(self.uzgodnij(paths, **kw), "#7 bez zmian", (paths, kw))


    def test_gate_check_waits_after_merge(self):  # A2: no evidence for the ASUS copy
        pr = {"state": "MERGED", "headRefOid": SHA, "labels": []}
        drift = {"components": [{"name": "claude-gate", "state": "ok"}]}
        got = pe.desired(pr, [f(".ai/platform/engine/claude-gate/kod/claude-gate-check")], [], [], drift=drift)
        self.assertEqual(got["wdrozenie"], {"do-wdrożenia"})

    BEETS = ".ai/modules/beets/kod/Dockerfile"
    ESSENTIA = ".ai/modules/beets/kod/essentia/Dockerfile"

    def test_rebuild_containing_the_merge_marks_an_image_change_deployed(self):  # HOM-1400 A1
        for paths, built, compare in (([self.BEETS], ["beets"], "ahead"),
                                      ([self.BEETS], ["beets"], "identical"),
                                      ([self.BEETS, self.ESSENTIA], ["beets", "essentia"], "ahead")):
            got = self.uzgodnij(paths, built={s: "d" * 40 for s in built}, compare=compare)
            self.assertEqual(got, "#7 +wdrożone -do-wdrożenia", (paths, compare))

    def test_missing_or_older_rebuild_keeps_the_waiting_label(self):  # HOM-1400 A2
        both = {"beets": "d" * 40, "essentia": "d" * 40}
        for paths, kw in (([self.BEETS], {}),
                          ([self.BEETS, self.ESSENTIA], {"built": {"beets": "d" * 40}}),
                          ([self.BEETS], {"built": both, "compare": "behind"}),
                          ([self.BEETS], {"built": both, "compare": "diverged"}),
                          ([self.BEETS], {"built": both, "compare": "error"}),
                          ([self.BEETS, ".ai/modules/beets/kod/extra.conf"], {"built": both})):
            self.assertEqual(self.uzgodnij(paths, **kw), "#7 bez zmian", (paths, kw))


class BaseSha(unittest.TestCase):  # HOM-1329: the runner gh has no baseRefOid field in `pr view --json`
    def test_a1_base_sha_comes_from_the_pulls_api(self):
        pr = {"number": 7, "state": "OPEN", "headRefOid": SHA, "body": "", "labels": []}
        with tempfile.TemporaryDirectory() as d:
            gh, log = Path(d) / "gh", Path(d) / "log"
            gh.write_text("#!%s\nimport sys\na = ' '.join(sys.argv[1:])\nopen(%r, 'a').write(a + '\\n')\n"
                          "if a.startswith('pr view') and 'baseRefOid' in a:\n"
                          "    sys.exit('Unknown JSON field: baseRefOid')\n"
                          "print(%r if a.startswith('pr view') else %r if a.endswith('pulls/7') else"
                          " %r if '/files' in a else '')\n"
                          % (sys.executable, str(log), json.dumps(pr), json.dumps({"base": {"sha": "b" * 40}}),
                             json.dumps(f(".ai/okf/x.md"))))
            gh.chmod(0o755)
            r = subprocess.run([sys.executable, str(HERE / "pr-etykiety"), "7", "--bez-linear", "--dry-run"],
                               capture_output=True, text=True, timeout=60,
                               env={**os.environ, "PR_ETYKIETY_GH": str(gh)})
            calls = log.read_text().splitlines()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("klasa:A", r.stdout)
        self.assertIn("api repos/{owner}/{repo}/pulls/7", calls)


class GhLines(unittest.TestCase):  # HOM-1174 A1: gh emits U+2028 and friends raw inside a JSON line
    def etykiety(self, patch, body):
        pr = {"number": 7, "state": "OPEN", "headRefOid": SHA, "body": "", "labels": []}
        replies = [json.dumps(x, ensure_ascii=False) + "\n"
                   for x in (f(".ai/okf/x.md", patch=patch), {"body": body})]
        with tempfile.TemporaryDirectory() as d:
            gh = Path(d) / "gh"
            gh.write_text("#!%s\nimport sys\na = ' '.join(sys.argv[1:])\n"
                          "out = %s if a.startswith('pr view') else %s if '/files' in a else %s if a.endswith('pulls/7') else %s\n"
                          "sys.stdout.buffer.write(out.encode('utf-8'))\n"
                          % (sys.executable, ascii(json.dumps(pr)), ascii(replies[0]), ascii(json.dumps({"base": {"sha": "b" * 40}})), ascii(replies[1])))
            gh.chmod(0o755)
            r = subprocess.run([sys.executable, str(HERE / "pr-etykiety"), "7", "--bez-linear", "--dry-run"],
                               capture_output=True, text=True, timeout=60,
                               env={**os.environ, "PR_ETYKIETY_GH": str(gh)})
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout.strip()

    def test_line_separators_in_a_file_or_comment_do_not_change_the_labels(self):
        plain = self.etykiety("+ab", marker(SHA, "pass"))
        self.assertIn("klasa:A", plain)
        for char in ("\u2028", "\u2029", "\x85"):
            with self.subTest(char=ascii(char), where="patch"):
                self.assertEqual(self.etykiety("+a%sb" % char, marker(SHA, "pass")), plain)
            with self.subTest(char=ascii(char), where="comment"):
                self.assertEqual(self.etykiety("+ab", "a%sb\n%s" % (char, marker(SHA, "pass"))), plain)


if __name__ == "__main__":
    unittest.main()
