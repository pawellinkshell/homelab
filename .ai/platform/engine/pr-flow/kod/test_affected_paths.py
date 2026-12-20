#!/usr/bin/env python3
"""Tests for .ai/platform/engine/pr-flow/kod/affected-paths on a fake repo, no network (HOM-391)."""
import contextlib
import importlib.machinery
import importlib.util
import io
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

SCRIPT = Path(__file__).with_name("affected-paths")


def load():
    loader = importlib.machinery.SourceFileLoader("affected_paths", str(SCRIPT))
    mod = importlib.util.module_from_spec(importlib.util.spec_from_loader("affected_paths", loader))
    loader.exec_module(mod)
    return mod


AP = load()

FILES = {
    "CLAUDE.md": "",
    "index/README.md": "",
    "docs/media.md": "",
    ".ai/platform/engine/pr-flow/kod/automerge": "",
    ".ai/platform/engine/pr-flow/kod/linear": "",
    ".ai/platform/engine/checks/kod/run_checks.py": "",
    "scripts/finanse/import.py": "",
    "deploy/jellyfin/docker-compose.yml": "",
    "deploy/jellyfin/README.md": "",
    "deploy/jellyfin/.env.example": "",
    "deploy/jellyfin/Dockerfile": "",
    "deploy/homepage/config/services.yaml": "",
    "deploy/nas/README.md": "",
    ".ai/platform/services/nightly-backup/kod/run.sh": "",
    "deploy/nowystos/docker-compose.yml": "",
    ".ai/okf/index.md": "",
    ".ai/okf/media.md": "---\ntype: Module\ncode_refs: [deploy/jellyfin/**, docs/media.md]\n---\n",
    ".ai/okf/agent-workflow.md": "---\ncode_refs: [.ai/platform/engine/pr-flow/kod/**, .ai/platform/engine/checks/kod/**]\n---\n",
    ".ai/okf/nas.md": "---\ncode_refs: [deploy/nas/**]\n---\n",
    ".ai/okf/finance.md": "---\ncode_refs: [scripts/finanse/**]\n---\n",
    "deploy/paperless/docker-compose.yml": "",
    "docs/dokumenty.md": "",
    ".ai/platform/services/paperless/agent/card.md": "---\ncode_refs: [deploy/paperless/**, docs/dokumenty.md]\n---\n",
    ".ai/platform/services/paperless/agent/agent.yaml": "",
}


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = Path(self.tmp.name)
        for name, body in FILES.items():
            p = self.repo / name
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(body, encoding="utf-8")

    def tearDown(self):
        self.tmp.cleanup()

    def run_(self, text):
        res = AP.compute(text, repo=self.repo)
        return {p["path"]: p for p in res["paths"]}, res["class"]


class Explicit(Base):
    def test_existing_file_and_dir(self):
        paths, cls = self.run_("Zmiana w `.ai/platform/engine/pr-flow/kod/`, deploy/homepage/config/services.yaml "
                               "i .ai/platform/engine/pr-flow/kod/automerge.")
        self.assertIn(".ai/platform/engine/pr-flow/kod", {p.rstrip("/") for p in paths})
        self.assertEqual(paths["deploy/homepage/config/services.yaml"]["class"], "B")
        self.assertEqual(cls, "C")

    def test_new_file_in_existing_dir(self):
        paths, _ = self.run_("Nowy skrypt .ai/platform/engine/pr-flow/kod/affected-paths.")
        self.assertTrue(paths[".ai/platform/engine/pr-flow/kod/affected-paths"]["new"])
        self.assertEqual(paths[".ai/platform/engine/pr-flow/kod/affected-paths"]["class"], "B")  # HOM-584

    def test_unknown_dir_and_urls_dropped(self):
        paths, cls = self.run_("Zobacz https://linear.app/x/issue/HOM-1/abc i foo/bar/baz.py.")
        self.assertEqual(paths, {})
        self.assertEqual(cls, "unknown")

    def test_bare_unique_name_and_root_file(self):
        paths, _ = self.run_("Testy w `run_checks.py`, reguła w CLAUDE.md.")
        self.assertIn(".ai/platform/engine/checks/kod/run_checks.py", paths)
        self.assertEqual(paths["CLAUDE.md"]["class"], "C")

    def test_bare_ambiguous_name_skipped(self):
        paths, _ = self.run_("Popraw README.md.")
        self.assertNotIn("deploy/jellyfin/README.md", paths)
        self.assertNotIn("deploy/nas/README.md", paths)

    def test_linear_escapes(self):
        paths, _ = self.run_("Plik .ai/platform/engine/checks/kod/run\\_checks.py")
        self.assertIn(".ai/platform/engine/checks/kod/run_checks.py", paths)

    def test_parent_escape_rejected(self):
        paths, _ = self.run_("Plik scripts/../CLAUDE.md")
        self.assertEqual(paths, {})


class ServiceMap(Base):
    def test_stack_word_and_card(self):
        paths, cls = self.run_("Jellyfin nie transkoduje.")
        self.assertEqual(paths["deploy/jellyfin/**"]["source"], ["stack:jellyfin"])
        self.assertIn("okf:deploy/jellyfin/**", paths[".ai/okf/media.md"]["source"])
        self.assertEqual(cls, "B")

    def test_common_word_needs_code(self):
        paths, _ = self.run_("Dla nas to ważne, media też.")
        self.assertEqual(paths, {})
        paths, _ = self.run_("Dysk `nas` i karta `media`.")
        self.assertIn("deploy/nas/**", paths)
        self.assertIn("docs/media.md", paths)

    def test_card_id_word(self):
        paths, _ = self.run_("Import w module finance.")
        self.assertNotIn("scripts/finanse/**", paths)  # finance is a common word
        paths, _ = self.run_("Moduł `finance`.")
        self.assertEqual(paths["scripts/finanse/**"]["class"], "C")

    def test_service_folder_card(self):  # HOM-382
        paths, _ = self.run_("Paperless: nowy krok `paperless`.")
        self.assertEqual(paths[".ai/platform/services/paperless/agent/card.md"]["source"], ["service:paperless"])
        self.assertIn("service:paperless", paths["docs/dokumenty.md"]["source"])
        paths, _ = self.run_("Popraw docs/dokumenty.md")
        self.assertEqual(paths[".ai/platform/services/paperless/agent/card.md"]["source"], ["okf:docs/dokumenty.md"])

    def test_unit_agent_card(self):  # HOM-1794 A2: agent/ next to an engine or compute card
        for rel, body in {".ai/platform/engine/bramka/card.md": "---\ncode_refs: [.ai/platform/engine/bramka/kod/**]\n---\n",
                          ".ai/platform/engine/bramka/agent/agent.yaml": "service: bramka\n",
                          ".ai/platform/engine/bramka/kod/Caddyfile": "",
                          ".ai/infra/compute/docker/card.md": "---\ncode_refs: [.ai/infra/compute/docker/kod/**]\n---\n",
                          ".ai/infra/compute/docker/agent/agent.yaml": "service: docker\n",
                          ".ai/infra/compute/docker/kod/ct101-op": ""}.items():
            (self.repo / rel).parent.mkdir(parents=True, exist_ok=True)
            (self.repo / rel).write_text(body, encoding="utf-8")
        paths, _ = self.run_("Brama `bramka` i host `docker`.")
        self.assertEqual(paths[".ai/platform/engine/bramka/card.md"]["source"], ["service:bramka"])
        self.assertEqual(paths[".ai/infra/compute/docker/card.md"]["source"], ["service:docker"])
        self.assertIn("service:docker", paths[".ai/infra/compute/docker/kod/**"]["source"])

    def test_module_folder_maps_to_module(self):  # HOM-928 A4
        for rel, body in {".ai/modules/spliit/card.md": "---\ntype: Module\ncode_refs: [deploy/spliit/**, docs/rozliczenia.md]\n---\n",
                          ".ai/modules/spliit/agent/agent.yaml": "service: spliit\n", "docs/rozliczenia.md": "",
                          "deploy/spliit/docker-compose.yml": ""}.items():
            (self.repo / rel).parent.mkdir(parents=True, exist_ok=True)
            (self.repo / rel).write_text(body, encoding="utf-8")
        paths, _ = self.run_("Popraw .ai/modules/spliit/agent/agent.yaml")
        self.assertIn("module:spliit", paths[".ai/modules/spliit/agent/agent.yaml"]["source"])
        self.assertIn("module:spliit", paths[".ai/modules/spliit/card.md"]["source"])
        paths, _ = self.run_("Moduł `spliit`: nowy krok")
        self.assertIn("module:spliit", paths[".ai/modules/spliit/card.md"]["source"])
        self.assertIn("module:spliit", paths["deploy/spliit/**"]["source"])
        (self.repo / ".claude/hooks").mkdir(parents=True)
        (self.repo / ".claude/hooks/x.py").write_text("", encoding="utf-8")
        paths, _ = self.run_("Popraw .claude/hooks/x.py.")  # a leading dot stays, a trailing one goes
        self.assertEqual(paths[".claude/hooks/x.py"]["class"], "C")
        paths, _ = self.run_("Popraw docs/rozliczenia.md")  # the card covers a named path
        self.assertEqual(paths[".ai/modules/spliit/card.md"]["source"], ["okf:docs/rozliczenia.md"])

    def test_card_only_when_path_inside_refs(self):
        paths, _ = self.run_("Plik deploy/homepage/config/services.yaml")
        self.assertNotIn(".ai/okf/agent-workflow.md", paths)
        paths, _ = self.run_("Plik .ai/platform/engine/pr-flow/kod/linear")
        self.assertIn(".ai/okf/agent-workflow.md", paths)


class Classes(Base):
    def test_owner_and_root_installed(self):
        paths, cls = self.run_("Stos `nowystos` i .ai/platform/services/nightly-backup/kod/run.sh")
        self.assertEqual(paths["deploy/nowystos/**"]["class"], "owner")
        self.assertEqual(paths[".ai/platform/services/nightly-backup/kod/run.sh"]["class"], "B")  # HOM-584
        self.assertEqual(cls, "owner")

    def test_runtime_files_of_app_stack(self):
        # HOM-584: compose, Dockerfile and .env.example are class B; Tailscale config is the owner's
        paths, cls = self.run_("Zmiana deploy/jellyfin/docker-compose.yml, deploy/jellyfin/.env.example, "
                               "deploy/jellyfin/Dockerfile i deploy/jellyfin/README.md")
        for f in ("docker-compose.yml", ".env.example", "Dockerfile", "README.md"):
            self.assertEqual(paths["deploy/jellyfin/" + f]["class"], "B", f)
        self.assertEqual(cls, "B")

    def test_c_wins_over_owner_regardless_of_order(self):
        _, cls = self.run_("deploy/nowystos/x.conf i .ai/platform/engine/pr-flow/kod/automerge")
        self.assertEqual(cls, "C")

    def test_docs_only_is_a(self):
        _, cls = self.run_("Opis w index/README.md")
        self.assertEqual(cls, "A")

    def test_deterministic(self):
        text = "Jellyfin, .ai/platform/engine/pr-flow/kod/linear, `nas`, run_checks.py"
        self.assertEqual(AP.compute(text, repo=self.repo), AP.compute(text, repo=self.repo))


class Cli(Base):
    def call(self, argv, env=None):
        out, err = io.StringIO(), io.StringIO()
        # compute(repo=REPO) binds the real repo at import, so patch its default too: a real service
        # folder (e.g. jellyfin, class C agent.yaml) must not change the fake repo's answer (HOM-489).
        with mock.patch.object(AP, "REPO", self.repo), mock.patch.dict(os.environ, env or {}), \
                mock.patch.object(AP.compute, "__defaults__", (self.repo, None, None)), \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = AP.main(argv)
        return code, out.getvalue(), err.getvalue()

    def text_file(self, body):
        f = self.repo / "issue.txt"
        f.write_text(body, encoding="utf-8")
        return str(f)

    def test_json_output(self):
        code, out, _ = self.call(["HOM-1", "--text", self.text_file("Jellyfin"), "--json"])
        self.assertEqual(code, 0)
        res = json.loads(out)
        self.assertEqual(res["issue"], "HOM-1")
        self.assertEqual(res["class"], "B")

    def test_bad_issue(self):
        with self.assertRaises(SystemExit) as e, contextlib.redirect_stderr(io.StringIO()):
            AP.main(["X-1", "--text", "-"])
        self.assertEqual(e.exception.code, 2)

    def test_linear_failure_exit_3(self):
        with mock.patch.object(AP, "issue_text", side_effect=RuntimeError("down")):
            code, _, err = self.call(["HOM-1"])
        self.assertEqual(code, 3)
        self.assertIn("down", err)

    def test_log_missing_ledger_warns(self):
        with mock.patch.object(AP, "ZDARZENIE", str(self.repo / "nope")):
            code, _, err = self.call(["HOM-1", "--text", self.text_file("Jellyfin"), "--log"],
                                     env={"AFFECTED_PATHS_LOG_CMD": ""})
        self.assertEqual(code, 0)
        self.assertIn("no ledger", err)

    def test_log_custom_command(self):
        sink = self.repo / "sink.txt"
        cmd = self.repo / "fake-ledger"
        cmd.write_text("#!/bin/sh\nprintf '%s\\n' \"$@\" > " + str(sink) + "\n")
        cmd.chmod(0o755)
        code, _, err = self.call(["HOM-1", "--text", self.text_file("Jellyfin"), "--log"],
                                 env={"AFFECTED_PATHS_LOG_CMD": str(cmd)})
        self.assertEqual((code, err), (0, ""))
        args = sink.read_text().split("\n")
        self.assertEqual(args[:2], ["dodaj", "planning.task.paths_computed"])
        data = json.loads(args[args.index("--data") + 1])
        self.assertEqual(data["class"], "B")
        self.assertIn("deploy/jellyfin/**", data["paths"])
        self.assertEqual(args[args.index("--issue") + 1], "HOM-1")

    def test_log_failure_never_fails(self):
        code, _, err = self.call(["HOM-1", "--text", self.text_file("Jellyfin"), "--log"],
                                 env={"AFFECTED_PATHS_LOG_CMD": "false"})
        self.assertEqual(code, 0)
        self.assertIn("ledger", err)


class StackPaths(Base):  # HOM-1155: stack paths come from .ai/platform/services/smoke/kod/stosy.py
    def put(self, name, body=""):
        p = self.repo / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(body, encoding="utf-8")

    def test_a1_parity_for_every_deploy_dir_of_this_repo(self):
        files = AP.tracked(AP.REPO)
        old = sorted({f.split("/")[1] for f in files if f.startswith("deploy/") and f.count("/") >= 2})
        kod = {}  # moved stacks, first root of stosy.KORZENIE wins (HOM-1258, HOM-1685)
        for pattern in AP.stosy.KORZENIE[:-1]:
            head, tail = pattern.split("{x}")
            for f in files:
                parts = f[len(head):].split("/") if f.startswith(head) else []
                if len(parts) > 2 and "/" + parts[1] == tail:
                    kod.setdefault(parts[0], head + parts[0] + tail)
        self.assertGreater(len(kod), 20)  # deploy/ itself may be gone (HOM-1783)
        self.assertEqual(AP.stacks(files), sorted(set(old) | set(kod)))  # kod = moved stacks (HOM-1258)
        for name in old:
            if name in kod:
                continue  # split stack: module dir plus a deploy/ leftover, checked below (HOM-1724)
            self.assertEqual(AP.stosy.katalog(name, root=AP.REPO), "deploy/" + name)
        for name, path in kod.items():
            self.assertEqual(AP.stosy.katalog(name, root=AP.REPO), path)

    def test_a2_stack_name_gives_the_new_home(self):
        self.put(".ai/modules/foo/kod/docker-compose.yml")
        paths, _ = self.run_("Stos `foo` nie wstaje.")
        self.assertEqual(paths[".ai/modules/foo/kod/**"]["source"], ["stack:foo"])
        self.assertNotIn("deploy/foo/**", paths)

    def test_a2_new_copy_wins_over_the_old_one(self):
        self.put(".ai/modules/jellyfin/kod/docker-compose.yml")
        paths, _ = self.run_("Aktualizacja jellyfin.")
        self.assertIn(".ai/modules/jellyfin/kod/**", paths)
        self.assertNotIn("deploy/jellyfin/**", paths)

    def test_moved_stack_keeps_its_module_card_refs(self):
        self.put(".ai/modules/foo/kod/docker-compose.yml")
        self.put(".ai/modules/foo/card.md", "---\ncode_refs: [docs/media.md]\n---\n")
        paths, _ = self.run_("Stos `foo`.")
        self.assertIn(".ai/modules/foo/card.md", paths)
        self.assertEqual(paths["docs/media.md"]["source"][0], "module:foo")


class MatchesCache(unittest.TestCase):
    """HOM-1880: matches() scanned every tracked file per call (6000 calls per issue = ~5 s each);
    one file list now answers a repeated ref from a cache, and a new list never reuses it."""

    class Counting(list):
        scans = 0

        def __iter__(self):
            type(self).scans += 1
            return super().__iter__()

    def test_same_list_scans_once_new_list_rescans(self):
        files = self.Counting(["a/x.py", "a/y.py", "b/z.py"])
        self.assertEqual(AP.matches("a/**", files), ["a/x.py", "a/y.py"])
        n = self.Counting.scans
        self.assertEqual(AP.matches("a/**", files), ["a/x.py", "a/y.py"])
        self.assertEqual(self.Counting.scans, n)
        self.assertEqual(AP.matches("a/**", ["a/q.py"]), ["a/q.py"])

    def test_compute_with_given_files_equals_default(self):
        files = AP.tracked(AP.REPO)
        text = "zmiana w smoke.py i karta ai-capacity"
        self.assertEqual(AP.compute(text, files=files), AP.compute(text))


if __name__ == "__main__":
    unittest.main()
