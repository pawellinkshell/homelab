#!/usr/bin/env python3
"""Tests for .ai/platform/engine/pr-flow/kod/recenzja-b, the deterministic checks of the second review (HOM-586)."""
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
REPO = HERE.parents[4]
SCRIPT = HERE / "recenzja-b"
_loader = importlib.machinery.SourceFileLoader("recenzja_b", str(SCRIPT))
_spec = importlib.util.spec_from_loader("recenzja_b", _loader)
rb = importlib.util.module_from_spec(_spec)
_loader.exec_module(rb)

CODEOWNERS = (REPO / ".github/CODEOWNERS").read_text()
SECRETS = (REPO / ".ai/platform/engine/checks/kod/check_secrets.py").read_text()
AGENT = "name: homepage\nwrite_paths: [deploy/homepage/**, docs/homepage.md]\n"
TOKEN = "ghp_" + "A1b2" * 10


def reader(**extra):
    base = {".github/CODEOWNERS": CODEOWNERS, ".ai/platform/engine/checks/kod/check_secrets.py": SECRETS,
            ".ai/platform/services/homepage/agent/agent.yaml": AGENT}
    base.update(extra)
    return lambda path: base.get(path)


def mod(name, patch="@@ -1 +1 @@\n+ok\n", **kw):
    return {"filename": name, "status": "modified", "patch": patch, **kw}


_stosy_spec = importlib.util.spec_from_file_location(
    "stosy", Path(__file__).resolve().parents[5] / ".ai/platform/services/smoke/kod/stosy.py")
stosy = importlib.util.module_from_spec(_stosy_spec)
_stosy_spec.loader.exec_module(stosy)

def agent(*paths):
    return reader(**{".ai/modules/homepage/agent/agent.yaml": "write_paths: [%s]\n" % ", ".join(paths)})


class DomainStacks(unittest.TestCase):
    """HOM-2150: a stack of a domain and the generated wiring files of a stack."""
    WIRING = ".ai/domains/_spiecie/homepage/docker-compose.override.yml"
    DOMAIN = ".ai/domains/obieg/kod/docker-compose.yml"

    def k3(self, path, *write_paths):
        return [x for x in rb.findings([mod(path)], agent(*write_paths), ["homepage"]) if x.startswith("K3")]

    def test_a1_domain_code(self):
        self.assertEqual(rb.stack_of(self.DOMAIN), "obieg")
        self.assertEqual(self.k3(self.DOMAIN, "deploy/homepage/**"),
                         ["K3 no agent has %s in write_paths" % self.DOMAIN])
        self.assertEqual(self.k3(self.DOMAIN, ".ai/domains/obieg/kod/**"), [])

    def test_a2_wiring_file_is_judged_as_its_stack(self):
        self.assertEqual(rb.stack_of(self.WIRING), "homepage")
        # the generator writes it: the caretaker of the stack needs no wider write_paths
        self.assertEqual(self.k3(self.WIRING, ".ai/modules/homepage/kod/**"), [])
        self.assertEqual(self.k3(self.WIRING, ".ai/modules/other/kod/**"),
                         ["K3 no agent has %s in write_paths" % self.WIRING])
        self.assertIsNone(rb.stack_of(".ai/domains/_spiecie/x.json"))

    def test_move_to_domain_code_is_a_stack_move(self):
        moved = {"filename": self.DOMAIN, "previous_filename": "deploy/obieg/docker-compose.yml",
                 "status": "renamed", "changes": 0, "same_entry": True}
        self.assertTrue(rb.stack_move(moved))
        self.assertFalse(rb.stack_move(dict(moved, filename=".ai/domains/_spiecie/obieg/docker-compose.yml")))

    def test_a3_every_root_of_korzenie_is_known(self):
        def unknown(roots):
            return [r for r in roots if rb.stack_of(r.format(x="probe") + "/f.yml") != "probe"]
        self.assertEqual(unknown(stosy.KORZENIE), [], "recenzja-b does not know these roots of stosy.py KORZENIE")
        self.assertEqual(unknown([".ai/nowy/{x}/kod"]), [".ai/nowy/{x}/kod"])


class CodeownersTest(unittest.TestCase):
    """The repo's own CODEOWNERS, matched as GitHub does (last match wins)."""
    def owned(self, path):
        return rb.owned(rb.codeowners_rules(CODEOWNERS), path)

    def test_owner_paths(self):
        for p in ("CLAUDE.md", "deploy/x/CLAUDE.md", ".claude/hooks/a.py", "a/.claude/b",
                  ".github/workflows/x.yml", "scripts/agent/automerge",
                  "scripts/agent/test_automerge.py", "scripts/agent/klasy.json",
                  "scripts/checks/check_okf.py", ".ai/platform/engine/bramka/kod/x.py", "renovate.json"):
            self.assertTrue(self.owned(p), p)

    def test_free_paths(self):
        for p in ("docs/x.md", "README.md", ".ai/okf/pr-review.md", ".ai/platform/services/a/agent/card.md",
                  ".ai/platform/services/a/agent/events.yaml", ".ai/platform/engine/pr-flow/kod/test_pr_review.py",
                  "deploy/homepage/config/settings.yaml", ".ai/platform/services/audit/kod/x.py"):
            self.assertFalse(self.owned(p), p)

    def test_policies_owned_agent_yaml_free(self):
        # HOM-584: agent folders are class A, owner policies stay owned
        self.assertFalse(self.owned(".ai/platform/services/a/agent/agent.yaml"))
        self.assertTrue(self.owned(".ai/okf/policies/x.md"))


class GitReadErrorTest(unittest.TestCase):
    """HOM-1133: git_reader tells "path not in tree" from any other `git show` error."""
    OLD = ".ai/platform/services/homepage/agent/agent.yaml"  # HOM-1137: the root after the module
    GOOD = "write_paths: [deploy/homepage/**]\n"

    def run_findings(self, files, broken=(), changed=None):
        asked = self.asked = []
        files = dict(files, **{".github/CODEOWNERS": CODEOWNERS, ".ai/platform/engine/checks/kod/check_secrets.py": SECRETS})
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
        out = self.run_findings({}, [self.OLD])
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

    def test_unreadable_platform_file_blocks_a_module_addition(self):
        add = {"filename": ".ai/modules/newmod/agent/agent.yaml", "status": "added",
               "patch": "@@ -0,0 +1 @@\n+write_paths: [deploy/newmod/**]\n"}
        base = {".github/CODEOWNERS": CODEOWNERS, ".ai/platform/engine/checks/kod/check_secrets.py": SECRETS}

        def read(path):
            if path == ".ai/platform/services/newmod/agent/agent.yaml":
                raise rb.ReadError(path + ": not UTF-8")
            return base.get(path)
        out = rb.findings([add], read, ["newmod"])
        self.assertIn("K3 cannot read .ai/platform/services/newmod/agent/agent.yaml: not UTF-8 at the base", out)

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

    def test_patch_split_only_on_newline(self):
        # HOM-2132: splitlines() also breaks on \x0c, \x1c, \u2028 ..., moving the token off the "+" line
        for sep in ("\x0c", "\x1c", "\u2028", "\x85"):
            out = rb.findings([mod("deploy/homepage/a.py", "@@ -0,0 +1 @@\n+a%s%s\n" % (sep, TOKEN))],
                              reader(), ["homepage"])
            self.assertEqual(len(out), 1, repr(sep))
            self.assertTrue(out[0].startswith("K2 github-token value in deploy/homepage/a.py"))
        # CRLF patches give the same result as before: clean stays clean, a token is still found
        crlf = "@@ -1 +1,2 @@\r\n-old\r\n+x = 1\r\n+y = 'z'\r\n"
        self.assertEqual(rb.added_lines(crlf), "x = 1\ny = 'z'")
        self.assertEqual(rb.findings([mod("deploy/homepage/a.py", crlf)], reader(), ["homepage"]), [])
        out = rb.findings([mod("deploy/homepage/a.py", "@@ -0,0 +1 @@\r\n+t = '%s'\r\n" % TOKEN)],
                          reader(), ["homepage"])
        self.assertEqual(len(out), 1)

    def test_missing_patch_fails_closed(self):
        out = rb.findings([mod("deploy/homepage/logo.png", patch=None)], reader(), ["homepage"])
        self.assertEqual(out, ["K2 no diff for deploy/homepage/logo.png (binary or too large): "
                               "cannot check for secrets"])

    def test_empty_variable_does_not_take_the_next_line_as_value(self):
        # HOM-2078 A1: lines are scanned one by one, as check_secrets.file_findings() does
        patch = "@@ -0,0 +1,2 @@\n+X_PASSWORD" + "=\n+MINIO_ROOT_USER2=minio\n"  # split: the old K2 reads this line as a value
        self.assertEqual(rb.findings([mod("deploy/homepage/a.env.example", patch)], reader(), ["homepage"]), [])

    def test_token_and_assignment_in_one_line_still_hit(self):
        # HOM-2078 A2
        value = "a1b2c3d4" * 3
        for line, rule in (("t = '%s'" % TOKEN, "github-token"), ("API_TOKEN=" + value, "assignment")):
            out = rb.findings([mod("deploy/homepage/a.py", "@@ -0,0 +1 @@\n+%s\n" % line)], reader(), ["homepage"])
            self.assertEqual(len(out), 1, line)
            self.assertTrue(out[0].startswith("K2 %s value in deploy/homepage/a.py" % rule), out)

    def blob_findings(self, content, **entry):
        """K2 on a file GitHub lists without `patch`, with `gh` answering `content` for its blob."""
        def run(cmd, **kw):
            self.assertEqual(cmd[-1], "repos/{owner}/{repo}/git/blobs/abc123")
            return subprocess.CompletedProcess(cmd, 1 if content is None else 0, content or b"", b"")
        with mock.patch.object(rb.subprocess, "run", run), mock.patch.dict(os.environ, {"AUTOMERGE_GH": "gh"}):
            return rb.findings([mod("deploy/homepage/a.html", patch=None, sha="abc123", **entry)],
                               reader(), ["homepage"])

    def test_changed_move_without_patch_is_scanned(self):
        # HOM-1084 A1: a move that changed the content reads the head blob, or refuses
        moved = {"status": "renamed", "previous_filename": "deploy/homepage/b.html", "changes": 3}
        out = self.blob_findings(("<p>%s</p>\n" % TOKEN).encode(), **moved)
        self.assertEqual(len(out), 1)
        self.assertTrue(out[0].startswith("K2 github-token value in deploy/homepage/a.html"))
        self.assertEqual(self.blob_findings(None, **moved),
                         ["K2 no diff for deploy/homepage/a.html (binary or too large): cannot check for secrets"])

    def test_clean_move_without_patch_passes(self):
        # HOM-1084 A2: same mode and blob as the source (git mode marker or GitHub trees), no blob read
        moved = mod("deploy/homepage/a.png", status="renamed", previous_filename="deploy/homepage/b.png",
                    patch=None, changes=0, sha="abc123")
        with mock.patch.object(rb.subprocess, "run", side_effect=AssertionError("blob read")):
            self.assertEqual(rb.findings([dict(moved, same_entry=True)], reader(), ["homepage"]), [])
            with mock.patch.object(rb, "gh_same_entry", return_value=True):
                self.assertEqual(rb.findings([moved], reader(), ["homepage"]), [])

    def test_move_with_changes_0_but_another_blob_is_scanned(self):
        # HOM-1084 A1: GitHub counts lines, so a changed binary can show changes 0
        moved = {"status": "renamed", "previous_filename": "deploy/homepage/b.html", "changes": 0}
        self.assertEqual(self.blob_findings(b"\x89PNG\x01", **moved),
                         ["K2 no diff for deploy/homepage/a.html (binary or too large): cannot check for secrets"])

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

    def test_missing_patch_control_bytes_refuse(self):
        # HOM-1089 A1: valid UTF-8 without NUL but with control bytes (a raw PGM) is binary
        self.assertEqual(self.blob_findings(b"P5\n2 2\n255\n\x01\x02\x7f\x03"),
                         ["K2 no diff for deploy/homepage/a.html (binary or too large): "
                          "cannot check for secrets"])
        # text with tab, form feed, CR and an ANSI colour is still text
        self.assertEqual(self.blob_findings(b"a\tb\x0c\r\n\x1b[1mc\n"), [])

    def test_unit_agent_write_paths(self):  # HOM-1794 A2: agent/ next to an engine or compute card
        read = reader(**{".ai/platform/engine/bramka/agent/agent.yaml": "write_paths: [a/**]\n",
                         ".ai/infra/compute/docker/agent/agent.yaml": "write_paths: [b/**]\n"})
        self.assertEqual(rb.write_paths(read, ["bramka", "docker"]), {"bramka": ["a/**"], "docker": ["b/**"]})

    def test_scope_write_paths(self):
        out = rb.findings([mod("deploy/jellyfin/a.yaml"), mod("deploy/homepage/a.yaml")],
                          reader(), ["homepage"])
        self.assertEqual(out, ["K3 no agent has deploy/jellyfin/a.yaml in write_paths"])

    def test_scope_covers_module_code(self):
        # HOM-1195 A1: .ai/modules/<x>/kod/ is judged like deploy/<x>/, the rename source too
        new, old = ".ai/modules/jellyfin/kod/a.yaml", ".ai/modules/jellyfin/kod/old.yaml"
        moved = mod("deploy/homepage/a.yaml", status="renamed", previous_filename=old)
        self.assertEqual(rb.findings([mod(new), moved], reader(), ["homepage"]),
                         ["K3 no agent has %s in write_paths" % p for p in (new, old)])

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

    JEV = ".ai/platform/engine/jev/kod/"

    def test_jev_measurement_data_needs_no_write_paths(self):  # HOM-2052 A1
        data = mod(self.JEV + "data/x.jsonl")
        moved = mod(self.JEV + "data/y.jsonl", status="renamed", previous_filename=data["filename"])
        self.assertEqual(rb.findings([data, moved], reader(), ["homepage"]), [])

    def test_other_jev_files_still_need_write_paths(self):  # HOM-2052 A2, A3
        data = mod(self.JEV + "data/x.jsonl")
        for name in ("measure.py", "data/x.py", "data/x.json", "data/sub/x.jsonl", "data/x.jsonl.py", "data/x.jsonl\n",
                     "data/.jsonl", "results/x.jsonl", "x.jsonl"):
            miss = ["K3 no agent has %s in write_paths" % (self.JEV + name)]
            self.assertEqual(rb.findings([data, mod(self.JEV + name)], reader(), ["homepage"]), miss)
            moved = dict(data, status="renamed", previous_filename=self.JEV + name)
            self.assertEqual(rb.findings([moved], reader(), ["homepage"]), miss)
        other = ".ai/platform/engine/tokens/kod/data/x.jsonl"
        self.assertEqual(rb.findings([mod(other)], reader(), ["homepage"]), ["K3 no agent has %s in write_paths" % other])

    def test_a_clean_stack_move_to_jev_data_is_judged_by_its_source(self):  # HOM-2052 A3: the target is not judged
        moved = mod(self.JEV + "data/x.jsonl", status="renamed", previous_filename="deploy/jev/x.py")
        with mock.patch.object(rb, "content_free", return_value=True):
            self.assertTrue(rb.stack_move(moved))
            self.assertEqual(rb.findings([moved], reader(), ["homepage"]), ["K3 no agent has deploy/jev/x.py in write_paths"])

    def test_jev_measurement_data_keeps_owner_and_secret_checks(self):  # HOM-2052 A4
        data = self.JEV + "data/x.jsonl"
        out = rb.findings([mod(data, "@@ -1 +1 @@\n+%s\n" % TOKEN)], reader(), ["homepage"])
        self.assertEqual([x.split(" in ")[0].split()[0] for x in out], ["K2"], out)
        self.assertNotIn(TOKEN, out[0])
        owners = CODEOWNERS + "\n/%s @owner\n" % data
        self.assertEqual(rb.findings([mod(data)], reader(**{".github/CODEOWNERS": owners}), ["homepage"]),
                         ["K1 owner file (CODEOWNERS): %s" % data])

    def test_jev_data_pattern_is_the_one_of_stage_2(self):  # HOM-2052: both files run alone, so each has its copy
        line = [x for x in SCRIPT.read_text().splitlines() if x.startswith("JEV_DATA = ")]
        self.assertEqual(len(line), 1)
        self.assertIn(line[0], (HERE / "etap2").read_text().splitlines())

    def test_live_agents_cover_audit_and_kontekst_test(self):  # HOM-2024 A1, live agent.yaml files
        root = HERE.parents[4]
        wp = rb.write_paths(lambda p: (root / p).read_text() if (root / p).is_file() else None,
                            ["homepage", "claude-code", "langfuse"])
        def covered(path):
            return any(rb.covers(w, path) for ws in wp.values() for w in ws)
        self.assertTrue(covered(".ai/platform/services/audit/kod/deployments.py"))
        # HOM-2242 A1: the owner's consent of 2027-01-02 replaces the HOM-2024 A2 exception
        files = [p.relative_to(root).as_posix() for p in (root / ".ai/platform/engine/handoff/kod").iterdir() if p.is_file()]
        self.assertIn(".ai/platform/engine/handoff/kod/kontekst", files)
        for path in files:
            self.assertEqual([n for n, ws in wp.items() if any(rb.covers(w, path) for w in ws)], ["claude-code"], path)
        self.assertFalse(covered(".ai/platform/engine/handoff/module.yaml"))
        self.assertFalse(covered(".ai/platform/engine/checks/kod/matrix.py"))
        self.assertTrue(covered(".ai/platform/engine/langfuse/kod/langfuse-import"))  # HOM-2081 A1

    def test_live_agent_covers_the_domain_stack(self):  # HOM-2177 A3, live agent.yaml files
        root = HERE.parents[4]
        names = sorted(p.parents[1].name for d in rb.AGENT_DIRS for p in root.glob(d.format("*") + "/agent.yaml"))
        base = {".github/CODEOWNERS": CODEOWNERS, ".ai/platform/engine/checks/kod/check_secrets.py": SECRETS}
        def read(p):
            return base.get(p) or ((root / p).read_text() if (root / p).is_file() else None)
        def k3(path):
            return [x for x in rb.findings([mod(path)], read, names) if x.startswith("K3")]
        self.assertEqual(k3(".ai/domains/papers-and-money/kod/docker-compose.yml"), [])
        self.assertEqual(k3(".ai/domains/_spiecie/papers-and-money/docker-compose.override.yml"), [])
        wp = rb.write_paths(read, names)  # no other agent gains the path, and the domain covers its code only
        self.assertEqual([n for n in names for w in wp.get(n, [])
                          if rb.covers(w, ".ai/domains/papers-and-money/kod/docker-compose.yml")], ["papers-and-money"])
        self.assertEqual(wp["papers-and-money"], [".ai/domains/papers-and-money/kod/**"])
        for outside in (".ai/domains/obieg/kod/docker-compose.yml", ".ai/domains/_spiecie/obieg/x.json"):
            self.assertEqual(k3(outside), ["K3 no agent has %s in write_paths" % outside])

    def test_block_list_write_paths_fail_closed(self):
        r = reader(**{".ai/platform/services/homepage/agent/agent.yaml":
                      "write_paths:\n  - deploy/homepage/**\n"})
        out = rb.findings([mod("deploy/homepage/a.yaml")], r, ["homepage"])
        self.assertEqual(out, ["K3 no agent has deploy/homepage/a.yaml in write_paths"])

    def test_module_file_alone_covers_its_stack(self):
        # HOM-991 A1: a stack with only a module agent file, not in automerge's old-folder list
        r = reader(**{".ai/modules": '[{"name": "spliit", "type": "dir"}]',
                      ".ai/modules/spliit/agent/agent.yaml": "write_paths: [deploy/spliit/**]\n"})
        self.assertEqual(rb.findings([mod("deploy/spliit/a.yaml")], r, ["homepage"]), [])

    def test_module_file_wins_over_platform_folder(self):
        # HOM-991 A2: only the platform file covers the path; also an unreadable module list fails closed
        for text in ("write_paths: [docs/x.md]\n", "write_paths:\n  - deploy/homepage/**\n"):
            r = reader(**{".ai/modules/homepage/agent/agent.yaml": text})
            self.assertEqual(rb.findings([mod("deploy/homepage/a.yaml")], r, ["homepage"]),
                             ["K3 no agent has deploy/homepage/a.yaml in write_paths"], text)

    def test_module_of_another_name_found_by_listing(self):
        # HOM-991 A1: automerge passes old folder names only; the API gives a directory as a JSON list
        r = reader(**{".ai/modules": '[{"name": "media", "type": "dir"}]',
                      ".ai/modules/media/agent/agent.yaml": "write_paths: [deploy/spliit/**]\n"})
        self.assertEqual(rb.findings([mod("deploy/spliit/a.yaml")], r, ["homepage"]), [])

    def test_module_file_beside_platform_only_agent_has_no_old_folder_finding(self):
        # HOM-1110 B5: after T7 a platform-only component has no old folder, so its module file is fine
        base = {".github/CODEOWNERS": CODEOWNERS, ".ai/platform/engine/checks/kod/check_secrets.py": SECRETS,
                ".ai/platform/services/homepage/agent/agent.yaml": AGENT}
        add = {"filename": ".ai/modules/homepage/agent/agent.yaml", "status": "added",
               "patch": "@@ -0,0 +1 @@\n+write_paths: [deploy/homepage/**]\n"}
        self.assertEqual(rb.findings([add], base.get, ["homepage"]), [])

    def test_platform_folder_covers_without_module_file(self):
        # HOM-991 A3
        r = reader(**{".ai/modules": '[{"name": "spliit", "type": "dir"}]',
                      ".ai/modules/spliit/agent/agent.yaml": "write_paths: [deploy/spliit/**]\n"})
        files = [mod("deploy/homepage/a.yaml"), mod("deploy/spliit/a.yaml")]
        self.assertEqual(rb.findings(files, r, ["homepage"]), [])

    def test_same_dir_order_as_kontekst(self):
        # HOM-991: K3 mirrors the HOM-928 reader (it reads the base, kontekst the working tree)
        loader = importlib.machinery.SourceFileLoader("kontekst_991", str(HERE.parents[4] / ".ai/platform/engine/handoff/kod/kontekst"))
        kontekst = importlib.util.module_from_spec(importlib.util.spec_from_loader("kontekst_991", loader))
        loader.exec_module(kontekst)
        # HOM-1127: kontekst reads the platform service root too, in the same order as K3
        self.assertEqual(kontekst.AGENT_DIRS[-1], ".ai/platform/services/{}/agent")
        # HOM-2177: the write scope of domain code is for K3 only, no session gets it
        self.assertEqual(rb.AGENT_DIRS, (*kontekst.AGENT_DIRS, ".ai/domains/{}/agent"))

    def test_platform_service_file_alone_decides(self):
        # HOM-1110 A4, HOM-1137: its narrower write_paths are all K3 reads
        r = reader(**{".ai/platform/services/homepage/agent/agent.yaml": "write_paths: [docs/x.md]\n"})
        self.assertEqual(rb.findings([mod("deploy/homepage/a.yaml")], r, ["homepage"]),
                         ["K3 no agent has deploy/homepage/a.yaml in write_paths"])

    def test_unreadable_base_rules(self):
        r = reader(**{".github/CODEOWNERS": None, ".ai/platform/engine/checks/kod/check_secrets.py": "x = ("})
        out = rb.findings([mod("docs/a.md")], r, [])
        self.assertIn("K1 cannot read .github/CODEOWNERS at the base", out)
        self.assertIn("K2 cannot load secret_values() from %s at the base" % rb.SECRETS, out)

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
        self.write(".ai/platform/engine/checks/kod/check_secrets.py", SECRETS)
        self.write(".ai/platform/services/homepage/agent/agent.yaml", AGENT)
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

    def test_token_after_lone_cr_is_found(self):
        # HOM-2132: git output read as text turned the lone CR into LF and hid the token
        (self.d / "deploy/homepage/a.yaml").write_bytes(("a: 1\r" + TOKEN + "\n").encode())
        self.commit()
        r = self.run_cli()
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("K2 github-token value in deploy/homepage/a.yaml", r.stdout)

    def test_pr_cannot_loosen_its_own_rules(self):
        # The PR frees CODEOWNERS and adds itself to write_paths: the base rules still apply.
        self.write(".github/CODEOWNERS", "")
        self.write(".ai/platform/services/homepage/agent/agent.yaml", "write_paths: [deploy/**]\n")
        self.write("deploy/other/x.yaml", "k: '%s'\n" % TOKEN)
        self.commit()
        r = self.run_cli()
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("K1 owner file (CODEOWNERS): .github/CODEOWNERS", r.stdout)
        self.assertIn("K2 github-token value in deploy/other/x.yaml", r.stdout)
        self.assertIn("K3 no agent has deploy/other/x.yaml in write_paths", r.stdout)

    def test_base_without_old_folders_uses_module_files(self):
        # HOM-991 A4: no platform file for homepage; a module may cover a stack of another name
        shutil.rmtree(self.d / ".ai/platform/services")
        self.write(".ai/modules/media/agent/agent.yaml", "write_paths: [deploy/homepage/**]\n")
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
        self.assertIn("K3 no agent has deploy/other/x.yaml in write_paths", r.stdout)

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
