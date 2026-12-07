#!/usr/bin/env python3
"""Tests for scripts/agent/recenzja-b, the deterministic checks of the second review (HOM-586)."""
import importlib.machinery
import importlib.util
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock
import atexit
import shutil


def _mkdtemp():  # HOM-848: a temp dir of this test module, removed when the process exits
    d = tempfile.mkdtemp()
    atexit.register(shutil.rmtree, d, True)
    return d


HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
SCRIPT = HERE / "recenzja-b"
_loader = importlib.machinery.SourceFileLoader("recenzja_b", str(SCRIPT))
_spec = importlib.util.spec_from_loader("recenzja_b", _loader)
rb = importlib.util.module_from_spec(_spec)
_loader.exec_module(rb)

CODEOWNERS = (REPO / ".github/CODEOWNERS").read_text()
SECRETS = (REPO / "scripts/checks/check_secrets.py").read_text()
AGENT = "name: homepage\nwrite_paths: [deploy/homepage/**, docs/homepage.md]\n"
TOKEN = "ghp_" + "A1b2" * 10


def reader(**extra):
    base = {".github/CODEOWNERS": CODEOWNERS, "scripts/checks/check_secrets.py": SECRETS,
            ".ai/cezar/services/homepage/agent.yaml": AGENT}
    base.update(extra)
    return lambda path: base.get(path)


def mod(name, patch="@@ -1 +1 @@\n+ok\n", **kw):
    return {"filename": name, "status": "modified", "patch": patch, **kw}


class CodeownersTest(unittest.TestCase):
    """The repo's own CODEOWNERS, matched as GitHub does (last match wins)."""
    def owned(self, path):
        return rb.owned(rb.codeowners_rules(CODEOWNERS), path)

    def test_owner_paths(self):
        for p in ("CLAUDE.md", "deploy/x/CLAUDE.md", ".claude/hooks/a.py", "a/.claude/b",
                  ".github/workflows/x.yml", "scripts/agent/automerge",
                  "scripts/agent/test_automerge.py", "scripts/agent/klasy.json",
                  "scripts/checks/check_okf.py", "deploy/bramka/x.py", "renovate.json"):
            self.assertTrue(self.owned(p), p)

    def test_free_paths(self):
        for p in ("docs/x.md", "README.md", ".ai/okf/pr-review.md", ".ai/cezar/services/a/card.md",
                  ".ai/cezar/services/a/events.yaml", "scripts/agent/test_pr_review.py",
                  "deploy/homepage/config/settings.yaml", "scripts/audyt/x.py"):
            self.assertFalse(self.owned(p), p)

    def test_policies_owned_agent_yaml_free(self):
        # HOM-584: service folders are class A, owner policies stay owned
        self.assertFalse(self.owned(".ai/cezar/services/a/agent.yaml"))
        self.assertTrue(self.owned(".ai/okf/policies/x.md"))


class GitReadErrorTest(unittest.TestCase):
    """HOM-1133: git_reader tells "path not in tree" from any other `git show` error."""
    OLD = ".ai/cezar/services/homepage/agent.yaml"
    GOOD = "write_paths: [deploy/homepage/**]\n"

    def run_findings(self, files, broken=(), changed=None):
        asked = self.asked = []
        files = dict(files, **{".github/CODEOWNERS": CODEOWNERS, "scripts/checks/check_secrets.py": SECRETS})
        def run(cmd, **kw):
            if "ls-tree" in cmd:
                self.assertIn("--full-tree", cmd)  # same root-relative path as `git show ref:path`
                # a successful lookup lists the path when the tree has it
                p = cmd[-1]
                listed = p in files or p in broken
                return subprocess.CompletedProcess(cmd, 0, p.encode() if listed else b"", b"")
            path = cmd[2].split(":", 1)[1]
            asked.append(path)
            if path in broken:
                return subprocess.CompletedProcess(cmd, 128, b"", b"fatal: unable to read blob object abc")
            if path in files:
                out = files[path]
                return subprocess.CompletedProcess(cmd, 0, out if isinstance(out, bytes) else out.encode(), b"")
            return subprocess.CompletedProcess(
                cmd, 128, b"", ("fatal: path '%s' does not exist in 'main'" % path).encode())
        with mock.patch.object(rb.subprocess, "run", run):
            return rb.findings(changed or [mod("deploy/homepage/a.yaml")], rb.git_reader("main"), ["homepage"])

    def test_module_file_read_error_is_a_finding_not_the_old_folder(self):
        # A1
        out = self.run_findings({self.OLD: self.GOOD}, [".ai/modules/homepage/agent/agent.yaml"])
        self.assertTrue(any(x.startswith("K3 cannot read .ai/modules/homepage/agent/agent.yaml") for x in out), out)
        self.assertNotIn(self.OLD, self.asked)

    def test_undecodable_module_file_is_a_finding_not_a_crash(self):
        out = self.run_findings({self.OLD: self.GOOD, ".ai/modules/homepage/agent/agent.yaml": b"\xff\xfe"})
        self.assertTrue(any(x.startswith("K3 cannot read .ai/modules/homepage/agent/agent.yaml") for x in out), out)
        self.assertNotIn(self.OLD, self.asked)

    def test_platform_service_file_read_error_is_a_finding(self):
        # A2
        out = self.run_findings({self.OLD: self.GOOD}, [".ai/platform/services/homepage/agent/agent.yaml"])
        self.assertTrue(any(x.startswith("K3 cannot read .ai/platform/services/homepage/agent/agent.yaml")
                            for x in out), out)

    def test_failed_read_naming_a_missing_path_is_still_an_error(self):
        # the message alone never proves absence: the tree lookup does
        def run(cmd, **kw):
            if "ls-tree" in cmd:
                return subprocess.CompletedProcess(cmd, 128, b"", b"fatal: bad object")
            return subprocess.CompletedProcess(cmd, 128, b"", b"fatal: path 'x' does not exist in 'main'")
        with mock.patch.object(rb.subprocess, "run", run):
            with self.assertRaises(rb.ReadError):
                rb.git_reader("main")("x")

    def test_unreadable_old_folder_blocks_a_module_addition(self):
        add = {"filename": ".ai/modules/newmod/agent/agent.yaml", "status": "added",
               "patch": "@@ -0,0 +1 @@\n+write_paths: [deploy/newmod/**]\n"}
        base = {".github/CODEOWNERS": CODEOWNERS, "scripts/checks/check_secrets.py": SECRETS}

        def read(path):
            if path == ".ai/cezar/services/newmod/agent.yaml":
                raise rb.ReadError(path + ": not UTF-8")
            return base.get(path)
        out = rb.findings([add], read, ["newmod"])
        self.assertIn("K3 cannot read .ai/cezar/services/newmod/agent.yaml: not UTF-8 at the base", out)

    def test_module_read_error_never_reads_old_folder_for_an_added_module(self):
        add = {"filename": ".ai/modules/homepage/agent/agent.yaml", "status": "added",
               "patch": "@@ -0,0 +1 @@\n+write_paths: [deploy/homepage/**]\n"}
        out = self.run_findings({self.OLD: self.GOOD}, [".ai/modules/homepage/agent/agent.yaml"], [add])
        self.assertTrue(any(x.startswith("K3 cannot read") for x in out), out)
        self.assertNotIn(self.OLD, self.asked)

    def test_missing_path_falls_through_to_next_root(self):
        # A3
        self.assertEqual(self.run_findings({self.OLD: self.GOOD}), [])


class FindingsTest(unittest.TestCase):
    def test_clean_class_b_passes(self):
        files = [mod("deploy/homepage/config/a.yaml"), mod("docs/homepage.md")]
        self.assertEqual(rb.findings(files, reader(), ["homepage"]), [])

    def test_owner_file_and_rename_source(self):
        files = [mod(".claude/settings.json"),
                 mod("docs/a.md", status="renamed", previous_filename="scripts/agent/automerge")]
        out = rb.findings(files, reader(), ["homepage"])
        self.assertIn("K1 owner file (CODEOWNERS): .claude/settings.json", out)
        self.assertIn("K1 owner file (CODEOWNERS): scripts/agent/automerge", out)

    def test_secret_in_added_line_only(self):
        out = rb.findings([mod("deploy/homepage/a.py", "@@ -1 +1 @@\n-old " + TOKEN + "\n+new\n")],
                          reader(), ["homepage"])
        self.assertEqual(out, [])  # a removed token is no new leak
        out = rb.findings([mod("deploy/homepage/a.py", "@@ -0,0 +1 @@\n+t = '%s'\n" % TOKEN)],
                          reader(), ["homepage"])
        self.assertEqual(len(out), 1)
        self.assertTrue(out[0].startswith("K2 github-token value in deploy/homepage/a.py"))
        self.assertNotIn(TOKEN, out[0])

    def test_missing_patch_fails_closed(self):
        out = rb.findings([mod("deploy/homepage/logo.png", patch=None)], reader(), ["homepage"])
        self.assertEqual(out, ["K2 no diff for deploy/homepage/logo.png (binary or too large): "
                               "cannot check for secrets"])

    def blob_findings(self, content):
        """K2 on a file GitHub lists without `patch`, with `gh` answering `content` for its blob."""
        def run(cmd, **kw):
            self.assertEqual(cmd[-1], "repos/{owner}/{repo}/git/blobs/abc123")
            return subprocess.CompletedProcess(cmd, 1 if content is None else 0, content or b"", b"")
        with mock.patch.object(rb.subprocess, "run", run), mock.patch.dict(os.environ, {"AUTOMERGE_GH": "gh"}):
            return rb.findings([mod("deploy/homepage/a.html", patch=None, sha="abc123")],
                               reader(), ["homepage"])

    def test_missing_patch_text_blob_is_scanned(self):
        # HOM-1071 A1: no `patch` for a text file -> K2 reads the head blob and scans it
        self.assertEqual(self.blob_findings(b"<p>ok</p>\n"), [])
        out = self.blob_findings(("<p>%s</p>\n" % TOKEN).encode())
        self.assertEqual(len(out), 1)
        self.assertTrue(out[0].startswith("K2 github-token value in deploy/homepage/a.html"))
        self.assertNotIn(TOKEN, out[0])

    def test_missing_patch_unreadable_blob_fails_closed(self):
        # HOM-1071 A2: binary, non-UTF-8, too large or unreadable blob still refuses
        refusal = ["K2 no diff for deploy/homepage/a.html (binary or too large): "
                   "cannot check for secrets"]
        for content in (b"\x89PNG\0\0", b"\xff\xfe\xfa", b"a" * (1024 * 1024 + 1), None):
            self.assertEqual(self.blob_findings(content), refusal)

    def test_scope_write_paths(self):
        out = rb.findings([mod("deploy/jellyfin/a.yaml"), mod("deploy/homepage/a.yaml")],
                          reader(), ["homepage"])
        self.assertEqual(out, ["K3 no Cezar agent has deploy/jellyfin/a.yaml in write_paths"])

    def test_scope_covers_module_code(self):
        # HOM-1195 A1: .ai/modules/<x>/kod/ is judged like deploy/<x>/, the rename source too
        new, old = ".ai/modules/jellyfin/kod/a.yaml", ".ai/modules/jellyfin/kod/old.yaml"
        moved = mod("deploy/homepage/a.yaml", status="renamed", previous_filename=old)
        self.assertEqual(rb.findings([mod(new), moved], reader(), ["homepage"]),
                         ["K3 no Cezar agent has %s in write_paths" % p for p in (new, old)])

    def test_module_write_paths_cover_its_code(self):
        # HOM-1195 A2
        r = reader(**{".ai/modules": '[{"name": "jellyfin", "type": "dir"}]',
                      ".ai/modules/jellyfin/agent/agent.yaml":
                      "write_paths: [.ai/modules/jellyfin/**]\n"})
        self.assertEqual(rb.findings([mod(".ai/modules/jellyfin/kod/a.yaml")], r, ["homepage"]), [])

    def test_module_files_outside_code_need_no_write_paths(self):
        # HOM-1195 A3
        names = ("card.md", "agent/agent.yaml", "agent/skills/x/SKILL.md", "agent/kod/a", "kodx/a")
        files = [mod(".ai/modules/jellyfin/" + n) for n in names]
        self.assertEqual(rb.findings(files, reader(), ["homepage"]), [])

    def test_block_list_write_paths_fail_closed(self):
        r = reader(**{".ai/cezar/services/homepage/agent.yaml":
                      "write_paths:\n  - deploy/homepage/**\n"})
        out = rb.findings([mod("deploy/homepage/a.yaml")], r, ["homepage"])
        self.assertEqual(out, ["K3 no Cezar agent has deploy/homepage/a.yaml in write_paths"])

    def test_module_file_alone_covers_its_stack(self):
        # HOM-991 A1: a stack with only a module agent file, not in automerge's old-folder list
        r = reader(**{".ai/modules": '[{"name": "spliit", "type": "dir"}]',
                      ".ai/modules/spliit/agent/agent.yaml": "write_paths: [deploy/spliit/**]\n"})
        self.assertEqual(rb.findings([mod("deploy/spliit/a.yaml")], r, ["homepage"]), [])

    def test_module_file_wins_over_old_folder(self):
        # HOM-991 A2: only the old file covers the path; also an unreadable module list fails closed
        for text in ("write_paths: [docs/x.md]\n", "write_paths:\n  - deploy/homepage/**\n"):
            r = reader(**{".ai/modules/homepage/agent/agent.yaml": text})
            self.assertEqual(rb.findings([mod("deploy/homepage/a.yaml")], r, ["homepage"]),
                             ["K3 no Cezar agent has deploy/homepage/a.yaml in write_paths"], text)

    def test_module_of_another_name_found_by_listing(self):
        # HOM-991 A1: automerge passes old folder names only; the API gives a directory as a JSON list
        r = reader(**{".ai/modules": '[{"name": "media", "type": "dir"}]',
                      ".ai/modules/media/agent/agent.yaml": "write_paths: [deploy/spliit/**]\n"})
        self.assertEqual(rb.findings([mod("deploy/spliit/a.yaml")], r, ["homepage"]), [])

    def test_failed_module_read_never_revives_old_folder(self):
        # HOM-991 A2: automerge's reader gives None for a failed fetch too
        r = reader(**{".ai/cezar/services/firefly/agent.yaml": "write_paths: [deploy/firefly/**]\n"})
        self.assertEqual(rb.findings([mod("deploy/firefly/a.yaml")], r, ["firefly"]),
                         ["K3 no Cezar agent has deploy/firefly/a.yaml in write_paths"])

    def test_every_migrated_agent_is_listed(self):
        # HOM-991 A2: a module with an old folder left must never fall back to it
        both = {p.parents[1].name for p in REPO.glob(".ai/modules/*/agent/agent.yaml")
                if (REPO / ".ai/cezar/services" / p.parents[1].name / "agent.yaml").is_file()}
        self.assertEqual(sorted(both - getattr(rb, "MIGRATED", frozenset())), [])

    def test_module_file_beside_platform_only_agent_has_no_old_folder_finding(self):
        # HOM-1110 B5: after T7 a platform-only component has no old folder, so its module file is fine
        base = {".github/CODEOWNERS": CODEOWNERS, "scripts/checks/check_secrets.py": SECRETS,
                ".ai/platform/services/homepage/agent/agent.yaml": AGENT}
        add = {"filename": ".ai/modules/homepage/agent/agent.yaml", "status": "added",
               "patch": "@@ -0,0 +1 @@\n+write_paths: [deploy/homepage/**]\n"}
        self.assertEqual(rb.findings([add], base.get, ["homepage"]), [])

    def test_added_module_file_over_old_folder_needs_migrated(self):
        # HOM-991 A2: the base list decides, so a PR adding a module file next to a live old folder
        # must not pass until MIGRATED names it (second review b: the unit test may not run for it)
        r = reader(**{".ai/cezar/services/newmod/agent.yaml": "write_paths: [deploy/newmod/**]\n"})
        add = {"filename": ".ai/modules/newmod/agent/agent.yaml", "status": "added",
               "patch": "@@ -0,0 +1 @@\n+write_paths: [deploy/newmod/**]\n"}
        self.assertEqual(rb.findings([add], r, ["newmod"]),
                         ["K3 module newmod has an old agent folder but is not in MIGRATED"])
        self.assertEqual(rb.findings([dict(add, status="modified")], r, ["newmod"]), [])
        self.assertEqual(rb.findings([dict(add, status="renamed", previous_filename="docs/x.yaml")], r, ["newmod"]),
                         ["K3 module newmod has an old agent folder but is not in MIGRATED"])

    def test_old_folder_covers_without_module_file(self):
        # HOM-991 A3
        r = reader(**{".ai/modules": '[{"name": "spliit", "type": "dir"}]',
                      ".ai/modules/spliit/agent/agent.yaml": "write_paths: [deploy/spliit/**]\n"})
        files = [mod("deploy/homepage/a.yaml"), mod("deploy/spliit/a.yaml")]
        self.assertEqual(rb.findings(files, r, ["homepage"]), [])

    def test_same_dir_order_as_kontekst(self):
        # HOM-991: K3 mirrors the HOM-928 reader (it reads the base, kontekst the working tree)
        loader = importlib.machinery.SourceFileLoader("kontekst_991", str(HERE / "kontekst"))
        kontekst = importlib.util.module_from_spec(importlib.util.spec_from_loader("kontekst_991", loader))
        loader.exec_module(kontekst)
        # HOM-1127: kontekst reads the platform service root too, in the same order as K3
        self.assertEqual(rb.AGENT_DIRS, kontekst.AGENT_DIRS)
        self.assertEqual(rb.AGENT_DIRS[1], ".ai/platform/services/{}/agent")

    def test_platform_service_file_wins_over_old_folder(self):
        # HOM-1110 A4
        r = reader(**{".ai/platform/services/homepage/agent/agent.yaml": "write_paths: [docs/x.md]\n"})
        self.assertEqual(rb.findings([mod("deploy/homepage/a.yaml")], r, ["homepage"]),
                         ["K3 no Cezar agent has deploy/homepage/a.yaml in write_paths"])

    def test_tree_without_old_folders_loses_no_deploy_coverage(self):
        # HOM-1110 A4: the repo as T7 leaves it, every deploy/ file covered today stays covered
        def read(old):
            def inner(path):
                p = REPO / path
                if not p.is_file() or (not old and path.startswith(".ai/cezar/")):
                    return None
                return p.read_text(encoding="utf-8")
            return inner

        def uncovered(old):
            roots = [d for d in rb.AGENT_DIRS if old or not d.startswith(".ai/cezar/")]
            names = {p.name for d in roots for p in (REPO / d.split("{}")[0]).glob("*")}
            # without MIGRATED shortcuts: `old=True` is the union of every agent file of today
            wp = [w for ws in rb.write_paths(read(old), sorted(names)).values() for w in ws]
            files = subprocess.run(["git", "-C", str(REPO), "ls-files", "deploy"], check=True,
                                   capture_output=True, text=True).stdout.splitlines()
            self.assertTrue(files)
            return {f for f in files if not any(rb.covers(w, f) for w in wp)}

        self.assertEqual(sorted(uncovered(False) - uncovered(True)), [])

    def test_platform_service_copy_matches_old_write_paths(self):
        # HOM-1110: while both exist, a failed read of the new file may fall back to the old one
        for new in REPO.glob(".ai/platform/services/*/agent/agent.yaml"):
            old = REPO / ".ai/cezar/services" / new.parents[1].name / "agent.yaml"
            if old.is_file():
                a, b = (rb.WRITE_RE.search(p.read_text(encoding="utf-8")) for p in (new, old))
                self.assertEqual(a.group(1), b.group(1), new.parents[1].name)

    def test_unreadable_base_rules(self):
        r = reader(**{".github/CODEOWNERS": None, "scripts/checks/check_secrets.py": "x = ("})
        out = rb.findings([mod("docs/a.md")], r, [])
        self.assertIn("K1 cannot read .github/CODEOWNERS at the base", out)
        self.assertIn("K2 cannot load secret_values() from scripts/checks/check_secrets.py at the base", out)

    def test_no_files(self):
        self.assertEqual(rb.findings([], reader(), []), ["K0 the PR changes no files"])


class GitModeTest(unittest.TestCase):
    """The CLI as the `kontrole` step of pr-review-b runs it: rules from the base commit."""
    def git(self, *a):
        return subprocess.run(["git", "-C", str(self.d), *a], check=True, capture_output=True, text=True).stdout

    def write(self, path, text):
        p = self.d / path
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)

    def setUp(self):
        self.d = Path(_mkdtemp())
        self.git("init", "-q", "-b", "main")
        self.git("config", "user.email", "t@example.invalid")
        self.git("config", "user.name", "t")
        self.write(".github/CODEOWNERS", CODEOWNERS)
        self.write("scripts/checks/check_secrets.py", SECRETS)
        self.write(".ai/cezar/services/homepage/agent.yaml", AGENT)
        self.write("deploy/homepage/a.yaml", "a: 1\n")
        self.git("add", "-A")
        self.git("commit", "-qm", "base")
        self.git("checkout", "-qb", "pr")

    def run_cli(self):
        return subprocess.run(["python3", "-I", str(SCRIPT), "--base", "main", "--head", "HEAD"],
                              cwd=self.d, capture_output=True, text=True)

    def commit(self):
        self.git("add", "-A")
        self.git("commit", "-qm", "pr")

    def test_clean_pr_passes(self):
        self.write("deploy/homepage/a.yaml", "a: 2\n")
        self.commit()
        r = self.run_cli()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("1 files, PASS", r.stdout)

    def test_pr_cannot_loosen_its_own_rules(self):
        # The PR frees CODEOWNERS and adds itself to write_paths: the base rules still apply.
        self.write(".github/CODEOWNERS", "")
        self.write(".ai/cezar/services/homepage/agent.yaml", "write_paths: [deploy/**]\n")
        self.write("deploy/other/x.yaml", "k: '%s'\n" % TOKEN)
        self.commit()
        r = self.run_cli()
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("K1 owner file (CODEOWNERS): .github/CODEOWNERS", r.stdout)
        self.assertIn("K2 github-token value in deploy/other/x.yaml", r.stdout)
        self.assertIn("K3 no Cezar agent has deploy/other/x.yaml in write_paths", r.stdout)

    def test_base_without_old_folders_uses_module_files(self):
        # HOM-991 A4: after T7; a module may cover a stack of another name
        shutil.rmtree(self.d / ".ai/cezar")
        self.write(".ai/modules/media/agent/agent.yaml", "write_paths: [deploy/homepage/**]\n")
        self.git("add", "-A")
        self.git("commit", "-qm", "t7")
        self.git("branch", "-f", "main")
        self.write("deploy/homepage/a.yaml", "a: 2\n")
        self.commit()
        r = self.run_cli()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_base_without_old_folders_uses_platform_service_files(self):
        # HOM-1110 A4, git mode
        shutil.rmtree(self.d / ".ai/cezar")
        self.write(".ai/platform/services/homepage/agent/agent.yaml", AGENT)
        self.git("add", "-A")
        self.git("commit", "-qm", "t7")
        self.git("branch", "-f", "main")
        self.write("deploy/homepage/a.yaml", "a: 2\n")
        self.commit()
        r = self.run_cli()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_pr_cannot_add_its_own_module_file(self):
        # HOM-991 A5
        self.write(".ai/modules/other/agent/agent.yaml", "write_paths: [deploy/other/**]\n")
        self.write("deploy/other/x.yaml", "k: 1\n")
        self.commit()
        r = self.run_cli()
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("K3 no Cezar agent has deploy/other/x.yaml in write_paths", r.stdout)

    def test_bad_base_is_usage_error(self):
        r = subprocess.run(["python3", "-I", str(SCRIPT), "--base", "nope"], cwd=self.d,
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 2)

    def test_unusual_names_are_unquoted_and_have_a_patch(self):
        # HOM-1149 A2: a C-quoted name matched no file, so the patch was empty
        names = ["deploy/spliit/ż.yml", 'deploy/spliit/tab\t"q".yml']
        for name in names:
            self.write(name, "k: added\n")
        self.commit()
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(self.d)
        files = rb.git_files("main", "HEAD")
        self.assertCountEqual([f["filename"] for f in files], names)
        for f in files:
            self.assertEqual(rb.added_lines(f["patch"]), "k: added")

    def test_names_starting_with_colon_have_their_own_patch(self):
        # HOM-1150 A1: Git read a leading ":" as pathspec magic: empty patch, or other files' lines
        names = [":x.yml", ":!y", ":(glob)*.md"]
        for name in names + ["a.md"]:
            (self.d / name).write_text("k: %s\n" % name)
        self.commit()
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(self.d)
        patches = {f["filename"]: rb.added_lines(f["patch"]) for f in rb.git_files("main", "HEAD")}
        self.assertEqual(patches, {n: "k: %s" % n for n in names + ["a.md"]})
        # the same names in git_reader: its ls-tree lookup must find them, not die or list nothing
        for name in names:
            with mock.patch.object(rb.subprocess, "run", side_effect=_show_fails(subprocess.run)):
                with self.assertRaises(rb.ReadError, msg=name):
                    rb.git_reader("HEAD")(name)


def _show_fails(real):
    def run(cmd, **kw):
        if "show" in cmd:
            return subprocess.CompletedProcess(cmd, 128, b"", b"broken object")
        return real(cmd, **kw)
    return run


if __name__ == "__main__":
    unittest.main()
