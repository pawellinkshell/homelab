#!/usr/bin/env python3
"""Tests of .ai/platform/engine/orca/kod/homelab-tmp-clean (HOM-848, HOM-1356, HOM-1443). Linux only (find -regextype, df --output).
Every test works in its own temp root, never in the host's /tmp itself.
Run: python3 .ai/platform/engine/orca/kod/test_homelab_tmp_clean.py"""
import os
import shutil
import subprocess
import tempfile
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(HERE, "homelab-tmp-clean")
DAY = 24 * 3600


class TmpClean(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.root, True)
        # never the real home: the script removes clones and the npm cache under it
        self.home = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.home, True)

    def make(self, name, age_s, is_dir=True):
        path = os.path.join(self.root, name)
        if is_dir:
            os.makedirs(os.path.join(path, "sub"))
            with open(os.path.join(path, "sub", "f"), "w") as f:
                f.write("x")
        else:
            with open(path, "w") as f:
                f.write("x")
        t = time.time() - age_s
        os.utime(path, (t, t))
        return path

    def run_script(self, limit="100", **extra):
        env = dict(os.environ, HOMELAB_TMP_ROOT=self.root, HOMELAB_TMP_LIMIT=limit,
                   HOMELAB_HOME=self.home, HOMELAB_DISK_LIMIT="100")
        env.update(extra)
        return subprocess.run(["sh", SCRIPT], capture_output=True, text=True, env=env, timeout=60)

    def test_removes_only_old_temp_dirs_of_the_known_shapes(self):
        old_py = self.make("tmpab12_xyz", 2 * DAY)          # tempfile.mkdtemp()
        old_mk = self.make("tmp.AbCdEf1234", 2 * DAY)       # mktemp -d
        new_py = self.make("tmpnew_1234", 60)               # younger than a day
        other = self.make("hom-846", 2 * DAY)               # someone's named dir
        longer = self.make("tmpabcdefghij", 2 * DAY)        # not the tempfile shape
        a_file = self.make("tmpfile_123", 2 * DAY, is_dir=False)
        r = self.run_script()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertFalse(os.path.exists(old_py))
        self.assertFalse(os.path.exists(old_mk))
        for kept in (new_py, other, longer, a_file):
            self.assertTrue(os.path.exists(kept), kept)
        self.assertIn("removed 2 temp dir(s)", r.stdout)

    def test_fails_when_the_inodes_stay_above_the_limit(self):
        r = self.run_script(limit="-1")                     # any use is above -1 %
        self.assertEqual(r.returncode, 1)
        self.assertIn("limit -1%", r.stderr)

    def test_nothing_to_remove_is_fine(self):
        r = self.run_script()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("removed 0 temp dir(s)", r.stdout)

    def test_the_unit_runs_as_dev_and_writes_only_tmp_and_home(self):
        with open(os.path.join(HERE, "homelab-tmp-clean.service"), encoding="utf-8") as f:
            unit = f.read()
        for line in ("User=dev", "ProtectSystem=strict", "ReadWritePaths=/tmp /home/dev",
                     "ExecStart=/usr/local/sbin/homelab-tmp-clean"):
            self.assertIn(line, unit.splitlines())

    def test_fails_when_the_disk_is_above_the_limit(self):
        r = self.run_script(HOMELAB_DISK_LIMIT="-1")
        self.assertEqual(r.returncode, 1)
        self.assertIn("limit -1%", r.stderr)

    def test_drops_the_npm_cache_only_above_its_limit(self):
        cache = os.path.join(self.home, ".npm", "_cacache")
        os.makedirs(cache)
        with open(os.path.join(cache, "blob"), "wb") as f:
            f.write(os.urandom(3 * 1024 * 1024))
        self.run_script(HOMELAB_NPM_LIMIT_MB="100")
        self.assertTrue(os.path.exists(cache))
        r = self.run_script(HOMELAB_NPM_LIMIT_MB="1")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertFalse(os.path.exists(cache))


class Clones(TmpClean.__base__):
    """HOM-1356: ~/orca-dev-hom-<n>/homelab goes only when nothing in it is lost."""

    def setUp(self):
        self.root, self.home, self.bin = (tempfile.mkdtemp() for _ in range(3))
        for d in (self.root, self.home, self.bin):
            self.addCleanup(shutil.rmtree, d, True)
        self.origin = os.path.join(self.root, "origin")
        self.git("init", "-q", "-b", "main", self.origin)
        self.commit(self.origin, "base")
        self.merged = os.path.join(self.bin, "merged")      # "<head oid> <head branch>" of closed PRs
        open(self.merged, "w").close()
        # `gh api …/compare/<base>...<head> --jq .status` answered from the local origin
        self.gh('case $1 in\n'
                'pr) cat "' + self.merged + '" ;;\n'
                'api) c=${2##*/compare/}; b=${c%%...*}; h=${c#*...}\n'
                '  if [ "$b" = "$h" ]; then echo identical\n'
                '  elif git -C "' + self.origin + '" merge-base --is-ancestor "$b" "$h" 2>/dev/null;'
                ' then echo ahead\n'
                '  else echo "not found" >&2; exit 1; fi ;;\n'
                'esac')

    run_script = TmpClean.run_script

    def gh(self, body):
        path = os.path.join(self.bin, "gh")
        with open(path, "w") as f:
            f.write("#!/bin/sh\n%s\n" % body)
        os.chmod(path, 0o755)

    def git(self, *args):
        return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *args], check=True,
                              capture_output=True, text=True).stdout.strip()

    def commit(self, repo, name):
        with open(os.path.join(repo, name), "w") as f:
            f.write(name)
        self.git("-C", repo, "add", name)
        self.git("-C", repo, "commit", "-q", "-m", name)

    def clone(self, n, branch_commit=False):
        top = os.path.join(self.home, "orca-dev-hom-%s" % n)
        repo = os.path.join(top, "homelab")
        self.git("clone", "-q", self.origin, repo)
        if branch_commit:
            self.git("-C", repo, "checkout", "-q", "-b", "work")
            self.commit(repo, "work-%s" % n)
        return top, repo

    def age(self, top, days=3):
        t = time.time() - days * DAY
        for base, dirs, files in os.walk(top):
            for name in dirs + files:
                os.utime(os.path.join(base, name), (t, t), follow_symlinks=False)
        os.utime(top, (t, t))

    def run_clean(self, **extra):
        return self.run_script(PATH=self.bin + os.pathsep + os.environ["PATH"], **extra)

    def closed_pr(self, branch, commits):
        """A closed PR from `branch` in origin, `commits` commits on main; returns the head oids."""
        self.git("-C", self.origin, "checkout", "-q", "-b", branch, "main")
        oids = []
        for i in range(commits):
            self.commit(self.origin, "%s-%d" % (branch, i))
            oids.append(self.git("-C", self.origin, "rev-parse", "HEAD"))
        self.git("-C", self.origin, "checkout", "-q", "main")
        with open(self.merged, "a") as f:
            f.write("%s %s\n" % (oids[-1], branch))
        return oids

    def test_removes_idle_clones_whose_work_is_on_github(self):
        on_main, _ = self.clone(1)
        merged, repo = self.clone(2, branch_commit=True)
        with open(self.merged, "a") as f:
            f.write(self.git("-C", repo, "rev-parse", "HEAD") + " work\n")
        with open(os.path.join(merged, "issue.md"), "w") as f:
            f.write("x")
        for top in (on_main, merged):
            self.age(top)
        r = self.run_clean()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertFalse(os.path.exists(on_main))
        self.assertFalse(os.path.exists(merged))
        self.assertIn("removed 2 clone(s)", r.stdout)

    def test_a1_removes_a_clone_whose_tip_is_an_ancestor_of_a_closed_pr_head(self):
        first, _ = self.closed_pr("feat", 2)
        top, repo = self.clone(3)
        self.git("-C", repo, "checkout", "-q", "-b", "feat", first)
        self.age(top)
        r = self.run_clean()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertFalse(os.path.exists(top))

    def test_a1_keeps_a_clone_with_a_commit_beyond_the_closed_pr(self):
        first, _ = self.closed_pr("feat", 2)
        top, repo = self.clone(4)
        self.git("-C", repo, "checkout", "-q", "-b", "feat", first)
        self.commit(repo, "local-only")
        self.age(top)
        r = self.run_clean()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue(os.path.exists(top))

    def test_a2_a_fresh_directory_date_alone_keeps_no_clone(self):
        top, repo = self.clone(5)
        self.age(top)
        for d in (top, repo, os.path.join(repo, ".git")):
            os.utime(d)                                     # e.g. git touched only .git/
        r = self.run_clean()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertFalse(os.path.exists(top))

    def test_a3_a_suffixed_name_is_removed_on_the_same_terms(self):
        top, _ = self.clone("6-bez-planu")
        self.age(top)
        r = self.run_clean()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertFalse(os.path.exists(top))

    def test_dry_run_only_lists_the_clones(self):
        top, _ = self.clone(7)
        self.age(top)
        r = self.run_clean(HOMELAB_TMP_DRY_RUN="1")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue(os.path.exists(top))
        self.assertIn("would remove " + top, r.stdout)

    def test_keeps_everything_that_could_be_lost_or_is_in_use(self):
        kept = {}
        kept["recent"], _ = self.clone(10)
        kept["unpushed"], _ = self.clone(11, branch_commit=True)
        kept["dirty"], repo = self.clone(12)
        with open(os.path.join(repo, "new-file"), "w") as f:
            f.write("x")
        kept["stash"], repo = self.clone(13)
        with open(os.path.join(repo, "base"), "w") as f:
            f.write("changed")
        self.git("-C", repo, "stash", "push", "-q")
        kept["results"], _ = self.clone(14)
        os.mkdir(os.path.join(kept["results"], "results"))
        kept["worktree"], repo = self.clone(15)
        self.git("-C", repo, "worktree", "add", "-q", "--detach", os.path.join(self.root, "linked"))
        kept["odd name"], _ = self.clone("16-a+b")          # goes into grep -E: never trusted
        kept["nogit"] = os.path.join(self.home, "orca-dev-hom-17")
        os.makedirs(os.path.join(kept["nogit"], "homelab"))
        kept["in use"], repo = self.clone(18)
        for name, top in kept.items():
            if name != "recent":
                self.age(top)
        proc = subprocess.Popen(["sleep", "60"], cwd=repo)
        self.addCleanup(proc.wait)
        self.addCleanup(proc.kill)
        r = self.run_clean()
        self.assertEqual(r.returncode, 0, r.stderr)
        for name, top in kept.items():
            self.assertTrue(os.path.exists(top), name)
        self.assertIn("removed 0 clone(s)", r.stdout)

    def test_removes_no_clone_when_gh_fails(self):
        top, _ = self.clone(20)
        self.age(top)
        self.gh("exit 1")
        r = self.run_clean()
        self.assertEqual(r.returncode, 1)
        self.assertTrue(os.path.exists(top))
        self.assertIn("gh", r.stderr)


if __name__ == "__main__":
    unittest.main()
