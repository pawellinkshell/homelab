#!/usr/bin/env python3
"""Tests of .ai/platform/engine/orca/kod/homelab-repo-sync (HOM-1523): interrupted fast-forward and silent stall;
HOM-1597: one-time removal of an old root copy (fake systemctl, files under a temp root).
Each test runs the script as the current user on a throwaway clone with a bare origin, never
on /home/dev/homelab. Linux only. Run: python3 .ai/platform/engine/orca/kod/test_repo_sync.py"""
import os
import shutil
import subprocess
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(HERE, "homelab-repo-sync")
GIT_ENV = {"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t", "GIT_COMMITTER_NAME": "t",
           "GIT_COMMITTER_EMAIL": "t@t", "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}


class RepoSync(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.root, True)
        self.env = dict(os.environ, **GIT_ENV)
        origin, self.clone, self.state = (os.path.join(self.root, d) for d in ("origin.git", "clone", "state"))
        os.mkdir(self.state)
        self.git(self.root, "init", "-q", "--bare", "-b", "main", origin)
        self.git(self.root, "clone", "-q", origin, self.clone)
        self.write("f", "a\n")
        self.git(self.clone, "add", "f")
        self.git(self.clone, "commit", "-qm", "A")
        self.git(self.clone, "push", "-q", "origin", "main")
        self.a = self.rev("HEAD")
        self.write("f", "b\n")
        self.git(self.clone, "commit", "-qam", "B")
        self.git(self.clone, "push", "-q", "origin", "main")
        self.b = self.rev("HEAD")
        self.git(self.clone, "reset", "-q", "--hard", self.a)  # clone one commit behind origin/main
        self.old, self.bin = os.path.join(self.root, "old"), os.path.join(self.root, "bin")
        self.hostop = os.path.join(self.root, "hostop.py")  # HOM-1571: never /usr/local/lib
        self.gate = os.path.join(self.root, "jev-gate")
        self.etc = os.path.join(self.root, "etc")  # HOM-1798: never the host's /etc
        os.mkdir(self.gate)
        os.mkdir(self.old)
        os.mkdir(self.bin)
        fake = os.path.join(self.bin, "systemctl")
        with open(fake, "w") as f:
            f.write('#!/bin/sh\necho "$*" >> "%s"\n' % os.path.join(self.root, "systemctl.log"))
        os.chmod(fake, 0o755)

    def git(self, cwd, *args):
        r = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, env=self.env)
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout.strip()

    def rev(self, ref):
        return self.git(self.clone, "rev-parse", ref)

    def write(self, name, text):
        with open(os.path.join(self.clone, name), "w") as f:
            f.write(text)

    def run_sync(self):
        # never the real MCP registration in ~dev, never the host's /etc or a real systemctl
        env = dict(self.env, HOMELAB_REPO_SYNC_REPO=self.clone, HOMELAB_REPO_SYNC_STATE=self.state,
                   HOMELAB_REPO_SYNC_MCP="true", HOMELAB_REPO_SYNC_OLD_ROOT=self.old,
                   HOMELAB_REPO_SYNC_HOSTOP=self.hostop, HOMELAB_REPO_SYNC_GATE_DIR=self.gate,
                   HOMELAB_REPO_SYNC_ETC=self.etc,
                   PATH=self.bin + os.pathsep + os.environ["PATH"])
        return subprocess.run(["sh", SCRIPT], capture_output=True, text=True, env=env, timeout=60)

    def systemctl_calls(self):
        try:
            with open(os.path.join(self.root, "systemctl.log")) as f:
                return f.read().splitlines()
        except FileNotFoundError:
            return []

    def test_clean_clone_is_fast_forwarded(self):
        r = self.run_sync()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self.rev("HEAD"), self.b)

    def test_interrupted_fast_forward_is_finished(self):
        # what HOM-1521 found: index and files at B, HEAD left at A (HEAD.lock held during the ff)
        self.git(self.clone, "read-tree", "-m", "-u", self.b)
        self.assertEqual(self.rev("HEAD"), self.a)
        r = self.run_sync()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("Interrupted fast-forward", r.stdout)
        self.assertNotIn("local changes", r.stdout)
        self.assertEqual(self.rev("HEAD"), self.b)
        self.assertEqual(self.git(self.clone, "status", "--porcelain", "--untracked-files=no"), "")

    def test_interrupted_fast_forward_with_held_lock_fails_the_unit(self):
        self.git(self.clone, "read-tree", "-m", "-u", self.b)
        open(os.path.join(self.clone, ".git", "HEAD.lock"), "w").close()
        r = self.run_sync()
        self.assertNotEqual(r.returncode, 0, r.stdout)
        self.assertEqual(self.rev("HEAD"), self.a)

    def test_real_local_change_is_skipped_then_fails_after_12_runs(self):
        self.write("f", "edit by an agent\n")
        for i in range(12):
            r = self.run_sync()
            self.assertEqual(r.returncode, 0, "run %d: %s" % (i + 1, r.stdout + r.stderr))
            self.assertIn("Skip: clone has local changes", r.stdout)
        r = self.run_sync()
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("Stall: 13 runs skipped in a row", r.stdout)
        self.assertEqual(self.rev("HEAD"), self.a)  # the edit is never touched
        with open(os.path.join(self.clone, "f")) as f:
            self.assertEqual(f.read(), "edit by an agent\n")

    def test_failed_fetch_is_skipped_then_fails_after_12_runs(self):
        # HOM-1555: one DNS hiccup must not turn the smoke check red
        origin = self.git(self.clone, "remote", "get-url", "origin")
        self.git(self.clone, "remote", "set-url", "origin", os.path.join(self.root, "missing.git"))
        for i in range(12):
            r = self.run_sync()
            self.assertEqual(r.returncode, 0, "run %d: %s" % (i + 1, r.stdout + r.stderr))
            self.assertIn("Skip: git fetch failed", r.stdout)
        r = self.run_sync()
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("Stall: 13 runs skipped in a row", r.stdout)
        self.assertEqual(self.rev("HEAD"), self.a)
        self.git(self.clone, "remote", "set-url", "origin", origin)
        self.assertEqual(self.run_sync().returncode, 0)
        self.assertEqual(self.rev("HEAD"), self.b)
        with open(os.path.join(self.state, "skips")) as f:
            self.assertEqual(f.read().strip(), "0")

    def test_unstaged_change_on_top_of_interrupted_ff_is_not_reset(self):
        self.git(self.clone, "read-tree", "-m", "-u", self.b)
        self.write("f", "edit by an agent\n")
        r = self.run_sync()
        self.assertIn("Skip: clone has local changes", r.stdout)
        self.assertEqual(self.rev("HEAD"), self.a)

    def test_successful_run_resets_the_counter(self):
        self.write("f", "edit\n")
        for _ in range(12):
            self.run_sync()
        self.git(self.clone, "checkout", "-q", "--", "f")
        self.assertEqual(self.run_sync().returncode, 0)
        self.write("f", "edit again\n")
        r = self.run_sync()
        self.assertEqual(r.returncode, 0, r.stdout)
        self.assertIn("(1 in a row)", r.stdout)

    def old_file(self, path):
        full = os.path.join(self.old, path)
        os.makedirs(os.path.dirname(full), exist_ok=True)
        open(full, "w").close()
        return full

    def test_old_triage_copy_is_removed_once(self):
        # HOM-1597: the root copy of the removed Jev triage step goes, no systemctl call
        old = self.old_file("usr/local/lib/jev-gate/triage.py")
        keep = self.old_file("usr/local/lib/jev-gate/gate.py")
        r = self.run_sync()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertFalse(os.path.exists(old))
        self.assertTrue(os.path.exists(keep))
        self.assertIn("triage.py", r.stdout)
        self.assertEqual(self.systemctl_calls(), [])
        r = self.run_sync()
        self.assertNotIn("Removed", r.stdout)

    def test_clean_host_calls_no_systemctl(self):
        self.assertEqual(self.run_sync().returncode, 0)
        self.assertEqual(self.systemctl_calls(), [])

    def hostop_on_main(self, path):
        # HOM-1571: origin/main carries hostop.py at <path>; the installed copy already equals it,
        # so the sync stays silent when it reads that path and says "missing" when it reads another
        self.git(self.clone, "reset", "-q", "--hard", self.b)
        full = os.path.join(self.clone, path)
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, "w") as f:
            f.write("checker\n")
        self.git(self.clone, "add", path)
        self.git(self.clone, "commit", "-qm", "hostop")
        self.git(self.clone, "push", "-q", "origin", "HEAD:main")
        self.git(self.clone, "reset", "-q", "--hard", self.a)
        with open(self.hostop, "w") as f:
            f.write("checker\n")

    def test_hostop_comes_from_the_new_path(self):
        self.hostop_on_main(".ai/orca/host-op/hostop.py")
        r = self.run_sync()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertNotIn("hostop.py missing", r.stdout)

    def gate_on_main(self, files, installed):
        # HOM-1786: as above: a file equal to the installed copy keeps the sync silent
        self.git(self.clone, "reset", "-q", "--hard", self.b)
        for path, text in files.items():
            full = os.path.join(self.clone, path)
            os.makedirs(os.path.dirname(full), exist_ok=True)
            with open(full, "w") as f:
                f.write(text)
            self.git(self.clone, "add", path)
        self.git(self.clone, "commit", "-qm", "gate", "--allow-empty")
        self.git(self.clone, "push", "-q", "origin", "HEAD:main")
        self.git(self.clone, "reset", "-q", "--hard", self.a)
        for name in ("jev.py", "gate.py"):
            with open(os.path.join(self.gate, name), "w") as f:
                f.write(installed)

    def test_gate_comes_from_either_path(self):
        old, new = "scripts/jev/", ".ai/platform/engine/jev/kod/"
        for case, files in (("old", {old: "gate\n"}), ("new", {new: "gate\n"}),
                            ("both", {old: "stale\n", new: "gate\n"})):
            with self.subTest(case):
                self.git(self.clone, "push", "-qf", "origin", f"{self.b}:main")
                self.gate_on_main({d + n: t for d, t in files.items() for n in ("jev.py", "gate.py")}, "gate\n")
                r = self.run_sync()
                self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
                self.assertNotIn("jev.py missing", r.stdout)
                self.assertNotIn("gate.py missing", r.stdout)
                self.assertNotIn(f"Installed {self.gate}", r.stdout)

    def test_gate_missing_in_main_keeps_the_installed_copy(self):
        self.gate_on_main({}, "gate\n")
        r = self.run_sync()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("jev.py missing", r.stdout)
        for name in ("jev.py", "gate.py"):
            with open(os.path.join(self.gate, name)) as f:
                self.assertEqual(f.read(), "gate\n")

    # HOM-1798: (new path, old path, installed path under etc) of the managed settings
    MANAGED = ((".ai/platform/engine/claude-code/kod/managed-settings.d/10-wspolne.json",
                "deploy/claude-code/managed-settings.d/10-wspolne.json",
                "claude-code/managed-settings.d/10-wspolne.json"),
               (".ai/platform/engine/orca/kod/claude-managed-settings.json",
                "deploy/orca/claude-managed-settings.json", "claude-code/managed-settings.json"),
               (".ai/platform/engine/orca/kod/codex-requirements.toml",
                "deploy/orca/codex-requirements.toml", "codex/requirements.toml"),
               (".ai/platform/engine/orca/kod/codex-managed-config.toml",
                "deploy/orca/codex-managed-config.toml", "codex/managed_config.toml"))

    def installed(self, rel):
        with open(os.path.join(self.etc, rel)) as f:
            return f.read()

    def test_managed_settings_come_from_either_path(self):
        for case in ("old", "new", "both"):
            with self.subTest(case):
                self.git(self.clone, "push", "-qf", "origin", f"{self.b}:main")
                files = {}
                for new, old, _ in self.MANAGED:
                    if case != "new":
                        files[old] = "stale\n" if case == "both" else "old\n"
                    if case != "old":
                        files[new] = "new\n"
                self.gate_on_main(files, "gate\n")
                # as for the gate: the copy equal to the right file keeps the sync from installing
                self.preinstall("old\n" if case == "old" else "new\n")
                r = self.run_sync()
                self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
                self.assertNotIn(f"Installed {self.etc}", r.stdout)
                for _, _, inst in self.MANAGED:
                    self.assertNotIn(os.path.join(self.etc, inst) + " left as is", r.stdout)

    def preinstall(self, text):
        for _, _, inst in self.MANAGED:
            os.makedirs(os.path.dirname(os.path.join(self.etc, inst)), exist_ok=True)
            with open(os.path.join(self.etc, inst), "w") as f:
                f.write(text)

    def test_managed_settings_missing_in_main_keep_the_installed_copy(self):
        self.preinstall("kept\n")
        self.gate_on_main({}, "gate\n")
        r = self.run_sync()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("10-wspolne.json missing", r.stdout)
        for _, _, inst in self.MANAGED:
            self.assertEqual(self.installed(inst), "kept\n")


if __name__ == "__main__":
    unittest.main()
